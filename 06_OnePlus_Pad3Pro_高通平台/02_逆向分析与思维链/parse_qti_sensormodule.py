#!/usr/bin/env python3
"""Decode the CamX v6 sensormodule schema used by the PLK110 stock modules."""

from __future__ import annotations

import argparse
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys


MAGIC = b"QTI Chromatix Header"
SECTION_NAMES = {0: "modules", 1: "data", 2: "modes", 3: "symbols"}
SENSOR_DRIVER_HASH = 0xA6256B090AD345A1
CAMERA_MODULE_HASH = 0xBEB556AC345F3C84
EEPROM_DRIVER_HASH = 0xB79D191EB96D7E63
PD_CONFIG_HASH = 0xB8BA2D73E09014CF
PROFILES = {0xC658: "SmartSens SC1320CS", 0xD154: "SmartSens SC820CS"}
SENSOR_LIBRARIES = {
    0xC658: {
        "sha256": "47e9a8e046a23c3d1136ba8120dd9147ac657f4861a7eb2437661b47059a5bd0",
        "getAPIs": 0x6144, "coarseTableOffset": 0x1B38, "analogRegister": 0x3E09,
        "coarseTable": ((1024, 0), (2048, 8), (4096, 9), (8192, 11), (16384, 15)),
    },
    0xD154: {
        "sha256": "ff9e786b78bd511b23bb63d07be8ed7888801f5ddf37319feaf4d0fa0070fd83",
        "getAPIs": 0x6154, "coarseTableOffset": 0x1B30, "analogRegister": 0x3E08,
        "coarseTable": ((1024, 0), (2048, 8), (4096, 9), (8192, 11), (16384, 15), (32768, 31)),
    },
}
CRC_POLYNOMIAL = 0x42F0E1EBA9EA3693
CRC_MASK = (1 << 64) - 1
FRONT_32X_SHA256 = "fb1dce78438ac42f3f0a6177b23ba2a431cf46df37de4b052df3c834dc1321bd"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def f64(data: bytes, offset: int) -> float:
    return struct.unpack_from("<d", data, offset)[0]


def text(data: bytes) -> str:
    return data.split(b"\0", 1)[0].decode("ascii")


@lru_cache(maxsize=1)
def crc_table() -> tuple[int, ...]:
    entries = []
    for initial in range(256):
        value = initial
        for _ in range(8):
            value = (value >> 1) ^ (CRC_POLYNOMIAL if value & 1 else 0)
        entries.append(value)
    return tuple(entries)


def camx_crc64(body: bytes) -> int:
    """Match ParserCRC64::GetCRC, including its four encoded length bytes."""
    table = crc_table()
    value = CRC_MASK
    for byte in body + struct.pack("<I", len(body)):
        value = (value >> 8) ^ table[(value ^ byte) & 0xFF]
    return value ^ CRC_MASK


class ModuleBinary:
    def __init__(self, blob: bytes, strict_crc: bool):
        require(len(blob) >= 0xA8 + 8 and blob[:len(MAGIC)] == MAGIC,
                "expected a QTI Chromatix header")
        declared_size = u32(blob, 0x1C)
        require(declared_size == len(blob) - 8, "v6 body length differs from header")
        version = struct.unpack_from("<HHI", blob, 0x20)
        require(version == (6, 0, 0), f"unsupported container version {version}")
        flags, directory_offset, section_count = struct.unpack_from("<QII", blob, 0x98)
        require(directory_offset >= 0xA8 and section_count == 4
                and directory_offset + section_count * 12 <= declared_size,
                "invalid v6 section directory")
        expected = struct.unpack_from("<Q", blob, declared_size)[0]
        calculated = camx_crc64(blob[:declared_size])
        require(not strict_crc or expected == calculated,
                f"CRC64 mismatch: stored 0x{expected:016X}, calculated 0x{calculated:016X}")
        sections = {}
        for index in range(section_count):
            kind, start, length = struct.unpack_from("<III", blob, directory_offset + index * 12)
            require(kind in SECTION_NAMES and kind not in sections
                    and start >= directory_offset + section_count * 12
                    and start + length <= declared_size, "invalid section")
            sections[kind] = (start, length)
        ranges = sorted((start, start + length) for start, length in sections.values())
        require(all(left[1] <= right[0] for left, right in zip(ranges, ranges[1:])),
                "overlapping sections")

        self.blob = blob
        self.data_start, self.data_size = sections[1]
        self.data = blob[self.data_start:self.data_start + self.data_size]
        self.sym_start, sym_size = sections[3]
        require(sym_size % 12 == 0, "symbol table size is not a multiple of 12")
        self.symbols = list(struct.iter_unpack("<III", blob[self.sym_start:self.sym_start + sym_size]))
        for offset, size, canonical in self.symbols:
            require(offset + size <= self.data_size and canonical < len(self.symbols),
                    "symbol outside data section or canonical ID out of range")

        mod_start, mod_size = sections[0]
        require(mod_size % 32 == 0, "module directory entry size is not 32")
        self.modules = {}
        for fields in struct.iter_unpack("<Q6I", blob[mod_start:mod_start + mod_size]):
            name_hash, version_word, word2, mode, offset, size, global_id = fields
            require(offset + size <= self.data_size, "module outside data section")
            require(name_hash not in self.modules, "duplicate module name hash")
            self.modules[name_hash] = {
                "nameHash": f"0x{name_hash:016X}", "versionWord": version_word,
                "typeWord": word2, "modeIndex": mode, "dataRelativeOffset": offset,
                "fileOffset": self.data_start + offset, "size": size, "globalID": global_id,
            }

        self.header = {
            "magic": text(blob[:0x1C]), "declaredBodySize": declared_size, "fileSize": len(blob),
            "version": ".".join(map(str, version)), "parser": text(blob[0x28:0x58]),
            "binaryTag": text(blob[0x58:0x98]), "flags": flags,
            "sectionDirectoryOffset": directory_offset,
            "sections": {SECTION_NAMES[k]: {"type": k, "fileOffset": start, "size": size}
                         for k, (start, size) in sections.items()},
            "symbolCount": len(self.symbols), "sha256": sha256(blob).hexdigest(),
            "crc64": {"fileOffset": declared_size, "stored": f"0x{expected:016X}",
                      "computed": f"0x{calculated:016X}", "valid": expected == calculated},
        }

    def symbol(self, index: int) -> tuple[bytes, int]:
        require(0 <= index < len(self.symbols), f"invalid symbol {index}")
        offset, size, _ = self.symbols[index]
        return self.data[offset:offset + size], self.data_start + offset

    def module(self, name_hash: int, size: int) -> tuple[bytes, int]:
        require(name_hash in self.modules, f"missing module 0x{name_hash:016X}")
        entry = self.modules[name_hash]
        require(entry["size"] == size, f"unsupported object size for 0x{name_hash:016X}")
        offset = entry["dataRelativeOffset"]
        body = self.data[offset:offset + size]
        require(u32(body, 0) == size - 4, "invalid serialized object length")
        return body, entry["fileOffset"]

    def counted(self, data: bytes, reference: int, stride: int) -> list[tuple[int, bytes]]:
        count, index = struct.unpack_from("<II", data, reference)
        payload, file_offset = self.symbol(index)
        require(len(payload) == count * stride,
                f"symbol {index}: size {len(payload)} differs from {count} x {stride}")
        return [(file_offset + pos, payload[pos:pos + stride])
                for pos in range(0, len(payload), stride)]

    def register_table(self, data: bytes, reference: int) -> dict:
        count, index = struct.unpack_from("<II", data, reference)
        writes = []
        for offset, record in self.counted(data, reference, 60):
            (length, device, device_ref, mask, mask_ref, extra, extra_ref, address,
             value_count, value_ref, addr_type, data_type, delay, operation, operation_ref
             ) = struct.unpack("<15I", record)
            require(length == 56, f"unsupported register record at 0x{offset:X}")
            value_data, _ = self.symbol(value_ref)
            require(len(value_data) == 4 * value_count, "wrong register value array length")
            writes.append({"fileOffset": offset, "address": address,
                           "values": [value for value, in struct.iter_unpack("<I", value_data)],
                           "addressType": addr_type, "dataType": data_type,
                           "delayMs": delay, "operation": operation,
                           "auxiliaryWords": [device, mask, extra],
                           "symbolIDs": [device_ref, mask_ref, extra_ref, value_ref, operation_ref]})
        _, offset = self.symbol(index)
        return {"count": count, "symbolID": index, "fileOffset": offset, "writes": writes}

    def all_register_arrays(self) -> dict:
        """Preserve additional register arrays, including peripheral tables."""
        arrays = {}
        for index, (offset, length, canonical) in enumerate(self.symbols):
            if index != canonical or not length or length % 60:
                continue
            block = self.data[offset:offset + length]
            if all(u32(block, pos) == 56 for pos in range(0, length, 60)):
                arrays[str(index)] = self.register_table(struct.pack("<II", length // 60, index), 0)
        return arrays


def decode_mode(binary: ModuleBinary, mode: bytes, file_offset: int) -> dict:
    require(u32(mode, 0) == len(mode) - 4, "invalid ResolutionInformation length")
    streams = []
    for offset, stream in binary.counted(mode, 0x28, 89):
        require(u32(stream, 0) == len(stream) - 4, "invalid stream layout")
        data_type, decode_format, x, y, width, height, bit_width, stream_type = struct.unpack_from(
            "<B7I", stream, 0x0C)
        streams.append({"fileOffset": offset, "dataFormat": data_type, "decodeFormat": decode_format,
                        "xStart": x, "yStart": y, "width": width, "height": height,
                        "bitWidth": bit_width, "streamTypeRaw": stream_type, "wireHex": stream.hex()})
    require(bool(streams), "mode has no stream descriptor")
    llp, fll = struct.unpack_from("<II", mode, 0x40)
    frame_rate = f64(mode, 0x5C)
    hbin, vbin = struct.unpack_from("<II", mode, 0x54)
    registers = binary.register_table(mode, 0x9C)
    writes = {r["address"]: r["values"][0] for r in registers["writes"] if r["values"]}
    crop_addresses = range(0x3200, 0x3208)
    crop = ([(writes[high] << 8) | writes[high + 1] for high in range(0x3200, 0x3208, 2)]
            if all(address in writes for address in crop_addresses) else None)
    lane_count = u32(mode, 0x6C)
    output_clock = u32(mode, 0x50)
    require(lane_count > 0, "mode has no CSI lanes")
    return {
        "fileOffset": file_offset, "resIndex": u32(mode, 0x1C),
        "width": streams[0]["width"], "height": streams[0]["height"], "streams": streams,
        "frameRate": frame_rate, "lineLengthPixelClock": llp, "frameLengthLines": fll,
        "vtPixelClockHzDerived": llp * fll * frame_rate,
        "outputPixelClockHz": output_clock,
        "csiLaneBitRateBase": output_clock * streams[0]["bitWidth"] // lane_count,
        "csiLaneCount": lane_count, "settleWireValue": u32(mode, 0x88),
        "is3Phase": bool(u32(mode, 0x8C)), "horizontalBinning": hbin, "verticalBinning": vbin, "sensorCropXYXY": crop,
        "phyWords": list(struct.unpack_from("<9I", mode, 0x6C)),
        "optionWordsByOffset": {f"0x{p:03X}": u32(mode, p)
                                for p in range(0xA4, len(mode) - 4, 8)},
        "minHBI": u32(mode, 0x48), "minVBI": u32(mode, 0x4C),
        "downScaleFactor": struct.unpack("<f", binary.symbol(u32(mode, 0x74))[0])[0]
                           if u32(mode, 0x70) else None,
        "phyChildRaw": list(struct.unpack("<4I", binary.symbol(u32(mode, 0x94))[0]))
                       if u32(mode, 0x90) else None,
        "capabilityCodes": [u32(value, 0) for _, value in binary.counted(mode, 0x10C, 4)],
        "mipiFlags": [struct.unpack("<I", value)[0] for _, value in binary.counted(mode, 0x11C, 4)],
        "hdrExposureTypePresent": bool(u32(mode, 0xD4)),
        "hdrDCGModePresent": bool(u32(mode, 0xDC)),
        "qcfaHDRInfoPresent": bool(u32(mode, 0x154)),
        "pdModeKey": u32(binary.symbol(u32(mode, 0x180))[0], 0) if u32(mode, 0x17C) else None,
        "resSettings": registers, "wireHex": mode.hex(),
    }


def decode_driver(binary: ModuleBinary) -> dict:
    obj, offset = binary.module(SENSOR_DRIVER_HASH, 788)
    name_length, name_ref = struct.unpack_from("<II", obj, 0x18)
    name, _ = binary.symbol(name_ref)
    require(len(name) == name_length, "wrong sensor name length")
    address, addr_type, data_type, id_register, chip, mask = struct.unpack_from("<6I", obj, 0x40)
    slave = {
        "fileOffset": offset + 0x14, "sensorName": text(name), "sensorId": chip,
        "sensorIdRegisterAddress": id_register, "sensorIdMask": mask,
        "slaveAddress": address, "address7Bit": address >> 1, "i2cAddrType": addr_type,
        "i2cDataType": data_type,
        "powerUpSequence": [struct.unpack_from("<III", block, 4)
                            for _, block in binary.counted(obj, 0x84, 16)],
        "powerDownSequence": [struct.unpack_from("<III", block, 4)
                              for _, block in binary.counted(obj, 0x90, 16)],
        "wireHex": obj[0x14:0x98].hex(),
    }
    slave["mclkHz"] = next((value for kind, value, _ in slave["powerUpSequence"] if kind == 0), None)
    resolution_info, _ = binary.symbol(u32(obj, 0x170))
    # ResolutionData contains a length-prefixed array descriptor followed by the
    # symbol that holds the ResolutionInformation records.
    require(len(resolution_info) == 20 and u32(resolution_info, 0) == 16,
            "invalid resolution data descriptor")
    modes = [decode_mode(binary, mode, location)
             for location, mode in binary.counted(resolution_info, 0x0C, 460)]
    pd_geometry = set()
    if PD_CONFIG_HASH in binary.modules:
        pd_config, _ = binary.module(PD_CONFIG_HASH, 56)
        for _, entry in binary.counted(pd_config, 0x30, 104):
            native_pattern, _ = binary.symbol(u32(entry, 0x08))
            require(len(native_pattern) == 52, "unsupported PDAF native pattern")
            pd_geometry.add(struct.unpack_from("<II", native_pattern, 0x20))
    for mode in modes:
        mode["pdafGeometryConfigured"] = (mode["width"], mode["height"]) in pd_geometry

    table_slots = (
        ("streamOnSettings", 0x20C), ("streamOffSettings", 0x218),
        ("groupHoldOnSettings", 0x224), ("groupHoldOffSettings", 0x230),
    )
    tables = {key: binary.register_table(obj, ref) for key, ref in table_slots}
    init_entries = binary.counted(obj, 0x258, 24)
    init = []
    for _, entry in init_entries:
        require(u32(entry, 0) == 20 and u32(entry, 0x10) == 1, "invalid initSettings entry")
        settings, _ = binary.symbol(u32(entry, 0x14))
        require(len(settings) == 12 and u32(settings, 0) == 8, "invalid init register array descriptor")
        init.append(binary.register_table(settings, 4))
    for _, entry in binary.counted(obj, 0x264, 20):
        require(u32(entry, 0) == 16 and u32(entry, 0x08) == 8, "invalid test-pattern entry")
        tables.setdefault("testPatternSettings", []).append({
            "testPatternMode": u32(entry, 4), **binary.register_table(entry, 0x0C)
        })
    require(bool(init), "expected at least one initialization table")
    tables["initSettings"] = init[0]
    tables["additionalInitSettings"] = init[1:]
    known_symbols = {str(table["symbolID"]) for table in tables.values() if isinstance(table, dict)}
    known_symbols.update(str(item["symbolID"]) for item in init + tables.get("testPatternSettings", []))
    known_symbols.update(str(mode["resSettings"]["symbolID"]) for mode in modes)
    extra_arrays = {index: table for index, table in binary.all_register_arrays().items()
                    if index not in known_symbols}
    return {
        "fileOffset": offset, "slaveInfo": slave, "chipModel": PROFILES.get(chip),
        "exposureControlInfo": {"fileOffset": offset + 0x98,
                                "frameLengthLinesAddr": u32(obj, 0xA4),
                                "coarseIntegrationTimeAddr": u32(obj, 0xDC),
                                "globalAnalogGainAddr": u32(obj, 0xF0),
                                "minAnalogGainOverride": None,
                                "minGain": 1.0, "maxGain": f64(obj, 0x178) * f64(obj, 0x180),
                                "maxAnalogGain": f64(obj, 0x178), "maxDigitalGain": f64(obj, 0x180),
                                "maxLineCount": u32(obj, 0x19C), "verticalOffset": u32(obj, 0x190),
                                "minLineCount": u32(binary.symbol(u32(obj, 0x1A4))[0], 0),
                                "serializedAEParametersHex": obj[0x174:0x208].hex(),
                                "wireHex": obj[0x98:0x16C].hex()},
        "resolutionData": modes, "registerTables": tables,
        "additionalRegisterArrays": extra_arrays, "wireHex": obj.hex(),
    }


def decode_module(binary: ModuleBinary) -> dict:
    group, group_offset = binary.module(CAMERA_MODULE_HASH, 32)
    configs = []
    for location, config in binary.counted(group, 0x18, 250):
        require(u32(config, 0) == 246, "invalid camera module configuration length")
        names = {}
        for name, option in (("actuator", 0x26), ("eeprom", 0x3E),
                             ("flash", 0x4E), ("pdaf", 0xEA)):
            if not u32(config, option):
                continue
            ref, _ = binary.symbol(u32(config, option + 4))
            value, _ = binary.symbol(u32(ref, 4))
            require(len(value) == u32(ref, 0), "invalid peripheral name length")
            names[name] = text(value)
        lane_assign, _ = binary.symbol(u32(config, 0x82))
        combo, _ = binary.symbol(u32(config, 0x8A))
        combo_phy = binary.symbol(u32(config, 0x92))[0] if u32(config, 0x8E) else None
        channel = binary.symbol(u32(config, 0x9A))[0] if u32(config, 0x96) else None
        configs.append({
            "fileOffset": location, "peripheralNames": names,
            "csiInfo": {"laneAssign": struct.unpack("<H", lane_assign)[0] if lane_assign else None,
                        "comboMode": combo[0] if combo else None,
                        "cphyDphyComboMode": combo_phy[0] if combo_phy else None,
                        "channelType": u32(channel, 0) if channel else 0},
            "wireHex": config.hex(),
        })
    return {"fileOffset": group_offset, "configurationCount": len(configs),
            "moduleConfiguration": configs, "wireHex": group.hex()}


def gain_profile(chip: int, library: Path) -> dict:
    profile = SENSOR_LIBRARIES[chip]
    contents = library.read_bytes()
    digest = sha256(contents).hexdigest()
    unlocked = chip == 0xD154 and digest == FRONT_32X_SHA256
    require(digest == profile["sha256"] or unlocked,
            f"{library.name}: SHA-256 differs from the analyzed sensor library")
    offset = profile["coarseTableOffset"]
    size = 8 * len(profile["coarseTable"])
    coarse = tuple(struct.iter_unpack("<II", contents[offset:offset + size]))
    require(coarse == profile["coarseTable"], "coarse gain table differs from disassembly")
    cap = 32 if unlocked else 16
    return {
        **profile, "library": library.name, "CalculateExposure": 0x5BA4,
        "sha256": digest, "FillExposureSettings": 0x5C94,
        "analogGainCap": cap, "gainToReg": f"trunc(1024 * clamp(G, 1, {cap}))",
        "regToGain": f"clamp(q, 1024, {cap * 1024}) / 1024",
        "sensorDigitalGainQ10": 1024, "ISPGain": "G / quantized_analog_gain",
        "coarseSelection": "greatest threshold T <= q",
        "fineCode": "floor((q << 7) / T)", "fineRegister": 0x3E07,
    }


def exposure_example(profile: dict, gain: float, lines: int, frame_length: int) -> dict:
    gain = struct.unpack("<f", struct.pack("<f", gain))[0]
    require(math.isfinite(gain) and gain > 0, "gain must be positive and finite")
    require(0 <= lines < 1 << 23 and 0 <= frame_length < 1 << 23,
            "lines and frame length must fit within their encoded range")
    q = int(1024 * max(1, min(gain, profile.get("analogGainCap", 16))))
    analog = q / 1024
    threshold, coarse = max(entry for entry in profile["coarseTable"] if entry[0] <= q)
    fine = (q << 7) // threshold
    c = 2 * lines
    registers = [
        (0x301F, 0), (0x326D, (frame_length >> 16) & 0x7F),
        (0x320E, (frame_length >> 8) & 0xFF), (0x320F, frame_length & 0xFF),
        (0x3E20, (c >> 20) & 0xF), (0x3E00, (c >> 12) & 0xFF),
        (0x3E01, (c >> 4) & 0xFF), (0x3E02, (c & 0xF) << 4),
        (profile["analogRegister"], coarse), (profile["fineRegister"], fine), (0x301F, 0),
    ]
    isp = struct.unpack("<f", struct.pack("<f", gain / analog))[0]
    return {"requestGain": gain, "analogQ10": q, "analogGain": analog,
            "digitalQ10": 1024, "sensorDigitalGain": 1.0, "ISPGain": isp,
            "lineCount": lines, "frameLength": frame_length, "registerData": registers}


def parse(path: Path, strict_crc: bool = True, sensor_so: Path | None = None) -> dict:
    binary = ModuleBinary(path.read_bytes(), strict_crc)
    driver = decode_driver(binary)
    chip = driver["slaveInfo"]["sensorId"]
    sibling = path.with_name(path.name.replace(".sensormodule.", ".sensor.")).with_suffix(".so")
    if sensor_so is not None or (chip in SENSOR_LIBRARIES and sibling.is_file()):
        require(chip in SENSOR_LIBRARIES, "gain callback profile unavailable for this sensor ID")
        driver["gainCallback"] = gain_profile(chip, sensor_so or sibling)
    decoded = {"filename": path.name, "header": binary.header,
               "moduleDirectory": list(binary.modules.values()),
               "CameraModuleData": decode_module(binary), "SensorDriverData": driver}
    if EEPROM_DRIVER_HASH in binary.modules:
        eeprom, offset = binary.module(EEPROM_DRIVER_HASH, 3846)
        decoded["EEPROMDriverData"] = {"fileOffset": offset, "wireHex": eeprom.hex()}
    return decoded


def mode_summary(decoded: dict) -> None:
    driver = decoded["SensorDriverData"]
    slave = driver["slaveInfo"]
    header = decoded["header"]
    checksum = header["crc64"]
    print(f'{decoded["filename"]} | {driver["chipModel"] or "unmapped chip"} | '
          f'{header["fileSize"]:,} B | CRC64 {checksum["stored"]} '
          f'({"valid" if checksum["valid"] else "INVALID"})')
    print(f'Probe 0x{slave["sensorId"]:04X} @ 0x{slave["sensorIdRegisterAddress"]:04X} '
          f'| I2C 0x{slave["slaveAddress"]:02X} / 7-bit 0x{slave["address7Bit"]:02X}')
    print("Idx | Size      | FPS | LLP | FLL | VT Hz | OP Hz | CSI | bps/lane | Settle | Bin | Crop XYXY | PDAF | Writes")
    for row in driver["resolutionData"]:
        stream = row["streams"][0]
        crop = ",".join(map(str, row["sensorCropXYXY"] or ())) or "-"
        print(f'{row["resIndex"]:>3} | {row["width"]:>4}x{row["height"]:<4} | '
              f'{row["frameRate"]:g} | {row["lineLengthPixelClock"]:>4} | '
              f'{row["frameLengthLines"]:>4} | {row["vtPixelClockHzDerived"]:.0f} | '
              f'{row["outputPixelClockHz"]} | {row["csiLaneCount"]}x'
              f'{"C" if row["is3Phase"] else "D"} 0x{stream["dataFormat"]:02X}/{stream["bitWidth"]} | '
              f'{row["csiLaneBitRateBase"]} | {row["settleWireValue"] or "auto"} | '
              f'{row["horizontalBinning"]}x{row["verticalBinning"]} | {crop} | '
              f'{"yes" if row["pdafGeometryConfigured"] else "-"} | {row["resSettings"]["count"]}')
    print()


def print_registers(decoded: dict) -> None:
    driver = decoded["SensorDriverData"]
    tables = {f'resSettings[{m["resIndex"]}]': m["resSettings"] for m in driver["resolutionData"]}
    for name, table in driver["registerTables"].items():
        if isinstance(table, dict):
            tables[name] = table
        else:
            tables.update({f"{name}[{i}]": value for i, value in enumerate(table)})
    tables.update({f"additional symbol {key}": value
                   for key, value in driver["additionalRegisterArrays"].items()})
    for name, table in tables.items():
        print(f'{name} | {table["count"]} entries | 0x{table["fileOffset"]:X}')
        for write in table["writes"]:
            values = " ".join(f"0x{value:X}" for value in write["values"])
            print(f'  0x{write["address"]:04X} {values} '
                  f'(addr={write["addressType"]} data={write["dataType"]} '
                  f'op={write["operation"]} delay={write["delayMs"]} ms '
                  f'file=0x{write["fileOffset"]:X})')
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", type=Path, nargs="+", help="one or more sensormodule .bin paths")
    style = parser.add_mutually_exclusive_group()
    style.add_argument("--json", action="store_true", help="full decoded records with raw wire fields")
    style.add_argument("--registers", action="store_true", help="print every decoded register write")
    parser.add_argument("--sensor-so", type=Path, help="analyzed sensor library for a single module")
    parser.add_argument("--exposure", nargs=3, metavar=("GAIN", "LINES", "FLL"),
                        help="emulate the analyzed CalculateExposure and register fill")
    parser.add_argument("--allow-bad-crc", action="store_true", help="decode with a failed CRC")
    args = parser.parse_args()
    if args.sensor_so and len(args.module) != 1:
        parser.error("--sensor-so requires one module")
    try:
        results = [parse(path, strict_crc=not args.allow_bad_crc, sensor_so=args.sensor_so)
                   for path in args.module]
        if args.exposure:
            gain, lines, fll = args.exposure
            for result in results:
                profile = result["SensorDriverData"].get("gainCallback")
                require(profile is not None, "exposure requires the matching analyzed sensor library")
                result["exposureExample"] = exposure_example(profile, float(gain), int(lines, 0), int(fll, 0))
    except (OSError, ValueError, OverflowError, struct.error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for result in results:
            mode_summary(result)
            if args.registers:
                print_registers(result)
            if args.exposure:
                print(json.dumps(result["exposureExample"], indent=2))
    return 0 if all(result["header"]["crc64"]["valid"] for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())

