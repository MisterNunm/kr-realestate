import sys
from collections import Counter, defaultdict
sys.path.insert(0,'.')
from pathlib import Path
from pipeline.commute import national_roads as n
sp=n.read_speeds(next(Path('d').rglob('speeds.csv.gz')))
n.download_roads(Path('d/roads.zip'))
import csv,gzip
reg={}
with gzip.open(next(Path('d').rglob('speeds.csv.gz')),'rt') as f:
    r=csv.reader(f);next(r)
    for row in r: reg[row[1]]=row[0]
print('REG', Counter((v,k[:3]) for k,v in reg.items()).most_common(120))
ids=set(); box={}; cnt=Counter(); names=defaultdict(Counter)
from pyproj import Transformer
t=Transformer.from_crs(5186,4326,always_xy=True).transform
for rec,pts in n.road_records(Path('d/roads.zip')):
    i=rec['LINK_ID']; ids.add(i)
    a=i[:3]; cnt[a]+=1
    if cnt[a]%15==1:
        x,y=pts()[0]; b=box.setdefault(a,[x,y,x,y]); b[:]=[min(b[0],x),min(b[1],y),max(b[2],x),max(b[3],y)]
    names[a][rec['ROAD_NAME']]+=1
print('MISSING', Counter(i[:3] for i in sp if i not in ids).most_common(60))
have=Counter(i[:3] for i in sp if i in ids)
for a in sorted(cnt):
    lo=t(*box[a][:2]); hi=t(*box[a][2:])
    if lo[0]<127.9 and hi[0]>124.5 and hi[1]>36.85 and lo[1]<38.4:
        print('AREA',a,cnt[a],have[a],[round(v,2) for v in (*lo,*hi)],[k for k,_ in names[a].most_common(5)])
