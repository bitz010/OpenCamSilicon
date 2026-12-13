"""Independent verification of one HAL-exported real capture pair and GPU output."""
from pathlib import Path
from array import array
import math, hashlib
root=Path(__file__).resolve().parents[2]/'samples'
meta=dict(word.split('=',1) for word in (root/'evidence.txt').read_text(encoding='utf-8-sig').split())
w,h=int(meta['width']),int(meta['height'])
bl=list(map(float,meta['low_black'].split(',')));bh=list(map(float,meta['high_black'].split(',')))
wl,wh=float(meta['low_white']),float(meta['high_white'])
m=int(meta['high_iso'])/int(meta['low_iso'])*int(meta['high_ns'])/int(meta['low_ns'])
def read(name):
    a=array('H');a.frombytes((root/name).read_bytes());assert len(a)==w*h;return a
lo,hi,out=map(read,['evidence-low.raw16','evidence-high.raw16','evidence-fused.raw16'])
changed=high_used=mismatch=0;max_error=0;total_error=0
for i,(lraw,hraw,v) in enumerate(zip(lo,hi,out)):
    c=((i//w)%2)*2+i%2
    l=max(0,lraw-bl[c]);hval=max(0,hraw-bh[c])/m
    start=bh[c]+(wh-bh[c])*.85;end=bh[c]+(wh-bh[c])*.97
    t=min(1,max(0,(hraw-start)/(end-start)));t=t*t*(3-2*t)
    signal=l if abs(l-hval)>max(8,.12*max(l,hval)) else (1-t)*hval+t*l
    expected=int(min(65535,max(0,signal/(wl-bl[c])*65535))+.5)
    delta=abs(expected-v);mismatch+=delta>1;max_error=max(max_error,delta);total_error+=delta
    bypass=int(min(65535,max(0,l/(wl-bl[c])*65535))+.5)
    changed+=abs(v-bypass)>1
    high_used+=abs(l-hval)<=max(8,.12*max(l,hval)) and t<1
assert mismatch==0, f'{mismatch} mismatched pixels, max error {max_error}'
assert changed>0, 'output is identical to normalized low frame'
print(f'PASS {w}x{h}: every GPU pixel matches independent actual-pair reference within 1 output DN')
print(f'actual multiplier={m}; changed from normalized low={changed}/{w*h}; high-exposure eligible pixels={high_used}; max error={max_error}')
print('This verifies implementation, not SNR/DR improvement or calibration of physical analog gain.')
for name in ['evidence-low.raw16','evidence-high.raw16','evidence-fused.raw16']:
    print(name,hashlib.sha256((root/name).read_bytes()).hexdigest())
