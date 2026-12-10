import sys, struct
sys.path.insert(0, r"<user_home>/.codex\skills\android-cam-unlock-standalone\scripts")
from qti_v6_inspect import CamXv6Binary

raw = open(r"<x17u_workspace>/module_v85\payload\modes\semco-wide-i\wide_i_m31_8k_dag_30fps.bin", "rb").read()
b = CamXv6Binary(raw, strict_crc=True)
mode_sid = next(sid for sid in range(len(b.symbols)) if b.symbols[sid][1] >= 484*4 and b.symbols[sid][1] % 484 == 0)
_, moff = b.symbol(mode_sid)

# Find all large 60-byte-stride register tables in the binary
reg_tables = []
for sid, (so, ss, _) in enumerate(b.symbols):
    if ss >= 60 * 100 and ss % 60 == 0:
        fo = b.data_start + so
        # check +0x1c is a valid OV50X reg addr
        a0 = struct.unpack_from("<I", raw, fo + 0x1c)[0]
        if 0x0100 <= a0 <= 0xFFFF:
            reg_tables.append((sid, fo, ss // 60))

# Map each mode to its reg table sid (inside mode struct or via +0x08 wrapper)
def get_mode_table_sid(midx):
    off = moff + midx * 484
    s08 = struct.unpack_from("<I", raw, off + 0x08)[0]
    # Find nearest reg_table sid >= s08
    for sid, fo, n in reg_tables:
        if s08 <= sid <= s08 + 40:
            return sid, fo, n
    return None

def parse_table(sid, fo, n):
    regs = {}
    seq = []
    for i in range(n):
        eoff = fo + i * 60
        addr = struct.unpack_from("<I", raw, eoff + 0x1c)[0]
        cnt  = struct.unpack_from("<I", raw, eoff + 0x20)[0]
        vsid = struct.unpack_from("<I", raw, eoff + 0x24)[0]
        if cnt == 1 and 0 < vsid < len(b.symbols) and b.symbols[vsid][1] >= 4:
            vb, _ = b.symbol(vsid)
            val = struct.unpack_from("<I", vb, 0)[0]
            regs[addr] = (val, eoff + 0x24)
            seq.append((addr, val, eoff + 0x24))
    return regs, seq

modes = {}
for m in [5, 7, 18, 31]:
    t = get_mode_table_sid(m)
    regs, seq = parse_table(*t)
    modes[m] = (regs, seq)
    print(f"M{m:02d}: sid={t[0]} fo=0x{t[1]:x} entries={t[2]} unique={len(regs)}")

r05, r07, r18, r31 = modes[5][0], modes[7][0], modes[18][0], modes[31][0]
print("\n=== ALL DIFFS M31 vs M07 & M18 & M05 (0x30/32/35/37/3F/46/47/48/50/61/62) ===")
for a in sorted(set(r07) | set(r18) | set(r31) | set(r05)):
    if (a >> 8) not in (0x30, 0x32, 0x3F, 0x46, 0x47, 0x48, 0x50, 0x61, 0x62):
        continue
    v31 = r31[a][0] if a in r31 else None
    v07 = r07[a][0] if a in r07 else None
    v18 = r18[a][0] if a in r18 else None
    v05 = r05[a][0] if a in r05 else None
    if v31 != v07 or v31 != v18:
        fo = f"0x{r31[a][1]:x}" if a in r31 else "ABSENT"
        fmt = lambda v: f"0x{v:02x}" if v is not None else "----"
        print(f"  0x{a:04x}: M31={fmt(v31)}  M07={fmt(v07)}  M18={fmt(v18)}  M05={fmt(v05)}   (M31_vref={fo})")

print("\n=== CHECK DUPLICATES IN M31 (last write wins!) ===")
seen = {}
for a, v, fo in modes[31][1]:
    seen.setdefault(a, []).append((v, fo))
for a, lst in sorted(seen.items()):
    if len(lst) > 1 and (a >> 8) in (0x30, 0x32, 0x3F, 0x46, 0x47, 0x48, 0x50, 0x61, 0x62):
        print(f"  DUP 0x{a:04x}: " + ", ".join(f"0x{v:02x}@0x{fo:x}" for v, fo in lst))