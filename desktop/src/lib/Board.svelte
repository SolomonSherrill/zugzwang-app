<script lang="ts">
  import { onDestroy, onMount } from 'svelte'
  import { Chessground } from 'chessground'
  import type { Api } from 'chessground/api'
  import type { Config } from 'chessground/config'
  import type { Key } from 'chessground/types'
  import MoveQualityIcon from './ui/MoveQualityIcon.svelte'
  import { boardTheme, boardThemeVars, lastMoveClasses, type BoardThemeId } from './board/boardThemes'
  import { appearance } from './board/appearance.svelte'
  import type { PieceSetId } from './board/pieceSets'
  import { pieceVars } from './board/pieceAssets'
  import { choose, openPicker, pickerKey, pickerSquares, staleAfter, type PickerState, type PromotionPiece } from './board/promotion'
  import {
    ARROW_OPACITY,
    MARK_HEX,
    STROKE,
    arrowGeometry,
    markVars,
    dashedShaft,
    headPoints,
    isDrawPress,
    isMac,
    shaftPath,
    squareAt,
    squareClasses,
    toggleMark,
    userMarkColor,
    type Mark,
    type MarkColor,
  } from './board/marks'
  import { gameEndView, type GameOver } from './board/gameEnd'
  import { aPress } from './board/aKey.svelte'
  import { applyQueued, premoveDests, premoveLegal, type Queued } from './board/premove'
  import { prefs, reducedMotion } from './prefs.svelte'
  import { animationMs as animMs } from './prefsModel'

  interface Props {
    fen: string
    lastMove: [Key, Key] | null
    turnColor: 'white' | 'black'
    movableColor: 'white' | 'black' | null
    dests: Map<Key, Key[]>
    check: boolean
    orientation: 'white' | 'black'
    premovable?: boolean
    /** the app's own marks: arrows and highlighted squares (BOARD-1 B2; board/marks.ts) */
    marks?: Mark[]
    /** Review (B5): the last move's squares in its label's colour; null keeps the neutral tint */
    lastMoveTint?: string | null
    /** a finished game (B6): badges on both kings' squares, the losing king tipped over at mate and resignation */
    gameOver?: GameOver | null
    /** the user's own arrows and squares (B1); off where the screen has no use for them (a preview) */
    drawable?: boolean
    /** a queued premove could not be played on the opponent's move and was cancelled (B4) */
    onpremovecancel?: () => void
    /** classification badge anchored to a square's top-right corner */
    badge?: { square: Key; cls: string } | null
    /** a fixed animation; otherwise the user's setting (B3) */
    animationMs?: number
    /** a fixed theme (the Appearance preview); otherwise the user's choice */
    theme?: BoardThemeId
    /** a fixed piece set (a preview); otherwise the user's choice (ruling 20) */
    pieces?: PieceSetId
    /** corner coordinates; off for small boards */
    coordinates?: boolean
    /** a move made on the board. A pawn reaching the last rank first opens the promotion
     *  picker (UI-BUILD-4 D): the move arrives only once a piece is chosen, with it as
     *  `promotion`; Esc or a click outside cancels and nothing arrives (the pawn goes back). */
    onmove?: (orig: Key, dest: Key, promotion?: PromotionPiece) => void
  }
  let {
    fen,
    lastMove,
    turnColor,
    movableColor,
    dests,
    check,
    orientation,
    premovable = false,
    marks = [],
    lastMoveTint = null,
    gameOver = null,
    drawable = true,
    onpremovecancel,
    badge = null,
    animationMs,
    theme,
    pieces,
    coordinates = true,
    onmove,
  }: Props = $props()

  // ── the marks layer (B1, B2): the app's marks and the user's, one geometry ───────────────────────────────
  let userMarks = $state<Mark[]>([])
  let drawing = $state<{ from: Key; to: Key; color: MarkColor; square: MarkColor } | null>(null)
  const mac = isMac()
  const allMarks = $derived.by<Mark[]>(() => {
    const out: Mark[] = [...marks, ...userMarks]
    if (drawing && drawing.to !== drawing.from) out.push({ kind: 'arrow', from: drawing.from, to: drawing.to, color: drawing.color })
    return out
  })
  // user: one of his own arrows (drawn, or being drawn): it shows under his hand, with no fade (DESIGN-1 checker round 3)
  const arrows = $derived(
    allMarks.flatMap((m, i) => (m.kind === 'arrow' && m.from !== m.to ? [{ m, g: arrowGeometry(m.from, m.to, orientation, !!m.short), user: i >= marks.length }] : [])),
  )
  // DESIGN-1 (DS-D, checker round 2): an arrow keeps its element while it stays, so the app's arrows fade in once: keyed by their
  // squares and colour (a repeat counted), not their place in the list; the one being drawn is 'drawing' whatever square it points at
  const arrowKeys = $derived.by(() => {
    const n: Record<string, number> = {}
    return arrows.map((a, i) => {
      if (drawing && i === arrows.length - 1 && a.m.from === drawing.from && a.m.to === drawing.to) return 'drawing'
      const k = a.m.from + a.m.to + a.m.color
      n[k] = (n[k] ?? 0) + 1
      return k + '#' + n[k]
    })
  })
  // a move clears the user's marks (B1)
  let marksFen: string | null = null
  $effect(() => {
    const f = fen
    if (marksFen !== null && f !== marksFen) {
      userMarks = []
      drawing = null
    }
    marksFen = f
  })
  const canDraw = $derived(drawable && prefs.drawing)

  function boardBox(): DOMRect | null {
    return el?.querySelector('cg-board')?.getBoundingClientRect() ?? null
  }
  function onPress(e: MouseEvent) {
    // FIX-1 G1: the main button with A held draws as the right button does; any press on the board while A is held (the
    // right button's too) makes A a drawing key, so its release does not toggle the best-move arrow (checker G, round 1)
    const aHeld = aPress()
    const draws = isDrawPress(e, mac) || (e.button === 0 && aHeld)
    // a right-click clears the premove queue (as on Chess.com), and draws nothing
    if (draws && queue.length) {
      e.preventDefault()
      e.stopPropagation()
      queue = []
      sync()
      return
    }
    if (!draws) {
      // a left-click anywhere on the board clears the user's marks, then goes on to chessground
      if (e.button === 0 && userMarks.length) userMarks = []
      return
    }
    e.preventDefault()
    e.stopPropagation()
    if (!canDraw) return
    const box = boardBox()
    if (!box) return
    const sq = squareAt(e.clientX, e.clientY, box, orientation)
    if (!sq) return
    drawing = { from: sq, to: sq, color: userMarkColor('arrow', e, mac), square: userMarkColor('square', e, mac) }
    const move = (ev: MouseEvent) => {
      const b = boardBox()
      const to = b ? squareAt(ev.clientX, ev.clientY, b, orientation) : null
      if (drawing && to) drawing = { ...drawing, to }
    }
    const up = () => {
      window.removeEventListener('mousemove', move, true)
      window.removeEventListener('mouseup', up, true)
      const d = drawing
      drawing = null
      if (!d) return
      userMarks = toggleMark(userMarks, d.to === d.from ? { kind: 'square', sq: d.from, color: d.square } : { kind: 'arrow', from: d.from, to: d.to, color: d.color })
    }
    window.addEventListener('mousemove', move, true)
    window.addEventListener('mouseup', up, true)
  }
  /** For tests and the harness: the user's marks now. */
  export function userMarksNow(): Mark[] {
    return userMarks
  }

  // the layer's box follows chessground's container, which rounds its size to whole pixels per square
  let ovl = $state<{ left: number; top: number; size: number } | null>(null)
  function measure() {
    const c = el?.querySelector('cg-container') as HTMLElement | null
    const w = wrapEl
    if (!c || !w) return
    const a = c.getBoundingClientRect()
    const b = w.getBoundingClientRect()
    ovl = { left: a.left - b.left, top: a.top - b.top, size: a.width }
  }

  // game end (B6)
  const end = $derived(gameEndView(gameOver, fen, prefs.gameEnd, reducedMotion()))
  const pct = (sq: Key) => {
    const f = sq.charCodeAt(0) - 97
    const r = sq.charCodeAt(1) - 49
    const col = orientation === 'white' ? f : 7 - f
    const row = orientation === 'white' ? 7 - r : r
    return { left: col * 12.5, top: row * 12.5 }
  }
  const tintClasses = $derived.by(() => {
    if (!lastMoveTint || !lastMove) return lastMoveClasses(lastMove)
    return new Map(lastMove.map((k) => [k, 'lq lq-' + lastMoveTint] as [Key, string]))
  })
  const coordsMode = $derived(!coordinates || prefs.coordinates === 'off' ? 'off' : prefs.coordinates)
  const duration = $derived(animationMs ?? animMs(prefs.animation, reducedMotion()))

  const badgePos = $derived.by(() => {
    if (!badge) return null
    const fileIdx = badge.square.charCodeAt(0) - 97
    const rankIdx = badge.square.charCodeAt(1) - 49
    const col = orientation === 'white' ? fileIdx : 7 - fileIdx
    const rowTop = orientation === 'white' ? 7 - rankIdx : rankIdx
    return {
      // a 20px icon over the destination square's top-right corner, kept inside the board
      left: col === 7 ? 'calc(100% - 22px)' : `calc(${(col + 1) * 12.5}% - 13px)`,
      top: rowTop === 0 ? '2px' : `calc(${rowTop * 12.5}% - 7px)`,
    }
  })

  // ── the promotion picker (DESIGN.md fifth rulings, 3; board/promotion.ts) ──────────────
  let picker = $state<PickerState>(null)
  const choices = $derived(picker ? pickerSquares(picker.dest, orientation) : [])
  let pickerEl: HTMLElement | undefined = $state()

  // ── premoves (B4; several queued, as on Chess.com: owner 2026-11-29, FIXPLAN BOARD-1-PREMOVES) ──────────────
  // While it is the opponent's turn the user's moves join a queue; the board shows them played ahead (their squares
  // marked); on the opponent's move the screen calls playPremove(), which plays the first if it is still legal and
  // otherwise cancels them all. A right-click on the board clears the queue.
  let queue = $state<Queued[]>([])
  /** the move playPremove() just sent, shown until the position the screen gives includes it */
  let inflight = $state<{ q: Queued; fen: string } | null>(null)
  const premoving = $derived(premovable && prefs.premoves && !!movableColor && turnColor !== movableColor)
  $effect(() => {
    if (!premovable || !prefs.premoves || !movableColor) {
      queue = []
      inflight = null
    }
  })
  $effect(() => {
    if (inflight && fen !== inflight.fen) inflight = null
  })
  const ahead = $derived(inflight && fen === inflight.fen ? [inflight.q, ...queue] : queue)
  const shownFen = $derived(ahead.length && movableColor ? applyQueued(fen, ahead, movableColor) : fen)
  const premoveSquares = $derived(new Map(ahead.flatMap((q) => [[q.orig, 'current-premove'], [q.dest, 'current-premove']] as [Key, string][])))

  function boardMove(orig: Key, dest: Key, premove = false) {
    const open = openPicker(premove ? shownFen : fen, orig, dest)
    const send = (o: Key, d: Key, p?: PromotionPiece) => {
      if (premove) queue = [...queue, { orig: o, dest: d, promo: p }]
      else onmove?.(o, d, p)
    }
    if (!open) {
      send(orig, dest)
      return
    }
    // B3: always a queen, a queen when premoving, or ask (the picker)
    if (prefs.promotion === 'queen' || (premove && prefs.promotion === 'premove')) {
      send(orig, dest, 'q')
      return
    }
    pickerPremove = premove
    picker = open
  }
  let pickerPremove = false
  function finish(piece: PromotionPiece | 'cancel') {
    const p = picker
    if (!p) return
    picker = null
    const out = choose(p, piece)
    if (out.kind === 'move') {
      if (pickerPremove) queue = [...queue, { orig: out.orig, dest: out.dest, promo: out.piece }]
      else onmove?.(out.orig, out.dest, out.piece)
    } else sync() // the pawn goes back; nothing is sent
  }
  // While open, Q / R / B / N / Esc are the picker's alone: taken in the capture phase at the
  // window, before any screen's own key handler (svelte:window onkeydown) can act on them.
  $effect(() => {
    if (!picker) return
    const onKey = (e: KeyboardEvent) => {
      const k = pickerKey(e)
      if (k === null) return
      e.preventDefault()
      e.stopImmediatePropagation()
      finish(k)
    }
    // A press anywhere but on a choice cancels, like Esc. On the dimmed board it is swallowed
    // (no piece is picked up under it); elsewhere the click goes on to what it hit.
    const onDown = (e: PointerEvent) => {
      const t = e.target as Element | null
      if (t?.closest?.('.promo-choice') && pickerEl?.contains(t)) return
      if (pickerEl?.contains(t)) e.preventDefault()
      finish('cancel')
    }
    window.addEventListener('keydown', onKey, true)
    window.addEventListener('pointerdown', onDown, true)
    pickerEl?.querySelector<HTMLElement>('.promo-choice')?.focus({ preventScroll: true })
    return () => {
      window.removeEventListener('keydown', onKey, true)
      window.removeEventListener('pointerdown', onDown, true)
    }
  })
  // The position under the picker changed, or the board stopped taking moves (a game ended on
  // the clock, the screen moved on): the picker closes as a cancel.
  $effect(() => {
    if (staleAfter(picker, fen, movableColor !== null)) {
      picker = null
      sync()
    }
  })

  let el: HTMLElement
  let api: Api | null = null
  // last fen pushed to chessground — lets the reactive effect skip the fen when
  // only interaction state changed, so a just-dropped piece is never reset to
  // its origin (which replayed a slide animation after drag-and-drop)
  let sentFen: string | null = null

  // EXPLAIN-5 F (owner, 2026-12-01: "when you check in play with stockfish it puts the red thing around your king"):
  // chessground reads `check: true` as "its turnColor is in check", and while premoves are possible its turnColor is the
  // user's (so the user can queue them), so a check the user gave marked the user's own king. The colour really in check
  // is the side to move of the position given (`fen`), passed by name, never `true`, on every screen.
  const checkColor = $derived<'white' | 'black' | false>(check ? (fen.split(' ')[1] === 'b' ? 'black' : 'white') : false)

  // DESIGN-1 (DS-D): the last-move tint fades in. Web Animations on the squares chessground drew (two frames on: chessground redraws
  // in a frame of its own), never awaited, so a step never waits on it; none under reduced motion. The token's own values.
  let lmKey = ''
  $effect(() => {
    const k = lastMove ? lastMove.join('') : ''
    if (k === lmKey) return
    lmKey = k
    if (!k || reducedMotion() || !el) return
    const root = getComputedStyle(document.documentElement)
    const duration = parseFloat(root.getPropertyValue('--motion-fast')) || 0
    const easing = root.getPropertyValue('--ease').trim() || 'ease'
    const board = el
    requestAnimationFrame(() => requestAnimationFrame(() => {
      for (const sq of board.querySelectorAll<HTMLElement>('square.lm-light, square.lm-dark, square.lq')) sq.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration, easing })
    }))
  })

  function config(): Config {
    return {
      fen: shownFen,
      orientation,
      turnColor: premoving && movableColor ? movableColor : turnColor,
      lastMove: lastMove ?? undefined,
      check: checkColor,
      // The last move is tinted per square colour (boardThemes.lastMoveClasses), so
      // chessground's own single-colour highlight is off.
      highlight: { lastMove: false, check: true, custom: squareClasses(mergeClasses(tintClasses, premoveSquares), allMarks) },
      coordinates: coordsMode !== 'off',
      animation: { enabled: duration > 0, duration },
      movable: {
        free: false,
        color: movableColor ?? undefined,
        dests: premoving && movableColor ? premoveDests(shownFen, movableColor) : dests,
        showDests: prefs.legalMoves,
        events: {
          after: (orig, dest) => {
            // already taken in the input's own task (BOARD-2 C1, below)
            if (takenNow === orig + dest) {
              takenNow = null
              return
            }
            boardMove(orig, dest, premoving)
          },
        },
      },
      draggable: { enabled: prefs.moveInput !== 'click', showGhost: true },
      selectable: { enabled: prefs.moveInput !== 'drag' },
      // the queue is the board's own (several premoves), so chessground's single premove is off
      premovable: { enabled: false },
      // the user's drawing is the board's own (B1), so chessground's is off
      drawable: { enabled: false, visible: false },
      disableContextMenu: true,
    }
  }

  /** The opponent's move has been applied (it is the user's turn): play the first queued premove if it is still legal,
   *  else cancel the whole queue with the cancel sound (B4). True when a move was played. */
  export function playPremove(): boolean {
    if (!queue.length) return false
    const [q, ...rest] = queue
    if (!premoveLegal(fen, q.orig, q.dest)) {
      queue = []
      onpremovecancel?.()
      sync()
      return false
    }
    queue = rest
    inflight = { q, fen }
    onmove?.(q.orig, q.dest, q.promo)
    return true
  }
  /** True while a premove is queued. */
  export function hasPremove(): boolean {
    return queue.length > 0
  }
  /** The queue, for tests and the harness. */
  export function premoveQueue(): Queued[] {
    return [...queue]
  }

  export function cancelPremove(): void {
    queue = []
    inflight = null
  }
  function mergeClasses(a: Map<Key, string>, b: Map<Key, string>): Map<Key, string> {
    const out = new Map(a)
    for (const [k, v] of b) out.set(k, out.has(k) ? out.get(k) + ' ' + v : v)
    return out
  }

  /** Force chessground back to the current props (e.g. snap a pawn back after
   *  a cancelled promotion, or recover from a rejected/wrong move). Unlike the
   *  reactive effect, this always reasserts the position. */
  export function sync(): void {
    sentFen = shownFen
    api?.set(config())
  }

  let wrapEl: HTMLElement | undefined = $state()
  /** a move taken in its input's own task, whose deferred `after` is then skipped */
  let takenNow: string | null = null
  onMount(() => {
    api = Chessground(el, config())
    sentFen = shownFen
    measure()
    const ro = new ResizeObserver(() => measure())
    ro.observe(el)
    const c = el.querySelector('cg-container')
    if (c) ro.observe(c)
    // BOARD-2 C1 (owner, 2026-11-29: "move sounds should be played as soon as the move is played"): chessground calls
    // movable.events.after a task later (its callUserFunction: setTimeout 1 ms). The move is taken here instead, in the
    // drop's or the click's own task: a capture listener notes chessground's last move before the event, a bubbling one
    // on the document (added after chessground's own) sees the move it has just made, and commits it at once, so the
    // screen's sound and state follow in the same task.
    let before: unknown = null
    const note = () => {
      before = api?.state.lastMove
    }
    const take = () => {
      const lm = api?.state.lastMove
      if (!lm || lm === before || lm.length !== 2) return
      before = lm
      const [o, d] = lm as Key[]
      takenNow = o + d
      boardMove(o, d, premoving)
    }
    const evs = ['mousedown', 'mouseup', 'touchstart', 'touchend'] as const
    for (const ev of evs) {
      document.addEventListener(ev, note, true)
      document.addEventListener(ev, take)
    }
    return () => {
      ro.disconnect()
      for (const ev of evs) {
        document.removeEventListener(ev, note, true)
        document.removeEventListener(ev, take)
      }
    }
  })

  $effect(() => {
    const cfg = config()
    if (!api) return
    let moved = false
    if (shownFen === sentFen) {
      // position unchanged → update interaction state only; never touch the
      // pieces, or a piece the user just dragged would snap back and re-slide
      delete cfg.fen
    } else {
      sentFen = shownFen
      moved = true
    }
    api.set(cfg)
    // ANALYSIS-2 D2 (owner, 2026-11-30): a new position from navigating (arrows, Home/End, the move list, a variation, a
    // card's line) clears the selected piece and its legal-move dots, which chessground would otherwise carry over. In a
    // live game (premovable) a piece picked while waiting stays picked when the opponent's move arrives.
    if (moved && !premovable && api.state.selected) api.selectSquare(null)
  })

  onDestroy(() => api?.destroy())
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="board-wrap"
  class:coords-out={coordsMode === 'outside'}
  bind:this={wrapEl}
  data-pieces={pieces ?? appearance.pieceSet}
  data-tip={end.tip}
  data-user-marks={userMarks.length}
  data-premoves={ahead.length}
  onmousedowncapture={onPress}
  oncontextmenu={(e) => e.preventDefault()}
  style={boardThemeVars(boardTheme(theme ?? appearance.boardTheme)) + ' ' + pieceVars(pieces ?? appearance.pieceSet) + ' ' + markVars(boardTheme(theme ?? appearance.boardTheme).id)}
>
  <div class="board" bind:this={el}></div>
  {#if ovl}
    <div class="ovl" style="left: {ovl.left}px; top: {ovl.top}px; width: {ovl.size}px; height: {ovl.size}px">
      {#if arrows.length}
        <svg class="marks" viewBox="0 0 800 800" aria-hidden="true" data-testid="board-marks">
          {#each arrows as a, i (arrowKeys[i])}
            {@const hex = MARK_HEX[a.m.color]}
            {@const ds = a.m.dashed ? dashedShaft(a.g) : null}
            <!-- FIX-1 G3: a check's shaft dashed from its head back (marks.dashedShaft), and the check arrow opaque: its head lands
                 on the king, whose stripes showed through the 0.88 as bands across it, and an opaque head on a 0.88 shaft left a
                 seam at the base -->
            <g class="arrow" class:user={a.user} data-from={a.m.from} data-to={a.m.to} data-color={a.m.color} data-dashed={a.m.dashed ? '1' : null} data-tip-x={a.g.tip.x * 100} data-tip-y={a.g.tip.y * 100} opacity={ds ? 1 : ARROW_OPACITY}>
              <path
                d={ds ? ds.d : shaftPath(a.g)}
                fill="none"
                stroke={hex}
                stroke-width={STROKE * 100}
                stroke-linecap={a.m.dashed ? 'butt' : 'round'}
                stroke-linejoin="round"
                stroke-dasharray={ds ? ds.dash : null}
              />
              <polygon points={headPoints(a.g)} fill={hex} />
            </g>
          {/each}
        </svg>
      {/if}
      {#each end.badges.filter((b) => b.color === end.tip) as b (b.sq)}
        {@const p = pct(b.sq)}
        <piece class="tipped {b.color} king" data-testid="tipped-king" data-square={b.sq} style="left: {p.left}%; top: {p.top}%"></piece>
      {/each}
      {#each end.badges as b (b.sq)}
        {@const p = pct(b.sq)}
        <span class="end-badge end-{b.badge}" style="left: calc({p.left + 12.5}% - 21px); top: calc({p.top}% + 3px)" data-square={b.sq} data-badge={b.badge} role="img" aria-label={b.badge === 'crown' ? 'Winner' : b.badge === 'mate' ? 'Checkmated' : b.badge === 'resign' ? 'Resigned' : b.badge === 'time' ? 'Lost on time' : b.badge === 'draw' ? 'Draw' : 'Lost'}>
          {#if b.badge === 'crown'}
            <svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18h18l-1.6-10-5 4.2L12 5l-2.4 7.2-5-4.2z" fill="currentColor" /></svg>
          {:else if b.badge === 'mate'}#
          {:else if b.badge === 'resign'}
            <svg width="11" height="11" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 21V4h11l-1.5 4L16 12H7v9z" fill="currentColor" /></svg>
          {:else if b.badge === 'time'}
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><circle cx="12" cy="13" r="8" /><path d="M12 9v4l2.5 2" /></svg>
          {:else if b.badge === 'draw'}½
          {:else}–{/if}
        </span>
      {/each}
      {#if picker}
        <!-- the promotion picker: the four pieces over the promotion square, running toward the
             centre, each on its own square's colour from the theme; the rest of the board dimmed.
             Carries cg-wrap so chessground's piece sheet is the fallback under the chosen set. -->
        <div class="promo-scrim cg-wrap" role="dialog" aria-modal="true" aria-label="Promote to" bind:this={pickerEl} data-promo-square={picker.dest}>
          {#each choices as c (c.role)}
            <button
              type="button"
              class="promo-choice"
              class:light={c.light}
              style="left: {c.col * 12.5}%; top: {c.row * 12.5}%"
              data-square={c.square}
              data-piece={c.piece}
              onclick={(e) => {
                e.stopPropagation()
                finish(c.piece)
              }}
              aria-label="Promote to {c.role} ({c.piece.toUpperCase()})"
              title="{c.role[0].toUpperCase() + c.role.slice(1)} ({c.piece.toUpperCase()})"
            >
              <piece class="{picker.side} {c.role}"></piece>
            </button>
          {/each}
        </div>
      {/if}
      {#if badge && badgePos}
        <span class="cls-badge" style="left: {badgePos.left}; top: {badgePos.top}">
          <MoveQualityIcon cls={badge.cls} size={20} />
        </span>
      {/if}
    </div>
  {/if}
</div>

<style>
  .board-wrap {
    position: relative;
    width: 100%;
    aspect-ratio: 1;
    border-radius: var(--radius-board);
    overflow: hidden;
  }
  .board {
    width: 100%;
    height: 100%;
  }

  /* The chosen piece set (ruling 20): each piece's image is a variable the wrapper sets from
     src/assets/pieces/<set>/ (pieceAssets.ts). More specific than chessground's cburnett sheet,
     which stays as the fallback for anything drawn outside a board-wrap. The promotion picker
     and the drag ghost are inside the wrapper, so they follow the set too. */
  .board-wrap[data-pieces] :global(piece.pawn.white) { background-image: var(--pc-white-pawn); }
  .board-wrap[data-pieces] :global(piece.knight.white) { background-image: var(--pc-white-knight); }
  .board-wrap[data-pieces] :global(piece.bishop.white) { background-image: var(--pc-white-bishop); }
  .board-wrap[data-pieces] :global(piece.rook.white) { background-image: var(--pc-white-rook); }
  .board-wrap[data-pieces] :global(piece.queen.white) { background-image: var(--pc-white-queen); }
  .board-wrap[data-pieces] :global(piece.king.white) { background-image: var(--pc-white-king); }
  .board-wrap[data-pieces] :global(piece.pawn.black) { background-image: var(--pc-black-pawn); }
  .board-wrap[data-pieces] :global(piece.knight.black) { background-image: var(--pc-black-knight); }
  .board-wrap[data-pieces] :global(piece.bishop.black) { background-image: var(--pc-black-bishop); }
  .board-wrap[data-pieces] :global(piece.rook.black) { background-image: var(--pc-black-rook); }
  .board-wrap[data-pieces] :global(piece.queen.black) { background-image: var(--pc-black-queen); }
  .board-wrap[data-pieces] :global(piece.king.black) { background-image: var(--pc-black-king); }

  .board-wrap.coords-out {
    overflow: visible;
  }
  .board-wrap.coords-out .board {
    position: absolute;
    left: 16px;
    top: 0;
    width: calc(100% - 16px);
    height: calc(100% - 16px);
  }
  .board-wrap.coords-out :global(coords.ranks) {
    left: -14px !important;
  }
  .board-wrap.coords-out :global(coords.files) {
    bottom: -16px !important;
  }
  .board-wrap.coords-out :global(coords coord) {
    color: var(--text-3) !important;
  }
  .ovl {
    position: absolute;
    pointer-events: none;
    z-index: 4;
  }
  .marks {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  .end-badge {
    position: absolute;
    width: 18px;
    height: 18px;
    border-radius: var(--radius-round);
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--loss);
    color: var(--q-ink);                         /* the marks inside (currentColor) */
    font-size: 11px;
    font-weight: 800;
    line-height: 1;
    z-index: 6;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
  }
  .end-badge.end-crown {
    background: var(--text);
  }
  .end-badge.end-draw,
  .end-badge.end-lost {
    background: var(--text-2);
  }
  /* the king that tips over: chessground's own is hidden and the overlay draws it on its square, turned 90°
     (rotating chessground's piece pivoted it round the board's corner: visual-check, 2026-11-29) */
  .board-wrap[data-tip='white'] :global(cg-board piece.king.white),
  .board-wrap[data-tip='black'] :global(cg-board piece.king.black) {
    opacity: 0;
  }
  .tipped {
    position: absolute;
    width: 12.5%;
    height: 12.5%;
    background-size: cover;
    transform: rotate(90deg);
    animation: tip var(--motion-slow) var(--ease);
    z-index: 3;
  }
  @keyframes tip {
    from {
      transform: rotate(0deg);
    }
  }
  .cls-badge {
    position: absolute;
    display: flex;
    pointer-events: none;
    z-index: 5;
    filter: drop-shadow(0 1px 1px rgba(0, 0, 0, 0.35));
  }

  .promo-scrim {
    pointer-events: auto;
    position: absolute;
    inset: 0;
    background: var(--scrim);                    /* UX-2 (42): the one scrim tint (was its own warm tint) */
    z-index: 10;
  }
  /* each choice on its square's own colour (the theme's), lifted out of the dimming */
  .promo-choice {
    position: absolute;
    width: 12.5%;
    height: 12.5%;
    padding: 0;
    border: 0;
    border-radius: 0;
    background: var(--sq-dark);
    cursor: pointer;
    box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.35);
  }
  .promo-choice.light {
    background: var(--sq-light);
  }
  /* the focused choice (the queen when the picker opens: Enter takes it) is ringed the same
     way every time, whatever the browser's focus-visible heuristics say; hover rings too. UX-2 B (UX-1 item 3, P3): two-tone,
     a 2 px --focus band at the square's edge and a 2 px --bg band inside it, so one band clears 3:1 on light and dark squares
     (the 3 px --accent ring measured 1.25:1 on Stone's light square) */
  .promo-choice:hover,
  .promo-choice:focus,
  .promo-choice:focus-visible {
    outline: none;
    box-shadow: inset 0 0 0 2px var(--focus), inset 0 0 0 4px var(--bg);
  }
  .promo-choice piece {
    position: static;
    display: block;
    width: 100%;
    height: 100%;
    background-size: cover;
    pointer-events: none;
    transition: transform var(--motion-fast) var(--ease);
  }
  .promo-choice:hover piece {
    transform: scale(1.06);
  }
</style>
