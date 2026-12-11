"""Kleiner Minidump-Leser: wo der Absturz war und welche Module auf dem Stapel lagen.

Liest nur drei Teile der .dmp-Datei: die Ausnahme (Code und Adresse), die
Modulliste (Name, Basis, Groesse) und den Stapelspeicher des abgestuerzten
Threads. Aus Adressen auf dem Stapel, die in ein Modul zeigen, wird die Liste
der beteiligten Module -- ohne Symbole, ohne fremde Bibliotheken.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

_MODULE_LIST = 4
_EXCEPTION = 6
_MEMORY_LIST = 5
_MEMORY64_LIST = 9
_MODULE_SIZE = 108


@dataclass
class DumpInfo:
    code: int = 0
    fault_module: str = ""
    fault_offset: int = 0
    stack_modules: list[str] = field(default_factory=list)


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def _u64(b: bytes, o: int) -> int:
    return struct.unpack_from("<Q", b, o)[0]


def _string(b: bytes, rva: int) -> str:
    ln = _u32(b, rva)
    return b[rva + 4:rva + 4 + ln].decode("utf-16-le", "replace")


def parse(data: bytes, stack_bytes: int = 0x3000) -> DumpInfo | None:
    """None, wenn die Datei kein lesbarer Minidump ist."""
    try:
        if len(data) < 32 or data[:4] != b"MDMP":
            return None
        _sig, _ver, count, rva = struct.unpack_from("<4sIII", data, 0)
        streams: dict[int, tuple[int, int]] = {}
        for i in range(min(count, 64)):
            typ, size, srva = struct.unpack_from("<III", data, rva + i * 12)
            streams[typ] = (srva, size)
        info = DumpInfo()
        mods: list[tuple[int, int, str]] = []
        if _MODULE_LIST in streams:
            r, _ = streams[_MODULE_LIST]
            n = _u32(data, r)
            for i in range(min(n, 2000)):
                o = r + 4 + i * _MODULE_SIZE
                base, size = struct.unpack_from("<QI", data, o)
                name = _string(data, _u32(data, o + 20)).replace("/", "\\").split("\\")[-1]
                mods.append((base, size, name))

        def where(addr: int) -> tuple[str, int]:
            for base, size, name in mods:
                if base <= addr < base + size:
                    return name, addr - base
            return "", 0

        if _EXCEPTION not in streams:
            return info
        r, _ = streams[_EXCEPTION]
        code, _flags, _rec, addr = struct.unpack_from("<IIQQ", data, r + 8)
        info.code = code
        info.fault_module, info.fault_offset = where(addr)
        ctx_size, ctx_rva = struct.unpack_from("<II", data, r + 8 + 152)
        if ctx_size < 0x100 or ctx_rva + 0x100 > len(data):
            return info
        rsp = _u64(data, ctx_rva + 0x98)
        rip = _u64(data, ctx_rva + 0xF8)
        if not info.fault_module:
            info.fault_module, info.fault_offset = where(rip)

        memory: list[tuple[int, int, int]] = []
        if _MEMORY64_LIST in streams:
            r9, _ = streams[_MEMORY64_LIST]
            nr, off = struct.unpack_from("<QQ", data, r9)
            for i in range(min(nr, 100000)):
                start, sz = struct.unpack_from("<QQ", data, r9 + 16 + i * 16)
                memory.append((start, sz, off))
                off += sz
        if _MEMORY_LIST in streams:
            r5, _ = streams[_MEMORY_LIST]
            nr = _u32(data, r5)
            for i in range(min(nr, 100000)):
                start, sz, loc = struct.unpack_from("<QII", data, r5 + 4 + i * 16)
                memory.append((start, sz, loc))
        seen: list[str] = []
        for start, sz, off in memory:
            if not start <= rsp < start + sz:
                continue
            length = min(stack_bytes, start + sz - rsp)
            base_off = off + (rsp - start)
            for k in range(0, length - 7, 8):
                if base_off + k + 8 > len(data):
                    break
                name = where(_u64(data, base_off + k))[0]
                if name and name not in seen:
                    seen.append(name)
            break
        info.stack_modules = seen
        return info
    except (struct.error, IndexError, ValueError):
        return None


def parse_file(path: Path) -> DumpInfo | None:
    try:
        return parse(path.read_bytes())
    except OSError:
        return None
