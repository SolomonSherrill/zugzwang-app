<script lang="ts">
  /**
   * Insights, rebuilt (UI-BUILD-2 C; DESIGN.md "Insights", ruling 14; mockups
   * design/mockups/MinimalInsights*.html). One filter bar (time frame; Bullet, Blitz, Rapid,
   * Classical, Daily; colour; rated or casual; games vs Stockfish, off by default; Reset), then
   * the stats strip with 12-month trends, accuracy over time, patterns (the R6 sentences
   * verbatim behind their links), move quality, by phase (Accuracy / Move quality; phases from
   * each game's own division), openings (As White / As Black), how your games end, when you
   * play best, castling. Every figure comes from core/insights_v2.py over depth-14 runs only
   * (RUNS-DEPTH); a part with no data is not drawn.
   */
  import { api, type InsightsRated, type InsightsSpeedV2, type InsightsV2 } from '../api'
  import EmptyState from '../ui/EmptyState.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { QUALITY } from '../ui/moveQuality'
  import { accuracyText } from '../accuracy'
  import PatternsPanel from './PatternsPanel.svelte'
  import ChartReadout from '../ui/ChartReadout.svelte'
  import { dayText, monthText } from '../ui/readoutModel'
  import {
    PHASE_NAME, QUALITY_ORDER, TIMEFRAMES, changeOver, chartPoints, fmtInt, fmtPct, heatOpacity, series,
    sinceFor, sparkCoords, sparkPoints, statValueText, type MonthKey, type Timeframe,
  } from './insightsModel'

  interface Props {
    onconnect: () => void
    onopen?: (gameId: number, ply: number) => void
  }
  let { onconnect, onopen }: Props = $props()

  // ── filters ─────────────────────────────────────────────────────────────
  const SPEEDS: { value: InsightsSpeedV2; label: string }[] = [
    { value: 'bullet', label: 'Bullet' },
    { value: 'blitz', label: 'Blitz' },
    { value: 'rapid', label: 'Rapid' },
    { value: 'classical', label: 'Classical' },
    { value: 'daily', label: 'Daily' },
  ]
  let timeframe = $state<Timeframe>('all')
  let speeds = $state<InsightsSpeedV2[]>([])
  let color = $state<'all' | 'white' | 'black'>('all')
  let rated = $state<InsightsRated>('all')
  let includeLocal = $state(false)
  const filtered = $derived(timeframe !== 'all' || speeds.length > 0 || color !== 'all' || rated !== 'all' || includeLocal)
  function reset() {
    timeframe = 'all'
    speeds = []
    color = 'all'
    rated = 'all'
    includeLocal = false
  }
  function toggleSpeed(s: InsightsSpeedV2) {
    speeds = speeds.includes(s) ? speeds.filter((x) => x !== s) : [...speeds, s]
  }

  // ── data ────────────────────────────────────────────────────────────────
  let data = $state<InsightsV2 | null>(null)
  let error = $state<string | null>(null)
  let loading = $state(true)
  let everHad = $state(false)
  let token = 0
  async function load() {
    const my = ++token
    loading = true
    error = null
    try {
      const r = await api.insightsV2({ color, speeds, since: sinceFor(timeframe), rated, includeLocal })
      if (my !== token || 'superseded' in r) return
      data = r
      if (r.overview.total > 0) everHad = true
    } catch (e) {
      if (my === token) error = e instanceof Error ? e.message : String(e)
    } finally {
      if (my === token) loading = false
    }
  }
  $effect(() => {
    void [timeframe, speeds, color, rated, includeLocal]
    void load()
  })

  let pendingStarted = $state(false)
  /** UX-1 C: a failed start says so (it reset the button silently) */
  let pendingError = $state<string | null>(null)
  async function analyseNow() {
    pendingStarted = true
    pendingError = null
    try {
      await api.analyzePending()
    } catch (e) {
      pendingStarted = false
      pendingError = e instanceof Error ? e.message : String(e)
    }
  }

  // ── derived ─────────────────────────────────────────────────────────────
  type StatDef = { label: string; key: MonthKey; value: string; unit?: string; sub: string | null; tone: 'win' | 'loss' | null }
  const stats = $derived.by<StatDef[]>(() => {
    if (!data) return []
    const s = data.summary
    const acc = changeOver(series(data.monthly, 'accuracy'))
    const bl = changeOver(series(data.monthly, 'blundersPerGame'), 2)
    return [
      { label: 'Accuracy', key: 'accuracy', value: accuracyText(s.accuracy, 'insights'), sub: acc?.text ?? null,
        tone: acc ? (acc.delta > 0 ? 'win' : acc.delta < 0 ? 'loss' : null) : null },
      { label: 'Win rate', key: 'winRate', value: s.winRate === null ? '–' : s.winRate.toFixed(1), unit: s.winRate === null ? '' : '%',
        sub: includeLocal ? 'Including games played here' : 'Not counting games played here', tone: null },
      { label: 'Games', key: 'games', value: fmtInt(s.games), sub: `${fmtInt(s.analysed)} analysed`, tone: null },
      { label: 'Blunders per game', key: 'blundersPerGame', value: s.blundersPerGame === null ? '–' : s.blundersPerGame.toFixed(2),
        sub: bl?.text ?? null, tone: bl ? (bl.delta < 0 ? 'win' : bl.delta > 0 ? 'loss' : null) : null },
    ]
  })

  const points = $derived(data ? chartPoints(data, timeframe) : [])
  const byDay = $derived(timeframe === '7d' || timeframe === '30d')
  /** POLISH-1 D: the Patterns panel's height last time (its rows depend on the data), so the skeleton's is the same */
  const PATTERNS_KEY = 'zugzwang.insightsPatternsH'
  const lastPatternsH = (() => {
    try {
      const v = Number(globalThis.localStorage?.getItem(PATTERNS_KEY))
      return Number.isFinite(v) && v > 0 && v < 4000 ? v : null
    } catch {
      return null
    }
  })()
  let patternsH = $state(0)
  $effect(() => {
    if (patternsH > 0) {
      try {
        globalThis.localStorage?.setItem(PATTERNS_KEY, String(patternsH))
      } catch {
        /* storage blocked: the next skeleton draws Patterns at its own height */
      }
    }
  })
  const CH = { w: 470, h: 190, top: 14, plot: 118, barTop: 142, barH: 28, left: 20, right: 40 }
  const chart = $derived.by(() => {
    const accs = points.map((p) => p.accuracy).filter((a): a is number => a !== null)
    if (accs.length === 0) return null
    let lo = Math.floor(Math.min(...accs) / 5) * 5
    let hi = Math.ceil(Math.max(...accs) / 5) * 5
    if (hi === lo) hi = lo + 5
    const n = points.length
    const x = (i: number) => CH.left + (n === 1 ? (CH.w - CH.left - CH.right) / 2 : (i / (n - 1)) * (CH.w - CH.left - CH.right))
    const y = (a: number) => CH.top + (1 - (a - lo) / (hi - lo)) * CH.plot
    const maxG = Math.max(1, ...points.map((p) => p.games))
    const line = points
      .map((p, i) => (p.accuracy === null ? null : `${x(i).toFixed(1)},${y(p.accuracy).toFixed(1)}`))
      .filter(Boolean)
      .join(' ')
    const ticks = [] as number[]
    for (let t = lo; t <= hi; t += 5) ticks.push(t)
    const bw = Math.max(2, Math.min(18, ((CH.w - CH.left - CH.right) / Math.max(1, n)) * 0.6))
    const last = [...points.keys()].reverse().find((i) => points[i].accuracy !== null) ?? null
    const every = Math.max(1, Math.ceil(n / 6))
    return { x, y, line, ticks, maxG, bw, last, every }
  })

  // The accuracy chart's readout (ruling 12 of 2026-11-20, fourth): the months (days) with a figure.
  const accIdx = $derived(points.flatMap((p, i) => (p.accuracy === null ? [] : [i])))
  let accShown = $state<number | null>(null)

  let phaseMode = $state<'accuracy' | 'quality'>('accuracy')
  const PHASE_OPTIONS: { value: 'accuracy' | 'quality'; label: string }[] = [{ value: 'accuracy', label: 'Accuracy' }, { value: 'quality', label: 'Move quality' }]
  const COLOUR_OPTIONS: { value: 'all' | 'white' | 'black'; label: string }[] = [{ value: 'all', label: 'Both' }, { value: 'white', label: 'White' }, { value: 'black', label: 'Black' }]
  const RATED_OPTIONS: { value: InsightsRated; label: string }[] = [{ value: 'all', label: 'All' }, { value: 'rated', label: 'Rated' }, { value: 'casual', label: 'Casual' }]
  let openingSide = $state<'white' | 'black'>('white')
  $effect(() => {
    if (color === 'white' || color === 'black') openingSide = color
  })
  const openings = $derived(data ? data.openings[openingSide] : [])
  let showAllOpenings = $state(false)
  const OPENINGS_SHOWN = 6

  const heatRange = $derived.by(() => {
    const vs = (data?.heat.cells ?? []).map((c) => c.accuracy).filter((a): a is number => a !== null)
    return vs.length ? [Math.min(...vs), Math.max(...vs)] : [0, 0]
  })
  const qualityName = (c: string) => QUALITY[c as keyof typeof QUALITY]?.name ?? c
</script>

<div class="insights">
  <header>
    <h1>Insights</h1>
    {#if data}<span class="count">{fmtInt(data.overview.analyzed)} analysed games</span>{/if}
  </header>

  <div class="filters" role="toolbar" aria-label="Filters">
    <!-- UX-2 (28): the choices on the shared segmented control (ui/SegmentedControl, a radiogroup); the time controls stay
         toggles (several at once: aria-pressed) -->
    <SegmentedControl label="Time frame" bind:value={timeframe} options={TIMEFRAMES} />
    <span class="vr" aria-hidden="true"></span>
    <div class="chips" role="group" aria-label="Time controls">
      {#each SPEEDS as s (s.value)}
        <button type="button" class="chip" aria-pressed={speeds.includes(s.value)} onclick={() => toggleSpeed(s.value)}>{s.label}</button>
      {/each}
    </div>
    <span class="vr" aria-hidden="true"></span>
    <SegmentedControl label="Colour" bind:value={color} options={COLOUR_OPTIONS} />
    <SegmentedControl label="Rated or casual" bind:value={rated} options={RATED_OPTIONS} />
    <label class="toggle">
      <input type="checkbox" role="switch" bind:checked={includeLocal} />
      <span class="sw" aria-hidden="true"><span></span></span>
      <!-- COACH-3 E: games played here, against Stockfish or Humanlike (Spar's coach games are never counted) -->
      <span title="Your games here against Stockfish and Humanlike. Spar games are never counted.">Games played here</span>
    </label>
    <button type="button" class="reset" disabled={!filtered} onclick={reset}>Reset</button>
  </div>

  <main>
    {#if error}
      <EmptyState tone="error" sentence="Insights could not be built." sub={error} action={{ label: 'Try again', run: load }} />
    {:else if !data}
      <!-- POLISH-1 D: Insights as it will stand: the four figures with their labels, the accuracy chart's box at its real
           shape, Patterns, Move quality's table (its rows are a fixed list) and By phase, each value a placeholder -->
      <div class="body" data-testid="skeleton" role="status" aria-busy="true" aria-label="Reading your games" inert>
        <dl class="strip" data-section="strip" aria-hidden="true">
          {#each ['Accuracy', 'Win rate', 'Games', 'Blunders per game'] as label (label)}
            <div class="stat">
              <div>
                <dt>{label}</dt>
                <dd class="metric"><Placeholder w="64px" />{#if label === 'Win rate'}<span class="unit ghost">%</span>{/if}</dd>
                <dd class="sub"><Placeholder w="110px" /></dd>
              </div>
              <svg width="84" height="28" viewBox="0 0 84 28"></svg>
            </div>
          {/each}
        </dl>
        <div class="two" data-section="row1" aria-hidden="true">
          <section class="panel">
            <div class="ph"><h2>Accuracy over time</h2><span>{byDay ? 'By day' : 'By month'}, games below</span></div>
            <figure class="chart"><svg viewBox="0 0 {CH.w} {CH.h}" width="100%"><rect x="0" y={CH.top} width={CH.w - CH.right} height={CH.plot} rx="3" fill="var(--raised)" /><rect x="0" y={CH.barTop} width={CH.w - CH.right} height={CH.barH} rx="2" fill="var(--raised)" /></svg></figure>
          </section>
          <section class="panel" style:height={lastPatternsH ? `${lastPatternsH}px` : undefined}>
            <div class="ph"><h2>Patterns</h2><span>Shown only when the gap holds on these filters</span></div>
            <!-- one section's shape: its heading, two bar rows and a footnote (how many sections show depends on the data) -->
            <div class="quiet">
              <Placeholder w="45%" /><br />
              <span class="split ph-split" style:margin="12px 0 8px"></span>
              <span class="split ph-split" style:margin="0 0 12px"></span>
              <Placeholder w="70%" />
            </div>
          </section>
        </div>
        <div class="two" data-section="row2" aria-hidden="true">
          <section class="panel">
            <div class="ph"><h2>Move quality</h2><span>Share of moves</span></div>
            <div class="mq">
              {#each ['You', 'Opponents'] as label (label)}
                <span class="bl">{label}</span>
                <span class="split ph-split"></span>
              {/each}
            </div>
            <table class="qt">
              <thead><tr><th><span class="sr">Move</span></th><th>You</th><th>Opponents</th></tr></thead>
              <tbody>
                {#each QUALITY_ORDER as c (c)}
                  <tr>
                    <th scope="row"><MoveQualityIcon cls={c} size={18} decorative />{qualityName(c)}</th>
                    <td class="you"><Placeholder w="36px" /></td>
                    <td><Placeholder w="36px" /></td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </section>
          <section class="panel phase">
            <div class="ph">
              <h2>By phase</h2>
              <div class="skseg" inert aria-hidden="true"><SegmentedControl label="By phase shows" value={phaseMode} options={PHASE_OPTIONS} /></div>
            </div>
            <div class="legend">
              <span><i class="you"></i>You</span><span><i class="them"></i>Opponents</span>
              {#if phaseMode === 'quality'}<span>Right: blunders</span>{/if}
            </div>
            {#each ['opening', 'middlegame', 'endgame'] as ph (ph)}
              <div class="prow">
                <span class="pn">{PHASE_NAME[ph as keyof typeof PHASE_NAME] ?? ph}</span>
                <div class="pbars">
                  {#each ['you', 'them'] as cls (cls)}
                    <span class="track"><span class="fill {cls}" style:width="0%"></span></span>
                    <span class="pv" class:dim={cls !== 'you'}><Placeholder w="28px" /></span>
                  {/each}
                </div>
              </div>
            {/each}
            <p class="note">Each game is split as on Lichess: by the pieces left and how far the armies have mixed, not by move number.</p>
          </section>
        </div>
      </div>
    {:else if data.overview.total === 0 && !everHad && !filtered}
      <EmptyState
        sentence="No games yet."
        sub="Connect a Chess.com or Lichess account to sync your games, or play one against Stockfish."
        action={{ label: 'Connect an account', run: onconnect, primary: true }}
      />
    {:else if data.overview.total === 0}
      <EmptyState sentence="No games match these filters." action={{ label: 'Reset filters', run: reset }} />
    {:else if data.overview.analyzed === 0}
      <EmptyState
        sentence="Insights appear once your games are analysed."
        sub={pendingError
          ? `The analysis could not start: ${pendingError}`
          : `${fmtInt(data.overview.pending)} ${data.overview.pending === 1 ? 'game is' : 'games are'} ${pendingStarted ? 'being analysed' : 'waiting for analysis'} at depth 14.`}
        action={pendingStarted ? null : { label: 'Analyse now', run: analyseNow, primary: true }}
      />
    {:else}
      <div class="body arrive" class:stale={loading}>
        <dl class="strip" data-section="strip">
          {#each stats as s (s.label)}
            {@const ser = series(data.monthly, s.key)}
            {@const pts = sparkPoints(ser)}
            <div class="stat">
              <div>
                <dt>{s.label}</dt>
                <dd class="metric">{s.value}{#if s.unit}<span class="unit">{s.unit}</span>{/if}</dd>
                {#if s.sub}<dd class="sub" class:win={s.tone === 'win'} class:loss={s.tone === 'loss'}>{s.sub}</dd>{/if}
              </div>
              {#if pts}
                {@const last = pts.split(' ').pop()!.split(',')}
                {@const xy = sparkCoords(ser)}
                <ChartReadout
                  points={xy.map(([x, y]) => ({ x, y }))}
                  vw={84}
                  vh={28}
                  placement="above"
                  label={(i) => ({ title: monthText(data!.monthly[ser[i][0]].month), value: statValueText(s.key, ser[i][1]) })}
                  keyboard={{ label: `${s.label}, 12 months` }}
                >
                  <!-- overflow visible: the end dot sits on the right edge and was cut in half (BETA-4 C) -->
                  <svg width="84" height="28" viewBox="0 0 84 28" aria-hidden="true" style="overflow: visible"
                    ><polyline points={pts} fill="none" stroke="var(--chart-opponent)" stroke-width="1.5" stroke-linejoin="round" /><circle
                      cx={last[0]} cy={last[1]} r="2.5" fill="var(--text)" /></svg
                  >
                </ChartReadout>
              {/if}
            </div>
          {/each}
        </dl>

        <div class="two" data-section="row1">
          <section class="panel" aria-labelledby="acc-h">
            <div class="ph"><h2 id="acc-h">Accuracy over time</h2><span>{byDay ? 'By day' : 'By month'}, games below</span></div>
            {#if chart}
              <figure class="chart">
                <ChartReadout
                  points={accIdx.map((i) => ({ x: chart.x(i), y: chart.y(points[i].accuracy!) }))}
                  vw={CH.w}
                  vh={CH.h}
                  label={(j) => {
                    const p = points[accIdx[j]]
                    return {
                      title: byDay ? dayText(p.date) : monthText(p.date),
                      value: accuracyText(p.accuracy, 'insights trend'),
                      note: `${fmtInt(p.games)} ${p.games === 1 ? 'game' : 'games'}`,
                    }
                  }}
                  labelTop={CH.top}
                  guideTop={CH.top}
                  guideBottom={CH.barTop + CH.barH}
                  keyboard={{ label: `Accuracy ${byDay ? 'by day' : 'by month'}` }}
                  bind:shown={accShown}
                >
                <svg viewBox="0 0 {CH.w} {CH.h}" width="100%" aria-hidden="true">
                  {#each chart.ticks as t (t)}
                    <line x1={CH.left - 6} x2={CH.w - CH.right + 6} y1={chart.y(t)} y2={chart.y(t)} stroke="var(--divider)" />
                    <text x={CH.w - 8} y={chart.y(t) + 3} class="tick" text-anchor="end">{t}</text>
                  {/each}
                  {#each points as p, i (i)}
                    {#if p.games > 0}
                      {@const h = (p.games / chart.maxG) * CH.barH}
                      <rect x={chart.x(i) - chart.bw / 2} y={CH.barTop + CH.barH - h} width={chart.bw} height={h} rx="1" fill="var(--raised)" />
                    {/if}
                    {#if i % chart.every === 0 || i === points.length - 1}
                      <text x={chart.x(i)} y={CH.h - 2} class="tick" text-anchor="middle">{p.label}</text>
                    {/if}
                  {/each}
                  <polyline points={chart.line} fill="none" stroke="var(--chart-line)" stroke-width="1.5" stroke-linejoin="round" />
                  {#each points as p, i (i)}
                    {#if p.accuracy !== null}
                      <circle cx={chart.x(i)} cy={chart.y(p.accuracy)} r="2.5" fill="var(--text)" />
                    {/if}
                  {/each}
                  {#if chart.last !== null && accShown === null}
                    {@const lp = points[chart.last]}
                    <g transform="translate({Math.min(chart.x(chart.last) - 22, CH.w - CH.right - 40)},{chart.y(lp.accuracy!) - 27})">
                      <rect width="40" height="18" rx="4" fill="var(--raised)" stroke="var(--border-control)" />
                      <text x="20" y="13" text-anchor="middle" class="tip">{accuracyText(lp.accuracy, 'insights trend')}</text>
                    </g>
                  {/if}
                </svg>
                </ChartReadout>
              </figure>
            {:else}
              <p class="quiet">No analysed games in this range.</p>
            {/if}
          </section>

          <section class="panel" aria-labelledby="pat-h" bind:offsetHeight={patternsH}>
            <div class="ph"><h2 id="pat-h">Patterns</h2><span>Shown only when the gap holds on these filters</span></div>
            <PatternsPanel patterns={data.patterns} {onopen} />
          </section>
        </div>

        <div class="two" data-section="row2">
          <section class="panel" aria-labelledby="mq-h">
            <div class="ph"><h2 id="mq-h">Move quality</h2><span>Share of moves</span></div>
            <div class="mq">
              {#each [['you', 'You'], ['opponents', 'Opponents']] as [who, label] (who)}
                {@const sh = data.moveQuality[who as 'you']}
                <span class="bl">{label}</span>
                <span class="split" aria-hidden="true">
                  {#each QUALITY_ORDER as c (c)}
                    {#if (sh.pct[c] ?? 0) > 0}<span style:width="{sh.pct[c]}%" style:background="var(--q-{c})"></span>{/if}
                  {/each}
                </span>
              {/each}
            </div>
            <table class="qt">
              <thead><tr><th><span class="sr">Move</span></th><th>You</th><th>Opponents</th></tr></thead>
              <tbody>
                {#each QUALITY_ORDER as c (c)}
                  <tr>
                    <th scope="row"><MoveQualityIcon cls={c} size={18} decorative />{qualityName(c)}</th>
                    <td class="you">{fmtPct(data.moveQuality.you.pct[c])}</td>
                    <td>{fmtPct(data.moveQuality.opponents.pct[c])}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </section>

          <section class="panel phase" aria-labelledby="ph-h">
            <div class="ph">
              <h2 id="ph-h">By phase</h2>
              <SegmentedControl label="By phase shows" bind:value={phaseMode} options={PHASE_OPTIONS} />
            </div>
            <div class="legend">
              <span><i class="you"></i>You</span><span><i class="them"></i>Opponents</span>
              {#if phaseMode === 'quality'}<span>Right: blunders</span>{/if}
            </div>
            {#each data.byPhase.phases as p (p.phase)}
              {#if p.games > 0}
                <div class="prow">
                  <span class="pn">{PHASE_NAME[p.phase]}</span>
                  <div class="pbars">
                    {#each [['you', 'you'], ['opponents', 'them']] as [who, cls] (who)}
                      {#if phaseMode === 'accuracy'}
                        {@const a = p.accuracy[who as 'you']}
                        <span class="track" aria-hidden="true"><span class="fill {cls}" style:width="{a ?? 0}%"></span></span>
                        <span class="pv" class:dim={who !== 'you'}>{accuracyText(a, 'insights phases')}</span>
                      {:else}
                        {@const sh = p.quality[who as 'you']}
                        <span class="split thin" class:dimmed={who !== 'you'} aria-hidden="true">
                          {#each QUALITY_ORDER as c (c)}
                            {#if (sh.pct[c] ?? 0) > 0}<span style:width="{sh.pct[c]}%" style:background="var(--q-{c})"></span>{/if}
                          {/each}
                        </span>
                        <span class="pv" class:dim={who !== 'you'} class:bad={who === 'you'}>{fmtPct(sh.pct.blunder)}</span>
                      {/if}
                    {/each}
                  </div>
                </div>
              {/if}
            {/each}
            <p class="note">Each game is split as on Lichess: by the pieces left and how far the armies have mixed, not by move number.</p>
          </section>
        </div>

        {#if data.openings.white.length || data.openings.black.length}
          <section class="panel" aria-labelledby="op-h">
            <div class="ph">
              <h2 id="op-h">Openings</h2>
              <SegmentedControl label="Openings as" bind:value={openingSide} options={[{ value: 'white', label: 'As White', disabled: color === 'black' }, { value: 'black', label: 'As Black', disabled: color === 'white' }]} />
            </div>
            {#if openings.length}
              <div class="orow head"><span>Opening</span><span class="r">Games</span><span>Won, drawn, lost</span><span class="r">Score</span><span class="r">Accuracy</span></div>
              {#each showAllOpenings ? openings : openings.slice(0, OPENINGS_SHOWN) as o (o.name)}
                <div class="orow">
                  <span class="on">{o.name}{#if o.eco}<span class="eco">{o.eco}</span>{/if}</span>
                  <span class="r">{fmtInt(o.games)}</span>
                  <span class="wdl">
                    <span class="bar" aria-hidden="true"
                      ><span style:width="{o.won}%" class="w"></span><span style:width="{o.drawn}%" class="d"></span><span style:width="{o.lost}%" class="l"></span></span
                    >
                    <span class="t">{Math.round(o.won ?? 0)} / {Math.round(o.drawn ?? 0)} / {Math.round(o.lost ?? 0)}</span>
                  </span>
                  <span class="r strong">{fmtPct(o.score)}</span>
                  <span class="r dim">{accuracyText(o.accuracy, 'insights openings')}</span>
                </div>
              {/each}
              {#if openings.length > OPENINGS_SHOWN}
                <button type="button" class="more" onclick={() => (showAllOpenings = !showAllOpenings)}
                  >{showAllOpenings ? 'Show fewer' : `Show all ${openings.length}`}</button
                >
              {/if}
            {:else}
              <p class="quiet">No opening with enough games as {openingSide === 'white' ? 'White' : 'Black'} under these filters.</p>
            {/if}
          </section>
        {/if}

        <div class="three">
          <section class="panel" aria-labelledby="end-h">
            <div class="ph"><h2 id="end-h">How your games end</h2>{#if data.ends.draw.pct !== null}<span>Draws {fmtPct(data.ends.draw.pct)}</span>{/if}</div>
            <div class="ends">
              {#each [['win', 'Won'], ['loss', 'Lost']] as [k, label] (k)}
                {@const e = data.ends[k as 'win']}
                {#if e.games > 0}
                  <div>
                    <div class="eh"><span class="strong">{label}</span><span class="dim">{fmtPct(e.pct)}</span></div>
                    <div class="ebar" aria-hidden="true">
                      <span style:width="{e.mate}%" class="m"></span><span style:width="{e.resigned}%" class="rs"></span><span style:width="{e.time}%" class="tm"></span>{#if e.other}<span style:width="{e.other}%" class="ot"></span>{/if}
                    </div>
                    <div class="el">
                      <span>Mate {Math.round(e.mate ?? 0)}%</span><span>Resigned {Math.round(e.resigned ?? 0)}%</span><span>Time {Math.round(e.time ?? 0)}%</span>{#if e.other}<span>Other {Math.round(e.other)}%</span>{/if}
                    </div>
                  </div>
                {/if}
              {/each}
            </div>
          </section>

          <section class="panel" aria-labelledby="when-h">
            <div class="ph"><h2 id="when-h">When you play best</h2><span>Accuracy</span></div>
            <div class="heat">
              <div class="hrow hh" aria-hidden="true"><span></span>{#each data.heat.hours as h (h)}<span>{h}</span>{/each}</div>
              {#each data.heat.days as d, di (d)}
                <div class="hrow">
                  <span class="hd">{d}</span>
                  {#each data.heat.hours as h, bi (h)}
                    {@const c = data.heat.cells.find((x) => x.day === di && x.block === bi)}
                    {@const best = data.heat.best && data.heat.best.day === di && data.heat.best.block === bi}
                    <span
                      class="cell"
                      class:best
                      title="{d} {h}: {c && c.accuracy !== null ? accuracyText(c.accuracy, 'insights heat') + ', ' + fmtInt(c.games) + ' games' : c && c.games ? fmtInt(c.games) + ' games, too few' : 'no games'}"
                      style:background={c && c.accuracy !== null ? `color-mix(in srgb, var(--text) ${(100 * heatOpacity(c.accuracy, heatRange[0], heatRange[1])).toFixed(0)}%, transparent)` : 'var(--surface)'}
                    ></span>
                  {/each}
                </div>
              {/each}
              {#if data.heat.best}
                <p class="best">Best: <span class="strong">{data.heat.best.dayName} {data.heat.best.hours}</span>, {accuracyText(data.heat.best.accuracy, 'insights heat')}</p>
              {:else}
                <p class="best">No block has {data.heat.minGames} analysed games yet.</p>
              {/if}
            </div>
          </section>

          <section class="panel" aria-labelledby="cas-h">
            <div class="ph"><h2 id="cas-h">Castling</h2><span>Win rate</span></div>
            <table class="cas">
              <thead><tr><th><span class="sr">Castling</span></th><th>Games</th><th>Won</th></tr></thead>
              <tbody>
                {#each data.castling as c (c.side)}
                  {#if c.games > 0}
                    <tr>
                      <th scope="row">{c.side === 'kingside' ? 'Kingside' : c.side === 'queenside' ? 'Queenside' : "Didn't castle"}</th>
                      <td>{c.share === null ? '–' : Math.round(c.share) + '%'}</td>
                      <td class="strong">{c.winRate === null ? '–' : Math.round(c.winRate) + '%'}</td>
                    </tr>
                  {/if}
                {/each}
              </tbody>
            </table>
          </section>
        </div>
      </div>
    {/if}
  </main>
</div>

<style>
  .insights {
    display: flex;
    flex-direction: column;
    min-height: 100%;
    font: var(--body);
    font-variant-numeric: tabular-nums;
    color: var(--text);
  }
  header {
    height: var(--header-height);
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-5) 0 var(--space-8);
    border-bottom: 1px solid var(--border);
    flex: none;
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .count {
    color: var(--text-3);
    font: var(--secondary);
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3) var(--space-4);
    padding: var(--space-3) var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  .vr {
    width: 1px;
    height: 18px;
    background: var(--border);
  }
  /* UX-1 C: hover as the shared segmented control (ui/SegmentedControl) */
  .chip:hover:not([aria-pressed='true']),
  .reset:hover:not(:disabled) {
    color: var(--text);
  }
  .chips {
    display: flex;
    gap: var(--space-1);
  }
  .chip {
    background: transparent;
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
    font: var(--secondary);
    color: var(--text-2);
    cursor: pointer;
  }
  .chip[aria-pressed='true'] {
    background: var(--border);
    border-color: var(--border-strong);
    color: var(--text);
  }
  button:focus-visible,
  .toggle input:focus-visible + .sw {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .toggle {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: var(--space-3);
    font: var(--secondary);
    color: var(--text-2);
    cursor: pointer;
  }
  .toggle input {
    position: absolute;
    opacity: 0;
    width: 1px;
    height: 1px;
  }
  .sw {
    position: relative;
    width: 24px;
    height: 14px;
    border-radius: var(--radius-round);
    background: var(--border-control);
  }
  .sw span {
    position: absolute;
    left: 2px;
    top: 2px;
    width: 10px;
    height: 10px;
    border-radius: var(--radius-round);
    background: var(--text-3);
    transition: left var(--motion-fast) var(--ease);
  }
  .toggle input:checked + .sw {
    background: var(--text-2);
  }
  .toggle input:checked + .sw span {
    left: 12px;
    background: var(--bg);
  }
  /* DESIGN-1 C4: the hover of the other switches (games/MineSwitch): the label to text, an off knob a step lighter */
  .toggle:hover {
    color: var(--text);
  }
  .toggle:hover input:not(:checked) + .sw span {
    background: var(--text-2);
  }
  .reset {
    margin-left: auto;
    background: transparent;
    border: 0;
    color: var(--text-3);
    font: var(--secondary);
    padding: var(--space-1) var(--space-2);
    cursor: pointer;
  }
  .reset:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  main {
    padding: 24px 28px 32px;
    max-width: 1140px;
    width: 100%;
    box-sizing: border-box;
  }
  .body {
    display: flex;
    flex-direction: column;
    gap: var(--space-7);
    transition: opacity var(--motion-fast) var(--ease);
  }
  .body.stale {
    opacity: 0.6;
  }
  .strip {
    margin: 0;
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .stat {
    padding: var(--space-4) var(--space-5);
    display: grid;
    grid-template-columns: minmax(0, 1fr) 84px;
    align-items: end;
    gap: var(--space-3);
  }
  .stat + .stat {
    border-left: 1px solid var(--border);
  }
  dt {
    color: var(--text-3);
    font: var(--secondary);
  }
  dd {
    margin: 0;
  }
  .metric {
    margin-top: var(--space-2);
    font: var(--metric);
    letter-spacing: var(--metric-letter-spacing);
  }
  .unit {
    font-size: 15px;
    color: var(--text-2);
  }
  .sub {
    margin-top: var(--space-1);
    font: var(--secondary);
    color: var(--text-2);
  }
  .sub.win {
    color: var(--win);
  }
  .sub.loss {
    color: var(--loss);
  }
  .two {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-7);
    align-items: start;
  }
  .three {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--space-7);
    align-items: stretch;
  }
  /* One column below 1248 px wide (DESIGN.md fifth rulings, 2; UI-BUILD-4 C), as Home: where the
     1140 px column would narrow. The smallest window (1280) never reaches it; a browser can. The
     four figures go two by two. */
  @media (max-width: 1247.98px) {
    .two,
    .three {
      grid-template-columns: minmax(0, 1fr);
    }
    .strip {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .stat:nth-child(3) {
      border-left: 0;
    }
    .stat:nth-child(n + 3) {
      border-top: 1px solid var(--border);
    }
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
  }
  .ph > span {
    color: var(--text-3);
    font: var(--secondary);
  }
  .quiet {
    margin: 0;
    padding: var(--space-5);
    color: var(--text-3);
    font: var(--secondary);
  }
  .chart {
    margin: 0;
    padding: var(--space-5) var(--space-5) var(--space-4);
  }
  .chart :global(.tick) {
    font: var(--chart-label);                    /* UX-2 (31): the token named for it, at the size drawn (400 10px) */
    fill: var(--text-3);
  }
  .chart :global(.tip) {
    font: 500 11px var(--sans);
    fill: var(--text);
  }
  .mq {
    display: grid;
    grid-template-columns: 88px minmax(0, 1fr);
    gap: var(--space-3) var(--space-4);
    align-items: center;
    padding: var(--space-4) var(--space-5) var(--space-2);
  }
  .bl {
    color: var(--text);
    font: var(--secondary);
  }
  .split {
    display: flex;
    gap: 1px;
    height: 8px;
    border-radius: 3px; /* token-exempt: a small mark: an 8 px bar keeps 3 px */
    overflow: hidden;
  }
  /* POLISH-1 D: an empty bar in the skeleton */
  .unit.ghost {
    visibility: hidden;
  }
  .split.ph-split {
    background: var(--border);
  }
  .split.thin {
    height: 6px;
  }
  .split.dimmed {
    opacity: 0.55;
  }
  .split > span {
    display: block;
    height: 100%;
  }
  table {
    /* the positioned box of the headers' .sr labels (and .toggle the switch's input): with none,
       an absolute .sr sits at its place in the page's own scroll area and makes the document
       taller than the window, so WebKit draws a page scrollbar that narrows the window by 8 px
       and turns the sidebar into the rail at 1440 wide (UI-BUILD-4 E) */
    position: relative;
    width: 100%;
    border-collapse: collapse;
  }
  .qt {
    margin: var(--space-1) 0 var(--space-3);
  }
  .qt th,
  .qt td,
  .cas th,
  .cas td {
    padding: var(--space-1) var(--space-5);
    text-align: right;
    font-weight: 400;
  }
  .qt thead th,
  .cas thead th {
    color: var(--text-3);
    font: var(--secondary);
    padding-top: var(--space-3);
  }
  .qt tbody th,
  .cas tbody th {
    text-align: left;
  }
  .qt tbody th {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .qt td {
    color: var(--text-2);
    width: 90px;
  }
  .qt td.you {
    color: var(--text);
    font-weight: 500;
  }
  .sr {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }
  .legend {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-4);
    padding: var(--space-4) var(--space-5) 0;
    font: var(--secondary);
    color: var(--text-2);
  }
  .legend i {
    display: inline-block;
    width: 8px;
    height: 3px;
    border-radius: var(--radius-round);
    margin-right: var(--space-2);
    vertical-align: middle;
  }
  .legend i.you {
    background: var(--chart-you);
  }
  .legend i.them {
    background: var(--chart-opponent);
  }
  .prow {
    display: grid;
    grid-template-columns: 108px minmax(0, 1fr);
    align-items: center;
    padding: var(--space-5);
    border-bottom: 1px solid var(--divider);
  }
  .pn {
    font: var(--body-strong);
  }
  .pbars {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 56px;
    gap: var(--space-3) var(--space-4);
    align-items: center;
  }
  .track {
    height: 6px;
    border-radius: var(--radius-round);
    background: var(--border);
    overflow: hidden;
  }
  .fill {
    display: block;
    height: 100%;
    border-radius: var(--radius-round);
  }
  .fill.you {
    background: var(--chart-you);
  }
  .fill.them {
    background: var(--chart-opponent);
  }
  .pv {
    text-align: right;
    font-weight: 500;
  }
  .pv.dim {
    color: var(--text-2);
    font-weight: 400;
  }
  .pv.bad {
    color: var(--loss);
  }
  .note {
    margin: 0;
    padding: var(--space-4) var(--space-5);
    color: var(--text-3);
    font: var(--secondary);
  }
  .orow {
    display: grid;
    grid-template-columns: minmax(0, 2.2fr) 64px minmax(0, 1.6fr) 64px 72px;
    gap: var(--space-5);
    align-items: center;
    padding: var(--space-3) var(--space-5);
    border-top: 1px solid var(--divider);
  }
  .orow.head {
    border-top: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .orow .r {
    text-align: right;
  }
  .on {
    font: var(--body-strong);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .eco {
    color: var(--text-3);
    font-weight: 400;
    margin-left: 0.35em;
  }
  .wdl {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 72px;
    gap: var(--space-3);
    align-items: center;
  }
  .wdl .bar {
    display: flex;
    gap: 1px;
    height: 6px;
    border-radius: var(--radius-round);
    overflow: hidden;
  }
  .wdl .bar span {
    display: block;
  }
  .bar .w {
    background: var(--win);
  }
  .bar .d {
    background: var(--draw);
  }
  .bar .l {
    background: var(--loss);
  }
  .wdl .t {
    color: var(--text-2);
    font: var(--secondary);
  }
  .strong {
    font-weight: 500;
  }
  .dim {
    color: var(--text-2);
  }
  .more {
    display: block;
    width: 100%;
    padding: var(--space-3) var(--space-5);
    border: 0;
    border-top: 1px solid var(--divider);
    background: transparent;
    color: var(--yours);                         /* OPEN-6 E: a text link ("Show all N") */
    font: var(--secondary);
    text-align: left;
    cursor: pointer;
  }
  .more:hover {
    color: var(--text);
  }
  .ends {
    padding: var(--space-4) var(--space-5) var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .eh {
    display: flex;
    justify-content: space-between;
    margin-bottom: var(--space-2);
  }
  .ebar {
    display: flex;
    height: 8px;
    border-radius: 3px; /* token-exempt: a small mark: an 8 px bar keeps 3 px */
    overflow: hidden;
    gap: 1px;
  }
  .ebar span {
    display: block;
  }
  .ebar .m {
    background: var(--text);
  }
  .ebar .rs {
    background: var(--text-3);
  }
  .ebar .tm {
    background: var(--disabled);
  }
  .ebar .ot {
    background: var(--raised);
  }
  .el {
    display: flex;
    justify-content: space-between;
    margin-top: var(--space-2);
    font: var(--secondary);
    color: var(--text-2);
  }
  .heat {
    padding: var(--space-4) var(--space-5) var(--space-4);
  }
  .hrow {
    display: grid;
    grid-template-columns: 32px repeat(6, minmax(0, 1fr));
    gap: var(--space-1);
    margin-bottom: var(--space-1);
    align-items: center;
  }
  .hrow.hh {
    font: var(--chart-label);                    /* UX-2 (31): as the ticks; the row's line and figures as they were */
    line-height: inherit;
    font-variant-numeric: inherit;
    color: var(--text-3);
    text-align: center;
  }
  .hd {
    font-size: 11px;
    color: var(--text-3);
  }
  .cell {
    height: 18px;
    border-radius: var(--radius-board);
  }
  .cell.best {
    box-shadow: 0 0 0 1.5px var(--text);
  }
  .best {
    margin: var(--space-3) 0 0;
    font: var(--secondary);
    color: var(--text-2);
  }
  .best .strong {
    color: var(--text);
  }
  .cas td {
    color: var(--text-2);
  }
  .cas td.strong {
    color: var(--text);
  }
  .cas tbody tr {
    border-top: 1px solid var(--divider);
  }
  .cas tbody th,
  .cas tbody td {
    padding: var(--space-3) var(--space-5);
  }
  /* DESIGN-1b (his yes, bars-tween): a filter change moves each bar from its old length to its new one */
  .fill,
  .split > span,
  .wdl .bar > span,
  .ebar > span {
    transition: width var(--motion-standard) var(--ease);
  }
</style>
