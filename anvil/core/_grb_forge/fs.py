"""Dateisystem-Helfer: sicher oeffnen, Identitaet pruefen, atomar veroeffentlichen."""

from __future__ import annotations

import ctypes
import os
import stat
from pathlib import Path
from typing import BinaryIO

from anvil.core._grb_forge.common import ForgeFormatError


def _open_regular_readonly(path: Path, maximum: int, label: str) -> int:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(path, flags)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ForgeFormatError(f"{label} is not a regular file")
        if metadata.st_size < 0 or metadata.st_size > maximum:
            raise ForgeFormatError(f"{label} exceeds the supported size limit")
        return descriptor
    except BaseException:
        try:
            os.close(descriptor)
        except BaseException:
            pass
        raise


def _stable_stat(descriptor: int) -> tuple[int, int, int, int, int]:
    value = os.fstat(descriptor)
    return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns


def _publish_unnamed_file(
    descriptor: int, parent_descriptor: int, name: str
) -> None:
    linkat = ctypes.CDLL(None, use_errno=True).linkat
    linkat.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
    ]
    linkat.restype = ctypes.c_int
    if linkat(
        descriptor,
        b"",
        parent_descriptor,
        os.fsencode(name),
        0x1000,  # AT_EMPTY_PATH
    ) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)


def _open_or_create_directory_nofollow(path: Path) -> int:
    absolute = Path(os.path.abspath(path))
    flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    descriptor = os.open(os.sep, flags)
    try:
        for component in absolute.parts[1:]:
            try:
                next_descriptor = os.open(component, flags, dir_fd=descriptor)
            except FileNotFoundError:
                try:
                    os.mkdir(component, 0o700, dir_fd=descriptor)
                except FileExistsError:
                    pass
                next_descriptor = os.open(component, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = next_descriptor
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _dir_entry_has_inode(
    parent_descriptor: int, name: str, inode: tuple[int, int]
) -> bool:
    try:
        value = os.stat(name, dir_fd=parent_descriptor, follow_symlinks=False)
    except (FileNotFoundError, OSError):
        return False
    return stat.S_ISREG(value.st_mode) and (value.st_dev, value.st_ino) == inode


def _path_has_directory_inode(path: Path, inode: tuple[int, int]) -> bool:
    try:
        value = path.stat()
    except (FileNotFoundError, OSError):
        return False
    return stat.S_ISDIR(value.st_mode) and (value.st_dev, value.st_ino) == inode


def _path_has_inode(path: Path, inode: tuple[int, int]) -> bool:
    try:
        value = path.lstat()
    except (FileNotFoundError, OSError):
        return False
    return stat.S_ISREG(value.st_mode) and (value.st_dev, value.st_ino) == inode


def _copy_exact(source: BinaryIO, destination: BinaryIO, length: int) -> None:
    remaining = length
    while remaining:
        block = source.read(min(1024 * 1024, remaining))
        if not block:
            raise ForgeFormatError("input file shrank while it was copied")
        destination.write(block)
        remaining -= len(block)
    if source.read(1):
        raise ForgeFormatError("input file grew while it was copied")
