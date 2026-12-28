<script lang="ts">
  /**
   * Settings → Backups (FIX-1 E4, APPROVED 2026-12-02): the last backup, "Back up now", and Restore: the current
   * database backed up first, then the chosen one put in its place by the backend's next start, which the app causes
   * (the backend stopped, the window reloaded). The app backs up weekly by itself and before every update installs.
   */
  import { onMount, tick } from 'svelte'
  import Button from '../ui/Button.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { api, type BackupInfo, type BackupStatus } from '../api'
  import { whenText } from './settingsModel'
  import { BACKUP_KIND, backupDate, sizeText } from '../welcome/welcomeModel'
  import { restart } from './restart'
  import { escCloses, focusFirstButton, focusLastButton } from './confirm'
  import { pickLibrary } from '../pick'

  let status = $state<BackupStatus | null>(null)
  let error = $state<string | null>(null)
  let busy = $state<'backup' | 'restore' | 'import' | null>(null)
  let note = $state<string | null>(null)
  let chosen = $state('')
  let confirming = $state(false)
  let restoreRow: HTMLDivElement | undefined = $state()
  let confirmBox: HTMLDivElement | undefined = $state()

  async function ask() {
    confirming = true
    await tick()
    focusLastButton(confirmBox)
  }
  async function cancel() {
    if (busy !== null) return
    confirming = false
    await tick()
    focusFirstButton(restoreRow)
  }

  const when = (b: BackupInfo) => {
    const d = backupDate(b.at)
    return d ? whenText(d) : b.at
  }
  const describe = (b: BackupInfo) => `${when(b)}, ${BACKUP_KIND[b.kind]}, ${sizeText(b.bytes)}`
  const keepWord = (n: number) => (['none', 'one', 'two', 'three', 'four', 'five', 'six'][n] ?? String(n))

  async function load() {
    try {
      status = await api.backupStatus()
      error = null
      if (!status.backups.some((b) => b.file === chosen)) chosen = status.backups[0]?.file ?? ''
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    }
  }
  async function backUpNow() {
    busy = 'backup'
    note = null
    try {
      const r = await api.backupNow('manual')
      status = r
      chosen = r.backups[0]?.file ?? chosen
      note = 'Backed up.'
    } catch (e) {
      note = `The backup failed: ${e instanceof Error ? e.message : String(e)}`
    } finally {
      busy = null
    }
  }
  async function restore() {
    if (!chosen) return
    busy = 'restore'
    note = null
    try {
      await api.backupRestore(chosen)
    } catch (e) {
      note = `The restore did not start: ${e instanceof Error ? e.message : String(e)}`
      busy = null
      confirming = false
      return
    }
    // asked for: the backend's next start puts it in place, whether this restart works or the app is reopened
    note = 'Restarting…'
    try {
      await restart.run()
    } catch (e) {
      note = `The restore is set for the next start, but the backend could not be restarted (${e instanceof Error ? e.message : String(e)}). Quit and reopen the app to finish it.`
      busy = null
      confirming = false
    }
  }
  // WEB-1 D: another library (the website's download, another computer's) merged into this one, backed up first
  async function importLibrary() {
    // DESIGN-1 C4: a picker that fails says so (it was an unhandled rejection), in Settings' words for the engine's picker
    let path: string | null
    try {
      path = await pickLibrary()
    } catch (e) {
      note = `The file picker did not open: ${e instanceof Error ? e.message : String(e)}`
      return
    }
    if (!path) return
    busy = 'import'
    note = null
    try {
      const out = await api.libraryImport(path)
      note = out.sentence
      await load()
    } catch (e) {
      note = `Nothing was imported: ${e instanceof Error ? e.message : String(e)}`
    } finally {
      busy = null
    }
  }
  const picked = $derived(status?.backups.find((b) => b.file === chosen) ?? null)
  const lastRestore = $derived.by(() => {
    const r = status?.lastRestore
    if (!r) return null
    if (!r.ok) return { tone: 'err', text: `The last restore did not happen, and your games were left as they were: ${r.error}` }
    const b = status?.backups.find((x) => x.file === r.file)
    const d = backupDate(r.at)
    return { tone: '', text: `Restored ${b ? `the backup from ${when(b)}` : 'a backup'}${d ? ` ${whenText(d)}` : ''}.` }
  })
  onMount(() => void load())
</script>

<div
  class="rows"
  data-testid="settings-backups"
  role={status || error ? undefined : 'status'}
  aria-busy={!status && !error}
  aria-label={status || error ? undefined : 'Reading your backups'}
>
  {#if error && !status}
    <p class="note err">Your backups could not be read: {error}</p>
    <div><Button size="sm" onclick={load}>Try again</Button></div>
  {:else if status}
    <!-- DESIGN-1 C4 (DS-D): the rows fade in slightly as they replace their placeholders -->
    <div class="line arrive">
      <span class="cap">Last backup</span>
      <span class="val" data-testid="backup-last">{status.last ? describe(status.last) : 'None yet'}</span>
      <Button size="sm" disabled={busy !== null} onclick={backUpNow}>{busy === 'backup' ? 'Backing up…' : 'Back up now'}</Button>
    </div>
    {#if status.backups.length}
      <div class="line arrive" bind:this={restoreRow}>
        <span class="cap">Restore</span>
        <span class="pick">
          <select aria-label="Backup to restore" bind:value={chosen} disabled={busy !== null} onchange={() => (confirming = false)}>
            {#each status.backups as b (b.file)}<option value={b.file}>{describe(b)}</option>{/each}
          </select>
          <svg class="chev" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.4" /></svg>
        </span>
        <Button size="sm" disabled={busy !== null || !chosen || confirming} onclick={ask}>Restore…</Button>
      </div>
      {#if confirming && picked}
        <div class="confirm" role="alertdialog" aria-label="Restore a backup" bind:this={confirmBox} use:escCloses={cancel}>
          <p>Put the backup from {when(picked)} in place of your current games and analysis? They are backed up first, then the app restarts its backend.</p>
          <div class="act">
            <Button variant="danger" size="sm" disabled={busy !== null} onclick={restore}>{busy === 'restore' ? 'Restoring…' : 'Restore and restart'}</Button>
            <Button size="sm" disabled={busy !== null} onclick={cancel}>Cancel</Button>
          </div>
        </div>
      {/if}
    {/if}
    <div class="line">
      <span class="cap">Import</span>
      <span class="val">A library from the website or another computer: its games, reviews and Practice join yours.</span>
      <Button size="sm" disabled={busy !== null} onclick={importLibrary}>{busy === 'import' ? 'Importing…' : 'Import…'}</Button>
    </div>
    {#if note}<p class="note" role="status">{note}</p>{/if}
    {#if lastRestore}<p class="note {lastRestore.tone}">{lastRestore.text}</p>{/if}
    <p class="note">The app backs up your games weekly and before every update, and keeps its newest {keepWord(status.keep)}.</p>
  {:else}
    <!-- UX-1 C settings#4: the rows as they will stand while the reply is read, so nothing below moves when it lands -->
    <div class="line">
      <span class="cap">Last backup</span>
      <span class="val"><Placeholder w="220px" /></span>
      <Button size="sm" disabled>Back up now</Button>
    </div>
    <div class="line">
      <span class="cap">Restore</span>
      <span class="val"><Placeholder w="260px" /></span>
      <Button size="sm" disabled>Restore…</Button>
    </div>
    <p class="note">The app backs up your games weekly and before every update, and keeps its newest <Placeholder w="36px" />.</p>
  {/if}
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-5); /* UX-2 B (58): 14 px → 16 px, as Board and play's and Review's rows */
  }
  /* label, value, button: the two buttons line up at the right, the list fills the value's column */
  .line {
    display: grid;
    grid-template-columns: 140px minmax(0, 1fr) 96px;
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
    padding-left: var(--space-3); /* the list's text inset, so the two dates stack */
  }
  .val {
    color: var(--text);
  }
  .pick {
    position: relative;
    display: block;
    min-width: 0;
  }
  select {
    appearance: none;
    -webkit-appearance: none;
    width: 100%;
    box-sizing: border-box;
    font: var(--secondary);
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-8) var(--space-1) var(--space-3);
    line-height: 17px;
    color: var(--text);
    cursor: pointer;
  }
  .chev {
    position: absolute;
    right: 10px;
    top: 50%;
    width: 10px;
    height: 6px;
    margin-top: -3px; /* token-exempt: half the chevron, so it is centred */
    color: var(--text-2);
    pointer-events: none;
  }
  select:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  /* DESIGN-1 C4: app.css's select hover (the scoped border above has its weight and came after it, so it was lost), and the
     shared disabled look while a backup, restore or import runs */
  select:hover:not(:disabled) {
    border-color: var(--text-3);
  }
  select:disabled {
    color: var(--disabled-control);
    cursor: default;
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
</style>
