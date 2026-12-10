import json
d = json.load(open(r"<sensor_corpus>/x17u_all_lenses\decoded\ov50x_wide_i_full.json"))
def to_i(x):
    if isinstance(x, list): return to_i(x[0]) if x else -1
    if isinstance(x, str): return int(x, 16) if x.startswith("0x") else int(x)
    return int(x)
def get_r(midx):
    m = next(x for x in d["modes"] if x["modeIndex"] == midx)
    return {to_i(r[0]): to_i(r[1]) for r in m["regs"] if isinstance(r, (list, tuple)) and len(r) >= 2 and r[1] not in (None, [])}

r25, r29, r31_stock, r07 = get_r(25), get_r(29), get_r(31), get_r(7)

# Also load our CURRENT patched wide_i_m31_8k_dag_30fps.bin M31!
import sys, struct
sys.path.insert(0, r"<user_home>/.codex\skills\android-cam-unlock-standalone\scripts")
from qti_v6_inspect import CamXv6Binary
raw = open(r"<x17u_workspace>/module_v85\payload\modes\semco-wide-i\wide_i_m31_8k_dag_30fps.bin", "rb").read()
b = CamXv6Binary(raw, strict_crc=True)
mode_sid = next(sid for sid in range(len(b.symbols)) if b.symbols[sid][1] >= 484*4 and b.symbols[sid][1] % 484 == 0)
_, moff = b.symbol(mode_sid)
s08 = struct.unpack_from("<I", raw, moff + 31 * 484 + 0x08)[0]
reg_tables = [(sid, b.data_start+so, ss//60) for sid,(so,ss,_) in enumerate(b.symbols) if ss>=6000 and ss%60==0 and 0x100<=struct.unpack_from("<I",raw,b.data_start+so+0x1c)[0]<=0xffff]
_, fo, n = next(x for x in reg_tables if s08 <= x[0] <= s08 + 40)
r31_cur = {}
for i in range(n):
    a, c, vsid = struct.unpack_from("<III", raw, fo + i * 60 + 0x1c)
    if c == 1 and 0 < vsid < len(b.symbols) and b.symbols[vsid][1] >= 4:
        r31_cur[a] = (struct.unpack_from("<I", b.symbol(vsid)[0], 0)[0], fo + i * 60 + 0x24)

print("=== COMPLETE DIFF M25 (RAW10) vs M29 (RAW14 DAG) — NO 0x3288! ===")
for a in sorted(set(r25) | set(r29)):
    v25, v29 = r25.get(a), r29.get(a)
    if v25 != v29:
        v31s = r31_stock.get(a)
        v31c, fo = r31_cur.get(a, (None, None))
        v07 = r07.get(a)
        fmt = lambda v: f"0x{v:02x}" if v is not None else "----"
        mark = " <-- MISMATCH!" if v31c != v29 else " OK"
        print(f"  0x{a:04x}: M25={fmt(v25)} -> M29={fmt(v29)} (M07={fmt(v07)}) | M31_stock={fmt(v31s)} M31_cur={fmt(v31c)} (vref={hex(fo) if fo else 'ABSENT'}){mark}")