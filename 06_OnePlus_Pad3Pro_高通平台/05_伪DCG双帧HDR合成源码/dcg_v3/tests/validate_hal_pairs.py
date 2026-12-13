"""Join actual HAL pairs to Camera2 images/results; never accept cached status as proof."""
import argparse,re,math
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--frames',type=int,required=True);p.add_argument('--ratio',type=float);p.add_argument('--expected-high-exposure-ns',type=int);p.add_argument('--iso-low',type=int,default=100);p.add_argument('--iso-high',type=int,default=1600);a=p.parse_args()
if a.expected_high_exposure_ns is None and (a.ratio is None or not math.isfinite(a.ratio) or a.ratio<=0):p.error('positive ratio or explicit expected high exposure is required')
if a.expected_high_exposure_ns is not None and a.expected_high_exposure_ns<=0:p.error('expected high exposure must be positive')
app=(a.directory/'capture.txt').read_text(encoding='utf-8-sig');hal=(a.directory/'hal.txt').read_text(encoding='utf-8-sig')
images={int(ts):int(arrival) for ts,arrival in re.findall(r'IMAGE index=\d+ ts=(\d+).*arrival_ns=(\d+)',app)}
results=[(int(frame),int(ts)) for frame,ts in re.findall(r'RESULT frame=(\d+) ts=(\d+)',app)]
pattern=r'async pair external=(\d+) low_frame=(\d+) low_iso=(\d+) low_ns=(\d+) low_ts=(\d+) high_frame=(\d+) high_iso=(\d+) high_ns=(\d+) high_ts=(\d+) gpu_ms=([0-9.eE+-]+)'
pairs={}
for fields in re.findall(pattern,hal):
    pair=list(map(int,fields[:9]))+[float(fields[9])];pairs[(pair[0],pair[8])]=pair
latency=[];gpu=[]
for external,ts in results[:a.frames]:
    key=(external,ts);assert key in pairs, f'no actual HAL pair for external/timestamp {key}'
    ext,lf,li,ln,lt,hf,hi,hn,ht,ms=pairs[key]
    assert hf==lf+1 and li==a.iso_low and hi==a.iso_high and ln>0 and hn>0 and ht>lt
    if a.expected_high_exposure_ns is not None:assert abs(hn/a.expected_high_exposure_ns-1)<=.05,(external,ln,hn)
    else:assert abs(hn/ln/a.ratio-1)<=.05,(external,ln,hn)
    assert math.isfinite(ms) and ms>0
    assert ht in images
    latency.append((images[ht]-lt)/1e6);gpu.append(ms)
assert len(latency)==a.frames
print(f'PASS {len(latency)} outputs joined to distinct real low/high frames by external number AND sensor timestamp')
def stats(name,values):
    values=sorted(values)
    def q(v):
        x=(len(values)-1)*v;i=int(x);return values[i]+(values[min(i+1,len(values)-1)]-values[i])*(x-i)
    print(f'{name}: P50={q(.5):.3f}ms P95={q(.95):.3f}ms P99={q(.99):.3f}ms max={max(values):.3f}ms')
stats('GPU upload/dispatch/wait/download',gpu)
if 'TIMESTAMP_SOURCE=1' in app:
    assert min(latency)>=0;stats('low exposure start -> app RAW arrival (not request submission)',latency)
