"""QUIET-1 Q6: conditions weighed on rounds A and 1h together, for round 2. No engine. Run at commit 'round 2 rules' parent's rules."""
import sys; sys.path.insert(0, __file__.rsplit('/tools/', 1)[0])
import chess
from tools.quiet1 import marks as M, verdict as V, common as Q, families as F
rows=[]
_,c=M.answers('1c')
for rnd in('A','1h'):
    key,ans=M.answers(rnd)
    for i,r in key.items():
        if r['fam'] in V.RULES['speaks'] and not V.silenced(r,r['fam']):
            vs=list(ans[i].values()); rows.append((rnd,r,M.majority(vs,0),M.majority(vs,1),c[i]['m1'][1]=='yes' if rnd=='1h' else None))
def show(n,s):
    a=[x for x in s if x[0]=='A']; h=[x for x in s if x[0]=='1h']
    print(f"{n:58s} n {len(s):3d} true {sum(x[2] for x in s)}/{len(s)} reason {sum(x[3] for x in s)/max(1,len(s)):.2f} | A {sum(x[3] for x in a)}/{len(a)} | 1h {sum(x[3] for x in h)}/{len(h)} orig {sum(x[4] for x in h)}")
def pt(r,k): return chess.Board(r['fen']).piece_type_at(chess.Move.from_uci(r[k][0]).from_square)
def share(r): return (r['f']['stop']['without'] or 0)/r['y']
T=[x for x in rows if x[1]['fam']=='tempo']
def psame(r):
    p0=chess.Board(r['fen']);a=F.after(p0,r['b'][0]);t=r['f']['tempo']['b'];u=chess.Move.from_uci(r['b'][0]).to_square
    return any(s in t['targets'] for s in chess.scan_forward(a.attacks_mask(u)))
def direct(r):
    p0=chess.Board(r['fen']);a=F.after(p0,r['a'][0]);t=r['f']['tempo']['b'];u=chess.Move.from_uci(r['a'][0]).to_square
    return any(s in t['targets'] for s in chess.scan_forward(a.attacks_mask(u)))
def flank(r): return pt(r,'a')==1 and chess.square_file(chess.Move.from_uci(r['a'][0]).to_square) in(0,1,6,7)
C={'share<.5':lambda r:share(r)<.5,'share<.35':lambda r:share(r)<.35,'share<.2':lambda r:share(r)<.2,'not rook':lambda r:r['f']['tempo']['b'].get('target')!='rook','P not same':lambda r:not psame(r),'direct':direct,'not flank pawn':lambda r:not flank(r),'not flank x bishop':lambda r:not(flank(r) and r['f']['tempo']['b'].get('target')=='bishop'),'fork/..':lambda r:not direct(r)}
for k,g in C.items(): show('tempo '+k,[x for x in T if g(x[1])])
for ks in(['share<.5','not rook','P not same'],['share<.35','not rook','P not same'],['share<.5','not rook','P not same','not flank x bishop'],['share<.35','not rook','P not same','not flank x bishop'],['share<.5','not rook','P not same','not flank x bishop','direct'],['share<.35','not rook','P not same','not flank x bishop','direct'],['share<.35','not rook','P not same','not flank pawn','direct']):
    show('tempo '+' + '.join(ks),[x for x in T if all(C[k](x[1]) for k in ks)])
D=[x for x in rows if x[1]['fam']=='driven']
def own(r): return r['f']['driven']['own']
def loud(r): return V.hits_piece(chess.Board(r['fen']),r['a'][0]) or V.h_break(r) or V.h_tempo(r)
G={'own':own,'B not loud':lambda r:not loud(r),'minor':lambda r:r['f']['driven']['target'] in('knight','bishop'),'not endgame':lambda r:r['phase']!='endgame','B not pawn':lambda r:pt(r,'a')!=1,'knight/queen':lambda r:r['f']['driven']['target'] in('knight','queen'),'pawn hits':lambda r:chess.Board(r['fen']) and F.after(chess.Board(r['fen']),r['b'][0]).piece_type_at(chess.Move.from_uci(r['b'][1]).from_square)==1,'back/home':lambda r:r['f']['driven']['back'],'direct r':lambda r: chess.parse_square(r['f']['driven']['target_sq']) in chess.SquareSet(F.after(F.after(chess.Board(r['fen']),r['b'][0]),r['b'][1]).attacks_mask(chess.Move.from_uci(r['b'][1]).to_square)),'share>.2':lambda r:share(r)>.2}
for k,g in G.items(): show('driven '+k,[x for x in D if g(x[1])])
for ks in(['own','B not loud'],['own','B not loud','not endgame'],['own','B not loud','minor','not endgame'],['B not loud','not endgame'],['own','not endgame'],['own','B not pawn'],['own','B not loud','B not pawn']): show('driven '+' + '.join(ks),[x for x in D if all(G[k](x[1]) for k in ks)])
B=[x for x in rows if x[1]['fam']=='break']
def ek(r):
    b=chess.Board(r['fen']); return chess.square_file(b.king(not b.turn)) in(3,4)
def frees(r):
    p0=chess.Board(r['fen']);a=F.after(p0,r['a'][0]); return any(F.reach(a,s)-F.reach(p0,s)>=2 for s in p0.pieces(3,p0.turn))
H={'not endgame':lambda r:r['phase']!='endgame','P nothing':lambda r:r['f']['develop']['p'] is None,'king there':ek,'king not there':lambda r:not ek(r),'frees bishop':frees,'no free':lambda r:not frees(r),'share<.5':lambda r:share(r)<.5,'y<.1':lambda r:r['y']<.1,'P driven':V.h_driven,'not P driven':lambda r:not V.h_driven(r)}
for k,g in H.items(): show('break '+k,[x for x in B if g(x[1])])
