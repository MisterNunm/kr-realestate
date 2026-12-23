import sys;sys.path.insert(0,'.')
from pathlib import Path
from collections import Counter
from pipeline.commute import national as n
n.download(Path('n.xlsx'));c=Counter()
for r in n.sheet_rows(Path('n.xlsx')):
    if '에버' in str(r[2]): c[(str(r[0]),str(r[6]),str(r[3])[:4],str(r[4])[:4],str(r[9])[:160])]+=1
seen={}
for (i,d,a,b,t),v in c.items():
    seen.setdefault((d,a,b,t),[]).append(i)
for k,v in seen.items(): print('ROW',k,len(v),v[0],v[-1])
