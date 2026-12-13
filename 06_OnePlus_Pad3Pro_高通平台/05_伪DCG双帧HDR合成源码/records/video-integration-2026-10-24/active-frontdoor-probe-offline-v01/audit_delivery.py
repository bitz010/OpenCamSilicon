import hashlib,json,pathlib
OUT=pathlib.Path(__file__).resolve().parent; ROOT=pathlib.Path.cwd()
checked=[]
for p in sorted(OUT.glob('*.py')):
 compile(p.read_text(encoding='utf-8-sig'),str(p),'exec'); checked.append(p.name)
inputs=json.loads((OUT/'input-inventory.json').read_text(encoding='utf-8'))
identities=[]
for row in inputs['checks']:
 if row.get('sha256'):
  actual=hashlib.sha256((ROOT/row['path']).read_bytes()).hexdigest()
  assert actual==row['sha256'], 'Changed baseline '+row['path']; identities.append(row['path'])
commands=[]
for p in sorted((OUT/'commands').glob('*.json')):
 row=json.loads(p.read_text(encoding='utf-8'))
 for stream in ['stdout','stderr']:
  data=(OUT/row[stream]['path']).read_bytes()
  assert len(data)==row[stream]['bytes']
  assert hashlib.sha256(data).hexdigest()==row[stream]['sha256']
 commands.append({'label':p.stem,'exit_code':row['exit_code']})
assert not (OUT/'VERIFIED.json').exists()
assert not list(OUT.glob('*.event.txt'))
blocked=json.loads((OUT/'preflight-blocked.json').read_text(encoding='utf-8'))
assert blocked['status']=='BLOCKED' and blocked['runtime_hits']=='NOT TESTED'
coverage=json.loads((OUT/'checkpoint-scope/generated/operation-coverage.json').read_text(encoding='utf-8'))
assert coverage['sessions']==0 and coverage['actions']==0
result={'status':'PASS: delivery consistency only','compiled_scripts':checked,'baseline_hashes_unchanged':identities,'sealed_commands_checked':commands,'missing_input_preflight':'BLOCKED as expected; exit 2','verified_elf':'NOT AVAILABLE','runtime_entry_hit':'NOT TESTED','request_frame_input':'UNKNOWN','shared_documentation_validation':'NOT RUN','checkpoint_raw_session_coverage':0,'not_a_camera_or_module_acceptance':True}
(OUT/'delivery-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result,ensure_ascii=False,indent=2))
