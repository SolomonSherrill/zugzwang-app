<script lang="ts">
  /**
   * WEB-1 E: the website's "Review several…" picker over the games list (the board WB2bSeveral): Last 5, Last 20, This week,
   * All, or ticks, over the games not yet reviewed, newest first. The footer says the count and the time (this browser's own
   * measured time per game), and for All that the tab stays open while they run. The run can be stopped and resumed (Games'
   * bar, several.svelte.ts).
   */
  import { onMount } from 'svelte'
  import { api, type GamesItem } from '../api'
  import { PICKS, picked, summaryText, type SeveralPick } from './severalModel'
  import { secondsPerGame, startSeveral } from './several.svelte'
  import { dateText, movesOf, resultCell, opponentCell } from '../games/gamesModel'
  import { focusTrap } from '../ui/focusTrap'

  let { onclose }: { onclose: () => void } = $props()

  let games = $state<GamesItem[]>([])
  let total = $state(0)
  let pick = $state<SeveralPick | null>('last5')
  let ticks = $state<Set<number>>(new Set())
  let error = $state<string | null>(null)
  let busy = $state(false)
  let loaded = $state(false)

  onMount(() => {
    void api
      .gamesPage({ analysis: 'unanalyzed', sort: 'recent', offset: 0, limit: 500 })
      .then((p) => {
        games = p.games
        total = p.total
        choose('last5')
        loaded = true
      })
      .catch((e) => (error = e instanceof Error ? e.message : String(e)))
  })
  function choose(p: SeveralPick) {
    pick = p
    ticks = new Set(picked(p, games))
  }
  function toggle(id: number) {
    const next = new Set(ticks)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    ticks = next
    pick = null
  }
  const all = $derived(pick === 'all')
  const count = $derived(all ? total : ticks.size)
  // the footer: the count in bold, the rest grey (the board)
  const sum = $derived(summaryText(count, secondsPerGame(), all))
  const cut = $derived(sum.indexOf(','))
  async function go() {
    if (count === 0 || busy) return
    busy = true
    try {
      await startSeveral(all ? 'all' : games.filter((g) => ticks.has(g.id)).map((g) => g.id))
      onclose()
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
      busy = false
    }
  }
  /** the game's local time of day ("22:46"), when the stored instant has one */
  function clockOf(iso: string | null | undefined): string {
    if (!iso || !/T\d\d:\d\d/.test(iso)) return ''
    const d = new Date(iso)
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  function onkey(e: KeyboardEvent) {
    if (e.key === 'Escape') onclose()
  }
</script>

<div class="scrim" aria-hidden="true" onclick={onclose}></div>
<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="several-h" tabindex="-1" use:focusTrap onkeydown={onkey} data-testid="review-several">
  <div class="top">
    <div class="title"><h2 id="several-h">Review several games</h2><button type="button" class="x" aria-label="Close" onclick={onclose}>×</button></div>
    <p class="sub">Pick a set, or tick games yourself. They are reviewed one after another in this tab while you look around.</p>
    <div class="picks">
      <span class="pl" id="several-pick">Pick</span>
      <span class="seg" role="group" aria-labelledby="several-pick">
        {#each PICKS as p (p.id)}
          <button type="button" class:on={pick === p.id} aria-pressed={pick === p.id} onclick={() => choose(p.id)} disabled={!loaded}>{p.label}</button>
        {/each}
      </span>
    </div>
  </div>
  <div class="list">
    {#if error}<p class="err" role="alert">{error}</p>
    {:else if !loaded}<p class="none" role="status">Reading your games…</p><!-- DESIGN-1 C4: the list was blank while it loaded (Coach's words) -->
    {:else if games.length === 0}<p class="none">Every game here is reviewed.</p>
    {:else}
      {#each games as g (g.id)}
        {@const res = resultCell(g)}
        {@const opp = opponentCell(g)}
        <label class="item" class:on={ticks.has(g.id)}>
          <input type="checkbox" checked={ticks.has(g.id)} onchange={() => toggle(g.id)} />
          <span class="d">{dateText(g.playedAt)}{#if clockOf(g.playedAt)}{' '}<span class="t">{clockOf(g.playedAt)}</span>{/if}</span>
          <span class="o">{opp.name}{#if opp.detail}<span class="od"> ({opp.detail})</span>{/if}</span>
          <span class="sq {g.playerColor ?? ''}" aria-label={g.playerColor ? `You had ${g.playerColor}` : undefined} role={g.playerColor ? 'img' : undefined}></span>
          <span class="r {res.tone ?? ''}">{res.word}</span>
          <span class="m">{movesOf(g.moveCount)} moves</span>
        </label>
      {/each}
      {#if total > games.length}<p class="none">and {(total - games.length).toLocaleString('en-US')} older games (All takes them too)</p>{/if}
    {/if}
  </div>
  <div class="foot">
    <span class="sum" data-testid="several-summary">{#if cut > 0}<b>{sum.slice(0, cut)}</b><span class="rest">{sum.slice(cut + 1)}</span>{:else}{sum}{/if}</span>
    <span class="grow"></span>
    <button type="button" class="ghost" onclick={onclose}>Cancel</button>
    <button type="button" class="primary" disabled={count === 0 || busy} onclick={go}>Review {count.toLocaleString('en-US')} game{count === 1 ? '' : 's'}</button>
  </div>
</div>

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: var(--scrim);
    z-index: 1060;
  }
  .dialog {
    position: fixed;
    left: 50%;
    top: 92px;
    transform: translateX(-50%);
    width: min(600px, calc(100vw - 24px));
    max-height: calc(100vh - 120px);
    max-height: calc(100dvh - 120px);
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
    z-index: 1061;
  }
  .top {
    padding: var(--space-6) var(--space-6) var(--space-4);
  }
  .title {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  h2 {
    margin: 0;
    font-size: 16px;
    font-weight: 600;
  }
  .x {
    background: none;
    border: 0;
    color: var(--text-3);
    font-size: 18px;
    cursor: pointer;
    margin: var(--space-1) var(--space-2) 0 0;
  }
  /* DESIGN-1 C4: the controls' hover and disabled states, as ui/Button's (ghost, primary) and ui/SegmentedControl's */
  .x:hover {
    color: var(--text);
  }
  .sub {
    color: var(--text-3);
    margin: var(--space-3) 0 var(--space-4);
  }
  .picks {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    flex-wrap: wrap;
  }
  .pl {
    color: var(--text-3);
  }
  /* one segmented control (the board): an outline round the four, the chosen one filled */
  .seg {
    display: inline-flex;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
  }
  .picks button {
    background: transparent;
    border: 0;
    border-radius: calc(var(--radius-control) - 2px); /* token-exempt: inside a control's 2 px ring, its radius less the ring */
    padding: var(--space-1) var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
  }
  .picks button.on {
    background: var(--selected);
    color: var(--text);
  }
  .picks button:hover:not(.on):not(:disabled) {
    color: var(--text);
  }
  .picks button:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  .list {
    overflow: auto;
    padding: var(--space-2) var(--space-4);
    border-top: 1px solid var(--border);
    border-bottom: 1px solid var(--border);
    min-height: 120px;
  }
  .item {
    display: grid;
    grid-template-columns: 16px 86px minmax(0, 1fr) 12px 84px 72px;
    gap: var(--space-3);
    align-items: center;
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
    cursor: pointer;
  }
  .item.on {
    background: var(--raised);
  }
  /* the board's own boxes: light when ticked, dark and outlined when not (no browser blue) */
  /* the board's own boxes: light with a dark tick when ticked, an outline when not (no browser blue) */
  .item input {
    appearance: none;
    margin: 0;
    width: 14px;
    height: 14px;
    border: 1px solid var(--border-control);
    border-radius: 3px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
    background: transparent;
    display: grid;
    place-content: center;
    cursor: pointer;
  }
  .item input:checked {
    background: var(--text);
    border-color: var(--text);
  }
  .item input:checked::after {
    content: '';
    width: 7px;
    height: 4px;
    border: solid var(--bg);
    border-width: 0 0 2px 2px;
    transform: translateY(-1px) rotate(-45deg);
  }
  .item input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 2px;
  }
  .t,
  .od {
    color: var(--text-3);
  }
  .sq {
    box-sizing: border-box;
    width: 10px;
    height: 10px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
    border: 1px solid var(--border-control);
  }
  .sq.white {
    background: var(--side-white);
  }
  .sq.black {
    background: var(--side-black);
  }
  .sum b {
    font-weight: 500;
  }
  .sum .rest {
    margin-left: var(--space-3);
    color: var(--text-3);
  }
  .d,
  .m {
    color: var(--text-3);
  }
  .m {
    text-align: right;
  }
  .o {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .r.win {
    color: var(--win);
  }
  .r.loss {
    color: var(--loss);
  }
  .r.draw {
    color: var(--text-3);
  }
  .none,
  .err {
    color: var(--text-3);
    padding: var(--space-3);
    margin: 0;
  }
  .err {
    color: var(--loss);
  }
  .foot {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-4) var(--space-6);
    flex-wrap: wrap;
  }
  .sum {
    font-weight: 500;
  }
  .grow {
    flex: 1;
  }
  .ghost,
  .primary {
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-4);
    cursor: pointer;
    font: inherit;
  }
  .ghost {
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text-2);
    padding: var(--space-2) var(--space-4);
  }
  .primary {
    background: var(--primary);
    color: var(--primary-ink);
    border: 1px solid var(--primary);
    font-weight: 600;
  }
  .ghost:hover {
    background: var(--surface);
    color: var(--text);
  }
  .primary:hover:not(:disabled) {
    background: var(--primary-hover);
    border-color: var(--primary-hover);
  }
  .primary:disabled {
    background: var(--raised);
    border-color: var(--raised);
    color: var(--disabled-control);
    cursor: default;
  }
  @media (max-width: 600px) {
    .dialog {
      top: 12px;
      max-height: calc(100vh - 24px);
      max-height: calc(100dvh - 24px);
    }
    .item {
      grid-template-columns: 16px 64px minmax(0, 1fr) 12px 72px;
    }
    .m {
      display: none;
    }
  }
</style>
