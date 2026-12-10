import json
d = json.load(open(r"<sensor_corpus>/x17u_all_lenses\decoded\ov50x_wide_i_full.json"))
def to_i(x):
    if isinstance(x, list): return to_i(x[0]) if x else -1
    if isinstance(x, str): return int(x, 16) if x.startswith("0x") else int(x)
    return int(x)
for m in d["modes"]:
    regs = {}
    for r in m["regs"]:
        if isinstance(r, (list, tuple)) and len(r) >= 2 and r[1] not in (None, []):
            regs[to_i(r[0])] = to_i(r[1])
    dt = [s.get("dataType") for s in m.get("streams", [])]
    bw = [s.get("bitWidth") for s in m.get("streams", [])]
    r48 = {f"{k:04x}": f"{v:02x}" for k, v in sorted(regs.items()) if (k >> 8) == 0x48}
    v3288 = f"0x{regs[0x3288]:02x}" if 0x3288 in regs else "----"
    print(f"M{m['modeIndex']:02d} {m.get('width',0):4d}x{m.get('height',0):4d} n={len(m['regs']):4d} dt={dt} bw={bw} 3288={v3288} 48xx={r48}")