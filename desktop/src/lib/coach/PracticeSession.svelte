<script lang="ts">
  /**
   * A Practice session (COACH-2 C; COACH.md "COACH-2: the spec", rulings CP1, 1, 5, 6; mockups MinimalCoachPractice*):
   * today's queue from practice_session, one position at a time. "Find the move" (a missed chance, the position before
   * the move) or "Spot the threat" (a threat allowed, the position before the move that allowed it); a transfer probe
   * says "A new position, not from your games." The theme stays hidden until the answer. Any good move counts: the
   * move is judged as Try it judges (judge_move, core/retry.py), then practice_answer appends the attempt to the log
   * (append-only) and says Right or Not quite, the sentence, the theme, "One of your focus themes" where it is one, and
   * when it comes back. Hint marks the piece to move with a green square and says so (UX-2 B, his read of UX-1 item 5: the
   * quieter hint on purpose; an arrow would give the answer away); Show the answer counts as not known. "Earlier this session"
   * lists the answered ones.
   */
  import { onDestroy, onMount } from 'svelte'
  import { Chess } from 'chess.js'
  import type { Key } from 'chessground/types'
  import { uciArrow, type Mark } from '../board/marks'
  import Board from '../Board.svelte'
  import { uciOf, type PromotionPiece } from '../board/promotion'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import ResultDot from '../puzzles/ResultDot.svelte'
  import { registerCommands } from '../shell/commands.svelte'
  import { alreadyHandled, ownsEnter } from '../ui/keyTargets'
  import { api, sidecar, type MoveJudgedEvent, type PracticeItem, type PracticeReveal } from '../api'
  import { FORM, minutesLeft, promptText, sideText, sourceParts } from './practiceModel'
  import { PLATFORM } from '../platform'
  import { webBusy } from '../web/webBusyState.svelte'
  import { phone } from '../web/phone.svelte'

  interface Props {
    /** a focus item's key ("threat:fork"): Practise on its card; null for the whole queue */
    group?: string | null
    /** the crumb's title */
    title?: string
    onexit: () => void
    onopengame?: (gameId: number, ply: number) => void
  }
  let { group = null, title = 'Practice', onexit, onopengame }: Props = $props()

  type Phase = 'loading' | 'answering' | 'judging' | 'answered' | 'done' | 'error'
  let phase = $state<Phase>('loading')
  let items = $state<PracticeItem[]>([])
  let idx = $state(0)
  let secondsEach = $state(30)
  let session: string | null = null
  let errorText = $state('')
  let reveal = $state<PracticeReveal | null>(null)
  let answered = $state<{ item: PracticeItem; reveal: PracticeReveal }[]>([])
  let hint = $state(false)
  let flipped = $state(false)
  let shownFen = $state('')
  let lastMove = $state<[Key, Key] | null>(null)
  let t0 = 0

  const item = $derived(items[idx] ?? null)
  const orientation = $derived<'white' | 'black'>(item ? (flipped ? (item.side === 'white' ? 'black' : 'white') : item.side) : 'white')
  const chessOf = (fen: string) => {
    try {
      return new Chess(fen)
    } catch {
      return null
    }
  }
  const boardChess = $derived(shownFen ? chessOf(shownFen) : null)
  const dests = $derived.by(() => {
    const map = new Map<Key, Key[]>()
    if (!boardChess || phase !== 'answering') return map
    for (const m of boardChess.moves({ verbose: true })) {
      const arr = map.get(m.from as Key) ?? []
      arr.push(m.to as Key)
      map.set(m.from as Key, arr)
    }
    return map
  })
  const turnColor = $derived<'white' | 'black'>(shownFen.split(' ')[1] === 'b' ? 'black' : 'white')
  const check = $derived(!!boardChess?.inCheck())
  const shapes = $derived.by<Mark[]>(() => {
    if (!item) return []
    if (reveal && reveal.verdict === 'notQuite') {
      const u = reveal.answerUci
      return [uciArrow(u, 'green')]
    }
    if (hint && item.hintSquare && phase === 'answering') return [{ kind: 'square', sq: item.hintSquare as Key, color: 'green' }]
    return []
  })
  const left = $derived(Math.max(0, items.length - idx - (phase === 'answered' ? 1 : 0)))
  const src = $derived(item ? sourceParts(item) : null)

  // WEB-1b C2, C5 (website): an item on the board and not yet answered is work a hand-over or a reload would cut short
  $effect(() => {
    if (PLATFORM !== 'web') return
    webBusy.practice = phase === 'answering' || phase === 'judging'
    return () => {
      webBusy.practice = false
    }
  })

  // the board fills its column (as Puzzles' does)
  let section: HTMLElement | undefined = $state()
  let boardPx = $state(560)
  /** WEB-1c C2: a phone on its side (the phone rule's landscape half) */
  let land = $state(false)
  onMount(() => {
    const ro = new ResizeObserver(() => {
      if (!section) return
      const r = section.getBoundingClientRect()
      // WEB-1c C2 (WB12): on a phone the board is the screen's width (the page scrolls under it if it must)
      land = phone.on && window.innerWidth > window.innerHeight
      // on its side the lines above and under the board take what they need (one row or two) and the board the rest of the height
      const linesH = [...section.querySelectorAll('.col > .line')].reduce((a, e) => a + e.getBoundingClientRect().height, 0)
      boardPx = phone.on && land ? Math.max(120, Math.floor(Math.min(r.width - 16, r.height - (linesH || 56) - 8) / 8) * 8) : phone.on ? Math.max(200, Math.floor((r.width - 8) / 8) * 8) : Math.max(240, Math.floor(Math.min(r.width - 56, r.height - 44 - 80) / 8) * 8)
    })
    if (section) {
      ro.observe(section)
      // a line that grows to two rows (a longer move or name) sizes the board again
      for (const l of section.querySelectorAll('.col > .line')) ro.observe(l)
    }
    return () => ro.disconnect()
  })

  function show(i: number) {
    idx = i
    reveal = null
    hint = false
    lastMove = null
    const it = items[i]
    if (!it) {
      phase = 'done'
      return
    }
    shownFen = it.fen
    phase = 'answering'
    t0 = Date.now()
  }

  async function start() {
    phase = 'loading'
    try {
      const s = await api.practiceSession(group ?? undefined)
      items = s.items
      secondsEach = s.secondsEach
      session = s.session
      show(0)
    } catch (e) {
      errorText = e instanceof Error ? e.message : String(e)
      phase = 'error'
    }
  }

  // judge_move answers with a token; the verdict arrives as move_judged
  const waiting = new Map<number, (e: MoveJudgedEvent) => void>()
  const early = new Map<number, MoveJudgedEvent>()
  const onJudged = (d: Record<string, unknown>) => {
    const e = d as unknown as MoveJudgedEvent
    const w = waiting.get(e.token)
    if (w) {
      waiting.delete(e.token)
      w(e)
    } else early.set(e.token, e)
  }
  function verdict(token: number): Promise<MoveJudgedEvent> {
    const got = early.get(token)
    if (got) {
      early.delete(token)
      return Promise.resolve(got)
    }
    return new Promise((res) => waiting.set(token, res))
  }

  async function onUserMove(orig: Key, dest: Key, promotion?: PromotionPiece) {
    if (!item || phase !== 'answering') return
    const it = item
    const uci = uciOf(orig, dest, promotion)
    const took = Date.now() - t0
    const c = chessOf(it.fen)
    if (c) {
      try {
        c.move({ from: orig, to: dest, promotion })
        shownFen = c.fen()
        lastMove = [orig, dest]
      } catch {
        /* the board allowed only legal moves */
      }
    }
    phase = 'judging'
    try {
      const { token } = await api.judgeMove(it.fen, uci)
      const v = await verdict(token)
      if (v.error) throw new Error(v.error)
      reveal = await api.practiceAnswer({
        item_id: it.id, answer_uci: uci, correct: !!v.accepted, time_ms: took, hint, revealed: false,
        loss: typeof v.loss === 'number' ? v.loss : null, session,
      })
      answered = [...answered, { item: it, reveal }]
      phase = 'answered'
    } catch (e) {
      errorText = e instanceof Error ? e.message : String(e)
      shownFen = it.fen
      lastMove = null
      phase = 'error'
    }
  }

  async function showAnswer() {
    if (!item || phase !== 'answering') return
    const it = item
    phase = 'judging'
    try {
      reveal = await api.practiceAnswer({
        item_id: it.id, answer_uci: null, correct: false, time_ms: Date.now() - t0, hint, revealed: true, loss: null, session,
      })
      answered = [...answered, { item: it, reveal }]
      phase = 'answered'
    } catch (e) {
      errorText = e instanceof Error ? e.message : String(e)
      phase = 'error'
    }
  }

  function next() {
    if (phase === 'answered') show(idx + 1)
  }
  function retry() {
    if (items.length && item) show(idx)
    else void start()
  }

  function onKey(e: KeyboardEvent) {
    if (alreadyHandled(e) || e.metaKey || e.ctrlKey || e.altKey) return
    if (e.key === 'Enter' && phase === 'answered' && !ownsEnter(e.target as HTMLElement | null)) {
      e.preventDefault()
      next()
    } else if ((e.key === 'h' || e.key === 'H') && phase === 'answering') {
      e.preventDefault()
      hint = true
    } else if ((e.key === 'f' || e.key === 'F') && phase !== 'loading') {
      e.preventDefault()
      flipped = !flipped
    }
  }

  let unregister: (() => void) | null = null
  onMount(() => {
    sidecar.on('move_judged', onJudged)
    unregister = registerCommands('practice', () => [
      ...(phase === 'answering' ? [{ id: 'pr-hint', group: 'Actions', label: 'Hint', kbd: 'H', run: () => (hint = true) }] : []),
      ...(phase === 'answered' ? [{ id: 'pr-next', group: 'Actions', label: 'Next position', kbd: '↵', run: next }] : []),
      { id: 'pr-exit', group: 'Actions', label: 'Back to Coach', run: onexit },
    ])
    void start()
  })
  onDestroy(() => {
    sidecar.off('move_judged', onJudged)
    unregister?.()
  })
</script>

<svelte:window onkeydown={onKey} />

<div class="session" class:phone={phone.on} class:land data-state={phase} data-testid="practice">
  <header>
    <div class="crumb">
      <button type="button" class="back" onclick={onexit}>Coach</button>
      <span class="sep" aria-hidden="true">/</span>
      <span class="title" {title}>{title}</span>
    </div>
    <Button kbd="F" onclick={() => (flipped = !flipped)}>Flip</Button>
  </header>

  <div class="body">
    <section class="board-col" aria-label="Board" bind:this={section}>
      <div class="col" style:width="{boardPx}px">
        <div class="line">
          {#if item && item.source === 'game' && item.opponent}<span class="small name" title={item.opponent}>{item.opponent}</span>{/if}
          {#if item && item.oppMove}<span class="small">{item.side === 'white' ? 'Black' : 'White'} played {item.oppMove}</span>{/if}
        </div>
        <div class="board" style:width="{boardPx}px" style:height="{boardPx}px">
          <Board
            fen={shownFen || '8/8/8/8/8/8/8/8 w - - 0 1'}
            {lastMove}
            {turnColor}
            movableColor={phase === 'answering' && item ? item.side : null}
            {dests}
            {check}
            {orientation}
            marks={shapes}
            onmove={onUserMove}
          />
        </div>
        <div class="line">
          {#if item}<span class="you"><span class="swatch {item.side}" aria-hidden="true"></span>You play {item.side === 'white' ? 'White' : 'Black'}</span>{/if}
        </div>
      </div>
    </section>

    <aside aria-label="Practice">
      <div class="top">
        <div class="th">
          <span class="strong">{items.length ? `${Math.min(idx + 1, items.length)} of ${items.length}` : ''}</span>
          <span class="small">{phase === 'done' ? '' : minutesLeft(left, secondsEach)}</span>
        </div>
        <div class="dots" aria-label="This session">
          {#each items as it, i (it.id)}
            {@const a = answered.find((x) => x.item.id === it.id)}
            {#if a}<ResultDot result={a.reveal.verdict === 'right' ? 'solved' : 'missed'} />
            {:else if i === idx && phase !== 'done'}<ResultDot result="current" />
            {:else}<span class="todo" role="img" aria-label="To come"></span>{/if}
          {/each}
        </div>
      </div>

      <div class="prompt">
        {#if phase === 'error'}
          <EmptyState tone="error" sentence={items.length ? 'This position could not be judged.' : "Today's practice could not be read."} sub={errorText} action={{ label: 'Try again', run: retry }} />
        {:else if phase === 'loading'}
          <EmptyState sentence="Reading your practice…" />
        {:else if phase === 'done'}
          {#if items.length === 0}
            <EmptyState sentence="Nothing to practise today." sub="New positions come from the moments you miss in your games." action={{ label: 'Back to Coach', run: onexit }} />
          {:else}
            {@const right = answered.filter((a) => a.reveal.verdict === 'right').length}
            <h2 class="state">Done for today</h2>
            <p>{right} of {answered.length} right. Each comes back when it is due.</p>
            <div class="acts"><Button variant="primary" onclick={onexit}>Back to Coach</Button></div>
          {/if}
        {:else if item}
          <!-- DESIGN-1 C4 (DS-D): the position's prompt fades in as it replaces "Reading your practice…" -->
          <div class="form arrive">{FORM[item.kind]}</div>
          <h2 class="state arrive"><span class="swatch {item.side}" aria-hidden="true"></span>{sideText(item)}</h2>
          <p class="arrive">{promptText(item)}</p>
          {#if src}
            <p class="from">
              {src.before}{#if item.gameId != null && onopengame}<button type="button" class="link name" title={src.name ?? undefined} onclick={() => onopengame?.(item.gameId!, item.ply ?? 0)}>{src.name}</button>{:else}<span class="name" title={src.name ?? undefined}>{src.name}</span>{/if}{src.after}
            </p>
          {/if}
          {#if phase === 'answered' && reveal}
            <div class="verdict arrive" data-verdict={reveal.verdict}>
              <h3 class="state v"><ResultDot result={reveal.verdict === 'right' ? 'solved' : 'missed'} />{reveal.verdict === 'right' ? 'Right' : 'Not quite'}</h3>
              <p>{reveal.sentence}</p>
              <p class="theme"><span class="tname">{reveal.theme}</span>{#if reveal.focus}<span class="tfocus">One of your focus themes</span>{/if}</p>
              <p class="small">{reveal.comesBack}</p>
              <div class="acts">
                <Button variant="primary" kbd="↵" onclick={next}>{idx + 1 < items.length ? 'Next' : 'Finish'}</Button>
                {#if item.gameId != null && onopengame}<Button variant="quiet" onclick={() => onopengame?.(item.gameId!, item.ply ?? 0)}>Open the game</Button>{/if}
              </div>
            </div>
          {:else}
            <p class="small later">The theme shows after you answer.</p>
            <div class="pair">
              <Button kbd="H" disabled={phase !== 'answering' || hint} onclick={() => (hint = true)}>Hint</Button>
              <Button disabled={phase !== 'answering'} onclick={() => void showAnswer()}>Show the answer</Button>
            </div>
            {#if hint && item.hintSquare && phase === 'answering'}<p class="small" data-testid="practice-hint">Hint: the piece to move is marked in green.</p>{/if}
            {#if phase === 'judging'}<p class="small">Checking your move…</p>{/if}
          {/if}
        {/if}
      </div>

      {#if answered.length}
        <div class="earlier">
          <div class="cap">Earlier this session</div>
          <ul>
            {#each [...answered].reverse() as a (a.item.id)}
              <li>
                <ResultDot result={a.reveal.verdict === 'right' ? 'solved' : 'missed'} />
                <span class="clip t2" title={FORM[a.item.kind]}>{FORM[a.item.kind]}</span>
                <span class="clip t3" title={a.reveal.theme}>{a.reveal.theme}</span>
                <span class="when">{a.reveal.dueText}</span>
              </li>
            {/each}
          </ul>
        </div>
      {/if}
    </aside>
  </div>
</div>

<style>
  .session {
    flex: 1;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  header {
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    padding: 0 var(--space-5) 0 var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  .crumb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
  }
  .back {
    background: none;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .back:hover {
    color: var(--text);
  }
  .back:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .sep {
    color: var(--disabled);
  }
  .title {
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .body {
    flex: 1;
    display: flex;
    min-height: 0;
  }
  .board-col {
    flex: 1 1 520px;
    min-width: 0;
    box-sizing: border-box;
    padding: var(--space-6) var(--space-8) var(--space-7);
    display: flex;
    justify-content: center;
    overflow: hidden;
  }
  .col {
    display: flex;
    flex-direction: column;
  }
  .line {
    height: 40px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .small {
    color: var(--text-3);
    font: var(--secondary);
  }
  .you {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    font-weight: 500;
  }
  .swatch {
    width: 14px;
    height: 14px;
    border-radius: var(--radius-board);
    flex: none;
    display: inline-block;
  }
  .swatch.white {
    background: var(--text);
  }
  .swatch.black {
    background: var(--bg);
    box-shadow: inset 0 0 0 1.5px var(--text-2);
  }
  aside {
    flex: 0 1 var(--panel-width);
    min-width: 320px;
    min-height: 0;
    box-sizing: border-box;
    border-left: 1px solid var(--border);
    display: flex;
    flex-direction: column;
  }
  .top {
    flex: none;
    padding: var(--space-5) var(--space-6);
    border-bottom: 1px solid var(--border);
    display: block;                              /* DESIGN-1 C4: one rule (a later .top { display: block } overrode a flex here) */
    min-height: 54px;
  }
  .cap {
    color: var(--text-3);
    font: var(--secondary);
  }
  .prompt {
    flex: none;
    padding: var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  .state {
    margin: 0;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    font: var(--heading);
    font-weight: 500;
  }
  .prompt p {
    margin: var(--space-2) 0 0;
    color: var(--text-2);
  }
  .pair {
    margin-top: var(--space-5);
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
  }
  .acts {
    margin-top: var(--space-5);
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }
  .th {
    display: flex;
    justify-content: space-between;
    margin-bottom: var(--space-3);
  }
  .strong {
    font-weight: 500;
  }
  .dots {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
  .earlier {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: var(--space-4) var(--space-6);
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  .earlier .cap {
    margin-bottom: var(--space-1);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  li {
    display: grid;
    grid-template-columns: 22px minmax(0, 1fr) minmax(0, 1fr) 96px;
    gap: var(--space-3);
    align-items: center;
    padding: var(--space-2) 0;
    border-top: 1px solid var(--divider);
    font-variant-numeric: tabular-nums;
  }

  .board {
    position: relative;
  }
  .todo {
    width: 16px;
    height: 16px;
    border-radius: var(--radius-round);
    flex: none;
    box-shadow: inset 0 0 0 1px var(--border-control);
  }
  .form {
    color: var(--text-3);
    font: var(--secondary);
    margin-bottom: var(--space-2);
  }
  .from {
    color: var(--text-3) !important;
    font: var(--secondary);
    margin-top: var(--space-3) !important;
    min-width: 0;
  }
  .link {
    background: none;
    border: 0;
    padding: 0;
    color: var(--yours);                         /* OPEN-6 E: a text link */
    font: inherit;
    cursor: pointer;
    text-decoration: underline;
    text-underline-offset: 2px;
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .link:hover {
    color: var(--text);
  }
  .name {
    display: inline-block;
    max-width: 180px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    vertical-align: bottom;
  }
  .line .name {
    max-width: 50%;
  }
  .later {
    margin: var(--space-3) 0 0 !important;
  }
  .verdict {
    margin-top: var(--space-5);
    padding-top: var(--space-5);
    border-top: 1px solid var(--border);
  }
  .state.v {
    font: var(--body-strong);
  }
  .theme {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    align-items: center;
  }
  .tname {
    color: var(--text);
    font-weight: 500;
  }
  .tfocus {
    color: var(--text-3);
    font: var(--secondary);
  }
  .clip {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .t2 {
    color: var(--text-2);
  }
  .t3 {
    color: var(--text-3);
  }
  .when {
    text-align: right;
    color: var(--text-3);
    font: var(--secondary);
  }
  /* ── WEB-1c C2 (WB12): Practice on a phone: the board the screen's width first, what to do under it, the answers at the
     bottom in thumb reach; one column that scrolls if it must, the answers kept in view ── */
  .session.phone header {
    padding: 0 var(--space-4) 0 var(--space-5);
  }
  .session.phone header :global(button) {
    min-height: 44px;
    min-width: 44px;
  }
  .session.phone .back {
    min-height: 44px;
    min-width: 44px;
  }
  /* the opponent's name sits in a sentence: its touch area is padded out (44 px tall) without lifting it off the line */
  .session.phone .from .link {
    min-height: 0;
    min-width: 0;
    padding: var(--space-5) var(--space-3);
    margin: calc(-1 * var(--space-5)) calc(-1 * var(--space-3));
    vertical-align: baseline;
  }
  .session.phone .body {
    flex-direction: column;
    overflow-y: auto;
  }
  .session.phone .board-col {
    flex: none;
    padding: 0 var(--space-1);
    overflow: visible;
  }
  .session.phone .line {
    height: auto;
    min-height: 28px;
    box-sizing: border-box;
    padding: var(--space-1) var(--space-3);
    flex-wrap: wrap;
    row-gap: 0;
    flex-shrink: 0;
  }
  .session.phone aside {
    flex: 1 0 auto;
    min-width: 0;
    border-left: 0;
    border-top: 1px solid var(--border);
  }
  .session.phone .top {
    padding: var(--space-3) var(--space-4);
  }
  .session.phone .prompt {
    flex: 1 0 auto;
    display: flex;
    flex-direction: column;
    padding: var(--space-4) var(--space-4) 0;
  }
  .session.phone .pair,
  .session.phone .acts {
    position: sticky;
    bottom: 0;
    margin: auto calc(-1 * var(--space-4)) 0;
    padding: var(--space-3) var(--space-4) var(--space-3);
    background: var(--bg);
    border-top: 1px solid var(--border);
    display: flex;
    gap: var(--space-3);
  }
  .session.phone .pair :global(button),
  .session.phone .acts :global(button) {
    flex: 1;
    min-height: 48px;
  }
  /* WEB-1c C2: a phone on its side keeps the desktop's row, board left and the panel right (as Review's WB8), the board sized by
     the height so it is seen whole */
  .session.phone.land .body {
    flex-direction: row;
    overflow-y: hidden;
  }
  .session.phone.land .board-col {
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
  }
  /* the lines span the column, not only the board, so they stay on one row each; the board centred under them */
  .session.phone.land .col {
    width: auto !important;
    flex: 1 1 auto;
    min-width: 0;
  }
  .session.phone.land .board {
    margin: 0 auto;
  }
  .session.phone.land aside {
    flex: 0 1 380px;
    min-width: 280px;
    border-top: 0;
    border-left: 1px solid var(--border);
    overflow-y: auto;
  }
</style>
