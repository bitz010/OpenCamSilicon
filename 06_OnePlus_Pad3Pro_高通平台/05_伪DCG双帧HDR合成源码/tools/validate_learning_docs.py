#!/usr/bin/env python3
"""Check document traceability and preparation archive contents, without device I/O."""
import argparse,hashlib,json,pathlib,re,sys,zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1];DOC=ROOT/'docs/learning';GEN=DOC/'generated'
ap=argparse.ArgumentParser();ap.add_argument('--public',action='store_true');args=ap.parse_args()
errors=[];warnings=[];checks={};external=[]
indexed={json.loads(l)['path']:json.loads(l) for l in (GEN/'artifact-index.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()}
def reference_exists(ref):
 if (ROOT/ref).is_file():return True
 if args.public and ref in indexed and indexed[ref].get('sha256'):
  external.append(ref);return True
 return False
required=['README.md','01-scope-and-evidence.md','02-timeline-and-decisions.md','03-legacy-audit-and-recovery.md','04-hal-and-buffer-lifetime.md','05-timing-and-parameters.md','06-fusion-and-gpu.md','07-sensor-and-driver.md','08-controls-and-status.md','09-experiments-and-performance.md','10-reproduction-and-operations.md','11-video-scope-and-next-design.md','12-open-source-and-gaps.md','13-acceptance-and-next-steps.md','14-second-shutter-modes.md','parameters.md']
for name in required:
 if not (DOC/name).is_file():errors.append('Missing chapter '+name)
for p in DOC.rglob('*.md'):
 text=p.read_text(encoding='utf-8')
 if '\ufffd' in text:errors.append('Replacement encoding char '+str(p.relative_to(ROOT)))
 if len(re.findall(r'^~~~',text,re.M))%2:errors.append('Unbalanced code fence '+str(p.relative_to(ROOT)))
 for target in re.findall(r'\]\(([^)]+)\)',text):
  if re.match(r'https?://|#',target):continue
  path=(p.parent/target.split('#')[0]).resolve()
  if not path.exists():errors.append('Broken link '+str(p.relative_to(ROOT))+' -> '+target)
params=json.loads((GEN/'parameters.json').read_text(encoding='utf-8'));ids=set()
for row in params:
 if row['id'] in ids:errors.append('Duplicate parameter '+row['id'])
 ids.add(row['id'])
 for field in ['why','origin','unit','source','limits']:
  if not row.get(field):errors.append('Missing parameter '+field+' '+row['id'])
 for ref in [row['source']]+row['evidence']:
  if not reference_exists(ref):errors.append('Missing parameter reference '+row['id']+' '+ref)
checks['parameters']=len(params)
decisions=json.loads((GEN/'decisions.json').read_text(encoding='utf-8'))
for d in decisions:
 for f in ['trigger','action','why','result','when']:
  if not d.get(f):errors.append('Missing decision field '+d['id']+' '+f)
 for ref in d['evidence']:
  if not reference_exists(ref):errors.append('Missing decision reference '+d['id']+' '+ref)
 for ref in d['parameters']:
  if ref not in ids:errors.append('Unknown parameter ref '+d['id']+' '+ref)
checks['decisions']=len(decisions)
# Explicit critical-scope assertions prevent the two most consequential overclaims.
video=(DOC/'11-video-scope-and-next-design.md').read_text(encoding='utf-8')
for phrase in ['24fps或30fps','未实现','YUV预览','全尺寸RAW24']:
 if phrase not in video:errors.append('Missing video boundary '+phrase)
coverage=json.loads((GEN/'operation-coverage.json').read_text(encoding='utf-8'));checks['operation_snapshot']=coverage
if coverage.get('truncated_outputs',0):warnings.append('Historical tool outputs contain explicit truncations; no completeness guarantee.')
inv=[json.loads(l) for l in (GEN/'artifact-index.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
checks['indexed_artifacts']=len(inv);checks['inaccessible_entries']=sum(x.get('sha256') is None for x in inv)
if checks['inaccessible_entries']:warnings.append('Some original workspace reparse/inaccessible entries could not be hashed; retained in index.')
for p in (ROOT/'dist').glob('Simulated_DCG_Source_Learning_PREPARATION_*.zip'):
 with zipfile.ZipFile(p) as z:
  names=z.namelist();manifest=json.loads(z.read('SOURCE_MANIFEST.json'))
  for name in names:
   if pathlib.PurePosixPath(name).is_absolute() or '..' in pathlib.PurePosixPath(name).parts:errors.append('Unsafe archive path '+name)
   if re.search(r'\.(so|bin|apk|keystore|jks|pem|mcraw|raw16|png|jpg|jpeg)$',name,re.I):errors.append('Excluded payload in preparation '+name)
   if name.startswith(('records/','dcg_v3/build/')) or 'motioncam-package/' in name:errors.append('Private/proprietary content in preparation '+name)
  for m in manifest:
   data=z.read(m['path'])
   if len(data)!=m['bytes'] or hashlib.sha256(data).hexdigest()!=m['sha256']:errors.append('Archive digest mismatch '+m['path'])
  checks['archive_files']=len(names);checks['archive_manifest_files']=len(manifest)
checks['public_mode']=args.public;checks['external_references']=sorted(set(external))
if external:warnings.append('Public preparation intentionally omits raw/private/vendor evidence; external references checked by the indexed SHA identity only, not by local bytes.')
checks['errors']=errors;checks['warnings']=warnings;checks['result']='PASS' if not errors else 'FAIL'
(GEN/'validation-report.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'result':checks['result'],'parameters':len(params),'decisions':len(decisions),'errors':errors,'warnings':warnings},ensure_ascii=False))
sys.exit(bool(errors))
