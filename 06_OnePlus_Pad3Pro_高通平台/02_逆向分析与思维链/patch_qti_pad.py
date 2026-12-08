#!/usr/bin/env python3
"""Patch iceland CamX modules and build the Phase-A pure-VTS trial bundle.

JSON uses the sensor names icelandmain and icelandfront as top-level keys:
  {"icelandmain": {"driver": {"MCLK": 19200000, "maxGain": 64},
    "initSettings": [{"address": "0x37FA", "value": "0x19"}],
    "modes": {"2": {"fps": 80, "FLL": 1200,
      "registers": [{"action": "upsert", "address": "0x320E", "value": 4},
                    {"action": "insert", "index": 10, "address": "0x320F", "value": 176}]}}},
   "config": {"staticFPSRange": {"icelandmain": [[80, 80]]},
              "supportedCustomRawSizes": [[1920, 1080]]}}

Register actions: set (default, last existing match), upsert (set or append),
append, insert (index is a zero-based record position). For set/upsert an
optional index selects one exact existing record. Settings execute in order.
Mode fields update metadata. Set the corresponding sensor registers explicitly.
maxGain is derived from maxAnalogGain * maxDigitalGain. With only maxGain
given, the editor solves for maxDigitalGain using the selected analog limit.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from shutil import copy2
import struct
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
import parse_qti_sensormodule as qti


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STOCK_ROOT = ROOT / "01_\u56fa\u4ef6\u4e0e\u4f20\u611f\u5668\u5feb\u7167" / "pulled"
PHASE_A_OUT = ROOT / "04_\u5b9e\u673a\u538b\u6d4b\u4e0e\u8d85\u9891\u6570\u636e" / "phase_a_unlock"
CHIPS = {"icelandmain": 0xC658, "icelandfront": 0xD154}
CONFIG_NAME = "CameraHWConfiguration.config"
MODE_FIELDS = {
    "frameRate": (0x5C, "d"), "lineLengthPixelClock": (0x40, "I"),
    "frameLengthLines": (0x44, "I"), "outputPixelClk": (0x50, "I"),
    "settleTimeNs": (0x88, "I"),
}
MODE_ALIASES = {
    "fps": "frameRate", "LLP": "lineLengthPixelClock", "FLL": "frameLengthLines",
    "opPixelClk": "outputPixelClk", "outputPixelClockHz": "outputPixelClk",
    "capabilityCodes": "capability",
}
PHASE_A_TIMING = {
    "icelandmain": {1: (60, 1600), 2: (80, 1200), 3: (40, 2400)},
    "icelandfront": {1: (60, 1250), 2: (40, 1875)},
}
PHASE_A_FPS = {
    "icelandmain": [[40, 40], [48, 48], [50, 50], [30, 60], [60, 60], [80, 80]],
    "icelandfront": [[40, 40], [48, 48], [50, 50], [30, 60], [60, 60]],
}
PHASE_A_RAW = [[4160, 3120], [4160, 2336], [2104, 1560], [1920, 1080],
               [3264, 2448], [3264, 1840], [1632, 1224]]

require = qti.require


def uint(value, label: str, limit: int = 0xFFFFFFFF, minimum: int = 0) -> int:
    if isinstance(value, str):
        try:
            value = int(value, 16 if value.lower().startswith("0x") else 10)
        except ValueError:
            raise ValueError(f"{label}: invalid integer {value!r}") from None
    require(type(value) is int and minimum <= value <= limit,
            f"{label}: expected an integer from {minimum} to {limit}")
    return value


def number(value, label: str, minimum: float = 0.0) -> float:
    require(type(value) in (int, float) and math.isfinite(value) and value > minimum,
            f"{label}: expected a finite number greater than {minimum:g}")
    return float(value)


def keys(value, allowed, label: str) -> dict:
    require(isinstance(value, dict), f"{label}: expected an object")
    unexpected = set(value) - set(allowed)
    require(not unexpected, f"{label}: unknown keys {sorted(unexpected)}")
    return value


def array(value, label: str) -> list:
    require(isinstance(value, list), f"{label}: expected an array")
    return value


class ModuleEditor:
    """Plan all edits against original Data offsets, then relocate in one pass."""

    def __init__(self, blob: bytes, sensor: str):
        self.binary = qti.ModuleBinary(blob, strict_crc=True)
        self.driver = qti.decode_driver(self.binary)
        require(self.driver["slaveInfo"]["sensorId"] == CHIPS[sensor]
                and self.driver["slaveInfo"]["sensorName"] == sensor
                and self.binary.header["parser"].startswith("Parameter Parser V6.0.6"),
                f"unexpected sensor or parser version for {sensor}")
        self.symbols = self.binary.symbols.copy()
        self.ranges = Counter((pos, length) for pos, length, _ in self.symbols)
        self.edits: dict[tuple[int, int], bytes] = {}
        self.resized: dict[int, int] = {}
        self.tail = bytearray()
        self.empty_symbol = next(i for i, (_, length, canonical) in enumerate(self.symbols)
                                 if length == 0 and canonical == i)

    def edit(self, pos: int, length: int, payload: bytes) -> None:
        if self.binary.data[pos:pos + length] != payload:
            require((pos, length) not in self.edits, "duplicate planned data edit")
            self.edits[pos, length] = payload

    def write(self, file_offset: int, fmt: str, value) -> None:
        payload = struct.pack("<" + fmt, value)
        self.edit(file_offset - self.binary.data_start, len(payload), payload)

    def add_symbol(self, payload: bytes) -> int:
        if not payload:
            return self.empty_symbol
        index = len(self.symbols)
        self.symbols.append((self.binary.data_size + len(self.tail), len(payload), index))
        self.tail.extend(payload)
        return index

    def replace_symbol(self, index: int, payload: bytes) -> int:
        source, _ = self.binary.symbol(index)
        if payload == source:
            return index
        start, length, canonical = self.symbols[index]
        if length == 0 or canonical != index or self.ranges[start, length] != 1:
            return self.add_symbol(payload)
        if len(payload) != length:
            self.resized[index] = len(payload)
        self.edit(start, length, payload)
        return index

    def patch_table(self, owner: int, table: dict, actions) -> None:
        source, _ = self.binary.symbol(table["symbolID"])
        records = [bytearray(source[i:i + 60]) for i in range(0, len(source), 60)]
        # Keep pending edits attached to records so ordered actions can also
        # select rows added earlier in the same request.
        values: list[bytes | None] = [None] * len(records)
        for entry in array(actions, "registers"):
            keys(entry, {"action", "address", "value", "index", "delayMs"}, "register")
            action = entry.get("action", "set")
            require(action in ("set", "upsert", "append", "insert"), f"unknown register action {action!r}")
            addr = uint(entry.get("address"), "register address", 0xFFFF)
            value = struct.pack("<I", uint(entry.get("value"), "register value", 0xFF))
            explicit = "index" in entry
            index = uint(entry["index"], "register index", len(records)) if explicit else None
            if action in ("set", "upsert"):
                if explicit:
                    require(index < len(records) and qti.u32(records[index], 28) == addr,
                            f"register index {index} does not address 0x{addr:04X}")
                else:
                    index = next((i for i in range(len(records) - 1, -1, -1)
                                  if qti.u32(records[i], 28) == addr), None)
                if index is not None:
                    record = records[index]
                    require("delayMs" not in entry and struct.unpack_from("<III", record, 40)[:2] == (2, 1)
                            and qti.u32(record, 32) == 1 and qti.u32(record, 52) == 1,
                            f"register 0x{addr:04X}: set requires a single 16/8-bit write and preserves delay")
                    values[index] = value
                    continue
                require(action == "upsert", f"register 0x{addr:04X} not present in the selected table")
            require(explicit == (action == "insert"), f"{action}: index is required only for insert")
            index = index if explicit else len(records)
            z = self.empty_symbol
            delay = uint(entry.get("delayMs", 0), "delayMs")
            records.insert(index, bytearray(struct.pack("<15I", 56, 0, z, 0, z, 0, z,
                                                        addr, 1, 0, 2, 1, delay, 1, z)))
            values.insert(index, value)

        for record, value in zip(records, values):
            if value is None:
                continue
            value_id = qti.u32(record, 36)
            new_id = self.replace_symbol(value_id, value) if value_id else self.add_symbol(value)
            struct.pack_into("<I", record, 36, new_id)
        index = self.replace_symbol(table["symbolID"], b"".join(records))
        self.write(owner, "I", len(records))
        self.write(owner + 4, "I", index)

    def patch_mode(self, mode: dict, requested: dict) -> None:
        keys(requested, set(MODE_FIELDS) | set(MODE_ALIASES) | {"width", "height", "capability", "registers"},
             "resolution mode")
        mode_fields = {}
        for field, value in requested.items():
            normalized = MODE_ALIASES.get(field, field)
            require(normalized not in mode_fields or mode_fields[normalized] == value,
                    f"conflicting settings for {normalized}")
            mode_fields[normalized] = value
        location = mode["fileOffset"]
        for field, (offset, fmt) in MODE_FIELDS.items():
            if field in mode_fields:
                value = mode_fields[field]
                value = number(value, field) if fmt == "d" else uint(value, field, minimum=int(field != "settleTimeNs"))
                self.write(location + offset, fmt, value)
        for field, offset in (("width", 0x19), ("height", 0x1D)):
            if field in mode_fields:
                self.write(mode["streams"][0]["fileOffset"] + offset, "I", uint(mode_fields[field], field, minimum=1))
        if "capability" in mode_fields:
            values = [uint(value, "capability code") for value in array(mode_fields["capability"], "capability")]
            require(bool(values) and len(values) == len(set(values)), "capability requires unique codes")
            index = qti.u32(self.binary.blob, location + 0x110)
            new_id = self.replace_symbol(index, b"".join(struct.pack("<I", value) for value in values))
            self.write(location + 0x10C, "I", len(values))
            self.write(location + 0x110, "I", new_id)
        if "registers" in mode_fields:
            self.patch_table(location + 0x9C, mode["resSettings"], mode_fields["registers"])

    def patch_driver(self, fields: dict) -> None:
        keys(fields, {"maxGain", "maxAnalogGain", "maxDigitalGain", "maxLineCount", "MCLK"}, "driver")
        obj, location = self.binary.module(qti.SENSOR_DRIVER_HASH, 788)
        exposure = self.driver["exposureControlInfo"]
        analog, digital = (number(fields.get(key, exposure[key]), key)
                           for key in ("maxAnalogGain", "maxDigitalGain"))
        if "maxGain" in fields:
            total = number(fields["maxGain"], "maxGain")
            if "maxDigitalGain" not in fields:
                digital = total / analog
            require(math.isclose(analog * digital, total, rel_tol=1e-14),
                    "maxGain must equal maxAnalogGain * maxDigitalGain")
        require(analog >= 1 and digital >= 1 and math.isfinite(analog * digital),
                "analog and digital gain limits must each be at least 1 and have a finite product")
        self.write(location + 0x178, "d", analog)
        self.write(location + 0x180, "d", digital)
        if "maxLineCount" in fields:
            self.write(location + 0x19C, "I",
                       uint(fields["maxLineCount"], "maxLineCount", minimum=exposure["minLineCount"]))
        if "MCLK" in fields:
            power = [offset for offset, row in self.binary.counted(obj, 0x84, 16) if qti.u32(row, 4) == 0]
            require(len(power) == 1, "expected one MCLK entry in powerUpSequence")
            self.write(power[0] + 8, "I", uint(fields["MCLK"], "MCLK", minimum=1))

    def apply(self, spec: dict) -> bytes:
        keys(spec, {"driver", "modes", "initSettings"}, "sensor")
        self.patch_driver(spec.get("driver", {}))
        modes = {str(mode["resIndex"]): mode for mode in self.driver["resolutionData"]}
        for index, fields in keys(spec.get("modes", {}), modes, "modes").items():
            self.patch_mode(modes[index], fields)
        if "initSettings" in spec:
            obj, _ = self.binary.module(qti.SENSOR_DRIVER_HASH, 788)
            _, init = self.binary.counted(obj, 0x258, 24)[0]
            _, descriptor = self.binary.symbol(qti.u32(init, 0x14))
            self.patch_table(descriptor + 4, self.driver["registerTables"]["initSettings"], spec["initSettings"])
        return self.rebuild()

    def rebuild(self) -> bytes:
        binary = self.binary
        data = bytearray()
        cursor = delta = 0
        boundaries, shifts = [], []
        edits = sorted(self.edits)
        for offset, length in edits:
            payload = self.edits[offset, length]
            require(cursor <= offset and offset + length <= binary.data_size, "overlapping or out-of-range edits")
            data.extend(binary.data[cursor:offset])
            data.extend(payload)
            cursor = offset + length
            if len(payload) != length:
                delta += len(payload) - length
                boundaries.append(cursor)
                shifts.append(delta)
        data.extend(binary.data[cursor:])
        data.extend(self.tail)

        def relocated(offset: int) -> int:
            index = bisect_right(boundaries, offset)
            return offset + (shifts[index - 1] if index else 0)

        symbols = [(relocated(offset), self.resized.get(i, length), canonical)
                   for i, (offset, length, canonical) in enumerate(self.symbols)]
        sections = binary.header["sections"]
        module_section = sections["modules"]
        offset, size = module_section["fileOffset"], module_section["size"]
        modules = bytearray(binary.blob[offset:offset + size])
        for entry in range(0, size, 32):
            module_start = qti.u32(modules, entry + 20)
            struct.pack_into("<I", modules, entry + 20, relocated(module_start))
        replacements = {0: modules, 1: data, 3: b"".join(struct.pack("<III", *entry) for entry in symbols)}
        ordered = sorted(sections.values(), key=lambda section: section["fileOffset"])
        body = bytearray(binary.blob[:ordered[0]["fileOffset"]])
        cursor = len(body)
        directory = binary.header["sectionDirectoryOffset"]
        slots = {qti.u32(body, directory + i * 12): directory + i * 12 for i in range(len(ordered))}
        for section in ordered:
            kind, start, size = section["type"], section["fileOffset"], section["size"]
            body.extend(binary.blob[cursor:start])
            payload = replacements.get(kind, binary.blob[start:start + size])
            struct.pack_into("<III", body, slots[kind], kind, len(body), len(payload))
            body.extend(payload)
            cursor = start + size
        body.extend(binary.blob[cursor:binary.header["declaredBodySize"]])
        struct.pack_into("<I", body, 0x1C, len(body))
        result = bytes(body) + struct.pack("<Q", qti.camx_crc64(body))
        rebuilt = qti.ModuleBinary(result, strict_crc=True)
        qti.decode_driver(rebuilt)
        qti.decode_module(rebuilt)
        require(rebuilt.symbols == symbols, "rebuilt symbol table mismatch")
        edit_ends = [start + length for start, length in edits]
        edit_starts = [start for start, _ in edits]
        for i, (start, length, canonical) in enumerate(binary.symbols):
            pos = bisect_right(edit_ends, start)
            if length and (pos == len(edit_starts) or edit_starts[pos] >= start + length):
                require(rebuilt.symbol(i)[0] == binary.symbol(i)[0], f"untouched symbol {i} changed")
            require(rebuilt.symbols[i][:2] == rebuilt.symbols[canonical][:2], f"alias {i} diverged")
        return result


SECTION = re.compile(rb"(?m)^\[([^\]\r\n]+)\][ \t]*(?:\r?\n|$)")
RAW_ROW = re.compile(rb"(?m)^([ \t]*ImageSizes\[)(\d+)(\][ \t]*=[ \t]*)(\d+)([ \t]*;[ \t]*)(\d+)[^\r\n]*(\r?\n|$)")


def config_parts(blob: bytes) -> list[tuple[bytes, bytes]]:
    headers = list(SECTION.finditer(blob))
    require(bool(headers), "config has no sections")
    ends = [m.start() for m in headers[1:]] + [len(blob)]
    return [(b"", blob[:headers[0].start()])] + [(m[1], blob[m.start():end]) for m, end in zip(headers, ends)]


def pairs(value, label: str) -> list[tuple[int, int]]:
    items = []
    for item in array(value, label):
        require(isinstance(item, list) and len(item) == 2, f"{label}: expected [integer, integer]")
        items.append(tuple(uint(n, label, minimum=1) for n in item))
    return items


def fps_row(section: bytes, sensor: str) -> re.Match:
    pattern = rb"(?m)^([ \t]*Item\[" + sensor.encode("ascii") + rb"\][ \t]*=[ \t]*)([0-9]+(?:[ \t]*;[ \t]*[0-9]+)*)(?=[ \t]*(?:#|\r?$))"
    matches = list(re.finditer(pattern, section))
    require(len(matches) == 1, f"expected one StaticFPSRange row for {sensor}")
    return matches[0]


def patch_config(blob: bytes, spec: dict) -> bytes:
    keys(spec, {"staticFPSRange", "supportedCustomRawSizes"}, "config")
    parts = config_parts(blob)
    index = {}
    for i, (name, _) in enumerate(parts):
        if name in (b"StaticFPSRange", b"SupportedCustomRawSizes"):
            require(name not in index, f"duplicate config section {name!r}")
            index[name] = i
    if "staticFPSRange" in spec:
        name = b"StaticFPSRange"
        section = parts[index[name]][1]
        for sensor, value in keys(spec["staticFPSRange"], CHIPS, "staticFPSRange").items():
            match = fps_row(section, sensor)
            old = tuple(map(int, match[2].split(b";")))
            require(len(old) % 2 == 0, f"odd number of stock FPS values for {sensor}")
            seen = set(zip(old[::2], old[1::2]))
            add = []
            for lo, hi in pairs(value, sensor):
                require(lo <= hi, f"reversed FPS range for {sensor}: {lo}..{hi}")
                if (lo, hi) not in seen:
                    add.extend((lo, hi))
                    seen.add((lo, hi))
            suffix = b"".join(b"; " + str(n).encode("ascii") for n in add)
            section = section[:match.end(2)] + suffix + section[match.end(2):]
        parts[index[name]] = (name, section)
    if "supportedCustomRawSizes" in spec:
        name = b"SupportedCustomRawSizes"
        section = parts[index[name]][1]
        rows = list(RAW_ROW.finditer(section))
        indices = {int(row[2]) for row in rows}
        require(rows and len(indices) == len(rows), "missing or duplicate ImageSizes rows")
        seen = {(int(row[4]), int(row[6])) for row in rows}
        row = rows[-1]
        ending = row[7] or (b"\r\n" if b"\r\n" in section else b"\n")
        additions = []
        next_index = max(indices) + 1
        for width, height in pairs(spec["supportedCustomRawSizes"], "supportedCustomRawSizes"):
            if (width, height) in seen:
                continue
            additions.append(row[1] + str(next_index).encode("ascii") + row[3]
                             + str(width).encode("ascii") + row[5] + str(height).encode("ascii") + ending)
            seen.add((width, height))
            next_index += 1
        if additions:
            insert = (b"" if row[7] else ending) + b"".join(additions)
            section = section[:row.end()] + insert + section[row.end():]
            parts[index[name]] = (name, section)
    return b"".join(part for _, part in parts)


EXPOSURE_START, EXPOSURE_END = 0x5BA4, 0x5C94
FRONT_LITERAL = 0x14CC
# 32.0 is outside FMOV's immediate range. The LDRs use the same aligned
# read-only ELF padding word, and FCVT uses the already loaded s2.
CLAMP_WORDS = {
    0x5BC8: (0x1E261002, 0x1CFDC822, "fmov s2, #16.00000000", "ldr s2, #0x14cc"),
    0x5BD4: (0x1E661002, 0x1E22C042, "fmov d2, #16.00000000", "fcvt d2, s2"),
    0x5BF0: (0x52880008, 0x52900008, "mov w8, #0x4000", "mov w8, #0x8000"),
    0x5BF4: (0x1E261004, 0x1CFDC6C4, "fmov s4, #16.00000000", "ldr s4, #0x14cc"),
    0x5C00: (0x7140107F, 0x7140207F, "cmp w3, #4, lsl #12", "cmp w3, #8, lsl #12"),
}


def elf_offset(blob: bytes, va: int, length: int, flags: int) -> int:
    require(blob[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", blob, 16) == (3, 183),
            "expected a little-endian AArch64 shared ELF")
    ph_off, = struct.unpack_from("<Q", blob, 32)
    entsize, count = struct.unpack_from("<HH", blob, 54)
    require(entsize == 56, "unexpected ELF program header size")
    for i in range(count):
        kind, access, start, address, _, file_size, _, _ = struct.unpack_from("<II6Q", blob, ph_off + i * entsize)
        if kind == 1 and access == flags and address <= va and va + length <= address + file_size:
            offset = start + va - address
            require(offset + length <= len(blob), "ELF mapping extends beyond file")
            return offset
    raise ValueError(f"no matching file-backed ELF segment for VA 0x{va:X}")


def unlock_front(blob: bytes) -> bytes:
    digest = sha256(blob).hexdigest()
    if digest == qti.FRONT_32X_SHA256:
        return blob
    profile = qti.SENSOR_LIBRARIES[CHIPS["icelandfront"]]
    require(digest == profile["sha256"], "front ELF does not match the verified stock build")
    literal_offset = elf_offset(blob, FRONT_LITERAL, 4, 4)
    require(blob[literal_offset:literal_offset + 4] == b"\0" * 4, "front literal padding differs")
    section_offset, = struct.unpack_from("<Q", blob, 40)
    section_stride, section_count = struct.unpack_from("<HH", blob, 58)
    require(section_stride == 64 and section_count > 0, "unexpected ELF section table")
    for i in range(section_count):
        _, kind, _, _, offset, size = struct.unpack_from("<II4Q", blob, section_offset + i * section_stride)
        require(kind == 8 or size == 0 or offset + size <= literal_offset or offset >= literal_offset + 4,
                "front literal overlaps an ELF section")
    table = profile["coarseTableOffset"]
    require(struct.unpack_from("<II", blob, table + 5 * 8) == (32768, 0x1F), "stock 32x entry missing")
    output = bytearray(blob)
    for va, (old, new, _, _) in CLAMP_WORDS.items():
        offset = elf_offset(blob, va, 4, 5)
        require(qti.u32(blob, offset) == old, f"front clamp preimage mismatch at 0x{va:X}")
        struct.pack_into("<I", output, offset, new)
    struct.pack_into("<f", output, literal_offset, 32.0)
    require(sha256(output).hexdigest() == qti.FRONT_32X_SHA256, "unexpected patched front SHA-256")
    return bytes(output)


def verify_exposure(blob: bytes, unlocked: bool) -> list[str]:
    try:
        from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs
    except ImportError:
        raise ValueError("--self-test requires the Capstone Python package") from None
    start = elf_offset(blob, EXPOSURE_START, EXPOSURE_END - EXPOSURE_START, 5)
    cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    decoded = list(cs.disasm(blob[start:start + EXPOSURE_END - EXPOSURE_START], EXPOSURE_START))
    require([ins.address for ins in decoded] == list(range(EXPOSURE_START, EXPOSURE_END, 4)),
            "Capstone did not decode the full CalculateExposure function")
    by_address = {ins.address: f"{ins.mnemonic} {ins.op_str}" for ins in decoded}
    lines = []
    for address, (old_word, new_word, old, new) in CLAMP_WORDS.items():
        offset = start + address - EXPOSURE_START
        require(by_address[address] == (new if unlocked else old)
                and qti.u32(blob, offset) == (new_word if unlocked else old_word),
                f"unexpected disassembly at 0x{address:X}: {by_address[address]}")
        lines.append(f"0x{address:04X} {by_address[address]}")
    return lines


def verify_front_coarse_loop(blob: bytes) -> None:
    from capstone import CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN, Cs

    start, end = 0x5F18, 0x5F3C
    offset = elf_offset(blob, start, end - start, 5)
    decoded = {ins.address: f"{ins.mnemonic} {ins.op_str}"
               for ins in Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN).disasm(blob[offset:offset + end - start], start)}
    expected = {
        0x5F18: "mov w9, #5", 0x5F20: "adr x8, #0x1b30",
        0x5F28: "ldr w10, [x8, x10]", 0x5F2C: "cmp w3, w10",
        0x5F30: "b.hs #0x5f4c", 0x5F34: "subs w9, w9, #1", 0x5F38: "b.hi #0x5f24",
    }
    require(all(decoded.get(address) == value for address, value in expected.items()),
            "front coarse selection no longer starts at stock table index 5")


def phase_a() -> dict:
    result = {}
    for sensor, modes in PHASE_A_TIMING.items():
        front = sensor == "icelandfront"
        result[sensor] = {
            "driver": {"maxAnalogGain": 32 if front else 16,
                       "maxDigitalGain": 2 if front else 4, "maxGain": 64, "maxLineCount": 65500},
            "modes": {
                str(index): {"frameRate": fps, "frameLengthLines": fll, "registers": [
                    {"action": "upsert", "address": 0x320E, "value": fll >> 8},
                    {"action": "upsert", "address": 0x320F, "value": fll & 0xFF},
                ]} for index, (fps, fll) in modes.items()
            },
        }
    result["config"] = {"staticFPSRange": PHASE_A_FPS, "supportedCustomRawSizes": PHASE_A_RAW}
    return result


def module_name(sensor: str) -> str:
    return f"com.qti.sensormodule.{sensor}.bin"


def library_name(sensor: str) -> str:
    return f"com.qti.sensor.{sensor}.so"


def source_path(root: Path, name: str) -> Path:
    subdir = "odm_cfg" if name == CONFIG_NAME else "odm_cam"
    for path in (root / name, root / subdir / name):
        if path.is_file():
            return path.resolve()
    raise ValueError(f"input missing: {name} under {root}")


def build(root: Path, spec: dict, front_unlock: bool) -> dict[str, tuple[Path, bytes]]:
    files = {}
    for name, request in keys(spec, set(CHIPS) | {"config"}, "patch spec").items():
        filename = CONFIG_NAME if name == "config" else module_name(name)
        source = source_path(root, filename)
        blob = source.read_bytes()
        patched = patch_config(blob, request) if name == "config" else ModuleEditor(blob, name).apply(request)
        files[filename] = (source, patched)
    if front_unlock:
        filename = library_name("icelandfront")
        source = source_path(root, filename)
        files[filename] = (source, unlock_front(source.read_bytes()))
    return files


def verify_bins(directory: Path) -> None:
    for path in sorted(directory.glob("com.qti.sensormodule.*.bin")):
        result = qti.parse(path, strict_crc=True)
        require(result["header"]["crc64"]["valid"], f"{path.name}: strict parse failed")


def publish(files: dict[str, tuple[Path, bytes]], output: Path) -> None:
    require(output.is_relative_to(ROOT) and output != ROOT, "output directory must be inside the project")
    for name, (source, _) in files.items():
        target = (output / name).resolve()
        require(target.is_relative_to(ROOT) and target != source, f"refusing to overwrite input {source}")
        require(not (output / name).is_symlink(), f"output filename is a symlink: {name}")
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.exists():
        # Build and verify on the same volume, then publish the entire new directory.
        with TemporaryDirectory(prefix=".patch_qti_pad-", dir=output.parent) as temp:
            staged = Path(temp) / "bundle"
            staged.mkdir()
            for name, (_, blob) in files.items():
                (staged / name).write_bytes(blob)
            verify_bins(staged)
            staged.rename(output)
        return
    require(output.is_dir(), f"output is not a directory: {output}")
    lock = output / ".patch_qti_pad.lock"
    lock.open("xb").close()
    try:
        with TemporaryDirectory(prefix=".patch_qti_pad-", dir=output) as temp:
            staged = Path(temp)
            for name, (_, blob) in files.items():
                (staged / name).write_bytes(blob)
            for path in staged.glob("com.qti.sensormodule.*.bin"):
                sibling = path.name.replace(".sensormodule.", ".sensor.").replace(".bin", ".so")
                existing = output / sibling
                if sibling not in files and existing.is_file():
                    (staged / sibling).write_bytes(existing.read_bytes())
            verify_bins(staged)
            backups = staged / "originals"
            backups.mkdir()
            for name in files:
                target = output / name
                if target.exists():
                    require(target.is_file(), f"output target is not a regular file: {target}")
                    copy2(target, backups / name)
            committed = []
            try:
                for name in files:
                    os.replace(staged / name, output / name)
                    committed.append(name)
            except OSError:
                for name in reversed(committed):
                    backup = backups / name
                    if backup.exists():
                        os.replace(backup, output / name)
                    else:
                        (output / name).unlink()
                raise
    finally:
        lock.unlink()


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def merge_spec(base: dict, override: dict) -> None:
    for name, spec in keys(override, set(CHIPS) | {"config"}, "patch spec").items():
        target = base.setdefault(name, {})
        if name == "config":
            for field, value in keys(spec, {"staticFPSRange", "supportedCustomRawSizes"}, "config").items():
                if field == "staticFPSRange":
                    rows = target.setdefault(field, {})
                    for sensor, entries in keys(value, CHIPS, field).items():
                        rows.setdefault(sensor, []).extend(array(entries, sensor))
                else:
                    target.setdefault(field, []).extend(array(value, field))
            continue
        for section, values in keys(spec, {"driver", "modes", "initSettings"}, "sensor").items():
            if section == "initSettings":
                target.setdefault(section, []).extend(array(values, section))
            elif section == "driver":
                target.setdefault(section, {}).update(keys(
                    values, {"maxGain", "maxAnalogGain", "maxDigitalGain", "maxLineCount", "MCLK"}, "driver"))
            else:
                require(isinstance(values, dict), "modes: expected an object")
                for idx, fields in values.items():
                    mode = target.setdefault("modes", {}).setdefault(idx, {})
                    normalized = {}
                    allowed = set(MODE_FIELDS) | set(MODE_ALIASES) | {"width", "height", "capability", "registers"}
                    for field, value in keys(fields, allowed, "resolution mode").items():
                        field = MODE_ALIASES.get(field, field)
                        require(field not in normalized or normalized[field] == value, f"conflicting settings for {field}")
                        normalized[field] = value
                    registers = normalized.pop("registers", None)
                    mode.update(normalized)
                    if registers is not None:
                        mode.setdefault("registers", []).extend(array(registers, "registers"))


def flag_override(expression: str, register: bool) -> dict:
    left, sep, raw = expression.partition("=")
    path = left.split(".")
    require(sep and len(path) == 3 and path[0] in CHIPS, "expected SENSOR.SCOPE.FIELD=VALUE")
    sensor, scope, field = path
    if register:
        action = {"action": "upsert", "address": field, "value": raw}
        if scope == "init":
            return {sensor: {"initSettings": [action]}}
        scope = str(uint(scope, "mode index"))
        return {sensor: {"modes": {scope: {"registers": [action]}}}}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = raw
    if scope == "driver":
        return {sensor: {"driver": {field: value}}}
    scope = str(uint(scope, "mode index"))
    return {sensor: {"modes": {scope: {field: value}}}}


def register_rows(table: dict) -> list[tuple]:
    return [(row["address"], tuple(row["values"]), row["addressType"], row["dataType"],
             row["delayMs"], row["operation"], tuple(row["auxiliaryWords"])) for row in table["writes"]]


def check_phase_modes(sensor: str, before: dict, after: dict) -> None:
    stock, patched = (decoded["SensorDriverData"] for decoded in (before, after))
    front = sensor == "icelandfront"
    expected = (32, 2, 64, 65500) if front else (16, 4, 64, 65500)
    fields = ("maxAnalogGain", "maxDigitalGain", "maxGain", "maxLineCount")
    require(tuple(patched["exposureControlInfo"][key] for key in fields) == expected, "Phase-A AE mismatch")
    require(stock["slaveInfo"]["powerUpSequence"] == patched["slaveInfo"]["powerUpSequence"],
            "Phase A changed the power-up sequence")
    for name, table in stock["registerTables"].items():
        tables = [table] if isinstance(table, dict) else table
        actual = patched["registerTables"][name]
        actual = [actual] if isinstance(actual, dict) else actual
        require([register_rows(t) for t in actual] == [register_rows(t) for t in tables],
                f"Phase A changed {name}")
    require({k: register_rows(t) for k, t in stock["additionalRegisterArrays"].items()}
            == {k: register_rows(t) for k, t in patched["additionalRegisterArrays"].items()},
            "Phase A changed other register arrays")

    for old, new in zip(stock["resolutionData"], patched["resolutionData"], strict=True):
        idx = old["resIndex"]
        rows = register_rows(old["resSettings"])
        timing = PHASE_A_TIMING[sensor].get(idx)
        expected_meta = bytearray.fromhex(old["wireHex"])
        if timing:
            fps, fll = timing
            for address, value in ((0x320E, fll >> 8), (0x320F, fll & 0xFF)):
                pos = next((i for i, row in enumerate(rows) if row[0] == address), None)
                if pos is None:
                    rows.append((address, (value,), 2, 1, 0, 1, (0, 0, 0)))
                else:
                    rows[pos] = rows[pos][:1] + ((value,),) + rows[pos][2:]
            struct.pack_into("<I", expected_meta, 0x44, fll)
            struct.pack_into("<d", expected_meta, 0x5C, fps)
            struct.pack_into("<I", expected_meta, 0x9C, len(rows))
        require(bytes.fromhex(new["wireHex"]) == expected_meta, f"{sensor} mode {idx}: metadata diff")
        require(register_rows(new["resSettings"]) == rows, f"{sensor} mode {idx}: register diff")
        require([s["wireHex"] for s in old["streams"]] == [s["wireHex"] for s in new["streams"]],
                f"{sensor} mode {idx}: stream metadata diff")
        require(new["vtPixelClockHzDerived"] == old["vtPixelClockHzDerived"],
                f"{sensor} mode {idx}: derived VT clock changed")


def check_editor_features(sensor: str, raw: bytes) -> None:
    names = ("frameRate", "lineLengthPixelClock", "frameLengthLines", "outputPixelClockHz",
             "settleWireValue", "width", "height", "capabilityCodes")
    for alias in ("opPixelClk", "outputPixelClk"):
        spec = {"driver": {"MCLK": 20000000, "maxGain": 48, "maxAnalogGain": 12, "maxLineCount": 65501},
                "modes": {"0": {"fps": 31.25, "LLP": 1620, "FLL": 3400, alias: 312000000,
                                "settleTimeNs": 47, "width": 1920, "height": 1080, "capability": [0, 1, 2],
                                "registers": [
                                    {"action": "insert", "index": 3, "address": "0x37FA", "value": "0x19"},
                                    {"address": "0x37FA", "value": "0x1A"},
                                    {"action": "set", "address": "0x3200", "value": 2},
                                ]}},
                "initSettings": [{"action": "insert", "index": 2, "address": "0x320C", "value": 4, "delayMs": 1},
                                 {"address": "0x36EA", "value": "0x12"},
                                 {"address": "0x37FA", "value": "0x13"},
                                 {"action": "append", "address": "0x320F", "value": 176}]}
        output = ModuleEditor(raw, sensor).apply(spec)
        require(ModuleEditor(output, sensor).apply({}) == output, "rebuild of patched input changed bytes")
        before, after = (qti.decode_driver(qti.ModuleBinary(blob, True)) for blob in (raw, output))
        mode = after["resolutionData"][0]
        require(tuple(mode[key] for key in names) == (31.25, 1620, 3400, 312000000, 47, 1920, 1080, [0, 1, 2]),
                "mode field sweep round-trip failed")
        require(after["slaveInfo"]["mclkHz"] == 20000000
                and tuple(after["exposureControlInfo"][k]
                          for k in ("maxGain", "maxAnalogGain", "maxDigitalGain", "maxLineCount"))
                == (48, 12, 4, 65501), "driver field sweep round-trip failed")
        rows = register_rows(before["resolutionData"][0]["resSettings"])
        rows[0] = rows[0][:1] + ((2,),) + rows[0][2:]
        rows.insert(3, (0x37FA, (0x1A,), 2, 1, 0, 1, (0, 0, 0)))
        require(register_rows(mode["resSettings"]) == rows, "inserted mode register diff")
        rows = register_rows(before["registerTables"]["initSettings"])
        for addr, value in ((0x36EA, 0x12), (0x37FA, 0x13)):
            pos = max(i for i, row in enumerate(rows) if row[0] == addr)
            rows[pos] = rows[pos][:1] + ((value,),) + rows[pos][2:]
        rows.insert(2, (0x320C, (4,), 2, 1, 1, 1, (0, 0, 0)))
        rows.append((0x320F, (176,), 2, 1, 0, 1, (0, 0, 0)))
        require(register_rows(after["registerTables"]["initSettings"]) == rows, "inserted init register diff")
        for old, new in zip(before["resolutionData"][1:], after["resolutionData"][1:], strict=True):
            require(old["capabilityCodes"] == new["capabilityCodes"]
                    and register_rows(old["resSettings"]) == register_rows(new["resSettings"]),
                    "shared symbol edit affected another mode")


def self_test(root: Path) -> list[str]:
    spec = phase_a()
    files = build(root, spec, front_unlock=True)
    messages = []
    with TemporaryDirectory(prefix=".patch_qti_pad-test-", dir=HERE) as temp:
        staged = Path(temp)
        for name, (_, data) in files.items():
            (staged / name).write_bytes(data)
        verify_bins(staged)
        for sensor in CHIPS:
            name = module_name(sensor)
            source, rebuilt = files[name]
            raw = source.read_bytes()
            require(ModuleEditor(raw, sensor).apply({}) == raw, f"{sensor}: no-op isn't byte-identical")
            require(qti.camx_crc64(raw[:-8]) == struct.unpack_from("<Q", raw, len(raw) - 8)[0], "stock CRC mismatch")
            damaged = bytearray(rebuilt)
            damaged[-1] ^= 1
            try:
                qti.ModuleBinary(damaged, strict_crc=True)
            except ValueError as error:
                require("CRC64 mismatch" in str(error), f"wrong CRC failure: {error}")
            else:
                raise ValueError("strict parser accepted a damaged CRC")
            before = qti.parse(source)
            after = qti.parse(staged / name)
            check_phase_modes(sensor, before, after)
            for label in ("CameraModuleData", "EEPROMDriverData"):
                if label in before:
                    require(after[label]["wireHex"] == before[label]["wireHex"], f"{label} changed")
            check_editor_features(sensor, raw)
            messages.append(f"{sensor}: CRC64 {after['header']['crc64']['stored']}, exact register diffs, splice and field sweep PASS")
        source, result = files[CONFIG_NAME]
        config = source.read_bytes()
        old, new = config_parts(config), config_parts(result)
        require(len(old) == len(new), "config section count changed")
        allowed = {b"StaticFPSRange", b"SupportedCustomRawSizes"}
        for (name, previous), (new_name, current) in zip(old, new, strict=True):
            require(name == new_name and (name in allowed or previous == current), f"unexpected config diff {name!r}")
        for sensor, fps in PHASE_A_FPS.items():
            row = fps_row(dict(new)[b"StaticFPSRange"], sensor)
            stock_row = fps_row(dict(old)[b"StaticFPSRange"], sensor)
            require(row[2] == stock_row[2] + b"".join(f"; {n}".encode() for pair in fps for n in pair),
                    f"{sensor}: Phase-A FPS row differs")
        require({(int(row[4]), int(row[6])) for row in RAW_ROW.finditer(dict(new)[b"SupportedCustomRawSizes"])}
                == set(map(tuple, PHASE_A_RAW)), "Phase-A RAW size list differs")
        require(patch_config(result, spec["config"]) == result, "config patch is not idempotent")
        messages.append(f"Config: {len(old) - 1 - len(allowed)} other sections byte-identical, 7 RAW sizes")

        rear = source_path(root, library_name("icelandmain")).read_bytes()
        front_stock, front = files[library_name("icelandfront")]
        stock = front_stock.read_bytes()
        rear_lines = verify_exposure(rear, False)
        require(rear_lines == verify_exposure(stock, False), "stock clamp disassembly differs between sensors")
        patch_lines = verify_exposure(front, True)
        verify_front_coarse_loop(front)
        locations = {elf_offset(stock, address, 4, 5) for address in CLAMP_WORDS}
        locations.add(elf_offset(stock, FRONT_LITERAL, 4, 4))
        allowed_bytes = {i for location in locations for i in range(location, location + 4)}
        require(len(front) == len(stock)
                and all(i in allowed_bytes for i, (a, b) in enumerate(zip(stock, front)) if a != b)
                and unlock_front(front) == front, "unexpected front ELF byte diff")
        profile = qti.gain_profile(0xD154, staged / library_name("icelandfront"))
        exposure = qti.exposure_example(profile, 32, 100, 1250)
        require(exposure["analogQ10"] == 32768 and (0x3E08, 0x1F) in exposure["registerData"],
                "32x coarse register selection failed")
        messages.append("CalculateExposure stock rear + front (Capstone): " + " | ".join(rear_lines))
        messages.append("CalculateExposure patched front (Capstone): " + " | ".join(patch_lines))
        messages.append("Front: 32.0 literal, q=32768, coarse 0x3E08=0x1F, exact ELF diff PASS")
    return messages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", type=Path, default=STOCK_ROOT, help="stock pulled root or a flat input directory")
    parser.add_argument("--output-dir", type=Path, help="directory inside the project for patched files")
    parser.add_argument("--phase-a", action="store_true", help="build the pure-VTS bundle including the front 32x patch")
    parser.add_argument("--self-test", action="store_true", help="verify parser, CRC, registers, config and both ELF disassemblies")
    parser.add_argument("--unlock-front-32x", action="store_true", help="apply the verified front CalculateExposure patch")
    parser.add_argument("--json", "--config", type=Path, dest="json_path", help="JSON patch specification")
    parser.add_argument("--set", metavar="SENSOR.SCOPE.FIELD=VALUE", action="append", default=[],
                        help="change a mode index or driver field (e.g. icelandmain.2.fps=80)")
    parser.add_argument("--reg", metavar="SENSOR.SCOPE.ADDR=VALUE", action="append", default=[],
                        help="upsert a register in a mode index or init (e.g. icelandmain.init.0x37FA=0x19)")
    args = parser.parse_args()
    overrides = args.json_path or args.set or args.reg
    write = args.phase_a or args.unlock_front_32x or overrides
    if not write and not args.self_test:
        parser.error("select --phase-a, --self-test, --unlock-front-32x, --json, --set or --reg")
    if write and not args.output_dir and (not args.phase_a or overrides):
        parser.error("--output-dir is required for custom patches")
    root = args.input_dir.resolve()
    try:
        spec = phase_a() if args.phase_a else {}
        if args.json_path:
            merge_spec(spec, json.loads(args.json_path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object))
        for expressions, register in ((args.set, False), (args.reg, True)):
            for expression in expressions:
                merge_spec(spec, flag_override(expression, register))
        if args.self_test:
            print("\n".join(self_test(root)))
        if write:
            output = args.output_dir.resolve() if args.output_dir else PHASE_A_OUT
            files = build(root, spec, front_unlock=args.phase_a or args.unlock_front_32x)
            require(bool(files), "patch spec does not select any input")
            publish(files, output)
            for name, (_, blob) in files.items():
                print(f"{name} ({len(blob):,} bytes)")
            print(output)
    except (OSError, ValueError, OverflowError, KeyError, struct.error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
