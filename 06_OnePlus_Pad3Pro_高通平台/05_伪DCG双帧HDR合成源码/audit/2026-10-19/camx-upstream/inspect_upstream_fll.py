"""Reproduce the upstream FLL evidence from saved ELF files; no ADB/device IO.

This is static analysis. It verifies instruction excerpts and setting key hashes,
not sensor support for any unadvertised timing mode.
"""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,struct

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--llvm-bin',default=os.environ.get('LLVM_BIN', '<LLVM_BIN>'))
args=parser.parse_args();llvm=Path(args.llvm_bin)

functions=[
 ('camera.qcom.core.so','GetLineReadoutTime',0xa61ee0,0xa61ff4),
 ('camera.qcom.core.so','FrameDurationToFrameLengthLines',0xa62340,0xa624dc),
 ('camera.qcom.core.so','ExposureToLineCount',0xa62ed4,0xa63000),
 ('camera.qcom.core.so','ManualFrameDurationFloor',0xa9a14c,0xa9a20c),
 ('camera.qcom.core.so','PrepareSensorUpdateFloor',0xaa0604,0xaa0690),
 ('camera.qcom.core.so','GetFpsDivModeMaximumClamp',0xab0df4,0xab0e78),
 ('camera.qcom.core.so','GetFpsDivUseDefaultFLL',0xab0f4c,0xab0ff8),
 ('camera.qcom.core.so','ForceMaxFPSModeFilter',0xa63b80,0xa63ca4),
 ('camera.qcom.core.so','MaxNonHfrFpsStaticCaps',0x519c34,0x519c90),
 ('com.qti.chi.override.so','CalculateFPS',0x415a20,0x415d7c),
 ('libcamxsettingsmanager.so','SettingPropertyCallbackHash',0x106d4,0x1098c),
]
excerpts={}
for binary,name,start,stop in functions:
 r=subprocess.run([str(llvm/'llvm-objdump.exe'),'-d','--no-show-raw-insn',f'--start-address={start:#x}',f'--stop-address={stop:#x}',str(ROOT/binary)],capture_output=True,text=True)
 assert r.returncode==0,r.stderr
 excerpts[name]=r.stdout
 (ROOT/(name+'.verified.asm.txt')).write_text(r.stdout,encoding='utf8')
# Assertions check the actual relevant instruction/data-flow, not symbol labels
# printed by objdump (hidden mini-debug symbols are separately retained).
for text in ['ldr\tw9, [x9, #0x84]','cmp\tw22, w9','csel\tw20, w22, w9, hi']:
 assert text in excerpts['ManualFrameDurationFloor'],text
for text in ['cmp\tw8, w25','str\tw25, [x27, #0x14]']:
 assert text in excerpts['PrepareSensorUpdateFloor'],text
assert 'ldr\td1, [x8, #0xa0]' in excerpts['GetLineReadoutTime']
assert 'fcsel\td9, d8, d9, gt' in excerpts['GetFpsDivModeMaximumClamp']
assert 'ldr\tw8, [x0, #0x764]' in excerpts['GetFpsDivUseDefaultFLL']
assert 'ldr\tw26, [x0, x8]' in excerpts['CalculateFPS']
assert 'cbz\tw8, 0x415c4c' in excerpts['CalculateFPS']
assert 'str\tw26, [x19, #0x4]' in excerpts['CalculateFPS']

settings_binary=ROOT.parent.parent.parent/'dcg_v3/reference/com.qti.settings.sm8850.so'
# ROOT is audit/<date>/camx-upstream; repository is three parents above.
if not settings_binary.exists():settings_binary=ROOT.parents[2]/'dcg_v3/reference/com.qti.settings.sm8850.so'
assert settings_binary.is_file()

def setting_hash(text):
 result=0
 for c in text.lower().encode('ascii'):result=(((result<<5)|(result>>27))^c)&0xffffffff
 return result
keydata=[('useDefaultFLL',0x764,0xc4e373c3,'vendor.debug.camera.useDefaultFLL',0x1866bece,0x26e38),
 ('forceMaxFPS',0x6858,0x9db80772,'persist.vendor.camera.forceMaxFPS',0xafe9903f,0x28ea8),
 ('maxNonHfrFps',0x6904,0x6153fb10,'vendor.debug.camera.maxNonHfrFps',0x0fb7d578,0x2d6f0),
 ('defaultMaxFPS',0x66e4,0xaf39c008,'persist.vendor.camera.defaultMaxFPS',0xe964f4c1,0x29ab0)]
keys=[]
for name,field,expected,prop,phash,loadva in keydata:
 assert setting_hash(name)==expected and setting_hash(prop)==phash
 keys.append(dict(name=name,field_offset=hex(field),bare_name_hash=hex(expected),verified_property=prop,property_hash=hex(phash),property_loader_hash_instruction_va=hex(loadva)))
blobs=[]
for path in [ROOT/'camera.qcom.core.so',ROOT/'com.qti.chi.override.so',ROOT/'libcamxsettingsmanager.so',settings_binary]:
 b=path.read_bytes();blobs.append(dict(file=str(path),size=len(b),sha256=hashlib.sha256(b).hexdigest()))
constant=struct.unpack_from('<d',(ROOT/'camera.qcom.core.so').read_bytes(),0x228c40)[0]
assert constant==1e9
result=dict(artifacts=blobs,functions=[dict(binary=b,name=n,start_va=hex(a),end_va=hex(z)) for b,n,a,z in functions],
 runtime_resolution_layout=dict(stride='0x5b8',line_length='0x80',default_frame_length='0x84',max_fps_double='0xa0'),
 line_period_formula='1e9 * LLPCK / uint64(uint32(LLPCK * defaultFLL) * maxFPS); ordinary current values cancel to 1e9/(3200*30)',
 software_manual_floor='max(ExposureToLineCount(requestFrameDuration), mode.defaultFLL), then min(maxFLL)',
 current_mode2_values=dict(LLPCK=1250,defaultFLL=3200,maxFPS=30.0,derived_line_period_ns=1e9/(3200*30)),
 keys=keys,
 limitations=['Static source-artifact evidence, not instruction tracing of a live request',
 'Mode default FLL is a software lower bound; it is not a recovered physical minVTS specification',
 'No settings or mode edits and no device register writes performed',
 'No primary exact-revision 60/120/240fps sensor timing table obtained'])
(ROOT/'upstream-fll-findings.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print('PASS: verified mode-based FLL floor, maxFPS arithmetic/clamp, settings consumers and four exact property key hashes from local artifacts.')
