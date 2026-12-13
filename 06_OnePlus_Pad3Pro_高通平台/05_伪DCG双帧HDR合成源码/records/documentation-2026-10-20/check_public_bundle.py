import datetime,hashlib,json,pathlib,re,subprocess,sys,zipfile
root=pathlib.Path(r'<PROJECT_ROOT>').resolve()
archive=root/'dist/Simulated_DCG_Source_Learning_PREPARATION_2026-10-20.zip'
target=(root/'dist'/('learning-public-check-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))).resolve()
if target.exists() or not target.is_relative_to(root/'dist'):raise RuntimeError('Invalid/new extraction path required')
with zipfile.ZipFile(archive) as z:
 for name in z.namelist():
  resolved=(target/name).resolve()
  if not resolved.is_relative_to(target):raise RuntimeError('Unsafe path')
 z.extractall(target)
result=subprocess.run([sys.executable,str(target/'tools/validate_learning_docs.py'),'--public'],capture_output=True,text=True,encoding='utf-8')
record={'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'public_extraction':str(target.relative_to(root)),'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'scope':'isolated extraction, no raw private/vendor evidence present'}
(root/'records/documentation-2026-10-20/public-extraction-check.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record,ensure_ascii=False))
sys.exit(result.returncode)
