<script lang="ts">
  /**
   * Analyse a position (UI-BUILD-3 E; mockup design/mockups/MinimalGames-position.html): paste a
   * FEN, or a PGN to start from its last move; a small board shows it and a line says whether it
   * is legal. Reusable: Games shows it under its header button, App as a dialog for Home's "Analyse a position". Nothing pasted
   * is the starting position. UX-2 (41): modal in both places, as the shortcuts sheet: Tab stays inside it (ui/focusTrap.ts).
   * UX-2 C: a whole game's PGN pasted also offers "Analyse the game" (imported, analysed and opened in Review, as an imported
   * game is), with "This is my game" before it goes, set by the name match (games/mineModel.ts).
   */
  import { onMount } from 'svelte'
  import Board from '../Board.svelte'
  import { firstGame, previewPlacement, readPosition, wholeGame } from './positionModel'
  import { asksSide, choiceOf, initialMine, linkedUsernames, type MineState } from './mineModel'
  import MineSwitch from './MineSwitch.svelte'
  import { api, type Color } from '../api'
  import { accounts } from '../settings.svelte'
  import { focusTrap } from '../ui/focusTrap'

  interface Props {
    onanalyse: (fen: string) => void
    onplay: (fen: string) => void
    oncancel: () => void
    /** UX-2 C: "Analyse the game": the game is imported; its Review opens and analyses it (none: the button is not offered) */
    ongame?: (gameId: number) => void
  }
  let { onanalyse, onplay, oncancel, ongame }: Props = $props()

  let text = $state('')
  let field: HTMLTextAreaElement | undefined = $state()
  const read = $derived(readPosition(text))
  const placement = $derived(previewPlacement(read))
  const NO_DESTS = new Map()

  // ── UX-2 C: a whole game's PGN ──────────────────────────────────────────────
  const isGame = $derived(!!ongame && wholeGame(read))
  const gameText = $derived(isGame ? firstGame(text.trim()) : '')
  /** his choice for the game pasted now (a new paste starts from its own name match) */
  let chosen = $state<{ text: string; s: MineState } | null>(null)
  const mine = $derived<MineState>(chosen && chosen.text === gameText ? chosen.s : initialMine(gameText, linkedUsernames(accounts)))
  let importing = $state(false)
  let error = $state<string | null>(null)
  function setMine(v: boolean) {
    chosen = { text: gameText, s: { ...mine, mine: v, side: v ? mine.matched : null } }
  }
  function setSide(c: Color) {
    chosen = { text: gameText, s: { ...mine, side: c } }
  }
  async function analyseGame() {
    if (!isGame || !ongame || importing || asksSide(mine)) return
    importing = true
    error = null
    try {
      const res = await api.importPgn(gameText, linkedUsernames(accounts), choiceOf(mine))
      ongame(res.gameId)
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
    } finally {
      importing = false
    }
  }

  onMount(() => field?.focus())

  function analyse() {
    if (read.ok) onanalyse(read.fen)
  }
  function play() {
    if (read.ok && !read.over) onplay(read.fen)
  }
  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      oncancel()
    } else if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      // the primary button's action: the game's when a whole game is pasted (UX-2 C), else the position's
      if (isGame) void analyseGame()
      else analyse()
    }
  }
</script>

<div class="pop" role="dialog" aria-modal="true" aria-label="Analyse a position" tabindex="-1" onkeydown={key} use:focusTrap>
  <div class="title">Analyse a position</div>
  <textarea
    bind:this={field}
    bind:value={text}
    rows="2"
    spellcheck="false"
    aria-label="FEN or PGN"
    placeholder="A FEN, or a PGN"
  ></textarea>
  <div class="body">
    <div class="mini" role="img" aria-label={read.ok ? `The position, ${read.turn === 'white' ? 'White' : 'Black'} to move` : 'The position as far as it can be read'}>
      <Board
        fen={placement}
        lastMove={null}
        turnColor={read.ok ? read.turn : 'white'}
        movableColor={null}
        dests={NO_DESTS}
        check={false}
        orientation="white"
        coordinates={false}
        animationMs={0}
      />
    </div>
    <div class="status" aria-live="polite">
      {#if read.ok}
        <span class="legal">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--win)" stroke-width="2.4" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19.5 7"></path></svg>
          A legal position
        </span>
        <span class="turn">{read.turn === 'white' ? 'White' : 'Black'} to move{read.over ? (read.check ? ', checkmated' : ', no legal move') : ''}</span>
        {#if read.from === 'start'}<span class="turn">The starting position</span>{/if}
        {#if read.from === 'pgn'}<span class="turn">After the PGN's last move</span>{/if}
      {:else}
        <span class="illegal">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--loss)" stroke-width="2.4" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"></path></svg>
          Not a legal position
        </span>
        <span class="turn">{read.reason}</span>
      {/if}
      <span class="hint">Paste a FEN, or a PGN to start from its last move.</span>
    </div>
  </div>
  {#if isGame}
    <!-- UX-2 C: the game itself: whose it is, before it goes -->
    <div class="game" data-testid="position-game">
      <MineSwitch checked={mine.mine} asking={mine.mine && mine.matched === null} side={mine.side} disabled={importing} onchange={setMine} onside={setSide} />
      <span class="grow"></span>
      <button type="button" class="primary" disabled={importing || asksSide(mine)} onclick={() => void analyseGame()}>
        {importing ? 'Importing…' : 'Analyse the game'}
      </button>
    </div>
    {#if error}<div class="error" role="alert">{error}</div>{/if}
  {/if}
  <div class="actions">
    <button type="button" class="ghost" disabled={!read.ok || read.over} onclick={play}>Play from here</button>
    <span class="grow"></span>
    <button type="button" class="quiet" onclick={oncancel}>Cancel</button>
    {#if isGame}
      <button type="button" class="ghost" disabled={!read.ok} onclick={analyse}>Analyse the position</button>
    {:else}
      <button type="button" class="primary" disabled={!read.ok} onclick={analyse}>Analyse</button>
    {/if}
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
    padding: var(--space-2) var(--space-3);
    color: var(--text);
    font: var(--secondary);
    user-select: text;
  }
  textarea::placeholder {
    color: var(--text-3);
  }
  textarea:focus-visible,
  button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .body {
    display: flex;
    gap: var(--space-5);
    align-items: flex-start;
  }
  .mini {
    width: 152px;
    height: 152px;
    flex: none;
    border-radius: var(--radius-board);
    overflow: hidden;
  }
  .status {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    padding-top: var(--space-1);
    min-width: 0;
  }
  .legal,
  .illegal {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  .turn {
    color: var(--text-2);
  }
  .hint {
    color: var(--text-3);
    font: var(--secondary);
    margin-top: var(--space-2);
  }
  .actions,
  .game {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  /* UX-2 C: the game's row, above the position's actions, a hairline between */
  .game {
    padding-top: var(--space-4);
    border-top: 1px solid var(--border);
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
  .ghost:hover:not(:disabled) {
    color: var(--text);
  }
  .quiet {
    background: transparent;
    border: 1px solid transparent;
    color: var(--text-2);
  }
  .quiet:hover {
    color: var(--text);
  }
  .primary {
    background: var(--primary);
    border: 1px solid var(--primary);
    color: var(--primary-ink);
    font-weight: 500;
  }
  .primary:hover:not(:disabled) {
    background: var(--primary-hover); /* as ui/Button's primary (UX-1 C playgames#20; UX-2 39: the token) */
    border-color: var(--primary-hover);
  }
  button:disabled {
    cursor: default;
    color: var(--disabled-control);
    background: transparent;
    border-color: var(--border);
  }
</style>
