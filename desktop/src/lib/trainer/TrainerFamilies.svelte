<script lang="ts">
  /**
   * Openings: the families the trainer can drill (UI-BUILD-2 E3). Not mocked: the redesign draws
   * a family already chosen ("Openings / Scandinavian Defense"); this list is how one is chosen,
   * in the approved style (decided, for the owner to confirm). Until OPEN-1 the Openings screen
   * is the trainer (ruling 22). Words from the record only (ruling 18).
   */
  import { onDestroy, onMount } from 'svelte'
  import { api, sidecar, type TrainerFamilySummary } from '../api'
  import EmptyState from '../ui/EmptyState.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { familyMovesText, familyStatus, lobbyProgress, shortName } from './trainerModel'
  import CoverBar from './CoverBar.svelte'
  import Button from '../ui/Button.svelte'
  import { formatBytes } from '../books'

  interface Props {
    onselect: (f: TrainerFamilySummary) => void
    onsettings: () => void
    /** OPEN-2: Review the lines due (the queue, oldest due first) */
    onreview?: () => void
  }
  let { onselect, onsettings, onreview = () => {} }: Props = $props()
  /** OPEN-2: Review's queue length, as Home counts it */
  let due = $state(0)
  /** TRAINER-2 (T2Lobby): with one line due, which: "Ruy Lopez, Berlin Defense" */
  let dueOne = $state<string | null>(null)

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
  let query = $state('')
  let first = $state<'all' | 'e4' | 'd4' | 'other'>('all')

  const shown = $derived(
    families
      .filter((f) => (first === 'all' || f.firstMove === first) && (!query.trim() || matches(f, query.trim().toLowerCase())))
      .sort((a, b) => Number(b.available) - Number(a.available) || b.popularity - a.popularity),
  )
  function matches(f: TrainerFamilySummary, q: string): boolean {
    if (f.name.toLowerCase().includes(q)) return true
    if (/^[a-e]\d{0,2}$/.test(q)) {
      const up = q.toUpperCase()
      return !(up.padEnd(3, '9') < f.ecoLo || up.padEnd(3, '0') > f.ecoHi)
    }
    const bare = (s: string) => s.toLowerCase().replace(/\d+\.(\.\.)?\s*/g, '')
    return bare(f.sampleMoves).startsWith(bare(q)) || bare(f.sharedMoves ?? '').startsWith(bare(q))
  }
  // OPEN-2: ruling 18's words replaced by the schedule's (DESIGN.md "OPEN-2"): the due count, then learned and learning
  const status = (f: TrainerFamilySummary) => familyStatus(f)

  async function refresh() {
    error = null
    try {
      const res = await api.trainerLobby()
      indexed = res.indexed
      indexing = res.indexing
      bookAvailable = res.bookAvailable
      bookId = (res as { bookId?: string | null }).bookId ?? null
      families = res.families
      due = res.due ?? 0
      dueOne = null
      if (due === 1)
        api.trainerDue().then((d) => { const q = d.queue[0]; dueOne = q ? `${q.family}, ${shortName(q.family, q.name)}` : null }).catch(() => {})
      trainerBook = res.trainerBook ?? null
      if (res.trainerBookJob) download = { done: res.trainerBookJob.done, total: res.trainerBookJob.total }
      loaded = true
      if (!bookAvailable && trainerBook && !download && !downloadError) await installTrainerBook()
      api.booksStatus().then((s) => (bookName = s.books.find((b) => b.id === bookId)?.label ?? null)).catch(() => {})
      if (!indexed && !indexing && bookAvailable) {
        indexing = true
        await api.trainerIndexCoverage()
      }
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    }
  }
  async function installTrainerBook() {
    if (!trainerBook) return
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
  const onBookProgress = (d: { done: number; total: number }) => (download = { done: d.done, total: d.total })
  const onBookDone = () => {
    download = null
    void refresh()
  }
  const onBookError = (d: { message: string }) => {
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
    sidecar.on('trainer_lines_index_done', onLinesIndexed)
    void refresh()
  })
  onDestroy(() => {
    sidecar.off('trainer_index_progress', onProgress)
    sidecar.off('trainer_index_done', onDone)
    sidecar.off('trainer_index_error', onError)
    sidecar.off('trainer_book_progress', onBookProgress)
    sidecar.off('trainer_book_done', onBookDone)
    sidecar.off('trainer_book_error', onBookError)
    sidecar.off('trainer_lines_index_done', onLinesIndexed)
  })
  let bookName = $state<string | null>(null)
</script>

<div class="fams">
  <header>
    <h1>Openings</h1>
    {#if bookAvailable && bookName}<span class="meta">Book: {bookName}</span>{:else if !loaded && !error}<span class="meta"><Placeholder w="84px" /></span>{/if}
  </header>
  <main>
    {#if error}
      <EmptyState tone="error" sentence="The opening book could not be read." sub={error} action={{ label: 'Try again', run: refresh }} />
    {:else if !loaded}
      <!-- POLISH-1 D: the lobby as it will stand: the filter bar, the list's head and rows, each value a placeholder -->
      <div data-testid="skeleton" role="status" aria-busy="true" aria-label="Loading the opening book">
        <div class="bar" data-section="bar" aria-hidden="true">
          <div class="seg">
            {#each ['All', '1.e4', '1.d4', 'Other'] as l, i (l)}<button type="button" tabindex="-1" disabled aria-pressed={i === 0}>{l}</button>{/each}
          </div>
          <input type="search" placeholder="Name, ECO or moves" disabled tabindex="-1" />
          <span class="n"><Placeholder w="84px" /></span>
        </div>
        <div class="list" data-section="list" aria-hidden="true">
          <div class="row head"><span>Opening</span><span>Moves</span><span class="r">Lines</span><span>Progress</span></div>
          {#each Array(24) as _, i (i)}
            <div class="row">
              <span class="nm"><Placeholder w="{45 + ((i * 19) % 40)}%" /></span>
              <span class="mv"><Placeholder w="{50 + ((i * 13) % 35)}%" /></span>
              <span class="r"><Placeholder w="20px" /></span>
              <span class="st pr"><span class="cover-ph"></span><span class="prt"><Placeholder w="140px" /></span></span>
            </div>
          {/each}
        </div>
      </div>
    {:else if !bookAvailable && download}
      <EmptyState
        sentence={`Downloading the ${trainerBook?.label ?? 'Standard'} book for the opening trainer. This happens once.`}
        sub={`${formatBytes(download.done)} of ${formatBytes(download.total)}`}
        progress={download.total ? download.done / download.total : null}
      />
    {:else if !bookAvailable && downloadError}
      <EmptyState
        tone="error"
        sentence="The opening trainer's book could not be downloaded."
        sub={downloadError}
        action={{ label: 'Try again', run: installTrainerBook, primary: true }}
      />
    {:else if !bookAvailable}
      <EmptyState
        sentence="Opening training needs an opening book, and none is installed."
        sub="Download one of the three books in Settings; the trainer plays its replies from it."
        action={{ label: 'Open Settings', run: onsettings, primary: true }}
      />
    {:else if indexing}
      <EmptyState
        sentence="Indexing the opening book. This happens once."
        sub={progress ? `${progress.done.toLocaleString('en-US')} of ${progress.total.toLocaleString('en-US')} lines` : null}
        progress={progress && progress.total ? progress.done / progress.total : null}
      />
    {:else}
      {#if due > 0}
        <div class="due" data-testid="lobby-due">
          <span class="grow">
            <span class="cap">Your lines</span>
            <span class="what" style:display="block"><span class="n">{due.toLocaleString('en-US')}</span> {due === 1 ? 'line' : 'lines'} due for review{#if due === 1 && dueOne}: {dueOne}{/if}</span>
          </span>
          <Button variant="primary" onclick={onreview}>Review</Button>
        </div>
      {/if}
      <div class="bar" data-section="bar">
        <div class="seg" role="group" aria-label="First move">
          {#each [['all', 'All'], ['e4', '1.e4'], ['d4', '1.d4'], ['other', 'Other']] as [v, l] (v)}
            <button type="button" aria-pressed={first === v} onclick={() => (first = v as typeof first)}>{l}</button>
          {/each}
        </div>
        <input type="search" placeholder="Name, ECO or moves" aria-label="Find an opening" bind:value={query} />
        <span class="n">{shown.length.toLocaleString('en-US')} openings</span>
      </div>
      <div class="list" data-section="list">
        <div class="row head" aria-hidden="true"><span>Opening</span><span>Moves</span><span class="r">Lines</span><span>Progress</span></div>
        {#each shown as f (f.name)}
          <button type="button" class="row" disabled={!f.available} onclick={() => onselect(f)}>
            <span class="nm">{f.name}<span class="eco">{f.ecoLo === f.ecoHi ? f.ecoLo : `${f.ecoLo}–${f.ecoHi}`}</span></span>
            <span class="mv" class:several={!f.sharedMoves}>{familyMovesText(f)}</span>
            <span class="r" data-testid="family-lines">{f.distinctLines === undefined ? f.lineCount : (f.distinctLines ?? '…')}</span>
            {#if f.progress && f.available}
              <!-- TRAINER-2 C: the opening's coverage, learned solid, learning lighter (T2Lobby) -->
              <span class="st pr" data-testid="family-progress"
                ><CoverBar covered={f.progress.covered} learning={f.progress.coveredLearning} width={120} /><span class="prt"
                  >{#each lobbyProgress(f.progress).split(' · ') as part, i (part)}{i ? ' · ' : ''}<span class:lead={i === 0}>{part}</span>{/each}</span
                ></span
              >
            {:else if f.available && f.distinctLines !== undefined}
              <span class="st pr"><CoverBar covered={0} width={120} /><span class="prt">{status(f)}</span></span>
            {:else}
              <span class="st">{#each status(f).split(' · ') as part, i (part)}{i ? ' · ' : ''}<span class:hasdue={i === 0 && (f.due ?? 0) > 0}>{part}</span>{/each}</span>
            {/if}
          </button>
        {:else}
          <p class="none">No opening matches “{query}”.</p>
        {/each}
      </div>
    {/if}
  </main>
</div>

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
    flex: none;               /* TRAINER-2 (visual-check t2-lobby): a long list no longer squeezes the header to 20 px */
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 16px 0 28px;
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font: var(--body-strong);
  }
  .meta,
  .n {
    color: var(--text-3);
    font: var(--secondary);
  }
  main {
    padding: 24px 28px 32px;
    max-width: 1140px;
    box-sizing: border-box;
    width: 100%;
  }
  .bar {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 16px;
  }
  .seg {
    display: flex;
    gap: 2px;
    padding: 2px;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .seg button {
    background: transparent;
    border: 0;
    border-radius: 4px;
    padding: 3px 9px;
    font: var(--secondary);
    color: var(--text-3);
    cursor: pointer;
  }
  .seg button[aria-pressed='true'] {
    background: var(--border);
    color: var(--text);
  }
  input {
    width: 240px;
    padding: 5px 10px;
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--secondary);
  }
  input:focus-visible,
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .list {
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
    overflow: hidden;
  }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1.6fr) minmax(0, 1.5fr) 56px minmax(0, 2fr);
    gap: 16px;
    align-items: center;
    width: 100%;
    padding: 9px 16px;
    border: 0;
    border-top: 1px solid var(--divider);
    background: transparent;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  .row.head {
    border-top: 0;
    color: var(--text-3);
    font: var(--secondary);
    cursor: default;
  }
  button.row:hover:not(:disabled) {
    background: var(--surface);
  }
  button.row:disabled {
    cursor: default;
    color: var(--text-3);
  }
  .nm {
    font: var(--body-strong);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  button.row:disabled .nm {
    font-weight: 400;
  }
  .eco {
    margin-left: 0.4em;
    color: var(--text-3);
    font-weight: 400;
  }
  .mv,
  .st {
    color: var(--text-2);
    font: var(--secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .st .hasdue {
    color: var(--text);
  }
  /* POLISH-1 D: CoverBar's place in the skeleton (120 x 4) */
  .cover-ph {
    flex: none;
    width: 120px;
    height: 4px;
    border-radius: 2px;
    background: var(--border);
  }
  .st.pr {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .prt .lead {
    color: var(--text);
    font-weight: 500;
  }
  .prt {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .due {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 11px 16px;
    margin-bottom: 16px;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .cap {
    display: block;
    color: var(--text-3);
    font: var(--secondary);
  }
  .what {
    font-weight: 500;
  }
  .what .n {
    color: var(--text-2);
    font-weight: 400;
  }
  .mv.several {
    color: var(--text-3);
  }
  .r {
    text-align: right;
  }
  .none {
    margin: 0;
    padding: 16px;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
