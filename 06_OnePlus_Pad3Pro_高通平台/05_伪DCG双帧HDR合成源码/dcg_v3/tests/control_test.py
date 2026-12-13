#!/usr/bin/env python3
import json, os, pathlib, subprocess, tempfile, unittest
MODULE=pathlib.Path(__file__).resolve().parents[1]/'module'
class ControlTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=pathlib.Path(self.tmp.name)
  self.env={**os.environ,'DCG_ROOT':str(self.root)}
 def tearDown(self): self.tmp.cleanup()
 def runctl(self,*args): return subprocess.run(['sh',str(MODULE/'control.sh'),*args],env=self.env,text=True,capture_output=True)
 def test_modes_atomic_patch(self):
  p=self.runctl('set','1','3','200','800','manual','8333333');self.assertEqual(p.returncode,0,p.stderr)
  expected=dict(enabled=1,ratio=3,iso_low=200,iso_high=800,exposure_mode='manual',exposure_high_ns=8333333)
  self.assertEqual(json.loads(p.stdout)['config'],expected)
  p=self.runctl('ratio','2');expected['ratio']=2;self.assertEqual(json.loads(p.stdout)['config'],expected)
  p=self.runctl('mode','max');expected['exposure_mode']='max';self.assertEqual(json.loads(p.stdout)['config'],expected)
  p=self.runctl('mode','manual','1000000000');expected.update(exposure_mode='manual',exposure_high_ns=1000000000);self.assertEqual(json.loads(p.stdout)['config'],expected)
  for args in [('mode','bad'),('mode','manual','0'),('mode','max','01'),('mode','manual','1000000001')]:self.assertNotEqual(self.runctl(*args).returncode,0)
  self.assertEqual(json.loads(self.runctl('status').stdout)['config'],expected)
 def test_defaults_offline(self):
  p=self.runctl('status'); self.assertEqual(p.returncode,0,p.stderr)
  d=json.loads(p.stdout); self.assertEqual(d['config']['enabled'],0); self.assertIsNone(d['native']); self.assertGreater(d['boottime_ms'],0); self.assertEqual(d['config']['iso_low'],0)
 def test_set_readback(self):
  p=self.runctl('set','1','10','100','1600'); self.assertEqual(p.returncode,0,p.stderr)
  self.assertEqual(json.loads(p.stdout)['config'],dict(enabled=1,ratio=10,iso_low=100,iso_high=1600,exposure_mode="ratio",exposure_high_ns=20833333))
  self.assertEqual((self.root/'data/vendor/camera/dcg/config').read_text(),'enabled=1\nratio=10\niso_low=100\niso_high=1600\nexposure_mode=ratio\nexposure_high_ns=20833333\n')
 def test_follow_app_iso_readback(self):
  p=self.runctl('set','1','4','0','1600'); self.assertEqual(p.returncode,0,p.stderr)
  self.assertEqual(json.loads(p.stdout)['config'],dict(enabled=1,ratio=4,iso_low=0,iso_high=1600,exposure_mode="ratio",exposure_high_ns=20833333))
  self.assertEqual((self.root/'data/vendor/camera/dcg/config').read_bytes(),b'enabled=1\nratio=4\niso_low=0\niso_high=1600\nexposure_mode=ratio\nexposure_high_ns=20833333\n')
  self.assertEqual(json.loads(self.runctl('status').stdout)['config']['iso_low'],0)
 def test_follow_sentinel_does_not_allow_other_low_iso_values(self):
  for value in ['1','99','1601','00','-0']:
   self.assertNotEqual(self.runctl('set','1','4',value,'1600').returncode,0,value)
  self.assertNotEqual(self.runctl('set','1','4','0','0').returncode,0)
 def test_decimal_ratios(self):
  for value in ['0.1','0.333333','1.0','10','10.000000']:
   p=self.runctl('set','1',value,'0','1600'); self.assertEqual(p.returncode,0,(value,p.stderr))
   self.assertAlmostEqual(json.loads(p.stdout)['config']['ratio'],float(value))
  before=(self.root/'data/vendor/camera/dcg/config').read_bytes()
  for value in ['0','0.099999','10.000001','11','30','1.1234567','10000000000','00.1','.1','1.','+1','-1','1e0','NaN','1;id']:
   self.assertNotEqual(self.runctl('set','1',value,'0','1600').returncode,0,value)
   self.assertEqual((self.root/'data/vendor/camera/dcg/config').read_bytes(),before)
 def test_ratio_only_keeps_latest_other_fields(self):
  self.assertEqual(self.runctl('set','1','4','0','1600').returncode,0)
  self.assertEqual(self.runctl('set','0','2','500','800').returncode,0)
  p=self.runctl('ratio','0.333333'); self.assertEqual(p.returncode,0,p.stderr)
  self.assertEqual(json.loads(p.stdout)['config'],dict(enabled=0,ratio=0.333333,iso_low=500,iso_high=800,exposure_mode="ratio",exposure_high_ns=20833333))
  lock=self.root/'data/adb/dcg/.lock'; lock.mkdir()
  before=(self.root/'data/vendor/camera/dcg/config').read_bytes()
  self.assertNotEqual(self.runctl('ratio','0.5').returncode,0)
  self.assertEqual((self.root/'data/vendor/camera/dcg/config').read_bytes(),before)
  lock.rmdir()
  for args in [(),('0',),('-2',),('1e0',),('1','2')]:
   self.assertNotEqual(self.runctl('ratio',*args).returncode,0,args)
 def test_ratio_reads_other_fields_only_after_acquiring_lock(self):
  self.assertEqual(self.runctl('set','1','4','0','1600').returncode,0)
  bindir=self.root/'bin'; bindir.mkdir()
  shim=bindir/'mkdir'
  shim.write_text('#!/bin/sh\n/bin/mkdir "$@" || exit $?\nif [ "$#" -eq 1 ] && [ "$1" = "$DCG_ROOT/data/adb/dcg/.lock" ]; then\n printf "enabled=0\\nratio=2\\niso_low=500\\niso_high=800\\n" > "$DCG_ROOT/data/vendor/camera/dcg/config"\n printf "enabled=0\\nratio=2\\niso_low=500\\niso_high=800\\n" > "$DCG_ROOT/data/adb/dcg/config"\nfi\n')
  shim.chmod(0o755); self.env['PATH']=str(bindir)+os.pathsep+self.env['PATH']
  p=self.runctl('ratio','0.5'); self.assertEqual(p.returncode,0,p.stderr)
  self.assertEqual(json.loads(p.stdout)['config'],dict(enabled=0,ratio=0.5,iso_low=500,iso_high=800,exposure_mode="ratio",exposure_high_ns=20833333))
 def test_mode_reads_latest_fields_after_lock(self):
  self.assertEqual(self.runctl('set','1','4','0','1600','ratio','20833333').returncode,0)
  bindir=self.root/'bin';bindir.mkdir();shim=bindir/'mkdir'
  shim.write_text('#!/bin/sh\n/bin/mkdir "$@" || exit $?\nif [ "$#" -eq 1 ] && [ "$1" = "$DCG_ROOT/data/adb/dcg/.lock" ]; then\n printf "enabled=0\\nratio=2\\niso_low=500\\niso_high=800\\nexposure_mode=manual\\nexposure_high_ns=1234567\\n" > "$DCG_ROOT/data/vendor/camera/dcg/config"\nfi\n')
  shim.chmod(0o755);self.env['PATH']=str(bindir)+os.pathsep+self.env['PATH']
  p=self.runctl('mode','max');self.assertEqual(p.returncode,0,p.stderr)
  self.assertEqual(json.loads(p.stdout)['config'],dict(enabled=0,ratio=2,iso_low=500,iso_high=800,exposure_mode='max',exposure_high_ns=1234567))
 def test_boot_restore_parser_accepts_legacy_and_six_keys(self):
  source=(MODULE/'post-fs-data.sh').read_text();program=source.split("args=$(awk -F= '\n",1)[1].split("' \"$cfg\")",1)[0]
  path=self.root/'restore.conf';legacy='enabled=1\nratio=2\niso_low=0\niso_high=1600\n'
  for text,expected in [(legacy,'1 2 0 1600 ratio 20833333'),(legacy+'exposure_mode=manual\nexposure_high_ns=8333333\n','1 2 0 1600 manual 8333333')]:
   path.write_text(text);p=subprocess.run(['awk','-F=',program,str(path)],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(p.stdout,expected)
  for extra in ['exposure_mode=max\n','exposure_mode=max\nexposure_high_ns=1\nexposure_mode=ratio\n']:
   path.write_text(legacy+extra);self.assertNotEqual(subprocess.run(['awk','-F=',program,str(path)],capture_output=True).returncode,0)
 def test_invalid_values_no_mutation(self):
  for args in [('2','4','100','800'),('1','0','100','800'),('1','31','100','800'),('1','4','99','800'),('1','4','100','1601'),('1','4e0','100','800'),('1','04','100','800'),('1','4;touch /tmp/dcg_bad','100','800'),('1','$(touch /tmp/dcg_bad)','100','800')]:
   p=self.runctl('set',*args); self.assertNotEqual(p.returncode,0,args)
  self.assertFalse((self.root/'data/vendor/camera/dcg/config').exists())
 def test_never_source_persisted_config(self):
  p=self.root/'data/adb/dcg'; p.mkdir(parents=True)
  marker=self.root/'EXECUTED'; (p/'config').write_text('enabled=0\nratio=$(touch '+str(marker)+')\niso_low=100\niso_high=800\n')
  self.assertNotEqual(self.runctl('status').returncode,0); self.assertFalse(marker.exists())
 def test_write_failure_is_failure(self):
  p=self.root/'data/vendor/camera'; p.mkdir(parents=True); (p/'dcg').write_text('blocked')
  self.assertNotEqual(self.runctl('set','1','4','100','800').returncode,0)
 def test_native_status_passes_through(self):
  p=self.root/'data/vendor/camera/dcg'; p.mkdir(parents=True); (p/'status.json').write_text('{"schema":1,"state":"bypass","error":"unsupported"}')
  self.assertEqual(json.loads(self.runctl('status').stdout)['native']['state'],'bypass')
if __name__=='__main__': unittest.main()
