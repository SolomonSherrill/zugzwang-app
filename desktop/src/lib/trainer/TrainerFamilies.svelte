<script lang="ts">
  /**
   * Openings (OPEN-6 C; DESIGN.md "OPEN-6"; drawings O6Repertoire, O6Explore): two tabs, "Your repertoire" (the openings
   * saved per colour, Due today, Not covered yet) and "Explore" (the gallery with its scores). It replaced the lobby's table
   * (UI-BUILD-2 E3, TRAINER-2). The book's states come first, as before: the Standard book's first download, the one-time
   * indexing, no book. Openings opens on Your repertoire once one is saved, else on Explore; the tab, Explore's colour and
   * a Find one filter are kept while the app runs (coming back from an opening returns to them).
   */
  import { onDestroy, onMount } from 'svelte'
  import {
    api, sidecar, type Color, type ExploreOpening, type ExplorePayload, type OpeningDescription, type RepertoireGap,
    type RepertoirePayload, type TrainerFamilySummary,
  } from '../api'
  import EmptyState from '../ui/EmptyState.svelte'
  import { tabIndex, tabKeys } from '../ui/tabKeys'
  import Placeholder from '../ui/Placeholder.svelte'
  import { formatBytes } from '../books'
  import { openingDescriptions } from './descriptions'
  import ExploreTab from './ExploreTab.svelte'
  import RepertoireTab from './RepertoireTab.svelte'
  import { gapLine, initialTab, type OpeningsTab } from './repertoireModel'
  import { kept } from './openingsKept.svelte'

  interface Props {
    /** open an opening's page, in this colour */
    onselect: (f: TrainerFamilySummary, color?: Color) => void
    onsettings: () => void
    /** OPEN-2: Review the lines due (the queue, oldest due first); the lobby's families go with it (no second trainer_lobby) */
    onreview?: (families: TrainerFamilySummary[]) => void
    /** UX-1 C: Review could not start: shown at the top, where its button is (it was printed below the whole lobby) */
    reviewError?: string | null
  }
  let { onselect, onreview = () => {}, reviewError = null }: Props = $props()

  let rep = $state<RepertoirePayload | null>(null)
  let explore = $state<ExplorePayload | null>(null)
  let descriptions = $state<Record<string, OpeningDescription>>({})
  let tabError = $state<string | null>(null)
  let levelJob = $state<{ done: number; total: number } | null>(null)
  let levelError = $state<string | null>(null)
  const tab = $derived<OpeningsTab>(kept.tab ?? initialTab(rep))
  /** the tab the bar marks: none while it is not known yet (the tabs show with the skeleton: UX-1 C) */
  const barTab = $derived<OpeningsTab | null>(kept.tab ?? (rep ? initialTab(rep) : null))

  let loaded = $state(false)
  let error = $state<string | null>(null)
  let families = $state<TrainerFamilySummary[]>([])
  let indexed = $state(false)
  let indexing = $state(false)
  let progress = $state<{ done: number; total: number } | null>(null)
  let bookAvailable = $state(true)
  let bookId = $state<string | null>(null)
  // BOOK1 (FIX-B10): with no trainer book, the first open downloads the Standard book (a progress state)
  let trainerBook = $state<{ id: string; label: string; bytes: number } | null>(null)
  let download = $state<{ done: number; total: number } | null>(null)
  let downloadError = $state<string | null>(null)
  async function refresh() {
    error = null
    try {
      const res = await api.trainerLobby()
      indexed = res.indexed
      indexing = res.indexing
      bookAvailable = res.bookAvailable
      bookId = (res as { bookId?: string | null }).bookId ?? null
      families = res.families
      trainerBook = res.trainerBook ?? null
      if (res.trainerBookJob) download = { done: res.trainerBookJob.done, total: res.trainerBookJob.total }
      loaded = true
      // BOOK1: the first open downloads the Standard book; after a Cancel, the page's button does (CHECK-1 C)
      if (!bookAvailable && trainerBook && !download && !downloadError && !kept.bookCancelled) await installTrainerBook()
      api.booksStatus().then((s) => (bookName = s.books.find((b) => b.id === bookId)?.label ?? null)).catch(() => {})
      if (!indexed && !indexing && bookAvailable) {
        indexing = true
        await api.trainerIndexCoverage()
      }
      if (bookAvailable && !indexing) await loadTabs()
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    }
  }
  /** OPEN-6: the two tabs' data (both, so the tab Openings opens on and a switch need no wait) */
  async function loadTabs() {
    tabError = null
    try {
      const [r, x, d] = await Promise.all([api.repertoire(), api.openingsExplore(), openingDescriptions().catch(() => ({}))])
      rep = r
      explore = x
      descriptions = d
    } catch (e) {
      tabError = e instanceof Error ? e.message : String(e)
    }
  }
  const familyOf = (name: string) => families.find((f) => f.name === name) ?? ({ name } as TrainerFamilySummary)
  function setTab(t: OpeningsTab) {
    kept.tab = t
  }
  function find(g: RepertoireGap, color: Color) {
    kept.exploreColor = color
    kept.at = { uci: g.uci, text: gapLine(g) }
    kept.tab = 'explore'
  }
  function markSaved(name: string, color: Color, on: boolean) {
    if (explore) explore = { ...explore, families: explore.families.map((x) => (x.name === name ? { ...x, saved: { ...x.saved, [color]: on } } : x)) }
  }
  async function save(o: ExploreOpening, color: Color, on: boolean) {
    if (!explore) return
    markSaved(o.name, color, on)
    try {
      await (on ? api.repertoireSave(o.name, color) : api.repertoireRemove(o.name, color))
    } catch (e) {
      markSaved(o.name, color, !on) // UX-1 C: not saved, so not shown as saved
      tabError = e instanceof Error ? e.message : String(e)
      return
    }
    try {
      rep = await api.repertoire()
    } catch (e) {
      tabError = e instanceof Error ? e.message : String(e)
    }
  }
  async function remove(family: string, color: Color) {
    try {
      await api.repertoireRemove(family, color)
      await loadTabs()
    } catch (e) {
      tabError = e instanceof Error ? e.message : String(e)
    }
  }
  async function changeColor(family: string, color: Color) {
    try {
      await api.repertoireChangeColor(family, color)
      await loadTabs()
    } catch (e) {
      tabError = e instanceof Error ? e.message : String(e)
    }
  }
  function downloadLevel() {
    if (!explore?.levelMissing.length) return
    levelError = null
    levelJob = { done: 0, total: 1 }
    api.explorerDownload(explore.levelMissing).catch((e: unknown) => {
      levelJob = null
      levelError = e instanceof Error ? e.message : String(e)
    })
  }
  const onLevelProgress = (d: Record<string, unknown>) => {
    if (levelJob) levelJob = { done: Number(d.done ?? 0), total: Number(d.total ?? 1) }
  }
  const onLevelDone = () => {
    if (!levelJob) return
    levelJob = null
    void loadTabs()
  }
  const onLevelError = (d: Record<string, unknown>) => {
    if (!levelJob) return
    levelJob = null
    levelError = String(d.message ?? 'The download failed.')
  }
  async function installTrainerBook() {
    if (!trainerBook) return
    kept.bookCancelled = false
    downloadError = null
    download = { done: 0, total: trainerBook.bytes }
    try {
      const r = await api.trainerBookInstall()
      if (!r.started) download = null // installed already: the lobby's own state says why it has no book
    } catch (e) {
      download = null
      downloadError = e instanceof Error ? e.message : String(e)
    }
  }
  /** CHECK-1 C: Cancel stops the download; the page offers the button again (nothing installed, Review's book untouched) */
  async function cancelTrainerBook() {
    kept.bookCancelled = true
    download = null
    try {
      await api.trainerBookCancel()
    } catch (e) {
      downloadError = e instanceof Error ? e.message : String(e)
    }
  }
  const onBookProgress = (d: { done: number; total: number }) => {
    if (!kept.bookCancelled) download = { done: d.done, total: d.total }
  }
  const onBookCancelled = () => (download = null)
  const onBookDone = () => {
    download = null
    void refresh()
  }
  const onBookError = (d: { message: string }) => {
    if (kept.bookCancelled) return // a download cancelled while connecting can fail after the Cancel: not news (CHECK-1 C)
    download = null
    downloadError = d.message
  }
  // TRAINER-2: the Lines column counts each opening's distinct extended lines, counted in the background once
  const onLinesIndexed = () => void refresh()
  const onProgress = (d: Record<string, unknown>) => (progress = { done: d.done as number, total: d.total as number })
  const onDone = () => {
    indexing = false
    progress = null
    void refresh()
  }
  const onError = (d: Record<string, unknown>) => {
    error = String(d.message)
    indexing = false
  }
  onMount(() => {
    sidecar.on('trainer_index_progress', onProgress)
    sidecar.on('trainer_index_done', onDone)
    sidecar.on('trainer_index_error', onError)
    sidecar.on('trainer_book_progress', onBookProgress)
    sidecar.on('trainer_book_done', onBookDone)
    sidecar.on('trainer_book_error', onBookError)
    sidecar.on('trainer_book_cancelled', onBookCancelled)
    sidecar.on('trainer_lines_index_done', onLinesIndexed)
    sidecar.on('explorer_progress', onLevelProgress)
    sidecar.on('explorer_done', onLevelDone)
    sidecar.on('explorer_error', onLevelError)
    void refresh()
  })
  onDestroy(() => {
    sidecar.off('trainer_index_progress', onProgress)
    sidecar.off('trainer_index_done', onDone)
    sidecar.off('trainer_index_error', onError)
    sidecar.off('trainer_book_progress', onBookProgress)
    sidecar.off('trainer_book_done', onBookDone)
    sidecar.off('trainer_book_error', onBookError)
    sidecar.off('trainer_book_cancelled', onBookCancelled)
    sidecar.off('trainer_lines_index_done', onLinesIndexed)
    sidecar.off('explorer_progress', onLevelProgress)
    sidecar.off('explorer_done', onLevelDone)
    sidecar.off('explorer_error', onLevelError)
  })
  let bookName = $state<string | null>(null)
  /** the tabs answer a click: while loading and with their data; not with no book, while it downloads or is indexed, or on an error */
  const tabsLive = $derived(!error && !(loaded && (!bookAvailable || indexing)) && !(tabError && !rep))
</script>

<div class="fams">
  <header>
    <h1>Openings</h1>
    {#if bookAvailable && bookName}<span class="meta">Book: {bookName}</span>{:else if !loaded && !error}<span class="meta"><Placeholder w="84px" /></span>{/if}
  </header>
  <!-- UX-2 (UX-1's next pass, trainer#2): the tab bar in every state, so it never comes or goes: with the skeleton (a
       choice made then is kept and the skeleton follows it), and inert where no tab can show (no book, its download, the
       indexing, an error) -->
  <div class="tabs" role="tablist" aria-label="Openings">
    <!-- DESIGN-1 C4: the tabs pattern's keys (ui/tabKeys, UX-2 16): ← → Home End move between the tabs, one Tab stop (the
         selected tab, or the first while none is marked) -->
    {#each [['repertoire', 'Your repertoire'], ['explore', 'Explore']] as [v, l] (v)}
      <button type="button" role="tab" aria-selected={barTab === v} tabindex={tabIndex(barTab === null ? v === 'repertoire' : barTab === v)} disabled={!tabsLive} data-testid="tab-{v}" onclick={() => setTab(v as OpeningsTab)}
        onkeydown={(e) => tabKeys(e, ['repertoire', 'explore'] as OpeningsTab[], barTab ?? 'repertoire', setTab)}>{l}</button>
    {/each}
  </div>
  <main>
    {#if reviewError}<p class="err top" role="alert">Review could not start: {reviewError}</p>{/if}
    {#if error}
      <EmptyState tone="error" sentence="The opening book could not be read." sub={error} action={{ label: 'Try again', run: refresh }} />
    {:else if !loaded}
      {@render skeleton('Loading the opening book')}
    {:else if !bookAvailable && download}
      <EmptyState
        sentence={`Downloading the ${trainerBook?.label ?? 'Standard'} book for the opening trainer. This happens once.`}
        sub={`${formatBytes(download.done)} of ${formatBytes(download.total)}`}
        progress={download.total ? download.done / download.total : null}
        action={{ label: 'Cancel', run: cancelTrainerBook }}
      />
    {:else if !bookAvailable && downloadError}
      <EmptyState
        tone="error"
        sentence="The opening trainer's book could not be downloaded."
        sub={`${downloadError} The download is ${formatBytes(trainerBook?.bytes ?? 151_320_480)}.`}
        action={{ label: 'Download the Standard book', run: installTrainerBook, primary: true }}
      />
    {:else if !bookAvailable}
      <!-- CHECK-1 C: never "Open Settings" here: the Standard book's own download (Review's book is not touched) -->
      <EmptyState
        sentence="Opening training needs the Standard book."
        sub={`A ${formatBytes(trainerBook?.bytes ?? 151_320_480)} download, once. The trainer plays its replies from it; the book your games' labels use stays as it is.`}
        action={{ label: 'Download the Standard book', run: installTrainerBook, primary: true }}
      />
    {:else if indexing}
      <EmptyState
        sentence="Indexing the opening book. This happens once."
        sub={progress ? `${progress.done.toLocaleString('en-US')} of ${progress.total.toLocaleString('en-US')} lines` : null}
        progress={progress && progress.total ? progress.done / progress.total : null}
      />
    {:else if tabError && !rep}
      <EmptyState tone="error" sentence="Your openings could not be read." sub={tabError} action={{ label: 'Try again', run: loadTabs }} />
    {:else if !rep || !explore}
      <!-- UX-1 C: the same skeleton until the tabs' data is in (it was a one-line placeholder: a second jump) -->
      {@render skeleton('Reading your games')}
    {:else if tab === 'repertoire'}
      <RepertoireTab
        data={rep}
        ontrain={(f, c) => onselect(familyOf(f), c)}
        onreview={() => onreview(families)}
        onfind={find}
        onremove={remove}
        onchangecolor={changeColor}
      />
    {:else}
      <ExploreTab
        data={explore}
        {descriptions}
        color={kept.exploreColor}
        at={kept.at}
        onclearat={() => (kept.at = null)}
        oncolor={(c) => ((kept.exploreColor = c), (kept.at = null))}
        onopen={(o, c) => onselect(familyOf(o.name), c)}
        onsave={save}
        ondownload={downloadLevel}
        downloading={levelJob}
        downloadError={levelError}
      />
    {/if}
    {#if tabError && rep}<p class="err" role="alert">{tabError}</p>{/if}
  </main>
</div>

{#snippet skeleton(label: string)}
  <!-- POLISH-1 D, OPEN-6: the screen as it will stand, each value a placeholder: the two columns of cards, or Explore's grid
       when Openings comes back to Explore (UX-1 C) -->
  <div data-testid="skeleton" role="status" aria-busy="true" aria-label={label}>
    {#if kept.tab === 'explore'}
      <div class="skbar" aria-hidden="true"><Placeholder w="320px" /></div>
      <div class="skg" aria-hidden="true">
        {#each [0, 1, 2, 3, 4, 5, 6, 7] as i (i)}
          <div class="skgc"><span class="skgb"></span><Placeholder w="{50 + (i * 17) % 35}%" /><Placeholder w="70%" /><Placeholder w="90%" /></div>
        {/each}
      </div>
    {:else}
      <div class="skc" aria-hidden="true">
        {#each [0, 1] as c (c)}
          <div>
            <div class="skh"><Placeholder w="90px" /></div>
            {#each [0, 1] as i (i)}
              <div class="skcard"><span class="skb"></span><span class="skt"><Placeholder w="{55 + ((i + c) * 17) % 30}%" /><Placeholder w="40%" /><Placeholder w="70%" /></span></div>
            {/each}
          </div>
        {/each}
      </div>
    {/if}
  </div>
{/snippet}

<style>
  .fams {
    display: flex;
    flex-direction: column;
    min-height: 100%;
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  header {
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 var(--space-5) 0 var(--space-8);   /* UX-2 (26): on the page grid, as Home, Games and the other page screens (was 20 px) */
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .meta {
    color: var(--text-3);
    font: var(--secondary);
  }
  .tabs {
    display: flex;
    flex: none;
    padding: 0 var(--space-8);
    border-bottom: 1px solid var(--border);
  }
  .tabs button {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    padding: var(--space-4) 0 var(--space-3);
    margin-right: var(--space-6);
    border: 0;
    border-bottom: 2px solid transparent;
    background: transparent;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
  }
  .tabs button[aria-selected='true'] {
    color: var(--text);
    font-weight: 500;
    border-bottom-color: var(--yours);   /* OPEN-6 E (P1): the selected tab is where you are */
  }
  .tabs button:hover:not([aria-selected='true']):not(:disabled) {
    color: var(--text);
  }
  .tabs button:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  .tabs button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
  main {
    padding: var(--space-7) var(--space-8) var(--space-8);   /* UX-2 (26): on the tokens (was 22 px 28 px 32 px) */
    box-sizing: border-box;
    width: 100%;
  }
  .skc {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: var(--space-8);
  }
  .skh {
    margin-bottom: var(--space-4);
  }
  .skcard {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    padding: var(--space-4) var(--space-4);
    margin-bottom: var(--space-3);
  }
  .skb {
    width: 84px;
    height: 84px;
    border-radius: var(--radius-board);
    background: var(--border);
    flex: none;
  }
  .skt {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  /* Explore's bar and grid (ExploreTab .bar, .grid, .card), empty */
  .skbar {
    display: flex;
    align-items: center;
    height: 29px;
    margin-bottom: var(--space-4);
  }
  .skg {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
    gap: var(--space-4);
  }
  .skgc {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    padding: var(--space-3);
  }
  .skgb {
    aspect-ratio: 1;
    border-radius: var(--radius-board);
    background: var(--border);
    margin-bottom: var(--space-1);
  }
  .err {
    margin: var(--space-4) 0 0;
    color: var(--loss);
    font: var(--secondary);
  }
  .err.top {
    margin: 0 0 var(--space-4);
  }
</style>
