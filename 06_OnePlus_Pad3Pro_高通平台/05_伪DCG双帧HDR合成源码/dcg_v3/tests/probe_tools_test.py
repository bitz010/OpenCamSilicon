"""Synthetic unit fixtures for evidence validators; not capture or device evidence."""
import pathlib,subprocess,sys,tempfile,unittest
HERE=pathlib.Path(__file__).parent
class ProbeToolsTests(unittest.TestCase):
 def test_cadence_precedes_pass_and_rejects_mismatch(self):
  with tempfile.TemporaryDirectory() as temp:
   path=pathlib.Path(temp)/'capture.txt'
   path.write_text('IMAGE index=0 ts=1000000000\nRESULT frame=1 ts=1000000000 iso=1600 exposure_ns=8333333 duration_ns=33333333\nIMAGE index=1 ts=1033333333\nRESULT frame=2 ts=1033333333 iso=1600 exposure_ns=8333333 duration_ns=33333333\nFINAL failures=0 reason=target reached\n')
   def run(*args):return subprocess.run([sys.executable,str(HERE/'validate_probe.py'),str(path),'--frames','2',*args],capture_output=True,text=True)
   result=run('--expected-fps','30');self.assertEqual(result.returncode,0,result.stderr);self.assertIn('Camera2 result/image cadence=',result.stdout);self.assertLess(result.stdout.index('cadence='),result.stdout.index('PASS'))
   for target in ['24','0','nan','inf','-2']:
    result=run('--expected-fps',target);self.assertNotEqual(result.returncode,0);self.assertNotIn('PASS',result.stdout)
 def test_explicit_high_exposure_joins_actual_hal(self):
  with tempfile.TemporaryDirectory() as temp:
   path=pathlib.Path(temp);(path/'capture.txt').write_text('IMAGE index=0 ts=1033333333 arrival_ns=1050000000\nRESULT frame=9 ts=1033333333\n')
   (path/'hal.txt').write_text('async pair external=9 low_frame=20 low_iso=500 low_ns=1000000 low_ts=1000000000 high_frame=21 high_iso=1600 high_ns=8333333 high_ts=1033333333 gpu_ms=2.5\n')
   args=[sys.executable,str(HERE/'validate_hal_pairs.py'),str(path),'--frames','1','--iso-low','500','--expected-high-exposure-ns','8333333']
   result=subprocess.run(args,capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
   (path/'hal.txt').write_text('');result=subprocess.run(args,capture_output=True,text=True);self.assertNotEqual(result.returncode,0);self.assertNotIn('PASS',result.stdout)
if __name__=='__main__':unittest.main()
