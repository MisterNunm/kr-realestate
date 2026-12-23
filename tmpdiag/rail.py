import sys;sys.path.insert(0,'.')
from pathlib import Path
from collections import Counter
from pipeline.commute import national as n
n.download(Path('n.xlsx'));c=Counter()
for r in n.sheet_rows(Path('n.xlsx')):
    if '에버' in str(r[2]) and str(r[6]).startswith('평일'): c[(str(r[3])[:4],str(r[4])[:4],str(r[9])[:160])]+=1
for k in c.items(): print('ROW',k)
