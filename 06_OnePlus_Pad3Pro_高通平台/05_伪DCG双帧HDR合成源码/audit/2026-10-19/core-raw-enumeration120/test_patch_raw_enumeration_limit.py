"""Offline acceptance/refusal tests for the single RAW enumeration cmp field."""
from pathlib import Path
import hashlib,json,os,struct,subprocess,sys,tempfile,unittest
HERE=Path(__file__).resolve().parent
TOOL=HERE/'patch_raw_enumeration_limit.py'
SOURCE=HERE.parent/'camx-upstream/camera.qcom.core.so'
SOURCE_HASH='0c0d052cff6d3f52bf1567ede66f67c14e91de5d37c028080150a854cdac2f35'
LLVM=os.environ.get('LLVM_BIN', '<LLVM_BIN>')

def source_mapping(data,va):
    phoff=struct.unpack_from('<Q',data,0x20)[0];ent,num=struct.unpack_from('<HH',data,0x36)
    hits=[]
    for i in range(num):
        t,flags,off,vaddr,_,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',data,phoff+i*ent)
        if t==1 and vaddr<=va and va+4<=vaddr+filesz:hits.append((off+va-vaddr,flags))
    assert len(hits)==1 and hits[0][1]==5
    return hits[0][0]

class CorePatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=SOURCE.read_bytes()
        assert hashlib.sha256(cls.original).hexdigest()==SOURCE_HASH
        cls.offset=source_mapping(cls.original,0x51c644)
        assert cls.original[cls.offset:cls.offset+4]==bytes.fromhex('1ff10071')
    def invoke(self,*args):return subprocess.run([sys.executable,str(TOOL),'--llvm-bin',LLVM,*map(str,args)],capture_output=True,text=True)
    def test_single_instruction_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'camera.qcom.core.so'
            run=self.invoke('--input',SOURCE,'--output',out)
            self.assertEqual(run.returncode,0,run.stderr)
            actual=out.read_bytes();self.assertEqual(len(actual),len(self.original))
            self.assertEqual(actual[self.offset:self.offset+4],bytes.fromhex('1fe10171'))
            changed={i for i,(a,b) in enumerate(zip(self.original,actual)) if a!=b}
            self.assertEqual(changed,{self.offset+1,self.offset+2})
            self.assertEqual(actual[self.offset+4:self.offset+8],self.original[self.offset+4:self.offset+8])
            self.assertEqual(source_mapping(actual,0x51c644),self.offset)
            manifest=json.loads(Path(str(out)+'.manifest.json').read_text())
            self.assertEqual(manifest['source']['sha256'],SOURCE_HASH)
            self.assertEqual(manifest['instruction']['old_word'],'0x7100f11f')
            self.assertEqual(manifest['instruction']['new_word'],'0x7101e11f')
            self.assertTrue(manifest['verification']['all_other_bytes_identical'])
            self.assertIn('cmp\tw8, #0x3c',Path(str(out)+'.before.asm.txt').read_text())
            self.assertIn('cmp\tw8, #0x78',Path(str(out)+'.after.asm.txt').read_text())
            self.assertIn('b.gt\t0x51cfcc',Path(str(out)+'.after.asm.txt').read_text())
    def test_wrong_source_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'input.so';out=Path(tmp)/'output.so';b=bytearray(self.original);b[-1]^=1;src.write_bytes(b)
            run=self.invoke('--input',src,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertFalse(out.exists());self.assertIn('SHA256',run.stderr)
    def test_inplace_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'source.so';src.write_bytes(self.original);run=self.invoke('--input',src,'--output',src)
            self.assertNotEqual(run.returncode,0);self.assertEqual(src.read_bytes(),self.original)
    def test_existing_output_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'output.so';out.write_bytes(b'reviewed');run=self.invoke('--input',SOURCE,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertEqual(out.read_bytes(),b'reviewed')
    def test_existing_sidecar_causes_no_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'output.so';Path(str(out)+'.manifest.json').write_text('reviewed')
            run=self.invoke('--input',SOURCE,'--output',out)
            self.assertNotEqual(run.returncode,0);self.assertFalse(out.exists())
    def test_llvm_assembler_independent_encoding(self):
        b=(HERE/'encoding-crosscheck.o').read_bytes();shoff=struct.unpack_from('<Q',b,0x28)[0];ent,num,si=struct.unpack_from('<HHH',b,0x3a)
        sh=[struct.unpack_from('<IIQQQQIIQQ',b,shoff+ent*i) for i in range(num)];ss=sh[si];sn=b[ss[4]:ss[4]+ss[5]]
        texts=[s for s in sh if sn[s[0]:sn.index(b'\0',s[0])]==b'.text'];self.assertEqual(len(texts),1)
        section=texts[0];self.assertEqual(b[section[4]:section[4]+section[5]],bytes.fromhex('1ff100711fe10171'))

if __name__=='__main__':unittest.main(verbosity=2)
