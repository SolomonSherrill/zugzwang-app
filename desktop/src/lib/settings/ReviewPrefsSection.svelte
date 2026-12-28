<script lang="ts">
  /** Settings → Review (BOARD-1 D1, R9SettingsPlay): what Review shows as you step through a game; and the analysis board's
   *  maximum depth (ANALYSIS-1 ruling 3: its engine lines run live until paused or until they reach it; default 24). */
  import Switch from '../friends/Switch.svelte'
  import SegmentedControl from '../ui/SegmentedControl.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import { ANALYSIS_DEPTHS } from '../prefsModel'
  import { SHOW_LINE_CHECK } from '../build'
  import { PLATFORM } from '../platform'
  import { touch } from '../web/touch.svelte'
  // WEB-1 E (the checker's round 8): the website has no Check my line and no Analysis board (Gap 8), so not their settings
  const web = PLATFORM === 'web'

  const depthOptions = ANALYSIS_DEPTHS.map((d) => ({ value: String(d), label: String(d) }))
</script>

<div class="rows" data-testid="settings-review">
  <div class="sw"><Switch label="Eval bar" checked={prefs.evalBar} onchange={(v) => setPref('evalBar', v)} /></div>
  <div class="sw">
    <Switch label="Colour the last move by its label" sub="The move's squares take its label colour, with the badge on the square it went to." checked={prefs.labelColour} onchange={(v) => setPref('labelColour', v)} />
  </div>
  <div class="sw">
    <Switch label="Guess first" sub="At each key moment, the explanation stays hidden until you've chosen a move." checked={prefs.guessFirst} onchange={(v) => setPref('guessFirst', v)} />
  </div>
  {#if SHOW_LINE_CHECK && !web}
    <!-- FIX-2 C (owner, 2026-12-06): brings back the question "Don't ask again" turned off -->
    <div class="sw" data-testid="settings-ask-line-check">
      <Switch label="Ask to check lines I play" sub="After two moves of a line you play on the board, Review and Analysis ask “Check this line?”. L or ⌘K checks a line either way." checked={prefs.askLineCheck} onchange={(v) => setPref('askLineCheck', v)} />
    </div>
  {/if}
  <div class="sw" data-testid="settings-best-arrow">
    <Switch label="Best-move arrow in Review" sub={touch.on ? "A green arrow of the engine's best move for the side to move." : "A green arrow of the engine's best move for the side to move (A turns it on and off)."} checked={prefs.bestArrowReview} onchange={(v) => setPref('bestArrowReview', v)} />
  </div>
  {#if !web}
  <div class="sw">
    <Switch label="Best-move arrow in Analysis" sub="On by default; shown once the live lines reach depth 14 (A turns it on and off)." checked={prefs.bestArrowAnalysis} onchange={(v) => setPref('bestArrowAnalysis', v)} />
  </div>
  <div class="line" data-testid="settings-analysis-depth">
    <span class="cap">Analysis: maximum depth<span class="sub">The analysis board's engine lines search until they reach it, or until you pause them.</span></span>
    <SegmentedControl label="Analysis: maximum depth" value={String(prefs.analysisDepth)} onchange={(v: string) => setPref('analysisDepth', Number(v))} options={depthOptions} />
  </div>
  {/if}
</div>

<style>
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-5);
  }
  .sw {
    max-width: 640px;
  }
  /* R9SettingsPlay: the switch rows' titles semibold and white */
  .sw :global(.label) {
    font-weight: 600;
    color: var(--text);
  }
  .line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    max-width: 640px;
  }
  .cap {
    display: flex;
    flex-direction: column;
    font-weight: 600;
    color: var(--text);
  }
  .sub {
    font: var(--secondary);
    font-weight: 400;
    color: var(--text-3);
  }
</style>
