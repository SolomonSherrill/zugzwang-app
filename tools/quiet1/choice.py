"""QUIET-1 Q6: the silencing conditions weighed on half A's marks (round A). No engine. python tools/quiet1/choice.py"""
import sys
import collections  # noqa: F401

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])
import chess
from tools.quiet1 import marks as M, verdict as V, common as Q
key,ans=M.answers('A')
R={i:[M.majority(list(ans[i].values()),q) for q in range(2)] for i in key}
import tools.quiet1.families as F
def hitpiece(r,u,line=None):
    b=chess.Board(r['fen']); a=F.after(b,u); m=chess.Move.from_uci(u)
    return [chess.square_name(s) for s in chess.scan_forward(a.attacks_mask(m.to_square)&a.occupied_co[a.turn]) if a.piece_type_at(s) not in (1,6)]
def show(n,ids):
    print(f"{n:44s} n {len(ids):3d} true {sum(R[i][0] for i in ids)} reason {sum(R[i][1] for i in ids)}")
for f in V.FAMILIES:
    ids=[i for i in key if key[i]['fam']==f]; show(f,ids)
    for g in V.FAMILIES:
        if g!=f:
            s=[i for i in ids if g in V.holds(key[i])]
            if s: show('   also '+g,s)
    show('   none else',[i for i in ids if V.holds(key[i])==[f]])
c=[i for i in key if key[i]['fam']=='centre']
show('centre, no piece hit',[i for i in c if not hitpiece(key[i],key[i]['a'][0])])
def hascentre(r):
    b=chess.Board(r['fen']); c=b.turn
    return any((s//8 if c else 7-s//8)>=3 and s%8 in(3,4) for s in b.pieces(1,c))
show('centre, no own centre pawn before',[i for i in c if not hascentre(key[i])])
show('centre, both',[i for i in c if not hascentre(key[i]) and not hitpiece(key[i],key[i]['a'][0])])
b=[i for i in key if key[i]['fam']=='break']
show('break no piece hit',[i for i in b if not hitpiece(key[i],key[i]['a'][0])]); show('break piece hit',[i for i in b if hitpiece(key[i],key[i]['a'][0])])
show('break with centre',[i for i in b if key[i]['f']['pawn']['b']['centre']])
d=[i for i in key if key[i]['fam']=='develop']
for k in('castles','develops','frees'): show('develop '+k,[i for i in d if key[i]['f']['develop']['b']['kind']==k])
def ptype(r,u): return chess.Board(r['fen']).piece_type_at(chess.Move.from_uci(u).from_square)
for k in range(1,7): show('develop, played piece %d'%k,[i for i in d if ptype(key[i],key[i]['b'][0])==k])
d=[i for i in key if key[i]['fam']=='driven']
def same(r):
    dd=r['f']['driven']; p0=chess.Board(r['fen']); pb=F.after(p0,r['a'][0]); m=chess.Move.from_uci(r['b'][1])
    if m not in pb.legal_moves: return False
    ab=F.after(pb,r['b'][1]); s=chess.parse_square(dd['target_sq'])
    return any(ab.piece_type_at(t)and ab.color_at(t)==p0.turn and F.NAME[ab.piece_type_at(t)]==dd['target'] for t in chess.scan_forward(ab.attacks_mask(m.to_square)))
show('driven, own',[i for i in d if key[i]['f']['driven']['own']]); show('driven, not own',[i for i in d if not key[i]['f']['driven']['own']])
show('driven, not same after B',[i for i in d if not same(key[i])]); show('driven, answer a check',[i for i in d if '+' in key[i]['f']['driven']['answer_san']])
t=[i for i in key if key[i]['fam']=='tempo']
for h in('moves','guards'): show('tempo '+h,[i for i in t if key[i]['f']['tempo']['b']['how']==h])
for cc in(True,False): show('tempo counter %s'%cc,[i for i in t if key[i]['f']['tempo']['b'].get('counter')==cc])
show('tempo capture/hanging',[i for i in t if key[i]['f']['tempo']['b']['kind'] in('capture','hanging')])
for x in(.05,.1,.15,.2,.3): show('tempo force>=%s'%x,[i for i in t if key[i]['f']['tempo']['b']['force']>=x])
for p in Q.PHASES: show('tempo '+p,[i for i in t if key[i]['phase']==p])
sq=[i for i in key if key[i]['fam']=='square']; show('square rook',[i for i in sq if key[i]['f']['square']['b']['piece']=='rook'])
s=[i for i in key if key[i]['fam']=='stop']; show('stop illegal',[i for i in s if key[i]['f']['stop']['illegal']]); show('stop s>=.7',[i for i in s if key[i]['f']['stop']['without']>=.7*key[i]['y']]); show('stop worse>=.1',[i for i in s if key[i]['f']['stop']['illegal'] or key[i]['f']['stop']['worse']>=.1])
show('stop no piece hit/no tempo',[i for i in s if not hitpiece(key[i],key[i]['a'][0]) and not key[i]['f']['tempo']['b']])
