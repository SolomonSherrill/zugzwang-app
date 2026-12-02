<script lang="ts">
  /**
   * OPEN-6 C: a small still board for the Openings cards (O6Repertoire, O6Explore): the position after *moves* (UCI from the
   * start), the last move tinted, in the board theme and piece set chosen in Settings → Appearance. Not interactive.
   */
  import { Chess } from 'chess.js'
  import { appearance } from '../board/appearance.svelte'
  import { boardTheme } from '../board/boardThemes'
  import { pieceUrls } from '../board/pieceAssets'
  import type { PieceFile } from '../board/pieceSets'

  interface Props {
    moves: string[]
    /** Black at the bottom */
    flip?: boolean
    /** CSS width ("100%", "84px") */
    size?: string
    label?: string
  }
  let { moves, flip = false, size = '100%', label }: Props = $props()

  const theme = $derived(boardTheme(appearance.boardTheme))
  const urls = $derived(pieceUrls(appearance.pieceSet))
  const pos = $derived.by(() => {
    const c = new Chess()
    let last: [string, string] | null = null
    for (const u of moves) {
      try {
        c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u.length > 4 ? u[4] : undefined })
        last = [u.slice(0, 2), u.slice(2, 4)]
      } catch {
        break
      }
    }
    return { board: c.board(), last }
  })
  const squares = $derived.by(() => {
    const out: { key: string; light: boolean; last: boolean; piece: PieceFile | null }[] = []
    for (let r = 0; r < 8; r++) {
      for (let f = 0; f < 8; f++) {
        const row = flip ? 7 - r : r
        const col = flip ? 7 - f : f
        const sq = pos.board[row][col]
        const key = `${'abcdefgh'[col]}${8 - row}`
        out.push({
          key,
          light: (col + (7 - row)) % 2 === 1,
          last: !!pos.last && pos.last.includes(key),
          piece: sq ? (`${sq.color}${sq.type.toUpperCase()}` as PieceFile) : null,
        })
      }
    }
    return out
  })
</script>

<div class="mini" role="img" aria-label={label ?? 'The opening position'} style:width={size} data-testid="mini-board">
  {#each squares as s (s.key)}
    <span
      class="sq"
      style:background={s.last ? (s.light ? theme.lastMoveLight : theme.lastMoveDark) : s.light ? theme.light : theme.dark}
      >{#if s.piece && urls[s.piece]}<img src={urls[s.piece]} alt="" draggable="false" />{/if}</span
    >
  {/each}
</div>

<style>
  .mini {
    flex: none;
    display: grid;
    grid-template-columns: repeat(8, minmax(0, 1fr));
    grid-template-rows: repeat(8, minmax(0, 1fr));
    aspect-ratio: 1 / 1;
    border-radius: var(--radius-board);
    overflow: hidden;
  }
  .sq {
    display: block;
    position: relative;
    min-width: 0;
    min-height: 0;
  }
  img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }
</style>
