<script lang="ts">
  /** A friend's profile (MinimalFriend.html; rulings S3, G1, G3, G4): ratings, your games together
   *  (Chess.com and Lichess games between your linked accounts), scouting, results by time control, how
   *  their games end, and their recent games with Analyse on request. All from the games' headers and
   *  moves; no engine runs here. Data over an hour old refreshes on open; Refresh does it now. */
  import { onDestroy, onMount, tick } from 'svelte'
  import { sidecar } from '../api'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import Avatar from './Avatar.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import ChallengePopover from './ChallengePopover.svelte'
  import { floating } from '../ui/floating'
  import { sparkline } from '../home/homeModel'
  import { friendsApi, type OpeningRow, type Profile, type RecentGame } from './friendsApi'
  import {
    ago, dayLabel, deltaLabel, outcomeWord, presence, recordLabel, scoutingNote, shortOpening, siteLabel, speedLabel, splitLine, strip,
    tcLabel, wdlWidths,
  } from './friendsModel'
  import { errorText, friendsState, mine, refreshList } from './friendsState.svelte'

  interface Props {
    handle: string
    onback: () => void
    onanalyse: (gameId: number, label: string) => void
    now?: number
  }
  let { handle, onback, onanalyse, now = Date.now() }: Props = $props()
  let profile = $state<Profile | null>(null)
  let error = $state<string | null>(null)
  let tab = $state<'asWhite' | 'vsE4' | 'vsD4'>('asWhite')
  let recentLimit = $state(10)
  let menu = $state(false)
  /** Remove friend and Block ask first, like Delete account (BETA-5 ruling S5) */
  let asking = $state<'remove' | 'block' | null>(null)
  let acting = $state(false)
  // UX-2 (61, friends#32): a failed Remove or Block says so inside its question; a failed Refresh in the place of "Updated …"
  let askError = $state<string | null>(null)
  let refreshError = $state<string | null>(null)
  let allTogether = $state(false)
  // FRIENDS-2 (MinimalFriend-challenge.html): Challenge, for a friend online (C2)
  let challenging = $state(false)

  async function load(refresh = true) {
    try {
      profile = await friendsApi.profile(handle, mine(), recentLimit, 0, refresh)
      error = null
    } catch (e) {
      error = errorText(e)
    }
  }
  const onData = (d: { handle: string; state: string; message?: string }) => {
    if (d.handle.toLowerCase() !== handle.toLowerCase()) return
    if (d.state === 'done') void load(false)
    else if (d.state === 'error' && profile) profile.data.fetching = false
    else if (d.state === 'fetching' && profile) profile.data.fetching = true
  }
  onMount(() => {
    sidecar.on('friend_data', onData)
    void load(true)
  })
  onDestroy(() => sidecar.off('friend_data', onData))

  async function refresh() {
    if (!profile) return
    profile.data.fetching = true
    refreshError = null
    try {
      await friendsApi.refresh(handle)
    } catch (e) {
      // UX-1 C (friends#5): no friend_data event comes when the call itself fails, so "Updating…" ends here
      refreshError = errorText(e)
      if (profile) profile.data.fetching = false
    }
  }
  async function older() {
    if (!profile) return
    profile.data.fetching = true
    await friendsApi.refresh(handle, true).catch((e) => {
      error = errorText(e)
      if (profile) profile.data.fetching = false
    })
  }
  /** DESIGN-1 C4: Show 50 more is disabled while its load runs (a double click asked for 100) */
  let loadingMore = $state(false)
  async function more() {
    if (loadingMore) return
    loadingMore = true
    try {
      recentLimit += 50
      await load(false)
    } finally {
      loadingMore = false
    }
  }
  function toggleMenu() {
    menu = !menu
    asking = null
    askError = null
  }
  // UX-1 C (friends#3): the ··· menu closes on Esc or a click outside; the question takes the focus on Keep, and closing
  // gives it back to the ··· button
  let moreEl: HTMLDivElement | undefined = $state()
  const moreButton = () => moreEl?.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')
  function closeMenu(refocus: boolean) {
    menu = false
    asking = null
    askError = null
    if (refocus) void tick().then(() => moreButton()?.focus())
  }
  function ask(kind: 'remove' | 'block') {
    asking = kind
    askError = null
    void tick().then(() => moreEl?.querySelector<HTMLButtonElement>('.menu.asking .pair button:last-child')?.focus())
  }
  function menuKeys(e: KeyboardEvent) {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    const items = [...(e.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>('[role=menuitem]')]
    const i = items.indexOf(document.activeElement as HTMLButtonElement)
    e.preventDefault()
    items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length]?.focus()
  }
  function onWindowKey(e: KeyboardEvent) {
    if (menu && e.key === 'Escape') {
      e.preventDefault()
      closeMenu(true)
    }
  }
  async function removeOrBlock(kind: 'remove' | 'block') {
    acting = true
    askError = null
    try {
      if (kind === 'remove') await friendsApi.remove(handle)
      else await friendsApi.block(handle)
      menu = false
      asking = null
      await refreshList()
      onback()
    } catch (e) {
      askError = errorText(e)
    } finally {
      acting = false
    }
  }

  const SCOUT_TABS: [typeof tab, string][] = [['asWhite', 'As White'], ['vsE4', 'Against 1.e4'], ['vsD4', 'Against 1.d4']]
  function scoutKeys(e: KeyboardEvent) {
    const i = SCOUT_TABS.findIndex(([v]) => v === tab)
    let next: number | null = null
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (i + 1) % SCOUT_TABS.length
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (i + SCOUT_TABS.length - 1) % SCOUT_TABS.length
    if (next === null) return
    e.preventDefault()
    tab = SCOUT_TABS[next][0]
    ;(e.currentTarget as HTMLElement).closest('[role=tablist]')?.querySelector<HTMLElement>(`[data-v="${tab}"]`)?.focus()
  }

  const f = $derived(profile?.friend)
  const p = $derived(f ? presence(f, now) : null)
  const rows = $derived<OpeningRow[]>(profile ? profile.scouting[tab] : [])
  const cc = $derived(f?.linked.find((l) => l.site === 'chesscom'))
  const li = $derived(f?.linked.find((l) => l.site === 'lichess'))
  const updated = $derived(profile?.data.fetchedAt ? `Updated ${ago(new Date(profile.data.fetchedAt).getTime(), now)}` : 'Not loaded yet')
  const together = $derived(profile ? (allTogether ? profile.together : profile.together.slice(0, 5)) : [])
  const source = $derived(friendsState.status?.ratingSource)
  function bar(r: { games: number; won: number; drawn: number; lost: number; score: number | null }) {
    return wdlWidths(r)
  }
  function friendSide(g: RecentGame): 'white' | 'black' | null {
    const u = g.player.toLowerCase()
    return g.white?.toLowerCase() === u ? 'white' : g.black?.toLowerCase() === u ? 'black' : null
  }
  function since(ms: number): string {
    return new Date(ms).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...(new Date(ms).getFullYear() !== new Date(now).getFullYear() ? { year: 'numeric' } : {}) })
  }
</script>

<svelte:window onkeydown={onWindowKey} />

<div class="screen">
  <header>
    <div class="crumb">
      <button type="button" class="back" onclick={onback}>Friends</button><span class="sep" aria-hidden="true">/</span>
      <h1>{handle}</h1>
    </div>
    <div class="actions">
      {#if refreshError && !profile?.data.fetching}<span class="upd bad" role="alert">{refreshError}</span>
      {:else}<span class="upd">{profile?.data.fetching ? 'Updating…' : updated}</span>{/if}
      <Button variant="quiet" disabled={!profile || profile.data.fetching} onclick={refresh}>Refresh</Button>
      {#if profile?.friend.online}
        <div class="chal">
          <Button variant="primary" ariaHaspopup="dialog" ariaExpanded={challenging} onclick={() => (challenging = !challenging)}>Challenge</Button>
          {#if challenging}
            <div class="veil" role="presentation" onclick={() => (challenging = false)}></div>
                  <div class="popat" use:floating={{ gap: 6 }}><ChallengePopover {handle} online={profile.friend.online} onclose={() => (challenging = false)} /></div>
          {/if}
        </div>
      {/if}
      <div class="more" bind:this={moreEl}>
        <Button variant="quiet" ariaLabel="More: Remove friend, Block" ariaExpanded={menu} ariaHaspopup="menu" onclick={toggleMenu}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.8" /><circle cx="12" cy="12" r="1.8" /><circle cx="19" cy="12" r="1.8" /></svg>
        </Button>
        {#if menu}
          <div class="veil menu-veil" role="presentation" onclick={() => closeMenu(false)}></div>
          {#if asking}
            <div class="menu asking" role="alertdialog" aria-labelledby="ask-q">
              <p id="ask-q" class="ask">{asking === 'remove' ? `Remove ${handle} as a friend?` : `Block ${handle}?`}</p>
              {#if askError}<p class="askerr" role="alert">{askError}</p>{/if}
              <div class="pair">
                <Button variant="danger" disabled={acting} onclick={() => removeOrBlock(asking!)}>{asking === 'remove' ? 'Remove' : 'Block'}</Button>
                <Button variant="quiet" onclick={() => closeMenu(true)}>Keep</Button>
              </div>
            </div>
          {:else}
            <div class="menu" role="menu" tabindex="-1" onkeydown={menuKeys}>
              <button type="button" role="menuitem" class="danger" onclick={() => ask('remove')}>Remove friend</button>
              <button type="button" role="menuitem" class="danger" onclick={() => ask('block')}>Block</button>
            </div>
          {/if}
        {/if}
      </div>
    </div>
  </header>

  {#if error && !profile}
    <div class="pad"><EmptyState sentence="Could not open {handle}'s profile." sub={error} tone="error" action={{ label: 'Try again', run: () => load(true) }} /></div>
  {:else if !profile || !f || !p}
    <!-- UX-2 (64, friends#28): the profile's head and strip drawn empty while it loads, the words kept for a screen reader -->
    <main class="page" data-testid="profile-skeleton">
      <p class="vh" role="status">Opening {handle}'s profile…</p>
      <div class="who" aria-hidden="true">
        <Avatar {handle} size={40} />
        <div class="grow">
          <div class="name">{handle}</div>
          <div class="facts"><span><Placeholder w="64px" /></span><span><Placeholder w="150px" /></span><span><Placeholder w="130px" /></span><span><Placeholder w="120px" /></span></div>
        </div>
      </div>
      <div class="strip" aria-hidden="true">
        {#each [0, 1, 2, 3] as i (i)}
          <div class="cell">
            <div class="lab"><Placeholder w="60%" /></div>
            <div class="metric"><Placeholder w="64px" /></div>
            <div class="sm"><Placeholder w="45%" /></div>
          </div>
        {/each}
      </div>
    </main>
  {:else}
    <main class="page arrive">
      <div class="who">
        <Avatar {handle} size={40} online={p.online} />
        <div>
          <div class="name">{handle}</div>
          <div class="facts">
            <span class:on={p.online}>{p.text}</span>
            {#if cc}<span>Chess.com <span class="t2">{cc.username}</span> <span class="ok" title="Verified">✓</span></span>{:else}<span>Chess.com not linked</span>{/if}
            {#if li}<span>Lichess <span class="t2">{li.username}</span> <span class="ok" title="Verified">✓</span></span>{:else}<span>Lichess not linked</span>{/if}
            <span>Friends since {since(f.since)}</span>
          </div>
        </div>
      </div>

      {#if !f.linked.length}
        <EmptyState sentence="{handle} has no linked Chess.com or Lichess account yet, so there are no games to show." />
      {:else}
        <div class="strip">
          {#each strip(profile.ratings) as r (r.site + r.speed)}
            {@const d = deltaLabel(r.delta30)}
            <div class="cell rating">
              <div class="cv">
                <div class="lab">{speedLabel(r.speed)} on {siteLabel(r.site)}</div>
                <div class="metric">{r.rating}</div>
                {#if r.estimate != null}
                  <div class="sm" title="About {r.estimate} on Chess.com, from the {source?.source ?? 'ChessGoals'} table ({source?.retrieved ?? ''})">≈{r.estimate} on Chess.com</div>
                {:else if d}<div class="sm {d.tone}">{d.text}</div>{/if}
              </div>
              {#if r.spark?.length >= 2}
                <!-- FRIENDS-1B D: the rating after each rated game of the last 30 days (scouting.spark_series) -->
                <svg class="spark" width="72" height="26" viewBox="0 0 72 26" aria-hidden="true"
                  ><polyline points={sparkline(r.spark, 72, 26)} fill="none" stroke="var(--chart-line)" stroke-width="1.4" stroke-linejoin="round" /></svg
                >
              {/if}
            </div>
          {/each}
          {#each Array(Math.max(0, 3 - strip(profile.ratings).length)) as _, i (i)}<div class="cell"><div class="lab">&nbsp;</div></div>{/each}
          <div class="cell">
            <div class="lab">Your record</div>
            <div class="metric">{profile.record.games ? recordLabel(profile.record) : '–'}</div>
            <div class="sm muted">{profile.record.games ? `Won, drawn, lost in ${profile.record.games} games` : 'No games together yet'}</div>
          </div>
        </div>

        <div class="two">
          <section class="panel" aria-labelledby="h2h-h">
            <div class="ph"><h2 id="h2h-h">Your games together</h2><span class="muted">Here, on Chess.com and on Lichess</span></div>
            {#if together.length}
              <div class="hrow colhead" aria-hidden="true"><span>You</span><span></span><span>Time</span><span>Opening</span><span>Where</span><span class="r">Date</span></div>
              {#each together as g (g.id)}
                <div class="hrow">
                  <span class="res"><span class="rdot {g.result}" aria-hidden="true"></span>{outcomeWord(g.result)}</span>
                  {#if g.color}
                    <span class="sq {g.color}" role="img" title="You played {g.color === 'white' ? 'White' : 'Black'}" aria-label="You played {g.color === 'white' ? 'White' : 'Black'}"></span>
                  {:else}<span></span>{/if}
                  <span class="t2">{tcLabel(g.time_control)}</span>
                  <span class="el t2" title={g.opening}>{shortOpening(g.opening)} <span class="muted">{g.eco ?? ''}</span></span>
                  <span class="el muted">{g.where}</span>
                  <span class="r muted">{dayLabel(g.ended_at, new Date(now))}</span>
                </div>
              {/each}
              {#if profile.together.length > 5 && !allTogether}
                <div class="pfoot"><button type="button" class="q" onclick={() => (allTogether = true)}>All {profile.together.length} games</button></div>
              {/if}
            {:else}
              <p class="none">No games between you yet{Object.keys(mine()).length ? '' : ': add your usernames in Settings → Accounts to find them'}.</p>
            {/if}
          </section>

          <section class="panel" aria-labelledby="sc-h">
            <div class="ph">
              <h2 id="sc-h">Scouting</h2>
              <!-- UX-1 C (friends#10): tabs as the tabs pattern has them: one Tab stop, the arrows choose, the rows their tabpanel -->
              <div class="seg" role="tablist" aria-label="Scouting view">
                {#each SCOUT_TABS as [v, l] (v)}
                  <button type="button" role="tab" id="sc-tab-{v}" aria-selected={tab === v} aria-controls="sc-panel" tabindex={tab === v ? 0 : -1} data-v={v}
                    class:on={tab === v} onclick={() => (tab = v)} onkeydown={scoutKeys}>{l}</button>
                {/each}
              </div>
            </div>
            <div id="sc-panel" role="tabpanel" aria-labelledby="sc-tab-{tab}">
            {#if rows.length}
              <div class="srow colhead" aria-hidden="true"><span>Opening</span><span class="r">Games</span><span>Won, drawn, lost</span><span class="r">Score</span></div>
              {#each rows as r (r.opening)}
                {@const w = bar(r)}
                <div class="srow">
                  <span class="el" title={r.opening}>{shortOpening(r.opening)} <span class="muted">{r.eco ?? ''}</span></span>
                  <span class="r t2">{r.games}</span>
                  <span class="bar" role="img" aria-label="{r.won} won, {r.drawn} drawn, {r.lost} lost"
                    ><span class="w" style:width="{w[0]}%"></span><span class="d" style:width="{w[1]}%"></span><span class="l" style:width="{w[2]}%"></span></span
                  >
                  <span class="r">{r.score?.toFixed(1)}%</span>
                </div>
              {/each}
            {:else}
              <p class="none">No games of this kind.</p>
            {/if}
            </div>
            <div class="pfoot muted">{scoutingNote(handle, profile.scouting.sites, profile.scouting.oldest, new Date(now))}</div>
          </section>
        </div>

        <div class="two">
          <section class="panel" aria-labelledby="tc-h">
            <div class="ph"><h2 id="tc-h">Results by time control</h2><span class="muted">Score</span></div>
            {#each profile.bySpeed as s, i (s.speed)}
              {@const w = bar(s)}
              <div class="trow" class:first={i === 0}>
                <span>{speedLabel(s.speed)}</span><span class="muted">{s.games} games</span>
                <span class="bar" role="img" aria-label="{s.won} won, {s.drawn} drawn, {s.lost} lost"
                  ><span class="w" style:width="{w[0]}%"></span><span class="d" style:width="{w[1]}%"></span><span class="l" style:width="{w[2]}%"></span></span
                >
                <span class="r">{Math.round(s.score ?? 0)}%</span>
              </div>
            {:else}
              <p class="none">{profile.data.fetching ? 'Loading their games…' : 'No games yet.'}</p>
            {/each}
          </section>
          <section class="panel" aria-labelledby="end-h">
            <div class="ph"><h2 id="end-h">How their games end</h2>{#if profile.endings.games}<span class="muted">Draws {profile.endings.draws.pct}%</span>{/if}</div>
            {#if !profile.endings.games}
              <!-- UX-1 C (friends#11): no games, no 0% figures -->
              <p class="none">{profile.data.fetching ? 'Loading their games…' : 'No games yet.'}</p>
            {:else}
            <div class="ends">
              {#each [['Won', profile.endings.won], ['Lost', profile.endings.lost]] as [label, s] (label)}
                {@const sp = s as typeof profile.endings.won}
                <div>
                  <div class="eh"><span>{label}</span><span class="t2">{sp.pct}%</span></div>
                  <div class="bar" role="img" aria-label={splitLine(sp)}
                    ><span class="m" style:width="{sp.by.mate}%"></span><span class="rs" style:width="{sp.by.resigned}%"></span><span class="tm" style:width="{sp.by.time}%"></span><span class="ot" style:width="{sp.by.other}%"></span></div
                  >
                  <div class="legend">{#each splitLine(sp).split('  ') as part (part)}<span>{part}</span>{/each}</div>
                </div>
              {/each}
            </div>
            {/if}
          </section>
        </div>

        <section class="panel" aria-labelledby="rg-h">
          <div class="ph"><h2 id="rg-h">{handle}'s recent games</h2><span class="muted">Not analysed. Analyse any of them on this computer.</span></div>
          {#if profile.recent.length}
            <div class="rrow colhead" aria-hidden="true"><span class="el" title={handle}>{handle}</span><span>Players</span><span>Opening</span><span>Time</span><span class="r">Date</span><span></span></div>
            {#each profile.recent as g (g.id)}
              {@const side = friendSide(g)}
              <!-- the row opens Analyse, as its button does (the button is the keyboard's way) -->
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
              <div class="rrow" onclick={() => onanalyse(g.id, `${g.white} – ${g.black}`)}>
                <span class="res"><span class="rdot {g.result}" aria-hidden="true"></span>{outcomeWord(g.result)}</span>
                <span class="players">
                  {#each [['white', g.white, g.white_elo], ['black', g.black, g.black_elo]] as [c, n, e] (c)}
                    <span class="el pl"><span class="sq {c}" aria-hidden="true"></span><span class="el" title={e ? `${n} (${e})` : String(n ?? '')}><span class:them={side === c} class:opp={side !== c}>{n}</span> <span class="muted">{e ? `(${e})` : ''}</span></span></span>
                  {/each}
                </span>
                <span class="op"><span class="el t2" title={g.opening}>{shortOpening(g.opening)} <span class="muted">{g.eco ?? ''}</span></span>
                  <Button size="sm" onclick={(e) => (e.stopPropagation(), onanalyse(g.id, `${g.white} – ${g.black}`))}>Analyse</Button></span>
                <span class="t2">{tcLabel(g.time_control)}</span>
                <span class="r muted" title="On {g.where}">{dayLabel(g.ended_at, new Date(now))}</span>
                <svg class="chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
              </div>
            {/each}
          {:else}
            <p class="none">{profile.data.fetching ? 'Loading their games…' : 'No games in the last 12 months.'}</p>
          {/if}
          <div class="pfoot center">
            {#if profile.recentTotal > profile.recent.length}<button type="button" class="q" disabled={loadingMore} onclick={more}>Show 50 more</button>{/if}
            {#if !profile.data.complete}<button type="button" class="q" disabled={profile.data.fetching} onclick={older}>Load games older than 12 months</button>{/if}
          </div>
        </section>
      {/if}
      {#if error}<p class="err" role="alert">{error}</p>{/if}
    </main>
  {/if}
</div>

<style>
  /* the popover's backdrop: a click outside closes it, and what lies under it is out of reach meanwhile */
  .veil {
    position: fixed;
    inset: 0;
    z-index: 29;
    background: transparent;
    border: 0;
    padding: 0;
    cursor: default;
  }
  .chal {
    position: relative;
  }
  .popat {
    position: fixed;
    z-index: 30;
  }
  .screen {
    display: flex;
    flex-direction: column;
    min-height: 0;
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  header {
    height: var(--header-height);
    box-sizing: border-box;
    flex: none;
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
  }
  .back {
    background: none;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
  }
  .back:hover {
    color: var(--text);
  }
  .sep {
    color: var(--disabled);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .actions {
    display: flex;
    align-items: center;
    gap: var(--space-1);
  }
  .upd {
    color: var(--text-3);
    font: var(--secondary);
    margin-right: var(--space-1);
  }
  .more {
    position: relative;
    z-index: 20;
  }
  /* the ··· menu's backdrop (as the Challenge popover's): under the menu and its button, so the button still closes it */
  .menu-veil {
    z-index: 19;
  }
  .more > :global(.btn) {
    position: relative;
    z-index: 21;
  }
  .menu {
    position: absolute;
    right: 0;
    top: calc(100% + 4px);
    z-index: 20;
    min-width: 160px;
    padding: var(--space-1);
    background: var(--raised);                         /* UX-2 (65, friends#30): the app's popover, as the Challenge popover beside it */
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
  }
  .menu button {
    text-align: left;
    background: none;
    border: 0;
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-3);
    color: var(--text-2);
    font: var(--body);
    cursor: pointer;
  }
  .menu button:hover {
    background: var(--selected);                         /* UX-2 (65): --raised no longer shows on the menu's own --raised */
    color: var(--text);
  }
  /* ruling S5: the question, then the red confirming button and a quiet Keep */
  .menu.asking {
    width: 240px;
    padding: var(--space-4);
    gap: var(--space-3);                         /* UX-2 (66, friends#23): was 10px */
  }
  .askerr {
    margin: 0;
    color: var(--loss);
    font: var(--secondary);
    overflow-wrap: anywhere;
  }
  /* UX-1 C (friends#1): its own class; it took the footer buttons' .q (12 px, text-2, a hover fill and a pointer) */
  .ask {
    margin: 0;
    color: var(--text);
    font: var(--body);
    overflow-wrap: anywhere;
  }
  .pair {
    display: flex;
    gap: var(--space-2);
  }
  /* ruling S4: Remove friend and Block are destructive, so red */
  .menu button.danger,
  .menu button.danger:hover {
    color: var(--loss);
  }
  .pad {
    padding: var(--space-6) var(--space-8);
  }
  .page {
    padding: var(--space-6) var(--space-8) var(--space-8);
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
    max-width: 1180px;
    width: 100%;
    box-sizing: border-box;
  }
  .who {
    display: flex;
    align-items: center;
    gap: var(--space-4);                         /* UX-2 (66, friends#23): 14px → 12 */
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .vh {
    position: absolute;
    width: 1px;
    height: 1px;
    margin: -1px;
    padding: 0;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
    border: 0;
  }
  .name {
    font: var(--heading);
  }
  .facts {
    display: flex;
    gap: var(--space-4);                         /* UX-2 (66, friends#23): gap (.facts) 14px → 12 */
    color: var(--text-3);
    font: var(--secondary);
  }
  .facts .on,
  .ok {
    color: var(--win);
  }
  .t2 {
    color: var(--text-2);
  }
  .muted {
    color: var(--text-3);
    font: var(--secondary);
  }
  .strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .cell {
    padding: var(--space-4) var(--space-5);                         /* UX-2 (66, friends#23): was 14px 16px */
    border-left: 1px solid var(--border);
  }
  .cell:first-child {
    border-left: 0;
  }
  .cell.rating {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: var(--space-3);                         /* UX-2 (66, friends#23): gap (.cell.rating) 10px → 8 */
    min-width: 0;
  }
  .cv {
    min-width: 0;
  }
  .spark {
    flex: none;
  }
  .lab {
    color: var(--text-2);
    font: var(--secondary);
    margin-bottom: var(--space-1);
  }
  .metric {
    font: var(--metric);
    letter-spacing: var(--metric-letter-spacing);
  }
  .sm {
    font: var(--secondary);
    margin-top: var(--space-1);
    color: var(--text-3);
  }
  .sm.up {
    color: var(--win);
  }
  .sm.down {
    color: var(--loss);
  }
  .two {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: var(--space-5);
    align-items: start;
  }
  .panel {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
    min-width: 0;
  }
  .ph {
    box-sizing: content-box;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
    padding: 0 var(--space-5);
    border-bottom: 1px solid var(--border);
  }
  h2 {
    margin: 0;
    font: var(--body-strong);
    white-space: nowrap;
  }
  .colhead {
    height: 30px !important;
    color: var(--text-3);
    font: var(--secondary);
    border-top: 0 !important;
  }
  .hrow {
    box-sizing: content-box;
    display: grid;
    grid-template-columns: 72px 12px 44px minmax(0, 1fr) 84px 64px;
    gap: var(--space-4);                         /* UX-2 (66, friends#23): gap (.hrow) 14px → 12 */
    align-items: center;
    padding: 0 var(--space-5);
    height: 38px;
    border-top: 1px solid var(--divider);
  }
  .srow {
    box-sizing: content-box;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 44px 120px 52px;
    gap: var(--space-4);                         /* UX-2 (66, friends#23): gap (.srow) 14px → 12 */
    align-items: center;
    padding: 0 var(--space-5);
    height: 40px;
    border-top: 1px solid var(--divider);
  }
  .trow {
    box-sizing: content-box;
    display: grid;
    grid-template-columns: 72px 84px minmax(0, 1fr) 52px;
    gap: var(--space-4);                         /* UX-2 (66, friends#23): gap (.trow) 14px → 12 */
    align-items: center;
    padding: 0 var(--space-5);
    height: 40px;
    border-top: 1px solid var(--divider);
  }
  .trow.first {
    border-top: 0;
  }
  .rrow {
    display: grid;
    grid-template-columns: 72px minmax(0, 1.1fr) minmax(0, 1.4fr) 56px 64px 14px;
    gap: var(--space-6);
    align-items: center;
    padding: var(--space-3) var(--space-5);
    border-top: 1px solid var(--divider);
  }
  .rrow:not(.colhead):hover {
    background: var(--surface);
  }
  .rrow:not(.colhead) {
    cursor: pointer;
  }
  .chev {
    color: var(--text-3);
  }
  /* UX-1 C (friends#2): opacity, not visibility, so Tab still reaches the button (the keyboard's way to Analyse) */
  .rrow .op :global(button) {
    opacity: 0;
  }
  .rrow:hover .op :global(button),
  .rrow:focus-within .op :global(button) {
    opacity: 1;
  }
  .op {
    display: flex;
    align-items: center;
    gap: var(--space-3);                         /* UX-2 (66, friends#23): gap (.op) 10px → 8 */
    min-width: 0;
  }
  .players {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);                         /* UX-2 (66, friends#23): gap (.players) 3px → 4 */
    min-width: 0;
  }
  .pl {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .them {
    color: var(--text-2);
  }
  .opp {
    color: var(--text);
    font-weight: 500;
  }
  .sq {
    flex: none;
    width: 9px;
    height: 9px;
    border-radius: 2px; /* token-exempt: a small mark: a colour square or a checkbox under 14 px keeps 2-3 px */
    box-sizing: border-box;
  }
  .sq.white {
    background: var(--text);
    border: 1px solid var(--text);
  }
  .sq.black {
    background: var(--bg);
    border: 1px solid var(--draw);
  }
  .r {
    text-align: right;
  }
  .res {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .rdot {
    width: 7px;
    height: 7px;
    border-radius: var(--radius-round);
    background: var(--draw);
  }
  .rdot.won {
    background: var(--win);
  }
  .rdot.lost {
    background: var(--loss);
  }
  .el {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    min-width: 0;
  }
  .bar {
    display: flex;
    height: 6px;
    border-radius: var(--radius-round);
    overflow: hidden;
    gap: 1px;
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
  .bar .m {
    background: var(--text);
  }
  .bar .rs {
    background: var(--text-3);
  }
  .bar .tm {
    background: var(--disabled);
  }
  .bar .ot {
    background: var(--selected);
  }
  .ends {
    padding: var(--space-4) var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .eh {
    display: flex;
    justify-content: space-between;
    margin-bottom: var(--space-2);
  }
  .legend {
    display: flex;
    gap: var(--space-5);                         /* UX-2 (66, friends#23): gap (.legend) 18px → 16 */
    margin-top: var(--space-2);
    color: var(--text-3);
    font: var(--secondary);
  }
  .seg {
    display: flex;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .seg button {
    flex: none;
    white-space: nowrap;
    background: transparent;
    border: 0;
    border-radius: var(--radius-board);
    padding: var(--space-1) var(--space-3);
    color: var(--text-3);
    font: var(--secondary);
    cursor: pointer;
  }
  .seg button:hover:not(.on) {
    color: var(--text);
  }
  .seg button.on {
    background: var(--selected);
    color: var(--text);
  }
  .pfoot {
    padding: var(--space-3) var(--space-5);                         /* UX-2 (66, friends#23): was 9px 16px */
    border-top: 1px solid var(--divider);
  }
  .pfoot.center {
    display: flex;
    justify-content: center;
    gap: var(--space-3);
  }
  .pfoot:empty {
    display: none;
  }
  .q {
    background: transparent;
    border: 0;
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
    cursor: pointer;
  }
  .q:hover:not(:disabled) {
    background: var(--raised);
    color: var(--text);
  }
  .q:disabled {
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    cursor: default;
  }
  .none {
    margin: 0;
    padding: var(--space-4) var(--space-5);
    color: var(--text-3);
    font: var(--secondary);
  }
  .err {
    margin: 0;
    color: var(--loss);
  }
  .upd.bad {
    color: var(--loss);
  }
</style>
