<script lang="ts">
  /**
   * FIX-1 D (APPROVED 2026-12-02, owner: "a nice thing to have would be the ability to share games as a pgn"): Copy PGN and
   * Save as .pgn for one stored game, from Review's header and a Games row. The game as stored (its headers, and its clocks where it has them);
   * optionally the app's move labels as the standard symbols and its explanations as comments (core/pgn_export.py). The
   * two choices are remembered. The webview cannot write files: the sidecar writes where the save dialog says.
   */
  import { api } from '../api'
  import { pickSavePath } from '../pick'
  import { copyText } from './clipboard'
  import Button from '../ui/Button.svelte'
  import CopiedCheck from '../ui/CopiedCheck.svelte'

  interface Props {
    gameId: number
    /** the run whose labels and explanations go in: the one Review shows (its depth switch); none, the deepest */
    runId?: number | null
    /** where it sits: the caller's absolute position (Review's header) or fixed coordinates (a Games row) */
    style?: string
    onclose: () => void
  }
  let { gameId, runId = null, style = '', onclose }: Props = $props()

  const KEY = 'zugzwang.sharePgn'
  function stored(): { labels: boolean; explanations: boolean } {
    try {
      const v = JSON.parse(globalThis.localStorage?.getItem(KEY) ?? '{}')
      return { labels: !!v.labels, explanations: !!v.explanations }
    } catch {
      return { labels: false, explanations: false }
    }
  }
  const first = stored()
  let labels = $state(first.labels)
  let explanations = $state(first.explanations)
  let busy = $state(false)
  let status = $state<string | null>(null)
  let failed = $state(false)
  $effect(() => {
    globalThis.localStorage?.setItem(KEY, JSON.stringify({ labels, explanations }))
  })

  /** The PGN for the current choices, asked for as soon as they are known, so Copy writes the clipboard inside the click
   *  itself: Tauri's macOS webview can refuse a write made after an awaited call (RecoveryView's note) */
  const keyOf = () => `${gameId}:${runId}:${labels}:${explanations}`
  let ready = $state<{ key: string; pgn: string; filename: string } | null>(null)
  function prepare(): Promise<{ pgn: string; filename: string }> {
    const key = keyOf()
    return api.gamePgn(gameId, labels, explanations, runId).then((r) => {
      if (key === keyOf()) ready = { key, ...r }
      return r
    })
  }
  $effect(() => {
    void keyOf()
    // explanations are a sentence per move worked out on the sidecar's thread (about 3 s for a long game, checker D):
    // asked for on Copy, not on every toggle; Copy then falls back to the selection's copy if the clipboard refuses
    if (!explanations) prepare().catch(() => {})
  })

  async function copy() {
    status = null
    failed = false
    const have = ready?.key === keyOf()
    // UX-1 C (review#12): the explanations take a few seconds to prepare: say so, and hold both buttons meanwhile
    if (!have) {
      busy = true
      status = 'Preparing the PGN…'
    }
    try {
      const text = have ? ready!.pgn : (await prepare()).pgn
      if (await copyText(text)) status = 'Copied'
      else {
        failed = true
        status = 'The PGN could not be copied: the clipboard refused it. Save it as a file instead.'
      }
    } catch (e) {
      failed = true
      status = `The PGN could not be copied: ${e instanceof Error ? e.message : String(e)}`
    } finally {
      busy = false
    }
  }
  async function saveAs() {
    busy = true
    status = null
    failed = false
    try {
      const name = ready?.filename ?? (await api.gamePgn(gameId, false, false)).filename
      const path = await pickSavePath('Save the game as PGN', name, [{ name: 'PGN', extensions: ['pgn'] }])
      if (!path) return
      const saved = await api.saveGamePgn(gameId, path, labels, explanations, runId)
      status = `Saved as ${saved.path.split(/[\\/]/).pop()}`
    } catch (e) {
      failed = true
      status = `The PGN could not be saved: ${e instanceof Error ? e.message : String(e)}`
    } finally {
      busy = false
    }
  }
  /** Escape closes it wherever focus is (a disabled button drops focus to the page while it works), before the screen's
   *  own Escape (window, capture phase) */
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      onclose()
    }
  }
</script>

<svelte:window onkeydowncapture={key} />

<div class="share" role="dialog" aria-label="Share this game" tabindex="-1" {style} data-testid="share-pgn" {@attach (el) => el.focus()}>
  <div class="title">Share this game</div>
  <label class="opt"><input type="checkbox" bind:checked={labels} /> <span>Move labels as symbols (!!, !, ?!, ?, ??)</span></label>
  <label class="opt"><input type="checkbox" bind:checked={explanations} /> <span>Explanations as comments</span></label>
  <p class="note">The game as it is stored: its headers, moves and any clock times.</p>
  <div class="acts">
    <Button disabled={busy} onclick={() => void saveAs()}>Save as .pgn…</Button>
    <Button variant="primary" disabled={busy} onclick={() => void copy()}>Copy PGN</Button>
  </div>
  {#if status}<p class="status" class:failed role={failed ? 'alert' : 'status'}>{#if status === 'Copied'}<CopiedCheck />{/if}{status}</p>{/if}
</div>

<style>
  .share {
    position: absolute;
    box-sizing: border-box;
    width: 300px;
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: var(--space-2);
    z-index: 30;
  }
  .title {
    padding: var(--space-2) var(--space-3) var(--space-1);
    font: var(--secondary);
    color: var(--text-3);
  }
  .opt {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    cursor: pointer;
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .opt:hover {
    background: var(--raised);
  }
  .opt input {
    margin: 0;
    width: 14px;
    height: 14px;
    accent-color: var(--text);
    color-scheme: dark;
  }
  /* UX-1 C: the focus ring of every control (design system, Accessibility) */
  .opt input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .note {
    margin: var(--space-1) 0 0;
    padding: var(--space-1) var(--space-3) var(--space-3);
    color: var(--text-3);
    font: var(--secondary);
  }
  .acts {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-3);
    padding: var(--space-1) var(--space-3) var(--space-3);
  }
  .status {
    margin: var(--space-1) 0 0;
    padding: var(--space-1) var(--space-3) var(--space-1);
    color: var(--text-2);
    font: var(--secondary);
  }
  .status.failed {
    color: var(--loss);
  }
</style>
