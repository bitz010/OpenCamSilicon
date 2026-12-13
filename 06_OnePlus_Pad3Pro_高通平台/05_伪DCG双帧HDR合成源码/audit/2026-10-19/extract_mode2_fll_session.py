"""Extract the saved physical1080 mode2 FLL session without device access.

The source log may include older sessions. Filter date, provider PID and session
wall-clock window; report prepare/streaming FLL records separately. Log record
counts are not frame counts and are not assumed one-to-one with capture results.
"""
from pathlib import Path
from datetime import datetime, timedelta
from collections import Counter
import re,json,statistics,hashlib

AUDIT=Path(__file__).resolve().parent
SESSION=AUDIT/'physical1080-fll-sync'
source=SESSION/'sensor-logcat.txt'
kernel=(SESSION/'kernel-mode.txt').read_text(encoding='utf-8-sig')
before=datetime.strptime((SESSION/'date-before.txt').read_text().strip(),'%Y-%m-%dT%H:%M:%S%z')
# Kernel printk embedded civil time is UTC here, logcat/before is UTC+08.
# Preserve this observed 8h relation rather than deriving milliseconds from the
# second-resolution `date-before` and separately read uptime values.
start=re.search(r'\[\s*([0-9.]+)\].*?(\d+:\d+:\d+\.\d+) CAM_START_DEV',kernel)
stop=re.search(r'\[\s*([0-9.]+)\].*?(\d+:\d+:\d+\.\d+) CAM_STOP_DEV',kernel)
assert start and stop

def kernel_civil(hms):
    h,m,s=hms.split(':')
    return before.replace(hour=int(h),minute=int(m),second=0,microsecond=0)+timedelta(seconds=float(s),hours=8)

wall_start=kernel_civil(start[2]);wall_stop=kernel_civil(stop[2])
pattern=re.compile(r'^(\d\d-\d\d) (\d\d:\d\d:\d\d\.\d{3})\s+(\d+)\s+(\d+)\s+([A-Z])\s+([^:]+): (.*)$')
selected=[]
for number,line in enumerate(source.read_text(encoding='utf-8-sig').splitlines(),1):
    m=pattern.match(line)
    if not m or int(m[3])!=3994:continue
    t=datetime.strptime(f'{before.year}-{m[1]} {m[2]}','%Y-%m-%d %H:%M:%S.%f').replace(tzinfo=before.tzinfo)
    if not before<=t<=wall_stop:continue
    if not (m[6].strip()=='sc1320cs' or ('icelandmain' in m[7] and 'SensorMode:2' in m[7])):continue
    f=re.search(r'reg_fline=(\d+), reg_line=(\d+)',m[7])
    selected.append(dict(source_line=number,wall_time=t.isoformat(timespec='milliseconds'),
        tid=int(m[4]),fll=int(f[1]) if f else None,reg_line=int(f[2]) if f else None,
        stream_active=wall_start<=t<=wall_stop,text=line))
fll=[x for x in selected if x['fll'] is not None]
stream_fll=[x for x in fll if x['stream_active']]
assert fll and all(x['fll']==3200 for x in fll)
assert len(fll)==46 and len(stream_fll)==44

capture=(SESSION/'capture.txt').read_text(encoding='utf-8-sig')
results=[dict(frame=int(m[1]),ts=int(m[2]),duration=int(m[3])) for m in re.finditer(r'RESULT frame=(\d+) ts=(\d+).*?duration_ns=(\d+)',capture)]
images=[int(m[1]) for m in re.finditer(r'IMAGE index=\d+ ts=(\d+)',capture)]
assert len(results)==len(images)==20
assert sorted(x['ts'] for x in results)==sorted(images)
deltas=[v['ts']-u['ts'] for u,v in zip(results,results[1:])]
assert set(x['duration'] for x in results)=={33333333}
mode_lines=[line for line in kernel.splitlines() if 'res index: 2, width: 1920, height: 1080' in line]
assert len(mode_lines)==1
summary=dict(source_directory=str(SESSION),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    filter=dict(provider_pid=3994,session_start_inclusive=before.isoformat(),
        stream_start=wall_start.isoformat(timespec='milliseconds'),stream_stop=wall_stop.isoformat(timespec='milliseconds'),
        kernel_embedded_civil_to_logcat_offset_hours=8,
        caution='date-before has second precision; START/STOP wall times use the recorded kernel civil times and observed +08 offset'),
    mode_lines=mode_lines,kernel_start_uptime=float(start[1]),kernel_stop_uptime=float(stop[1]),
    selected_lines=len(selected),fll_records=len(fll),stream_active_fll_records=len(stream_fll),
    fll_histogram=dict(Counter(x['fll'] for x in fll)),stream_active_fll_histogram=dict(Counter(x['fll'] for x in stream_fll)),
    distinct_time_tid_fll_line_tuples=len(set((x['wall_time'],x['tid'],x['fll'],x['reg_line']) for x in fll)),
    fll_first_wall_time=fll[0]['wall_time'],fll_last_wall_time=fll[-1]['wall_time'],
    fll_count_caution='Repeated log calls are not distinct sensor frames; no per-frame request ID is printed',
    capture=dict(results=len(results),images=len(images),matching_timestamps=len(results),
        requested_frame_duration_ns=4166666,frame_duration_values_ns=sorted(set(x['duration'] for x in results)),
        first_timestamp_ns=results[0]['ts'],last_timestamp_ns=results[-1]['ts'],
        timestamp_delta_median_ns=statistics.median(deltas),timestamp_delta_histogram_ns=dict(Counter(deltas)),
        first_timestamp_delta_ns=deltas[0],all_interval_average_fps=(len(results)-1)*1e9/(results[-1]['ts']-results[0]['ts']),
        caution='The initial 100ms gap reduces the all-interval average; do not label every interval 30fps'),
    limitations=['Plugin parameter/log evidence, not direct sensor register readback',
                 'FLL records correlate to this session, not individually to capture frames',
                 'Mode fps field is descriptive; measured timing comes from capture results'])
(AUDIT/'physical1080-fll-sync-excerpt.txt').write_text('\n'.join(f"source:{x['source_line']}: {x['text']}" for x in selected)+'\n',encoding='utf8')
(AUDIT/'physical1080-fll-sync-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
print(json.dumps(summary,indent=2))
