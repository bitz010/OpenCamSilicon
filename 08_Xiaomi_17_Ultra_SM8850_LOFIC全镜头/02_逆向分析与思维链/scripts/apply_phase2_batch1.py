#!/usr/bin/env python3
"""Phase 2 Batch #1 patcher for X17 Unified v85 module:
1. com.qti.chi.override.isz.so: skip abort() on unmatched XCFA internal stream (fixes 0/2 & 5/2 crash).
2. camera.qcom.core.highres_hfr.so: keep 50MP/8K/HFR static cap unlocks + update availableMinFrameDurations with
   min(old, 1e9/fps) on duplicate (fmt, w, h) using the 160-byte unreachable code cave 0x54d8dc..0x54d97c,
   PLUS expose exact high-res [4]/[4,10] (4096 < w <= 8192), Tele M11 (4080x3072@60 [14]), and HFR [1] (h>=768,
   115..245fps) into SCALER_STREAM_CONFIGURATION_MAP via freed debug-log caves 0x54dcd4..0x54dd30 + 0x54dd84..0x54de00
   while keeping ALL 4 sensor .bin capability tables 100% stock OS4!
   (Renamed from legacy camera.qcom.core.200mp.so; ALL 200MP hacks are withdrawn to keep Stock Camera 200MP 100% native.)
3. All 4 sensor .bin tables: 100% STOCK OS4 +0x130 mode capabilities across Wide (43 modes), Tele (37 modes),
   Ultra (19 modes), and Front (8 modes) so Stock Xiaomi Camera DualSAT / Zoom / Leica Instant / ISZ / 50MP / 200MP
   never picks an unintended mode. Only Wide M05 (Cam 9 LOFIC 14+10/12/14 @ 60fps) and Tele M24 2-byte DT fix differ.
4. Recompute all SHA256 hashes across module_v85/profiles/*.plan (LF endings).
"""

from __future__ import annotations

import glob
import hashlib
import os
import shutil
import struct
import sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

sys.path.insert(0, r"<USER_HOME>\.codex\skills\android-cam-unlock-standalone\scripts")
from qti_v6_inspect import CamXv6Binary, camx_crc64

ROOT = Path(r"<WORK_ROOT>\module_v85")
BACKUP_ROOT = Path(r"<WORK_ROOT>\backup_phase1")
STOCK_CAMERA = Path(r"<STOCK_ODM>\lib64\camera")
STOCK_HW = Path(r"<STOCK_ODM>\lib64\hw")
MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def backup_once(path: Path) -> None:
    rel = path.relative_to(ROOT)
    dst = BACKUP_ROOT / rel
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dst)


def enc_b(pc: int, target: int) -> int:
    delta = target - pc
    assert delta % 4 == 0
    imm26 = (delta >> 2) & 0x3FFFFFF
    return 0x14000000 | imm26


def enc_bcond(pc: int, target: int, cond: int) -> int:
    delta = target - pc
    assert delta % 4 == 0
    imm19 = (delta >> 2) & 0x7FFFF
    return 0x54000000 | (imm19 << 5) | cond


def enc_cbz(pc: int, target: int, reg: int, is64: bool = False) -> int:
    delta = target - pc
    assert delta % 4 == 0
    imm19 = (delta >> 2) & 0x7FFFF
    op = 0xB4000000 if is64 else 0x34000000
    return op | (imm19 << 5) | reg


def enc_bl(pc: int, target: int) -> int:
    delta = target - pc
    assert delta % 4 == 0
    imm26 = (delta >> 2) & 0x3FFFFFF
    return 0x94000000 | imm26


def enc_adrp(pc: int, target_page: int, reg: int) -> int:
    assert (target_page & 0xFFF) == 0
    delta_pages = (target_page - (pc & ~0xFFF)) >> 12
    immlo = delta_pages & 0x3
    immhi = (delta_pages >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | (reg & 0x1F)


def disasm_check(data: bytes, base: int) -> list[str]:
    out = []
    for ins in MD.disasm(data, base):
        out.append(f"0x{ins.address:x}: {ins.bytes.hex():10s} {ins.mnemonic} {ins.op_str}")
    return out


def patch_chi_binary(stock_path: Path, p: Path, tag: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray(stock_path.read_bytes())
    assert len(buf) == 7902280

    # Phase 1: bypass MultiCamera/RealTimeMCX session guard when OpMode == 0 (single-cam 3rd-party / Cam 9).
    # Note: 0x512fcc (cbz w23, #0x512ffc) guarantees Stock Camera non-zero OpModes (0x9002 etc.) never hit 0x513000.
    assert buf[0x513000:0x513004] == bytes.fromhex("81feff54")
    assert buf[0x513018:0x51301C] == bytes.fromhex("8e040035")
    struct.pack_into("<I", buf, 0x513000, 0xD503201F)  # nop
    struct.pack_into("<I", buf, 0x513018, enc_b(0x513018, 0x5130A8))
    print(f"[{tag}] Applied Phase 1 OpMode==0 session guard bypass at 0x513000 (nop) and 0x513018 (b #0x5130a8)")

    # Phase 2 #1: skip the XCFA internal-stream abort + keep stream pointer vector synchronized,
    # STRICTLY gated to 3rd-party Camera2 ([0x7c2878] bit 2 == 0) so Stock Camera (e.g. 200MP 0x9004) stays 100% stock.
    assert buf[0x592024:0x592028] == bytes.fromhex("a73c0034")
    assert buf[0x59204C:0x592050] == bytes.fromhex("db010014")
    assert buf[0x592050:0x592054] == bytes.fromhex("5f031beb")  # cmp x26, x27
    assert buf[0x59217C:0x592180] == bytes.fromhex("c4f31f36")  # tbz w4, #3, #0x591ff4
    assert buf[0x5921FC:0x592200] == bytes.fromhex("04000014")  # b #0x59220c
    struct.pack_into("<I", buf, 0x59217C, enc_b(0x59217C, 0x591FF4))  # free 0x592180..0x5921ec (28 log slots)

    # Phase 2 #2: resolution-first selection when 4096<w<=8192 and cand cap & ~8 in {0x800, 0x900} (enums [4] / [4,10]),
    # plus 4:3@60fps [14] (Core cap & ~8 == 0x200), HFR [1] (Core cap & ~8 == 0x2), and GetSensorModeInfo 3rd-party high-res guard.
    fps_orig = bytes.fromhex(
        "b02248b9" "a33a40b9" "810e40fd" "1f020071" "6c00901a"
        "2140621e" "8001231e" "02d4a17e" "4020281e" "f8579f1a"
    )
    fps_patch = bytes.fromhex(
        "880240f9" "1f054071" "a80a0054" "e00315aa" "e10314aa"
        "8cf4ff97" "84ffff17" "a94241f8" "3f0108eb" "f8179f1a"
    )
    assert bytes(buf[0x5FEA3C:0x5FEA64]) == fps_orig
    assert buf[0x71C9F4:0x71C9F8] == bytes.fromhex("e30319aa")  # mov x3, x25
    buf[0x5FEA3C:0x5FEA64] = fps_patch
    # Combined CHI cave [0x5fcaa8, 0x5fcc70) assembled with explicit labels (no raw hex offsets):
    # - 0x5fcaa8..: IsMatchingMiCapability filter using real Core bitmasks (strip optional PDAF bit 3 0x8:
    #               HighRes [4]/[4,10] -> 0x800/0x900, 4:3@60 [14] -> 0x200, HFR [1] -> 0x2)
    # - res_first:  IsMatchingBestResolution >4096 guard (4096<w<=8192, candMask & ~8 in {0x800, 0x900})
    # - highres_guard: UsecaseSelector::GetSensorModeInfo (0x71c9f4) guard skipping w/h>>1 when w21>4096,
    #                  3rd-party flag set ([0x7c2878] bit 2 == 0), single physical cam, and IsISZ == 0
    # - ptr_push / ptr_finish: XCFA stream pointer helpers (0x592050, 0x5921fc)
    CAVE_BASE = 0x5FCAA8
    chi_insns: list[int] = []
    chi_labels: dict[str, int] = {}
    chi_fixups: list[tuple[int, str, str | int]] = []

    def c_pc() -> int:
        return CAVE_BASE + len(chi_insns) * 4

    def c_emit(word: int) -> None:
        chi_insns.append(word)

    def c_mark(name: str) -> None:
        chi_labels[name] = c_pc()

    def c_b(target: str | int) -> None:
        if isinstance(target, int):
            c_emit(enc_b(c_pc(), target))
        else:
            chi_fixups.append((len(chi_insns), "b", target))
            c_emit(0)

    def c_bcond(cond: int, target: str | int) -> None:
        if isinstance(target, int):
            c_emit(enc_bcond(c_pc(), target, cond))
        else:
            chi_fixups.append((len(chi_insns), f"bcond:{cond}", target))
            c_emit(0)

    def c_cbnz32(reg: int, target: str | int) -> None:
        if isinstance(target, int):
            delta = target - c_pc()
            assert delta % 4 == 0
            c_emit(0x35000000 | (((delta >> 2) & 0x7FFFF) << 5) | reg)
        else:
            chi_fixups.append((len(chi_insns), f"cbnz32:{reg}", target))
            c_emit(0)

    def c_tbnz(reg: int, bit: int, target: str | int) -> None:
        if isinstance(target, int):
            delta = target - c_pc()
            assert delta % 4 == 0
            op = 0xB7000000 if bit >= 32 else 0x37000000
            b5 = (bit >> 5) & 1
            b40 = bit & 0x1F
            c_emit(op | (b5 << 31) | (b40 << 19) | (((delta >> 2) & 0x3FFF) << 5) | reg)
        else:
            chi_fixups.append((len(chi_insns), f"tbnz:{reg}:{bit}", target))
            c_emit(0)

    # IsMatchingMiCapability cave entry (0x5fcaa8):
    # Note: 50MP/8K (>4096) fast-path is strictly gated to 3rd-party Camera2 ([0x7c2878] bit 2 == 0)
    # so Stock Xiaomi modes (e.g. Leica Instant) keep exact stock capability matching and never mis-pick M00.
    c_emit(0x927CF90B)          # and x11, x8, #0xfffffffffffffff7 (strip PDAF bit 3 0x8)
    c_emit(0x29400C22)          # ldp w2, w3, [x1]         (desired w, h)
    c_emit(0x29429404)          # ldp w4, w5, [x0, #0x14]  (cand w, h)
    c_emit(0x6B04005F)          # cmp w2, w4
    c_emit(0x7A450060)          # ccmp w3, w5, #0, eq
    c_bcond(1, "fallback_or_reject")  # b.ne fallback_or_reject
    c_emit(0x7140045F)          # cmp w2, #4096
    c_bcond(9, "check_sub4k")   # b.ls check_sub4k
    c_emit(enc_adrp(c_pc(), 0x7C2000, 12))  # adrp x12, #0x7c2000
    c_emit(0x3961E18C)                      # ldrb w12, [x12, #0x878]
    c_tbnz(12, 2, "stock_cap")              # tbnz w12, #2, stock_cap (Stock Camera -> stock cap match)
    c_emit(0x7140085F)          # cmp w2, #8192
    c_bcond(8, "fallback_or_reject")
    c_emit(0xF120017F)          # cmp x11, #0x800          (Core enum [4])
    c_bcond(0, "accept")        # b.eq accept
    c_emit(0xF124017F)          # cmp x11, #0x900          (Core enum [4, 10])
    c_bcond(0, "accept")        # b.eq accept
    c_b("fallback_or_reject")

    c_mark("check_sub4k")
    c_emit(0xFD400C20)          # ldr d0, [x1, #0x18]
    c_emit(0x1E640006)          # fcvtas w6, d0
    c_emit(0xB9482007)          # ldr w7, [x0, #0x820]
    c_cbnz32(7, "got_fps")      # cbnz w7, got_fps
    c_emit(0xB9403807)          # ldr w7, [x0, #0x38]
    c_mark("got_fps")
    c_emit(0x713FC05F)          # cmp w2, #0xff0  (4080)
    c_bcond(0, "chk_3072")      # b.eq chk_3072
    c_emit(0x7140045F)          # cmp w2, #0x1000 (4096)
    c_bcond(1, "chk_hfr")       # b.ne chk_hfr
    c_mark("chk_3072")
    c_emit(0x7130007F)          # cmp w3, #0xc00  (3072)
    c_bcond(1, "chk_hfr")       # b.ne chk_hfr
    c_emit(0x5100ECC9)          # sub w9, w6, #59
    c_emit(0x7100193F)          # cmp w9, #6
    c_bcond(8, "chk_hfr")       # b.hi chk_hfr
    c_emit(0x5100ECE9)          # sub w9, w7, #59
    c_emit(0x7100193F)          # cmp w9, #6
    c_bcond(8, "fallback_or_reject")
    c_emit(0xB940682C)          # ldr w12, [x1, #0x68]     (desired->hdr: 5 for Cam 9 DualSAT LOFIC+DCG, 0 for normal 4:3@60)
    c_cbnz32(12, "chk_3072_hdr")
    c_emit(0xF108017F)          # cmp x11, #0x200          (Core enum [14] -> Wide M23 / Tele M11)
    c_bcond(0, "accept")        # b.eq accept
    c_b("fallback_or_reject")
    c_mark("chk_3072_hdr")
    c_emit(0x7100159F)          # cmp w12, #5
    c_bcond(1, "fallback_or_reject")
    c_tbnz(8, 16, "accept")     # M05 (4096x3072@60 DCGPLUSVS, bit 16 = 0x10000)
    c_b("fallback_or_reject")

    c_mark("chk_hfr")
    c_emit(0x710C007F)          # cmp w3, #768
    c_bcond(3, "fallback_or_reject")
    c_emit(0x5101CCC9)          # sub w9, w6, #115
    c_emit(0x7102093F)          # cmp w9, #130
    c_bcond(8, "fallback_or_reject")
    c_emit(0x5101CCE9)          # sub w9, w7, #115
    c_emit(0x7102093F)          # cmp w9, #130
    c_bcond(8, "fallback_or_reject")
    c_emit(0x4B0600E9)          # sub w9, w7, w6
    c_emit(0x7100313F)          # cmp w9, #12
    c_bcond(9, "hfr_cap")       # b.ls hfr_cap
    c_emit(0x4B0700C9)          # sub w9, w6, w7
    c_emit(0x7100313F)          # cmp w9, #12
    c_bcond(8, "fallback_or_reject")
    c_mark("hfr_cap")
    c_emit(0xF100097F)          # cmp x11, #0x2            (Core enum [1])
    c_bcond(0, "accept")        # b.eq accept

    c_mark("fallback_or_reject")
    c_emit(0xF9401029)          # ldr x9, [x1, #0x20]  (reload x9, overwritten by w9 above)
    c_emit(0xD295684A)          # movz x10, #0xab42
    c_emit(0xF2A0002A)          # movk x10, #1, lsl #16
    c_emit(0xF2C01FEA)          # movk x10, #0xff, lsl #32
    c_emit(0xEA0A013F)          # tst x9, x10
    c_bcond(1, 0x5FC940)        # b.ne #0x5fc940 (stock mask check)
    c_tbnz(8, 0, "accept")      # tbnz w8, #0, accept

    c_mark("reject")
    c_emit(0x2A1F03F6)          # mov w22, wzr
    c_b(0x5FD034)
    c_mark("accept")
    c_emit(0x52800036)          # mov w22, #1
    c_b(0x5FD034)
    c_mark("stock_cap")
    c_emit(enc_cbz(c_pc(), 0x5FCC70, 9, is64=True))  # cbz x9, #0x5fcc70
    c_b(0x5FC940)

    # res_first: FindBestSensorMode >4096 guard (3rd-party Camera2 only)
    c_mark("res_first")
    c_emit(enc_adrp(c_pc(), 0x7C2000, 9))   # adrp x9, #0x7c2000
    c_emit(0x3961E129)                      # ldrb w9, [x9, #0x878]
    c_tbnz(9, 2, 0x5FEA48)                  # tbnz w9, #2, #0x5fea48 (Stock Camera -> stock FPS selector)
    c_emit(0x7140091F)          # cmp w8, #8192
    c_bcond(8, 0x5FEA48)        # b.hi #0x5fea48
    c_emit(0xF94022A9)          # ldr x9, [x21, #0x40]
    c_emit(0x927CF929)          # and x9, x9, #0xfffffffffffffff7
    c_emit(0xF120013F)          # cmp x9, #0x800
    c_bcond(0, 0x5FEA58)        # b.eq #0x5fea58
    c_emit(0xF124013F)          # cmp x9, #0x900
    c_bcond(0, 0x5FEA58)        # b.eq #0x5fea58
    c_b(0x5FEA48)

    # xcfa cave in freed log block [0x592180, 0x5921f0): 3rd-party bit-2 gated XCFA miss + pointer sync
    XCFA_BASE = 0x592180
    xcfa_insns: list[int] = []
    xcfa_labels: dict[str, int] = {}
    xcfa_fixups: list[tuple[int, str, str | int]] = []

    def x_pc() -> int:
        return XCFA_BASE + len(xcfa_insns) * 4

    def x_emit(word: int) -> None:
        xcfa_insns.append(word)

    def x_mark(name: str) -> None:
        xcfa_labels[name] = x_pc()

    def x_tbnz(reg: int, bit: int, target: str | int) -> None:
        if isinstance(target, int):
            delta = target - x_pc()
            assert delta % 4 == 0
            x_emit(0x37000000 | ((bit & 0x1F) << 19) | (((delta >> 2) & 0x3FFF) << 5) | reg)
        else:
            xcfa_fixups.append((len(xcfa_insns), f"tbnz:{reg}:{bit}", target))
            x_emit(0)

    def x_b(target: str | int) -> None:
        if isinstance(target, int):
            x_emit(enc_b(x_pc(), target))
        else:
            xcfa_fixups.append((len(xcfa_insns), "b", target))
            x_emit(0)

    x_mark("xcfa_miss")
    x_emit(enc_adrp(x_pc(), 0x7C2000, 16))
    x_emit(0x3961E210)          # ldrb w16, [x16, #0x878]
    x_tbnz(16, 2, 0x5927B8)     # Stock Camera (bit 2 == 1) -> stock XCFA abort/fallback
    x_b(0x591FF4)               # 3rd-party Camera2 -> skip unmatched XCFA internal stream

    x_mark("ptr_push")
    x_emit(enc_adrp(x_pc(), 0x7C2000, 16))
    x_emit(0x3961E210)          # ldrb w16, [x16, #0x878]
    x_tbnz(16, 2, "ptr_push_stock")
    x_emit(0x91411BF0)          # add x16, sp, #0x46, lsl #12
    x_emit(0x91374210)          # add x16, x16, #0xdd0
    x_emit(0xCB1C0351)          # sub x17, x26, x28
    x_emit(0xF9402A10)          # ldr x16, [x16, #0x50]
    x_emit(0x8B110610)          # add x16, x16, x17, lsl #1
    x_emit(0xF9000217)          # str x23, [x16]
    x_mark("ptr_push_stock")
    x_emit(0xEB1B035F)          # cmp x26, x27
    x_b(0x592054)

    x_mark("ptr_finish")
    x_emit(enc_adrp(x_pc(), 0x7C2000, 16))
    x_emit(0x3961E210)          # ldrb w16, [x16, #0x878]
    x_tbnz(16, 2, 0x59220C)     # Stock Camera -> unmodified stream pointer vector end
    x_emit(0xCB150350)          # sub x16, x26, x21
    x_emit(0xF9402B11)          # ldr x17, [x24, #0x50]
    x_emit(0x8B100631)          # add x17, x17, x16, lsl #1
    x_emit(0xF9002F11)          # str x17, [x24, #0x58]
    x_b(0x59220C)

    for idx, kind, tgt_ref in xcfa_fixups:
        pc = XCFA_BASE + idx * 4
        tgt = xcfa_labels[tgt_ref] if isinstance(tgt_ref, str) else tgt_ref
        if kind == "b":
            xcfa_insns[idx] = enc_b(pc, tgt)
        elif kind.startswith("tbnz:"):
            _, reg_s, bit_s = kind.split(":")
            reg, bit = int(reg_s), int(bit_s)
            delta = tgt - pc
            assert delta % 4 == 0
            xcfa_insns[idx] = 0x37000000 | ((bit & 0x1F) << 19) | (((delta >> 2) & 0x3FFF) << 5) | reg

    xcfa_cave = b"".join(struct.pack("<I", w) for w in xcfa_insns)
    assert XCFA_BASE + len(xcfa_cave) <= 0x5921F0, f"XCFA cave overflow: 0x{XCFA_BASE + len(xcfa_cave):x}"
    buf[0x592180:0x5921F0] = b"".join(struct.pack("<I", 0xD503201F) for _ in range((0x5921F0 - 0x592180) // 4))
    buf[0x592180:0x592180 + len(xcfa_cave)] = xcfa_cave

    # highres_guard: UsecaseSelector::GetSensorModeInfo (0x71c9f4) anti-halving guard for 3rd-party single-cam high-res (>4096)
    c_mark("highres_guard")
    c_emit(0x714006BF)          # cmp w21, #4096
    c_bcond(9, "do_halve")      # b.ls do_halve
    c_emit(enc_adrp(c_pc(), 0x7C2000, 8))   # adrp x8, #0x7c2000
    c_emit(0x3961E108)          # ldrb w8, [x8, #0x878]
    c_tbnz(8, 2, "do_halve")    # tbnz w8, #2, do_halve (bit 2 == 1 -> Stock Camera)
    c_emit(0xB96D2348)          # ldr w8, [x26, #0x2d20]
    c_emit(0x7100051F)          # cmp w8, #1
    c_bcond(1, "do_halve")      # b.ne do_halve
    c_emit(enc_adrp(c_pc(), 0x7C1000, 0))   # adrp x0, #0x7c1000
    c_emit(0x91052000)          # add x0, x0, #0x148
    c_emit(0xB96D3F41)          # ldr w1, [x26, #0x2d3c]
    c_emit(enc_bl(c_pc(), 0x745A60))        # bl IsInSensorZoomConfigurationNeeded
    c_cbnz32(0, "do_halve")     # cbnz w0, do_halve
    c_b(0x71C38C)               # keep full w21 x w20 in [x29, #-0xd0]
    c_mark("do_halve")
    c_emit(0xAA1903E3)          # mov x3, x25 (displaced from 0x71c9f4)
    c_b(0x71C9F8)               # original shifts

    # Resolve fixups inside CHI cave
    for idx, kind, tgt_ref in chi_fixups:
        pc = CAVE_BASE + idx * 4
        tgt = chi_labels[tgt_ref] if isinstance(tgt_ref, str) else tgt_ref
        if kind == "b":
            chi_insns[idx] = enc_b(pc, tgt)
        elif kind.startswith("bcond:"):
            chi_insns[idx] = enc_bcond(pc, tgt, int(kind.split(":")[1]))
        elif kind.startswith("cbnz32:"):
            reg = int(kind.split(":")[1])
            delta = tgt - pc
            assert delta % 4 == 0
            chi_insns[idx] = 0x35000000 | (((delta >> 2) & 0x7FFFF) << 5) | reg
        elif kind.startswith("tbnz:"):
            _, reg_s, bit_s = kind.split(":")
            reg, bit = int(reg_s), int(bit_s)
            delta = tgt - pc
            assert delta % 4 == 0
            op = 0xB7000000 if bit >= 32 else 0x37000000
            b5 = (bit >> 5) & 1
            b40 = bit & 0x1F
            chi_insns[idx] = op | (b5 << 31) | (b40 << 19) | (((delta >> 2) & 0x3FFF) << 5) | reg

    cave = b"".join(struct.pack("<I", w) for w in chi_insns)
    assert CAVE_BASE + len(cave) <= 0x5FCC70, f"CHI cave overflow: 0x{CAVE_BASE + len(cave):x}"
    assert buf[0x5FC93C:0x5FC940] == bytes.fromhex("a91900b4")
    assert buf[0x5FCAA4:0x5FCAA8] == bytes.fromhex("8b2c0036")
    struct.pack_into("<I", buf, 0x592024, enc_cbz(0x592024, xcfa_labels["xcfa_miss"], 7))
    struct.pack_into("<I", buf, 0x59204C, enc_b(0x59204C, xcfa_labels["xcfa_miss"]))
    struct.pack_into("<I", buf, 0x592050, enc_b(0x592050, xcfa_labels["ptr_push"]))
    struct.pack_into("<I", buf, 0x5921FC, enc_b(0x5921FC, xcfa_labels["ptr_finish"]))
    struct.pack_into("<I", buf, 0x5FEA44, enc_bcond(0x5FEA44, chi_labels["res_first"], 8))
    struct.pack_into("<I", buf, 0x71C9F4, enc_b(0x71C9F4, chi_labels["highres_guard"]))
    struct.pack_into("<I", buf, 0x5FC93C, enc_b(0x5FC93C, CAVE_BASE))
    struct.pack_into("<I", buf, 0x5FCAA4, enc_b(0x5FCAA4, 0x5FD034))
    buf[0x5FCAA8:0x5FCC70] = b"".join(struct.pack("<I", 0xD503201F) for _ in range((0x5FCC70 - 0x5FCAA8) // 4))
    buf[0x5FCAA8:0x5FCAA8 + len(cave)] = cave

    for address in (0x592024, 0x59204C, 0x592050, 0x5921FC, 0x5FC93C, 0x5FCAA4, 0x71C9F4):
        insn = list(MD.disasm(bytes(buf[address:address + 4]), address))[0]
        print(f"[{tag}] 0x{address:x}: {insn.bytes.hex()} {insn.mnemonic} {insn.op_str}")
    print(f"[{tag}] 0x5fea3c..0x5fea64 resolution-first patch:")
    for line in disasm_check(bytes(buf[0x5FEA3C:0x5FEA64]), 0x5FEA3C):
        print(" ", line)
    print(f"[{tag}] XCFA bit-2 gated cave ({len(xcfa_insns)} active insns, 0x{XCFA_BASE:x}..0x{XCFA_BASE+len(xcfa_cave):x}):")
    for line in disasm_check(bytes(buf[0x592180:0x5921F0]), 0x592180):
        print(" ", line)
    print(f"[{tag}] Combined CHI cave ({len(chi_insns)} active insns, 0x{CAVE_BASE:x}..0x{CAVE_BASE+len(cave):x}):")
    for line in disasm_check(bytes(buf[0x5FCAA8:0x5FCC70]), 0x5FCAA8):
        print(" ", line)

    final = bytes(buf)
    assert len(final) == 7902280
    assert hashlib.sha256(final).hexdigest() != hashlib.sha256(stock_path.read_bytes()).hexdigest()
    p.write_bytes(final)
    print(f"[{tag}] Final SHA256: {hashlib.sha256(final).hexdigest()}")


def patch_chi() -> None:
    """Patch both com.qti.chi.override.so and its early-loaded twin libchifeature2.so identically."""
    patch_chi_binary(
        STOCK_HW / "com.qti.chi.override.so",
        ROOT / "payload/chi/com.qti.chi.override.isz.so",
        "CHI",
    )
    patch_chi_binary(
        STOCK_HW.parent / "libchifeature2.so",
        ROOT / "payload/chi/libchifeature2.isz.so",
        "LIBCHI2",
    )

def patch_core() -> None:
    stock_core = Path(r"<STOCK_ODM>\lib64\hw\camera.qcom.core.so")
    old_200mp = ROOT / "payload/core/camera.qcom.core.200mp.so"
    if old_200mp.exists():
        old_200mp.unlink()
    p = ROOT / "payload/core/camera.qcom.core.highres_hfr.so"
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray(stock_core.read_bytes())

    # Phase 1+2 non-200MP high-res / active-array / cave-unlock edits:
    # CRITICAL: strictly gate maxW/maxH (0x54d51c) and active-array (0x54d58c) bypasses to w28 <= 8192 so S5KHPE 200MP
    # (16320x12288 > 8192) executes 100% unmodified stock filtering and Stock Camera 200MP (0x9004) works natively!
    assert buf[0x54D51C:0x54D520] == bytes.fromhex("6ceaff54"), f"Unexpected stock at 0x54d51c: {buf[0x54D51C:0x54D520].hex()}"
    assert buf[0x54D53C:0x54D540] == bytes.fromhex("21240054"), f"Unexpected stock at 0x54d53c: {buf[0x54D53C:0x54D540].hex()}"
    assert buf[0x54D548:0x54D54C] == bytes.fromhex("c1230054"), f"Unexpected stock at 0x54d548: {buf[0x54D548:0x54D54C].hex()}"
    assert buf[0x54D58C:0x54D590] == bytes.fromhex("28190037"), f"Unexpected stock at 0x54d58c: {buf[0x54D58C:0x54D590].hex()}"
    assert buf[0x54D8D8:0x54D8DC] == bytes.fromhex("010b0054"), f"Unexpected stock at 0x54d8d8: {buf[0x54D8D8:0x54D8DC].hex()}"
    assert buf[0x54D2A8:0x54D2B0] == bytes.fromhex("fff10071cc560054"), f"Unexpected at 0x54d2a8: {buf[0x54D2A8:0x54D2B0].hex()}"
    assert buf[0x54DB74:0x54DB78] == bytes.fromhex("40fdff34"), f"Unexpected at 0x54db74: {buf[0x54DB74:0x54DB78].hex()}"

    # Free log block 0x54d9c0..0x54da38 (30 slots) by redirecting 0x54d53c/0x54d548 straight to 0x54dd64, then emit w28<=8192 gates:
    struct.pack_into("<I", buf, 0x54D53C, enc_bcond(0x54D53C, 0x54DD64, 1))
    struct.pack_into("<I", buf, 0x54D548, enc_bcond(0x54D548, 0x54DD64, 1))
    gate_base = 0x54D9C0
    gate_words = [
        0x71400B9F,                                # 0x54d9c0 (gate_51c): cmp w28, #0x2000 (8192)
        enc_bcond(gate_base + 4, 0x54D268, 0xC),   # 0x54d9c4: b.gt #0x54d268 (keep stock skip if w > 8192)
        enc_b(gate_base + 8, 0x54D520),            # 0x54d9c8: b #0x54d520 (allow 50MP/8K <= 8192)
        0x71400B9F,                                # 0x54d9cc (gate_58c): cmp w28, #0x2000 (8192)
        enc_bcond(gate_base + 16, 0x54D8B0, 0xC),  # 0x54d9d0: b.gt #0x54d8b0 (keep stock active-array reject if w > 8192)
        enc_b(gate_base + 20, 0x54D590),           # 0x54d9d4: b #0x54d590 (allow 50MP/8K <= 8192)
    ]
    buf[0x54D9C0:0x54DA38] = b"".join(struct.pack("<I", 0xD503201F) for _ in range((0x54DA38 - 0x54D9C0) // 4))
    for i, w in enumerate(gate_words):
        struct.pack_into("<I", buf, gate_base + i * 4, w)
    struct.pack_into("<I", buf, 0x54D51C, enc_bcond(0x54D51C, 0x54D9C0, 0xC))  # b.gt gate_51c
    struct.pack_into("<I", buf, 0x54D58C, 0x37000000 | (0 << 19) | (((((0x54D9CC - 0x54D58C) >> 2) & 0x3FFF) << 5)) | 8)  # tbnz w8, #0, gate_58c
    print("[CORE] High-res <=8192 gate cave (0x54d9c0..0x54d9d8):")
    for line in disasm_check(bytes(buf[0x54D9C0:0x54D9D8]), 0x54D9C0):
        print(" ", line)
    struct.pack_into("<I", buf, 0x54D8D8, 0x14000058)  # b #0x54da38 (free 160B cave 0x54d8dc..0x54d97c)

    # 0. Raise outer loop >60fps cutoff to >245fps (cmp w15, #245; b.gt #0x54d26c) so 120/240fps enter while 480fps skips cleanly!
    struct.pack_into("<I", buf, 0x54D2A8, 0x7103D5FF)  # cmp w15, #0xf5
    struct.pack_into("<I", buf, 0x54D2AC, enc_bcond(0x54D2AC, 0x54D26C, 0xC))  # b.gt #0x54d26c
    d_60 = list(MD.disasm(bytes(buf[0x54D2A8:0x54D2B0]), 0x54D2A8))
    print(f"[CORE] 0x54d2a8..0x54d2b0 -> {'; '.join(x.mnemonic + ' ' + x.op_str for x in d_60)}")

    # Build 39-instruction code cave at 0x54d8dc..0x54d978 (strictly < 0x54d980!)
    # Condition codes: EQ=0, NE=1, LT=11(0xb), GE=10(0xa), LE=13(0xd)
    CAVE = 0x54D8DC
    DONE = 0x54DB1C

    # Placeholder-aware assembler
    insns: list[int] = []
    labels: dict[str, int] = {}
    fixups: list[tuple[int, str, str]] = []

    def cur_pc() -> int:
        return CAVE + len(insns) * 4

    def emit(word: int) -> None:
        insns.append(word)

    def mark(name: str) -> None:
        labels[name] = cur_pc()

    def emit_b(target_label_or_addr) -> None:
        if isinstance(target_label_or_addr, int):
            emit(enc_b(cur_pc(), target_label_or_addr))
        else:
            fixups.append((len(insns), "b", target_label_or_addr))
            emit(0)

    def emit_bcond(cond: int, target_label_or_addr) -> None:
        if isinstance(target_label_or_addr, int):
            emit(enc_bcond(cur_pc(), target_label_or_addr, cond))
        else:
            fixups.append((len(insns), f"bcond:{cond}", target_label_or_addr))
            emit(0)

    def emit_cbz(reg: int, target_label_or_addr) -> None:
        if isinstance(target_label_or_addr, int):
            emit(enc_cbz(cur_pc(), target_label_or_addr, reg, is64=False))
        else:
            fixups.append((len(insns), f"cbz:{reg}", target_label_or_addr))
            emit(0)

    # 1. Bit-depth check matching 0x54db78..0x54dbac:
    #    RAW10 (0x25) requires w19==10; RAW12 (0x26) requires w19==12; RAW14 (0x144) requires w19==14.
    emit(0xB9400342)  # ldr w2, [x26]           (also zero-extends to x2)
    emit(0x7100945F)  # cmp w2, #0x25
    emit(0x7A4A0A64)  # ccmp w19, #0xa, #4, eq  (if eq -> cmp w19,#10; else NZCV=4 -> Z=1)
    emit_bcond(1, DONE)  # b.ne #0x54db1c
    emit(0x7100985F)  # cmp w2, #0x26
    emit(0x7A4C0A64)  # ccmp w19, #0xc, #4, eq
    emit_bcond(1, DONE)  # b.ne #0x54db1c
    emit(0x7105105F)  # cmp w2, #0x144
    emit(0x7A4E0A64)  # ccmp w19, #0xe, #4, eq
    emit_bcond(1, DONE)  # b.ne #0x54db1c

    # 2. Compute new_dur = (int64)(1e9 / *(double*)(x23 + 0x10))
    emit(0xD2D9ACA1)  # mov x1, #0xcd6500000000
    emit(0xF2E839A1)  # movk x1, #0x41cd, lsl #48
    emit(0x9E670030)  # fmov d16, x1
    emit(0xFD400AE7)  # ldr d7, [x23, #0x10]
    emit(0x1E671A11)  # fdiv d17, d16, d7
    emit(0x9E780230)  # fcvtzs x16, d17
    emit(0xF100021F)  # cmp x16, #0
    emit_bcond(0xD, DONE)  # b.le #0x54db1c

    # 3. Load availableMinFrameDurations table pointer & count
    emit(0xB94153EB)  # ldr w11, [sp, #0x150]
    emit_cbz(11, DONE)  # cbz w11, #0x54db1c
    emit(0xF9410BE9)  # ldr x9, [sp, #0x210]
    emit(0xF940EFE4)  # ldr x4, [sp, #0x1d8]
    emit(0xF9400127)  # ldr x7, [x9]
    emit(0xF86458EC)  # ldr x12, [x7, w4, uxtw #3]
    emit(0xF94CF984)  # ldr x4, [x12, #0x19f0]
    emit(0xF9409BF1)  # ldr x17, [sp, #0x130]

    # 4. Scan entries: [fmt(u64), w(u64), h(u64), minDurNs(i64)] (stride 0x20)
    mark("loop")
    emit(0xA9400480)  # ldp x0, x1, [x4]
    emit(0xEB02001F)  # cmp x0, x2
    emit(0xFA510020)  # ccmp x1, x17, #0, eq    (if fmt==x2 -> cmp w, x17; else Z=0)
    emit_bcond(1, "next")  # b.ne next
    emit(0xA9411483)  # ldp x3, x5, [x4, #0x10]
    emit(0xEB1C007F)  # cmp x3, x28
    emit_bcond(1, "next")  # b.ne next
    emit(0xEB05021F)  # cmp x16, x5
    emit(0x9A85B205)  # csel x5, x16, x5, lt
    emit(0xF9000C85)  # str x5, [x4, #0x18]
    emit_b(DONE)      # b #0x54db1c

    mark("next")
    emit(0x91008084)  # add x4, x4, #0x20
    emit(0x7100056B)  # subs w11, w11, #1
    emit_bcond(1, "loop")  # b.ne loop
    emit_b(DONE)      # b #0x54db1c

    # Resolve internal fixups
    for idx, kind, lbl in fixups:
        pc = CAVE + idx * 4
        tgt = labels[lbl]
        if kind == "b":
            insns[idx] = enc_b(pc, tgt)
        elif kind.startswith("bcond:"):
            insns[idx] = enc_bcond(pc, tgt, int(kind.split(":")[1]))
        elif kind.startswith("cbz:"):
            insns[idx] = enc_cbz(pc, tgt, int(kind.split(":")[1]))

    end_addr = CAVE + len(insns) * 4
    print(f"[CORE] Code cave: {len(insns)} insns ({len(insns)*4} bytes), 0x{CAVE:x}..0x{end_addr:x} (limit 0x54d980)")
    assert end_addr <= 0x54D980, f"Code cave overflowed 0x54d980: 0x{end_addr:x}"

    cave_bytes = b"".join(struct.pack("<I", w) for w in insns)
    print("[CORE] Disassembly verification:")
    for line in disasm_check(cave_bytes, CAVE):
        print(" ", line)

    # Write cave and patch 0x54db74 -> cbz w0, #0x54d8dc
    buf[CAVE:end_addr] = cave_bytes
    # Fill remaining bytes up to 0x54d980 with NOP
    for a in range(end_addr, 0x54D980, 4):
        struct.pack_into("<I", buf, a, 0xD503201F)

    branch_in = enc_cbz(0x54DB74, CAVE, 0, is64=False)
    struct.pack_into("<I", buf, 0x54DB74, branch_in)
    d_in = list(MD.disasm(bytes(buf[0x54DB74:0x54DB78]), 0x54DB74))[0]
    print(f"[CORE] 0x54db74 -> {d_in.mnemonic} {d_in.op_str}")
    assert d_in.mnemonic == "cbz" and d_in.op_str == "w0, #0x54d8dc"

    # 3. Stock-capability SCALER_STREAM_CONFIGURATION_MAP exposure across freed debug-log caves:
    #    - 0x54d464..0x54d4d8 (29 slots = 116 B, freed when 0x54d460 -> b #0x54d4d8):
    #        * m05_guard (0x54d464): reject Wide M05 [8,22,25] from normal RAW enumeration
    #        * a1_tail (0x54d48c): cap14 upper fps<=65 + cap_cnt==1 guard
    #        * hfr_exact (0x54d4a4): exact cap_cnt==1 HFR [1] (h>=768, 115<=fps<=245) filter
    #        * a2_fps_hi (0x54d4c8): cap14 upper fps<=65 guard
    #    - 0x54dcd4..0x54dd30 (23 slots = 92 B, freed when 0x54dcd0 tbz -> b #0x54db1c):
    #        * CaveB: exact [4] / [4,10] (4096 < w <= 8192) -> accept, else dispatch CaveA2 at 0x54ddbc
    #    - 0x54dd84..0x54de00 (31 slots = 124 B, freed when 0x54d2ac no longer branches to 0x54dd84):
    #        * CaveA1 (0x54dd84): cap14 (4080x3072 @ 59..65fps, cap 17 clear, cnt==1) -> a1_tail -> 0x54d454
    #        * CaveA2 (0x54ddbc): Tele M11 [14] (4080x3072@59..65) & HFR [1] (via hfr_exact)
    #    - 0x54d99c: route non-SHDR normal path (b.ne #0x54dcd4) to CaveB; 0x54d9ac -> b.eq #0x54d464 (m05_guard)
    assert buf[0x54D380:0x54D384] == bytes.fromhex("00540054"), f"Unexpected at 0x54d380: {buf[0x54D380:0x54D384].hex()}"
    assert buf[0x54D39C:0x54D3A0] == bytes.fromhex("99020014"), f"Unexpected at 0x54d39c: {buf[0x54D39C:0x54D3A0].hex()}"
    assert buf[0x54D460:0x54D464] == bytes.fromhex("2b8c00f0"), f"Unexpected at 0x54d460: {buf[0x54D460:0x54D464].hex()}"
    assert buf[0x54D99C:0x54D9A0] == bytes.fromhex("011e0054"), f"Unexpected at 0x54d99c: {buf[0x54D99C:0x54D9A0].hex()}"
    assert buf[0x54D9AC:0x54D9B0] == bytes.fromhex("00050054"), f"Unexpected at 0x54d9ac: {buf[0x54D9AC:0x54D9B0].hex()}"
    assert buf[0x54DA48:0x54DA4C] == bytes.fromhex("a1180054"), f"Unexpected at 0x54da48: {buf[0x54DA48:0x54DA4C].hex()}"
    assert buf[0x54DCD0:0x54DCD4] == bytes.fromhex("61f20736"), f"Unexpected at 0x54dcd0: {buf[0x54DCD0:0x54DCD4].hex()}"

    shdr_cave_hex = (
        "e8c05fb81f0d0071012f0054e0044029e30840b91f2000712008567a6008597a"
        "c046005471010014ff0501718c4b0054e3c05fb87f040071214b0054edffff17"
        "1f050071a14500543f000c716b4500549fcc01712b4500549fd403716d2c0054"
        "260200149f0401710d2c005423020014"
    )
    cave_b_hex = (
        "42040035e07bc03d0000261e013c0c0ee30040b9e8c05fb87f10007161060054"
        "1f050071c00000541f090071e1020054e80440b91f290071810200541f044071"
        "490200541f084071080200544bffff17"
    )
    cave_a_hex = (
        "e2030035e07bc03d0000261e013c0c0ee90a40fd2f01781e03c03f517f781b72"
        "e10200543f003071a1020054ffed00716b020054b5fdff17e90a40fd2401781e"
        "7f040071e0b6ff547f38007161fcff541f05007121fcff5408c03f511f791b72"
        "c1fbff543f00307181fbff549fec0071aab6ff54d9ffff17"
    )

    def pad_nops(raw_b: bytes, start_a: int, limit_a: int) -> bytes:
        assert len(raw_b) <= limit_a - start_a
        pad = (limit_a - start_a - len(raw_b)) // 4
        return raw_b + b"".join(struct.pack("<I", 0xD503201F) for _ in range(pad))

    buf[0x54D464:0x54D4D8] = pad_nops(bytes.fromhex(shdr_cave_hex), 0x54D464, 0x54D4D8)
    buf[0x54DCD4:0x54DD30] = pad_nops(bytes.fromhex(cave_b_hex), 0x54DCD4, 0x54DD30)
    buf[0x54DD84:0x54DE00] = pad_nops(bytes.fromhex(cave_a_hex), 0x54DD84, 0x54DE00)

    struct.pack_into("<I", buf, 0x54D380, enc_bcond(0x54D380, 0x54DD84, 0))   # b.eq #0x54dd84
    struct.pack_into("<I", buf, 0x54D39C, enc_b(0x54D39C, 0x54DD84))          # b #0x54dd84
    struct.pack_into("<I", buf, 0x54D460, enc_b(0x54D460, 0x54D4D8))          # b #0x54d4d8 (skip SHDR debug log)
    struct.pack_into("<I", buf, 0x54D99C, enc_bcond(0x54D99C, 0x54DCD4, 1))   # b.ne #0x54dcd4 (CaveB!)
    struct.pack_into("<I", buf, 0x54D9AC, enc_bcond(0x54D9AC, 0x54D464, 0))   # b.eq #0x54d464 (M05 guard)
    struct.pack_into("<I", buf, 0x54DA48, enc_bcond(0x54DA48, 0x54DCD4, 1))   # b.ne #0x54dcd4 (CaveB)
    struct.pack_into("<I", buf, 0x54DCD0, enc_b(0x54DCD0, 0x54DB1C))          # b #0x54db1c (skip dump log)

    for tag, start_a, end_a in [
        ("SHDR_Cave(m05+a1_tail+hfr+a2_hi)", 0x54D464, 0x54D4D8),
        ("CaveA(cap14+a2_dispatch)", 0x54DD84, 0x54DE00),
        ("CaveB(non_normal+4_10)", 0x54DCD4, 0x54DD30),
    ]:
        print(f"[CORE] {tag} disassembly:")
        for line in disasm_check(bytes(buf[start_a:end_a]), start_a):
            print(" ", line)

    # 4. Keep quadra_cfa (82200002) and xiaomi.scaler (81ba0000) full-size entries (e.g. 16320x12288)
    #    even when exposeXiaomiFullSizeForQCFA=1 (+0x8e8 != 0), so Stock Camera PixelModule (200MP)
    #    continues selecting Tele cid=4 (16320x12288) instead of falling back to Wide cid=2 (8192x6144).
    assert buf[0x568EE0:0x568EE4] == bytes.fromhex("e3feff35"), f"Unexpected at 0x568ee0: {buf[0x568EE0:0x568EE4].hex()}"
    assert buf[0x5690A8:0x5690AC] == bytes.fromhex("2afe0736"), f"Unexpected at 0x5690a8: {buf[0x5690A8:0x5690AC].hex()}"
    struct.pack_into("<I", buf, 0x568EE0, 0xD503201F)  # nop (Front quadra_cfa + xiaomi.scaler)
    struct.pack_into("<I", buf, 0x5690A8, 0xD503201F)  # nop (Rear quadra_cfa + xiaomi.scaler)
    print("[CORE] Patched 0x568ee0 (Front) & 0x5690a8 (Rear) -> NOP (preserve 82200002 & 81ba0000 full-size with QCFA=1)")

    p.write_bytes(buf)
    print(f"[CORE] Final SHA256: {hashlib.sha256(buf).hexdigest()}")


def patch_sensor_bin(
    path: Path,
    mode_caps_overrides: dict[int, tuple[int, int]],
    mode_struct_overrides: dict[int, bytes] | None = None,
    scalar_vref_overrides: dict[int, int] | None = None,
    raw_u32_overrides: dict[int, int] | None = None,
) -> None:
    """mode_caps_overrides: {mode_index: (cap_cnt, cap_sym_id)}
    scalar_vref_overrides: {file_offset_of_vref: target_uint32_value}
    raw_u32_overrides: {file_offset: raw_u32_value}
    """
    backup_once(path)
    raw = bytearray((BACKUP_ROOT / path.relative_to(ROOT)).read_bytes())
    b = CamXv6Binary(bytes(raw), strict_crc=True)
    mode_sid = next(sid for sid in range(len(b.symbols)) if b.symbols[sid][1] >= 484 * 4 and b.symbols[sid][1] % 484 == 0)
    mbytes, moff = b.symbol(mode_sid)
    cnt = len(mbytes) // 484

    if mode_struct_overrides:
        for midx, mstruct in sorted(mode_struct_overrides.items()):
            assert len(mstruct) == 484 and 0 <= midx < cnt
            off = moff + midx * 484
            raw[off : off + 484] = mstruct

    if raw_u32_overrides:
        for foff, want_u32 in sorted(raw_u32_overrides.items()):
            struct.pack_into("<I", raw, foff, want_u32)

    if scalar_vref_overrides:
        val_to_sid: dict[int, int] = {}
        for off_s, sz_s, sid_s in b.symbols:
            if sz_s == 4:
                v_s = struct.unpack_from("<I", raw, b.data_start + off_s)[0]
                if v_s not in val_to_sid or sid_s < val_to_sid[v_s]:
                    val_to_sid[v_s] = sid_s
        for foff, want_val in sorted(scalar_vref_overrides.items()):
            assert want_val in val_to_sid, f"{path.name}: missing scalar 0x{want_val:x}"
            struct.pack_into("<I", raw, foff, val_to_sid[want_val])

    for midx, (ccnt, csid) in sorted(mode_caps_overrides.items()):
        assert 0 <= midx < cnt, f"{path.name}: mode {midx} out of range (cnt={cnt})"
        assert 0 <= csid < len(b.symbols), f"{path.name}: sym {csid} out of range"
        off = moff + midx * 484 + 0x130
        struct.pack_into("<II", raw, off, ccnt, csid)

    # Recompute CRC64 over declared body size
    body_size = struct.unpack_from("<I", raw, 0x1C)[0]
    assert body_size == len(raw) - 8
    new_crc = camx_crc64(bytes(raw[:body_size]))
    struct.pack_into("<Q", raw, body_size, new_crc)

    # Strict verify before writing!
    v = CamXv6Binary(bytes(raw), strict_crc=True)
    assert v.header["crc64"]["valid"]
    path.write_bytes(bytes(raw))
    print(f"[BIN] Patched {path.name}: modes {sorted(mode_caps_overrides.keys())} -> valid CRC64 {v.header['crc64']['stored']}")


def patch_sm8850() -> tuple[str, str]:
    stock = Path(r"<STOCK_ODM>\lib64\hw\camera.qcom.sm8850.so")
    dst = ROOT / "payload/hw/camera.qcom.sm8850.200mp.so"
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = stock.read_bytes()
    stock_sha = hashlib.sha256(raw).hexdigest()
    buf = bytearray(raw)

    assert buf[0x25F244:0x25F248] == bytes.fromhex("8a0c40b9"), f"Unexpected at 0x25f244: {buf[0x25F244:0x25F248].hex()}"
    assert buf[0x26BE6C:0x26BE70] == bytes.fromhex("880c40b9"), f"Unexpected at 0x26be6c: {buf[0x26BE6C:0x26BE70].hex()}"

    # Raise IPP Path input width limit from 14016 to 16384 (0x4000) for 200MP (16320x12288)
    struct.pack_into("<I", buf, 0x25F244, 0x5288000A)  # mov w10, #0x4000
    struct.pack_into("<I", buf, 0x26BE6C, 0x52880008)  # mov w8, #0x4000

    d1 = list(MD.disasm(bytes(buf[0x25F244:0x25F248]), 0x25F244))[0]
    d2 = list(MD.disasm(bytes(buf[0x26BE6C:0x26BE70]), 0x26BE6C))[0]
    print(f"[SM8850] 0x25f244 -> {d1.mnemonic} {d1.op_str}")
    print(f"[SM8850] 0x26be6c -> {d2.mnemonic} {d2.op_str}")
    assert d1.mnemonic == "mov" and d1.op_str == "w10, #0x4000"
    assert d2.mnemonic == "mov" and d2.op_str == "w8, #0x4000"

    dst.write_bytes(bytes(buf))
    new_sha = hashlib.sha256(buf).hexdigest()
    return new_sha, stock_sha


def mode_table(binary: bytes, symbol_id: int) -> tuple[bytes, int]:
    parsed = CamXv6Binary(binary, strict_crc=False)
    table, offset = parsed.symbol(symbol_id)
    assert len(table) % 484 == 0
    return table, offset


def stock_caps(binary: bytes, symbol_id: int) -> list[tuple[int, int]]:
    table, _ = mode_table(binary, symbol_id)
    return [struct.unpack_from("<II", table, off + 0x130) for off in range(0, len(table), 484)]


def finish_sensor_binary(raw: bytearray) -> bytes:
    body_size = struct.unpack_from("<I", raw, 0x1C)[0]
    assert body_size == len(raw) - 8
    struct.pack_into("<Q", raw, body_size, camx_crc64(bytes(raw[:body_size])))
    result = bytes(raw)
    checked = CamXv6Binary(result, strict_crc=True)
    assert checked.header["crc64"]["valid"]
    return result


def patch_all_sensors() -> None:
    modes_dir = ROOT / "payload/modes"
    sensor_specs = {
        "semco-wide-i": ("com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin", 73),
        "semco-tele-i": ("com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin", 67),
        "ofilm-ultra-i": ("com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin", 65),
        "sunny-front-i": ("com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin", 64),
    }
    stock = {
        directory: (STOCK_CAMERA / filename).read_bytes()
        for directory, (filename, _) in sensor_specs.items()
    }

    # Rebuild the six standard Wide variants from the exact stock OS4 container.
    # Only Mode 5 and the two release-specific symbols are copied from each variant.
    wide_dir = modes_dir / "semco-wide-i"
    standard_wide = (
        "wide_i_stock_14_10_30.bin",
        "wide_i_14_10_60.bin",
        "wide_i_14_12_30.bin",
        "wide_i_14_12_60.bin",
        "wide_i_14_14_30.bin",
        "wide_i_14_14_60.bin",
    )
    stock_wide = stock["semco-wide-i"]
    stock_modes, stock_modes_off = mode_table(stock_wide, 73)
    for name in standard_wide:
        target = wide_dir / name
        variant = CamXv6Binary(target.read_bytes(), strict_crc=True)
        variant_modes, variant_modes_off = mode_table(target.read_bytes(), 73)
        rebuilt = bytearray(stock_wide)
        rebuilt[stock_modes_off + 5 * 484:stock_modes_off + 6 * 484] = variant_modes[5 * 484:6 * 484]
        for symbol_id, expected_size in ((5625, 356), (5660, 12120)):
            source_symbol, _ = variant.symbol(symbol_id)
            destination_symbol, destination_off = variant.symbol(symbol_id)
            assert len(source_symbol) == expected_size
            assert len(destination_symbol) == expected_size
            rebuilt[destination_off:destination_off + expected_size] = source_symbol
        output = finish_sensor_binary(rebuilt)
        assert stock_caps(output, 73) == stock_caps(stock_wide, 73)
        assert len(output) == 2179662
        target.write_bytes(output)
        print(f"[BIN] Rebuilt {name} from stock OS4 ({len(output):,} B); copied Mode 5, sym 5625, sym 5660; stock caps retained")

    # Experimental DAG bins retain their pipeline data. Restore every capability
    # pair and Mode 23's full descriptor from stock, then recalculate CRC64.
    stock_table, stock_table_off = mode_table(stock_wide, 73)
    stock_cap_table = stock_caps(stock_wide, 73)
    for target in sorted(wide_dir.glob("wide_i_m*_dag_*.bin")):
        backup_once(target)
        source = bytearray(target.read_bytes())
        source_table, source_table_off = mode_table(bytes(source), 73)
        assert len(source_table) == len(stock_table) == 43 * 484
        for mode_index, (count, symbol_id) in enumerate(stock_cap_table):
            struct.pack_into("<II", source, source_table_off + mode_index * 484 + 0x130, count, symbol_id)
        source[source_table_off + 23 * 484:source_table_off + 24 * 484] = stock_table[23 * 484:24 * 484]
        output = finish_sensor_binary(source)
        assert stock_caps(output, 73) == stock_cap_table
        target.write_bytes(output)
        print(f"[BIN] Restored all 43 stock capability pairs and Mode 23 in {target.name}; CRC64 valid")

    # Tele contains only the two requested M24 data-type bytes on top of stock.
    tele = bytearray(stock["semco-tele-i"])
    assert len(tele) == 1202878
    assert tele[0xBF569] == 0x2B and tele[0xBF57E] == 0x0A
    tele[0xBF569], tele[0xBF57E] = 0x2D, 0x0E
    tele_output = finish_sensor_binary(tele)
    tele_dst = modes_dir / "semco-tele-i/tele_i_m24_dt45_fix.bin"
    tele_dst.parent.mkdir(parents=True, exist_ok=True)
    for stale in tele_dst.parent.glob("*.bin"):
        if stale != tele_dst:
            stale.unlink()
    tele_dst.write_bytes(tele_output)
    assert stock_caps(tele_output, 67) == stock_caps(stock["semco-tele-i"], 67)
    print(f"[BIN] Rebuilt {tele_dst.name} from stock OS4 ({len(tele_output):,} B); M24 DT bytes 0xbf569=0x2d, 0xbf57e=0x0e; all 37 caps stock")

    # Ultra is a byte-for-byte stock OS4 sensor module.
    ultra_dst = modes_dir / "ofilm-ultra-i/ultra_i_all_res.bin"
    ultra_dst.parent.mkdir(parents=True, exist_ok=True)
    ultra_dst.write_bytes(stock["ofilm-ultra-i"])
    assert stock_caps(ultra_dst.read_bytes(), 65) == stock_caps(stock["ofilm-ultra-i"], 65)
    print(f"[BIN] Copied stock OS4 Ultra ({len(stock['ofilm-ultra-i']):,} B); all 19 caps stock")

    # Front keeps its release stream data while restoring all eight stock cap pairs.
    front_dst = modes_dir / "sunny-front-i/front_i_m03_4x3_raw14_24fps.bin"
    front_dst.parent.mkdir(parents=True, exist_ok=True)
    front = bytearray(front_dst.read_bytes())
    front_table, front_off = mode_table(bytes(front), 64)
    stock_front_table, _ = mode_table(stock["sunny-front-i"], 64)
    assert len(front_table) == len(stock_front_table) == 8 * 484
    for mode_index, (count, symbol_id) in enumerate(stock_caps(stock["sunny-front-i"], 64)):
        struct.pack_into("<II", front, front_off + mode_index * 484 + 0x130, count, symbol_id)
    front_output = finish_sensor_binary(front)
    assert stock_caps(front_output, 64) == stock_caps(stock["sunny-front-i"], 64)
    front_dst.write_bytes(front_output)
    print(f"[BIN] Restored all 8 stock capability pairs in {front_dst.name}; CRC64 valid")

def update_all_plans() -> None:
    plans_dir = ROOT / "profiles"
    updated_files = 0
    updated_entries = 0
    libchi2_stock = STOCK_HW.parent / "libchifeature2.so"
    libchi2_dst = ROOT / "payload/chi/libchifeature2.isz.so"
    libchi2_stock_sha = hashlib.sha256(libchi2_stock.read_bytes()).hexdigest()
    libchi2_new_sha = hashlib.sha256(libchi2_dst.read_bytes()).hexdigest()
    for plan in sorted(plans_dir.glob("*.plan")):
        lines = plan.read_text(encoding="utf-8").splitlines()
        has_chi_override = any("/odm/lib64/hw/com.qti.chi.override.so" in l for l in lines)
        has_libchi2 = any("/odm/lib64/libchifeature2.so" in l for l in lines)
        new_lines = []
        changed = False
        for line in lines:
            if not line.strip() or line.lstrip().startswith("#"):
                new_lines.append(line)
                continue
            if "camera.qcom.sm8850.200mp.so" in line or "/odm/lib64/hw/camera.qcom.sm8850.so" in line:
                changed = True
                continue
            if "payload/core/camera.qcom.core.200mp.so" in line:
                line = line.replace("payload/core/camera.qcom.core.200mp.so", "payload/core/camera.qcom.core.highres_hfr.so")
                changed = True
            parts = line.split()
            if len(parts) == 5 and parts[0] in ("bind", "file") and parts[2].startswith("payload/"):
                kind, target, src_rel, old_sha, stock_sha = parts
                src_path = ROOT / src_rel
                if src_path.is_file():
                    new_sha = hashlib.sha256(src_path.read_bytes()).hexdigest()
                    if new_sha != old_sha:
                        changed = True
                        updated_entries += 1
                    new_lines.append(f"{kind} {target} {src_rel} {new_sha} {stock_sha}")
                else:
                    print(f"[WARN] Missing plan payload {src_rel} in {plan.name}")
                    new_lines.append(line)
                if target == "/odm/lib64/hw/com.qti.chi.override.so" and has_chi_override and not has_libchi2:
                    new_lines.append(
                        f"bind /odm/lib64/libchifeature2.so payload/chi/libchifeature2.isz.so {libchi2_new_sha} {libchi2_stock_sha}"
                    )
                    has_libchi2 = True
                    changed = True
                    updated_entries += 1
            else:
                new_lines.append(line)
        # Always write with LF
        plan.write_bytes(("\n".join(new_lines) + "\n").encode("utf-8"))
        if changed:
            updated_files += 1
    print(f"[PLAN] Updated {updated_entries} SHA entries across {updated_files} profile plans (LF normalized).")


def patch_camx_configs() -> None:
    """Ensure exposeXiaomiFullSizeForQCFA=1 is present in all camxoverridesettings_*.txt for 50MP Camera2 maxRes."""
    camx_dir = ROOT / "payload/camx"
    for cfg in sorted(camx_dir.glob("camxoverridesettings_*.txt")):
        lines = [l for l in cfg.read_text(encoding="utf-8").splitlines() if not l.strip().startswith("exposeXiaomiFullSizeForQCFA=")]
        lines.append("exposeXiaomiFullSizeForQCFA=1")
        cfg.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
        print(f"[CAMX] Ensured exposeXiaomiFullSizeForQCFA=1 in {cfg.name}")
        assert "exposeXiaomiFullSizeForQCFA=1" in cfg.read_text(encoding="utf-8").splitlines()


def main() -> None:
    patch_chi()
    patch_core()
    # Stock /odm/lib64/hw/camera.qcom.sm8850.so is intentionally left untouched to preserve dual-IFE 200MP.
    patch_all_sensors()
    patch_camx_configs()
    update_all_plans()
    print("\nALL PHASE 2 PATCHES APPLIED & VERIFIED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
