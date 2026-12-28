<script lang="ts">
  /**
   * Import PGN (UI-BUILD-3 E; mockup design/mockups/MinimalGames-import.html): paste one game or
   * many, or choose a file; the button counts the games pasted, live. The import is the old
   * screen's (import_pgn, colour from the saved usernames, a report of any game that did not come
   * through whole: importReport.ts); the parent then queues the imported games for depth 14.
   * UX-2 C: one game pasted shows "This is my game", set by the name match (games/mineModel.ts); a paste or a file of several
   * games sets each by its own match, with no switch here (decided: the simpler), each changeable later in its Review.
   */
  import { onMount } from 'svelte'
  import { api, type ImportIssue, type ImportResult } from '../api'
  import { importSummary } from '../importReport'
  import { pickPgn } from '../pick'
  import { accounts } from '../settings.svelte'
  import { countPgnGames, importLabel } from './gamesModel'
  import { asksSide, choiceOf, initialMine, linkedUsernames, type MineState } from './mineModel'
  import MineSwitch from './MineSwitch.svelte'
  import { PLATFORM } from '../platform'
  import type { Color } from '../api'
  import { focusTrap } from '../ui/focusTrap'
  import { webBusy } from '../web/webBusyState.svelte'

  interface Props {
    /** the games are stored: refresh and analyse them; `stay` when the popover shows a report */
    onimported: (res: ImportResult, stay: boolean) => void
    oncancel: () => void
  }
  let { onimported, oncancel }: Props = $props()

  let text = $state('')
  let field: HTMLTextAreaElement | undefined = $state()
  let importing = $state(false)
  // WEB-1b C2, C5 (website): an import running is work a hand-over or a reload would cut short
  $effect(() => {
    if (PLATFORM !== 'web') return
    webBusy.importing = importing
    return () => {
      webBusy.importing = false
    }
  })
  let error = $state<string | null>(null)
  let note = $state<string | null>(null)
  let issues = $state<ImportIssue[]>([])
  let from = $state<string | null>(null)
  const count = $derived(countPgnGames(text))

  onMount(() => field?.focus())

  const usernames = () => linkedUsernames(accounts)

  // UX-2 C: one game pasted: whose it is, before it goes (several: each by its own name match)
  const single = $derived(count === 1)
  let chosen = $state<{ text: string; s: MineState } | null>(null)
  const mine = $derived<MineState>(chosen && chosen.text === text ? chosen.s : initialMine(text, usernames()))
  const setMine = (v: boolean) => (chosen = { text, s: { ...mine, mine: v, side: v ? mine.matched : null } })
  const setSide = (c: Color) => (chosen = { text, s: { ...mine, side: c } })

  async function run(call: () => Promise<ImportResult>) {
    importing = true
    error = null
    note = null
    issues = []
    try {
      const res = await call()
      text = ''
      if (res.issues.length > 0) {
        // Stay open: a truncated or skipped game is the one moment the user can still act.
        issues = res.issues
        note = importSummary(res.count, res.issues)
        onimported(res, true)
      } else onimported(res, false)
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    } finally {
      importing = false
    }
  }
  const importText = () => {
    from = null
    if (count === 0 || (single && asksSide(mine))) return
    const choice = single ? choiceOf(mine) : undefined
    void run(() => api.importPgn(text, usernames(), choice))
  }
  async function importFile() {
    const path = await pickPgn()
    if (path === null) return
    from = path.split(/[\\/]/).pop() ?? path
    await run(() => api.importPgnFile(path, usernames()))
  }
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      oncancel()
    } else if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      importText()
    }
  }
</script>

<!-- UX-2 (41): modal, as the shortcuts sheet: Tab stays inside it (ui/focusTrap.ts); Esc, a click outside and the focus going back are Games' -->
<div class="pop" role="dialog" aria-modal="true" aria-label="Import PGN" tabindex="-1" onkeydown={key} use:focusTrap>
  <div class="title">Import PGN</div>
  <textarea bind:this={field} bind:value={text} rows="7" spellcheck="false" aria-label="PGN" disabled={importing}></textarea>
  <div class="hint">{PLATFORM === 'web' ? 'Paste one game or many. One game is reviewed at once; several are added to your games for you to review.' : 'Paste one game or many. They are added to your games and analysed at depth 14.'}</div>
  {#if single}
    <MineSwitch checked={mine.mine} asking={mine.mine && mine.matched === null} side={mine.side} disabled={importing} onchange={setMine} onside={setSide} />
  {:else if count > 1}
    <div class="hint" data-testid="mine-many">A game is yours when one of its players is one of your usernames. Change it later in its review.</div>
  {/if}
  {#if error}<div class="error" role="alert">{error}</div>{/if}
  {#if note}
    <div class="note" role="status">{from ? `From ${from}: ` : ''}{note}</div>
    <ul class="issues">
      {#each issues as issue (`${issue.index}:${issue.reason}`)}
        <li><span class="where">Game {issue.index}, {issue.label}</span> <span class="why">{issue.imported ? (issue.noId ? 'stored' : 'stored incomplete') : 'skipped'}: {issue.reason}</span></li>
      {/each}
    </ul>
  {/if}
  <div class="actions">
    <button type="button" class="ghost" disabled={importing} onclick={importFile}>Choose a file</button>
    <span class="grow"></span>
    <button type="button" class="quiet" onclick={oncancel}>{note ? 'Close' : 'Cancel'}</button>
    <button type="button" class="primary" disabled={importing || count === 0 || (single && asksSide(mine))} onclick={importText}>
      {importing ? 'Importing…' : importLabel(count)}
    </button>
  </div>
</div>

<style>
  .pop {
    width: 440px;
    box-sizing: border-box;
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
    font: var(--body);
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .pop:focus {
    outline: none;
  }
  .title {
    font-weight: 500;
  }
  textarea {
    resize: none;
    background: var(--bg);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    padding: var(--space-3) var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
    line-height: 1.5;
    user-select: text;
  }
  textarea:focus-visible,
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .hint,
  .note,
  .why {
    color: var(--text-3);
    font: var(--secondary);
  }
  .note {
    color: var(--text-2);
  }
  .error {
    font: var(--secondary);
    color: var(--text);
  }
  .error::before {
    content: '';
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: var(--radius-round);
    background: var(--loss);
    margin-right: var(--space-3);
    vertical-align: 1px;
  }
  .issues {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 140px;
    overflow: auto;
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    font: var(--secondary);
  }
  .where {
    color: var(--text-2);
  }
  .actions {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  .grow {
    flex: 1;
  }
  button {
    font: var(--body);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
    cursor: pointer;
  }
  .ghost {
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text-2);
  }
  .ghost:hover:not(:disabled),
  .quiet:hover {
    color: var(--text);
  }
  .quiet {
    background: transparent;
    border: 1px solid transparent;
    color: var(--text-2);
  }
  .primary {
    background: var(--primary);
    border: 1px solid var(--primary);
    color: var(--primary-ink);
    font-weight: 500;
  }
  .primary:hover:not(:disabled) {
    background: var(--primary-hover); /* as ui/Button's primary (UX-1 C playgames#20); DESIGN-1 (DS-C): was #ffffff, from before the token */
  }
  button:disabled {
    cursor: default;
    color: var(--disabled-control);
    background: transparent;
    border-color: var(--border);
  }
</style>
