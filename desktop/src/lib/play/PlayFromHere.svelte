<script lang="ts">
  /**
   * Play from here (BOARD-1 C6): any Review or analysis position becomes a game against Stockfish, the side and the level
   * chosen; the game is saved with its starting position (new_game's fen). A popover under the button.
   */
  import Button from '../ui/Button.svelte'
  import { LEVEL_DEFAULT, LEVEL_MAX } from './playModel'
  import type { Color } from '../api'

  interface Props {
    fen: string
    disabled?: boolean
    onplay: (fen: string, side: Color, level: number) => void
  }
  let { fen, disabled = false, onplay }: Props = $props()
  let open = $state(false)
  const toMove = $derived<Color>(fen.split(' ')[1] === 'b' ? 'black' : 'white')
  let side = $state<Color | null>(null)
  let level = $state(LEVEL_DEFAULT)
  const chosen = $derived<Color>(side ?? toMove)
</script>

<span class="pfh">
  <Button ariaHaspopup="dialog" ariaExpanded={open} pressed={open} {disabled} onclick={() => (open = !open)}>Play from here</Button>
  {#if open}
    <div class="pop" role="dialog" aria-label="Play from here" data-testid="play-from-here">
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
        <Button variant="primary" onclick={() => { open = false; onplay(fen, chosen, level) }}>Start the game</Button>
        <Button onclick={() => (open = false)}>Cancel</Button>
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
    padding: 12px;
    background: var(--surface);
    border: 1px solid var(--border-control);
    border-radius: 8px;
    box-shadow: var(--shadow-popover);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .lbl {
    width: 64px;
    color: var(--text-2);
  }
  .row button {
    padding: 3px 10px;
    border-radius: 6px;
    border: 1px solid var(--border-control);
    background: transparent;
    color: var(--text);
    cursor: pointer;
  }
  .row button.on {
    background: var(--selected);
    border-color: var(--border-strong);
    font-weight: 600;
  }
  input[type='range'] {
    flex: 1;
  }
  .val {
    width: 22px;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .acts {
    display: flex;
    gap: 8px;
  }
</style>
