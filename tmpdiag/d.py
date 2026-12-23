import sys,re,math;sys.path.insert(0,'.')
from collections import Counter,defaultdict
from buildings import sources as s
if not s.reachable(): sys.exit(0)
n,raw=s.portal_file('15067528');r=s.rows(raw);print('OUT',n,len(r),r[:2])
cap=[x for x in r if 36.85<float(x.get('위도') or 0)<38.4 and 126<float(x.get('경도') or 0)<127.95]
print('OUT box',len(cap),Counter((x.get('도시명'),x.get('관리도시명'),x['정류장번호'][:3]) for x in cap).most_common(70))
print('OUT date',Counter(x.get('정보수집일') for x in cap).most_common(4))
print('OUT odd',[x['정류장명'] for x in cap if '(' in x['정류장명']][:80])
print('OUT words',Counter(m for x in cap for m in re.findall(r'\(([^)]{1,6})\)',x['정류장명'])).most_common(60))
import json,urllib.request,subprocess,gzip
from pathlib import Path
rail=json.loads(gzip.decompress(Path('rail.json.gz').read_bytes()))['stations']
st=s.portal_standard('15013205');print('OUT std',len(st),st[0]);print('OUT lines',Counter(x['노선명'] for x in st).most_common(90)); print('OUT dates',Counter(x.get('데이터기준일자') for x in st).most_common(8))
def m(a,b,c,d): return 6371000*math.hypot(math.radians(d-b)*math.cos(math.radians(a)),math.radians(c-a))
off=[];miss=[]
for x in st:
    try: la,lo=float(x['역위도']),float(x['역경도'])
    except Exception: continue
    if not(36.7<la<38.3 and 126.3<lo<128): continue
    nm=re.sub(r'\(.*?\)','',x['역사명']).strip();nm=nm if nm.endswith('역') else nm+'역'
    near=min((m(la,lo,q['lat'],q['lng']),q['name']) for q in rail); same=[m(la,lo,q['lat'],q['lng']) for q in rail if q['name'].split('(')[0]==nm]
    if same: off.append((round(min(same)),nm,x['노선명']))
    else: miss.append((nm,x['노선명'],round(near[0]),near[1]))
print('OUT missing',len(miss),miss); off.sort(); print('OUT offsets',len(off),off[len(off)//2],off[len(off)*9//10],off[-50:])
