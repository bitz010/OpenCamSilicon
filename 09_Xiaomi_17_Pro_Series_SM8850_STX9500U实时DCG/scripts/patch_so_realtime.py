#!/usr/bin/env python3
"""Inject position-independent ARM64 real-time DCG ratio & LOFIC floor code cave
into both Xiaomi 17 Pro (pandora, OS4.0.10.0.XBLCNXM) STX9500U sensor drivers
(Ofilm wide_i.so & Sunny wide_ii.so).
"""
from __future__ import annotations

import hashlib
import os
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NDK_BIN = Path(os.environ.get("ANDROID_NDK_LLVM_BIN", "android-ndk-llvm-bin"))
CLANG = NDK_BIN / "clang.exe"
OBJCOPY = NDK_BIN / "llvm-objcopy.exe"
OBJDUMP = NDK_BIN / "llvm-objdump.exe"
READELF = NDK_BIN / "llvm-readelf.exe"

CAVE_SRC = ROOT / "pandora_dcg_cave.S"
CAVE_OBJ = ROOT / "pandora_dcg_cave.o"
CAVE_BIN = ROOT / "pandora_dcg_cave.bin"

CAM_DIR = ROOT / "odm-camera/lib64/camera"
POP_DIR = ROOT / "popsicle_stock/dcg-popsicle-stock"
OUT_PAYLOAD = ROOT / "ksu_dcg16_lock/module/payload"

CAVE_VADDR = 0x7C10
CAVE_BUDGET = 0x8000 - CAVE_VADDR  # 1008 bytes

STOCK_TARGETS = {
    "com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so": (
        CAM_DIR / "com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so",
        "ca275ea78439c766822c67e7264d13b52a15a05d14739a3d42416d366b85c475",
    ),
    "com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so": (
        CAM_DIR / "com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so",
        "a1fee4e705d723976fe4da80c9d2a574ac3d59d02569b1eb188edc39ddeee2c6",
    ),
    "com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so": (
        POP_DIR / "com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so",
        "2c835e8d04485443f0c276bf7169ecef27b355c71d0b361ac04ed7ed854f5855",
    ),
    "com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so": (
        POP_DIR / "com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so",
        "01669408839abd7bc498a085171c695b912b8f2ba8e87a994957994993a43aac",
    ),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode_bl(pc: int, target: int) -> bytes:
    delta = target - pc
    assert delta % 4 == 0, f"unaligned bl delta {delta}"
    imm26 = delta >> 2
    assert -(1 << 25) <= imm26 < (1 << 25), f"bl out of range: {delta}"
    insn = 0x94000000 | (imm26 & 0x03FFFFFF)
    return struct.pack("<I", insn)


def build_cave() -> tuple[bytes, dict[str, int]]:
    subprocess.check_call([
        str(CLANG), "--target=aarch64-linux-android35", "-c", str(CAVE_SRC), "-o", str(CAVE_OBJ)
    ])
    subprocess.check_call([
        str(OBJCOPY), "-O", "binary", "-j", ".text", str(CAVE_OBJ), str(CAVE_BIN)
    ])
    relocs = subprocess.check_output([str(READELF), "-r", str(CAVE_OBJ)], text=True)
    assert "There are no relocations" in relocs, f"Unexpected relocations in cave:\n{relocs}"

    syms: dict[str, int] = {}
    sym_out = subprocess.check_output([str(READELF), "-s", str(CAVE_OBJ)], text=True)
    for line in sym_out.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[7] in ("cave_dcg_s8", "cave_dcg_s9", "cave_lofic_min"):
            syms[parts[7]] = int(parts[1], 16)
    assert set(syms) == {"cave_dcg_s8", "cave_dcg_s9", "cave_lofic_min"}, f"Missing symbols: {syms}"

    cave_bytes = CAVE_BIN.read_bytes()
    assert 0 < len(cave_bytes) <= CAVE_BUDGET, f"Cave too large: {len(cave_bytes)} > {CAVE_BUDGET}"
    return cave_bytes, syms


def patch_driver(so_name: str, src: Path, expected_stock_sha: str, cave_bytes: bytes, syms: dict[str, int]) -> str:
    raw = src.read_bytes()
    actual_sha = sha256(raw)
    assert actual_sha == expected_stock_sha, f"{so_name} stock SHA mismatch: {actual_sha}"

    buf = bytearray(raw)
    # 1. Verify zero padding at 0x7C10..0x8000 and inject cave
    assert all(b == 0 for b in buf[CAVE_VADDR:0x8000]), f"{so_name}: cave area not zero!"
    buf[CAVE_VADDR : CAVE_VADDR + len(cave_bytes)] = cave_bytes

    # 2. Extend PT_LOAD[2] (R-X segment @ PHDR offset 0xB0) p_filesz & p_memsz from 0x3C08 -> 0x4000
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from("<IIQQQQQQ", buf, 0xB0)
    assert (p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz, p_align) == (1, 5, 0x4000, 0x4000, 0x3C08, 0x3C08, 0x4000)
    struct.pack_into("<QQ", buf, 0xB0 + 32, 0x4000, 0x4000)

    # 3. Apply 5 surgical 4-byte instruction patches in CalculateExposure
    hooks = [
        # Pure DCG join #1 & #2: `ldr s6, [x21]` -> `bl cave_dcg_s8`
        (0x4374, bytes.fromhex("a60240bd"), encode_bl(0x4374, CAVE_VADDR + syms["cave_dcg_s8"])),
        (0x44C8, bytes.fromhex("a60240bd"), encode_bl(0x44C8, CAVE_VADDR + syms["cave_dcg_s8"])),
        # LOFIC DCG ratio join: `mov w10, #0x437f0000` -> `bl cave_dcg_s9`
        (0x46DC, bytes.fromhex("ea6fa852"), encode_bl(0x46DC, CAVE_VADDR + syms["cave_dcg_s9"])),
        # LOFIC min analog gain floor: `fmov s24, w10` -> `bl cave_lofic_min`
        (0x4888, bytes.fromhex("5801271e"), encode_bl(0x4888, CAVE_VADDR + syms["cave_lofic_min"])),
        # LOFIC Q7 floor compare: `cmp w13, #0xb3` (7102cdbf) -> `cmp w13, w11` (6b0b01bf)
        (0x48B8, bytes.fromhex("bfcd0271"), bytes.fromhex("bf010b6b")),
    ]
    for addr, old_b, new_b in hooks:
        cur = bytes(buf[addr : addr + 4])
        assert cur == old_b, f"{so_name} @{hex(addr)}: got {cur.hex()}, expected {old_b.hex()}"
        buf[addr : addr + 4] = new_b

    dst = OUT_PAYLOAD / so_name
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(buf)
    patched_sha = sha256(bytes(buf))
    print(f"[PATCH v2] {so_name}: stock={actual_sha[:16]} -> realtime={patched_sha[:16]} (cave={len(cave_bytes)}B)")

    for start, stop in (("0x4370", "0x437c"), ("0x44c4", "0x44d0"), ("0x46d8", "0x46e4"), ("0x4884", "0x4890"), ("0x48b4", "0x48c0")):
        dis = subprocess.check_output(
            [str(OBJDUMP), "-d", f"--start-address={start}", f"--stop-address={stop}", str(dst)],
            text=True,
            errors="ignore",
        )
        for ln in dis.splitlines():
            if ln.strip().startswith(("437", "44c", "46d", "488", "48b")):
                print("  " + ln.strip())
    return patched_sha


def main() -> dict[str, str]:
    cave_bytes, syms = build_cave()
    print(f"Cave built: {len(cave_bytes)} bytes, entries={ {k: hex(CAVE_VADDR + v) for k, v in syms.items()} }")
    out: dict[str, str] = {}
    for so_name, (src_path, stock_sha) in STOCK_TARGETS.items():
        out[so_name] = patch_driver(so_name, src_path, stock_sha, cave_bytes, syms)
    return out


if __name__ == "__main__":
    main()
