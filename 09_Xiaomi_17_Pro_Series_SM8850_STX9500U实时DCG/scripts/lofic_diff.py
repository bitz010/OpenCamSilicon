import csv,difflib,itertools,json,struct
from pathlib import Path
r=Path(__file__).resolve().parent/'analysis'
files=sorted((r/'decoded').glob('*stx9500u*')); pairs=[(1,3),(3,4),(11,12),(17,18),(26,27),(4,6),(4,12),(4,18),(4,27),(4,38),(23,27)]
mode_groups={'DCG+LOFIC_transport':(4,12,18,27),'single_14bit_comparison':(3,11,17,26,14,29),'plain_binned_comparison':(1,9,15,23,24),'dual_RAW10_comparison':(6,7,20,21)}

def key(w):return w['address'],w['addrType'],w['dataType'],w['operation']
def sig(w):return tuple(w['values']),w['delayMs']
def seq(t):return [(key(w),sig(w)) for w in t['writes']]
def dff(a,b):
    aa=a['writes'];bb=b['writes'];s=difflib.SequenceMatcher(None,[key(w) for w in aa],[key(w) for w in bb],autojunk=False)
    for op,i,j,k,l in s.get_opcodes():
        if op=='equal':
            for w,v in zip(aa[i:j],bb[k:l],strict=True):
                if sig(w)!=sig(v):yield 'change',w,v
        else:
            for w in aa[i:j]:yield 'remove',w,None
            for v in bb[k:l]:yield 'add',None,v

def hx(n):return f'0x{n:X}' if n is not None else ''
def val(w):return ' '.join(f'{v:02X}' for v in w['values']) if w else ''
def selected(t):
    a={}
    for w in t['writes']:a.setdefault(w['address'],[]).extend(w['values'])
    return a

items=[json.loads(p.read_text(encoding='utf-8')) for p in files]
allinfo={}
with (r/'stx9500u-mode-diffs.tsv').open('w',newline='',encoding='utf-8') as fd:
    out=csv.writer(fd,delimiter='\t');out.writerow(['module','modeA','modeB','table','event','register','A_value','B_value','A_record_offset','B_record_offset','A_values_offset','B_values_offset'])
    for f,rec in zip(files,items,strict=True):
        drv=rec['SensorDriverData'];ms={m['resIndex']:m for m in drv['resolutionData']}
        for i,j in pairs:
            for field in ('resSettings','registerListsA0','registerListsA8'):
                a=ms[i][field];b=ms[j][field]
                if field=='resSettings':a,b=[a],[b]
                for k,(x,y) in enumerate(itertools.zip_longest(a,b,fillvalue={'writes':[]})):
                    for op,u,v in dff(x,y):
                        out.writerow([f.name,i,j,f'{field}[{k}]',op,hx((u or v)['address']),val(u),val(v),hx(u['fileOffset']) if u else '',hx(v['fileOffset']) if v else '',hx(u['valueFileOffset']) if u else '',hx(v['valueFileOffset']) if v else ''])
        modes={str(m):{'registerCount':ms[m]['resSettings']['count'],'modeOffset':hx(ms[m]['fileOffset']),'tableOffset':hx(ms[m]['resSettings']['fileOffset']),'streams':[(hx(s['dataFormat']),s['bitWidth'],s['width'],s['height'],s['headerWord4'],s['streamTypeRaw']) for s in ms[m]['streams']], 'modeClassValues':ms[m]['modeClassValues'],'auxA0':[{hx(a):v for a,v in selected(t).items()} for t in ms[m]['registerListsA0']], 'auxA8':[{hx(a):v for a,v in selected(t).items()} for t in ms[m]['registerListsA8']]} for m in range(len(ms))}
        chain={k:[(hx(w['address']),val(w),w['operation'],hx(w['fileOffset'])) for w in t['writes']] for k,t in drv['additionalSensorRegisterTables'].items()}
        print(f.name,'init',[(t['count'],hx(t['fileOffset'])) for t in drv['initSettings']], 'array',drv['activeArray'],'extra',chain)
        d={i:selected(m['resSettings']) for i,m in ms.items()}; allinfo[f.name]={'modes':modes,'registerDiffGroups':{}}
        print('pairs register diffs: ',[(i,j,sum(1 for _ in dff(ms[i]['resSettings'],ms[j]['resSettings']))) for i,j in pairs])
        cs=mode_groups['DCG+LOFIC_transport']; controls=(1,3,9,11,15,17,23,26,29)
        for a in sorted(set.intersection(*(set(d[i]) for i in cs))):
            if len({tuple(d[i][a]) for i in cs})==1 and all(d[i][a]!=d[cs[0]][a] for i in controls if a in d[i]) and all(a in d[i] for i in controls):
                allinfo[f.name]['registerDiffGroups'][hx(a)]={str(i):d[i][a] for i in sorted(set(cs+controls))}
        print('common four dual-transport vs nine controls:',len(allinfo[f.name]['registerDiffGroups']))
        for a in (0x0100,0x3200,0x3208,0x3209,0x320a,0x320b,0x320c,0x320d,0x320e,0x320f,0x326d,0x3220,0x3230,0x3231,0x3250,0x36e9,0x37f9,0x3e00,0x3e04,0x3e50,0x3e80,0x4509,0x4800,0x4816,0x481b,0x4837,0x5000):
            print(hx(a),' '.join(f'M{i}='+','.join(f'{x:02X}' for x in d[i].get(a,[])) for i in (1,3,4,11,12,17,18,26,27,29)))
first,second=[x['SensorDriverData'] for x in items];diff=[]
for a,b in zip(first['resolutionData'],second['resolutionData'],strict=True):
    for field in ('resSettings','registerListsA0','registerListsA8'):
        aa,bb=([a[field]],[b[field]]) if field=='resSettings' else (a[field],b[field]);
        if list(map(seq,aa))!=list(map(seq,bb)):diff.append((a['resIndex'],field))
print('OFILM vs SUNNY differing mode-table/aux pairs:',diff,'init equal:',list(map(seq,first['initSettings']))==list(map(seq,second['initSettings'])))
(r/'stx9500u-mode-details.json').write_text(json.dumps(allinfo,indent=2),encoding='utf-8')
