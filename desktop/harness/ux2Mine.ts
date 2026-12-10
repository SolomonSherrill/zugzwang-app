/** UX-2 C "This is my game" (ux2/mine): the before and after states on the real app (harness/ux1Audit.ts; review/scratch/ux2/fixes-mine.md).
 *   cd desktop && ZUGZWANG_DATA_DIR=<env>/data UX1_STATES=harness/ux2Mine.ts UX1_NO_SCREENS=1 UX1_SIZES=1440x900 node harness/ux1Audit.ts <dbdir> <out>
 * The PGNs pasted are two games of the copy (<dbdir>/anon.db, read by sqlite3 at run time): MATCHED, whose White is the linked
 * Chess.com username (set through realMain's ?chesscom=, read from the copy, never written here), and OTHER, an "Opponent NNNN"
 * game pasted with no username linked. Each act logs what it found (the audit's stdout); an act whose control is not there
 * (the before set) does nothing for that step.
 */
import { execFileSync } from 'node:child_process'
import { resolve } from 'node:path'
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'

const DB = resolve(process.argv[2] ?? '.', 'anon.db')
const MATCHED = Number(process.env.UX2_MINE_GAME ?? 3755)
/** a ply of MATCHED whose card speaks to him ("Black allows you to win a rook…", read in the copy by rpc_explain_move) */
const PLY = Number(process.env.UX2_MINE_PLY ?? 35)
const OTHER = Number(process.env.UX2_MINE_OTHER ?? 3756)
const pgnOf = (id: number) => execFileSync('sqlite3', [DB, `SELECT pgn FROM games WHERE id = ${id}`], { encoding: 'utf8' }).trim()
const header = (pgn: string, tag: string) => new RegExp('^\\[' + tag + ' "([^"]*)"\\]', 'm').exec(pgn)?.[1] ?? ''
const matchedPgn = pgnOf(MATCHED)
const otherPgn = pgnOf(OTHER)
/** the linked username for the shot: the matched game's White, from the copy */
const linked = '&chesscom=' + encodeURIComponent(header(matchedPgn, 'White'))

const DIALOG = '[role="dialog"], dialog[open], [aria-modal="true"]'
const SWITCH = '[role="switch"]'
const seq = (...fs: ((p: Page) => Promise<void>)[]) => async (p: Page) => { for (const f of fs) await f(p) }
const wait = (ms: number) => async (p: Page) => { await p.waitForTimeout(ms) }
const say = (name: string, sel: string) => async (p: Page) => {
  const t = await p.locator(sel).first().innerText({ timeout: 3000 }).catch(() => '(none)')
  console.log('  ' + name + ': ' + t.replace(/\s+/g, ' ').slice(0, 200))
}
const sayAttr = (name: string, sel: string, attr: string) => async (p: Page) => {
  const n = await p.locator(sel).count()
  const v = n ? await p.locator(sel).first().getAttribute(attr) : '(no element)'
  console.log('  ' + name + ': ' + v)
}
const paste = (text: string) => async (p: Page) => { await p.locator(DIALOG).locator('textarea').first().fill(text); await p.waitForTimeout(700) }
const openPosition = async (p: Page) => { await p.getByRole('button', { name: /^Analyse a (game|position)$/ }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }
const openImport = async (p: Page) => { await p.locator('header button', { hasText: 'Import PGN' }).first().click({ timeout: 8000 }); await p.waitForTimeout(600) }
/** Review's switch turned off (none before UX-2 C: nothing happens) */
const switchOff = async (p: Page) => {
  const s = p.locator(SWITCH, { hasText: 'This is my game' })
  if (!(await s.count())) { console.log('  switch: (none)'); return }
  if ((await s.first().getAttribute('aria-checked')) === 'true') await s.first().click()
  // the sidecar answers, then Review reads the game again: wait for the switch to say off (at most 20 s)
  for (let i = 0; i < 80 && (await s.first().getAttribute('aria-checked')) !== 'false'; i++) await p.waitForTimeout(250)
  await p.waitForTimeout(1200)
}
/** Review's Moves tab (the card is on it), the focus taken off the tab */
const movesTab = async (p: Page) => { await p.locator('[role="tab"]', { hasText: 'Moves' }).first().click({ timeout: 8000 }); await p.waitForTimeout(1200); await p.evaluate(() => (document.activeElement as HTMLElement | null)?.blur()) }
const toGames = async (p: Page) => { await p.locator('nav').getByText('Games', { exact: true }).first().click({ timeout: 8000 }); await p.waitForTimeout(1500) }
const CARD = '[data-testid="card-sentence"]'
const ROW = `[data-game-id="${OTHER}"]`

const states: State[] = [
  // C1: Analyse a position with a whole game's PGN pasted (the matched game, his username linked): "Analyse the game", the switch on
  { name: 'i01-position-pgn', url: 'real.html?screen=home' + linked, scope: DIALOG, mark: '[role="dialog"]',
    act: seq(openPosition, paste(matchedPgn), say('dialog', '[role="dialog"]'), sayAttr('switch', '[role="dialog"] ' + SWITCH, 'aria-checked')) },
  // C2: Import PGN with one game pasted, no username linked: the switch off
  { name: 'i02-import', url: 'real.html?screen=games', scope: DIALOG, mark: '[role="dialog"]',
    act: seq(openImport, paste(otherPgn), say('dialog', '[role="dialog"]'), sayAttr('switch', '[role="dialog"] ' + SWITCH, 'aria-checked')) },
  // C3: Review with the switch on (his game: the card says "you")
  { name: 'i03-review-on', url: `real.html?screen=review&game=${MATCHED}&ply=${PLY}`, mark: SWITCH,
    act: seq(movesTab, sayAttr('switch', SWITCH, 'aria-checked'), say('card', CARD)) },
  // C3: the same game with the switch turned off: the card in the sides' names
  { name: 'i03-review-off', url: `real.html?screen=review&game=${MATCHED}&ply=${PLY}`, mark: SWITCH,
    act: seq(movesTab, switchOff, sayAttr('switch', SWITCH, 'aria-checked'), say('card', CARD)) },
  // C4: a game turned off in Review, then Games: its row says "Not yours"
  { name: 'i04-games-row', url: `real.html?screen=review&game=${OTHER}`, mark: ROW,
    act: seq(wait(800), switchOff, toGames, say('row tag', ROW + ' [data-testid="not-yours"]'), sayAttr('rows not yours', '[data-testid="not-yours"]', 'data-testid')) },
]
export default states
