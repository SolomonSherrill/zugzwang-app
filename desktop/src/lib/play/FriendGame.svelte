<script lang="ts">
  /**
   * A game against a friend (FRIENDS-2 D; MinimalPlayGame-friend.html and its -draw, -left, -over and
   * -chat-collapsed states; rulings P1-P4, H1-H4, R1-R3). The server decides everything: the clocks, the
   * moves' legality, the endings; this screen draws its last state (live.svelte.ts) and runs the clocks on
   * between states. The chat sits below the moves, collapsible, expanded by default, with a mute button
   * for this game; it lives in memory only. No engine help, no takebacks. Premoves (BOARD-1 B4, P5; replacing
   * FRIENDS-2 decided item 5): one queued at a time on the client, played when the opponent's move arrives if it is
   * still legal, otherwise cancelled with the cancel sound; the server sees an ordinary move.
   */
  import { onDestroy, onMount, tick } from 'svelte'
  import { Chess } from 'chess.js'
  import type { Key } from 'chessground/types'
  import Board from '../Board.svelte'
  import type { PromotionPiece } from '../board/promotion'
  import Button from '../ui/Button.svelte'
  import PlayerStrip from '../ui/PlayerStrip.svelte'
  import { CapturedLine, stripOf } from '../board/captured'
  import { commandMenu } from '../shell/commands.svelte'
  import { friendsApi, type Colour } from '../friends/friendsApi'
  import { answerChallenge, clockNow, closeGame, incomingChallenges, live, rematch, send, setChatOpen } from '../friends/live.svelte'
  import { claimIn, clockText, footerState, mmss, other, overLines, ratingText } from '../friends/liveModel'
  import { moveRows } from './playModel'
  import { asResult } from '../board/gameEnd'
  import PlayMoveList from './PlayMoveList.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { friendsState } from '../friends/friendsState.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import { whichShortcut } from '../shell/shortcuts'
  import { endSound, moveSound, playSound } from '../sound/events'

  interface Props {
    /** Review the game: the saved game's id in the library, at its last move */
    onreview: (gameId: number, lastPly: number) => void
    active?: boolean
  }
  let { onreview, active = false }: Props = $props()

  const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
  const NO_DESTS = new Map<Key, Key[]>()
  const g = $derived(live.activeId ? live.games[live.activeId] : undefined)
  const s = $derived(g?.state ?? null)
  // UX-2 (50): while the state is on its way, what the live list already knows of the game: the players and the time control
  const pending = $derived(live.activeId ? (live.snapshot.games.find((x) => x.id === live.activeId) ?? null) : null)
  const myHandle = $derived((friendsState.status?.handle ?? '').toLowerCase())
  const pendingSide = $derived<Colour>(pending && pending.black_handle.toLowerCase() === myHandle ? 'black' : 'white')
  const pendingMe = $derived(pending ? (pendingSide === 'white' ? pending.white_handle : pending.black_handle) : '')
  const pendingOpp = $derived(pending ? (pendingSide === 'white' ? pending.black_handle : pending.white_handle) : '')
  const you = $derived<Colour>(s?.you ?? pendingSide)
  const opp = $derived(s ? s[other(s.you)].handle : '')
  let flipped = $state(false)
  const orientation = $derived<Colour>(flipped ? other(you) : you)
  const top = $derived<Colour>(other(orientation))
  const bottom = $derived<Colour>(orientation)

  let now = $state(Date.now())
  let ticker: ReturnType<typeof setInterval> | undefined
  let board: Board | undefined = $state()
  let opening = $state<{ eco: string | null; name: string | null }>({ eco: null, name: null })

  // the board: the server's position; moves are legal only on your turn
  const chess = new Chess()
  const liveFen = $derived(s?.fen ?? START)
  // C3: ←/→, Home/End through the game; off the live position the board is view-only; a new move snaps back to live
  let viewPly = $state<number | null>(null)
  const positions = $derived.by(() => {
    const c = new Chess(START)
    const out = [c.fen()]
    for (const u of s?.moves ?? []) {
      try {
        c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] })
      } catch {
        break
      }
      out.push(c.fen())
    }
    return out
  })
  const isLive = $derived(viewPly === null || viewPly >= (s?.moves.length ?? 0))
  const fen = $derived(isLive ? liveFen : (positions[viewPly!] ?? liveFen))
  const shownPly = $derived(isLive ? (s?.moves.length ?? 0) : viewPly!)
  $effect(() => {
    void s?.moves.length
    viewPly = null
  })
  const myTurn = $derived(!!s && s.status !== 'over' && s.turn === s.you)
  const dests = $derived.by(() => {
    if (!myTurn) return NO_DESTS
    chess.load(fen)
    const map = new Map<Key, Key[]>()
    for (const m of chess.moves({ verbose: true })) map.set(m.from as Key, [...(map.get(m.from as Key) ?? []), m.to as Key])
    return map
  })
  const check = $derived.by(() => {
    chess.load(fen)
    return chess.inCheck()
  })
  const lastMove = $derived.by<[Key, Key] | null>(() => {
    const u = s && shownPly > 0 ? s.moves[shownPly - 1] : null
    return u ? [u.slice(0, 2) as Key, u.slice(2, 4) as Key] : null
  })
  const rows = $derived(moveRows(s?.sans ?? [], START))
  /** UX-2 (50): the board drawn while the state is on its way */
  const EMPTY = '8/8/8/8/8/8/8/8 w - - 0 1'
  /** the clocks' start, from the time control ("5+0" → "5:00"); empty while it is not known */
  const pendingClock = $derived.by(() => {
    const m = /^(\d+)\+\d+$/.exec(pending?.tc ?? '')
    return m ? m[1] + ':00' : ''
  })

  function onmove(orig: Key, dest: Key, promo?: PromotionPiece) {
    if (!s) return
    // BOARD-2 C1: your move sounds as you make it (drop, click, a premove played), not when the server echoes it
    try {
      chess.load(fen)
      const mv = chess.move({ from: orig, to: dest, promotion: promo as 'q' | 'n' | 'r' | 'b' | undefined })
      playSound(moveSound(mv.san))
      sounded = s.moves.length + 1
    } catch {
      /* an illegal move: the server says so */
    }
    void send({ t: 'move', uci: orig + dest + (promo ?? ''), ply: s.moves.length })
  }
  /** the move count whose sound was already played as it was made (your own move) */
  let sounded = -1
  // a premove waits for the opponent's move: when one arrives and it is your turn, it is played if still legal
  let seenPly = -1
  $effect(() => {
    const n = s?.moves.length ?? -1
    const mine = myTurn
    if (n === seenPly) return
    seenPly = n
    if (mine) tick().then(() => board?.playPremove())
  })
  // D2: sounds: each move as it arrives (yours and theirs), the start, the end; the low-time warning once a game
  let heard = -1
  let lowSaid = false
  $effect(() => {
    if (!s) return
    const n = s.sans.length
    if (heard === -1) {
      heard = n
      return
    }
    if (n > heard && n > 0 && n !== sounded) playSound(moveSound(s.sans[n - 1]))
    heard = n
  })
  let lastStatus: string | null = null
  $effect(() => {
    const st = s?.status ?? null
    if (st === lastStatus) return
    if (lastStatus !== null && st === 'playing' && lastStatus === 'waiting') playSound('start')
    if (lastStatus !== null && st === 'over' && s?.result) playSound(endSound(s.result, you))
    if (st === 'playing' && lastStatus !== 'playing') lowSaid = false
    lastStatus = st
  })
  $effect(() => {
    if (!g || !s || s.status !== 'playing' || !prefs.lowTime || lowSaid) return
    const left = clockNow(g, you, now)
    if (left > 0 && left <= prefs.lowTimeSeconds * 1000) {
      lowSaid = true
      playSound('lowtime')
    }
  })
  // a refused move: the board goes back to the server's position
  $effect(() => {
    if (g?.error && ['illegal', 'not_your_turn', 'stale_ply', 'game_over'].includes(g.error.code)) {
      board?.sync()
      if (g.error.code === 'illegal') playSound('illegal')
    }
  })

  // ── the footer ───────────────────────────────────────────────────────────
  const footer = $derived(s ? footerState(s) : 'waiting')
  const claimSecs = $derived(s && g ? claimIn(s, g.skew, now) : null)
  let confirm = $state<'resign' | 'draw' | null>(null)
  let confirmTimer: ReturnType<typeof setTimeout> | undefined
  function ask(action: 'resign' | 'draw') {
    // D1: "Confirm resigning and draw offers" off: one click acts
    if (confirm === action || !prefs.confirmResign) {
      confirm = null
      clearTimeout(confirmTimer)
      void send({ t: action === 'resign' ? 'resign' : 'draw_offer' })
      return
    }
    confirm = action
    clearTimeout(confirmTimer)
    confirmTimer = setTimeout(() => (confirm = null), 3000)
  }
  const over = $derived(s && s.status === 'over' ? overLines(s) : null)
  const rematchIn = $derived(live.activeId ? incomingChallenges().find((c) => c.rematch_of === live.activeId) ?? null : null)
  const rematchSent = $derived(opp ? live.sent[opp.toLowerCase()] : undefined)
  let rematchError = $state<string | null>(null)
  async function doRematch() {
    rematchError = await rematch()
  }
  function review() {
    if (!g?.savedGameId || !s) return
    const id = g.savedGameId
    const last = Math.max(0, s.moves.length - 1)
    closeGame()
    onreview(id, last)
  }
  function leave() {
    if (s?.status === 'over') closeGame()
  }

  // ── chat (H1-H4) ─────────────────────────────────────────────────────────
  let draft = $state('')
  let logBox: HTMLElement | undefined = $state()
  const lastLine = $derived(g?.chat.at(-1) ?? null)
  const chatNote = $derived(
    !s ? null : s.chat_blocked ? 'Chat is not available in this game.' : !s.chat_on ? 'Your chat in friend games is off (Settings → Friends).' : !s.opponent.chat_on ? `${opp} has chat turned off.` : null,
  )
  function sendChat() {
    const text = draft.trim()
    if (!text) return
    void send({ t: 'chat', text: text.slice(0, 200) })
    draft = ''
  }
  $effect(() => {
    void g?.chat.length
    if (logBox) tick().then(() => logBox && (logBox.scrollTop = logBox.scrollHeight))
  })

  // the opening, by the app's book, as the moves come
  $effect(() => {
    const id = live.activeId
    void s?.moves.length
    if (id) friendsApi.opening(id).then((o) => (opening = o)).catch(() => {})
  })

  function onKey(e: KeyboardEvent) {
    if (!active || commandMenu.open || e.defaultPrevented) return
    const t = e.target as HTMLElement | null
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
    if (e.metaKey || e.ctrlKey || e.altKey) return
    const sc = whichShortcut(['play.flip', 'play.focus', 'play.back', 'play.forward', 'play.start', 'play.end'] as const, e)
    const total = s?.moves.length ?? 0
    const cur = viewPly === null ? total : viewPly
    if (e.key === 'Escape' && prefs.focusMode) setPref('focusMode', false)
    else if (sc === 'play.flip') flipped = !flipped
    else if (sc === 'play.focus') setPref('focusMode', !prefs.focusMode)
    else if (sc === 'play.back') viewPly = Math.max(0, cur - 1)
    else if (sc === 'play.forward') viewPly = cur + 1 >= total ? null : cur + 1
    else if (sc === 'play.start') viewPly = total ? 0 : null
    else if (sc === 'play.end') viewPly = null
    else return
    e.preventDefault()
  }

  // the board fills its column (as Play's: the smaller of the width and the height left, a multiple of 8)
  let section: HTMLElement | undefined = $state()
  let boardPx = $state(560)
  onMount(() => {
    ticker = setInterval(() => (now = Date.now()), 100)
  })
  // the board fills its column (C2: up to 900 px): observed once the game's column exists (it renders with the game,
  // after the screen mounts), and again when focus mode hides the side panel (C4)
  $effect(() => {
    const el = section
    if (!el) return
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect()
      boardPx = Math.min(900, Math.max(240, Math.floor(Math.min(r.width - 56, r.height - 44 - 88) / 8) * 8))
    })
    ro.observe(el)
    return () => ro.disconnect()
  })
  // C4: a dot on the Focus button for chat that arrived while the side panel is hidden
  let chatSeen = $state(0)
  $effect(() => {
    const n = g?.chat.length ?? 0
    if (!prefs.focusMode) chatSeen = n
  })
  const focusUnread = $derived(prefs.focusMode && !!g && g.chat.slice(chatSeen).some((l) => l.from !== you))
  onDestroy(() => {
    clearInterval(ticker)
    clearTimeout(confirmTimer)
  })

  function strip(side: Colour) {
    const r = g?.ratings?.[side] ?? null
    const gone = side !== you && s && !s.opponent.connected && s.status !== 'over' && s.opponent.gone_since != null
    // D1 Zen mode: no ratings or names while you play
    const zen = prefs.zen && !!s && s.status !== 'over'
    return {
      name: zen ? (side === you ? 'You' : 'Opponent') : s ? s[side].handle : '',
      rating: zen ? null : ratingText(r),
      you: side === you,
      note: side === you ? (myTurn && s?.status !== 'waiting' ? 'Your move' : myTurn ? 'Your move' : null) : gone ? 'Disconnected' : null,
      clock: g && s ? clockText(clockNow(g, side, now), prefs.tenths) : '0:00',
      active: !!s && s.status === 'playing' && s.running === side,
    }
  }
  // BOARD-2 C2: captured pieces and the lead, following the board shown; hidden with the names in Zen mode
  const capLine = new CapturedLine()
  const capSeries = $derived(capLine.update(START, s?.sans ?? []))
  const caps = $derived(prefs.zen && !!s && s.status !== 'over' ? null : (capSeries[shownPly] ?? null))
  const tStrip = $derived(strip(top))
  const bStrip = $derived(strip(bottom))
</script>

<svelte:window onkeydown={onKey} />

{#if s && g}
  <div class="play">
    <!-- DESIGN-1 C4 (DS-D): the header fades in slightly as it replaces the skeleton's (not the board, so nothing on it waits) -->
    <header class="arrive">
      <div class="crumb">
        <button type="button" class="back" onclick={leave} disabled={s.status !== 'over'} title={s.status === 'over' ? 'Back to a new game' : 'Finish the game first'}>Play</button>
        <span class="sep" aria-hidden="true">/</span>
        <span class="title">{opp}</span>
        <span class="ctc">{s.tc}</span>
        <span class="ctc">Unrated</span>
      </div>
      <span class="hbtns">
      <span class="focusbtn">
        <Button kbd="Z" pressed={prefs.focusMode} onclick={() => setPref('focusMode', !prefs.focusMode)}>Focus</Button>
        {#if focusUnread}<span class="dot" role="status" aria-label="Unread chat" data-testid="focus-unread"></span>{/if}
      </span>
      <Button kbd="F" onclick={() => (flipped = !flipped)}>Flip</Button>
      </span>
    </header>

    <div class="body">
      <section class="board-col" aria-label="Board" bind:this={section}>
        <div class="col" style:width="{boardPx}px">
          <PlayerStrip size="lg" name={tStrip.name} rating={tStrip.rating} you={tStrip.you} note={tStrip.note} clock={tStrip.clock} active={tStrip.active} captured={caps ? stripOf(caps, top) : null} />
          <div class="board" style:width="{boardPx}px" style:height="{boardPx}px">
            <Board
              bind:this={board}
              {fen}
              {lastMove}
              turnColor={s.turn}
              movableColor={isLive && (s.status === 'playing' || myTurn) ? you : null}
              dests={isLive && myTurn ? dests : NO_DESTS}
              {check}
              {orientation}
              premovable={isLive && s.status === 'playing'}
              onpremovecancel={() => playSound('illegal')}
              gameOver={s.status === 'over' && asResult(s.result) ? { result: asResult(s.result)!, termination: s.termination } : null}
              {onmove}
            />
          </div>
          <PlayerStrip size="lg" name={bStrip.name} rating={bStrip.rating} you={bStrip.you} note={bStrip.note} clock={bStrip.clock} active={bStrip.active} captured={caps ? stripOf(caps, bottom) : null} />
        </div>
      </section>

      {#if !prefs.focusMode}
      <aside aria-label="Game">
        <div class="opening">
          <div class="oname">{opening.name ?? (s.moves.length ? 'Opening' : 'Starting position')}</div>
          <div class="osub">{opening.eco ? opening.eco + ', unrated' : 'Unrated'}</div>
        </div>
        <PlayMoveList {rows} shown={shownPly} onselect={(p) => (viewPly = p >= s.moves.length ? null : p)} />

        <section class="chat" aria-label="Chat">
          <div class="chead">
            <button type="button" class="ctoggle" aria-expanded={live.chatOpen} onclick={() => setChatOpen(!live.chatOpen)}>
              <svg class="chev" class:open={live.chatOpen} width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
              Chat
              {#if !live.chatOpen && g.unread}<span class="badge" aria-label="{g.unread} unread">{g.unread}</span>{/if}
              {#if !live.chatOpen && lastLine}<span class="last" title="{lastLine.from === you ? 'You' : lastLine.handle}: {lastLine.text}">{lastLine.from === you ? 'You' : lastLine.handle}: {lastLine.text}</span>{/if}
            </button>
            <button
              type="button"
              class="mute"
              class:on={s.muted}
              aria-pressed={s.muted}
              aria-label={s.muted ? 'Unmute chat for this game' : 'Mute chat for this game'}
              title={s.muted ? 'Unmute chat for this game' : 'Mute chat for this game'}
              onclick={() => send({ t: 'mute', on: !s.muted })}
            >
              {#if s.muted}
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z" /><path d="m17 9 4 6M21 9l-4 6" /></svg>
              {:else}
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z" /><path d="M17 8a5 5 0 0 1 0 8" /></svg>
              {/if}
            </button>
          </div>
          {#if live.chatOpen}
            <div class="log" role="log" aria-live="polite" bind:this={logBox}>
              {#each g.chat as line, i (i)}
                <span><span class="from">{line.from === you ? 'You' : line.handle}</span> {line.text}</span>
              {/each}
              {#if s.muted}<span class="hint">Muted for this game: {opp}'s messages are not shown.</span>{/if}
            </div>
            {#if chatNote}
              <p class="hint">{chatNote}</p>
            {:else}
              <input
                type="text"
                placeholder="Message {opp}"
                aria-label="Message {opp}"
                maxlength="200"
                bind:value={draft}
                onkeydown={(e) => e.key === 'Enter' && sendChat()}
              />
            {/if}
            {#if g.error && ['too_long', 'chat_rate', 'chat_off', 'opponent_chat_off', 'chat_unavailable', 'empty'].includes(g.error.code)}
              <p class="hint" role="status">{g.error.message}</p>
            {/if}
          {/if}
        </section>

        <div class="foot">
          {#if footer === 'over' && over}
            <div class="over">
              <div class="otitle">{over.title}</div>
              <div class="oreason">{over.reason}</div>
            </div>
            {#if rematchIn}
              <div class="alert" role="alert">
                <span class="grow"><span class="strong">{opp}</span> wants a rematch</span>
                <Button variant="primary" size="sm" onclick={() => answerChallenge(rematchIn, true)}>Accept</Button>
                <Button variant="quiet" size="sm" onclick={() => answerChallenge(rematchIn, false)}>Decline</Button>
              </div>
            {/if}
            {#if s.result !== '*'}
              <div class="two">
                <Button variant="primary" disabled={!g.savedGameId} onclick={review}>Review the game</Button>
                <Button disabled={rematchSent?.outcome === 'waiting' && rematchSent.challenge.rematch_of === live.activeId} onclick={doRematch}
                  >{rematchSent?.outcome === 'waiting' && rematchSent.challenge.rematch_of === live.activeId ? 'Rematch offered' : 'Rematch'}</Button
                >
              </div>
              <p class="note">
                {#if rematchError}{rematchError}
                {:else if rematchSent && rematchSent.challenge.rematch_of === live.activeId && rematchSent.outcome !== 'waiting'}{opp} {rematchSent.outcome === 'declined' ? 'declined the rematch' : 'did not answer the rematch'}.
                {:else}{g.savedGameId ? 'Saved to both your libraries. Analysing at depth 14.' : 'Saving to your library…'}{/if}
              </p>
            {:else}
              <div class="two">
                <Button variant="primary" onclick={closeGame}>New game</Button>
                <Button onclick={doRematch}>Rematch</Button>
              </div>
            {/if}
          {:else}
            {#if footer === 'draw-offered'}
              <div class="alert" role="alert">
                <span class="grow"><span class="strong">{opp}</span> offers a draw</span>
                <Button variant="primary" size="sm" onclick={() => send({ t: 'draw_accept' })}>Accept</Button>
                <Button variant="quiet" size="sm" onclick={() => send({ t: 'draw_decline' })}>Decline</Button>
              </div>
            {:else if footer === 'opponent-left'}
              <div class="alert col" role="alert">
                <span><span class="strong">{opp}</span> left the game.</span>
                <span class="sub">
                  {#if claimSecs && claimSecs > 0}In {mmss(claimSecs)} you can claim the win or call it a draw. Or keep playing on: they may come back.
                  {:else}You can claim the win or call it a draw. Or keep playing on: they may come back.{/if}
                </span>
                <div class="two">
                  <Button disabled={!(claimSecs === 0)} onclick={() => send({ t: 'claim_win' })}>Claim the win</Button>
                  <Button disabled={!(claimSecs === 0)} onclick={() => send({ t: 'call_draw' })}>Call it a draw</Button>
                </div>
              </div>
            {:else if footer === 'waiting'}
              <p class="note" role="status">
                {s.turn === you ? 'You have' : `${opp} has`} {mmss(Math.max(0, ((s.first_deadline ?? 0) - (now - g.skew)) / 1000))} to make the first move, or the game is aborted.
              </p>
            {/if}
            <div class="two drains">
              <Button
                pressed={confirm === 'draw'}
                disabled={footer === 'waiting' || !s.can_offer_draw || s.draw_offer === you}
                onclick={() => ask('draw')}>{s.draw_offer === you ? 'Draw offered' : confirm === 'draw' ? 'Confirm the draw offer' : 'Offer a draw'}</Button
              >
              <Button pressed={confirm === 'resign'} onclick={() => ask('resign')}>{confirm === 'resign' ? 'Confirm resign' : 'Resign'}</Button>
            </div>
            <p class="note">
              {#if g.error && ['too_soon', 'already_offered', 'not_started', 'send', 'not_connected'].includes(g.error.code)}{g.error.message}
              {:else if !g.connected}Reconnecting to the game…
              {:else}Unrated. Saved to both your libraries when it ends.{/if}
            </p>
          {/if}
        </div>
      </aside>
      {/if}
    </div>
  </div>
{:else}
  <!-- UX-2 (50; POLISH-1 D: a skeleton is the screen's own layout, empty): while the game's state is on its way, the header (the
       opponent and time control from the live list when it has them), an empty board between the two strips, and the panel's frame:
       the opening line, the move list, the chat's head and the footer's buttons, off. The sentence stays for screen readers. -->
  <div class="play" data-testid="friend-game-loading">
    <p class="sr" role="status">Opening the game…</p>
    <header>
      <div class="crumb">
        <button type="button" class="back" disabled title="Finish the game first">Play</button>
        <span class="sep" aria-hidden="true">/</span>
        <span class="title">{#if pendingOpp}{pendingOpp}{:else}<Placeholder w="72px" />{/if}</span>
        {#if pending}<span class="ctc">{pending.tc}</span>{/if}
        <span class="ctc">Unrated</span>
      </div>
      <span class="hbtns">
        <span class="focusbtn"><Button kbd="Z" pressed={prefs.focusMode} onclick={() => setPref('focusMode', !prefs.focusMode)}>Focus</Button></span>
        <Button kbd="F" onclick={() => (flipped = !flipped)}>Flip</Button>
      </span>
    </header>
    <div class="body">
      <section class="board-col" aria-label="Board" bind:this={section}>
        <div class="col" style:width="{boardPx}px">
          <PlayerStrip size="lg" name={orientation === pendingSide ? pendingOpp : pendingMe} you={orientation !== pendingSide} clock={pendingClock} />
          <div class="board" style:width="{boardPx}px" style:height="{boardPx}px">
            <Board fen={EMPTY} lastMove={null} turnColor="white" movableColor={null} dests={NO_DESTS} check={false} {orientation} drawable={false} />
          </div>
          <PlayerStrip size="lg" name={orientation === pendingSide ? pendingMe : pendingOpp} you={orientation === pendingSide} clock={pendingClock} />
        </div>
      </section>
      {#if !prefs.focusMode}
        <aside aria-label="Game">
          <div class="opening">
            <div class="oname"><Placeholder w="55%" /></div>
            <div class="osub">Unrated</div>
          </div>
          <PlayMoveList rows={[]} shown={0} />
          <section class="chat" aria-label="Chat">
            <div class="chead"><span class="ctoggle">Chat</span></div>
            {#if live.chatOpen}<input type="text" disabled placeholder="Message" aria-label="Message" />{/if}
          </section>
          <div class="foot">
            <div class="two">
              <Button disabled>Offer a draw</Button>
              <Button disabled>Resign</Button>
            </div>
            <p class="note">Unrated. Saved to both your libraries when it ends.</p>
          </div>
        </aside>
      {/if}
    </div>
  </div>
{/if}

<style>
  .play {
    flex: 1;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  header {
    height: var(--header-height);
    flex: none;
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-5);
    padding: 0 var(--space-5) 0 var(--space-6);
    border-bottom: 1px solid var(--border);
  }
  .crumb {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    min-width: 0;
    white-space: nowrap;
  }
  .back {
    background: transparent;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--body);
    cursor: pointer;
  }
  .back:disabled {
    cursor: default;
    color: var(--disabled-control);   /* DESIGN-1 (DS-D): the one disabled look (ui/Button.svelte), not a faded copy */
  }
  /* UX-1 C (playgames#15): as Puzzles' breadcrumb */
  .back:hover:not(:disabled),
  .ctoggle:hover,
  .mute:hover {
    color: var(--text);
  }
  .ctc {
    color: var(--text-3);
  }
  .sep {
    color: var(--disabled);
  }
  .title {
    font-weight: 500;
  }
  .body {
    flex: 1;
    display: flex;
    min-height: 0;
  }
  .board-col {
    flex: 1 1 520px;
    min-width: 0;
    box-sizing: border-box;
    padding: var(--space-6) var(--space-8) var(--space-7);
    display: flex;
    justify-content: center;
    overflow: hidden;
  }
  .col {
    display: flex;
    flex-direction: column;
  }
  .hbtns {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }
  .focusbtn {
    position: relative;
    display: inline-flex;
  }
  .dot {
    position: absolute;
    top: -2px;
    right: -2px;
    width: 8px;
    height: 8px;
    border-radius: var(--radius-round);
    background: var(--yours);                    /* OPEN-6 E: unread chat, waiting for you */
    pointer-events: none;
  }
  @media (min-width: 1800px) {
    aside {
      flex-basis: 460px !important;
    }
  }
  aside {
    flex: 0 1 var(--panel-width);
    min-width: 320px;
    min-height: 0;
    box-sizing: border-box;
    border-left: 1px solid var(--border);
    display: flex;
    flex-direction: column;
  }
  .opening {
    flex: none;
    padding: var(--space-5) var(--space-6) var(--space-4);
    border-bottom: 1px solid var(--border);
  }
  .oname {
    font-weight: 500;
  }
  .osub {
    color: var(--text-3);
    font: var(--secondary);
    margin-top: var(--space-1);
  }
  .chat {
    flex: none;
    border-top: 1px solid var(--border);
    padding: var(--space-4) var(--space-5);
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
  }
  .chead {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
  }
  .ctoggle {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
    flex: 1;
    background: transparent;
    border: 0;
    padding: 0;
    color: var(--text-3);
    font: var(--secondary);
    text-align: left;
    cursor: pointer;
  }
  .chev {
    flex: none;
    transition: transform var(--motion-fast) var(--ease);
  }
  .chev.open {
    transform: rotate(90deg);
  }
  .badge {
    flex: none;
    min-width: 16px;
    height: 16px;
    box-sizing: border-box;
    padding: 0 var(--space-1);
    border-radius: var(--radius-round);
    background: var(--yours-soft);               /* OPEN-6 E: unread messages, a count waiting for you */
    color: var(--yours);
    font-size: 11px;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .last {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    color: var(--text-2);
  }
  .mute {
    background: transparent;
    border: 0;
    padding: var(--space-1);
    color: var(--text-3);
    display: flex;
    cursor: pointer;
    border-radius: var(--radius-board);
  }
  .mute.on {
    color: var(--text);
  }
  .log {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    max-height: 84px;
    overflow-y: auto;
    overflow-wrap: anywhere;
  }
  .from {
    color: var(--text-3);
  }
  .chat input {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    padding: var(--space-2) var(--space-3);
    color: var(--text);
    font: var(--secondary);
  }
  .hint {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .foot {
    flex: none;
    padding: var(--space-5) var(--space-6) var(--space-6);
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
  }
  .two {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
  }
  .two :global(.btn) {
    padding: var(--space-2) var(--space-4);
  }
  .alert {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-4);
    background: var(--raised);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-control);
  }
  .alert.col {
    flex-direction: column;
    align-items: stretch;
  }
  .alert .sub {
    color: var(--text-3);
    font: var(--secondary);
  }
  .grow {
    flex: 1;
  }
  .strong {
    font-weight: 500;
  }
  .note {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
    text-align: center;
  }
  .over {
    text-align: center;
    padding: var(--space-1) 0 var(--space-1);
  }
  .otitle {
    font-size: 15px;
    font-weight: 600;
  }
  .oreason {
    color: var(--text-2);
    margin-top: var(--space-1);
  }
  .sr {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  button:focus-visible,
  input:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: 1px;
  }
</style>
