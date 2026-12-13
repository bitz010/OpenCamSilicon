"""Build a fixed-source, mode2-only offline timing candidate plus valid CRC64.

No ADB, device access or CamX-code patching. The only semantic edits are mode2
inline defaultFLL and maxFPS. The parser-required trailing CRC64 is regenerated.
Hardware timing legality is deliberately not asserted by this tool.
"""
from pathlib import Path
from fractions import Fraction
import argparse,hashlib,json,os,struct,sys

EXPECTED_SHA256='a94533c4ebf7cf213c432520719e0437d1a93b65ff4e102aad63c3118cd077fc'
EXPECTED_SIZE=50444
SOURCE_PRODUCT=96000
SUPPORTED_FPS=(40,60,80,120)
REPO=Path(__file__).resolve().parents[3]
DEFAULT_SOURCE=REPO/'com.qti.sensormodule.icelandmain.bin'
CRC_POLY=0x42f0e1eba9ea3693
MASK64=(1<<64)-1

def sha(data):return hashlib.sha256(data).hexdigest()
def u32(data,offset):return struct.unpack_from('<I',data,offset)[0]
def f64(data,offset):return struct.unpack_from('<d',data,offset)[0]

# Exact algorithm recovered from ParserCRC64::GetCRC VA0x57f5dc. This right-shift
# table uses the polynomial as stored by this parser, plus a LE32 length suffix.
CRC_TABLE=[]
for index in range(256):
    value=index
    for _ in range(8):value=(value>>1)^CRC_POLY if value&1 else value>>1
    CRC_TABLE.append(value)
assert CRC_TABLE[1]==0x3c3b78e888d80fe1

def crc64_payload(payload):
    value=MASK64
    for byte in payload+struct.pack('<I',len(payload)):
        value=CRC_TABLE[(value^byte)&255]^(value>>8)
    return value^MASK64

def require(condition,message):
    if not condition:raise ValueError(message)

class Container:
    def __init__(self,data):
        self.data=data
        require(len(data)==EXPECTED_SIZE,'Unexpected container length')
        require(data.startswith(b'QTI Chromatix Header'),'Unexpected container header')
        self.payload_end=u32(data,0x1c)
        require(self.payload_end==len(data)-8==0xc504,'Unexpected CRC/footer boundary')
        require(crc64_payload(data[:-8])==struct.unpack_from('<Q',data,self.payload_end)[0],'CRC64 mismatch')
        records=[struct.unpack_from('<III',data,0x9c+12*i) for i in range(u32(data,0x98))]
        index=next(x for x in records if x[0]==3);section=next(x for x in records if x[0]==1)
        self.index_base,self.index_size=index[1:];self.data_base,self.data_size=section[1:]
        require((self.index_base,self.index_size,self.data_base,self.data_size)==(0x1b8,22404,0x5974,27536),'Unexpected section layout')
        self.mode_start,mode_size,canonical=self.pointer(33)
        require((self.mode_start,mode_size,canonical)==(0x6dde,1840,33),'Unexpected mode array')
        self.mode_roots=[self.mode_start+460*n for n in range(4)]
        for n,root in enumerate(self.mode_roots):
            require(u32(data,root)==456,'Unexpected descriptor length')
            stream,_,_=self.pointer(u32(data,root+44))
            expected=[(4160,3120,10),(2104,1560,10),(1920,1080,10),(4160,2336,10)][n]
            require(struct.unpack_from('<III',data,stream+25)==expected,'Unexpected mode/output selection')
    def pointer(self,index):
        require(0<=index<self.index_size//12,'Invalid reference index')
        offset,length,canonical=struct.unpack_from('<III',self.data,self.index_base+12*index)
        require(offset+length<=self.data_size,'Reference outside data section')
        return self.data_base+offset,length,canonical
    def covering_refs(self,offset,length):
        owners=[]
        for index in range(self.index_size//12):
            start,size,alias=self.pointer(index)
            if size and start<offset+length and offset<start+size:
                owners.append(dict(reference=index,start=hex(start),length=size,canonical=alias))
        return owners
    def register_ranges(self):
        result=[]
        for mode,root in enumerate(self.mode_roots):
            count,reference=struct.unpack_from('<II',self.data,root+156)
            start,size,_=self.pointer(reference)
            require(size==count*60,'Unexpected register-array stride')
            result.append(dict(name=f'mode{mode}_static_registers',start=start,length=size,reference=reference))
        start,size,_=self.pointer(767)
        require(size==165*60,'Unexpected init register array')
        result.append(dict(name='initialization_registers',start=start,length=size,reference=767))
        return result

def patch_source(original,fps):
    require(fps in SUPPORTED_FPS,'Only explicitly reviewed offline candidates 40, 60, 80 and 120 are supported')
    require(sha(original)==EXPECTED_SHA256,'Source SHA256 mismatch; refusing unreviewed firmware')
    source=Container(original)
    for root in source.mode_roots:
        require(u32(original,root+64)==1250 and u32(original,root+68)==3200 and f64(original,root+92)==30.0,'Unexpected original timing values')
    root=source.mode_roots[2];fll_offset=root+68;fps_offset=root+92
    require((fll_offset,fps_offset)==(0x71ba,0x71d2),'Unexpected mode2 timing offsets')
    ownership={}
    for name,offset,size in [('defaultFLL',fll_offset,4),('maxFPS',fps_offset,8)]:
        owners=source.covering_refs(offset,size)
        require([x['reference'] for x in owners]==[33],f'{name} has unexpected shared/aliased ownership; no generic relocation permitted')
        require(root<=offset and offset+size<=root+460,'Timing field outside mode2')
        ownership[name]=dict(storage='inline scalar in mode2 descriptor',covering_refs=owners,cloning_required=False)
    require(SOURCE_PRODUCT%fps==0,'FLL*fps would not remain exactly constant')
    new_fll=SOURCE_PRODUCT//fps
    result=bytearray(original)
    struct.pack_into('<I',result,fll_offset,new_fll)
    struct.pack_into('<d',result,fps_offset,float(fps))
    # Regenerate the existing integrity field; no CRC checker or code is changed.
    struct.pack_into('<Q',result,source.payload_end,crc64_payload(result[:source.payload_end]))
    result=bytes(result);candidate=Container(result)
    semantic_ranges=[(fll_offset,4),(fps_offset,8)]
    semantic_allowed={i for off,size in semantic_ranges for i in range(off,off+size)}
    checksum_allowed=set(range(source.payload_end,len(original)))
    differences=[dict(offset=hex(i),old=f'0x{a:02x}',new=f'0x{b:02x}') for i,(a,b) in enumerate(zip(original,result)) if a!=b]
    changed={int(x['offset'],16) for x in differences}
    require(changed<=semantic_allowed|checksum_allowed,'Unexpected byte changed')
    require(len(changed&semantic_allowed)==3,'Unexpected timing-field byte diff')
    require(result[:root]==original[:root] and result[root+460:source.payload_end]==original[root+460:source.payload_end],'Bytes outside mode2 payload changed')
    unchanged=[]
    for mode in (0,1,3):
        start=source.mode_roots[mode]
        require(result[start:start+460]==original[start:start+460],f'Mode{mode} changed')
        unchanged.append(mode)
    register_checks=[]
    for region in source.register_ranges():
        start,size=region['start'],region['length']
        require(result[start:start+size]==original[start:start+size],region['name']+' changed')
        register_checks.append({**region,'start':hex(start),'sha256':sha(original[start:start+size]),'unchanged':True})
    require(result[:source.mode_start]==original[:source.mode_start],'Header/reference table changed')
    require(result[0x750e:source.payload_end]==original[0x750e:source.payload_end],'Dimensions/register payload or shared value pools changed')
    old_period=Fraction(10**9,3200*30);new_period=Fraction(10**9,new_fll*fps)
    require(old_period==new_period,'Derived line period changed')
    edits=[dict(field='mode2.defaultFLL',offset=hex(fll_offset),format='<I',old_value=3200,new_value=new_fll,
                old_hex=original[fll_offset:fll_offset+4].hex(),new_hex=result[fll_offset:fll_offset+4].hex()),
           dict(field='mode2.maxFPS',offset=hex(fps_offset),format='<d',old_value=30.0,new_value=float(fps),
                old_hex=original[fps_offset:fps_offset+8].hex(),new_hex=result[fps_offset:fps_offset+8].hex()),
           dict(field='container.CRC64',offset=hex(source.payload_end),format='<Q',
                old_value=hex(struct.unpack_from('<Q',original,source.payload_end)[0]),new_value=hex(struct.unpack_from('<Q',result,source.payload_end)[0]),
                old_hex=original[-8:].hex(),new_hex=result[-8:].hex(),reason='Required ordinary container integrity update')]
    manifest=dict(tool='patch_mode2_timing.py',source=dict(size=len(original),sha256=sha(original)),
        candidate=dict(size=len(result),sha256=sha(result),hardware_validated=False),
        target=dict(mode_index=2,descriptor_offset=hex(root),output=[1920,1080],frame_length_lines=new_fll,max_fps=fps,
                    fll_times_fps=new_fll*fps,line_length_pixel=1250,output_pixel_clock=529920000),
        edits=edits,byte_differences=differences,ownership=ownership,
        checksum=dict(footer_offset=hex(source.payload_end),payload_bytes=source.payload_end,polynomial=hex(CRC_POLY),
                      update='right-shift lookup with init/final all-ones; append LE32 payload length before final xor',valid=True),
        verification=dict(unchanged_modes=unchanged,reference_table_unchanged=True,dimensions_and_shared_value_pools_unchanged=True,
            all_static_register_arrays_unchanged=True,register_regions=register_checks,line_period_fraction_unchanged=True,
            line_period_ns_fraction=f'{old_period.numerator}/{old_period.denominator}',line_period_ns=float(old_period),
            derived_clock_hz=1250*new_fll*fps,semantic_changed_bytes=len(changed&semantic_allowed),
            checksum_changed_bytes=len(changed&checksum_allowed),total_changed_bytes=len(changed),
            raw_byte_diff_allowlist='Only mode2 defaultFLL/maxFPS byte ranges plus mandatory CRC64 footer'),
        preserved_fields=dict(integer_30_at_0x71fe='preserved PHY settleTimeNs neighborhood; not patched as FPS',
            minHBI_and_minVBI='unchanged 0 at 0x71be/0x71c2; not physical minimum-VTS specifications',
            mode_selection='mode index, stream geometry, capabilities and references unchanged'),
        runtime_boundary=['Common init still writes physical FLL 3200; mode2 static list still does not write 0x320c..0x320f',
            'Candidate relies on normal dynamic FillExposureSettings FLL generation before/while streaming; this has not been tested here',
            'No separate static mode2 FLL write was added because that would exceed the two semantic-field experiment',
            f'{fps}fps/FLL{new_fll} is an experimental timing candidate; full-height hardware readout and image quality are unvalidated'],
        geometry=dict(output_height=1080,binned_coordinate_extent_candidate=1088,
            fll_below_output_height=new_fll<1080,fll_below_binned_coordinate_extent=new_fll<1088,
            conditional_output_row_limit_fps=float(Fraction(SOURCE_PRODUCT,1080)),
            limitation='88.8889fps bound applies only if each output row requires one FLL timing slot; sensor counting units and overlap remain unverified'),
        operations=dict(adb=False,device_register_writes=False,camx_code_edits=False))
    return result,manifest

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,default=DEFAULT_SOURCE)
    ap.add_argument('--fps',type=int,choices=SUPPORTED_FPS,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();source=args.input.resolve();output=args.output.resolve();manifest_path=Path(str(output)+'.manifest.json')
    try:
        require(os.path.normcase(str(source))!=os.path.normcase(str(output)),'In-place output is prohibited')
        require(output.parent.is_dir(),'Output parent directory must already exist')
        require(not output.exists() and not manifest_path.exists(),'Output or manifest already exists; refusing overwrite')
        candidate,manifest=patch_source(source.read_bytes(),args.fps)
        manifest['source']['path']=str(source);manifest['candidate']['path']=str(output)
        encoded=(json.dumps(manifest,indent=2)+'\n').encode('utf8')
        # Both paths are checked before creation. Exclusive creation prevents races
        # from silently overwriting an existing reviewed artifact.
        with output.open('xb') as f:f.write(candidate)
        try:
            with manifest_path.open('xb') as f:f.write(encoded)
        except OSError:
            if output.is_file() and sha(output.read_bytes())==sha(candidate):output.unlink()
            raise
        print(json.dumps(dict(output=str(output),manifest=str(manifest_path),fps=args.fps,fll=manifest['target']['frame_length_lines'],sha256=sha(candidate),hardware_validated=False)))
        return 0
    except (OSError,ValueError,StopIteration,struct.error) as exc:
        print('ERROR: '+str(exc),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
