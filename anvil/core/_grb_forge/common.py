"""Grenzwerte, Fehlerklassen und Lese-Helfer fuer Forge- und Data-Dateien."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import BinaryIO


FORGE_MAGIC = b"scimitar"
FORGE_VERSION = 27
CFD_MAGIC = 0x1004FA9957FBAA33
MAX_READER_FILESET_ENTRIES = 100_000
MAX_WRITER_FILESET_ENTRIES = 5000
MAX_FILESETS = 4096
MAX_TOTAL_ENTRIES = 100_000
MAX_TABLE_BYTES = 64 * 1024 * 1024
MAX_DATA_CONTAINER_BYTES = 8 * 1024 * 1024 * 1024
MAX_FORGE_BYTES = 64 * 1024 * 1024 * 1024
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_CFD_COMPRESSED_BLOCK = 1024 * 1024
MAX_READ_PAYLOAD_BYTES = 512 * 1024 * 1024
MAX_REBUILD_PAYLOAD_BYTES = 512 * 1024 * 1024
OFFSET_RECORD_SIZE = 20
INFO_RECORD_SIZE = 192
SIDECAR_IDS = frozenset((0x10, 0x91))


class DataContainerError(ValueError):
    """Raised when a GRB ``.data`` container is malformed or unsafe."""


class ForgeFormatError(ValueError):
    """Raised when a GRB Forge archive violates the supported v27 format."""


class ForgePublishedError(ForgeFormatError):
    """Raised after the validated destination was atomically published."""

    def __init__(
        self,
        path: Path,
        message: str,
        *,
        parent_identity: tuple[int, int] | None = None,
        file_identity: tuple[int, int, int, int, int] | None = None,
    ) -> None:
        super().__init__(f"staging Forge was published at {path}, but {message}")
        self.path = path
        self.published = True
        self.parent_identity = parent_identity
        self.file_identity = file_identity


def _read_data_exact(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise DataContainerError(f"unexpected end of data container (wanted {size}, got {len(data)})")
    return data


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise ForgeFormatError(f"unexpected end of file (wanted {size}, got {len(data)})")
    return data


def _unpack(stream: BinaryIO, fmt: str) -> tuple[int, ...]:
    return struct.unpack(fmt, _read_exact(stream, struct.calcsize(fmt)))


def _require_range(offset: int, length: int, total: int, label: str) -> None:
    if offset < 0 or length < 0 or offset > total or length > total - offset:
        raise ForgeFormatError(
            f"{label} points outside Forge: offset={offset}, length={length}, size={total}"
        )
