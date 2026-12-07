/**
 * Check my line (CHECK-1 B3, B4; CHECK.md): the state Review and Analysis share. The screen tells it each move it makes
 * (`moved`, with where the move came from) and gives it a `LineHost` to move the board; it asks "Check this line?",
 * holds the card (the line, Undo, "Let them answer", a typed move, the note, the four expectations), sends the check,
 * and holds the result (CK1). The verdict comes from the sidecar (`check_line` → `line_checked`); nothing here judges.
 */
import { api, sidecar, type LineAnswerEvent, type LineCheckedEvent, type LineExpect } from '../api'
import { SHOW_LINE_CHECK } from '../build'
import { prefs, setPref } from '../prefs.svelte'
import { asks, endFen, readTyped, samePosition, theirMove, track, type Built, type LineMove, type Origin } from './checkModel'

export interface LineHost {
  screen: 'review' | 'analysis'
  gameId?: () => number | null
  /** the board's position now */
  boardFen: () => string
  /** the board is off the main line (a variation) */
  offMain: () => boolean
  /** the game's ply the line starts after (Review), else null */
  ply?: () => number | null
  /** play these UCI moves from the board's position (as a dragged move is played: into the variation tree) */
  play: (ucis: string[], origin: Origin) => Promise<void>
  /** step the board back one move (the move stays in the tree) */
  back: () => void
  /** where the board is, to come back to */
  mark: () => unknown
  restore: (m: unknown) => void
}

export type Mode = 'idle' | 'card' | 'checking' | 'result'

export class LineCheck {
  mode = $state<Mode>('idle')
  built = $state<Built | null>(null)
  dismissed = $state<Set<number>>(new Set())
  note = $state('')
  typed = $state('')
  typedError = $state<string | null>(null)
  error = $state<string | null>(null)
  result = $state<LineCheckedEvent | null>(null)
  /** "Let them answer": waiting, or the answer last played (their best, Maia's move beside it) */
  answering = $state(false)
  answered = $state<{ afterLen: number; best: { uci: string; san: string }; maia: { uci: string; san: string; p: number } | null; played: 'best' | 'maia' } | null>(null)
  private ids = 0
  private token = 0
  private answerToken = 0
  private lineEnd: unknown = null

  /** `enabled` false (SHOW_LINE_CHECK off: no build since FIX-2 C; CHECK-2 B had it off in a packaged build) makes it inert: no
   *  line is tracked, nothing asks, the card never opens and no check or answer is sent. */
  constructor(
    private host: LineHost,
    readonly enabled: boolean = SHOW_LINE_CHECK,
  ) {}

  // ── what the screen tells it ──

  /** A move made from `fenBefore`: from the board (it extends or starts his line) or not (it ends the line). */
  moved(fenBefore: string, m: LineMove, origin: Origin): void {
    if (!this.enabled || this.mode === 'checking') return
    const was = this.built
    const next = track(this.built, fenBefore, m, origin, () => ++this.ids)
    if (this.mode === 'card') {
      // in the card every move he plays joins the line; anything else leaves it as it is
      if (next && was && next.id === was.id) this.built = next
      return
    }
    if (this.mode === 'result') return
    this.built = next
  }

  /** A line put on the board by something other than his moves (a card's "Show the line"): it ends his line. */
  interrupt(): void {
    if (this.mode === 'idle') this.built = null
  }

  /** "Check this line?" shows (in the card's place); never once he chose "Don't ask again" (FIX-2 C: Settings → Review's
   *  "Ask to check lines I play" brings it back; L and ⌘K still open the card). */
  get asking(): boolean {
    return this.mode === 'idle' && prefs.askLineCheck && asks(this.built, this.host.boardFen(), this.host.offMain(), this.dismissed)
  }

  /** The card or the result is open (Esc closes it; L and R belong to it). */
  get open(): boolean {
    return this.mode !== 'idle'
  }

  /** B4: what Analysis hides from "Check it" until the result (the engine lines, the arrow, the eval bar, the line's labels) */
  get hiding(): boolean {
    return this.mode === 'card' || this.mode === 'checking'
  }

  get canAnswer(): boolean {
    return this.enabled && this.mode === 'card' && !this.answering && theirMove(this.built)
  }

  // ── the question and the card ──

  /** "Check it" or L: the card, with the line (L before a move: the line starts at the board's position). */
  openCard(): void {
    if (!this.enabled || this.mode === 'checking') return
    const fen = this.host.boardFen()
    // L with no line of his ending on the board: the card from the board's position
    if (!this.built || !samePosition(endFen(this.built), fen)) this.built = { id: ++this.ids, startFen: fen, moves: [] }
    this.mode = 'card'
    this.result = null
    this.error = null
    this.typedError = null
  }

  notNow(): void {
    if (this.built) this.dismissed = new Set([...this.dismissed, this.built.id])
  }

  /** FIX-2 C, "Don't ask again": the question stops appearing, kept across restarts (the preferences); L and ⌘K still check. */
  dontAsk(): void {
    this.notNow()
    setPref('askLineCheck', false)
  }

  /** Esc, or Done: the card or the result closes; this line does not ask again. */
  close(): void {
    if (this.mode === 'idle') return
    if (this.mode === 'checking') void api.checkCancel().catch(() => {})
    this.token = 0
    this.notNow()
    this.mode = 'idle'
    this.result = null
    this.answered = null
    this.answering = false
  }

  undo(): void {
    if (this.mode !== 'card' || !this.built || !this.built.moves.length) return
    this.built = { ...this.built, moves: this.built.moves.slice(0, -1) }
    if (this.answered && this.answered.afterLen > this.built.moves.length) this.answered = null
    this.host.back()
  }

  /** R: their best defence played into the line; what most players at their level play shown beside it. */
  async answer(): Promise<void> {
    if (!this.canAnswer || !this.built) return
    this.answering = true
    this.error = null
    try {
      this.answerToken = (await api.checkAnswer(endFen(this.built), this.host.screen, this.host.gameId?.() ?? null)).token
    } catch (e) {
      this.answering = false
      this.error = e instanceof Error ? e.message : String(e)
    }
  }

  private onAnswer = async (d: Record<string, unknown>) => {
    const e = d as unknown as LineAnswerEvent
    if (!this.answering || e.token !== this.answerToken) return
    this.answering = false
    if (e.error || !e.move || !e.san) {
      this.error = e.error ?? 'No reply: the game is over in this position.'
      return
    }
    const best = { uci: e.move, san: e.san }
    const maia = e.maia ? { uci: e.maia.move, san: e.maia.san, p: e.maia.p } : null
    await this.host.play([best.uci], 'board')
    this.answered = { afterLen: this.built?.moves.length ?? 0, best, maia, played: 'best' }
  }

  /** Maia's move instead of their best (the card's "Most players at their level play …"). */
  async playMaia(): Promise<void> {
    const a = this.answered
    if (!a || !a.maia || a.played === 'maia' || !this.built || this.built.moves.length !== a.afterLen) return
    this.built = { ...this.built, moves: this.built.moves.slice(0, -1) }
    this.host.back()
    await this.host.play([a.maia.uci], 'board')
    this.answered = { ...a, played: 'maia' }
  }

  /** A typed move: read against the legal moves, then played as a move on the board. */
  async playTyped(): Promise<void> {
    if (this.mode !== 'card' || !this.built) return
    const r = readTyped(endFen(this.built), this.typed)
    if (!r.ok) {
      this.typedError = r.message
      return
    }
    this.typedError = null
    this.typed = ''
    await this.host.play([r.uci], 'board')
  }

  // ── the check ──

  async check(expect: LineExpect): Promise<void> {
    if (!this.enabled || this.mode !== 'card' || !this.built || !this.built.moves.length) return
    this.mode = 'checking'
    this.error = null
    this.lineEnd = this.host.mark()
    try {
      this.token = (
        await api.checkLine({
          startFen: this.built.startFen, moves: this.built.moves.map((m) => m.uci), expect, note: this.note,
          screen: this.host.screen, gameId: this.host.gameId?.() ?? null, ply: this.host.ply?.() ?? null,
        })
      ).token
    } catch (e) {
      this.mode = 'card'
      this.error = e instanceof Error ? e.message : String(e)
    }
  }

  private onChecked = (d: Record<string, unknown>) => {
    const e = d as unknown as LineCheckedEvent
    if (this.mode !== 'checking' || e.token !== this.token) return
    if (e.error) {
      this.mode = 'card'
      this.error = e.error
      return
    }
    this.result = e
    this.mode = 'result'
    // the board goes to the position the verdict's marks are true on (the move that breaks, the reply it assumes)
    const n = this.built?.moves.length ?? 0
    // "why not that?" (one move, Not sure): the position before it, his move and the best one drawn there (CK2); clearly
    // worse with a refutation: the position after his move, the refutation drawn in red there (as in CK1)
    const red = (e.marks ?? []).find((m) => m.colour === 'red')
    const redAt = red ? (this.built?.moves.findIndex((m) => m.fen.split(' ').slice(0, 4).join(' ') === red.fen.split(' ').slice(0, 4).join(' ')) ?? -1) + 1 : 0
    const k =
      e.verdict === 'breaks' && e.at != null ? e.at + 1
      // CHECK-2: the position after the move it could not settle
      : e.verdict === 'unclear' && e.at != null ? e.at + 1
      : e.verdict === 'assumes' && e.at != null ? e.at
      : e.verdict === 'worse' ? redAt
      : e.verdict === 'about' ? 0
      : n
    for (let i = n; i > k; i--) this.host.back()
  }

  /** "Show <the better move>": its line into the move list, from the line's position it starts at. */
  async show(): Promise<void> {
    const s = this.result?.show
    if (!s || !this.built) return
    const n = this.built.moves.length
    this.host.restore(this.lineEnd)
    for (let i = n; i > s.fromIndex; i--) this.host.back()
    await this.host.play(s.moves, 'other')
  }

  /** "Edit my line": back to the card, the line kept, the board at its end. */
  edit(): void {
    if (this.mode !== 'result') return
    this.host.restore(this.lineEnd)
    this.result = null
    this.mode = 'card'
  }

  done(): void {
    this.close()
  }

  /** Under the board while the result shows and the board is on one of his line's moves: "Your line, k of n" (k the
   * moves played to here); null in card mode, at the line's start (the screen's own count, as CK2 draws it: "9 of 36")
   * and off the line (Variation, or the game's count). */
  lineWhere(fen: string): string | null {
    if (this.mode !== 'result' || !this.built) return null
    const b = this.built
    const k = b.moves.findIndex((m) => samePosition(m.fen, fen)) + 1
    return k > 0 ? `Your line, ${k} of ${b.moves.length}` : null
  }

  /** The verdict's marks true on the board now. */
  marksOn(fen: string): NonNullable<LineCheckedEvent['marks']> {
    const same = (a: string) => a.split(' ').slice(0, 4).join(' ') === fen.split(' ').slice(0, 4).join(' ')
    return this.mode === 'result' ? (this.result?.marks ?? []).filter((m) => same(m.fen)) : []
  }

  /** A new game or position: forget the line. */
  reset(): void {
    this.close()
    this.built = null
    this.dismissed = new Set()
    this.note = ''
  }

  attach(): () => void {
    if (!this.enabled) return () => {}
    sidecar.on('line_checked', this.onChecked)
    sidecar.on('line_answer', this.onAnswer)
    return () => {
      sidecar.off('line_checked', this.onChecked)
      sidecar.off('line_answer', this.onAnswer)
    }
  }
}
