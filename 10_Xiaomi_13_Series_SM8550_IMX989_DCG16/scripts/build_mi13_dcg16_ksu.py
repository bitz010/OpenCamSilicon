#!/usr/bin/env python3
"""
Universal KernelSU Hot-Toggle Module Builder (v1.7) for:
  - Xiaomi 13 Pro   (nuwa,   SM8550, IMX989) — HyperOS
  - Xiaomi 13 Ultra (ishtar, SM8550, IMX989) — HyperOS + MIUI 14 (Android 13)

Auto-detects ROM ABI version directly from the phone's stock .so (presence of
`com.xiaomi.camdfx.so` in DT_NEEDED) with ZERO ro.product.* device checks!

v1.4 fixes:
  1. 13 Pro (nuwa) main camera fix:
     - Fixed missing `v3_shift (-8)` on `minVBI` write (v1.3 had corrupted `nuwa` M01 +0x44 from `2` -> `380/72`).
     - Zero new symbols added to Chromatix v3 `sec0` on ALL 3 variants (including `nuwa`), keeping `sym_cnt` & `data_s` bit-identical to stock.
  2. IMX989 DCG16 PDAF hunting fix (13U & 13 Pro):
     - Updated M01 `Stream[1]` (PDAF, type=2, DT=0x30) `bitWidth`: `10 -> 14`, matching IMX989's 14-bit MIPI packing under `0x0112/0113=0x0E/0x0E`
       and routing SM8550 CamX (`0xa43b70 -> 0xa43d90 -> 0xff6200`) to `CamFormatRawMIPI14 -> RawPlain16LSB14bit`.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import shutil
import struct
import sys
import zipfile
import zlib

PROJECT_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "07_Codex_Skills" / "android-cam-offline-atlas" / "scripts"))
import ocs_atlas

# Override via environment variables when building against your own extracted stock files.
STOCK_ROOT = pathlib.Path(os.environ.get("MI13_STOCK_ROOT", str(PROJECT_DIR / "stock")))
OUT_ROOT = pathlib.Path(os.environ.get("MI13_DCG_OUT", str(PROJECT_DIR / "out")))
MOD_DIR = OUT_ROOT / "module"
ZIP_PATH = OUT_ROOT / "mi13_imx989_dcg16_50fps_v1.8.zip"

SOURCES = {
    "nuwa_hyperos": {
        "bin": pathlib.Path(os.environ.get("NUWA_HYPEROS_BIN", str(STOCK_ROOT / "nuwa_hyperos" / "com.qti.sensormodule.nuwa_semco_imx989_wide.bin"))),
        "so": pathlib.Path(os.environ.get("NUWA_HYPEROS_SO", str(STOCK_ROOT / "nuwa_hyperos" / "com.qti.sensor.nuwa_semco_imx989_wide.so"))),
        "hook_in": 0x4070,
        "ret_in_dcg": 0x3F2C,
        "ret_in_stock": 0x4074,
        "hook_out": 0x3F7C,
        "ret_out": 0x3F80,
        "cave_vaddr": 0x65E0,
        "dcg30_fll": 3452,   # 4390.4M / (42400 * 3452) = 29.997 fps (aligned to 4)
        "dcg50_op_regs": {0x030E: 0x01, 0x030F: 0x6C},  # nuwa M07 stock 2396.16 MHz
        "dcg50_op_hz": 2396160000,
        "dcg30_op_hz": 2015884800,
        "has_min_fll_ref": False,
        "v3_shift": -8,
    },
    "ishtar_hyperos": {
        "bin": pathlib.Path(os.environ.get("ISHTAR_HYPEROS_BIN", str(STOCK_ROOT / "ishtar_hyperos" / "com.qti.sensormodule.ishtar_semco_imx989_wide.bin"))),
        "so": pathlib.Path(os.environ.get("ISHTAR_HYPEROS_SO", str(STOCK_ROOT / "ishtar_hyperos" / "com.qti.sensor.ishtar_semco_imx989_wide.so"))),
        "hook_in": 0x4070,
        "ret_in_dcg": 0x3F2C,
        "ret_in_stock": 0x4074,
        "hook_out": 0x3F7C,
        "ret_out": 0x3F80,
        "cave_vaddr": 0x67B0,
        "dcg30_fll": 3340,   # 4249.6M / (42400 * 3340) = 30.008 fps (aligned to 4)
        "dcg50_op_regs": {},  # ishtar M01 already stock 2399.92 MHz (0x04FC / 7)
        "dcg50_op_hz": 2399920000,
        "dcg30_op_hz": 2399920000,
        "has_min_fll_ref": True,
        "v3_shift": 0,
    },
    "ishtar_miui14": {
        "bin": pathlib.Path(os.environ.get("ISHTAR_MIUI14_BIN", str(STOCK_ROOT / "ishtar_miui14" / "com.qti.sensormodule.ishtar_semco_imx989_wide.bin"))),
        "so": pathlib.Path(os.environ.get("ISHTAR_MIUI14_SO", str(STOCK_ROOT / "ishtar_miui14" / "com.qti.sensor.ishtar_semco_imx989_wide.so"))),
        "hook_in": 0x43E0,
        "ret_in_dcg": 0x429C,
        "ret_in_stock": 0x43E4,
        "hook_out": 0x42EC,
        "ret_out": 0x42F0,
        "cave_vaddr": 0x6B00,
        "dcg30_fll": 3340,   # 4249.6M / (42400 * 3340) = 30.008 fps (aligned to 4)
        "dcg50_op_regs": {},  # ishtar M01 already stock 2399.92 MHz (0x04FC / 7)
        "dcg50_op_hz": 2399920000,
        "dcg30_op_hz": 2399920000,
        "has_min_fll_ref": True,
        "v3_shift": 0,
    },
}

# Verified X90 Pro v4.0 IMX989 4:3 Composed DCG16 register overrides
DCG16_COMMON_REGS = {
    0x0112: 0x0E,  # RAW14 high
    0x0113: 0x0E,  # RAW14 low
    0x321C: 0x02,  # Composed DCG16 RAW14 path
    0x320B: 0x01,  # On-chip merge ON
    0x3805: 0x00,
    0x3890: 0x00, 0x3891: 0x3C,
    0x3894: 0x00, 0x3895: 0x38,
    0x3896: 0x00, 0x3897: 0x6C,
    0x389A: 0x00, 0x389B: 0x70,
    0x38A0: 0x00, 0x38A1: 0x00,
    0x38A2: 0x00, 0x38A3: 0x00,
    0x38B8: 0x01, 0x38B9: 0x18,
    0x38C0: 0x00, 0x38C1: 0x0A,
    0x0204: 0x3C, 0x0205: 0x00,  # Initial AG = 16x (0x3C00)
}

DCG16_EXTRA_SEQ = [
    (0x3170, 0x01),  # DCG enable
    (0x3171, 0x00),  # DCG sub-mode
    (0x3172, 0x10),  # Locked 16x DCG ratio
    (0x7533, 0x01),  # Analog DCGHDR companion open
    (0xB804, 0x00), (0xB805, 0x93),
    (0xB83C, 0x00), (0xB83D, 0x9D),
    (0xB874, 0x00), (0xB875, 0xA7),
    (0x7533, 0x00),  # Analog DCGHDR companion close
]


def patch_chromatix_v3_bin(src_path: pathlib.Path, cfg: dict, profile: str, pdaf_mode: str = "stock") -> bytes:
    """Safely rebuild a Chromatix v3 .bin modifying ONLY M01 with ZERO symbol-table growth.
    pdaf_mode:
      - "stock"  : keep S[1]=(DT=0x30, 10b) and omit 0x3087 (proven stable v1.7 baseline)
      - "pd32_14": Sony custom17 / X90 v2.5 match -> 0x3087=0x32 + S[1]=(DT=0x32, 14b)
      - "pd32_10": test fallback -> 0x3087=0x32 + S[1]=(DT=0x32, 10b)
    """
    raw = src_path.read_bytes()
    orig_b = ocs_atlas.CamXv3Binary(raw, strict_crc=True)
    orig_dec = ocs_atlas.decode_v3_sensor(orig_b)

    _, dir_off, sec_cnt = struct.unpack_from("<QII", raw, 0x98)
    assert sec_cnt == 3 and dir_off == 0xA8
    secs = list(struct.iter_unpack("<III", raw[dir_off : dir_off + sec_cnt * 12]))
    assert [s[0] for s in secs] == [0, 1, 2]
    sym_s, sym_l = secs[0][1], secs[0][2]
    data_s, data_l = secs[1][1], secs[1][2]
    sec2_s, sec2_l = secs[2][1], secs[2][2]

    header_prefix = bytearray(raw[:sym_s])
    sym_entries = [list(rec) for rec in struct.iter_unpack("<I32s6I", raw[sym_s : sym_s + sym_l])]
    data_buf = bytearray(raw[data_s : data_s + data_l])
    sec2_buf = bytes(raw[sec2_s : sec2_s + sec2_l])

    eid_to_idx = {e[0]: i for i, e in enumerate(sym_entries)}

    def alloc_data(payload: bytes) -> int:
        off = len(data_buf)
        data_buf.extend(payload)
        return off

    def clone_unshared_symbol(eid: int, new_payload: bytes) -> None:
        """Give an existing symbol a brand-new unshared offset in data_buf so no other symbol is affected."""
        idx = eid_to_idx[eid]
        off = alloc_data(new_payload)
        sym_entries[idx][5] = off
        sym_entries[idx][6] = len(new_payload)
        sym_entries[idx][7] = eid  # unique gid

    # Locate M00 & M01 inside resolutionData
    sdd = next(e for e in orig_b.module_list if e["name"] == "sensorDriverData")
    obj = orig_b.payload(sdd)
    rd_ref = orig_b.refs(orig_b.payload(orig_b.refs(obj, "resolutionInfo")[0][2]), "resolutionData")[0]
    m_cnt, rd_ent = rd_ref[1], rd_ref[2]
    m_stride = rd_ent["size"] // m_cnt
    m0_data_off = rd_ent["offset"]
    m1_data_off = rd_ent["offset"] + m_stride
    mb0 = bytes(data_buf[m0_data_off : m0_data_off + m_stride])
    mb = bytes(data_buf[m1_data_off : m1_data_off + m_stride])

    st_ref = next(r for r in orig_b.refs(mb, "streamConfiguration") if r[1] <= 16 and r[2]["size"] % r[1] == 0 and r[2]["size"] // r[1] >= 32)
    reg_ref = next(r for r in orig_b.refs(mb, "regSetting") if r[2]["size"] == r[1] * 40)

    # Profile timing values
    if profile == "50":
        llp = 41600          # 0xA280 (verified X90 Pro Wave 7E DCG16 50fps)
        fll = 3144           # 0x0C48 = 3072 + 72 (aligned to 4)
        cit = fll - 48       # 3096 = 0x0C18
        fps = 50.0
        op_hz = cfg["dcg50_op_hz"]
        pll_regs = {0x0305: 0x03, 0x0306: 0x01, 0x0307: 0xFF, **cfg["dcg50_op_regs"]}
    elif profile == "30":
        llp = 42400          # 0xA5A0 (verified X90 Pro DCG16 30fps)
        fll = cfg["dcg30_fll"]
        cit = fll - 48
        fps = 30.0
        op_hz = cfg["dcg30_op_hz"]
        pll_regs = {}        # keep stock IVT & OP PLL
    else:
        raise ValueError(profile)

    reg_overrides = dict(DCG16_COMMON_REGS)
    reg_overrides.update(pll_regs)
    reg_overrides.update({
        0x0342: (llp >> 8) & 0xFF, 0x0343: llp & 0xFF,
        0x0340: (fll >> 8) & 0xFF, 0x0341: fll & 0xFF,
        0x0202: (cit >> 8) & 0xFF, 0x0203: cit & 0xFF,
    })

    # 1) Patch M01 Stream 0 (IMAGE): DT 0x2B -> 0x2D (RAW14), bitWidth 10 -> 14
    #    Keep M01 Stream 1 (PDAF) 100% STOCK (DT=0x30, bitWidth=10): SM8550 PDLib crashes provider if Stream[1].bitWidth=14!
    st_ent = st_ref[2]
    st_bytes = bytearray(orig_b.payload(st_ent))
    assert st_ref[1] == 2 and len(st_bytes) == 120
    # Stream 0 (offset 0x00..0x3B)
    assert struct.unpack_from("<I", st_bytes, 0x08)[0] == 0x2B
    assert struct.unpack_from("<I", st_bytes, 0x1C)[0] == 10
    assert struct.unpack_from("<I", st_bytes, 0x20)[0] == 1
    struct.pack_into("<I", st_bytes, 0x08, 0x2D)
    struct.pack_into("<I", st_bytes, 0x1C, 14)
    # Stream 1 PDAF (offset 0x3C..0x77)
    s1 = 60
    assert struct.unpack_from("<I", st_bytes, s1 + 0x08)[0] == 0x30
    assert struct.unpack_from("<I", st_bytes, s1 + 0x1C)[0] == 10
    assert struct.unpack_from("<I", st_bytes, s1 + 0x20)[0] == 2
    if pdaf_mode == "pd32_14":
        struct.pack_into("<I", st_bytes, s1 + 0x08, 0x32)
        struct.pack_into("<I", st_bytes, s1 + 0x1C, 14)
    elif pdaf_mode == "pd32_10":
        struct.pack_into("<I", st_bytes, s1 + 0x08, 0x32)
        struct.pack_into("<I", st_bytes, s1 + 0x1C, 10)
    else:
        assert pdaf_mode == "stock"
    clone_unshared_symbol(st_ent["symbolID"], bytes(st_bytes))

    # 2) Patch M01 resolutionData header fields
    st_off = st_ref[0]
    v3_shift = cfg["v3_shift"]
    # Disable seamless transitionGroups on M01 cleanly (match canonical empty M00 transitionGroups symbol!)
    m0_tg_cnt, m0_tg_sid = struct.unpack_from("<II", mb0, 0x10)
    m1_tg_cnt, m1_tg_sid = struct.unpack_from("<II", mb, 0x10)
    assert m1_tg_cnt == 2 and m0_tg_cnt == 0
    m0_tg_sym = sym_entries[eid_to_idx[m0_tg_sid]]
    assert m0_tg_sym[6] == 0
    struct.pack_into("<I", data_buf, m1_data_off + 0x10, 0)
    m1_tg_idx = eid_to_idx[m1_tg_sid]
    sym_entries[m1_tg_idx][5] = m0_tg_sym[5]
    sym_entries[m1_tg_idx][6] = 0
    sym_entries[m1_tg_idx][7] = m0_tg_sym[7]

    # Save stock enum at +0x2C + v3_shift (+0x4C on ishtar, +0x44 on nuwa) to assert it is NEVER corrupted!
    stock_enum_off = m1_data_off + st_off + 0x2C + v3_shift
    stock_enum_val = struct.unpack_from("<I", data_buf, stock_enum_off)[0]
    assert stock_enum_val == 2

    # llp, fll
    struct.pack_into("<II", data_buf, m1_data_off + st_off + 0x10, llp, fll)
    # minframeLengthLines on ishtar (was 6340 -> would cap FPS at 24.8!)
    if cfg["has_min_fll_ref"]:
        mfll_refs = orig_b.refs(mb, "minframeLengthLines")
        assert len(mfll_refs) == 1
        clone_unshared_symbol(mfll_refs[0][2]["symbolID"], struct.pack("<I", fll))
    # minVBI (FIXED: MUST include + v3_shift! On nuwa this is +0x3C, NOT +0x44!)
    struct.pack_into("<I", data_buf, m1_data_off + st_off + 0x24 + v3_shift, fll - 3072)
    # opClk
    struct.pack_into("<I", data_buf, m1_data_off + st_off + 0x28 + v3_shift, op_hz)
    # fps (float64)
    struct.pack_into("<d", data_buf, m1_data_off + st_off + 0x34 + v3_shift, fps)
    # Assert enum at +0x2C + v3_shift is untouched!
    assert struct.unpack_from("<I", data_buf, stock_enum_off)[0] == 2

    # 3) Patch M01 regSetting table IN-PLACE (ZERO resize, ZERO symbol growth, ZERO cross-mode vsid borrowing!)
    reg_ent = reg_ref[2]
    reg_base_off = reg_ent["offset"]
    orig_recs = [list(rec) for rec in struct.iter_unpack("<10I", orig_b.payload(reg_ent))]
    existing_addrs = {rec[2] for rec in orig_recs}
    has_dcg_block = all(a in existing_addrs for a in (0x3170, 0x3171, 0x3172, 0xB804, 0xB805, 0xB83C, 0xB83D, 0xB874, 0xB875))

    if has_dcg_block:
        # ishtar already has 0x3170..3172 + 0x7533/B804..B875 in exact order at [141..151]
        for a, v in DCG16_EXTRA_SEQ:
            if a != 0x7533:
                reg_overrides[a] = v

    # Track all registerData vsids used by non-M01 modes (assert M01 vsids are 100% private)
    other_mode_vsids = set()
    for m_idx in range(m_cnt):
        if m_idx == 1:
            continue
        m_other = bytes(data_buf[rd_ent["offset"] + m_idx * m_stride : rd_ent["offset"] + (m_idx + 1) * m_stride])
        for rr in [r for r in orig_b.refs(m_other, "regSetting") if r[2]["size"] == r[1] * 40]:
            for orec in struct.iter_unpack("<10I", orig_b.payload(rr[2])):
                other_mode_vsids.add(orec[4])

    # Track which symbols we mutate so we can re-elect canonical `gid` for any unmodified symbols
    # that originally shared `gid` with a mutated symbol (guarantees stale_gid_refs == 0!).
    mutated_sids: set[int] = {st_ent["symbolID"], m1_tg_sid}
    if cfg["has_min_fll_ref"]:
        mutated_sids.add(orig_b.refs(mb, "minframeLengthLines")[0][2]["symbolID"])

    def set_reg_slot(idx_in_m1: int, new_addr: int, new_val: int) -> None:
        rec = orig_recs[idx_in_m1]
        old_vsid = rec[4]
        assert old_vsid not in other_mode_vsids and rec[3] == 1
        # Update register address in-place inside data_buf if changed (keeps SYM[regSetting] offset & size 100% untouched!)
        if rec[2] != new_addr:
            struct.pack_into("<I", data_buf, reg_base_off + idx_in_m1 * 40 + 8, new_addr)
        cur_val = struct.unpack_from("<I", orig_b.payload(orig_b.symbols[old_vsid]), 0)[0]
        if new_val != cur_val:
            clone_unshared_symbol(old_vsid, struct.pack("<I", new_val))
            mutated_sids.add(old_vsid)

    for i_rec, rec in enumerate(orig_recs):
        addr = rec[2]
        if addr in reg_overrides:
            set_reg_slot(i_rec, addr, reg_overrides[addr])

    if not has_dcg_block:
        # On nuwa (184 regs, no pre-existing 0x3170/B8xx block), place the 11 DCG16 regs IN-PLACE
        # without resizing SYM[563] (keeps count=184, offset=14913, size=7360 identical to stock!):
        #   - Repurpose 3 zero C-PHY LRTE spacer slots (0x0860..0x0862) -> 0x3170, 0x3171, 0x3172
        #   - Disable nuwa-only 0xF2C8 (0x01 -> 0x00) and repurpose its 8 now-disabled LUT slots
        #     (0xF320..0xF327) -> 0x7533=1, B804/05, B83C/3D, B874/75, 0x7533=0
        addr_to_idx = {rec[2]: i for i, rec in enumerate(orig_recs)}
        for k, (e_addr, e_val) in enumerate(DCG16_EXTRA_SEQ[:3]):
            slot_addr = 0x0860 + k
            assert slot_addr in addr_to_idx
            set_reg_slot(addr_to_idx[slot_addr], e_addr, e_val)
        assert 0xF2C8 in addr_to_idx
        set_reg_slot(addr_to_idx[0xF2C8], 0xF2C8, 0x00)
        for k, (e_addr, e_val) in enumerate(DCG16_EXTRA_SEQ[3:]):
            slot_addr = 0xF320 + k
            assert slot_addr in addr_to_idx
            set_reg_slot(addr_to_idx[slot_addr], e_addr, e_val)

    # Optional Sony custom17 / X90 v2.5 PDAF DT alignment: repurpose unused C-PHY LRTE spacer slot 0x0863 -> 0x3087=0x32
    if pdaf_mode in ("pd32_14", "pd32_10"):
        addr_to_idx_cur = {rec[2]: i for i, rec in enumerate(orig_recs)}
        assert 0x0863 in addr_to_idx_cur
        set_reg_slot(addr_to_idx_cur[0x0863], 0x3087, 0x32)

    # Re-elect canonical `gid` for any unmodified symbol whose original `gid` was mutated (stale_gid_refs == 0!)
    new_gid_rep: dict[int, int] = {}
    for e in sym_entries:
        sid = e[0]
        if sid in mutated_sids:
            continue
        old_gid = e[7]
        if old_gid in mutated_sids:
            if old_gid not in new_gid_rep:
                new_gid_rep[old_gid] = sid
            e[7] = new_gid_rep[old_gid]

    # Guarantee ZERO symbol table growth on ALL variants!
    assert len(sym_entries) * 60 == sym_l

    # 4) Reassemble full Chromatix v3 binary with updated section directory, header declared size, and CRC32
    sym_blob = b"".join(struct.pack("<I32s6I", *e) for e in sym_entries)
    new_sym_s = sym_s
    new_sym_l = len(sym_blob)
    new_data_s = new_sym_s + new_sym_l
    new_data_l = len(data_buf)
    new_sec2_s = new_data_s + new_data_l
    new_sec2_l = len(sec2_buf)
    new_declared = new_sec2_s + new_sec2_l

    assert new_sym_s == sym_s and new_sym_l == sym_l and new_data_s == data_s

    struct.pack_into("<I", header_prefix, 0x1C, new_declared)
    struct.pack_into("<III", header_prefix, dir_off + 0,  0, new_sym_s,  new_sym_l)
    struct.pack_into("<III", header_prefix, dir_off + 12, 1, new_data_s, new_data_l)
    struct.pack_into("<III", header_prefix, dir_off + 24, 2, new_sec2_s, new_sec2_l)

    body = bytes(header_prefix) + sym_blob + bytes(data_buf) + sec2_buf
    assert len(body) == new_declared
    crc = zlib.crc32(body) & 0xFFFFFFFF
    out_bytes = body + struct.pack("<I", crc)

    # 5) Strict self-verification: re-parse via CamXv3Binary(strict_crc=True) & verify ZERO regressions!
    chk_b = ocs_atlas.CamXv3Binary(out_bytes, strict_crc=True)
    chk_dec = ocs_atlas.decode_v3_sensor(chk_b)
    assert len(chk_dec["modes"]) == len(orig_dec["modes"])

    # Verify Stream[0] & Stream[1] of M01 explicitly
    chk_sdd = next(e for e in chk_b.module_list if e["name"] == "sensorDriverData")
    chk_rd = chk_b.refs(chk_b.payload(chk_b.refs(chk_b.payload(chk_sdd), "resolutionInfo")[0][2]), "resolutionData")[0]
    chk_m1 = chk_b.payload(chk_rd[2])[m_stride : m_stride * 2]
    chk_st = next(r for r in chk_b.refs(chk_m1, "streamConfiguration") if r[1] <= 16 and r[2]["size"] % r[1] == 0 and r[2]["size"] // r[1] >= 32)
    chk_sb = chk_b.payload(chk_st[2])
    assert struct.unpack_from("<I", chk_sb, 0x08)[0] == 0x2D and struct.unpack_from("<I", chk_sb, 0x1C)[0] == 14
    exp_s1_dt = 0x32 if pdaf_mode in ("pd32_14", "pd32_10") else 0x30
    exp_s1_bw = 14 if pdaf_mode == "pd32_14" else 10
    assert struct.unpack_from("<I", chk_sb, 60 + 0x08)[0] == exp_s1_dt and struct.unpack_from("<I", chk_sb, 60 + 0x1C)[0] == exp_s1_bw

    for idx, (om, nm) in enumerate(zip(orig_dec["modes"], chk_dec["modes"])):
        if idx == 1:
            assert nm["bitWidth"] == 14 and nm["dataFormatHex"] == "0x2D", f"M01 not RAW14: {nm}"
            assert nm["llp"] == llp and nm["fll"] == fll and abs(nm["fps"] - fps) < 0.01
            assert nm["opClkHz"] == op_hz
            assert nm["width"] == 4096 and nm["height"] == 3072
            assert nm["hasPdafStream"] is True
            rmap = {r["addrInt"]: r["values"][0] for r in nm["_allRegs"]}
            assert rmap[0x0112] == 0x0E and rmap[0x0113] == 0x0E
            assert rmap[0x3170] == 0x01 and rmap[0x3171] == 0x00 and rmap[0x3172] == 0x10
            assert rmap[0x320B] == 0x01 and rmap[0x321C] == 0x02
            assert rmap[0xB805] == 0x93 and rmap[0xB83D] == 0x9D and rmap[0xB875] == 0xA7
            assert rmap[0x0204] == 0x3C and rmap[0x0205] == 0x00
            assert rmap[0x3805] == 0x00 and rmap[0x3891] == 0x3C and rmap[0x38B9] == 0x18
            if pdaf_mode in ("pd32_14", "pd32_10"):
                assert rmap[0x3087] == 0x32
            if profile == "50":
                assert rmap[0x0306] == 0x01 and rmap[0x0307] == 0xFF
        else:
            assert om["width"] == nm["width"] and om["height"] == nm["height"]
            assert om["llp"] == nm["llp"] and om["fll"] == nm["fll"] and om["fps"] == nm["fps"]
            assert om["bitWidth"] == nm["bitWidth"] and om["dataFormatHex"] == nm["dataFormatHex"]
            assert om["opClkHz"] == nm["opClkHz"]
            o_regs = [(r["addrInt"], r["values"]) for r in om["_allRegs"]]
            n_regs = [(r["addrInt"], r["values"]) for r in nm["_allRegs"]]
            assert o_regs == n_regs, f"Regression in M{idx:02d}!"

    return out_bytes


def encode_b(pc: int, target: int) -> int:
    diff = target - pc
    assert diff % 4 == 0 and -(1 << 27) <= diff < (1 << 27)
    return 0x14000000 | ((diff >> 2) & 0x03FFFFFF)


def encode_cbnz_w15(pc: int, target: int) -> int:
    diff = target - pc
    assert diff % 4 == 0 and -(1 << 20) <= diff < (1 << 20)
    return 0x3500000F | (((diff >> 2) & 0x7FFFF) << 5)


def patch_sensor_so(src_path: pathlib.Path, cfg: dict) -> bytes:
    """Patch CalculateExposure in IMX989 .so so ONLY M01 uses locked DCG16 gain law."""
    buf = bytearray(src_path.read_bytes())

    hook_in = cfg["hook_in"]
    ret_in_dcg = cfg["ret_in_dcg"]
    ret_in_stock = cfg["ret_in_stock"]
    hook_out = cfg["hook_out"]
    ret_out = cfg["ret_out"]
    cave_vaddr = cfg["cave_vaddr"]

    ins_in = struct.unpack_from("<I", buf, hook_in)[0]
    ins_out = struct.unpack_from("<I", buf, hook_out)[0]
    assert ins_in == 0x1E2E1011, f"Unexpected 0x{hook_in:X}: 0x{ins_in:08X}"
    assert ins_out == 0x1E341835, f"Unexpected 0x{hook_out:X}: 0x{ins_out:08X}"

    cave_size = 0x80
    assert cave_vaddr + cave_size <= 0x7000
    assert all(b == 0 for b in buf[cave_vaddr : cave_vaddr + cave_size]), "Code cave not zero!"

    e_phoff = struct.unpack_from("<Q", buf, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", buf, 54)
    rx_extended = False
    for i in range(e_phnum):
        poff = e_phoff + i * e_phentsize
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from("<IIQQQQQQ", buf, poff)
        if p_type == 1 and p_offset == 0x3000 and p_vaddr == 0x3000:
            new_sz = (cave_vaddr + cave_size) - 0x3000
            assert new_sz > p_filesz and new_sz <= 0x4000
            struct.pack_into("<QQ", buf, poff + 32, new_sz, new_sz)
            rx_extended = True
            break
    assert rx_extended, "RX PT_LOAD not found!"

    cave_in = cave_vaddr
    stock_in = cave_in + 9 * 4
    cave_out = cave_in + 11 * 4
    stock_out = cave_out + 8 * 4

    insns = [
        0x5100050F,
        encode_cbnz_w15(cave_in + 4, stock_in),
        0x1E261011,
        0x1E310832,
        0x1E314A52,
        0x52A8500F,
        0x1E2701F3,
        0x1E335A43,
        encode_b(cave_in + 0x20, ret_in_dcg),
        0x1E2E1011,
        encode_b(cave_in + 0x28, ret_in_stock),
        0x5100050F,
        encode_cbnz_w15(cave_out + 4, stock_out),
        0x1E261011,
        0x1E311A94,
        0x1E341835,
        0x1E2E1011,
        0x1E314AB5,
        encode_b(cave_out + 0x1C, ret_out),
        0x1E341835,
        encode_b(cave_out + 0x24, ret_out),
    ]

    for i, w in enumerate(insns):
        struct.pack_into("<I", buf, cave_vaddr + i * 4, w)

    struct.pack_into("<I", buf, hook_in, encode_b(hook_in, cave_in))
    struct.pack_into("<I", buf, hook_out, encode_b(hook_out, cave_out))

    return bytes(buf)


def write_lf(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def build_ksu_module() -> None:
    if MOD_DIR.exists():
        shutil.rmtree(MOD_DIR)
    MOD_DIR.mkdir(parents=True, exist_ok=True)

    sha_lines = []
    for variant, cfg in SOURCES.items():
        pdir = MOD_DIR / "payload" / variant
        pdir.mkdir(parents=True, exist_ok=True)

        for prof, pmode in (("50", "stock"), ("30", "stock"), ("30pda", "pd32_14"), ("30pdb", "pd32_10")):
            base_prof = "50" if prof == "50" else "30"
            patched_bin = patch_chromatix_v3_bin(cfg["bin"], cfg, base_prof, pdaf_mode=pmode)
            out_bin = pdir / f"sensormodule_dcg{prof}.bin"
            out_bin.write_bytes(patched_bin)
            h = hashlib.sha256(patched_bin).hexdigest()
            sha_lines.append(f"{h}  payload/{variant}/sensormodule_dcg{prof}.bin")
            print(f"[OK] {variant:14s} dcg{prof:5s}.bin: {len(patched_bin)} B sha256={h[:16]}")

        patched_so = patch_sensor_so(cfg["so"], cfg)
        out_so = pdir / "sensor_dcg.so"
        out_so.write_bytes(patched_so)
        h_so = hashlib.sha256(patched_so).hexdigest()
        sha_lines.append(f"{h_so}  payload/{variant}/sensor_dcg.so")
        print(f"[OK] {variant:14s} sensor_dcg.so: {len(patched_so)} B sha256={h_so[:16]}")

    write_lf(MOD_DIR / "payload" / "SHA256SUMS", "\n".join(sha_lines) + "\n")
    write_lf(MOD_DIR / "skip_mount", "")

    write_lf(MOD_DIR / "module.prop", """id=mi13_imx989_dcg16
name=IMX989 DCG16 50fps Hot-Toggle (HyperOS + MIUI 14 Auto)
version=v1.8
versionCode=180
author=OpenCamSilicon
description=Hot-toggle module for IMX989 M01 14-bit DCG16 (50fps/30fps) with v1.7 stable baseline + 30fps PDAF 0x3087=0x32 A/B test profiles (30pda: DT32/14b, 30pdb: DT32/10b).
""")

    write_lf(MOD_DIR / "customize.sh", r"""#!/system/bin/sh
ui_print "============================================================"
ui_print " IMX989 DCG16 50fps Hot-Toggle v1.8 (PDAF 0x3087 A/B Test)  "
ui_print "============================================================"

chmod 0755 "$MODPATH/dcg.sh" "$MODPATH/action.sh" "$MODPATH/service.sh"
chmod 0644 "$MODPATH/payload/"*/* 2>/dev/null || true

ui_print "- Installed OK (zero device prop check; auto ABI detection)."
ui_print "- Bundled payloads: nuwa_hyperos / ishtar_hyperos / ishtar_miui14"
ui_print "- v1.8: keep v1.7 stable default + add AF A/B tests (30pda / 30pdb)"
""")

    write_lf(MOD_DIR / "dcg.sh", r"""#!/system/bin/sh
# IMX989 DCG16 Hot-Toggle & Remote Diagnostic Controller (v1.7)
# - Always re-execs into PID 1 global mount namespace via nsenter (prevents WebUI namespace drift / stuck mounts)
# - Concurrency lock prevents double-tap mount stacking
# - Strict order: stop_camera -> loop unmount_all -> ensure rw tmpfs -> stage distinct inode -> bind -> verify SHA -> start_camera (wait ready)
# - Never runs `mount -o remount,ro,bind` (Android toybox flips the whole backing tmpfs superblock to ro!)
# - Real-time status checks actual mounted .bin AND .so SHA-256 (never lies about 50fps vs 30fps vs half-mounted)
set -u
export PATH="/system/bin:/vendor/bin:/data/adb/ksu/bin:/data/adb/ap/bin:/data/adb/magisk:$PATH"

find_nsenter() {
  for p in /system/bin/nsenter /vendor/bin/nsenter; do
    [ -x "$p" ] && { printf '%s\n' "$p"; return 0; }
  done
  for bb in /data/adb/ksu/bin/busybox /data/adb/ap/bin/busybox /data/adb/magisk/busybox; do
    if [ -x "$bb" ] && "$bb" --list 2>/dev/null | grep -qx nsenter; then
      printf '%s nsenter\n' "$bb"
      return 0
    fi
  done
  return 1
}

if [ "${1:-}" = "--in-init-ns" ]; then
  shift
else
  NS=$(find_nsenter || true)
  if [ -n "$NS" ]; then
    exec $NS -t 1 -m -- /system/bin/sh "$0" --in-init-ns "$@"
  fi
fi

case "$0" in */*) MODDIR=${0%/*} ;; *) MODDIR=. ;; esac
MODDIR=$(readlink -f "$MODDIR") || exit 1
STATE_FILE="$MODDIR/.state"
LOG_FILE="$MODDIR/dcg_ops.log"
LOCK_DIR="/dev/.mi13_dcg16.lock"
DIAG_OUT="/sdcard/Download/mi13_dcg16_diag.txt"
DUMP_DIR="/sdcard/Download/mi13_stock_imx989"
WORK="/mnt/ksu_mi13_dcg16"
TMPFS_TAG="mi13-dcg16-tmpfs"
OLD_OVERLAY_TAG="mi13-dcg16-overlay"
CAM_DIRS="/odm/lib64/camera /vendor/lib64/camera"
TAGS="nuwa ishtar"

ts() { date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo "now"; }
log() { echo "[$(ts)] $*" >> "$LOG_FILE" 2>/dev/null || true; }

acquire_lock() {
  local tries=0 oldpid=""
  while ! mkdir "$LOCK_DIR" 2>/dev/null; do
    oldpid=$(cat "$LOCK_DIR/pid" 2>/dev/null || echo "")
    if [ -n "$oldpid" ] && ! kill -0 "$oldpid" 2>/dev/null; then
      rm -rf "$LOCK_DIR" 2>/dev/null || true
      continue
    fi
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ]; then
      rm -rf "$LOCK_DIR" 2>/dev/null || true
      mkdir "$LOCK_DIR" 2>/dev/null || true
      break
    fi
    sleep 0.5 2>/dev/null || sleep 1
  done
  echo "$$" > "$LOCK_DIR/pid" 2>/dev/null || true
}

release_lock() {
  rm -rf "$LOCK_DIR" 2>/dev/null || true
}

get_selinux_ctx() {
  ls -Zd "$1" 2>/dev/null | awk '{print $1}'
}

sha_of() {
  local out
  out=$(sha256sum "$1" 2>/dev/null) || return 1
  printf '%s\n' "${out%% *}"
}

is_mounted() {
  if [ -r /proc/1/mountinfo ]; then
    awk -v t="$1" '$5 == t {found=1} END {exit !found}' /proc/1/mountinfo 2>/dev/null
  else
    grep -q " $1 " /proc/mounts 2>/dev/null
  fi
}

umount_all_layers() {
  local target="$1" i=0
  while is_mounted "$target" && [ "$i" -lt 16 ]; do
    umount "$target" >/dev/null 2>&1 || umount -l "$target" >/dev/null 2>&1 || break
    i=$((i + 1))
  done
}

detect_rom_variant() {
  local tag="$1" stock_so="$2"
  local ver="hyperos"
  if [ -f "$stock_so" ]; then
    if tr '\0' '\n' < "$stock_so" 2>/dev/null | grep -Fq "com.xiaomi.camdfx.so"; then
      ver="hyperos"
    else
      if [ -d "$MODDIR/payload/${tag}_miui14" ]; then
        ver="miui14"
      else
        log "WARN: $stock_so has no com.xiaomi.camdfx.so (MIUI 14 ABI), but payload/${tag}_miui14 not bundled!"
        ver="hyperos"
      fi
    fi
  else
    local sdk
    sdk=$(getprop ro.build.version.sdk 2>/dev/null || echo 34)
    if [ "${sdk:-34}" -le 33 ] && [ -d "$MODDIR/payload/${tag}_miui14" ]; then
      ver="miui14"
    fi
  fi
  echo "${tag}_${ver}"
}

stop_camera() {
  log "stop_camera: begin"
  am force-stop com.motioncam.ultra >/dev/null 2>&1 || true
  am force-stop com.motioncam.pro >/dev/null 2>&1 || true
  am force-stop com.android.camera >/dev/null 2>&1 || true

  STOPPED_SVCS=$(getprop | sed -n 's/^\[init\.svc\.\([^]]*camera[^]]*\)\]: \[running\]/\1/p')
  log "stop_camera: svcs=[$STOPPED_SVCS]"
  for s in $STOPPED_SVCS; do
    setprop ctl.stop "$s" >/dev/null 2>&1 || true
  done
  setprop ctl.stop vendor.camera-provider >/dev/null 2>&1 || true
  setprop ctl.stop cameraserver >/dev/null 2>&1 || true

  local i=0
  while [ "$i" -lt 6 ]; do
    if ! pidof vendor.qti.camera.provider-service_64 >/dev/null 2>&1 && \
       ! pidof cameraserver >/dev/null 2>&1; then
      break
    fi
    sleep 0.3 2>/dev/null || sleep 1
    i=$((i + 1))
  done

  killall -9 vendor.qti.camera.provider-service_64 android.hardware.camera.provider-service_64 provider@2.4-service_64 provider@2.7-service_64 cameraserver >/dev/null 2>&1 || true
  sleep 0.5 2>/dev/null || sleep 1
  log "stop_camera: done"
}

start_camera() {
  log "start_camera: begin"
  for s in ${STOPPED_SVCS:-}; do
    setprop ctl.start "$s" >/dev/null 2>&1 || true
  done
  setprop ctl.start vendor.camera-provider >/dev/null 2>&1 || true
  setprop ctl.start cameraserver >/dev/null 2>&1 || true

  local i=0 pid="" cams=""
  while [ "$i" -lt 20 ]; do
    pid=$(pidof vendor.qti.camera.provider-service_64 2>/dev/null || true)
    if [ -n "$pid" ]; then
      break
    fi
    sleep 0.4 2>/dev/null || sleep 1
    i=$((i + 1))
  done

  # Wait for cameraserver to finish enumerating cameras (up to ~7s) so MotionCam/diag sees cameras immediately
  i=0
  while [ "$i" -lt 14 ]; do
    cams=$(dumpsys media.camera 2>/dev/null | sed -n 's/^Number of camera devices: \([0-9][0-9]*\).*/\1/p' | head -n 1)
    if [ -n "$cams" ] && [ "$cams" -gt 0 ] 2>/dev/null; then
      break
    fi
    sleep 0.5 2>/dev/null || sleep 1
    i=$((i + 1))
  done
  log "start_camera: done provider_pid=[$pid] cameras_ready=[${cams:-0}]"
}

unmount_targets() {
  local seen=""
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"

    while grep -q "^${OLD_OVERLAY_TAG} ${real_dir} " /proc/mounts 2>/dev/null; do
      umount "$real_dir" >/dev/null 2>&1 || umount -l "$real_dir" >/dev/null 2>&1 || break
    done
    for tag in $TAGS; do
      umount_all_layers "$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      umount_all_layers "$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
    done
  done
  rm -rf /dev/mi13_dcg16_runtime >/dev/null 2>&1 || true
}

unmount_work() {
  umount_all_layers "$WORK"
  rmdir "$WORK" >/dev/null 2>&1 || true
}

ensure_work_tmpfs() {
  mkdir -p "$WORK"
  if is_mounted "$WORK"; then
    # Self-heal if an older v1.6 mount left $WORK superblock read-only
    mount -o remount,rw "$WORK" >/dev/null 2>&1 || {
      umount_all_layers "$WORK"
      mount -t tmpfs -o rw,mode=0755,rootcontext=u:object_r:vendor_file:s0 "$TMPFS_TAG" "$WORK" 2>/dev/null || \
        mount -t tmpfs -o rw,mode=0755 "$TMPFS_TAG" "$WORK" || {
          log "tmpfs remount/mount failed"
          return 1
        }
    }
  else
    mount -t tmpfs -o rw,mode=0755,rootcontext=u:object_r:vendor_file:s0 "$TMPFS_TAG" "$WORK" 2>/dev/null || \
      mount -t tmpfs -o rw,mode=0755 "$TMPFS_TAG" "$WORK" || {
        log "tmpfs mount failed"
        return 1
      }
  fi
  chcon u:object_r:vendor_file:s0 "$WORK" 2>/dev/null || true
  return 0
}

count_mounted() {
  local cnt=0 seen=""
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"
    for tag in $TAGS; do
      is_mounted "$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin" && cnt=$((cnt + 1))
      is_mounted "$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so" && cnt=$((cnt + 1))
    done
  done
  echo "$cnt"
}

stage_and_bind() {
  local src="$1" dst="$2" stage="$3" default_ctx="$4"
  local ctx rc src_sha dst_sha
  [ -f "$src" ] && [ -f "$dst" ] || return 1
  ctx=$(get_selinux_ctx "$dst")
  case "$ctx" in *:*:*) ;; *) ctx="$default_ctx" ;; esac

  rm -f "$stage" 2>/dev/null || true
  cp -f "$src" "$stage" || { log "cp failed: $src -> $stage"; return 1; }
  chmod 0644 "$stage"
  chown 0:0 "$stage" 2>/dev/null || true
  chcon "$ctx" "$stage" 2>/dev/null || chcon "$default_ctx" "$stage" 2>/dev/null || true
  mount --bind "$stage" "$dst"
  rc=$?
  # NOTE: Do NOT call `mount -o remount,ro,bind "$dst"` on Android toybox!
  # Toybox flips the entire backing tmpfs superblock ($WORK) to read-only, causing the 2nd file's `cp` to fail with EROFS.
  src_sha=$(sha_of "$src" || echo "?")
  dst_sha=$(sha_of "$dst" || echo "?")
  log "bind rc=$rc src=$src dst=$dst ctx=$ctx stage_ctx=$(get_selinux_ctx "$stage") sha_match=$([ "$src_sha" = "$dst_sha" ] && echo OK || echo MISMATCH)"
  [ "$rc" -eq 0 ] && [ "$src_sha" = "$dst_sha" ]
}

mount_mode() {
  local mode="$1" prof="${2:-50}" restart="${3:-1}"
  case "$prof" in
    50|30|30pda|30pdb) ;;
    *) echo "ERROR=invalid-profile:$prof (use 50, 30, 30pda, or 30pdb)" >&2; exit 1 ;;
  esac

  acquire_lock
  trap release_lock EXIT
  log "=== mount_mode mode=$mode prof=$prof ==="

  [ "$restart" = "1" ] && stop_camera
  unmount_targets
  ensure_work_tmpfs || { [ "$restart" = "1" ] && start_camera; echo "ERROR=mount-tmpfs-failed" >&2; exit 1; }

  local mounted=0 expected=0 seen="" used_variant="none"
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"

    for tag in $TAGS; do
      t_bin="$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      t_so="$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
      [ -f "$t_bin" ] || [ -f "$t_so" ] || continue

      variant=$(detect_rom_variant "$tag" "$t_so")
      used_variant="$variant"
      s_bin="$MODDIR/payload/$variant/sensormodule_dcg${prof}.bin"
      s_so="$MODDIR/payload/$variant/sensor_dcg.so"
      log "auto-selected variant=$variant (stock_bin=$(wc -c < "$t_bin" 2>/dev/null || echo 0)B stock_so=$(wc -c < "$t_so" 2>/dev/null || echo 0)B)"

      if [ "$mode" = "full" ] || [ "$mode" = "bin" ]; then
        if [ -f "$t_bin" ] && [ -f "$s_bin" ]; then
          expected=$((expected + 1))
          stage_and_bind "$s_bin" "$t_bin" "$WORK/${variant}_dcg${prof}.bin" "u:object_r:vendor_file:s0" && mounted=$((mounted + 1))
        fi
      fi
      if [ "$mode" = "full" ] || [ "$mode" = "so" ]; then
        if [ -f "$t_so" ] && [ -f "$s_so" ]; then
          expected=$((expected + 1))
          stage_and_bind "$s_so" "$t_so" "$WORK/${variant}_dcg.so" "u:object_r:vendor_file:s0" && mounted=$((mounted + 1))
        fi
      fi
    done
  done

  if [ "$mounted" -eq 0 ]; then
    log "WARNING: 0 files matched standard nuwa/ishtar semco names"
    unmount_targets
    unmount_work
    [ "$restart" = "1" ] && start_camera
    echo "STATE=off MOUNTED=0 HINT=run-dcg.sh-diag-to-check-actual-imx989-filenames"
    exit 0
  fi

  if [ "$mounted" -lt "$expected" ]; then
    log "ERROR: partial mount aborted (mounted=$mounted expected=$expected); rolling back to stock"
    unmount_targets
    unmount_work
    echo "off" > "$STATE_FILE"
    [ "$restart" = "1" ] && start_camera
    echo "STATE=off ERROR=partial-mount-aborted MOUNTED=${mounted}/${expected}" >&2
    exit 1
  fi

  echo "${mode}:${prof}:${used_variant}" > "$STATE_FILE"
  [ "$restart" = "1" ] && start_camera
  echo "STATE=on VARIANT=$used_variant MODE=$mode PROFILE=${prof}fps MOUNTED=$mounted/$expected VERIFIED=OK"
}

do_off() {
  local restart="${1:-1}"
  acquire_lock
  trap release_lock EXIT
  log "=== do_off ==="
  [ "$restart" = "1" ] && stop_camera
  unmount_targets
  unmount_work
  echo "off" > "$STATE_FILE"
  [ "$restart" = "1" ] && start_camera
  echo "STATE=off PROFILE=stock MOUNTED=$(count_mounted)"
}

do_status() {
  local cnt bin_desc="off" so_desc="off" seen="" live_sha p_sha
  cnt=$(count_mounted)
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    real_dir=$(readlink -f "$dir" 2>/dev/null || echo "$dir")
    case " $seen " in *" $real_dir "*) continue ;; esac
    seen="$seen $real_dir"
    for tag in $TAGS; do
      t_bin="$real_dir/com.qti.sensormodule.${tag}_semco_imx989_wide.bin"
      t_so="$real_dir/com.qti.sensor.${tag}_semco_imx989_wide.so"
      [ -f "$t_bin" ] || [ -f "$t_so" ] || continue
      if [ -f "$t_bin" ] && is_mounted "$t_bin"; then
        live_sha=$(sha_of "$t_bin" || echo "")
        bin_desc="mounted-unknown"
        for vdir in "$MODDIR/payload/${tag}_"*; do
          [ -d "$vdir" ] || continue
          vname=${vdir##*/}
          for pf in 50 30 30pda 30pdb; do
            p_sha=$(sha_of "$vdir/sensormodule_dcg${pf}.bin" || echo "")
            if [ -n "$live_sha" ] && [ "$live_sha" = "$p_sha" ]; then
              bin_desc="${vname}:${pf}"
            fi
          done
        done
      fi
      if [ -f "$t_so" ] && is_mounted "$t_so"; then
        live_sha=$(sha_of "$t_so" || echo "")
        so_desc="mounted-unknown"
        for vdir in "$MODDIR/payload/${tag}_"*; do
          [ -d "$vdir" ] || continue
          vname=${vdir##*/}
          p_sha=$(sha_of "$vdir/sensor_dcg.so" || echo "")
          if [ -n "$live_sha" ] && [ "$live_sha" = "$p_sha" ]; then
            so_desc="${vname}:OK"
          fi
        done
      fi
    done
  done
  if [ "$cnt" -gt 0 ]; then
    echo "STATE=on BIN=${bin_desc} SO=${so_desc} MOUNTED=$cnt"
  else
    echo "STATE=off PROFILE=stock MOUNTED=0"
  fi
}

do_dumpstock() {
  acquire_lock
  trap release_lock EXIT
  log "=== do_dumpstock ==="
  local was_on=0 prev=""
  if [ "$(count_mounted)" -gt 0 ]; then
    was_on=1
    prev=$(cat "$STATE_FILE" 2>/dev/null || echo "")
    stop_camera
    unmount_targets
    unmount_work
  fi
  mkdir -p "$DUMP_DIR"
  local copied=0
  for dir in $CAM_DIRS; do
    [ -d "$dir" ] || continue
    for f in "$dir"/*imx989* "$dir"/*IMX989*; do
      [ -f "$f" ] || continue
      cp -f "$f" "$DUMP_DIR/" && copied=$((copied + 1))
    done
  done
  ls -laZ "$DUMP_DIR" > "$DUMP_DIR/MANIFEST.txt" 2>&1 || true
  release_lock
  trap - EXIT
  if [ "$was_on" = "1" ] && [ -n "$prev" ]; then
    case "$prev" in
      full:30pda*) mount_mode full 30pda 1 >/dev/null 2>&1 || true ;;
      full:30pdb*) mount_mode full 30pdb 1 >/dev/null 2>&1 || true ;;
      full:30*)    mount_mode full 30    1 >/dev/null 2>&1 || true ;;
      full:50*)    mount_mode full 50    1 >/dev/null 2>&1 || true ;;
      bin:30*)  mount_mode bin  30 1 >/dev/null 2>&1 || true ;;
      bin:50*)  mount_mode bin  50 1 >/dev/null 2>&1 || true ;;
      so:*)     mount_mode so   30 1 >/dev/null 2>&1 || true ;;
      *)        start_camera ;;
    esac
  fi
  echo "DUMPED=$copied DIR=$DUMP_DIR"
}

do_diag() {
  mkdir -p "$(dirname "$DIAG_OUT")"
  {
    echo "================ MI13 IMX989 DCG16 DIAGNOSTIC REPORT (v1.8) ================"
    echo "Time       : $(ts)"
    echo "State      : $(do_status)"
    echo "Kernel     : $(uname -a 2>&1)"
    echo "SELinux    : $(getenforce 2>&1)"
    echo "Android    : $(getprop ro.build.version.release) (SDK $(getprop ro.build.version.sdk))"
    echo "MIUI/OS    : $(getprop ro.mi.os.version.name) / $(getprop ro.build.version.incremental)"
    echo "Fingerprint: $(getprop ro.build.fingerprint)"
    echo "Product    : vendor.device=$(getprop ro.product.vendor.device) device=$(getprop ro.product.device) model=$(getprop ro.product.model)"
    echo ""
    echo "--- 1. Camera IMX989 files & SELinux contexts ---"
    for dir in /odm/lib64/camera /vendor/lib64/camera /vendor/odm/lib64/camera; do
      echo "[DIR] $dir (real=$(readlink -f "$dir" 2>/dev/null || echo missing))"
      if [ -d "$dir" ]; then
        ls -laZ "$dir" 2>&1 | grep -iE "imx989|total" | head -n 30
        sha256sum "$dir"/com.qti.sensor*imx989* 2>/dev/null || true
      fi
    done
    echo ""
    echo "--- 2. Active PID-1 mounts (camera / ksu / mi13) ---"
    grep -iE "camera|mi13|dcg16|odm" /proc/1/mountinfo 2>&1 || grep -iE "camera|mi13|dcg16|odm" /proc/mounts 2>&1
    echo ""
    echo "--- 3. Running camera services & processes ---"
    getprop | grep -iE "init\.svc\..*camera" 2>&1
    ps -AZ 2>&1 | grep -iE "camera|provider" | head -n 20
    echo ""
    echo "--- 4. dumpsys media.camera (camera count & IDs) ---"
    dumpsys media.camera 2>&1 | grep -iE "Number of camera|Camera [0-9]|Device [0-9]|Facing|Physical|ERROR|unavailable|Status" | head -n 40
    echo ""
    echo "--- 5. dcg_ops.log (recent) ---"
    tail -n 50 "$LOG_FILE" 2>/dev/null || echo "(no ops log yet)"
    echo ""
    echo "--- 6. SELinux avc denials (camera/odm/tmpfs/mi13) ---"
    dmesg 2>/dev/null | grep -iE "avc:.*(camera|odm|mi13|dcg|vendor_file|tmpfs|overlay)" | tail -n 50
    echo ""
    echo "--- 7. logcat -b crash (native/CamX crashes) ---"
    logcat -b crash -d -v time 2>/dev/null | tail -n 80
    echo ""
    echo "--- 8. logcat CamX/CHX/PDAF/dlopen/ERROR (excluding UI/perf spam) ---"
    logcat -d -v time 2>/dev/null | grep -vE "PanelView|TaskView|perf-hal-servic|RenderThread|traced_producer" | grep -E "CamX|CHIUSECASE|CHX|CHICORE|sensormodule|imx989|IMX989|PDAF|pdlib|RawPlain16|dlopen|CANNOT LINK|linker|SIGSEGV|SIGABRT|FATAL|CameraProvider|hal_camera|chromatix|raw14|0x2d|0x2D|Probe|probe|roleId|roleid" | tail -n 160
  } > "$DIAG_OUT" 2>&1
  chmod 0644 "$DIAG_OUT" 2>/dev/null || true
  echo "DIAG_SAVED=$DIAG_OUT SIZE=$(wc -c < "$DIAG_OUT" 2>/dev/null || echo 0)"
}

CMD="${1:-status}"
case "$CMD" in
  on)        mount_mode full "${2:-50}" "${3:-1}" ;;
  off)       do_off "${2:-1}" ;;
  testbin)   mount_mode bin "${2:-30}" "${3:-1}" ;;
  testso)    mount_mode so  "${2:-30}" "${3:-1}" ;;
  toggle)
    if [ "$(count_mounted)" -gt 0 ]; then do_off 1; else mount_mode full "${2:-50}" 1; fi
    ;;
  status)    do_status ;;
  diag)      do_diag ;;
  dumpstock) do_dumpstock ;;
  *)
    echo "Usage: $0 {on [50|30|30pda|30pdb]|off|testbin [30|50]|testso|toggle|status|diag|dumpstock}" >&2
    exit 2
    ;;
esac
""")

    write_lf(MOD_DIR / "service.sh", r"""#!/system/bin/sh
MODDIR=${0%/*}
i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 60 ]; do
  sleep 1
  i=$((i + 1))
done
sleep 2
if [ -f "$MODDIR/.state" ]; then
  ST=$(cat "$MODDIR/.state" 2>/dev/null)
  case "$ST" in
    full:50*|on:50*)    sh "$MODDIR/dcg.sh" on 50 1 ;;
    full:30pda*)        sh "$MODDIR/dcg.sh" on 30pda 1 ;;
    full:30pdb*)        sh "$MODDIR/dcg.sh" on 30pdb 1 ;;
    full:30*|on:30*)    sh "$MODDIR/dcg.sh" on 30 1 ;;
  esac
fi
""")

    write_lf(MOD_DIR / "action.sh", r"""#!/system/bin/sh
MODDIR=${0%/*}
sh "$MODDIR/dcg.sh" toggle 50
""")

    write_lf(MOD_DIR / "webroot" / "index.html", r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>IMX989 DCG16 50fps 热切换 v1.8</title>
<style>
  :root { color-scheme: dark; }
  body { font-family: system-ui, -apple-system, sans-serif; background: #0f1115; color: #eceff4; margin: 0; padding: 16px; }
  .card { background: #181c24; border: 1px solid #2b3240; border-radius: 14px; padding: 14px; margin-bottom: 12px; }
  h1 { font-size: 17px; margin: 0 0 6px; }
  h2 { font-size: 14px; margin: 0 0 8px; color: #cbd2d9; }
  .sub { font-size: 12px; color: #9aa5b1; margin: 0; }
  .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-weight: 600; font-size: 12px; margin-top: 8px; }
  .on { background: #133b2a; color: #52e3a1; border: 1px solid #226649; }
  .off { background: #262a33; color: #cbd2d9; border: 1px solid #3c4352; }
  .btns { display: grid; gap: 8px; }
  .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  button { padding: 12px; border-radius: 10px; border: none; font-size: 14px; font-weight: 600; cursor: pointer; }
  .b50 { background: #2563eb; color: #fff; }
  .b30 { background: #0d9488; color: #fff; }
  .boff { background: #374151; color: #f3f4f6; }
  .bdiag { background: #b45309; color: #fff; }
  .bsub { background: #273042; color: #e2e8f0; font-size: 13px; }
  button:disabled { opacity: 0.5; }
  pre { background: #0b0d11; border: 1px solid #242a36; border-radius: 10px; padding: 10px; font-size: 12px; overflow-x: auto; white-space: pre-wrap; margin: 0; }
</style>
</head>
<body>
  <div class="card">
    <h1>IMX989 DCG16 热切换 v1.8</h1>
    <p class="sub">13 Pro / 13 Ultra 通用 · 保留 v1.7 稳定档 + PDAF 0x3087=0x32 A/B 对照测试</p>
    <div id="badge" class="badge off">检测状态中...</div>
  </div>

  <div class="card btns">
    <button class="b50" onclick="runCmd('on 50')">开启 DCG16 · 50fps 超频（v1.7 默认）</button>
    <button class="b30" onclick="runCmd('on 30')">开启 DCG16 · 30fps 稳健档（v1.7 默认）</button>
    <button class="boff" onclick="runCmd('off')">一键关闭 · 恢复原厂</button>
  </div>

  <div class="card btns">
    <h2>对焦跳焦修复测试（30fps 单变量 · 写 0x3087=0x32）</h2>
    <button class="bsub" onclick="runCmd('on 30pda')">AF 测试 A：0x3087=0x32 + DT32/14bit（X90 v2.5 同款）</button>
    <button class="bsub" onclick="runCmd('on 30pdb')">AF 测试 B：0x3087=0x32 + DT32/10bit（防 PDLib 崩溃对照）</button>
  </div>

  <div class="card btns">
    <h2>远程适配诊断工具（文件直出 /sdcard/Download/）</h2>
    <button class="bdiag" onclick="runCmd('diag')">1. 一键抓完整诊断日志 (mi13_dcg16_diag.txt)</button>
    <button class="bsub" onclick="runCmd('dumpstock')">2. 导出本机原厂 IMX989 文件 (mi13_stock_imx989/)</button>
    <div class="row2">
      <button class="bsub" onclick="runCmd('testbin 30')">A/B: 仅挂 .bin (30fps)</button>
      <button class="bsub" onclick="runCmd('testso')">A/B: 仅挂 .so</button>
    </div>
  </div>

  <div class="card">
    <pre id="log">Ready.</pre>
  </div>

<script>
const SCRIPT = "/data/adb/modules/mi13_imx989_dcg16/dcg.sh";
function execShell(cmd) {
  return new Promise((resolve, reject) => {
    if (typeof ksu !== "undefined" && ksu.exec) {
      const cb = "cb_" + Date.now() + "_" + Math.floor(Math.random() * 10000);
      window[cb] = (errno, stdout, stderr) => {
        delete window[cb];
        resolve({ errno, stdout: stdout || "", stderr: stderr || "" });
      };
      ksu.exec(cmd, "{}", cb);
    } else {
      reject(new Error("KernelSU WebUI API unavailable"));
    }
  });
}
function setBusy(b) {
  document.querySelectorAll("button").forEach(el => el.disabled = b);
}
function updateBadge(out) {
  const el = document.getElementById("badge");
  if (out.includes("STATE=on")) {
    el.className = "badge on";
    el.textContent = out.split("\n")[0];
  } else if (out.includes("STATE=off")) {
    el.className = "badge off";
    el.textContent = "原厂模式 (OFF)";
  }
}
async function runCmd(arg) {
  setBusy(true);
  document.getElementById("log").textContent = "执行中: dcg.sh " + arg + " ...";
  try {
    const r = await execShell(`sh ${SCRIPT} ${arg}`);
    const txt = (r.stdout + "\n" + r.stderr).trim();
    document.getElementById("log").textContent = txt || ("exit=" + r.errno);
    updateBadge(txt);
  } catch (e) {
    document.getElementById("log").textContent = String(e);
  } finally {
    setBusy(false);
  }
}
runCmd("status");
</script>
</body>
</html>
""")

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(MOD_DIR.rglob("*")):
            if fp.is_file():
                arc = fp.relative_to(MOD_DIR).as_posix()
                zf.write(fp, arc)

    zip_sha = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    print(f"\n=== BUILT KSU MODULE ZIP ===")
    print(f"Path   : {ZIP_PATH}")
    print(f"Size   : {ZIP_PATH.stat().st_size} bytes")
    print(f"SHA256 : {zip_sha}")


if __name__ == "__main__":
    build_ksu_module()
