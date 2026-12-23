import sys,csv,gzip
from collections import Counter
from pathlib import Path
sys.path.insert(0,'.')
from pipeline.commute import national_roads as n
old={}
with gzip.open(next(Path('d').rglob('speeds.csv.gz')),'rt') as f:
    r=csv.reader(f);next(r)
    for row in r:
        if row[1][:3] in('161','162','168'): old[row[1]]=(row[0],row[2])
n.download_roads(Path('d/roads.zip'))
new={}
for rec,_ in n.road_records(Path('d/roads.zip')):
    if '171'<=rec['LINK_ID'][:3]<='174': new[rec['LINK_ID']]=rec['ROAD_NAME'].strip()
print('N',len(old),len(new),list(old.items())[:5],list(new.items())[:5])
for o in('161','162','168'):
    for a in('171','172','173','174'):
        hit=[(old[i][1],new[a+i[3:]]) for i in old if i[:3]==o and a+i[3:] in new]
        print('MAP',o,a,len(hit),sum(x==y for x,y in hit),hit[:6])
