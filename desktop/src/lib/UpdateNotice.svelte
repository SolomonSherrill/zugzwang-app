<script lang="ts">
  /** The updater's notice (BETA item 8; FIX-1 E4 adds the backup before the install), apart from UpdateCheck so the
   *  harness can show each state (harness/notices.html). UX-2 (43): it sits in the bottom notices' column
   *  (shell/NoticeStack.svelte), which places it; (38) outlined in --border-strong; (44) its buttons are ui/Button.
   *  UPDATE-1: the offer says in a line why (the release's notes, U16); "ready" when it downloaded in the background and
   *  installs when the window closes (U16); "required-failed" when a required update could not be made (U9). */
  import type { UpdatePhase } from './updateFlow'
  import Button from './ui/Button.svelte'
  import { stacked } from './shell/noticeStack'

  interface Props {
    phase: UpdatePhase
    version: string
    current: string
    got: number
    total: number
    error: string
    /** U16: the first lines of the release's notes */
    notes?: string
    /** U9: a required update's failed step was the backup: "Update anyway" is offered */
    anyway?: boolean
    /** U9: a required update failed at its download or install: "Send a report" is offered (REPORTS-1) */
    canReport?: boolean
    oninstall: () => void
    onanyway: () => void
    onlater: () => void
    onreport?: () => void
  }
  let {
    phase, version, current, got, total, error, notes = '', anyway = false, canReport = false,
    oninstall, onanyway, onlater, onreport,
  }: Props = $props()
</script>

{#if phase !== 'hidden'}
  <div class="update" role="status" use:stacked>
    {#if phase === 'offer'}
      <span>
        <strong>Zugzwang {version}</strong> is available — you have {current}.{#if notes}<span class="notes"> {notes}</span>{/if}
      </span>
      <Button variant="primary" onclick={oninstall}>Update and restart</Button>
      <Button variant="quiet" size="sm" onclick={onlater}>Later</Button>
    {:else if phase === 'ready'}
      <span><strong>Zugzwang {version}</strong> is downloaded. It installs when you close the Zugzwang window.</span>
      <Button variant="primary" onclick={oninstall}>Restart now</Button>
      <Button variant="quiet" size="sm" onclick={onlater}>Dismiss</Button>
    {:else if phase === 'backing-up'}
      <span class="pulse-dot"></span><span>Backing up your games before the update…</span>
    {:else if phase === 'backup-failed'}
      <!-- the safe choice is the filled one: try the backup again; updating without it is the quiet choice -->
      <span class="err">The backup before the update failed: {error}. Updating anyway goes ahead without it.</span>
      <Button variant="primary" onclick={oninstall}>Try again</Button>
      <Button variant="quiet" size="sm" onclick={onanyway}>Update anyway</Button>
      <Button variant="quiet" size="sm" onclick={onlater}>Later</Button>
    {:else if phase === 'downloading'}
      <span class="pulse-dot"></span>
      <span>
        Downloading {version}…
        {total ? `${Math.round((100 * got) / total)}%` : ''}
      </span>
    {:else if phase === 'installing'}
      <span class="pulse-dot"></span><span>Installing — Zugzwang will close and reopen by itself.</span>
    {:else if phase === 'required-failed'}
      <span class="err">Zugzwang could not update to the version it needs: {error} Sync is off until it updates.</span>
      <Button variant="primary" onclick={oninstall}>Try again</Button>
      {#if anyway}<Button variant="quiet" size="sm" onclick={onanyway}>Update anyway</Button>{/if}
      {#if canReport && onreport}<Button variant="quiet" size="sm" onclick={onreport}>Send a report</Button>{/if}
      <Button variant="quiet" size="sm" onclick={onlater}>Dismiss</Button>
    {:else if phase === 'error'}
      <span class="err">The update failed: {error}</span>
      <Button variant="quiet" size="sm" onclick={onlater}>Dismiss</Button>
    {/if}
  </div>
{/if}

<style>
  .update {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    max-width: min(680px, calc(100vw - 32px));
    padding: var(--space-3) var(--space-4);
    font: var(--body);
    color: var(--text);
    background: var(--surface);
    border: 1px solid var(--border-strong);      /* UX-2 (38): was --accent, the app's only white outline */
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
  }
  /* a button's label never wraps: the message takes what is left */
  .update :global(.btn) {
    flex: none;
  }
  .err {
    color: var(--loss);
  }
  .notes {
    color: var(--text-2);
  }
</style>
