#!/usr/bin/env python3
"""Run the v4 lifecycle against relocated PD2242 imgsensor.ko data in WSL."""

import argparse
import pathlib
import re
import struct
import subprocess
import tempfile


def fixture(path, work):
    elf = path.read_bytes()
    assert elf[:6] == b"\x7fELF\x02\x01"
    assert struct.unpack_from("<HH", elf, 16) == (1, 183)
    shoff = struct.unpack_from("<Q", elf, 40)[0]
    stride, count, names = struct.unpack_from("<HHH", elf, 58)
    sections = [struct.unpack_from("<IIQQQQIIQQ", elf, shoff + i * stride)
                for i in range(count)]

    def data(i):
        off, size = sections[i][4:6]
        return elf[off:off + size]

    def string(blob, offset):
        return blob[offset:blob.index(0, offset)].decode()

    indices = {string(data(names), sh[0]): i for i, sh in enumerate(sections)}
    symtab = indices[".symtab"]
    strings = data(sections[symtab][6])
    symbols = list(struct.iter_unpack("<IBBHQQ", data(symtab)))
    mapped = {indices[name]: i for i, name in enumerate((".data", ".rodata", ".text"))}
    lines = ["static const char *stock_paths[] = {"]
    for section, slot in mapped.items():
        dest = work / f"section-{slot}"
        dest.write_bytes(data(section))
        lines.append(f'    "{dest}",')
    lines += ["};", "static const struct relocation relocations[] = {"]
    for i, sh in enumerate(sections):
        if sh[1] != 4 or sh[7] not in mapped or mapped[sh[7]] == 2:
            continue
        for off, info, addend in struct.iter_unpack("<QQq", data(i)):
            _, _, _, target, value, _ = symbols[info >> 32]
            if info & 0xffffffff == 257 and target in mapped:  # R_AARCH64_ABS64
                lines.append(f"    {{ {mapped[sh[7]]}, {off}, {mapped[target]}, {value + addend} }},")
    lines += ["};", "static const struct symbol symbols[] = {"]
    for name, _, _, section, value, _ in symbols:
        if not name or section not in mapped:
            continue
        name = string(strings, name)
        if re.fullmatch(r".*pd2242_(mipi_raw_entry|preview_setting|sensortableinfo)|imgsensor_i2c_driver", name):
            lines.append(f'    {{ "{name}", {mapped[section]}, {value} }},')
    lines += ["};", ""]
    (work / "stock.h").write_text("\n".join(lines), encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("imgsensor", type=pathlib.Path)
    args = parser.parse_args()
    here = pathlib.Path(__file__).resolve().parent
    source = (here.parent / "x90_dcg_helper_v4.c").read_text(encoding="ascii")
    stock_asm = subprocess.check_output(
        ["llvm-objdump", "-dr", "--no-show-raw-insn", str(args.imgsensor)], text=True)
    for instruction in (
        r"114c4:.*udiv\s+w12, w12, w20", r"114d0:.*udiv\s+w10, w12, w10",
        r"114d8:.*udiv\s+w10, w10, w11", r"114dc:.*mul\s+w10, w10, w11",
        r"10cfc:.*udiv\s+w10, w10, w20", r"3640:.*udiv\s+x9, x9, x8",
        r"14a64:.*mul\s+w9, w9, w10", r"17e18:.*udiv\s+x8, x9, x8",
    ):
        assert re.search(instruction, stock_asm), instruction
    assert not re.search(r"#0x34[23]\b", stock_asm)
    # Host substitution is limited to architecture barriers and pointer-range guards.
    source = source.replace('volatile("dmb ish"', 'volatile(""')
    source = source.replace('volatile("yield")', 'volatile("pause")')
    source = source.replace("0xffff000000000000ULL", "0x10000ULL")
    with tempfile.TemporaryDirectory(prefix="verify-v4-") as directory:
        work = pathlib.Path(directory)
        fixture(args.imgsensor, work)
        (work / "helper.c").write_text(source, encoding="ascii")
        executable = work / "verify"
        subprocess.run(["clang-18", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", str(work), str(here / "verify_v4_stock.c"),
                        "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)


if __name__ == "__main__":
    main()
