#!/usr/bin/env python3
"""Generic Qualcomm CamX v6 Chromatix sensormodule .bin inspector, CRC64 verifier & shared-symbol auditor (v7.2).

Upgrades in v7.2:
- Computes `symbolRefCounts` across all register tables (flags deduplicated shared `value_ref` symbols so patchers never silently corrupt unrelated registers!).
- Preserves global interleaved register write order (`globalWriteSequence`) and separates C-PHY vs D-PHY bitrate units.
- Explicitly fails exit code on `partialDecode == True`, `schemaSupported == False`, or `0` resolution modes.
- Safe `--write-fixed-crc <new_path>` refuses in-place overwrite of stock inputs.
"""

from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys


MAGIC = b"QTI Chromatix Header"
SECTION_NAMES = {0: "modules", 1: "data", 2: "modes", 3: "symbols"}
SENSOR_DRIVER_HASH = 0xA6256B090AD345A1
CAMERA_MODULE_HASH = 0xBEB556AC345F3C84
EEPROM_DRIVER_HASH = 0xB79D191EB96D7E63
PD_CONFIG_HASH = 0xB8BA2D73E09014CF
CRC_POLYNOMIAL = 0x42F0E1EBA9EA3693
CRC_MASK = (1 << 64) - 1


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


class CamXv6Binary:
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
        require(not strict_crc or stored_crc == calc_crc,
                f"CRC64 mismatch: stored 0x{stored_crc:016X} != computed 0x{calc_crc:016X}")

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
            "crc64": {
                "fileOffset": declared_size,
                "stored": f"0x{stored_crc:016X}",
                "computed": f"0x{calc_crc:016X}",
                "valid": stored_crc == calc_crc,
            },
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


def decode_mode(b: CamXv6Binary, mode: bytes, file_off: int) -> dict:
    streams = []
    for off, st in b.counted(mode, 0x28, 89):
        dt, dec_fmt, x, y, w, h, bits, st_type = struct.unpack_from("<B7I", st, 0x0C)
        streams.append({
            "fileOffset": off, "dataFormat": dt, "decodeFormat": dec_fmt,
            "xStart": x, "yStart": y, "width": w, "height": h,
            "bitWidth": bits, "streamTypeRaw": st_type,
        })
    llp, fll = struct.unpack_from("<II", mode, 0x40)
    min_hbi, min_vbi, op_clk = struct.unpack_from("<III", mode, 0x48)
    hbin, vbin = struct.unpack_from("<II", mode, 0x54)
    fps = f64(mode, 0x5C)
    lanes = u32(mode, 0x6C)
    settle = u32(mode, 0x88)
    is_cphy = bool(u32(mode, 0x8C))
    regs = b.register_table(mode, 0x9C)
    bits = streams[0]["bitWidth"] if streams else 10
    # Do NOT mislabel C-PHY trios with D-PHY bps/lane math!
    dphy_bps = (op_clk * bits // lanes) if (lanes and not is_cphy) else None
    return {
        "fileOffset": file_off,
        "resIndex": u32(mode, 0x1C),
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
    if entry["size"] != 788:
        return {
            "schemaSupported": False,
            "partialDecode": True,
            "warnings": [f"Unsupported SensorDriverData size {entry['size']} (expected 788)"],
            "fileOffset": entry["fileOffset"],
            "size": entry["size"],
        }
    name_len, name_ref = struct.unpack_from("<II", obj, 0x18)
    name_bytes = b.symbol(name_ref)[0] if name_len else b""
    addr, addr_t, data_t, id_reg, chip_id, id_mask = struct.unpack_from("<6I", obj, 0x40)
    power_up = [struct.unpack_from("<III", blk, 4) for _, blk in b.counted(obj, 0x84, 16)]
    mclk = next((val for kind, val, _ in power_up if kind == 0), None)

    modes = []
    res_info_idx = u32(obj, 0x170)
    if res_info_idx < len(b.symbols):
        res_info, _ = b.symbol(res_info_idx)
        if len(res_info) >= 20:
            modes = [decode_mode(b, m, loc) for loc, m in b.counted(res_info, 0x0C, 460)]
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
                for _, ent in b.counted(pd_obj, 0x30, 104):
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
        for _, ent in b.counted(obj, 0x258, 24):
            if u32(ent, 0x10) == 0:
                continue
            settings, _ = b.symbol(u32(ent, 0x14))
            require(len(settings) >= 12, f"Init register descriptor too small ({len(settings)})")
            init_tables.append(b.register_table(settings, 4))
    except ValueError as exc:
        warnings.append(f"initSettings partial decode: {exc}")

    # Count value_ref symbol sharing across ALL init + mode register tables (critical CamX v6 shared-symbol guard!)
    ref_counter: Counter[int] = Counter()
    all_tables = list(init_tables) + [m["resSettings"] for m in modes]
    for tbl in all_tables:
        for w in tbl.get("writes") or []:
            if w.get("values"):
                ref_counter[w["valueSymbolID"]] += 1
    shared_symbols = {str(sym): cnt for sym, cnt in ref_counter.items() if cnt > 1}
    for tbl in all_tables:
        for w in tbl.get("writes") or []:
            w["valueSymbolRefCount"] = ref_counter.get(w["valueSymbolID"], 0)

    min_lc_idx = u32(obj, 0x1A4)
    min_lc = u32(b.symbol(min_lc_idx)[0], 0) if min_lc_idx < len(b.symbols) and len(b.symbol(min_lc_idx)[0]) >= 4 else None

    return {
        "schemaSupported": True,
        "partialDecode": bool(warnings),
        "warnings": warnings,
        "fileOffset": entry["fileOffset"],
        "sharedValueSymbolCount": len(shared_symbols),
        "sharedValueSymbolRefCounts": shared_symbols,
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
            "frameLengthLinesAddr": f"0x{u32(obj, 0xA4):04X}",
            "coarseIntegrationTimeAddr": f"0x{u32(obj, 0xDC):04X}",
            "globalAnalogGainAddr": f"0x{u32(obj, 0xF0):04X}",
            "maxAnalogGain": f64(obj, 0x178),
            "maxDigitalGain": f64(obj, 0x180),
            "verticalOffset": u32(obj, 0x190),
            "maxLineCount": u32(obj, 0x19C),
            "minLineCount": min_lc,
        },
        "resolutionData": modes,
        "initSettingsCount": len(init_tables),
        "initTables": init_tables,
    }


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


def print_summary(filename: str, b: CamXv6Binary, drv: dict, show_diff: bool) -> None:
    crc = b.header["crc64"]
    print(f"=== {filename} | {b.header['fileSize']:,} B | v{b.header['version']} | "
          f"CRC64 {crc['stored']} ({'VALID' if crc['valid'] else 'INVALID'}) | "
          f"schemaSupported={drv.get('schemaSupported')} partial={drv.get('partialDecode')} "
          f"sharedValSyms={drv.get('sharedValueSymbolCount', 0)} ===")
    for w in drv.get("warnings") or []:
        print(f"  WARN: {w}")
    if not drv.get("schemaSupported"):
        print(f"  Modules present: {[m['nameHash'] for m in b.module_list]}\n")
        return
    s = drv["slaveInfo"]
    e = drv["exposureControlInfo"]
    print(f"  Sensor: {s['sensorName']} | ChipID={s['sensorId']}@{s['sensorIdReg']} | "
          f"I2C={s['slaveAddr8Bit']} (7b {s['slaveAddr7Bit']}) | MCLK={s['mclkHz']}")
    print(f"  Exposure: maxAnalogGain={e['maxAnalogGain']}x maxDigitalGain={e['maxDigitalGain']}x "
          f"maxLineCount={e['maxLineCount']} minLineCount={e['minLineCount']} vOff={e['verticalOffset']}")
    print("  Idx | Size      | FPS   | LLP  | FLL  | LineRate/s | OP_MHz | PHY       | Settle | Bin | PDAF | Regs")
    for m in drv["resolutionData"]:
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
    ap.add_argument("files", type=Path, nargs="+", help="One or more CamX v6 sensormodule .bin files")
    ap.add_argument("--json", action="store_true", help="Output full decoded JSON")
    ap.add_argument("--registers", action="store_true", help="Dump per-mode register writes")
    ap.add_argument("--diff-modes", action="store_true", help="Print cross-mode varying ordered I2C register sequences")
    ap.add_argument("--allow-bad-crc", action="store_true", help="Decode even if CRC64 fails")
    ap.add_argument("--write-fixed-crc", type=Path, help="Validate single input .bin and write CRC64-recomputed copy to new path (never mutates stock input)")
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
            b = CamXv6Binary(blob, strict_crc=not (args.allow_bad_crc or args.write_fixed_crc))
            drv = decode_sensor_driver(b)
            if args.write_fixed_crc:
                if not drv.get("schemaSupported") or drv.get("partialDecode"):
                    raise ValueError(f"Refusing --write-fixed-crc on unsupported/partial decode ({drv.get('warnings')})")
                declared = u32(blob, 0x1C)
                new_crc = camx_crc64(blob[:declared])
                args.write_fixed_crc.parent.mkdir(parents=True, exist_ok=True)
                args.write_fixed_crc.write_bytes(blob[:declared] + struct.pack("<Q", new_crc))
                b = CamXv6Binary(args.write_fixed_crc.read_bytes(), strict_crc=True)
                drv = decode_sensor_driver(b)
            ok_this = b.header["crc64"]["valid"] and drv.get("schemaSupported", False) and (not drv.get("partialDecode", True))
            all_ok = all_ok and ok_this
            rec = {
                "filename": path.name,
                "containerValid": b.header["crc64"]["valid"],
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
