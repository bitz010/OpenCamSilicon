import argparse
from contextlib import contextmanager
import errno
import hashlib
import io
import json
import lzma
import math
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib


REL_DIR = Path(__file__).resolve().parent
V37_ZIP = REL_DIR / "archive" / "dcg16_50mp-v3.7.zip"
V37_SHA256 = "dcf53a262b2957450661d0b6c035139e7b4963a0654491f814355d02209f7cd4"
MOD_DIR = REL_DIR / "dcg16_50mp"
RELEASE_NAME = "dcg16_50mp-v3.9.zip"
HELPER_NAME = "x90_dcg_helper1.ko"
DEFAULT_HELPER_KO = REL_DIR.parent / "04_内核驱动源码" / HELPER_NAME
# Set only from the independently verified production build.
APPROVED_HELPER_SHA256 = "ebb0fd4d0181f2e2bd9df9b3a385053414bef85610298be18de116efd846d571"
REJECTED_HELPER_HASHES = {
    "d5389ca745b772d73264b371c484114befa88d97ba79e3a1cec33740c5d14571": "archived v3.7 helper",
    "f1e62dcee9aa4eeb802a0f950c6f5c2226e0a15a39a1c15fadfb197ab0fa0b69": "wrong-rate 60/80 fps helper",
}
CAM_LIB = "libcam.halisp.imp.v4l2.so"
CCD_LIB = "libccd.so"
FEATURE_LIB = "libmtkcam_hal_core_featurepolicy.so"
METASTORE_LIB = "libmtkcam_metastore.so"
BASELINE_LIBRARIES = {
    CCD_LIB: (581224, "35a6d9899b4d544657e220f567b1a2314ce42e140bde9c7f70b138092e714023"),
    CAM_LIB: (3428656, "a0f10bf8ba922a17c8dc10889bb4cc9030de6a89c29f60b7e75cd6c7670205a8"),
    FEATURE_LIB: (1116912, "498adcc31e5bb494a09bee946e0beb926397a812b15ddf9139a2b322fc71129b"),
    METASTORE_LIB: (1679360, "224787e3066d248c613cf5ee2ebf944a2bea72e8f56343f5294d515a6a39180c"),
}
LIBRARY_HASHES = {
    CCD_LIB: "fc0de5091ae3b7bc75f7a3bb64afefd2ec72a07a9a7ff636443e3e151b6a3fab",
    CAM_LIB: "54c4331704b47ed0c90f4730a2e07d443d21deecb5cd957348f7d00b2fffc3b9",
    FEATURE_LIB: "23b874c4b5dd291c325148ef8141685e3db3af751c42542985ff797b8da8cea0",
    METASTORE_LIB: "0e8b8ccb42f5d16234e950c289410cba5adda352e862fea061b00ec3c001083f",
}
PAYLOAD_FILES = (
    "StaticProjectConfig.json",
    "calibrate-motioncam",
    "libcam.afmgr.so",
    "libcam.hal3a.afassitmgr.so",
    "libcam.hal3a.v3.ae.v4l2.so",
    "libcam.hal3a.v3.dng.so",
    "libcam.halisp.imp.v4l2.so",
    "libcam.halisp.v4l2.so",
    "libcam.halsensor.so",
    "libcameracustom.so",
    "libccd.so",
    "libfeature.mcnr.so",
    "libmtkcam.logicalmodule.so",
    "libmtkcam_hal_android_device.so",
    "libmtkcam_hal_core_featurepolicy.so",
    "libmtkcam_hal_core_utils.so",
    "libmtkcam_metastore.so",
    "libvcf_platform.so",
    "media_codecs_c2.xml",
    HELPER_NAME,
)
MODULE_ROOT_FILES = ("customize.sh", "dcg.sh", "device.sh", "hot-install.sh", "motioncam.sh", "skip_mount")
NDK_BIN = (
    Path(os.environ.get(
        "ANDROID_NDK_HOME",
        Path(os.environ.get("ANDROID_HOME", Path.home() / "Android" / "Sdk")) / "ndk" / "29.0.14206865",
    )) / "toolchains/llvm/prebuilt/windows-x86_64/bin"
)
NOP_WORD = 0xd503201f
NOP = struct.pack("<I", NOP_WORD)
CAVE_START = 0x319340
CAVE_END = 0x319ff0


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def asm_aarch64(code, *, disassemble=False):
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "t.s"
        obj = source.with_suffix(".o")
        binary = source.with_suffix(".bin")
        source.write_text(".text\n" + code + "\n", encoding="ascii")
        subprocess.run(
            [NDK_BIN / "clang.exe", "--target=aarch64-linux-android33", "-c",
             source, "-o", obj], check=True,
        )
        if disassemble:
            return subprocess.check_output(
                [NDK_BIN / "llvm-objdump.exe", "-d", "--no-show-raw-insn", obj],
                text=True,
            )
        subprocess.run(
            [NDK_BIN / "llvm-objcopy.exe", "-O", "binary", "-j", ".text", obj, binary],
            check=True,
        )
        return binary.read_bytes()


def checked_immediate(src, dst, bits, scale):
    if (src | dst) & 3:
        raise RuntimeError(f"Unaligned AArch64 address: {src:#x} -> {dst:#x}")
    imm = (dst - src) // scale
    if not -(1 << (bits - 1)) <= imm < (1 << (bits - 1)):
        raise RuntimeError(f"AArch64 immediate out of range: {src:#x} -> {dst:#x}")
    return imm & ((1 << bits) - 1)


def encode_b(src, dst, link=False):
    return struct.pack("<I", (0x94000000 if link else 0x14000000)
                       | checked_immediate(src, dst, 26, 4))


def encode_bcond(src, dst, cond):
    if not 0 <= cond <= 15:
        raise RuntimeError(f"Invalid branch condition: {cond}")
    return struct.pack("<I", 0x54000000 | (checked_immediate(src, dst, 19, 4) << 5) | cond)


def encode_cbz(src, dst, reg, is64=True):
    if not 0 <= reg <= 31:
        raise RuntimeError(f"Invalid CBZ register: {reg}")
    return struct.pack("<I", (0xb4000000 if is64 else 0x34000000)
                       | (checked_immediate(src, dst, 19, 4) << 5) | reg)


def encode_adr(pc, target, reg):
    return encode_adr_immediate(0x10000000, checked_immediate(pc, target, 21, 1), reg)


def encode_adrp(pc, target_page, reg):
    if pc & 3 or target_page & 0xfff:
        raise RuntimeError(f"Unaligned ADRP address: {pc:#x} -> {target_page:#x}")
    imm = checked_immediate(pc & ~0xfff, target_page, 21, 4096)
    return encode_adr_immediate(0x90000000, imm, reg)


def encode_adr_immediate(opcode, imm, reg):
    if not 0 <= reg <= 31:
        raise RuntimeError(f"Invalid ADR/ADRP register: {reg}")
    return struct.pack("<I", opcode | ((imm & 3) << 29) | ((imm >> 2) << 5) | reg)


def write_slice(buf, start, end, data):
    if not 0 <= start <= end <= len(buf) or end - start != len(data):
        raise RuntimeError(f"Invalid write at {start:#x}:{end:#x} ({len(data)} bytes)")
    buf[start:end] = data


def relocate(code, pc, *, nops=(), adrs=()):
    words = [word for word, in struct.iter_unpack("<I", code)]
    for name, offsets, encoders in (
        ("NOP", [i * 4 for i, word in enumerate(words) if word == NOP_WORD], nops),
        ("ADR", [i * 4 for i, word in enumerate(words) if word & 0x9f000000 == 0x10000000], adrs),
    ):
        if len(offsets) != len(encoders):
            raise RuntimeError(f"{pc:#x}: expected {len(encoders)} {name}s, found {len(offsets)}")
        for offset, encode in zip(offsets, encoders):
            write_slice(code, offset, offset + 4, encode(pc + offset))
    return code


TM_SAN_ASM = """
    // x1/x2 are fixed-capacity float arrays, x3 is their point count.
    // w14 tells the wrapper whether it can safely call the setter.
    mov x15, x30
    mov w14, #0
    cbz x0, null_argument
    cbz x1, null_argument
    cbz x2, null_argument
    cbz x3, null_argument
    mov w14, #1
    ldr w4, [x3]
    sub w5, w4, #2
    cmp w5, #99
    b.hi fallback_identity

    fmov s17, #1.0
    fmov s18, wzr
    mov w6, #0x7f800000
    fmov s19, w6
    mov w5, #0
    fmov s0, #-1.0
preflight:
    ldr s2, [x1, w5, uxtw #2]
    ldr s3, [x2, w5, uxtw #2]
    fcmp s2, #0.0
    b.vs fallback_identity
    b.mi fallback_identity
    fcmp s2, s17
    b.gt fallback_identity
    fcmp s2, s0
    b.le fallback_identity
    fabs s5, s3
    fcmp s5, s19
    b.vs fallback_identity
    b.ge fallback_identity
    fmov s0, s2
    add w5, w5, #1
    cmp w5, w4
    b.lo preflight

    // The vendor slope buffer contains 100 doubles. An implicit tail
    // consumes one extra slot, but an explicit x=1 endpoint does not.
    cmp w4, #100
    b.hi fallback_identity
    b.ne clamp_init
    fcmp s2, s17
    b.ne fallback_identity

clamp_init:
    mov w5, #0
clamp_y:
    ldr s3, [x2, w5, uxtw #2]
    fmax s3, s3, s18
    fmin s3, s3, s17
    str s3, [x2, w5, uxtw #2]
    add w5, w5, #1
    cmp w5, w4
    b.lo clamp_y

    ldr s16, scale_4095
    adr x11, slope_limits
    mov w5, #0
    fmov s0, s18
    fmov s1, s18
    fmov s20, s18
    fmov s21, s18

forward_scan:
    ldr s2, [x1, w5, uxtw #2]
    ldr s3, [x2, w5, uxtw #2]
    fmax s3, s3, s1
    fmul s22, s2, s16
    fsub s4, s22, s20
    fcmp s4, #0.0
    b.gt choose_limit
    // The origin has no implicit head. A zero-width scaled interior
    // segment cannot yield a finite slope even after flattening.
    cbnz w5, fallback_identity
    fmul s23, s3, s16
    b store_point

choose_limit:
    // 512, 1024 and 2048 are exact powers of two. Compare the biased
    // exponent of the already-rounded scaled x to select the table row.
    fmov w6, s22
    lsr w6, w6, #23
    cmp w6, #136
    cinc w9, wzr, hs
    cmp w6, #137
    cinc w9, w9, hs
    cmp w6, #138
    cinc w9, w9, hs
    add x9, x11, x9, lsl #3
    ldp s6, s7, [x9]

    cbnz w5, check_segment
    fdiv s5, s3, s2
    fcmp s5, s6
    b.ge cap_segment
check_segment:
    bl scaled_slope
    b.lt store_point
cap_segment:
    fsub s5, s2, s0
    fmul s5, s7, s5
    fadd s3, s1, s5
    fmin s3, s3, s17
    bl scaled_slope
    b.lt store_point
    fmov s3, s1
    fmov s23, s21
store_point:
    str s3, [x2, w5, uxtw #2]
    add w5, w5, #1
    cmp w5, w4
    b.eq check_tail
    fmov s0, s2
    fmov s1, s3
    fmov s20, s22
    fmov s21, s23
    b forward_scan

check_tail:
    fsub s24, s16, s22
    fcmp s24, #0.0
    b.eq done
    fmov s25, #2.0
    fsub s5, s16, s23
    fdiv s5, s5, s24
    fcmp s5, s25
    b.lt done

    // Raise only the last y. Both adjacent segments must still pass.
    fmov s5, #1.9375
    fmul s5, s5, s24
    fdiv s5, s5, s16
    fsub s3, s17, s5
    bl scaled_slope
    b.ge fallback_identity
    fsub s5, s16, s23
    fdiv s5, s5, s24
    fcmp s5, s25
    b.ge fallback_identity
    sub w5, w5, #1
    str s3, [x2, w5, uxtw #2]
done:
    ret x15

fallback_identity:
    mov w5, #0x3f800000
    stp wzr, w5, [x1]
    stp wzr, w5, [x2]
    mov w5, #2
    str w5, [x3]
    ret x15

null_argument:
    mov w0, #0
    ret x15

scaled_slope:
    fmul s23, s3, s16
    fsub s5, s23, s21
    fdiv s5, s5, s4
    fcmp s5, s6
    ret

scale_4095:
    .float 4095.0
slope_limits:
    .float 32.0, 31.0, 16.0, 15.5, 8.0, 7.5, 2.0, 1.9375
"""


ts = [i / 32.0 for i in range(33)]
xs = [t ** 2.2 for t in ts]
nodes = [min(4095, int(round(65535.0 * x / 16.0))) for x in xs]
cvnode_regs = [(nodes[2*k] & 0xfff) | ((nodes[2*k+1] & 0xfff) << 16) for k in range(16)] + [nodes[32] & 0xfff]


def make_mobius_curve(k):
    ys = [min(16383, max(0, int(round(16383.0 * (k * t) / (1.0 + (k - 1.0) * t))))) for t in ts]
    return [(ys[2*j] & 0x3fff) | ((ys[2*j+1] & 0x3fff) << 16) for j in range(16)]


def ggm_x(i):
    if i < 128: return 8 * i
    if i < 192: return 1024 + 16 * (i - 128)
    return 2048 + 32 * (i - 192)


def x_to_ggm_idx_frac(x_4096):
    if x_4096 <= 0.0: return 0, 0
    if x_4096 >= 4064.0: return 255, 0
    if x_4096 < 1024.0: f = x_4096 / 8.0
    elif x_4096 < 2048.0: f = 128.0 + (x_4096 - 1024.0) / 16.0
    else: f = 192.0 + (x_4096 - 2048.0) / 32.0
    idx = int(f)
    if idx >= 255: return 255, 0
    frac = int(round((f - idx) * 256.0))
    if frac >= 256:
        idx = min(255, idx + 1); frac = 0
    return idx, frac


def make_mobius_remap(k):
    tbl = bytearray(512)
    for i in range(256):
        y = ggm_x(i) / 4096.0
        x = y / (k - (k - 1.0) * y)
        idx, frac = x_to_ggm_idx_frac(x * 4096.0)
        struct.pack_into("<BB", tbl, i*2, idx, frac)
    return tbl


def elf_load_segments(data):
    if data[:6] != b"\x7fELF\x02\x01":
        raise RuntimeError("Expected a little-endian ELF64 header")
    phoff, = struct.unpack_from("<Q", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x36)
    if size != 56 or phoff + size * count > len(data):
        raise RuntimeError("Unexpected ELF program header layout")
    for header in range(phoff, phoff + size * count, size):
        kind, flags, offset, vaddr, _, filesz, memsz, align = struct.unpack_from("<II6Q", data, header)
        if kind == 1:
            yield header, flags, offset, vaddr, filesz, memsz, align


def patch_featurepolicy(featurepolicy):
    for start, expected in (
        (0xdff40, "40ae0014"),
        (0x10b9d0, "a8010054 e0008052 0b000014"),
        (0x10ba04, "fb03002a"),
    ):
        original = bytes.fromhex(expected)
        if featurepolicy[start:start + len(original)] != original:
            raise RuntimeError(f"Unexpected featurepolicy instructions at {start:#x}")
    segments = tuple(elf_load_segments(featurepolicy))
    rx = (0xb0, 5, 0x3e000, 0x3e000, 0xcda40, 0xcda40, 0x1000)
    if rx not in segments:
        raise RuntimeError("Unexpected featurepolicy RX PT_LOAD")
    next_page = min((min(offset, vaddr) for _, _, offset, vaddr, *_ in segments
                     if min(offset, vaddr) > 0x3e000), default=None)
    if next_page != 0x10c000 or any(featurepolicy[0x10ba40:0x10ba60]):
        raise RuntimeError("Unexpected featurepolicy RX padding")

    # Only 3840-wide, non-SMVR requests at up to 60 fps keep the vendor's w0.
    fallback, = struct.unpack("<I", encode_bcond(0x10ba50, 0x10ba04, 9))
    cave = asm_aarch64(f"""
        cmp w23, #0xf00
        b.ne mode7
        cbnz w25, mode7
        cmp w26, #0x3c
        .inst {fallback:#x}
    mode7:
        mov w0, #7
    """) + encode_b(0x10ba58, 0x10ba04)
    end = 0x10ba40 + len(cave)
    if end != 0x10ba5c or end >= next_page:
        raise RuntimeError("Featurepolicy cave exceeds the expected RX range")
    write_slice(featurepolicy, 0x10b9d4, 0x10b9d8, encode_b(0x10b9d4, 0x10ba40))
    write_slice(featurepolicy, 0x10ba40, end, cave)
    size = end - rx[2]
    write_slice(featurepolicy, 0xd0, 0xe0, struct.pack("<QQ", size, size))


def patch_metastore(metastore):
    if not any(segment[1:] == (5, 0x199000, 0x199000, 0x1000, 0x1000, 0x1000)
               for segment in elf_load_segments(metastore)):
        raise RuntimeError("Unexpected metastore RX PT_LOAD")
    for pc in (0x1993c0, 0x19944c):
        if metastore[pc:pc + 4] != encode_adr(pc, 0x1994f0, 9):
            raise RuntimeError(f"Unexpected metastore ADR at {pc:#x}")
    table = metastore[0x1994f0:0x199500]
    if table != struct.pack("<8H", 3840, 2160, 4096, 2160, 4096, 2304, 0, 0):
        raise RuntimeError("Unexpected metastore high-speed size table")
    if any(metastore[0x1995b0:0x1995d8]):
        raise RuntimeError("The metastore cave at 0x1995b0 is occupied")
    write_slice(metastore, 0x1995b0, 0x1995c4, struct.pack("<HH", 2240, 1260) + table)
    write_slice(metastore, 0x1993c0, 0x1993c4, encode_adr(0x1993c0, 0x1995b0, 9))


def build_libraries(payload):
    for name, (size, digest) in BASELINE_LIBRARIES.items():
        if len(payload[name]) != size:
            raise RuntimeError(f"Unexpected v3.7 size for {name}")
        if sha256_bytes(payload[name]) != digest:
            raise RuntimeError(f"Unexpected v3.7 SHA-256 for {name}")
    binaries = {name: bytearray(payload[name]) for name in BASELINE_LIBRARIES}
    ccd, imp = binaries[CCD_LIB], binaries[CAM_LIB]

    # 1. Build libccd.so (allow 14/16-bit LBIT)
    if ccd[0x35d58:0x35d5c] != bytes.fromhex("61010054"):
        raise RuntimeError("Unexpected v3.7 instruction at 0x35d58")
    if any(ccd[0x811b0:0x811f0]):
        raise RuntimeError("The libccd.so cave at 0x811b0 is occupied")
    cave_lbit = b"".join([
        encode_bcond(0x811b0, 0x35d5c, 0),
        encode_cbz(0x811b4, 0x35d84, 2, True),
        asm_aarch64("ldr w13, [x2]\ncmp w13, #14"),
        encode_bcond(0x811c0, 0x35d5c, 0),
        asm_aarch64("cmp w13, #16"),
        encode_bcond(0x811c8, 0x35d5c, 0),
        encode_b(0x811cc, 0x35d84, link=False)
    ])
    write_slice(ccd, 0x811b0, 0x811d0, cave_lbit)
    write_slice(ccd, 0x35d58, 0x35d5c, encode_b(0x35d58, 0x811b0, link=False))

    # 2. Build libcam.halisp.imp.v4l2.so (full v3.8 + ID 9 LSC bypass!)
    expected_instructions = (
        (0x134424, "80020054"),
        (0x1363e4, "80020054"),
        (0x138354, "61180054"),
        (0x2d6c78, "880300b9"),
        (0x14f394, "bf1b0794"),
        (0xfafc0, "49819f1a"),
        (0x150abc, "c1180794"),
        (0x127b8c, "b1b90794"),
        (0x1298ec, "59b20794"),
        (0x12b4fc, "55ab0794"),
        (0x20af14, "085559b9"),
        (0x20b18c, "88261f33"),
        (0x14220c, "78a641b9"),
        (0x144c5c, "78a641b9"),
        (0x147664, "7aaa41b9"),
        (0x2d8bb0, "30fe0094"),
        (0x2d8bd4, "2bfe0094"),
        (0x2d8bf8, "26fe0094"),
    )
    for address, expected in expected_instructions:
        if imp[address:address + 4] != bytes.fromhex(expected):
            raise RuntimeError(f"Unexpected v3.7 instruction at {address:#x}")
    if any(imp[0x319430:CAVE_END]):
        raise RuntimeError("The v3.7 cave padding at 0x319430 is occupied")

    # Extend RX PT_LOAD[2] and RW PT_LOAD[4]
    if struct.unpack_from("<Q", imp, 0xd0)[0] != 0x26a430:
        raise RuntimeError("Unexpected v3.7 RX PT_LOAD size")
    new_sz = CAVE_END - 0xaf000
    write_slice(imp, 0xd0, 0xd8, struct.pack("<Q", new_sz))
    write_slice(imp, 0xd8, 0xe0, struct.pack("<Q", new_sz))
    if struct.unpack_from("<Q", imp, 0x130)[0] != 0x3317d0:
        raise RuntimeError("Unexpected v3.7 RW PT_LOAD layout")
    if struct.unpack_from("<Q", imp, 0x148)[0] != 0x00a000:
        raise RuntimeError("Unexpected v3.7 RW PT_LOAD layout")
    write_slice(imp, 0x148, 0x150, struct.pack("<Q", 0x00a010))
    BSS_FLAG_PAGE = 0x33b000

    # Patch 1: Global Log HLR Unlock
    write_slice(imp, 0x134424, 0x134428, NOP)
    write_slice(imp, 0x1363e4, 0x1363e8, NOP)
    write_slice(imp, 0x138354, 0x138358, encode_b(0x138354, 0x138660, link=False))

    cave_obc_rnr = asm_aarch64('''
        add x8, x8, #0x5b8
        mov w13, #1
        b obc_common
        add x8, x8, #0x48c
        mov w13, #0
        b obc_common
        b rnr_common
    obc_common:
        ldr w10, [x20, #0x30]
        cbnz w10, obc_done
        ldr x10, [x19]
        cbz x10, obc_done
        ldr w11, [x10, #0xf4]
        cmp w11, #0x14
        b.ne obc_done
        ldr w14, [x19, #0x2f4]
        cmp w14, #16
        b.ne obc_not16
        mov w11, #0xff00
        movk w11, #0x003f, lsl #16
        mov x12, #0
    obc16_loop:
        ldr w10, [x8, x12]
        bfxil w10, w11, #0, #22
        str w10, [x8, x12]
        add x12, x12, #4
        cmp x12, #0x10
        b.lo obc16_loop
        str wzr, [x8, #0x10]
        str wzr, [x8, #0x14]
        str wzr, [x20, #0x7c]
        cbz w13, obc_done
        ldur w10, [x8, #-4]
        and w10, w10, #0xffffffe0
        stur w10, [x8, #-4]
        ldr w10, [x8, #0x18]
        and w10, w10, #0xfffffffe
        str w10, [x8, #0x18]
        mov w10, #0
        movk w10, #0xc380, lsl #16
        str w10, [x19, #0x2d8]
        ret
    obc_not16:
        mov w15, #4
        cmp w14, #14
        b.ne obc_loop_init
        mov w15, #2
    obc_loop_init:
        mov x12, #0
    obc_loop:
        ldr w10, [x8, x12]
        sbfx w11, w10, #0, #22
        cmn w11, #0x40
        b.ge obc_next
        asrv w11, w11, w15
        bfxil w10, w11, #0, #22
        str w10, [x8, x12]
    obc_next:
        add x12, x12, #4
        cmp x12, #0x10
        b.lo obc_loop
        cbz w13, obc_float
        ldur w10, [x8, #-4]
        and w10, w10, #0xffffffe0
        stur w10, [x8, #-4]
        ldr w10, [x8, #0x18]
        and w10, w10, #0xfffffffe
        str w10, [x8, #0x18]
    obc_float:
        ldr w10, [x20, #0x7c]
        cbz w10, obc_done
        movz w11, #0x3d80, lsl #16
        cmp w14, #14
        b.ne 1f
        movz w11, #0x3e80, lsl #16
    1:
        fmov s0, w11
        movz w11, #0xc280, lsl #16
        fmov s2, w11
        mov x12, #0x84
    floop:
        ldr s1, [x20, x12]
        fcmp s1, s2
        b.ge fnext
        fmul s1, s1, s0
        str s1, [x20, x12]
    fnext:
        add x12, x12, #4
        cmp x12, #0x94
        b.lo floop
    obc_done:
        ret
    rnr_common:
        ldr w10, [x20, #0x30]
        cbnz w10, rnr_ret
        ldr x10, [x19]
        cbz x10, rnr_ret
        ldr w11, [x10, #0xf4]
        cmp w11, #0x14
        b.ne rnr_ret
        orr x9, x9, #1
    rnr_ret:
        str x9, [x8]
        ret
    ''')

    cave_opbit = asm_aarch64('''
        ldr w10, [x20, #0x10]
        cbnz w10, 1f
        ldr x10, [x19]
        cbz x10, 1f
        ldr w11, [x10, #0xf4]
        cmp w11, #0x14
        b.ne 1f
        mov w8, #16
        str w8, [x19, #0x2f4]
    1:
        str w8, [x28]
        ret
    ''')

    cave_ltm_dec = bytearray(asm_aarch64('''
        ldr w8, [x20, #0x30]
        cbnz w8, ltmdec_orig
        ldr x8, [x19]
        cbz x8, ltmdec_orig
        ldr w9, [x8, #0xf4]
        cmp w9, #0x14
        b.ne ltmdec_orig
        ldr w9, [x19, #0x2f4]
        cmp w9, #16
        b.ne ltmdec_orig
        mov w0, #1
        ret
    ltmdec_orig:
        nop
    '''))

    cave_dgn = asm_aarch64('''
        csel w9, w10, wzr, hi
        ldr w12, [x20, #0x30]
        cbnz w12, dgn_done
        ldr x12, [x19]
        cbz x12, dgn_done
        ldr w13, [x12, #0xf4]
        cmp w13, #0x14
        b.ne dgn_done
        ldr w13, [x19, #0x2f4]
        cmp w13, #16
        b.ne dgn_done
        mov w9, #0
    dgn_done:
        ret
    ''')

    cave_ltm = bytearray(asm_aarch64('''
        stp x29, x30, [sp, #-0x30]!
        stp x0, x1, [sp, #0x10]
        stp x2, x3, [sp, #0x20]
        nop
        ldr w8, [x21, #0x30]
        cbnz w8, ltm_ret
        ldr x8, [x19]
        cbz x8, ltm_ret
        ldr w9, [x8, #0xf4]
        cmp w9, #0x14
        b.ne ltm_ret
        add x14, x22, #0x19, lsl #12
        ldr w8, [x14, #0x86c]
        and w9, w8, #0xfffff
        cbz w9, skip_hlr
        mov w10, #272
        mul w9, w9, w10
        lsr w9, w9, #8
        mov w10, #0xffff
        movk w10, #0x000f, lsl #16
        cmp w9, w10
        csel w9, w9, w10, lo
        bfxil w8, w9, #0, #20
        str w8, [x14, #0x86c]
    skip_hlr:
        ldr w8, [x19, #0x2f4]
        cmp w8, #16
        b.ne ltm_ret
        add x14, x22, #0x4, lsl #12
        add x15, x14, #0x14c
        mov x12, #0
    aao_loop:
        ldr w8, [x15, x12]
        cmp w8, #256
        b.lo aao_next
        lsr w8, w8, #4
        str w8, [x15, x12]
    aao_next:
        add x12, x12, #4
        cmp x12, #12
        b.lo aao_loop
        tbnz w23, #0, ltm_ret
        add x14, x22, #0x19, lsl #12
        add x14, x14, #0x898
        str wzr, [x14, #0x00]
        mov w8, #0x090c
        str w8, [x14, #0x04]
        mov w8, #0x0020
        movk w8, #0x000b, lsl #16
        str w8, [x14, #0x08]
        mov w8, #0x3f
        str w8, [x14, #0x0c]
        mov w8, #0x1
        str w8, [x14, #0x10]
        mov w8, #0xffff
        movk w8, #0x0400, lsl #16
        str w8, [x14, #0x14]
        mov w8, #0
        movk w8, #0x0410, lsl #16
        str w8, [x14, #0x18]
        mov w8, #0x10
        str w8, [x14, #0x60]
        mov w8, #0
        movk w8, #0x0fff, lsl #16
        str w8, [x14, #0x64]
        mov w8, #0
        movk w8, #0x0bff, lsl #16
        str w8, [x14, #0x68]
        adr x10, . + 0x100
        add x11, x14, #0x1c
        mov x12, #0
    cv_loop:
        ldr w8, [x10, x12]
        str w8, [x11, x12]
        add x12, x12, #4
        cmp x12, #68
        b.lo cv_loop
        adr x10, . + 0x100
        nop
        ldr w9, [x8, #0x7d0]
        cmp w9, #1
        b.ne ltm_use_k2
        add x10, x10, #64
    ltm_use_k2:
        add x11, x14, #0x6c
        mov w13, #108
    blk_loop:
        mov x12, #0
    pt_loop:
        ldr x8, [x10, x12]
        str x8, [x11, x12]
        add x12, x12, #8
        cmp x12, #64
        b.lo pt_loop
        add x11, x11, #64
        subs w13, w13, #1
        b.ne blk_loop
        mov w8, #0x1b6c
        add x11, x14, x8
        mov w8, #0x3fff
        mov w13, #108
    clp_loop:
        str w8, [x11], #4
        subs w13, w13, #1
        b.ne clp_loop
    ltm_ret:
        ldp x2, x3, [sp, #0x20]
        ldp x0, x1, [sp, #0x10]
        ldp x29, x30, [sp], #0x30
        ret
    '''))

    cave_ggm = bytearray(asm_aarch64('''
        cmp x2, #1024
        b.ne ggm_orig
        stp x29, x30, [sp, #-0x30]!
        stp x0, x1, [sp, #0x10]
        stp x2, x3, [sp, #0x20]
        ldr w8, [x21, #0x30]
        cbnz w8, ggm_fallback
        ldr w8, [x24, #0xf4]
        cmp w8, #0x14
        b.ne ggm_fallback
        ldr w8, [x20, #0x2f4]
        cmp w8, #16
        b.ne ggm_fallback
        adr x10, . + 0x100
        nop
        ldr w9, [x8, #0x7d0]
        cmp w9, #1
        b.ne ggm_use_k2
        add x10, x10, #512
    ggm_use_k2:
        mov x11, #0
    ggm_loop:
        ldrh w12, [x10, x11, lsl #1]
        and w13, w12, #0xff
        lsr w14, w12, #8
        ldr w15, [x1, x13, lsl #2]
        cmp w13, #255
        csinc w16, w13, w13, eq
        ldr w16, [x1, x16, lsl #2]
        and w2, w15, #0x3ff
        and w3, w16, #0x3ff
        sub w3, w3, w2
        mul w3, w3, w14
        add w3, w3, #128
        add w2, w2, w3, asr #8
        and w17, w2, #0x3ff
        ubfx w2, w15, #10, #10
        ubfx w3, w16, #10, #10
        sub w3, w3, w2
        mul w3, w3, w14
        add w3, w3, #128
        add w2, w2, w3, asr #8
        bfi w17, w2, #10, #10
        ubfx w2, w15, #20, #10
        ubfx w3, w16, #20, #10
        sub w3, w3, w2
        mul w3, w3, w14
        add w3, w3, #128
        add w2, w2, w3, asr #8
        bfi w17, w2, #20, #10
        str w17, [x0, x11, lsl #2]
        add x11, x11, #1
        cmp x11, #256
        b.lo ggm_loop
        ldp x2, x3, [sp, #0x20]
        ldp x0, x1, [sp, #0x10]
        ldp x29, x30, [sp], #0x30
        ret
    ggm_fallback:
        ldp x2, x3, [sp, #0x20]
        ldp x0, x1, [sp, #0x10]
        ldp x29, x30, [sp], #0x30
    ggm_orig:
        nop
    '''))

    cave_tnc_tm = bytearray(asm_aarch64('''
        mov x9, x8
        ldr w8, [x9, #0x1954]
        ldr w10, [x21, #0x30]
        cbnz w10, 1f
        ldr w10, [x9, #0xf4]
        cmp w10, #0x14
        b.ne 1f
        nop
        str w8, [x9, #0x7d0]
    1:
        ret
    '''))

    cave_tggm_fix = asm_aarch64('''
        mov w11, w20
        ldr x9, [x23]
        cbz x9, 1f
        ldr w10, [x9, #0x1954]
        cmp w10, #1
        b.ne 1f
        ldr x9, [sp, #0x70]
        add x9, x9, #0x33, lsl #12
        add x9, x9, #0xec8
        ldr w10, [x9]
        and w11, w10, #0x3ff
        ubfx w9, w10, #10, #10
        cmp w9, w11
        csel w11, w9, w11, hi
        ubfx w9, w10, #20, #10
        cmp w9, w11
        csel w11, w9, w11, hi
    1:
        bfi w8, w11, #1, #10
        ret
    ''')

    # Patch 10: cave_lsc_r1 / cave_lsc_t1
    #   Disables LSC_R1, LSC_R1W, and LSC_T1 hardware shading ONLY on ID 9 (m_sensor_idx==0 && sensor_mode==20)
    #   so raising shutter + lifting S-Log3/mS-Log3 curve has ZERO radial purple/green LSC rings!
    cave_lsc_r1 = asm_aarch64('''
        ldr w24, [x19, #0x1a4]
        ldr w13, [x20, #0x30]
        cbnz w13, 1f
        ldr x14, [x19]
        cbz x14, 1f
        ldr w13, [x14, #0xf4]
        cmp w13, #0x14
        b.ne 1f
        mov w24, #1
    1:
        ret
    ''')
    cave_lsc_t1 = asm_aarch64('''
        ldr w26, [x19, #0x1a8]
        ldr w13, [x20, #0x30]
        cbnz w13, 1f
        ldr x14, [x19]
        cbz x14, 1f
        ldr w13, [x14, #0xf4]
        cmp w13, #0x14
        b.ne 1f
        mov w26, #1
    1:
        ret
    ''')
    cave_tm_san = asm_aarch64(TM_SAN_ASM)
    # Keep the three fixed OBC/RNR entry points. Pack all subsequent code and data.
    if len(cave_obc_rnr) < 0xe8:
        raise RuntimeError("OBC/RNR replacement does not cover the existing cave")
    chunks = (
        ("OBC", cave_obc_rnr),
        ("OPBIT", cave_opbit),
        ("LTMDEC", cave_ltm_dec),
        ("DGN", cave_dgn),
        ("LTM", cave_ltm),
        ("GGM", cave_ggm),
        ("CVNODE", struct.pack("<17I", *cvnode_regs)),
        ("CURVE", struct.pack("<32I", *make_mobius_curve(2.0), *make_mobius_curve(8.0))),
        ("REMAP", make_mobius_remap(2.0) + make_mobius_remap(8.0)),
        ("TNCTM", cave_tnc_tm),
        ("TGGMFIX", cave_tggm_fix),
        ("LSC_R1", cave_lsc_r1),
        ("LSC_T1", cave_lsc_t1),
    )
    addresses = {}
    cursor = CAVE_START
    for name, code in chunks:
        addresses[name] = cursor
        cursor += len(code)

    CAVE_OPBIT = addresses["OPBIT"]
    CAVE_LTMDEC = addresses["LTMDEC"]
    CAVE_DGN = addresses["DGN"]
    CAVE_LTM = addresses["LTM"]
    CAVE_GGM = addresses["GGM"]
    CAVE_TNCTM = addresses["TNCTM"]
    CAVE_TGGMFIX = addresses["TGGMFIX"]
    CAVE_LSC_R1 = addresses["LSC_R1"]
    CAVE_LSC_T1 = addresses["LSC_T1"]
    CAVE_TM_RED = cursor
    CAVE_TM_GREEN = CAVE_TM_RED + 24
    CAVE_TM_BLUE = CAVE_TM_GREEN + 24
    CAVE_TM_SAN = CAVE_TM_BLUE + 24

    relocate(cave_ltm_dec, CAVE_LTMDEC, nops=(lambda pc: encode_b(pc, 0x316290),))
    relocate(
        cave_ltm, CAVE_LTM,
        nops=(lambda pc: encode_b(pc, 0x316dc0, link=True),
              lambda pc: encode_adrp(pc, BSS_FLAG_PAGE, 8)),
        adrs=(lambda pc: encode_adr(pc, addresses["CVNODE"], 10),
              lambda pc: encode_adr(pc, addresses["CURVE"], 10)),
    )
    relocate(
        cave_ggm, CAVE_GGM,
        nops=(lambda pc: encode_adrp(pc, BSS_FLAG_PAGE, 8),
              lambda pc: encode_b(pc, 0x316250)),
        adrs=(lambda pc: encode_adr(pc, addresses["REMAP"], 10),),
    )
    relocate(cave_tnc_tm, CAVE_TNCTM, nops=(lambda pc: encode_adrp(pc, BSS_FLAG_PAGE, 9),))

    for name, addr, plt in (
        ("TM_RED", CAVE_TM_RED, 0x318470),
        ("TM_GREEN", CAVE_TM_GREEN, 0x318480),
        ("TM_BLUE", CAVE_TM_BLUE, 0x318490),
    ):
        addresses[name] = addr
        chunks += ((name, (
            bytes.fromhex("f0031eaa")  # mov x16, x30
            + encode_b(addr + 4, CAVE_TM_SAN, link=True)
            + bytes.fromhex("fe0310aa")  # mov x30, x16
            + encode_cbz(addr + 12, addr + 20, 14, is64=False)
            + encode_b(addr + 16, plt)
            + bytes.fromhex("c0035fd6")  # ret
        )),)
    addresses["TM_SAN"] = CAVE_TM_SAN
    chunks += (("TM_SAN", cave_tm_san),)

    previous_end = CAVE_START
    for name, code in chunks:
        start = addresses[name]
        end = start + len(code)
        if (start | end) & 3 or not previous_end <= start < end <= CAVE_END:
            raise RuntimeError(f"Invalid cave layout for {name}: {start:#x}..{end:#x}")
        write_slice(imp, start, end, code)
        previous_end = end

    write_slice(imp, 0x2d6c78, 0x2d6c7c, encode_b(0x2d6c78, CAVE_OPBIT, link=True))
    write_slice(imp, 0x14f394, 0x14f398, encode_b(0x14f394, CAVE_LTMDEC, link=True))
    write_slice(imp, 0xfafc0, 0xfafc4, encode_b(0xfafc0, CAVE_DGN, link=True))
    write_slice(imp, 0x150abc, 0x150ac0, encode_b(0x150abc, CAVE_LTM, link=True))
    write_slice(imp, 0x127b8c, 0x127b90, encode_b(0x127b8c, CAVE_GGM, link=True))
    write_slice(imp, 0x1298ec, 0x1298f0, encode_b(0x1298ec, CAVE_GGM, link=True))
    write_slice(imp, 0x12b4fc, 0x12b500, encode_b(0x12b4fc, CAVE_GGM, link=True))
    write_slice(imp, 0x20af14, 0x20af18, encode_b(0x20af14, CAVE_TNCTM, link=True))
    write_slice(imp, 0x20b18c, 0x20b190, encode_b(0x20b18c, CAVE_TGGMFIX, link=True))
    write_slice(imp, 0x14220c, 0x142210, encode_b(0x14220c, CAVE_LSC_R1, link=True))
    write_slice(imp, 0x144c5c, 0x144c60, encode_b(0x144c5c, CAVE_LSC_R1, link=True))
    write_slice(imp, 0x147664, 0x147668, encode_b(0x147664, CAVE_LSC_T1, link=True))
    write_slice(imp, 0x2d8bb0, 0x2d8bb4, encode_b(0x2d8bb0, CAVE_TM_RED, link=True))
    write_slice(imp, 0x2d8bd4, 0x2d8bd8, encode_b(0x2d8bd4, CAVE_TM_GREEN, link=True))
    write_slice(imp, 0x2d8bf8, 0x2d8bfc, encode_b(0x2d8bf8, CAVE_TM_BLUE, link=True))

    patch_featurepolicy(binaries[FEATURE_LIB])
    patch_metastore(binaries[METASTORE_LIB])
    print(f"[OK] cave layout: {CAVE_START:#x}..{previous_end:#x}, limit {CAVE_END:#x}")
    print(f"[OK] cave_tm_san: {len(cave_tm_san)} bytes at {CAVE_TM_SAN:#x}")
    return {name: bytes(data) for name, data in binaries.items()}, (CAVE_TM_SAN, len(cave_tm_san))


mod_prop = (
    "id=dcg16_50mp\n"
    "name=vivo X90 Pro DCG16 + Full-Lens High-Res/High-FPS + 4K+120fps + Stock Camera Compat (KSU)\n"
    "version=v3.9-dcg16-16bit-isp-lscoff-hlr-tggm-tmfix\n"
    "versionCode=39\n"
    "author=reverse-engineering\n"
    "description=All-in-one vivo X90 Pro (MT6985): 17 RAW IDs for MotionCam Pro; focal-consolidated video routing (ID 0/1/3); "
    "ID 9 DCG16 16-bit LBIT ISP pipeline with dual-mode LTM/GGM companding (k=2.0 Rec.709 / k=8.0 Log), ID 9-only LSC_R1/R1W/T1 bypass (zero purple/green shading rings at any shutter/curve lift), AAO pregain1>>4 (0.02 EV AE/AWB parity), "
    "global Log hardware HLR unlock (HLR_R1/R1W/T1 + ID 9 94.05% ceiling cal) & global MTK TNC_TGGM_END_VAR highlight-flicker fix & global GgmMgr steep-Log tonemap slope clamp (fixes mS-Log3 3800% black screen on all lenses); "
    "stock vivo Camera 4K60 sensor-mode fix (SAT 0.6x-40x); 2240x1260 Auto preview for mcpro24fps 4K+120; "
    "zero-drop 4K+ 120fps 300Mbps HEVC; reversible dcg.sh on/off.\n"
)


def verify_helper_digest(digest):
    if digest in REJECTED_HELPER_HASHES:
        raise RuntimeError(f"Rejected {REJECTED_HELPER_HASHES[digest]} ({digest})")
    if APPROVED_HELPER_SHA256 is None:
        raise RuntimeError("The verified production helper SHA-256 has not been pinned")
    if digest != APPROVED_HELPER_SHA256:
        raise RuntimeError(f"Unapproved {HELPER_NAME} SHA-256: {digest}")


def read_helper(path, out_dir):
    path = path.resolve()
    forbidden = (MOD_DIR.resolve(), V37_ZIP.parent.resolve(), out_dir)
    if (path.parent.name.casefold() == "payload"
            or any(path.is_relative_to(directory) for directory in forbidden)):
        raise RuntimeError(f"Helper must come from outside the archive and staging directories: {path}")
    try:
        helper = path.read_bytes()
    except FileNotFoundError as exc:
        raise RuntimeError(f"Missing helper: {path}") from exc
    verify_helper_digest(sha256_bytes(helper))
    return helper


def archive_payload():
    data = V37_ZIP.read_bytes()
    if sha256_bytes(data) != V37_SHA256:
        raise RuntimeError(f"Unexpected v3.7 archive SHA-256: {V37_ZIP}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(f"payload/{name}") for name in PAYLOAD_FILES if name != HELPER_NAME}


def module_static_members():
    paths = [MOD_DIR / name for name in MODULE_ROOT_FILES]
    webroot = MOD_DIR / "webroot"
    if not webroot.is_dir():
        raise RuntimeError(f"Missing module webroot: {webroot}")
    paths.extend(p for p in webroot.rglob("*") if p.is_file())
    return {path.relative_to(MOD_DIR).as_posix(): path.read_bytes() for path in paths}


def flush_file(file):
    file.flush()
    os.fsync(file.fileno())


def write_synced(path, data):
    with path.open("wb") as file:
        file.write(data)
        flush_file(file)


def sync_directory(path):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        create_file.restype = wintypes.HANDLE
        flush = kernel32.FlushFileBuffers
        flush.argtypes = (wintypes.HANDLE,)
        flush.restype = wintypes.BOOL
        close = kernel32.CloseHandle
        close.argtypes = (wintypes.HANDLE,)
        close.restype = wintypes.BOOL

        # GENERIC_WRITE, all three share modes, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS.
        handle = create_file(os.fspath(path), 0x40000000, 7, None, 3, 0x02000000, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not flush(handle):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            close(handle)
    elif os.name == "posix":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def durable_replace(src, dst):
    os.replace(src, dst)
    sync_directory(dst.parent)
    if src.parent != dst.parent:
        sync_directory(src.parent)


def ensure_directory(path):
    if path == path.parent:
        return
    if not path.is_dir():
        ensure_directory(path.parent)
        path.mkdir(exist_ok=True)
        sync_directory(path.parent)


def write_release(stage, payload, static_members):
    dest = stage / "payload"
    dest.mkdir()
    members = dict(static_members)
    for name, data in payload.items():
        write_synced(dest / name, data)
        members[f"payload/{name}"] = data
    members["module.prop"] = mod_prop.encode("utf-8")
    write_synced(stage / "module.prop", members["module.prop"])
    with (stage / RELEASE_NAME).open("wb") as file:
        with zipfile.ZipFile(file, "w") as archive:
            for name, data in sorted(members.items()):
                info = zipfile.ZipInfo(name)
                # Match the existing release ZIP's file attributes and fix timestamps.
                info.create_system = 0
                info.external_attr = 0o100666 << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        flush_file(file)
    sync_directory(dest)
    sync_directory(stage)


def transaction_paths(out_dir):
    prefix = f".{out_dir.name}.v39"
    parent = out_dir.parent
    return parent / f"{prefix}.pending", parent / f"{prefix}.lock", f"{prefix}-"


def release_paths(out_dir, zip_path):
    return {"payload": out_dir / "payload", "module.prop": out_dir / "module.prop",
            RELEASE_NAME: zip_path}


def entry_mode(path):
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return 0
    return info.st_mode


def require_entry(path, *, directory=False):
    check = stat.S_ISDIR if directory else stat.S_ISREG
    if not check(entry_mode(path)):
        raise RuntimeError(f"Unexpected publication entry type: {path}")


def file_digest(path):
    require_entry(path)
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def directory_digest(path):
    require_entry(path, directory=True)
    entries = []
    for child in sorted(path.iterdir()):
        is_dir = stat.S_ISDIR(entry_mode(child))
        digest = directory_digest(child) if is_dir else file_digest(child)
        entries.append((child.name, is_dir, digest))
    return sha256_bytes(json.dumps(entries).encode("ascii"))


def previous_digest(path, name):
    if not os.path.lexists(path):
        return None
    return directory_digest(path) if name == "payload" else file_digest(path)


def legacy_payload_hashes(data):
    hashes = {}
    for line in data.decode("utf-8").replace("\r\n", "\n").removesuffix("\n").split("\n"):
        match = re.fullmatch(r"([0-9a-fA-F]{64})  ([^/\\:\x00-\x1f]+)", line)
        if not match:
            raise RuntimeError("Invalid SHA256SUMS line")
        digest, name = match.groups()
        if name in (".", "..", "SHA256SUMS") or name in hashes:
            raise RuntimeError(f"Invalid or duplicate SHA256SUMS member: {name}")
        hashes[name] = digest.lower()
    return hashes


def verify_legacy_metadata(raw_bytes):
    text = raw_bytes.decode("utf-8")
    if any(ch in text for ch in ("\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029", "\x00")):
        raise RuntimeError("module.prop contains a forbidden control or line separator")
    lines = text.split("\n")
    if "id=dcg16_50mp" not in lines or not any(
        line.startswith("version=") and len(line) > len("version=") for line in lines
    ):
        raise RuntimeError("module.prop is missing the expected id or version")


def verify_legacy_backup(path):
    name = path.name
    require_entry(path, directory=name == "payload")
    if name == "payload":
        manifest = path / "SHA256SUMS"
        require_entry(manifest)
        hashes = legacy_payload_hashes(manifest.read_bytes())
        if (set(hashes) != set(PAYLOAD_FILES)
                or {child.name for child in path.iterdir()} != {*hashes, "SHA256SUMS"}):
            raise RuntimeError("Legacy payload directory or SHA256SUMS differs from the required payload")
        for member, digest in hashes.items():
            if file_digest(path / member) != digest:
                raise RuntimeError(f"Payload SHA-256 mismatch: {member}")
    elif name == RELEASE_NAME:
        with path.open("rb") as file, zipfile.ZipFile(file) as archive:
            names = archive.namelist()
            required = {*MODULE_ROOT_FILES, "module.prop", "payload/SHA256SUMS"} - {"skip_mount"}
            if not required <= set(names) or len(names) != len(set(names)):
                raise RuntimeError("ZIP is missing required members or contains duplicate members")
            bad_member = archive.testzip()
            if bad_member is not None:
                raise RuntimeError(f"Corrupt ZIP member: {bad_member}")
            verify_legacy_metadata(archive.read("module.prop"))
            hashes = legacy_payload_hashes(archive.read("payload/SHA256SUMS"))
            payload_names = {member for member in names if member.startswith("payload/") and not member.endswith("/")}
            if (set(hashes) != set(PAYLOAD_FILES)
                    or payload_names != {*(f"payload/{member}" for member in hashes), "payload/SHA256SUMS"}):
                raise RuntimeError("Legacy ZIP payload or SHA256SUMS differs from the required payload")
            for member, digest in hashes.items():
                with archive.open(f"payload/{member}") as data:
                    if hashlib.file_digest(data, "sha256").hexdigest() != digest:
                        raise RuntimeError(f"ZIP payload SHA-256 mismatch: {member}")
    elif name == "module.prop":
        verify_legacy_metadata(path.read_bytes())
    else:
        raise RuntimeError(f"Unexpected legacy backup member: {name}")


def validate_legacy_backups(old):
    require_entry(old, directory=True)
    names = set()
    for backup in sorted(old.iterdir()):
        try:
            verify_legacy_backup(backup)
        except (OSError, RuntimeError, ValueError, KeyError, EOFError, struct.error,
                zipfile.BadZipFile, zlib.error, lzma.LZMAError) as exc:
            raise RuntimeError(f"Damaged legacy publication backup: {backup}: {exc}") from exc
        names.add(backup.name)
    return names


def verify_generation(paths, zip_digest, *, static_members=None, recovering=False):
    payload, module_prop, zip_path = (paths[name] for name in ("payload", "module.prop", RELEASE_NAME))
    require_entry(payload, directory=True)
    if {path.name for path in payload.iterdir()} != {*PAYLOAD_FILES, "SHA256SUMS"}:
        raise RuntimeError(f"Unexpected release payload members: {payload}")
    hashes = {name: file_digest(payload / name) for name in PAYLOAD_FILES}
    sums = "".join(f"{digest}  {name}\n" for name, digest in hashes.items()).encode("utf-8")
    require_entry(payload / "SHA256SUMS")
    require_entry(module_prop)
    if (payload / "SHA256SUMS").read_bytes() != sums:
        raise RuntimeError("Release payload manifest differs from expected bytes")

    # The journal pins the whole ZIP after checking the exact static members at staging time.
    if file_digest(zip_path) != zip_digest:
        raise RuntimeError(f"Release ZIP differs from staged bytes: {zip_path}")
    with zipfile.ZipFile(zip_path) as archive:
        zip_metadata = archive.read("module.prop")
        if recovering:
            # The journal's ZIP digest pins the metadata of the generation it installed.
            verify_legacy_metadata(zip_metadata)
            metadata = zip_metadata
        else:
            metadata = mod_prop.encode("utf-8")
        if module_prop.read_bytes() != metadata:
            raise RuntimeError("Release module.prop differs from expected bytes")
        if static_members is not None:
            names = {*static_members, "module.prop", "payload/SHA256SUMS",
                     *(f"payload/{name}" for name in PAYLOAD_FILES)}
            if (archive.namelist() != sorted(names)
                    or any(archive.read(name) != data for name, data in static_members.items())):
                raise RuntimeError(f"ZIP differs from the expected static members: {zip_path}")
        if (zip_metadata != metadata or archive.read("payload/SHA256SUMS") != sums
                or any(sha256_bytes(archive.read(f"payload/{name}")) != digest
                       for name, digest in hashes.items())):
            raise RuntimeError(f"ZIP differs from the installed payload or module.prop: {zip_path}")


@contextmanager
def publication_lock(path):
    # Keep the lock file in place so waiters always lock the same file.
    if os.path.lexists(path):
        require_entry(path)
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def validate_journal(pending, destinations):
    require_entry(pending, directory=True)
    names = {path.name for path in pending.iterdir()}
    modern = "manifest.json" in names
    required = {"new", "old", "discard", "manifest.json"} if modern else {"new", "old"}
    if not required <= names <= required | {"committed"}:
        raise RuntimeError(f"Unexpected publication journal structure: {pending}")
    older_canonical = set(destinations) - {"module.prop"}
    is_canonical = destinations["module.prop"].parent == MOD_DIR.resolve()
    for folder in sorted(required - {"manifest.json"}):
        path = pending / folder
        require_entry(path, directory=True)
        allowed = set(destinations) if modern else {*destinations, "module.prop"}
        for entry in path.iterdir():
            if entry.name not in allowed:
                raise RuntimeError(f"Unexpected publication journal member: {entry}")
            if folder != "discard":
                require_entry(entry, directory=entry.name == "payload")
    if "committed" in names:
        if not modern:
            raise RuntimeError(f"Legacy publication journal has an unpinned commit marker: {pending}")
        marker = pending / "committed"
        require_entry(marker)
        if marker.stat().st_size:
            raise RuntimeError(f"Invalid publication marker: {marker}")
    if not modern:
        new_names = {path.name for path in (pending / "new").iterdir()}
        old_names = validate_legacy_backups(pending / "old")
        expected = older_canonical if is_canonical else destinations.keys()
        if not expected <= new_names | old_names:
            raise RuntimeError(f"Legacy publication journal is missing staged entries or backups: {pending}")
        return None

    manifest = pending / "manifest.json"
    require_entry(manifest)
    try:
        data = json.loads(manifest.read_bytes())
    except (UnicodeError, ValueError) as exc:
        raise RuntimeError(f"Invalid publication manifest: {manifest}") from exc

    def valid_digest(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)

    if (not isinstance(data, dict) or data.keys() != {"zip", "previous"}
            or not valid_digest(data["zip"]) or not isinstance(data["previous"], dict)
            or any(digest is not None and not valid_digest(digest)
                   for digest in data["previous"].values())):
        raise RuntimeError(f"Invalid publication manifest: {manifest}")
    previous = data["previous"].keys()
    if previous != destinations.keys() and not (is_canonical and previous == older_canonical):
        raise RuntimeError(f"Invalid publication manifest destinations: {manifest}")
    if previous == older_canonical and any(
        os.path.lexists(pending / folder / "module.prop") for folder in ("new", "old", "discard")
    ):
        raise RuntimeError(f"Unexpected module.prop in a prior canonical journal: {pending}")
    return data


def rollback_publication(pending, destinations, previous):
    # Check the full previous generation before moving anything out of the way.
    restore = []
    for name, dest in reversed(destinations.items()):
        old = pending / "old" / name
        if os.path.lexists(old):
            if previous[name] is None or previous_digest(old, name) != previous[name]:
                raise RuntimeError(f"Damaged publication backup: {old}")
            try:
                unchanged = previous_digest(dest, name) == previous[name]
            except (NotADirectoryError, RuntimeError):
                unchanged = False
            if not unchanged:
                restore.append((name, dest, old))
        elif previous[name] is None:
            restore.append((name, dest, None))
        elif previous_digest(dest, name) != previous[name]:
            raise RuntimeError(f"Missing or damaged previous release entry: {dest}")

    for name, dest, old in restore:
        if os.path.lexists(dest):
            durable_replace(dest, pending / "discard" / name)
        if old is not None:
            ensure_directory(dest.parent)
            durable_replace(old, dest)


def rollback_legacy_publication(pending, destinations):
    # A legacy journal can only restore destinations with an explicit backup.
    old_names = validate_legacy_backups(pending / "old")
    for name, dest in reversed(destinations.items()):
        if name not in old_names:
            continue
        new, old = pending / "new" / name, pending / "old" / name
        if os.path.lexists(dest):
            if os.path.lexists(new):
                continue
            durable_replace(dest, new)
        ensure_directory(dest.parent)
        durable_replace(old, dest)


def retire_publication(pending, prefix, *, committed):
    try:
        with tempfile.TemporaryDirectory(dir=pending.parent, prefix=prefix,
                                         ignore_cleanup_errors=True) as temp:
            durable_replace(pending, Path(temp) / "retired")
    except OSError as exc:
        if not committed:
            raise
        print(f"[NOTICE] Release committed. Publication journal cleanup deferred: {exc}", file=sys.stderr)


def finish_publication(pending, destinations, paths, manifest, prefix):
    marker = pending / "committed"
    if manifest is not None and marker.exists():
        try:
            verify_generation(paths, manifest["zip"], recovering=True)
        except (FileNotFoundError, NotADirectoryError, RuntimeError, zipfile.BadZipFile, KeyError, UnicodeError):
            pass
        else:
            # A previous process may have stopped before persisting the marker's directory entry.
            with marker.open("r+b") as file:
                flush_file(file)
            sync_directory(pending)
            retire_publication(pending, prefix, committed=True)
            return True

    if manifest is None:
        rollback_legacy_publication(pending, destinations)
    else:
        # Make the rollback decision durable before restoring any destinations.
        if marker.exists():
            marker.unlink()
            sync_directory(pending)
        rollback_publication(pending, destinations, manifest["previous"])
    retire_publication(pending, prefix, committed=False)
    return False


def recover_pending(out_dir, zip_path):
    """Return whether recovery verified and kept an installed commit."""
    pending, _, prefix = transaction_paths(out_dir)
    if not os.path.lexists(pending):
        return False
    paths = release_paths(out_dir, zip_path)
    manifest = validate_journal(pending, paths)
    if manifest is not None:
        destinations = {name: paths[name] for name in manifest["previous"]}
    elif out_dir == MOD_DIR.resolve():
        destinations = {name: path for name, path in paths.items() if name != "module.prop"}
    else:
        destinations = paths
    return finish_publication(pending, destinations, paths, manifest, prefix)


def publish_release(out_dir, zip_path, payload, static_members):
    ensure_directory(out_dir.parent)
    pending, lock, prefix = transaction_paths(out_dir)
    with publication_lock(lock):
        recover_pending(out_dir, zip_path)
        if os.path.lexists(pending):
            raise RuntimeError("Previous release is committed. Pending cleanup blocks a new publication")
        paths = release_paths(out_dir, zip_path)
        with tempfile.TemporaryDirectory(dir=out_dir.parent, prefix=prefix,
                                         ignore_cleanup_errors=True) as work_dir:
            work = Path(work_dir)
            stage = work / "stage"
            new, old = stage / "new", stage / "old"
            new.mkdir(parents=True)
            old.mkdir()
            (stage / "discard").mkdir()
            write_release(new, payload, static_members)
            staged_paths = release_paths(new, new / RELEASE_NAME)
            digest = file_digest(staged_paths[RELEASE_NAME])
            verify_generation(staged_paths, digest, static_members=static_members)

            out_dir.mkdir(exist_ok=True)
            previous = {name: previous_digest(dest, name) for name, dest in paths.items()}
            for name, dest in paths.items():
                if name != "payload" and previous[name] is not None:
                    with dest.open("rb") as source, (old / name).open("wb") as backup:
                        shutil.copyfileobj(source, backup)
                        backup.flush()
                        shutil.copystat(dest, old / name)
                        flush_file(backup)
            write_synced(stage / "manifest.json", json.dumps({"zip": digest, "previous": previous}).encode("ascii"))
            for directory in (old, stage / "discard", stage, work, out_dir, out_dir.parent):
                sync_directory(directory)
            try:
                durable_replace(stage, pending)
                if previous["payload"] is not None:
                    durable_replace(paths["payload"], pending / "old" / "payload")
                for name, dest in paths.items():
                    if name == "module.prop" and previous[name] == sha256_bytes(mod_prop.encode("utf-8")):
                        continue
                    durable_replace(pending / "new" / name, dest)
                verify_generation(paths, digest)
                write_synced(pending / "committed", b"")
                sync_directory(pending)
            except Exception:
                if recover_pending(out_dir, zip_path):
                    return
                raise
            retire_publication(pending, prefix, committed=True)


def rebuild(out_dir, zip_path, helper, static_members):
    verify_helper_digest(sha256_bytes(helper))
    payload = archive_payload()
    binaries, san_span = build_libraries(payload)
    if set(binaries) != set(LIBRARY_HASHES):
        raise RuntimeError("Unexpected v3.9 patched library set")
    for name, expected in LIBRARY_HASHES.items():
        if len(binaries[name]) != BASELINE_LIBRARIES[name][0]:
            raise RuntimeError(f"Unexpected v3.9 size for {name}")
        if sha256_bytes(binaries[name]) != expected:
            raise RuntimeError(f"Unexpected v3.9 SHA-256 for {name}")
    payload.update(binaries)
    payload[HELPER_NAME] = helper
    payload["SHA256SUMS"] = "".join(
        f"{sha256_bytes(payload[name])}  {name}\n" for name in PAYLOAD_FILES
    ).encode("utf-8")
    publish_release(out_dir, zip_path, payload, static_members)
    return san_span


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def f32_div(numerator, denominator):
    if denominator == 0.0:
        if numerator == 0.0 or math.isnan(numerator):
            return math.nan
        sign = math.copysign(1.0, numerator) * math.copysign(1.0, denominator)
        return math.copysign(math.inf, sign)
    quotient = numerator / denominator
    if abs(quotient) >= 2.0**128 - 2.0**103:
        return math.copysign(math.inf, quotient)
    return f32(quotient)


def gma_accepts(points):
    """Model array_to_GMA's input checks, slope workspace, and rejection tests."""
    if not 2 <= len(points) <= 100:
        return False
    if any(not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0) for x, y in points):
        return False
    if any(x <= px or y < py for (px, py), (x, y) in zip(points, points[1:])):
        return False
    scaled = [(f32(f32(x) * 4095.0), f32(f32(y) * 4095.0)) for x, y in points]
    prev_x = prev_y = 0.0
    for i, (x, y) in enumerate(scaled):
        limit = 32 if x < 512 else 16 if x < 1024 else 8 if x < 2048 else 2
        if i or x:
            dx = f32(x - prev_x)
            if dx <= 0.0 or not f32_div(f32(y - prev_y), dx) < limit:
                return False
        prev_x, prev_y = x, y
    return prev_x == 4095.0 or (
        len(points) < 100
        and f32_div(f32(4095.0 - prev_y), f32(4095.0 - prev_x)) < 2.0
    )


def decode_test_code(code):
    # Disassemble the bytes extracted from the rebuilt .so.
    words = [f".inst {word:#x}" for word, in struct.iter_unpack("<I", code)]
    lines = asm_aarch64("\n".join(words), disassemble=True).splitlines()
    decoded = {}
    for line in lines:
        match = re.match(r"\s*([0-9a-f]+):\s+(\S+)(?:\s+([^<]*))?", line.split("//", 1)[0])
        if match:
            pc, op, args = match.groups()
            decoded[int(pc, 16)] = op, (args or "").replace(" ", "").split(",")
    return decoded


def emulate_tm_san(code, instructions, points, length, null_arg=None):
    """Execute only the instructions used by the emitted sanitizer."""
    from operator import add, mul, sub

    def float_bits(value):
        return struct.unpack("<I", struct.pack("<f", value))[0]

    def bits_float(value):
        return struct.unpack("<f", struct.pack("<I", value))[0]

    regs = {"x0": 0x40000, "x1": 0x10000, "x2": 0x20000, "x3": 0x30000,
            "x16": 0x1234, "x30": -4}
    original_args = {name: regs[name] for name in ("x0", "x1", "x2", "x3")}
    memory = {i * 4: word for i, (word,) in enumerate(struct.iter_unpack("<I", code))}
    for i, (x, y) in enumerate(points):
        memory[regs["x1"] + 4 * i] = float_bits(x)
        memory[regs["x2"] + 4 * i] = float_bits(y)
    memory[regs["x3"]] = length
    if null_arg:
        regs[null_arg] = 0
    initial = memory.copy()

    def reg_key(arg):
        return "x" + arg[1:] if arg.startswith("w") else arg

    def get(arg):
        if arg in ("xzr", "wzr"):
            return 0
        if arg.startswith("#"):
            return int(arg[1:], 0)
        return regs[reg_key(arg)]

    def put(arg, value):
        regs[reg_key(arg)] = value & 0xffffffff if arg.startswith("w") else value

    def fp(arg):
        return float(arg[1:]) if arg.startswith("#") else bits_float(get(arg))

    def address(args):
        if not args[0].startswith("["):
            return int(args[0], 0)
        base = get(args[0].lstrip("[").rstrip("]"))
        if len(args) == 1:
            return base
        offset = get(args[1].rstrip("]"))
        if len(args) == 3:
            offset <<= int(args[2].rstrip("]").split("#")[1])
        return base + offset

    relations = {
        "eq": (0,), "ne": (-1, 1, None), "lo": (-1,), "hs": (0, 1, None),
        "hi": (1, None), "ls": (-1, 0), "lt": (-1, None), "ge": (0, 1),
        "gt": (1,), "le": (-1, 0, None), "mi": (-1,), "vs": (None,),
    }
    arithmetic = {"fadd": add, "fsub": sub, "fmul": mul, "fdiv": f32_div,
                  "fmin": min, "fmax": max}
    pc = 0
    comparison = 0
    for _ in range(12000):
        op, args = instructions[pc]
        a, *rest = args
        pc += 4
        if op == "ret":
            pc = get(a or "x30")
            if pc == -4:
                break
        elif op == "bl":
            put("x30", pc)
            pc = int(a, 0)
        elif op == "b" or op.startswith("b."):
            if op == "b" or comparison in relations[op[2:]]:
                pc = int(a, 0)
        elif op in ("cbz", "cbnz"):
            if (get(a) == 0) == (op == "cbz"):
                pc = int(rest[0], 0)
        elif op in ("cmp", "fcmp"):
            read = fp if op == "fcmp" else get
            lhs, rhs = read(a), read(rest[0])
            comparison = None if math.isnan(lhs) or math.isnan(rhs) else (lhs > rhs) - (lhs < rhs)
        elif op in ("ldr", "str", "ldp", "stp"):
            pair = op.endswith("p")
            addr = address(rest[pair:])
            for reg in ([a, rest[0]] if pair else [a]):
                if op.startswith("l"):
                    put(reg, memory[addr])
                else:
                    memory[addr] = get(reg)
                addr += 4
        elif op == "adr":
            put(a, int(rest[0], 0))
        elif op == "mov":
            put(a, get(rest[0]))
        elif op == "fmov":
            b = rest[0]
            put(a, float_bits(fp(b)) if b.startswith("#") else get(b))
        elif op == "fabs":
            put(a, get(rest[0]) & 0x7fffffff)
        elif op in arithmetic:
            put(a, float_bits(arithmetic[op](*(fp(b) for b in rest))))
        elif op in ("add", "sub", "lsr"):
            b, c, *shift = rest
            v = get(c) << (int(shift[0].split("#")[1]) if shift else 0)
            if op == "lsr":
                put(a, get(b) >> v)
            else:
                put(a, get(b) + (v if op == "add" else -v))
        elif op == "cset":
            put(a, int(comparison in relations[rest[0]]))
        elif op == "cinc":
            b, condition = rest
            put(a, get(b) + (comparison in relations[condition]))
        else:
            raise RuntimeError(f"Unsupported sanitizer instruction at {pc - 4:#x}: {op} {args}")
    else:
        raise RuntimeError("Sanitizer did not return")

    if regs["x16"] != 0x1234:
        raise RuntimeError("Sanitizer clobbered wrapper return address")
    if null_arg:
        if memory != initial or regs.get("x14") != 0:
            raise RuntimeError(f"Null argument {null_arg} did not skip the setter safely")
        return None
    if any(regs[name] != value for name, value in original_args.items()):
        raise RuntimeError("Sanitizer clobbered a setter argument")
    n = memory[regs["x3"]]
    output = [(bits_float(memory[regs["x1"] + 4 * i]),
               bits_float(memory[regs["x2"] + 4 * i])) for i in range(n)]
    return output


def ms_log3_curve(toplimit):
    """mcpro24fps preset 74, 96 points, default offset, 10-bit quantization."""
    # c6.n7.C7 -> c6.a.f0, B0 and V. Java Math.round uses floor(x + 0.5).
    gain = 1 + math.floor(f32(f32(toplimit / 1000.0) * 37.0) + 0.5)
    step = f32(1 / 95.0)
    toe = f32(0.01125)
    points = []
    for i in range(96):
        x = f32(math.floor(f32(f32(i * step) * 1023.0) + 0.5) / 1023.0)
        u = f32(x * gain)
        if u < toe:
            value = f32(f32(f32(u * f32(76.2103)) / toe) + 95.0)
        else:
            argument = f32(f32(u + f32(0.01)) / f32(0.19))
            value = f32(f32(f32(math.log10(argument)) * 261.5) + 420.0)
        y = min(1.0, f32(math.floor(f32(f32(value / 1023.0) * 1023.0) + 0.5) / 1023.0))
        points.append((x, y))
    return points


def test_tonemap(code):
    instructions = decode_test_code(code)
    identity = [(0.0, 0.0), (1.0, 1.0)]
    tail = [(0.0, 0.0), (0.75, 0.5)]
    tiny_dx = [(0.75, 0.75), (0.75 + 2**-24, 1.0)]
    if gma_accepts(tail) or gma_accepts(tiny_dx):
        raise RuntimeError("GMA oracle accepted a known slope rejection")
    cases = [
        ("implicit tail", tail, 2, None),
        ("dx=2^-24", tiny_dx, 2, [(0.75, 0.75), (0.75 + 2**-24, 0.75)]),
        ("y clipping and monotonicity", [(0, -0.1), (0.5, 1.2), (0.75, 0.4), (1, 1.2)],
         4, [(0, 0), (0.5, 1), (0.75, 1), (1, 1)]),
        ("implicit head", [(0.015625, 0.5), (1, 1)], 2, [(0.015625, 31 / 64), (1, 1)]),
        ("tail requires identity", [(0.75 - 2**-24, 0.5), (0.75, 0.5)], 2, identity),
        ("duplicate x", [(0, 0), (0, 0.5)], 2, identity),
        ("decreasing x", [(0.75, 0), (0.5, 0.5)], 2, identity),
    ]
    for coordinate in (0, 1):
        for value in (math.nan, math.inf, -math.inf):
            point = [0.5, 0.5]
            point[coordinate] = value
            cases.append((f"{'xy'[coordinate]}={value}", [(0, 0), point, (1, 1)], 3, identity))
    for value in (-0.1, 1.2):
        cases.append((f"x={value}", [(value, 0), (1, 1)], 2, identity))
    for length in (0, 1, 102):
        cases.append((f"len={length}", [(0.25, 0.5), (0.75, 0.5)], length, identity))
    full = [(i / 99, i / 99) for i in range(100)]
    cases.extend((
        ("len=100, explicit endpoint", full, 100, full),
        ("len=100, implicit tail", [(i / 100, i / 100) for i in range(100)], 100, identity),
        ("len=101, GMA workspace limit", [(i / 100, i / 100) for i in range(101)], 101, identity),
    ))
    def next_down(x):
        word = struct.unpack("<I", struct.pack("<f", x))[0]
        return struct.unpack("<f", struct.pack("<I", word - 1))[0]

    for boundary, low_limit, cap in ((512, 16, 15.5), (1024, 8, 7.5), (2048, 2, 1.9375)):
        x = f32(boundary / 4095.0)
        prev = f32(x - 1 / 128)
        for end, equality in ((next_down(x), False), (x, True)):
            curve = [(prev, 0), (end, f32((end - prev) * low_limit)), (1, 1)]
            if gma_accepts(curve) == equality:
                raise RuntimeError(f"Incorrect boundary fixture at {boundary}")
            expected_y = f32(cap * f32(end - prev)) if equality else curve[1][1]
            cases.append((f"x*4095 {'=' if equality else '<'} {boundary}", curve, 3,
                          [(prev, 0), (end, expected_y), (1, 1)]))

    for name, points, length, expected in cases:
        actual = emulate_tm_san(code, instructions, points, length)
        expected = [(f32(x), f32(y)) for x, y in expected] if expected is not None else None
        if not gma_accepts(actual) or (expected is not None and actual != expected):
            raise RuntimeError(f"{name}: unexpected sanitizer output {actual[:4]}")
        print(f"[PASS] {name}")
    for toplimit in (210, 1000):
        points = ms_log3_curve(toplimit)
        if gma_accepts(points) != (toplimit == 210):
            raise RuntimeError(f"Unexpected original mS-Log3 slope at tl={toplimit}")
        actual = emulate_tm_san(code, instructions, points, len(points))
        if not gma_accepts(actual) or len(actual) != len(points):
            raise RuntimeError(f"mS-Log3 tl={toplimit} rejected after sanitizing")
        if actual[0] != points[0] or actual[2:] != points[2:]:
            raise RuntimeError(f"mS-Log3 tl={toplimit} changed outside the steep segment")
        if (actual[1] == points[1]) != (toplimit == 210):
            raise RuntimeError(f"Unexpected mS-Log3 toe change at tl={toplimit}")
        print(f"[PASS] mS-Log3 tl={toplimit}")

    for reg in ("x0", "x1", "x2", "x3"):
        emulate_tm_san(code, instructions, identity, 2, null_arg=reg)
        print(f"[PASS] null {reg}")


def test_encoders():
    src = 1 << 44
    encoders = (
        (encode_b, (), 1 << 27, 4),
        (encode_bcond, (1,), 1 << 20, 4),
        (encode_cbz, (2,), 1 << 20, 4),
        (encode_adr, (10,), 1 << 20, 4),
        (encode_adrp, (8,), 1 << 32, 4096),
    )
    for encode, args, span, step in encoders:
        for target in (src - span, src + span - step):
            if len(encode(src, target, *args)) != 4:
                raise RuntimeError(f"{encode.__name__} returned a non-instruction")
        for pc, target in ((src + 2, src), (src, src + step - 2),
                           (src, src - span - step), (src, src + span)):
            try:
                encode(pc, target, *args)
            except RuntimeError:
                continue
            raise RuntimeError(f"{encode.__name__} accepted {pc:#x} -> {target:#x}")
    print("[PASS] AArch64 encoder alignment and signed immediate limits")


def test_library_baselines(baseline, helper, static_members):
    from unittest.mock import patch

    for name in BASELINE_LIBRARIES:
        valid = baseline[name]
        for damaged, reason in ((valid[:-1], "size"), (bytes([valid[0] ^ 1]) + valid[1:], "SHA-256")):
            with patch.dict(globals(), {"archive_payload": lambda: {**baseline, name: damaged}}), \
                    patch(f"{__name__}.asm_aarch64") as assemble, \
                    patch(f"{__name__}.publish_release") as publish:
                try:
                    rebuild(None, None, helper, static_members)
                except RuntimeError as exc:
                    if str(exc) != f"Unexpected v3.7 {reason} for {name}":
                        raise
                else:
                    raise RuntimeError(f"Accepted invalid v3.7 {reason} for {name}")
                assemble.assert_not_called()
                publish.assert_not_called()
    print("[PASS] all four baseline guards rejected truncation and one-byte mutation before patching or publication")


def test_changed_ranges(name, before, after, ranges):
    start = 0
    for lo, hi in (*ranges, (len(before), len(before))):
        if before[start:lo] != after[start:lo]:
            raise RuntimeError(f"{name} changed outside the patch at {start:#x}..{lo:#x}")
        start = hi
    if len(before) != len(after):
        raise RuntimeError(f"{name} changed size")


def test_featurepolicy(before, after):
    test_changed_ranges("featurepolicy", before, after,
                        ((0xd0, 0xe0), (0x10b9d4, 0x10b9d8), (0x10ba40, 0x10ba5c)))
    if struct.unpack_from("<QQ", after, 0xd0) != (0xcda5c, 0xcda5c):
        raise RuntimeError("Incorrect featurepolicy RX segment size")

    base = 0x10b94c
    decoded = decode_test_code(after[base:0x10ba5c])
    instructions = {
        0x10b9d4: ("b", (0x10ba40,)),
        0x10ba04: ("mov", ("w27", "w0")),
        0x10ba40: ("cmp", ("w23", "#0xf00")),
        0x10ba44: ("b.ne", (0x10ba54,)),
        0x10ba48: ("cbnz", ("w25", 0x10ba54)),
        0x10ba4c: ("cmp", ("w26", "#0x3c")),
        0x10ba50: ("b.ls", (0x10ba04,)),
        0x10ba54: ("mov", ("w0", "#0x7")),
        0x10ba58: ("b", (0x10ba04,)),
    }
    for pc, (op, operands) in instructions.items():
        args = [hex(arg - base) if isinstance(arg, int) else arg for arg in operands]
        if decoded.get(pc - base) != (op, args):
            raise RuntimeError(f"Unexpected featurepolicy disassembly at {pc:#x}: {decoded.get(pc - base)}")
        print(f"{pc:#x}: {op} " + ", ".join(hex(arg) if isinstance(arg, int) else arg for arg in operands))

    def sensor_mode(width, height, smvr, fps, vendor_mode):
        regs = {"w0": vendor_mode, "w21": 0, "w23": width, "w24": height, "w25": smvr, "w26": fps}
        pc = 0
        comparison = 0
        for _ in range(40):
            op, args = decoded[pc]
            if op == "mov":
                dest, source = args
                regs[dest] = int(source[1:], 0) if source.startswith("#") else regs[source]
                if dest == "w27":
                    return regs[dest]
            elif op == "cmp":
                reg, source, *shift = args
                value = int(source[1:], 0) if source.startswith("#") else regs[source]
                if shift:
                    comparison = regs[reg] - (value << int(shift[0].removeprefix("lsl#"), 0))
                else:
                    comparison = regs[reg] - value
            else:
                if op == "cbnz":
                    taken = regs[args[0]] != 0
                else:
                    taken = {"b": True, "b.eq": comparison == 0, "b.ne": comparison != 0,
                             "b.hi": comparison > 0, "b.hs": comparison >= 0,
                             "b.lo": comparison < 0, "b.ls": comparison <= 0}[op]
                if taken:
                    pc = int(args[-1], 0)
                    continue
            pc += 4
        raise RuntimeError("Featurepolicy mode selection did not return")

    vendor = 5
    cases = ((3840, 2160, 1, 0, 7), (3840, 2160, 1, 30, 7),
             (3840, 2160, 0, 0, vendor), (3840, 2160, 0, 30, vendor),
             (3840, 2160, 0, 60, vendor), (3840, 2160, 0, 61, 7), (3840, 2160, 0, 120, 7),
             (3840, 2160, 0, 121, vendor), (4096, 2160, 0, 60, 7), (4096, 2304, 0, 120, 7),
             (1920, 1080, 0, 60, 7), (1920, 1080, 1, 0, 3), (1920, 1080, 0, 90, 3))
    for width, height, smvr, fps, expected in cases:
        actual = sensor_mode(width, height, smvr, fps, vendor)
        if actual != expected:
            raise RuntimeError(f"Incorrect mode for {width}x{height} SMVR={smvr} fps={fps}: {actual}")
        print(f"[PASS] featurepolicy openId=0 {width}x{height} w25={smvr} w26={fps}: mode={actual}")
    print("[PASS] featurepolicy RX p_filesz=p_memsz=0xcda5c and patch byte ranges")


def test_metastore(before, after):
    test_changed_ranges("metastore", before, after, ((0x1993c0, 0x1993c4), (0x1995b0, 0x1995c4)))
    base = 0x1993b0
    code = decode_test_code(after[base:0x19949c])

    def operands(pc, mnemonic, *expected):
        op, args = code[pc - base]
        if op != mnemonic or (expected and tuple(args) != expected):
            raise RuntimeError(f"Unexpected metastore instruction at {pc:#x}: {op} {args}")
        return args

    def immediate(pc, mnemonic, register):
        dest, value, *shift = operands(pc, mnemonic)
        if dest != register or shift not in ([], ["lsl#16"]):
            raise RuntimeError(f"Unexpected metastore immediate operands at {pc:#x}")
        return int(value[1:], 0) << (16 if shift else 0)

    original = ((3840, 2160), (4096, 2160), (4096, 2304))
    for loop, tag_pc, tag, expected_table, expected_pairs in (
        (0x1993c0, 0x1993b0, 0x10023, 0x1995b0, ((2240, 1260), *original)),
        (0x19944c, 0x19943c, 0x800f0001, 0x1994f0, original),
    ):
        reg, address = operands(loop, "adr")
        table = base + int(address, 0)
        actual_tag = immediate(tag_pc, "mov", "w2") | immediate(tag_pc + 4, "movk", "w2")
        if (reg, table, actual_tag) != ("x9", expected_table, tag):
            raise RuntimeError(f"Incorrect metastore table consumer at {loop:#x}")
        operands(loop + 4, "add", "x9", "x9", "w21", "uxtw#2")
        operands(loop + 8, "ldrh", "w10", "[x9]")
        exit_pc = 0x199420 if tag == 0x10023 else 0x199488
        operands(loop + 12, "cbz", "w10", hex(exit_pc - base))
        operands(loop + 16, "ldrh", "w11", "[x9", "#0x2]")
        pairs = tuple(struct.iter_unpack("<HH", after[table:table + 4 * (len(expected_pairs) + 1)]))
        if pairs != (*expected_pairs, (0, 0)):
            raise RuntimeError(f"Incorrect metastore table at {table:#x}")

        if tag == 0x10023:
            low = immediate(0x1993d8, "mov", "w22")
            high = immediate(0x1993dc, "mov", "w12")
            batch = immediate(0x1993e0, "mov", "w13")
            operands(0x1993d4, "stp", "w10", "w11", "[sp", "#0x70]")
            operands(0x1993e4, "stp", "w22", "w12", "[sp", "#0x78]")
            operands(0x1993e8, "str", "w13", "[sp", "#0x80]")
            operands(0x199408, "cmp", "w22", "#0x1e")
            operands(0x19940c, "b.ne", hex(0x199418 - base))
            fixed = immediate(0x199410, "mov", "w22")
            operands(0x199414, "b", hex(0x1993dc - base))
            next_pair = 0x199418
            suffixes = ((low, high, batch), (fixed, high, batch))
            expected_suffixes = ((30, 120, 4), (120, 120, 4))
        else:
            rate = immediate(0x199460, "mov", "w12")
            batch = immediate(0x199464, "mov", "w13")
            operands(0x199468, "stp", "w10", "w11", "[sp", "#0x70]")
            operands(0x19946c, "stp", "w12", "w13", "[sp", "#0x78]")
            next_pair = 0x199480
            suffixes = ((rate, batch),)
            expected_suffixes = ((120, 4),)
        operands(next_pair, "add", "w21", "w21", "#0x1")
        operands(next_pair + 4, "b", hex(loop - base))
        tuples = [pair + suffix for pair in pairs if pair[0] for suffix in suffixes]
        if tuples != [pair + suffix for pair in expected_pairs for suffix in expected_suffixes]:
            raise RuntimeError(f"Incorrect metastore tuples for {tag:#x}")
        print(f"{loop:#x}: adr {reg}, {table:#x}")
        print(f"[PASS] metastore {tag:#010x} table={pairs} tuples={tuples}")
    print("[PASS] metastore patch byte ranges")


def test_ggm_hooks(imp):
    def target(pc, bits, shift):
        word, = struct.unpack_from("<I", imp, pc)
        sign = 1 << (bits - 1)
        imm = (word >> shift) & (2 * sign - 1)
        return pc + 4 * ((imm ^ sign) - sign)

    ggm = target(0x127b8c, 26, 0)
    if any(target(pc, 26, 0) != ggm for pc in (0x1298ec, 0x12b4fc)):
        raise RuntimeError("GGM calls do not share one entry")
    cmp_word, branch = struct.unpack_from("<2I", imp, ggm)
    if cmp_word != 0xf110005f or branch & 0xff00001f != 0x54000001:
        raise RuntimeError("Missing GGM memcpy size guard")
    orig = target(ggm + 4, 19, 5)
    if not ggm + 8 <= orig < CAVE_END or imp[orig:orig + 4] != encode_b(orig, 0x316250):
        raise RuntimeError("GGM size guard does not tail-call memcpy@plt")
    print("[PASS] GGM non-1024-byte memcpy fallback")

    tggm = target(0x20b18c, 26, 0)
    code = decode_test_code(imp[tggm:tggm + 4 * 19])
    bfi_word, = struct.unpack_from("<I", imp, tggm + 17 * 4)
    if (code.get(0) != ("mov", ["w11", "w20"])
            or bfi_word != 0x331f2568  # bfi w8, w11, #1, #10
            or any(args[0] in ("w20", "x20") for _, args in code.values())):
        raise RuntimeError("TGGM does not preserve w20 and insert w11")
    print("[PASS] TGGM w20 preservation")


def isolated_output_paths(path):
    out_dir = path.resolve()
    zip_path = out_dir / RELEASE_NAME
    pending, lock, _ = transaction_paths(out_dir)
    canonical_pending, canonical_lock, canonical_prefix = transaction_paths(MOD_DIR)
    canonical = (MOD_DIR, REL_DIR / RELEASE_NAME, canonical_pending, canonical_lock)
    reserved = {*canonical, *(entry.resolve() for entry in canonical)}
    work_parent = canonical_pending.parent.resolve()

    for candidate in (Path(os.path.abspath(path)), out_dir, zip_path, pending, lock):
        for entry in {candidate, candidate.resolve()}:
            prefix_match = (entry.is_relative_to(work_parent) and entry != work_parent
                            and os.path.normcase(entry.relative_to(work_parent).parts[0]).startswith(
                                os.path.normcase(canonical_prefix)))
            if prefix_match or any(entry.is_relative_to(other) or other.is_relative_to(entry)
                                   for other in reserved):
                raise RuntimeError(f"--out-dir overlaps the canonical release: {entry}")
    return out_dir, zip_path


def release_snapshot(out_dir, zip_path, *, timestamps=False):
    payload = out_dir / "payload"
    paths = [out_dir / "module.prop", zip_path, *payload.iterdir()]
    return {path.name: (sha256_bytes(path.read_bytes()), path.stat().st_mtime_ns if timestamps else None)
            for path in paths}


def test_helper_rejection(root):
    try:
        read_helper(root / "missing.ko", root / "output")
    except RuntimeError as exc:
        if "Missing helper:" not in str(exc):
            raise
    else:
        raise RuntimeError("Accepted a missing helper")
    print("[PASS] rejected missing helper")
    # Exercise these exact digests without opening the archived or staged helpers.
    for digest, reason in (
        ("d5389ca745b772d73264b371c484114befa88d97ba79e3a1cec33740c5d14571", "archived v3.7 helper"),
        ("f1e62dcee9aa4eeb802a0f950c6f5c2226e0a15a39a1c15fadfb197ab0fa0b69", "wrong-rate 60/80 fps helper"),
        ("0" * 64, "Unapproved"),
    ):
        try:
            verify_helper_digest(digest)
        except RuntimeError as exc:
            if reason not in str(exc):
                raise
        else:
            raise RuntimeError(f"Accepted {reason}")
        print(f"[PASS] rejected {reason}")


def test_publication(out_dir, zip_path, static_members):
    from unittest.mock import patch

    (out_dir / "test-root-script.sh").write_bytes(b"preserve me\n")
    (out_dir / "webroot").mkdir()
    (out_dir / "webroot/test.html").write_bytes(b"preserve me\n")
    expected = release_snapshot(out_dir, zip_path)
    (out_dir / "module.prop").write_bytes(b"version=previous\n")
    with zipfile.ZipFile(zip_path, "a") as previous:
        previous.comment = b"previous generation"
    stale = out_dir / "payload/stale-file"
    stale.write_bytes(b"previous generation\n")
    before = release_snapshot(out_dir, zip_path)
    payload = {p.name: p.read_bytes() for p in (out_dir / "payload").iterdir() if p != stale}
    replace = os.replace

    def fail_zip_install(src, dst):
        if src.name == RELEASE_NAME and src.parent.name == "new" and dst == zip_path:
            raise OSError("injected ZIP replacement failure")
        return replace(src, dst)

    with patch.object(os, "replace", side_effect=fail_zip_install):
        try:
            publish_release(out_dir, zip_path, payload, static_members)
        except OSError as exc:
            if str(exc) != "injected ZIP replacement failure":
                raise
        else:
            raise RuntimeError("Publication did not report the injected failure")
    if release_snapshot(out_dir, zip_path) != before:
        raise RuntimeError("Failed publication changed the previous generation")
    print("[PASS] failed ZIP publication restored the previous payload, manifest, metadata, and ZIP")

    publish_release(out_dir, zip_path, payload, static_members)
    if (release_snapshot(out_dir, zip_path) != expected
            or (out_dir / "test-root-script.sh").read_bytes() != b"preserve me\n"
            or (out_dir / "webroot/test.html").read_bytes() != b"preserve me\n"):
        raise RuntimeError("Publication left stale files or changed module root inputs")
    print("[PASS] successful replacement removed stale payload files and preserved module root files")


def test_publication_recovery(out_dir, zip_path, static_members):
    from unittest.mock import patch

    class Interrupted(BaseException):
        pass

    expected = release_snapshot(out_dir, zip_path)
    payload = {p.name: p.read_bytes() for p in (out_dir / "payload").iterdir()}
    pending = out_dir.parent / f".{out_dir.name}.v39.pending"
    replace = os.replace

    restart = [sys.executable, __file__, "--out-dir", out_dir, "--helper-ko", out_dir.parent / "missing.ko"]
    interrupted_backup = ("uncommitted", "legacy uncommitted", "retirement ENOSPC")
    rollback_cases = (*interrupted_backup, "missing ZIP", "corrupt manifest",
                      "corrupt metadata", "missing output directory")
    for case in (*rollback_cases, "committed", "retire failure"):
        # Give the previous ZIP distinct bytes while preserving its contents.
        with zipfile.ZipFile(zip_path, "a") as previous:
            previous.comment = b"previous generation"
        before = release_snapshot(out_dir, zip_path)

        def interrupt(src, dst):
            if case in interrupted_backup and dst == pending / "old/payload":
                replace(src, dst)
                raise Interrupted()
            if src == pending and dst.name in ("finished", "retired"):
                if case == "retire failure":
                    raise OSError("injected retirement sharing violation")
                raise Interrupted()
            return replace(src, dst)

        with patch.object(os, "replace", side_effect=interrupt):
            try:
                publish_release(out_dir, zip_path, payload, static_members)
            except Interrupted:
                if case == "retire failure":
                    raise
            else:
                if case != "retire failure":
                    raise RuntimeError(f"Publication did not hit the interruption for {case}")

        if not pending.is_dir():
            raise RuntimeError(f"Publication did not leave a journal for {case}")
        if case in interrupted_backup and (out_dir / "payload").exists():
            raise RuntimeError("The interruption did not leave the payload in old/")
        if case == "retire failure" and release_snapshot(out_dir, zip_path) != expected:
            raise RuntimeError("Deferred retirement changed the committed generation")
        if case == "legacy uncommitted":
            (pending / "manifest.json").unlink()
            (pending / "discard").rmdir()
        elif case == "retirement ENOSPC":
            with patch.object(tempfile, "TemporaryDirectory",
                              side_effect=OSError(errno.ENOSPC, "No space left on device")):
                try:
                    recover_pending(out_dir, zip_path)
                except OSError as exc:
                    if exc.errno != errno.ENOSPC:
                        raise
                else:
                    raise RuntimeError("Recovery did not report the retirement allocation failure")
            if (not pending.is_dir() or not (out_dir / "payload").is_dir()
                    or release_snapshot(out_dir, zip_path) != before):
                raise RuntimeError("Retirement ENOSPC prevented restoration of the previous release")
            print("[PASS] restored payload, manifest, metadata and ZIP before retirement ENOSPC")
        elif case == "missing ZIP":
            zip_path.unlink()
        elif case == "corrupt manifest":
            (out_dir / "payload/SHA256SUMS").write_bytes(b"corrupt manifest\n")
        elif case == "corrupt metadata":
            (out_dir / "module.prop").write_bytes(b"corrupt metadata\n")
        elif case == "missing output directory":
            os.replace(out_dir, out_dir.with_name("removed-destinations"))

        result = subprocess.run(restart, capture_output=True, text=True)
        if result.returncode != 1 or "Missing helper:" not in result.stderr:
            raise RuntimeError(f"Restart did not reject the missing helper for {case}: {result.stderr}")
        restored = before if case in rollback_cases else expected
        if pending.exists() or release_snapshot(out_dir, zip_path) != restored:
            raise RuntimeError(f"Restart did not recover the correct generation for {case}")
        print(f"[PASS] recovery with a missing helper after {case}")

    with zipfile.ZipFile(zip_path, "a") as previous:
        previous.comment = b"previous generation"
    real_sync = sync_directory
    failed = False

    def fail_first_marker_sync(path):
        nonlocal failed
        if path == pending and (pending / "committed").exists() and not failed:
            failed = True
            raise OSError("transient post-marker dir sync")
        real_sync(path)

    with patch.dict(globals(), {"sync_directory": fail_first_marker_sync}):
        publish_release(out_dir, zip_path, payload, static_members)
    if not failed or pending.exists() or release_snapshot(out_dir, zip_path) != expected:
        raise RuntimeError("Transient post-marker sync recovery did not keep the new release")
    print("[PASS] publication succeeded after recovering a transient post-marker sync error")

    pending.mkdir()
    (pending / "old").mkdir()
    (pending / "new").write_bytes(b"unexpected file\n")
    result = subprocess.run(restart, capture_output=True, text=True)
    if (result.returncode != 1 or "Unexpected publication entry type:" not in result.stderr
            or not (pending / "new").is_file() or release_snapshot(out_dir, zip_path) != expected):
        raise RuntimeError(f"Restart did not safely reject the malformed journal: {result.stderr}")
    print("[PASS] rejected a malformed journal while preserving the installed release")


def test_output_isolation():
    for name in (".dcg16_50mp.v39.pending", ".dcg16_50mp.v39.pending/old",
                 ".dcg16_50mp.v39.lock", ".dcg16_50mp.v39-test-work/stage"):
        try:
            isolated_output_paths(REL_DIR / name)
        except RuntimeError as exc:
            if "overlaps the canonical" not in str(exc):
                raise
        else:
            raise RuntimeError(f"Accepted a reserved --out-dir: {name}")
    print("[PASS] rejected canonical journal, lock, and work paths as isolated outputs")


def test_damaged_legacy_backups(module, zip_path):
    installed = release_snapshot(module, zip_path, timestamps=True)
    pending, _, _ = transaction_paths(module)
    destinations = release_paths(module, zip_path)

    first_member = PAYLOAD_FILES[0]
    short_manifest = f"{file_digest(module / 'payload' / first_member)}  {first_member}\n".encode("utf-8")
    invalid_metadata = {
        "vertical tabs": b"description=legacy\vid=dcg16_50mp\vversion=3.9\n",
        "form feeds": b"description=legacy\fid=dcg16_50mp\fversion=3.9\n",
        "carriage returns": b"description=legacy\rid=dcg16_50mp\rversion=3.9\n",
        "Unicode line separators": b"description=legacy\xe2\x80\xa8id=dcg16_50mp\xe2\x80\xa8version=3.9\n",
    }
    prop_replacements = {f"module.prop with {label}": data for label, data in invalid_metadata.items()}
    zip_replacements = {
        "ZIP with invalid module.prop": ("module.prop", b"id=dcg16_50mp\nversion=\xff\n"),
        "ZIP with incomplete manifest": ("payload/SHA256SUMS", short_manifest),
        **{f"ZIP with {label}": ("module.prop", data) for label, data in prop_replacements.items()},
    }
    cases = ("empty ZIP", "corrupt payload", *prop_replacements, *zip_replacements,
             "payload with incomplete manifest")
    for case in cases:
        new, old = pending / "new", pending / "old"
        new.mkdir(parents=True)
        old.mkdir()
        if case == "empty ZIP":
            (new / "payload").mkdir()
            (old / RELEASE_NAME).write_bytes(b"")
        elif case in prop_replacements:
            (new / "payload").mkdir()
            shutil.copyfile(zip_path, new / RELEASE_NAME)
            (old / "module.prop").write_bytes(prop_replacements[case])
        elif case in zip_replacements:
            (new / "payload").mkdir()
            shutil.copyfile(module / "module.prop", new / "module.prop")
            member, replacement = zip_replacements[case]
            with zipfile.ZipFile(zip_path) as source, zipfile.ZipFile(old / RELEASE_NAME, "w") as backup:
                for info in source.infolist():
                    data = replacement if info.filename == member else source.read(info)
                    backup.writestr(info, data)
        else:
            shutil.copyfile(zip_path, old / RELEASE_NAME)
            backup = old / "payload"
            if case == "corrupt payload":
                shutil.copytree(module / "payload", backup)
                (backup / first_member).write_bytes(b"corrupt payload\n")
            else:
                backup.mkdir()
                shutil.copyfile(module / "payload" / first_member, backup / first_member)
                (backup / "SHA256SUMS").write_bytes(short_manifest)
        journal_before = directory_digest(pending)

        for recover in (lambda: recover_pending(module, zip_path),
                        lambda: validate_journal(pending, destinations),
                        lambda: rollback_legacy_publication(pending, destinations)):
            try:
                recover()
            except RuntimeError as exc:
                if "Damaged legacy publication backup:" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"Recovery accepted a legacy journal with {case}")
            if (release_snapshot(module, zip_path, timestamps=True) != installed
                    or directory_digest(pending) != journal_before):
                raise RuntimeError(f"Rejected legacy journal with {case} changed the release or journal")
        print(f"[PASS] rejected legacy {case} backup and preserved the installed release and journal")
        shutil.rmtree(pending)


def test_canonical_metadata(root, published, static_members):
    from unittest.mock import patch

    module = root / MOD_DIR.name
    module.mkdir()
    module_prop = module / "module.prop"
    module_prop.write_bytes(mod_prop.encode("utf-8"))
    os.utime(module_prop, (946684800, 946684800))
    before = module_prop.read_bytes(), module_prop.stat().st_mtime_ns
    payload = {p.name: p.read_bytes() for p in (published / "payload").iterdir()}
    zip_path = root / RELEASE_NAME
    with patch.dict(globals(), {"MOD_DIR": module, "REL_DIR": root}):
        publish_release(module, zip_path, payload, static_members)
        if (module_prop.read_bytes(), module_prop.stat().st_mtime_ns) != before:
            raise RuntimeError("Canonical publication changed module.prop bytes or mtime")
        with zipfile.ZipFile(zip_path) as release:
            if release.read("module.prop") != before[0]:
                raise RuntimeError("Canonical ZIP has incorrect module.prop bytes")
        installed = release_snapshot(module, zip_path, timestamps=True)
        pending, _, _ = transaction_paths(module)
        (pending / "new").mkdir(parents=True)
        (pending / "old").mkdir()
        (pending / "new/module.prop").write_bytes(before[0])
        try:
            recover_pending(module, zip_path)
        except RuntimeError as exc:
            if "Legacy publication journal" not in str(exc):
                raise
        else:
            raise RuntimeError("Recovery accepted a legacy journal containing only new/module.prop")
        if release_snapshot(module, zip_path, timestamps=True) != installed:
            raise RuntimeError("Rejected legacy journal changed the installed canonical release")
        print("[PASS] rejected the module.prop-only legacy journal and preserved the canonical fixture")
        (pending / "new/module.prop").unlink()
        (pending / "new").rmdir()
        (pending / "old").rmdir()
        pending.rmdir()

        destinations = release_paths(module, zip_path)
        manifest = {
            "zip": file_digest(zip_path),
            "previous": {name: previous_digest(path, name) for name, path in destinations.items()
                         if name != "module.prop"},
        }
        (pending / "new").mkdir(parents=True)
        (pending / "old").mkdir()
        (pending / "discard").mkdir()
        (pending / "manifest.json").write_text(json.dumps(manifest), encoding="ascii")
        discarded_prop = pending / "discard" / "module.prop"
        try:
            os.symlink("missing-target", discarded_prop)
        except (OSError, NotImplementedError):
            discarded_prop.write_bytes(before[0])
            entry_type = "regular file fallback"
        else:
            entry_type = "dangling symlink"

        with patch(f"{__name__}.finish_publication", side_effect=AssertionError("Recovery reached publication")):
            for validate in (lambda: validate_journal(pending, destinations),
                             lambda: recover_pending(module, zip_path)):
                try:
                    validate()
                except RuntimeError as exc:
                    if "Unexpected module.prop in a prior canonical journal:" not in str(exc):
                        raise
                else:
                    raise RuntimeError(f"Accepted discard/module.prop in a prior canonical journal ({entry_type})")
        if release_snapshot(module, zip_path, timestamps=True) != installed:
            raise RuntimeError("Rejected prior canonical journal changed the installed release")
        discarded_prop.unlink()
        shutil.rmtree(pending)
        print(f"[PASS] rejected prior canonical discard/module.prop ({entry_type}) before recovery")

        test_damaged_legacy_backups(module, zip_path)
        module_prop.write_bytes(b"id=dcg16_50mp\nversion=3.9\n")
        publish_release(module, zip_path, payload, static_members)
        verify_generation(release_paths(module, zip_path), file_digest(zip_path), static_members=static_members)
    print("[PASS] canonical publication preserved matching module.prop and replaced older metadata")


def self_test(helper, static_members):
    test_encoders()
    test_output_isolation()
    baseline = archive_payload()
    test_library_baselines(baseline, helper, static_members)
    canonical_zip = REL_DIR / RELEASE_NAME
    canonical_before = release_snapshot(MOD_DIR, canonical_zip, timestamps=True)
    inherited = {name: data for name, data in baseline.items() if name not in LIBRARY_HASHES}
    with tempfile.TemporaryDirectory(prefix="v39-tmfix-") as temp:
        root = Path(temp)
        sync_directory(root)
        if os.name == "nt":
            try:
                sync_directory(root / "missing-directory")
            except FileNotFoundError:
                pass
            else:
                raise RuntimeError("Windows directory sync accepted a missing directory")
        print("[PASS] synced a real temporary directory")
        test_helper_rejection(root)
        first, first_zip = isolated_output_paths(root / "first")
        second, second_zip = isolated_output_paths(root / "second")
        start, size = rebuild(first, first_zip, helper, static_members)
        if rebuild(second, second_zip, helper, static_members) != (start, size):
            raise RuntimeError("Sanitizer layout differed across clean rebuilds")
        if release_snapshot(first, first_zip) != release_snapshot(second, second_zip):
            raise RuntimeError("Clean isolated builds differ")
        for out, zip_path in ((first, first_zip), (second, second_zip)):
            dest = out / "payload"
            files = {p.name: p.read_bytes() for p in dest.iterdir()}
            if files.keys() != {*PAYLOAD_FILES, "SHA256SUMS"}:
                raise RuntimeError("Clean rebuild did not produce exactly the whitelisted payload")
            for name, data in inherited.items():
                if files[name] != data:
                    raise RuntimeError(f"Inherited payload member changed: {name}")
            expected = "".join(f"{sha256_bytes(files[name])}  {name}\n" for name in PAYLOAD_FILES)
            if files["SHA256SUMS"] != expected.encode("utf-8"):
                raise RuntimeError("SHA256SUMS differs from the 20-file payload whitelist")
            if files[HELPER_NAME] != helper or sha256_bytes(files[HELPER_NAME]) != APPROVED_HELPER_SHA256:
                raise RuntimeError("Build did not preserve the approved helper bytes")
            for name, digest in LIBRARY_HASHES.items():
                if sha256_bytes(files[name]) != digest:
                    raise RuntimeError(f"v3.9 library regression for {name}")
            if (out / "module.prop").read_bytes() != mod_prop.encode("utf-8"):
                raise RuntimeError("Incorrect v3.9 module metadata")
            members = dict(static_members)
            members["module.prop"] = mod_prop.encode("utf-8")
            members.update({f"payload/{name}": data for name, data in files.items()})
            with zipfile.ZipFile(zip_path) as archive:
                if archive.namelist() != sorted(members) or any(archive.read(name) != data
                                                               for name, data in members.items()):
                    raise RuntimeError("ZIP membership or contents differ from the release inputs")
        for name, digest in LIBRARY_HASHES.items():
            print(f"[PASS] exact SHA-256 {name}: {digest}")
        print(f"[PASS] exact SHA-256 {HELPER_NAME}: {APPROVED_HELPER_SHA256}")
        print("[PASS] two isolated builds produced identical full payloads, manifests, metadata, and ZIPs")
        test_publication(second, second_zip, static_members)
        test_publication_recovery(second, second_zip, static_members)
        test_canonical_metadata(root, first, static_members)
        for name, test in ((FEATURE_LIB, test_featurepolicy), (METASTORE_LIB, test_metastore)):
            test(baseline[name], (first / "payload" / name).read_bytes())
        imp = (first / "payload" / CAM_LIB).read_bytes()
        test_ggm_hooks(imp)
        test_tonemap(imp[start:start + size])
    if release_snapshot(MOD_DIR, canonical_zip, timestamps=True) != canonical_before:
        raise RuntimeError("Isolated builds changed the canonical stage or ZIP")
    print("[PASS] canonical payload, module.prop, and ZIP bytes and modification times unchanged")
    print("[PASS] self-test")


def main():
    parser = argparse.ArgumentParser(description="Rebuild the v3.9 camera module payload and ZIP")
    parser.add_argument("--out-dir", type=Path,
                        help="isolated directory for payload/, module.prop and the ZIP")
    parser.add_argument("--helper-ko", type=Path, default=DEFAULT_HELPER_KO,
                        help="path to the independently verified production helper")
    parser.add_argument("--self-test", action="store_true",
                        help="run regression tests and two clean builds in temporary directories")
    args = parser.parse_args()
    try:
        out_dir, zip_path = (isolated_output_paths(args.out_dir) if args.out_dir is not None
                             else (MOD_DIR.resolve(), REL_DIR / RELEASE_NAME))
        if not args.self_test:
            ensure_directory(out_dir.parent)
            _, lock, _ = transaction_paths(out_dir)
            with publication_lock(lock):
                recover_pending(out_dir, zip_path)
        helper = read_helper(args.helper_ko, out_dir)
        static_members = module_static_members()
        if args.self_test:
            self_test(helper, static_members)
        else:
            rebuild(out_dir, zip_path, helper, static_members)
            print(f"[OK] Updated {out_dir} and {zip_path}")
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"[ERROR] {exc}\n")


if __name__ == "__main__":
    main()
