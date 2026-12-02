/**
 * Whether a game against Stockfish is running, shared so the sidebar can mark Play with a dot
 * on every screen (Play stays mounted while you look elsewhere, so the game and its clocks run
 * on). Written only by PlayView. COACH-3 D: `spar` while Play holds a Spar game (being set up, played or just
 * over): the sidebar marks Coach, where it was started, rather than Play.
 */
export const playState = $state({ inGame: false, spar: false })
