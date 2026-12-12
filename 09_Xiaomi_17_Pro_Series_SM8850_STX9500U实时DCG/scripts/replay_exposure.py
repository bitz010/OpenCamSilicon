#!/usr/bin/env python3
"""Read-only replay of pandora's six shipped AArch64 sensor libraries."""
from pathlib import Path
import collections, hashlib, json, re, struct, subprocess
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_INVALID
from unicorn import arm64_const as reg

ROOT = Path(__file__).resolve().parent
BASE, STACK, STOP = 0x8000000, 0x8200000, 0x8500000
X = [getattr(reg, f'UC_ARM64_REG_X{i}') for i in range(31)]
U = lambda b,o=0: struct.unpack_from('<I', b, o)[0]
Q = lambda b,o=0: struct.unpack_from('<Q', b, o)[0]
F = lambda b,o=0: struct.unpack_from('<f', b, o)[0]

class Arm:
    def __init__(self, so):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.file = so.read_bytes()
        self.extern = {}
        eh = struct.unpack_from('<16sHHIQQQIHHHHHH', self.file)
        assert eh[2] == 183
        loads = [seg for i in range(eh[10]) if (seg:=struct.unpack_from('<II6Q', self.file, eh[5]+eh[9]*i))[0] == 1]
        self.uc.mem_map(0, (max(v+memsz for _,_,off,v,pa,fs,memsz,al in loads)+0xfff)&~0xfff)
        self.uc.mem_map(BASE, 0x600000)
        self.uc.mem_map(0x9000000, 0x800000)
        for _,_,off,v,pa,fs,memsz,al in loads:
            self.w(v,self.file[off:off+fs])
        for line in subprocess.check_output(['aarch64-linux-gnu-readelf','-rW',so],text=True).splitlines():
            fields=line.split()
            if len(fields) < 5 or not fields[2].startswith('R_AARCH64_'): continue
            a,kind = int(fields[0],16),fields[2]
            if kind=='R_AARCH64_RELATIVE': self.q(a,int(fields[-1],16)); continue
            name=fields[4].split('@')[0]
            if kind not in ('R_AARCH64_GLOB_DAT','R_AARCH64_JUMP_SLOT','R_AARCH64_ABS64'): continue
            if kind!='R_AARCH64_JUMP_SLOT' and int(fields[3],16):
                self.q(a,int(fields[3],16)+int(fields[-1],16));continue
            addr=0x9000000+0x400*len(self.extern)
            if kind=='R_AARCH64_JUMP_SLOT': self.extern[addr]=name
            else: self.extern[addr]='DATA:'+name
            self.q(a,addr)
        self.uc.reg_write(reg.UC_ARM64_REG_TPIDR_EL0,STACK+0x1000)
        self.uc.hook_add(UC_HOOK_CODE,self._hook,begin=0x9000000,end=0x97fffff)
        self.uc.hook_add(UC_HOOK_MEM_INVALID,self._invalid)
        self.extra={}
        self.alloc=0x8310000
        self.logs=[]
    def x(self,i): return self.uc.reg_read(X[i])
    def _invalid(self,uc,access,address,size,value,_):
        print(f'invalid pc=0x{uc.reg_read(reg.UC_ARM64_REG_PC):x} addr=0x{address:x} size={size}')
        return False
    def _hook(self,uc,a,size,_):
        s=self.extern.get(a)
        if s is None or s.startswith('DATA:'): raise RuntimeError(f'unhandled 0x{a:x}: {s}')
        self.stub(s)
    def stub(self,s):
        rv=0
        if 'LogSystem' in s:
            a=self.x(3)
            self.logs.append((a,bytes(self.uc.mem_read(a,180)).split(b'\0',1)[0].decode(errors='replace')) if a else (a,''))
        elif 'Log' in s or s.startswith('atrace_') or s in ('__android_log_print','__android_log_write','_ZdlPvm','_ZdlPv','_ZdaPv','free'):
            pass
        elif s in ('_Znwm','_Znam','malloc','calloc'):
            n=self.x(0)*(self.x(1) if s=='calloc' else 1);rv=self.alloc; self.alloc+=max(16,(n+15)&~15);self.w(rv,bytes(n))
        elif s in ('memcpy','memmove','__memcpy_chk'):
            rv=self.x(0); self.w(rv,self.uc.mem_read(self.x(1),self.x(2)))
        elif s in ('memset','__memset_chk'):
            rv=self.x(0); self.w(rv,bytes([self.x(1)&255])*self.x(2))
        else: raise RuntimeError(f'unknown stub {s}, LR={self.x(30):x}')
        self.uc.reg_write(X[0],rv);self.uc.reg_write(reg.UC_ARM64_REG_PC,self.x(30))
    def w(self,a,b): self.uc.mem_write(a,bytes(b))
    def q(self,a,v): self.w(a,struct.pack('<Q',v))
    def u(self,a,v): self.w(a,struct.pack('<I',v))
    def run(self,pc,*args):
        self.uc.reg_write(reg.UC_ARM64_REG_SP,STACK);self.uc.reg_write(X[30],STOP)
        for i,v in enumerate(args): self.uc.reg_write(X[i],v)
        self.logs=[]
        self.uc.emu_start(pc,STOP,count=5000000)
        assert self.uc.reg_read(reg.UC_ARM64_REG_PC)==STOP, f'run did not return: {pc:x}'
        return self.x(0)


def symbols(name):
    return {line.split()[2]:int(line.split()[0],16) for line in (ROOT/'analysis/driver'/f'com.qti.sensor.{name}.symbols.txt').read_text().splitlines() if re.match(r'^[0-9a-f]{16} \w \w+$',line)}


def sample_exposure(arm, fn, idx, gain, cg_ratio):
    src, out = BASE+0x10000, BASE+0x12000
    p, e = bytearray(512), bytearray(512)
    struct.pack_into('<fIfIfII', p, 0, gain, 1000, gain, 1000, gain, 1000, idx)
    struct.pack_into('<f', e, 108, cg_ratio)
    struct.pack_into('<f', e, 124, 11.2)
    arm.w(src,p); arm.w(out,e)
    assert arm.run(fn,out,src)&1, (idx,gain,cg_ratio)
    ret = bytes(arm.uc.mem_read(out,512))
    return dict(request=gain,analog=F(ret),code=U(ret,4),digital=F(ret,8),codeDG=U(ret,12),isp=F(ret,48),
                mid=F(ret,32),short=F(ret,16),shortCode=U(ret,20))


def replay_sensor(so, modes):
    name=so.stem.removeprefix('com.qti.sensor.')
    fn=symbols(name)['CalculateExposure']; a=Arm(so)
    gains=(0.5,1.,1.4,2.5,4.,6.375,8.,15.9375,16.,20.,31.875,32.,48.,63.75,64.,96.,128.,160.,255.,512.,1024.)
    report=[]
    for mode in modes:
        idx=mode['resIndex']; stx='stx9500u' in name
        row=dict(id=idx,addr=fn,samples=[sample_exposure(a,fn,idx,gain,10.0 if stx else 2.5) for gain in gains])
        if stx and (0x24024808 | 0x08041010) & (1 << idx):
            row['cgRatioSweep']={str(r):[sample_exposure(a,fn,idx,gain,r) for gain in gains] for r in (4,8,16)}
        report.append(row)
    return report

if __name__=='__main__':
    report={}
    for p in sorted((ROOT/'analysis/decoded').glob('*.bin.json')):
        d=json.loads(p.read_text(encoding='utf-8'))['SensorDriverData']; name=d['slaveInfo']['sensorName']
        so=ROOT/'odm-camera/lib64/camera'/f'com.qti.sensor.{name}.so'
        rows=replay_sensor(so,d['resolutionData']);report[name]={'sha256':hashlib.sha256(so.read_bytes()).hexdigest(),'modes':rows}
        for r in rows:
            low, high = r['samples'][0],r['samples'][-1]
            print(f'{name} M{r["id"]:02}: AG {low["analog"]:.7g}..{high["analog"]:.7g}, code 0x{low["code"]:X}..0x{high["code"]:X}, DG {high["digital"]:.7g}, short {low["short"]:.7g}..{high["short"]:.7g}')
    assert sum(len(m['modes']) for m in report.values())==128
    (ROOT/'analysis/exposure-replay.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')


