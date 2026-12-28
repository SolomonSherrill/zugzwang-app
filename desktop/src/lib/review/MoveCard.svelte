<script lang="ts">
  /**
   * The explanation card (EXPLAIN-1, ruling 1; R8InReview): in Review's Moves tab between the eval graph and the engine
   * lines. Header: the label's badge, the move, the label's name in its colour; one sentence (15 px, weight 500); one
   * grey line; "Show the tactic" (or "Show the line", or "Show <SAN>" for a better move with no line: BOARD-2), "Try it
   * yourself" (today's Try it), "Next moment". The board shows the position after the move with the marks true there;
   * the button plays the card's line into the move list as a variation (GameReview, cardModel.ts; BOARD-2). A move with no claim keeps the descriptions
   * the old explanation box showed ("Compared with …"). Guess first hides the card until the guess. "Flag this" at the
   * right (beta builds only).
   */
  import type { ExplainResult } from '../api'
  import FlagThis from '../FlagThis.svelte'
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import { QUALITY, effectsLineShown, isQualityClass } from '../ui/moveQuality'
  import { WHY_HEADINGS, whyOf, whySquares } from './cardModel'
  import { api } from '../api'
  import { SHOW_COST, SHOW_WHY_NOW } from '../build'
  import { cardWithCost, lineWithCost, reviewCostKey } from './costModel'
  import { moveCosts } from './moveCost.svelte'
  import { cardWithWhyNow, whyNowKey, whyNowSaid } from './whyNowModel'
  import { whyNows } from './whyNow.svelte'
  import LevelLines from './LevelLines.svelte'
  import Button from '../ui/Button.svelte'

  interface Props {
    gameId: number
    ply: number
    label: string
    cls: string | null
    ex: ExplainResult | null
    /** Guess first (Settings → Review): the card waits for a move on the board */
    guessing?: boolean
    onreveal?: () => void
    onstep?: () => void
    /** EXPLAIN-2 D: the squares the open "Why?" names, for the board (null when it closes) */
    onwhy?: (squares: string[] | null) => void
    /** BOARD-2: the card's line is on the board as a variation (the button pressed) */
    showing?: boolean
    ontry?: (() => void) | null
    onnext?: (() => void) | null
    flagOpen?: boolean
    /** COST-3 C: the run shown, for the move's cost */
    runId?: number | null
  }
  let { gameId, ply, label, cls, ex, guessing = false, onreveal, onstep, onwhy, showing = false, ontry = null, onnext = null, flagOpen = $bindable(false), runId = null }: Props = $props()

  const name = $derived(cls && isQualityClass(cls) ? QUALITY[cls].name : null)
  const mine = $derived(ex && ex.ply === ply ? ex : null)
  // COST-3 C: the move's cost, asked once the move's explanation is here; its texts join the card when they come
  const costKey = $derived(SHOW_COST && mine ? reviewCostKey(gameId, runId, ply) : null)
  $effect(() => {
    const k = costKey
    if (k) moveCosts.ask(k, () => api.moveCost(k, gameId, ply, runId))
  })
  const cost = $derived(moveCosts.get(costKey))
  // an older sidecar (or a recorded fixture) sends no card: its first claim is the sentence, nothing drawn
  const todayCard = $derived(
    mine?.card ?? (mine?.claims?.length ? { source: mine.claims[0].source, sentence: mine.claims[0].text as string, grey: null, marks: [], line: null, fen: '' } : null),
  )
  // WHY-NOW-2 E (SHOW_WHY_NOW, on since SHIP-1 Z4): "why it works now", asked once the move's explanation is here; where it speaks it takes the card's
  // sentence slot (today's card, the cost's sentence with it) and the grey "what the move does" line is not shown
  const wnKey = $derived(SHOW_WHY_NOW && mine ? whyNowKey(gameId, runId, ply) : null)
  $effect(() => {
    const k = wnKey
    if (k) whyNows.ask(k, () => api.moveWhyNow(k, gameId, ply, runId))
  })
  const wn = $derived(whyNows.get(wnKey))
  const wnSays = $derived(!!whyNowSaid(wn, SHOW_WHY_NOW))
  const card = $derived(cardWithWhyNow(cardWithCost(todayCard, cost, SHOW_COST), wn, SHOW_WHY_NOW))
  // EXPLAIN-2 D: "Why?" opens what the sentence rests on, grouped by source type (core/card.py why_of); closed on every move
  const why = $derived(whyOf(card))
  let whyOpen = $state(false)
  $effect(() => {
    void ply
    whyOpen = false
  })
  $effect(() => {
    onwhy?.(whyOpen && !guessing ? whySquares(why) : null)
  })
  // today's descriptions where today's card is silent; kept under the cost's sentence when it stands in the card's place (COST-3 C)
  const descriptions = $derived<string[]>(mine && !todayCard ? (mine.descriptions ?? []).map((d) => d.text) : [])
  // EFFECTS-3 D: what the move does, in grey under the card's sentence, or on its own in the card's place (no card); never on a
  // book move (the sidecar sends none); FIX-2 B: never on a mistake, miss or blunder (the sidecar sends none there either)
  // COST-3 C (dev builds only): the good-and-bad line where a cost is found ("12. Bxf7+ checks their king, but lets them …"), on
  // a mistake, miss or blunder too; else as FIX-2 left it
  const effects = $derived(wnSays ? null : lineWithCost(mine?.effects_line && effectsLineShown(cls) ? `${label} ${mine.effects_line}.` : null, cost, SHOW_COST))
  const compared = $derived(`Compared with ${mine?.bestSan ?? 'the engine move'}`)
  // LEVEL-1 C: on his misses, players at his level and his time (null without the Maia model)
  const level = $derived(mine?.level ?? null)
  const shown = $derived(
    [`${label}${name ? ` — ${name}` : ''}`, ...(card ? [card.sentence, ...(card.grey ? [card.grey] : [])] : []), ...(effects ? [effects] : []), ...(descriptions.length ? [`${compared}: ${descriptions.join(' ')}`] : []),
     ...(level ? [level.line, ...(level.detail ? [level.detail] : []), ...(level.time ? [level.time] : [])] : [])].join(' / '),
  )
</script>

<section class="card why" aria-label="The selected move" data-testid="move-card" data-has-card={card ? '1' : '0'} data-source={card?.source ?? null}>
  <div class="top">
    <span class="mv">
      {#if name && cls}<MoveQualityIcon cls={cls as never} decorative />{/if}
      <span class="san">{label}</span>
      {#if name && cls}<span class="nm" style:color="var(--q-{cls})">{name}</span>{/if}
    </span>
    {#key ply}
      <span class="flagslot">
        <FlagThis kind="move explanation" {gameId} {ply} label={cls} {shown} context={descriptions.length ? compared : null} bind:open={flagOpen} />
      </span>
    {/key}
  </div>
  {#if guessing && card}
    <p class="grey">Guess first: play the move you would have played.</p>
    <div class="acts"><Button onclick={() => onreveal?.()}>Show the explanation</Button></div>
  {:else if card}
    <p class="say" data-testid="card-sentence">{card.sentence}</p>
    {#if card.grey}<p class="grey" data-testid="card-grey">{card.grey}</p>{/if}
    {#if effects}<p class="grey effects" data-testid="card-effects">{effects}</p>{/if}
    {#if why}
      <button type="button" class="whybtn" data-testid="card-why-toggle" aria-expanded={whyOpen} onclick={() => (whyOpen = !whyOpen)}>{whyOpen ? 'Hide why' : 'Why?'}</button>
    {/if}
    {#if why && whyOpen}
      <div class="trail" data-testid="card-why">
        {#snippet trail(w: NonNullable<typeof why>)}
          <p class="cert">{w.certainty}</p>
          <div class="grid">
            {#each w.groups as g (g.type)}
              <span class="gh grp" data-group={g.type}>{WHY_HEADINGS[g.type]}</span>
              <span class="items">
                {#each g.items as it, i (i)}
                  <span class="it">{#if it.line && card?.line}<button type="button" class="lk" onclick={() => onstep?.()}>{it.text}</button>{:else}{it.text}{/if}</span>
                {/each}
              </span>
            {/each}
          </div>
        {/snippet}
        {@render trail(why)}
      </div>
    {/if}
    {#if descriptions.length}
      <p class="cmp">{compared}</p>
      {#each descriptions as d, i (i)}<p class="grey">{d}</p>{/each}
    {/if}
    {#if level}<LevelLines {level} />{/if}
    {#if card.line || ontry || onnext}
      <div class="acts">
        {#if card.line}<button type="button" class="pri" class:on={showing} aria-pressed={showing} data-testid="card-show" onclick={() => onstep?.()}>{card.line.label}</button>{/if}
        <!-- UX-2 (22): the secondary buttons are ui/Button's; the purple one stays the card's own (Round 8, 6) at Button's metrics -->
        {#if ontry}<Button onclick={() => ontry?.()}>Try it yourself</Button>{/if}
        {#if onnext}<Button onclick={() => onnext?.()}>Next moment</Button>{/if}
      </div>
    {/if}
  {:else}
    {#if effects}<p class="grey effects alone" data-testid="card-effects">{effects}</p>{/if}
    {#if descriptions.length}
      <p class="cmp">{compared}</p>
      {#each descriptions as d, i (i)}<p class="grey">{d}</p>{/each}
    {/if}
    {#if level}<LevelLines {level} />{/if}
  {/if}
</section>

<style>
  .card {
    flex: none;
    margin: var(--space-3) var(--space-5);
    padding: 14px 16px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-panel);              /* UX-2 (22): was 10 px */
    max-height: 260px;
    overflow-y: auto;
    scrollbar-width: thin;
  }
  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-3);
    min-height: 22px;
  }
  .mv {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    white-space: nowrap;
  }
  .san {
    font-weight: 600;
  }
  .nm {
    font-weight: 600;
  }
  .flagslot {
    margin-left: auto;
    max-width: 100%;
    display: flex;
    align-items: center;
  }
  .flagslot :global(.form) {
    flex-wrap: wrap;
  }
  /* DESIGN-1b (checker round 1): the shared parts inside the card keep the size SHIP-2 left the card with */
  .flagslot :global(.btn-flag) {
    padding: 0 3px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  .flagslot :global(.form input) {
    padding: 3px 7px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  .card .acts :global(.btn.md) {
    padding: 5px 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  .say {
    margin: 10px 0 0; /* token-exempt: the sentence card stays as SHIP-2 left it */
    font-size: 15px;
    font-weight: 500;
    line-height: 1.4;
    color: var(--text);
  }
  .grey {
    margin: var(--space-2) 0 0;
    color: var(--text-2);
  }
  /* EFFECTS-3 D: on its own, in the sentence's place (a move with no card) */
  .effects.alone {
    margin-top: 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
  }
  /* EXPLAIN-2 D: "Why?", a small text button under the sentence, and its trail in the card's secondary type */
  .whybtn {
    display: block;
    margin: var(--space-2) 0 0;
    padding: 0;
    background: none;
    border: 0;
    color: var(--yours);                         /* OPEN-6 E: a text link (the token, not the hex) */
    font: var(--secondary);
    font-weight: 600;
    cursor: pointer;
    transition: color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  /* UX-1 C: a text link's hover, as the app's other links in --yours (EngineLinesPanel .more, AnalysisScreen .oplink) */
  .whybtn:hover {
    color: var(--text);
  }
  .trail {
    margin: var(--space-3) 0 0;
    padding: 8px 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    border-left: 2px solid var(--border-strong);
    color: var(--text-2);
    font: var(--secondary);
    overflow-wrap: anywhere;
    animation: d1-arrive var(--motion-standard) var(--ease);   /* DESIGN-1 C4 (DS-A: the card on the standard speed): the trail fades in, opacity only */
  }
  .cert {
    margin: 0 0 var(--space-2);
    font-style: italic;
  }
  /* one row a source type: its heading, then its items */
  .grid {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 5px 10px; /* token-exempt: the sentence card stays as SHIP-2 left it */
    align-items: start;
  }
  .items {
    display: flex;
    flex-direction: column;
    gap: 1px;
    min-width: 0;
  }
  /* an open trail lets the card grow, so its buttons stay in view */
  .card:has(.trail) {
    max-height: 380px;
  }
  /* LEVEL-1 C: the level lines too (a miss's card: sentence, level lines, buttons) */
  .card:has(:global(.level)) {
    max-height: 340px;
  }
  .card:has(.trail):has(:global(.level)) {
    max-height: 460px;
  }
  .gh {
    padding-top: 1px;
    color: var(--text-3);
    font-size: 11px;
    white-space: nowrap;
  }
  .lk {
    display: block;
    width: 100%;
    margin: 0;
    line-height: inherit;
    padding: 0;
    background: none;
    border: 0;
    color: var(--text);
    text-decoration: underline;
    text-underline-offset: 2px;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .cmp {
    margin: var(--space-3) 0 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .acts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    margin-top: var(--space-4);
  }
  /* the purple accent (DESIGN.md Round 8, 6), at ui/Button's primary metrics (UX-2 (22): was radius 7 px, weight 600, no border) */
  .pri {
    display: inline-flex;
    align-items: center;
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-4);
    font: var(--body);
    font-weight: 500;
    white-space: nowrap;
    cursor: pointer;
    background: var(--yours);                    /* OPEN-6 E: kept, by Round 8, 6 (the token, not the hex) */
    color: var(--q-ink);
    border: 1px solid var(--yours);
    transition: background-color var(--motion-fast) var(--ease);   /* DESIGN-1 C4 (DS-A) */
  }
  .pri:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  /* pressed while its line is on the board (S5, S6) */
  .pri.on {
    background: color-mix(in srgb, var(--yours) 88%, #000); /* token-exempt: a shade of a token, mixed with black */
  }
  /* UX-1 C: hovers, as ui/Button's (the primary lightens; a bordered button takes a fill one step up from the card's) */
  .pri:hover:not(.on) {
    background: color-mix(in srgb, var(--yours) 92%, #fff); /* token-exempt: a tint of a token, mixed with white */
  }
</style>
