<script lang="ts">
  /**
   * Settings → Backups' last line (CHECK-1 B5, APPROVED 2026-12-03): how many of Check my line's checks are kept on this
   * computer, and "Delete all", which asks first. The checks are never sent anywhere (no Friends sync, PGN, report or upload).
   */
  import { onMount } from 'svelte'
  import Button from '../ui/Button.svelte'
  import { api } from '../api'

  let count = $state<number | null>(null)
  let confirming = $state(false)
  let busy = $state(false)
  let note = $state<string | null>(null)

  async function load() {
    try {
      count = (await api.lineChecksStatus()).count
    } catch {
      count = null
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

{#if count !== null}
  <div class="checks" data-section="line-checks">
    <div class="line">
      <span class="what" data-testid="line-checks-count">{kept(count)} on this computer, never sent.</span>
      <Button size="sm" disabled={busy || count === 0 || confirming} onclick={() => ((confirming = true), (note = null))}>Delete all…</Button>
    </div>
    {#if confirming}
      <div class="confirm" role="alertdialog" aria-label="Delete your line checks">
        <p>Delete {count === 1 ? 'the one line check' : `all ${count} line checks`} and their notes? This cannot be undone.</p>
        <div class="act">
          <Button variant="danger" size="sm" disabled={busy} onclick={deleteAll}>{busy ? 'Deleting…' : 'Delete all'}</Button>
          <Button size="sm" disabled={busy} onclick={() => (confirming = false)}>Cancel</Button>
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
    gap: 8px;
    min-width: 0;
  }
  .line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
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
    margin-top: 12px;
    display: flex;
    gap: 8px;
  }
  .note {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
