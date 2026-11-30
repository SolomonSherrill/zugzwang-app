<script lang="ts">
  /**
   * Review: Moves (ruling 2, "Moves records"): the graph with notable-move dots (ruling 5),
   * the engine lines pinned with their depth (best line expanded, the played move's line
   * marked; a click on a move plays the line to it), the scrolling move list with icons and
   * evals from White's side (ruling 4) and the variations explored from it (UI-BUILD-3 C),
   * the result, and the move counts, vertical, you against the opponent.
   */
  import type { ExplainCard, ExplainResult, GameDetail, ReviewExtras } from '../api'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import { spentText } from '../report'
  import { describeTermination } from '../api'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import MovesGraph from './MovesGraph.svelte'
  import { moveReadout } from '../ui/readoutModel'
  import EngineLinesPanel from './EngineLinesPanel.svelte'
  import MoveCard from './MoveCard.svelte'
  import { numberedSans } from './cardModel'
  import MoveGrid from './MoveGrid.svelte'
  import type { LineRow, LinesStatus } from './engineLines'
  import type { VarLine } from './explore'
  import type { NodeId } from '../variations'
  import { QUALITIES, QUALITY } from '../ui/moveQuality'
  import { moveLabel, moveRows, notableDots, sideOfPly, type Side } from './reviewModel'

  interface Props {
    game: GameDetail
    series: (number | null)[]
    names: Record<Side, string>
    you: Side | null
    /** the main-line position (on a variation: the one it leaves from) */
    current: number
    /** the engine lines for the board's position (stored or live), and their state */
    engine: { rows: LineRow[]; status: LinesStatus; depth: number | null; live: boolean; ply: number }
    playedCls: string | null
    /** the variations by the position they leave from, and the variation move on the board */
    lines: Map<number, VarLine[]>
    selectedNode: NodeId | null
    onjump: (position: number) => void
    onnode: (id: NodeId) => void
    onpick: (ucis: string[]) => void
    /** the run shown, for the selected move's explanation (null: the sidecar's default) */
    runId?: number | null
    /** "Flag this" on the selected move's explanation is open (⌘K "Flag this move") */
    flagOpen?: boolean
    /** EXPLAIN-1: the selected move's explanation (its card), fetched by Review, which draws it on the board */
    ex?: ExplainResult | null
    guessing?: boolean
    onreveal?: () => void
    /** the card is drawn: the engine lines collapse to the top line (ruling 4) */
    cardOpen?: boolean
    /** the stepper (ruling 3): the card's line and the move shown (1-based), or null */
    stepper?: { line: NonNullable<ExplainCard['line']>; i: number } | null
    onstep?: () => void
    onstepto?: (i: number) => void
    onstepback?: () => void
    ontry?: (() => void) | null
    onnext?: (() => void) | null
    /** C5 (R9Clocks): the stored clock comments, for the Eval / Time switch */
    extras?: ReviewExtras | null
  }
  let {
    game, series, names, you, current, engine, playedCls, lines, selectedNode, onjump, onnode, onpick,
    runId = null, flagOpen = $bindable(false), ex = null, guessing = false, onreveal, cardOpen = false, stepper = null,
    onstep, onstepto, onstepback, ontry = null, onnext = null, extras = null,
  }: Props = $props()

  const startsWhite = $derived(!game.startFen.includes(' b '))
  const rows = $derived(moveRows(game))
  // C5: Eval / Time over the move list; Time shows each move's time taken (the stored clock comments, increment included)
  // with a thin bar scaled to the game's longest; hidden for a game with no clock data
  let listMode = $state<'eval' | 'time'>('eval')
  const spent = $derived(extras?.clock.spent ?? [])
  const hasTime = $derived(spent.some((x) => x !== null && x !== undefined))
  const longest = $derived(Math.max(0, ...spent.map((x) => x ?? 0)))
  const timeRows = $derived(
    rows.map((r) => ({
      ...r,
      white: r.white ? { ...r.white, eval: spent[r.white.ply] != null ? spentText(spent[r.white.ply]!) : '' } : null,
      black: r.black ? { ...r.black, eval: spent[r.black.ply] != null ? spentText(spent[r.black.ply]!) : '' } : null,
    })),
  )
  const bars = $derived(listMode === 'time' && hasTime && longest > 0 ? new Map(spent.map((x, i) => [i, (x ?? 0) / longest])) : null)
  const who = (s: Side) => (s === you ? 'you' : names[s])
  const dots = $derived(
    notableDots(game).map((d) => ({
      ...d,
      title: `${moveLabel(d.ply, game.plies[d.ply].san, startsWhite)}, ${who(sideOfPly(d.ply, startsWhite))}, ${QUALITY[d.cls].name.toLowerCase()}`,
    })),
  )
  const sans = $derived(game.plies.map((p) => p.san))
  const byPly = $derived(new Map((game.analysis?.moves ?? []).map((m) => [m.ply, m])))
  const readout = $derived((position: number) => moveReadout({ position, sans, moves: byPly, startsWhite, kind: 'eval' }))
  const graphLabel = $derived(
    `Evaluation through the game. ${dots.length} notable moves.${current > 0 ? ` Current position ${moveLabel(current - 1, game.plies[current - 1].san, startsWhite)}.` : ''}`,
  )

  // keep the selected move (or variation move) in view
  let list: HTMLDivElement | undefined = $state()
  $effect(() => {
    void ex
    const sel = selectedNode ? `[data-node="${selectedNode}"]` : current > 0 ? `[data-ply="${current - 1}"]` : null
    if (!list || !sel) return
    const el = list.querySelector<HTMLElement>(sel)
    if (!el) return
    const box = list.getBoundingClientRect()
    const r = el.getBoundingClientRect()
    // Only when it has left the view; centred, so the moves after it show too.
    if (r.top < box.top || r.bottom > box.bottom) el.scrollIntoView({ block: 'center' })
  })

  const counts = $derived(game.analysis?.summary ?? null)
  const cols: Side[] = $derived(you ? [you, you === 'white' ? 'black' : 'white'] : ['white', 'black'])
  const resultText = $derived(
    `${game.result.replace('1/2-1/2', '½–½').replace('-', '–')}${game.termination ? `, ${describeTermination(game.termination).toLowerCase()}` : ''}`,
  )
</script>

<div class="moves">
  {#if series.some((v) => v !== null)}
    <div class="graph">
      <MovesGraph {series} {dots} {current} label={graphLabel} {readout} {onjump} />
    </div>
  {/if}

  {#if game.analysis && current > 0 && !selectedNode}
    <MoveCard
      gameId={game.id}
      ply={current - 1}
      label={moveLabel(current - 1, game.plies[current - 1].san, startsWhite)}
      cls={byPly.get(current - 1)?.classification ?? null}
      {ex}
      {guessing}
      {onreveal}
      {onstep}
      {ontry}
      {onnext}
      bind:flagOpen
    />
  {/if}

  <EngineLinesPanel
    collapsed={cardOpen}
    rows={engine.rows}
    status={engine.status}
    ply={engine.ply}
    {startsWhite}
    depth={engine.depth}
    live={engine.live}
    {playedCls}
    {onpick}
  />

  {#if stepper}
    <section class="stepper" aria-label="The line" data-testid="stepper">
      <div class="sh">
        <span class="st">{stepper.line.label === 'Show the tactic' ? 'Showing the tactic' : 'Showing the line'}</span>
        {#if stepper.line.depth}<span class="sd">Depth {stepper.line.depth}</span>{/if}
        <span class="sbtns">
          <button type="button" aria-label="Previous move in the line" disabled={stepper.i <= 1} onclick={() => onstepto?.(stepper!.i - 1)}>◀</button>
          <button type="button" class="next" aria-label="Next move in the line" disabled={stepper.i >= stepper.line.ucis.length} onclick={() => onstepto?.(stepper!.i + 1)}>▶</button>
        </span>
        <span class="sc">{stepper.i} of {stepper.line.ucis.length}</span>
      </div>
      <div class="chips">
        {#each numberedSans(stepper.line.startFen, stepper.line.sans) as s, i (i)}
          <button type="button" class="chip" class:on={i + 1 === stepper.i} class:past={i + 1 < stepper.i} aria-current={i + 1 === stepper.i ? 'step' : undefined} onclick={() => onstepto?.(i + 1)}>{s}</button>
        {/each}
      </div>
      <button type="button" class="sback" title="Esc" onclick={() => onstepback?.()}>Back to the game</button>
    </section>
  {:else}
  {#if hasTime}
    <div class="lmode" data-testid="list-mode">
      <span class="lmt">Moves</span>
      <SegmentedControl label="Move list shows" bind:value={listMode} options={[{ value: 'eval', label: 'Eval' }, { value: 'time', label: 'Time' }]} />
    </div>
  {/if}
  <div class="scroll" class:divided={cardOpen && !hasTime} bind:this={list}>
    <MoveGrid
      rows={listMode === 'time' && hasTime ? timeRows : rows}
      {bars}
      selectedPly={selectedNode ? null : current > 0 ? current - 1 : null}
      {lines}
      {selectedNode}
      base={startsWhite ? 0 : 1}
      {onjump}
      {onnode}
    />
    <p class="result">{resultText}</p>

    {#if counts}
      <section id="counts" class="counts" aria-label="Move counts">
        <div class="ch">
          <h2>Move counts</h2>
          {#each cols as s (s)}<span title={s === you ? 'You' : names[s]}>{s === you ? 'You' : names[s]}</span>{/each}
        </div>
        {#each QUALITIES as q (q.cls)}
          <div class="crow">
            <span class="cname"><MoveQualityIcon cls={q.cls} size={18} decorative />{q.name}</span>
            {#each cols as s (s)}
              {@const n = counts[s]?.counts?.[q.cls] ?? 0}
              <span class:zero={n === 0}>{n}</span>
            {/each}
          </div>
        {/each}
        <!-- ruling D6 (FIX-B8, GAME_REPORT.md): the labels' help, word for word at depth 14 -->
        <p class="cnote" data-testid="labels-help">Move labels come from the depth-{game.analysis?.depth ?? 14} analysis.</p>
      </section>
    {/if}
  </div>
  {/if}
</div>

<style>
  .stepper {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: 10px 20px;
    border-top: 1px solid var(--border);
  }
  .sh {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
  }
  .st {
    font-weight: 600;
  }
  .sd {
    color: var(--text-3);
    font: var(--secondary);
  }
  .sbtns {
    margin-left: auto;
    display: flex;
    gap: 6px;
  }
  .sbtns button {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--border-strong, #2a2b30);
    border-radius: 7px;
    padding: 9px 14px;
    font-weight: 600;
    cursor: pointer;
  }
  /* R8StepThrough: the next step in the purple accent */
  .sbtns button.next {
    background: #8b8ff8;
    color: #0c0d0f;
    border-color: transparent;
  }
  .sbtns button:disabled {
    opacity: 0.4;
    cursor: default;
  }
  .sc {
    color: var(--text-2);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    background: transparent;
    color: var(--text-3);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .chip.past {
    background: var(--raised, #1c1d21);
    color: var(--text);
    border-color: transparent;
  }
  .chip.on {
    background: #8b8ff8;
    color: #0c0d0f;
    font-weight: 600;
    border-color: transparent;
  }
  .sback {
    margin-top: 14px;
    background: none;
    border: 0;
    color: var(--text-2);
    cursor: pointer;
    padding: 0;
  }
  .sback:hover {
    color: var(--text);
  }
  .moves {
    display: flex;
    flex-direction: column;
    min-height: 0;
    flex: 1;
  }
  .graph {
    flex: none;
    padding: 12px 20px 10px;
    border-bottom: 1px solid var(--border);
  }
  /* a divider between the engine lines and the move list (R8InReview) */
  .scroll.divided {
    border-top: 1px solid var(--border);
    padding-top: 8px;
  }
  .scroll {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: 8px 12px 16px;
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  .result {
    margin: 10px 8px 0;
    color: var(--text-2);
  }
  .counts {
    margin: 18px 0 0;
    padding-top: 14px;
    border-top: 1px solid var(--border);
  }
  .ch,
  .crow {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 72px 72px;
    column-gap: 10px;
    align-items: center;
    padding: 0 8px;
  }
  .lmt {
    font-weight: 600;
    color: var(--text);
  }
  .lmode {
    flex: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 16px 6px;
    border-top: 1px solid var(--border);
  }
  .ch {
    margin-bottom: 6px;
  }
  .ch span {
    min-width: 0;
    text-align: right;
    color: var(--text-3);
    font: var(--secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  h2 {
    margin: 0;
    font-size: 13px;
    font-weight: 600;
  }
  .crow {
    min-height: 28px;
    border-top: 1px solid var(--divider);
  }
  .crow > span:not(.cname) {
    text-align: right;
  }
  .cname {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--text-2);
  }
  .zero {
    color: var(--disabled);
  }
  .cnote {
    margin: 8px 8px 0;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
