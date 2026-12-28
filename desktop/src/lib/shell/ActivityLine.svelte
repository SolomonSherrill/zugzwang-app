<script lang="ts">
  /**
   * COACH-2 D (ruling CB1): background work, visible outside its own screen. At the bottom of the sidebar while
   * anything runs in the background, one line per job (a game's deeper analysis, the sync, a puzzle download, the
   * coach reading your games), with a thin bar when its share is known; a click opens what it is about. In the icon
   * rail each job is an icon with the same words as its tooltip and accessible name. Fed by the one store of
   * background jobs (background/jobs.svelte.ts).
   */
  import { jobs } from '../background/jobs.svelte'
  import { jobLines, type JobTarget } from '../background/jobsModel'

  let { rail = false, onopen }: { rail?: boolean; onopen: (t: JobTarget) => void } = $props()
  const lines = $derived(jobLines(jobs.now))
  /** R9Loading: the job's name beside a ring, what it is doing under it ("Updating move labels" / "120 of 3,722 games") */
  const split = (t: string) => {
    const i = t.indexOf(': ')
    return i < 0 ? { title: t.replace(/…$/, ''), detail: null } : { title: t.slice(0, i), detail: t.slice(i + 2) }
  }
</script>

{#if lines.length}
  <div class="activity" class:rail aria-label="Running in the background" role="group" data-testid="activity">
    {#each lines as l (l.key)}
      <button type="button" class="job" onclick={() => onopen(l.target)} aria-label={rail ? l.text : undefined} title={rail ? undefined : l.text} data-job={l.key}>
        {#if rail}
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="9" stroke="var(--raised)" stroke-width="3" />
            <circle
              cx="12"
              cy="12"
              r="9"
              stroke="var(--yours)"
              stroke-width="3"
              stroke-linecap="round"
              stroke-dasharray="{Math.max(0.08, l.fraction ?? 0.25) * 56.55} 56.55"
              transform="rotate(-90 12 12)"
            />
          </svg>
          <span class="tip" aria-hidden="true">{l.text}</span>
        {:else}
          {@const s = split(l.text)}
          <span class="title"><span class="ring" aria-hidden="true"></span><span class="text">{s.title}</span></span>
          {#if s.detail}<span class="detail">{s.detail}</span>{/if}
          {#if l.fraction !== null}
            <span class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(l.fraction * 100)} aria-label={l.text}
              ><span style:width="{Math.round(l.fraction * 100)}%"></span></span
            >
          {/if}
        {/if}
      </button>
    {/each}
  </div>
{/if}

<style>
  .activity {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    margin-top: var(--space-3);
    padding-top: var(--space-3);
    border-top: 1px solid var(--border);
    min-width: 0;
  }
  .job {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);                         /* UX-2 (42): was 5px */
    padding: var(--space-2) var(--space-3);
    border: 0;
    border-radius: var(--radius-control);
    background: transparent;
    color: var(--text-2);
    font: var(--secondary);
    text-align: left;
    cursor: pointer;
    min-width: 0;
  }
  .job:hover {
    color: var(--text);
    background: var(--surface);
  }
  .job:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .text {
    display: block;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .title {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
    color: var(--text);
  }
  /* R9Loading: a small ring per job, 0.9 s a turn; still under reduced motion */
  .ring {
    flex: none;
    width: 10px;
    height: 10px;
    box-sizing: border-box;
    border-radius: var(--radius-round);
    border: 2px solid var(--yours);              /* FIX-1 F7: work in progress is yours again (the accent; reverses OPEN-6 E 29, COACH-3 21) */
    border-right-color: transparent;
    animation: spin var(--motion-loop) linear infinite; /* token-exempt: a spinner turns at one speed (an easing would stall it each turn) */
  }
  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .ring {
      animation: none;
    }
  }
  .detail {
    color: var(--text-2);
    font: var(--secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .bar {
    display: block;
    height: 4px;
    border-radius: var(--radius-round);
    background: var(--raised);                   /* UX-2 (42): every progress track on --raised (was #232429, on no token) */
    overflow: hidden;
  }
  .bar span {
    display: block;
    height: 100%;
    background: var(--yours);                    /* FIX-1 F7: as the ring */
    transition: width var(--motion-fast) var(--ease);
  }

  /* the icon rail (below 1440 wide): an icon per job, its words as the tooltip */
  .activity.rail {
    align-items: center;
    width: 100%;
    padding-top: var(--space-2);
  }
  .rail .job {
    position: relative;
    width: 36px;
    height: 36px;
    padding: 0;
    align-items: center;
    justify-content: center;
    flex: none;
  }
  .tip {
    position: absolute;
    left: calc(100% + 10px);
    top: 50%;
    transform: translateY(-50%);
    padding: var(--space-1) var(--space-3);      /* UX-2 (42): was 5px 9px, as the rail's tooltips */
    white-space: nowrap;
    font: var(--secondary);
    color: var(--text);
    background: var(--raised);                   /* tokens.css: --raised is the tooltips' fill */
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-popover);
    pointer-events: none;
    opacity: 0;
    visibility: hidden;
    z-index: 40;                                 /* DESIGN-1 C4: its transition is the rule below alone (a first one here was overridden) */
  }
  .rail .job:hover .tip,
  .rail .job:focus-visible .tip {
    opacity: 1;
    visibility: visible;
  }
  /* DESIGN-1 (DS-D): a tooltip waits (--delay-tooltip) for the pointer to rest, so sweeping across the rail flashes none; keyboard
     focus shows it at once; it leaves at once */
  .tip {
    transition: opacity var(--motion-fast) var(--ease), visibility 0s var(--motion-fast);
  }
  .rail .job:hover .tip {
    transition: opacity var(--motion-fast) var(--ease) var(--delay-tooltip), visibility 0s var(--delay-tooltip);
  }
  .rail .job:focus-visible .tip {
    transition: opacity var(--motion-fast) var(--ease), visibility 0s;
  }
</style>
