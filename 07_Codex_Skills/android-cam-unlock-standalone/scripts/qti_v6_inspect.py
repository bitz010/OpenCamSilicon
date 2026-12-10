#!/usr/bin/env python3
"""Inspect Qualcomm CamX v3 and v6 Chromatix sensor modules, checksums and shared register values."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterator
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
import zlib


MAGIC = b"QTI Chromatix Header"
SECTION_NAMES = {0: "modules", 1: "data", 2: "modes", 3: "symbols"}
SENSOR_DRIVER_HASH = 0xA6256B090AD345A1
CAMERA_MODULE_HASH = 0xBEB556AC345F3C84
EEPROM_DRIVER_HASH = 0xB79D191EB96D7E63
PD_CONFIG_HASH = 0xB8BA2D73E09014CF
CRC_POLYNOMIAL = 0x42F0E1EBA9EA3693
CRC_MASK = (1 << 64) - 1
V3_LIVE_CHECK = "Cross-check live writes via kernel CCI debugfs or camera/cam_i2c_write_log_event"


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def f64(data: bytes, offset: int) -> float:
    return struct.unpack_from("<d", data, offset)[0]


def cstr(data: bytes) -> str:
    return data.split(b"\0", 1)[0].decode("ascii", errors="replace")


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
    table = crc_table()
    value = CRC_MASK
    for byte in body + struct.pack("<I", len(body)):
        value = (value >> 8) ^ table[(value ^ byte) & 0xFF]
    return value ^ CRC_MASK


def checksum_info(algorithm: str, file_off: int, stored: int, computed: int, strict: bool) -> dict:
    digits = 16 if algorithm == "CRC64" else 8
    stored_hex, computed_hex = (f"0x{value:0{digits}X}" for value in (stored, computed))
    valid = stored == computed
    require(not strict or valid, f"{algorithm} mismatch: stored {stored_hex} != computed {computed_hex}")
    return {"fileOffset": file_off, "stored": stored_hex, "computed": computed_hex, "valid": valid}


def audit_shared_values(tables: list[dict], ref_key: str, *, offset_fallback: bool = False) -> dict:
    writes = [write for table in tables for write in table["writes"]]
    refs = [write[ref_key] for write in writes]
    if offset_fallback:
        refs = [
            ref if ref or not write["values"] else f"0x{write['valueFileOffset']:X}"
            for write, ref in zip(writes, refs)
        ]
    counts = Counter(ref for write, ref in zip(writes, refs) if write["values"])
    for write, ref in zip(writes, refs):
        write["valueSymbolRefCount"] = counts.get(ref, 0)
    shared = {str(ref): count for ref, count in counts.items() if count > 1}
    return {"sharedValueSymbolCount": len(shared), "sharedValueSymbolRefCounts": shared}


class CamXv6Binary:
    crc_format = "<Q"

    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xA8 + 8 and blob[: len(MAGIC)] == MAGIC, "Not a QTI Chromatix binary")
        declared_size = u32(blob, 0x1C)
        require(declared_size == len(blob) - 8, f"Header body size {declared_size} != fileSize-8 ({len(blob) - 8})")
        version = struct.unpack_from("<HHI", blob, 0x20)
        require(version[0] == 6, f"Unsupported Chromatix container major version {version} (use alternate decoder for non-v6)")
        flags, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
        require(dir_off >= 0xA8 and sec_cnt == 4 and dir_off + sec_cnt * 12 <= declared_size, "Invalid v6 section directory")
        stored_crc = struct.unpack_from("<Q", blob, declared_size)[0]
        calc_crc = camx_crc64(blob[:declared_size])
        crc = checksum_info("CRC64", declared_size, stored_crc, calc_crc, strict_crc)

        sections = {}
        for i in range(sec_cnt):
            kind, start, length = struct.unpack_from("<III", blob, dir_off + i * 12)
            require(kind in SECTION_NAMES and kind not in sections and start + length <= declared_size, "Invalid section")
            sections[kind] = (start, length)

        self.blob = blob
        self.data_start, self.data_size = sections[1]
        self.data = blob[self.data_start : self.data_start + self.data_size]
        sym_start, sym_size = sections[3]
        require(sym_size % 12 == 0, "Invalid symbol table size")
        self.symbols = list(struct.iter_unpack("<III", blob[sym_start : sym_start + sym_size]))
        for off, sz, canon in self.symbols:
            require(off + sz <= self.data_size and canon < len(self.symbols), "Symbol table out of bounds")

        mod_start, mod_size = sections[0]
        require(mod_size % 32 == 0, "Invalid module directory size")
        self.module_list: list[dict] = []
        self.modules: dict[int, list[dict]] = {}
        for name_hash, ver_w, type_w, mode_idx, offset, size, gid in struct.iter_unpack(
            "<Q6I", blob[mod_start : mod_start + mod_size]
        ):
            require(offset + size <= self.data_size, "Module entry outside data section")
            entry = {
                "nameHash": f"0x{name_hash:016X}",
                "versionWord": ver_w,
                "typeWord": type_w,
                "modeIndex": mode_idx,
                "dataRelativeOffset": offset,
                "fileOffset": self.data_start + offset,
                "size": size,
                "globalID": gid,
            }
            self.module_list.append(entry)
            self.modules.setdefault(name_hash, []).append(entry)

        self.header = {
            "magic": cstr(blob[:0x1C]),
            "version": ".".join(map(str, version)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "declaredBodySize": declared_size,
            "symbolCount": len(self.symbols),
            "duplicateModuleHashes": [f"0x{h:016X}" for h, lst in self.modules.items() if len(lst) > 1],
            "sha256": sha256(blob).hexdigest(),
            "crc64": crc,
            "checksum": {"algorithm": "CRC64", **crc},
        }

    def symbol(self, idx: int) -> tuple[bytes, int]:
        require(0 <= idx < len(self.symbols), f"Symbol {idx} out of range")
        off, size, _ = self.symbols[idx]
        return self.data[off : off + size], self.data_start + off

    def counted(self, data: bytes, ref: int, stride: int) -> list[tuple[int, bytes]]:
        cnt, idx = struct.unpack_from("<II", data, ref)
        if cnt == 0:
            return []
        payload, file_off = self.symbol(idx)
        require(len(payload) == cnt * stride, f"Symbol {idx} size {len(payload)} != {cnt}*{stride}")
        return [(file_off + pos, payload[pos : pos + stride]) for pos in range(0, len(payload), stride)]

    def register_table(self, data: bytes, ref: int) -> dict:
        cnt, idx = struct.unpack_from("<II", data, ref)
        if cnt == 0:
            return {"count": 0, "symbolID": idx, "fileOffset": None, "writes": []}
        writes = []
        for seq_idx, (off, rec) in enumerate(self.counted(data, ref, 60)):
            (length, _dev, _dev_ref, _mask, _mask_ref, _ext, _ext_ref, addr,
             val_cnt, val_ref, addr_type, data_type, delay, op, _op_ref) = struct.unpack("<15I", rec)
            require(length == 56, f"Unexpected register record length {length} at 0x{off:X}")
            val_data, val_off = self.symbol(val_ref) if val_cnt else (b"", None)
            require(len(val_data) == 4 * val_cnt, f"Register value array mismatch at 0x{off:X}: {len(val_data)} != {4 * val_cnt}")
            writes.append({
                "seq": seq_idx,
                "fileOffset": off,
                "address": addr,
                "valueSymbolID": val_ref,
                "valueFileOffset": val_off,
                "values": [v for (v,) in struct.iter_unpack("<I", val_data)],
                "addrType": addr_type,
                "dataType": data_type,
                "delayMs": delay,
                "operation": op,
            })
        _, tbl_off = self.symbol(idx)
        return {"count": cnt, "symbolID": idx, "fileOffset": tbl_off, "writes": writes}


def decode_mode(b: CamXv6Binary, mode: bytes, file_off: int, index: int | None = None) -> dict:
    extended = index is not None
    if index is None:
        stream_ref, timing_off, fps_off, lane_off, settle_off, reg_ref = 0x28, 0x40, 0x5C, 0x6C, 0x88, 0x9C
        index = u32(mode, 0x1C)
    else:
        require(u32(mode, 0) == 480, f"Invalid 484-byte mode record at 0x{file_off:X}")
        stream_ref, timing_off, fps_off, lane_off, settle_off, reg_ref = 0x24, 0x34, 0x50, 0x68, 0x84, 0x98
    streams = []
    for off, st in b.counted(mode, stream_ref, 89):
        dt, dec_fmt, x, y, w, h, bits, st_type = struct.unpack_from("<B7I", st, 0x0C)
        streams.append({
            "fileOffset": off, "dataFormat": dt, "decodeFormat": dec_fmt,
            "xStart": x, "yStart": y, "width": w, "height": h,
            "bitWidth": bits, "streamTypeRaw": st_type,
        })
    llp, fll, min_hbi, min_vbi, op_clk, hbin, vbin = struct.unpack_from("<7I", mode, timing_off)
    fps = f64(mode, fps_off)
    lanes = u32(mode, lane_off)
    settle, cphy_flag = struct.unpack_from("<II", mode, settle_off)
    if extended:
        require(0.1 <= fps <= 2000.0 and llp > 0 and fll > 0 and 1 <= lanes <= 8 and cphy_flag in (0, 1),
                f"Invalid 484-byte mode timing at 0x{file_off:X}")
    is_cphy = bool(cphy_flag)
    regs = b.register_table(mode, reg_ref)
    bits = streams[0]["bitWidth"] if streams else 10
    # Do NOT mislabel C-PHY trios with D-PHY bps/lane math!
    dphy_bps = (op_clk * bits // lanes) if (lanes and not is_cphy) else None
    return {
        "fileOffset": file_off,
        "resIndex": index,
        "width": streams[0]["width"] if streams else 0,
        "height": streams[0]["height"] if streams else 0,
        "streams": streams,
        "bitWidth": bits,
        "dataFormat": streams[0]["dataFormat"] if streams else 0,
        "frameRate": fps,
        "lineLengthPixelClock": llp,
        "frameLengthLines": fll,
        "minHBI": min_hbi,
        "minVBI": min_vbi,
        "lineRateDeclaredHz": fll * fps,
        "vtPixelClockHzDerived": llp * fll * fps,
        "outputPixelClockHz": op_clk,
        "csiLaneCount": lanes,
        "phyType": "C-PHY" if is_cphy else "D-PHY",
        "dphyLaneBitRateBase": dphy_bps,
        "cphyNote": "verify C-PHY symbol encoding (16b/7sym or 2.28b/sym) from receiver/sensor spec" if is_cphy else None,
        "is3Phase": is_cphy,
        "settleTimeNs": settle,
        "horizontalBinning": hbin,
        "verticalBinning": vbin,
        "resSettings": regs,
    }


def decode_sensor_driver(b: CamXv6Binary) -> dict:
    warnings: list[str] = []
    if SENSOR_DRIVER_HASH not in b.modules:
        return {"schemaSupported": False, "partialDecode": True, "warnings": ["No SensorDriverData module hash present"]}
    entries = b.modules[SENSOR_DRIVER_HASH]
    if len(entries) > 1:
        warnings.append(f"Multiple SensorDriverData entries ({len(entries)}); only first decoded")
    entry = entries[0]
    obj = b.data[entry["dataRelativeOffset"] : entry["dataRelativeOffset"] + entry["size"]]
    if entry["size"] not in (788, 892):
        return {
            "schemaSupported": False,
            "partialDecode": True,
            "warnings": [f"Unsupported SensorDriverData size {entry['size']} (expected 788 or 892)"],
            "fileOffset": entry["fileOffset"],
            "size": entry["size"],
        }
    extended = entry["size"] == 892
    if extended:
        require(u32(obj, 0) == 888, f"Invalid 892-byte SensorDriverData record at 0x{entry['fileOffset']:X}")
        addr_off, power_ref, res_ref, min_lc_ref, init_ref = 0x4C, 0x94, 0x17C, 0x1B0, 0x27C
        fll_off, cit_off, gain_off, gains_off = 0xC8, 0xE8, 0xFC, 0x184
        mode_stride, pd_stride = 484, 112
    else:
        addr_off, power_ref, res_ref, min_lc_ref, init_ref = 0x40, 0x84, 0x170, 0x1A4, 0x258
        fll_off, cit_off, gain_off, gains_off = 0xA4, 0xDC, 0xF0, 0x178
        mode_stride, pd_stride = 460, 104

    name_len, name_ref = struct.unpack_from("<II", obj, 0x18)
    name_bytes = b.symbol(name_ref)[0] if name_len else b""
    addr, addr_t, data_t, id_reg, chip_id, id_mask = struct.unpack_from("<6I", obj, addr_off)
    power_up = [struct.unpack_from("<III", blk, 4) for _, blk in b.counted(obj, power_ref, 16)]
    mclk = next((val for kind, val, _ in power_up if kind == 0), None)

    modes = []
    res_info_idx = u32(obj, res_ref)
    if res_info_idx < len(b.symbols):
        res_info, _ = b.symbol(res_info_idx)
        if len(res_info) >= 20:
            modes = [
                decode_mode(b, mode, loc, i if extended else None)
                for i, (loc, mode) in enumerate(b.counted(res_info, 0x0C, mode_stride))
            ]
        else:
            warnings.append(f"Unexpected resolutionInfo descriptor length {len(res_info)}")
    else:
        warnings.append(f"resolutionInfo symbol {res_info_idx} out of range")
    if not modes:
        warnings.append("Decoded 0 resolution modes")

    pd_geom = set()
    if PD_CONFIG_HASH in b.modules:
        pe = b.modules[PD_CONFIG_HASH][0]
        if pe["size"] == 56:
            try:
                pd_obj = b.data[pe["dataRelativeOffset"] : pe["dataRelativeOffset"] + pe["size"]]
                for _, ent in b.counted(pd_obj, 0x30, pd_stride):
                    pat, _ = b.symbol(u32(ent, 0x08))
                    if len(pat) == 52:
                        pd_geom.add(struct.unpack_from("<II", pat, 0x20))
            except ValueError as exc:
                warnings.append(f"PDConfig partial decode: {exc}")
        else:
            warnings.append(f"Unsupported PDConfig size {pe['size']}")
    for m in modes:
        m["pdafConfigured"] = (m["width"], m["height"]) in pd_geom

    init_tables = []
    try:
        for _, ent in b.counted(obj, init_ref, 24):
            if u32(ent, 0x10) == 0:
                continue
            settings, _ = b.symbol(u32(ent, 0x14))
            require(len(settings) >= 12, f"Init register descriptor too small ({len(settings)})")
            init_tables.append(b.register_table(settings, 4))
    except ValueError as exc:
        warnings.append(f"initSettings partial decode: {exc}")

    shared = audit_shared_values(init_tables + [m["resSettings"] for m in modes], "valueSymbolID")
    min_lc_idx = u32(obj, min_lc_ref)
    min_lc = u32(b.symbol(min_lc_idx)[0], 0) if min_lc_idx < len(b.symbols) and len(b.symbol(min_lc_idx)[0]) >= 4 else None

    return {
        "schemaSupported": True,
        "partialDecode": bool(warnings),
        "warnings": warnings,
        "fileOffset": entry["fileOffset"],
        **shared,
        "slaveInfo": {
            "sensorName": cstr(name_bytes[:name_len]),
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{addr:02X}",
            "slaveAddr7Bit": f"0x{addr >> 1:02X}",
            "mclkHz": mclk,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": f"0x{u32(obj, fll_off):04X}",
            "coarseIntegrationTimeAddr": f"0x{u32(obj, cit_off):04X}",
            "globalAnalogGainAddr": f"0x{u32(obj, gain_off):04X}",
            "maxAnalogGain": f64(obj, gains_off),
            "maxDigitalGain": f64(obj, gains_off + 8),
            "verticalOffset": u32(obj, gains_off + 0x18),
            "maxLineCount": u32(obj, gains_off + 0x24),
            "minLineCount": min_lc,
        },
        "resolutionData": modes,
        "initSettingsCount": len(init_tables),
        "initTables": init_tables,
    }


class CamXv3Binary:
    crc_format = "<I"

    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xA8 + 4 and blob.startswith(MAGIC), "Not a QTI Chromatix binary")
        declared_size = u32(blob, 0x1C)
        require(declared_size == len(blob) - 4, f"Header body size {declared_size} != fileSize-4 ({len(blob) - 4})")
        version = struct.unpack_from("<HHI", blob, 0x20)
        require(version[0] == 3, f"Unsupported v3 container version {version}")
        _, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
        require(dir_off >= 0xA8 and sec_cnt >= 2 and dir_off + sec_cnt * 12 <= declared_size,
                "Invalid v3 section directory")
        crc = checksum_info("CRC32", declared_size, u32(blob, declared_size), zlib.crc32(blob[:declared_size]), strict_crc)

        sections = {}
        for kind, start, size in struct.iter_unpack("<III", blob[dir_off : dir_off + sec_cnt * 12]):
            require(kind not in sections and start + size <= declared_size, "Invalid v3 section")
            sections[kind] = (start, size)
        require(0 in sections and 1 in sections, "Missing v3 named symbol or data section")
        self.data_start, data_size = sections[1]
        self.data = blob[self.data_start : self.data_start + data_size]
        sym_start, sym_size = sections[0]
        require(sym_size % 60 == 0, "Invalid v3 named symbol table size")

        self.module_list: list[dict] = []
        self.symbols: dict[int, dict] = {}
        for eid, name, ver, kind, mode, offset, size, gid in struct.iter_unpack(
            "<I32s6I", blob[sym_start : sym_start + sym_size]
        ):
            require(eid not in self.symbols, f"Duplicate v3 symbol ID {eid}")
            require(offset + size <= data_size, f"v3 symbol {eid} outside data section")
            entry = {
                "symbolID": eid, "name": cstr(name), "versionWord": ver, "typeWord": kind, "modeIndex": mode,
                "dataRelativeOffset": offset, "fileOffset": self.data_start + offset, "size": size, "globalID": gid,
            }
            self.symbols[eid] = entry
            self.module_list.append(entry)

        self.header = {
            "magic": cstr(blob[:0x1C]),
            "version": ".".join(map(str, version)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "declaredBodySize": declared_size,
            "symbolCount": len(self.symbols),
            "sha256": sha256(blob).hexdigest(),
            "crc32": crc,
            "checksum": {"algorithm": "CRC32", **crc},
        }

    def payload(self, entry: dict) -> bytes:
        start = entry["dataRelativeOffset"]
        return self.data[start : start + entry["size"]]

    def references(self, obj: bytes, name: str) -> Iterator[tuple[int, int, dict]]:
        for off in range(0, len(obj) - 7, 4):
            count, eid = struct.unpack_from("<II", obj, off)
            entry = self.symbols.get(eid)
            if count and entry is not None and entry["name"] == name:
                yield off, count, entry

    def register_table(self, count: int, entry: dict) -> dict:
        payload = self.payload(entry)
        require(len(payload) == count * 40, f"v3 regSetting size {len(payload)} != {count}*40")
        writes = []
        for i, rec in enumerate(struct.iter_unpack("<10I", payload)):
            _, _, addr, val_cnt, val_sid, addr_type, data_type, op, delay_cnt, delay_sid = rec
            off = entry["fileOffset"] + i * 40
            value = self.symbols.get(val_sid) if val_cnt else None
            require(not val_cnt or (value is not None and value["size"] == 4 * val_cnt),
                    f"Invalid v3 register value symbol {val_sid} at 0x{off:X}")
            delay = self.symbols.get(delay_sid) if delay_cnt else None
            require(not delay_cnt or (delay is not None and delay["size"] >= 4),
                    f"Invalid v3 register delay symbol {delay_sid} at 0x{off:X}")
            value_offset = value["fileOffset"] if value else None
            writes.append({
                "seq": i, "fileOffset": off, "address": addr,
                "valueSymbolID": val_sid, "valueFileOffset": value_offset,
                "canonicalValueID": value["globalID"] if value else None,
                "values": [v for (v,) in struct.iter_unpack("<I", self.payload(value))] if value else [],
                "addrType": addr_type, "dataType": data_type, "operation": op,
                "delayMs": u32(self.payload(delay), 0) if delay else 0,
            })
        return {"count": count, "symbolID": entry["symbolID"], "fileOffset": entry["fileOffset"], "writes": writes}


def decode_v3_mode(b: CamXv3Binary, mode: bytes, file_off: int, index: int, warnings: list[str]) -> dict:
    stream_ref = next((
        (off, count, entry) for off, count, entry in b.references(mode, "streamConfiguration")
        if count <= 16 and entry["size"] % count == 0 and entry["size"] // count >= 36
    ), None)
    require(stream_ref is not None, "Missing valid streamConfiguration reference")
    st_off, count, entry = stream_ref
    stride = entry["size"] // count
    payload = b.payload(entry)
    streams = []
    for pos in range(0, len(payload), stride):
        dt, x, y, w, h, bits, st_type = struct.unpack_from("<7I", payload, pos + 8)
        streams.append({
            "fileOffset": entry["fileOffset"] + pos, "dataFormat": dt,
            "xStart": x, "yStart": y, "width": w, "height": h, "bitWidth": bits, "streamTypeRaw": st_type,
        })

    reg_ref = next((
        (count, entry) for _, count, entry in b.references(mode, "regSetting") if entry["size"] == count * 40
    ), None)
    require(reg_ref is not None, "Missing valid regSetting reference")
    regs = b.register_table(*reg_ref)

    timing = dict.fromkeys((
        "frameRate", "lineLengthPixelClock", "frameLengthLines", "minHBI", "minVBI", "lineRateDeclaredHz",
        "vtPixelClockHzDerived", "outputPixelClockHz", "csiLaneCount", "phyType", "dphyLaneBitRateBase",
        "cphyNote", "is3Phase", "settleTimeNs", "horizontalBinning", "verticalBinning",
    ))
    if st_off + 0x58 <= len(mode):
        llp, fll = struct.unpack_from("<II", mode, st_off + 0x10)
        min_hbi, min_vbi, op_clk, hbin, vbin = struct.unpack_from("<5I", mode, st_off + 0x20)
        fps = f64(mode, st_off + 0x34)
        lanes = u32(mode, st_off + 0x44)
        settle, cphy = struct.unpack_from("<II", mode, st_off + 0x50)
        if 0.1 <= fps <= 2000.0 and llp > 0 and fll > 0 and 1 <= lanes <= 8:
            timing.update({
                "frameRate": fps, "lineLengthPixelClock": llp, "frameLengthLines": fll, "minHBI": min_hbi,
                "minVBI": min_vbi, "lineRateDeclaredHz": fll * fps, "vtPixelClockHzDerived": llp * fll * fps,
                "outputPixelClockHz": op_clk, "csiLaneCount": lanes, "phyType": "C-PHY" if cphy else "D-PHY",
                "dphyLaneBitRateBase": op_clk * streams[0]["bitWidth"] // lanes if not cphy else None,
                "cphyNote": "verify C-PHY symbol encoding (16b/7sym or 2.28b/sym) from receiver/sensor spec" if cphy else None,
                "is3Phase": bool(cphy), "settleTimeNs": settle, "horizontalBinning": hbin, "verticalBinning": vbin,
            })
    if timing["frameRate"] is None:
        warnings.append(f"Mode {index}: v3 timing fields out of bounds or failed FPS/LLP/FLL/lane sanity checks. {V3_LIVE_CHECK}.")
    return {
        "fileOffset": file_off, "resIndex": index, "streams": streams,
        **{key: streams[0][key] for key in ("width", "height", "bitWidth", "dataFormat")},
        **timing, "resSettings": regs, "pdafConfigured": None,
    }


def decode_v3_sensor_driver(b: CamXv3Binary) -> dict:
    entry = next((e for e in b.module_list if e["name"] == "sensorDriverData"), None)
    if entry is None or entry["size"] < 0x140:
        reason = "Missing sensorDriverData" if entry is None else f"sensorDriverData size {entry['size']} < 320"
        return {"schemaSupported": False, "partialDecode": True, "warnings": [f"{reason}. {V3_LIVE_CHECK}."]}

    obj = b.payload(entry)
    warnings = []
    name_ref = next(b.references(obj, "sensorName"), None)
    name_entry = name_ref[2] if name_ref else next((e for e in b.module_list if e["name"] == "sensorName"), None)
    addr, addr_type, data_type, id_reg, chip_id, id_mask = struct.unpack_from("<6I", obj, 0x2C)
    min_ref = next(b.references(obj, "minLineCount"), None)
    min_lc = None
    if min_ref:
        if min_ref[2]["size"] >= 4:
            min_lc = u32(b.payload(min_ref[2]), 0)
        else:
            warnings.append("v3 minLineCount payload is shorter than 4 bytes")
    mclk = None
    power = next(b.references(obj, "powerSetting"), None)
    if power:
        pwr = b.payload(power[2])
        if len(pwr) == power[1] * 12:
            mclk = next((value for kind, value, _ in struct.iter_unpack("<III", pwr) if kind == 0), None)
        else:
            warnings.append("v3 powerSetting size does not match its record count")

    modes = []
    res_info = next(b.references(obj, "resolutionInfo"), None)
    res_data = next(b.references(b.payload(res_info[2]), "resolutionData"), None) if res_info else None
    if res_data:
        _, count, res = res_data
        stride, remainder = divmod(res["size"], count)
        if not remainder and stride >= 0x90:
            payload = b.payload(res)
            for pos in range(0, len(payload), stride):
                index = pos // stride
                try:
                    modes.append(decode_v3_mode(b, payload[pos : pos + stride], res["fileOffset"] + pos, index, warnings))
                except ValueError as exc:
                    warnings.append(f"Mode {index}: {exc}. {V3_LIVE_CHECK}.")
        else:
            warnings.append(f"Invalid v3 resolutionData size {res['size']} for {count} modes. {V3_LIVE_CHECK}.")
    if not modes:
        warnings.append(f"Decoded 0 resolution modes. {V3_LIVE_CHECK}.")

    init_tables = []
    init = next(b.references(obj, "initSettings"), None)
    if init:
        try:
            init_tables = [
                b.register_table(count, regs) for _, count, regs in b.references(b.payload(init[2]), "regSetting")
                if regs["size"] == count * 40
            ]
            require(bool(init_tables), "Missing valid regSetting reference")
        except ValueError as exc:
            warnings.append(f"initSettings partial decode: {exc}. {V3_LIVE_CHECK}.")

    return {
        "schemaSupported": True, "partialDecode": bool(warnings), "warnings": warnings, "fileOffset": entry["fileOffset"],
        **audit_shared_values(init_tables + [m["resSettings"] for m in modes], "canonicalValueID", offset_fallback=True),
        "slaveInfo": {
            "sensorName": cstr(b.payload(name_entry)) if name_entry else "",
            "sensorId": f"0x{chip_id:04X}", "sensorIdReg": f"0x{id_reg:04X}", "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{addr:02X}", "slaveAddr7Bit": f"0x{addr >> 1:02X}", "mclkHz": mclk,
            "addrType": addr_type, "dataType": data_type,
        },
        "exposureControlInfo": {
            "maxAnalogGain": f64(obj, 0x118), "maxDigitalGain": f64(obj, 0x120),
            "verticalOffset": u32(obj, 0x130), "maxLineCount": u32(obj, 0x13C), "minLineCount": min_lc,
        },
        "resolutionData": modes, "initSettingsCount": len(init_tables), "initTables": init_tables,
    }


def decode_container(blob: bytes, strict_crc: bool = True) -> tuple[CamXv3Binary | CamXv6Binary, dict]:
    require(len(blob) >= 0x28 and blob.startswith(MAGIC), "Not a QTI Chromatix binary")
    major, minor, patch = struct.unpack_from("<HHI", blob, 0x20)
    if major == 6:
        v6 = CamXv6Binary(blob, strict_crc)
        return v6, decode_sensor_driver(v6)
    if major == 3:
        v3 = CamXv3Binary(blob, strict_crc)
        return v3, decode_v3_sensor_driver(v3)
    raise ValueError(f"Unsupported Chromatix container major version {major}.{minor}.{patch} (supported majors: 3 and 6)")


def print_mode_diff(drv: dict) -> None:
    modes = drv.get("resolutionData") or []
    if len(modes) < 2:
        return
    seq_maps: list[dict[int, list[str]]] = []
    all_addrs: set[int] = set()
    for m in modes:
        mp: dict[int, list[str]] = {}
        for w in m["resSettings"]["writes"]:
            val_str = ",".join(f"0x{v:X}" for v in w["values"]) if w["values"] else "<empty>"
            sh = f"(sh={w['valueSymbolRefCount']})" if w.get("valueSymbolRefCount", 0) > 1 else ""
            mp.setdefault(w["address"], []).append(f"{val_str}{sh}")
        seq_maps.append(mp)
        all_addrs.update(mp.keys())
    varying = [a for a in sorted(all_addrs) if len({tuple(mp.get(a, ())) for mp in seq_maps}) > 1]
    if not varying:
        return
    header = "  Reg    | " + " | ".join(f"M{m['resIndex']}({m['width']}x{m['height']})" for m in modes)
    print("  [Cross-Mode Varying Registers (ordered sequences; sh=N indicates shared symbol refcount > 1!)]")
    print(header)
    for addr in varying:
        cols = " | ".join("->".join(mp[addr]) if addr in mp else "-" for mp in seq_maps)
        print(f"  0x{addr:04X} | {cols}")
    print()


def print_summary(filename: str, b: CamXv3Binary | CamXv6Binary, drv: dict, show_diff: bool) -> None:
    crc = b.header["checksum"]
    print(f"=== {filename} | {b.header['fileSize']:,} B | v{b.header['version']} | "
          f"{crc['algorithm']} {crc['stored']} ({'VALID' if crc['valid'] else 'INVALID'}) | "
          f"schemaSupported={drv.get('schemaSupported')} partial={drv.get('partialDecode')} "
          f"sharedValSyms={drv.get('sharedValueSymbolCount', 0)} ===")
    for w in drv.get("warnings") or []:
        print(f"  WARN: {w}")
    if not drv.get("schemaSupported"):
        if isinstance(b, CamXv6Binary):
            print(f"  Modules present: {[m['nameHash'] for m in b.module_list]}\n")
        else:
            print(f"  Named symbols present: {len(b.symbols)}\n")
        return
    s = drv["slaveInfo"]
    e = drv["exposureControlInfo"]
    print(f"  Sensor: {s['sensorName']} | ChipID={s['sensorId']}@{s['sensorIdReg']} | "
          f"I2C={s['slaveAddr8Bit']} (7b {s['slaveAddr7Bit']}) | MCLK={s['mclkHz']}")
    print(f"  Exposure: maxAnalogGain={e['maxAnalogGain']}x maxDigitalGain={e['maxDigitalGain']}x "
          f"maxLineCount={e['maxLineCount']} minLineCount={e['minLineCount']} vOff={e['verticalOffset']}")
    print("  Idx | Size      | FPS   | LLP  | FLL  | LineRate/s | OP_MHz | PHY       | Settle | Bin | PDAF | Regs")
    for m in drv["resolutionData"]:
        if m["frameRate"] is None:
            print(f"  {m['resIndex']:>3} | {m['width']:>4}x{m['height']:<4} | timing unavailable | {m['resSettings']['count']} writes")
            continue
        phy = f"{m['csiLaneCount']}x{'C' if m['is3Phase'] else 'D'}/{m['bitWidth']}b"
        print(f"  {m['resIndex']:>3} | {m['width']:>4}x{m['height']:<4} | {m['frameRate']:>5.2f} | "
              f"{m['lineLengthPixelClock']:>4} | {m['frameLengthLines']:>4} | "
              f"{m['lineRateDeclaredHz']:>10.0f} | {m['outputPixelClockHz']/1e6:>6.1f} | "
              f"{phy:<9} | {str(m['settleTimeNs'] or 'auto'):<6} | "
              f"{m['horizontalBinning']}x{m['verticalBinning']} | "
              f"{'yes' if m['pdafConfigured'] else '-':<4} | {m['resSettings']['count']}")
    print()
    if show_diff:
        print_mode_diff(drv)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", type=Path, nargs="+", help="One or more CamX v3 or v6 sensormodule .bin files")
    ap.add_argument("--json", action="store_true", help="Output full decoded JSON")
    ap.add_argument("--registers", action="store_true", help="Dump per-mode register writes")
    ap.add_argument("--diff-modes", action="store_true", help="Print cross-mode varying ordered I2C register sequences")
    ap.add_argument("--allow-bad-crc", action="store_true", help="Decode even if the checksum fails")
    ap.add_argument("--write-fixed-crc", type=Path, help="Validate one .bin and write a checksum-recomputed copy to a new path")
    args = ap.parse_args()

    if args.write_fixed_crc and len(args.files) != 1:
        ap.error("--write-fixed-crc requires exactly one input .bin file")

    out = []
    all_ok = True
    for path in args.files:
        try:
            if args.write_fixed_crc:
                same_target = args.write_fixed_crc.resolve() == path.resolve()
                if not same_target and args.write_fixed_crc.exists() and path.exists():
                    try:
                        same_target = os.path.samefile(args.write_fixed_crc, path)
                    except OSError:
                        same_target = False
                if same_target:
                    raise ValueError("--write-fixed-crc must write to a new path, never overwrite stock input in place")
            blob = path.read_bytes()
            b, drv = decode_container(blob, strict_crc=not (args.allow_bad_crc or args.write_fixed_crc))
            if args.write_fixed_crc:
                if not drv.get("schemaSupported") or drv.get("partialDecode"):
                    raise ValueError(f"Refusing --write-fixed-crc on unsupported/partial decode ({drv.get('warnings')})")
                crc = b.header["checksum"]
                fixed = blob[:crc["fileOffset"]] + struct.pack(b.crc_format, int(crc["computed"], 16))
                args.write_fixed_crc.parent.mkdir(parents=True, exist_ok=True)
                args.write_fixed_crc.write_bytes(fixed)
                b, drv = decode_container(args.write_fixed_crc.read_bytes())
            valid = b.header["checksum"]["valid"]
            ok_this = valid and drv.get("schemaSupported", False) and (not drv.get("partialDecode", True))
            all_ok = all_ok and ok_this
            rec = {
                "filename": path.name,
                "containerValid": valid,
                "schemaSupported": drv.get("schemaSupported", False),
                "partialDecode": drv.get("partialDecode", False),
                "header": b.header,
                "modules": b.module_list,
                "SensorDriverData": drv,
            }
            out.append(rec)
            if not args.json:
                print_summary(path.name, b, drv, show_diff=args.diff_modes)
                if args.registers and drv.get("schemaSupported"):
                    for m in drv["resolutionData"]:
                        print(f"  -- resSettings[{m['resIndex']}] ({m['width']}x{m['height']}@{m['frameRate']}fps) --")
                        for w in m["resSettings"]["writes"]:
                            vals = " ".join(f"0x{v:X}" for v in w["values"])
                            print(f"     [{w['seq']:>2}] 0x{w['address']:04X} = {vals} (sym={w['valueSymbolID']} ref={w['valueSymbolRefCount']} off=0x{w['fileOffset']:X})")
                    print()
        except Exception as exc:
            all_ok = False
            out.append({"filename": path.name, "containerValid": False, "schemaSupported": False, "partialDecode": True, "error": str(exc)})
            if not args.json:
                print(f"=== {path.name} | ERROR: {exc} ===\n")
    if args.json:
        print(json.dumps(out, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
