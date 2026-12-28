<script lang="ts">
  /** Friends, signed in (MinimalFriends.html): add by handle, requests, the friends list (online
   *  first), and your linked accounts until both are proven. FRIENDS-2: a Challenge button on each online friend's
   *  row opens the Challenge popover (MinimalFriends-challenge.html; ruling C2: none for a friend offline). */
  import Button from '../ui/Button.svelte'
  import Avatar from './Avatar.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import ChallengePopover from './ChallengePopover.svelte'
  import { floating } from '../ui/floating'
  import LinkedAccounts from './LinkedAccounts.svelte'
  import { friendsApi, type FriendsList, type Linked } from './friendsApi'
  import { agoLabel, dayLabel, handleShape, onlineFirst, presence, ratingCell, recordLabel } from './friendsModel'
  import { errorText, friendsState, refreshList } from './friendsState.svelte'

  interface Props {
    /** null while the list loads: the page drawn empty, its rows as placeholders (UX-2, 64) */
    list: FriendsList | null
    linked: Linked[] | null
    onopen: (handle: string) => void
    onlinked: () => void
    /** "now", for the harness's fixed clock */
    now?: number
  }
  let { list, linked, onopen, onlinked, now = Date.now() }: Props = $props()
  let add = $state('')
  let note = $state<{ text: string; bad: boolean } | null>(null)
  let busy = $state(false)
  const friends = $derived(list ? onlineFirst(list.friends) : [])
  const source = $derived(friendsState.status?.ratingSource?.source.split(',')[0] ?? 'ChessGoals')
  const requests = $derived(
    list
      ? [...list.incoming.map((r) => ({ ...r, dir: 'in' as const })), ...list.outgoing.map((r) => ({ ...r, dir: 'out' as const }))]
      : [],
  )
  const needLinks = $derived(linked !== null && !(['chesscom', 'lichess'] as const).every((s) => linked.some((l) => l.site === s && l.verified)))

  async function send() {
    const h = add.trim()
    const bad = handleShape(h)
    if (!h || bad) {
      note = { text: bad ?? 'Type a handle.', bad: true }
      return
    }
    busy = true
    note = null
    try {
      const r = await friendsApi.request(h)
      note = { text: r.status === 'friends' ? `You and ${r.handle} are friends.` : `Request sent to ${r.handle}.`, bad: false }
      add = ''
      await refreshList()
    } catch (e) {
      note = { text: errorText(e), bad: true }
    } finally {
      busy = false
    }
  }
  // UX-2 (60, friends#31): a row's Accept, Decline, Cancel or Unblock is busy on its own (its buttons off while the call runs, so a
  // double click sends once) and its error shows in that row, not in the add-friend line at the top. Keyed "in:<id>", "out:<id>", "b:<handle>"
  let rowBusy = $state<Record<string, boolean>>({})
  let rowError = $state<Record<string, string>>({})
  async function act(key: string, fn: () => Promise<unknown>) {
    if (rowBusy[key]) return
    rowBusy[key] = true
    delete rowError[key]
    try {
      await fn()
      await refreshList()
    } catch (e) {
      rowError[key] = errorText(e)
    } finally {
      delete rowBusy[key]
    }
  }
  // FRIENDS-2: the Challenge popover, open for one friend at a time
  let challenging = $state<string | null>(null)
</script>

<main class="page">
  <div class="add">
    <label class="search">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"
        ><circle cx="9" cy="8" r="4" /><path d="M2 21c1-4 4-6 7-6s6 2 7 6M19 8v6M16 11h6" /></svg
      >
      <input type="text" spellcheck="false" autocomplete="off" placeholder="Add a friend by their handle" aria-label="Friend's handle" bind:value={add}
        onkeydown={(e) => e.key === 'Enter' && send()} />
    </label>
    <Button disabled={busy} onclick={send}>Send request</Button>
    {#if note}<span class="note" class:bad={note.bad} role="status">{note.text}</span>{/if}
  </div>

  {#if !list && friendsState.incomingHint > 0}
    <!-- UX-2 (64): the requests the heartbeat has counted, drawn empty while the list loads, so the friends below do not move -->
    <section class="panel" aria-hidden="true" data-testid="requests-skeleton">
      <div class="phead bordered"><h2>Requests <span class="count yours">{friendsState.incomingHint}</span></h2></div>
      <ul>
        {#each Array(friendsState.incomingHint) as _, i (i)}
          <li class="req" class:first={i === 0}>
            <span class="avsk small"></span>
            <span class="grow"><Placeholder w="{[38, 30, 44][i % 3]}%" /></span>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
  {#if requests.length}
    <section class="panel" aria-labelledby="req-h">
      <div class="phead bordered"><h2 id="req-h">Requests <span class="count yours">{requests.length}</span></h2></div>
      <ul>
        {#each requests as r, i (r.dir + r.id)}
          {@const key = r.dir + ':' + r.id}
          <li class="req" class:first={i === 0}>
            <Avatar handle={r.handle} size={24} />
            <span class="strong">{r.handle}</span>
            <span class="text2">{r.dir === 'in' ? 'wants to be friends' : 'Request sent'}</span>
            <span class="grow"></span>
            {#if rowError[key]}<span class="rowerr" role="alert">{rowError[key]}</span>{:else}<span class="when">{agoLabel(r.created, now)}</span>{/if}
            {#if r.dir === 'in'}
              <span class="pair">
                <Button disabled={!!rowBusy[key]} onclick={() => act(key, () => friendsApi.answer(r.id, true))}>Accept</Button>
                <Button variant="quiet" disabled={!!rowBusy[key]} onclick={() => act(key, () => friendsApi.answer(r.id, false))}>Decline</Button>
              </span>
            {:else}
              <Button variant="quiet" disabled={!!rowBusy[key]} onclick={() => act(key, () => friendsApi.cancel(r.id))}>Cancel</Button>
            {/if}
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  <section class="panel" aria-labelledby="fr-h">
    <div class="phead"><h2 id="fr-h">Friends <span class="count">{#if list}{friends.length}{:else}<Placeholder w="14px" />{/if}</span></h2><span class="muted">Online first</span></div>
    {#if !list}
      <!-- UX-2 (64, friends#28): the list's own layout, empty, while it loads; the words stay for a screen reader -->
      <p class="vh" role="status">Opening your friends…</p>
      <div class="grid colhead" aria-hidden="true"><span>Friend</span><span>Ratings</span><span>Won, drawn, lost</span><span>Last game</span><span></span></div>
      <ul aria-hidden="true" data-testid="friends-skeleton">
        {#each [64, 52, 72, 58, 46] as w, i (i)}
          <li class="fli sk">
            <div class="grid row four">
              <span class="who">
                <span class="avsk"></span>
                <span class="names"><span class="el strong"><Placeholder w="{w}%" /></span><span class="el sub"><Placeholder w="40%" /></span></span>
              </span>
              <span class="el ratings"><Placeholder w="{w + 10}%" /></span>
              <span><Placeholder w="70%" /></span>
              <span><Placeholder w="60%" /></span>
            </div>
            <span class="end"></span>
          </li>
        {/each}
      </ul>
    {:else if friends.length}
      <div class="grid colhead" aria-hidden="true"><span>Friend</span><span>Ratings</span><span>Won, drawn, lost</span><span>Last game</span><span></span></div>
      <ul class="arrive">
        {#each friends as f (f.handle)}
          {@const p = presence(f, now)}
          <li class="fli">
            <button type="button" class="grid row four" onclick={() => onopen(f.handle)} aria-label="{f.handle}, {p.text}">
              <span class="who">
                <Avatar handle={f.handle} size={28} online={p.online} />
                <span class="names"><span class="el strong">{f.handle}</span><span class="el sub" class:on={p.online}>{p.text}</span></span>
              </span>
              <span class="el ratings">
                {#if !f.linked.length}<span class="muted">No linked accounts</span>
                {:else if !f.ratings.length}<span class="muted">{f.hasData ? 'No rated games' : 'Loading…'}</span>
                {:else}
                  {#each f.ratings as r (r.speed)}
                    {@const c = ratingCell(r, source)}
                    <span title={c.title}>{c.label} <span class="fig">{c.value}</span></span>
                  {/each}
                {/if}
              </span>
              {#if f.record.games}<span class="fig">{recordLabel(f.record)}</span>{:else}<span class="muted">No games yet</span>{/if}
              <span class="muted">{dayLabel(f.lastGame, new Date(now))}</span>
            </button>
            <span class="end">
              {#if p.online}
                <Button size="sm" ariaHaspopup="dialog" ariaExpanded={challenging === f.handle} onclick={() => (challenging = challenging === f.handle ? null : f.handle)}
                  >Challenge</Button
                >
                {#if challenging === f.handle}
                  <div class="veil" role="presentation" onclick={() => (challenging = null)}></div>
                  <div class="popat" use:floating><ChallengePopover handle={f.handle} online={p.online} onclose={() => (challenging = null)} /></div>
                {/if}
              {/if}
            </span>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="empty">No friends yet. Add one by their handle above; they accept in their app.</p>
    {/if}
  </section>

  {#if (needLinks || friendsState.chesscomLink.state === 'linked') && linked}<LinkedAccounts {linked} onchange={onlinked} />{/if}

  {#if list?.blocked.length}
    <p class="blocked">
      Blocked: {#each list.blocked as b, i (b.handle)}{@const key = 'b:' + b.handle}{i ? ', ' : ''}{b.handle}
        <button type="button" class="link" disabled={!!rowBusy[key]} onclick={() => act(key, () => friendsApi.unblock(b.handle))}>Unblock</button
        >{#if rowError[key]}<span class="rowerr" role="alert">{rowError[key]}</span>{/if}{/each}
    </p>
  {/if}
  {#if list}<p class="foot">
    Ratings come from your friends' linked Chess.com and Lichess accounts. A Lichess-only rating shows as ≈, converted to the Chess.com scale with the
    ChessGoals rating comparison.
  </p>{/if}
</main>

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
  /* FRIENDS-2: the row's link and its Challenge cell side by side, the columns as the header's five */
  .fli {
    display: flex;
    align-items: stretch;
    position: relative;
    border-top: 1px solid var(--divider);
  }
  .fli:hover {
    background: var(--surface);
  }
  .fli .row {
    flex: 1;
    min-width: 0;
    border-top: 0;
    padding-right: 0;
  }
  .fli .row:hover {
    background: transparent;
  }
  .grid.four {
    grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.2fr) 120px 84px;
  }
  .fli > .end {
    flex: none;
    box-sizing: content-box;
    width: 104px;
    margin-left: var(--space-6);
    padding-right: var(--space-5);
    display: flex;
    align-items: center;
    justify-content: flex-end;
    position: relative;
  }
  /* placed by use:floating (position: fixed at the row's Challenge cell), so the panel's overflow: hidden cannot
     clip it; below the row, or above it when there is no room below (BETA-6 B) */
  .popat {
    position: fixed;
    z-index: 30;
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
  .add {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .search {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    width: 320px;
    padding: var(--space-1) var(--space-3);
    box-sizing: border-box;
    border: 1px solid var(--border-control);                         /* UX-1 C (friends#24): an input's border */
    border-radius: var(--radius-control);
    background: var(--surface);
    color: var(--text-3);
  }
  .search:focus-within {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .search input {
    flex: 1;
    min-width: 0;
    background: transparent;
    border: 0;
    outline: none;
    color: var(--text);
    font: var(--secondary);
  }
  .note {
    font: var(--secondary);
    color: var(--text-2);
  }
  .note.bad {
    color: var(--loss);
  }
  .panel {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .phead {
    box-sizing: content-box;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-5);
  }
  .phead.bordered {
    border-bottom: 1px solid var(--border);
  }
  h2 {
    margin: 0;
    font: var(--body-strong);
  }
  .count,
  .muted,
  .when {
    color: var(--text-3);
    font-weight: 400;
  }
  .count.yours {
    color: var(--yours);                         /* OPEN-6 E: requests, waiting for you */
  }
  .muted,
  .when {
    font: var(--secondary);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .req {
    box-sizing: content-box;
    display: flex;
    align-items: center;
    gap: var(--space-4);
    height: 48px;
    padding: 0 var(--space-5);
    border-top: 1px solid var(--divider);
  }
  .req.first {
    border-top: 0;
  }
  .pair {
    display: flex;
    gap: var(--space-2);
  }
  .strong {
    font-weight: 500;
  }
  .text2 {
    color: var(--text-2);
  }
  .grow {
    flex: 1;
  }
  .grid {
    display: grid;
    grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.2fr) 120px 84px 104px;
    gap: var(--space-6);
    align-items: center;
    padding: 0 var(--space-5);
  }
  .colhead {
    box-sizing: content-box;
    height: 30px;
    color: var(--text-3);
    font: var(--secondary);
    border-top: 1px solid var(--border);
  }
  .row {
    box-sizing: content-box;
    width: 100%;
    height: 52px;
    border: 0;
    border-top: 1px solid var(--divider);
    background: transparent;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  .row:hover {
    background: var(--surface);
  }
  .row:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
  .who {
    display: flex;
    align-items: center;
    gap: var(--space-3);                         /* UX-2 (66, friends#24): was 10px */
    min-width: 0;
  }
  .names {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .el {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  .sub {
    color: var(--text-3);
    font: var(--secondary);
  }
  .sub.on {
    color: var(--win);
  }
  .ratings {
    display: flex;
    gap: var(--space-4);                         /* UX-2 (66, friends#24): was 14px */
    color: var(--text-2);
  }
  .fig {
    color: var(--text);
  }
  .empty,
  .foot,
  .blocked {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .empty {
    padding: 0 var(--space-5) var(--space-5);
  }
  .link:disabled {
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    cursor: default;
  }
  /* UX-2 (60): a row's own error, in the place of its time (a request) or after its Unblock */
  .rowerr {
    color: var(--loss);
    font: var(--secondary);
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .blocked .rowerr {
    margin-left: var(--space-3);
  }
  /* UX-2 (64): the loading rows: an avatar's circle, the row's own size; no pointer, no hover */
  .fli.sk,
  .fli.sk:hover {
    background: transparent;
  }
  .fli.sk .row {
    cursor: default;
  }
  .avsk.small {
    width: 24px;
    height: 24px;
  }
  .fli.sk .names {
    flex: 1;
  }
  .avsk {
    flex: none;
    width: 28px;
    height: 28px;
    border-radius: var(--radius-round);
    background: var(--raised);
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
  .link {
    background: none;
    border: 0;
    padding: 0 var(--space-1);
    color: var(--yours);                         /* OPEN-6 E: a text link */
    text-decoration: underline;
    font: inherit;
    cursor: pointer;
  }
  .link:hover:not(:disabled) {
    color: var(--text);                          /* DESIGN-1 C4: a text link's hover, as the app's other links (Home, Coach, Flag this) */
  }
</style>
