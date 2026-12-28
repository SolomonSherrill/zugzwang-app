<script lang="ts">
  /**
   * Settings → Your library (WEB-1 D, WEB.md Y8; website only): Download my library (one file, the app's schema), Import a
   * library (from the app or another browser: its games, standard reviews and Practice join these), Delete everything on this
   * browser; and whether the browser keeps the library when it runs short of space (`navigator.storage.persist()`, asked when
   * the first games come in).
   */
  import { onMount, tick } from 'svelte'
  import Button from '../ui/Button.svelte'
  import { downloadLibrary, importLibraryFile, libraryKept, wipeBrowser } from '../web/library'
  import { webStart } from '../web/webStart.svelte'
  import { sizeText } from '../welcome/welcomeModel'
  import { escCloses, focusFirstButton, focusLastButton } from './confirm'

  let busy = $state<'download' | 'import' | 'wipe' | null>(null)
  let note = $state<{ tone: '' | 'err'; text: string } | null>(null)
  let kept = $state<boolean | null>(null)
  let confirming = $state(false)
  let fileInput: HTMLInputElement | undefined = $state()
  let wipeRow: HTMLDivElement | undefined = $state()
  let confirmBox: HTMLDivElement | undefined = $state()
  const msg = (e: unknown) => (e instanceof Error ? e.message : String(e))

  async function download() {
    busy = 'download'
    note = null
    try {
      const bytes = await downloadLibrary()
      note = { tone: '', text: `Downloaded your library (${sizeText(bytes)}).` }
    } catch (e) {
      note = { tone: 'err', text: `The download failed: ${msg(e)}` }
    } finally {
      busy = null
    }
  }
  async function picked() {
    const f = fileInput?.files?.[0]
    if (fileInput) fileInput.value = ''
    if (!f) return
    busy = 'import'
    note = null
    try {
      const out = await importLibraryFile(f)
      note = { tone: '', text: out.sentence }
      kept = await libraryKept()
    } catch (e) {
      note = { tone: 'err', text: `Nothing was imported: ${msg(e)}` }
    } finally {
      busy = null
    }
  }
  async function ask() {
    confirming = true
    await tick()
    focusLastButton(confirmBox)
  }
  async function cancel() {
    if (busy !== null) return
    confirming = false
    await tick()
    focusFirstButton(wipeRow)
  }
  async function wipe() {
    busy = 'wipe'
    note = null
    try {
      await wipeBrowser()
      location.reload()
    } catch (e) {
      note = { tone: 'err', text: `Not everything was deleted: ${msg(e)}. Reload the page and try again.` }
      busy = null
      confirming = false
    }
  }
  onMount(async () => {
    kept = await libraryKept()
  })
</script>

<div class="rows" data-testid="settings-library">
  <div class="line">
    <span class="cap">Download</span>
    <span class="val">One file with your games, reviews and Practice, for the app or another browser.</span>
    <Button size="sm" disabled={busy !== null} onclick={download}>{busy === 'download' ? 'Preparing…' : 'Download my library'}</Button>
  </div>
  <div class="line">
    <span class="cap">Import</span>
    <span class="val">A library from the app or another browser: its games, reviews and Practice join these.</span>
    <Button size="sm" disabled={busy !== null} onclick={() => fileInput?.click()}>{busy === 'import' ? 'Importing…' : 'Import a library…'}</Button>
    <input
      bind:this={fileInput}
      class="file"
      type="file"
      accept=".db,.sqlite,.sqlite3,application/vnd.sqlite3,application/x-sqlite3"
      aria-label="Library file to import"
      tabindex="-1"
      onchange={picked}
    />
  </div>
  <div class="line" bind:this={wipeRow}>
    <span class="cap">Delete</span>
    <span class="val">Everything this site keeps on this browser, except the visit count's choice and the last day, week and month it counted.</span>
    <Button size="sm" disabled={busy !== null || confirming} onclick={ask}>Delete everything…</Button>
  </div>
  {#if confirming}
    <div class="confirm" role="alertdialog" aria-label="Delete everything on this browser" bind:this={confirmBox} use:escCloses={cancel}>
      <p>Delete your games, reviews, Practice and settings, and the engine this site downloaded, from this browser? Download your library first to keep them. Your choice for the anonymous visit count stays.</p>
      <div class="act">
        <Button variant="danger" size="sm" disabled={busy !== null} onclick={wipe}>{busy === 'wipe' ? 'Deleting…' : 'Delete everything'}</Button>
        <Button size="sm" disabled={busy !== null} onclick={cancel}>Cancel</Button>
      </div>
    </div>
  {/if}
  {#if note}<p class="note {note.tone}" role="status">{note.text}</p>{/if}
  {#if webStart.memory}
    <!-- DESIGN-1 C5 (DS-G 2): a private window: the library in memory -->
    <p class="note" data-testid="library-kept">Nothing is kept after this tab closes. Download your library to keep it.</p>
  {:else if kept === true}
    <p class="note" data-testid="library-kept">Your browser keeps this library until you delete it.</p>
  {:else if kept === false}
    <p class="note" data-testid="library-kept">Your browser may clear this library if it runs short of space: download it now and then.</p>
  {/if}
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  /* label, what it does, the button: the buttons line up at the right */
  .line {
    display: grid;
    grid-template-columns: 140px minmax(0, 1fr) 176px;
    align-items: center;
    column-gap: var(--space-5);
  }
  .line > :global(.btn) {
    justify-self: stretch;
  }
  .cap {
    color: var(--text-2);
  }
  .val {
    color: var(--text);
    min-width: 0;
  }
  .file {
    display: none;
  }
  .confirm {
    padding: var(--space-4);
    border: 1px solid var(--danger-border);
    border-radius: var(--radius-panel);
  }
  .confirm p {
    margin: 0;
    color: var(--text-2);
  }
  .act {
    margin-top: var(--space-4);
    display: flex;
    gap: var(--space-3);
  }
  .note {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .note.err {
    color: var(--loss);
  }
  @media (max-width: 600px) {
    .line {
      grid-template-columns: minmax(0, 1fr);
      row-gap: var(--space-2);
    }
    .cap {
      display: none;
    }
  }
</style>
