#!/usr/bin/env python3
"""OpenCamSilicon Offline Sensor Mode Atlas CLI (ocs_atlas.py).

Deterministic companion tool designed for both strong models and small local models:
  - scan    : Discover camera binaries/configs, detect platform & container version, route to Card 2 or Card 3.
  - probe   : Anti-dead-end universal binary anatomy inspector (.bin headers/CRC/sections + diff-vs-v6, .so ELF64 symbols/strings).
  - extract : Deterministic extractor for Qualcomm Chromatix v3, v5, and v6 sensor modules + sibling .so / OEM JSON hints.
  - sanity  : Hard physics + anti-hallucination semantic verifier for atlas JSON files.
  - handoff : 3-round circuit-breaker bundle exporter when hitting a genuinely unsupported container/architecture.

Pure Python 3.10+ standard library (zero external dependencies).
"""

from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import zlib
from typing import Any


QTI_MAGIC = b"QTI Chromatix Header"
CRC64_POLY = 0x42F0E1EBA9EA3693
CRC64_MASK = (1 << 64) - 1
SECTION_NAMES = {0: "modules", 1: "data", 2: "modes", 3: "symbols"}

V6_SENSOR_DRIVER_HASH = 0xA6256B090AD345A1
V6_PD_CONFIG_HASH = 0xB8BA2D73E09014CF

STREAM_TYPE_NAMES = {
    0: "UNKNOWN",
    1: "IMAGE",
    2: "PDAF",
    3: "META",
    4: "IMAGE_LONG",
    5: "IMAGE_SHORT",
    6: "IMAGE_MID",
    7: "IMAGE_VERY_SHORT",
    8: "PHASE_PIXEL",
    9: "QPDAF",
}

CSI_DT_NAMES = {
    0x12: "EMBEDDED_8B",
    0x19: "PDAF_RAW10_VENDOR",
    0x2A: "RAW8",
    0x2B: "RAW10",
    0x2C: "RAW12",
    0x2D: "RAW14",
    0x2E: "RAW16",
    0x30: "USER_DEF_0",
    0x31: "USER_DEF_1",
    0x32: "USER_DEF_2",
}

# Common Qualcomm CamX SensorModeCapability enum hints (may vary slightly across OEM forks; always cross-check streams & regs!)
CAMX_CAP_NAMES = {
    0: "Normal",
    1: "HFR",
    2: "QuadCFA",
    3: "PDAF",
    4: "QuadCFA_Remosaic",
    5: "HDR_Generic",
    6: "SHDR",
    7: "FSIN",
    8: "SHDR",
    9: "Custom1",
    10: "ISZ_InSensorZoom",
    11: "Custom3",
    12: "StaggeredHDR",
    13: "MFHDR",
    14: "Internal_QuadSHDR",
    15: "AEB",
    16: "Internal",
    17: "Binning",
    18: "LN4",
    19: "DCG_Type19",
    26: "VideoMode",
    28: "VideoNight",
    29: "NonRMSC_SensorCrop",
    31: "DCGCombine",
    33: "BayerOut_RMSC",
}

WATCHLIST_REGS = {
    # Common OmniVision / OVX / OV50 / OV48 / OV32
    0x0360, 0x300A, 0x300B, 0x3500, 0x3501, 0x3502, 0x3506, 0x3508, 0x3509, 0x350A, 0x350D,
    0x3540, 0x3541, 0x3542, 0x3546, 0x3548, 0x3549, 0x354A,
    0x3580, 0x3586, 0x3588, 0x358A,
    0x376C, 0x3808, 0x380A, 0x380C, 0x380E, 0x3820, 0x3821, 0x3823, 0x3C00,
    0x5000, 0x5002, 0x5004, 0x5006, 0x501A, 0x501B, 0x501D, 0x501E, 0x6A03,
    # Common Sony IMX / LYT (DCG 0x3170-72 / +0x10 0x3180-82; DOL 0x3180-81 / 0x3190-91; LN2/LN4 0x3144 / 0x31A4)
    0x0112, 0x0113, 0x0202, 0x0204, 0x020E, 0x0216, 0x0224, 0x0225, 0x0226,
    0x0340, 0x0342, 0x3010, 0x3144, 0x3162, 0x3163, 0x3164, 0x3170, 0x3171, 0x3172, 0x3180, 0x3181, 0x3182, 0x3190, 0x3191, 0x31A4, 0x320B, 0x320D, 0x321C,
    # Common Samsung S5K (includes iDCG/DSG 0x021E/0x0262/0x0722 and HP9/HPE preset 0x0B30)
    0x0000, 0x0202, 0x0204, 0x021E, 0x0262, 0x0340, 0x0342, 0x0700, 0x0702, 0x0722, 0x0B30, 0x6028, 0x6F12, 0xFCFC,
    # Common SmartSens SC / STX
    0x320C, 0x320E, 0x3E00, 0x3E01, 0x3E02, 0x3E06, 0x3E08, 0x3E09, 0x3E10, 0x3E12, 0x3E16, 0x3E26,
}

VALID_HDR_CATEGORIES = {
    "SINGLE_STREAM",
    "ON_CHIP_DCG14",
    "ON_CHIP_DCG12",
    "ON_CHIP_DCG16",
    "SPLIT_DXG_2X10B",
    "SPLIT_DXG_2X12B",
    "STAGGER2_DOL2",
    "STAGGER3_DOL3",
    "TCG_LOFIC",
    "DCG_LOFIC",
    "QUAD_REMOSAIC",
    "ISZ_CROP",
    "HFR_VIDEO",
    "COMPANION_ISP_CHANNEL",
    "UNKNOWN_NEEDS_LIVE_TEST",
}

SENSOR_PART_RE = re.compile(
    rb"\b(?:ovx[0-9a-z]{3,6}|ov[0-9]{2,4}[a-z0-9]{0,5}|imx[0-9]{3}[a-z0-9]{0,4}|"
    rb"lyt[0-9]{3}[a-z0-9]{0,4}|s5k[a-z0-9]{2,6}|sc[0-9]{3,4}[a-z]{1,4}|"
    rb"stx[0-9]{3,5}[a-z]?|gc[0-9]{4}[a-z0-9]?|hi[0-9]{3,4}[a-z]?)\b",
    re.IGNORECASE,
)

HDR_STRING_RE = re.compile(
    rb"(?:dcg|dxg|lofic|tcg|stagger|shdr|dol[23]|hdr|comb|dual.?gain|conversion|video.?night|"
    rb"CalculateExposure|FillExposureSettings|GetSensorLibraryAPIs|maxAnalogGain|hcg|lcg)",
    re.IGNORECASE,
)


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def f64(buf: bytes, off: int) -> float:
    return struct.unpack_from("<d", buf, off)[0]


def cstr(buf: bytes) -> str:
    return buf.split(b"\0", 1)[0].decode("ascii", errors="replace")


@lru_cache(maxsize=1)
def _crc64_table() -> tuple[int, ...]:
    tbl = []
    for i in range(256):
        v = i
        for _ in range(8):
            v = (v >> 1) ^ (CRC64_POLY if v & 1 else 0)
        tbl.append(v)
    return tuple(tbl)


def camx_crc64(body: bytes) -> int:
    tbl = _crc64_table()
    v = CRC64_MASK
    for b in body + struct.pack("<I", len(body)):
        v = (v >> 8) ^ tbl[(v ^ b) & 0xFF]
    return v ^ CRC64_MASK


def detect_bin_container(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    info: dict[str, Any] = {
        "file": path.name,
        "size": len(raw),
        "sha256": sha256(raw).hexdigest(),
        "container": "unknown",
        "majorVersion": None,
        "versionTuple": None,
        "parser": None,
        "binaryTag": None,
        "checksumValid": False,
        "checksumType": None,
    }
    if len(raw) >= 0xA8 + 4 and raw.startswith(QTI_MAGIC):
        declared = u32(raw, 0x1C)
        ver = struct.unpack_from("<HHI", raw, 0x20)
        info["majorVersion"] = ver[0]
        info["versionTuple"] = list(ver)
        info["parser"] = cstr(raw[0x28:0x58])
        info["binaryTag"] = cstr(raw[0x58:0x98])
        info["container"] = f"qti-chromatix-v{ver[0]}"
        if declared == len(raw) - 4:
            stored = u32(raw, declared)
            calc = zlib.crc32(raw[:declared]) & 0xFFFFFFFF
            info["checksumType"] = "CRC32"
            info["checksumValid"] = stored == calc
        elif declared == len(raw) - 8:
            stored = struct.unpack_from("<Q", raw, declared)[0]
            calc = camx_crc64(raw[:declared])
            info["checksumType"] = "CRC64"
            info["checksumValid"] = stored == calc
        elif declared == len(raw):
            # Older Qualcomm Chromatix v2.0.0 (SM8250) and v3.0.1 (SM8350) omit trailing CRC
            info["checksumType"] = "NONE"
            info["checksumValid"] = True
    elif raw.startswith(b"\x7fELF"):
        info["container"] = "elf"
    return info


# ---------------------------------------------------------------------------
# Qualcomm Chromatix v2 Decoder (SM8250 / Parameter Parser V2.0.0 / 64-bit Sym)
# ---------------------------------------------------------------------------
class CamXv2Binary:
    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xE8 and blob.startswith(QTI_MAGIC), "Not a QTI Chromatix binary")
        declared = u32(blob, 0x1C)
        require(declared == len(blob) or declared == len(blob) - 4, f"v2 body size {declared} != len ({len(blob)})")
        ver = struct.unpack_from("<HHI", blob, 0x20)
        require(ver[0] == 2, f"Expected v2 container, got {ver}")
        dir_off, sec_cnt = struct.unpack_from("<II", blob, 0x98)
        require(dir_off >= 0xA0 and sec_cnt >= 2 and dir_off + sec_cnt * 24 <= declared, "Invalid v2 directory")

        secs: dict[int, tuple[int, int]] = {}
        for kind, start, length in struct.iter_unpack("<QQQ", blob[dir_off : dir_off + sec_cnt * 24]):
            secs[kind] = (start, length)
        require(0 in secs and 1 in secs, "Missing v2 symbol or data section")
        self.data_start, self.data_size = secs[1]
        self.data = blob[self.data_start : self.data_start + self.data_size]

        sym_s, sym_l = secs[0]
        require(sym_l > 0 and sym_l % 72 == 0, f"Invalid v2 symbol table size {sym_l}")
        self.module_list: list[dict[str, Any]] = []
        self.symbols: dict[int, dict[str, Any]] = {}
        for eid, nb, flags_q, parent_q, off, sz in struct.iter_unpack("<Q32s4Q", blob[sym_s : sym_s + sym_l]):
            require(off + sz <= self.data_size, f"v2 symbol {eid} out of bounds")
            entry = {
                "symbolID": eid, "name": cstr(nb), "offset": off, "size": sz,
                "fileOffset": self.data_start + off, "gid": 0,
            }
            self.symbols[eid] = entry
            self.module_list.append(entry)

        self.header = {
            "container": "qti-chromatix-v2",
            "version": ".".join(map(str, ver)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "symbolCount": len(self.symbols),
            "checksum": {"algorithm": "NONE", "valid": True, "stored": "NONE"},
            "sha256": sha256(blob).hexdigest(),
        }

    def payload(self, entry: dict[str, Any]) -> bytes:
        return self.data[entry["offset"] : entry["offset"] + entry["size"]]

    def refs(self, obj: bytes, name: str) -> list[tuple[int, int, dict[str, Any]]]:
        hits = []
        for off in range(0, len(obj) - 15, 8):
            cnt, eid = struct.unpack_from("<QQ", obj, off)
            ent = self.symbols.get(eid)
            if cnt and ent is not None and ent["name"] == name:
                hits.append((off, cnt, ent))
        return hits

    def reg_table(self, count: int, entry: dict[str, Any]) -> list[dict[str, Any]]:
        pb = self.payload(entry)
        require(len(pb) == count * 80, f"v2 regSetting len {len(pb)} != {count}*80")
        writes = []
        for seq, rec in enumerate(struct.iter_unpack("<10Q", pb)):
            _, _, addr, vcnt, vsid, addr_t, data_t, op, dcnt, dsid = rec
            vals = []
            if vcnt and vsid in self.symbols:
                vb = self.payload(self.symbols[vsid])
                if len(vb) == 8 * vcnt:
                    vals = [v for (v,) in struct.iter_unpack("<Q", vb)]
            delay = 0
            if dcnt and dsid in self.symbols and self.symbols[dsid]["size"] >= 8:
                delay = struct.unpack_from("<Q", self.payload(self.symbols[dsid]), 0)[0]
            writes.append({
                "seq": seq, "addr": f"0x{addr:04X}", "addrInt": addr,
                "values": vals,
                "valHex": ",".join(f"0x{v:02X}" if v <= 0xFF else f"0x{v:04X}" for v in vals),
                "addrType": addr_t, "dataType": data_t, "delayMs": delay, "op": op,
            })
        return writes


def decode_v2_sensor(b: CamXv2Binary) -> dict[str, Any]:
    sdd_ent = next((e for e in b.module_list if e["name"] == "sensorDriverData"), None)
    require(sdd_ent is not None and sdd_ent["size"] >= 0x200, "Missing v2 sensorDriverData")
    obj = b.payload(sdd_ent)

    name_refs = b.refs(obj, "sensorName")
    sname = cstr(b.payload(name_refs[0][2])) if name_refs else b.header["binaryTag"]
    slave_addr, _, _, id_reg, chip_id, id_mask = struct.unpack_from("<6Q", obj, 0x28)
    id_mask &= 0xFFFFFFFF

    mclk = None
    pwr_refs = b.refs(obj, "powerSetting")
    if pwr_refs:
        pb = b.payload(pwr_refs[0][2])
        if len(pb) == pwr_refs[0][1] * 24:
            mclk = next((val for kind, val, _ in struct.iter_unpack("<QQQ", pb) if kind == 0 and val > 1_000_000), None)

    gains_off = 0x150
    for cand_off in (0x150, 0x148, 0x158, 0x140):
        if cand_off + 16 <= len(obj):
            g1, g2 = struct.unpack_from("<dd", obj, cand_off)
            if math.isfinite(g1) and math.isfinite(g2) and 1.0 <= g1 <= 512.0 and 1.0 <= g2 <= 64.0:
                gains_off = cand_off
                break
    max_ag = f64(obj, gains_off)
    max_dg = f64(obj, gains_off + 8)
    v_off = struct.unpack_from("<Q", obj, gains_off + 0x20)[0] if gains_off + 0x28 <= len(obj) else 0
    max_lc = struct.unpack_from("<Q", obj, gains_off + 0x38)[0] if gains_off + 0x40 <= len(obj) else 0
    min_refs = b.refs(obj, "minLineCount")
    min_lc = struct.unpack_from("<Q", b.payload(min_refs[0][2]), 0)[0] if (min_refs and min_refs[0][2]["size"] >= 8) else None

    res_refs = b.refs(obj, "resolutionInfo")
    require(bool(res_refs), "Missing v2 resolutionInfo")
    rd_refs = b.refs(b.payload(res_refs[0][2]), "resolutionData")
    require(bool(rd_refs), "Missing v2 resolutionData")
    _, m_cnt, rd_ent = rd_refs[0]
    m_blob = b.payload(rd_ent)
    require(m_cnt > 0 and len(m_blob) % m_cnt == 0, f"Invalid v2 resolutionData {len(m_blob)}/{m_cnt}")
    m_stride = len(m_blob) // m_cnt

    modes = []
    for idx in range(m_cnt):
        mb = m_blob[idx * m_stride : (idx + 1) * m_stride]
        st_ref = next(
            (r for r in b.refs(mb, "streamConfiguration") if r[1] <= 16 and r[2]["size"] % r[1] == 0 and r[2]["size"] // r[1] >= 64),
            None,
        )
        require(st_ref is not None, f"v2 Mode {idx} missing streamConfiguration")
        st_off, st_cnt, st_ent = st_ref
        st_pb = b.payload(st_ent)
        st_stride = st_ent["size"] // st_cnt

        streams = []
        for pos in range(0, len(st_pb), st_stride):
            vc_val, dt, x0, y0, w, h, bits, st_type = struct.unpack_from("<8Q", st_pb, pos)
            streams.append({
                "vc": str(vc_val),
                "dataFormatHex": f"0x{dt:02X}",
                "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                "xStart": x0, "yStart": y0, "width": w, "height": h,
                "bitWidth": bits, "streamType": st_type,
                "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
            })

        reg_ref = next((r for r in b.refs(mb, "regSetting") if r[2]["size"] == r[1] * 80), None)
        regs = b.reg_table(reg_ref[1], reg_ref[2]) if reg_ref else []

        llp, fll, min_hbi, min_vbi, op_clk, hbin, vbin = struct.unpack_from("<7Q", mb, st_off + 0x10)
        fps = f64(mb, st_off + 0x48)
        lanes = struct.unpack_from("<Q", mb, st_off + 0x50)[0]
        settle, cphy_flag = struct.unpack_from("<2Q", mb, st_off + 0x68)

        caps = []
        cap_refs = b.refs(mb, "capability")
        if cap_refs and cap_refs[0][2]["size"] == 8 * cap_refs[0][1]:
            caps = list(struct.unpack(f"<{cap_refs[0][1]}Q", b.payload(cap_refs[0][2])))

        mode_max_gain = None
        mg_refs = b.refs(mb, "maxAnalogGain")
        if mg_refs and mg_refs[0][2]["size"] == 8:
            val = f64(b.payload(mg_refs[0][2]), 0)
            if 0.0 < val <= 4096.0:
                mode_max_gain = val

        primary = next((s for s in streams if s["streamType"] == 1), streams[0] if streams else None)
        modes.append(_build_mode_record(
            res_index=idx, primary=primary, streams=streams, fps=fps, llp=llp, fll=fll,
            op_clk=op_clk, lanes=lanes, is_cphy=bool(cphy_flag), settle=settle,
            hbin=hbin, vbin=vbin, caps=caps, mode_min_gain=None, mode_max_gain=mode_max_gain,
            global_max_ag=max_ag, regs=regs,
        ))

    return {
        "header": b.header,
        "slaveInfo": {
            "sensorName": sname,
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{slave_addr:02X}",
            "slaveAddr7Bit": f"0x{slave_addr >> 1:02X}",
            "mclkHz": mclk,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": "0x0000",
            "coarseIntegrationTimeAddr": "0x0000",
            "globalAnalogGainAddr": "0x0000",
            "maxAnalogGain": round(max_ag, 4),
            "maxDigitalGain": round(max_dg, 4),
            "verticalOffset": v_off,
            "maxLineCount": max_lc,
            "minLineCount": min_lc,
        },
        "modes": modes,
    }


# ---------------------------------------------------------------------------
# Qualcomm Chromatix v3 Decoder (SM8550 / SM8650 / Named Symbol Table)
# ---------------------------------------------------------------------------
class CamXv3Binary:
    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xA8 + 4 and blob.startswith(QTI_MAGIC), "Not a QTI Chromatix binary")
        declared = u32(blob, 0x1C)
        ver = struct.unpack_from("<HHI", blob, 0x20)
        require(ver[0] == 3, f"Expected v3 container, got {ver}")
        self.ver_tuple = ver
        has_crc32 = declared == len(blob) - 4
        no_crc_v30 = declared == len(blob) and ver < (3, 1, 0)
        require(has_crc32 or no_crc_v30, f"v3 body size {declared} != len-4 ({len(blob)-4}) or len ({len(blob)})")
        if has_crc32:
            stored = u32(blob, declared)
            calc = zlib.crc32(blob[:declared]) & 0xFFFFFFFF
            require(not strict_crc or stored == calc, f"v3 CRC32 mismatch: 0x{stored:08X} != 0x{calc:08X}")
            crc_info = {"algorithm": "CRC32", "valid": stored == calc, "stored": f"0x{stored:08X}"}
        else:
            crc_info = {"algorithm": "NONE", "valid": True, "stored": "NONE"}
        _, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
        require(dir_off >= 0xA8 and sec_cnt >= 2 and dir_off + sec_cnt * 12 <= declared, "Invalid v3 directory")

        secs: dict[int, tuple[int, int]] = {}
        for kind, start, length in struct.iter_unpack("<III", blob[dir_off : dir_off + sec_cnt * 12]):
            secs[kind] = (start, length)
        require(0 in secs and 1 in secs, "Missing v3 symbol or data section")
        self.data_start, self.data_size = secs[1]
        self.data = blob[self.data_start : self.data_start + self.data_size]

        sym_s, sym_l = secs[0]
        # Qualcomm Chromatix v3.4 (e.g. SM8475 / HyperOS 3) uses 56B symbol records
        # (<I32s5I>: eid, name32, w0, w1, w2, off, sz) instead of 60B (<I32s6I>).
        require(sym_l % 60 == 0 or sym_l % 56 == 0, f"Invalid v3 symbol table size {sym_l}")
        def _valid_v3_stride(stride: int) -> bool:
            if sym_l % stride != 0 or sym_l < stride:
                return False
            fmt = "<I32s6I" if stride == 60 else "<I32s5I"
            for idx_check in range(min(4, sym_l // stride)):
                rec = struct.unpack_from(fmt, blob, sym_s + idx_check * stride)
                name_raw = rec[1]
                off_v, sz_v = (rec[5], rec[6]) if stride == 60 else (rec[5], rec[6])
                nm = cstr(name_raw)
                if not nm or not all(32 <= ord(ch) < 127 for ch in nm) or off_v + sz_v > self.data_size:
                    return False
            return True

        sym_stride60 = _valid_v3_stride(60) if (sym_l % 60 == 0 and sym_l % 56 == 0) else (sym_l % 60 == 0)
        self.module_list: list[dict[str, Any]] = []
        self.symbols: dict[int, dict[str, Any]] = {}
        if sym_stride60:
            for eid, nb, ver_w, kind_w, mode_idx, off, sz, gid in struct.iter_unpack("<I32s6I", blob[sym_s : sym_s + sym_l]):
                entry = {
                    "symbolID": eid, "name": cstr(nb), "offset": off, "size": sz,
                    "fileOffset": self.data_start + off, "gid": gid,
                }
                self.symbols[eid] = entry
                self.module_list.append(entry)
        else:
            for eid, nb, w0, w1, w2, off, sz in struct.iter_unpack("<I32s5I", blob[sym_s : sym_s + sym_l]):
                require(off + sz <= self.data_size, f"v3.4 symbol {eid} out of bounds")
                entry = {
                    "symbolID": eid, "name": cstr(nb), "offset": off, "size": sz,
                    "fileOffset": self.data_start + off, "gid": 0,
                }
                self.symbols[eid] = entry
                self.module_list.append(entry)

        self.header = {
            "container": "qti-chromatix-v3",
            "version": ".".join(map(str, ver)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "symbolCount": len(self.symbols),
            "checksum": crc_info,
            "sha256": sha256(blob).hexdigest(),
        }

    def payload(self, entry: dict[str, Any]) -> bytes:
        return self.data[entry["offset"] : entry["offset"] + entry["size"]]

    def refs(self, obj: bytes, name: str) -> list[tuple[int, int, dict[str, Any]]]:
        hits = []
        for off in range(0, len(obj) - 7, 4):
            cnt, eid = struct.unpack_from("<II", obj, off)
            ent = self.symbols.get(eid)
            if cnt and ent is not None and ent["name"] == name:
                hits.append((off, cnt, ent))
        return hits

    def reg_table(self, count: int, entry: dict[str, Any]) -> list[dict[str, Any]]:
        pb = self.payload(entry)
        require(len(pb) == count * 40, f"v3 regSetting len {len(pb)} != {count}*40")
        writes = []
        for seq, rec in enumerate(struct.iter_unpack("<10I", pb)):
            _, _, addr, vcnt, vsid, addr_t, data_t, op, dcnt, dsid = rec
            vals = []
            if vcnt and vsid in self.symbols:
                vb = self.payload(self.symbols[vsid])
                if len(vb) == 4 * vcnt:
                    vals = [v for (v,) in struct.iter_unpack("<I", vb)]
            delay = 0
            if dcnt and dsid in self.symbols and self.symbols[dsid]["size"] >= 4:
                delay = u32(self.payload(self.symbols[dsid]), 0)
            writes.append({
                "seq": seq, "addr": f"0x{addr:04X}", "addrInt": addr,
                "values": vals,
                "valHex": ",".join(f"0x{v:02X}" if v <= 0xFF else f"0x{v:04X}" for v in vals),
                "addrType": addr_t, "dataType": data_t, "delayMs": delay, "op": op,
            })
        return writes


def decode_v3_sensor(b: CamXv3Binary) -> dict[str, Any]:
    sdd_ent = next((e for e in b.module_list if e["name"] == "sensorDriverData"), None)
    require(sdd_ent is not None and sdd_ent["size"] >= 0x140, "Missing v3 sensorDriverData")
    obj = b.payload(sdd_ent)

    name_refs = b.refs(obj, "sensorName")
    sname = cstr(b.payload(name_refs[0][2])) if name_refs else b.header["binaryTag"]
    if b.ver_tuple < (3, 1, 0) or len(obj) <= 528:
        slave_off = 0x1C
    elif b.ver_tuple >= (3, 6, 0) or len(obj) >= 720:
        slave_off = 0x3C
    else:
        slave_off = 0x2C
    slave_addr, _, _, id_reg, chip_id, id_mask = struct.unpack_from("<6I", obj, slave_off)

    mclk = None
    pwr_refs = b.refs(obj, "powerSetting")
    if pwr_refs:
        pb = b.payload(pwr_refs[0][2])
        if len(pb) == pwr_refs[0][1] * 12:
            mclk = next((val for kind, val, _ in struct.iter_unpack("<III", pb) if kind == 0 and val > 1_000_000), None)

    # Auto-detect v3 maxAnalogGain / maxDigitalGain float64 pair (0xD4 SM8350 v3.0.1, 0xF4 SM8475 v3.4, 0x118/0x11C SM8550/SM8650 v3.5, 0x12C HyperOS 4 v3.6)
    gains_off = 0x118
    for cand_off in (0xD4, 0xF4, 0x12C, 0x11C, 0x118, 0x120, 0x114, 0x128, 0x130):
        if cand_off + 16 <= len(obj):
            g1, g2 = struct.unpack_from("<dd", obj, cand_off)
            if math.isfinite(g1) and math.isfinite(g2) and 1.0 <= g1 <= 512.0 and 1.0 <= g2 <= 64.0:
                gains_off = cand_off
                break
    max_ag = f64(obj, gains_off)
    max_dg = f64(obj, gains_off + 8)
    v_off = u32(obj, gains_off + 0x18)
    max_lc = u32(obj, gains_off + 0x24)
    min_refs = b.refs(obj, "minLineCount")
    min_lc = u32(b.payload(min_refs[0][2]), 0) if (min_refs and min_refs[0][2]["size"] >= 4) else None

    res_refs = b.refs(obj, "resolutionInfo")
    require(bool(res_refs), "Missing v3 resolutionInfo")
    rd_refs = b.refs(b.payload(res_refs[0][2]), "resolutionData")
    require(bool(rd_refs), "Missing v3 resolutionData")
    _, m_cnt, rd_ent = rd_refs[0]
    m_blob = b.payload(rd_ent)
    require(m_cnt > 0 and len(m_blob) % m_cnt == 0, f"Invalid v3 resolutionData {len(m_blob)}/{m_cnt}")
    m_stride = len(m_blob) // m_cnt

    modes = []
    for idx in range(m_cnt):
        mb = m_blob[idx * m_stride : (idx + 1) * m_stride]
        st_ref = next(
            (r for r in b.refs(mb, "streamConfiguration") if r[1] <= 16 and r[2]["size"] % r[1] == 0 and r[2]["size"] // r[1] >= 32),
            None,
        )
        require(st_ref is not None, f"v3 Mode {idx} missing streamConfiguration")
        st_off, st_cnt, st_ent = st_ref
        st_pb = b.payload(st_ent)
        st_stride = st_ent["size"] // st_cnt

        streams = []
        for pos in range(0, len(st_pb), st_stride):
            srec = st_pb[pos : pos + st_stride]
            if st_stride == 32:
                # SM8350 Chromatix v3.0.1 stores VC directly as scalar u32 (<8I>)
                vc_val, dt, x0, y0, w, h, bits, st_type = struct.unpack_from("<8I", srec, 0)
                vc_str = str(vc_val)
            else:
                vc_refs = b.refs(srec, "vc")
                vc_str = "0"
                if vc_refs:
                    vc_cnt, vc_ent = vc_refs[0][1], vc_refs[0][2]
                    if vc_ent["size"] == 4 * vc_cnt:
                        vc_vals = struct.unpack(f"<{vc_cnt}I", b.payload(vc_ent))
                        vc_str = "/".join(str(v) for v in vc_vals)
                dt, x0, y0, w, h, bits, st_type = struct.unpack_from("<7I", srec, 8)
            streams.append({
                "vc": vc_str,
                "dataFormatHex": f"0x{dt:02X}",
                "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                "xStart": x0, "yStart": y0, "width": w, "height": h,
                "bitWidth": bits, "streamType": st_type,
                "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
            })

        reg_ref = next((r for r in b.refs(mb, "regSetting") if r[2]["size"] == r[1] * 40), None)
        regs = b.reg_table(reg_ref[1], reg_ref[2]) if reg_ref else []

        if b.ver_tuple < (3, 1, 0) or st_stride == 32:
            # SM8350 Chromatix v3.0.1 layout: llp/fll at st_off+0x08, opClk at +0x18, fps at +0x24, lanes at +0x34, settle/cphy at +0x40
            llp, fll, min_hbi, min_vbi, op_clk, hbin, vbin = struct.unpack_from("<7I", mb, st_off + 0x08)
            fps = f64(mb, st_off + 0x24)
            lanes = u32(mb, st_off + 0x34)
            settle, cphy_flag = struct.unpack_from("<II", mb, st_off + 0x40)
        else:
            llp, fll = struct.unpack_from("<II", mb, st_off + 0x10)
            # Auto-detect SM8650 v3.5 (shift=0), SM8650 HyperOS 4 v3.6 (shift=+32), vs SM8550 v3 (shift=-8) layout after llp/fll
            v3_shift = None
            for cand_shift in (0, 32, -8, 16, 24, 40, -4, 4, 8):
                base_off = st_off + cand_shift
                if base_off + 0x58 <= len(mb) and base_off + 0x20 >= 0:
                    c_op = u32(mb, base_off + 0x28)
                    c_fps = f64(mb, base_off + 0x34)
                    c_lanes = u32(mb, base_off + 0x44)
                    if 10_000_000 <= c_op <= 10_000_000_000 and math.isfinite(c_fps) and 1.0 <= c_fps <= 1000.0 and 1 <= c_lanes <= 8:
                        v3_shift = cand_shift
                        break
            require(v3_shift is not None, f"v3 Mode {idx} timing/FPS offset not matched (ver={b.ver_tuple}, stride={m_stride})")
            min_hbi, min_vbi = struct.unpack_from("<2I", mb, st_off + 0x20)
            op_clk, hbin, vbin = struct.unpack_from("<3I", mb, st_off + 0x28 + v3_shift)
            fps = f64(mb, st_off + 0x34 + v3_shift)
            lanes = u32(mb, st_off + 0x44 + v3_shift)
            settle, cphy_flag = struct.unpack_from("<II", mb, st_off + 0x50 + v3_shift)

        caps = []
        cap_refs = b.refs(mb, "capability")
        if cap_refs and cap_refs[0][2]["size"] == 4 * cap_refs[0][1]:
            caps = list(struct.unpack(f"<{cap_refs[0][1]}I", b.payload(cap_refs[0][2])))

        mode_max_gain = None
        mg_refs = b.refs(mb, "maxAnalogGain")
        if mg_refs and mg_refs[0][2]["size"] == 8:
            val = f64(b.payload(mg_refs[0][2]), 0)
            if 0.0 < val <= 4096.0:
                mode_max_gain = val

        primary = next((s for s in streams if s["streamType"] == 1), streams[0] if streams else None)
        modes.append(_build_mode_record(
            res_index=idx, primary=primary, streams=streams, fps=fps, llp=llp, fll=fll,
            op_clk=op_clk, lanes=lanes, is_cphy=bool(cphy_flag), settle=settle,
            hbin=hbin, vbin=vbin, caps=caps, mode_min_gain=None, mode_max_gain=mode_max_gain,
            global_max_ag=max_ag, regs=regs,
        ))

    return {
        "header": b.header,
        "slaveInfo": {
            "sensorName": sname,
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{slave_addr:02X}",
            "slaveAddr7Bit": f"0x{slave_addr >> 1:02X}",
            "mclkHz": mclk,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": "0x0000",
            "coarseIntegrationTimeAddr": "0x0000",
            "globalAnalogGainAddr": "0x0000",
            "maxAnalogGain": round(max_ag, 4),
            "maxDigitalGain": round(max_dg, 4),
            "verticalOffset": v_off,
            "maxLineCount": max_lc,
            "minLineCount": min_lc,
        },
        "modes": modes,
    }


# ---------------------------------------------------------------------------
# Qualcomm Chromatix v5 Decoder (SM8750 / Parameter Parser V5.x)
# ---------------------------------------------------------------------------
class CamXv5Binary:
    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xA8 + 4 and blob.startswith(QTI_MAGIC), "Not a QTI Chromatix binary")
        declared = u32(blob, 0x1C)
        require(declared == len(blob) - 4, f"v5 body size {declared} != len-4 ({len(blob)-4})")
        ver = struct.unpack_from("<HHI", blob, 0x20)
        require(ver[0] == 5, f"Expected v5 container, got {ver}")
        stored = u32(blob, declared)
        calc = zlib.crc32(blob[:declared]) & 0xFFFFFFFF
        require(not strict_crc or stored == calc, f"v5 CRC32 mismatch: 0x{stored:08X} != 0x{calc:08X}")
        _, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
        require(dir_off >= 0xA8 and sec_cnt == 4 and dir_off + sec_cnt * 12 <= declared, "Invalid v5 directory")

        secs: dict[int, tuple[int, int]] = {}
        for kind, start, length in struct.iter_unpack("<III", blob[dir_off : dir_off + sec_cnt * 12]):
            require(kind in SECTION_NAMES and start + length <= declared, f"Invalid v5 section {kind}")
            secs[kind] = (start, length)

        self.data_start, self.data_size = secs[1]
        self.data = blob[self.data_start : self.data_start + self.data_size]

        mod_s, mod_l = secs[0]
        require(mod_l % 60 == 0, f"Invalid v5 module table size {mod_l}")
        self.modules: dict[str, dict[str, Any]] = {}
        for eid, name_b, ver_w, kind_w, mode_idx, off, sz, gid in struct.iter_unpack(
            "<I32s6I", blob[mod_s : mod_s + mod_l]
        ):
            name = cstr(name_b)
            self.modules[name] = {
                "eid": eid, "name": name, "offset": off, "size": sz,
                "fileOffset": self.data_start + off, "gid": gid,
            }

        sym_s, sym_l = secs[3]
        require(sym_l % 16 == 0, f"Invalid v5 symbol table size {sym_l}")
        self.symbols: dict[int, tuple[int, int, int]] = {}
        for sid, off, sz, canon in struct.iter_unpack("<4I", blob[sym_s : sym_s + sym_l]):
            require(off + sz <= self.data_size, f"v5 symbol {sid} out of bounds")
            self.symbols[sid] = (off, sz, canon)

        self.header = {
            "container": "qti-chromatix-v5",
            "version": ".".join(map(str, ver)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "symbolCount": len(self.symbols),
            "checksum": crc_info,
            "sha256": sha256(blob).hexdigest(),
        }

    def sym(self, sid: int) -> tuple[bytes, int]:
        require(sid in self.symbols, f"v5 symbol {sid} not found")
        off, sz, _ = self.symbols[sid]
        return self.data[off : off + sz], self.data_start + off

    def counted(self, buf: bytes, ref_off: int, stride: int) -> list[tuple[int, bytes]]:
        cnt, sid = struct.unpack_from("<II", buf, ref_off)
        if cnt == 0:
            return []
        payload, foff = self.sym(sid)
        require(len(payload) == cnt * stride, f"v5 sym {sid} len {len(payload)} != {cnt}*{stride}")
        return [(foff + i, payload[i : i + stride]) for i in range(0, len(payload), stride)]

    def reg_table(self, buf: bytes, ref_off: int) -> list[dict[str, Any]]:
        writes = []
        for seq, (foff, rec) in enumerate(self.counted(buf, ref_off, 56)):
            (_, _, _, _, _, _, addr, val_cnt, val_sid, addr_t, data_t, delay, op, _) = struct.unpack("<14I", rec)
            vals = []
            if val_cnt and val_sid in self.symbols:
                vb, _ = self.sym(val_sid)
                if len(vb) == 4 * val_cnt:
                    vals = [v for (v,) in struct.iter_unpack("<I", vb)]
            writes.append({
                "seq": seq,
                "addr": f"0x{addr:04X}",
                "addrInt": addr,
                "values": vals,
                "valHex": ",".join(f"0x{v:02X}" if v <= 0xFF else f"0x{v:04X}" for v in vals),
                "addrType": addr_t,
                "dataType": data_t,
                "delayMs": delay,
                "op": op,
            })
        return writes


def decode_v5_sensor(b: CamXv5Binary) -> dict[str, Any]:
    require("sensorDriverData" in b.modules, "Missing sensorDriverData in v5")
    m = b.modules["sensorDriverData"]
    sdd = b.data[m["offset"] : m["offset"] + m["size"]]
    require(len(sdd) >= 0x200, f"Unexpected v5 sensorDriverData size {len(sdd)}")

    nlen, nsid = struct.unpack_from("<II", sdd, 0x0C)
    sname = cstr(b.sym(nsid)[0][:nlen]) if nlen and nsid in b.symbols else b.header["binaryTag"]

    # Generic structural auto-detection for any OEM's Chromatix v5 sensorDriverData layout
    # (handles standard 0x144 as well as shifted OEM v5.2+ structs dynamically without hardcoding a single brand!)
    def _is_valid_v5_res_ptr(off: int) -> bool:
        if off + 8 > len(sdd):
            return False
        rc, rsid = struct.unpack_from("<II", sdd, off)
        if not (1 <= rc <= 4 and rsid in b.symbols):
            return False
        rb, _ = b.sym(rsid)
        if len(rb) < 16:
            return False
        mc, msid = struct.unpack_from("<II", rb, 0x08)
        if not (1 <= mc <= 128 and msid in b.symbols):
            return False
        mb_all, _ = b.sym(msid)
        return len(mb_all) % mc == 0 and (300 <= len(mb_all) // mc <= 600)

    is_std_v5 = _is_valid_v5_res_ptr(0x144)
    res_off = 0x144 if is_std_v5 else next((o for o in range(0x120, min(len(sdd) - 8, 0x220), 4) if _is_valid_v5_res_ptr(o)), 0x144)

    if is_std_v5:
        slave_off, gain_off = 0x40, 0x14C
        fll_addr, llp_addr, cit_addr, gain_addr = u32(sdd, 0x94), u32(sdd, 0xB0), u32(sdd, 0xB4), u32(sdd, 0xC8)
        v_off, max_lc = u32(sdd, 0x164), u32(sdd, 0x170)
        min_lc = None
        mlc_cnt, mlc_sid = struct.unpack_from("<II", sdd, 0x174)
        if mlc_cnt and mlc_sid in b.symbols:
            mb, _ = b.sym(mlc_sid)
            if len(mb) >= 4:
                min_lc = u32(mb, 0)
    else:
        slave_off = 0x40
        for off in range(0x28, 0x70, 4):
            sa, at, dt, _idr, cid, msk = struct.unpack_from("<6I", sdd, off)
            if 0x10 <= sa <= 0xFE and sa % 2 == 0 and at in (1, 2) and dt in (1, 2) and msk in (0xFF, 0xFFFF, 0xFFFFFFFF) and cid > 0:
                slave_off = off
                break
        gain_off = res_off + 8
        for off in range(max(0x100, res_off - 0x20), min(len(sdd) - 16, res_off + 0x40), 4):
            g1, g2 = struct.unpack_from("<dd", sdd, off)
            if math.isfinite(g1) and math.isfinite(g2) and 4.0 <= g1 <= 512.0 and 1.0 <= g2 <= 64.0:
                gain_off = off
                break
        fll_addr, llp_addr, cit_addr, gain_addr = 0, 0, 0, 0
        v_off, max_lc, min_lc = 0, 0, None

    slave_addr, addr_t, data_t, id_reg, chip_id, id_mask = struct.unpack_from("<6I", sdd, slave_off)

    # Power-up MCLK
    mclk_hz = None
    try:
        for _, blk in b.counted(sdd, 0x6C, 12):
            kind, val, _ = struct.unpack_from("<III", blk, 0)
            if kind == 0 and val > 1_000_000:
                mclk_hz = val
                break
    except Exception:
        pass

    max_ag, max_dg = struct.unpack_from("<dd", sdd, gain_off)

    active_w, active_h = (0, 0)
    if is_std_v5 and len(sdd) >= 0x270:
        aw, ah = struct.unpack_from("<II", sdd, 0x268)
        if 640 <= aw <= 32768 and 480 <= ah <= 32768:
            active_w, active_h = aw, ah

    res_cnt, res_sid = struct.unpack_from("<II", sdd, res_off)
    require(res_cnt >= 1 and res_sid in b.symbols, "Invalid v5 resolutionInfo pointer")
    res_info, _ = b.sym(res_sid)
    m_cnt, m_sid = struct.unpack_from("<II", res_info, 0x08)
    m_blob, m_foff = b.sym(m_sid)
    require(m_cnt > 0 and len(m_blob) % m_cnt == 0, f"Invalid v5 modes table {len(m_blob)}/{m_cnt}")
    m_stride = len(m_blob) // m_cnt

    # Auto-locate per-mode offsets dynamically for shifted OEM v5 structs (Xiaomi/vivo/OPlus/etc.)
    m0 = m_blob[:m_stride]
    if is_std_v5:
        streams_off_v5, timing_off_v5, fps_off_v5 = 0x1C, 0x2C, 0x48
        lanes_off_v5, settle_off_v5, regs_off_v5, caps_off_v5, gmax_off_v5 = 0x60, 0x7C, 0x8C, 0x114, 0x12C
    else:
        streams_off_v5 = 0x1C
        for st_off in range(0x10, 0x38, 4):
            sc_t, ssid_t = struct.unpack_from("<II", m0, st_off)
            if 1 <= sc_t <= 8 and ssid_t in b.symbols and len(b.sym(ssid_t)[0]) == sc_t * 84:
                streams_off_v5 = st_off
                break
        timing_off_v5 = 0x2C
        for t_off in range(streams_off_v5 + 8, min(m_stride - 28, streams_off_v5 + 0x30), 4):
            llp_t, fll_t, _hb, _vb, clk_t, hbn_t, vbn_t = struct.unpack_from("<7I", m0, t_off)
            if 100 <= llp_t <= 100000 and 100 <= fll_t <= 100000 and 10_000_000 <= clk_t <= 5_000_000_000 and 1 <= hbn_t <= 8 and 1 <= vbn_t <= 8:
                timing_off_v5 = t_off
                break
        fps_off_v5 = timing_off_v5 + 0x1C
        for f_off in range(timing_off_v5 + 24, min(m_stride - 8, timing_off_v5 + 0x38), 4):
            fv = f64(m0, f_off)
            if math.isfinite(fv) and 1.0 <= fv <= 1000.0 and abs(fv - round(fv, 3)) < 1e-2:
                fps_off_v5 = f_off
                break
        regs_off_v5 = 0x8C
        best_reg_cnt = 0
        for roff in range(0x78, min(m_stride - 8, 0xD0), 4):
            ok_r, max_rc = True, 0
            for mi in range(min(m_cnt, 8)):
                mm = m_blob[mi * m_stride : (mi + 1) * m_stride]
                rc_t, rsid_t = struct.unpack_from("<II", mm, roff)
                if rc_t == 0:
                    continue
                if 1 <= rc_t <= 5000 and rsid_t in b.symbols and len(b.sym(rsid_t)[0]) == rc_t * 56:
                    max_rc = max(max_rc, rc_t)
                    continue
                ok_r = False
                break
            if ok_r and max_rc > best_reg_cnt:
                best_reg_cnt, regs_off_v5 = max_rc, roff
        lanes_off_v5 = 0x60
        for l_off in range(fps_off_v5 + 8, regs_off_v5 - 12, 4):
            lvals = [u32(m_blob[mi * m_stride : (mi + 1) * m_stride], l_off) for mi in range(min(m_cnt, 6))]
            if all(lv in (1, 2, 3, 4) for lv in lvals) and u32(m0, l_off - 4) != 1:
                lanes_off_v5 = l_off
                break
        settle_off_v5 = regs_off_v5 - 0x10
        for soff in range(max(lanes_off_v5 + 4, regs_off_v5 - 0x20), regs_off_v5 - 4, 4):
            stt, cph = struct.unpack_from("<II", m0, soff)
            if 1 <= stt <= 200 and cph in (0, 1):
                settle_off_v5 = soff
                break
        caps_off_v5, best_cap_score = 0x100, (-1, -1)
        for coff in range(0xF8, min(m_stride - 8, 0x160), 4):
            seen_c, ok_c, has_multi_cap = set(), True, False
            for mi in range(min(m_cnt, 32)):
                mm = m_blob[mi * m_stride : (mi + 1) * m_stride]
                cc_t, csid_t = struct.unpack_from("<II", mm, coff)
                if cc_t == 0:
                    continue
                if cc_t <= 8 and csid_t in b.symbols and len(b.sym(csid_t)[0]) == 4 * cc_t:
                    vals_c = struct.unpack(f"<{cc_t}I", b.sym(csid_t)[0])
                    if all(0 <= vc_i <= 64 for vc_i in vals_c):
                        if cc_t >= 2:
                            has_multi_cap = True
                        seen_c.update(vals_c)
                        continue
                ok_c = False
                break
            if ok_c and seen_c:
                score = (1 if has_multi_cap else 0, len(seen_c))
                if score > best_cap_score:
                    best_cap_score, caps_off_v5 = score, coff
        gmax_off_v5, best_gmax_hits = None, 0
        for goff in range(0x118, min(m_stride - 8, 0x188), 4):
            hits_g, ok_g, vals_g = 0, True, set()
            for mi in range(min(m_cnt, 32)):
                mm = m_blob[mi * m_stride : (mi + 1) * m_stride]
                gc_t, gsid_t = struct.unpack_from("<II", mm, goff)
                if gc_t == 0:
                    continue
                if gc_t == 1 and gsid_t in b.symbols and len(b.sym(gsid_t)[0]) == 8:
                    gv = f64(b.sym(gsid_t)[0], 0)
                    # Real sensor maxAnalogGain values are >=4.0 and <=1024.0 (excludes small ADCReadoutTime like 2.0/2.883)
                    if math.isfinite(gv) and 4.0 <= gv <= 1024.0 and abs(gv - round(gv, 2)) < 1e-3:
                        hits_g += 1
                        vals_g.add(gv)
                        continue
                ok_g = False
                break
            if ok_g and hits_g > best_gmax_hits and any(v >= 8.0 for v in vals_g):
                best_gmax_hits, gmax_off_v5 = hits_g, goff

    modes = []
    for idx in range(m_cnt):
        mb = m_blob[idx * m_stride : (idx + 1) * m_stride]
        streams = []
        for s_off, st in b.counted(mb, streams_off_v5, 84):
            u = struct.unpack_from("<12I", st, 0)
            vc_cnt, vc_sid, dt, x0, y0, w, h, bits, st_type = u[0], u[1], u[2], u[3], u[4], u[5], u[6], u[7], u[8]
            vc_list = []
            if vc_cnt and vc_cnt <= 8 and vc_sid in b.symbols:
                vb, _ = b.sym(vc_sid)
                if len(vb) == 4 * vc_cnt:
                    vc_list = list(struct.unpack(f"<{vc_cnt}I", vb))
            streams.append({
                "vc": "/".join(str(v) for v in vc_list) if vc_list else "0",
                "dataFormatHex": f"0x{dt:02X}",
                "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                "xStart": x0, "yStart": y0, "width": w, "height": h,
                "bitWidth": bits,
                "streamType": st_type,
                "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
            })

        llp, fll, min_hbi, min_vbi, op_clk, hbin, vbin = struct.unpack_from("<7I", mb, timing_off_v5)
        fps = f64(mb, fps_off_v5)
        lanes = u32(mb, lanes_off_v5)
        settle, cphy_flag = struct.unpack_from("<II", mb, settle_off_v5)
        regs = b.reg_table(mb, regs_off_v5)

        caps = []
        cc, csid = struct.unpack_from("<II", mb, caps_off_v5)
        if cc and csid in b.symbols:
            cb, _ = b.sym(csid)
            if len(cb) == 4 * cc:
                caps = list(struct.unpack(f"<{cc}I", cb))

        # v5@0x11C is ADCReadoutTime (matching v3@0x0EC), NOT minAnalogGain!
        mode_min_gain = 1.0
        mode_max_gain = None
        if gmax_off_v5 is not None and gmax_off_v5 + 8 <= len(mb):
            gmax_c, gmax_sid = struct.unpack_from("<II", mb, gmax_off_v5)
            if gmax_c == 1 and gmax_sid in b.symbols:
                gb, _ = b.sym(gmax_sid)
                if len(gb) == 8:
                    val = f64(gb, 0)
                    if 0.0 < val <= 4096.0:
                        mode_max_gain = val

        primary = next((s for s in streams if s["streamType"] == 1), streams[0] if streams else None)
        modes.append(_build_mode_record(
            res_index=idx,
            primary=primary,
            streams=streams,
            fps=fps,
            llp=llp,
            fll=fll,
            op_clk=op_clk,
            lanes=lanes,
            is_cphy=bool(cphy_flag),
            settle=settle,
            hbin=hbin,
            vbin=vbin,
            caps=caps,
            mode_min_gain=mode_min_gain,
            mode_max_gain=mode_max_gain,
            global_max_ag=max_ag,
            regs=regs,
        ))

    return {
        "header": b.header,
        "slaveInfo": {
            "sensorName": sname,
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{slave_addr:02X}",
            "slaveAddr7Bit": f"0x{slave_addr >> 1:02X}",
            "mclkHz": mclk_hz,
            "activeArray": [active_w, active_h] if active_w else None,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": f"0x{fll_addr:04X}",
            "lineLengthPixelsAddr": f"0x{llp_addr:04X}",
            "coarseIntegrationTimeAddr": f"0x{cit_addr:04X}",
            "globalAnalogGainAddr": f"0x{gain_addr:04X}",
            "maxAnalogGain": round(max_ag, 4),
            "maxDigitalGain": round(max_dg, 4),
            "verticalOffset": v_off,
            "maxLineCount": max_lc,
            "minLineCount": min_lc,
        },
        "modes": modes,
    }


# ---------------------------------------------------------------------------
# Qualcomm Chromatix v6 Decoder (SM8850 / Parameter Parser V6.x)
# ---------------------------------------------------------------------------
class CamXv6Binary:
    def __init__(self, blob: bytes, strict_crc: bool = True):
        require(len(blob) >= 0xA8 + 8 and blob.startswith(QTI_MAGIC), "Not a QTI Chromatix binary")
        declared = u32(blob, 0x1C)
        require(declared == len(blob) - 8, f"v6 body size {declared} != len-8 ({len(blob)-8})")
        ver = struct.unpack_from("<HHI", blob, 0x20)
        require(ver[0] == 6, f"Expected v6 container, got {ver}")
        stored = struct.unpack_from("<Q", blob, declared)[0]
        calc = camx_crc64(blob[:declared])
        require(not strict_crc or stored == calc, f"v6 CRC64 mismatch: 0x{stored:016X} != 0x{calc:016X}")
        _, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
        require(dir_off >= 0xA8 and sec_cnt == 4 and dir_off + sec_cnt * 12 <= declared, "Invalid v6 directory")

        secs: dict[int, tuple[int, int]] = {}
        for kind, start, length in struct.iter_unpack("<III", blob[dir_off : dir_off + sec_cnt * 12]):
            secs[kind] = (start, length)
        self.data_start, self.data_size = secs[1]
        self.data = blob[self.data_start : self.data_start + self.data_size]

        sym_s, sym_l = secs[3]
        self.symbols = list(struct.iter_unpack("<III", blob[sym_s : sym_s + sym_l]))
        mod_s, mod_l = secs[0]
        self.modules: dict[int, list[dict[str, Any]]] = {}
        for name_hash, ver_w, type_w, mode_idx, off, sz, gid in struct.iter_unpack("<Q6I", blob[mod_s : mod_s + mod_l]):
            self.modules.setdefault(name_hash, []).append({
                "offset": off, "size": sz, "fileOffset": self.data_start + off, "gid": gid,
            })
        self.header = {
            "container": "qti-chromatix-v6",
            "version": ".".join(map(str, ver)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "symbolCount": len(self.symbols),
            "checksum": {"algorithm": "CRC64", "valid": stored == calc, "stored": f"0x{stored:016X}"},
            "sha256": sha256(blob).hexdigest(),
        }

    def sym(self, idx: int) -> tuple[bytes, int]:
        off, sz, _ = self.symbols[idx]
        return self.data[off : off + sz], self.data_start + off

    def counted(self, buf: bytes, ref_off: int, stride: int) -> list[tuple[int, bytes]]:
        cnt, idx = struct.unpack_from("<II", buf, ref_off)
        if cnt == 0:
            return []
        payload, foff = self.sym(idx)
        require(len(payload) == cnt * stride, f"v6 sym {idx} len {len(payload)} != {cnt}*{stride}")
        return [(foff + i, payload[i : i + stride]) for i in range(0, len(payload), stride)]

    def reg_table(self, buf: bytes, ref_off: int) -> list[dict[str, Any]]:
        writes = []
        for seq, (_, rec) in enumerate(self.counted(buf, ref_off, 60)):
            (length, _, _, _, _, _, _, addr, val_cnt, val_ref, addr_t, data_t, delay, op, _) = struct.unpack("<15I", rec)
            vals = []
            if val_cnt and val_ref < len(self.symbols):
                vb, _ = self.sym(val_ref)
                if len(vb) == 4 * val_cnt:
                    vals = [v for (v,) in struct.iter_unpack("<I", vb)]
            writes.append({
                "seq": seq,
                "addr": f"0x{addr:04X}",
                "addrInt": addr,
                "values": vals,
                "valHex": ",".join(f"0x{v:02X}" if v <= 0xFF else f"0x{v:04X}" for v in vals),
                "addrType": addr_t,
                "dataType": data_t,
                "delayMs": delay,
                "op": op,
            })
        return writes


def decode_v6_sensor(b: CamXv6Binary) -> dict[str, Any]:
    require(V6_SENSOR_DRIVER_HASH in b.modules, "Missing SensorDriverData hash in v6")
    entry = b.modules[V6_SENSOR_DRIVER_HASH][0]
    obj = b.data[entry["offset"] : entry["offset"] + entry["size"]]
    require(entry["size"] in (788, 892), f"Unsupported v6 SensorDriverData size {entry['size']}")
    extended = entry["size"] == 892
    if extended:
        addr_off, power_ref, res_ref, min_lc_ref = 0x4C, 0x94, 0x17C, 0x1B0
        fll_off, cit_off, gain_off, gains_off, mode_stride = 0xC8, 0xE8, 0xFC, 0x184, 484
    else:
        addr_off, power_ref, res_ref, min_lc_ref = 0x40, 0x84, 0x170, 0x1A4
        fll_off, cit_off, gain_off, gains_off, mode_stride = 0xA4, 0xDC, 0xF0, 0x178, 460

    nlen, nref = struct.unpack_from("<II", obj, 0x18)
    sname = cstr(b.sym(nref)[0][:nlen]) if nlen else b.header["binaryTag"]
    slave_addr, _, _, id_reg, chip_id, id_mask = struct.unpack_from("<6I", obj, addr_off)
    mclk = None
    try:
        for _, blk in b.counted(obj, power_ref, 16):
            kind, val, _ = struct.unpack_from("<III", blk, 4)
            if kind == 0:
                mclk = val
                break
    except Exception:
        pass

    max_ag = f64(obj, gains_off)
    max_dg = f64(obj, gains_off + 8)
    v_off = u32(obj, gains_off + 0x18)
    max_lc = u32(obj, gains_off + 0x24)
    mlc_idx = u32(obj, min_lc_ref)
    min_lc = u32(b.sym(mlc_idx)[0], 0) if mlc_idx < len(b.symbols) and len(b.sym(mlc_idx)[0]) >= 4 else None

    res_info, _ = b.sym(u32(obj, res_ref))
    modes = []
    for i, (_, mode) in enumerate(b.counted(res_info, 0x0C, mode_stride)):
        if extended:
            stream_ref, timing_off, fps_off, lane_off, settle_off, reg_ref, idx = 0x24, 0x34, 0x50, 0x68, 0x84, 0x98, i
        else:
            stream_ref, timing_off, fps_off, lane_off, settle_off, reg_ref, idx = 0x28, 0x40, 0x5C, 0x6C, 0x88, 0x9C, u32(mode, 0x1C)
        streams = []
        for _, st in b.counted(mode, stream_ref, 89):
            dt, _, x0, y0, w, h, bits, st_type = struct.unpack_from("<B7I", st, 0x0C)
            streams.append({
                "dataFormatHex": f"0x{dt:02X}",
                "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                "xStart": x0, "yStart": y0, "width": w, "height": h,
                "bitWidth": bits, "streamType": st_type,
                "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
            })
        llp, fll, _, _, op_clk, hbin, vbin = struct.unpack_from("<7I", mode, timing_off)
        fps = f64(mode, fps_off)
        lanes = u32(mode, lane_off)
        settle, cphy_flag = struct.unpack_from("<II", mode, settle_off)
        regs = b.reg_table(mode, reg_ref)
        primary = next((s for s in streams if s["streamType"] == 1), streams[0] if streams else None)
        modes.append(_build_mode_record(
            res_index=idx, primary=primary, streams=streams, fps=fps, llp=llp, fll=fll,
            op_clk=op_clk, lanes=lanes, is_cphy=bool(cphy_flag), settle=settle,
            hbin=hbin, vbin=vbin, caps=[], mode_min_gain=None, mode_max_gain=None,
            global_max_ag=max_ag, regs=regs,
        ))

    return {
        "header": b.header,
        "slaveInfo": {
            "sensorName": sname,
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{slave_addr:02X}",
            "slaveAddr7Bit": f"0x{slave_addr >> 1:02X}",
            "mclkHz": mclk,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": f"0x{u32(obj, fll_off):04X}",
            "coarseIntegrationTimeAddr": f"0x{u32(obj, cit_off):04X}",
            "globalAnalogGainAddr": f"0x{u32(obj, gain_off):04X}",
            "maxAnalogGain": round(max_ag, 4),
            "maxDigitalGain": round(max_dg, 4),
            "verticalOffset": v_off,
            "maxLineCount": max_lc,
            "minLineCount": min_lc,
        },
        "modes": modes,
    }


def _build_mode_record(
    *,
    res_index: int,
    primary: dict[str, Any] | None,
    streams: list[dict[str, Any]],
    fps: float,
    llp: int,
    fll: int,
    op_clk: int,
    lanes: int,
    is_cphy: bool,
    settle: int,
    hbin: int,
    vbin: int,
    caps: list[int],
    mode_min_gain: float | None,
    mode_max_gain: float | None,
    global_max_ag: float,
    regs: list[dict[str, Any]],
) -> dict[str, Any]:
    w = primary["width"] if primary else 0
    h = primary["height"] if primary else 0
    bits = primary["bitWidth"] if primary else 10
    dt_hex = primary["dataFormatHex"] if primary else "0x00"
    raw_image_dts = {"0x2A", "0x2B", "0x2C", "0x2D", "0x2E"}
    # Only actual CSI RAW8/10/12/14/16 streams count as image streams!
    # Non-RAW USER_DEF (0x30/0x31/0x32) streams (e.g. vivo HP9 QPD sub-stream with streamType=4) are PDAF/aux, NOT image streams!
    img_streams = [
        s for s in streams
        if s["streamType"] in (1, 4, 5, 6, 7) and s.get("dataFormatHex") in raw_image_dts
    ]
    has_pdaf = any(
        s["streamType"] in (2, 8, 9) or (s["streamType"] in (4, 5, 6, 7) and s.get("dataFormatHex") not in raw_image_dts)
        for s in streams
    )

    watch_hits = {}
    for r in regs:
        if r["addrInt"] in WATCHLIST_REGS:
            watch_hits[r["addr"]] = r["valHex"]

    # Conservative preliminary HDR hint (NEVER overclaims On-Chip DCG from 12/14-bit or multi-stream alone!)
    cap_set = set(caps)
    if bits >= 14 and len(img_streams) == 1 and (31 in cap_set or (19 in cap_set and watch_hits.get("0x5002") in ("0x41", "0x71", "0x75"))):
        auto_hint = "ON_CHIP_DCG14"
        hint_reason = "Candidate 1x RAW14/16 + DCGCombine cap/reg; MUST cross-check same-brand KB regs, .so callback, and sensor vendor spec"
    elif bits >= 12 and len(img_streams) == 1:
        auto_hint = "SINGLE_STREAM"
        hint_reason = f"1x RAW{bits} single stream (12/14-bit != automatic DCG! Cross-check same-brand KB regs, .so callback, and official vendor spec before upgrading)"
    elif len(img_streams) >= 2 and bits <= 12 and 19 in cap_set:
        auto_hint = "SPLIT_DXG_2X10B" if bits == 10 else "SPLIT_DXG_2X12B"
        hint_reason = "Multi-stream RAW10/12 with Type 19 DCG cap (on-chip combine OFF; cross-check .so & same-brand KB regs)"
    elif len(img_streams) >= 2:
        auto_hint = "STAGGER2_DOL2" if len(img_streams) == 2 else "STAGGER3_DOL3"
        hint_reason = f"Multi-stream ({len(img_streams)}x RAW{bits}) without Type 19 DCG cap (candidate SHDR/Stagger/DOL; cross-check .so & vendor spec)"
    elif 10 in cap_set:
        auto_hint = "ISZ_CROP"
        hint_reason = "In-Sensor Zoom capability declared"
    elif fps >= 59.5 and w <= 4200 and len(img_streams) == 1:
        auto_hint = "HFR_VIDEO"
        hint_reason = "High frame-rate single stream"
    elif 4 in cap_set and w >= 6000:
        auto_hint = "QUAD_REMOSAIC"
        hint_reason = "Full-res QuadCFA/Remosaic single stream"
    else:
        auto_hint = "SINGLE_STREAM"
        hint_reason = "Standard single-stream readout"

    line_rate = round(fll * fps, 2)
    line_period_us = round(1_000_000.0 / line_rate, 3) if line_rate > 0 else 0.0
    readout_ms = round((h / line_rate) * 1000.0, 3) if line_rate > 0 and h > 0 else 0.0
    vt_clk = round(llp * fll * fps, 2)
    eff_min_ag = mode_min_gain if mode_min_gain is not None else 1.0
    if mode_max_gain is not None:
        if global_max_ag and global_max_ag >= 1.0 and mode_max_gain > global_max_ag and not (cap_set & {19, 31}):
            eff_max_ag = round(global_max_ag, 4)
        else:
            eff_max_ag = mode_max_gain
    else:
        eff_max_ag = round(global_max_ag, 4)

    g = math.gcd(w, h) if (w > 0 and h > 0) else 1
    rw, rh = (w // g, h // g) if g else (0, 0)
    aspect_str = f"{rw}:{rh}" if (rw <= 32 and rh <= 32) else f"{w / h:.2f}:1" if h else "—"

    def _fmt_stream_list(st_list: list[dict[str, Any]]) -> str:
        if not st_list:
            return "—"
        return " ; ".join(
            f"VC{s.get('vc', '0')} {s['dataFormatHex']} {s['bitWidth']}b {s['width']}×{s['height']}"
            for s in st_list
        )

    primary_list = [s for s in streams if s["streamType"] in (1, 4) and s.get("dataFormatHex") in raw_image_dts]
    short_list = [s for s in streams if s["streamType"] in (5, 6, 7) and s.get("dataFormatHex") in raw_image_dts]
    pdaf_list = [
        s for s in streams
        if s["streamType"] in (2, 8, 9) or (s["streamType"] in (4, 5, 6, 7) and s.get("dataFormatHex") not in raw_image_dts)
    ]
    meta_list = [s for s in streams if s["streamType"] == 3]

    return {
        "modeId": f"M{res_index:02d}",
        "resIndex": res_index,
        "width": w,
        "height": h,
        "aspectRatio": aspect_str,
        "bitWidth": bits,
        "dataFormatHex": dt_hex,
        "imageStreamCount": len(img_streams),
        "hasPdafStream": has_pdaf,
        "primaryStreamStr": _fmt_stream_list(primary_list),
        "shortStreamStr": _fmt_stream_list(short_list),
        "pdafStreamStr": _fmt_stream_list(pdaf_list),
        "metaStreamStr": _fmt_stream_list(meta_list),
        "streams": streams,
        "fps": round(fps, 3),
        "llp": llp,
        "fll": fll,
        "lineRateHz": line_rate,
        "linePeriodUs": line_period_us,
        "readoutTimeMs": readout_ms,
        "vtClkHz": vt_clk,
        "opClkHz": op_clk,
        "opClkMHz": round(op_clk / 1e6, 3),
        "lanes": lanes,
        "phyType": "C-PHY" if is_cphy else "D-PHY",
        "settleTimeNs": settle,
        "binning": f"{hbin}x{vbin}",
        "capabilitiesRaw": caps,
        "capabilitiesNamed": [CAMX_CAP_NAMES.get(c, f"Cap_{c}") for c in caps],
        "analogGainMin": eff_min_ag,
        "analogGainMax": eff_max_ag,
        "regCount": len(regs),
        "watchlistRegs": watch_hits,
        "sampleRegsHead": [{"addr": r["addr"], "val": r["valHex"]} for r in regs[:24]],
        "autoHint": auto_hint,
        "autoHintReason": hint_reason,
        # Fields for AI / Reviewer to finalize using Card 4 (Domain Dictionary):
        "hdrCategory": auto_hint,
        "reviewStatus": "NEEDS_AI_REVIEW",
        "referenceIso1x": None,
        "referenceIsoRange": None,
        "evidenceNote": hint_reason,
        "_allRegs": regs,  # stripped before final clean JSON output unless --keep-all-regs
    }


def _parse_hbin(binning_str: Any) -> int:
    m = re.match(r"^\s*(\d+)\s*[xX×]", str(binning_str or ""))
    val = int(m.group(1)) if m else 1
    return val if 1 <= val <= 16 else 1


def _annotate_module_isz(modes: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministically compute optical ISZ crop zoom for every mode using:
       ISZ_Zoom = FullSensorWidth / (OutputWidth * HorizontalBinning).
       Works across ALL 50MP & 200MP sensors (main OR tele/periscope):
         - 200MP (16320px): 4080*4=16320 -> 1x | 4080*2=8160 -> 2x ISZ | 4080*1=4080 -> 4x ISZ
         -  50MP ( 8192px): 4096*2= 8192 -> 1x | 4096*1=4096 -> 2x ISZ
       Also distinguishes HW-RMSC (Cap 33, standard Bayer out) vs Non-RMSC (Cap 29, raw Quad/Tetra2 CFA).
    """
    full_w = max(
        (int(m.get("width", 0)) * _parse_hbin(m.get("binning")) for m in modes if int(m.get("width", 0)) >= 1200),
        default=0,
    )
    isz_2x: list[str] = []
    isz_4x: list[str] = []
    isz_other: list[str] = []

    for m in modes:
        w = int(m.get("width", 0))
        hbin = _parse_hbin(m.get("binning"))
        readout_w = w * hbin
        zoom = round(full_w / readout_w, 2) if (full_w > 0 and readout_w > 0) else 1.0
        m["readoutWidthPx"] = readout_w
        m["opticalCropZoom"] = zoom

        cat = m.get("hdrCategory") or m.get("autoHint") or ""
        caps_raw = set(m.get("capabilitiesRaw") or [])
        # Demote false-positive ISZ when OEM sets Cap 10 (ISZ_InSensorZoom) on a full-FOV 1.0x binned mode (e.g. IMX989 SHDR linear partner)
        if cat == "ISZ_CROP" and zoom < 1.35:
            demoted = "HFR_VIDEO" if (float(m.get("fps", 0)) >= 59.5 and w <= 4200 and int(m.get("imageStreamCount", 1)) == 1) else "SINGLE_STREAM"
            cat = demoted
            m["autoHint"] = demoted
            m["autoHintReason"] = (
                f"Full-FOV {zoom:.2f}x readout (bin={m.get('binning')}) despite Cap 10 flag; NOT optical ISZ"
            )
            if m.get("hdrCategory") == "ISZ_CROP":
                m["hdrCategory"] = demoted
            if m.get("evidenceNote") == "In-Sensor Zoom capability declared":
                m["evidenceNote"] = m["autoHintReason"]

        # Auto-detect optical ISZ even when OEM leaves capabilitiesRaw=[] or uses <3000px 1x1 remosaic center-crop (e.g. S5KJN1 2560x1920 3.2x ISZ)
        implicit_isz = (
            cat in ("SINGLE_STREAM", "HFR_VIDEO")
            and int(m.get("imageStreamCount", 1)) == 1
            and int(m.get("bitWidth", 10)) <= 12
            and (w >= 3000 or (w >= 2000 and hbin == 1 and 4 in caps_raw))
            and full_w >= 6000
            and w < full_w
            and zoom >= 1.75
        )
        if implicit_isz:
            cat = "ISZ_CROP"
            m["autoHint"] = "ISZ_CROP"
            if m.get("hdrCategory") in ("SINGLE_STREAM", "HFR_VIDEO", None):
                m["hdrCategory"] = "ISZ_CROP"
        is_isz = (cat == "ISZ_CROP") or (10 in caps_raw and zoom >= 1.35)
        if not is_isz:
            continue

        if zoom >= 3.5:
            tier = "4x"
            tier_lbl = "4× ISZ"
            isz_4x.append(m["modeId"])
        elif zoom >= 2.7:
            tier = f"{zoom:.1f}x"
            tier_lbl = f"{zoom:.1f}× ISZ"
            isz_other.append(m["modeId"])
        elif zoom >= 1.75:
            tier = "2x"
            tier_lbl = "2× ISZ"
            isz_2x.append(m["modeId"])
        elif zoom >= 1.35:
            tier = f"{zoom:.1f}x"
            tier_lbl = f"{zoom:.1f}× ISZ"
            isz_other.append(m["modeId"])
        else:
            tier = "crop"
            tier_lbl = "ISZ"
            isz_other.append(m["modeId"])

        if 29 in caps_raw:
            rmsc = "NON_RMSC"
            lbl_zh = f"{tier_lbl} · 非RMSC"
            lbl_en = f"{tier_lbl} · Non-RMSC"
        elif 33 in caps_raw:
            rmsc = "HW_RMSC"
            lbl_zh = f"{tier_lbl} · 硬RMSC"
            lbl_en = f"{tier_lbl} · HW-RMSC"
        else:
            rmsc = "UNSPECIFIED"
            lbl_zh = tier_lbl
            lbl_en = tier_lbl

        m["iszZoomTier"] = tier
        m["remosaicMode"] = rmsc
        m["iszLabelZh"] = lbl_zh
        m["iszLabelEn"] = lbl_en
        if m.get("autoHint") == "ISZ_CROP":
            pdaf_s = "PDAF" if m.get("hasPdafStream") else "no-PDAF"
            m["autoHintReason"] = (
                f"{lbl_en} ({pdaf_s}; FullW={full_w} / ({w}*{hbin}) = {zoom:.2f}x, bin={m.get('binning')})"
            )
            if m.get("evidenceNote") == "In-Sensor Zoom capability declared":
                m["evidenceNote"] = m["autoHintReason"]

    return {
        "fullSensorWidthPx": full_w,
        "isz2xModes": isz_2x,
        "isz4xModes": isz_4x,
        "iszOtherModes": isz_other,
    }


_TIMING_CROP_RANGES = (
    (0x0100, 0x0105),  # stream on / sw reset / orientation
    (0x0202, 0x0203),  # default CIT
    (0x0300, 0x035F),  # PLL / clocks / FLL / LLP / crop window
    (0x0380, 0x038F),  # binning / inc
    (0x0800, 0x083F),  # MIPI PHY timing
)


def _is_timing_boilerplate_addr(addr_hex: str) -> bool:
    try:
        v = int(addr_hex, 16)
    except Exception:
        return False
    return any(lo <= v <= hi for lo, hi in _TIMING_CROP_RANGES)


def _compute_cross_mode_diffs(modes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare special HDR/DCG/RAW12+ modes against same-geometry (or nearest-width RAW10) single-stream baseline modes.
    Also performs vendor-agnostic differential HDR-register discovery (shared & co-mutated regs between 1x RAW12/14
    and 2x RAW10 multi-stream modes) so even unseen/shifted register banks (e.g. +0x10 shifts) surface automatically!
    """
    diffs = []
    multi_modes = [x for x in modes if int(x.get("imageStreamCount", 1)) >= 2 and x.get("_allRegs")]
    multi_maps = [(x["modeId"], {r["addr"]: r["valHex"] for r in x.get("_allRegs", [])}) for x in multi_modes]

    for m in modes:
        is_hi_bit = int(m.get("bitWidth", 10)) >= 12 and int(m.get("regCount", 0)) > 0
        if not is_hi_bit and m["autoHint"] in ("SINGLE_STREAM", "QUAD_REMOSAIC", "HFR_VIDEO", "COMPANION_ISP_CHANNEL"):
            continue
        # Find best RAW10 single-stream baseline: prefer exact (W, H), fall back to nearest same/similar width
        cands = [
            b for b in modes
            if b["resIndex"] != m["resIndex"]
            and int(b.get("imageStreamCount", 1)) == 1
            and int(b.get("bitWidth", 10)) == 10
            and b["width"] == m["width"]
            and b["height"] == m["height"]
        ]
        if not cands:
            cands = [
                b for b in modes
                if b["resIndex"] != m["resIndex"]
                and int(b.get("imageStreamCount", 1)) == 1
                and int(b.get("bitWidth", 10)) == 10
                and abs(int(b["width"]) - int(m["width"])) <= max(256, int(m["width"] * 0.15))
            ]
        if not cands:
            cands = [
                b for b in modes
                if b["resIndex"] != m["resIndex"]
                and b["width"] == m["width"]
                and b["height"] == m["height"]
            ]
        if not cands:
            continue
        cands.sort(key=lambda b: (
            0 if (b["width"] == m["width"] and b["height"] == m["height"]) else 1,
            0 if b["autoHint"] == "SINGLE_STREAM" else 1,
            0 if b.get("binning") == m.get("binning") else 1,
            abs(b["fps"] - m["fps"]),
        ))
        base = cands[0]
        base_map = {r["addr"]: r["valHex"] for r in base.get("_allRegs", [])}
        tgt_map = {r["addr"]: r["valHex"] for r in m.get("_allRegs", [])}
        changed = []
        for addr in sorted(set(base_map) | set(tgt_map)):
            bv, tv = base_map.get(addr, "—"), tgt_map.get(addr, "—")
            if bv != tv:
                changed.append({"addr": addr, "base": bv, "target": tv})

        # Vendor-agnostic unknown/shifted HDR register discovery for 1x RAW12/14/16 modes:
        # Compare changed non-timing registers against same-sensor 2x multi-stream HDR modes!
        shared_with_ms: list[dict[str, Any]] = []
        comutated_with_ms: list[dict[str, Any]] = []
        if is_hi_bit and int(m.get("imageStreamCount", 1)) == 1 and multi_maps:
            seen_sh: set[str] = set()
            seen_co: set[str] = set()
            for c in changed:
                addr = c["addr"]
                if _is_timing_boilerplate_addr(addr) or c["target"] == "—":
                    continue
                for ms_id, ms_map in multi_maps:
                    mv = ms_map.get(addr, "—")
                    if mv == "—" or mv == c["base"]:
                        continue
                    if mv == c["target"] and addr not in seen_sh:
                        seen_sh.add(addr)
                        shared_with_ms.append({"addr": addr, "val": c["target"], "base": c["base"], "refMs": ms_id})
                    elif mv != c["target"] and addr not in seen_co:
                        seen_co.add(addr)
                        comutated_with_ms.append({"addr": addr, "base": c["base"], "target": c["target"], "msVal": mv, "refMs": ms_id})

        # Near-watchlist / non-timing control changes (catches shifted register banks within +/-0x30)
        near_watchlist = []
        for c in changed:
            if _is_timing_boilerplate_addr(c["addr"]):
                continue
            try:
                ai = int(c["addr"], 16)
            except Exception:
                continue
            if ai in WATCHLIST_REGS or any(abs(ai - w) <= 0x30 for w in WATCHLIST_REGS):
                near_watchlist.append(c)

        diffs.append({
            "targetMode": m["modeId"],
            "targetBitWidth": int(m.get("bitWidth", 10)),
            "targetImgStreams": int(m.get("imageStreamCount", 1)),
            "baselineMode": base["modeId"],
            "geometry": f"{m['width']}x{m['height']}",
            "changedRegCount": len(changed),
            "opClkDeltaMHz": f"{base['opClkMHz']} -> {m['opClkMHz']}",
            "watchlistChanges": [c for c in changed if int(c["addr"], 16) in WATCHLIST_REGS][:30],
            "nearWatchlistChanges": near_watchlist[:16],
            "sharedWithMultiStream": shared_with_ms[:16],
            "coMutatedWithMultiStream": comutated_with_ms[:16],
            "sampleChanges": changed[:25],
        })
    return diffs


# ---------------------------------------------------------------------------
# ELF64 lightweight symbol & string inspector (zero external tools!)
# ---------------------------------------------------------------------------
def inspect_elf64_quick(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    out: dict[str, Any] = {
        "file": path.name,
        "size": len(raw),
        "isElf64": False,
        "exportedCameraSymbols": [],
        "sensorParts": [],
        "hdrStrings": [],
    }
    if len(raw) < 52 or not raw.startswith(b"\x7fELF") or raw[4] not in (1, 2) or raw[5] != 1:
        return out
    is64 = raw[4] == 2
    out["isElf64"] = is64
    out["elfClass"] = "ELF64" if is64 else "ELF32"

    sections = []
    if is64 and len(raw) >= 64:
        e_shoff = struct.unpack_from("<Q", raw, 0x28)[0]
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", raw, 0x3A)
        if e_shoff and e_shnum and e_shoff + e_shnum * e_shentsize <= len(raw):
            for i in range(e_shnum):
                off = e_shoff + i * e_shentsize
                sh_name, sh_type, _, _, sh_offset, sh_size, sh_link, _, _, sh_entsize = struct.unpack_from("<IIQQQQIIQQ", raw, off)
                sections.append((sh_name, sh_type, sh_offset, sh_size, sh_link, sh_entsize))
    elif not is64:
        e_shoff = struct.unpack_from("<I", raw, 0x20)[0]
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", raw, 0x2E)
        if e_shoff and e_shnum and e_shoff + e_shnum * e_shentsize <= len(raw):
            for i in range(e_shnum):
                off = e_shoff + i * e_shentsize
                sh_name, sh_type, _, _, sh_offset, sh_size, sh_link, _, _, sh_entsize = struct.unpack_from("<10I", raw, off)
                sections.append((sh_name, sh_type, sh_offset, sh_size, sh_link, sh_entsize))

    # Extract dynsym/symtab camera-related symbols
    sym_hits = []
    sym_stride = 24 if is64 else 16
    for _, sh_type, sh_off, sh_sz, sh_link, sh_entsz in sections:
        if sh_type in (2, 11) and sh_entsz == sym_stride and sh_link < len(sections):
            _, _, str_off, str_sz, _, _ = sections[sh_link]
            strtab = raw[str_off : str_off + str_sz]
            for pos in range(sh_off, sh_off + sh_sz, sym_stride):
                if is64:
                    st_name, st_info, _, st_shndx, st_val, st_size = struct.unpack_from("<IBBHQQ", raw, pos)
                else:
                    st_name, st_val, st_size, st_info, _, st_shndx = struct.unpack_from("<IIIBBH", raw, pos)
                if st_name < len(strtab) and st_shndx != 0:
                    name = strtab[st_name:].split(b"\0", 1)[0].decode("ascii", errors="ignore")
                    if any(k in name for k in ("GetSensorLibraryAPIs", "CalculateExposure", "FillExposure", "SensorDriver", "Exposure", "Gain", "DCG", "DXG", "LOFIC", "HDR")):
                        sym_hits.append({"name": name, "vaddr": f"0x{st_val:X}", "size": st_size})
    out["exportedCameraSymbols"] = sym_hits[:40]

    parts = sorted({m.group(0).decode("ascii", errors="ignore").upper() for m in SENSOR_PART_RE.finditer(raw)})
    out["sensorParts"] = parts[:30]

    # Printable strings mentioning HDR/DCG/Stagger/LOFIC
    ascii_strs = re.findall(rb"[\x20-\x7e]{6,140}", raw)
    hdr_hits = []
    seen = set()
    for s in ascii_strs:
        if HDR_STRING_RE.search(s):
            txt = s.decode("ascii", errors="ignore")
            if txt not in seen:
                seen.add(txt)
                hdr_hits.append(txt)
                if len(hdr_hits) >= 40:
                    break
    out["hdrStrings"] = hdr_hits

    # Printable strings mentioning per-mode gain caps, DCG ratios, or gain conversion formulas
    gain_re = re.compile(
        rb"(UpdateMaxAnalogGain|GetMaxRealGain|MaxRealGain|MaxRegisterGain|DCGHDRRatio|SensorFusion_DCG|"
        rb"RealToRegisterGain|RegisterToRealGain|minAnalogGain|maxAnalogGain|DCG1_4|DCG1_8|DCG1_16|LOFIC)",
        re.IGNORECASE,
    )
    gain_hits = []
    seen_g = set()
    for s in ascii_strs:
        if gain_re.search(s):
            txt = s.decode("ascii", errors="ignore")
            if txt not in seen_g and not txt.startswith(("_Z", "__", "/")):
                seen_g.add(txt)
                gain_hits.append(txt[:110])
                if len(gain_hits) >= 20:
                    break
    out["gainRatioStrings"] = gain_hits

    # Optional Capstone ARM64 GetSensorLibraryAPIs callback & I2C register immediate extraction
    arm64_info: dict[str, Any] = {"available": False, "callbacks": {}, "dynamicRegImmediates": []}
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM  # type: ignore

        arm64_info["available"] = True
        shstr_off, shstr_sz = sections[e_shstrndx][2], sections[e_shstrndx][3]
        shstr = raw[shstr_off : shstr_off + shstr_sz]
        text_sec = None
        for idx_s in range(e_shnum):
            off = e_shoff + idx_s * e_shentsize
            sh_name, sh_type, _, sh_addr, sh_off, sh_sz, _, _, _, _ = struct.unpack_from("<IIQQQQIIQQ", raw, off)
            sname = shstr[sh_name:].split(b"\0", 1)[0].decode("ascii", errors="ignore")
            if sname == ".text":
                text_sec = (sh_addr, sh_off, sh_sz)
                break
        api_sym = next((s for s in sym_hits if s["name"] == "GetSensorLibraryAPIs"), None)
        if text_sec and api_sym:
            t_va, t_off, t_sz = text_sec
            api_va = int(api_sym["vaddr"], 16)
            md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
            # Decode GetSensorLibraryAPIs to map struct offsets [x0, #off] -> callback VA
            reg_vals: dict[str, int] = {}
            api_foff = t_off + (api_va - t_va)
            for insn in md.disasm(raw[api_foff : api_foff + 256], api_va):
                mnem, ops = insn.mnemonic, insn.op_str
                if mnem == "ret":
                    break
                if mnem == "adr":
                    parts = [x.strip() for x in ops.split(",")]
                    if len(parts) == 2 and parts[1].startswith("#"):
                        reg_vals[parts[0]] = int(parts[1][1:], 0)
                elif mnem == "adrp":
                    parts = [x.strip() for x in ops.split(",")]
                    if len(parts) == 2 and parts[1].startswith("#"):
                        reg_vals[parts[0]] = int(parts[1][1:], 0)
                elif mnem == "add":
                    parts = [x.strip() for x in ops.split(",")]
                    if len(parts) == 3 and parts[1] in reg_vals and parts[2].startswith("#"):
                        reg_vals[parts[0]] = reg_vals[parts[1]] + int(parts[2][1:], 0)
                elif mnem == "str":
                    m_st = re.match(r"(x\d+),\s*\[x0(?:,\s*#(0x[0-9a-fA-F]+|\d+))?\]", ops)
                    if m_st and m_st.group(1) in reg_vals:
                        soff = int(m_st.group(2), 0) if m_st.group(2) else 0
                        arm64_info["callbacks"][f"+0x{soff:02X}"] = f"0x{reg_vals[m_st.group(1)]:X}"
                elif mnem == "stp":
                    m_stp = re.match(r"(x\d+),\s*(x\d+),\s*\[x0(?:,\s*#(0x[0-9a-fA-F]+|\d+))?\]", ops)
                    if m_stp:
                        soff = int(m_stp.group(3), 0) if m_stp.group(3) else 0
                        if m_stp.group(1) in reg_vals:
                            arm64_info["callbacks"][f"+0x{soff:02X}"] = f"0x{reg_vals[m_stp.group(1)]:X}"
                        if m_stp.group(2) in reg_vals:
                            arm64_info["callbacks"][f"+0x{soff+8:02X}"] = f"0x{reg_vals[m_stp.group(2)]:X}"

            # Scan .text for mov/movz immediates matching watchlist 16-bit sensor registers (e.g. 0x5006, 0x501A, 0x3508)
            imm_hits = set()
            for insn in md.disasm(raw[t_off : t_off + min(t_sz, 262144)], t_va):
                if insn.mnemonic in ("mov", "movz"):
                    m_imm = re.search(r"#(0x[0-9a-fA-F]+)", insn.op_str)
                    if m_imm:
                        val = int(m_imm.group(1), 16)
                        if val in WATCHLIST_REGS:
                            imm_hits.add(f"0x{val:04X}")
            arm64_info["dynamicRegImmediates"] = sorted(imm_hits)
    except Exception:
        pass
    out["arm64"] = arm64_info
    return out


# ---------------------------------------------------------------------------
# Universal MediaTek Dimensity imgsensor.ko (ELF64 ET_REL subdrv) Decoder
# ---------------------------------------------------------------------------
def _detect_mtk_imgsensor_ko(path: Path) -> dict[str, Any] | None:
    """Quickly detect if a .ko file is an ELF64 MediaTek subdrv imgsensor module with *_mipi_raw_entry symbols."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) < 64 or not raw.startswith(b"\x7fELF") or raw[4] != 2 or raw[5] != 1:
        return None
    e_type = struct.unpack_from("<H", raw, 0x10)[0]
    if e_type != 1:  # ET_REL
        return None
    if b"_mipi_raw_entry" not in raw:
        return None
    return {
        "file": path.name,
        "size": len(raw),
        "container": "mtk-imgsensor-ko",
        "checksumType": "ELF64",
        "checksumValid": True,
    }


def decode_mtk_imgsensor_ko(path: Path) -> list[dict[str, Any]]:
    """Deterministically decode ALL sensor drivers inside a MediaTek Dimensity imgsensor.ko (ELF64 ET_REL)
    using exact .symtab + .rela.rodata + .rela.data relocations (zero offset guessing / zero cross-sensor mixups).
    """
    raw = path.read_bytes()
    require(len(raw) >= 64 and raw.startswith(b"\x7fELF") and raw[4] == 2 and raw[5] == 1, "Not ELF64 LE")

    e_shoff = struct.unpack_from("<Q", raw, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", raw, 0x3A)
    require(e_shoff > 0 and e_shnum > 0 and e_shoff + e_shnum * e_shentsize <= len(raw), "Invalid ELF section headers")

    shstr_off, shstr_sz = struct.unpack_from("<QQ", raw, e_shoff + e_shstrndx * e_shentsize + 24)
    shstr = raw[shstr_off : shstr_off + shstr_sz]

    secs: dict[str, tuple[int, int, int, int, int, int, int]] = {}
    sec_list: list[tuple[str, int, int]] = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, _flags, _addr, sh_off, sh_sz, sh_link, sh_info, _align, sh_entsz = struct.unpack_from("<IIQQQQIIQQ", raw, off)
        name = shstr[sh_name:].split(b"\0", 1)[0].decode("ascii", errors="ignore") if sh_name < len(shstr) else ""
        secs[name] = (i, sh_off, sh_sz, sh_type, sh_link, sh_info, sh_entsz)
        sec_list.append((name, sh_off, sh_sz))

    require(".symtab" in secs and ".rodata" in secs and ".data" in secs, "Missing .symtab/.rodata/.data in imgsensor.ko")
    _, sym_off, sym_sz, _, str_idx, _, sym_entsz = secs[".symtab"]
    str_off, str_sz = sec_list[str_idx][1], sec_list[str_idx][2]
    strtab = raw[str_off : str_off + str_sz]

    syms: list[tuple[str, int, int, int]] = []
    sym_by_sec_off: dict[tuple[str, int], tuple[str, int]] = {}
    for pos in range(sym_off, sym_off + sym_sz, sym_entsz):
        st_name, _st_info, _, st_shndx, st_val, st_size = struct.unpack_from("<IBBHQQ", raw, pos)
        sname = strtab[st_name:].split(b"\0", 1)[0].decode("ascii", errors="ignore") if st_name < len(strtab) else ""
        syms.append((sname, st_shndx, st_val, st_size))
        if sname and st_shndx < len(sec_list) and st_size > 0:
            sym_by_sec_off[(sec_list[st_shndx][0], st_val)] = (sname, st_size)

    def _parse_rela(sec_name: str) -> dict[int, tuple[str, str, int, int]]:
        if sec_name not in secs:
            return {}
        _, r_off, r_sz, _, _, _, r_entsz = secs[sec_name]
        out: dict[int, tuple[str, str, int, int]] = {}
        for pos in range(r_off, r_off + r_sz, r_entsz):
            r_offset, r_info, r_addend = struct.unpack_from("<QQq", raw, pos)
            sym_idx = r_info >> 32
            if sym_idx >= len(syms):
                continue
            sn, shndx, sv, ssz = syms[sym_idx]
            tsec = sec_list[shndx][0] if shndx < len(sec_list) else ""
            tval = sv + r_addend
            if not sn and (tsec, tval) in sym_by_sec_off:
                sn, ssz = sym_by_sec_off[(tsec, tval)]
            out[r_offset] = (sn, tsec, tval, ssz)
        return out

    rela_ro = _parse_rela(".rela.rodata")
    rela_data = _parse_rela(".rela.data")
    ro_off = secs[".rodata"][1]
    data_off = secs[".data"][1]

    entries = sorted(
        [(n, val, sz) for n, shndx, val, sz in syms if n.endswith("_mipi_raw_entry") and shndx < len(sec_list) and sec_list[shndx][0] == ".rodata"],
        key=lambda x: x[1],
    )
    static_ctxs = sorted(
        [(val, sz) for n, shndx, val, sz in syms if n == "static_ctx" and shndx < len(sec_list) and sec_list[shndx][0] == ".rodata"],
        key=lambda x: x[0],
    )
    mode_structs = {val: sz for n, shndx, val, sz in syms if n == "mode_struct" and shndx < len(sec_list) and sec_list[shndx][0] == ".data"}

    dt_bits_map = {0x2A: 8, 0x2B: 10, 0x2C: 12, 0x2D: 14, 0x2E: 16}
    scen_names = ["PREVIEW", "CAPTURE", "NORMAL_VIDEO", "HS_VIDEO", "SLIM_VIDEO"] + [f"CUSTOM{i}" for i in range(1, 32)]
    results: list[dict[str, Any]] = []

    for ent_name, ent_val, ent_sz in entries:
        # Resolve sensor name string from entry+0x000 reloc (fallback to symbol prefix)
        sensor_name = ent_name.replace("_mipi_raw_entry", "")
        if ent_val in rela_ro:
            _, tsec, tval, _ = rela_ro[ent_val]
            if tsec in secs:
                so = secs[tsec][1] + tval
                s_raw = raw[so : so + 64].split(b"\0", 1)[0].decode("ascii", errors="ignore")
                if s_raw:
                    sensor_name = s_raw.replace("_mipi_raw", "")

        # Pair with exact static_ctx immediately following entry (or nearest following static_ctx)
        ctx_match = next(((cv, csz) for cv, csz in static_ctxs if cv >= ent_val + ent_sz and cv - (ent_val + ent_sz) <= 0x40), None)
        if ctx_match is None:
            continue
        ctx_val, ctx_sz = ctx_match
        cbuf = raw[ro_off + ctx_val : ro_off + ctx_val + ctx_sz]
        if len(cbuf) < 0x240:
            continue

        # Locate mode_struct pointer inside static_ctx via .rela.rodata
        ms_val, ms_sz = None, 0
        for ra in range(ctx_val, ctx_val + ctx_sz):
            if ra in rela_ro:
                _tsym, tsec, tval, tsz = rela_ro[ra]
                if tsec == ".data" and tval in mode_structs:
                    ms_val, ms_sz = tval, mode_structs[tval]
                    break
        if ms_val is None or ms_sz == 0:
            continue

        mode_num = u32(cbuf, 0x230)
        if not (1 <= mode_num <= 64) or (ms_sz % mode_num != 0):
            # Fallback: find valid stride (400..560 bytes)
            mode_num = next((ms_sz // st for st in (456, 448, 464, 472, 440, 480) if ms_sz % st == 0), 0)
        if mode_num == 0:
            continue
        m_stride = ms_sz // mode_num

        sensor_id = u32(cbuf, 0x000)
        i2c_addr = cbuf[0x010]
        full_w, full_h = struct.unpack_from("<HH", cbuf, 0x02C)
        is_cphy = cbuf[0x034] != 0
        lane_code = cbuf[0x035]
        lanes = (lane_code + 1) if 1 <= lane_code <= 3 else (3 if is_cphy else 4)
        dg_max_raw = u32(cbuf, 0x040)
        ag_min_raw = u32(cbuf, 0x044)
        ag_max_raw = u32(cbuf, 0x048)
        global_min_ag = round(ag_min_raw / 1024.0, 2) if ag_min_raw >= 1024 else 1.0
        global_max_ag = round(ag_max_raw / 1024.0, 2) if ag_max_raw >= 1024 else 16.0
        global_max_dg = round(dg_max_raw / 1024.0, 2) if dg_max_raw >= 1024 else 1.0
        cit_addr = struct.unpack_from("<H", cbuf, 0x114)[0]
        ag_addr = struct.unpack_from("<H", cbuf, 0x154)[0]
        fll_addr = struct.unpack_from("<H", cbuf, 0x1CC)[0]

        modes = []
        for idx in range(mode_num):
            m_rel = ms_val + idx * m_stride
            mb = raw[data_off + m_rel : data_off + m_rel + m_stride]
            pclk = struct.unpack_from("<Q", mb, 0x48)[0]
            llp, fll, max_fps10, mipi_rate = struct.unpack_from("<4I", mb, 0x50)
            fps = round(max_fps10 / 10.0, 2) if max_fps10 else (round(pclk / (llp * fll), 2) if (llp and fll) else 0.0)
            ws = struct.unpack_from("<16H", mb, 0x74)
            ws_full_w, ws_full_h, x0, y0, crop_w, crop_h, _w1, _h1, _x2, _y2, _w2, _h2, _x3, _y3, out_w, out_h = ws

            # Always derive optical h_bin/v_bin from winsize crop/out ratio when valid:
            # MTK mode_struct +0x68 often stores QBC/PDAF/DOL flags (e.g. 2x1 on 8192x6144 Quad or 8x8 on DOL)
            # rather than true optical horizontal/vertical binning!
            raw_hbin, raw_vbin = struct.unpack_from("<II", mb, 0x68)
            if out_w > 0 and crop_w >= out_w and out_h > 0 and crop_h >= out_h:
                h_bin = max(1, int(round(crop_w / out_w)))
                v_bin = max(1, int(round(crop_h / out_h)))
            else:
                h_bin = raw_hbin if 1 <= raw_hbin <= 4 else 1
                v_bin = raw_vbin if 1 <= raw_vbin <= 4 else 1

            # Per-mode min/max analog gain (+0xF4 / +0xF8, BASEGAIN=1024)
            m_ag_min_raw, m_ag_max_raw = struct.unpack_from("<II", mb, 0xF4)
            m_min_ag = round(m_ag_min_raw / 1024.0, 2) if m_ag_min_raw >= 1024 else global_min_ag
            m_max_ag = round(m_ag_max_raw / 1024.0, 2) if m_ag_max_raw >= 1024 else global_max_ag

            # Decode exact frame_desc_* via .rela.data at +0xE0 (count at +0xE8)
            streams = []
            fd_cnt = u32(mb, 0xE8)
            if (m_rel + 0xE0) in rela_data and 1 <= fd_cnt <= 8:
                _fsym, fsec, fval, _fsz = rela_data[m_rel + 0xE0]
                if fsec == ".data":
                    img_seq = 0
                    for k in range(fd_cnt):
                        frec = raw[data_off + fval + k * 20 : data_off + fval + (k + 1) * 20]
                        if len(frec) < 20:
                            break
                        vc_id = frec[0]
                        dt = frec[1]
                        fw, fh, _udd = struct.unpack_from("<HHH", frec, 4)
                        bits = dt_bits_map.get(dt, 10)
                        if dt in dt_bits_map:
                            # STREAM_TYPE_NAMES: 1=IMAGE, 5=IMAGE_SHORT, 6=IMAGE_MID, 7=IMAGE_VERY_SHORT
                            st_type = (1, 5, 6, 7)[min(img_seq, 3)]
                            img_seq += 1
                        elif dt == 0x12:
                            st_type = 3  # META / EMBEDDED_8B
                        else:
                            st_type = 2  # PDAF / USER_DEF (0x30/0x31/0x32)
                        streams.append({
                            "vc": str(vc_id),
                            "dataFormatHex": f"0x{dt:02X}",
                            "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                            "xStart": x0, "yStart": y0, "width": fw or out_w, "height": fh or out_h,
                            "bitWidth": bits,
                            "streamType": st_type,
                            "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
                        })
            if not streams:
                streams.append({
                    "vc": "0", "dataFormatHex": "0x2B", "dataFormatName": "RAW10",
                    "xStart": x0, "yStart": y0, "width": out_w, "height": out_h,
                    "bitWidth": 10, "streamType": 1, "streamTypeName": "IMAGE",
                })

            # Decode exact *_setting I2C register array via .rela.data at +0x000 (u16 count at +0x008)
            regs = []
            reg_u16_cnt = u32(mb, 0x08)
            if (m_rel + 0x00) in rela_data and 2 <= reg_u16_cnt <= 20000:
                _rsym, rsec, rval, _rsz = rela_data[m_rel + 0x00]
                if rsec == ".data":
                    arr = raw[data_off + rval : data_off + rval + reg_u16_cnt * 2]
                    n_pairs = len(arr) // 4
                    for seq in range(n_pairs):
                        ra_u16, rv_u16 = struct.unpack_from("<HH", arr, seq * 4)
                        regs.append({
                            "seq": seq,
                            "addrInt": ra_u16,
                            "addr": f"0x{ra_u16:04X}",
                            "valHex": f"0x{rv_u16:02X}" if rv_u16 <= 0xFF else f"0x{rv_u16:04X}",
                            "vals": [rv_u16],
                        })

            primary = next((s for s in streams if s["streamType"] == 1), streams[0])
            caps_mtk = []
            if (out_w >= max(ws_full_w, full_w) and out_w >= 4600) or (out_w >= 6000 and h_bin == 1):
                caps_mtk.append(4)  # QuadCFA_Remosaic (Full-Res / 8K 1x1)
            elif crop_w > 0 and out_w >= 3000 and ws_full_w >= 6000 and (ws_full_w / max(1, out_w * h_bin)) >= 1.75:
                caps_mtk.append(10)  # ISZ_InSensorZoom
            if sum(1 for s in streams if s["dataFormatHex"] in ("0x2A", "0x2B", "0x2C", "0x2D", "0x2E")) >= 2:
                caps_mtk.append(6)  # SHDR / Multi-stream

            rec = _build_mode_record(
                res_index=idx,
                primary=primary,
                streams=streams,
                fps=fps,
                llp=llp,
                fll=fll,
                op_clk=mipi_rate or pclk,
                lanes=lanes,
                is_cphy=is_cphy,
                settle=0,
                hbin=h_bin,
                vbin=v_bin,
                caps=caps_mtk,
                mode_min_gain=m_min_ag,
                mode_max_gain=m_max_ag,
                global_max_ag=global_max_ag,
                regs=regs,
            )
            rec["mtkScenario"] = scen_names[idx] if idx < len(scen_names) else f"CUSTOM{idx - 4}"
            rec["vtClkHz"] = pclk
            modes.append(rec)

        results.append({
            "header": {
                "container": "mtk-imgsensor-ko",
                "binaryTag": sensor_name,
                "checksumType": "ELF64",
                "checksumValid": True,
            },
            "slaveInfo": {
                "sensorName": sensor_name,
                "slaveAddr8Bit": f"0x{i2c_addr:02X}",
                "slaveAddr7Bit": f"0x{i2c_addr >> 1:02X}",
                "sensorIdReg": "0x0016" if "imx" in sensor_name.lower() else "0x0000",
                "sensorId": f"0x{sensor_id:04X}",
                "sensorIdMask": "0xFFFF",
                "mclkHz": 24_000_000,
                "activeArray": [full_w, full_h] if full_w and full_h else None,
            },
            "exposureControlInfo": {
                "frameLengthLinesAddr": f"0x{fll_addr:04X}",
                "lineLengthPixelsAddr": "0x0342",
                "coarseIntegrationTimeAddr": f"0x{cit_addr:04X}",
                "globalAnalogGainAddr": f"0x{ag_addr:04X}",
                "maxAnalogGain": global_max_ag,
                "maxDigitalGain": global_max_dg,
                "verticalOffset": 0,
                "maxLineCount": 0,
                "minLineCount": None,
            },
            "modes": modes,
        })

    return results


# ---------------------------------------------------------------------------
# Subcommand 1: scan
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"ERROR: directory not found: {root}", file=sys.stderr)
        return 2

    bins, sensor_sos, hal_sos, configs, mtk_kos = [], [], [], [], []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        low = p.name.lower()
        if low.endswith(".bin") and ("sensormodule" in low or "sensor" in low or p.stat().st_size > 1024):
            if "qti_tpg" in low or re.search(r"[._-]tpg\d*\.bin$", low):
                continue
            info = detect_bin_container(p)
            info["relPath"] = p.relative_to(root).as_posix()
            bins.append(info)
        elif low.endswith(".ko") and "imgsensor" in low:
            ko_info = _detect_mtk_imgsensor_ko(p)
            if ko_info is not None:
                ko_info["relPath"] = p.relative_to(root).as_posix()
                mtk_kos.append(ko_info)
        elif low.endswith(".so"):
            if "com.qti.sensor." in low or "sensor" in low:
                sensor_sos.append(p.relative_to(root).as_posix())
            elif any(k in low for k in ("camera.qcom", "camx", "mtkcam", "halsensor", "hwcam", "kirin")):
                hal_sos.append(p.relative_to(root).as_posix())
        elif low.endswith((".json", ".xml", ".config")) and any(k in low for k in ("aisp", "camera", "sensor", "dfx", "mode", "camerahw")):
            configs.append(p.relative_to(root).as_posix())

    supported_versions = {"qti-chromatix-v2", "qti-chromatix-v3", "qti-chromatix-v6", "mtk-imgsensor-ko"}
    if not args.disable_v5:
        supported_versions.add("qti-chromatix-v5")

    sensor_bins = [b for b in bins if "sensormodule" in b["file"].lower() or b["container"].startswith("qti-chromatix-")]
    sensor_bins.extend(mtk_kos)
    unsupported = [b for b in sensor_bins if b["container"] not in supported_versions]

    if sensor_bins and not unsupported:
        route = "CARD_2_STANDARD_PIPELINE"
        reason = f"All {len(sensor_bins)} sensor module binary(ies) match built-in decoder ({sorted({b['container'] for b in sensor_bins})})."
    elif sensor_bins and unsupported:
        route = "CARD_3_NO_DECODER_PLAYBOOK"
        reason = f"Found {len(unsupported)} sensor bin(s) without built-in decoder ({sorted({b['container'] for b in unsupported})}). Follow Card 3 (probe -> diff -> sanity -> 3-round breaker)."
    else:
        route = "CARD_3_NO_DECODER_PLAYBOOK"
        reason = "No standard QTI Chromatix sensor bins or MTK imgsensor.ko detected (possibly Kirin/other HAL). Follow Card 3."

    report = {
        "scanRoot": root.name,
        "route": route,
        "reason": reason,
        "counts": {
            "sensorBins": len(sensor_bins),
            "unsupportedBins": len(unsupported),
            "sensorLibs": len(sensor_sos),
            "halLibs": len(hal_sos),
            "configs": len(configs),
        },
        "sensorBins": sensor_bins,
        "sensorLibs": sensor_sos,
        "halLibs": hal_sos,
        "configs": configs,
    }

    if args.out:
        out_p = Path(args.out).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"=== OCS_ATLAS SCAN VERDICT ===")
    print(f"ROUTE       : {route}")
    print(f"REASON      : {reason}")
    print(f"SENSOR_BINS : {len(sensor_bins)} (unsupported={len(unsupported)})")
    print(f"SENSOR_LIBS : {len(sensor_sos)} | HAL_LIBS: {len(hal_sos)} | CONFIGS: {len(configs)}")
    for b in sensor_bins:
        tag = "SUPPORTED" if b["container"] in supported_versions else "NO_DECODER"
        print(f"  [{tag:10s}] {b['file']}  container={b['container']}  crc={b['checksumType']}:{'OK' if b['checksumValid'] else 'FAIL'}  size={b['size']}")
    return 0


# ---------------------------------------------------------------------------
# Generic Data-Driven Chromatix Decoder (for Card 3 --layout <layout.json>)
# ---------------------------------------------------------------------------
def decode_generic_chromatix(blob: bytes, layout: dict[str, Any], strict_crc: bool = True) -> dict[str, Any]:
    """Decode any QTI Chromatix container purely from a compact 20-line layout.json."""
    require(len(blob) >= 0xA8 + 4 and blob.startswith(QTI_MAGIC), "Not a QTI Chromatix binary")
    crc_bytes = int(layout["crcBytes"])
    require(crc_bytes in (4, 8), f"crcBytes must be 4 or 8 (got {crc_bytes})")
    declared = u32(blob, 0x1C)
    require(declared == len(blob) - crc_bytes, f"body size {declared} != len-{crc_bytes} ({len(blob)-crc_bytes})")
    ver = struct.unpack_from("<HHI", blob, 0x20)
    if crc_bytes == 4:
        stored = u32(blob, declared)
        calc = zlib.crc32(blob[:declared]) & 0xFFFFFFFF
        algo = "CRC32"
    else:
        stored = struct.unpack_from("<Q", blob, declared)[0]
        calc = camx_crc64(blob[:declared])
        algo = "CRC64"
    require(not strict_crc or stored == calc, f"{algo} mismatch")

    _, dir_off, sec_cnt = struct.unpack_from("<QII", blob, 0x98)
    secs = {k: (s, l) for k, s, l in struct.iter_unpack("<III", blob[dir_off : dir_off + sec_cnt * 12])}
    data_start, data_size = secs[1]
    data = blob[data_start : data_start + data_size]

    # Symbols
    sym_s, sym_l = secs[3]
    sym_stride = int(layout["symStride"])
    require(sym_stride in (12, 16) and sym_l % sym_stride == 0, f"Invalid symStride={sym_stride}")
    syms: dict[int, tuple[int, int]] = {}
    if sym_stride == 16:
        for sid, off, sz, _ in struct.iter_unpack("<4I", blob[sym_s : sym_s + sym_l]):
            syms[sid] = (off, sz)
    else:
        for idx, (off, sz, _) in enumerate(struct.iter_unpack("<3I", blob[sym_s : sym_s + sym_l])):
            syms[idx] = (off, sz)

    def sym(sid: int) -> bytes:
        require(sid in syms, f"symbol {sid} not found")
        off, sz = syms[sid]
        return data[off : off + sz]

    def counted(buf: bytes, ref_off: int, stride: int) -> list[bytes]:
        cnt, sid = struct.unpack_from("<II", buf, ref_off)
        if cnt == 0:
            return []
        pb = sym(sid)
        require(len(pb) == cnt * stride, f"sym {sid} len {len(pb)} != {cnt}*{stride}")
        return [pb[i : i + stride] for i in range(0, len(pb), stride)]

    # Modules
    mod_s, mod_l = secs[0]
    mod_stride = int(layout["modStride"])
    require(mod_stride in (32, 60) and mod_l % mod_stride == 0, f"Invalid modStride={mod_stride}")
    sdd = None
    if mod_stride == 60:
        for _, nb, _, _, _, off, sz, _ in struct.iter_unpack("<I32s6I", blob[mod_s : mod_s + mod_l]):
            if cstr(nb) == "sensorDriverData":
                sdd = data[off : off + sz]
                break
    else:
        for h, _, _, _, off, sz, _ in struct.iter_unpack("<Q6I", blob[mod_s : mod_s + mod_l]):
            if h == V6_SENSOR_DRIVER_HASH:
                sdd = data[off : off + sz]
                break
    require(sdd is not None, "sensorDriverData module not found")

    name_off = int(layout["sddNameRefOff"])
    nlen, nsid = struct.unpack_from("<II", sdd, name_off)
    sname = cstr(sym(nsid)[:nlen]) if nlen and nsid in syms else cstr(blob[0x58:0x98])
    slave_addr, _, _, id_reg, chip_id, id_mask = struct.unpack_from("<6I", sdd, int(layout["sddSlaveInfoOff"]))
    max_ag, max_dg = struct.unpack_from("<dd", sdd, int(layout["sddMaxGainOff"]))

    res_ref_off = int(layout["sddResInfoRefOff"])
    if layout.get("resInfoIsCountedPair", True):
        _, rsid = struct.unpack_from("<II", sdd, res_ref_off)
    else:
        rsid = u32(sdd, res_ref_off)
    res_info = sym(rsid)
    m_cnt, m_sid = struct.unpack_from("<II", res_info, int(layout["resInfoModesPairOff"]))
    m_blob = sym(m_sid)
    m_stride = int(layout["modeStride"])
    require(m_cnt > 0 and len(m_blob) == m_cnt * m_stride, f"modes blob {len(m_blob)} != {m_cnt}*{m_stride}")

    st_ref = int(layout["modeStreamRefOff"])
    st_stride = int(layout["streamStride"])
    st_dt_off = int(layout["streamDtOff"])
    st_fmt = str(layout.get("streamUnpackFmt", "<7I"))
    t_off = int(layout["modeTimingOff"])
    fps_off = int(layout["modeFpsOff"])
    lane_off = int(layout["modeLaneOff"])
    settle_off = int(layout["modeSettleCphyOff"])
    reg_ref = int(layout["modeRegRefOff"])
    reg_stride = int(layout["regStride"])
    reg_addr_idx = int(layout["regAddrU32Index"])
    caps_off = layout.get("modeCapsRefOff")

    modes = []
    for idx in range(m_cnt):
        mb = m_blob[idx * m_stride : (idx + 1) * m_stride]
        streams = []
        for st in counted(mb, st_ref, st_stride):
            if st_fmt == "<B7I":
                dt, _, x0, y0, w, h, bits, st_type = struct.unpack_from("<B7I", st, st_dt_off)
            else:
                dt, x0, y0, w, h, bits, st_type = struct.unpack_from("<7I", st, st_dt_off)
            streams.append({
                "dataFormatHex": f"0x{dt:02X}",
                "dataFormatName": CSI_DT_NAMES.get(dt, f"DT_0x{dt:02X}"),
                "xStart": x0, "yStart": y0, "width": w, "height": h,
                "bitWidth": bits, "streamType": st_type,
                "streamTypeName": STREAM_TYPE_NAMES.get(st_type, f"TYPE_{st_type}"),
            })
        llp, fll, _, _, op_clk, hbin, vbin = struct.unpack_from("<7I", mb, t_off)
        fps = f64(mb, fps_off)
        lanes = u32(mb, lane_off)
        settle, cphy_flag = struct.unpack_from("<II", mb, settle_off)

        regs = []
        for seq, rrec in enumerate(counted(mb, reg_ref, reg_stride)):
            ru = struct.unpack(f"<{reg_stride // 4}I", rrec)
            addr = ru[reg_addr_idx]
            vcnt, vsid = ru[reg_addr_idx + 1], ru[reg_addr_idx + 2]
            vals = []
            if vcnt and vsid in syms:
                vb = sym(vsid)
                if len(vb) == 4 * vcnt:
                    vals = [v for (v,) in struct.iter_unpack("<I", vb)]
            regs.append({
                "seq": seq, "addr": f"0x{addr:04X}", "addrInt": addr,
                "values": vals,
                "valHex": ",".join(f"0x{v:02X}" if v <= 0xFF else f"0x{v:04X}" for v in vals),
                "addrType": ru[reg_addr_idx + 3], "dataType": ru[reg_addr_idx + 4],
                "delayMs": ru[reg_addr_idx + 5], "op": ru[reg_addr_idx + 6],
            })

        caps = []
        if caps_off is not None:
            cc, csid = struct.unpack_from("<II", mb, int(caps_off))
            if cc and csid in syms:
                cb = sym(csid)
                if len(cb) == 4 * cc:
                    caps = list(struct.unpack(f"<{cc}I", cb))

        primary = next((s for s in streams if s["streamType"] == 1), streams[0] if streams else None)
        modes.append(_build_mode_record(
            res_index=idx, primary=primary, streams=streams, fps=fps, llp=llp, fll=fll,
            op_clk=op_clk, lanes=lanes, is_cphy=bool(cphy_flag), settle=settle,
            hbin=hbin, vbin=vbin, caps=caps, mode_min_gain=None, mode_max_gain=None,
            global_max_ag=max_ag, regs=regs,
        ))

    return {
        "header": {
            "container": f"qti-chromatix-v{ver[0]}-layout",
            "version": ".".join(map(str, ver)),
            "parser": cstr(blob[0x28:0x58]),
            "binaryTag": cstr(blob[0x58:0x98]),
            "fileSize": len(blob),
            "symbolCount": len(syms),
            "checksum": {"algorithm": algo, "valid": stored == calc},
            "sha256": sha256(blob).hexdigest(),
        },
        "slaveInfo": {
            "sensorName": sname,
            "sensorId": f"0x{chip_id:04X}",
            "sensorIdReg": f"0x{id_reg:04X}",
            "sensorIdMask": f"0x{id_mask:04X}",
            "slaveAddr8Bit": f"0x{slave_addr:02X}",
            "slaveAddr7Bit": f"0x{slave_addr >> 1:02X}",
            "mclkHz": None,
        },
        "exposureControlInfo": {
            "frameLengthLinesAddr": "0x0000",
            "coarseIntegrationTimeAddr": "0x0000",
            "globalAnalogGainAddr": "0x0000",
            "maxAnalogGain": round(max_ag, 4),
            "maxDigitalGain": round(max_dg, 4),
            "verticalOffset": 0,
            "maxLineCount": 0,
            "minLineCount": None,
        },
        "modes": modes,
    }


# ---------------------------------------------------------------------------
# Subcommand 2: probe (Anti-Dead-End Universal Anatomy Inspector)
# ---------------------------------------------------------------------------
def cmd_probe(args: argparse.Namespace) -> int:
    target = Path(args.file).resolve()
    if not target.is_file():
        print(f"ERROR: file not found: {target}", file=sys.stderr)
        return 2

    raw = target.read_bytes()
    result: dict[str, Any] = {
        "file": target.name,
        "size": len(raw),
        "sha256": sha256(raw).hexdigest(),
    }

    if raw.startswith(b"\x7fELF"):
        elf = inspect_elf64_quick(target)
        result["kind"] = "elf64"
        result["elf"] = elf
        print(f"=== PROBE ELF64: {target.name} ({len(raw)} bytes) ===")
        print(f"Sensor Parts  : {elf['sensorParts']}")
        print(f"Camera Symbols: {[s['name'] + '@' + s['vaddr'] for s in elf['exportedCameraSymbols'][:15]]}")
        print(f"HDR Strings   : {elf['hdrStrings'][:15]}")
    elif raw.startswith(QTI_MAGIC):
        declared = u32(raw, 0x1C)
        ver = struct.unpack_from("<HHI", raw, 0x20)
        parser = cstr(raw[0x28:0x58])
        tag = cstr(raw[0x58:0x98])
        flags, dir_off, sec_cnt = struct.unpack_from("<QII", raw, 0x98)

        crc32_ok = declared == len(raw) - 4 and u32(raw, declared) == (zlib.crc32(raw[:declared]) & 0xFFFFFFFF)
        crc64_ok = declared == len(raw) - 8 and struct.unpack_from("<Q", raw, declared)[0] == camx_crc64(raw[:declared])

        secs = []
        if 0xA8 <= dir_off and 1 <= sec_cnt <= 8 and dir_off + sec_cnt * 12 <= len(raw):
            for kind, start, length in struct.iter_unpack("<III", raw[dir_off : dir_off + sec_cnt * 12]):
                factors = [d for d in (8, 12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 60) if length % d == 0]
                sec_entry: dict[str, Any] = {
                    "kind": kind,
                    "name": SECTION_NAMES.get(kind, f"sec_{kind}"),
                    "start": f"0x{start:X}",
                    "length": length,
                    "strideFactors": factors,
                    "headHex": raw[start : start + 32].hex(),
                }
                if kind == 0 and length % 60 == 0 and length > 0:
                    names = []
                    for eid, nb, _, _, _, off, sz, _ in struct.iter_unpack("<I32s6I", raw[start : start + length]):
                        names.append({"eid": eid, "name": cstr(nb), "off": f"0x{off:X}", "size": sz})
                    sec_entry["namedModules60B"] = names
                secs.append(sec_entry)

        diff_vs_v6 = {
            "version": f"target={ver} vs v6=(6,0,0)",
            "tailChecksum": ("CRC32 (len-4)" if crc32_ok else ("CRC64 (len-8)" if crc64_ok else "UNKNOWN")) + " vs v6=CRC64 (len-8)",
            "dirOff": f"target=0x{dir_off:X} (sec_cnt={sec_cnt}) vs v6=0xA8 (sec_cnt=4)",
            "sec0ModulesHint": "60B named (<I32s6I) if 'namedModules60B' populated, else 32B hashed (<Q6I) like v6",
            "sec3SymbolsHint": "check strideFactors: 12B=(off,sz,canon) in v6, 16B=(sid,off,sz,canon) in v5",
        }

        result.update({
            "kind": "qti-chromatix",
            "versionTuple": list(ver),
            "parser": parser,
            "binaryTag": tag,
            "declaredBodySize": declared,
            "crc32TailValid": crc32_ok,
            "crc64TailValid": crc64_ok,
            "flags": flags,
            "dirOff": f"0x{dir_off:X}",
            "secCount": sec_cnt,
            "sections": secs,
            "diffVsV6": diff_vs_v6,
            "header256Hex": raw[:256].hex(),
        })

        print(f"=== PROBE QTI CHROMATIX: {target.name} ({len(raw)} bytes) ===")
        print(f"Version       : {ver} | Parser: {parser}")
        print(f"BinaryTag     : {tag}")
        print(f"Checksum      : CRC32(len-4)={crc32_ok} | CRC64(len-8)={crc64_ok}")
        print(f"Directory     : dir_off=0x{dir_off:X}, sec_cnt={sec_cnt}")
        for s in secs:
            print(f"  sec kind={s['kind']} ({s['name']:7s}) start={s['start']} len={s['length']} strideFactors={s['strideFactors']}")
            if "namedModules60B" in s:
                for nm in s["namedModules60B"]:
                    print(f"    MOD[{nm['eid']}] {nm['name']:20s} off={nm['off']} size={nm['size']}")
        print("--- DIFF VS BUILT-IN V6 ---")
        for k, v in diff_vs_v6.items():
            print(f"  {k:16s}: {v}")

        # Deep Chromatix structural auto-discovery (eliminates manual hex probing for Card 3!)
        if args.deep and len(secs) >= 4:
            sec_map = {s["kind"]: (int(s["start"], 16), s["length"]) for s in secs}
            d_start, d_len = sec_map[1]
            data_blob = raw[d_start : d_start + d_len]
            mod_s, mod_l = sec_map[0]
            sym_s, sym_l = sec_map[3]
            mod_stride = 60 if mod_l % 60 == 0 else (32 if mod_l % 32 == 0 else None)
            sym_stride = 16 if (sym_l % 16 == 0 and u32(raw, sym_s) == 1) else (12 if sym_l % 12 == 0 else None)
            deep_info: dict[str, Any] = {"modStride": mod_stride, "symStride": sym_stride}

            if mod_stride and sym_stride:
                syms_d: dict[int, tuple[int, int]] = {}
                if sym_stride == 16:
                    for sid, off, sz, _ in struct.iter_unpack("<4I", raw[sym_s : sym_s + sym_l]):
                        syms_d[sid] = (off, sz)
                else:
                    for i_s, (off, sz, _) in enumerate(struct.iter_unpack("<3I", raw[sym_s : sym_s + sym_l])):
                        syms_d[i_s] = (off, sz)

                sdd = None
                if mod_stride == 60:
                    for _, nb, _, _, _, off, sz, _ in struct.iter_unpack("<I32s6I", raw[mod_s : mod_s + mod_l]):
                        if cstr(nb) == "sensorDriverData":
                            sdd = data_blob[off : off + sz]
                            break
                else:
                    for h, _, _, _, off, sz, _ in struct.iter_unpack("<Q6I", raw[mod_s : mod_s + mod_l]):
                        if h == V6_SENSOR_DRIVER_HASH:
                            sdd = data_blob[off : off + sz]
                            break

                if sdd is not None:
                    # Auto-locate sensorName, slaveInfo, maxAnalogGain, resolutionInfo, modes, streams, timing, fps, regs
                    name_off = None
                    for off in range(0, 0x40, 4):
                        c, sid = struct.unpack_from("<II", sdd, off)
                        if 4 <= c <= 80 and sid in syms_d and syms_d[sid][1] == c:
                            sb = data_blob[syms_d[sid][0] : syms_d[sid][0] + c]
                            if all(32 <= ch < 127 or ch == 0 for ch in sb) and any(65 <= ch <= 122 for ch in sb):
                                name_off = off
                                break

                    slave_off = None
                    for off in range(0x28, 0x70, 4):
                        sa, at, dt, idr, cid, mask = struct.unpack_from("<6I", sdd, off)
                        if 0x10 <= sa <= 0xFE and sa % 2 == 0 and at in (1, 2) and dt in (1, 2) and mask in (0xFF, 0xFFFF, 0xFFFFFFFF) and cid > 0:
                            slave_off = off
                            break

                    gain_off = None
                    for off in range(0x100, min(len(sdd) - 16, 0x220), 4):
                        g1, g2 = struct.unpack_from("<dd", sdd, off)
                        if math.isfinite(g1) and math.isfinite(g2) and 4.0 <= g1 <= 512.0 and 1.0 <= g2 <= 64.0:
                            gain_off = off
                            break

                    res_ref_off, res_is_pair, res_modes_pair_off, mode_stride, mode_cnt, m0 = None, True, None, None, 0, None
                    for off in range(0x120, min(len(sdd) - 8, 0x200), 4):
                        c, sid = struct.unpack_from("<II", sdd, off)
                        if c == 1 and sid in syms_d and 16 <= syms_d[sid][1] <= 32:
                            rb = data_blob[syms_d[sid][0] : syms_d[sid][0] + syms_d[sid][1]]
                            for roff in range(0, len(rb) - 7, 4):
                                mc, msid = struct.unpack_from("<II", rb, roff)
                                if 2 <= mc <= 128 and msid in syms_d and syms_d[msid][1] % mc == 0:
                                    ms = syms_d[msid][1] // mc
                                    if 300 <= ms <= 600:
                                        res_ref_off, res_is_pair, res_modes_pair_off, mode_stride, mode_cnt = off, True, roff, ms, mc
                                        m0 = data_blob[syms_d[msid][0] : syms_d[msid][0] + ms]
                                        break
                            if m0:
                                break

                    st_ref, st_stride, st_dt_off, st_fmt = None, None, 8, "<7I"
                    t_off, fps_off, lane_off, settle_off = None, None, None, None
                    reg_ref, reg_stride, reg_addr_idx, caps_off = None, None, 6, None
                    if m0:
                        for off in range(0x10, 0x48, 4):
                            c, sid = struct.unpack_from("<II", m0, off)
                            if 1 <= c <= 8 and sid in syms_d and syms_d[sid][1] % c == 0:
                                ss = syms_d[sid][1] // c
                                if 72 <= ss <= 104:
                                    st_ref, st_stride = off, ss
                                    sb0 = data_blob[syms_d[sid][0] : syms_d[sid][0] + ss]
                                    if ss == 89:
                                        st_dt_off, st_fmt = 12, "<B7I"
                                    else:
                                        st_dt_off, st_fmt = 8, "<7I"
                                    break
                        # Find fps (<d) in 0x38..0x78
                        for off in range(0x38, 0x78, 4):
                            val = f64(m0, off)
                            if math.isfinite(val) and 5.0 <= val <= 480.0:
                                fps_off = off
                                break
                        # Find reg_ref (large array of 40/56/60B records)
                        for off in range(0x70, 0xC8, 4):
                            c, sid = struct.unpack_from("<II", m0, off)
                            if 10 <= c <= 5000 and sid in syms_d and syms_d[sid][1] % c == 0:
                                rs = syms_d[sid][1] // c
                                if rs in (40, 56, 60):
                                    reg_ref, reg_stride = off, rs
                                    reg_addr_idx = 7 if rs == 60 else (6 if rs == 56 else 2)
                                    break
                        # Timing <7I is 0x1C bytes before fps_off
                        if fps_off is not None and fps_off >= 0x1C:
                            t_off = fps_off - 0x1C
                            lane_off = fps_off + 0x18 if m0[fps_off + 0x18] in (1, 2, 3, 4) else fps_off + 0x10
                            search_lo = (reg_ref - 0x18) if reg_ref else (fps_off + 0x28)
                            search_hi = (reg_ref - 0x08) if reg_ref else (fps_off + 0x44)
                            for soff in range(max(fps_off + 0x1C, search_lo), search_hi + 1, 4):
                                stt, cph = struct.unpack_from("<II", m0, soff)
                                if 1 <= stt <= 200 and cph in (0, 1):
                                    settle_off = soff
                                    break
                        # Find caps array near 0x100..0x130 by picking the offset with richest cap diversity across modes
                        best_caps = (0, None)
                        m_all = data_blob[syms_d[msid][0] : syms_d[msid][0] + mode_cnt * mode_stride]
                        for off in range(0x100, min(len(m0) - 8, 0x138), 4):
                            seen_vals = set()
                            valid_all = True
                            for mi in range(min(mode_cnt, 32)):
                                mm = m_all[mi * mode_stride : (mi + 1) * mode_stride]
                                c, sid = struct.unpack_from("<II", mm, off)
                                if c == 0:
                                    continue
                                if c <= 8 and sid in syms_d and syms_d[sid][1] == 4 * c:
                                    cb = data_blob[syms_d[sid][0] : syms_d[sid][0] + 4 * c]
                                    vals = struct.unpack(f"<{c}I", cb)
                                    if all(0 <= v <= 64 for v in vals):
                                        seen_vals.update(vals)
                                    else:
                                        valid_all = False
                                        break
                                else:
                                    valid_all = False
                                    break
                            if valid_all and len(seen_vals) > best_caps[0]:
                                best_caps = (len(seen_vals), off)
                        caps_off = best_caps[1]

                    guess = {
                        "crcBytes": 4 if crc32_ok else 8,
                        "modStride": mod_stride,
                        "symStride": sym_stride,
                        "sddNameRefOff": name_off,
                        "sddSlaveInfoOff": slave_off,
                        "sddMaxGainOff": gain_off,
                        "sddResInfoRefOff": res_ref_off,
                        "resInfoIsCountedPair": res_is_pair,
                        "resInfoModesPairOff": res_modes_pair_off,
                        "modeStride": mode_stride,
                        "modeStreamRefOff": st_ref,
                        "streamStride": st_stride,
                        "streamDtOff": st_dt_off,
                        "streamUnpackFmt": st_fmt,
                        "modeTimingOff": t_off,
                        "modeFpsOff": fps_off,
                        "modeLaneOff": lane_off,
                        "modeSettleCphyOff": settle_off,
                        "modeRegRefOff": reg_ref,
                        "regStride": reg_stride,
                        "regAddrU32Index": reg_addr_idx,
                        "modeCapsRefOff": caps_off,
                    }
                    deep_info["detectedModesCount"] = mode_cnt
                    deep_info["layoutGuess"] = guess
                    print("--- DEEP CHROMATIX AUTO-DISCOVERY (layout_guess) ---")
                    print(json.dumps(guess, indent=2))
                    if args.emit_layout:
                        Path(args.emit_layout).write_text(json.dumps(guess, indent=2) + "\n", encoding="utf-8")
                        print(f"LAYOUT_TEMPLATE_WRITTEN: {args.emit_layout}")
            result["deep"] = deep_info
    else:
        strs = [m.decode("ascii", errors="ignore") for m in re.findall(rb"[\x20-\x7e]{6,80}", raw[:65536])][:30]
        parts = sorted({m.group(0).decode("ascii", errors="ignore").upper() for m in SENSOR_PART_RE.finditer(raw)})[:20]
        result.update({
            "kind": "unknown-binary",
            "header256Hex": raw[:256].hex(),
            "sensorParts": parts,
            "sampleStrings": strs,
        })
        print(f"=== PROBE UNKNOWN BINARY: {target.name} ({len(raw)} bytes) ===")
        print(f"Header 64B    : {raw[:64].hex(' ')}")
        print(f"Sensor Parts  : {parts}")
        print(f"Sample Strings: {strs[:12]}")

    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: extract (Deterministic v5/v6 extraction -> draft atlas.json)
# ---------------------------------------------------------------------------
def _infer_lens_role(name: str) -> str:
    low = name.lower()
    if "front" in low:
        return "front"
    if "tele5x" in low or "periscope" in low or "tele4x" in low or "tele10x" in low:
        return "tele5x"
    if "tele3x" in low:
        return "tele3x"
    if "tele2x" in low:
        return "tele2x"
    if "tele" in low:
        return "tele"
    tokens = set(re.split(r"[^a-z0-9]+", low))
    if "ultra" in low or "uw" in tokens:
        return "ultra"
    if "wide" in low or "main" in low:
        return "wide"
    return "other"


def _infer_supplier(name: str, filename: str = "") -> str:
    combined = f"{name} {filename}".lower()
    for sup in (
        "ofilm", "sunny", "semco", "qtech", "truly", "liteon", "luxvisions",
        "cowell", "primax", "partron", "holitech", "chicony", "mcnex", "foxconn",
        "sharp", "aac",
    ):
        if sup in combined:
            return sup
    # Short boundary-sensitive supplier / variant tags (avoid substring collisions like 'std' in 'standard')
    tokens = set(re.split(r"[^a-z0-9]+", combined))
    for short_sup in ("cnc", "std", "lg", "v1", "v2", "sec", "main"):
        if short_sup in tokens:
            return short_sup
    return "unknown"


_OEM_HDR_LINE_RE = re.compile(
    r"(dcg|dag|dxg|lofic|tcg|sensorfusion|dcgcombine|hdr14|raw14|shdr|stagger|dol[23]|insensorzoom|isz)",
    re.IGNORECASE,
)


def _extract_oem_hdr_hints(root: Path) -> tuple[dict[str, str], list[str]]:
    """Collect OEM JSON/XML camera selector configs (by full path, not only filename) and extract
    compact HDR/DCG/LOFIC keyword lines for secondary cross-checking against decoded .bin modes.
    """
    oem_configs: dict[str, str] = {}
    hdr_hits: list[str] = []
    seen_hits: set[str] = set()
    for pat in ("*.json", "*.xml"):
        for fp in sorted(root.rglob(pat)):
            try:
                sz = fp.stat().st_size
            except OSError:
                continue
            if sz > 2_000_000 or sz == 0:
                continue
            rel_low = str(fp.relative_to(root)).lower()
            if not any(k in rel_low for k in ("aisp", "dfx", "camera", "sensor", "sensormode", "config")):
                continue
            txt = fp.read_text(encoding="utf-8", errors="replace")
            oem_configs[fp.name] = f"loaded ({sz} bytes)"
            for raw_line in txt.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                if len(line) <= 180 and _OEM_HDR_LINE_RE.search(line):
                    tag = f"{fp.name}: {line[:130]}"
                    key = re.sub(r"\s+", " ", tag.lower())
                    if key not in seen_hits:
                        seen_hits.add(key)
                        hdr_hits.append(tag)
                        if len(hdr_hits) >= 24:
                            break
                elif len(line) > 180 and _OEM_HDR_LINE_RE.search(line):
                    for m_hit in re.finditer(r'["\']?([A-Za-z0-9_.-]{0,28}(?:DCG|DAG|DXG|LOFIC|TCG|SensorFusion|DCGCombine|RAW14|HDR14|SHDR)[A-Za-z0-9_.-]{0,28})["\']?', line, re.IGNORECASE):
                        tag = f"{fp.name}: {m_hit.group(1)}"
                        key = tag.lower()
                        if key not in seen_hits:
                            seen_hits.add(key)
                            hdr_hits.append(tag)
                            if len(hdr_hits) >= 24:
                                break
                if len(hdr_hits) >= 24:
                    break
    return oem_configs, hdr_hits


def cmd_extract(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"ERROR: directory not found: {root}", file=sys.stderr)
        return 2

    custom_layout = None
    if args.layout:
        custom_layout = json.loads(Path(args.layout).read_text(encoding="utf-8"))

    # Detect if OEM device-specific .bin files coexist with generic Qualcomm QRD / cross-SoC reference-board decoys
    _qrd_decoy_re = re.compile(
        r"(_sm7750|qtech_imx766|qtech_imx858|qtech_s5kjn1|sony_imx888|shinetech_imx688|shinetech_ov32c4c|sunny_s5k33dxx)",
        re.IGNORECASE,
    )
    all_bins = sorted(root.rglob("*.bin"))
    non_tpg_bins = [p for p in all_bins if not ("qti_tpg" in p.name.lower() or re.search(r"[._-]tpg\d*\.bin$", p.name.lower()))]
    has_oem_bins = any(not _qrd_decoy_re.search(p.name) for p in non_tpg_bins)

    modules_out = []
    skipped = []
    for p in all_bins:
        low = p.name.lower()
        if args.only_file and low != args.only_file.lower():
            continue
        if not args.only_file and ("qti_tpg" in low or re.search(r"[._-]tpg\d*\.bin$", low)):
            skipped.append({"file": p.name, "reason": "Synthetic Qualcomm TPG (Test Pattern Generator), not a physical sensor"})
            continue
        if not args.only_file and has_oem_bins and _qrd_decoy_re.search(low):
            skipped.append({"file": p.name, "reason": "Generic Qualcomm QRD / cross-SoC reference-board decoy in vendor.img (OEM modules present)"})
            continue
        info = detect_bin_container(p)
        if not info["container"].startswith("qti-chromatix-"):
            continue
        raw = p.read_bytes()
        try:
            if custom_layout is not None:
                dec = decode_generic_chromatix(raw, custom_layout, strict_crc=True)
            elif info["container"] == "qti-chromatix-v2":
                dec = decode_v2_sensor(CamXv2Binary(raw, strict_crc=True))
            elif info["container"] == "qti-chromatix-v3":
                dec = decode_v3_sensor(CamXv3Binary(raw, strict_crc=True))
            elif info["container"] == "qti-chromatix-v5" and not args.disable_v5:
                dec = decode_v5_sensor(CamXv5Binary(raw, strict_crc=True))
            elif info["container"] == "qti-chromatix-v6":
                dec = decode_v6_sensor(CamXv6Binary(raw, strict_crc=True))
            else:
                skipped.append({"file": p.name, "reason": f"Unsupported container {info['container']} (use Card 3)"})
                continue
        except Exception as exc:
            skipped.append({"file": p.name, "reason": f"Decode error: {exc}"})
            continue

        total_regs = sum(int(m.get("regCount", 0)) for m in dec["modes"])
        is_companion_isp = len(dec["modes"]) > 0 and total_regs == 0
        if is_companion_isp:
            isz_info = {"fullSensorWidthPx": 0, "isz2xModes": [], "isz4xModes": [], "iszOtherModes": []}
            for m in dec["modes"]:
                m["autoHint"] = "COMPANION_ISP_CHANNEL"
                m["autoHintReason"] = "0 I2C register writes across all modes — external companion ISP CSI virtual channel, not a physical CMOS sensor"
                m["hdrCategory"] = "COMPANION_ISP_CHANNEL"
                m["evidenceNote"] = "Companion ISP CSI virtual channel (0 I2C sensor register writes across all modes; not a physical CMOS lens)."
            diffs = []
        else:
            isz_info = _annotate_module_isz(dec["modes"])
            diffs = _compute_cross_mode_diffs(dec["modes"])
        if not args.keep_all_regs:
            for m in dec["modes"]:
                m.pop("_allRegs", None)

        sname = dec["slaveInfo"]["sensorName"]
        # Try matching sibling .so: 1) exact module stem, 2) com.qti.sensor.<sensorName>.so, 3) supplier-stripped stem
        so_info = None
        base_stem = p.name.replace("com.qti.sensormodule.", "com.qti.sensor.").replace(".bin", ".so")
        so_cands = [base_stem]
        if sname:
            so_cands.append(f"com.qti.sensor.{sname.lower()}.so")
            sname_base = re.sub(r"_(cnc|std|sunny|ofilm|qtech|semco|truly|liteon|aac|luxvisions)$", "", sname.lower())
            if sname_base != sname.lower():
                so_cands.append(f"com.qti.sensor.{sname_base}.so")
        for pat_so in so_cands:
            for cand_so in root.rglob("*"):
                if cand_so.is_file() and cand_so.name.lower() == pat_so.lower():
                    so_info = inspect_elf64_quick(cand_so)
                    break
            if so_info is not None:
                break

        modules_out.append({
            "moduleFile": p.name,
            "lensRole": "other" if is_companion_isp else _infer_lens_role(f"{sname} {p.name}"),
            "supplier": _infer_supplier(sname, p.name),
            "isCompanionIsp": is_companion_isp,
            "container": dec["header"]["container"],
            "header": dec["header"],
            "slaveInfo": dec["slaveInfo"],
            "exposureControlInfo": dec["exposureControlInfo"],
            "iszSummary": isz_info,
            "modeCount": len(dec["modes"]),
            "modes": dec["modes"],
            "crossModeHdrDiffs": diffs,
            "siblingSensorLib": so_info,
        })

    # Also decode any MediaTek Dimensity imgsensor*.ko kernel modules (ELF64 ET_REL subdrv)
    for kp in sorted(root.rglob("imgsensor*.ko")):
        if args.only_file and kp.name.lower() != args.only_file.lower():
            continue
        if _detect_mtk_imgsensor_ko(kp) is None:
            continue
        try:
            mtk_decs = decode_mtk_imgsensor_ko(kp)
        except Exception as exc:
            skipped.append({"file": kp.name, "reason": f"MTK imgsensor.ko decode error: {exc}"})
            continue
        for dec in mtk_decs:
            isz_info = _annotate_module_isz(dec["modes"])
            diffs = _compute_cross_mode_diffs(dec["modes"])
            if not args.keep_all_regs:
                for m in dec["modes"]:
                    m.pop("_allRegs", None)
            sname = dec["slaveInfo"]["sensorName"]
            modules_out.append({
                "moduleFile": f"{kp.name}:{sname}",
                "lensRole": _infer_lens_role(sname),
                "supplier": _infer_supplier(sname, kp.name),
                "isCompanionIsp": False,
                "container": "mtk-imgsensor-ko",
                "header": dec["header"],
                "slaveInfo": dec["slaveInfo"],
                "exposureControlInfo": dec["exposureControlInfo"],
                "iszSummary": isz_info,
                "modeCount": len(dec["modes"]),
                "modes": dec["modes"],
                "crossModeHdrDiffs": diffs,
                "siblingSensorLib": None,
            })

    # Collect OEM JSON/XML config hints & compact HDR/DCG cross-check lines (secondary check only!)
    oem_configs, oem_hdr_hits = _extract_oem_hdr_hints(root)

    atlas = {
        "schemaVersion": "ocs_atlas_v1",
        "device": {
            "brand": args.brand or "UNKNOWN",
            "model": args.model or root.parent.name,
            "codename": args.codename or "UNKNOWN",
            "soc": args.soc or "UNKNOWN",
            "osStack": args.os_stack or "Android / Qualcomm CamX",
            "referenceIso1xDefault": args.iso1x,
        },
        "summary": {
            "decodedModules": len(modules_out),
            "skippedModules": len(skipped),
            "totalModes": sum(m["modeCount"] for m in modules_out),
        },
        "skipped": skipped,
        "modules": modules_out,
        "oemConfigHints": oem_configs,
        "oemHdrHints": oem_hdr_hits,
        "analysisNotes": {
            "phenomenonAndBaseline": "NEEDS_AI_REVIEW",
            "anchorsAndDeduction": "NEEDS_AI_REVIEW",
            "ruledOutAndPitfalls": "NEEDS_AI_REVIEW",
            "hardwareLimits": "NEEDS_AI_REVIEW",
            "verificationLoop": "NEEDS_AI_REVIEW",
            "completedItems": [],
            "uncompletedItems": ["Live device RAW/I2C verification on physical hardware"],
        },
    }

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(atlas, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"=== OCS_ATLAS EXTRACT COMPLETE ===")
    print(f"Output         : {out_path.name}")
    print(f"Decoded Modules: {len(modules_out)} | Total Modes: {atlas['summary']['totalModes']} | Skipped: {len(skipped)}")
    for mod in modules_out:
        si = mod["slaveInfo"]
        ec = mod["exposureControlInfo"]
        hdr_counts = Counter(m["autoHint"] for m in mod["modes"])
        print(f"  - {mod['lensRole']:5s} [{mod['supplier']:6s}] {si['sensorName']} ({si['sensorId']}@{si['sensorIdReg']}) "
              f"maxAG={ec['maxAnalogGain']}x modes={mod['modeCount']} hints={dict(hdr_counts)}")
    if skipped:
        for sk in skipped:
            print(f"  SKIPPED: {sk['file']} -> {sk['reason']}")

    # Hard 3-round circuit breaker tracking when using --layout in Card 3
    if args.breaker_state:
        bp = Path(args.breaker_state)
        st = json.loads(bp.read_text(encoding="utf-8")) if bp.is_file() else {"failedRounds": 0}
        if not modules_out:
            st["failedRounds"] = int(st.get("failedRounds", 0)) + 1
            bp.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")
            print(f"BREAKER_FAILED_ROUNDS={st['failedRounds']}/3")
            if st["failedRounds"] >= 3:
                print("CIRCUIT_BREAKER_TRIPPED: STOP NOW and run `ocs_atlas.py handoff`!")
    return 0 if modules_out else 1


# ---------------------------------------------------------------------------
# Subcommand 4: sanity (Hard Physics & Anti-Hallucination Gate)
# ---------------------------------------------------------------------------
def cmd_sanity(args: argparse.Namespace) -> int:
    p = Path(args.file).resolve()
    if not p.is_file():
        print(f"ERROR: file not found: {p}", file=sys.stderr)
        return 2
    data = json.loads(p.read_text(encoding="utf-8"))
    errors: list[str] = []
    warnings: list[str] = []

    modules = data.get("modules", [])
    if not isinstance(modules, list) or not modules:
        errors.append("Root `modules` list is empty.")

    total_modes = 0
    for mod in modules:
        si_mod = mod.get("slaveInfo", {})
        mname = si_mod.get("sensorName", mod.get("moduleFile", "unknown"))
        _m_probe = f"{mname} {mod.get('moduleFile', '')}".lower()
        _id_reg = str(si_mod.get("sensorIdReg", "")).upper()
        if any(k in _m_probe for k in ("s5k", "gn2", "gn1", "gn8", "hp9", "hpe", "hp2", "hp3", "hp5", "jn1", "jn5", "hm", "3t2", "3p9", "3k1", "3l6", "gd2")):
            cmos_vendor = "Samsung"
        elif any(k in _m_probe for k in ("imx", "lyt")):
            cmos_vendor = "Sony"
        elif any(k in _m_probe for k in ("ovx", "ov50", "ov48", "ov64", "ov32", "ov13", "ov08", "ov16", "ov20", "ov")):
            cmos_vendor = "OmniVision"
        elif any(k in _m_probe for k in ("stx", "sc5", "sc13", "sc8", "smartsens")) or _id_reg == "0x3107":
            cmos_vendor = "SmartSens"
        elif _id_reg == "0x0016":
            cmos_vendor = "Sony"
        elif _id_reg == "0x300A":
            cmos_vendor = "OmniVision"
        else:
            cmos_vendor = "Unknown"
        _foreign_regs_map = {
            "Samsung": ("0x3170", "0x3171", "0x3172", "0x3180", "0x3181", "0x3182", "0x320B", "0x321C", "0x3823", "0x5002", "0x6A03"),
            "Sony": ("0x3823", "0x5002", "0x6A03", "0x0B30", "0x021E", "0x0262", "0x0722"),
            "OmniVision": ("0x3170", "0x3172", "0x3180", "0x3182", "0x320B", "0x321C", "0x0B30", "0x021E", "0x0722"),
            "SmartSens": ("0x3170", "0x3172", "0x3180", "0x3182", "0x3823", "0x5002", "0x6A03", "0x0B30", "0x021E"),
        }
        ec = mod.get("exposureControlInfo", {})
        g_ag = ec.get("maxAnalogGain")
        if not (isinstance(g_ag, (int, float)) and math.isfinite(g_ag) and 1.0 <= g_ag <= 4096.0):
            errors.append(f"PHYSICS_GLOBAL_GAIN: {mname} invalid maxAnalogGain={g_ag!r}")
        modes = mod.get("modes", [])
        if not modes:
            errors.append(f"{mname}: decoded 0 modes")
            continue
        for m in modes:
            total_modes += 1
            mid = f"{mname}/{m.get('modeId', '?')}"
            w, h = m.get("width", 0), m.get("height", 0)
            fps = m.get("fps", 0)
            llp, fll = m.get("llp", 0), m.get("fll", 0)
            op_clk = m.get("opClkHz", 0)
            bits = m.get("bitWidth", 0)
            img_cnt = m.get("imageStreamCount", 1)

            # 1. Physics sanity
            if not (isinstance(w, int) and isinstance(h, int) and 64 <= w <= 32768 and 64 <= h <= 32768 and w % 2 == 0 and h % 2 == 0):
                errors.append(f"PHYSICS_GEOM: {mid} invalid width/height ({w}x{h})")
            if not (isinstance(fps, (int, float)) and 0.1 <= fps <= 2000.0):
                errors.append(f"PHYSICS_FPS: {mid} invalid fps={fps}")
            if not (isinstance(llp, int) and llp > 0 and isinstance(fll, int) and fll > 0):
                errors.append(f"PHYSICS_TIMING: {mid} invalid LLP={llp} FLL={fll}")
            else:
                vt = llp * fll * fps
                if not (5_000_000 <= vt <= 5_000_000_000):
                    errors.append(f"PHYSICS_VTCLK: {mid} derived VT_clk={vt:.0f} Hz outside [5MHz, 5GHz]")
            if not (isinstance(op_clk, (int, float)) and 1_000_000 <= op_clk <= 10_000_000_000):
                errors.append(f"PHYSICS_OPCLK: {mid} invalid opClkHz={op_clk}")
            if bits not in (8, 10, 12, 14, 16):
                errors.append(f"PHYSICS_BITS: {mid} invalid bitWidth={bits}")
            ag_min = m.get("analogGainMin", 1.0)
            ag_max = m.get("analogGainMax", 1.0)
            if not (isinstance(ag_min, (int, float)) and ag_min >= 1.0):
                errors.append(f"PHYSICS_MIN_GAIN: {mid} analogGainMin={ag_min!r} (<1.0x is impossible on CMOS PGA; check if ADCReadoutTime was misread)")
            if not (isinstance(ag_max, (int, float)) and ag_max >= ag_min):
                errors.append(f"PHYSICS_MAX_GAIN: {mid} analogGainMax={ag_max!r} < analogGainMin={ag_min!r}")

            # 2. Anti-hallucination semantic rules
            cat = m.get("hdrCategory")
            if cat not in VALID_HDR_CATEGORIES:
                errors.append(f"SEMANTIC_CATEGORY: {mid} invalid hdrCategory={cat!r}")
            if cat == "SINGLE_STREAM" and img_cnt >= 2:
                errors.append(
                    f"ANTI_HALLUCINATION_MULTI_STREAM: {mid} has {img_cnt} image streams — "
                    f"cannot be labeled SINGLE_STREAM! Check SPLIT_DXG_2X10B or STAGGER2_DOL2."
                )
            if cat in ("ON_CHIP_DCG14", "ON_CHIP_DCG12", "ON_CHIP_DCG16"):
                if img_cnt >= 2 and bits <= 12:
                    errors.append(
                        f"ANTI_HALLUCINATION_DCG: {mid} has {img_cnt}x RAW{bits} split streams — "
                        f"FORBIDDEN to label {cat}! Use SPLIT_DXG_2X10B / SPLIT_DXG_2X12B or STAGGER2_DOL2."
                    )
                if cat == "ON_CHIP_DCG14" and bits < 14:
                    errors.append(f"ANTI_HALLUCINATION_DCG14: {mid} labeled ON_CHIP_DCG14 but bitWidth={bits} (<14)")
                if cat == "ON_CHIP_DCG12" and bits < 12:
                    errors.append(f"ANTI_HALLUCINATION_DCG12: {mid} labeled ON_CHIP_DCG12 but bitWidth={bits} (<12)")
                if args.strict_final:
                    note_l = str(m.get("evidenceNote", "")).lower()
                    has_reg = bool(re.search(r"0x[0-9a-f]{3,4}|reg|寄存器|5002|3823|3506|3e0|0702|0112", note_l))
                    has_drv_or_kb = any(k in note_l for k in (".so", "callback", "combine", "dcgcombine", "dxg", "dsg", "cit", "kb", "跨代", "规格", "datasheet", "spec", "同品牌"))
                    if not (has_reg and has_drv_or_kb):
                        errors.append(
                            f"DCG_EVIDENCE_TOO_WEAK: {mid} labeled {cat} without BOTH register evidence AND .so/KB/vendor-spec cross-check in evidenceNote "
                            f"(12/14-bit single stream alone is NOT proof of DCG!)"
                        )
            if cat in ("LOFIC", "TCG_LOFIC", "DCG_LOFIC"):
                note = str(m.get("evidenceNote", "")).lower()
                if "lofic" not in note and "third" not in note and "三路" not in note:
                    errors.append(f"ANTI_HALLUCINATION_LOFIC: {mid} labeled {cat} without explicit LOFIC/3rd-gain evidence in evidenceNote")

            # 3. Reference ISO math check + manual range floor guard
            iso1x = m.get("referenceIso1x")
            if iso1x is not None:
                if not (isinstance(iso1x, (int, float)) and 10 <= iso1x <= 400):
                    errors.append(f"ISO_1X_RANGE: {mid} referenceIso1x={iso1x} looks implausible")
                iso_rng = str(m.get("referenceIsoRange") or "")
                m_lo = re.search(r"ISO\s*(\d+(?:\.\d+)?)", iso_rng, re.IGNORECASE)
                if m_lo and float(m_lo.group(1)) < float(iso1x) * 0.95:
                    errors.append(
                        f"ISO_FLOOR_VIOLATION: {mid} referenceIsoRange={iso_rng!r} starts below 1x base ISO {iso1x} "
                        f"(check if ADCReadoutTime <1.0 was misread as minAnalogGain!)"
                    )

            # 4. Missed On-Chip DCG12/14 warning (catches OV, Sony & Samsung single-stream RAW12/14 with DCG regs left as SINGLE_STREAM)
            if cat == "SINGLE_STREAM" and img_cnt == 1 and bits >= 12:
                wr = m.get("watchlistRegs", {})
                if bits >= 14 and wr.get("0x3823") == "0x06" and wr.get("0x5002") in ("0x41", "0x71", "0x75"):
                    warnings.append(
                        f"POTENTIAL_MISSED_ON_CHIP_DCG: {mid} is 1x RAW{bits} with OV 0x3823=0x06 & 0x5002={wr.get('0x5002')} "
                        f"but labeled SINGLE_STREAM — double-check against Card 4 Table 2.2!"
                    )
                if wr.get("0x0112") in ("0x0E", "0x0E0E", "0x0C", "0x0C0C") and wr.get("0x3170") == "0x01" and wr.get("0x3171") == "0x00" and "0x3172" in wr:
                    warnings.append(
                        f"POTENTIAL_MISSED_ON_CHIP_DCG: {mid} is 1x RAW{bits} with Sony DCG triplet 0x3170=0x01 0x3171=0x00 0x3172={wr.get('0x3172')} "
                        f"but labeled SINGLE_STREAM — check if identical to DCGCombine mode (e.g. LYT-900 M04/M12/M24)!"
                    )
                if wr.get("0x0112") in ("0x0E", "0x0E0E", "0x0C", "0x0C0C") and wr.get("0x3180") == "0x01" and wr.get("0x3181") == "0x00" and "0x3182" in wr:
                    warnings.append(
                        f"POTENTIAL_MISSED_ON_CHIP_DCG: {mid} is 1x RAW{bits} with Sony +0x10 shifted DCG triplet 0x3180=0x01 0x3181=0x00 0x3182={wr.get('0x3182')} "
                        f"but labeled SINGLE_STREAM — check LYT-818/LYT-808 on-chip DCG14/12!"
                    )
                if cmos_vendor == "Samsung" and (wr.get("0x0B30") in ("0x010F", "0x10F", "0x0100", "0x0101", "0x100", "0x101") or wr.get("0x021E") in ("0x0500", "0x500")):
                    warnings.append(
                        f"POTENTIAL_MISSED_ON_CHIP_DCG: {mid} is Samsung 1x RAW{bits} with 0x021E={wr.get('0x021E','-')} / 0x0B30={wr.get('0x0B30','-')} "
                        f"but labeled SINGLE_STREAM — check Samsung Smart-ISO Pro / iDCG12/14 (e.g. S5KGN2 M05/06/17, S5KHP9 M12/23)!"
                    )

            if args.strict_final:
                if m.get("reviewStatus") != "REVIEWED":
                    errors.append(f"UNREVIEWED: {mid} reviewStatus={m.get('reviewStatus')!r} (must be 'REVIEWED')")
                note_raw = str(m.get("evidenceNote", "")).strip()
                if not note_raw:
                    errors.append(f"MISSING_EVIDENCE: {mid} empty evidenceNote")
                # Hard Gate: NEVER judge one CMOS vendor's sensor using ANOTHER CMOS vendor's private registers!
                if cmos_vendor in _foreign_regs_map:
                    bad_hits = [r for r in _foreign_regs_map[cmos_vendor] if re.search(rf"\b{r}\b", note_raw, re.IGNORECASE)]
                    if bad_hits:
                        errors.append(
                            f"CROSS_CMOS_VENDOR_CONTAMINATION: {mid} is a {cmos_vendor} CMOS sensor, but evidenceNote cites "
                            f"foreign-vendor register(s) {bad_hits}! Cross-phone comparison is encouraged ONLY within the SAME CMOS vendor "
                            f"(never use Sony 0x3172/3182 to judge Samsung S5K*, or OV 0x3823/5002 to judge Sony/Samsung!)."
                        )
                # Anti-laziness gate 1: multi-stream physical sensor modes MUST cite concrete register hex (not default auto-hint boilerplate!)
                if img_cnt >= 2 and not (cat == "COMPANION_ISP_CHANNEL" and int(m.get("regCount", 0)) == 0):
                    is_boilerplate = note_raw.startswith("Multi-stream (") or "candidate SHDR/Stagger/DOL" in note_raw
                    has_hex_reg = bool(re.search(r"0x[0-9a-fA-F]{3,4}", note_raw))
                    if is_boilerplate or not has_hex_reg:
                        errors.append(
                            f"ANTI_LAZINESS_MULTISTREAM: {mid} ({img_cnt}x RAW{bits}) must override evidenceNote with "
                            f"actual hex register proof (e.g. 0x3823 / 0x3170 / 0x0224 CIT vs AG split) distinguishing DOL/Stagger vs Split-DXG!"
                        )
                # Anti-laziness gate 2: physical 1x RAW12/14/16 modes dismissed as SINGLE_STREAM MUST prove acquittal with concrete hex diff!
                if img_cnt == 1 and bits >= 12 and int(m.get("regCount", 0)) > 0 and cat == "SINGLE_STREAM":
                    is_boilerplate = (
                        note_raw.startswith("Single ")
                        or "verify registers before claiming DCG" in note_raw
                        or "Standard single-stream" in note_raw
                    )
                    has_hex_reg = bool(re.search(r"0x[0-9a-fA-F]{3,4}", note_raw))
                    if is_boilerplate or not has_hex_reg:
                        errors.append(
                            f"ANTI_LAZINESS_RAW12_14: {mid} (1x RAW{bits}) cannot be lazily dismissed as SINGLE_STREAM — "
                            f"check RAW12/14 DETECTIVE diff & OEM/SO DCG hits and cite concrete hex register proof in evidenceNote!"
                        )
                # Anti-laziness gate 4: full-resolution 1x1 >=6000px single-stream modes should be QUAD_REMOSAIC, not SINGLE_STREAM!
                if img_cnt == 1 and str(m.get("binning", "")) == "1x1" and w >= 6000 and cat == "SINGLE_STREAM":
                    errors.append(
                        f"FULLRES_QUAD_MISLABELED_SINGLE: {mid} ({w}x{h} 1x1) is a full-resolution/8K Remosaic mode — "
                        f"classify as QUAD_REMOSAIC (not SINGLE_STREAM), and keep linear/non-DCG hex proof in evidenceNote!"
                    )
                if cat in ("ON_CHIP_DCG14", "ON_CHIP_DCG12", "ON_CHIP_DCG16", "SPLIT_DXG_2X10B", "SPLIT_DXG_2X12B"):
                    wr_d = m.get("watchlistRegs") or {}
                    has_sony_ratio = (wr_d.get("0x3170") == "0x01" and "0x3172" in wr_d) or (wr_d.get("0x3180") == "0x01" and "0x3182" in wr_d)
                    has_explicit_ratio = bool(m.get("dcgRatio") or m.get("dcgRatios"))
                    has_note_ratio = bool(re.search(r"(ratio|lcg|hcg|dcghdrratio|dcg1_|比率|动态比率|\b[248]x\b|\b1[026]x\b)", note_raw, re.I))
                    if not (has_sony_ratio or has_explicit_ratio or has_note_ratio):
                        errors.append(
                            f"DCG_GAIN_ISO_AUDIT: {mid} ({cat}) lacks DCG ratio / LCG-HCG split verification — "
                            f"check 0x3172/0x3182, sibling .so (DCGHDRRatio/MaxRealGain), and OEM config (DCG1_4/DCG1_16), "
                            f"then set dcgRatio/dcgRatios or document LCG=HCG/ratio in evidenceNote!"
                        )

    if args.strict_final:
        # Check that if Chinese lens labels (lensMetadata) are used, NO physical lens was accidentally omitted (e.g. tele5x key typo)
        phys_mods = [m for m in modules if not m.get("isCompanionIsp") and m.get("lensRole") != "other"]
        if any(m.get("labelZh") for m in phys_mods):
            for mod in phys_mods:
                if not str(mod.get("labelZh") or "").strip():
                    errors.append(
                        f"LENS_LABEL_MISSING: {mod.get('moduleFile')} (lensRole='{mod.get('lensRole')}') is missing labelZh in lensMetadata — "
                        f"add a matching key (e.g. '{mod.get('lensRole')}') with labelZh/labelEn/equivFocalMm in review.json!"
                    )
        # Check for duplicate unmerged twin suppliers sharing identical (sensorName, lensRole, supplier)
        seen_sup: dict[tuple[str, str, str], str] = {}
        for mod in modules:
            if mod.get("isCompanionIsp") or mod.get("lensRole") == "other":
                continue
            key = (
                str(mod.get("slaveInfo", {}).get("sensorName", "")).lower(),
                str(mod.get("lensRole", "")).lower(),
                str(mod.get("supplier", "")).lower(),
            )
            mf = str(mod.get("moduleFile", ""))
            if key in seen_sup and seen_sup[key] != mf:
                errors.append(
                    f"DUPLICATE_UNMERGED_SUPPLIER: {mf} and {seen_sup[key]} share identical sensor/role/supplier={key} — "
                    f"set distinct supplier tags (e.g. std vs cnc / sunny vs ofilm) so ocs_render can merge or label twin suppliers cleanly!"
                )
            else:
                seen_sup[key] = mf
        dev = data.get("device", {})
        for k in ("brand", "model", "soc"):
            if not dev.get(k) or str(dev.get(k)).upper() == "UNKNOWN":
                errors.append(f"DEVICE_META: device.{k} is missing or UNKNOWN")
        notes = data.get("analysisNotes", {})
        for k in ("phenomenonAndBaseline", "anchorsAndDeduction", "ruledOutAndPitfalls", "hardwareLimits", "verificationLoop"):
            val = str(notes.get(k, ""))
            if not val.strip() or "NEEDS_AI_REVIEW" in val or len(val.strip()) < 40:
                errors.append(f"THOUGHT_CHAIN_INCOMPLETE: analysisNotes.{k} must be filled (>=40 chars)")
        combined_notes = str(notes.get("anchorsAndDeduction", "")) + " " + str(notes.get("ruledOutAndPitfalls", ""))
        if not re.search(r"0x[0-9a-fA-F]{3,4}", combined_notes):
            errors.append("ANTI_LAZINESS_KB_CROSSCHECK: analysisNotes must cite concrete hex register addresses from static diff & BABY_QUICK_INDEX.md cross-check")

    verdict = "PASS" if not errors else "FAIL"
    print(f"[ocs_atlas sanity] modules={len(modules)} modes={total_modes} errors={len(errors)} warnings={len(warnings)} VERDICT={verdict}")
    for e in errors[:40]:
        print(f"  FAIL: {e}")
    if len(errors) > 40:
        print(f"  ... ({len(errors) - 40} more errors)")
    for w in warnings[:20]:
        print(f"  WARN: {w}")
    return 0 if not errors else 1


# ---------------------------------------------------------------------------
# Subcommand 5: handoff (3-Round Circuit-Breaker Bundle Exporter)
# ---------------------------------------------------------------------------
def cmd_handoff(args: argparse.Namespace) -> int:
    root = Path(args.dir).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    probes = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        low = p.name.lower()
        if low.endswith(".bin") or (low.endswith(".so") and ("sensor" in low or "camera" in low or "camx" in low)):
            raw = p.read_bytes()
            entry: dict[str, Any] = {
                "file": p.name,
                "relPath": p.relative_to(root).as_posix(),
                "size": len(raw),
                "sha256": sha256(raw).hexdigest(),
                "header256Hex": raw[:256].hex(),
            }
            if raw.startswith(b"\x7fELF"):
                entry["elf"] = inspect_elf64_quick(p)
            else:
                entry["container"] = detect_bin_container(p)
            probes.append(entry)

    attempts = None
    if args.attempts and Path(args.attempts).is_file():
        attempts = Path(args.attempts).read_text(encoding="utf-8", errors="replace")

    (out_dir / "handoff_probe.json").write_text(json.dumps(probes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# OpenCamSilicon Unknown-Format Handoff Bundle",
        "",
        "Generated by `ocs_atlas.py handoff` (3-Round Circuit Breaker).",
        "",
        f"- Source folder name: `{root.name}`",
        f"- Files fingerprinted: `{len(probes)}` (ZERO OEM binaries copied; metadata & 256B headers only)",
        "",
        "## Fingerprinted Files",
        "",
        "| File | Size | Container / Type | SHA-256 (prefix) |",
        "|---|---:|---|---|",
    ]
    for pr in probes:
        ctype = "ELF64" if "elf" in pr else pr.get("container", {}).get("container", "unknown")
        md.append(f"| `{pr['file']}` | {pr['size']} | `{ctype}` | `{pr['sha256'][:16]}` |")

    md.extend([
        "",
        "## Failed Attempts / Hypotheses (Max 3 Rounds)",
        "",
        attempts.strip() if attempts else "_No attempts log supplied via `--attempts`._",
        "",
        "## Next Step for Senior Model (Gemini / Astra)",
        "",
        "1. Inspect `handoff_probe.json` headers and ELF symbols.",
        "2. Derive the exact container/struct offsets from the target firmware's HAL `.so` or bin diff.",
        "3. Add a new deterministic parser class into `ocs_atlas.py` so future devices on this SoC use Card 2.",
    ])
    (out_dir / "HANDOFF_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"HANDOFF_BUNDLE_READY: {out_dir} ({len(probes)} files fingerprinted)")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 6: summary (Compact <=120-line digest for small-context AI models)
# ---------------------------------------------------------------------------
def cmd_summary(args: argparse.Namespace) -> int:
    p = Path(args.file).resolve()
    if not p.is_file():
        print(f"ERROR: file not found: {p}", file=sys.stderr)
        return 2
    data = json.loads(p.read_text(encoding="utf-8"))
    dev = data.get("device", {})
    lines = [
        f"# COMPACT SUMMARY: {dev.get('brand')} {dev.get('model')} ({dev.get('codename')}) | SoC={dev.get('soc')}",
        f"Modules={data['summary']['decodedModules']} | TotalModes={data['summary']['totalModes']} | OEMConfigs={list(data.get('oemConfigHints', {}).keys())}",
    ]
    # Automatic dual-supplier parity check across all 14 canonical columns
    by_role_id: dict[str, list[dict[str, Any]]] = {}
    for mod in data.get("modules", []):
        rk = f"{mod.get('lensRole')}:{mod.get('slaveInfo', {}).get('sensorId')}"
        by_role_id.setdefault(rk, []).append(mod)
    for rk, grp in by_role_id.items():
        if len(grp) >= 2:
            a, b = grp[0], grp[1]
            ma, mb = a.get("modes", []), b.get("modes", [])
            diffs_p = []
            if len(ma) != len(mb):
                diffs_p.append(f"modeCount {len(ma)} vs {len(mb)}")
            else:
                for x, y in zip(ma, mb):
                    for fld in ("width", "height", "fps", "llp", "fll", "opClkHz", "primaryStreamStr", "shortStreamStr", "pdafStreamStr", "metaStreamStr", "analogGainMax", "watchlistRegs"):
                        if x.get(fld) != y.get(fld):
                            diffs_p.append(f"{x['modeId']}.{fld} ({x.get(fld)} vs {y.get(fld)})")
                            break
            if not diffs_p:
                lines.append(f"SUPPLIER_PARITY [{rk}]: {a['supplier']} == {b['supplier']} (100% identical across all {len(ma)} modes)")
            else:
                lines.append(f"SUPPLIER_PARITY [{rk}]: {a['supplier']} != {b['supplier']} — DIFFS: {'; '.join(diffs_p[:4])} (DO NOT claim 100% identical!)")
    for mod in data.get("modules", []):
        si = mod["slaveInfo"]
        ec = mod["exposureControlInfo"]
        lines.append(f"\n## [{mod['lensRole']}/{mod['supplier']}] {si['sensorName']} ({si['sensorId']}@{si['sensorIdReg']}) maxAG={ec['maxAnalogGain']}x modes={mod['modeCount']}")
        if mod.get("isCompanionIsp") or (mod.get("modes") and sum(int(x.get("regCount", 0)) for x in mod["modes"]) == 0):
            lines.append("  COMPANION_ISP_DETECTED: 0 I2C register writes across ALL modes — external companion ISP CSI virtual channel (NOT a physical CMOS lens!).")
        else:
            isz_sum = mod.get("iszSummary") or _annotate_module_isz(mod["modes"])
            if isz_sum.get("isz2xModes") or isz_sum.get("isz4xModes"):
                lines.append(
                    f"  ISZ Optical Zoom (FullW={isz_sum['fullSensorWidthPx']} / (W*binX)): "
                    f"2x={isz_sum['isz2xModes'] or '-'} | 4x={isz_sum['isz4xModes'] or '-'}"
                )
            # Per-mode Gain & DCG/ISZ ISO Audit (0-token trap detector!)
            g_global = float(ec.get("maxAnalogGain") or 0.0)
            q_ags = sorted({float(x.get("analogGainMax") or 0) for x in mod["modes"] if x.get("autoHint") == "QUAD_REMOSAIC" or x.get("hdrCategory") == "QUAD_REMOSAIC"})
            isz2_ags = sorted({float(x.get("analogGainMax") or 0) for x in mod["modes"] if x["modeId"] in set(isz_sum.get("isz2xModes") or [])})
            isz4_ags = sorted({float(x.get("analogGainMax") or 0) for x in mod["modes"] if x["modeId"] in set(isz_sum.get("isz4xModes") or [])})
            dcg_modes = [x for x in mod["modes"] if x.get("bitWidth", 10) >= 12 or x.get("autoHint") in ("ON_CHIP_DCG14", "ON_CHIP_DCG12", "SPLIT_DXG_2X10B", "SPLIT_DXG_2X12B") or x.get("hdrCategory") in ("ON_CHIP_DCG14", "ON_CHIP_DCG12", "SPLIT_DXG_2X10B", "SPLIT_DXG_2X12B")]
            dcg_ags = sorted({float(x.get("analogGainMax") or 0) for x in dcg_modes})
            audit_parts = [f"globalMaxAG={g_global:g}x"]
            if q_ags:
                audit_parts.append(f"Quad={','.join(f'{v:g}x' for v in q_ags)}")
            if isz2_ags:
                audit_parts.append(f"2x_ISZ={','.join(f'{v:g}x' for v in isz2_ags)}")
            if isz4_ags:
                audit_parts.append(f"4x_ISZ={','.join(f'{v:g}x' for v in isz4_ags)}")
            if dcg_ags:
                audit_parts.append(f"DCG/RAW12+_HCG={','.join(f'{v:g}x' for v in dcg_ags)}")
            lines.append("  GAIN_AUDIT: " + " | ".join(audit_parts))
            all_ags = {float(x.get("analogGainMax") or 0) for x in mod["modes"]}
            if (q_ags or isz2_ags or isz4_ags) and len(all_ags) == 1 and g_global >= 64.0:
                lines.append(
                    f"  FLAT_GAIN_SUSPECT: All Quad/ISZ modes equal global maxAG ({g_global:g}x) — "
                    f"check per-mode maxAnalogGain offset in .bin AND sibling .so (UpdateMaxAnalogGain / MaxRealGain)!"
                )
            # Check static Sony DCG ratio registers to remind LCG = HCG / R
            sony_ratios = sorted({
                int(str(x["watchlistRegs"][rk]).split(",")[0], 16)
                for x in mod["modes"]
                for ek, rk in (("0x3170", "0x3172"), ("0x3180", "0x3182"))
                if x.get("watchlistRegs", {}).get(ek) == "0x01" and rk in x.get("watchlistRegs", {})
            })
            if sony_ratios and g_global > 0:
                r0 = sony_ratios[0]
                if r0 >= 2:
                    lines.append(f"  DCG_RATIO_DETECTED: static reg ratio={r0}x -> LCG_max={g_global/r0:g}x / HCG={r0}..{g_global:g}x (do NOT report raw 1..{g_global:g}x as full-DCG ISO!)")
        so = mod.get("siblingSensorLib")
        if so and so.get("hdrStrings"):
            lines.append(f"  .so HDR strings: {so['hdrStrings'][:6]}")
        if so and so.get("gainRatioStrings"):
            lines.append(f"  .so Gain/DCG strings: {so['gainRatioStrings'][:6]}")
        lines.append("  | Mode | Geom | Bin | Bit/DT | IMG | FPS | AG | Caps | AutoHint | KeyWatchRegs |")
        lines.append("  |---|---|---|---|---:|---:|---|---|---|---|")
        for m in mod["modes"]:
            is_interesting = (
                args.all
                or m["imageStreamCount"] >= 2
                or m["bitWidth"] >= 12
                or m["autoHint"] != "SINGLE_STREAM"
                or m["resIndex"] in (0, 1)
            )
            if not is_interesting:
                continue
            wkeys = ["0x3823", "0x3506", "0x350D", "0x5000", "0x5002", "0x6A03", "0x0112", "0x3144", "0x3170", "0x3171", "0x3172", "0x3180", "0x3181", "0x3182", "0x3190", "0x31A4", "0x320B", "0x321C", "0x021E", "0x0262", "0x0B30", "0x0702", "0x0722", "0x3E08"]
            wstr = " ".join(f"{k[2:]}={m['watchlistRegs'][k][2:]}" for k in wkeys if k in m["watchlistRegs"]) or "—"
            caps = ",".join(m["capabilitiesNamed"][:3]) or "—"
            hint_disp = m.get("iszLabelEn") if m["autoHint"] == "ISZ_CROP" and m.get("iszLabelEn") else m["autoHint"]
            lines.append(f"  | {m['modeId']} | {m['width']}x{m['height']} | {m.get('binning','?')} | {m['bitWidth']}b/{m['dataFormatHex']} | {m['imageStreamCount']} | {m['fps']:.1f} | {m['analogGainMin']}-{m['analogGainMax']}x | {caps} | {hint_disp} | {wstr} |")
        if mod.get("crossModeHdrDiffs"):
            lines.append("  Cross-mode diffs:")
            for d in mod["crossModeHdrDiffs"][:8]:
                wc = ", ".join(f"{c['addr']}:{c['base']}->{c['target']}" for c in (d.get("watchlistChanges") or d.get("nearWatchlistChanges") or [])[:6])
                lines.append(f"    {d['targetMode']} vs {d['baselineMode']} ({d['geometry']}): {d['changedRegCount']} diffs, OP {d['opClkDeltaMHz']}M | {wc}")
                # Unknown/shifted HDR register detective line for 1x RAW12/14/16 modes
                if d.get("targetBitWidth", 10) >= 12 and d.get("targetImgStreams", 1) == 1:
                    _tr = lambda s: s if len(s) <= 14 else s[:12] + ".."
                    sh = ", ".join(f"{x['addr']}={_tr(x['val'])}(=={x['refMs']})" for x in d.get("sharedWithMultiStream", [])[:6])
                    co = ", ".join(f"{x['addr']}:{_tr(x['base'])}->{_tr(x['target'])}(ms={_tr(x['msVal'])})" for x in d.get("coMutatedWithMultiStream", [])[:6])
                    if sh or co:
                        lines.append(f"    RAW12/14 DETECTIVE [{d['targetMode']}]: sharedWith2x=[{sh or '-'}] | coMutatedWith2x=[{co or '-'}]")
    if data.get("oemHdrHints"):
        lines.append("\n## OEM_CONFIG_HDR_HITS (Secondary Cross-Check Only — NEVER substitute for .bin!)")
        for hit in data["oemHdrHints"][:12]:
            lines.append(f"  - {hit}")
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"SUMMARY_WRITTEN: {args.out} ({len(lines)} lines)")
    else:
        print(text, end="")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 7: finalize (Apply tiny AI review.json patch onto full draft.json)
# ---------------------------------------------------------------------------
def _match_pattern(pattern: str, text: str) -> bool:
    import fnmatch
    return fnmatch.fnmatchcase(text.lower(), pattern.lower())


def cmd_finalize(args: argparse.Namespace) -> int:
    draft_p = Path(args.draft).resolve()
    patch_p = Path(args.patch).resolve()
    out_p = Path(args.out).resolve()
    if not draft_p.is_file() or not patch_p.is_file():
        print("ERROR: draft or patch file not found", file=sys.stderr)
        return 2

    atlas = json.loads(draft_p.read_text(encoding="utf-8"))
    patch = json.loads(patch_p.read_text(encoding="utf-8"))

    # 1. Update device metadata
    if isinstance(patch.get("device"), dict):
        atlas["device"].update(patch["device"])
    default_iso1x = atlas["device"].get("referenceIso1xDefault")

    # 2. Update analysisNotes
    if isinstance(patch.get("analysisNotes"), dict):
        atlas["analysisNotes"].update(patch["analysisNotes"])

    # 2b. Apply optional lensMetadata (Chinese/English lens names & equivalent focal length, e.g. "wide": {"labelZh": "主摄", "labelEn": "Wide", "equivFocalMm": 23})
    lens_meta = patch.get("lensMetadata", {})
    if isinstance(lens_meta, dict):
        for mod in atlas.get("modules", []):
            sname = mod.get("slaveInfo", {}).get("sensorName", "")
            role = mod.get("lensRole", "")
            mfile = mod.get("moduleFile", "")
            for pat, meta in lens_meta.items():
                if not isinstance(meta, dict):
                    continue
                if any(_match_pattern(pat, k) for k in (role, sname, mfile)):
                    for field in ("lensRole", "supplier", "labelZh", "labelEn", "equivFocalMm", "equivFocalText"):
                        if field in meta and meta[field] is not None:
                            mod[field] = meta[field]

    # 3. Apply mode overrides (wildcard keys like "*/*", "*ovx9100*/M20", "wide/M04")
    overrides = patch.get("modeOverrides", {})
    mark_all = bool(patch.get("markAllReviewed", True))
    updated_count = 0
    for mod in atlas.get("modules", []):
        sname = mod.get("slaveInfo", {}).get("sensorName", "")
        role = mod.get("lensRole", "")
        for m in mod.get("modes", []):
            keys_to_test = [
                f"{sname}/{m['modeId']}",
                f"{role}/{m['modeId']}",
                f"{mod['moduleFile']}/{m['modeId']}",
            ]
            if default_iso1x and m.get("referenceIso1x") is None:
                m["referenceIso1x"] = default_iso1x
            if mark_all:
                m["reviewStatus"] = "REVIEWED"
            for pat, ov in overrides.items():
                if not isinstance(ov, dict):
                    continue
                if any(_match_pattern(pat, k) for k in keys_to_test):
                    for field in ("hdrCategory", "evidenceNote", "analogGainMin", "analogGainMax", "referenceIso1x", "referenceIsoRange", "reviewStatus", "dcgRatio", "dcgRatios", "dcgGainBase"):
                        if field in ov:
                            m[field] = ov[field]
                    updated_count += 1

    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(atlas, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"FINALIZE_WRITTEN: {out_p.name} (overrideHits={updated_count})")

    # Automatically run strict sanity check!
    ns = argparse.Namespace(file=str(out_p), strict_final=True)
    return cmd_sanity(ns)


def build_cli() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ocs_atlas.py", description="OpenCamSilicon Offline Sensor Mode Atlas CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan unpacked camera directory and route to Card 2 or Card 3")
    p_scan.add_argument("dir", help="Path to unpacked vendor/odm or extracted camera directory")
    p_scan.add_argument("--out", help="Optional JSON output path")
    p_scan.add_argument("--disable-v5", action="store_true", help="Simulate missing v5 decoder (for Card 3 testing)")
    p_scan.set_defaults(func=cmd_scan)

    p_probe = sub.add_parser("probe", help="Inspect header/CRC/sections of an unknown .bin or ELF64 .so")
    p_probe.add_argument("file", help="Path to target .bin or .so")
    p_probe.add_argument("--deep", action="store_true", help="Auto-discover unknown Chromatix struct offsets")
    p_probe.add_argument("--emit-layout", help="Write auto-discovered layout JSON template for `extract --layout`")
    p_probe.add_argument("--out", help="Optional JSON output path")
    p_probe.set_defaults(func=cmd_probe)

    p_ext = sub.add_parser("extract", help="Deterministically extract modes & regs into draft atlas.json")
    p_ext.add_argument("dir", help="Path to unpacked camera directory")
    p_ext.add_argument("--out", required=True, help="Output draft JSON path")
    p_ext.add_argument("--brand", default="", help="Device brand (e.g. Xiaomi)")
    p_ext.add_argument("--model", default="", help="Device model (e.g. Xiaomi 15)")
    p_ext.add_argument("--codename", default="", help="Device codename (e.g. dada)")
    p_ext.add_argument("--soc", default="", help="SoC name (e.g. SM8750)")
    p_ext.add_argument("--os-stack", default="", help="OS/HAL stack")
    p_ext.add_argument("--iso1x", type=float, default=None, help="Optional default nominal 1x ISO (e.g. 50 or 63)")
    p_ext.add_argument("--keep-all-regs", action="store_true", help="Keep full register arrays in output JSON")
    p_ext.add_argument("--disable-v5", action="store_true", help="Simulate missing v5 decoder")
    p_ext.add_argument("--layout", help="Path to custom Chromatix layout.json (Card 3 data-driven decoder)")
    p_ext.add_argument("--only-file", help="Extract only this exact .bin filename (fast Card 3 testing)")
    p_ext.add_argument("--breaker-state", help="Optional path to 3-round circuit breaker counter JSON")
    p_ext.set_defaults(func=cmd_extract)

    p_san = sub.add_parser("sanity", help="Run physics + anti-hallucination verification on atlas.json")
    p_san.add_argument("file", help="Path to atlas.json")
    p_san.add_argument("--strict-final", action="store_true", help="Require all modes REVIEWED and thought-chain filled")
    p_san.set_defaults(func=cmd_sanity)

    p_ho = sub.add_parser("handoff", help="Export 3-round circuit-breaker handoff bundle for senior model")
    p_ho.add_argument("dir", help="Path to unpacked camera directory")
    p_ho.add_argument("--out", required=True, help="Output handoff directory")
    p_ho.add_argument("--attempts", help="Optional markdown/text log of the 3 failed attempts")
    p_ho.set_defaults(func=cmd_handoff)

    p_sum = sub.add_parser("summary", help="Print compact digest of draft/final atlas.json for small-context AI models")
    p_sum.add_argument("file", help="Path to atlas.json")
    p_sum.add_argument("--all", action="store_true", help="Include all single-stream modes too")
    p_sum.add_argument("--out", help="Optional UTF-8 markdown output file")
    p_sum.set_defaults(func=cmd_summary)

    p_fin = sub.add_parser("finalize", help="Apply a small review.json patch onto draft.json and run strict sanity")
    p_fin.add_argument("draft", help="Path to draft.json from extract")
    p_fin.add_argument("--patch", required=True, help="Path to compact review.json written by AI")
    p_fin.add_argument("--out", required=True, help="Path to finalized atlas.json")
    p_fin.set_defaults(func=cmd_finalize)

    return ap


def main() -> int:
    args = build_cli().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
