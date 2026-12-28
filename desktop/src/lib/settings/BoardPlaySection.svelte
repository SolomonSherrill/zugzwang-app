<script lang="ts">
  /**
   * Settings → Board and play, Review, Sound (BOARD-1 D1, R9SettingsPlay): every option saved at once
   * (prefs.svelte.ts) and read by every board and screen. Defaults are the options the mockup draws selected.
   */
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import Switch from '../friends/Switch.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import type { Animation, Coordinates, GameEnd, MoveInput, Promotion } from '../prefsModel'
  import { PLATFORM } from '../platform'
  import { phone } from '../web/phone.svelte'
  import { touch } from '../web/touch.svelte'
  // WEB-1 E (the checker's round 9): the website has no Play, so not the settings only Play reads
  const web = PLATFORM === 'web'

  type LowTime = 'off' | '10' | '20' | '30'
  const lowTime = $derived<LowTime>(!prefs.lowTime ? 'off' : (String(prefs.lowTimeSeconds) as LowTime))
  function setLowTime(v: LowTime) {
    if (v === 'off') setPref('lowTime', false)
    else {
      setPref('lowTime', true)
      setPref('lowTimeSeconds', Number(v))
    }
  }
</script>

<div class="rows" data-testid="settings-board-play">
  <div class="line">
    <span class="cap">Promotion</span>
    <SegmentedControl label="Promotion" value={web && prefs.promotion === 'premove' ? 'ask' : prefs.promotion} onchange={(v: Promotion) => setPref('promotion', v)}
      options={web ? [{ value: 'queen', label: 'Always queen' }, { value: 'ask', label: 'Ask' }] : [{ value: 'queen', label: 'Always queen' }, { value: 'premove', label: 'Queen when premoving' }, { value: 'ask', label: 'Ask' }]} />
  </div>
  <div class="line">
    <span class="cap">Moving pieces</span>
    <SegmentedControl label="Moving pieces" value={prefs.moveInput} onchange={(v: MoveInput) => setPref('moveInput', v)}
      options={[{ value: 'drag', label: 'Drag' }, { value: 'click', label: phone.on ? 'Tap' : 'Click' }, { value: 'both', label: 'Both' }]} />
  </div>
  <div class="line">
    <span class="cap">Coordinates</span>
    <SegmentedControl label="Coordinates" value={prefs.coordinates} onchange={(v: Coordinates) => setPref('coordinates', v)}
      options={[{ value: 'inside', label: 'Inside' }, { value: 'outside', label: 'Outside' }, { value: 'off', label: 'Off' }]} />
  </div>
  <div class="line">
    <span class="cap">Piece animation</span>
    <SegmentedControl label="Piece animation" value={prefs.animation} onchange={(v: Animation) => setPref('animation', v)}
      options={[{ value: 'off', label: 'Off' }, { value: 'fast', label: 'Fast' }, { value: 'normal', label: 'Normal' }]} />
  </div>
  <div class="line">
    <span class="cap">Game end</span>
    <SegmentedControl label="Game end" value={prefs.gameEnd} onchange={(v: GameEnd) => setPref('gameEnd', v)}
      options={[{ value: 'tip', label: 'Badges and king tips over' }, { value: 'badges', label: 'Badges only' }, { value: 'off', label: 'Off' }]} />
  </div>
  {#if !web}
  <div class="line">
    <span class="cap">Low-time warning</span>
    <SegmentedControl label="Low-time warning" value={lowTime} onchange={setLowTime}
      options={[{ value: 'off', label: 'Off' }, { value: '10', label: '10 s' }, { value: '20', label: '20 s' }, { value: '30', label: '30 s' }]} />
  </div>
  {/if}
  {#if !web}<div class="sw"><Switch label="Premoves" sub="Make your next move while the opponent is thinking." checked={prefs.premoves} onchange={(v) => setPref('premoves', v)} /></div>{/if}
  <div class="sw"><Switch label="Show legal moves" sub="Dots on the squares a picked-up piece can go to." checked={prefs.legalMoves} onchange={(v) => setPref('legalMoves', v)} /></div>
  {#if !web}<div class="sw"><Switch label="Confirm resigning and draw offers" checked={prefs.confirmResign} onchange={(v) => setPref('confirmResign', v)} /></div>{/if}
  <div class="sw">
    <Switch
      label="Draw arrows and highlight squares"
      sub={touch.on || phone.on
        ? 'Needs a mouse: right-drag for an arrow, right-click for a square. A move clears them.'
        : 'Right-drag for an arrow, right-click for a square (or hold A and drag or click with the main button); Ctrl (⌘ on a Mac) swaps their colours, Alt draws blue, Shift green. Drawing one again removes it; a click or a move clears them.'}
      checked={prefs.drawing}
      onchange={(v) => setPref('drawing', v)}
    />
  </div>
  {#if !web}
  <div class="sw"><Switch label="Tenths of a second under 10 seconds" checked={prefs.tenths} onchange={(v) => setPref('tenths', v)} /></div>
  <div class="sw"><Switch label="Zen mode" sub="Hide ratings and names while you play." checked={prefs.zen} onchange={(v) => setPref('zen', v)} /></div>
  {/if}
  <div class="sw">
    <Switch label="Follow the system's reduced motion" sub="Badges instead of the king tipping over, no shimmer or sliding." checked={prefs.followReducedMotion} onchange={(v) => setPref('followReducedMotion', v)} />
  </div>
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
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
  .sw {
    max-width: 640px;
  }
  /* R9SettingsPlay: the switch rows' titles semibold and white */
  .sw :global(.label) {
    font-weight: 600;
    color: var(--text);
  }
</style>
