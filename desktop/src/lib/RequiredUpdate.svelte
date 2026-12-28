<script lang="ts">
  /** UPDATE-1 D (UPDATES.md U9): the required update, over the whole window while it runs: why (the rules file's banner, or the
   *  default sentence) and how far it is. It has no button: each step has a time limit (requiredUpdate.ts), and a failure closes it
   *  and opens the app with Sync off, the notice saying why (UpdateNotice "required-failed"). */
  import type { RequiredPhase } from './requiredUpdate'

  /** the cover leaves the bottom notices' column (a transformed box, which would hold a fixed element) for the document's body, so it
   *  covers the window and every modal (check-D.md 1); while it is up the rest of the page is inert and takes no key (the window's
   *  own shortcuts included), and the cover holds the focus (check-D.md round 2, 6) */
  function portal(node: HTMLElement) {
    document.body.appendChild(node)
    const others = [...document.body.children].filter((el): el is HTMLElement => el !== node && el instanceof HTMLElement && !el.inert)
    for (const el of others) el.inert = true
    const swallow = (e: KeyboardEvent) => {
      e.preventDefault()
      e.stopImmediatePropagation()
    }
    window.addEventListener('keydown', swallow, true)
    window.addEventListener('keyup', swallow, true)
    node.focus()
    return {
      destroy: () => {
        window.removeEventListener('keydown', swallow, true)
        window.removeEventListener('keyup', swallow, true)
        for (const el of others) el.inert = false
        node.remove()
      },
    }
  }

  interface Props {
    phase: RequiredPhase
    reason: string
    version: string
    current: string
    got: number
    total: number
  }
  let { phase, reason, version, current, got, total }: Props = $props()
  const pct = $derived(total ? Math.min(100, Math.round((100 * got) / total)) : 0)
  const line = $derived(
    phase === 'checking'
      ? 'Looking for the newest version…'
      : phase === 'backing-up'
        ? 'Backing up your games…'
        : phase === 'downloading'
          ? `Downloading ${version || 'the update'}…${total ? ` ${pct}%` : ''}`
          : phase === 'installing'
            ? `Installing ${version}…`
            : 'Restarting…',
  )
</script>

<div class="required" use:portal tabindex="-1" role="alertdialog" aria-modal="true" aria-labelledby="required-title" aria-describedby="required-why">
  <div class="card">
    <h1 id="required-title">Zugzwang needs an update</h1>
    <p id="required-why" class="why">{reason}</p>
    <p class="line" aria-live="polite"><span class="pulse-dot"></span>{line}</p>
    <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={phase === 'downloading' ? pct : undefined}>
      <div class="fill" class:indeterminate={phase !== 'downloading' || !total} style:width={phase === 'downloading' && total ? `${pct}%` : undefined}></div>
    </div>
    <p class="versions">You have {current}{version ? `; the update is ${version}` : ''}.</p>
  </div>
</div>

<style>
  .required {
    position: fixed;
    inset: 0;
    z-index: 2000;          /* over the notices (1050) and the modals (1060) */
    display: grid;
    place-items: center;
    background: var(--bg);
    outline: none;
  }
  .card {
    width: min(520px, calc(100vw - 48px));
    padding: var(--space-6);
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
  }
  h1 {
    margin: 0 0 var(--space-3);
    font: var(--heading);
    color: var(--text);
  }
  .why {
    margin: 0 0 var(--space-4);
    font: var(--body);
    color: var(--text);
  }
  .line {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    margin: 0 0 var(--space-2);
    font: var(--body);
    color: var(--text);
  }
  .bar {
    height: 6px;
    overflow: hidden;
    background: var(--track);
    border-radius: var(--radius-round);
  }
  .fill {
    height: 100%;
    background: var(--primary);
    transition: width var(--motion-fast) var(--ease);
  }
  .fill.indeterminate {
    width: 30%;
    animation: slide var(--motion-loop) var(--ease) infinite;
  }
  @keyframes slide {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(340%);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .fill.indeterminate {
      animation: none;
      width: 100%;
      opacity: 0.4;
    }
  }
  .versions {
    margin: var(--space-3) 0 0;
    font: var(--secondary);
    color: var(--text-2);
  }
</style>
