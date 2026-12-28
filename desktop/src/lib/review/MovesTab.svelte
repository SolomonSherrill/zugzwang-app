<script lang="ts">
  import { centreInScroller } from '../ui/scrollWithin'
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
  import ExplorerPanel from '../analysis/ExplorerPanel.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import type { ReviewPanel } from '../prefsModel'
  import MoveCard from './MoveCard.svelte'
  import CheckLinePanel from '../check/CheckLinePanel.svelte'
  import type { LineCheck } from '../check/lineCheck.svelte'
  import MoveGrid from './MoveGrid.svelte'
  import type { LineRow, LinesStatus } from './engineLines'
  import type { CardPlan } from './cardModel'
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
    engine: { rows: LineRow[]; status: LinesStatus; depth: number | null; live: boolean; ply: number; plan?: CardPlan | null }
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
    /** BOARD-2: while the card's line is shown as a variation, the card's own move and explanation (null: the selected
     *  move's); `showing` presses its button */
    cardPly?: number | null
    cardEx?: ExplainResult | null
    showing?: boolean
    /** the card's button: its line into the move list as a variation (BOARD-2 B3) */
    onstep?: () => void
    /** EXPLAIN-2 D: the squares the card's open "Why?" names (null: closed) */
    onwhy?: (squares: string[] | null) => void
    ontry?: (() => void) | null
    onnext?: (() => void) | null
    /** C5 (R9Clocks): the stored clock comments, for the Eval / Time switch */
    extras?: ReviewExtras | null
    /** ANALYSIS-1 ruling 8: the board's position, for the explorer in the engine lines' place */
    boardFen?: string | null
    /** the move this game played next from the board's position (null on a variation or at the end): "this game" */
    nextUci?: string | null
    /** an explorer row: its move played on the board (a variation, as a dragged move) */
    onexplore?: ((uci: string) => void) | null
    /** ANALYSIS-2 C: a variation move's label */
    nodeCls?: ((id: NodeId) => string | null) | null
    /** CHECK-1 B3: Check my line, in the card's place ("Check this line?", the card, the result) */
    lc?: LineCheck | null
  }
  let {
    game, series, names, you, current, engine, playedCls, lines, selectedNode, onjump, onnode, onpick,
    runId = null, flagOpen = $bindable(false), ex = null, guessing = false, onreveal, cardOpen = false, cardPly = null,
    cardEx = null, showing = false, onstep, onwhy, ontry = null, onnext = null, extras = null, boardFen = null, nextUci = null,
    onexplore = null, nodeCls = null, lc = null
  }: Props = $props()
  const PANES: { value: ReviewPanel; label: string }[] = [
    { value: 'engine', label: 'Engine lines' },
    { value: 'explorer', label: 'Explorer' },
  ]
  /** the switch is offered when there is a position to explore; the last choice is kept (prefs.reviewPanel) */
  const explorerOn = $derived(!!boardFen && !!onexplore && prefs.reviewPanel === 'explorer')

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
    const box0 = list
    // BOARD-2 D3: measured in the next frame, where the browser lays out once anyway (in the effect it forced a layout of
    // the whole screen in the middle of the step's updates, and another followed)
    const raf = requestAnimationFrame(() => {
      const el = box0.querySelector<HTMLElement>(sel)
      if (!el) return
      // Only when it has left the view; centred, so the moves after it show too; only the list's own scroller moves.
      if (el && box0) centreInScroller(el)
    })
    return () => cancelAnimationFrame(raf)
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

  {#if lc && (lc.asking || lc.open)}
    <CheckLinePanel {lc} />
  {:else if game.analysis && cardPly !== null}
    <MoveCard
      gameId={game.id}
      ply={cardPly}
      label={moveLabel(cardPly, game.plies[cardPly].san, startsWhite)}
      cls={byPly.get(cardPly)?.classification ?? null}
      ex={cardEx}
      {runId}
      {showing}
      {onstep}
      {onwhy}
      {ontry}
      {onnext}
      bind:flagOpen
    />
  {:else if game.analysis && current > 0 && !selectedNode}
    <MoveCard
      gameId={game.id}
      ply={current - 1}
      label={moveLabel(current - 1, game.plies[current - 1].san, startsWhite)}
      cls={byPly.get(current - 1)?.classification ?? null}
      {ex}
      {runId}
      {guessing}
      {onreveal}
      {onstep}
      {onwhy}
      {ontry}
      {onnext}
      bind:flagOpen
    />
  {/if}

  {#snippet paneSwitch()}
    <span class="pane" data-testid="review-pane-switch"
      ><SegmentedControl label="Engine lines or explorer" value={prefs.reviewPanel} onchange={(v: ReviewPanel) => setPref('reviewPanel', v)} options={PANES} /></span
    >
  {/snippet}
  {#if explorerOn}
    <div class="xpl" data-testid="review-explorer">
      <div class="xph">{@render paneSwitch()}</div>
      <ExplorerPanel fen={boardFen!} mark={nextUci} onplay={(uci) => onexplore!(uci)} title={false} engineRows={engine.rows} />
    </div>
  {:else}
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
      heading={boardFen && onexplore ? paneSwitch : null}
      plan={engine.plan ?? null}
    />
  {/if}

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
      {nodeCls}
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
</div>

<style>
  .xpl {
    flex: none;
    padding: var(--space-4) var(--space-5);
    border-bottom: 1px solid var(--border);
  }
  .xph {
    display: flex;
    align-items: center;
    margin-bottom: var(--space-3);
  }
  .pane {
    display: inline-flex;
  }
  .moves {
    display: flex;
    flex-direction: column;
    min-height: 0;
    flex: 1;
  }
  .graph {
    flex: none;
    padding: var(--space-4) var(--space-6) var(--space-3);
    border-bottom: 1px solid var(--border);
  }
  /* a divider between the engine lines and the move list (R8InReview) */
  .scroll.divided {
    border-top: 1px solid var(--border);
    padding-top: var(--space-3);
  }
  .scroll {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: var(--space-3) var(--space-4) var(--space-5);
    scrollbar-width: thin;
    scrollbar-color: var(--border-control) transparent;
  }
  .result {
    margin: var(--space-3) var(--space-3) 0;
    color: var(--text-2);
  }
  .counts {
    margin: var(--space-5) 0 0;
    padding-top: var(--space-4);
    border-top: 1px solid var(--border);
  }
  .ch,
  .crow {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 72px 72px;
    column-gap: var(--space-3);
    align-items: center;
    padding: 0 var(--space-3);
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
    padding: var(--space-3) var(--space-5) var(--space-2);
    border-top: 1px solid var(--border);
  }
  .ch {
    margin-bottom: var(--space-2);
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
    gap: var(--space-3);
    color: var(--text-2);
  }
  .zero {
    color: var(--disabled);
  }
  .cnote {
    margin: var(--space-3) var(--space-3) 0;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
