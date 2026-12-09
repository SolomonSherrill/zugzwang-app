<script lang="ts">
  /** The updater's notice (BETA item 8; FIX-1 E4 adds the backup before the install), apart from UpdateCheck so the
   *  harness can show each state (harness/notices.html). */
  import type { UpdatePhase } from './updateFlow'

  interface Props {
    phase: UpdatePhase
    version: string
    current: string
    got: number
    total: number
    error: string
    oninstall: () => void
    onanyway: () => void
    onlater: () => void
  }
  let { phase, version, current, got, total, error, oninstall, onanyway, onlater }: Props = $props()
</script>

{#if phase !== 'hidden'}
  <div class="update" role="status">
    {#if phase === 'offer'}
      <span>
        <strong>Zugzwang {version}</strong> is available — you have {current}.
      </span>
      <button class="btn btn-accent" onclick={oninstall}>Update and restart</button>
      <button class="later" onclick={onlater}>Later</button>
    {:else if phase === 'backing-up'}
      <span class="pulse-dot"></span><span>Backing up your games before the update…</span>
    {:else if phase === 'backup-failed'}
      <!-- the safe choice is the filled one: try the backup again; updating without it is the quiet choice -->
      <span class="err">The backup before the update failed: {error}. Updating anyway goes ahead without it.</span>
      <button class="btn btn-accent" onclick={oninstall}>Try again</button>
      <button class="later" onclick={onanyway}>Update anyway</button>
      <button class="later" onclick={onlater}>Later</button>
    {:else if phase === 'downloading'}
      <span class="pulse-dot"></span>
      <span>
        Downloading {version}…
        {total ? `${Math.round((100 * got) / total)}%` : ''}
      </span>
    {:else if phase === 'installing'}
      <span class="pulse-dot"></span><span>Installing — Zugzwang will close and reopen by itself.</span>
    {:else if phase === 'error'}
      <span class="err">The update failed: {error}</span>
      <button class="later" onclick={onlater}>Dismiss</button>
    {/if}
  </div>
{/if}

<style>
  .update {
    position: fixed;
    right: 16px;
    bottom: 16px;
    z-index: 1100;
    display: flex;
    align-items: center;
    gap: 10px;
    max-width: min(680px, calc(100vw - 32px));
    padding: 10px 14px;
    font: var(--body);
    color: var(--text);
    background: var(--bg-surface);
    border: 1px solid var(--accent);
    border-radius: var(--radius-sm);
    box-shadow: var(--shadow-pop);
  }
  /* a button's label never wraps: the message takes what is left */
  .update button {
    flex: none;
    white-space: nowrap;
  }
  .later {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    font: var(--secondary);
  }
  .later:hover {
    color: var(--text);                          /* UX-1 C: as the quiet Button */
  }
  .err {
    color: var(--danger);
  }
</style>
