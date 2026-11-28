"""Forge-Archive (v27) lesen."""

from __future__ import annotations

import os
import stat
import struct
from dataclasses import dataclass
from pathlib import Path

from anvil.core._grb_forge.common import (
    FORGE_MAGIC,
    FORGE_VERSION,
    MAX_READER_FILESET_ENTRIES,
    MAX_FILESETS,
    MAX_TOTAL_ENTRIES,
    MAX_TABLE_BYTES,
    MAX_FORGE_BYTES,
    MAX_READ_PAYLOAD_BYTES,
    OFFSET_RECORD_SIZE,
    INFO_RECORD_SIZE,
    ForgeFormatError,
    _read_exact,
    _unpack,
    _require_range,
)
from anvil.core._grb_forge.fs import _open_regular_readonly, _stable_stat


@dataclass(frozen=True)
class ForgeEntry:
    class_id: int
    offset: int
    length_on_disk: int
    extension: int
    name: str
    info_record: bytes
    fileset_index: int
    local_index: int
    global_index: int


@dataclass(frozen=True)
class ForgeFileSet:
    offset: int
    count: int
    offset_table: int
    info_table: int
    next_offset: int
    range_start: int
    range_end: int


@dataclass(frozen=True)
class ForgeImport:
    path: Path
    extension: int
    name: str

    def __init__(self, path: str | Path, extension: int, name: str) -> None:
        object.__setattr__(self, "path", Path(path))
        object.__setattr__(self, "extension", extension)
        object.__setattr__(self, "name", name)


@dataclass(frozen=True)
class ForgeArchive:
    path: Path
    version: int
    header_size: int
    declared_entry_count: int
    filesets: tuple[ForgeFileSet, ...]
    entries: tuple[ForgeEntry, ...]
    byte_length: int
    identity: tuple[int, int, int, int, int]

    @classmethod
    def read(
        cls, path: str | Path, *, _descriptor: int | None = None
    ) -> "ForgeArchive":
        source = Path(path)
        descriptor: int | None = None
        try:
            if _descriptor is None:
                descriptor = _open_regular_readonly(
                    source, MAX_FORGE_BYTES, "Forge"
                )
            else:
                descriptor = os.dup(_descriptor)
                metadata = os.fstat(descriptor)
                if not stat.S_ISREG(metadata.st_mode):
                    raise ForgeFormatError("Forge descriptor is not a regular file")
                if metadata.st_size > MAX_FORGE_BYTES:
                    raise ForgeFormatError("Forge exceeds the supported size limit")
                os.lseek(descriptor, 0, os.SEEK_SET)
            identity = _stable_stat(descriptor)
            size = identity[2]
            stream = os.fdopen(descriptor, "rb")
        except (OSError, ForgeFormatError) as exc:
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            raise ForgeFormatError(f"cannot open forge {source}: {exc}") from exc
        with stream:
            if _read_exact(stream, 8) != FORGE_MAGIC:
                raise ForgeFormatError("missing scimitar magic")
            if _read_exact(stream, 1) != b"\0":
                raise ForgeFormatError("invalid byte after scimitar magic")
            version = _unpack(stream, "<I")[0]
            if version != FORGE_VERSION:
                raise ForgeFormatError(f"unsupported Forge version {version}; expected 27")
            header_size = _unpack(stream, "<q")[0]
            if header_size < 21 or header_size + 44 > size:
                raise ForgeFormatError(f"invalid Forge header size {header_size}")
            stream.seek(header_size)
            declared_count = _unpack(stream, "<i")[0]
            constant = _unpack(stream, "<i")[0]
            reserved = _read_exact(stream, 12)
            _hints = _unpack(stream, "<iii")
            fileset_count = _unpack(stream, "<i")[0]
            first_fileset = _unpack(stream, "<q")[0]
            if constant != 2 or reserved != bytes(12):
                raise ForgeFormatError("unsupported Forge header constants")
            if fileset_count < 1 or fileset_count > MAX_FILESETS:
                raise ForgeFormatError(f"invalid FileSet count {fileset_count}")

            sets: list[ForgeFileSet] = []
            entries: list[ForgeEntry] = []
            visited: set[int] = set()
            fileset_at = first_fileset
            global_index = 0
            previous_nonempty_count = 0
            for set_index in range(fileset_count):
                if fileset_at == -1 or fileset_at in visited:
                    raise ForgeFormatError("broken or cyclic FileSet chain")
                visited.add(fileset_at)
                _require_range(fileset_at, 40, size, "FileSet header")
                stream.seek(fileset_at)
                count, set_constant = _unpack(stream, "<II")
                offset_table, next_offset = _unpack(stream, "<qq")
                range_start, range_end = _unpack(stream, "<II")
                info_table = _unpack(stream, "<q")[0]
                expected_set_constant = 2 if count else 0
                if set_constant != expected_set_constant:
                    raise ForgeFormatError("unsupported FileSet constants")
                if count:
                    if (
                        range_start != global_index
                        or range_end != global_index + count - 1
                    ):
                        raise ForgeFormatError(
                            "FileSet range does not match its entries"
                        )
                    previous_nonempty_count = count
                else:
                    expected_empty_end = (
                        global_index + previous_nonempty_count - 1
                        if previous_nonempty_count
                        else 0xFFFFFFFF
                    )
                    if range_start != global_index or range_end != expected_empty_end:
                        raise ForgeFormatError(
                            "empty FileSet range does not match the preceding span"
                        )
                if count > MAX_READER_FILESET_ENTRIES:
                    raise ForgeFormatError(
                        f"FileSet {set_index} exceeds the reader entry limit"
                    )
                if global_index + count > MAX_TOTAL_ENTRIES:
                    raise ForgeFormatError("Forge exceeds the global entry limit")
                if count * (OFFSET_RECORD_SIZE + INFO_RECORD_SIZE) > MAX_TABLE_BYTES:
                    raise ForgeFormatError("Forge index tables exceed the global size limit")
                _require_range(
                    offset_table, count * OFFSET_RECORD_SIZE, size, "offset table"
                )
                _require_range(info_table, count * INFO_RECORD_SIZE, size, "info table")
                sets.append(
                    ForgeFileSet(
                        fileset_at,
                        count,
                        offset_table,
                        info_table,
                        next_offset,
                        range_start,
                        range_end,
                    )
                )

                stream.seek(offset_table)
                offset_records = _read_exact(stream, count * OFFSET_RECORD_SIZE)
                stream.seek(info_table)
                info_records = _read_exact(stream, count * INFO_RECORD_SIZE)
                for local_index in range(count):
                    offset_at = local_index * OFFSET_RECORD_SIZE
                    data_offset, class_id, length = struct.unpack_from(
                        "<qQI", offset_records, offset_at
                    )
                    info_at = local_index * INFO_RECORD_SIZE
                    info = info_records[info_at : info_at + INFO_RECORD_SIZE]
                    info_length = struct.unpack_from("<I", info, 0)[0]
                    if info_length != length:
                        raise ForgeFormatError(
                            f"length mismatch for entry 0x{class_id:x}: {length} != {info_length}"
                        )
                    expected_next = local_index + 1 if local_index + 1 < count else None
                    expected_previous = local_index - 1 if local_index else 0xFFFFFFFF
                    next_link, previous_link = struct.unpack_from("<II", info, 28)
                    valid_last_links = {0xFFFFFFFF, count}
                    next_is_valid = (
                        next_link == expected_next
                        if expected_next is not None
                        else next_link in valid_last_links
                    )
                    if not next_is_valid or previous_link != expected_previous:
                        raise ForgeFormatError("broken entry Next/Previous chain")
                    extension = struct.unpack_from("<I", info, 16)[0]
                    name_raw = info[44:172].split(b"\0", 1)[0]
                    name = name_raw.decode("latin-1", "replace")
                    _require_range(data_offset, length, size, f"entry 0x{class_id:x}")
                    entries.append(
                        ForgeEntry(
                            class_id,
                            data_offset,
                            length,
                            extension,
                            name,
                            info,
                            set_index,
                            local_index,
                            global_index,
                        )
                    )
                    global_index += 1
                fileset_at = next_offset
            if fileset_at != -1:
                raise ForgeFormatError("FileSet chain is longer than declared")
            regions: list[tuple[int, int, str]] = [(0, header_size + 44, "Forge header")]
            for fileset in sets:
                regions.extend((
                    (fileset.offset, fileset.offset + 40, "FileSet header"),
                    (fileset.offset_table, fileset.offset_table + fileset.count * OFFSET_RECORD_SIZE, "offset table"),
                    (fileset.info_table, fileset.info_table + fileset.count * INFO_RECORD_SIZE, "info table"),
                ))
            regions.extend(
                (entry.offset, entry.offset + entry.length_on_disk, f"payload 0x{entry.class_id:x}")
                for entry in entries if entry.length_on_disk
            )
            regions = sorted(region for region in regions if region[0] != region[1])
            for previous, current in zip(regions, regions[1:]):
                if current[0] < previous[1]:
                    raise ForgeFormatError(f"overlapping Forge regions: {previous[2]} and {current[2]}")
            ids = [entry.class_id for entry in entries]
            if len(ids) != len(set(ids)):
                raise ForgeFormatError("duplicate ClassIDs in Forge index")
            info_keys = [entry.info_record[4:16] for entry in entries]
            if len(info_keys) != len(set(info_keys)):
                raise ForgeFormatError("duplicate 96-bit identities in Forge info records")
            if declared_count != len(entries):
                raise ForgeFormatError(
                    f"header declares {declared_count} entries, index contains {len(entries)}"
                )
            if _stable_stat(stream.fileno()) != identity:
                raise ForgeFormatError("Forge changed while it was parsed")
            return cls(
                source,
                version,
                header_size,
                declared_count,
                tuple(sets),
                tuple(entries),
                size,
                identity,
            )

    def read_payload(self, entry: ForgeEntry) -> bytes:
        if not any(candidate is entry for candidate in self.entries):
            raise ForgeFormatError("entry does not belong to this Forge archive")
        if entry.length_on_disk > MAX_READ_PAYLOAD_BYTES:
            raise ForgeFormatError("payload exceeds the in-memory read limit")
        descriptor: int | None = None
        try:
            descriptor = _open_regular_readonly(self.path, MAX_FORGE_BYTES, "Forge")
            if _stable_stat(descriptor) != self.identity:
                raise ForgeFormatError(
                    "Forge path no longer identifies the validated archive"
                )
            with os.fdopen(descriptor, "rb") as stream:
                descriptor = None
                stream.seek(entry.offset)
                payload = _read_exact(stream, entry.length_on_disk)
                if _stable_stat(stream.fileno()) != self.identity:
                    raise ForgeFormatError("Forge changed while its payload was read")
                return payload
        except (OSError, ForgeFormatError) as exc:
            raise ForgeFormatError(f"cannot read Forge payload: {exc}") from exc
        finally:
            if descriptor is not None:
                os.close(descriptor)
