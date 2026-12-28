<script lang="ts">
  /**
   * WEB-1 E's phone row, as its own component (WEB-1c C2): Games' list and Home's recent games draw the same row (WB4Phone,
   * WB10): a result dot, the opponent and rating (and the user's rating change), the opening, then moves · time · date; on
   * the right either the row's action (Games: Review now / Open) or the user's accuracy (Home).
   */
  import type { GamesItem } from '../api'
  import { dateText, movesOf, opponentCell, playerLines, resultCell, timeText } from './gamesModel'

  interface Props {
    game: GamesItem
    index?: number
    onopen: () => void
    /** Games: the row's action; without it the user's accuracy is on the right (Home) */
    action?: { label: string; run: () => void }
    /** Games: where the game's review stands (Reviewing 3 of 40, Waiting to review, Review stopped) and a stopped review's error */
    note?: { text: string; error: string | null } | null
  }
  let { game: g, index, onopen, action, note = null }: Props = $props()
  const res = $derived(resultCell(g))
  const opp = $derived(opponentCell(g))
  const lines = $derived(playerLines(g))
  const mine = $derived(lines.find((l) => l.you))
</script>

<li class="prow" data-index={index} data-game-id={g.id}>
  <span class="dot {res.tone ?? 'none'}" role="img" aria-label={res.word}></span>
  <button type="button" class="pmain" onclick={onopen}>
    <span class="pl1">{opp.name}{#if opp.detail}{' '}<span class="muted">({opp.detail})</span>{/if}{#each lines.filter((l) => l.you && l.change) as l (l.color)}{' '}<span class="chg {l.changeTone}">{l.change}</span>{/each}</span>
    {#if action}
      <span class="pl2">{g.openingName ?? 'Unknown opening'}</span>
      <span class="pl2">{movesOf(g.moveCount)} moves · {timeText(g.timeControl)} · {dateText(g.playedAt)}{#if g.analyzed && mine?.accuracy}{' · '}{mine.accuracy}{/if}</span>
      {#if note}<span class="pnote" class:err={!!note.error} data-testid="row-note">{note.text}{#if note.error}: {note.error}{/if}</span>{/if}
    {:else}
      <span class="pl2">{[g.openingName ? g.openingName.split(':')[0] : null, `${movesOf(g.moveCount)} moves`, timeText(g.timeControl), dateText(g.playedAt)].filter(Boolean).join(' · ')}</span>
    {/if}
  </button>
  {#if action}
    <button type="button" class="pbtn" data-testid="review-now" onclick={action.run}>{action.label}</button>
  {:else if g.analyzed && mine?.accuracy}
    <span class="pacc"><span class="pav">{mine.accuracy}</span><span class="pal">accuracy</span></span>
  {/if}
</li>

<style>
  .prow {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-height: 56px;
    box-sizing: border-box;
    padding: var(--space-2) var(--space-5);
    border-top: 1px solid var(--divider);
  }
  .pnote {
    max-width: 100%;
    color: var(--text-3);
    font: var(--secondary);
    overflow-wrap: anywhere;
  }
  .pnote.err {
    color: var(--loss);
  }
  .dot {
    flex: none;
    width: 7px;
    height: 7px;
    border-radius: var(--radius-round);
  }
  .dot.none {
    background: transparent;
    border: 1px solid var(--draw);
    box-sizing: border-box;
  }
  .dot.win {
    background: var(--win);
  }
  .dot.loss {
    background: var(--loss);
  }
  .dot.draw {
    background: var(--draw);
  }
  .pmain {
    flex: 1;
    min-width: 0;
    min-height: 44px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: flex-start;
    gap: var(--space-1);
    background: transparent;
    border: 0;
    padding: 0;
    color: var(--text);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .pl1,
  .pl2 {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .pl2 {
    color: var(--text-3);
    font-size: 12px;
  }
  .muted {
    color: var(--text-3);
  }
  .pbtn {
    flex: none;
    min-height: 44px;
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text);
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-4);
    font: var(--body);                           /* DESIGN-1 C4: the body token (was font: inherit; font-size: 13px) */
    cursor: pointer;
  }
  .pacc {
    flex: none;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
  }
  .pav {
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .pal {
    color: var(--text-3);
    font-size: 11.5px;
  }
  .chg {
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
  }
  .chg.up {
    color: var(--win);
  }
  .chg.down {
    color: var(--loss);
  }
  .chg.even {
    color: var(--text-3);
  }
</style>
