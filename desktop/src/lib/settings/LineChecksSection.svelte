<script lang="ts">
  /**
   * Settings → Backups' last line (CHECK-1 B5, APPROVED 2026-12-03): how many of Check my line's checks are kept on this
   * computer, and "Delete all", which asks first. The checks are never sent anywhere (no Friends sync, PGN, report or upload).
   */
  import { onMount, tick } from 'svelte'
  import Button from '../ui/Button.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { api } from '../api'
  import { escCloses, focusFirstButton, focusLastButton } from './confirm'

  let count = $state<number | null>(null)
  let confirming = $state(false)
  let busy = $state(false)
  let note = $state<string | null>(null)
  let error = $state<string | null>(null)
  let row: HTMLDivElement | undefined = $state()
  let confirmBox: HTMLDivElement | undefined = $state()

  async function ask() {
    confirming = true
    note = null
    await tick()
    focusLastButton(confirmBox)
  }
  async function cancel() {
    if (busy) return
    confirming = false
    await tick()
    focusFirstButton(row)
  }

  async function load() {
    try {
      count = (await api.lineChecksStatus()).count
      error = null
    } catch (e) {
      // UX-1 C settings#15: said, with a way to ask again, as Backups above says its own
      error = e instanceof Error ? e.message : String(e)
    }
  }
  async function deleteAll() {
    busy = true
    try {
      const r = await api.lineChecksDelete()
      note = r.deleted === 1 ? 'Deleted one check.' : `Deleted ${r.deleted} checks.`
      count = 0
    } catch (e) {
      note = `Nothing was deleted: ${e instanceof Error ? e.message : String(e)}`
    } finally {
      busy = false
      confirming = false
    }
  }
  const kept = (n: number) => (n === 0 ? 'No line checks kept' : n === 1 ? 'One line check kept' : `${n} line checks kept`)
  onMount(load)
</script>

{#if error && count === null}
  <div class="checks" data-section="line-checks">
    <p class="note err">Your line checks could not be read: {error}</p>
    <div><Button size="sm" onclick={load}>Try again</Button></div>
  </div>
{:else if count === null}
  <!-- UX-1 C settings#4: the row as it will stand while the count is read -->
  <div class="checks" data-section="line-checks" role="status" aria-busy="true" aria-label="Reading your line checks">
    <div class="line">
      <span class="what"><Placeholder w="260px" /></span>
      <Button size="sm" disabled>Delete all…</Button>
    </div>
  </div>
{:else}
  <!-- DESIGN-1 C4 (DS-D): fades in slightly as it replaces its placeholder -->
  <div class="checks arrive" data-section="line-checks">
    <div class="line" bind:this={row}>
      <span class="what" data-testid="line-checks-count">{kept(count)} on this computer, never sent.</span>
      <Button size="sm" disabled={busy || count === 0 || confirming} onclick={ask}>Delete all…</Button>
    </div>
    {#if confirming}
      <div class="confirm" role="alertdialog" aria-label="Delete your line checks" bind:this={confirmBox} use:escCloses={cancel}>
        <p>Delete {count === 1 ? 'the one line check' : `all ${count} line checks`} and their notes? This cannot be undone.</p>
        <div class="act">
          <Button variant="danger" size="sm" disabled={busy} onclick={deleteAll}>{busy ? 'Deleting…' : 'Delete all'}</Button>
          <Button size="sm" disabled={busy} onclick={cancel}>Cancel</Button>
        </div>
      </div>
    {/if}
    {#if note}<p class="note" role="status">{note}</p>{/if}
  </div>
{/if}

<style>
  .checks {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    min-width: 0;
  }
  .line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
    min-width: 0;
  }
  .what {
    color: var(--text-2);
    font: var(--secondary);
    min-width: 0;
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
