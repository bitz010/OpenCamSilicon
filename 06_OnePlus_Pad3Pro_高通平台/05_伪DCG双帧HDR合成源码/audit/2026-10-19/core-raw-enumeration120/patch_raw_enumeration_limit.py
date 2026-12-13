"""Offline fixed-source RAW-enumeration functional candidate: cmp w8,#60 -> #120.

The ELF, branch and every byte outside the 4-byte cmp field are preserved. No
CFI/UBSAN, validation, license, authorization or sensor timing logic is edited.
No ADB or device access. This does not assert sensor support for120fps.
"""
from pathlib import Path
import argparse,hashlib,json,os,struct,subprocess,sys

HERE=Path(__file__).resolve().parent
SOURCE_SHA256='0c0d052cff6d3f52bf1567ede66f67c14e91de5d37c028080150a854cdac2f35'
SOURCE_SIZE=13669096
TARGET_VA=0x51c644
EXPECTED_WORD=0x7100f11f
EXPECTED_BRANCH_WORD=0x54004c2c
DEFAULT_INPUT=HERE.parent/'camx-upstream/camera.qcom.core.so'
DEFAULT_LLVM=os.environ.get('LLVM_BIN', '<LLVM_BIN>')

def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)

def encode_cmp_w_imm(rn,immediate):
    require(0<=rn<31 and 0<=immediate<4096,'Invalid32-bit cmp immediate operands')
    # CMP Wn,#imm is SUBS WZR,Wn,#imm12, shift0: sf0 op1 S1 10001.
    return 0x71000000|(immediate<<10)|(rn<<5)|31

def decode_cmp(word):
    return dict(sf=(word>>31)&1,op=(word>>30)&1,setflags=(word>>29)&1,
                shift=(word>>22)&1,immediate=(word>>10)&0xfff,rn=(word>>5)&31,rd=word&31)

def load_segment_mapping(data,va,length):
    require(data[:4]==b'\x7fELF' and data[4:7]==bytes([2,1,1]),'Expected ELF64 little-endian version1')
    etype,machine=struct.unpack_from('<HH',data,0x10)
    require(etype==3 and machine==183,'Expected AArch64 ET_DYN')
    phoff=struct.unpack_from('<Q',data,0x20)[0]
    entsize,count=struct.unpack_from('<HH',data,0x36)
    require(entsize==56 and 0<count<128 and phoff+count*entsize<=len(data),'Invalid program-header table')
    matches=[]
    for index in range(count):
        ptype,flags,offset,vaddr,paddr,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',data,phoff+index*entsize)
        if ptype==1 and vaddr<=va and va+length<=vaddr+filesz:
            file_offset=offset+va-vaddr
            require(file_offset+length<=len(data),'Mapped instruction outside file')
            matches.append(dict(index=index,type='PT_LOAD',flags=flags,file_offset=offset,
                vaddr=vaddr,filesz=filesz,memsz=memsz,alignment=align,target_file_offset=file_offset))
    require(len(matches)==1,'Target must map to exactly one file-backed PT_LOAD')
    segment=matches[0]
    require(segment['flags']&1 and not segment['flags']&2,'Target must reside in executable nonwritable segment')
    return segment

def patch_bytes(original):
    require(len(original)==SOURCE_SIZE and sha(original)==SOURCE_SHA256,'Source SHA256/length mismatch; refusing unreviewed core')
    segment=load_segment_mapping(original,TARGET_VA,8);offset=segment['target_file_offset']
    old,branch=struct.unpack_from('<II',original,offset)
    require(old==EXPECTED_WORD,'Expected original cmp instruction word mismatch')
    require(branch==EXPECTED_BRANCH_WORD,'Expected following b.gt instruction mismatch')
    require(old==encode_cmp_w_imm(8,60),'Original instruction differs from independently encoded SUBS32 alias')
    new=encode_cmp_w_imm(8,120)
    require(new==0x7101e11f,'Independent immediate encoding check failed')
    require((old^new)&~(0xfff<<10)==0,'Change extends outside immediate12 field')
    require(decode_cmp(old)==dict(sf=0,op=1,setflags=1,shift=0,immediate=60,rn=8,rd=31),'Unexpected original cmp operands')
    require(decode_cmp(new)==dict(sf=0,op=1,setflags=1,shift=0,immediate=120,rn=8,rd=31),'Unexpected candidate cmp operands')
    displacement=(branch>>5)&0x7ffff
    if displacement&(1<<18):displacement-=1<<19
    branch_target=TARGET_VA+4+displacement*4
    require((branch&15)==12 and branch_target==0x51cfcc,'Unexpected conditional branch semantics')
    result=bytearray(original);struct.pack_into('<I',result,offset,new);result=bytes(result)
    require(len(result)==len(original),'ELF size changed')
    differences=[dict(offset=hex(i),old=f'0x{a:02x}',new=f'0x{b:02x}') for i,(a,b) in enumerate(zip(original,result)) if a!=b]
    changed={int(x['offset'],16) for x in differences}
    require(changed=={offset+1,offset+2},'Unexpected byte differences')
    require(original[:offset]==result[:offset] and original[offset+4:]==result[offset+4:],'Bytes outside cmp field changed')
    require(result[offset+4:offset+8]==original[offset+4:offset+8],'Following branch changed')
    require(load_segment_mapping(result,TARGET_VA,8)==segment,'ELF mapping changed')
    manifest=dict(tool='patch_raw_enumeration_limit.py',source=dict(size=len(original),sha256=sha(original)),
        candidate=dict(size=len(result),sha256=sha(result),hardware_validated=False,deployed=False),
        instruction=dict(function='StaticCaps::InitCaps / inlined InitializeScalerStaticCaps ordinary RAW loop',
            virtual_address=hex(TARGET_VA),file_offset=hex(offset),old_word=hex(old),new_word=hex(new),
            old_bytes=struct.pack('<I',old).hex(),new_bytes=struct.pack('<I',new).hex(),
            old_assembly='cmp w8, #60',new_assembly='cmp w8, #120',old_fields=decode_cmp(old),new_fields=decode_cmp(new),
            changed_encoding_field='imm12 bits10..21 only',formula='0x71000000 | (imm12 <<10) | (Rn8 <<5) | Rd31'),
        pt_load_mapping={key:hex(value) if key not in ('index','flags','type') else value for key,value in segment.items()},
        unchanged_branch=dict(virtual_address=hex(TARGET_VA+4),word=hex(branch),assembly='b.gt 0x51cfcc',target=hex(branch_target)),
        byte_differences=differences,
        verification=dict(allowed_field_start=hex(offset),allowed_field_bytes=4,actual_changed_bytes=len(changed),
            all_other_bytes_identical=True,elf_headers_and_tables_unchanged=True,branch_unchanged=True,
            cfi_ubsan_and_other_security_logic_unchanged=True,source_sha256_checked=True),
        semantics='This ordinary RAW enumeration loop accepts an existing integer-mode maxFPS <=120 instead of <=60; all other filters and actual sensor/CSI timing constraints remain',
        rollback=dict(source_sha256=SOURCE_SHA256,method='Use the preserved original source core; this tool does not deploy or rollback device files'),
        build_id_note='GNU BuildId and all ELF notes remain byte-identical to original; distinguish patched core by SHA256, not retained BuildId',
        limits=['Does not create a sensor mode or prove80/120fps hardware support',
            'Does not modify mode bin, PLL/MIPI/register timing, CFI, UBSAN, license/auth checks, CRC validation or other logic',
            'No device access; parent owns runtime validation and original-core plus60-profile recovery'],
        operations=dict(adb=False,device_writes=False))
    return result,manifest

def disassemble(tool,path):
    run=subprocess.run([str(tool),'-d','--no-show-raw-insn',f'--start-address={TARGET_VA-0x14:#x}',f'--stop-address={TARGET_VA+0x18:#x}',str(path)],capture_output=True,text=True)
    require(run.returncode==0,'Disassembly failed: '+run.stderr)
    return run.stdout

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,default=DEFAULT_INPUT);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--llvm-bin',type=Path,default=Path(DEFAULT_LLVM));args=ap.parse_args()
    source=args.input.resolve();output=args.output.resolve();manifest_path=Path(str(output)+'.manifest.json')
    before_path=Path(str(output)+'.before.asm.txt');after_path=Path(str(output)+'.after.asm.txt')
    created=[]
    try:
        require(os.path.normcase(str(source))!=os.path.normcase(str(output)),'In-place output prohibited')
        require(output.parent.is_dir(),'Output directory must already exist')
        require(all(not p.exists() for p in [output,manifest_path,before_path,after_path]),'Output or sidecar exists; refusing overwrite')
        objdump=args.llvm_bin/'llvm-objdump.exe';require(objdump.is_file(),'LLVM objdump is required for review verification')
        candidate,manifest=patch_bytes(source.read_bytes())
        before=disassemble(objdump,source)
        require('cmp\tw8, #0x3c' in before and 'b.gt\t0x51cfcc' in before,'Original disassembly verification failed')
        with output.open('xb') as f:f.write(candidate)
        created.append((output,candidate))
        after=disassemble(objdump,output)
        require('cmp\tw8, #0x78' in after and 'b.gt\t0x51cfcc' in after,'Candidate disassembly verification failed')
        manifest['source']['path']=str(source);manifest['candidate']['path']=str(output)
        manifest['disassembly']=dict(before=str(before_path),after=str(after_path),verified=True)
        for path,data in [(before_path,before.encode()),(after_path,after.encode()),(manifest_path,(json.dumps(manifest,indent=2)+'\n').encode())]:
            with path.open('xb') as f:f.write(data)
            created.append((path,data))
        print(json.dumps(dict(output=str(output),manifest=str(manifest_path),sha256=sha(candidate),changed_bytes=2,hardware_validated=False)))
        return 0
    except (OSError,ValueError,struct.error) as exc:
        # Remove only files this invocation exclusively created and whose content
        # still equals its own payload; never touch a preexisting reviewed file.
        for path,data in reversed(created):
            if path.is_file() and path.read_bytes()==data:path.unlink()
        print('ERROR: '+str(exc),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
