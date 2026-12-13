"""Read-only recheck of supplied ROM evidence and ZIP; never execute payloads."""
import pathlib, hashlib, json, struct, sqlite3, zipfile, datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
O=ROOT/'records/x90-dcg-recheck-20261029'
O.mkdir(parents=True,exist_ok=True)
A=pathlib.Path('<ROM_EVIDENCE_ROOT>') / 'dcg_imx989_analysis'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
r={'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kind':'offline host verification; no device or active payload inspected','hashes':{}}
paths=[pathlib.Path('<USER_HOME>/Downloads/ISH-989-DCG16-WIP.zip'),*(A/'artifacts').glob('imgsensor*.ko'),A/'artifacts/VivoCamera.apk',A/'ISP_mapping.db',A/'sensor_capabilities_full.json',A/'decode_capabilities.py',pathlib.Path(__file__)]
for p in paths:r['hashes'][str(p)]=sha(p)
# Load only the reviewed ELF reader class, without running the old writer script.
ns={ 'struct':struct }
src=(A/'decode_capabilities.py').read_text(encoding='utf-8')
exec(src[src.index('class ELF:'):src.index("E=ELF(")],ns)
E=ns['ELF'](A/'artifacts/imgsensor.root.ko')
G=ns['ELF'](A/'artifacts/imgsensor.ko')
assert E.data(E.find('static_ctx'))==G.data(G.find('static_ctx'))
D=json.loads((A/'sensor_capabilities_full.json').read_text(encoding='utf-8'))
assert sha(A/'artifacts/imgsensor.root.ko')==D['sha256']
assert len(D['modes'])==21
mr=[]
for m in D['modes']:
 s=E.find(m['mode_setting_table']['symbol']); raw=E.data(s)
 v=struct.unpack('<'+'H'*(len(raw)//2),raw); regs=dict(zip(v[::2],v[1::2]))
 mode=E.data(E.find('mode_struct'))[m['scenario_id']*216:][:216]
 hdr=struct.unpack_from('<I',mode,32)[0]
 assert hdr==m['hdr_mode']['value']
 assert regs[0x0112]==regs[0x0113]==10
 mr.append({'scenario':m['scenario_id'],'name':m['name'] if 'name' in m else s['name'],'hdr':hdr,'width':regs[0x034c]*256+regs[0x034d],'height':regs[0x034e]*256+regs[0x034f],'r3180':regs.get(0x3180)})
r['vivo_modes']=mr
c=sqlite3.connect((A/'ISP_mapping.db').as_uri()+'?mode=ro',uri=True)
r['database']={q:c.execute(q).fetchall() for q in ['select count(*),SensorFeature from ScenarioTree group by SensorFeature','select count(*) from ScenarioNode_09','select count(*) from (select Custom_Node from ScenarioNode_09 group by Custom_Node having count(distinct SensorFeature_Node)>1)']}
c.close()
with zipfile.ZipFile(paths[0]) as z:
 entries=[]
 for n in z.namelist():
  if n.endswith('/'):continue
  b=z.read(n); p=A/'xiaomi13u_mod'/n
  entries.append({'name':n,'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'matches_existing':p.exists() and p.read_bytes()==b})
 r['zip_entries']=entries
 r['module_properties']=z.read('system.prop').decode()
 n=next(n for n in z.namelist() if n.endswith('com.qti.sensormodule.ishtar_semco_imx989_wide.bin'))
 b=z.read(n)
 # Descriptor layout rechecked against names and byte bounds; indices below are table order, not proven runtime selection.
 base=0xd0; data_base=0xd3c38; modes=[]
 for i in range((0xd3b6c-4)//60):
  off=base+i*60; name=b[off:off+32].split(b'\0')[0]
  f=struct.unpack_from('<7i',b,off+32)
  if name!=b'regSetting' or not 6000<f[4]<8000:continue
  assert f[4]%40==0
  regs={}; rows=[]
  for j in range(f[4]//40):
   pos=data_base+f[3]+40*j; w=struct.unpack_from('<10I',b,pos)
   desc=base+w[1]*60; vf=struct.unpack_from('<7i',b,desc+32)
   assert b[desc:desc+32].split(b'\0')[0]==b'registerData'
   assert vf[4] in (1,2,4)
   val=int.from_bytes(b[data_base+vf[3]:data_base+vf[3]+vf[4]],'little')
   regs[w[2]]=val; rows.append({'entry_file_offset':pos,'value_file_offset':data_base+vf[3],'address':hex(w[2]),'value':val})
  modes.append({'table_order':len(modes),'descriptor':i,'registers':rows,'key_values':{hex(k):regs.get(k) for k in [0x0112,0x0113,0x3170,0x3171,0x3172,0x3180,0x321c,0x0340,0x0341,0x034c,0x034d,0x034e,0x034f]}})
 r['xiaomi_mode_tables']=modes
r['finished_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
(O/'verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'vivo_hdr_modes':[m for m in mr if m['hdr']], 'database':r['database'],'zip_files':len(entries),'zip_matches':sum(e['matches_existing'] for e in entries),'xiaomi_tables':len(modes),'table14':modes[14]['key_values'],'result':str(O/'verification.json')},ensure_ascii=False,indent=2))
