"""WHY-NOW-2 F: his read, 10 good moves and 10 missed chances (EXPLANATIONS.md "WHY-NOW-2", Y8). No engine. The run ends here.

    python tools/whynow2/read.py > review/scratch/whynow2/read.set.txt
    # writes .work/design/reads/WHY-NOW-2-read.html and review/reads/WHY-NOW-2-read.md

The 20: half B, none from a game any marker round drew (WHY-NOW's rounds 1 and 2, his WHY-NOW read, WHY-NOW-2 D's sets) or a WHY-NOW-2
checker named; one per game (a game G draws is not drawn again for C); by Y6's order, sha1("whynow2-item:" + game + ":" + ply + ":" + kind);
each with its sentence under today's rules (`rules.FIXES`, `C_FIXES` and `D_FIXES` on, the stored mate given: what the app says). Both sets
passed D, so every card is in the app (dev builds). Each card: a board stepping from the position before their move through their move and
his move (or the move he missed) along the stored line, the card's marks drawn on the board after it as the app draws them (their last move a
grey arrow with the short tip, the tactic's pieces red, his checks dashed yellow, the changed square yellow; the legend's lines); a second
board "Had they not moved" (their move taken back, he to move). His answers: ok / partly / wrong, worth saying yes / no, a note, kept in the
browser across a reload; "Copy my answers". His bars per set: 9 of 10 ok, 8 of 10 worth saying. Checked headless in Chromium and WebKit by
tools/whynow2/read_check.cjs.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.cost2 import read as RD2  # noqa: E402
from tools.whynow import read as RD1  # noqa: E402
from tools.whynow2 import common as C  # noqa: E402
from tools.whynow2 import marks as MK  # noqa: E402

STORE = "whynow2-read-v1"
N = {"G": 10, "C": 10}
SAID_D = C.DATA / "said_d.jsonl"
READ_SET = C.SCRATCH / "read.set.txt"
QUESTION = ("Each card is a move from one of your games, or a move you missed, with the sentence Review's card will say in its place: what "
            "your opponent's last move changed that made the tactic work now. The board under it steps through their move and yours, and "
            "on the board after your move it draws what the app draws: their last move (grey arrow), the pieces the tactic hits (red), "
            "a check (dashed yellow), the square that changed (yellow). The study played the same move with their move taken back; a "
            "sentence is said only where it was illegal there, would have been a mistake there, or won less there. For each card: is the "
            "sentence true (ok, partly, wrong), and is it worth saying (yes, no)? Add a note where you like.")
GREY, RED, YELLOW = "#3F3F46", "#F87171", "#FACC15"         # desktop/src/lib/board/marks.ts MARK_HEX


def seen(keys: set[str]) -> set[str]:
    """Y8: the games any marker round or his WHY-NOW read drew, and the games a checker named (not F's own set)."""
    out = set()
    for p in (MK.OLD / "marks.set.txt", MK.OLD / "marks2.set.txt", MK.OLD / "read.set.txt"):
        out |= MK.keys_in(p)
    for kind in ("G", "C"):
        out |= MK.keys_in(MK.set_path(1, kind))
    return out | MK.checker_games(keys)


def draw(items: list[dict]) -> dict[str, list[dict]]:
    no = seen({x["key"] for x in items})
    games: set[str] = set()
    out = {}
    for kind in ("G", "C"):
        xs = []
        for it in sorted((x for x in items if x["kind"] == kind and x["half"] == 1), key=lambda x: C.item_order(x["key"], x["ply"], x["kind"])):
            if it["key"] in no or it["key"] in games:
                continue
            games.add(it["key"])
            xs.append(it)
            if len(xs) == N[kind]:
                break
        out[kind] = xs
    return out


def app_marks(it: dict) -> dict:
    """The card's marks as the app draws them (whyNowModel.ts): arrows [from, to, colour, short, dashed], squares [square, colour]."""
    m = it["marks"]
    arrows = [[m["their"][:2], m["their"][2:4], GREY, True, False]] if m.get("their") else []
    arrows += [[a, b, YELLOW, False, True] for a, b in m.get("check", [])]
    # cardMarks (cardModel.ts): an arrow is short where it says so (their last move) or where another arrow ends on the same square
    into: dict = {}
    for a in arrows:
        into[a[1]] = into.get(a[1], 0) + 1
    arrows = [[f, t, col, short or into[t] > 1, dash] for f, t, col, short, dash in arrows]
    squares = [[MK.SQ(s), RED] for s in m.get("red", [])] + ([[MK.SQ(m["yellow"]), YELLOW]] if m.get("yellow") is not None else [])
    legend = (["their last move"] if m.get("their") else []) + (["check"] if m.get("check") else []) \
        + (["attacked squares"] if m.get("red") else []) + (["what changed"] if m.get("yellow") is not None else [])
    return {"arrows": arrows, "squares": squares, "legend": legend}


def card_data(it: dict) -> dict:
    d = RD1.card_data(it)
    first = d["lines"][0]
    first["name"] = "Their move, then yours" if it["kind"] == "G" else "Their move, then the move you missed"
    first["steps"][2]["marks"] = app_marks(it)          # the board after his move (G) or the missed move (C): where the app draws them
    first["sub"] += "; the card's marks on the board after " + ("your move" if it["kind"] == "G" else "the move you missed")
    return d


def card_html(i: int, it: dict) -> str:
    s = RD1.card_html(i, it)
    s = s.replace('<div class="bl">The sentence</div>', '<div class="bl">The card in Review (dev builds)</div>')
    s = s.replace('A move with a purple border is one the sentence names.</div>',
                  'A move with a purple border is one the sentence names.</div><div class="lgd"></div>')
    return s


#: the page's additions: an SVG over the board for the card's marks, drawn as Board.svelte draws them (marks.ts's arrowGeometry and
#: dashedShaft ported line for line: a short tip, a knight's L, a check's dashes laid out from the head back; arrows 0.88, a check 1; squares 42 %)
CSS = (".stp .bd{position:relative}.stp svg.mk{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}"
       ".lgd{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:8px;color:var(--mut);font-size:12px}.lgd span.sw{display:inline-block;"
       "width:14px;height:4px;margin-right:5px;vertical-align:middle;border-radius:2px}.lgd span.sw.sq{height:12px;width:12px;opacity:.72}")
JS_DRAW = r"""
const SHORT_TIP=.3,SHORT_HEAD=.75,HEAD_LEN=27.3/78,HEAD_HALF=19.5/78,START_OFFSET=14/78,STROKE=13/78,DASH=24/78,GAP=12/78,DASH_UNDER_HEAD=3/78;
function ctr(q,flip){const f=q.charCodeAt(0)-97,r=q.charCodeAt(1)-49;return flip?{x:7-f+.5,y:r+.5}:{x:f+.5,y:7-r+.5};}
function tw(a,b,d){const L=Math.hypot(b.x-a.x,b.y-a.y)||1;return {x:a.x+(b.x-a.x)/L*d,y:a.y+(b.y-a.y)/L*d};}
function headAt(base,tip,s){const L=Math.hypot(tip.x-base.x,tip.y-base.y)||1,nx=-(tip.y-base.y)/L,ny=(tip.x-base.x)/L,h=HEAD_HALF*s;
 return [tip,{x:base.x+nx*h,y:base.y+ny*h},{x:base.x-nx*h,y:base.y-ny*h}];}
function geom(from,to,flip,short){const a=ctr(from,flip),c=ctr(to,flip),df=Math.abs(from.charCodeAt(0)-to.charCodeAt(0)),dr=Math.abs(from.charCodeAt(1)-to.charCodeAt(1));
 const s=short?SHORT_HEAD:1;if((df===1&&dr===2)||(df===2&&dr===1)){const el=df===2?{x:c.x,y:a.y}:{x:a.x,y:c.y};const tip=short?tw(c,el,SHORT_TIP):c;
  const st=tw(a,el,START_OFFSET),base=tw(tip,el,HEAD_LEN*s);return {shaft:[st,el,base],head:headAt(base,tip,s),tip};}
 const tip=short?tw(c,a,SHORT_TIP):c,st=tw(a,c,START_OFFSET),base=tw(tip,a,HEAD_LEN*s);return {shaft:[st,base],head:headAt(base,tip,s),tip};}
function dashed(g){const S=100,pts=g.shaft.map(p=>({...p})),n=pts.length;pts[n-1]=tw(pts[n-1],g.tip,DASH_UNDER_HEAD);pts.reverse();
 const seg=i=>Math.hypot(pts[i].x-pts[i-1].x,pts[i].y-pts[i-1].y),fm=v=>(v*S).toFixed(2);
 const d=pts.map((p,i)=>(i?'L':'M')+(p.x*S).toFixed(2)+' '+(p.y*S).toFixed(2)).join(' ');
 if(pts.length===2){const len=seg(1),k=Math.max(1,Math.round((len+GAP)/(DASH+GAP))),f=len/(k*DASH+(k-1)*GAP);return {d,dash:fm(DASH*f)+' '+fm(GAP*f)};}
 const half=DASH/2+STROKE/2,list=[];const leg=len=>{const room=len-half,k=room>0?Math.round(room/(DASH+GAP)):0,f=k?room/(k*(DASH+GAP)):0;
  return {k,dash:DASH*f,gap:GAP*f,rest:k?half:Math.max(len,0)};};
 const A=leg(seg(1));for(let i=0;i<A.k;i++)list.push(A.dash,A.gap);const B=leg(seg(2));list.push(A.rest+B.rest);for(let i=0;i<B.k;i++)list.push(B.gap,B.dash);
 list.push(10);return {d,dash:list.map(fm).join(' ')};}
// desktop/src/lib/board/marks.ts (arrowGeometry, dashedShaft) and Board.svelte's drawing, in board units x 100
function marksSvg(st,flip){const m=st.marks;if(!m)return '';const S=100;let o='';
 for(const [q,col] of m.squares){const p=ctr(q,flip);o+='<rect x="'+((p.x-.5)*S)+'" y="'+((p.y-.5)*S)+'" width="'+S+'" height="'+S+'" fill="'+col+'" fill-opacity="0.42"/>';}
 for(const [f,t,col,short,dash] of m.arrows){const g=geom(f,t,flip,short),ds=dash?dashed(g):null;
  const dpath=ds?ds.d:g.shaft.map((p,i)=>(i?'L':'M')+(p.x*S).toFixed(2)+' '+(p.y*S).toFixed(2)).join(' ');
  o+='<g opacity="'+(ds?1:.88)+'" data-short="'+(short?1:0)+'"><path d="'+dpath+'" fill="none" stroke="'+col+'" stroke-width="'+(STROKE*S)+'" stroke-linecap="'+(dash?'butt':'round')+'" stroke-linejoin="round"'+(ds?' stroke-dasharray="'+ds.dash+'"':'')+'/>'
   +'<polygon points="'+g.head.map(p=>(p.x*S).toFixed(2)+','+(p.y*S).toFixed(2)).join(' ')+'" fill="'+col+'"/></g>';}
 return '<svg class="mk" viewBox="0 0 800 800" data-arrows="'+m.arrows.length+'" data-squares="'+m.squares.length+'">'+o+'</svg>';}
const LG={'check':['#FACC15','line'],'attacked squares':['#F87171','sq'],'their last move':['#3F3F46','line'],'what changed':['#FACC15','sq']};
"""


def page(rows: list[tuple[int, dict]]) -> str:
    data = {str(i): card_data(it) for i, it in rows}
    key = "\n".join(f"{i}\t{it['key']}\t{it['ply']}\t{it['kind']}" for i, it in rows)
    p = RD2.PAGE
    p = p.replace("<title>COST-2: your read</title>", "<title>WHY-NOW-2: your read</title>")
    p = p.replace("<h1>Your read (COST-2)</h1>", "<h1>Your read (WHY-NOW-2)</h1>")
    p = p.replace("Your bars: 18 of 20 ok, 15 of 20 better. Nothing here is in the app.",
                  "Cards 1 to 10 are good moves, 11 to 20 missed chances. Your bars, per set: 9 of 10 ok, 8 of 10 worth saying. Every card is "
                  "in the app's dev builds; nothing here is in a packaged build.")
    p = p.replace("COST-2 read v1 ({N} moves; id, true, better than today, note)", "WHY-NOW-2 read v1 ({N} moves; id, true, worth saying, note)")
    p = p.replace("'start: before the move'", "'start: before their move'")
    p = p.replace(".bl,.bl2{", ".fig{color:var(--mut);font-size:12.5px;margin-top:6px}" + CSS + ".bl,.bl2{")
    p = p.replace("(function(){const D=__DATA__;", "(function(){const D=__DATA__;" + JS_DRAW)
    # the marks drawn over the board, the legend under the moves, on the step that has them
    p = p.replace("  mvs.innerHTML='';ln.labels.forEach(",
                  "  bd.insertAdjacentHTML('beforeend',marksSvg(st,d.flip));const lg=card.querySelector('.lgd');"
                  "lg.innerHTML=st.marks?st.marks.legend.map(n=>'<span><span class=\"sw '+(LG[n][1]==='sq'?'sq':'')+'\" style=\"background:'+LG[n][0]+'\"></span>'+n+'</span>').join(''):'';\n"
                  "  mvs.innerHTML='';ln.labels.forEach(")
    p = (p.replace("{CARDS}", "".join(card_html(i, it) for i, it in rows)).replace("{N}", str(len(rows)))
         .replace("{QUESTION}", html.escape(QUESTION)).replace("{KEY}", json.dumps(key)).replace("{STORE}", STORE)
         .replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    return p


def main() -> int:
    items = MK.said(d_fixes=True, path=SAID_D)
    got = draw(items)
    rows = [(i + 1, it) for i, it in enumerate(got["G"] + got["C"])]
    out = C.MAIN / ".work" / "design" / "reads" / "WHY-NOW-2-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(rows))
    md = ["# WHY-NOW-2: his read, 10 good moves and 10 missed chances (2026-12-09)", "",
          "**For the owner.** " + QUESTION + " The page, with boards that step through the moves, the card's marks drawn as the app draws them, "
          "and the answers kept across a reload: ~/zugzwang/.work/design/reads/WHY-NOW-2-read.html (\"Copy my answers\"). Your games, half B, "
          "none a marker saw. Cards 1 to 10 are good moves, 11 to 20 missed chances; both sets passed D's markers, so every card is in the "
          "app's dev builds. Your bars, per set: 9 of 10 ok, 8 of 10 worth saying.", "",
          "| # | the move | kind | phase | the sentence | the marks | the test | true | worth saying | note |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for i, it in rows:
        p_now = chess.Board(it["fen"])
        mv = RD1.numbered(p_now, chess.Move.from_uci(it["uci"]))
        url = RD1.link(it["key"])
        mk = app_marks(it)
        marks = "; ".join([f"their last move {a}-{b}" for a, b, col, *_ in mk["arrows"] if col == GREY]
                          + [f"check {a}-{b}" for a, b, col, *_ in mk["arrows"] if col == YELLOW]
                          + [f"red {s}" for s, col in mk["squares"] if col == RED] + [f"yellow {s}" for s, col in mk["squares"] if col == YELLOW])
        md.append(f"| {i} | {f'[{mv}]({url})' if url else mv} (ply {it['ply']}) | {RD1.kind_words(it)} | {it['phase']} | "
                  f"{it['sentence']} | {marks} | {RD1.test_text(it)} |  |  |  |")
    (C.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (C.ROOT / "review" / "reads" / "WHY-NOW-2-read.md").write_text("\n".join(md) + "\n")
    print("# WHY-NOW-2 F (2026-12-09): his read, 10 G and 10 C (half B; games no marker round, his WHY-NOW read or a checker drew or named; "
          "one per game; order sha1(\"whynow2-item:\" + game + \":\" + ply + \":\" + kind)); today's rules (D's fix on); "
          ".work/design/reads/WHY-NOW-2-read.html, review/reads/WHY-NOW-2-read.md")
    for i, it in rows:
        print(f"{i} {it['key']} ply {it['ply']} {it['kind']} {it['phase']} {it['verdict']} {it['change']['kind']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
