import datetime,hashlib,json,pathlib,runpy,sys
OUT=pathlib.Path(__file__).resolve().parent; ROOT=pathlib.Path.cwd(); GEN=OUT/'generated'; GEN.mkdir(exist_ok=True)
rows=[]
for id,value,unit,origin,why in [
 ('core_elf_sha256','60a28db44f69f3d19f6b645185a8799a7c63e63c39dfed7e5052d73207f08400','sha256','user report; not independently verified','Exact ELF identity gate'),
 ('request_va','0x52e0b0','ELF VA','user-provided prior analysis','Preferred candidate; no hit asserted'),
 ('request_size',2984,'bytes','user-provided prior analysis','Exact dynsym extent check'),
 ('configure_va','0x526a00','ELF VA','user-provided prior analysis','Second candidate only'),
 ('configure_size',12272,'bytes','user-provided prior analysis','Exact dynsym extent check'),
 ('reported_text_fileoff','0x110000','bytes','user-reported provider maps','Not sufficient to translate function VA'),
 ('entry_registers',['x0','x1','x2','x3'],'register names','engineering observation choice','No target memory dereference; semantic meanings unknown')]:
 rows.append({'id':id,'group':'bounded-offline-frontdoor','name':id,'value':value,'unit':unit,'origin':origin,'why':why,'source':'REPORT.md','evidence':['input-inventory.json','preflight-blocked.json'],'limits':'Not runtime acceptance; no new fusion parameter; missing ELF prevents VA and ABI verification'})
(GEN/'parameters.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
# Original project script, scoped function only; no shared outputs and no broad source scan.
build=runpy.run_path(str(ROOT/'tools/build_learning_record.py'),run_name='scoped_learning_import')
build['parameters'].__globals__.update(ROOT=OUT,DOC=OUT,GEN=GEN)
count=build['parameters']()
# Run the original snapshot main entry against an explicitly isolated, bounded root.
scope=OUT/'checkpoint-scope'; scope.mkdir(exist_ok=True)
empty=scope/'empty-sessions'; empty.mkdir(exist_ok=True)
(scope/'SCOPE.json').write_text(json.dumps({'scope':'this offline handoff only','raw_session_coverage':0,'not_project_snapshot':True,'input_inventory_sha256':hashlib.sha256((OUT/'input-inventory.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
snap=runpy.run_path(str(ROOT/'tools/documentation_snapshot.py'),run_name='scoped_snapshot_import')
snap['main'].__globals__.update(ROOT=scope,PUBLIC=scope/'generated',PRIVATE=scope/'records')
sys.argv=['documentation_snapshot.py','--sessions-root',str(empty),'--cutoff','now','--checkpoint','offline-v01']
snap['main']()
status={'parameters_generated':count,'snapshot_scope':'checkpoint-scope only; no raw sessions; not shared operation coverage','build_learning_record':'parameters() only; complete build/literal scan/bundle NOT RUN','validate_learning_docs':'NOT RUN: CLI fixes ROOT and writes shared docs/learning/generated/validation-report.json; user prohibits shared docs writes','shared_docs_modified':False,'runtime_test':'NOT RUN','matched_elf_success_path':'NOT RUN; missing input','blocked_elf_preflight':'executed; exit 2; see sealed command evidence'}
(OUT/'documentation-tool-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(status,ensure_ascii=False,indent=2))
