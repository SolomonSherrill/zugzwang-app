<script lang="ts">
  /** Settings → Review (BOARD-1 D1, R9SettingsPlay): what Review shows as you step through a game. */
  import Switch from '../friends/Switch.svelte'
  import { prefs, setPref } from '../prefs.svelte'
</script>

<div class="rows" data-testid="settings-review">
  <div class="sw"><Switch label="Eval bar" checked={prefs.evalBar} onchange={(v) => setPref('evalBar', v)} /></div>
  <div class="sw">
    <Switch label="Colour the last move by its label" sub="The move’s squares take its label colour, with the badge on the square it went to." checked={prefs.labelColour} onchange={(v) => setPref('labelColour', v)} />
  </div>
  <div class="sw">
    <Switch label="Guess first" sub="At each key moment, the explanation stays hidden until you’ve chosen a move." checked={prefs.guessFirst} onchange={(v) => setPref('guessFirst', v)} />
  </div>
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .sw {
    max-width: 640px;
  }
  /* R9SettingsPlay: the switch rows' titles semibold and white */
  .sw :global(.label) {
    font-weight: 600;
    color: var(--text);
  }
</style>
