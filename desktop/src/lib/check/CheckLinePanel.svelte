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
    <button type="button" class="primary" onclick={() => lc.openCard()}>Check it <kbd>L</kbd></button>
    <button type="button" class="quiet" onclick={() => lc.notNow()}>Not now</button>
    <button type="button" class="quieter" onclick={() => lc.dontAsk()} data-testid="check-ask-never">Don't ask again</button>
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
          <button type="button" class="ghost" disabled={lc.mode !== 'card' || !chips.length} onclick={() => void lc.check(x.value)}>{x.label}</button>
        {/each}
      </div>
      {#if lc.error}<div class="err" role="alert">{lc.error}</div>{/if}
    {:else if lc.result}
      <div class="expected">
        <span class="hint">You expected</span>
        <span class="seg" role="list">
          {#each EXPECTS as x (x.value)}<span role="listitem" class:on={x.value === chosen}>{x.label}</span>{/each}
        </span>
      </div>
      <div class="verdict" data-testid="check-result">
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
          {#if lc.result.show}<button type="button" class="primary" onclick={() => void lc.show()}>{lc.result.show.label}</button>{/if}
          <button type="button" class="ghost" onclick={() => lc.edit()}>Edit my line</button>
          <button type="button" class="ghost" onclick={() => lc.done()}>Done</button>
        </div>
      </div>
    {/if}
  </section>
{/if}

<style>
  section {
    flex: none;
    margin: 12px 12px 0;
    border-radius: 10px;
    background: var(--surface);
    border: 1px solid #232429;
  }
  .ring {
    border-color: #4a4ea8;
    box-shadow: 0 0 0 3px var(--yours-soft);
  }
  .ask {
    padding: 10px 12px;
    display: flex;
    align-items: center;
    gap: 10px;
    border-color: #4a4ea8;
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
    padding: 14px;
  }
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }
  .hint,
  .cap {
    color: var(--text-3);
    font: var(--secondary);
  }
  .cap {
    margin-bottom: 6px;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    margin-bottom: 10px;
  }
  .num {
    color: var(--text-3);
  }
  .chip {
    padding: 3px 7px;
    border-radius: 5px;
    background: #1e1f23;
    color: var(--text);
  }
  .chip.last {
    background: var(--selected);
    box-shadow: inset 0 0 0 1px #45464e;
    color: #fff;
    font-weight: 600;
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  button:disabled {
    cursor: default;
    opacity: 0.5;
  }
  .undo {
    margin-left: auto;
    background: none;
    border: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  kbd {
    font-family: inherit;
    font-size: 11px;
    color: var(--text-3);
  }
  .primary {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--primary);
    color: var(--primary-ink);
    border: 1px solid var(--primary);
    border-radius: 6px;
    padding: 5px 10px;
    white-space: nowrap;
    font-weight: 600;
  }
  .quiet {
    background: none;
    border: 0;
    color: var(--text-3);
    white-space: nowrap;
    padding: 0 2px;
  }
  /* FIX-2 C: "Don't ask again", quieter than "Not now": the small type, the faintest grey */
  .quieter {
    background: none;
    border: 0;
    color: var(--text-3);
    opacity: 0.8;
    font: var(--secondary);
    white-space: nowrap;
    padding: 0 2px;
  }
  .yours {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--yours-soft);
    border: 1px solid #4a4ea8;
    color: var(--text);
    border-radius: 6px;
    padding: 5px 10px;
  }
  .answer {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 10px;
  }
  .answered {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 8px;
    align-items: baseline;
    margin: -4px 0 10px;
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
    padding: 7px 10px;
    border-radius: 6px;
    background: #121316;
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
    margin-bottom: 8px;
  }
  .note {
    margin-bottom: 12px;
  }
  .note .hint {
    margin-top: 4px;
  }
  .expects,
  .acts {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .ghost {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: transparent;
    border: 1px solid var(--border-control);
    color: var(--text-2);
    border-radius: 6px;
    padding: 5px 10px;
    white-space: nowrap;
  }
  .acts .ghost {
    color: var(--text);
    font-weight: 500;
  }
  /* UX-1 C: hovers, as ui/Button's (primary, ghost, quiet) */
  .primary:hover:not(:disabled) {
    background: #ffffff;
  }
  .ghost:hover:not(:disabled),
  .yours:hover:not(:disabled) {
    color: var(--text);
    background: var(--raised);
  }
  .quiet:hover,
  .quieter:hover,
  .undo:hover:not(:disabled),
  .link:hover {
    color: var(--text);
  }
  .err {
    margin-top: 8px;
    color: var(--loss);
    font: var(--secondary);
  }
  .expected {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 12px;
  }
  .seg {
    display: flex;
    gap: 2px;
    padding: 2px;
    border: 1px solid var(--border-control);
    border-radius: 7px;
  }
  .seg span {
    border-radius: 5px;
    padding: 3px 9px;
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
    padding-top: 12px;
  }
  .vt {
    font-weight: 600;
    margin-bottom: 6px;
  }
  .vt.bad {
    color: var(--loss);
  }
  .vt.good {
    color: var(--win);
  }
  .verdict p {
    margin: 0 0 6px;
    color: var(--text-2);
  }
  .verdict p.lead {
    color: var(--text);
    font-size: 15px;
    font-weight: 500;
    line-height: 1.4;
  }
  .rows {
    margin: 8px 0 12px;
  }
  .row {
    display: flex;
    gap: 8px;
    align-items: baseline;
    padding: 3px 0;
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
    padding-left: 2px;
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
