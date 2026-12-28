<script lang="ts">
  /**
   * Check my line (CHECK-1 B3; boards CK0bAsk, CK0cAgreed, CK1Breaks, CK2WhyNot): in the card's place, the question
   * ("Check this line?", "Check it" (L), "Not now", and FIX-2 C's quieter "Don't ask again"), the card after "Check it" (the line, Undo, "Let them answer" (R)
   * when it is their move, a typed move, the optional note, the four expectations: one click checks it), and the
   * result that replaces the card (the verdict, its sentences, a tick or cross per move, "Show …", "Edit my line",
   * "Done"). Every word of the verdict is the sidecar's (core/line_check.py); nothing here judges.
   */
  import type { LineExpect } from '../api'
  import { lineLabels, lineText } from './checkModel'
  import type { LineCheck } from './lineCheck.svelte'
  import Kbd from '../ui/Kbd.svelte'
  import Button from '../ui/Button.svelte'

  interface Props {
    lc: LineCheck
  }
  let { lc }: Props = $props()

  const EXPECTS: { value: LineExpect; label: string }[] = [
    { value: 'material', label: 'Win material' },
    { value: 'mate', label: 'Mate' },
    { value: 'better', label: 'Better position' },
    { value: 'unsure', label: 'Not sure' },
  ]
  const labels = $derived(lc.built ? lineLabels(lc.built) : [])
  /** the line as chips: the move number before White's moves and before a line's first Black move */
  const chips = $derived(
    labels.map((l, i) => {
      const m = l.match(/^(\d+)(\.\.\.|\.) (.+)$/)
      if (!m) return { num: null, san: l }
      const black = m[2] === '...'
      return { num: !black || i === 0 ? m[1] + m[2] : null, san: m[3] }
    }),
  )
  const failed = $derived(lc.result?.verdict === 'breaks' || lc.result?.verdict === 'assumes' || lc.result?.verdict === 'worse')
  const chosen = $derived(lc.result?.expect ?? null)
  /** CHECK-2 E: a move's number stays on the line of its move ("6. Nxh4" wrapped between the two: E's visual check) */
  const keepMoves = (s: string) => s.replace(/(\d+\.(?:\.\.)?) (?=[A-Za-z])/g, '$1\u00a0')
  /** CHECK-2: the move an "Unclear" verdict could not settle (its row's mark is "?") */
  const unsettled = (i: number) => lc.result?.verdict === 'unclear' && lc.result.at === i
  const sideWord = $derived(lc.built ? (lc.built.startFen.split(' ')[1] === 'b' ? 'White' : 'Black') : 'They')
</script>

{#if lc.asking && lc.built}
  <section class="ask" aria-label="Check this line?" data-testid="check-ask">
    <div class="asktext">
      <div class="t">Check this line?</div>
      <div class="line1" data-testid="check-ask-line">{lineText(lc.built)}</div>
    </div>
    <!-- UX-2 (22): ui/Button (primary, quiet; "Don't ask again" the small quiet one, (15) without its 0.8 opacity) -->
    <Button variant="primary" kbd="L" onclick={() => lc.openCard()}>Check it</Button>
    <Button variant="quiet" testid="check-ask-later" onclick={() => lc.notNow()}>Not now</Button>
    <Button variant="quiet" size="sm" testid="check-ask-never" onclick={() => lc.dontAsk()}>Don't ask again</Button>
  </section>
{:else if lc.open && lc.built}
  <section class="card" class:ring={lc.mode !== 'result'} aria-label="Check my line" data-testid="check-card">
    <div class="head">
      <span class="t">Check my line</span>
      <span class="hint">Esc to close</span>
    </div>
    {#if lc.mode === 'result'}<div class="cap">Your line</div>{/if}
    <div class="chips" data-testid="check-line">
      {#each chips as c, i (i)}
        {#if c.num}<span class="num">{c.num}</span>{/if}<span class="chip" class:last={i === chips.length - 1}>{c.san}</span>
      {/each}
      {#if !chips.length}<span class="hint">Play your line on the board, both sides' moves.</span>{/if}
      {#if lc.mode === 'card'}
        <button type="button" class="undo" disabled={!chips.length} onclick={() => lc.undo()}>Undo</button>
      {:else if lc.mode === 'result'}
        <button type="button" class="undo" onclick={() => (lc.edit(), lc.undo())}>Undo</button>
      {/if}
    </div>

    {#if lc.mode === 'card' || lc.mode === 'checking'}
      {#if lc.canAnswer || lc.answering}
        <div class="answer">
          <button type="button" class="yours" disabled={lc.answering} onclick={() => void lc.answer()} data-testid="check-answer"
            >Let them answer <Kbd keys="R" /></button
          >
          <span class="hint">{lc.answering ? 'Finding their best reply…' : 'or drag their reply'}</span>
        </div>
      {/if}
      {#if lc.answered && lc.built.moves.length === lc.answered.afterLen}
        <div class="answered" data-testid="check-answered">
          {#if lc.answered.played === 'best'}
            <span>{lc.answered.best.san} is {sideWord}'s best reply.</span>
            {#if lc.answered.maia && lc.answered.maia.uci !== lc.answered.best.uci}
              <button type="button" class="link" onclick={() => void lc.playMaia()} data-testid="check-maia"
                >Most players at their level play {lc.answered.maia.san} ({Math.round(lc.answered.maia.p * 100)}%)</button
              >
            {:else if lc.answered.maia}
              <span class="hint">Most players at their level play it too ({Math.round(lc.answered.maia.p * 100)}%).</span>
            {/if}
          {:else if lc.answered.maia}
            <span>{lc.answered.maia.san}: what most players at their level play ({Math.round(lc.answered.maia.p * 100)}%). Their best was {lc.answered.best.san}.</span>
          {/if}
        </div>
      {/if}
      <form class="typed" onsubmit={(e) => { e.preventDefault(); void lc.playTyped() }}>
        <input type="text" aria-label="Type a move" placeholder="Type a move (Nf3 or g1f3)" bind:value={lc.typed} disabled={lc.mode !== 'card'} data-testid="check-typed" />
      </form>
      {#if lc.typedError}<div class="err" role="alert" data-testid="check-typed-error">{lc.typedError}</div>{/if}
      <div class="note">
        <textarea rows="1" aria-label="What were you thinking? Optional" placeholder="What were you thinking? (optional)" bind:value={lc.note} disabled={lc.mode !== 'card'} data-testid="check-note"></textarea>
        <div class="hint">Kept on this computer.</div>
      </div>
      <div class="cap">{lc.mode === 'checking' ? 'Checking your line…' : 'What did you expect? One click checks it.'}</div>
      <div class="expects">
        {#each EXPECTS as x (x.value)}
          <Button disabled={lc.mode !== 'card' || !chips.length} onclick={() => void lc.check(x.value)}>{x.label}</Button>
        {/each}
      </div>
      {#if lc.error}<div class="err" role="alert">{lc.error}</div>{/if}
    {:else if lc.result}
      <!-- DESIGN-1 C4 (DS-D): the result fades in as it replaces "Checking your line…" -->
      <div class="expected arrive">
        <span class="hint">You expected</span>
        <span class="seg" role="list">
          {#each EXPECTS as x (x.value)}<span role="listitem" class:on={x.value === chosen}>{x.label}</span>{/each}
        </span>
      </div>
      <div class="verdict arrive" data-testid="check-result">
        <div class="vt" class:bad={failed} class:good={lc.result.verdict === 'holds' || lc.result.verdict === 'about'}>{lc.result.title}</div>
        {#each lc.result.sentences ?? [] as s, i (i)}
          <p class:lead={i === 0}>{keepMoves(s)}</p>
        {/each}
        <div class="rows">
          {#each lc.result.rows ?? [] as r (r.index)}
            <div class="row">
              <span class="mk" role="img" class:ok={r.ok === true} class:no={r.ok === false} class:unsettled={unsettled(r.index)} aria-label={r.ok === true ? 'holds' : r.ok === false ? 'fails' : unsettled(r.index) ? 'unclear' : 'not judged'}
                >{r.ok === true ? '✓' : r.ok === false ? '✗' : unsettled(r.index) ? '?' : '–'}</span
              >
              <span class="mv">{r.label}</span>
              <span class="why">{keepMoves(r.reason)}</span>
            </div>
          {/each}
        </div>
        <div class="acts">
          {#if lc.result.show}<Button variant="primary" onclick={() => void lc.show()}>{lc.result.show.label}</Button>{/if}
          <Button onclick={() => lc.edit()}>Edit my line</Button>
          <Button onclick={() => lc.done()}>Done</Button>
        </div>
      </div>
    {/if}
  </section>
{/if}

<style>
  section {
    flex: none;
    margin: var(--space-4) var(--space-4) 0;
    border-radius: var(--radius-panel);              /* UX-2 (22): was 10 px */
    background: var(--surface);
    border: 1px solid var(--border);                 /* UX-2 (22): was #232429 */
  }
  .ring {
    border-color: var(--yours-border);
    box-shadow: 0 0 0 3px var(--yours-soft);
  }
  .ask {
    padding: var(--space-3) var(--space-4);
    display: flex;
    align-items: center;
    gap: var(--space-3);
    border-color: var(--yours-border);
    box-shadow: 0 0 0 3px var(--yours-soft);
  }
  .asktext {
    flex: 1;
    min-width: 0;
  }
  .t {
    font-weight: 600;
  }
  .line1 {
    color: var(--text-2);
    font: var(--secondary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .card {
    padding: var(--space-4);
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--space-3);
  }
  .hint,
  .cap {
    color: var(--text-3);
    font: var(--secondary);
  }
  .cap {
    margin-bottom: var(--space-2);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    align-items: center;
    margin-bottom: var(--space-3);
  }
  .num {
    color: var(--text-3);
  }
  .chip {
    padding: var(--space-1) var(--space-2);
    border-radius: var(--radius-control);            /* UX-2 (22): was 5 px */
    background: var(--raised);                       /* was #1e1f23 */
    color: var(--text);
  }
  .chip.last {
    background: var(--selected);
    box-shadow: inset 0 0 0 1px var(--border-strong);   /* was #45464e */
    color: var(--text);                              /* was #fff */
    font-weight: 600;
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  button:disabled {
    /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
    cursor: default;
    color: var(--disabled-control);
    border-color: var(--border);
  }
  input:disabled,
  textarea:disabled {
    color: var(--disabled-control);
  }
  .undo {
    margin-left: auto;
    background: none;
    border: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  /* FIX-2 C: "Don't ask again" stays quieter than "Not now" by its smaller type (ui/Button's sm); UX-2 (15): no longer at
     0.8 opacity (3.6:1, now --text-3's 4.9:1 on --surface) */
  .yours {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    background: var(--yours-soft);
    border: 1px solid var(--yours-border);
    color: var(--text);
    border-radius: var(--radius-control);
    padding: var(--space-1) var(--space-3);
  }
  .answer {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin-bottom: var(--space-3);
  }
  .answered {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
    align-items: baseline;
    margin: calc(-1 * var(--space-1)) 0 var(--space-3);
    color: var(--text-2);
    font: var(--secondary);
  }
  .link {
    background: none;
    border: 0;
    padding: 0;
    color: var(--yours);
    font: var(--secondary);
    text-align: left;
  }
  .typed input,
  .note textarea {
    box-sizing: border-box;
    width: 100%;
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
    background: var(--bg);                           /* UX-2 (22): was #121316 */
    border: 1px solid var(--border-control);
    color: var(--text);
    font: var(--body);
    resize: none;
  }
  /* UX-1 C: the focus ring of every control (design system, Accessibility) */
  .typed input:focus-visible,
  .note textarea:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .typed {
    margin-bottom: var(--space-3);
  }
  .note {
    margin-bottom: var(--space-4);
  }
  .note .hint {
    margin-top: var(--space-1);
  }
  .expects,
  .acts {
    display: flex;
    gap: var(--space-2);
    flex-wrap: wrap;
  }
  /* DESIGN-1 C4 (DS-A): the hovers below on the fast speed */
  .yours,
  .undo,
  .link {
    transition: background-color var(--motion-fast) var(--ease), color var(--motion-fast) var(--ease);
  }
  /* UX-1 C: hovers, as ui/Button's */
  .yours:hover:not(:disabled) {
    color: var(--text);
    background: var(--raised);
  }
  .undo:hover:not(:disabled),
  .link:hover {
    color: var(--text);
  }
  .err {
    margin-top: var(--space-3);
    color: var(--loss);
    font: var(--secondary);
  }
  .expected {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    margin-bottom: var(--space-4);
  }
  .seg {
    display: flex;
    gap: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    padding: 2px; /* token-exempt: the track of a segmented control: 2 px between its 6 px corner and the segment's 4 px one */
    border: 1px solid var(--border-control);
    border-radius: var(--radius-control);            /* UX-2 (22): was 7 px; as ui/SegmentedControl, 6 outside, 4 inside */
  }
  .seg span {
    border-radius: var(--radius-board);
    padding: var(--space-1) var(--space-3);
    font-size: 12px;
    color: var(--text-2);
    white-space: nowrap;
  }
  .seg span.on {
    background: var(--selected);
    color: var(--text);
    font-weight: 500;
  }
  .verdict {
    border-top: 1px solid var(--border);
    padding-top: var(--space-4);
  }
  .vt {
    font-weight: 600;
    margin-bottom: var(--space-2);
  }
  .vt.bad {
    color: var(--loss);
  }
  .vt.good {
    color: var(--win);
  }
  .verdict p {
    margin: 0 0 var(--space-2);
    color: var(--text-2);
  }
  .verdict p.lead {
    color: var(--text);
    font-size: 15px;
    font-weight: 500;
    line-height: 1.4;
  }
  .rows {
    margin: var(--space-3) 0 var(--space-4);
  }
  .row {
    display: flex;
    gap: var(--space-3);
    align-items: baseline;
    padding: var(--space-1) 0;
  }
  .mk {
    width: 16px;
    flex: none;
    font-weight: 700;
    color: var(--text-3);
  }
  .mk.ok {
    color: var(--win);
  }
  .mk.no {
    color: var(--loss);
  }
  /* CHECK-2: the move an "Unclear" verdict could not settle */
  .mk.unsettled {
    color: var(--text);
    /* on the ticks' centre: the "?" is about 5 px narrower than ✓ and ✗ (E's visual check: 2 to 3 px left) */
    padding-left: var(--space-1);
  }
  .mv {
    font-weight: 600;
    flex: none;
    min-width: 82px;
  }
  .why {
    color: var(--text-2);
  }
</style>
