<script lang="ts">
  /**
   * COACH-3 D: Spar on the Coach page (C3Coach): "Play the coach", a humanlike opponent a little stronger than the user
   * that, when it can, plays the moves setting up what the user tends to miss. Aim at (all the weak spots or one Focus
   * item), Time (3+2, 5+0, 10+0, 15+10), Colour (White, Random, Black), Strength (A little stronger, Equal; where it
   * starts, from spar_setup), Start a game; beside it "Your Spar games", each opening its report. A Focus card's "Spar on it"
   * opens the card with that item chosen (aimAt). The game itself is
   * Play's (PlayView.startSpar); the card only says what to play.
   */
  import { onMount } from 'svelte'
  import { api, sidecar, type SparFocusItem, type SparSetup } from '../api'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import Kbd from '../ui/Kbd.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { PLAY_TIME_CONTROLS, tcLabel } from '../play/playModel'
  import { maia, refreshMaia, firstGameLine, jobLine } from '../maia/maiaState.svelte'
  import {
    aimLabel, NO_SPAR_GAMES, SPAR_COLORS, SPAR_STRENGTHS, SPAR_TCS, SPAR_TC_DEFAULT, fallbackLine, sparGameRow, strengthLine, tcValue,
    type SparColor, type SparConfig,
  } from '../spar/sparModel'

  interface Props {
    /** the Focus items to aim at (the Coach page's) */
    focus: SparFocusItem[]
    onstart: (cfg: SparConfig) => void
    /** a Spar game's report */
    onopen?: (gameId: number) => void
  }
  let { focus, onstart, onopen }: Props = $props()

  const PREFS_KEY = 'zugzwang-spar-prefs'
  function readPrefs(): { tc: number; color: SparColor; option: 'stronger' | 'equal' } {
    try {
      const p = JSON.parse(globalThis.localStorage?.getItem(PREFS_KEY) ?? '{}')
      return {
        tc: SPAR_TCS.includes(p.tc) ? p.tc : SPAR_TC_DEFAULT,
        color: ['white', 'random', 'black'].includes(p.color) ? p.color : 'random',
        option: p.option === 'equal' ? 'equal' : 'stronger',
      }
    } catch {
      return { tc: SPAR_TC_DEFAULT, color: 'random', option: 'stronger' }
    }
  }
  const saved = readPrefs()
  let aim = $state('all')
  let tc = $state(String(saved.tc))
  let color = $state<SparColor>(saved.color)
  let option = $state<'stronger' | 'equal'>(saved.option)
  let setup = $state<SparSetup | null>(null)
  let error = $state<string | null>(null)

  // an aimed item that left the Focus goes back to all
  $effect(() => {
    if (aim !== 'all' && !focus.some((f) => f.key === aim)) aim = 'all'
  })

  async function load() {
    try {
      setup = await api.sparSetup('coach', tcValue(Number(tc)))
      error = null
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    }
  }
  // the level, and so the start, is the time control's
  $effect(() => {
    void tc
    void load()
  })
  onMount(() => {
    void refreshMaia()
    const onCoach = () => void load()
    sidecar.on('coach_updated', onCoach)
    return () => sidecar.off('coach_updated', onCoach)
  })

  let startBtn: HTMLButtonElement | undefined = $state()
  let root: HTMLElement | undefined = $state()
  /** A Focus card's "Spar on it": the card with that item chosen, its Start a game focused (the game starts from there). */
  export function aimAt(key: string) {
    if (focus.some((f) => f.key === key)) aim = key
    root?.scrollIntoView({ block: 'nearest' })
    startBtn?.focus()
  }
  /** Start a game, aimed at the card's choice. */
  export function start() {
    const a = aim
    globalThis.localStorage?.setItem(PREFS_KEY, JSON.stringify({ tc: Number(tc), color, option }))
    onstart({
      opponent: 'coach',
      color,
      tc: Number(tc),
      option,
      aim: a,
      aimTitle: a === 'all' ? null : (focus.find((f) => f.key === a)?.title ?? null),
    })
  }

  const plan = $derived(setup ? setup.plans[option] : null)
  const firstLine = $derived(firstGameLine(maia.status))
  const downloading = $derived(jobLine(maia.job))
  const fallback = $derived(setup && maia.status && (!maia.status.enabled || !maia.status.available) ? fallbackLine(setup.engine, plan?.target ?? null, 'the coach') : null)
  const aims = $derived([{ key: 'all', title: 'All your weak spots' }, ...focus.map((f) => ({ key: f.key, title: f.title }))])
  // ↵ starts a game while the Coach page shows (a focused button or field keeps its own Enter)
  function onKey(e: KeyboardEvent) {
    if (e.key !== 'Enter' || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented) return
    const t = e.target as HTMLElement | null
    if (t && t !== document.body && t !== startBtn && t.closest('button, a, input, textarea, select, [contenteditable]')) return
    e.preventDefault()
    start()
  }
  const tcOptions = SPAR_TCS.map((i) => ({ value: String(i), label: tcLabel(PLAY_TIME_CONTROLS[i]) }))

  function aimKeys(e: KeyboardEvent, i: number) {
    if (!['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) return
    e.preventDefault()
    const n = aims.length
    const next = aims[(i + (e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : n - 1)) % n]
    aim = next.key
    ;(e.currentTarget as HTMLElement).parentElement?.querySelector<HTMLElement>(`[data-key="${CSS.escape(next.key)}"]`)?.focus()
  }
</script>

<svelte:window onkeydown={onKey} />

<div class="spar" data-testid="spar" bind:this={root}>
  <section class="panel card" aria-labelledby="spar-h">
    <div class="ph">
      <h2 id="spar-h">Spar</h2>
      <span>Play the coach</span>
    </div>
    <div class="body">
      <p class="intro">
        A humanlike opponent a little stronger than you. It plays like a person at its level, blunders included, and when it
        can it sets up the threats and chances you tend to miss. Afterwards the report shows what it set up and how you
        handled it.
      </p>
      <div class="rows">
        <div class="row">
          <span class="lbl" id="spar-aim">Aim at</span>
          <div class="aims" role="radiogroup" aria-labelledby="spar-aim">
            {#each aims as a, i (a.key)}
              <button
                type="button"
                role="radio"
                aria-checked={aim === a.key}
                tabindex={aim === a.key ? 0 : -1}
                data-key={a.key}
                title={a.title}
                onclick={() => (aim = a.key)}
                onkeydown={(e) => aimKeys(e, i)}>{a.key === 'all' ? a.title : aimLabel(a.title)}</button
              >
            {/each}
          </div>
        </div>
        <div class="row">
          <span class="lbl">Time</span>
          <SegmentedControl label="Time" options={tcOptions} bind:value={tc} />
        </div>
        <div class="row">
          <span class="lbl">Colour</span>
          <SegmentedControl label="Colour" options={SPAR_COLORS} bind:value={color} />
        </div>
        <div class="row top">
          <span class="lbl">Strength</span>
          <div class="str">
            <SegmentedControl label="Strength" options={SPAR_STRENGTHS} bind:value={option} />
            <p class="sline" data-testid="spar-strength">{strengthLine(plan, setup?.level ?? null)}</p>
          </div>
        </div>
      </div>
      {#if error}<p class="err" role="alert">The coach's strength could not be read: {error}</p>{/if}
    </div>
    <div class="go">
      <button type="button" class="startbtn" bind:this={startBtn} onclick={() => start()}>Start a game <Kbd keys="↵" plain /></button>
      {#if downloading}
        <span class="quiet" role="status">{downloading}</span>
      {:else if fallback}
        <span class="quiet fb" data-testid="spar-card-fallback">{fallback}</span>
      {:else if firstLine}
        <span class="quiet">{firstLine}</span>
      {/if}
    </div>
  </section>

  <section class="panel games" aria-labelledby="spar-games-h" data-testid="spar-games">
    <div class="ph">
      <h2 id="spar-games-h">Your Spar games</h2>
    </div>
    {#if !setup && !error}
      <!-- UX-1 C: not "No Spar games yet" before spar_setup has answered -->
      <p class="none" role="status" aria-busy="true" aria-label="Reading your Spar games"><Placeholder w="60%" /></p>
    {:else if !setup}
      <p class="none">Your Spar games could not be read.</p>
    {:else if setup.games.length === 0}
      <p class="none arrive">{NO_SPAR_GAMES}</p>
    {:else}
      <!-- DESIGN-1 C4 (DS-D): the list (or the empty line) fades in as it replaces the placeholder -->
      <ul class="arrive" aria-label="Spar games">
        {#each setup.games as g (g.gameId)}
          {@const r = sparGameRow(g)}
          <li>
            <button type="button" class="grow" disabled={!onopen} onclick={() => onopen?.(g.gameId)}>
              <span class="d">{r.date}</span>
              <span class="res">{r.result}</span>
              <span class="s">{r.strength}</span>
              <span class="m">{r.moments}</span>
            </button>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
</div>

<style>
  .spar {
    display: grid;
    grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
    gap: var(--space-7);
    align-items: start;
  }
  .panel {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    min-width: 0;
  }
  .ph {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
    padding: var(--space-4) var(--space-5);
    min-height: 44px;
    box-sizing: border-box;
    border-bottom: 1px solid var(--border);
  }
  .ph h2 {
    margin: 0;
    font: var(--body-strong);
    flex: none;
  }
  .ph > span {
    color: var(--text-3);
    font: var(--secondary);
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .body {
    padding: var(--space-4) var(--space-5) var(--space-1);
  }
  .intro {
    margin: 0 0 var(--space-5);
    color: var(--text-2);
    font: var(--secondary);
    max-width: 640px;
  }
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .row {
    display: grid;
    grid-template-columns: 96px minmax(0, 1fr);
    align-items: center;
    gap: var(--space-4);
    min-height: 30px;
    min-width: 0;
  }
  .row.top {
    align-items: start;
  }
  .row.top .lbl {
    padding-top: var(--space-1);
  }
  .lbl {
    color: var(--text-3);
    font: var(--secondary);
  }
  .aims {
    display: flex;
    flex-wrap: wrap;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    max-width: 100%;
    box-sizing: border-box;
  }
  /* C3Coach: each choice fills its row, the options sharing it with their labels centred, the chosen one bold; Time,
     Colour and Strength are the shared SegmentedControl, stretched here only */
  .row :global(.seg) {
    display: flex;
    min-width: 0;
  }
  .row :global(.seg button) {
    flex: 1 1 0;
    min-width: 0;
    padding: var(--space-1) var(--space-3);
    text-align: center;
  }
  .row :global(.seg button[aria-checked='true']),
  .aims button[aria-checked='true'] {
    font-weight: 600;
  }
  .aims button {
    flex: 1 1 auto;
    text-align: center;
    background: transparent;
    color: var(--text-3);
    border: 0;
    border-radius: var(--radius-board);
    padding: var(--space-1) var(--space-3);
    font: var(--secondary);
    cursor: pointer;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .aims button:hover {
    color: var(--text);
  }
  .aims button[aria-checked='true'] {
    background: var(--border);
    color: var(--text);
  }
  .aims button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .str {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    align-items: stretch;
    min-width: 0;
  }
  .sline {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .err {
    margin: var(--space-3) 0 0;
    color: var(--loss);                          /* UX-2 (29): an error, red as the area's others (was text-2) */
    font: var(--secondary);
  }
  .go {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: var(--space-3);
    padding: var(--space-4) var(--space-5) var(--space-5);
    min-width: 0;
  }
  .startbtn {
    flex: none;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-3);
    background: var(--primary);
    border: 1px solid var(--primary);
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-4);
    color: var(--primary-ink);
    font: var(--body-strong);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease), border-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): as ui/Button */
  }
  .startbtn:hover {
    background: var(--primary-hover); /* DESIGN-1 (DS-C): ui/Button's primary hover (was #ffffff, from before the token) */
    border-color: var(--primary-hover);
  }
  .quiet {
    color: var(--text-3);
    font: var(--secondary);
    text-align: center;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .quiet.fb {
    /* the reason is the point of the line: it wraps, never cut off (F's check) */
    white-space: normal;
    line-height: 1.4;
  }
  .none {
    margin: 0;
    padding: var(--space-4) var(--space-5) var(--space-5);
    color: var(--text-3);
    font: var(--secondary);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  li + li {
    border-top: 1px solid var(--border);
  }
  .grow {
    width: 100%;
    height: 40px;
    display: grid;
    grid-template-columns: 56px 64px minmax(0, 1fr) auto;
    gap: var(--space-3);
    align-items: center;
    padding: 0 var(--space-5);
    background: none;
    border: 0;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .grow:hover:not(:disabled) {
    background: var(--raised);                   /* DESIGN-1 C4: a disabled row (no onopen) does not light */
  }
  .grow:disabled {
    cursor: default;
  }
  .grow span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .d,
  .s,
  .m {
    color: var(--text-2);
  }
  @media (max-width: 1247.98px) {
    .spar {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
