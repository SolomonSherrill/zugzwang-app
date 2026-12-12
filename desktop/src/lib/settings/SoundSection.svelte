<script lang="ts">
  /** Settings → Sound (BOARD-1 D2, R9SettingsPlay): the set (or None, the off switch), a sample, the volume. Each set's
   *  source and licence are listed under About (public/licenses/sounds.txt). */
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import Button from '../ui/Button.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import { SOUND_SETS, soundFile } from '../sound/soundModel'
  import { playFile } from '../sound/sound.svelte'

  const options = [...SOUND_SETS.map((s) => ({ value: s.id as string, label: s.name })), { value: 'none', label: 'None' }]
  function sample() {
    const url = soundFile(prefs.soundSet, 'move')
    if (url) playFile(url, prefs.volume)
  }
</script>

<div class="rows" data-testid="settings-sound">
  <div class="line">
    <span class="cap">Sound set</span>
    <SegmentedControl label="Sound set" value={prefs.soundSet} onchange={(v: string) => { setPref('soundChosen', true); setPref('soundSet', v) }} {options} />
    <Button size="sm" disabled={prefs.soundSet === 'none'} onclick={sample}>Play a sample</Button>
  </div>
  <label class="line">
    <span class="cap">Volume</span>
    <input type="range" min="0" max="1" step="0.05" value={prefs.volume} disabled={prefs.soundSet === 'none'} aria-label="Volume"
      oninput={(e) => setPref('volume', Number((e.currentTarget as HTMLInputElement).value))} />
    <span class="val" class:off={prefs.soundSet === 'none'}>{Math.round(prefs.volume * 100)}%</span>
  </label>
  <p class="note">Each set's source and licence are listed under About.</p>
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-5); /* UX-2 B (58): 14 px → 16 px, as Board and play's and Review's rows */
  }
  .line {
    display: flex;
    align-items: center;
    gap: var(--space-5);
    flex-wrap: wrap;
  }
  .cap {
    width: 140px;
    flex: none;
    color: var(--text-2);
  }
  input[type='range'] {
    width: 220px;
  }
  /* UX-1 C settings#8, #9: the slider's disabled state (sound set None) as a disabled Button draws it, and the focus ring
     every other control has (README Accessibility: 2px focus, 1px offset) */
  input[type='range']:disabled {
    cursor: default;
  }
  input[type='range']:disabled::-webkit-slider-thumb {
    background: var(--disabled-control);
    cursor: default;
  }
  input[type='range']:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .val {
    width: 40px;
    color: var(--text-2);
    font-variant-numeric: tabular-nums;
  }
  .val.off {
    color: var(--disabled-control);
  }
  .note {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
</style>
