"""Verify saved-ELF evidence for the ordinary RAW >60fps enumeration gate.
No ADB, device IO, binary patching, property setting or camera startup.
"""
from pathlib import Path
import argparse,subprocess,hashlib,json,os
ROOT=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--llvm-bin',default=os.environ.get('LLVM_BIN', '<LLVM_BIN>'));args=ap.parse_args()
llvm=Path(args.llvm_bin)
settings=ROOT.parents[2]/'dcg_v3/reference/com.qti.settings.sm8850.so'
assert settings.is_file()
core=ROOT/'camera.qcom.core.so';manager=ROOT/'libcamxsettingsmanager.so'
assert hashlib.sha256(core.read_bytes()).hexdigest()=='0c0d052cff6d3f52bf1567ede66f67c14e91de5d37c028080150a854cdac2f35'
scopes=[('raw_fixed60',core,0x51c630,0x51c65c),('raw_mode_next',core,0x51cfcc,0x51d0e4),
 ('raw_formats',core,0x51c8b0,0x51cae8),('mode_to_caps_maxfps',core,0xa63fd0,0xa64004),
 ('store_initial_properties',manager,0xe904,0xe92c),('manager_initial_flag',manager,0x12844,0x12878),
 ('manager_refresh_flag',manager,0x12f48,0x12f90),('setting_guard',settings,0x2d630,0x2d6f8),
 ('manager_get_static_settings',manager,0x12ef8,0x12f04)]
texts={}
for name,path,start,stop in scopes:
 r=subprocess.run([str(llvm/'llvm-objdump.exe'),'-d','--no-show-raw-insn',f'--start-address={start:#x}',f'--stop-address={stop:#x}',str(path)],capture_output=True,text=True)
 assert r.returncode==0,r.stderr
 texts[name]=r.stdout;(ROOT/(name+'.enumeration.verified.asm.txt')).write_text(r.stdout,encoding='utf8')
for expected in ['ldr\td0, [x10, #0x10]','fcvtzs\tw8, d0','cmp\tw8, #0x3c','b.gt\t0x51cfcc']:
 assert expected in texts['raw_fixed60'],expected
assert 'ldr\td0, [x8, #0xa0]' in texts['mode_to_caps_maxfps']
assert 'str\td0, [x26, #0x10]' in texts['mode_to_caps_maxfps']
assert 'mov\tx9, #0x7100000000' in texts['raw_formats']
assert 'str\tw9, [x8, #0x203c]' in texts['raw_formats']
assert 'GetPropertyList' in texts['store_initial_properties']
assert 'mov\tw2, #0x1' in texts['manager_initial_flag']
assert 'mov\tw2, wzr' in texts['manager_refresh_flag']
assert 'cmp\tw21, #0x1' in texts['setting_guard'] and 'b.ne\t0x2d8b4' in texts['setting_guard']
assert 'movk\tw1, #0xfb7' in texts['setting_guard']
mask=0x7100000000;formats=[x for x in range(64) if mask>>x&1];assert formats==[32,36,37,38]
raw=core.read_bytes();off=0x4f60c;skiplog=raw[off:raw.index(b'\0',off)].decode();assert 'Skip HFR mode' in skiplog
rel=subprocess.run([str(llvm/'llvm-readelf.exe'),'-r','--wide',str(settings)],capture_output=True,text=True)
assert rel.returncode==0
line=next(l for l in rel.stdout.splitlines() if l.startswith('0000000000040048') and 'LoadOverrideProperties' in l)
(ROOT/'settings-vtable-slot.enumeration.verified.txt').write_text(line+'\n',encoding='utf8')
observations=[]
for folder in ['mode2-80fps-physical','mode2-80fps-filter120']:
 path=ROOT.parent/folder/'capture.txt';text=path.read_text(encoding='utf-8-sig')
 rawlines=[l for l in text.splitlines() if l.startswith('RAW_MODE')]
 assert not any('size=1920x1080' in l for l in rawlines)
 assert 'requested size unavailable: 1920x1080' in text and 'images=0 results=0' in text
 observations.append(dict(file=str(path),raw_modes=rawlines,stage='pre-session requested-size validation',sensor_hardware_timing_tested=False))
result=dict(core_sha256=hashlib.sha256(raw).hexdigest(),
 raw_gate=dict(function='StaticCaps::InitCaps with inlined InitializeScalerStaticCaps logging',fps_source='SensorModeCaps+0x10, populated from ResolutionData+0xa0',
  compare_va='0x51c644',branch_va='0x51c648',condition='signed int(maxFPS) > 60 => skip entire mode for ordinary RAW records',skip_target='0x51cfcc',skip_log=skiplog,
  raw_format_mask=hex(mask),raw_formats=formats,record_append_va='0x51c974..0x51c980',min_duration_append_va='0x51cabc..0x51cad8',reads_maxNonHfrFps=False),
 maxNonHfrFps=dict(field='+0x6904',separate_consumer='0x519c78..0x519c84',property='vendor.debug.camera.maxNonHfrFps',hash='0x0fb7d578',
  property_guard='Legacy LoadOverrideProperties third arg must equal1 at0x2d630/0x2d634',initial_manager_arg=1,refresh_manager_arg=0,
  initial_store_enumerates_properties=True,active_value_during_80fps_test=None,
  conclusion='RAW-size failure alone cannot establish whether property loaded; fixed60 gate remains even if its final field is120'),
 observations=observations,operations=dict(adb=False,device_writes=False,binary_edits=False))
(ROOT/'raw-enumeration-findings.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print('PASS: fixed RAW60 gate/data source/RAW formats and record append verified; property startup1 vs refresh0 verified; both80fps tests fail before sensor session; active property value remains unobserved.')
