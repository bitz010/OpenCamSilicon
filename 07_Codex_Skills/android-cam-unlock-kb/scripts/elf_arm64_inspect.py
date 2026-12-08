#!/usr/bin/env python3
"""Self-contained ELF64 + ARM64 inspector/disassembler (v3 Astra-hardened).

Guarantees:
- Rejects non-AArch64 binaries, unmapped/non-executable disassembly ranges, truncated decoding,
  and ambiguous symbol substring matches.
- Clearly labels post-filesz zero bytes as `trailingFileZeroPad` (NOT proven executable/mapped slack).
- Handles relocatable kernel objects (.ko, e_type==1 without PT_LOAD) with explicit section diagnostics.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import struct
import sys


ET_REL = 1
EM_AARCH64 = 183
PT_LOAD = 1
PF_X, PF_W, PF_R = 1, 2, 4


def parse_elf64(blob: bytes) -> dict:
    if len(blob) < 64 or blob[:4] != b"\x7fELF" or blob[4] != 2 or blob[5] != 1:
        raise ValueError("Expected little-endian 64-bit ELF binary")
    (
        e_type, e_machine, _e_ver, e_entry, e_phoff, e_shoff, _e_flags,
        _e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx,
    ) = struct.unpack_from("<HHIQQQIHHHHHH", blob, 16)

    phdrs = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        if off + 56 > len(blob):
            raise ValueError(f"Program header {i} extends past EOF")
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from("<IIQQQQQQ", blob, off)
        phdrs.append({
            "index": i, "type": p_type, "flags": p_flags, "offset": p_offset,
            "vaddr": p_vaddr, "filesz": p_filesz, "memsz": p_memsz, "align": p_align,
        })

    shdrs = []
    shstr_off = 0
    if e_shoff and e_shnum:
        if e_shstrndx >= e_shnum:
            raise ValueError("Invalid section header string table index")
        s_off = e_shoff + e_shstrndx * e_shentsize
        shstr_off = struct.unpack_from("<Q", blob, s_off + 24)[0]
        for i in range(e_shnum):
            off = e_shoff + i * e_shentsize
            if off + 64 > len(blob):
                raise ValueError(f"Section header {i} extends past EOF")
            sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize = struct.unpack_from(
                "<IIQQQQIIQQ", blob, off
            )
            end = blob.find(b"\0", shstr_off + sh_name)
            name = blob[shstr_off + sh_name : end].decode("ascii", errors="replace") if end > 0 else ""
            shdrs.append({
                "index": i, "name": name, "type": sh_type, "flags": sh_flags,
                "addr": sh_addr, "offset": sh_offset, "size": sh_size,
                "link": sh_link, "info": sh_info, "entsize": sh_entsize,
            })

    def find_load_seg(va: int, size: int = 1) -> dict | None:
        for p in phdrs:
            if p["type"] == PT_LOAD and p["vaddr"] <= va and va + size <= p["vaddr"] + p["filesz"]:
                return p
        return None

    def va_to_off(va: int, size: int = 1) -> int | None:
        seg = find_load_seg(va, size)
        return (seg["offset"] + (va - seg["vaddr"])) if seg else None

    symbols = []
    for sec in shdrs:
        if sec["name"] in (".dynsym", ".symtab") and sec["entsize"] >= 24 and sec["link"] < len(shdrs):
            strtab = shdrs[sec["link"]]
            s_base = strtab["offset"]
            for pos in range(sec["offset"], sec["offset"] + sec["size"], sec["entsize"]):
                st_name, st_info, _st_other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", blob, pos)
                if st_value == 0 and e_type != ET_REL:
                    continue
                end = blob.find(b"\0", s_base + st_name)
                name = blob[s_base + st_name : end].decode("ascii", errors="replace") if end > 0 else ""
                if not name:
                    continue
                if e_type == ET_REL and 0 < st_shndx < len(shdrs):
                    fo = shdrs[st_shndx]["offset"] + st_value
                else:
                    fo = va_to_off(st_value, 1)
                symbols.append({
                    "table": sec["name"], "name": name, "vaddr": st_value,
                    "fileOffset": fo, "size": st_size, "shndx": st_shndx,
                    "bind": st_info >> 4, "type": st_info & 0xF,
                })

    return {
        "type": e_type, "machine": e_machine, "entry": e_entry,
        "phdrs": phdrs, "shdrs": shdrs, "symbols": symbols,
        "find_load_seg": find_load_seg, "va_to_off": va_to_off,
    }


def fmt_flags(f: int) -> str:
    return ("R" if f & PF_R else "-") + ("W" if f & PF_W else "-") + ("X" if f & PF_X else "-")


def print_summary(elf: dict, blob: bytes) -> None:
    arch = "AArch64" if elf["machine"] == EM_AARCH64 else f"UNSUPPORTED(0x{elf['machine']:X})"
    kind = "ET_REL (.ko relocatable)" if elf["type"] == ET_REL else f"e_type={elf['type']}"
    print(f"ELF64 {kind} machine={arch} size={len(blob):,} B")
    loads = [p for p in elf["phdrs"] if p["type"] == PT_LOAD]
    if loads:
        print("\nPT_LOAD Segments (NOTE: trailingFileZeroPad is AFTER filesz; verify mapped memsz & adjacent sections before patching!):")
        for p in loads:
            end_off = p["offset"] + p["filesz"]
            page_end = (end_off + 0xFFF) & ~0xFFF
            tail = blob[end_off : min(page_end, len(blob))]
            zero_pad = len(tail) if tail and all(b == 0 for b in tail) else 0
            print(f"  LOAD[{p['index']}] {fmt_flags(p['flags'])} off=0x{p['offset']:06X} va=0x{p['vaddr']:06X} "
                  f"filesz=0x{p['filesz']:06X} memsz=0x{p['memsz']:06X} end=0x{end_off:06X} trailingFileZeroPad={zero_pad} B")
    else:
        print("\nNo PT_LOAD segments (relocatable object / .ko) — use section offsets below.")
    print("\nKey Sections:")
    for s in elf["shdrs"]:
        if s["name"] and s["size"]:
            print(f"  {s['name']:<24} addr=0x{s['addr']:06X} off=0x{s['offset']:06X} size=0x{s['size']:06X}")


def disassemble(elf: dict, blob: bytes, spec: str) -> None:
    if elf["machine"] != EM_AARCH64:
        raise ValueError(f"Refusing ARM64 disassembly on non-AArch64 ELF (e_machine=0x{elf['machine']:X})")
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    except ImportError:
        raise RuntimeError("Python 'capstone' package is required for --disasm")

    if elf["type"] == ET_REL and not spec.startswith("file:"):
        raise ValueError("Relocatable .ko has no PT_LOAD VAs; pass --disasm file:0xOFFSET:LEN from section table")

    if spec.startswith("file:"):
        _, off_s, len_s = spec.split(":", 2)
        off, size = int(off_s, 0), int(len_s, 0)
        if off < 0 or size <= 0 or off + size > len(blob):
            raise ValueError(f"File range 0x{off:X}+{size} out of bounds")
        va = off
        for seg in elf.get("load_segments") or []:
            if seg["offset"] <= off and (off + size) <= (seg["offset"] + seg["filesz"]):
                va = seg["vaddr"] + (off - seg["offset"])
                break
    elif ":" in spec:
        addr_s, len_s = spec.split(":", 1)
        va, size = int(addr_s, 0), int(len_s, 0)
        seg = elf["find_load_seg"](va, size)
        if seg is None:
            raise ValueError(f"Range 0x{va:X}..0x{va+size:X} is not fully inside a single PT_LOAD segment")
        if not (seg["flags"] & PF_X):
            raise ValueError(f"Range 0x{va:X} lies in non-executable PT_LOAD[{seg['index']}] ({fmt_flags(seg['flags'])})")
        off = seg["offset"] + (va - seg["vaddr"])
    else:
        exact = [s for s in elf["symbols"] if s["name"] == spec]
        matches = exact if exact else [s for s in elf["symbols"] if spec in s["name"]]
        if not matches:
            raise ValueError(f"Symbol {spec!r} not found")
        if len(matches) > 1 and not exact:
            names = ", ".join(m["name"] for m in matches[:8])
            raise ValueError(f"Ambiguous symbol filter {spec!r} matched {len(matches)} symbols ({names}); pass exact name or 0xVA:LEN")
        sym = matches[0]
        va = sym["vaddr"]
        size = sym["size"] if sym["size"] > 0 else 256
        seg = elf["find_load_seg"](va, size)
        if seg is None or not (seg["flags"] & PF_X):
            raise ValueError(f"Symbol {sym['name']} @ 0x{va:X} (size={size}) is not inside an executable PT_LOAD segment")
        off = seg["offset"] + (va - seg["vaddr"])
        print(f"# Symbol {sym['name']} @ VA 0x{va:X} (size={sym['size']})")

    if size % 4 != 0:
        raise ValueError(f"ARM64 disassembly length {size} must be a multiple of 4 bytes")
    if off < 0 or off + size > len(blob):
        raise ValueError(f"Mapped range 0x{off:X}+0x{size:X} extends beyond EOF ({len(blob)} bytes)")
    code = blob[off : off + size]
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    decoded_bytes = 0
    for ins in md.disasm(code, va):
        print(f"  0x{ins.address:06X}:  {ins.bytes.hex():<10}  {ins.mnemonic:<8} {ins.op_str}")
        decoded_bytes += len(ins.bytes)
    if decoded_bytes != len(code):
        raise ValueError(f"Incomplete ARM64 decode: decoded {decoded_bytes}/{len(code)} bytes (invalid instruction or data inside range)")


def hexdump(elf: dict, blob: bytes, spec: str) -> None:
    parts = spec.split(":")
    if parts[0] == "file":
        off, size = int(parts[1], 0), int(parts[2], 0)
        if off < 0 or size <= 0 or off + size > len(blob):
            raise ValueError("File hexdump range out of bounds")
        base_label = off
    else:
        va, size = int(parts[0], 0), int(parts[1], 0)
        off = elf["va_to_off"](va, size)
        if off is None:
            raise ValueError(f"VA range 0x{va:X}+{size} is not mapped within a single PT_LOAD segment")
        base_label = va
    chunk = blob[off : off + size]
    for i in range(0, len(chunk), 16):
        row = chunk[i : i + 16]
        hex_part = " ".join(f"{b:02X}" for b in row)
        asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        print(f"  0x{base_label + i:06X}: {hex_part:<47}  |{asc_part}|")


def search_strings(blob: bytes, pattern: str, limit: int) -> None:
    rx = re.compile(pattern, re.IGNORECASE)
    found = 0
    for m in re.finditer(rb"[\x20-\x7e]{4,}", blob):
        s = m.group(0).decode("ascii", errors="ignore")
        if rx.search(s):
            print(f"  0x{m.start():06X}: {s}")
            found += 1
            if found >= limit:
                print(f"  ... (truncated at {limit} matches)")
                break


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("elf", type=Path, help="Path to ELF64 .so or .ko binary")
    ap.add_argument("--summary", action="store_true", help="Print PT_LOAD segments, sections & trailing file zero padding")
    ap.add_argument("--symbols", nargs="?", const="", help="List dynamic/static symbols (optional substring filter)")
    ap.add_argument("--strings", help="Regex search over printable ASCII strings")
    ap.add_argument("--limit", type=int, default=80, help="Max string/symbol matches")
    ap.add_argument("--disasm", help="Disassemble ARM64 exact symbol name, 0xVA:LEN, or file:0xOFF:LEN")
    ap.add_argument("--hexdump", help="Hexdump 0xVA:LEN or file:0xOFF:LEN")
    args = ap.parse_args()

    try:
        blob = args.elf.read_bytes()
        elf = parse_elf64(blob)
        if args.summary or not any([args.symbols is not None, args.strings, args.disasm, args.hexdump]):
            print_summary(elf, blob)
        if args.symbols is not None:
            flt = args.symbols.lower()
            shown = 0
            for s in elf["symbols"]:
                if not flt or flt in s["name"].lower():
                    fo = f"0x{s['fileOffset']:06X}" if s["fileOffset"] is not None else "-"
                    print(f"  {s['table']:<8} va=0x{s['vaddr']:06X} off={fo} sz=0x{s['size']:04X} {s['name']}")
                    shown += 1
                    if shown >= args.limit:
                        break
        if args.strings:
            search_strings(blob, args.strings, args.limit)
        if args.disasm:
            disassemble(elf, blob, args.disasm)
        if args.hexdump:
            hexdump(elf, blob, args.hexdump)
    except (OSError, ValueError, RuntimeError, struct.error) as exc:
        print(f"elf_arm64_inspect: ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
