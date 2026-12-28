<script lang="ts">
  /** Settings → Opening book (BOOK-DL, owner ruling D; DESIGN.md "Settings"): the three hosted
   *  books with their floors and sizes, In use or Download. The flow is BOOK-DL's, unchanged:
   *  nothing downloads without a click; a failed download leaves the book in use; a switch
   *  backs the database up, then marks the book moves in every analysed game. */
  import Placeholder from '../ui/Placeholder.svelte'
  import { onDestroy, onMount, tick } from 'svelte'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import { sidecar, api, type BookDoneEvent, type BookJob, type BooksStatus } from '../api'
  import { jobFraction, jobText } from '../books'
  import { BOOK_SWITCH_LINE, bookFloor, bookSize, trainerBookLine } from './settingsModel'

  let status = $state<BooksStatus | null>(null)
  let readError = $state<string | null>(null)
  let job = $state<BookJob | null>(null)
  let failed = $state<{ id: string; message: string } | null>(null)
  let done = $state<string | null>(null)
  let cancelError = $state<string | null>(null)
  /** what the click started or why it was refused, under the list (LEVEL-1 D2: scrolled into view after the click; the
   *  wrapper has no box of its own, display: contents, so its first child is what is scrolled to) */
  let answer = $state<HTMLElement | null>(null)

  async function refresh() {
    try {
      status = await api.booksStatus()
      job = status.job
      readError = null
    } catch (e) {
      readError = e instanceof Error ? e.message : String(e)
    }
  }

  async function use(id: string) {
    failed = null
    done = null
    try {
      const r = await api.bookUse(id)
      // LEVEL-1 D2: only a switch that started has a line, and only if its events have not already said where it stands
      // (an answer of "already in use" left a download line of 0 bytes that greyed every button until Settings reopened)
      // (a book_error before the reply too: check-D round 1, its error kept, not hidden by a 0-byte line)
      if (r.started && !job && !done && !failed) job = { id, phase: 'download', done: 0, total: 0 }
      else if (!r.started) void refresh()
    } catch (e) {
      failed = { id, message: e instanceof Error ? e.message : String(e) }
    }
    // LEVEL-1 D2: "nothing happened when i clicked it": with the button at the window's bottom, the line saying what the
    // click started, or why it was refused, was written below the window. Bring it into view (only after a click).
    await tick()
    answer?.firstElementChild?.scrollIntoView({ block: 'nearest' })
  }

  /** UX-1 C settings#17: a cancel the backend refused is said under the progress, not left as an unhandled rejection */
  function cancel() {
    cancelError = null
    api.bookCancel().catch((e) => (cancelError = e instanceof Error ? e.message : String(e)))
  }

  const name = (id: string) => status?.books.find((b) => b.id === id)?.label ?? id
  const onProgress = (d: BookJob) => (job = d)
  const onDone = (d: BookDoneEvent) => {
    job = null
    done = `${name(d.id)} is in use. ${d.labelsChanged.toLocaleString('en-US')} moves in your games are now marked as book.`
    void refresh()
  }
  const onError = (d: { id: string; message: string }) => {
    job = null
    failed = { id: d.id, message: d.message }
    void refresh()
  }

  onMount(() => {
    sidecar.on('book_progress', onProgress)
    sidecar.on('book_done', onDone)
    sidecar.on('book_error', onError)
    void refresh()
  })
  onDestroy(() => {
    sidecar.off('book_progress', onProgress)
    sidecar.off('book_done', onDone)
    sidecar.off('book_error', onError)
  })
</script>

{#if readError && !status}
  <EmptyState tone="error" sentence="The opening books could not be read." sub={readError} action={{ label: 'Try again', run: refresh }} />
{:else if !status}
  <!-- POLISH-1 D: the three books' rows as they will stand (the manifest's three: BOOK-DL) -->
  <ul class="books" data-section="books" role="status" aria-busy="true" aria-label="Reading the opening books">
    {#each [0, 1, 2] as i (i)}
      <li>
        <span class="radio" aria-hidden="true"></span>
        <span class="what"><span class="label"><Placeholder w="{[72, 64, 88][i]}px" /></span> <span class="floor"><Placeholder w="120px" /></span></span>
        <span class="size"><Placeholder w="48px" /></span>
        <span class="act"><Button size="sm" disabled>Use</Button></span>
      </li>
    {/each}
  </ul>
  <!-- UX-1 C settings#3: the fixed line under the list, as it will stand -->
  <p class="quiet">{BOOK_SWITCH_LINE}</p>
{:else}
  {#if !status.active && !job}
    <p class="none arrive">No book is installed, so no move in your games is marked as book and the opening trainer has no lines.</p>
  {/if}
  <!-- DESIGN-1 C4 (DS-D): the list fades in slightly as it replaces its placeholder rows -->
  <ul class="books arrive" aria-label="Opening books" data-section="books">
    {#each status.books as b (b.id)}
      <li class:active={b.active} aria-current={b.active ? 'true' : undefined}>
        <span class="radio" class:on={b.active} aria-hidden="true"></span>
        <span class="what"><span class="label">{b.label}</span> <span class="floor">{bookFloor(b)}</span>{#if b.note}<span class="note">{b.note}</span>{/if}</span>
        <span class="size">{bookSize(b.bytes)}</span>
        <span class="act">
          {#if b.active}
            <span class="inuse"><span class="dot" aria-hidden="true"></span>In use</span>
          {:else}
            <Button size="sm" disabled={!!job} onclick={() => use(b.id)}>{b.installed ? 'Use' : 'Download and use'}</Button>
          {/if}
        </span>
      </li>
    {/each}
  </ul>
  <div class="answer" bind:this={answer}>
  {#if job}
    <EmptyState
      sentence={jobText(job, status.books)}
      sub={job.phase === 'download' ? 'The book in use stays until the new one is downloaded and checked.' : 'A backup was taken first; this runs to the end.'}
      progress={jobFraction(job)}
      action={job.phase === 'download' ? { label: 'Cancel download', run: cancel } : null}
    />
    {#if cancelError}<p class="quiet err">The download could not be cancelled: {cancelError}</p>{/if}
  {:else if failed}
    <EmptyState
      tone="error"
      sentence={`${name(failed.id)} could not be put in use.`}
      sub={`${failed.message} The book you had is still in use.`}
      action={{ label: 'Try again', run: () => use(failed!.id) }}
    />
  {:else if done}
    <p class="quiet">{done}</p>
  {/if}
  </div>
  {#if trainerBookLine(status)}<p class="quiet">{trainerBookLine(status)}</p>{/if}
  <p class="quiet">{BOOK_SWITCH_LINE}</p>
{/if}

<style>
  /* One grid for the list, each row a subgrid of it (OPEN-1 C): the action column is as wide as the widest
     button in any row, so the size and action columns line up from row to row. */
  .books {
    list-style: none;
    margin: 0;
    padding: 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    overflow: hidden;
    display: grid;
    /* the first column holds the row's 12px left padding (a subgrid's padding sits in its edge tracks) and the
       14px radio; the last, auto, grows by the right padding itself */
    grid-template-columns: 26px minmax(0, 1fr) 72px auto;
    column-gap: var(--space-4);
  }
  li {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: subgrid;
    column-gap: var(--space-4);
    align-items: center;
    padding: var(--space-3) var(--space-4); /* UX-2 B (58): 10 px 12 px → 8 px 12 px */
    min-height: 26px;
  }
  li + li {
    border-top: 1px solid var(--divider);
  }
  li.active {
    background: var(--surface);
  }
  .radio {
    width: 12px;
    height: 12px;
    border-radius: var(--radius-round);
    border: 1.5px solid var(--disabled);
    box-sizing: border-box;
  }
  .radio.on {
    border: 4px solid var(--text);
  }
  .label {
    font-weight: 500;
  }
  .floor {
    color: var(--text-3);
    font: var(--secondary);
  }
  .note {
    display: block;
    margin-top: var(--space-1);
    color: var(--text-3);
    font: var(--secondary);
  }
  .size {
    text-align: right;
    color: var(--text-2);
  }
  .act {
    display: flex;
    justify-content: flex-end;
  }
  .inuse {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    font: var(--secondary);
    color: var(--text);
  }
  .dot {
    width: 6px;
    height: 6px;
    border-radius: var(--radius-round);
    background: var(--win);
  }
  .none {
    margin: 0;
  }
  .answer {
    display: contents;
  }
  .quiet {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .err {
    color: var(--loss);
  }
</style>
