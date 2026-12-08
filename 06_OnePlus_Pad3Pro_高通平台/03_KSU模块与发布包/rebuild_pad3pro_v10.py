#!/usr/bin/env python3
"""Build the Pad 3 Pro camera module from the pinned stock snapshot."""

import argparse
import configparser
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory, gettempdir
import time
import zipfile


HERE = Path(__file__).resolve().parent
SCRATCH = Path(os.environ.get("PAD3PRO_TMP") or (Path(gettempdir()) / "pad3pro_tmp"))
STOCK = HERE.parent / "01_\u56fa\u4ef6\u4e0e\u4f20\u611f\u5668\u5feb\u7167" / "pulled"
ARCHIVE = "pad3pro_cam_oc-v1.1.zip"
MAIN_BIN = "com.qti.sensormodule.icelandmain.bin"
FRONT_BIN = "com.qti.sensormodule.icelandfront.bin"
MAIN_SO = "com.qti.sensor.icelandmain.so"
FRONT_SO = "com.qti.sensor.icelandfront.so"
INI = "CameraHWConfiguration.config"
STOCK_SHA = {
    MAIN_BIN: "a94533c4ebf7cf213c432520719e0437d1a93b65ff4e102aad63c3118cd077fc",
    FRONT_BIN: "7d081442cc73d13c099522d94322e21792e5d0b94143386cb2ecfaa0a93e78a2",
    MAIN_SO: "47e9a8e046a23c3d1136ba8120dd9147ac657f4861a7eb2437661b47059a5bd0",
    INI: "bcb495f98c893779fff3f34fd0cca72ed5a646c84c9b0892fad223755665e189",
}
FRONT_PATCH_SHA = "fb1dce78438ac42f3f0a6177b23ba2a431cf46df37de4b052df3c834dc1321bd"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unpack(fmt, data, offset):
    return struct.unpack_from("<" + fmt, data, offset)


def put(data, offset, fmt, *values):
    struct.pack_into("<" + fmt, data, offset, *values)


def u32(data, offset):
    return unpack("I", data, offset)[0]


@lru_cache(maxsize=1)
def crc_table():
    values = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ (0x42F0E1EBA9EA3693 if value & 1 else 0)
        values.append(value)
    return tuple(values)


def crc64(body):
    mask = (1 << 64) - 1
    value, table = mask, crc_table()
    for byte in body + struct.pack("<I", len(body)):
        value = (value >> 8) ^ table[(value ^ byte) & 255]
    return value ^ mask


@dataclass(frozen=True)
class Sensor:
    name: str
    chip: int
    pll: tuple
    llp: int
    clock: int
    lines: int
    max_analog: float
    max_digital: float
    modes: tuple
    fixed_fps: tuple
    stock_crc: int


SENSORS = {
    MAIN_BIN: Sensor("icelandmain", 0xC658, (35, 32), 1250, 737280000, 4032000, 32.0, 2.0,
                     ((4160, 3120, 42.0, 3200), (2104, 1560, 84.0, 1600),
                      (1920, 1080, 120.0, 1120), (4160, 2336, 56.0, 2400)),
                     (42, 56, 84, 120), 0xAEB6BA4664DE7AFD),
    FRONT_BIN: Sensor("icelandfront", 0xD154, (16, 22), 1760, 528000000, 32700, 16.0, 4.0,
                      ((3264, 2448, 43.0, 2500), (1632, 1224, 87.272727, 1250),
                       (3264, 1840, 58.181818, 1875)),
                      (43, 58, 87), 0x8F899ED1DF6E2EA5),
}


class Chromatix:
    """Pinned v6 layout. Keep original symbol IDs and append modified register arrays."""

    def __init__(self, blob):
        self.blob = blob
        self.body = blob[:-8]
        self.crc = unpack("Q", blob, len(self.body))[0]
        check(blob.startswith(b"QTI Chromatix Header") and u32(blob, 0x1C) == len(self.body)
              and unpack("HHI", blob, 0x20) == (6, 0, 0)
              and blob[0x28:].startswith(b"Parameter Parser V6.0.6"), "unexpected CamX v6 header")
        check(self.crc == crc64(self.body), "v6 CRC64 mismatch")
        self.directory, count = unpack("II", blob, 0xA0)
        check(count == 4 and 0xA8 <= self.directory <= len(self.body) - 48,
              "invalid CamX section directory")
        self.sections = {}
        end = self.directory + 48
        for slot in range(self.directory, end, 12):
            kind, start, size = unpack("III", blob, slot)
            check(kind not in self.sections and end <= start <= start + size <= len(self.body),
                  "invalid CamX section bounds")
            self.sections[kind] = (start, size, slot)
        check(set(self.sections) == {0, 1, 2, 3}, "unexpected CamX section types")
        for start, size, _ in sorted(self.sections.values()):
            check(end <= start, "overlapping CamX sections")
            end = start + size
        self.data = bytearray(self.section(1))
        self.symbols = list(struct.iter_unpack("<III", self.section(3)))
        for start, size, alias in self.symbols:
            check(start + size <= len(self.data) and alias < len(self.symbols)
                  and self.symbols[alias][:2] == (start, size), "invalid CamX symbol/alias")
        self.empty = next(i for i, (_, size, alias) in enumerate(self.symbols) if size == 0 and i == alias)
        self.modules = {}
        for key, _, _, _, start, size, _ in struct.iter_unpack("<Q6I", self.section(0)):
            check(start + size <= len(self.data) and key not in self.modules, "invalid CamX module")
            self.modules[key] = (start, size)
        self.driver, size = self.modules[0xA6256B090AD345A1]
        check(size == 788 and u32(self.data, self.driver) == 784, "unexpected sensor driver layout")

    def section(self, kind):
        start, size, _ = self.sections[kind]
        return self.body[start:start + size]

    def symbol(self, index):
        check(0 <= index < len(self.symbols), "CamX symbol ID out of bounds")
        start, size, _ = self.symbols[index]
        return start, size

    def push(self, data):
        index = len(self.symbols)
        self.symbols.append((len(self.data), len(data), index))
        self.data.extend(data)
        return index

    def counted(self, offset, stride):
        count, index = unpack("II", self.data, offset)
        start, size = self.symbol(index)
        check(size == stride * count, "CamX counted array size mismatch")
        return range(start, start + size, stride)

    def layout(self, sensor):
        data, driver = self.data, self.driver
        name, size = self.symbol(u32(data, driver + 0x1C))
        check(data[name:name + size].rstrip(b"\0") == sensor.name.encode()
              and u32(data, driver + 0x50) == sensor.chip, "sensor identity mismatch")
        init, = self.counted(driver + 0x258, 24)
        descriptor, size = self.symbol(u32(data, init + 0x14))
        check(size >= 12, "invalid initSettings descriptor")
        resolution, size = self.symbol(u32(data, driver + 0x170))
        check(size == 20, "invalid ResolutionData descriptor")
        modes = tuple(self.counted(resolution + 0x0C, 460))
        check(len(modes) == len(sensor.modes), "wrong resolution mode count")
        for index, (mode, spec) in enumerate(zip(modes, sensor.modes)):
            stream = next(iter(self.counted(mode + 0x28, 89)))
            check(u32(data, mode + 0x1C) == index and unpack("II", data, stream + 0x19) == spec[:2],
                  "resolution mode geometry mismatch")
        return descriptor + 4, modes

    def registers(self, owner):
        records = []
        for offset in self.counted(owner, 60):
            fields = unpack("15I", self.data, offset)
            start, size = self.symbol(fields[9])
            check(fields[0] == 56 and size == fields[8] * 4, "bad CamX register record")
            records.append((fields, bytes(self.data[start:start + size])))
        return records

    def update_registers(self, owner, changes, insert=False):
        records = self.registers(owner)
        fields = [list(record) for record, _ in records]
        for address, value in changes.items():
            matches = [record for record in fields if record[7] == address]
            if not matches:
                check(insert, f"stock register {address:#x} is missing")
                empty = self.empty
                fields.append([56, 0, empty, 0, empty, 0, empty, address, 1, empty, 2, 1, 0, 1, empty])
                matches = fields[-1:]
            record = matches[-1]
            check(record[8] == 1 and record[10:12] == [2, 1] and record[13] == 1,
                  f"unexpected I2C operation at {address:#x}")
            record[9] = self.push(struct.pack("<I", value))
        table = self.push(b"".join(struct.pack("<15I", *row) for row in fields))
        put(self.data, owner, "II", len(fields), table)

    def rebuild(self):
        symtab = b"".join(struct.pack("<III", *symbol) for symbol in self.symbols)
        replacements = {1: self.data, 3: symtab}
        body = bytearray()
        cursor = 0
        for kind, (start, size, slot) in sorted(self.sections.items(), key=lambda item: item[1]):
            body.extend(self.body[cursor:start])
            payload = replacements.get(kind, self.section(kind))
            put(body, slot, "III", kind, len(body), len(payload))
            body.extend(payload)
            cursor = start + size
        body.extend(self.body[cursor:])
        put(body, 0x1C, "I", len(body))
        return bytes(body) + struct.pack("<Q", crc64(body))


def frame_registers(fll):
    return {0x320E: fll >> 8, 0x320F: fll & 255}


def patch_bin(blob, sensor):
    binary = Chromatix(blob)
    check(binary.crc == sensor.stock_crc, f"{sensor.name}: unexpected stock CRC vector")
    init, modes = binary.layout(sensor)
    binary.update_registers(init, dict(zip((0x37FA, 0x36EA), sensor.pll)))
    put(binary.data, binary.driver + 0x178, "dd", sensor.max_analog, sensor.max_digital)
    put(binary.data, binary.driver + 0x19C, "I", sensor.lines)
    for mode, (_, _, fps, fll) in zip(modes, sensor.modes):
        put(binary.data, mode + 0x40, "II", sensor.llp, fll)
        put(binary.data, mode + 0x50, "I", sensor.clock)
        put(binary.data, mode + 0x5C, "d", fps)
        put(binary.data, mode + 0x88, "I", 0)
        binary.update_registers(mode + 0x9C, frame_registers(fll), insert=True)
    return binary.rebuild()


def verify_bin(stock, patched, sensor):
    old, new = Chromatix(stock), Chromatix(patched)
    init, modes = new.layout(sensor)
    old_init, old_modes = old.layout(sensor)
    check(old_init == init and old_modes == modes and old.modules == new.modules
          and old.section(0) == new.section(0) and old.section(2) == new.section(2)
          and old.symbols == new.symbols[:len(old.symbols)], "unexpected CamX relocation")
    analog, digital = unpack("dd", new.data, new.driver + 0x178)
    check((analog, digital, analog * digital, u32(new.data, new.driver + 0x19C)) ==
          (sensor.max_analog, sensor.max_digital, 64.0, sensor.lines), "incorrect AE limits")
    allowed = [(new.driver + 0x178, 16), (new.driver + 0x19C, 4), (init, 8)]

    def verify_registers(owner, changes):
        def semantic(records):
            return [(fields[:9] + fields[10:], values) for fields, values in records]

        before, after = semantic(old.registers(owner)), semantic(new.registers(owner))
        active = {fields[7]: values for fields, values in after}
        check(all(active.get(addr) == struct.pack("<I", value) for addr, value in changes.items()),
              "register value readback mismatch")
        expected = list(before)
        for addr, value in changes.items():
            indices = [i for i, (fields, _) in enumerate(before) if fields[7] == addr]
            encoded = struct.pack("<I", value)
            if indices:
                idx = indices[-1]
                expected[idx] = (before[idx][0], encoded)
            else:
                z = old.empty
                expected.append(((56, 0, z, 0, z, 0, z, addr, 1, 2, 1, 0, 1, z), encoded))
        check(after == expected, "unrelated I2C records changed")

    verify_registers(init, dict(zip((0x37FA, 0x36EA), sensor.pll)))
    for mode, (_, _, fps, fll) in zip(modes, sensor.modes):
        check(unpack("II", new.data, mode + 0x40) == (sensor.llp, fll)
              and u32(new.data, mode + 0x50) == sensor.clock
              and unpack("d", new.data, mode + 0x5C)[0] == fps
              and u32(new.data, mode + 0x88) == 0, "mode metadata mismatch")
        allowed.extend((mode + offset, size) for offset, size in ((0x40, 8), (0x50, 4), (0x5C, 8), (0x88, 4)))
        allowed.append((mode + 0x9C, 8))
        verify_registers(mode + 0x9C, frame_registers(fll))
    for start, size in allowed:
        old.data[start:start + size] = new.data[start:start + size]
    check(old.data == new.data[:len(old.data)], "unrelated CamX data changed")
    print(f"{sensor.name}: CRC64 {old.crc:016X} -> {new.crc:016X}, PLL/AE/{len(modes)} modes PASS")


class Elf:
    def __init__(self, blob):
        check(blob[:6] == b"\x7fELF\x02\x01" and unpack("HH", blob, 16) == (3, 183),
              "expected AArch64 ET_DYN")
        self.blob = blob
        ph, sh = unpack("QQ", blob, 32)
        phsize, phnum, shsize, shnum = unpack("4H", blob, 54)
        check(phsize == 56 and shsize == 64 and shnum > 0, "invalid ELF tables")
        self.loads = {}
        self.occupied = [(0, 64), (ph, ph + phsize * phnum), (sh, sh + shsize * shnum)]
        self.allocated = []
        for pos in range(ph, ph + phnum * 56, 56):
            kind, flags, start, va, _, filesz, memsz, align = unpack("II6Q", blob, pos)
            if kind == 1:
                check(filesz <= memsz and start + filesz <= len(blob)
                      and start % align == va % align, "invalid PT_LOAD")
                self.loads[pos] = (flags, start, va, filesz, memsz, align)
            elif filesz:
                self.occupied.append((start, start + filesz))
        for pos in range(sh, sh + shnum * 64, 64):
            _, kind, flags, va, start, size = unpack("II4Q", blob, pos)
            if size and kind != 8:
                self.occupied.append((start, start + size))
            if size and flags & 2:
                self.allocated.append((va, va + size))

    def offset(self, va, size, flags=None):
        matches = [start + va - base for access, start, base, filesz, _, _ in self.loads.values()
                   if (flags is None or flags == access) and base <= va and va + size <= base + filesz]
        check(len(matches) == 1, f"{va:#x}: no unique file-backed ELF mapping")
        return matches[0]

    def clean_padding(self, start, va, size):
        return (not any(start < hi and lo < start + size for lo, hi in self.occupied)
                and not any(va < hi and lo < va + size for lo, hi in self.allocated))

    def rear_cave(self, size):
        header, = (pos for pos, (flags, *_) in self.loads.items() if flags == 4)
        _, start, va, filesz, memsz, align = self.loads[header]
        check(filesz == memsz, "rear read-only segment has a zero-fill tail")
        for delta in range((-va) % 8, filesz - size + 1, 8):
            if (self.clean_padding(start + delta, va + delta, size)
                    and self.blob[start + delta:start + delta + size] == bytes(size)):
                return start + delta, va + delta, None
        # The stock segment and the next segment are separated by page padding.
        # Extend the empty byte range in both sizes so the cave is file backed.
        delta = ((va + filesz + 7) & ~7) - va
        end = delta + size
        next_boundary = ((va + filesz + align - 1) // align) * align
        check(start + end <= len(self.blob) and va + end <= next_boundary
              and all(start + end <= other or other + length <= start or length == 0
                      for pos, (_, other, _, length, _, _) in self.loads.items() if pos != header)
              and all(va + end <= base or base + length <= va
                      for pos, (_, _, base, _, length, _) in self.loads.items() if pos != header)
              and self.clean_padding(start + filesz, va + filesz, end - filesz)
              and self.blob[start + filesz:start + end] == bytes(end - filesz),
              "rear ELF has no safe 48-byte table padding")
        return start + delta, va + delta, (header + 32, end)


FRONT_LITERAL = 0x14CC
COARSE = ((1024, 0x00), (2048, 0x08), (4096, 0x09), (8192, 0x0B), (16384, 0x0F), (32768, 0x1F))
COARSE_BYTES = b"".join(struct.pack("<II", *entry) for entry in COARSE)


def signed(value, bits):
    return (value ^ (1 << (bits - 1))) - (1 << (bits - 1))


def adr_word(pc, target, register):
    delta = target - pc
    check(-(1 << 20) <= delta < (1 << 20), "ADR target out of range")
    return 0x10000000 | (delta & 3) << 29 | ((delta >> 2) & 0x7FFFF) << 5 | register


def ldr_float_word(pc, target, register):
    delta = target - pc
    check(delta % 4 == 0 and -(1 << 20) <= delta < (1 << 20), "LDR literal target out of range")
    return 0x1C000000 | ((delta >> 2) & 0x7FFFF) << 5 | register


def exposure_edits(literal):
    return {
        0x5BC8: (0x1E261002, ldr_float_word(0x5BC8, literal, 2), ("ldr_s_lit", 2, literal)),
        0x5BD4: (0x1E661002, 0x1E22C042, ("fcvt_d", 2, 2)),
        0x5BF0: (0x52880008, 0x52900008, ("mov_w", 8, 32768)),
        0x5BF4: (0x1E261004, ldr_float_word(0x5BF4, literal, 4), ("ldr_s_lit", 4, literal)),
        0x5C00: (0x7140107F, 0x7140207F, ("cmp_w_imm", 3, 32768)),
    }


def rear_fill_edits(table):
    return {
        0x5F0C: (0x52800097, 0x528000B7, ("mov_w", 23, 5)),
        0x5F24: (0x10FDE0AA, adr_word(0x5F24, table, 10), ("adr", 10, table)),
        0x5F58: (0x710012FF, 0x710016FF, ("cmp_w_imm", 23, 5)),
    }


def patch_elf(blob, front):
    elf = Elf(blob)
    result = bytearray(blob)
    padding = FRONT_LITERAL
    literal_offset = elf.offset(padding, 4, 4)
    check(elf.clean_padding(literal_offset, padding, 4) and blob[literal_offset:literal_offset + 4] == bytes(4),
          "32x float literal is not in zero ELF padding")
    put(result, literal_offset, "f", 32.0)
    edits = exposure_edits(padding)
    table = 0x1B30
    extension = None
    if not front:
        offset, table, extension = elf.rear_cave(len(COARSE_BYTES))
        if extension:
            put(result, extension[0], "QQ", extension[1], extension[1])
        result[offset:offset + len(COARSE_BYTES)] = COARSE_BYTES
        edits.update(rear_fill_edits(table))
    for pc, (old, new, _) in edits.items():
        offset = elf.offset(pc, 4, 5)
        check(u32(blob, offset) == old, f"stock opcode mismatch at {pc:#x}")
        put(result, offset, "I", new)
    return bytes(result), edits, table, extension


def decode(word, pc):
    """Decode the patched words and the A64 gain data paths exercised below."""
    rd, rn, rm = word & 31, word >> 5 & 31, word >> 16 & 31
    fixed = word & 0xFFFFFC00
    if word & 0xFF000000 == 0x1C000000:
        return "ldr_s_lit", rd, pc + signed(word >> 5 & 0x7FFFF, 19) * 4
    if word & 0x9F000000 == 0x10000000:
        return "adr", rd, pc + signed((word >> 5 & 0x7FFFF) << 2 | (word >> 29 & 3), 21)
    if word & 0xFF800000 == 0x52800000:
        return "mov_w", rd, (word >> 5 & 0xFFFF) << ((word >> 21 & 3) * 16)
    if word & 0xFF80001F == 0x7100001F:
        return "cmp_w_imm", rn, (word >> 10 & 0xFFF) << ((word >> 22 & 1) * 12)
    if word & 0xFF80001F == 0x3100001F:
        return "cmn_w", rn, (word >> 10 & 0xFFF) << ((word >> 22 & 1) * 12)
    if word & 0xFF000000 == 0x54000000:
        return "b_cond", word & 15, pc + signed(word >> 5 & 0x7FFFF, 19) * 4
    if word & 0xFC000000 == 0x14000000:
        return "b", pc + signed(word & 0x3FFFFFF, 26) * 4
    if word & 0xFF000000 == 0x35000000:
        return "cbnz", rd, pc + signed(word >> 5 & 0x7FFFF, 19) * 4
    if word & 0xFF201FE0 == 0x1E201000:
        imm = word >> 13 & 255
        exponent = (-3 if imm & 64 else 1) + (imm >> 4 & 3)
        return "fmov", rd, (1 + (imm & 15) / 16) * 2 ** exponent * (-1 if imm & 128 else 1)
    conversions = {0x1E22C000: "fcvt_d", 0x1E624000: "fcvt_s",
                   0x1E230000: "ucvtf_s", 0x1E630000: "ucvtf_d", 0x1E790000: "fcvtzu"}
    if fixed in conversions:
        return conversions[fixed], rd, rn
    if word & 0xFFBFFC00 in (0x1E19D800, 0x1E03D800):
        return ("fcvtzu_scaled" if word & 0x00180000 else "ucvtf_scaled"), rd, rn, 64 - (word >> 10 & 63)
    top = word & 0xFFE0FC00
    if top in (0x1E201800, 0x1E200800, 0x1E602800, 0x1AC00800):
        return {0x1E201800: "fdiv", 0x1E200800: "fmul", 0x1E602800: "fadd",
                0x1AC00800: "udiv"}[top], rd, rn, rm
    if top == 0x1E202000 and rd == 0:
        return "fcmp", rn, rm
    if word & 0xFFE00C00 in (0x1E200C00, 0x1A800000):
        return ("fcsel" if word >> 24 == 0x1E else "csel"), rd, rn, rm, word >> 12 & 15
    if top == 0x6B000000 and rd == 31:
        return "cmp_w", rn, rm
    mem = {0xBD400000: ("ldr_s", 4), 0xBD000000: ("str_s", 4), 0xB9400000: ("ldr_w", 4),
           0xB9000000: ("str_w", 4), 0xF9400000: ("ldr_x", 8)}
    if word & 0xFFC00000 in mem:
        op, scale = mem[word & 0xFFC00000]
        return op, rd, rn, (word >> 10 & 0xFFF) * scale
    if word & 0xFFC00000 in (0x51000000, 0x71000000):
        return ("subs" if word & (1 << 29) else "sub"), rd, rn, word >> 10 & 0xFFF
    if word & 0xFFC00000 == 0x11000000:
        return "add_w", rd, rn, word >> 10 & 0xFFF
    if word & 0x7F800000 == 0x53000000:
        width = 64 if word >> 31 else 32
        return "ubfm", rd, rn, word >> 16 & 63, word >> 10 & 63, width
    if word & 0xFFFFFC00 == 0x92403C00:
        return "and_ffff", rd, rn
    if word & 0xFFE0FC00 in (0x8B204C00, 0x8B202000, 0x8B000C00):
        return {0x8B204C00: "add_uxtw3", 0x8B202000: "add_uxth", 0x8B000C00: "add_lsl3"}[top], rd, rn, rm
    if top in (0xB8606800, 0xB8206800):
        return ("ldr_w_reg" if word & (1 << 22) else "str_w_reg"), rd, rn, rm
    if top == 0x2A000000 and rn == 31:
        return "mov_w_reg", rd, rm
    if word == 0xD503201F:
        return ("nop",)
    if word & 0xFFE0001F == 0xD4200000:
        return ("brk",)
    raise ValueError(f"unsupported gain-path A64 instruction {word:08x} at {pc:#x}")


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


class GainMachine:
    """Execute the gain paths with a synthetic SensorExposureInfo and I2C array."""

    def __init__(self, elf):
        self.elf = elf
        self.x = [0] * 32
        self.f = [0.0] * 32
        self.mem = bytearray(0x1000)
        self.flags = (False, False, False, False)
        self.trace = set()

    def compare(self, left, right, floating=False, add=False):
        if floating:
            self.flags = (left < right, left == right, left >= right, False)
            return
        result = left + right if add else left - right
        carry = result >> 32 != 0 if add else result >= 0
        negative = bool(result & 0x80000000)
        sl, sr = signed(left, 32), signed(right, 32)
        sv = sl + sr if add else sl - sr
        self.flags = (negative, result & 0xFFFFFFFF == 0, carry, not -(1 << 31) <= sv < 1 << 31)

    def cond(self, code):
        n, z, c, v = self.flags
        return {0: z, 1: not z, 2: c, 3: not c, 4: n, 8: c and not z,
                12: not z and n == v, 13: z or n != v}[code]

    def run(self, pc, end, skip=()):
        for _ in range(200):
            if pc == end:
                return
            if pc in skip:
                pc += 4
                continue
            self.trace.add(pc)
            op, *args = decode(u32(self.elf.blob, self.elf.offset(pc, 4, 5)), pc)
            pc += 4
            x, f = self.x, self.f
            if op == "b":
                pc = args[0]
            elif op in ("b_cond", "cbnz"):
                a, target = args
                taken = self.cond(a) if op == "b_cond" else x[a] != 0
                if taken:
                    pc = target
            elif op == "nop":
                continue
            elif op == "brk":
                raise ValueError(f"gain path hit BRK at {pc - 4:#x}")
            elif op in ("mov_w", "adr", "fmov", "ldr_s_lit"):
                a, b = args
                if op == "ldr_s_lit":
                    f[a] = unpack("f", self.elf.blob, self.elf.offset(b, 4))[0]
                elif op == "fmov":
                    f[a] = b
                else:
                    x[a] = b
            elif op in ("cmp_w_imm", "cmp_w", "cmn_w", "fcmp"):
                a, b = args
                if op == "fcmp":
                    self.compare(f[a], f[b], floating=True)
                else:
                    self.compare(x[a], x[b] if op == "cmp_w" else b, add=op == "cmn_w")
            elif op in ("fcsel", "csel"):
                a, b, c, cond = args
                regs = f if op == "fcsel" else x
                regs[a] = regs[b if self.cond(cond) else c]
            elif op in ("fcvt_d", "fcvt_s", "ucvtf_s", "ucvtf_d", "fcvtzu", "mov_w_reg", "and_ffff"):
                a, b = args
                if op in ("fcvt_d", "fcvt_s"):
                    f[a] = float(f[b]) if op == "fcvt_d" else f32(f[b])
                elif op.startswith("ucvtf"):
                    f[a] = float(x[b]) if op == "ucvtf_d" else f32(x[b])
                elif op == "fcvtzu":
                    x[a] = int(f[b])
                else:
                    x[a] = x[b] & (0xFFFF if op == "and_ffff" else 0xFFFFFFFF)
            elif op in ("ucvtf_scaled", "fcvtzu_scaled"):
                a, b, shift = args
                if op == "ucvtf_scaled":
                    f[a] = x[b] / (1 << shift)
                else:
                    x[a] = int(f[b] * (1 << shift))
            elif op in ("fdiv", "fmul", "fadd", "udiv"):
                a, b, c = args
                if op == "udiv":
                    x[a] = x[b] // x[c]
                elif op == "fdiv":
                    f[a] = f32(f[b] / f[c])
                elif op == "fmul":
                    f[a] = f32(f[b] * f[c])
                else:
                    f[a] = f[b] + f[c]
            elif op == "ubfm":
                a, b, low, high, width = args
                if high >= low:
                    x[a] = (x[b] >> low) & ((1 << (high - low + 1)) - 1)
                else:
                    x[a] = (x[b] & ((1 << (high + 1)) - 1)) << (width - low)
            elif op in ("sub", "subs", "add_w", "add_uxtw3", "add_uxth", "add_lsl3"):
                a, b, c = args
                if op in ("sub", "subs"):
                    if op == "subs":
                        self.compare(x[b], c)
                    x[a] = (x[b] - c) & 0xFFFFFFFF
                elif op == "add_w":
                    x[a] = (x[b] + c) & 0xFFFFFFFF
                else:
                    mask, shift = {"add_uxtw3": (0xFFFFFFFF, 3), "add_uxth": (0xFFFF, 0),
                                   "add_lsl3": (0xFFFFFFFFFFFFFFFF, 3)}[op]
                    x[a] = x[b] + ((x[c] & mask) << shift)
            else:
                a, b, c = args
                addr = x[b] + (x[c] if op.endswith("_reg") else c)
                fmt = {"s": "f", "w": "I", "x": "Q"}[op[4]]
                regs = f if fmt == "f" else x
                if op.startswith("str"):
                    put(self.mem, addr, fmt, regs[a])
                elif addr < len(self.mem):
                    regs[a] = unpack(fmt, self.mem, addr)[0]
                else:
                    regs[a] = unpack(fmt, self.elf.blob, self.elf.offset(addr, 4, 4))[0]
                x[31] = 0
        raise ValueError("gain path did not terminate")


EXPECTED_GAIN = {
    1: (1.0, 1.0, 1.0, 0x00, 0x80),
    2: (2.0, 1.0, 1.0, 0x08, 0x80),
    4: (4.0, 1.0, 1.0, 0x09, 0x80),
    8: (8.0, 1.0, 1.0, 0x0B, 0x80),
    16: (16.0, 1.0, 1.0, 0x0F, 0x80),
    24: (24.0, 1.0, 1.0, 0x0F, 0xC0),
    32: (32.0, 1.0, 1.0, 0x1F, 0x80),
    64: (32.0, 1.0, 2.0, 0x1F, 0x80),
}


def verify_elf(stock, result, front):
    blob, edits, table, extension = result
    elf = Elf(blob)
    offset = elf.offset(table, len(COARSE_BYTES), 4)
    literal = elf.offset(FRONT_LITERAL, 4, 4)
    check(blob[offset:offset + len(COARSE_BYTES)] == COARSE_BYTES, "wrong coarse table")
    check(unpack("f", blob, literal) == (32.0,), "wrong exposure literal")
    allowed = [(literal, 4)]
    if front:
        check(sha256(blob).hexdigest() == FRONT_PATCH_SHA, "front driver differs from verified patch")
    else:
        check(elf.clean_padding(offset, table, len(COARSE_BYTES)) and offset % 8 == table % 8 == 0,
              "rear coarse table overlaps active ELF data")
        allowed.append((offset, len(COARSE_BYTES)))
        if extension:
            allowed.append((extension[0], 16))
        print(f"rear cave: file={offset:#06x} VA={table:#06x}, 48 bytes"
              + (f", PT_LOAD p_filesz/p_memsz={extension[1]:#06x}" if extension else ""))
    try:
        from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
    except ImportError:
        dis = None
    else:
        dis = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    for pc, (old, new, expected) in edits.items():
        pos = elf.offset(pc, 4, 5)
        check(u32(stock, pos) == old and u32(blob, pos) == new and decode(new, pc) == expected,
              f"instruction verification failed at {pc:#x}")
        allowed.append((pos, 4))
        display = str(expected)
        if dis:
            source, = dis.disasm(stock[pos:pos + 4], pc)
            patched, = dis.disasm(blob[pos:pos + 4], pc)
            check(source.address == patched.address == pc and source.size == patched.size == 4
                  and patched.mnemonic in {"ldr_s_lit": ("ldr",), "fcvt_d": ("fcvt",),
                                           "mov_w": ("mov", "movz"), "cmp_w_imm": ("cmp",),
                                           "adr": ("adr",)}[expected[0]], "Capstone opcode mismatch")
            display = f"{source.mnemonic} {source.op_str} -> {patched.mnemonic} {patched.op_str}"
        print(f"{'front' if front else 'rear'} {pc:#06x}: {old:08x} -> {new:08x}  {display}")
    masked = bytearray(stock)
    for pos, size in allowed:
        masked[pos:pos + size] = blob[pos:pos + size]
    check(masked == blob, "unexpected ELF byte changes")
    coverage = set()
    for gain, expected in EXPECTED_GAIN.items():
        calc = GainMachine(elf)
        calc.x[0], calc.x[1] = 0x80, 0x100
        put(calc.mem, 0x100, "f", gain)
        calc.run(0x5BB4, 0x5C64, skip=(0x5BE0, 0x5BE4, 0x5BE8, 0x5BF8, 0x5BFC))
        analog, q10, digital, dq10 = unpack("fIfI", calc.mem, 0x80)
        isp, = unpack("f", calc.mem, 0xB0)
        check(q10 == int(analog * 1024) and dq10 == int(digital * 1024), "Q10 readback mismatch")
        fill = GainMachine(elf)
        fill.x[19], fill.x[20], fill.x[22] = 0x180, 0x200, 7
        put(fill.mem, 0x188, "Q", 0x800)
        put(fill.mem, 0x200, "Q", 0x300)
        put(fill.mem, 0x208, "I", q10)
        coarse_addr = 0x3E08 if front else 0x3E09
        put(fill.mem, 0x640, "I", coarse_addr)
        if front:
            fill.run(0x5F14, 0x5FF0)
        else:
            fill.run(0x5F0C, 0x5F10)
            fill.run(0x5F1C, 0x5FE0)
        coarse, fine = (u32(fill.mem, 0x800 + i * 40 + 24) for i in (7, 8))
        check(u32(fill.mem, 0x800 + 7 * 40) == coarse_addr
              and u32(fill.mem, 0x800 + 8 * 40) == 0x3E07, "I2C gain addresses mismatch")
        check((analog, digital, isp, coarse, fine) == expected,
              f"G={gain}: {(analog, digital, isp, coarse, fine)} != {expected}")
        coverage.update(calc.trace | fill.trace)
        print(f"{'front' if front else 'rear'} G={gain:2}: {analog:g}, {digital:g}, {isp:g}, {coarse:#04x}, {fine:#04x}")
    check(set(edits) <= coverage, "gain vectors missed a changed instruction")


def ini_fps(blob, sensor):
    section, = re.finditer(rb"(?m)^\[StaticFPSRange\][ \t]*\r?\n([\s\S]*?)(?=^\[|\Z)", blob)
    pattern = rb"(?m)^[ \t]*Item\[" + sensor.name.encode() + rb"\][ \t]*=[ \t]*([0-9]+(?:[ \t]*;[ \t]*[0-9]+)*)(?=[ \t]*(?:#|\r?$))"
    match, = re.finditer(pattern, section[1])
    values = tuple(map(int, match[1].split(b";")))
    check(len(values) % 2 == 0, "odd number of static FPS values")
    pairs = tuple(zip(values[::2], values[1::2]))
    check(all(0 < low <= high for low, high in pairs), "invalid static FPS pair")
    return section.start(1) + match.end(1), pairs


def patch_ini(blob):
    for sensor in SENSORS.values():
        at, pairs = ini_fps(blob, sensor)
        extra = b"".join(f"; {fps}; {fps}".encode() for fps in sensor.fixed_fps if (fps, fps) not in pairs)
        blob = blob[:at] + extra + blob[at:]
    return blob


def verify_ini(stock, patched):
    configs = []
    for blob in (stock, patched):
        parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        parser.optionxform = str
        parser.read_string(blob.decode("utf-8-sig"))
        configs.append({name: dict(parser[name]) for name in parser})
    old, new = configs
    for sensor in SENSORS.values():
        pairs = ini_fps(stock, sensor)[1]
        expected = pairs + tuple((fps, fps) for fps in sensor.fixed_fps if (fps, fps) not in pairs)
        check(ini_fps(patched, sensor)[1] == expected and len(set(expected)) == len(expected),
              "StaticFPSRange values differ")
        name = f"Item[{sensor.name}]"
        old["StaticFPSRange"][name] = new["StaticFPSRange"][name]
    check(old == new and patch_ini(patched) == patched, "INI changed outside the requested rows")
    print("INI: syntax, stock variable ranges, fixed FPS and idempotence PASS")


def verify_release_regressions(stock, payload, files):
    failures = []
    for name, sensor in SENSORS.items():
        additions = (42, 56, 84, 120) if name == MAIN_BIN else (43, 58, 87)
        expected = ini_fps(stock[INI], sensor)[1] + tuple((fps, fps) for fps in additions)
        if ini_fps(payload[INI], sensor)[1] != expected:
            failures.append(f"{sensor.name}: incorrect fixed FPS ranges")
    front = Chromatix(payload[FRONT_BIN])
    _, modes = front.layout(SENSORS[FRONT_BIN])
    active = {}
    for index in (1, 0, 2, 0):
        writes = {fields[7]: unpack("I", values, 0)[0]
                  for fields, values in front.registers(modes[index] + 0x9C) if values}
        active.update(writes)
        inherited = writes
        expected = frame_registers(SENSORS[FRONT_BIN].modes[index][3])
        if not all(a in inherited and inherited[a] == v and active[a] == v
                   for a, v in expected.items()):
            failures.append(f"front m{index}: missing explicit FLL after mode switch")
    if set(payload) != {MAIN_BIN, FRONT_BIN, MAIN_SO, INI}:
        failures.append("release must ship exactly four payloads")
    if "post-fs-data.sh" in files or b'padcam.sh" boot' not in files["service.sh"]:
        failures.append("service.sh must own boot activation")
    check(not failures, "\n".join(failures))
    print("Release regressions: four payloads, fixed FPS and m1/m2 -> m0 FLL 2500 PASS")


MODULE_PROP = """id=pad3pro_cam_oc
name=OnePlus Pad 3 Pro Camera Full Unlock & Pure OC
version=v1.1
versionCode=110
author=Antigravity-SwarmForge
description=Rear SC1320CS (42/56/84/120fps, 4K+ 56fps RAW16, 32x Analog ISO 3200, 30s Long-Exp) & Front SC820CS (43/58.2/87.3fps, 3.2K 58fps RAW16, 16x Analog + 4x Digital ISO 6400) 100% Pixel-Pure OC with reversible maxRAWSizes=55 & padcam.sh on/off.
"""

CUSTOMIZE = r"""#!/system/bin/sh
[ "$(getprop ro.board.platform)" = canoe ] &&
    { [ "$(getprop ro.product.device)" = OP611FL1 ] ||
      [ "$(getprop ro.build.product)" = OPD2513 ] ||
      [ "$(getprop ro.product.model)" = PLK110 ]; } ||
    abort '! Unsupported device: canoe platform and a Pad 3 Pro identifier are required.'

sh "$MODPATH/padcam.sh" check-stock ||
    abort '! Stock /odm verification failed. If an existing version is active, run its padcam.sh off before installing.'

for script in padcam.sh service.sh uninstall.sh; do
    set_perm "$MODPATH/$script" 0 0 0755
done
if [ -e /data/adb/modules/pad3pro_cam_oc/.disabled_by_user ]; then
    touch "$MODPATH/.disabled_by_user" || abort '! Could not preserve the disabled state.'
fi
export MODULE_HOT_INSTALL_REQUEST=true
ui_print '- Reboot to apply the boot preference, or enable once the module is live with:'
ui_print '  su -c "sh /data/adb/modules/pad3pro_cam_oc/padcam.sh on"'
"""

SERVICE = r"""#!/system/bin/sh
MODDIR=$(dirname "$0")
DISABLED="$MODDIR/.disabled_by_user"
LAST_BOOT="$MODDIR/last_boot_status"
if [ -e "$DISABLED" ]; then
    printf '%s\n' skipped_disabled >"$LAST_BOOT" || exit 1
    exit 0
fi
(
    elapsed=0
    while [ "$(getprop sys.boot_completed)" != 1 ]; do
        if [ "$elapsed" -ge 60 ]; then
            printf '%s\n' boot_timeout >"$LAST_BOOT"
            exit 1
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    exec sh "$MODDIR/padcam.sh" boot
) </dev/null >>"$MODDIR/boot.log" 2>&1 &
exit 0
"""

UNINSTALL = r"""#!/system/bin/sh
MODDIR=$(dirname "$0")
exec sh "$MODDIR/padcam.sh" uninstall
"""

PADCAM = r"""#!/system/bin/sh
set -f
MODDIR=$(CDPATH='' cd -P "$(dirname "$0")" && pwd) || exit 1
DISABLED="$MODDIR/.disabled_by_user"
PAYLOAD="$MODDIR/payload"
MNT=/mnt/ksu_pad3pro_cam
OWNER="$MNT/.pad3pro_cam_owner"
MAGIC=pad3pro_cam_oc_v10
MOUNT_STATE="$MODDIR/.mount_state"
LAST_BOOT="$MODDIR/last_boot_status"
PROVIDER=vendor.camera-provider
PROVIDER_BIN=vendor.qti.camera.provider-service_64
RAW_PROP=persist.vendor.camera.maxRAWSizes
RAW_PROP_VAL=55
RAW_PROP_BAK="$MODDIR/.prev_max_raw_sizes"
TARGETS='@TARGETS@'
TOTAL=4

say() { printf '%s\n' "$*"; }
error() { say "padcam: $*" >&2; return 1; }
in_init() { nsenter -t 1 -m -- "$@"; }

LOCKFILE=/dev/.ksu_pad3pro_cam.lock

acquire_lock() {
    if [ -x /data/adb/ksu/bin/busybox ]; then
        /data/adb/ksu/bin/busybox flock -n 9
    else
        flock -n 9
    fi
}

target() {
    case "$1" in
        *.bin|*.so) dest="/odm/lib64/camera/$1"; label=u:object_r:vendor_file:s0 ;;
        *) dest="/odm/etc/camera/$1"; label=u:object_r:vendor_configs_file:s0 ;;
    esac
}

stock_hash() {
    case "$1" in
@STOCK_HASH_CASES@
        *) return 1 ;;
    esac
}

digest() {
    IFS=' ' read -r digest_value rest || return 1
    case "$digest_value" in *[!0-9a-f]*) return 1 ;; esac
    [ "${#digest_value}" = 64 ] || return 1
    say "$digest_value"
}

hash_file() {
    line=$(in_init sha256sum "$1") || return 1
    say "$line" | digest
}

payload_hash() {
    line=$(awk -v name="$1" '$2 == name {print $1; count++} END {if (count != 1) exit 1}' "$PAYLOAD/SHA256SUMS") ||
        return 1
    say "$line" | digest
}

mount_info() {
    in_init awk -v path="$1" '
        $5 == path {
            for (i=7; i<=NF; i++) if ($i == "-") {print $1, $3, $4, $(i+1); break}
            if (i > NF) exit 1
        }
        END {if (NR == 0) exit 1}
    ' /proc/self/mountinfo
}

target_mount() {
    real=$(in_init readlink -f "$1") || return 1
    [ -n "$real" ] || return 1
    mount_info "$real"
}

root_dev() {
    set -- $1
    [ "$#" = 4 ] && [ "$3" = / ] && [ "$4" = tmpfs ] || return 1
    say "$2"
}

owns_root() {
    dev=$(root_dev "$1") || return 1
    in_init test ! -L "$OWNER" && in_init test -f "$OWNER" || return 1
    mark=$(hash_file "$OWNER") || return 1
    expected_mark=$(say "$MAGIC" | sha256sum | digest) || return 1
    [ "$mark" = "$expected_mark" ]
}

root_has_children() {
    in_init awk -v prefix="$MNT/" '
        index($5, prefix) == 1 {found=1}
        END {if (NR == 0) exit 1; print found+0}
    ' /proc/self/mountinfo
}

owns_target() {
    # The caller passes the target basename separately from its mount point.
    set -- "$1" "$2" "$3" $4
    [ "$#" = 7 ] && [ "$5" = "$3" ] && [ "$6" = "/$1" ] && [ "$7" = tmpfs ] || return 1
    src_inode=$(in_init stat -c '%d:%i' "$MNT/$1") || return 1
    dst_inode=$(in_init stat -c '%d:%i' "$2") || return 1
    [ "$src_inode" = "$dst_inode" ]
}

scan_mounts() {
    root=''
    mounted=0
    owned=''
    topology_error=0
    root=$(mount_info "$MNT") || { error "cannot read mounts at $MNT"; return 1; }
    children=$(root_has_children) || { error "cannot read mounts under $MNT"; return 1; }
    if [ "$children" != 0 ] || { [ -n "$root" ] && ! owns_root "$root"; }; then
        error "foreign or stacked mount at $MNT"
        return 2
    fi
    dev=''
    [ -z "$root" ] || dev=$(root_dev "$root")
    for name in $TARGETS; do
        target "$name"
        current=$(target_mount "$dest") || {
            error "cannot resolve mounts at $dest"
            topology_error=1
            continue
        }
        [ -n "$current" ] || continue
        if [ -n "$root" ] && owns_target "$name" "$dest" "$dev" "$current"; then
            mounted=$((mounted + 1))
            owned="$owned $name"
        else
            error "foreign or stacked mount at $dest"
            return 2
        fi
    done
    [ "$topology_error" = 0 ]
}

check_hashes() {
    hash_errors=0
    for name in $TARGETS; do
        target "$name"
        case " $owned " in
            *" $name "*) expected=$(payload_hash "$name") || expected='' ;;
            *) expected=$(stock_hash "$name") || expected='' ;;
        esac
        actual=$(hash_file "$dest") || actual=''
        if [ -z "$actual" ] || [ -z "$expected" ] || [ "$actual" != "$expected" ]; then
            error "SHA-256 check failed at $dest (actual=${actual:-unreadable}, expected=${expected:-missing})"
            hash_errors=1
        fi
    done
    [ "$hash_errors" = 0 ]
}

provider_running() { [ "$(getprop "init.svc.$PROVIDER")" = running ]; }

both_cameras_stream() {
    awk '
        /^Number of camera devices:[[:space:]]*2[[:space:]]*$/ {count=1}
        /^== Camera HAL device .*\/0 .* static information:/ {rear=1}
        /^== Camera HAL device .*\/1 .* static information:/ {front=1}
        END {exit !(count && rear && front)}
    '
}

provider_healthy() {
    provider_running && pidof "$PROVIDER_BIN" >/dev/null 2>&1 || return 1
    dumpsys -t 2 media.camera 2>/dev/null | both_cameras_stream && return 0
    su 1000 -c 'dumpsys -t 2 media.camera' 2>/dev/null | both_cameras_stream
}

wait_provider() {
    step=0
    while [ "$step" -lt 25 ]; do
        provider_healthy && return 0
        sleep 1
        step=$((step + 1))
    done
    error "$PROVIDER did not report both camera devices"
}

stop_provider() {
    stop "$PROVIDER" || return 1
    step=0
    while [ "$(getprop "init.svc.$PROVIDER")" != stopped ]; do
        [ "$step" -lt 10 ] || { error "$PROVIDER stop timed out"; return 1; }
        sleep 1
        step=$((step + 1))
    done
}

restart_provider() {
    stop_provider && start "$PROVIDER" && wait_provider
}

probe() {
    scan_mounts
    case "$?" in
        2) state=foreign; return 1 ;;
        1) state=error; return 1 ;;
    esac
    if ! check_hashes; then
        state=error
    elif [ "$mounted" = 0 ] && [ -z "$root" ]; then
        state=stock
    elif [ "$mounted" = "$TOTAL" ] && provider_healthy; then
        state=on
    else
        state=partial
    fi
    case "$state" in on|stock) return 0 ;; *) return 1 ;; esac
}

report() {
    preference=enabled
    [ ! -e "$DISABLED" ] || preference=disabled
    rawprop=$(getprop "$RAW_PROP" 2>/dev/null) || rawprop=''
    [ -n "$rawprop" ] || rawprop=unset
    say "state=$state mounts=$mounted/$TOTAL boot=$preference maxRAWSizes=$rawprop"
    if [ -f "$LAST_BOOT" ]; then
        say "last_boot_status=$(cat "$LAST_BOOT")"
    fi
}

enable_raw_prop() {
    cur=$(getprop "$RAW_PROP" 2>/dev/null) || cur=''
    if [ ! -f "$RAW_PROP_BAK" ]; then
        printf '%s\n' "$cur" >"$RAW_PROP_BAK" || return 1
    fi
    if [ "$cur" != "$RAW_PROP_VAL" ]; then
        setprop "$RAW_PROP" "$RAW_PROP_VAL" || return 1
    fi
}

restore_raw_prop() {
    if [ -f "$RAW_PROP_BAK" ]; then
        prev=$(cat "$RAW_PROP_BAK" 2>/dev/null) || prev=''
        rm -f "$RAW_PROP_BAK"
        if [ -n "$prev" ]; then
            setprop "$RAW_PROP" "$prev" 2>/dev/null || true
        elif [ -x /data/adb/ksu/bin/resetprop ]; then
            /data/adb/ksu/bin/resetprop --delete "$RAW_PROP" 2>/dev/null || setprop "$RAW_PROP" '' 2>/dev/null || true
        else
            setprop "$RAW_PROP" '' 2>/dev/null || true
        fi
    elif [ "$(getprop "$RAW_PROP" 2>/dev/null)" = "$RAW_PROP_VAL" ]; then
        if [ -x /data/adb/ksu/bin/resetprop ]; then
            /data/adb/ksu/bin/resetprop --delete "$RAW_PROP" 2>/dev/null || setprop "$RAW_PROP" '' 2>/dev/null || true
        else
            setprop "$RAW_PROP" '' 2>/dev/null || true
        fi
    fi
}

remove_bind() {
    target "$1"
    current_root=$(mount_info "$MNT") || return 1
    current=$(target_mount "$dest") || return 1
    if [ "$current_root" != "$2" ] || ! owns_root "$current_root" ||
        ! owns_target "$1" "$dest" "$(root_dev "$current_root")" "$current"; then
        error "foreign or stacked mount appeared at $dest"
        return 1
    fi
    in_init umount "$dest" || return 1
    removed=$((removed + 1))
}

clear_mounts() {
    removed=0
    # Refuse every unmount if any foreign layer is already visible.
    scan_mounts || return 1
    original_root="$root"
    for name in $owned; do
        remove_bind "$name" "$original_root" || return 1
    done
    scan_mounts || return 1
    if [ "$root" != "$original_root" ] || [ "$mounted" != 0 ]; then
        error "foreign mount topology change during cleanup"
        return 1
    fi
    if [ -n "$root" ]; then
        in_init umount "$MNT" || return 1
    fi
    rm -f "$MOUNT_STATE"
}

rollback_mounts() {
    removed=0
    [ -n "$new_root" ] || return 0
    rollback_error=0
    for name in $bound; do
        remove_bind "$name" "$new_root" || rollback_error=1
    done
    [ "$rollback_error" = 0 ] || return 1
    current_root=$(mount_info "$MNT") || return 1
    if [ "$current_root" != "$new_root" ] || ! owns_root "$current_root" ||
        [ "$(root_has_children)" != 0 ]; then
        error "cannot verify ownership of $MNT during rollback"
        return 1
    fi
    in_init umount "$MNT" && rm -f "$MOUNT_STATE"
}

check_payload() {
    for name in $TARGETS; do
        expected=$(payload_hash "$name") || { error "missing payload SHA-256 for $name"; return 1; }
        actual=$(hash_file "$PAYLOAD/$name") || return 1
        [ "$actual" = "$expected" ] || { error "payload SHA-256 mismatch for $name"; return 1; }
    done
}

enable_mounts() {
    new_root=''
    bound=''
    current=$(mount_info "$MNT") || return 1
    [ -z "$current" ] || { error "foreign mount appeared at $MNT"; return 1; }
    in_init test ! -L "$MNT" && in_init mkdir -p "$MNT" || return 1
    in_init mount -t tmpfs -o mode=0755,exec,seclabel tmpfs "$MNT" || return 1

    # Create the marker inside the new mount namespace before binding any files.
    in_init sh -c 'umask 077; printf "%s\n" "$2" >"$1" && chmod 0600 "$1"' sh "$OWNER" "$MAGIC" ||
        return 1
    new_root=$(mount_info "$MNT") || return 1
    owns_root "$new_root" || return 1
    set -- $new_root
    (umask 077; say "tmpfs $1 $2" >"$MOUNT_STATE") || return 1

    for name in $TARGETS; do
        target "$name"
        in_init cp "$PAYLOAD/$name" "$MNT/$name" &&
            in_init chmod 0644 "$MNT/$name" &&
            in_init chcon "$label" "$MNT/$name" || return 1
        expected=$(payload_hash "$name") || return 1
        actual=$(hash_file "$MNT/$name") || return 1
        [ "$actual" = "$expected" ] || { error "tmpfs SHA-256 mismatch for $name"; return 1; }
    done
    for name in $TARGETS; do
        target "$name"
        current_root=$(mount_info "$MNT") || return 1
        current=$(target_mount "$dest") || return 1
        [ "$current_root" = "$new_root" ] && owns_root "$current_root" && [ -z "$current" ] ||
            { error "foreign mount appeared at $dest or $MNT"; return 1; }
        src_inode=$(in_init stat -c '%d:%i' "$MNT/$name") || return 1
        # Write the intent before mount so interruption cannot leave an unrecorded bind.
        say "$dest $src_inode" >>"$MOUNT_STATE" || return 1
        in_init mount --bind "$MNT/$name" "$dest" || return 1
        bound="$bound $name"
        current=$(target_mount "$dest") || return 1
        owns_target "$name" "$dest" "$(root_dev "$new_root")" "$current" || return 1
        actual=$(hash_file "$dest") || return 1
        expected=$(payload_hash "$name") || return 1
        [ "$actual" = "$expected" ] || { error "bind SHA-256 mismatch at $dest"; return 1; }
    done
    scan_mounts && [ "$mounted" = "$TOTAL" ] && check_hashes
}

activate() {
    action="$1"
    probe
    case "$state" in
        on)
            if [ "$action" = on ] && [ -e "$DISABLED" ]; then
                rm -f "$DISABLED" || return 1
            fi
            if [ "$(getprop "$RAW_PROP" 2>/dev/null)" != "$RAW_PROP_VAL" ]; then
                enable_raw_prop && restart_provider || return 1
            fi
            return 0 ;;
        stock) ;;
        *) error "state=$state; activation preflight failed"; return 1 ;;
    esac
    check_payload || return 1

    provider_touched=0
    provider_checked=0
    if enable_mounts && enable_raw_prop; then
        provider_checked=1
        if [ "$action" = on ] || provider_running; then
            provider_touched=1
            if restart_provider; then
                if [ "$action" = boot ] || rm -f "$DISABLED"; then
                    return 0
                fi
            fi
        elif wait_provider; then
            return 0
        fi
    fi

    need_recovery=0
    if [ -n "$bound" ] && { [ "$provider_touched" = 1 ] || { [ "$provider_checked" = 1 ] && provider_running; }; }; then
        need_recovery=1
        if ! stop_provider; then
            error 'provider stop before rollback failed; refusing busy unmount'
            return 1
        fi
    fi
    restore_raw_prop
    if rollback_mounts && probe && [ "$state" = stock ]; then
        if [ "$need_recovery" = 1 ] && [ "$removed" -gt 0 ]; then
            start "$PROVIDER" && wait_provider || error 'stock provider recovery failed'
        fi
    else
        [ "$need_recovery" = 0 ] || start "$PROVIDER" >/dev/null 2>&1 || true
        error 'rollback could not verify stock'
    fi
    return 1
}

deactivate() {
    action="$1"
    probe
    stopped_provider=0
    case "$state" in
        foreign) error 'state=foreign; refusing cleanup'; return 1 ;;
        stock) removed=0 ;;
        *)
            if [ "$mounted" -gt 0 ] && provider_running; then
                stop_provider || return 1
                stopped_provider=1
            fi
            if ! clear_mounts; then
                [ "$stopped_provider" = 0 ] || start "$PROVIDER" >/dev/null 2>&1 || true
                return 1
            fi
            probe && [ "$state" = stock ] || {
                [ "$stopped_provider" = 0 ] || start "$PROVIDER" >/dev/null 2>&1 || true
                error "state=$state after cleanup"
                return 1
            }
            ;;
    esac
    restore_raw_prop
    rc=0
    if [ "$stopped_provider" = 1 ]; then
        start "$PROVIDER" && wait_provider || rc=1
    elif [ "$removed" -gt 0 ]; then
        restart_provider || rc=1
    fi
    case "$action" in
        off) touch "$DISABLED" || rc=1 ;;
        uninstall)
            in_init test ! -L "$MNT" || return 1
            if in_init test -d "$MNT"; then
                in_init rmdir "$MNT" || rc=1
            fi
            rm -f "$MOUNT_STATE" || rc=1
            ;;
    esac
    return "$rc"
}

case "$1" in
    on|off|status|boot|uninstall|check-stock) ;;
    *) error "usage: $0 on|off|status|boot|uninstall"; exit 2 ;;
esac
{
    if ! acquire_lock; then
        [ "$1" != boot ] || say failed_lock >"$LAST_BOOT"
        [ "$1" != status ] || say 'state=error'
        error 'cannot acquire camera mount lock'
        exit 1
    fi
    case "$1" in
        status)
            probe
            rc=$?
            report
            exit "$rc"
            ;;
        check-stock)
            probe
            [ "$state" = stock ] || { error "state=$state; expected unmounted stock files"; exit 1; }
            ;;
        on) activate on ;;
        off|uninstall) deactivate "$1" ;;
        boot)
            if [ -e "$DISABLED" ]; then
                say skipped_disabled >"$LAST_BOOT"
            elif activate boot; then
                say on >"$LAST_BOOT"
            else
                probe
                say "failed_$state" >"$LAST_BOOT"
                exit 1
            fi
            ;;
    esac
} 9>"$LOCKFILE"
"""


def manifest(files):
    return "".join(f"{sha256(payload).hexdigest()}  {name}\n"
                   for name, payload in sorted(files.items())).encode("ascii")


def module_files(payload):
    padcam = PADCAM.replace("@TARGETS@", " ".join(sorted(STOCK_SHA)))
    padcam = padcam.replace("@STOCK_HASH_CASES@", "\n".join(
        f"        {name}) say {digest} ;;" for name, digest in sorted(STOCK_SHA.items())))
    root = {"module.prop": MODULE_PROP, "customize.sh": CUSTOMIZE, "padcam.sh": padcam,
            "service.sh": SERVICE, "uninstall.sh": UNINSTALL}
    files = {name: contents.encode("ascii") for name, contents in root.items()}
    files.update({f"payload/{name}": contents for name, contents in payload.items()})
    files["payload/SHA256SUMS"] = manifest(payload)
    return files


def mode_for(name):
    return 0o755 if name.endswith(".sh") else 0o644


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, payload in sorted(files.items()):
            entry = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | mode_for(path)) << 16
            archive.writestr(entry, payload, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def verify_zip(zipped, files, payload):
    check(zipped == make_zip(dict(reversed(list(files.items())))), "ZIP is not deterministic")
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        check(archive.namelist() == sorted(files) and archive.testzip() is None, "ZIP members/CRC32 mismatch")
        for name, contents in files.items():
            entry = archive.getinfo(name)
            check(archive.read(name) == contents and entry.external_attr >> 16 == stat.S_IFREG | mode_for(name)
                  and entry.date_time == (1980, 1, 1, 0, 0, 0), f"ZIP entry mismatch: {name}")
            if name.endswith(".sh"):
                check(contents.startswith(b"#!/system/bin/sh\n") and contents.endswith(b"\n")
                      and b"\r" not in contents and b"\0" not in contents, f"invalid shell encoding: {name}")
        check(archive.read("payload/SHA256SUMS") == manifest(payload), "payload manifest mismatch")
    print(f"ZIP: {len(files)} members, CRC32, modes, shell LF, byte determinism and payload SHA256SUMS PASS")


SHELL_FIXTURE = r"""
MNT=/mnt/ksu_pad3pro_cam
DEV=0:42
flock() { return 0; }
sleep() {
    if [ "$LATE_PROVIDER" = 1 ] && [ "$(cat provider)" = stopped ]; then
        echo running >provider
    fi
    return 0
}
getprop() {
    case "$1" in
        ro.board.platform) echo "${PLATFORM-canoe}" ;;
        ro.product.board) echo canoe ;;
        ro.product.device) echo "${DEVICE-OP611FL1}" ;;
        ro.build.product) echo "$PRODUCT" ;;
        ro.product.model) echo "$MODEL" ;;
        sys.boot_completed) echo "${BOOT_COMPLETED-1}" ;;
        init.svc.vendor.camera-provider) cat provider ;;
        persist.vendor.camera.maxRAWSizes) [ -f raw_prop ] && cat raw_prop || true ;;
    esac
}
setprop() {
    if [ "$1" = persist.vendor.camera.maxRAWSizes ]; then
        printf '%s' "$2" >raw_prop
    fi
}
pidof() { echo 123; }
stop() { echo stopped >provider; echo stop >>events; }
start() { echo running >provider; echo start >>events; }
dumpsys() {
    if [ "$BAD_CAMERA" = 1 ] && command grep -q ' /odm/' mounts; then
        echo 'Number of camera devices: 1'
        return
    fi
    printf '%s\n' 'Number of camera devices: 2' \
        '== Camera HAL device device@3.7/internal/0 (v3.7) static information:' \
        '== Camera HAL device device@3.7/internal/1 (v3.7) static information:'
}
su() { return 1; }
set_perm() { :; }
ui_print() { printf '%s\n' "$*"; }
abort() { ui_print "$*"; exit 1; }

visible_file() {
    case "$1" in
        "$MNT"/*) printf 'mnt/%s\n' "${1##*/}" ;;
        /odm/*)
            if command awk -v target="$1" '$5 == target {found=1} END {exit !found}' mounts; then
                printf 'mnt/%s\n' "${1##*/}"
            else
                printf 'stock/%s\n' "${1##*/}"
            fi ;;
        *) printf '%s\n' "$1" ;;
    esac
}
nsenter() {
    shift 4
    case "$1" in
        awk) command awk "$2" "$3" "$4" mounts ;;
        readlink) printf '%s\n' "$3" ;;
        sha256sum)
            [ "$2" != "$UNREADABLE" ] || return 1
            command sha256sum "$(visible_file "$2")" ;;
        stat) command stat "$2" "$3" "$(visible_file "$4")" ;;
        test)
            for last do :; done
            if [ "$last" = "$MNT" ]; then
                last=mnt
            else
                last=$(visible_file "$last")
            fi
            if [ "$2" = '!' ]; then command test ! "$3" "$last"; else command test "$2" "$last"; fi ;;
        mkdir) command mkdir -p mnt ;;
        rmdir) command rmdir mnt ;;
        sh) command sh -c "$3" "$4" "$(visible_file "$5")" "$6" ;;
        cp) command cp "$2" "$(visible_file "$3")" ;;
        chmod) command chmod "$2" "$(visible_file "$3")" ;;
        chcon) : ;;
        mount)
            if [ "$2" = -t ]; then
                printf '20 1 %s / %s rw - tmpfs tmpfs rw\n' "$DEV" "$MNT" >>mounts
                echo tmpfs >>events
            else
                if [ "$4" = "$FAIL_BIND" ]; then
                    if [ "$FOREIGN_DURING_BIND" = 1 ]; then
                        printf '99 1 0:99 /foreign %s rw - tmpfs foreign rw\n' "$4" >>mounts
                    fi
                    return 1
                fi
                printf '%s 1 %s /%s %s rw - tmpfs tmpfs rw\n' \
                    "$(($(wc -l <mounts) + 20))" "$DEV" "${3##*/}" "$4" >>mounts
                printf 'bind %s\n' "$4" >>events
            fi ;;
        umount)
            printf 'umount %s\n' "$2" >>events
            command awk -v path="$2" '$5 != path' mounts >mounts.next &&
                mv mounts.next mounts || return 1
            if [ "$2" = "$MNT" ]; then
                command find mnt -mindepth 1 -maxdepth 1 -type f -delete
            fi ;;
        *) printf 'unexpected init command: %s\n' "$*" >&2; return 1 ;;
    esac
}
"""


def verify_shell(stock, files):
    shell = shutil.which("sh")
    if not shell and os.name == "nt":
        shell = str(Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/sh.exe")
    check(shell and Path(shell).is_file(), "--self-test requires a POSIX shell (e.g. Git for Windows)")
    base = "1 0 8:1 / / rw - ext4 /dev/root rw\n"
    mnt_path = "/mnt/ksu_pad3pro_cam"
    root = f"20 1 0:42 / {mnt_path} rw - tmpfs tmpfs rw\n"
    targets = [f"/odm/{'etc' if name == INI else 'lib64'}/camera/{name}"
               for name in sorted(stock)]
    disabled = ".disabled_by_user"
    cases = []

    with TemporaryDirectory(prefix=".pad3pro-shell-", dir=SCRATCH) as temp:
        work = Path(temp)
        module = work / "module"
        module.mkdir()
        (work / "stock").mkdir()
        for name, data in stock.items():
            (work / "stock" / name).write_bytes(data)
        env = {**os.environ, "MODPATH": "module", "TEMP": temp, "TMP": temp, "TMPDIR": temp}
        for name, data in files.items():
            path = module / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
            if name.endswith(".sh"):
                syntax = subprocess.run([shell, "-n", f"module/{name}"], cwd=work,
                                        env=env, capture_output=True, text=True, timeout=15)
                check(syntax.returncode == 0, f"{name} syntax: {syntax.stderr}")
                decoded = data.decode("ascii").replace("/dev/.ksu_pad3pro_cam.lock", "fixture.lock")
                path.write_bytes(decoded.replace("\n", "\n" + SHELL_FIXTURE + "\n", 1).encode("ascii"))

        def reset(rows="", preference=False, provider="running"):
            (work / "mounts").write_bytes((base + rows).encode("ascii"))
            (work / "events").write_bytes(b"")
            (work / "provider").write_bytes((provider + "\n").encode("ascii"))
            if (work / "mnt").exists():
                shutil.rmtree(work / "mnt")
            (work / "mnt").mkdir()
            for name in (disabled, ".mount_state", "last_boot_status", "boot.log", ".prev_max_raw_sizes"):
                (module / name).unlink(missing_ok=True)
            (work / "raw_prop").unlink(missing_ok=True)
            if preference:
                (module / disabled).write_bytes(b"existing preference\n")

        def run(label, *args, ok=True, output="", **faults):
            result = subprocess.run([shell, "module/" + args[0], *args[1:]], cwd=work,
                                    env={**env, **faults}, capture_output=True, text=True, timeout=45)
            text = result.stdout + result.stderr
            check((result.returncode == 0) == ok and output in text,
                  f"{label}: exit {result.returncode}\n{text}")
            cases.append(label)

        def events():
            return (work / "events").read_text().splitlines()

        def assert_preference(present):
            check((module / disabled).exists() == present, "disabled preference changed unexpectedly")

        reset(root, preference=True)
        run("foreign root status", "padcam.sh", "status", ok=False, output="state=foreign")
        run("foreign root on", "padcam.sh", "on", ok=False, output="state=foreign")
        run("foreign root off", "padcam.sh", "off", ok=False, output="state=foreign")
        check(not events() and (work / "mounts").read_bytes() == (base + root).encode(),
              "foreign tmpfs was modified")
        assert_preference(True)
        (work / "mnt/.pad3pro_cam_owner").write_bytes(b"pad3pro_cam_oc_v10\n\n")
        run("inexact owner marker", "padcam.sh", "status", ok=False, output="state=foreign")

        reset(preference=True)
        run("partial bind failure", "padcam.sh", "on", ok=False, FAIL_BIND=targets[2])
        check(events() == ["tmpfs", *(f"bind {p}" for p in targets[:2]),
                           *(f"umount {p}" for p in targets[:2]), f"umount {mnt_path}"],
              f"rollback did not remove exactly the completed mounts: {events()}")
        assert_preference(True)
        run("post-rollback stock status", "padcam.sh", "status", output="state=stock")

        reset()
        run("foreign layer during bind", "padcam.sh", "on", ok=False, FAIL_BIND=targets[2],
            FOREIGN_DURING_BIND="1")
        check(events() == ["tmpfs", *(f"bind {p}" for p in targets[:2]),
                           *(f"umount {p}" for p in targets[:2]), f"umount {mnt_path}"],
              "activation rollback failed to preserve the new foreign layer")
        run("foreign layer survived rollback", "padcam.sh", "status", ok=False, output="state=foreign")
        assert_preference(False)

        reset(root)
        (work / "mnt/.pad3pro_cam_owner").write_bytes(b"pad3pro_cam_oc_v10\n")
        run("interrupted tmpfs state", "padcam.sh", "status", ok=False, output="state=partial")
        run("tmpfs-only off", "padcam.sh", "off")
        check(events() == [f"umount {mnt_path}"], "tmpfs-only cleanup restarted provider")

        reset(preference=True)
        run("unreadable status", "padcam.sh", "status", ok=False, output="state=error", UNREADABLE=targets[0])
        mismatched = work / "stock" / INI
        mismatched.write_bytes(b"wrong firmware\n")
        run("stock SHA preflight", "padcam.sh", "on", ok=False, output="state=error")
        run("installer firmware mismatch", "customize.sh", ok=False, output="Stock /odm verification failed")
        assert_preference(True)
        check((module / disabled).read_bytes() == b"existing preference\n" and not events(),
              "failed preflight changed preference or restarted provider")
        mismatched.write_bytes(stock[INI])

        reset()
        run("enable", "padcam.sh", "on")
        run("on status", "padcam.sh", "status", output="state=on mounts=4/4 boot=enabled maxRAWSizes=55")
        check((work / "raw_prop").read_text() == "55", "on did not set persist.vendor.camera.maxRAWSizes=55")
        rows = (module / ".mount_state").read_text().splitlines()
        check(rows[0] == "tmpfs 20 0:42" and [row.split()[0] for row in rows[1:]] == targets
              and all(re.fullmatch(r"\d+:\d+", row.split()[1]) for row in rows[1:]),
              "mount state did not record device and all source inode pairs")
        run("unhealthy provider status", "padcam.sh", "status", ok=False, output="state=partial", BAD_CAMERA="1")
        before = events()
        run("idempotent on", "padcam.sh", "on")
        check(events() == before, "idempotent on changed mounts or restarted provider")
        run("installer existing coverage", "customize.sh", ok=False, output="padcam.sh off")

        original = (work / "mounts").read_bytes()
        extra = f"99 21 0:42 /{Path(targets[0]).name} {targets[0]} rw - tmpfs tmpfs rw\n"
        (work / "mounts").write_bytes(original + extra.encode("ascii"))
        run("stacked bind status", "padcam.sh", "status", ok=False, output="state=foreign")
        run("stacked bind off", "padcam.sh", "off", ok=False, output="state=foreign")
        check(events() == before, "cleanup modified mounts in a foreign stack")
        assert_preference(False)
        (work / "mounts").write_bytes(original)

        run("active off", "padcam.sh", "off")
        assert_preference(True)
        check((work / "raw_prop").read_text() == "", "off did not restore persist.vendor.camera.maxRAWSizes")
        before = events()
        check(before[-7] == "stop" and before[-1] == "start"
              and all(row.startswith("umount ") for row in before[-6:-1])
              and sum(row.startswith("umount ") for row in before) == 5,
              f"active off did not stop-umount-start cleanly: {before[-8:]}")
        run("idempotent off", "padcam.sh", "off")
        check(events() == before, "idempotent off changed mounts or restarted provider")
        run("stock uninstall", "uninstall.sh")
        check(events() == before and not (work / "mnt").exists(), "stock uninstall did not remove directory")
        assert_preference(True)

        reset()
        run("boot provider rollback", "padcam.sh", "boot", ok=False, BAD_CAMERA="1")
        check((module / "last_boot_status").read_bytes() == b"failed_stock\n"
              and events()[-7] == "stop" and events()[-1] == "start"
              and all(row.startswith("umount ") for row in events()[-6:-1]),
              f"boot failure did not stop-umount-start stock provider: {events()[-8:]}")
        run("query last boot failure", "padcam.sh", "status", output="last_boot_status=failed_stock")
        assert_preference(False)

        reset(provider="stopped")
        run("late provider failure and recovery", "padcam.sh", "boot", ok=False,
            LATE_PROVIDER="1", BAD_CAMERA="1")
        check((module / "last_boot_status").read_bytes() == b"failed_stock\n"
              and events().count("start") == 1 and events()[-7] == "stop" and events()[-1] == "start"
              and all(row.startswith("umount ") for row in events()[-6:-1]),
              f"boot rollback did not stop-umount-start late provider: {events()[-8:]}")

        reset(preference=True)
        run("disabled boot service", "service.sh")
        check((module / "last_boot_status").read_bytes() == b"skipped_disabled\n" and not events(),
              "disabled service changed mounts")
        reset()
        run("boot wait timeout service", "service.sh", BOOT_COMPLETED="0")
        wait_for_boot_status(module, b"boot_timeout\n")
        check(not events(), "boot timeout changed mounts")
        reset()
        run("background boot service", "service.sh")
        wait_for_boot_status(module, b"on\n")
        check(events()[-2:] == ["stop", "start"], "boot did not restart the running provider")
        run("active uninstall", "uninstall.sh")
        assert_preference(False)
        check(not (work / "mnt").exists() and not (module / ".mount_state").exists()
              and events()[-7] == "stop" and events()[-1] == "start"
              and all(row.startswith("umount ") for row in events()[-6:-1]),
              f"active uninstall did not stop-umount-start cleanly: {events()[-8:]}")
        run("repeated uninstall", "uninstall.sh")
        assert_preference(False)
        check(events().count("start") == 2, "repeated uninstall restarted the provider")

        reset()
        run("installer exact device", "customize.sh")
        run("installer exact build product", "customize.sh", DEVICE="", PRODUCT="OPD2513")
        run("installer exact model", "customize.sh", DEVICE="", MODEL="PLK110")
        run("installer requires platform", "customize.sh", ok=False, PLATFORM="pineapple", output="Unsupported")
        run("installer requires identity", "customize.sh", ok=False, DEVICE="canoe", output="Unsupported")

    print(f"Shell: syntax and {len(cases)} state, rollback, boot and installer checks PASS")


def wait_for_boot_status(module, expected):
    deadline = time.monotonic() + 30
    path = module / "last_boot_status"
    while time.monotonic() < deadline:
        if path.is_file() and path.read_bytes() == expected:
            return
        time.sleep(0.05)
    actual = path.read_bytes() if path.is_file() else None
    raise ValueError(f"boot status {actual!r} != {expected!r}")


def verify_output(path, files, sums):
    check((path / "SHA256SUMS").read_bytes() == sums, "output SHA256SUMS differs")
    for row in sums.decode("ascii").splitlines():
        digest, filename = row.split("  ", 1)
        check(sha256((path / filename).read_bytes()).hexdigest() == digest, f"published SHA mismatch: {filename}")
    staged = path / "staged_module"
    check({p.relative_to(staged).as_posix() for p in staged.rglob("*") if p.is_file()} == set(files),
          "staged module contains unexpected files")


def publish(output, files, zipped, self_test):
    # Every scratch path is under the requested G: destination and on the same volume.
    check(os.name != "nt" or output.drive.upper() == "G:", "output and scratch paths must be on G:")
    check(not output.is_relative_to(STOCK.parent), "stock snapshot is read-only")
    output.mkdir(parents=True, exist_ok=True)
    sums = manifest({ARCHIVE: zipped, **{f"staged_module/{name}": data for name, data in files.items()}})
    lock = output / ".rebuild_pad3pro_v10.lock"
    lock.open("xb").close()
    try:
        with TemporaryDirectory(prefix=".pad3pro-v10-", dir=SCRATCH) as tmp:
            work = Path(tmp)
            bundle = work / "bundle"
            bundle.mkdir()
            for name, data in files.items():
                path = bundle / "staged_module" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                path.chmod(mode_for(name))
            (bundle / ARCHIVE).write_bytes(zipped)
            (bundle / "SHA256SUMS").write_bytes(sums)
            verify_output(bundle, files, sums)
            names = ("staged_module", ARCHIVE, "SHA256SUMS")
            backed_up, installed = [], []
            try:
                for name in names:
                    target = output / name
                    check(not target.is_symlink() and target.resolve() == target, f"unsafe output path: {target}")
                    if target.exists():
                        target.rename(work / name)
                        backed_up.append(name)
                    (bundle / name).rename(target)
                    installed.append(name)
                verify_output(output, files, sums)
            except (OSError, ValueError):
                for name in reversed(installed):
                    (output / name).rename(bundle / name)
                for name in reversed(backed_up):
                    (work / name).rename(output / name)
                raise
    finally:
        lock.unlink()
    if self_test:
        print("Output: staged files, ZIP and SHA256SUMS readback PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE)
    parser.add_argument("--self-test", action="store_true", help="validate all patched files and release artifacts")
    args = parser.parse_args()
    try:
        stock = {}
        for name, digest in STOCK_SHA.items():
            subdir = "odm_cfg" if name == INI else "odm_cam"
            stock[name] = (STOCK / subdir / name).read_bytes()
            actual = sha256(stock[name]).hexdigest()
            check(actual == digest, f"stock SHA-256 mismatch: {name} ({actual})")
        if args.self_test:
            print("Inputs: four pinned stock SHA-256 digests PASS")
        payload = {}
        for name, sensor in SENSORS.items():
            payload[name] = patch_bin(stock[name], sensor)
            if args.self_test:
                verify_bin(stock[name], payload[name], sensor)
        result = patch_elf(stock[MAIN_SO], False)
        payload[MAIN_SO] = result[0]
        if args.self_test:
            verify_elf(stock[MAIN_SO], result, False)
        payload[INI] = patch_ini(stock[INI])
        if args.self_test:
            verify_ini(stock[INI], payload[INI])
        files = module_files(payload)
        zipped = make_zip(files)
        if args.self_test:
            verify_release_regressions(stock, payload, files)
            verify_zip(zipped, files, payload)
            verify_shell(stock, files)
        publish(args.output_dir.resolve(), files, zipped, args.self_test)
        print(f"{sha256(zipped).hexdigest()}  {args.output_dir / ARCHIVE}")
    except (OSError, ValueError, KeyError, struct.error, configparser.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
