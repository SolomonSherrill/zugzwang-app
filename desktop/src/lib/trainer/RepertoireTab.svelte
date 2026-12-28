<script lang="ts">
  /**
   * OPEN-6 C2, C3 (DESIGN.md "OPEN-6"; drawings O6Repertoire, P1Repertoire): Your repertoire: the saved openings by colour,
   * the lines due today, and under each colour what the user's opponents play most that nothing saved answers.
   */
  import type { Color, RepertoireCard, RepertoireGap, RepertoirePayload } from '../api'
  import Button from '../ui/Button.svelte'
  import CoverBar from './CoverBar.svelte'
  import MiniBoard from './MiniBoard.svelte'
  import { count, coverText, dueText, gapSub, moreText, stateText } from './repertoireModel'
  import { alreadyHandled, ownsEnter } from '../ui/keyTargets'
  import { tick } from 'svelte'

  interface Props {
    data: RepertoirePayload
    /** open the opening's page in this colour */
    ontrain: (family: string, color: Color) => void
    onreview: () => void
    onfind: (gap: RepertoireGap, color: Color) => void
    onremove: (family: string, color: Color) => void | Promise<void>
    onchangecolor: (family: string, color: Color) => void | Promise<void>
  }
  let { data, ontrain, onreview, onfind, onremove, onchangecolor }: Props = $props()

  let menu = $state<string | null>(null)
  let root: HTMLDivElement | undefined = $state()
  /** UX-2 (UX-1's next pass): the focus back on a card's ⋯ button, when that card is still there */
  function focusDots(k: string) {
    root?.querySelector<HTMLButtonElement>(`button.dots[data-key="${CSS.escape(k)}"]`)?.focus()
  }
  /** a menu item: the menu closes, the action runs, and the focus goes back to the ⋯ when the card stayed in place (an
   *  action that failed; a colour change or a removal moves or drops the card, and its ⋯ with it) */
  async function choose(k: string, act: () => void | Promise<void>) {
    menu = null
    await act()
    await tick()
    focusDots(k)
  }
  const key = (c: RepertoireCard) => `${c.color}|${c.family}`
  function closeMenu(e: MouseEvent) {
    if (!(e.target as HTMLElement).closest?.('.more')) menu = null
  }
  /** UX-1 C: ↵ starts the review the Review button's hint names (a focused control keeps its own Enter) */
  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      if (menu === null) return
      const k = menu
      menu = null
      focusDots(k) // UX-2 (UX-1's next pass): Esc gives the focus back to the ⋯ that opened the menu
      return
    }
    if (e.key !== 'Enter' || data.due.count === 0 || alreadyHandled(e)) return
    if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || ownsEnter(e.target as HTMLElement | null)) return
    e.preventDefault()
    onreview()
  }
  const colours: { c: Color; label: string }[] = [
    { c: 'white', label: 'White' },
    { c: 'black', label: 'Black' },
  ]
</script>

<svelte:window onclick={closeMenu} onkeydown={onKey} />

<div class="rep" data-testid="repertoire" bind:this={root}>
  {#if data.due.count > 0}
    <div class="due" data-testid="due-today">
      <div class="grow">
        <div class="cap">Due today</div>
        <div class="what"><span class="n">{count(data.due.count)}</span> {dueText(data.due)}</div>
      </div>
      <Button variant="primary" kbd="↵" onclick={onreview}>Review</Button>
    </div>
  {/if}
  <div class="cols">
    {#each colours as { c, label } (c)}
      {@const saved = data.saved[c]}
      {@const gaps = data.notCovered[c]}
      <section aria-label="As {label}" data-testid="col-{c}">
        <div class="head"><span class="h">As {label}</span><span class="m">{saved.length} saved</span></div>
        <div class="cards">
          {#each saved as s (key(s))}
            {@const st = stateText(s, data.today)}
            <div class="card" data-testid="rep-card">
              <MiniBoard moves={s.uci} size="84px" flip={c === 'black'} label="The {s.family} after {s.moves}" />
              <div class="body">
                <button type="button" class="name" onclick={() => ontrain(s.family, c)}>{s.family}</button>
                <div class="mv">{s.moves}</div>
                <div class="prog">
                  <CoverBar covered={s.progress.covered} learning={s.progress.coveredLearning} width={140} />
                  <span class="pt" title={coverText(s)}>{coverText(s)}</span>
                </div>
                <div class="state">
                  {st.learning}{#if st.due}{' · '}<span class:duen={s.progress.due > 0} data-testid="card-due">{st.due}</span>{/if}<span class="mu">{' · '}in {count(s.games)} of your games</span>
                </div>
              </div>
              <div class="acts">
                <Button variant={s.progress.due > 0 ? 'primary' : 'ghost'} onclick={() => ontrain(s.family, c)}>Train</Button>
                <span class="more">
                  <button type="button" class="dots" data-key={key(s)} aria-label="More for {s.family}" aria-expanded={menu === key(s)}
                    onclick={() => (menu = menu === key(s) ? null : key(s))}>⋯</button>
                  {#if menu === key(s)}
                    <div class="menu" role="group" aria-label="More for {s.family}">
                      <button type="button" onclick={() => void choose(key(s), () => onchangecolor(s.family, c))}
                        >Change colour: as {c === 'white' ? 'Black' : 'White'}</button>
                      <button type="button" class="rm" onclick={() => void choose(key(s), () => onremove(s.family, c))}>Remove</button>
                    </div>
                  {/if}
                </span>
              </div>
            </div>
          {:else}
            <div class="empty">Nothing saved as {label} yet.</div>
          {/each}
        </div>
        {#if gaps.rows.length}
          <div class="gaps" data-testid="gaps-{c}">
            <div class="gh">Not covered yet: what you meet most as {label}</div>
            {#each gaps.rows as g (g.uci.join(' '))}
              <div class="gap" data-testid="gap-row">
                <MiniBoard moves={g.uci} size="44px" flip={c === 'black'} label="The position after {g.move}" />
                <div class="body">
                  <div><span class="gm">{g.move}</span>{#if g.opening}{' '}<span class="go">{g.opening}</span>{/if}</div>
                  <div class="gs">{gapSub(g)}</div>
                </div>
                <Button size="sm" onclick={() => onfind(g, c)}>Find one</Button>
              </div>
            {/each}
            {#if moreText(gaps.more)}<div class="gmore">{moreText(gaps.more)}</div>{/if}
          </div>
        {/if}
      </section>
    {/each}
  </div>
</div>

<style>
  .rep {
    font: var(--body);
    line-height: 1.45;
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .due {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);          /* UX-2 (30): was 10px */
    background: var(--surface);
    padding: var(--space-4) var(--space-5);
    margin-bottom: var(--space-6);
  }
  .grow {
    min-width: 0;
  }
  /* the drawing's small text: 12 px on the body's 1.45 line height */
  .cap,
  .gh,
  .mv,
  .gs,
  .gmore,
  .mu {
    color: var(--text-3);
    font-size: 12px;
    line-height: 1.45;
  }
  .m {
    color: var(--text-3);
  }
  .what .n {
    color: var(--yours);
    font-weight: 600;
  }
  .cols {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: var(--space-8);
  }
  .head {
    display: flex;
    align-items: baseline;
    gap: var(--space-3);
    margin-bottom: var(--space-3);
  }
  .h {
    font: var(--heading);
  }
  .cards {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .card {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);          /* UX-2 (30): was 10px */
    background: var(--surface);
    padding: var(--space-4) var(--space-4);
  }
  .body {
    flex: 1;
    min-width: 0;
  }
  .name {
    display: block;
    max-width: 100%;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    text-align: left;
    cursor: pointer;
    font: var(--body);                           /* UX-2 (30): 13 px, as Explore's names (was 14px) */
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .mv {
    margin-top: 1px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .prog {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin: var(--space-3) 0 var(--space-1);
  }
  .pt,
  .state {
    color: var(--text-2);
    font-size: 12px;
    line-height: 1.45;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .duen {
    color: var(--yours);
    font-weight: 600;                            /* P1: "3 due" semibold */
  }
  .acts {
    display: flex;
    gap: var(--space-2);
    align-items: center;
  }
  .more {
    position: relative;
  }
  .dots {
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    width: 28px;
    height: 28px;
    border-radius: var(--radius-control);
    border: 1px solid var(--border-control);
    background: transparent;
    color: var(--text-2);
    cursor: pointer;
  }
  .name:hover {
    text-decoration: underline;
  }
  .dots:hover {
    color: var(--text);
  }
  .name:focus-visible,
  .dots:focus-visible,
  .menu button:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .menu {
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-D): the menu fades in, as the role="menu" ones (app.css) */
    position: absolute;
    right: 0;
    top: 32px;
    z-index: 20;
    min-width: 190px;
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-popover);
    padding: var(--space-1);
    display: flex;
    flex-direction: column;
  }
  .menu button {
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A): the hover on the fast speed */
    text-align: left;
    background: transparent;
    border: 0;
    border-radius: var(--radius-control);
    color: var(--text);
    font: var(--body);
    padding: var(--space-2) var(--space-3);
    cursor: pointer;
  }
  .menu button:hover {
    background: var(--selected);
  }
  .menu .rm {
    color: var(--loss);
  }
  .empty {
    border: 1px dashed var(--border-control);
    border-radius: var(--radius-panel);
    padding: var(--space-5) var(--space-5);
    color: var(--text-3);
  }
  .gaps {
    margin-top: var(--space-5);
  }
  .gh {
    padding-bottom: var(--space-2);
  }
  .gap {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    padding: var(--space-3) 0;
    border-top: 1px solid var(--border);
  }
  .gm {
    font-weight: 600;
  }
  .go {
    color: var(--text-2);
  }
  .gmore {
    border-top: 1px solid var(--border);
    padding-top: var(--space-3);
  }
</style>
