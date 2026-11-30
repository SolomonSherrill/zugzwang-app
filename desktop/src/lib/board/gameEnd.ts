/**
 * Game end on the board (BOARD-1 B6, R9GameEnd): badges on both kings' squares, the winner's crown and the loser's
 * # (mate), flag (resigned) or clock (time); ½ on both in a draw. The losing king tips over (90°) at mate and
 * resignation only. Setting "Badges and king tips over / Badges only / Off"; reduced motion gives badges only.
 * Pure: tested in Node (gameEnd.test.ts).
 */
import type { Key } from 'chessground/types'
import type { GameEnd } from '../prefsModel'

export type EndBadge = 'crown' | 'mate' | 'resign' | 'time' | 'draw' | 'lost'

export interface GameOver {
  result: '1-0' | '0-1' | '1/2-1/2'
  /** the termination as Play's and the Friends server's records name it */
  termination?: string | null
}

export type EndHow = 'mate' | 'resign' | 'time' | 'other'

export function endHow(termination: string | null | undefined): EndHow {
  const t = (termination ?? '').toLowerCase()
  if (t === 'checkmate' || t === 'mate') return 'mate'
  if (t === 'resign' || t === 'resignation' || t === 'resigned') return 'resign'
  if (t === 'timeout' || t === 'time' || t === 'flag' || t === 'time_forfeit') return 'time'
  return 'other'
}

/** Both kings' squares, from the board part of a FEN. */
export function kingSquares(fen: string): { white: Key | null; black: Key | null } {
  const rows = fen.split(' ')[0].split('/')
  const out: { white: Key | null; black: Key | null } = { white: null, black: null }
  rows.forEach((row, i) => {
    let f = 0
    for (const ch of row) {
      if (/\d/.test(ch)) f += Number(ch)
      else {
        const sq = (String.fromCharCode(97 + f) + String(8 - i)) as Key
        if (ch === 'K') out.white = sq
        if (ch === 'k') out.black = sq
        f++
      }
    }
  })
  return out
}

export interface EndView {
  badges: { sq: Key; badge: EndBadge; color: 'white' | 'black' }[]
  /** the king that tips over, or null */
  tip: 'white' | 'black' | null
}

export function gameEndView(over: GameOver | null, fen: string, mode: GameEnd, reduced: boolean): EndView {
  if (!over || mode === 'off') return { badges: [], tip: null }
  const k = kingSquares(fen)
  const badges: EndView['badges'] = []
  if (over.result === '1/2-1/2') {
    if (k.white) badges.push({ sq: k.white, badge: 'draw', color: 'white' })
    if (k.black) badges.push({ sq: k.black, badge: 'draw', color: 'black' })
    return { badges, tip: null }
  }
  const winner = over.result === '1-0' ? 'white' : 'black'
  const loser = winner === 'white' ? 'black' : 'white'
  const how = endHow(over.termination)
  const lostBadge: EndBadge = how === 'mate' ? 'mate' : how === 'resign' ? 'resign' : how === 'time' ? 'time' : 'lost'
  if (k[winner]) badges.push({ sq: k[winner]!, badge: 'crown', color: winner })
  if (k[loser]) badges.push({ sq: k[loser]!, badge: lostBadge, color: loser })
  const tip = mode === 'tip' && !reduced && (how === 'mate' || how === 'resign') ? loser : null
  return { badges, tip }
}

/** A result string read from a PGN or a game record, or null for one still going. */
export function asResult(r: string | null | undefined): GameOver['result'] | null {
  return r === '1-0' || r === '0-1' || r === '1/2-1/2' ? r : null
}
