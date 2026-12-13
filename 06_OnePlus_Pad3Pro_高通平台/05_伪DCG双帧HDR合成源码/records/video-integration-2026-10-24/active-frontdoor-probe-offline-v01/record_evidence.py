#!/usr/bin/env python3
"""Task-local command recorder. No project-wide record_evidence helper exists here."""
import argparse, datetime, hashlib, json, pathlib, subprocess, sys
BASE=pathlib.Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--label',required=True); ap.add_argument('command',nargs=argparse.REMAINDER); a=ap.parse_args()
    command=a.command[1:] if a.command[:1]==['--'] else a.command
    if not command or not a.label.replace('-','').replace('_','').isalnum(): ap.error('safe label and command required')
    target=BASE/'commands'; target.mkdir(exist_ok=True)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'); stem=target/(stamp+'-'+a.label)
    record={'argv':command,'cwd':str(pathlib.Path.cwd()),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'recorder':'scope-local fallback; original helper absent','network_or_device_action_intended':False}
    try:
        result=subprocess.run(command,capture_output=True); code=result.returncode; stdout=result.stdout; stderr=result.stderr
    except OSError as e: code=127; stdout=b''; stderr=str(e).encode('utf-8')
    record.update(ended_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),exit_code=code)
    for name,data in [('stdout',stdout),('stderr',stderr)]:
        p=stem.with_suffix('.'+name); p.write_bytes(data); record[name]={'path':p.relative_to(BASE).as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    stem.with_suffix('.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    sys.stdout.buffer.write(stdout); sys.stderr.buffer.write(stderr); return code
if __name__=='__main__': sys.exit(main())
