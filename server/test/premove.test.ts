/** BOARD-1 B4 (P5, replacing FRIENDS-2 decided item 5; several queued since the owner's ruling of 2026-11-29): premoves
 *  against a friend are the client's alone. The client queues moves while the opponent thinks and, when the opponent's
 *  state arrives, sends the first as an ordinary move if it is still legal (desktop/src/lib/board/premove.ts, the same rule as `stillLegal` below), or cancels it and sends nothing.
 *  Through the Worker's test client: the premove lands at the new ply and is accepted; a cancelled one leaves the game
 *  waiting for White. The server is unchanged. */
import { Chess } from 'chess.js'
import { describe, expect, it } from 'vitest'
import { signup, type Live } from './helpers'

let seq = 0
async function started() {
  const n = ++seq
  const ha = 'pm' + n, hb = 'pn' + n
  const a = await signup(ha)
  const b = await signup(hb)
  const r = await a.send('POST', '/v1/requests', { handle: hb })
  await b.send('POST', `/v1/requests/${r.body.id}/accept`)
  await a.send('POST', '/v1/heartbeat')
  await b.send('POST', '/v1/heartbeat')
  const la = await a.live('/v1/live')
  const lb = await b.live('/v1/live')
  await la.next((m) => m.t === 'hello')
  await lb.next((m) => m.t === 'hello')
  const c = await a.send('POST', '/v1/challenges', { handle: hb, tc: '5+0', colour: 'white' })
  await lb.next((m) => m.t === 'challenge')
  const acc = await b.send('POST', `/v1/challenges/${c.body.challenge.id}/accept`)
  const id = acc.body.game.id as string
  const white = await a.live(`/v1/games/${id}/live`)
  const black = await b.live(`/v1/games/${id}/live`)
  await white.next((m) => m.t === 'state')
  await black.next((m) => m.t === 'state')
  return { white, black }
}

/** desktop/src/lib/board/premove.ts premoveLegal */
const stillLegal = (fen: string, orig: string, dest: string) =>
  new Chess(fen).moves({ verbose: true }).some((m) => m.from === orig && m.to === dest)

/** The client's step when the opponent's move arrives: the queued premove, sent if still legal. */
function onOpponentMove(state: Record<string, unknown>, queued: string, side: Live): boolean {
  if (!stillLegal(String(state.fen), queued.slice(0, 2), queued.slice(2, 4))) return false
  side.send({ t: 'move', uci: queued, ply: (state.moves as string[]).length })
  return true
}

describe('premoves against a friend (BOARD-1 B4)', () => {
  it('a premove queued during the reply is sent when the reply arrives and is accepted at the new ply', async () => {
    const { white, black } = await started()
    white.send({ t: 'move', uci: 'e2e4', ply: 0 })
    await white.next((x) => x.t === 'state' && x.moves.length === 1)
    await black.next((x) => x.t === 'state' && x.moves.length === 1)
    const queued = 'g1f3' // queued while Black thinks
    black.send({ t: 'move', uci: 'c7c5', ply: 1 })
    const after = await white.next((x) => x.t === 'state' && x.moves.length === 2)
    expect(onOpponentMove(after, queued, white)).toBe(true)
    const s = await white.next((x) => x.t === 'state' && x.moves.length === 3)
    expect(s.moves).toEqual(['e2e4', 'c7c5', 'g1f3'])
    expect(s.turn).toBe('black')
  })

  it('a premove the reply made illegal is cancelled: nothing is sent, and the game waits for White', async () => {
    const { white, black } = await started()
    white.send({ t: 'move', uci: 'e2e4', ply: 0 })
    await white.next((x) => x.t === 'state' && x.moves.length === 1)
    await black.next((x) => x.t === 'state' && x.moves.length === 1)
    const queued = 'e4d5' // exd5, but Black answers c5: nothing on d5
    black.send({ t: 'move', uci: 'c7c5', ply: 1 })
    const after = await white.next((x) => x.t === 'state' && x.moves.length === 2)
    expect(onOpponentMove(after, queued, white)).toBe(false)
    // an ordinary move afterwards is still taken at the same ply: nothing was queued on the server
    white.send({ t: 'move', uci: 'g1f3', ply: 2 })
    const s = await white.next((x) => x.t === 'state' && x.moves.length === 3)
    expect(s.moves).toEqual(['e2e4', 'c7c5', 'g1f3'])
  })
})
