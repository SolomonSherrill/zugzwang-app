<script lang="ts">
  /**
   * The move list (DESIGN.md "Review: moves", ruling 4): number, White's and Black's moves
   * with their icons and evals. Variations (exploring, UI-BUILD-3 C) sit under the move they
   * leave from, indented and in secondary text, a deeper line further in; each move is a
   * button. Shared by the Moves tab and Analyse a position.
   */
  import MoveQualityIcon from '../ui/MoveQualityIcon.svelte'
  import type { NodeId } from '../variations'
  import type { VarLine } from './explore'
  import { lineTokens, type MoveRow } from './reviewModel'

  interface Props {
    rows: MoveRow[]
    /** the main-line ply selected (the position after it is on the board), or null */
    selectedPly: number | null
    /** variations by the main-line position they leave from */
    lines: Map<number, VarLine[]>
    selectedNode: NodeId | null
    /** absolute ply index of ply 0, for numbering (1 when Black moves first) */
    base: number
    onjump: (position: number) => void
    onnode: (id: NodeId) => void
    /** C5 (R9Clocks): in Time, a thin bar under each move, its share of the game's longest think */
    bars?: Map<number, number> | null
    /** ANALYSIS-1 ruling 7: per move (`m<ply>` / `n<node id>`), the user's glyph and comment (plain text after the move) */
    annot?: ((key: string) => MoveAnnot | null) | null
    /** ANALYSIS-1 ruling 7: right-click a move to annotate it; UX-2 (18): or Shift+F10 / Shift+Enter (the context-menu key
     *  too) on a focused move. `at`: the pointer, or the move's bottom-left corner from the keyboard (`keyboard` true) */
    oncontext?: ((key: string, at: { x: number; y: number; keyboard: boolean }) => void) | null
    /** ANALYSIS-2 C: a variation move's label (Review's dragged moves, Analysis's), drawn with Review's icon left of it */
    nodeCls?: ((id: NodeId) => string | null) | null
    /** ANALYSIS-1 gap 3: a variation move's eval, once its position is searched (Analysis) */
    nodeEval?: ((id: NodeId) => string) | null
  }
  interface MoveAnnot {
    glyph?: string | null
    glyphCls?: string | null
    comment?: string
  }
  let { rows, selectedPly, lines, selectedNode, base, onjump, onnode, bars = null, annot = null, oncontext = null, nodeCls = null, nodeEval = null }: Props = $props()
  function ctx(key: string, e: MouseEvent) {
    if (!oncontext) return
    e.preventDefault()
    oncontext(key, { x: e.clientX, y: e.clientY, keyboard: false })
  }
  /** UX-2 (18): the keyboard's way in (a Mac keyboard has no context-menu key, and WebKit fires no contextmenu from one) */
  function ctxKey(key: string, e: KeyboardEvent) {
    if (!oncontext) return
    const open = (e.shiftKey && (e.key === 'F10' || e.key === 'Enter')) || e.key === 'ContextMenu'
    if (!open || e.metaKey || e.ctrlKey || e.altKey) return
    e.preventDefault()                  // no click (Enter) and no window shortcut
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
    oncontext(key, { x: r.left, y: r.bottom + 4, keyboard: true })
  }
  /** comments on a row's two moves, shown under it */
  function rowComments(r: MoveRow): { san: string; text: string }[] {
    if (!annot) return []
    const out: { san: string; text: string }[] = []
    for (const c of [r.white, r.black]) {
      const a = c ? annot(`m${c.ply}`) : null
      if (c && a?.comment) out.push({ san: c.san, text: a.comment })
    }
    return out
  }

  /** Which variation blocks follow which row: a block leaving position r sits under the row
   *  holding ply r − 1 (before the first row for r = 0, after the last past the end). */
  const blocks = $derived.by(() => {
    const before: VarLine[] = []
    const after = new Map<number, VarLine[]>()
    const last = rows.length - 1
    for (const [root, ls] of [...lines.entries()].sort((a, b) => a[0] - b[0])) {
      if (root === 0 || rows.length === 0) {
        before.push(...ls)
        continue
      }
      let at = rows.findIndex((r) => r.white?.ply === root - 1 || r.black?.ply === root - 1)
      if (at < 0) at = last
      after.set(at, [...(after.get(at) ?? []), ...ls])
    }
    return { before, after }
  })

  /** A variation line's tokens: move numbers, and each move with its node. */
  function tokens(l: VarLine) {
    let i = -1
    return lineTokens(base + l.firstPly, l.nodes.map((n) => n.san), true).map((t) =>
      t.san ? { san: t.san, node: l.nodes[++i] } : { num: t.num! },
    )
  }
</script>

{#snippet variation(ls: VarLine[])}
  <div role="row" class="vrow">
    <div role="gridcell" class="vcell">
      {#each ls as l, li (li)}
        <div class="vline" style:padding-left="calc({l.depth} * var(--space-4))">
          {#each tokens(l) as t, i (i)}
            {#if 'node' in t && t.node}
              {@const a = annot ? annot(`n${t.node.id}`) : null}
              {@const vc = nodeCls ? nodeCls(t.node.id) : null}
              <button
                type="button"
                class="vmove"
                data-node={t.node.id}
                aria-current={t.node.id === selectedNode ? 'true' : undefined}
                oncontextmenu={(e) => ctx(`n${t.node!.id}`, e)}
                onkeydown={(e) => ctxKey(`n${t.node!.id}`, e)}
                onclick={() => onnode(t.node!.id)}>{#if vc}<span class="vicon" data-cls={vc}><MoveQualityIcon cls={vc} /></span>{/if}<span class="vsan">{t.san}</span>{#if a?.glyph}<span class="glyph" style:color="var(--q-{a.glyphCls})" title="Your annotation">{a.glyph}</span>{/if}</button
              >{#if nodeEval && nodeEval(t.node.id)}<span class="vev" data-node-eval={t.node.id}>{nodeEval(t.node.id)}</span>{/if}{#if a?.comment}<span class="vcomment">{a.comment}</span>{/if}
            {:else}
              <span class="vnum">{t.num}</span>
            {/if}
          {/each}
        </div>
      {/each}
    </div>
  </div>
{/snippet}

<div role="grid" aria-label="Moves">
  {#if blocks.before.length}{@render variation(blocks.before)}{/if}
  {#each rows as r, ri (r.number)}
    <div role="row" class="mrow">
      <span role="rowheader" class="num">{r.number}.</span>
      {#each [r.white, r.black] as c, j (j)}
        {#if c}
          <button
            type="button"
            role="gridcell"
            class="cell"
            data-ply={c.ply}
            aria-selected={c.ply === selectedPly}
            oncontextmenu={(e) => ctx(`m${c.ply}`, e)}
            onkeydown={(e) => ctxKey(`m${c.ply}`, e)}
            onclick={() => onjump(c.ply + 1)}
          >
            {#if c.cls}<MoveQualityIcon cls={c.cls} />{/if}
            <span class="san">{c.san}</span>
            {#if annot}
              {@const a = annot(`m${c.ply}`)}
              {#if a?.glyph}<span class="glyph" style:color="var(--q-{a.glyphCls})" title="Your annotation">{a.glyph}</span>{/if}
            {/if}
            {#if c.eval}<span class="cev">{c.eval}</span>{/if}
            {#if bars}<span class="tbar" class:icon={!!c.cls} aria-hidden="true"><span style:width="{Math.round((bars.get(c.ply) ?? 0) * 100)}%"></span></span>{/if}
          </button>
        {:else}
          <span role="gridcell" class="cell empty">{j === 0 ? '…' : ''}</span>
        {/if}
      {/each}
    </div>
    {#each rowComments(r) as cm, ci (ci)}
      <div role="row" class="crow"><div role="gridcell" class="comment"><span class="csan">{cm.san}</span> {cm.text}</div></div>
    {/each}
    {#if blocks.after.has(ri)}{@render variation(blocks.after.get(ri)!)}{/if}
  {/each}
</div>

<style>
  .glyph {
    font-weight: 700;
    margin-left: var(--space-1);
  }
  .cell .glyph {
    margin-left: -6px;
  }
  .crow {
    margin: 0 0 4px 34px;
  }
  .comment {
    padding: var(--space-1) var(--space-3);
    border-left: 2px solid var(--border-control);
    color: var(--text-2);
    font-style: italic;
    overflow-wrap: anywhere;
  }
  .csan {
    font-style: normal;
    color: var(--text-3);
  }
  /* a variation move's comment on its own line under it (A1Explore) */
  .vcomment {
    flex-basis: 100%;
    font-style: italic;
    color: var(--text-2);
    line-height: 19px;
    margin: 0 0 var(--space-1);
  }
  .mrow {
    display: grid;
    grid-template-columns: 34px minmax(0, 1fr) minmax(0, 1fr);
    align-items: center;
    gap: var(--space-1);
    min-height: 30px;
  }
  .num {
    color: var(--text-3);
    padding-left: var(--space-3);
  }
  /* R9Clocks: under the move's text (past its icon), neutral grey, white on the selected move */
  .tbar {
    position: absolute;
    left: 8px;
    right: 8px;
    bottom: 4px;
    height: 2px;
    border-radius: var(--radius-round);
    background: transparent;
    pointer-events: none;
  }
  .tbar.icon {
    left: 32px;
  }
  .tbar span {
    display: block;
    height: 100%;
    border-radius: var(--radius-round);
    background: var(--track);
  }
  .cell[aria-selected='true'] .tbar span {
    background: var(--text);                         /* UX-2 (22): was #e8e8ea */
  }
  .cell {
    position: relative;
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-1) var(--space-3);
    border-radius: var(--radius-control);
    background: transparent;
    border: 0;
    color: var(--text);
    font: var(--body);
    text-align: left;
    cursor: pointer;
    min-width: 0;
  }
  .cell:hover {
    background: var(--surface);
  }
  .cell[aria-selected='true'] {
    background: var(--selected);
    box-shadow: inset 0 0 0 1px var(--border-strong);
    font-weight: 500;
  }
  .cell:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
  .cell.empty {
    cursor: default;
    color: var(--text-3);
  }
  .cev {
    margin-left: auto;
    color: var(--text-3);
    font: var(--secondary);
  }
  .cell[aria-selected='true'] .cev {
    color: var(--text-2);
  }
  .vrow {
    margin: var(--space-1) 0 var(--space-1) 38px;
    padding: var(--space-1) 0 var(--space-1) var(--space-3);
    border-left: 1px solid var(--border-control);
  }
  .vline {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0 var(--space-1);
    line-height: 24px;
  }
  .vnum {
    color: var(--text-3);
    font: var(--secondary);
    line-height: 24px;
  }
  .vmove {
    padding: 0 var(--space-1);
    background: transparent;
    border: 0;
    border-radius: var(--radius-control);
    color: var(--text-2);
    font: var(--body);
    line-height: 24px;
    cursor: pointer;
  }
  .vev {
    color: var(--text-3);
    font: var(--secondary);
    font-variant-numeric: tabular-nums;
    margin-right: var(--space-1);
  }
  .vicon {
    display: inline-flex;
    vertical-align: -2px;
    margin-right: var(--space-1);
  }
  .vmove:hover {
    background: var(--surface);
    color: var(--text);
  }
  .vmove[aria-current='true'] {
    background: var(--selected);
    box-shadow: inset 0 0 0 1px var(--border-strong);
    color: var(--text);
    font-weight: 500;
  }
  .vmove:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
</style>
