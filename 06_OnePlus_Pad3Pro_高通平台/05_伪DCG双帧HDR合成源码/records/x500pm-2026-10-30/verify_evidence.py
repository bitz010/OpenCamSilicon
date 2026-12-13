import pathlib,json,hashlib,datetime
root=pathlib.Path(r'<PROJECT_ROOT>'); rec=root/'records/x500pm-2026-10-30'
checks=[]
for fn in ['official-sources.json','firmware-link-search-manifest.json','evidence-manifest.json']:
 v=json.loads((rec/fn).read_text(encoding='utf-8'))
 rows=v if isinstance(v,list) else v.get('files',v.get('artifacts',[]))
 for row in rows:
  raw=row.get('path') or row.get('file')
  if not raw:continue
  p=pathlib.Path(raw)
  if not p.is_absolute():p=root/p
  actual=hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
  checks.append({'manifest':fn,'path':str(p),'match':actual==row.get('sha256'),'actual':actual})
result={'verified_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'result':'PASS' if checks and all(x['match'] for x in checks) else 'FAIL','scope':'Read-time evidence digests only; not a firmware or runtime acceptance test.'}
(rec/'evidence-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(result['result'],len(checks));print([r['path'] for r in checks if not r['match']])
