"""COST-5 B: half A's settings under the silencing rules as they stand, and the sentences where two changes fit (X7), with their marks.
No engine:  python tools/cost5/grid.py > review/scratch/cost5/choice.out
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402
from tools.cost5 import marks as M  # noqa: E402

mk={}
for rnd in ('A1','A2'):
    xs=M.load(rnd)
    for n,x,t,y,v in M.results(rnd,xs): mk[(x['key'],x['ply'])]=(x['r']['sentence'],t=='true',y)
print('half A, his M5, under the silencing rules as they stand; marks of rounds A1 and A2 (a later round replaces an earlier), %s'%C.now())
for b in (True,False):
    for m in (0.0,0.05,0.10,0.15,0.20):
        xs=M._judged('A',margin=m,best_too=b,later=False)
        got=[mk.get((x['key'],x['ply'])) for x in xs]; g=[q for q in got if q]
        k=len(g); t=sum(q[1] for q in g); y=sum(q[2] for q in g)
        ch=sum(1 for x,q in zip(xs,got) if q and q[0]!=x['r']['sentence'])
        print(f"  margin {m:.2f}, {'their best too' if b else 'the reply only'}: {len(xs)} said, {k} marked ({ch} in other words): true {t}/{k} = {t/k:.3f}, the real reason {y}/{k} = {y/k:.3f}")
print('more than one change that fits (some name the same piece twice)')
def pc(c): return (c['kind'], c.get('a'), c.get('b'), c.get('s'), c.get('t'))
nt=0
for x in M._judged('A'):
    near=[c for c in x['r']['fits'] if c['near']]
    if len(near)>1:
        nt+=1; print(' ',x['key'],x['ply'],mk.get((x['key'],x['ply']),('','?','?'))[1:],[pc(c) for c in near],x['r']['sentence'])
print(f'{nt} sentences')
