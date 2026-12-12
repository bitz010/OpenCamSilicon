#!/usr/bin/env python3
"""Read pandora MI_AEC Arrangement profiles and replay the shipped CG curve."""
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path
from replay_exposure import ROOT, Arm, BASE, STACK, X, reg


def var(buf, p):
    v = 0
    for i in range(0, 70, 7):
        x = buf[p]; p += 1; v |= (x & 127) << i
        if x < 128:
            return v, p
    raise ValueError('unterminated varint')


def fields(buf, p, end):
    while p < end:
        t, p = var(buf, p)
        n, w = t >> 3, t & 7
        assert n > 0
        if w == 0:
            value, stop = var(buf, p)
        elif w in (1, 2, 5):
            if w == 2:
                size, p = var(buf, p)
            else:
                size = 8 if w == 1 else 4
            stop = p + size
            value = buf[p:stop]
        else:
            raise ValueError((p, w))
        assert stop <= end
        yield n, w, value, p, stop
        p = stop


def fd(buf, start, end):
    return {r[0]: r for r in fields(buf, start, end)}


def read_special(buf, nested):
    f = fd(buf, nested[3], nested[4])
    def packed(key):
        field = fd(buf, f[key][3], f[key][4])[2]
        assert field[1] == 2 and len(field[2]) % 4 == 0
        return [round(v[0], 6) for v in struct.iter_unpack('<f', field[2])], field[3]
    def scalar(key):
        if key not in f:
            return None
        field = fd(buf, f[key][3], f[key][4]).get(2)
        if not field:
            return 0
        if field[1] == 0:
            return field[2]
        assert field[1] == 5
        return round(struct.unpack('<f', field[2])[0], 6)
    if 5 not in f or 6 not in f or not (f[5][2] and f[6][2]):
        return None
    (lux, lux_off), (ratio, ratio_off) = packed(5), packed(6)
    assert lux == sorted(set(lux)) and len(lux) == len(ratio) == 2
    return dict(lux=lux, ratio=ratio, priority=scalar(3), ratioCap=scalar(4), minGainCap=scalar(7),
                maxGainCap=scalar(8), loficRatio=scalar(9), luxOffset=lux_off, ratioOffset=ratio_off)


def tuning_rows(path):
    b = path.read_bytes()
    offset, i, key, ans = 4, 0, None, []
    metadata_count = struct.unpack_from('<I', b)[0]
    while offset < len(b):
        start = offset + 4
        end = start + struct.unpack_from('<I', b, offset)[0]
        assert start < end <= len(b)
        if i >= metadata_count:
            f = fd(b, start, end)
            if key is not None and key[1][2] == 516 and 20 in f:
                special = read_special(b, f[20])
                if special:
                    labels = [(-1 if (k := key.get(j)) is None or k[2] == 2**64-1 else k[2]) for j in range(2,9)]
                    ans.append(dict(recordOffset=offset, specialOffset=f[20][3], labels=labels, **special))
            key = f if 1 in f and all(n <= 8 and r[1] == 0 for n,r in f.items()) else None
        i += 1
        offset = end
    assert offset == len(b) and ans
    return dict(sha256=hashlib.sha256(b).hexdigest(), records=i, rows=ans)


def replay_curve(arm, lux_idx, lux, ratios):
    """Execute the real function's interpolation block after vector construction."""
    a, b, l = BASE+0x10000, BASE+0x11000, BASE+0x12000
    arm.w(a, struct.pack('<2f', *lux)); arm.w(b, struct.pack('<2f', *ratios))
    arm.w(l, struct.pack('<f', lux_idx))
    u = arm.uc
    u.reg_write(reg.UC_ARM64_REG_SP, STACK)
    arm.q(STACK+192, b)
    for rn, v in [(8,a),(11,a+8),(26,l),(27,0),(9,0)]:
        u.reg_write(X[rn], v)
    u.emu_start(0x196C88, 0x196DA8, count=500)
    assert u.reg_read(reg.UC_ARM64_REG_PC) == 0x196DA8
    s = u.reg_read(reg.UC_ARM64_REG_S13)
    return struct.unpack('<f', struct.pack('<I', s))[0]


if __name__ == '__main__':
    lib = ROOT/'odm/lib64/camera/components/libmiaec.so'
    lib_bytes = lib.read_bytes()
    # Descriptor field tags from the shipped protobuf schema, not inferred from float values.
    schema = {b'auto_hdr_params':16,b'special_exposure_config':20,b'dynamic_cg_ratio_lux_node':5,
              b'dynamic_cg_ratio':6,b'real_cg_ratio_cap':4,b'max_gain_cap':8,b'lofic_ratio':9}
    for name, i in schema.items():
        assert bytes((10,len(name)))+name+bytes((24,i,32,1,40,11)) in lib_bytes, name
    result = {'elf':str(lib.relative_to(ROOT)), 'sha256':hashlib.sha256(lib_bytes).hexdigest(),
              'function':'MI_AEC::Arrangement::CalculateLoficExpIdx', 'interpolationPC':['0x196C88','0x196DA8'], 'modules':{}}
    arm = Arm(lib)
    for f in sorted((ROOT/'odm/etc/camera/mi_tuning').glob('*stx9500u*.bin')):
        d = tuning_rows(f)
        groups = Counter((tuple(r['lux']),tuple(r['ratio']),r['maxGainCap'],r['ratioCap'],r['loficRatio'],r['priority']) for r in d['rows'])
        d['curves'] = []
        print(f'{f.name}: {len(d["rows"])} AEC Arrangement profiles with nonempty CG curves')
        for (lux,ratio,max_gain,ratio_cap,lofic,priority),count in groups.most_common():
            r = next(r for r in d['rows'] if (tuple(r['lux']),tuple(r['ratio']),r['maxGainCap'],r['ratioCap'],r['loficRatio'],r['priority'])==(lux,ratio,max_gain,ratio_cap,lofic,priority))
            lo, hi = lux
            x = [lo-1, lo, (lo+hi)/2, hi, hi+1]
            y = [replay_curve(arm,k,lux,ratio) for k in x]
            assert y == [ratio[0],ratio[0],sum(ratio)/2,ratio[1],ratio[1]]
            d['curves'].append(dict(count=count, lux=lux, ratio=ratio, maxGainCap=max_gain, ratioCap=ratio_cap,
                      loficRatio=lofic, priority=priority, exampleOffset=r['ratioOffset'], labels=r['labels'], sweep=list(zip(x,y))))
            print(f'  {count}x luxIdx {lux} -> CG {ratio}; native {list(zip(x,y))}; max_gain_cap={max_gain}; ratio @0x{r["ratioOffset"]:X}; key={r["labels"]}')
        result['modules'][f.stem] = d
    assert len(result['modules']) == 2
    (ROOT/'analysis/miaec-cg-tuning.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
