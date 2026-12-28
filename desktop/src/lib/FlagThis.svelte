<script lang="ts">
  /** "Flag this" (BETA item 4): a small control beside a label, an explanation, a
   *  description or a report line. It asks for a one-line note and appends the flag —
   *  platform game id, ply, what was shown, the label, the app/classifier/rule versions
   *  (filled in by the sidecar) — to a file in the app's data folder, then offers to
   *  reveal that file. Nothing is sent over the network by Save flag; REPORTS-1 (R7) adds "Send to the developer", which shows the
   *  flag's report (reports/ReportDialog.svelte) and sends it only on Send. Renders nothing outside beta. */
  import { revealItemInDir } from '@tauri-apps/plugin-opener'
  import { BETA } from './build'
  import { api } from './api'
  import { openFlag, reports } from './reports/reports.svelte'
  import { SEND_TO_DEVELOPER } from './reports/reportsModel'

  interface Props {
    kind: string
    shown: string
    gameId: number | null
    ply?: number | null
    label?: string | null
    context?: string | null
    /** the note form is open; bindable, so ⌘K's "Flag this move" can open it (BETA-4 B) */
    open?: boolean
  }
  let { kind, shown, gameId, ply = null, label = null, context = null, open = $bindable(false) }: Props = $props()

  let note = $state('')
  let saving = $state(false)
  let savedPath = $state<string | null>(null)
  let error = $state('')

  function stop(e: Event) {
    e.stopPropagation()
  }

  async function save() {
    saving = true
    error = ''
    try {
      const r = await api.flagItem({ kind, shown, note, gameId, ply, label, context })
      savedPath = r.path
      open = false
      note = ''
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    } finally {
      saving = false
    }
  }

  /** REPORTS-1 (R7): the same flag in the report dialog, sent only when the user presses Send there; Save flag is unchanged */
  async function sendToDeveloper(e: MouseEvent) {
    // WebKit does not focus a button on a click: focus it here, so the report dialog has it to give focus back to when it closes
    ;(e.currentTarget as HTMLElement).focus()
    error = ''
    try {
      await openFlag({ kind, shown, note, gameId, ply, label })
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    }
  }

  function focus(node: HTMLInputElement) {
    node.focus()
  }
  // DESIGN-1 (DS-D): Esc closes the form from any of its controls, and focus goes back to the flag
  let wrap = $state<HTMLElement | null>(null)
  function close() {
    open = false
    setTimeout(() => wrap?.querySelector<HTMLElement>('.btn-flag')?.focus(), 0)
  }
  // DESIGN-1 (DS-D, "Esc and a click outside close"): a press outside the open form closes it too. The note is kept for the next
  // open (only Save clears it), and focus stays where the press went. Not while the report dialog is open (Send to the developer
  // opens it over the form): its presses are its own, and it gives focus back to the form's Send when it closes.
  $effect(() => {
    if (!open) return
    const onDown = (e: PointerEvent) => {
      if (reports.dialog) return
      if (!wrap?.contains(e.target as Node)) open = false
    }
    window.addEventListener('pointerdown', onDown, true)
    return () => window.removeEventListener('pointerdown', onDown, true)
  })
</script>

{#if BETA}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <span class="flag" onclick={stop} bind:this={wrap}>
    {#if open}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <span class="form" onkeydown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); close() } }}>
        <input
          use:focus
          type="text"
          maxlength="300"
          placeholder="What's wrong? (one line, optional)"
          bind:value={note}
          onkeydown={(e) => {
            e.stopPropagation()
            if (e.key === 'Enter') save()
            if (e.key === 'Escape') close()
          }}
        />
        <button class="go" disabled={saving} onclick={save}>{saving ? '…' : 'Save flag'}</button>
        <button class="send" data-testid="flag-send" onclick={(e) => sendToDeveloper(e)}>{SEND_TO_DEVELOPER}</button>
        <button class="cancel" onclick={close}>Cancel</button>
      </span>
    {:else if savedPath}
      <span class="saved">
        Flagged ·
        <button class="link" onclick={() => savedPath && revealItemInDir(savedPath)}
          >Show in folder</button
        >
      </span>
    {:else}
      <button
        class="btn-flag"
        title="Flag this as wrong or confusing (saved to a file on this computer)"
        aria-label="Flag this"
        onclick={() => (open = true)}>⚑</button
      >
    {/if}
    {#if error}<span class="err">{error}</span>{/if}
  </span>
{/if}

<style>
  .flag {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    margin-left: var(--space-2);
    vertical-align: middle;
    font: var(--secondary);
  }
  .btn-flag {
    border: none;
    background: none;
    padding: 0 var(--space-1);
    color: var(--text-3);                        /* UX-2 (35): no 0.55 opacity (2.36:1); --text-3 alone */
    cursor: pointer;
    font-size: 12px;
    line-height: 1;
  }
  .btn-flag:hover {
    color: var(--text);
  }
  .form {
    display: inline-flex;
    gap: var(--space-2);
    align-items: center;
  }
  .form input {
    width: 220px;
    padding: var(--space-1) var(--space-2);
    font-size: 12px;
    user-select: text;
  }
  /* UX-1 next pass: the note field shows where the keys go, as every field (the app's ring) */
  .form input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .go,
  .send,
  .cancel,
  .link {
    border: none;
    background: none;
    padding: 0;
    font: var(--secondary);
    cursor: pointer;
    color: var(--primary);
  }
  .go,
  .send {
    color: var(--text-2);                        /* UX-2 (44): a dimmer idle colour, so its hover to --text shows */
  }
  .cancel {
    color: var(--text-3);
  }
  /* UX-1 C: hover and disabled as the quiet Button */
  .go:hover:not(:disabled),
  .send:hover,
  .cancel:hover,
  .link:hover {
    color: var(--text);
  }
  .go:disabled {
    color: var(--disabled-control);
    cursor: default;
  }
  .link {
    text-decoration: underline;
    color: var(--yours);                         /* OPEN-6 E: a text link */
  }
  .saved {
    color: var(--text-3);
  }
  .err {
    color: var(--loss);
  }
</style>
