import hashlib,json,pathlib,datetime
ROOT=pathlib.Path.cwd(); OUT=pathlib.Path(__file__).resolve().parent
paths=['AGENTS.md','docs/learning/README.md','dcg_v3/STATUS.md','docs/analysis/原相机视频接入_离线设计_2026-10-24.md','records/video-integration-2026-10-23','records/video-integration-2026-10-23/parent/vendor-route-v01','tools/record_evidence.py','tools/documentation_snapshot.py','tools/build_learning_record.py','tools/validate_learning_docs.py','libmicamera_aidl_device.so','libmicamera_hal_core.so','aidl_device_adaptor.so']
rows=[]
for name in paths:
 p=ROOT/name; r={'path':name,'exists':p.exists(),'kind':'file' if p.is_file() else 'directory' if p.is_dir() else 'missing'}
 if p.is_file(): r.update(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 rows.append(r)
report={'observed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'workspace':str(ROOT),'checks':rows,'records_directories':[p.name for p in (ROOT/'records').iterdir() if p.is_dir()],'scope':'exact named input paths only; missing root ELF paths do not prove absence on entire host','early_discovery_commands':'earlier tool calls precede this recorder; exact stdout/stderr not reconstructed. This is a newly executed scoped recheck.'}
(OUT/'input-inventory.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); print(json.dumps(report,ensure_ascii=False,indent=2))
