"""Rebuild the v4.0 X90 Pro camera module from the pinned v3.7 inputs."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

# Keep the source-only build from creating cache files alongside the v3.9 builder.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebuild_v39_tmfix as v39


RELEASE_NAME = "dcg16_50mp-v4.0.zip"
DEFAULT_HELPER = v39.DEFAULT_HELPER_KO.with_name("x90_dcg_helper_v4.ko")
DEFAULT_STAGE = v39.REL_DIR / "dcg16_50mp_v4"
CAMERA_DUMP = DEFAULT_HELPER.parent / "oc_work/tmp/v39_camera_dump.txt"
HELPER_MODULE = b"x90_dcg_helper_v4"
HELPER_VERMAGIC = b"5.15.197-android13-8-g57f014ab7710-dirty SMP preempt mod_unload modversions aarch64"
PINNED_HELPER_SHA256 = "c53358eb060c31a394870d66e84efbbc151a2ece3a437f0daae2204d276b2de9"
CODEC_XML = "media_codecs_c2.xml"
HELPER_SCRIPTS = ("dcg.sh", "hot-install.sh")
MODULE_PROP = re.sub(r"(?m)^version=.*$", "version=v4.0", v39.mod_prop)
MODULE_PROP = re.sub(r"(?m)^versionCode=.*$", "versionCode=400", MODULE_PROP)
MODULE_PROP = MODULE_PROP.rstrip("\n") + " Full-lens OC metadata, Tele 8K24 and 4K48 routing, and 6M HEVC blocks/s.\n"
MODULE_PROP = MODULE_PROP.encode("utf-8")

MET_START, MET_LIMIT = 0x1995d0, 0x19a000
ROUTE_START, ROUTE_LIMIT = 0x10ba5c, 0x10c000
MET_HOOK = 0x1990d4
ROUTE_OPEN_HOOK = 0x10b884
ROUTE_MODE_HOOK = 0x10b95c

FPS_PAIRS = {
    0: ((40, 40), (44, 44), (90, 90)),
    1: ((80, 80), (90, 90)),
    2: ((48, 48),),
    3: ((120, 120),),
    9: ((48, 48), (50, 50)),
    14: ((48, 48), (50, 50), (30, 60), (60, 60)),
    15: ((40, 40), (44, 44)),
    18: ((45, 45), (30, 45)),
    19: ((48, 48), (50, 50)),
    20: ((90, 90), (120, 120)),
    21: ((80, 80), (90, 90)),
    22: ((90, 90),),
}

RAW, VIDEO, EXACT = 1, 2, 4
ALL = RAW | VIDEO
# First matching row wins. Flags identify the formats and exact-size matches.
DURATION_RULES = {
    0: ((7680, 4320, ALL | EXACT, 22_727_272),
        (4096, 3072, ALL | EXACT, 11_111_111),
        (4096, 2304, ALL, 8_333_333)),
    1: ((3264, 1836, VIDEO, 11_111_111),),
    2: ((7680, 4320, VIDEO | EXACT, 41_666_666),
        (3840, 2160, VIDEO, 20_833_333)),
    3: ((1920, 1080, VIDEO, 8_333_333),
        (3840, 2160, VIDEO, 20_833_333)),
    9: ((4096, 3072, ALL, 20_000_000),),
    11: ((8192, 6144, RAW | EXACT, 33_333_333),),
    12: ((8192, 6144, RAW | EXACT, 52_631_578),),
    14: ((4096, 3072, ALL, 16_666_666),),
    15: ((7680, 4320, ALL, 22_727_272),),
    18: ((4096, 3072, ALL, 22_222_222),),
    19: ((5760, 3240, ALL, 20_000_000),),
    20: ((1920, 1080, ALL, 8_333_333),),
    21: ((3264, 1836, ALL, 11_111_111),),
    22: ((4096, 3072, ALL, 11_111_111),),
}

LIBRARY_HASHES = {
    **v39.LIBRARY_HASHES,
    v39.FEATURE_LIB: "87948b6999d18b286101a6e59bd1df29a990f786cb1914844bb564f1ae1b1c86",
    v39.METASTORE_LIB: "5bdea3809bfee7053cba4b025ab0918eb953aba8148f6272c092dc4dafb44961",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def install_cave(binary, start, limit, code):
    end = start + len(code)
    require(start < end < limit and end <= len(binary), f"Cave exceeds {limit:#x}")
    require(not any(binary[start:limit]), f"Cave padding at {start:#x} is occupied")
    v39.write_slice(binary, start, end, code)
    return end


def redirect(binary, address, expected, target):
    require(binary[address:address + 4] == bytes.fromhex(expected),
            f"Unexpected hook instruction at {address:#x}")
    v39.write_slice(binary, address, address + 4, v39.encode_b(address, target))


def cave_code(source, start, destinations):
    # Let the assembler resolve local labels. Mark external branches for fixup
    # after extraction, leaving local ADRs and packed data alone.
    marker = 0xd43bd000
    lines = []
    relocations = []
    for line in source.splitlines():
        instruction = line.strip().split()
        if len(instruction) == 2 and instruction[1] in destinations:
            op, label = instruction
            require(op in ("b", "bl"), f"Unsupported external branch: {line}")
            target = destinations[label]
            relocations.append(lambda pc, dst=target, link=(op == "bl"):
                               v39.encode_b(pc, dst, link))
            line = f"    .inst {marker:#x}"
        lines.append(line)
    code = bytearray(v39.asm_aarch64("\n".join(lines)))
    slots = [i * 4 for i, (word,) in enumerate(struct.iter_unpack("<I", code))
             if word == marker]
    require(len(slots) == len(relocations), f"Unexpected relocation count at {start:#x}")
    for offset, encode in zip(slots, relocations):
        code[offset:offset + 4] = encode(start + offset)
    return bytes(code)


def metadata_tables():
    lines = ["    .p2align 2", "profiles:"]
    for camera in range(max(DURATION_RULES) + 1):
        fps = f"fps_{camera} - profiles" if camera in FPS_PAIRS else "0"
        durations = f"dur_{camera} - profiles" if camera in DURATION_RULES else "0"
        lines.append(f"    .short {fps}, {durations}")
    for camera, pairs in FPS_PAIRS.items():
        lines.append(f"fps_{camera}:")
        lines.extend(f"    .byte {low}, {high}" for low, high in (*pairs, (0, 0)))
    for camera, rules in DURATION_RULES.items():
        lines.extend(("    .p2align 2", f"dur_{camera}:"))
        for width, height, flags, ns in (*rules, (0, 0, 0, 0)):
            lines.extend((f"    .short {width}, {height}", f"    .word {flags}, {ns}"))
    return "\n".join(lines)


METADATA_ASM = """
    // v3.9's frame is already restored. x0=provider, x1=metadata.
    ldr w8, [x0, #0x10]
    cmp w8, #22
    b.hi met_finish
    adr x9, profiles
    ldr w10, [x9, w8, uxtw #2]
    cbz w10, met_finish
    stp x29, x30, [sp, #-0x140]!
    mov x29, sp
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp x27, x28, [sp, #0x50]
    mov x19, x0
    mov x20, x1
    mov w21, w8
    and w11, w10, #0xffff
    add x22, x9, w11, uxtw
    lsr w10, w10, #16
    add x23, x9, w10, uxtw
    cmp x22, x9
    b.eq met_durations
    mov w24, #0x14
    movk w24, #1, lsl #16
    bl met_fps
met_durations:
    // Every camera that receives FPS additions also has duration rules.
    cmp w21, #2
    b.eq met_tele
    mov w24, #0xb
    movk w24, #0xd, lsl #16
    bl met_quads
    b met_restore
met_tele:
    mov w24, #0xa
    movk w24, #0xd, lsl #16
    mov w27, #0
tele_validate_next:
    bl validate_quad
    orr w27, w27, w0
    add w24, w24, #1
    and w8, w24, #0xf
    cmp w8, #0xd
    b.lo tele_validate_next
    cbnz w27, met_restore

    // The vendor IMetadata object occupies 0x50 bytes. Stage all three
    // updates in a copy and assign it back only on complete success.
    str x20, [sp, #0xe0]
    mov x1, x20
    add x20, sp, #0xf0
    mov x0, x20
    bl metadata_copy
    sub w24, w24, #3
tele_update_next:
    bl met_quads
    cbnz w0, tele_discard
    add w24, w24, #1
    and w8, w24, #0xf
    cmp w8, #0xd
    b.lo tele_update_next
    ldr x0, [sp, #0xe0]
    mov x1, x20
    bl metadata_assign
tele_discard:
    mov x0, x20
    bl metadata_destroy
    ldr x20, [sp, #0xe0]
met_restore:
    mov x0, x19
    mov x1, x20
    ldp x27, x28, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x140
met_finish:
    b vendor_finish

met_fps:
    str x30, [sp, #0xd0]
    bl met_get
fps_next:
    ldrh w25, [x22], #2
    cbz w25, fps_done
    mov w26, #0
    add x0, sp, #0x60
    bl entry_count
    and w27, w0, #0xfffffffe
fps_find:
    cmp w26, w27
    b.hs fps_append
    add x0, sp, #0x60
    mov w1, w26
    bl entry_i32
    and w8, w25, #0xff
    cmp w0, w8
    b.ne fps_advance
    add x0, sp, #0x60
    add w1, w26, #1
    bl entry_i32
    cmp w0, w25, lsr #8
    b.eq fps_next
fps_advance:
    add w26, w26, #2
    b fps_find
fps_append:
    // Keep a malformed odd-sized vendor entry intact.
    add x0, sp, #0x60
    bl entry_count
    tbnz w0, #0, fps_done
    add x0, sp, #0x60
    and w1, w25, #0xff
    lsr w2, w25, #8
    bl push_fps_pair
    b fps_next
fps_done:
    bl met_put
    ldr x30, [sp, #0xd0]
    ret

validate_quad:
    str x30, [sp, #0xd0]
    bl met_get
    mov w25, #1
    add x0, sp, #0x60
    bl entry_tag
    cmp w0, w24
    b.ne validate_done
    add x0, sp, #0x60
    bl entry_data
    cbz x0, validate_done
    add x0, sp, #0x60
    bl entry_count
    and w25, w0, #3
validate_done:
    add x0, sp, #0x60
    bl entry_destroy
    mov w0, w25
    ldr x30, [sp, #0xd0]
    ret

met_quads:
    str x30, [sp, #0xd0]
    bl met_get
    mov w25, #0
    mov w28, #0
    add x0, sp, #0x60
    bl entry_count
    tst w0, #3
    b.ne quad_invalid
    mov w26, w0
quad_next:
    cmp w25, w26
    b.hs quad_add_tele
    mov w27, #0
quad_read:
    add x0, sp, #0x60
    add w1, w25, w27
    ubfx w8, w24, #0, #4
    cmp w8, #0xa
    b.ne quad_i64
    bl entry_i32
    sxtw x0, w0
    b quad_save
quad_i64:
    bl entry_i64
quad_save:
    add x8, sp, #0xa0
    str x0, [x8, w27, uxtw #3]
    add w27, w27, #1
    cmp w27, #4
    b.lo quad_read
    ldp x8, x9, [sp, #0xa0]
    ldp x10, x11, [sp, #0xb0]
    cmp x8, #32
    b.eq quad_raw
    cmp x8, #34
    b.eq quad_priv
    cmp x8, #35
    b.eq quad_yuv
    cmp x8, #54
    b.ne quad_advance
    mov w12, #4
    b quad_video
quad_priv:
    mov w12, #1
    b quad_video
quad_yuv:
    mov w12, #2
quad_video:
    cmp w21, #2
    b.ne quad_video_rules
    mov w13, #7680
    cmp x9, x13
    b.ne quad_video_rules
    mov w13, #4320
    cmp x10, x13
    b.ne quad_video_rules
    ubfx w13, w24, #0, #4
    cmp w13, #0xa
    b.ne quad_tele_timing
    cbnz x11, quad_advance
    orr w28, w28, w12
    b quad_advance
quad_tele_timing:
    orr w28, w28, w12
    cmp w13, #0xc
    b.ne quad_video_rules
    cbz x11, quad_advance
    mov w16, #0
    b quad_write
quad_video_rules:
    mov w12, #2
    b quad_rules
quad_raw:
    mov w12, #1
quad_rules:
    ubfx w13, w24, #0, #4
    cmp w13, #0xb
    b.ne quad_advance
    cbz x9, quad_advance
    cbz x10, quad_advance
    mov x13, x23
quad_rule_next:
    ldrh w14, [x13]
    cbz w14, quad_advance
    ldrh w15, [x13, #2]
    ldp w17, w16, [x13, #4]
    add x13, x13, #12
    tst w17, w12
    b.eq quad_rule_next
    tbnz w17, #2, quad_rule_exact
    cmp x9, x14
    b.hi quad_rule_next
    cmp x10, x15
    b.ls quad_replace
    b quad_rule_next
quad_rule_exact:
    cmp x9, x14
    b.ne quad_rule_next
    cmp x10, x15
    b.ne quad_rule_next
quad_replace:
    cbz x11, quad_write
    cmp x11, x16
    b.ls quad_advance
quad_write:
    str x16, [sp, #0xb8]
    add x0, sp, #0x60
    add w1, w25, #3
    add x2, sp, #0xb8
    bl entry_replace_i64
quad_advance:
    add w25, w25, #4
    b quad_next
quad_add_tele:
    cmp w21, #2
    b.ne quad_done
    mov w27, #0
quad_add_next:
    mov w8, #1
    lsl w8, w8, w27
    tst w28, w8
    b.ne quad_add_advance
    adr x8, tele_formats
    ldrb w8, [x8, w27, uxtw]
    mov w9, #7680
    mov w10, #4320
    ubfx w11, w24, #0, #4
    cmp w11, #0xa
    b.ne quad_append_i64
    stp w8, w9, [sp, #0xa0]
    stp w10, wzr, [sp, #0xa8]
    mov w2, #0
    b quad_append
quad_append_i64:
    mov w12, #0
    cmp w11, #0xb
    b.ne quad_pack_i64
    // The first Tele duration rule is the 8K24 tuple.
    ldr w12, [x23, #8]
quad_pack_i64:
    stp x8, x9, [sp, #0xa0]
    stp x10, x12, [sp, #0xb0]
    mov w2, #1
quad_append:
    add x0, sp, #0x60
    add x1, sp, #0xa0
    bl append_quad
quad_add_advance:
    add w27, w27, #1
    cmp w27, #3
    b.lo quad_add_next
quad_done:
    bl met_put
    b quad_return
quad_invalid:
    add x0, sp, #0x60
    bl entry_destroy
    mov w0, #1
quad_return:
    ldr x30, [sp, #0xd0]
    ret

met_get:
    mov x0, x20
    add x1, sp, #0x60
    mov w2, w24
    b get_entry
met_put:
    str x30, [sp, #0xc8]
    mov x0, x20
    mov w1, w24
    add x2, sp, #0x60
    bl update_entry
    str w0, [sp, #0xd8]
    add x0, sp, #0x60
    bl entry_destroy
    ldr w0, [sp, #0xd8]
    ldr x30, [sp, #0xc8]
    ret
tele_formats:
    .byte 34, 35, 54
"""


ROUTING_ASM = """
route_entry:
    // w8 is the open ID. Enter the shared video guards and FPS reader.
    cmp w8, #2
    b.eq open_video
    cmp w8, #3
    b.eq open_video
    b fallback_unframed
open_video:
    b existing_video

    // w0 is the vendor mode; preserve it on every fallback.
mode_dispatch:
    cmp w21, #2
    b.eq tele
    cmp w21, #3
    b.eq uw
    // Front video must be 16:9, within the advertised size, and 31-90fps.
    cbnz w25, mode_done
    cmp w26, #30
    b.ls mode_done
    cmp w26, #90
    b.hi mode_done
    cmp w23, #3264
    b.hi mode_done
    cmp w24, #1836
    b.hi mode_done
    b front_native
tele:
    cbnz w25, mode_done
    mov w8, #7680
    cmp w23, w8
    b.ne mode_4k
    mov w8, #4320
    cmp w24, w8
    b.ne mode_done
    cbz w26, mode_done
    cmp w26, #24
    b.hi mode_done
    mov w0, #13
    b mode_done
uw:
    cmp w23, #1920
    b.hi mode_4k
    cmp w24, #1116
    b.hi mode_4k
    // Keep the existing v3.9 mode-6 size selection and its vendor guards.
    b existing_uw_small
mode_4k:
    cbnz w25, mode_done
    cmp w23, #3840
    b.ne mode_done
    cmp w24, #2160
    b.ne mode_done
    cmp w26, #30
    b.ls mode_done
    cmp w26, #48
    b.hi mode_done
    mov w0, #5
    b mode_done
front_native:
    mov w8, #9
    umull x8, w23, w8
    cmp x8, x24, lsl #4
    b.ne mode_done
    mov w0, #10
mode_done:
    b existing_mode_done
    .word mode_dispatch - route_entry
"""


def patch_metastore(data):
    segments = tuple(v39.elf_load_segments(data))
    require((0x238, 5, 0x199000, 0x199000, 0x1000, 0x1000, 0x1000) in segments,
            "Unexpected v3.9 metastore cave mapping")
    code = cave_code(METADATA_ASM + metadata_tables(), MET_START, {
        "vendor_finish": 0x194cf0, "get_entry": 0x195720,
        "entry_tag": 0x194780, "entry_data": 0x1956d0, "entry_destroy": 0x1947d0,
        "update_entry": 0x194790, "metadata_copy": 0x194a00,
        "metadata_assign": 0x1953e0, "metadata_destroy": 0x194a90,
        "entry_count": 0x194d00, "entry_i32": 0x194a20, "entry_i64": 0x194e80,
        "entry_replace_i64": 0x194f40, "push_fps_pair": 0x195b9c, "append_quad": 0x195770,
    })
    binary = bytearray(data)
    end = install_cave(binary, MET_START, MET_LIMIT, code)
    redirect(binary, MET_HOOK, "07efff17", MET_START)
    return bytes(binary), end


def patch_featurepolicy(data):
    segments = tuple(v39.elf_load_segments(data))
    require((0xb0, 5, 0x3e000, 0x3e000, 0xcda5c, 0xcda5c, 0x1000) in segments,
            "Unexpected v3.9 featurepolicy RX mapping")
    next_load = min(min(row[2:4]) for row in segments if min(row[2:4]) > 0x3e000)
    require(next_load == ROUTE_LIMIT, "Unexpected featurepolicy segment boundary")
    code = cave_code(ROUTING_ASM, ROUTE_START, {
        "existing_video": 0x10b88c, "fallback_unframed": 0x10ba1c,
        "existing_uw_small": 0x10b97c, "existing_mode_done": 0x10ba04,
    })
    binary = bytearray(data)
    # The assembler emits the entry offset after the executable bytes.
    mode_offset, = struct.unpack("<I", code[-4:])
    code = code[:-4]
    require(0 < mode_offset < len(code) and mode_offset % 4 == 0, "Invalid routing entry offset")
    mode_entry = ROUTE_START + mode_offset
    end = install_cave(binary, ROUTE_START, ROUTE_LIMIT, code)
    redirect(binary, ROUTE_OPEN_HOOK, "1f0d0071", ROUTE_START)
    redirect(binary, ROUTE_MODE_HOOK, "bf0e0071", mode_entry)
    struct.pack_into("<QQ", binary, 0xd0, end - 0x3e000, end - 0x3e000)
    return bytes(binary), end, mode_entry


def hevc_encoder(xml):
    encoders = ET.fromstring(xml).findall(".//MediaCodec[@name='c2.mtk.hevc.encoder']")
    require(len(encoders) == 1 and encoders[0].get("type") == "video/hevc",
            "Unexpected C2 HEVC encoder definition")
    return encoders[0]


def patch_codec(xml):
    limits = hevc_encoder(xml).findall("./Limit[@name='blocks-per-second']")
    require(len(limits) == 1 and limits[0].get("range") == "80-4608000",
            "Unexpected HEVC blocks-per-second baseline")
    # Edit only the matching element and preserve the vendor XML byte formatting.
    start = xml.index(b'<MediaCodec name="c2.mtk.hevc.encoder"')
    end = xml.index(b"</MediaCodec>", start)
    stanza = xml[start:end]
    old = b'<Limit name="blocks-per-second" range="80-4608000" />'
    require(stanza.count(old) == 1, "Unexpected HEVC XML layout")
    stanza = stanza.replace(old, old.replace(b"4608000", b"6000000"))
    return xml[:start] + stanza + xml[end:]


def build_userspace():
    payload = v39.archive_payload()
    baseline, sanitizer = v39.build_libraries(payload)
    for name, expected in v39.LIBRARY_HASHES.items():
        require(v39.sha256_bytes(baseline[name]) == expected, f"v3.9 library mismatch: {name}")
    payload.update(baseline)
    payload[v39.METASTORE_LIB], met_end = patch_metastore(baseline[v39.METASTORE_LIB])
    payload[v39.FEATURE_LIB], route_end, mode_entry = patch_featurepolicy(baseline[v39.FEATURE_LIB])
    payload[CODEC_XML] = patch_codec(payload[CODEC_XML])
    for name, expected in LIBRARY_HASHES.items():
        require(len(payload[name]) == v39.BASELINE_LIBRARIES[name][0]
                and v39.sha256_bytes(payload[name]) == expected, f"v4.0 library mismatch: {name}")
    print(f"[OK] metastore {MET_START:#x}..{met_end:#x} ({met_end - MET_START} bytes)")
    print(f"[OK] featurepolicy {ROUTE_START:#x}..{route_end:#x} ({route_end - ROUTE_START} bytes)")
    return payload, baseline, sanitizer, met_end, route_end, mode_entry


def read_helper(path, *, allow_unpinned=False):
    image = path.read_bytes()
    digest = v39.sha256_bytes(image)
    require(digest not in {*v39.REJECTED_HELPER_HASHES, v39.APPROVED_HELPER_SHA256},
            f"Previous-generation helper: {path}")
    check_helper_elf(image)
    if PINNED_HELPER_SHA256 is not None and not allow_unpinned:
        require(digest == PINNED_HELPER_SHA256, f"Helper SHA-256 does not match the pin: {path}")
    print(f"[OK] helper SHA-256 {digest}")
    return image


def check_helper_elf(image):
    require(len(image) >= 64 and image[:6] == b"\x7fELF\x02\x01"
            and struct.unpack_from("<HH", image, 16) == (1, 183),
            "Expected an AArch64 relocatable ELF kernel module")
    shoff, = struct.unpack_from("<Q", image, 40)
    shsize, count, names = struct.unpack_from("<HHH", image, 58)
    require(shsize == 64 and 0 < names < count and shoff + count * shsize <= len(image),
            "Invalid helper section headers")

    def section(index):
        name, = struct.unpack_from("<I", image, shoff + index * shsize)
        offset, size = struct.unpack_from("<QQ", image, shoff + index * shsize + 24)
        return name, offset, size

    _, offset, size = section(names)
    require(offset + size <= len(image), "Invalid helper section name table")
    strings = image[offset:offset + size]
    for index in range(1, count):
        name, offset, size = section(index)
        if strings[name:name + 9] == b".modinfo\0":
            require(offset + size <= len(image), "Invalid helper .modinfo")
            info = image[offset:offset + size].split(b"\0")
            module_names = [field[5:] for field in info if field.startswith(b"name=")]
            require(module_names == [HELPER_MODULE], f"Expected helper name {HELPER_MODULE.decode()}")
            vermagics = [field.partition(b"=")[2] for field in info if field.startswith(b"vermagic=")]
            require(vermagics == [HELPER_VERMAGIC],
                    f"Expected vermagic {HELPER_VERMAGIC.decode()}, found {vermagics!r}")
            return module_names[0]
    raise RuntimeError("Helper is missing .modinfo")


def patch_driver_scripts(static):
    def replace_once(script, old, new):
        require(script.count(old) == 1, f"Unexpected driver script layout for {old!r}")
        return script.replace(old, new, 1)

    static = dict(static)
    dcg = replace_once(static["dcg.sh"], b"DRIVER=x90_dcg_helper1\n",
                       b"DRIVER=x90_dcg_helper_v4\nFOREIGN_DRIVERS='x90_dcg_helper1 x90_dcg_helper'\n")
    dcg = replace_once(dcg, b'if [ -d "/sys/module/$DRIVER" ]; then',
                       b'if [ -n "$(drivers_loaded "$DRIVER")" ]; then')
    dcg = replace_once(dcg, b'  local target state=off\n', b'''  local target state=off
  if [ -n "$(drivers_loaded $FOREIGN_DRIVERS)" ]; then
    if [ "$(mode)" = on ]; then echo mixed; else echo foreign; fi
    return
  fi
''')
    start = dcg.index(b"set_mode() {\n")
    end = dcg.index(b"snapshot_mounts() {\n", start)
    dcg = dcg[:start] + b'''set_mode() {
  local driver failed=0
  case "$1" in
    on)
      [ -z "$(drivers_loaded $FOREIGN_DRIVERS)" ] || return 1
      [ "$(mode)" = on ] || insmod "$MODDIR/payload/x90_dcg_helper1.ko" || return 1
      [ -z "$(drivers_loaded $FOREIGN_DRIVERS)" ] && [ "$(mode)" = on ]
      ;;
    off)
      for driver in $(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS); do
        rmmod "$driver" || { echo "RMMOD_FAILED=$driver" >&2; failed=1; }
      done
      [ "$failed" = 0 ] && [ -z "$(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS)" ]
      ;;
  esac
}

driver_reboot_required() {
  local marker=$MODDIR/.dcg16-reboot-required boot
  if ! { [ ! -L "$marker" ] && { [ ! -e "$marker" ] || [ -f "$marker" ]; } &&
         boot=$(read_hot_install_boot) && printf '%s\\n' "$boot" > "$marker"; }; then
    echo 'ERROR=reboot-marker-write-failed' >&2
  fi
  report_state
  echo 'UPDATE=reboot-required'
  echo "ERROR=$1" >&2
  exit 2
}

apply_mode() {
  clear_legacy_property && unmount_profiles && unmount_libraries || return 1
  [ "$1" = off ] || { mount_libraries && mount_profiles && set_mode on; }
}

''' + dcg[end:]
    dcg = replace_once(dcg, b'  echo "STATE=$(module_state)"\n', b'''  local drivers
  drivers=$(drivers_loaded "$DRIVER" $FOREIGN_DRIVERS)
  echo "STATE=$(module_state)"
  echo "DRIVERS=${drivers:-none}"
''')
    dcg = replace_once(dcg, b'  if [ "$command" = status ]; then\n    report_state\n    exit 0\n',
                       b'''  if [ "$command" = status ]; then
    report_state
    if hot_install_pending; then echo 'UPDATE=reboot-required'; fi
    exit 0
''')
    dcg = replace_once(dcg, b'  hot_install_pending\n  [ "$?" = 1 ] || error reboot-required\n',
                       b'''  foreign=$(drivers_loaded $FOREIGN_DRIVERS)
  if [ -n "$foreign" ] && [ "$command" != off ]; then
    report_state
    error foreign-driver-loaded
  fi
  hot_install_pending
  [ "$?" = 1 ] || { [ "$command" = off ] && [ -n "$foreign" ]; } || error reboot-required
''')
    dcg = replace_once(dcg, b'  apply_mode "$desired" && [ "$(module_state)" = "$desired" ] || transaction_failed dcg-switch-failed\n'
                       b'  start_services "$ALL_SERVICES" && wait_camera || transaction_failed camera-start-failed\n',
                       b'''  if [ "$desired" = off ]; then
    # A failed unload may leave a mixed generation. Keep services stopped.
    signal_deferred=true
    set_mode off || driver_reboot_required driver-unload-failed
    if [ -n "$foreign" ]; then transaction_phase=legacy-unloaded; fi
    resume_transaction_signals
  fi
  if ! { apply_mode "$desired" && [ "$(module_state)" = "$desired" ]; }; then
    [ -z "$foreign" ] || driver_reboot_required legacy-cleanup-failed
    transaction_failed dcg-switch-failed
  fi
  if ! { start_services "$ALL_SERVICES" && wait_camera; }; then
    [ -z "$foreign" ] || driver_reboot_required camera-start-failed
    transaction_failed camera-start-failed
  fi
''')
    dcg = replace_once(dcg, b'    services|switching) transaction_failed "interrupted-$1" "$2" ;;\n',
                       b'''    services|switching) transaction_failed "interrupted-$1" "$2" ;;
    legacy-unloaded) driver_reboot_required "interrupted-$1" ;;
''')
    dcg = replace_once(dcg, b'      set_mode off || return 1\n',
                       b'      set_mode off || driver_reboot_required driver-unload-failed\n')
    static["dcg.sh"] = dcg

    hot = static["hot-install.sh"]
    hot = replace_once(hot, b"hot_install_idle() {\n", b'''drivers_loaded() {
  local driver loaded=
  for driver in "$@"; do
    [ ! -e "/sys/module/$driver" ] || loaded="${loaded:+$loaded }$driver"
  done
  printf '%s\\n' "$loaded"
}

hot_install_idle() {
''')
    static["hot-install.sh"] = replace_once(
        hot, b"[ ! -e /sys/module/x90_dcg_helper1 ] && [ ! -e /sys/module/x90_dcg_helper ] &&",
        b'[ -z "$(drivers_loaded x90_dcg_helper_v4 x90_dcg_helper1 x90_dcg_helper)" ] &&',
    )
    return static


def release_members(payload, helper, static):
    check_helper_elf(helper)
    files = {**payload, v39.HELPER_NAME: helper}
    sums = "".join(f"{v39.sha256_bytes(files[name])}  {name}\n" for name in v39.PAYLOAD_FILES)
    static = patch_driver_scripts(static)
    return {**static, "module.prop": MODULE_PROP, "payload/SHA256SUMS": sums.encode("ascii"),
            **{f"payload/{name}": data for name, data in files.items()}}


def verify_zip(path, members):
    v39.require_entry(path)
    with zipfile.ZipFile(path) as archive:
        require(archive.namelist() == sorted(members)
                and all(archive.read(name) == data for name, data in members.items()),
                f"ZIP contents differ from the requested release: {path}")


def publish_zip(path, members):
    # A same-directory hard link publishes the verified file atomically and
    # fails if another process or release already owns the destination.
    if os.path.lexists(path):
        verify_zip(path, members)
        return
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".v40-zip-") as temp:
        staged = Path(temp) / path.name
        with staged.open("xb") as stream:
            with zipfile.ZipFile(stream, "w") as archive:
                for name, data in sorted(members.items()):
                    info = zipfile.ZipInfo(name)
                    info.create_system = 0
                    info.external_attr = 0o100666 << 16
                    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
            v39.flush_file(stream)
        verify_zip(staged, members)
        try:
            os.link(staged, path)
        except FileExistsError:
            verify_zip(path, members)
        v39.sync_directory(path.parent)


def stage_members(stage, members):
    for name, data in members.items():
        path = stage / name
        v39.ensure_directory(path.parent)
        v39.write_synced(path, data)
    for root, _, _ in os.walk(stage, topdown=False):
        v39.sync_directory(Path(root))


def install_stage(out_dir, zip_path, members):
    v39.ensure_directory(out_dir.parent)
    v39_pending, lock, _ = v39.transaction_paths(out_dir)
    prefix = f".{out_dir.name}.v40-"
    pending = out_dir.parent / f".{out_dir.name}.v40.pending"
    paths = {name: out_dir / name for name in ("payload", "module.prop", *HELPER_SCRIPTS)}
    verify_paths = {**paths, v39.RELEASE_NAME: zip_path}

    def verify_installed(digest):
        v39.verify_generation(verify_paths, digest, recovering=True)
        with zipfile.ZipFile(zip_path) as archive:
            for name in HELPER_SCRIPTS:
                v39.require_entry(paths[name])
                require(paths[name].read_bytes() == archive.read(name), f"Staging differs from ZIP: {name}")

    def recover():
        if not os.path.lexists(pending):
            return
        manifest = v39.validate_journal(pending, paths)
        require(manifest is not None, f"Missing v4.0 journal manifest: {pending}")
        committed = (pending / "committed").is_file()
        if committed:
            verify_installed(manifest["zip"])
        else:
            v39.rollback_publication(pending, paths, manifest["previous"])
        v39.retire_publication(pending, prefix, committed=committed)
        require(not pending.exists(), f"Pending installation cleanup: {pending}")

    with v39.publication_lock(lock):
        require(not os.path.lexists(v39_pending), f"Pending v3.9 publication: {v39_pending}")
        recover()
        with tempfile.TemporaryDirectory(dir=out_dir.parent, prefix=prefix) as temp:
            stage = Path(temp) / "stage"
            if not os.path.lexists(out_dir):
                stage_members(stage, members)
                v39.durable_replace(stage, out_dir)
                return

            v39.require_entry(out_dir, directory=True)
            for name, expected in members.items():
                if name in paths or name.startswith("payload/"):
                    continue
                path = out_dir / name
                v39.require_entry(path)
                require(path.read_bytes() == expected, f"Staging member differs from the ZIP: {path}")
            previous = {name: v39.previous_digest(path, name) for name, path in paths.items()}
            if paths["payload"].exists():
                require({p.name for p in paths["payload"].iterdir()} <= {*v39.PAYLOAD_FILES, "SHA256SUMS"},
                        f"Unexpected files in the installed payload: {paths['payload']}")
            for name in ("old", "discard"):
                (stage / name).mkdir(parents=True)
            stage_members(stage / "new", {name: data for name, data in members.items()
                                         if name in paths or name.startswith("payload/")})
            for name, path in paths.items():
                if name != "payload" and previous[name] is not None:
                    backup = stage / "old" / name
                    v39.write_synced(backup, path.read_bytes())
                    shutil.copystat(path, backup)
            digest = v39.file_digest(zip_path)
            v39.write_synced(stage / "manifest.json",
                             json.dumps({"zip": digest, "previous": previous}).encode("ascii"))
            for directory in (stage / "old", stage / "discard", stage, stage.parent):
                v39.sync_directory(directory)
            v39.durable_replace(stage, pending)
            try:
                new_payload = pending / "new/payload"
                if previous["payload"] != v39.directory_digest(new_payload):
                    if previous["payload"] is not None:
                        v39.durable_replace(paths["payload"], pending / "old/payload")
                    v39.durable_replace(new_payload, paths["payload"])
                for name, path in paths.items():
                    if name != "payload" and previous[name] != v39.sha256_bytes(members[name]):
                        v39.durable_replace(pending / "new" / name, path)
                verify_installed(digest)
                v39.write_synced(pending / "committed", b"")
                v39.sync_directory(pending)
            except Exception:
                recover()
                raise
            recover()


def output_dir(path):
    path = path.resolve()
    canonical = v39.MOD_DIR.resolve()
    for reserved in (canonical, v39.V37_ZIP.parent.resolve(), v39.REL_DIR):
        require(not reserved.is_relative_to(path), f"Installation overlaps {reserved}")
    for reserved in (canonical, v39.V37_ZIP.parent.resolve()):
        require(not path.is_relative_to(reserved), f"Installation overlaps {reserved}")
    require(not path.name.startswith(".") and path.suffix.casefold() != ".zip",
            f"Invalid installation directory: {path}")
    return path


def test_caves(payload, baseline, sanitizer, met_end, route_end, mode_entry):
    met, route = (payload[name] for name in (v39.METASTORE_LIB, v39.FEATURE_LIB))
    old_met, old_route = (baseline[name] for name in (v39.METASTORE_LIB, v39.FEATURE_LIB))
    v39.test_changed_ranges("v4.0 metastore", old_met, met,
                            ((MET_HOOK, MET_HOOK + 4), (MET_START, met_end)))
    v39.test_changed_ranges("v4.0 featurepolicy", old_route, route,
                            ((0xd0, 0xe0), (ROUTE_OPEN_HOOK, ROUTE_OPEN_HOOK + 4),
                             (ROUTE_MODE_HOOK, ROUTE_MODE_HOOK + 4), (ROUTE_START, route_end)))
    for data, site, target in ((met, MET_HOOK, MET_START),
                               (route, 0xdff40, 0x10b840),
                               (route, ROUTE_OPEN_HOOK, ROUTE_START),
                               (route, ROUTE_MODE_HOOK, mode_entry)):
        require(data[site:site + 4] == v39.encode_b(site, target), f"Incorrect hook at {site:#x}")
    size = route_end - 0x3e000
    require((0xb0, 5, 0x3e000, 0x3e000, size, size, 0x1000)
            in tuple(v39.elf_load_segments(route)) and route_end < ROUTE_LIMIT,
            "Invalid featurepolicy RX bounds")
    require(tuple(v39.elf_load_segments(met)) == tuple(v39.elf_load_segments(old_met))
            and met_end < MET_LIMIT, "Invalid metastore RX bounds")

    # Decode the actual ADR and parse the emitted tables.
    pc = MET_START + 12
    word, = struct.unpack_from("<I", met, pc)
    imm = ((word >> 29) & 3) | (((word >> 5) & 0x7ffff) << 2)
    base = pc + ((imm ^ (1 << 20)) - (1 << 20))
    require(met[pc:pc + 4] == v39.encode_adr(pc, base, 9) and MET_START < base < met_end,
            "Incorrect metastore profile ADR")
    for camera in range(23):
        fps, rules = struct.unpack_from("<HH", met, base + camera * 4)
        wanted_pairs = FPS_PAIRS.get(camera, ())
        wanted_rules = DURATION_RULES.get(camera, ())
        for offset, wanted, fmt, terminal in (
            (fps, wanted_pairs, "<BB", (0, 0)), (rules, wanted_rules, "<HHII", (0, 0, 0, 0)),
        ):
            require(bool(offset) == bool(wanted), f"Incorrect table presence for camera {camera}")
            if offset:
                start = base + offset
                end = start + struct.calcsize(fmt) * (len(wanted) + 1)
                require(base + 23 * 4 <= start < end <= met_end
                        and tuple(struct.iter_unpack(fmt, met[start:end])) == (*wanted, terminal),
                        f"Incorrect cave table for camera {camera}")

    base_payload = v39.archive_payload()
    v39.test_metastore(base_payload[v39.METASTORE_LIB], old_met)
    v39.test_featurepolicy(base_payload[v39.FEATURE_LIB], old_route)
    imp = payload[v39.CAM_LIB]
    start, length = sanitizer
    v39.test_ggm_hooks(imp)
    v39.test_tonemap(imp[start:start + length])
    limits = {entry.get("name"): entry.attrib for entry in hevc_encoder(payload[CODEC_XML]).findall("Limit")}
    require(limits["blocks-per-second"]["range"] == "80-6000000"
            and limits["block-size"]["value"] == "16x16"
            and limits["size"]["max"] == "7680x4320", "Incorrect HEVC limits")
    for width, height, fps in ((7680, 4320, 40), (7680, 4320, 44), (4096, 3072, 90)):
        blocks = ((width + 15) // 16) * ((height + 15) // 16)
        require(blocks <= int(limits["block-count"]["range"].split("-")[1])
                and blocks * fps <= 6_000_000, "Requested rate exceeds the XML limits")
    return f"v4.0 PHDRs, branch hooks, profiles at {base:#x}, HEVC limits and v3.9 regressions"


def test_emulation(payload, passed):
    try:
        from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
        from unicorn.arm64_const import UC_ARM64_REG_SP, UC_ARM64_REG_X0
        from unicorn import arm64_const as arm
    except ImportError:
        raise RuntimeError("AArch64 execution checks require the Python unicorn package") from None

    regs = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]
    scratch, stack = 0x400000, 0x40e000

    def machine(data, low, high):
        uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        uc.mem_map(low, high - low)
        uc.mem_write(low, data[low:high])
        uc.mem_map(scratch, 0x10000)
        uc.reg_write(UC_ARM64_REG_SP, stack)
        return uc

    cases = (
        (0, 3840, 2160, 60, 0, 4), (0, 3840, 2160, 60, 1, 7),
        (0, 3840, 2160, 61, 0, 7), (0, 7680, 4320, 44, 0, 17),
        (0, 4096, 3072, 90, 0, 18), (0, 4096, 2304, 120, 0, 7),
        (1, 3264, 1836, 90, 0, 10), (1, 1920, 1080, 60, 0, 10),
        (1, 3264, 2448, 90, 0, 4), (1, 3264, 1836, 30, 0, 4),
        (1, 1920, 1080, 120, 0, 4), (1, 3840, 2160, 30, 0, 4),
        (1, 3264, 1836, 91, 0, 4), (1, 3264, 1836, 31, 0, 10),
        (1, 3200, 1801, 90, 0, 4),
        (2, 7680, 4320, 1, 0, 13), (2, 7680, 4320, 24, 0, 13),
        (2, 7712, 4320, 24, 0, 4), (2, 7680, 4321, 24, 0, 4),
        (2, 8192, 6144, 30, 0, 4), (2, 7680, 4320, 60, 0, 4),
        (2, 7680, 4320, 0, 0, 4), (2, 7680, 4320, 25, 0, 4),
        (2, 3840, 2160, 31, 0, 5), (2, 3840, 2160, 48, 0, 5),
        (2, 3840, 2160, 0, 0, 4), (2, 3840, 2160, 30, 0, 4),
        (2, 3840, 2160, 60, 0, 4), (2, 3840, 2160, 49, 0, 4),
        (2, 4096, 2304, 48, 0, 4), (2, 3840, 2880, 48, 0, 4),
        (2, 1920, 1080, 48, 0, 4), (2, 0, 0, 48, 0, 4), (2, 7680, 4320, 121, 0, 4),
        (2, 3840, 2160, 48, 1, 4), (2, 7680, 4320, 24, 1, 4),
        (3, 3840, 2160, 31, 0, 5), (3, 3840, 2160, 48, 0, 5),
        (3, 3840, 2160, 30, 0, 4), (3, 3840, 2160, 0, 0, 4),
        (3, 3840, 2160, 60, 0, 4), (3, 3840, 2160, 49, 0, 4),
        (3, 2560, 1440, 48, 0, 4), (3, 1920, 1080, 60, 0, 6),
        (3, 1920, 1080, 120, 0, 6), (3, 1920, 1116, 0, 0, 6),
        (3, 3840, 2880, 48, 0, 4), (3, 3840, 2160, 48, 1, 4),
        (9, 3840, 2160, 90, 0, 20), (20, 1920, 1080, 120, 0, 6),
        (22, 4096, 3072, 90, 0, 18), (23, 7680, 4320, 24, 0, 4),
    )
    # SAT/physical-stream input bypasses the shared video routing path.
    sat_cases = ((2, 3840, 2160, 48, 0, 4), (2, 7680, 4320, 24, 0, 4),
                 (3, 3840, 2160, 48, 0, 4))
    for index, (camera, width, height, fps, smvr, expected) in enumerate(cases + sat_cases):
        sat = index >= len(cases)
        uc = machine(payload[v39.FEATURE_LIB], 0xd0000, ROUTE_LIMIT)
        creation, inputs, parsed, control = (scratch + i * 0x1000 for i in range(4))
        uc.mem_write(stack + 0xd0, struct.pack("<Q", creation))
        uc.mem_write(creation + 8, struct.pack("<I", camera))
        uc.mem_write(stack + 0x70, struct.pack("<Q", inputs))
        uc.mem_write(inputs, struct.pack("<3Q", control, 0, parsed))
        uc.mem_write(control + 0x70, struct.pack("<Q", smvr))
        if sat:
            uc.mem_write(parsed + 0x80, struct.pack("<QQ", scratch + 0x6000, scratch + 0x6008))
        uc.mem_write(parsed + 0x1ec, struct.pack("<II", width, height))
        # Vary the incoming vendor result on each passthrough case.
        vendor_mode = 0x100 + width + camera
        uc.reg_write(regs[0], vendor_mode if expected == 4 else 4)
        uc.reg_write(regs[22], scratch + 0x5000 if fps else 0)
        visited = []

        def feature_stub(vm, address, _, __):
            if address == 0xdff44:
                visited.append(address)
                vm.emu_stop()
            elif address in (0x109870, 0x109b80, 0x109890, 0x109710):
                vm.reg_write(regs[0], {0x109b80: 2, 0x109890: fps}.get(address, 0))
                vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(regs[30]))

        uc.hook_add(UC_HOOK_CODE, feature_stub)
        uc.emu_start(0xdff40, 0, count=300)
        require(visited and uc.reg_read(regs[27]) == (vendor_mode if expected == 4 else expected)
                and uc.reg_read(UC_ARM64_REG_SP) == stack,
                f"Routing execution mismatch: ID {camera}, {width}x{height}@{fps}, SMVR={smvr}, SAT={sat}")

    passed(f"AArch64 execution of {len(cases) + len(sat_cases)} routing cases")

    def run_metadata(camera, metadata, *, repeats=1, null_tag=None, fail_tag=None):
        uc = machine(payload[v39.METASTORE_LIB], 0x194000, MET_LIMIT)
        original = scratch + 0x1000
        uc.mem_write(scratch + 0x10, struct.pack("<I", camera))
        uc.reg_write(regs[0], scratch)
        uc.reg_write(regs[1], original)
        preserved = {reg: 0xabcdef00 + i for i, reg in enumerate(regs[19:31])}
        for reg, value in preserved.items():
            uc.reg_write(reg, value)
        entries = {}
        metadata_objects = {original: metadata}
        visited = []
        lookups, updates = [], []
        calls = {0x195720, 0x194790, 0x1947d0, 0x194780, 0x1956d0, 0x194d00, 0x194a20,
                 0x194e80, 0x194f40, 0x195b9c, 0x195770, 0x194a00, 0x1953e0, 0x194a90}

        def metadata_stub(vm, address, _, __):
            if address == 0x194cf0:
                visited.append(address)
                vm.emu_stop()
                return
            if address not in calls:
                return
            a, b, c = (vm.reg_read(reg) for reg in regs[:3])
            if address == 0x195720:
                require(b not in entries, "Lookup overwrote a live IEntry object")
                values = metadata_objects[a].get(c)
                lookups.append((a, c))
                entries[b] = (c if values is not None else 0xffffffff, list(values or ()))
            elif address == 0x194780:
                vm.reg_write(regs[0], entries[a][0])
            elif address == 0x1956d0:
                vm.reg_write(regs[0], 0 if entries[a][0] == null_tag or not entries[a][1] else a)
            elif address == 0x194790:
                updates.append((a, b))
                require(entries[c][0] == b, "Update tag disagrees with IEntry tag")
                if b == fail_tag:
                    vm.reg_write(regs[0], 0xffffffea)
                else:
                    metadata_objects[a][b] = list(entries[c][1])
                    vm.reg_write(regs[0], 0)
            elif address == 0x1947d0:
                entries.pop(a)
                vm.reg_write(regs[0], 0xfeedface)  # Destructor need not preserve the update result.
            elif address == 0x194a00:
                metadata_objects[a] = {tag: list(values) for tag, values in metadata_objects[b].items()}
            elif address == 0x1953e0:
                metadata_objects[a].update(metadata_objects[b])
            elif address == 0x194a90:
                metadata_objects.pop(a)
            elif address == 0x194d00:
                vm.reg_write(regs[0], len(entries[a][1]))
            elif address in (0x194a20, 0x194e80):
                vm.reg_write(regs[0], entries[a][1][b])
            elif address == 0x194f40:
                entries[a][1][b], = struct.unpack("<Q", vm.mem_read(c, 8))
            elif address == 0x195b9c:
                entries[a][1].extend((b, c))
            elif address == 0x195770:
                entries[a][1].extend(struct.unpack("<4Q" if c else "<4I", vm.mem_read(b, 32 if c else 16)))
            vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(regs[30]))

        uc.hook_add(UC_HOOK_CODE, metadata_stub)
        for _ in range(repeats):
            uc.emu_start(MET_HOOK, 0, count=200_000)
        require(len(visited) == repeats and not entries and set(metadata_objects) == {original}
                and uc.reg_read(UC_ARM64_REG_X0) == scratch
                and uc.reg_read(regs[1]) == original and uc.reg_read(UC_ARM64_REG_SP) == stack
                and all(uc.reg_read(reg) == value for reg, value in preserved.items()),
                f"Metastore did not restore the vendor call ABI for ID {camera}")
        return [tag for obj, tag in lookups if obj == original], [tag for _, tag in updates]

    def flatten(rows):
        return [value for row in rows for value in row]

    shortening_targets = set()
    for camera in range(24):
        pairs = [(24, 24), (80, 80), *FPS_PAIRS.get(camera, ())[:1]]
        sizes = ((0, 0), (1920, 1080), (1920, 1116), (3264, 1836), (3840, 2160), (4096, 2304),
                 (4096, 3072), (5760, 3240), (7680, 4320), (8192, 6144), (8192, 6143))
        formats = (32, 34, 35, 54, 256)
        durations = [(fmt, w, h, {34: 0, 35: 5_000_000}.get(fmt, 66_000_000))
                     for w, h in sizes for fmt in formats
                     if (w, h, fmt) not in ((7680, 4320, 54), (7680, 4320, 35))]
        stream = [(34, 7680, 4320, 0), (35, 7680, 4320, 1), (35, 3840, 2160, 0)]
        stalls = [(35, 7680, 4320, 33_000_000), (34, 3840, 2160, 5)]
        metadata = {0x10014: flatten(pairs), 0xd000a: flatten(stream),
                    0xd000b: flatten(durations), 0xd000c: flatten(stalls)}
        run_metadata(camera, metadata, repeats=2)
        pairs.extend(pair for pair in FPS_PAIRS.get(camera, ()) if pair not in pairs)
        expected_durations = []
        for fmt, w, h, ns in durations:
            original_ns = ns
            category = RAW if fmt == 32 else VIDEO if fmt in (34, 35, 54) else 0
            for rw, rh, flags, value in DURATION_RULES.get(camera, ()):
                matches = (w == rw and h == rh) if flags & EXACT else (0 < w <= rw and 0 < h <= rh)
                if category & flags and matches:
                    if ns == 0 or ns > value:
                        ns = value
                    break
            expected_durations.append((fmt, w, h, ns))
            if 0 < ns < original_ns:
                shortening_targets.add(ns)
        if camera == 2:
            stream.extend(((35, 7680, 4320, 0), (54, 7680, 4320, 0)))
            stalls = [(35, 7680, 4320, 0), stalls[1], (34, 7680, 4320, 0), (54, 7680, 4320, 0)]
            expected_durations.extend(((35, 7680, 4320, 41_666_666), (54, 7680, 4320, 41_666_666)))
        for tag, rows in ((0x10014, pairs), (0xd000a, stream), (0xd000b, expected_durations), (0xd000c, stalls)):
            require(metadata[tag] == flatten(rows), f"ID {camera} tag {tag:#x} execution mismatch")
    require({20_833_333, 52_631_578, 33_333_333, 20_000_000, 11_111_111} <= shortening_targets,
            "Synthetic metadata did not exercise the audited shortening targets")
    passed("AArch64 execution for 24 synthetic metadata IDs, including repeat upserts")

    tags = (0xd000a, 0xd000b, 0xd000c)
    for tag in tags:
        for fault in ("missing", "null", "unaligned", "update"):
            # Supply entries that would change if any update leaked out of the transaction.
            entries = {0x10014: [24, 24], 0xd000a: [34, 3840, 2160, 0],
                       0xd000b: [34, 3840, 2160, 33_333_333], 0xd000c: [34, 3840, 2160, 1]}
            if fault == "missing":
                del entries[tag]
            elif fault == "unaligned":
                entries[tag].append(1)
            before = {key: list(values) for key, values in entries.items() if key in tags}
            looked_up, updated = run_metadata(2, entries, null_tag=tag if fault == "null" else None,
                                             fail_tag=tag if fault == "update" else None)
            expected_updates = list(tags[:tags.index(tag) + 1]) if fault == "update" else []
            require(looked_up == [0x10014, *tags] and updated == [0x10014, *expected_updates]
                    and {key: values for key, values in entries.items() if key in tags} == before,
                    f"Tele 8K transaction leaked a change or skipped validation: {tag:#x} {fault}")
    passed("Tele 8K metadata remained atomic in 12 validation and update failure cases")

    total = lengthened = shortened = filled = 0
    shortening_targets = set()
    for camera, durations in dump_durations().items():
        metadata = {0x10014: [24, 24], 0xd000a: [34, 3840, 2160, 0],
                    0xd000b: durations.copy(), 0xd000c: [34, 3840, 2160, 0]}
        run_metadata(camera, metadata)
        actual = metadata[0xd000b]
        require(len(actual) >= len(durations) and len(actual) % 4 == 0,
                f"ID {camera} lost or malformed saved duration rows")
        preserved_uhd = 0
        for i in range(0, len(durations), 4):
            fmt, w, h, ns = durations[i:i + 4]
            require(actual[i:i + 3] == [fmt, w, h], f"ID {camera} reordered saved duration rows")
            result = actual[i + 3]
            category = RAW if fmt == 32 else VIDEO if fmt in (34, 35, 54) else 0
            target = next((value for rw, rh, flags, value in DURATION_RULES.get(camera, ())
                           if category & flags and ((w, h) == (rw, rh) if flags & EXACT
                                                   else 0 < w <= rw and 0 < h <= rh)), ns)
            require(result == (min(ns, target) if ns else target),
                    f"ID {camera} saved duration mismatch for {fmt} {w}x{h}: {ns} -> {result}, target {target}")
            total += 1
            if ns:
                lengthened += result > ns
                if result < ns:
                    shortened += 1
                    shortening_targets.add(result)
            else:
                filled += result != 0
            if camera in (2, 3) and category == VIDEO and (w, h, ns) == (3840, 2160, 16_666_666):
                require(result == ns, f"ID {camera} changed a stock UHD 60 fps duration")
                preserved_uhd += 1
        if camera in (2, 3):
            require(preserved_uhd, f"ID {camera} stock UHD 60 fps regression row missing from dump")
    require(lengthened == 0 and {20_833_333, 20_000_000, 11_111_111}
            <= shortening_targets, f"Unexpected saved duration results: {lengthened} lengthened, "
                                   f"shortened to {sorted(shortening_targets)}")
    passed(f"v39_camera_dump.txt: 23 cameras, {total} duration rows, {lengthened} lengthened, "
           f"{shortened} shortened, {filled} zero placeholders filled")


def dump_durations():
    text = CAMERA_DUMP.read_text(encoding="utf-8")
    pattern = r"(?m)^== Camera HAL device device@[^/]+/vendorVcf/(\d+) \([^)]*\) static information: ==$"
    sections = re.split(pattern, text)
    cameras = {}
    for camera, section in zip(sections[1::2], sections[2::2]):
        match = re.search(r"(?m)^ +android\.scaler\.availableMinFrameDurations \(d000b\): int64\[(\d+)\]\n"
                          r"((?: +\[[\d\s-]+\][^\S\n]*\n)+)", section)
        require(match is not None, f"Missing saved duration table for ID {camera}")
        values = [int(value) for value in re.findall(r"-?\d+", match[2])]
        require(int(match[1]) == len(values) and 0 < len(values) and len(values) % 4 == 0
                and int(camera) not in cameras, f"Invalid saved duration count for ID {camera}")
        cameras[int(camera)] = values
    require(set(cameras) == set(range(23)), "Saved duration dump must contain exactly camera IDs 0 through 22")
    return cameras


def helper_fixture():
    # Metadata-only ELF for temporary packaging tests. There are no loadable sections.
    names = b"\0.shstrtab\0.modinfo\0"
    info = b"name=" + HELPER_MODULE + b"\0vermagic=" + HELPER_VERMAGIC + b"\0"
    image = bytearray(4 * 64)
    image[:6] = b"\x7fELF\x02\x01"
    image[6] = 1
    struct.pack_into("<HHI", image, 16, 1, 183, 1)
    struct.pack_into("<Q", image, 40, 64)
    struct.pack_into("<HHHHHH", image, 52, 64, 0, 0, 64, 3, 1)
    struct.pack_into("<II", image, 2 * 64, 1, 3)  # SHT_STRTAB
    struct.pack_into("<QQ", image, 2 * 64 + 24, len(image), len(names))
    struct.pack_into("<II", image, 3 * 64, names.index(b".modinfo"), 1)  # SHT_PROGBITS
    struct.pack_into("<QQ", image, 3 * 64 + 24, len(image) + len(names), len(info))
    return bytes(image) + names + info


def test_helper_validation(root):
    from unittest.mock import patch

    def reject(action, message):
        try:
            action()
        except RuntimeError as exc:
            require(message in str(exc), str(exc))
        else:
            raise RuntimeError(f"Expected rejection: {message}")

    helper = helper_fixture()
    reject(lambda: check_helper_elf(helper.replace(HELPER_MODULE, b"x90_dcg_helper1\0\0")), "helper name")
    reject(lambda: check_helper_elf(helper.replace(b"5.15.197", b"5.15.149")), "Expected vermagic")
    reject(lambda: check_helper_elf(helper.replace(HELPER_VERMAGIC[-10:], b" " + HELPER_VERMAGIC[-9:])),
           "Expected vermagic")
    path = root / "fixture.ko"
    path.write_bytes(helper)
    with patch.object(sys.modules[__name__], "PINNED_HELPER_SHA256", "0" * 64):
        reject(lambda: read_helper(path), "does not match the pin")
        require(read_helper(path, allow_unpinned=True) == helper, "Development override rejected the fixture")
    reject(lambda: output_dir(v39.MOD_DIR), "Installation overlaps")
    reject(lambda: output_dir(v39.MOD_DIR / "child"), "Installation overlaps")
    require(output_dir(DEFAULT_STAGE) == DEFAULT_STAGE.resolve(), "Invalid v4 --write destination")


def self_test(build, helper, static, passed):
    from unittest.mock import patch

    payload = build[0]
    canonical_zip = v39.REL_DIR / v39.RELEASE_NAME
    before = v39.release_snapshot(v39.MOD_DIR, canonical_zip, timestamps=True)
    passed(test_caves(*build))
    test_emulation(payload, passed)
    if helper is None:
        helper = helper_fixture()
        print("[TEST] Using a metadata-only helper fixture for temporary packaging")
    with tempfile.TemporaryDirectory(prefix="x90-v40-test-") as temp:
        root = Path(temp)
        test_helper_validation(root)
        passed("helper name, exact vermagic, hash pin and staging isolation")
        zip_path = root / RELEASE_NAME
        members = release_members(payload, helper, static)
        publish_zip(zip_path, members)
        stamp = zip_path.stat().st_mtime_ns
        publish_zip(zip_path, members)
        try:
            publish_zip(zip_path, {**members, "module.prop": b"conflict"})
        except RuntimeError as exc:
            require("ZIP contents differ" in str(exc), str(exc))
        else:
            raise RuntimeError("Conflicting publication replaced an existing ZIP")
        require(zip_path.stat().st_mtime_ns == stamp, "Existing ZIP was rewritten")
        verify_zip(zip_path, members)
        second = root / "second.zip"
        publish_zip(second, members)
        require(v39.file_digest(zip_path) == v39.file_digest(second), "ZIP builds differ")
        stage = root / "install"
        publish_stage = lambda: install_stage(stage, zip_path, members)
        publish_stage()
        verify_paths = {key: stage / key for key in ("payload", "module.prop")}
        verify_paths[v39.RELEASE_NAME] = zip_path
        packaged_static = {name: members[name] for name in static}
        v39.verify_generation(verify_paths, v39.file_digest(zip_path), static_members=packaged_static, recovering=True)
        prop = stage / "module.prop"
        prop.write_bytes(v39.mod_prop.encode("utf-8"))
        dcg = stage / "dcg.sh"
        dcg.write_bytes(static["dcg.sh"])
        (stage / "payload" / CODEC_XML).write_bytes(v39.archive_payload()[CODEC_XML])
        (stage / "payload/SHA256SUMS").write_text(
            "".join(f"{v39.file_digest(stage / 'payload' / name)}  {name}\n" for name in v39.PAYLOAD_FILES),
            encoding="ascii", newline="\n",
        )
        replace = v39.durable_replace

        def fail_driver_script(source, target):
            if source.parent.name == "new" and target == dcg:
                raise OSError("injected v4.0 installation interruption")
            replace(source, target)

        previous = v39.release_snapshot(stage, zip_path, timestamps=True)
        with patch.object(v39, "durable_replace", side_effect=fail_driver_script):
            try:
                publish_stage()
            except OSError as exc:
                require("injected" in str(exc), str(exc))
            else:
                raise RuntimeError("Installation fault was not exercised")
        require(v39.release_snapshot(stage, zip_path, timestamps=True) == previous,
                "Failed installation did not restore the previous generation")
        require(dcg.read_bytes() == static["dcg.sh"], "Failed installation changed the driver script")
        publish_stage()
        v39.verify_generation(verify_paths, v39.file_digest(zip_path), static_members=packaged_static, recovering=True)
        require(prop.read_bytes() == MODULE_PROP, "Incorrect installed module version")
    require(v39.release_snapshot(v39.MOD_DIR, canonical_zip, timestamps=True) == before,
            "Self-test changed the live staging or v3.9 ZIP")
    passed("deterministic ZIP, no-clobber publication, staged install and rollback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--build-zip-only", action="store_true", help="publish only the v4.0 ZIP (default)")
    action.add_argument("--install-dir", type=Path, help="also install the package into this staging directory")
    action.add_argument("--write", action="store_true", help="also install into dcg16_50mp_v4")
    action.add_argument("--self-test", action="store_true", help="verify the patches and package in temporary directories")
    parser.add_argument("--helper-ko", type=Path, help=f"v4 helper input (default: {DEFAULT_HELPER})")
    parser.add_argument("--allow-unpinned-ko", action="store_true", help="bypass only the helper SHA-256 pin")
    args = parser.parse_args()
    passed_checks = 0

    def passed(message):
        nonlocal passed_checks
        passed_checks += 1
        print(f"[PASS] {message}")

    try:
        destination = output_dir(args.install_dir or DEFAULT_STAGE) if args.install_dir or args.write else None
        helper = None
        if args.helper_ko or not args.self_test:
            helper = read_helper(args.helper_ko or DEFAULT_HELPER, allow_unpinned=args.allow_unpinned_ko)
        elif DEFAULT_HELPER.is_file():
            try:
                helper = read_helper(DEFAULT_HELPER, allow_unpinned=args.allow_unpinned_ko)
            except RuntimeError as exc:
                print(f"[TEST] Default helper rejected: {exc}")
        static = v39.module_static_members()
        build = build_userspace()
        if args.self_test:
            self_test(build, helper, static, passed)
            print(f"Self-test summary  [PASS] {passed_checks}  [FAIL] 0")
            return
        zip_path = v39.REL_DIR / RELEASE_NAME
        members = release_members(build[0], helper, static)
        publish_zip(zip_path, members)
        print(f"[OK] {zip_path}")
        if destination is not None:
            install_stage(destination, zip_path, members)
            print(f"[OK] Installed staging at {destination}")
    except Exception as exc:
        if args.self_test:
            parser.exit(1, f"[FAIL] {exc}\nSelf-test summary  [PASS] {passed_checks}  [FAIL] 1\n")
        if isinstance(exc, (OSError, RuntimeError, zipfile.BadZipFile)):
            parser.exit(1, f"[ERROR] {exc}\n")
        raise


if __name__ == "__main__":
    main()
