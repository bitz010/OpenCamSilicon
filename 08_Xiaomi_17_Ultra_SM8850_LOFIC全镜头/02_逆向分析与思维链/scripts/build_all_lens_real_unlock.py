import hashlib, shutil, struct, sys
from pathlib import Path

sys.path.insert(0, r'<user_home>/.codex\skills\android-cam-unlock-standalone\scripts')
from qti_v6_inspect import CamXv6Binary, camx_crc64

ROOT = Path(r'<WORK_ROOT>')
STAGING = ROOT / 'staging'
ODMBINS = Path(r'<sensor_corpus>/x17u_all_lenses\odm_bins')
CAMX_RE = Path(r'<sensor_corpus>/x17u_all_lenses\camx_exposure_re')

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def patch_bin_caps(src_bytes: bytes, arr_sym: int, mode_cap_updates: dict) -> bytes:
    """
    Append new capability arrays to CamX v6 binary cleanly (preserving all existing symbols)
    and point each specified mode_index's +0x130 (count, sym_id) to its new caps array.
    mode_cap_updates: { mode_index: [new_cap_u32, ...] }
    """
    b = CamXv6Binary(src_bytes, strict_crc=True)
    body = bytearray(src_bytes[:-8])
    modes_orig, mode_off = b.symbol(arr_sym)
    table_off, table_len = struct.unpack_from('<II', body, 0xb8)
    assert table_off + table_len == len(body) or table_off < len(body), "unexpected layout"

    # Extract original symbol table; check whether data_end == len(body) or table is at end
    # In CamX v6, symbol table may sit at end of body OR before data_start!
    # Check re4's exact invariant:
    if len(body) == b.data_start + b.data_size:
        # Table is BEFORE data_start; relocating table to end of body (like re4 verified!)
        table = bytearray(body[table_off:table_off + table_len])
        new_id = len(table) // 12
        for mode_idx, new_caps in sorted(mode_cap_updates.items()):
            field = mode_off + mode_idx * 484 + 0x130
            payload = struct.pack('<' + 'I' * len(new_caps), *new_caps)
            rel_off = len(body) - b.data_start
            table += struct.pack('<III', rel_off, len(payload), new_id)
            body += payload
            struct.pack_into('<II', body, field, len(new_caps), new_id)
            new_id += 1
        struct.pack_into('<I', body, 0xd4, len(body) - b.data_start)
        struct.pack_into('<II', body, 0xb8, len(body), len(table))
        body += table
        struct.pack_into('<I', body, 0x1c, len(body))
    else:
        # Already relocated: table is right at the end of body (table_off + table_len == len(body))
        assert table_off + table_len == len(body), f"Unexpected table_off={hex(table_off)} len={hex(table_len)} body={hex(len(body))}"
        table = bytearray(body[table_off:table_off + table_len])
        del body[table_off:]
        assert len(body) == b.data_start + b.data_size
        new_id = len(table) // 12
        for mode_idx, new_caps in sorted(mode_cap_updates.items()):
            field = mode_off + mode_idx * 484 + 0x130
            payload = struct.pack('<' + 'I' * len(new_caps), *new_caps)
            rel_off = len(body) - b.data_start
            table += struct.pack('<III', rel_off, len(payload), new_id)
            body += payload
            struct.pack_into('<II', body, field, len(new_caps), new_id)
            new_id += 1
        struct.pack_into('<I', body, 0xd4, len(body) - b.data_start)
        struct.pack_into('<II', body, 0xb8, len(body), len(table))
        body += table
        struct.pack_into('<I', body, 0x1c, len(body))

    out = bytes(body) + struct.pack('<Q', camx_crc64(bytes(body)))
    checked = CamXv6Binary(out, strict_crc=True)
    # Verify every updated mode caps decoded cleanly
    modes_new, _ = checked.symbol(arr_sym)
    for mode_idx, new_caps in mode_cap_updates.items():
        cnt, sid = struct.unpack_from('<II', modes_new, mode_idx * 484 + 0x130)
        assert cnt == len(new_caps)
        got = list(struct.unpack('<' + 'I' * cnt, checked.symbol(sid)[0]))
        assert got == new_caps, f"mode {mode_idx}: got {got} != {new_caps}"
    # Verify untouched symbols are byte-identical
    for i in range(len(b.symbols)):
        if i != arr_sym:
            assert checked.symbol(i)[0] == b.symbol(i)[0], f"symbol {i} mutated!"
    return out

# 1. Update camxoverridesettings_raw55_bw{4,5,6}.txt with real native Qualcomm/Xiaomi static caps keys
NATIVE_KEYS_BLOCK = """
# X17U All-Lens Real Unlock (verified on OS4.0.4.0.XPACNXM camera.qcom.core.so)
maxRAWSizes=55
exposeXiaomiFullSizeForQCFA=1
exposeSHDRRAWSize=1
enableFullsizeQuadRaw=1
"""
for bw in (4, 5, 6):
    p = STAGING / 'camx' / f'camxoverridesettings_raw55_bw{bw}.txt'
    txt = p.read_text(encoding='utf-8').replace('\r\n', '\n')
    if 'exposeXiaomiFullSizeForQCFA=1' not in txt:
        txt = txt.rstrip('\n') + '\n' + NATIVE_KEYS_BLOCK.lstrip('\n')
        p.write_bytes(txt.encode('utf-8'))
    print(f"CAMX bw{bw}: {sha256_bytes(p.read_bytes())}")

# 2. Patch com.qti.chi.override.so (ISZ A+B 8-byte patch verified by Astra re2)
chi_src = CAMX_RE / 'com.qti.chi.override.so'
chi_bytes = bytearray(chi_src.read_bytes())
assert sha256_bytes(bytes(chi_bytes)) == '71f92c120b33330d77942ad66818d69a74b1ee12ceb5d339019a027c2b1f7112'
assert chi_bytes[0x513000:0x513004] == bytes.fromhex('81FEFF54')
assert chi_bytes[0x513018:0x51301C] == bytes.fromhex('8E040035')
chi_bytes[0x513000:0x513004] = bytes.fromhex('1F2003D5')  # nop (bypass role==0x40 gate)
chi_bytes[0x513018:0x51301C] = bytes.fromhex('24000014')  # b 0x5130a8 (set EnableInsensorZoom=1 after bit1 check)
chi_out_dir = STAGING / 'chi'
chi_out_dir.mkdir(parents=True, exist_ok=True)
chi_out = chi_out_dir / 'com.qti.chi.override.isz.so'
chi_out.write_bytes(chi_bytes)
print(f"CHI ISZ A+B: {sha256_bytes(bytes(chi_bytes))}")

# 3. Build Ultra S5KJN5 all-res .bin (M17 3072x2304, M13 2048x1536, M16 1440x1080 -> [0])
ultra_src = ODMBINS / 'com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin'
ultra_orig = ultra_src.read_bytes()
assert sha256_bytes(ultra_orig) == 'f2ab01334f9d95508c824d057598cf6f3dc884e27a126686a70de728548d001a'
ultra_out_dir = STAGING / 'modes' / 'ofilm-ultra-i'
ultra_out_dir.mkdir(parents=True, exist_ok=True)
ultra_patched = patch_bin_caps(ultra_orig, 65, {
    17: [0],  # 3072x2304 @30 1.33x ISZ
    13: [0],  # 2048x1536 @30 2x ISZ / 2K low-res
    16: [0],  # 1440x1080 @30 2.84x ISZ / 1080p low-res
})
ultra_out = ultra_out_dir / 'ultra_i_all_res.bin'
ultra_out.write_bytes(ultra_patched)
print(f"ULTRA all_res: {sha256_bytes(ultra_patched)} ({len(ultra_patched)}B)")

# 4. Upgrade Front OV50M .bin (on top of M03 4:3 RAW14 DAG -> also expose M07 1920x1080@30 low-res)
front_p = STAGING / 'modes' / 'sunny-front-i' / 'front_i_m03_4x3_raw14_24fps.bin'
front_orig = front_p.read_bytes()
# Only patch if M07 is still [14]
bf = CamXv6Binary(front_orig, strict_crc=True)
mf, _ = bf.symbol(64)
cnt7, sid7 = struct.unpack_from('<II', mf, 7 * 484 + 0x130)
caps7 = list(struct.unpack('<' + 'I' * cnt7, bf.symbol(sid7)[0]))
if 0 not in caps7:
    front_patched = patch_bin_caps(front_orig, 64, {
        7: [0],  # 1920x1080 @30 low-res
    })
    front_p.write_bytes(front_patched)
    print(f"FRONT M03+M07: {sha256_bytes(front_patched)} ({len(front_patched)}B)")
else:
    print(f"FRONT already patched: {sha256_bytes(front_orig)}")

# 5. Upgrade ALL Main OV50X wide_i .bin variants with M35/M36 low-res + M30/M39 ISZ crops!
wide_dir = STAGING / 'modes' / 'semco-wide-i'
wide_updates = {
    35: [29, 0],  # 2048x1536 @30 4x4 2K low-res
    36: [29, 0],  # 2048x1152 @30 4x4 16:9 low-res
    30: [0],      # 3200x2400 @30 1x1 2.56x ISZ
    39: [0],      # 3072x2304 @30 1x1 2.67x ISZ
}
for wp in sorted(wide_dir.glob('wide_i_*.bin')):
    raw = wp.read_bytes()
    bw = CamXv6Binary(raw, strict_crc=True)
    mw, _ = bw.symbol(73)
    cnt35, sid35 = struct.unpack_from('<II', mw, 35 * 484 + 0x130)
    caps35 = list(struct.unpack('<' + 'I' * cnt35, bw.symbol(sid35)[0]))
    if 0 not in caps35:
        patched = patch_bin_caps(raw, 73, wide_updates)
        wp.write_bytes(patched)
        print(f"WIDE {wp.name}: {sha256_bytes(patched)} ({len(patched)}B)")
    else:
        print(f"WIDE {wp.name} already patched: {sha256_bytes(raw)}")

print("ALL_STAGING_UNLOCKS_BUILT_OK")
