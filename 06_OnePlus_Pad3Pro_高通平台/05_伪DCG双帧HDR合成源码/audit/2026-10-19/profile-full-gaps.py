import re,collections
from pathlib import Path
base=Path('audit/2026-10-19/async-full-window4')
app=(base/'capture.txt').read_text(encoding='utf-8-sig');hal=(base/'hal.txt').read_text(encoding='utf-8-sig')
outputs=set(map(int,re.findall(r'RESULT frame=\d+ ts=(\d+)',app)))
pairs=[tuple(map(int,x)) for x in re.findall(r'async pair external=(\d+) low_frame=(\d+) low_iso=\d+ low_ns=\d+ low_ts=(\d+) high_frame=(\d+) high_iso=\d+ high_ns=\d+ high_ts=(\d+)',hal) if int(x[-1]) in outputs]
pairs.sort()
lowhigh=[(p[4]-p[2])/1e6 for p in pairs]
highlow=[(b[2]-a[4])/1e6 for a,b in zip(pairs,pairs[1:])]
print('within-pair low->high timestamp gaps(ms):',collections.Counter(round(x,1) for x in lowhigh))
print('between-pair high->next-low timestamp gaps(ms):',collections.Counter(round(x,1) for x in highlow))
submitted={}
for e,internal,phase,begin,end in re.findall(r'async submit external=(\d+) internal=(\d+) phase=(\w+) ret=0 begin_ms=(\d+) end_ms=(\d+)',hal):
 submitted[(int(e),int(internal))]=(int(begin),int(end))
for name,index,tsidx in [('low',1,2),('high',3,4)]:
 lag=sorted(p[tsidx]/1e6-submitted[(p[0],p[index])][1] for p in pairs if (p[0],p[index]) in submitted)
 print(name,'sensor-start minus native submit-return ms median/min/max:',lag[len(lag)//2],min(lag),max(lag))
for a,b in zip(pairs,pairs[1:]):
 gap=(b[2]-a[4])/1e6
 if gap>55:
  sub=submitted[(b[0],b[1])]
  print('gap',round(gap,3),'external',b[0],'next-low submitted',round(sub[0]-a[4]/1e6,3),'ms after preceding high start')
