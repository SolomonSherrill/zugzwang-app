<script lang="ts">
  /** A switch as the Settings mockup draws it (28 x 16, the knob right and light when on). */
  interface Props {
    checked: boolean
    label: string
    sub?: string
    disabled?: boolean
    onchange: (v: boolean) => void
  }
  let { checked, label, sub, disabled = false, onchange }: Props = $props()
</script>

<button type="button" class="sw" role="switch" aria-checked={checked} {disabled} onclick={() => onchange(!checked)}>
  <span class="text"><span class="label">{label}</span>{#if sub}<span class="sub">{sub}</span>{/if}</span>
  <span class="track" class:on={checked} aria-hidden="true"><span class="knob"></span></span>
</button>

<style>
  .sw {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    width: 100%;
    padding: 0;
    background: none;
    border: 0;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
  }
  .sw:disabled {
    /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    cursor: default;
    color: var(--disabled-control);
  }
  .sw:disabled .track:not(.on) {
    background: transparent;   /* off: an outlined track, so it reads apart from an enabled one (filled) and the knob still shows */
    box-shadow: inset 0 0 0 1px var(--border-strong);
  }
  .sw:disabled .track .knob {
    background: var(--disabled-control);
  }
  .sw:disabled .track.on {
    background: var(--disabled-control);   /* on: the track in the disabled colour, the knob as on (DESIGN-1 checker round 2) */
  }
  .sw:disabled .track.on .knob {
    background: var(--bg);
  }
  /* UX-1 C (settings#11): the row is the button, so the pointer over it brightens the knob a step (text-3 to text-2) */
  .sw:hover:not(:disabled) .track:not(.on) .knob {
    background: var(--text-2);
  }
  .sw:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 2px;
    border-radius: var(--radius-board);
  }
  .text {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .sub {
    color: var(--text-3);
    font: var(--secondary);
  }
  .track {
    flex: none;
    width: 28px;
    height: 16px;
    border-radius: var(--radius-round);
    background: var(--selected);
    position: relative;
  }
  /* DESIGN-1b (his yes, switch-slide): the knob slides across (28 px track, 12 px knob, 2 px in from each end) */
  .knob {
    position: absolute;
    left: 2px;
    top: 2px;
    width: 12px;
    height: 12px;
    border-radius: var(--radius-round);
    background: var(--text-3);
    transition: transform var(--motion-fast) var(--ease), background-color var(--motion-fast) var(--ease);
  }
  .track.on {
    background: var(--text);
  }
  .track.on .knob {
    transform: translateX(12px);
    background: var(--bg);
  }
</style>
