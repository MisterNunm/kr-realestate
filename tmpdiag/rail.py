import sys
sys.path.insert(0,'.')
from pathlib import Path
from pipeline.commute import national as n
n.download(Path('n.xlsx'))
from collections import Counter
c=Counter(); 
for r in n.sheet_rows(Path('n.xlsx')):
    k=str(r[2])
    if '인천' in k and '2' in k or '에버' in k or '용인' in k:
        c[k,str(r[6])]+=1
        if c[k,str(r[6])]<=(12 if '에버' in k or '용인' in k else 6): print('ROW',[str(x)[:260] for x in r])
print('COUNT',c)
