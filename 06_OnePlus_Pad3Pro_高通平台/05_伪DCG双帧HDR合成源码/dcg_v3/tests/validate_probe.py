"""Validate actual Camera2 result/image evidence; does not measure image quality."""
import argparse, re, statistics, math
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('log', type=Path)
p.add_argument('--frames', type=int, required=True)
p.add_argument('--alternating', action='store_true')
p.add_argument('--low-ns', type=int, default=1_000_000)
p.add_argument('--ratio', type=int, default=4)
p.add_argument('--expected-fps',type=float)
p.add_argument('--fps-tolerance',type=float,default=.02,help='relative cadence tolerance; default 2%%')
args = p.parse_args()
if args.expected_fps is not None and (not math.isfinite(args.expected_fps) or args.expected_fps<=0):p.error('expected FPS must be finite and positive')
if not math.isfinite(args.fps_tolerance) or not 0<=args.fps_tolerance<1:p.error('fps tolerance must be finite and in [0,1)')
lines = args.log.read_text(encoding='utf-8-sig').splitlines()
images, results = {}, []
final=None
for line in lines:
    if line.startswith('FINAL '):
        assert 'failures=0' in line, line
        final=line
        break
    if line.startswith('FAILED ') or '_ERROR ' in line:
        raise AssertionError(line)
    m = re.search(r'IMAGE index=(\d+) ts=(\d+)', line)
    if m:
        images[int(m[2])] = int(m[1])
    m = re.search(r'RESULT frame=(\d+) ts=(\d+)(?: phase=(\w+))? iso=(\d+) exposure_ns=(\d+) duration_ns=(\d+)', line)
    if m:
        results.append(dict(frame=int(m[1]), ts=int(m[2]), phase=m[3], iso=int(m[4]), ns=int(m[5]), duration=int(m[6])))
assert final is not None, 'probe has no FINAL record; acquisition incomplete'
assert 'reason=target reached' in final, final
assert len(results) >= args.frames, f'only {len(results)} results'
assert len({r['ts'] for r in results} & images.keys()) >= args.frames, 'missing matching image timestamps'
assert all(b['frame'] == a['frame'] + 1 and b['ts'] > a['ts'] for a, b in zip(results, results[1:])), 'non-consecutive frames'
if args.alternating:
    for i, r in enumerate(results):
        phase = 'high' if i % 2 else 'low'
        assert r['phase'] == phase, f'phase mismatch: {r}'
        assert r['iso'] == (1600 if phase == 'high' else 100), f'actual ISO mismatch: {r}'
        expected = args.low_ns * (args.ratio if phase == 'high' else 1)
        assert abs(r['ns'] / expected - 1) <= .01, f'actual exposure mismatch: {r}'

if len(results) > 1:
    intervals = [(b['ts'] - a['ts']) / 1e6 for a, b in zip(results, results[1:])]
    fps = (len(results) - 1) * 1e9 / (results[-1]['ts'] - results[0]['ts'])
    ordered=sorted(intervals)
    def percentile(q):
        pos=(len(ordered)-1)*q; i=int(pos); return ordered[i]+(ordered[min(i+1,len(ordered)-1)]-ordered[i])*(pos-i)
    print(f'Camera2 result/image cadence={fps:.4f} fps; interval P50={percentile(.5):.4f} ms; P95={percentile(.95):.4f} ms; P99={percentile(.99):.4f} ms; max={max(intervals):.4f} ms')
    if args.alternating:
        print(f'pair arrival rate={fps/2:.4f} pairs/s; no fusion performed in this diagnostic')

if args.expected_fps is not None:
    assert len(results)>1,'expected FPS requires at least two results'
    assert abs(fps/args.expected_fps-1)<=args.fps_tolerance,f'cadence {fps:.4f} does not match expected {args.expected_fps} +/- {args.fps_tolerance:.1%}'
print(f"PASS results={len(results)} matching_images={len({r['ts'] for r in results} & images.keys())}")
