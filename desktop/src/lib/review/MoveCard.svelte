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
  import { QUALITY, isQualityClass } from '../ui/moveQuality'
  import { planEvidence, planOf } from './cardModel'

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
    /** BOARD-2: the card's line is on the board as a variation (the button pressed) */
    showing?: boolean
    ontry?: (() => void) | null
    onnext?: (() => void) | null
    flagOpen?: boolean
  }
  let { gameId, ply, label, cls, ex, guessing = false, onreveal, onstep, showing = false, ontry = null, onnext = null, flagOpen = $bindable(false) }: Props = $props()

  const name = $derived(cls && isQualityClass(cls) ? QUALITY[cls].name : null)
  const mine = $derived(ex && ex.ply === ply ? ex : null)
  // an older sidecar (or a recorded fixture) sends no card: its first claim is the sentence, nothing drawn
  const card = $derived(
    mine?.card ?? (mine?.claims?.length ? { source: mine.claims[0].source, sentence: mine.claims[0].text as string, grey: null, marks: [], line: null, fen: '' } : null),
  )
  // POS-2 C: the engine's plan line, present only while the sidecar's POS_PLANS is on (off until the owner's read)
  const plan = $derived(planOf(card))
  const descriptions = $derived<string[]>(mine && !card ? (mine.descriptions ?? []).map((d) => d.text) : [])
  const compared = $derived(`Compared with ${mine?.bestSan ?? 'the engine move'}`)
  const shown = $derived(
    [`${label}${name ? ` — ${name}` : ''}`, ...(card ? [card.sentence, ...(card.grey ? [card.grey] : []), ...(plan ? [plan.text] : [])] : []), ...(descriptions.length ? [`${compared}: ${descriptions.join(' ')}`] : [])].join(' / '),
  )
</script>

<section class="card why" aria-label="The selected move" data-testid="move-card" data-has-card={card ? '1' : '0'}>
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
    <div class="acts"><button type="button" class="sec" onclick={() => onreveal?.()}>Show the explanation</button></div>
  {:else if card}
    <p class="say" data-testid="card-sentence">{card.sentence}</p>
    {#if card.grey}<p class="grey" data-testid="card-grey">{card.grey}</p>{/if}
    {#if plan}<p class="plan" data-testid="card-plan" title={planEvidence(plan)}>{plan.text}</p>{/if}
    {#if card.line || ontry || onnext}
      <div class="acts">
        {#if card.line}<button type="button" class="pri" class:on={showing} aria-pressed={showing} data-testid="card-show" onclick={() => onstep?.()}>{card.line.label}</button>{/if}
        {#if ontry}<button type="button" class="sec" onclick={() => ontry?.()}>Try it yourself</button>{/if}
        {#if onnext}<button type="button" class="sec" onclick={() => onnext?.()}>Next moment</button>{/if}
      </div>
    {/if}
  {:else if descriptions.length}
    <p class="cmp">{compared}</p>
    {#each descriptions as d, i (i)}<p class="grey">{d}</p>{/each}
  {/if}
</section>

<style>
  .card {
    flex: none;
    margin: 8px 16px;
    padding: 14px 16px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    max-height: 260px;
    overflow-y: auto;
    scrollbar-width: thin;
  }
  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 8px;
    min-height: 22px;
  }
  .mv {
    display: flex;
    align-items: center;
    gap: 8px;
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
  .say {
    margin: 10px 0 0;
    font-size: 15px;
    font-weight: 500;
    line-height: 1.4;
    color: var(--text);
  }
  .grey {
    margin: 6px 0 0;
    color: var(--text-2);
  }
  /* POS-2 C: the plan line, a short line under the sentence */
  .plan {
    margin: 6px 0 0;
    color: var(--text-2);
    font: var(--secondary);
  }
  .cmp {
    margin: 8px 0 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .acts {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }
  .acts button {
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
  }
  /* the purple accent (DESIGN.md Round 8, 6) */
  .pri {
    background: #8b8ff8;
    color: #0c0d0f;
    border: 0;
  }
  /* pressed while its line is on the board (S5, S6) */
  .pri.on {
    background: #7b7bf0;
  }
  .sec {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--border-strong, #2a2b30);
  }
</style>
