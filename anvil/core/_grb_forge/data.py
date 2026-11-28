"""GRB ``.data``-Container lesen, pruefen und neu packen."""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable

from anvil.core._grb_forge.common import (
    CFD_MAGIC,
    MAX_TABLE_BYTES,
    MAX_DATA_CONTAINER_BYTES,
    MAX_METADATA_BYTES,
    MAX_CFD_COMPRESSED_BLOCK,
    MAX_REBUILD_PAYLOAD_BYTES,
    DataContainerError,
    ForgeFormatError,
    _read_data_exact,
)
from anvil.core._grb_forge.fs import _open_regular_readonly, _stable_stat


@dataclass(frozen=True)
class DataManifest:
    """Index-level facts available without Oodle decompression."""

    resource_ids: tuple[int, ...]
    resource_sizes: tuple[int, ...]
    version: int
    algorithm: int
    block_size: int
    byte_length: int
    trailer_length: int
    checksum_kind: str
    resource_extensions: tuple[int, ...]
    resource_hashes: tuple[str, ...]


@dataclass(frozen=True)
class _CompressedFileData:
    version: int
    algorithm: int
    block_size: int
    raw: bytes | None
    next_offset: int
    checksum_kinds: frozenset[str]
    uncompressed_size: int


class DataContainer:
    """Read and validate GRB's pair of CompressedFileData streams."""

    @classmethod
    def inspect(
        cls,
        path: str | Path,
        *,
        decoder: Callable[[bytes, int], bytes] | None = None,
    ) -> DataManifest:
        source = Path(path)
        try:
            descriptor = _open_regular_readonly(source, MAX_DATA_CONTAINER_BYTES, "data container")
        except (OSError, ForgeFormatError) as exc:
            raise DataContainerError(f"cannot open data container {source}: {exc}") from exc
        try:
            before = _stable_stat(descriptor)
            manifest = cls.inspect_stream(
                os.fdopen(os.dup(descriptor), "rb"), before[2], decoder=decoder
            )
            if _stable_stat(descriptor) != before:
                raise DataContainerError("data container changed while it was inspected")
            return manifest
        finally:
            os.close(descriptor)

    @classmethod
    def inspect_bytes(
        cls,
        data: bytes,
        *,
        decoder: Callable[[bytes, int], bytes] | None = None,
    ) -> DataManifest:
        import io
        return cls.inspect_stream(io.BytesIO(data), len(data), decoder=decoder)

    @classmethod
    def inspect_stream(
        cls,
        stream: BinaryIO,
        byte_length: int,
        *,
        decoder: Callable[[bytes, int], bytes] | None = None,
    ) -> DataManifest:
        """Validate incrementally and close the supplied owned stream.

        Payload bytes are spooled and never collected in RAM.
        """
        if byte_length < 0 or byte_length > MAX_DATA_CONTAINER_BYTES:
            raise DataContainerError("data container exceeds the supported size limit")
        with stream:
            metadata = cls._read_cfd_stream(
                stream, 0, byte_length, retain_raw=True, raw_limit=MAX_METADATA_BYTES
            )
            if metadata.raw is None or len(metadata.raw) < 2:
                raise DataContainerError("missing raw metadata index")
            count = struct.unpack_from("<H", metadata.raw)[0]
            required = 2 + count * 14
            if required > len(metadata.raw):
                raise DataContainerError("malformed metadata resource table")
            ids: list[int] = []
            sizes: list[int] = []
            for index in range(count):
                class_id, size, flags = struct.unpack_from("<QIH", metadata.raw, 2 + index * 14)
                if flags != 0:
                    raise DataContainerError("unsupported metadata resource flags")
                ids.append(class_id)
                sizes.append(size)
            if not ids or len(ids) != len(set(ids)):
                raise DataContainerError("data container has no resources or duplicate ClassIDs")

            with tempfile.TemporaryFile() as payload_raw:
                try:
                    payloads = cls._read_cfd_stream(
                        stream,
                        metadata.next_offset,
                        byte_length,
                        raw_sink=payload_raw,
                        decoder=decoder,
                    )
                    resource_extensions, resource_hashes = (
                        cls._validate_resource_records(payload_raw, sizes)
                    )
                except DataContainerError as exc:
                    if str(exc) != "compressed index requires the native Oodle decoder":
                        raise
                    payloads = cls._read_cfd_stream(
                        stream, metadata.next_offset, byte_length
                    )
                    resource_extensions = ()
                    resource_hashes = ()
            if sum(sizes) != payloads.uncompressed_size:
                raise DataContainerError(
                    "metadata resource sizes do not match the payload CFD"
                )
            if (metadata.version, metadata.algorithm, metadata.block_size) != (
                payloads.version, payloads.algorithm, payloads.block_size
            ):
                raise DataContainerError("metadata and payload CFD descriptors differ")
            if (metadata.version, metadata.algorithm, metadata.block_size) != (3, 3, 32768):
                raise DataContainerError("GRB data must use version 3 / algorithm 3 / 32768-byte blocks")
            candidates = metadata.checksum_kinds & payloads.checksum_kinds
            if len(candidates) != 1:
                raise DataContainerError("CFDs use mixed or ambiguous checksums")
            trailer_length = byte_length - payloads.next_offset
            if trailer_length:
                if trailer_length > 4096:
                    raise DataContainerError("data container trailer exceeds the size limit")
                stream.seek(payloads.next_offset)
                trailer = _read_data_exact(stream, trailer_length)
                if (
                    not trailer.endswith(b"\0")
                    or b"\0File created using AnvilToolkit v" not in trailer
                ):
                    raise DataContainerError("unknown bytes follow the payload CFD")
            return DataManifest(
                tuple(ids), tuple(sizes), metadata.version, metadata.algorithm,
                metadata.block_size, byte_length, trailer_length, next(iter(candidates)),
                resource_extensions, resource_hashes,
            )

    @staticmethod
    def _validate_resource_records(
        stream: BinaryIO, sizes: list[int]
    ) -> tuple[tuple[int, ...], tuple[str, ...]]:
        """Read the stable ExtensionID prefix of each metadata-delimited record.

        The bytes following that prefix are type-specific; some resources use
        additional envelope fields around the name and payload.
        """
        stream.seek(0)
        extensions: list[int] = []
        hashes: list[str] = []
        for index, expected_size in enumerate(sizes):
            if expected_size < 4:
                raise DataContainerError(f"invalid payload resource size at index {index}")
            prefix = _read_data_exact(stream, 4)
            extension = struct.unpack("<I", prefix)[0]
            extensions.append(extension)
            digest = hashlib.sha256(prefix)
            remaining = expected_size - 4
            while remaining:
                block = _read_data_exact(stream, min(1024 * 1024, remaining))
                digest.update(block)
                remaining -= len(block)
            hashes.append(digest.hexdigest())
        if stream.read(1):
            raise DataContainerError("payload bytes do not match metadata resource sizes")
        return tuple(extensions), tuple(hashes)

    @classmethod
    def append_raw_resource_bytes(
        cls, data: bytes, resource: bytes, extension: int, name: str
    ) -> bytes:
        """Append one raw typed resource while preserving old blocks and ATK bytes."""
        manifest = cls.inspect_bytes(data)
        if not resource or resource[0] != 0 or len(resource) < 13:
            raise DataContainerError("only a complete normal typed resource is supported")
        class_id, embedded_extension = struct.unpack_from("<QI", resource, 1)
        if embedded_extension != extension:
            raise DataContainerError("resource type does not match its extension")
        if class_id in manifest.resource_ids:
            raise DataContainerError(f"resource ClassID 0x{class_id:x} already exists")
        encoded_name = name.encode("latin-1")
        if not encoded_name or len(encoded_name) > 4096:
            raise DataContainerError("resource name must be 1..4096 latin-1 bytes")
        record = struct.pack("<IiI", extension, len(resource), len(encoded_name)) + encoded_name + b"\0" + resource
        if len(record) > 32768:
            raise DataContainerError("raw resource record exceeds one GRB block")

        metadata = cls._read_cfd(data, 0, retain_raw=True)
        payloads = cls._read_cfd(data, metadata.next_offset, retain_raw=False)
        checksum_kind = manifest.checksum_kind
        assert metadata.raw is not None
        count = struct.unpack_from("<H", metadata.raw)[0]
        expected_metadata_size = 2 + count * 14
        if len(metadata.raw) != expected_metadata_size:
            raise DataContainerError(
                "cannot append to a container with extended metadata"
            )
        if count == 0xFFFF:
            raise DataContainerError("metadata resource count is full")
        new_metadata = struct.pack("<H", count + 1) + metadata.raw[2:] + struct.pack("<QIH", class_id, len(record), 0)
        payload_end, payload_header, block_table, block_bytes, block_count = cls._cfd_parts(data, metadata.next_offset)
        new_payload_cfd = b"".join((
            payload_header, struct.pack("<i", block_count + 1), block_table,
            struct.pack("<ii", len(record), len(record)), block_bytes,
            struct.pack("<I", cls._checksum(record, checksum_kind)), record,
        ))
        return cls._encode_raw_cfd(new_metadata, checksum_kind) + new_payload_cfd + data[payload_end:]

    @staticmethod
    def _encode_raw_cfd(raw: bytes, checksum_kind: str) -> bytes:
        chunks = [raw[index:index + 32768] for index in range(0, len(raw), 32768)]
        table = b"".join(struct.pack("<ii", len(chunk), len(chunk)) for chunk in chunks)
        blocks = b"".join(struct.pack("<I", DataContainer._checksum(chunk, checksum_kind)) + chunk for chunk in chunks)
        return struct.pack("<QhBHH", CFD_MAGIC, 3, 3, 32768, 32768) + struct.pack("<i", len(chunks)) + table + blocks

    @staticmethod
    def _checksum(data: bytes, checksum_kind: str) -> int:
        if checksum_kind == "adler32-seed0":
            return zlib.adler32(data, 0) & 0xFFFFFFFF
        if checksum_kind == "crc32":
            return zlib.crc32(data) & 0xFFFFFFFF
        raise DataContainerError(f"unsupported CFD checksum kind {checksum_kind!r}")

    @staticmethod
    def _cfd_parts(data: bytes, offset: int) -> tuple[int, bytes, bytes, bytes, int]:
        parsed = DataContainer._read_cfd(data, offset, retain_raw=False)
        count = struct.unpack_from("<i", data, offset + 15)[0]
        table_at, table_end = offset + 19, offset + 19 + count * 8
        return parsed.next_offset, data[offset:offset + 15], data[table_at:table_end], data[table_end:parsed.next_offset], count

    @classmethod
    def _read_cfd(
        cls,
        data: bytes,
        offset: int,
        *,
        retain_raw: bool,
        raw_limit: int = MAX_METADATA_BYTES,
    ) -> _CompressedFileData:
        import io
        return cls._read_cfd_stream(
            io.BytesIO(data),
            offset,
            len(data),
            retain_raw=retain_raw,
            raw_limit=raw_limit,
        )

    @staticmethod
    def _read_cfd_stream(
        stream: BinaryIO, offset: int, total: int, *, retain_raw: bool = False,
        raw_limit: int = 0, raw_sink: BinaryIO | None = None,
        decoder: Callable[[bytes, int], bytes] | None = None,
    ) -> _CompressedFileData:
        if offset < 0 or offset + 19 > total:
            raise DataContainerError("truncated CompressedFileData header")
        stream.seek(offset)
        header = _read_data_exact(stream, 19)
        magic, version, algorithm, field_a, block_size = struct.unpack_from("<QhBHH", header)
        block_count = struct.unpack_from("<i", header, 15)[0]
        if magic != CFD_MAGIC or field_a != 32768:
            raise DataContainerError("invalid CFD header")
        if block_count < 1 or block_count > 1_000_000 or block_count * 8 > MAX_TABLE_BYTES:
            raise DataContainerError("invalid CFD block count")
        if stream.tell() + block_count * 8 > total:
            raise DataContainerError("truncated CFD block table")
        table = _read_data_exact(stream, block_count * 8)
        blocks: list[tuple[int, int]] = []
        raw_total = 0
        for index in range(block_count):
            uncompressed, compressed = struct.unpack_from("<ii", table, index * 8)
            if (
                uncompressed < 0
                or compressed < 0
                or uncompressed > 32768
                or compressed > MAX_CFD_COMPRESSED_BLOCK
            ):
                raise DataContainerError("invalid CFD block sizes")
            raw_total += uncompressed
            if raw_sink is not None and raw_total > MAX_REBUILD_PAYLOAD_BYTES:
                raise DataContainerError(
                    "decoded CFD payload exceeds the supported size limit"
                )
            if retain_raw and uncompressed != compressed:
                raise DataContainerError(
                    "compressed metadata requires the native Oodle decoder"
                )
            if raw_sink is not None and uncompressed != compressed and decoder is None:
                raise DataContainerError(
                    "compressed index requires the native Oodle decoder"
                )
            if retain_raw and raw_total > raw_limit:
                raise DataContainerError("CFD metadata exceeds the supported size limit")
            blocks.append((uncompressed, compressed))
        candidates = {"adler32-seed0", "crc32"}
        raw_parts: list[bytes] = []
        for uncompressed, compressed in blocks:
            if stream.tell() + 4 + compressed > total:
                raise DataContainerError("truncated CFD block data")
            expected = struct.unpack("<I", _read_data_exact(stream, 4))[0]
            block = _read_data_exact(stream, compressed)
            matches: set[str] = set()
            if zlib.adler32(block, 0) & 0xFFFFFFFF == expected:
                matches.add("adler32-seed0")
            if zlib.crc32(block) & 0xFFFFFFFF == expected:
                matches.add("crc32")
            candidates &= matches
            if not candidates:
                raise DataContainerError("CFD checksum mismatch or mixed checksum kinds")
            if retain_raw:
                raw_parts.append(block)
            if raw_sink is not None:
                if uncompressed == compressed:
                    decoded = block
                else:
                    assert decoder is not None
                    try:
                        decoded = decoder(block, uncompressed)
                    except Exception as exc:
                        raise DataContainerError(
                            f"native Oodle decompression failed: {exc}"
                        ) from exc
                    if len(decoded) != uncompressed:
                        raise DataContainerError(
                            "native Oodle decoder returned the wrong block size"
                        )
                raw_sink.write(decoded)
        return _CompressedFileData(
            version,
            algorithm,
            block_size,
            b"".join(raw_parts) if retain_raw else None,
            stream.tell(),
            frozenset(candidates),
            raw_total,
        )
