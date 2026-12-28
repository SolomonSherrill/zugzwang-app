<script lang="ts">
  /**
   * Play from here (BOARD-1 C6): any Review or analysis position becomes a game against Stockfish, the side and the level
   * chosen; the game is saved with its starting position (new_game's fen). A popover under the button.
   * UX-1 C (playgames#2, #11, #12): it takes the focus when it opens (the side chosen) and gives it back to its button when it
   * closes (Esc, Cancel); a click outside closes it; a disabled button says why in its title.
   */
  import { tick } from 'svelte'
  import Button from '../ui/Button.svelte'
  import { positionEnd } from '../review/engineLines'
  import { LEVEL_DEFAULT, LEVEL_MAX } from './playModel'
  import type { Color } from '../api'

  interface Props {
    fen: string
    disabled?: boolean
    /** why it is disabled, as its title; a finished position says so by itself */
    reason?: string
    onplay: (fen: string, side: Color, level: number) => void
    /** UX-2: told when it opens, so the screen closes its other header popovers (Review's depth menu, Share and ···) */
    onopen?: () => void
  }
  let { fen, disabled = false, reason, onplay, onopen }: Props = $props()
  let open = $state(false)
  let wrap: HTMLElement | undefined = $state()
  const why = $derived(disabled ? (reason ?? (positionEnd(fen) ? 'The game is over in this position' : undefined)) : undefined)

  async function show() {
    onopen?.()
    open = true
    await tick()
    wrap?.querySelector<HTMLElement>('.pop [aria-checked="true"]')?.focus()
  }
  /** closed by Esc, Cancel or Start: the focus back on the button (a click outside leaves it where it went) */
  async function close() {
    open = false
    await tick()
    wrap?.querySelector<HTMLElement>(':scope > button')?.focus()
  }
  function onkey(e: KeyboardEvent) {
    if (e.key !== 'Escape') return
    e.preventDefault()
    e.stopPropagation()
    void close()
  }
  function outside(e: PointerEvent) {
    if (open && wrap && !wrap.contains(e.target as Node)) open = false
  }
  const toMove = $derived<Color>(fen.split(' ')[1] === 'b' ? 'black' : 'white')
  let side = $state<Color | null>(null)
  let level = $state(LEVEL_DEFAULT)
  const chosen = $derived<Color>(side ?? toMove)
</script>

<svelte:window onpointerdown={outside} />

<span class="pfh" bind:this={wrap}>
  <Button ariaHaspopup="dialog" ariaExpanded={open} pressed={open} {disabled} title={why} onclick={() => (open ? void close() : void show())}>Play from here</Button>
  {#if open}
    <div class="pop" role="dialog" tabindex="-1" aria-label="Play from here" data-testid="play-from-here" onkeydown={onkey}>
      <div class="row" role="radiogroup" aria-label="Your side">
        <span class="lbl">You play</span>
        {#each ['white', 'black'] as c (c)}
          <button type="button" role="radio" aria-checked={chosen === c} class:on={chosen === c} onclick={() => (side = c as Color)}>{c === 'white' ? 'White' : 'Black'}</button>
        {/each}
      </div>
      <label class="row">
        <span class="lbl">Level</span>
        <input type="range" min="0" max={LEVEL_MAX} step="1" bind:value={level} aria-label="Stockfish level" />
        <span class="val">{level}</span>
      </label>
      <div class="acts">
        <Button variant="primary" onclick={() => { void close(); onplay(fen, chosen, level) }}>Start the game</Button>
        <Button onclick={() => void close()}>Cancel</Button>
      </div>
    </div>
  {/if}
</span>

<style>
  .pfh {
    position: relative;
    display: inline-flex;
  }
  .pop {
    position: absolute;
    top: calc(100% + 6px);
    right: 0;
    z-index: 30;
    width: 260px;
    padding: var(--space-4);
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .row {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .lbl {
    width: 64px;
    color: var(--text-2);
  }
  .row button {
    padding: var(--space-1) var(--space-3);
    border-radius: var(--radius-control);
    border: 1px solid var(--border-control);
    background: transparent;
    color: var(--text);
    cursor: pointer;
  }
  .row button:hover:not(.on) {
    background: var(--raised);
  }
  .row button.on {
    background: var(--selected);
    border-color: var(--border-strong);
    font-weight: 600;
  }
  input[type='range'] {
    flex: 1;
  }
  input[type='range']:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .val {
    width: 22px;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .acts {
    display: flex;
    gap: var(--space-3);
  }
</style>
