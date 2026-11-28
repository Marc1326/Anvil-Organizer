"""Eintraege an ein Forge-Archiv anhaengen und umbiegen (append_repoint)."""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

from anvil.core._grb_forge.archive import ForgeEntry, ForgeImport, ForgeArchive
from anvil.core._grb_forge.common import (
    MAX_WRITER_FILESET_ENTRIES,
    MAX_DATA_CONTAINER_BYTES,
    MAX_FORGE_BYTES,
    OFFSET_RECORD_SIZE,
    INFO_RECORD_SIZE,
    SIDECAR_IDS,
    ForgeFormatError,
    ForgePublishedError,
)
from anvil.core._grb_forge.data import DataContainer
from anvil.core._grb_forge.fs import (
    _open_regular_readonly,
    _stable_stat,
    _publish_unnamed_file,
    _open_or_create_directory_nofollow,
    _dir_entry_has_inode,
    _path_has_directory_inode,
    _path_has_inode,
    _copy_exact,
)


@dataclass(frozen=True)
class _PreparedImport:
    class_id: int
    extension: int
    name: str
    path: Path
    length: int
    descriptor: int
    stable_stat: tuple[int, int, int, int, int]
    info_key: bytes


@dataclass(frozen=True)
class _OutputEntry:
    class_id: int
    offset: int
    length: int
    extension: int
    name: str
    info: bytes
    import_descriptor: int | None
    info_key: bytes | None


def _prepare_append_inputs(
    source_path: Path,
    destination_path: Path,
    imports: Sequence[ForgeImport] | Iterable[ForgeImport],
    decoder: Callable[[bytes, int], bytes] | None,
) -> tuple[
    int,
    tuple[int, int, int, int, int],
    ForgeArchive,
    list[_PreparedImport],
    dict[int, _PreparedImport],
    list[_PreparedImport],
    list[ForgeEntry],
    list[ForgeEntry],
    int,
    dict[int, bytes],
    bytes,
]:
    opened: list[int] = []
    prepared: list[_PreparedImport] = []
    try:
        source_descriptor = _open_regular_readonly(
            source_path, MAX_FORGE_BYTES, "source Forge"
        )
        opened.append(source_descriptor)
        source_stat = _stable_stat(source_descriptor)
        if _path_has_inode(destination_path, source_stat[:2]):
            raise ForgeFormatError("append_repoint requires a distinct destination")
        archive = ForgeArchive.read(source_path)
        if archive.identity != source_stat or not _path_has_inode(
            source_path, source_stat[:2]
        ):
            raise ForgeFormatError("source Forge changed while it was opened")
        non_empty = [fileset for fileset in archive.filesets if fileset.count]
        if len(non_empty) != 1 or non_empty[0] != archive.filesets[0]:
            raise ForgeFormatError("writer currently requires one non-empty primary FileSet")

        existing_by_id = {entry.class_id: entry for entry in archive.entries}
        imported_ids: set[int] = set()
        container_local_inner_ids: set[int] = set()
        for request in imports:
            if request.extension < 0 or request.extension > 0xFFFFFFFF:
                raise ForgeFormatError(f"invalid extension id {request.extension}")
            encoded_name = request.name.encode("latin-1")
            if not request.name or len(encoded_name) >= 128:
                raise ForgeFormatError("Forge entry name must be 1..127 latin-1 bytes")
            descriptor = _open_regular_readonly(
                request.path, MAX_DATA_CONTAINER_BYTES, "Forge import"
            )
            opened.append(descriptor)
            stable = _stable_stat(descriptor)
            if stable[:2] == source_stat[:2] or _path_has_inode(
                destination_path, stable[:2]
            ):
                raise ForgeFormatError(
                    "source, destination, and import files must be distinct"
                )
            if any(item.stable_stat[:2] == stable[:2] for item in prepared):
                raise ForgeFormatError("the same import file was supplied more than once")
            with os.fdopen(os.dup(descriptor), "rb") as import_stream:
                manifest = DataContainer.inspect_stream(
                    import_stream, stable[2], decoder=decoder
                )
            class_id = manifest.resource_ids[0]
            if not manifest.resource_extensions:
                raise ForgeFormatError(
                    "compressed Forge import requires native deep validation first"
                )
            if request.extension != manifest.resource_extensions[0]:
                raise ForgeFormatError(
                    "Forge import extension differs from its embedded resource type"
                )
            if class_id in imported_ids:
                raise ForgeFormatError(f"duplicate imported ClassID 0x{class_id:x}")
            if class_id in container_local_inner_ids:
                raise ForgeFormatError(
                    f"outer ClassID 0x{class_id:x} collides with an inner resource"
                )
            for resource_id in manifest.resource_ids[1:]:
                if resource_id in imported_ids:
                    raise ForgeFormatError(
                        f"inner ClassID 0x{resource_id:x} collides with an imported outer entry"
                    )
                if resource_id in existing_by_id:
                    raise ForgeFormatError(
                        f"inner ClassID 0x{resource_id:x} collides with an existing Forge entry"
                    )
                # Inner IDs are scoped by their outer DataContainer. Reuse
                # across containers is valid, but an inner ID must not also
                # become a separate Forge-level entry in this import plan.
                container_local_inner_ids.add(resource_id)
            if any(resource_id in SIDECAR_IDS for resource_id in manifest.resource_ids):
                raise ForgeFormatError("reserved Sidecar ClassID cannot appear in an import")
            if class_id in SIDECAR_IDS:
                raise ForgeFormatError(
                    f"reserved Sidecar ClassID 0x{class_id:x} cannot be imported"
                )
            if manifest.byte_length > 0xFFFFFFFF:
                raise ForgeFormatError("Forge import exceeds the 32-bit entry size limit")
            info_key = (
                _xxhash64(str(request.path).encode("utf-8")).to_bytes(8, "big")
                + bytes(4)
            )
            imported_ids.add(class_id)
            prepared.append(
                _PreparedImport(
                    class_id,
                    request.extension,
                    request.name,
                    request.path,
                    manifest.byte_length,
                    descriptor,
                    stable,
                    info_key,
                )
            )
        if not prepared:
            raise ForgeFormatError("no imports supplied")

        replacements = {
            item.class_id: item for item in prepared if item.class_id in existing_by_id
        }
        additions = [item for item in prepared if item.class_id not in existing_by_id]
        regular = [
            entry for entry in archive.entries if entry.class_id not in SIDECAR_IDS
        ]
        sidecars = [entry for entry in archive.entries if entry.class_id in SIDECAR_IDS]
        final_count = len(regular) + len(additions) + len(sidecars)
        if final_count > MAX_WRITER_FILESET_ENTRIES:
            raise ForgeFormatError("import would require an additional FileSet")
        appended_bytes = sum(item.length for item in replacements.values()) + sum(
            item.length for item in additions
        )
        projected_size = (
            archive.byte_length
            + final_count * (OFFSET_RECORD_SIZE + INFO_RECORD_SIZE)
            + appended_bytes
        )
        if projected_size > MAX_FORGE_BYTES:
            raise ForgeFormatError("staged Forge would exceed the supported size limit")

        templates: dict[int, bytes] = {}
        for entry in archive.entries:
            templates.setdefault(entry.extension, entry.info_record)
        fallback_template = next(
            (
                entry.info_record
                for entry in archive.entries
                if entry.class_id not in SIDECAR_IDS
            ),
            archive.entries[0].info_record if archive.entries else bytes(INFO_RECORD_SIZE),
        )
        return (
            source_descriptor,
            source_stat,
            archive,
            prepared,
            replacements,
            additions,
            regular,
            sidecars,
            final_count,
            templates,
            fallback_template,
        )
    except BaseException:
        for descriptor in reversed(opened):
            try:
                os.close(descriptor)
            except OSError:
                pass
        raise


def append_repoint(
    source: str | Path,
    destination: str | Path,
    imports: Sequence[ForgeImport] | Iterable[ForgeImport],
    *,
    decoder: Callable[[bytes, int], bytes] | None = None,
) -> ForgeArchive:
    """Build and validate a new v27 Forge staging artifact.

    Existing payloads remain where they are.  New parallel index tables and all
    replacement/addition payloads are appended.  The source is never modified,
    and an existing destination is never replaced.
    """

    source_path = Path(source)
    destination_path = Path(destination)
    destination_name = destination_path.name
    if not destination_name or destination_name in {".", ".."}:
        raise ForgeFormatError("invalid staging Forge filename")
    (
        source_descriptor,
        source_stat,
        archive,
        prepared,
        replacements,
        additions,
        regular,
        sidecars,
        final_count,
        templates,
        fallback_template,
    ) = _prepare_append_inputs(source_path, destination_path, imports, decoder)

    parent_descriptor: int | None = None
    temp_fd: int | None = None
    try:
        parent_descriptor = _open_or_create_directory_nofollow(
            destination_path.parent
        )
        parent_stat = os.fstat(parent_descriptor)
        tmpfile_flag = getattr(os, "O_TMPFILE", 0)
        if not tmpfile_flag:
            raise OSError("O_TMPFILE is unavailable on this Linux system")
        temp_fd = os.open(
            ".",
            os.O_RDWR | tmpfile_flag | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=parent_descriptor,
        )
    except BaseException as exc:
        for descriptor in (
            temp_fd,
            parent_descriptor,
            source_descriptor,
            *(item.descriptor for item in prepared),
        ):
            if descriptor is None:
                continue
            try:
                os.close(descriptor)
            except BaseException:
                pass
        if isinstance(exc, OSError):
            raise ForgeFormatError(
                f"cannot create unnamed staging Forge in {destination_path.parent}: {exc}"
            ) from exc
        raise
    published = False
    result: ForgeArchive | None = None
    failure: BaseException | None = None
    parent_identity = (parent_stat.st_dev, parent_stat.st_ino)
    staging_identity: tuple[int, int, int, int, int] | None = None
    published_identity: tuple[int, int, int, int, int] | None = None
    try:
        with os.fdopen(os.dup(source_descriptor), "rb") as source_stream, os.fdopen(
            os.dup(temp_fd), "wb", closefd=True
        ) as temp_stream:
            _copy_exact(source_stream, temp_stream, archive.byte_length)
            temp_stream.flush()
        if _stable_stat(source_descriptor) != source_stat:
            raise ForgeFormatError("source Forge changed while it was copied")
        table_start = archive.byte_length
        output_table_size = final_count * OFFSET_RECORD_SIZE
        info_table_start = table_start + output_table_size
        payload_cursor = info_table_start + final_count * INFO_RECORD_SIZE

        output: list[_OutputEntry] = []
        for old_entry in regular:
            replacement = replacements.get(old_entry.class_id)
            if replacement is None:
                output.append(
                    _OutputEntry(
                        old_entry.class_id,
                        old_entry.offset,
                        old_entry.length_on_disk,
                        old_entry.extension,
                        old_entry.name,
                        old_entry.info_record,
                        None,
                        None,
                    )
                )
            else:
                output.append(
                    _OutputEntry(
                        replacement.class_id,
                        payload_cursor,
                        replacement.length,
                        replacement.extension,
                        replacement.name,
                        old_entry.info_record,
                        replacement.descriptor,
                        None,
                    )
                )
                payload_cursor += replacement.length
        for addition in additions:
            output.append(
                _OutputEntry(
                    addition.class_id,
                    payload_cursor,
                    addition.length,
                    addition.extension,
                    addition.name,
                    templates.get(addition.extension, fallback_template),
                    addition.descriptor,
                    addition.info_key,
                )
            )
            payload_cursor += addition.length
        for sidecar in sidecars:
            output.append(
                _OutputEntry(
                    sidecar.class_id,
                    sidecar.offset,
                    sidecar.length_on_disk,
                    sidecar.extension,
                    sidecar.name,
                    sidecar.info_record,
                    None,
                    None,
                )
            )

        offset_table = bytearray()
        info_table = bytearray()
        for index, entry in enumerate(output):
            offset_table += struct.pack("<qQI", entry.offset, entry.class_id, entry.length)
            info_table += _updated_info_record(entry, index, final_count)

        with os.fdopen(os.dup(temp_fd), "r+b") as stream:
            stream.seek(table_start)
            stream.write(offset_table)
            stream.write(info_table)
            prepared_by_fd = {item.descriptor: item for item in prepared}
            for entry in output:
                if entry.import_descriptor is None:
                    continue
                item = prepared_by_fd[entry.import_descriptor]
                os.lseek(item.descriptor, 0, os.SEEK_SET)
                with os.fdopen(os.dup(item.descriptor), "rb") as payload:
                    _copy_exact(payload, stream, item.length)
                if _stable_stat(item.descriptor) != item.stable_stat:
                    raise ForgeFormatError(f"import changed while it was copied: {item.path}")
            stream.seek(archive.header_size)
            stream.write(struct.pack("<i", final_count))
            stream.seek(archive.header_size + 20)
            stream.write(struct.pack("<iii", -1, final_count, final_count))
            primary = archive.filesets[0]
            stream.seek(archive.header_size + 32)
            stream.write(struct.pack("<iq", 1, primary.offset))
            stream.seek(primary.offset)
            stream.write(
                struct.pack(
                    "<IIqqIIq",
                    final_count,
                    2,
                    table_start,
                    -1,
                    0,
                    final_count - 1,
                    info_table_start,
                )
            )
            stream.flush()
            os.fsync(stream.fileno())

        staging_identity = _stable_stat(temp_fd)
        if not _path_has_directory_inode(destination_path.parent, parent_identity):
            raise ForgeFormatError("staging parent directory changed during validation")
        staged = ForgeArchive.read(destination_path, _descriptor=temp_fd)
        if staged.identity != staging_identity:
            raise ForgeFormatError("unnamed staging file changed during validation")
        expected_ids = [entry.class_id for entry in output]
        if [entry.class_id for entry in staged.entries] != expected_ids:
            raise ForgeFormatError("staged Forge index does not match the import plan")
        try:
            _publish_unnamed_file(
                temp_fd, parent_descriptor, destination_name
            )
        except OSError as exc:
            raise ForgeFormatError(
                f"cannot publish exclusive staging Forge {destination_path}: {exc}"
            ) from exc
        published = True
        os.fsync(parent_descriptor)
        published_identity = _stable_stat(temp_fd)
        if not _dir_entry_has_inode(
            parent_descriptor, destination_name, published_identity[:2]
        ) or not _path_has_directory_inode(destination_path.parent, parent_identity):
            raise ForgeFormatError(
                "published Forge no longer resolves through the requested parent"
            )
        result = ForgeArchive(
            destination_path,
            staged.version,
            staged.header_size,
            staged.declared_entry_count,
            staged.filesets,
            staged.entries,
            staged.byte_length,
            published_identity,
        )
    except BaseException as exc:
        failure = exc
    finally:
        if failure is not None and staging_identity is not None:
            try:
                published = os.fstat(temp_fd).st_nlink > 0
            except BaseException:
                # If fstat itself is interrupted, the anchored directory entry
                # still proves that this exact staging inode was published.
                try:
                    published = published or _dir_entry_has_inode(
                        parent_descriptor, destination_name, staging_identity[:2]
                    )
                except BaseException:
                    # Both kernel-state probes failed while handling another
                    # failure.  Preserve cleanup and fail closed: publication
                    # may have happened, so callers must take the recovery path.
                    published = True
        for descriptor in (
            temp_fd,
            parent_descriptor,
            source_descriptor,
            *(item.descriptor for item in prepared),
        ):
            try:
                os.close(descriptor)
            except BaseException as exc:
                if failure is None:
                    failure = exc
    if failure is not None:
        if published:
            identity = published_identity or staging_identity
            raise ForgePublishedError(
                destination_path,
                str(failure),
                parent_identity=parent_identity,
                file_identity=identity,
            ) from failure
        raise failure
    if result is None:
        raise ForgeFormatError("staging Forge build produced no result")
    return result


def _updated_info_record(entry: _OutputEntry, index: int, count: int) -> bytes:
    record = bytearray(entry.info)
    if len(record) != INFO_RECORD_SIZE:
        raise ForgeFormatError("invalid Forge info template size")
    struct.pack_into("<I", record, 0, entry.length)
    if entry.info_key is not None:
        if len(entry.info_key) != 12:
            raise ForgeFormatError("invalid Forge info identity size")
        record[4:16] = entry.info_key
    struct.pack_into("<I", record, 16, entry.extension)
    struct.pack_into("<I", record, 28, index + 1 if index + 1 < count else 0xFFFFFFFF)
    struct.pack_into("<I", record, 32, index - 1 if index else 0xFFFFFFFF)
    record[44:172] = bytes(128)
    encoded = entry.name.encode("latin-1")
    record[44 : 44 + len(encoded)] = encoded
    return bytes(record)


def _xxhash64(data: bytes, seed: int = 0) -> int:
    mask = 0xFFFFFFFFFFFFFFFF
    prime1 = 11400714785074694791
    prime2 = 14029467366897019727
    prime3 = 1609587929392839161
    prime4 = 9650029242287828579
    prime5 = 2870177450012600261

    def rotate_left(value: int, count: int) -> int:
        return ((value << count) | (value >> (64 - count))) & mask

    def round_value(accumulator: int, value: int) -> int:
        accumulator = (accumulator + value * prime2) & mask
        accumulator = rotate_left(accumulator, 31)
        return (accumulator * prime1) & mask

    offset = 0
    length = len(data)
    if length >= 32:
        value1 = (seed + prime1 + prime2) & mask
        value2 = (seed + prime2) & mask
        value3 = seed & mask
        value4 = (seed - prime1) & mask
        limit = length - 32
        while offset <= limit:
            value1 = round_value(value1, struct.unpack_from("<Q", data, offset)[0])
            value2 = round_value(value2, struct.unpack_from("<Q", data, offset + 8)[0])
            value3 = round_value(value3, struct.unpack_from("<Q", data, offset + 16)[0])
            value4 = round_value(value4, struct.unpack_from("<Q", data, offset + 24)[0])
            offset += 32
        result = (
            rotate_left(value1, 1)
            + rotate_left(value2, 7)
            + rotate_left(value3, 12)
            + rotate_left(value4, 18)
        ) & mask
        for value in (value1, value2, value3, value4):
            result ^= round_value(0, value)
            result = (result * prime1 + prime4) & mask
    else:
        result = (seed + prime5) & mask

    result = (result + length) & mask
    while offset + 8 <= length:
        lane = round_value(0, struct.unpack_from("<Q", data, offset)[0])
        result ^= lane
        result = (rotate_left(result, 27) * prime1 + prime4) & mask
        offset += 8
    if offset + 4 <= length:
        result ^= struct.unpack_from("<I", data, offset)[0] * prime1
        result &= mask
        result = (rotate_left(result, 23) * prime2 + prime3) & mask
        offset += 4
    while offset < length:
        result ^= data[offset] * prime5
        result &= mask
        result = (rotate_left(result, 11) * prime1) & mask
        offset += 1

    result ^= result >> 33
    result = (result * prime2) & mask
    result ^= result >> 29
    result = (result * prime3) & mask
    result ^= result >> 32
    return result & mask
