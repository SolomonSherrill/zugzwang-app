<script lang="ts">
  /**
   * WEB-1 E: the website's Games figures that need no engine (the board WB2Games' row of four): results as White and as Black,
   * how the losses end, the most-played openings with the score in each. Every figure says the games it rests on and waits
   * for the minimum (config.FIGURE_MIN_GAMES) before it shows.
   */
  import { onMount } from 'svelte'
  import { api, sidecar, type GamesOverview, type GamesOverviewColour } from '../api'
  import { sampleText } from '../home/homeModel'

  let o = $state<GamesOverview | null>(null)
  function load() {
    void api.gamesOverview().then((v) => (o = v)).catch(() => {})
  }
  onMount(() => {
    load()
    const again = () => load()
    sidecar.on('sync_done', again)
    sidecar.on('sync_finished', again)
    return () => {
      sidecar.off('sync_done', again)
      sidecar.off('sync_finished', again)
    }
  })
  const pct = (v: number | null) => (v == null ? '' : `${Math.round(v)}%`)
  const fmt = (n: number) => n.toLocaleString('en-US')
</script>

{#snippet colour(title: string, c: GamesOverviewColour)}
  <section class="stat" data-testid="figure-colour">
    <h3>{title}</h3>
    {#if c.shown}
      <div class="wdl" role="img" aria-label="{c.win} won, {c.draw} drawn, {c.loss} lost">
        <span class="w" style:flex-grow={c.win}></span><span class="d" style:flex-grow={c.draw}></span><span class="l" style:flex-grow={c.loss}></span>
      </div>
      <div class="nums"><span class="win">{fmt(c.win)} won</span><span>{fmt(c.draw)} drawn</span><span class="loss">{fmt(c.loss)} lost</span></div>
      <p class="foot">{fmt(c.games)} games · you score {pct(c.score)}</p>
    {:else}
      <p class="wait">{sampleText(c.games, o!.minimum, 'game')}</p>
    {/if}
  </section>
{/snippet}

{#if o}
  <div class="figs" data-testid="games-figures">
    {@render colour('As White', o.byColour.white)}
    {@render colour('As Black', o.byColour.black)}
    <section class="stat" data-testid="figure-losses">
      <h3>How your losses end</h3>
      {#if o.losses.shown}
        <dl>
          {#each o.losses.ends as e (e.key)}<dt>{e.label}</dt><dd>{fmt(e.count)}</dd>{/each}
        </dl>
        <p class="foot">From {fmt(o.losses.games)} losses. You won {fmt(o.losses.wonOnTime)} on time.</p>
      {:else}
        <p class="wait">{sampleText(o.losses.games, o.minimum, 'loss', 'losses')}</p>
      {/if}
    </section>
    <section class="stat wide" data-testid="figure-openings">
      <h3>Your most-played openings</h3>
      {#if o.openings.some((x) => x.shown)}
        <ul>
          {#each o.openings.filter((x) => x.shown) as x (x.color + x.name)}
            <li><span class="sq {x.color}" role="img" aria-label={x.color === 'white' ? 'As White' : 'As Black'}></span><span class="nm">{x.name}</span><span class="n">{fmt(x.games)} · {pct(x.score)}</span></li>
          {/each}
        </ul>
        <p class="foot">Games · your score; an opening shows from {o.minimum} games</p>
      {:else}
        <p class="wait">An opening shows once you have played it {o.minimum} times</p>
      {/if}
    </section>
  </div>
{/if}

<style>
  .figs {
    display: flex;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
    flex-wrap: wrap;
  }
  .stat {
    flex: 1 1 180px;
    min-width: 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    padding: var(--space-4) var(--space-4);
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .stat.wide {
    flex: 1.5 1 240px;
  }
  h3 {
    margin: 0;
    font: var(--secondary);
    color: var(--text-3);
    font-weight: 400;
  }
  .wdl {
    display: flex;
    height: 8px;
    border-radius: var(--radius-round);
    overflow: hidden;
    gap: var(--space-1);
  }
  .wdl .w {
    background: var(--win);
  }
  .wdl .d {
    background: var(--draw);
  }
  .wdl .l {
    background: var(--loss);
  }
  .nums {
    display: flex;
    justify-content: space-between;
    font: var(--secondary);
    color: var(--text-2);
  }
  .win {
    color: var(--win);
  }
  .loss {
    color: var(--loss);
  }
  .foot,
  .wait {
    margin: 0;
    margin-top: auto;
    font: var(--secondary);
    color: var(--text-3);
  }
  dl {
    margin: 0;
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-1) var(--space-4);
    font-size: 13px;
  }
  dt {
    color: var(--text);
  }
  dd {
    margin: 0;
    color: var(--text-3);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
  }
  li {
    display: grid;
    grid-template-columns: 12px minmax(0, 1fr) auto;
    gap: var(--space-3);
    align-items: center;
  }
  .nm {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .n {
    color: var(--text-3);
  }
  .sq {
    width: 10px;
    height: 10px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
    border: 1px solid var(--border-strong);
  }
  .sq.white {
    background: var(--side-white);
  }
  .sq.black {
    background: var(--side-black);
  }
</style>
