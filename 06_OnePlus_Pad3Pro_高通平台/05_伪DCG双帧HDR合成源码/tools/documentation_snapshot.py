#!/usr/bin/env python3
"""Snapshot observable project operations and local evidence. Never exports reasoning.
Public indices contain relative paths and derived metrics; raw visible logs stay local.
"""
import argparse, collections, datetime as dt, hashlib, json, os, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
PUBLIC=ROOT/'docs/learning/generated'
PRIVATE=ROOT/'records/documentation-2026-10-20'
CUTOFF='2026-10-19T18:24:41.970Z'
TZ=dt.timezone(dt.timedelta(hours=8))
def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True)
def write_json(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def hash_file(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(1024*1024):h.update(b)
 return h.hexdigest()
def local(t):
 try:return dt.datetime.fromisoformat(t.replace('Z','+00:00')).astimezone(TZ).isoformat(timespec='milliseconds')
 except (ValueError,TypeError):return None
def redact_command(text):
 serial=os.environ.get('ANDROID_SERIAL')
 if serial:
  text=text.replace(serial,'<DEVICE_SERIAL>')
 serial_context=r"""(?ix)(
  \badb(?:\.exe)?(?:\\*['"]?\s+|\\*['"]\s*,\s*\\*['"])-s(?:\s+|\s*\\*['"]\s*,\s*)\\*['"]?
  |(?:\bANDROID_SERIAL|\bADB_SERIAL|\bDEVICE_SERIAL)\s*=\s*\\*['"]?)"""
 text=re.sub(serial_context+r'[A-Za-z0-9][A-Za-z0-9_.:%-]*',r'\1<DEVICE_SERIAL>',text,flags=re.I)
 root_pattern=r'[\\/]+'.join(re.escape(part) for part in ROOT.as_posix().split('/'))
 text=re.sub(root_pattern,lambda _: '<WORKSPACE_ROOT>',text,flags=re.I)
 home_pattern=r"""(?i)(?<![A-Za-z0-9_\\])(?:[a-z]:[\\/]+(?:users|home)[\\/]+|/(?:users|home)/)[^\\/\s'"]+"""
 text=re.sub(home_pattern,'<USER_HOME>',text)
 workspace_pattern=r"""(?ix)(?<![A-Za-z0-9_\\])(?:[a-z]:[\\/]+|/(?:mnt|cygdrive)/[a-z]/)
  [^\\/\s'";|<>]+(?:[ ]+[^\\/\s'";|<>]+(?=[\\/]))*"""
 text=re.sub(workspace_pattern,'<WORKSPACE_ROOT>',text)
 text=re.sub(r'(?i)(bearer\s+)[A-Za-z0-9_.-]+',r'\1<REDACTED>',text)
 return re.sub(r'(?i)(token.{0,8})[0-9a-f]{64}',r'\1<REDACTED>',text)

def meaning(tool,arg):
 s=str(arg)
 if 'run_probe.ps1' in s:return '运行普通Camera2取帧与实际L/H曝光对验证；是否通过以输出和证据文件为准'
 if 'logcat' in s or 'dumpsys' in s:return '读取运行日志/系统状态，定位采集或生命周期问题'
 if 'nm rule' in s or 'ctl.stop' in s or 'adb push' in s:return '部署或恢复设备候选；需要按相邻步骤核对停服、挂载和哈希'
 if 'clang' in s or 'build.ps1' in s or 'g++' in s or 'build.sh' in s:return '编译或运行验证；编译成功不等于实机通过'
 if 'writeFile' in s or 'write_text' in s or 'apply_patch' in s:return '修改本地实现/测试/记录；具体变化保存在工具参数中'
 if tool in ('js','exec','exec_command'):return '本地检查或辅助操作；结合相邻事件和工具参数解释'
 return '可观察工具操作；具体用途参见原始参数和关联教学章节'
def sessions(folder):
 actions={};messages=[];source=[];web=[];excluded=collections.Counter()
 for p in sorted(folder.rglob('*.jsonl')):
  try:
   with p.open(encoding='utf-8') as head:meta=json.loads(head.readline()).get('payload',{})
  except (OSError,ValueError):continue
  if str(meta.get('cwd','')).lower()!=str(ROOT).lower():continue
  lines=p.read_text(encoding='utf-8').splitlines()
  if not any(json.loads(raw).get('timestamp','')<=CUTOFF for raw in lines if raw.strip()):continue
  # A separate greeting-only thread shares cwd but is not project development.
  if meta.get('id')=='01a15444-20a1-7681-88bb-3ca2f2de4931':continue
  origin=meta.get('source',{});agent=(origin.get('subagent',{}).get('thread_spawn',{}).get('agent_path') if isinstance(origin,dict) else 'main') or 'main'
  source.append({'session_id':meta.get('id'),'file':p.name,'sha256':hash_file(p),'bytes':p.stat().st_size,'agent':agent,'read_cutoff_utc':CUTOFF})
  for line_no,line in enumerate(lines,1):
   try:e=json.loads(line)
   except ValueError:excluded['invalid_json_lines']+=1;continue
   t=e.get('timestamp','')
   if t>CUTOFF:continue
   if e.get('type')!='response_item':continue
   v=e.get('payload',{});typ=v.get('type')
   if typ in ('function_call','custom_tool_call'):
    cid=v.get('call_id') or v.get('id');a=actions.setdefault(cid,{'call_id':cid,'appearances':[]})
    a.update(timestamp_utc=t,timestamp_local=local(t),tool=v.get('name'),arguments=v.get('arguments',v.get('input')),kind=typ)
    a['purpose_summary']=meaning(a['tool'],a['arguments']);a['appearances'].append({'session_id':meta.get('id'),'agent':agent,'line':line_no})
   elif typ in ('function_call_output','custom_tool_call_output'):
    cid=v.get('call_id') or v.get('id');a=actions.setdefault(cid,{'call_id':cid,'appearances':[]});out=v.get('output');text=out if isinstance(out,str) else dumps(out)
    # Never surface hidden-reasoning records if a prior inspection accidentally
    # echoed such a record. Keep a byte digest and an explicit omission marker.
    sensitive=bool(re.search(r'"type"\s*:\s*"reasoning"|"channel"\s*:\s*"analysis"',text))
    a.update(output_timestamp_utc=t,output_sha256=hashlib.sha256(text.encode()).hexdigest(),output_chars=len(text),output_truncated=bool(re.search(r'chars truncated|tokens truncated|output truncated|truncated output|Warning: truncated',text,re.I)),output_omitted_for_reasoning_filter=sensitive)
    a['output']=('[hidden-record content omitted; digest retained]' if sensitive else out)
    a['appearances'].append({'session_id':meta.get('id'),'agent':agent,'line':line_no})
   elif typ=='message' and v.get('role') in ('user','assistant'):
    content=v.get('content',[]);text='\n'.join(c.get('text','') for c in content if c.get('type') in ('text','input_text','output_text'))
    if not text:continue
    if v.get('role')=='user' and (text.startswith('<environment_context>') or text.startswith('<external_codex_apps_open_page>') or text.startswith('<turn_aborted>')):continue
    if '## My request:' in text:text=text.split('## My request:')[-1].strip()
    # This is the role-message stream; reasoning/compaction/developer records
    # have separate types and are deliberately not exported.
    messages.append({'timestamp_utc':t,'timestamp_local':local(t),'role':v['role'],'session_id':meta.get('id'),'agent':agent,'text':text})
   elif typ=='web_search_call':web.append({'timestamp_utc':t,'timestamp_local':local(t),'agent':agent,'action':v.get('action'),'status':v.get('status')})
   else:excluded[typ or 'unknown']+=1
 ordered=sorted(actions.values(),key=lambda x:(x.get('timestamp_utc',x.get('output_timestamp_utc','')),x['call_id']))
 for i,a in enumerate(ordered,1):a['event_id']=f'ACT-{i:05d}'
 PRIVATE.mkdir(parents=True,exist_ok=True)
 with (PRIVATE/'observable-actions.jsonl').open('w',encoding='utf-8') as f:
  for a in ordered:f.write(dumps(a)+'\n')
 with (PRIVATE/'visible-conversation.jsonl').open('w',encoding='utf-8') as f:
  for m in sorted(messages,key=lambda x:x['timestamp_utc']):f.write(dumps(m)+'\n')
 write_json(PRIVATE/'session-sources.json',source);write_json(PRIVATE/'web-actions.json',web)
 summary={'schema':1,'cutoff_utc':CUTOFF,'cutoff_local':local(CUTOFF),'private_checkpoint':PRIVATE.relative_to(ROOT).as_posix(),'sessions':len(source),'actions':len(ordered),'tool_counts':dict(collections.Counter(a.get('tool','output_without_call') for a in ordered)),'truncated_outputs':sum(a.get('output_truncated',False) for a in ordered),'calls_without_output':sum('output' not in a for a in ordered),'outputs_without_call':sum('tool' not in a for a in ordered),'visible_messages':len(messages),'web_actions':len(web),'not_exported_internal_types':dict(excluded),'limitations':['Role messages and observable tool operations only; no hidden reasoning, system/developer instructions or private compaction records.','Truncation and missing outputs are retained as explicit gaps.','Source session hash is read-time hash; an active session may continue growing after this snapshot.','No saved session for legacy work before project main-thread records; file evidence is not a complete historical replay.']}
 write_json(PUBLIC/'operation-coverage.json',summary)
 with (PUBLIC/'operation-index.jsonl').open('w',encoding='utf-8') as f:
  for a in ordered:
   f.write(dumps({k:a.get(k) for k in ('event_id','timestamp_utc','timestamp_local','tool','purpose_summary','output_sha256','output_chars','output_truncated')} )+'\n')
 # Public command arguments are sanitized, never raw stdout or private history.
 with (PUBLIC/'command-index.jsonl').open('w',encoding='utf-8') as f:
  for a in ordered:
   text=str(a.get('arguments',''));public={'event_id':a['event_id'],'timestamp_local':a.get('timestamp_local'),'tool':a.get('tool'),'purpose_summary':a.get('purpose_summary'),'output_sha256':a.get('output_sha256'),'output_truncated':a.get('output_truncated',False)}
   private=any(x in text for x in ('.codex','observable-actions.jsonl','visible-conversation.jsonl','handle_pipeline_test','overlay_security_test','PRIVATE KEY'))
   if a.get('tool') not in ('exec','exec_command','js') or private:public['arguments']='[non-command operation, private history inspection or excluded reproduction; local ledger retains scope]'
   else:
    text=redact_command(text)
    public['arguments']=text
   f.write(dumps(public)+'\n')
 return summary

def inventory():
 items=[];ignore=('records/','docs/learning/','open-source-export/','.git/','dist/','__pycache__/')
 for p in sorted(ROOT.rglob('*')):
  rel=p.relative_to(ROOT).as_posix()
  try:
   if not p.is_file():continue
  except OSError as error:
   items.append({'path':rel,'bytes':0,'sha256':None,'kind':'inaccessible_or_reparse_point','distribution':'local-only','error':str(error),'mtime_utc':None});continue
  if any(rel.startswith(x) for x in ignore) or '/__pycache__/' in rel:continue
  st=p.stat();suffix=p.suffix.lower();kind='source_or_text' if suffix in ('.h','.cpp','.inc','.java','.py','.ps1','.sh','.md','.txt','.js','.cjs','.html','.css','.json','.xml','.comp','.prop') else 'binary_or_sample'
  items.append({'path':rel,'bytes':st.st_size,'sha256':hash_file(p),'mtime_utc':dt.datetime.fromtimestamp(st.st_mtime,dt.timezone.utc).isoformat(),'kind':kind,'distribution':'local-evidence-only; not automatically approved for publication'})
 with (PRIVATE/'workspace-inventory.jsonl').open('w',encoding='utf-8') as f:
  for x in items:f.write(dumps(x)+'\n')
 # Path/hash/size catalog is useful publicly; raw logs/screenshots/binaries are not copied.
 with (PUBLIC/'artifact-index.jsonl').open('w',encoding='utf-8') as f:
  for x in items:f.write(dumps({k:x[k] for k in ('path','bytes','sha256','kind')})+'\n')
 write_json(PUBLIC/'artifact-coverage.json',{'inventory_read_completed_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'command_cutoff_is_not_a_historical_source_tree':True,'files':len(items),'bytes':sum(x['bytes'] for x in items),'note':'File mtime is not an experiment time. This inventory preserves current file bytes, not every historical source revision.'})
 return items

def quantile(vals,q):
 if not vals:return None
 vals=sorted(vals);i=(len(vals)-1)*q;lo=int(i);hi=min(lo+1,len(vals)-1);return vals[lo]+(vals[hi]-vals[lo])*(i-lo)
def experiments():
 rows=[]
 for p in sorted((ROOT/'audit').rglob('capture.txt')):
  text=p.read_text(encoding='utf-8-sig',errors='replace');images=[int(x) for x in re.findall(r'^IMAGE .*?ts=(\d+)',text,re.M)]
  # Probe revisions use IMAGE ts=... or IMAGE n=... timestamp=... . Keep
  # unmatched formats explicit instead of inventing zero-failure acceptance.
  if not images:images=[int(x) for x in re.findall(r'^IMAGE .*?timestamp=(\d+)',text,re.M)]
  result_ts=[int(x) for x in re.findall(r'^RESULT frame=\d+ ts=(\d+)',text,re.M)]
  matched=[x for x in result_ts if x in set(images)]
  cadence=matched if result_ts else []
  intervals=[(b-a)/1e6 for a,b in zip(cadence,cadence[1:])];final=re.findall(r'^FINAL .*$',text,re.M)
  hal=p.parent/'hal.txt';pairs=len(re.findall(r'async pair external=',hal.read_text(encoding='utf-8-sig',errors='replace'))) if hal.exists() else None
  row={'id':p.parent.name,'evidence':p.relative_to(ROOT).as_posix(),'capture_sha256':hash_file(p),'final':final[-1] if final else None,'start_error':re.findall(r'^START_ERROR .*$',text,re.M),'images_parsed':len(images),'distinct_timestamps':len(set(images)),'results_parsed':len(result_ts),'matching_results':len(matched),'cadence_basis':'ordered RESULT timestamps present in IMAGE records','overall_fps':((len(cadence)-1)*1e9/(cadence[-1]-cadence[0]) if len(cadence)>1 and cadence[-1]>cadence[0] else None),'interval_ms':{'p50':quantile(intervals,.5),'p95':quantile(intervals,.95),'p99':quantile(intervals,.99),'max':max(intervals) if intervals else None},'hal_pair_log_lines':pairs,'acceptance':'Inventory/independent cadence only. Pair join acceptance requires validate_hal_pairs.py; log line count is not a join.'}
  rows.append(row)
 write_json(PUBLIC/'experiment-index.json',rows)
 return rows

def main():
 global CUTOFF,PRIVATE
 ap=argparse.ArgumentParser();ap.add_argument('--sessions-root',type=pathlib.Path,required=True);ap.add_argument('--cutoff',default='latest-complete');ap.add_argument('--checkpoint',default='');args=ap.parse_args()
 if args.cutoff=='latest-complete':
  completed=[]
  for path in args.sessions_root.rglob('*.jsonl'):
   try:
    with path.open(encoding='utf-8') as head:meta=json.loads(head.readline()).get('payload',{})
    if str(meta.get('cwd','')).lower()!=str(ROOT).lower():continue
    for raw in path.read_text(encoding='utf-8').splitlines():
     item=json.loads(raw)
     if item.get('type')=='response_item' and item.get('payload',{}).get('type') in ('function_call_output','custom_tool_call_output'):completed.append(item.get('timestamp',''))
   except (OSError,ValueError):continue
  if not completed:ap.error('No completed project operation')
  CUTOFF=max(completed)
 else:CUTOFF=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z') if args.cutoff=='now' else args.cutoff
 checkpoint=args.checkpoint or dt.datetime.now(dt.timezone.utc).strftime('snapshot-%Y%m%dT%H%M%S%fZ')
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',checkpoint):ap.error('Invalid checkpoint name')
 PRIVATE=PRIVATE/'checkpoints'/checkpoint
 if PRIVATE.exists():ap.error('Checkpoint already exists; use a new name')
 PUBLIC.mkdir(parents=True,exist_ok=True);PRIVATE.mkdir(parents=True,exist_ok=True)
 summary=sessions(args.sessions_root);items=inventory();runs=experiments();print(dumps({'operations':summary['actions'],'sessions':summary['sessions'],'artifacts':len(items),'experiments':len(runs),'truncated_outputs':summary['truncated_outputs'],'calls_without_output':summary['calls_without_output']}))
if __name__=='__main__':main()
