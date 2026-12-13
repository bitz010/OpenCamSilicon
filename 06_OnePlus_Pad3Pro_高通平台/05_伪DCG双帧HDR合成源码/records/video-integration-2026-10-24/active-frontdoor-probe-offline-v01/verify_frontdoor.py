#!/usr/bin/env python3
"""Read ONLY one supplied ELF. Examine at most two exact user-provided functions.
No adb, network, subprocess, binary writes, or memory dereferences. Generated tracefs
commands are text only. Exit 2 means missing/mismatched evidence, never device success.
"""
import argparse, hashlib, json, pathlib, struct, sys
BASE=pathlib.Path(__file__).resolve().parent
EXPECTED='60a28db44f69f3d19f6b645185a8799a7c63e63c39dfed7e5052d73207f08400'
TARGETS=[('processCaptureRequest',0x52e0b0,2984),('configureStreams',0x526a00,12272)]

def inspect(path):
    b=path.read_bytes(); digest=hashlib.sha256(b).hexdigest()
    result={'path':str(path.resolve()),'sha256':digest,'sha_origin':'computed from local bytes','expected_sha256':EXPECTED,'functions':[],'runtime_hits':'NOT TESTED'}
    if digest!=EXPECTED: raise ValueError('ELF SHA mismatch; no offsets/recipe authorized')
    if b[:6]!=b'\x7fELF\x02\x01': raise ValueError('Expected ELF64 little endian')
    h=struct.unpack_from('<HHIQQQIHHHHHH',b,16)
    if h[0]!=3 or h[1]!=183: raise ValueError('Expected AArch64 ET_DYN')
    phoff,shoff,phentsize,phnum,shentsize,shnum=h[4],h[5],h[8],h[9],h[10],h[11]
    if phentsize!=56 or shentsize!=64 or not shnum: raise ValueError('Unsupported ELF header or missing section table')
    if phoff+phnum*56>len(b) or shoff+shnum*64>len(b): raise ValueError('Truncated ELF tables')
    segments=[struct.unpack_from('<IIQQQQQQ',b,phoff+i*56) for i in range(phnum)]
    sections=[struct.unpack_from('<IIQQQQIIQQ',b,shoff+i*64) for i in range(shnum)]
    symbols=[]
    for s in sections:
        if s[1]!=11: continue
        if s[6]>=len(sections) or s[9]!=24 or s[5]%24: raise ValueError('Unsupported dynamic symbol table')
        strings=sections[s[6]]; st=b[strings[4]:strings[4]+strings[5]]
        if s[4]+s[5]>len(b): raise ValueError('Truncated dynamic symbols')
        for i in range(s[5]//24):
            name,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',b,s[4]+i*24)
            if shndx and (info&15)==2:
                end=st.find(b'\0',name)
                if name<len(st) and end>=name: symbols.append({'name':st[name:end].decode('ascii','replace'),'value':value,'size':size})
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    decoder=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
    for label,va,size in TARGETS:
        matches=[s for s in symbols if s['value']==va and s['size']==size and 'VendorCameraSession' in s['name'] and label in s['name']]
        if not matches: raise ValueError('Exact dynsym name/VA/size not verified: '+label)
        segs=[p for p in segments if p[0]==1 and (p[1]&1) and p[3]<=va and va+size<=p[3]+p[5]]
        if len(segs)!=1: raise ValueError('No unique executable PT_LOAD covering function '+label)
        p=segs[0]; off=p[2]+va-p[3]
        if off+size>len(b) or va%4 or off%4: raise ValueError('Function bounds/alignment invalid')
        raw=b[off:off+16]; instructions=[{'va':hex(i.address),'bytes':bytes(i.bytes).hex(),'asm':i.mnemonic+' '+i.op_str} for i in decoder.disasm(raw,va)]
        if len(instructions)!=4: raise ValueError('Cannot decode exactly four AArch64 instructions')
        result['functions'].append({'function':label,'va':hex(va),'size':size,'origin':'user-provided candidate; independently verified exact dynsym + PT_LOAD in this run','elf_sha256':digest,'fileoff':hex(off),'original16':raw.hex(),'instructions16':instructions,'symbols':matches,'pt_load':{'p_offset':hex(p[2]),'p_vaddr':hex(p[3]),'p_filesz':hex(p[5]),'flags':p[1]},'arm64_argument_evidence':'raw x0..x3 only. No semantic parameter, frame number, input pointer or private layout established by this check.'})
    return result

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--elf',required=True,type=pathlib.Path); a=ap.parse_args()
    # A previous READY result must not be mistaken for this failed invocation.
    ready=BASE/'VERIFIED.json'
    if ready.exists(): raise SystemExit('Existing VERIFIED.json: preserve it and use a fresh output directory')
    try: result=inspect(a.elf)
    except (ValueError,OSError,ImportError,struct.error) as e:
        failure={'status':'BLOCKED','reason':str(e),'elf':str(a.elf),'runtime_hits':'NOT TESTED','request_fields':'UNKNOWN','no_recipe_generated':True}
        (BASE/'preflight-blocked.json').write_text(json.dumps(failure,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(failure,ensure_ascii=False)); return 2
    ready.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for f in result['functions']:
        event='dcg_v01_'+('request' if f['function']=='processCaptureRequest' else 'configure')
        line='p:dcg_frontdoor_v01/'+event+' /odm/lib64/libmicamera_hal_core.so:'+f['fileoff']+' x0=%x0:x64 x1=%x1:x64 x2=%x2:x64 x3=%x3:x64'
        (BASE/(f['function']+'.event.txt')).write_text(line+'\n',encoding='utf-8')
    print(json.dumps({'status':'OFFLINE VERIFIED ONLY','manifest':str(ready),'functions':result['functions']},ensure_ascii=False,indent=2)); return 0
if __name__=='__main__': sys.exit(main())
