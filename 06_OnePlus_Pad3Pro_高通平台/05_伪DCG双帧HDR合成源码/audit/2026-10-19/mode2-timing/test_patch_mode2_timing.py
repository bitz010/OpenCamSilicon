"""Offline acceptance/refusal tests; independent bitwise CRC checks container integrity."""
from pathlib import Path
import hashlib,struct,subprocess,sys,tempfile,unittest,json
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'com.qti.sensormodule.icelandmain.bin'
TOOL=HERE/'patch_mode2_timing.py'
EXPECTED='a94533c4ebf7cf213c432520719e0437d1a93b65ff4e102aad63c3118cd077fc'

def reference_crc(data):
    v=0xffffffffffffffff
    for byte in data+struct.pack('<I',len(data)):
        v^=byte
        for _ in range(8):v=(v>>1)^0x42f0e1eba9ea3693 if v&1 else v>>1
    return v^0xffffffffffffffff

class OfflinePatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=SOURCE.read_bytes()
        assert hashlib.sha256(cls.original).hexdigest()==EXPECTED
        assert reference_crc(cls.original[:-8])==struct.unpack_from('<Q',cls.original,len(cls.original)-8)[0]
    def invoke(self,*args):
        return subprocess.run([sys.executable,str(TOOL),*map(str,args)],capture_output=True,text=True)
    def test_four_reviewed_candidates_only_mode2_and_crc_change(self):
        for fps,fll in [(40,2400),(60,1600),(80,1200),(120,800)]:
            with self.subTest(fps=fps),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp)/'candidate.bin'
                run=self.invoke('--input',SOURCE,'--fps',fps,'--output',out)
                self.assertEqual(run.returncode,0,run.stderr)
                actual=out.read_bytes();self.assertEqual(len(actual),len(self.original))
                allowed=set(range(0x71ba,0x71be))|set(range(0x71d2,0x71da))|set(range(0xc504,0xc50c))
                changed={i for i,(a,b) in enumerate(zip(self.original,actual)) if a!=b}
                self.assertTrue(changed<=allowed)
                self.assertEqual(len(changed&set(range(0x7176,0x7342))),3)
                self.assertEqual(struct.unpack_from('<I',actual,0x71ba)[0],fll)
                self.assertEqual(struct.unpack_from('<d',actual,0x71d2)[0],fps)
                self.assertEqual(reference_crc(actual[:-8]),struct.unpack_from('<Q',actual,len(actual)-8)[0])
                for start in [0x6dde,0x6faa,0x7342]:self.assertEqual(actual[start:start+460],self.original[start:start+460])
                self.assertEqual(actual[:0x6dde],self.original[:0x6dde])
                self.assertEqual(actual[0x750e:0xc504],self.original[0x750e:0xc504])
                manifest=json.loads(Path(str(out)+'.manifest.json').read_text())
                self.assertEqual(manifest['target']['frame_length_lines']*manifest['target']['max_fps'],96000)
                self.assertTrue(manifest['verification']['all_static_register_arrays_unchanged'])
                self.assertTrue(manifest['verification']['line_period_fraction_unchanged'])
    def test_modified_source_rejected_even_with_valid_crc(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'input.bin';out=Path(tmp)/'output.bin'
            altered=bytearray(self.original);altered[0x71ba]^=1
            struct.pack_into('<Q',altered,len(altered)-8,reference_crc(altered[:-8]));src.write_bytes(altered)
            run=self.invoke('--input',src,'--fps',40,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertFalse(out.exists())
            self.assertIn('SHA256',run.stderr)
    def test_inplace_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'source.bin';src.write_bytes(self.original)
            run=self.invoke('--input',src,'--fps',40,'--output',src)
            self.assertNotEqual(run.returncode,0);self.assertEqual(src.read_bytes(),self.original)
    def test_existing_output_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'output.bin';out.write_bytes(b'existing')
            run=self.invoke('--input',SOURCE,'--fps',40,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertEqual(out.read_bytes(),b'existing')
    def test_existing_manifest_causes_no_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'output.bin';manifest=Path(str(out)+'.manifest.json');manifest.write_text('keep')
            run=self.invoke('--input',SOURCE,'--fps',40,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertFalse(out.exists());self.assertEqual(manifest.read_text(),'keep')
    def test_unreviewed_fps_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'output.bin';run=self.invoke('--input',SOURCE,'--fps',100,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertFalse(out.exists())

if __name__=='__main__':unittest.main(verbosity=2)
