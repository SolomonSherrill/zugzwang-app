/**
 * WHY-NOW-2 E (EXPLANATIONS.md "WHY-NOW-2", Y7; build.SHOW_WHY_NOW, on in every build since SHIP-1 Z4): how "why it works now" joins Review's card. Pure,
 * so both builds are tested: with `show` false every function gives back today's card unchanged.
 *
 * - The sentence takes the card's sentence slot (good_wins, good_mates, or whatever spoke there: `replaced` names it), or is the
 *   card where there is none today; the card's "Why?" trail (today's sentence's evidence) goes with today's sentence.
 * - Its marks, only the board's own (marks.ts): their last move, a grey arrow with the short tip (a knight's an L); the tactic's
 *   pieces as red squares and his checks as dashed yellow arrows, as today's cards draw them; the square that changed, yellow, where
 *   it is not already coloured (the sidecar leaves it out there). They are true on the board after `uci`: for his good move (G)
 *   the move's own board ("after", step 0); for a missed chance (C) the board after the missed move, the card's line's first step
 *   ("before", 1): today's card's line where it starts with the missed move, else the missed move's stored line (the answer's
 *   `line`) takes the card's line.
 * - Today's marks on that board go (they drew today's sentence); its line's other steps keep theirs.
 */
import type { CardMark, ExplainCard, MoveWhyNow } from '../api'

/** Review's key: the game, the run shown, the ply */
export const whyNowKey = (gameId: number, runId: number | null | undefined, ply: number) => `w:${gameId}:${runId ?? ''}:${ply}`

/** the answer, where it says a sentence and the build shows it */
export function whyNowSaid(w: MoveWhyNow | null | undefined, show: boolean): (MoveWhyNow & { sentence: string }) | null {
  return show && w && !w.pending && !w.none && !w.error && typeof w.sentence === 'string' && w.sentence ? (w as MoveWhyNow & { sentence: string }) : null
}

/** the board the answer's marks are on, in the card's terms, or null (a missed chance whose card line does not start with it) */
export function whyNowBoard(w: MoveWhyNow, card: ExplainCard | null): { position: 'before' | 'after'; step: number } | null {
  if (w.kind !== 'C') return { position: 'after', step: 0 }
  const l = card?.line
  return l && l.root === 'before' && l.ucis[0] === w.uci ? { position: 'before', step: 1 } : null
}

/** the answer's marks as card marks, on their board */
export function whyNowMarks(w: MoveWhyNow, where: { position: 'before' | 'after'; step: number }): CardMark[] {
  const m = w.marks
  if (!m) return []
  const out: CardMark[] = []
  if (m.their && m.their.length >= 4)
    out.push({ kind: 'arrow', from: m.their.slice(0, 2), to: m.their.slice(2, 4), color: 'grey', dashed: false, short: true, field: 'why_now.their', ...where })
  for (const [from, to] of m.check ?? []) out.push({ kind: 'arrow', from, to, color: 'yellow', dashed: true, field: 'why_now.check', ...where })
  for (const sq of m.red ?? []) out.push({ kind: 'square', sq, color: 'red', field: 'why_now.tactic', ...where })
  if (m.yellow) out.push({ kind: 'square', sq: m.yellow, color: 'yellow', field: 'why_now.changed', ...where })
  return out
}

/** Today's card with "why it works now" in its sentence's slot (or as the card); today's card while the answer is pending, says
 *  nothing, or the build does not show it. */
export function cardWithWhyNow(card: ExplainCard | null, w: MoveWhyNow | null | undefined, show: boolean): ExplainCard | null {
  const said = whyNowSaid(w, show)
  if (!said) return card
  const today: ExplainCard = card ?? { source: 'why_now', sentence: '', grey: null, marks: [], line: null, fen: '' }
  // a missed chance whose card line is not the missed move's: the missed move's line, without today's marks on that line
  const own = said.kind === 'C' && !whyNowBoard(said, card) && said.line ? said.line : null
  const base: ExplainCard = own ? { ...today, line: own, marks: today.marks.filter((mk) => (mk.position ?? 'after') === 'after' && (mk.step ?? 0) === 0) } : today
  const where = whyNowBoard(said, base)
  const on = (mk: CardMark) => (mk.position ?? 'after') === (where?.position ?? 'after') && (mk.step ?? 0) === (where?.step ?? 0)
  // today's own-board marks always go (they drew today's sentence); on a missed chance's line board too, where ours are drawn
  const kept = base.marks.filter((mk) => !((mk.position ?? 'after') === 'after' && (mk.step ?? 0) === 0) && !(where && on(mk)))
  return {
    ...base,
    source: 'why_now',
    replaced: card?.source ?? null,
    sentence: said.sentence,
    grey: null,
    why: null,
    marks: [...kept, ...(where ? whyNowMarks(said, where) : [])],
  }
}
