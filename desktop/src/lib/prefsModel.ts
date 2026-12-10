/**
 * The preferences' shape and defaults (BOARD-1 B3–B8, D1). Pure: tested in Node (prefsModel.test.ts).
 * Defaults are the options R9SettingsPlay draws selected (DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)", D1).
 */

export type MoveInput = 'drag' | 'click' | 'both'
export type Coordinates = 'inside' | 'outside' | 'off'
export type Animation = 'off' | 'fast' | 'normal'
export type Promotion = 'queen' | 'premove' | 'ask'
export type GameEnd = 'tip' | 'badges' | 'off'

export interface Prefs {
  // Board and play
  promotion: Promotion
  premoves: boolean
  moveInput: MoveInput
  legalMoves: boolean
  confirmResign: boolean
  coordinates: Coordinates
  animation: Animation
  drawing: boolean
  gameEnd: GameEnd
  tenths: boolean
  lowTime: boolean
  lowTimeSeconds: number
  zen: boolean
  followReducedMotion: boolean
  // Review
  evalBar: boolean
  labelColour: boolean
  guessFirst: boolean
  /** FIX-2 C (owner, 2026-12-06): "Check this line?" asks after the second move of a line he plays; "Don't ask again" turns
   *  it off, Settings → Review's "Ask to check lines I play" back on. L and ⌘K start a check either way. */
  askLineCheck: boolean
  // Sound
  soundSet: string
  /** FIX-B11 D: the user picked the sound set (Settings); until then a stored "none", beta.16's default, reads as Wood */
  soundChosen: boolean
  volume: number
  // Play's focus mode (C4): not a setting, a toggle remembered until turned off
  focusMode: boolean
  // Analysis (ANALYSIS-1): the engine's maximum depth on the analysis board (ruling 3), Review's switch between the engine
  // lines and the explorer (ruling 8, the last choice kept), the explorer's source, and Your level's speed and band as
  // the user chose them ('' and -1: placed from the user's ratings, ruling 5)
  analysisDepth: number
  reviewPanel: ReviewPanel
  explorerSource: ExplorerSourcePref
  explorerSpeed: string
  explorerBand: number
  // ANALYSIS-2 D1 (owner, 2026-11-30, "i agree with both decisions"): the best-move arrow (key A), on by default in
  // Analysis, off in Review
  bestArrowAnalysis: boolean
  bestArrowReview: boolean
  /** STATS-1 (STATS.md, ruling S5; owner 2026-12-09): Settings → About's "Count this install in Zugzwang's anonymous daily total",
   *  on by default; off, the update check carries no marker (installCount.ts) */
  countInstall: boolean
  /** REPORTS-1 (STATS.md "REPORTS-1", R6): Settings → About's "Send error reports automatically", off by default */
  sendReports: boolean
}

export type ReviewPanel = 'engine' | 'explorer'
export type ExplorerSourcePref = 'elite' | 'level' | 'games'
/** ANALYSIS-1 ruling 3: the default maximum depth of the analysis board's live lines, and the choices Settings offers */
export const ANALYSIS_DEPTHS = [18, 20, 24, 30, 40] as const

export const DEFAULT_PREFS: Prefs = {
  promotion: 'premove',
  premoves: true,
  moveInput: 'both',
  legalMoves: true,
  confirmResign: true,
  coordinates: 'inside',
  animation: 'normal',
  drawing: true,
  gameEnd: 'tip',
  tenths: true,
  lowTime: true,
  lowTimeSeconds: 20,
  zen: false,
  followReducedMotion: true,
  evalBar: true,
  labelColour: true,
  guessFirst: false,
  askLineCheck: true,
  // BOARD-2 C3 (owner, 2026-11-29 20:30, row 6): no sound by default until the new set lands; it landed (FIX-B11 D,
  // owner 2026-11-30): Wood is the default
  soundSet: 'wood',
  soundChosen: false,
  volume: 0.7,
  focusMode: false,
  analysisDepth: 24,
  bestArrowAnalysis: true,
  bestArrowReview: false,
  reviewPanel: 'engine',
  explorerSource: 'elite',
  explorerSpeed: '',
  explorerBand: -1,
  countInstall: true,
  sendReports: false,
}

const ENUMS: Partial<Record<keyof Prefs, readonly string[]>> = {
  promotion: ['queen', 'premove', 'ask'],
  moveInput: ['drag', 'click', 'both'],
  coordinates: ['inside', 'outside', 'off'],
  animation: ['off', 'fast', 'normal'],
  gameEnd: ['tip', 'badges', 'off'],
  reviewPanel: ['engine', 'explorer'],
  explorerSource: ['elite', 'level', 'games'],
  explorerSpeed: ['', 'bullet', 'blitz', 'rapid', 'classical'],
}

/** A stored value read back: unknown keys dropped, a wrong type or an unknown choice falls back to its default. */
export function readPrefs(raw: string | null): Prefs {
  const out: Prefs = { ...DEFAULT_PREFS }
  let saved: Record<string, unknown> = {}
  try {
    const v = raw ? JSON.parse(raw) : {}
    if (v && typeof v === 'object' && !Array.isArray(v)) saved = v as Record<string, unknown>
  } catch {
    return out
  }
  for (const k of Object.keys(DEFAULT_PREFS) as (keyof Prefs)[]) {
    const v = saved[k]
    const def = DEFAULT_PREFS[k]
    if (typeof v !== typeof def) continue
    const allowed = ENUMS[k]
    if (allowed && !allowed.includes(v as string)) continue
    if (typeof v === 'number' && !Number.isFinite(v)) continue
    ;(out as unknown as Record<string, unknown>)[k] = v
  }
  // FIX-B11 D: beta.16 saved its default "none" with any other setting; a set the user never picked becomes Wood
  if (!out.soundChosen && out.soundSet === 'none') out.soundSet = DEFAULT_PREFS.soundSet
  out.volume = Math.min(1, Math.max(0, out.volume))
  out.lowTimeSeconds = Math.min(120, Math.max(5, Math.round(out.lowTimeSeconds)))
  out.analysisDepth = Math.min(60, Math.max(12, Math.round(out.analysisDepth)))
  out.explorerBand = Number.isInteger(out.explorerBand) && out.explorerBand >= -1 && out.explorerBand <= 11 ? out.explorerBand : -1
  return out
}

/** Chessground's animation duration for the setting (normal is today's 220 ms). */
export function animationMs(a: Animation, reduced: boolean): number {
  if (reduced || a === 'off') return 0
  return a === 'fast' ? 120 : 220
}
