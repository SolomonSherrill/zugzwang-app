/** The sidecar's friends_ methods (FRIENDS-1 C; sidecar/main.py "Friends"). A refusal by the Friends
 *  server arrives as {error: {code, message}} and is raised as FriendsError, so a screen can say what
 *  happened (a taken handle, no connection) instead of a stack trace. */
import { rpc } from '../api'

export class FriendsError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message)
  }
}

/** a deferred friends_ answer: the result, or the server's refusal raised as FriendsError */
async function call<T>(p: Promise<T>): Promise<T> {
  const out = (await p) as T & { error?: { code: string; message: string } }
  if (out && typeof out === 'object' && 'error' in out && out.error) throw new FriendsError(out.error.code, out.error.message)
  return out as T
}

export type Site = 'chesscom' | 'lichess'
export interface Linked {
  site: Site
  username: string
  verified?: boolean
}
export interface FriendsStatus {
  enabled: boolean
  configured: boolean
  server: string | null
  keystore: { kind: string; label: string; available: boolean }
  signedIn: boolean
  handle: string | null
  /** shareGames: the stored value of the hidden sharing switch, unused (BETA-6 ruling SG1) */
  settings: { shareGames: boolean; appearOffline: boolean; chatEnabled: boolean }
  ratingSource: { source: string; url: string; retrieved: string }
}
export interface ListRating {
  speed: string
  rating: number
  approx: boolean
  lichess?: number
}
export interface Record3 {
  games: number
  won: number
  drawn: number
  lost: number
  score: number | null
}
export interface Friend {
  handle: string
  since: number
  online: boolean
  last_seen: number | null
  linked: Linked[]
  ratings: ListRating[]
  record: Record3
  lastGame: string | null
  hasData: boolean
}
export interface FriendRequest {
  id: number
  handle: string
  created: number
}
export interface FriendsList {
  server_time: number
  friends: Friend[]
  incoming: FriendRequest[]
  outgoing: FriendRequest[]
  blocked: { handle: string; created: number }[]
}
export interface Rating {
  site: Site
  speed: string
  rating: number
  games: number
  delta30: number | null
  estimate: number | null
  /** the sparkline: ratings over the last 30 days, in game order; [] for no line (FRIENDS-1B D) */
  spark: number[]
}
export type Outcome = 'won' | 'drawn' | 'lost'
export interface TogetherGame {
  id: number
  site: Site
  where: string
  result: Outcome | null
  /** your colour in the game (its square, FRIENDS-1B D) */
  color: 'white' | 'black' | null
  time_control: string | null
  opening: string | null
  eco: string | null
  ended_at: string | null
}
export interface OpeningRow extends Record3 {
  opening: string
  eco: string | null
}
export interface RecentGame {
  id: number
  site: Site
  where: string
  result: Outcome | null
  white: string | null
  black: string | null
  white_elo: number | null
  black_elo: number | null
  player: string
  opening: string | null
  eco: string | null
  time_control: string | null
  ended_at: string | null
}
export interface Split {
  games: number
  pct: number
  by: { mate: number; resigned: number; time: number; other: number }
}
export interface Profile {
  friend: Friend
  ratings: Rating[]
  listRatings: ListRating[]
  record: Record3
  together: TogetherGame[]
  scouting: { asWhite: OpeningRow[]; vsE4: OpeningRow[]; vsD4: OpeningRow[]; games: number; sites: Record<string, number>; oldest: string | null }
  bySpeed: ({ speed: string } & Record3)[]
  endings: { games: number; draws: { games: number; pct: number }; won: Split; lost: Split }
  recent: RecentGame[]
  recentTotal: number
  data: { fetchedAt: string | null; stale: boolean; fetching: boolean; complete: boolean; oldest: string | null }
}
export interface FriendGame {
  id: number
  site: Site
  white: string | null
  black: string | null
  whiteElo: number | null
  blackElo: number | null
  result: string | null
  opening: string | null
  eco: string | null
  endedAt: string | null
  timeControl: string | null
  startFen: string
  moves: string[]
}
export type Mine = Partial<Record<Site, string>>
/** The pending Chess.com link (BETA-5 ruling K3; core/friends/chesscom_link.py): "code" until the first
 *  check, "waiting" while Chess.com has not shown it (checked every 15 minutes while the app is open),
 *  "expired" after its 24 hours, "linked" once found (until the message is dismissed). */
export interface ChesscomLink {
  state: 'none' | 'code' | 'waiting' | 'expired' | 'linked'
  username?: string | null
  code?: string | null
  /** Unix ms */
  expires?: number | null
  lastCheck?: number | null
  nextCheck?: number | null
  /** why the last check got no answer (Chess.com unreachable, …); null when it simply found no code */
  error?: string | null
  /** a check was already running, so this call made none */
  checking?: boolean
  /** Check now can be pressed again at this time (Unix ms; FRIENDS.md ruling Z4: once every 30 s); null when it can now */
  checkNowAt?: number | null
  verified?: boolean
}

// ── FRIENDS-2: challenges and live games (core/friends/live.py; server/README.md "Live games") ──────────

export type TimeControl = '1+0' | '2+1' | '3+0' | '3+2' | '5+0' | '5+3' | '10+0' | '10+5' | '15+10' | '30+0'
/** the ten live time controls of ruling C1, grouped as the mockups list them */
export const TIME_CONTROLS: { group: string; tcs: TimeControl[] }[] = [
  { group: 'Bullet', tcs: ['1+0', '2+1'] },
  { group: 'Blitz', tcs: ['3+0', '3+2', '5+0', '5+3'] },
  { group: 'Rapid', tcs: ['10+0', '10+5', '15+10'] },
  { group: 'Classical', tcs: ['30+0'] },
]
export type Colour = 'white' | 'black'
export type AskedColour = Colour | 'random'
export interface Challenge {
  id: string
  from_handle: string
  to_handle: string
  tc: TimeControl
  /** the colour the challenger asked for */
  colour: AskedColour
  created: number
  expires: number
  rematch_of: string | null
}
export interface LiveGameRow {
  id: string
  white_handle: string
  black_handle: string
  tc: string
  status: 'live' | 'over'
  created: number
}
export interface LiveSnapshot {
  connected: boolean
  challenges: Challenge[]
  games: LiveGameRow[]
}
export interface StartRating {
  rating: number | null
  estimated: boolean
  site?: Site | null
  speed?: string
}
export type StartRatings = Record<Colour, StartRating | null>
export interface GameState {
  t: 'state'
  id: string
  you: Colour
  white: { handle: string; linked: Linked[] }
  black: { handle: string; linked: Linked[] }
  tc: TimeControl
  speed: 'bullet' | 'blitz' | 'rapid'
  created: number
  ended: number | null
  moves: string[]
  sans: string[]
  fen: string
  turn: Colour
  status: 'waiting' | 'playing' | 'over'
  result: '1-0' | '0-1' | '1/2-1/2' | '*' | null
  termination: string | null
  termination_text: string | null
  winner: Colour | null
  /** each side's time left at server_time */
  clock: Record<Colour, number>
  running: Colour | null
  server_time: number
  first_deadline: number | null
  draw_offer: Colour | null
  can_offer_draw: boolean
  /** when you may claim the win or call a draw (P1), or null */
  claim_at: number | null
  opponent: { connected: boolean; gone_since: number | null; chat_on: boolean }
  chat_on: boolean
  chat_blocked: boolean
  muted: boolean
  rematch_from: Colour | null
  acked: boolean
  pgn: string | null
}
export interface ChatLine {
  from: Colour
  handle: string
  text: string
  at: number
}
export interface LiveGameView {
  id: string
  state: GameState | null
  chat: ChatLine[]
  ratings: StartRatings | null
  savedGameId: number | null
  connected: boolean
}
export type GameMessage =
  | { t: 'move'; uci: string; ply: number }
  | { t: 'resign' | 'draw_offer' | 'draw_accept' | 'draw_decline' | 'claim_win' | 'call_draw' | 'sync' }
  | { t: 'chat'; text: string }
  | { t: 'mute'; on: boolean }

export const friendsApi = {
  status: () => rpc.friends_status<FriendsStatus>(),
  checkHandle: (handle: string) =>
    call(rpc.friends_check_handle<{ handle: string; available: boolean; reason: 'invalid' | 'reserved' | 'taken' | null }>({ handle })),
  signup: (p: { handle: string; ageConfirmed: boolean; termsAccepted: boolean }) =>
    call(rpc.friends_signup<{ handle: string; recoveryCode: string }>(p)),
  recoveryCode: () => rpc.friends_recovery_code<{ code: string }>(),
  recover: (code: string) => call(rpc.friends_recover<{ handle: string }>({ code })),
  me: () => call(rpc.friends_me<{ handle: string; created: number; appear_offline: boolean; linked: Linked[] }>()),
  list: (mine: Mine) => call(rpc.friends_list<FriendsList>({ mine })),
  request: (handle: string) => call(rpc.friends_request<{ status: 'sent' | 'friends'; handle: string }>({ handle })),
  answer: (id: number, accept: boolean) => call(rpc.friends_answer<{ status: string }>({ id, accept })),
  cancel: (id: number) => call(rpc.friends_cancel<{ status: string }>({ id })),
  remove: (handle: string) => call(rpc.friends_remove<{ status: string }>({ handle })),
  block: (handle: string) => call(rpc.friends_block<{ status: string }>({ handle })),
  unblock: (handle: string) => call(rpc.friends_unblock<{ status: string }>({ handle })),
  appearOffline: (on: boolean) => call(rpc.friends_appear_offline<{ appear_offline: boolean }>({ on })),
  setSettings: (p: { chatEnabled?: boolean }) => rpc.friends_set_settings<FriendsStatus>(p),
  linkLichess: () => call(rpc.friends_link_lichess<{ site: 'lichess'; username: string; verified: boolean }>()),
  chesscomStart: (username: string) =>
    call(rpc.friends_chesscom_start<ChesscomLink & { site: 'chesscom'; username: string; code: string; field: string; expires: number }>({ username })),
  /** Check / Check now: one check of the pending link */
  chesscomVerify: (username: string) => call(rpc.friends_chesscom_verify<ChesscomLink>({ username })),
  chesscomLink: () => rpc.friends_chesscom_link<ChesscomLink>(),
  chesscomCancel: () => call(rpc.friends_chesscom_cancel<ChesscomLink>()),
  /** the sidecar writes the recovery code to the path the save dialog chose (BETA-5 B) */
  saveRecovery: (path: string) => call(rpc.friends_save_recovery<{ path: string }>({ path })),
  unlink: (site: Site) => call(rpc.friends_unlink<{ status: string }>({ site })),
  deleteAccount: () => call(rpc.friends_delete_account<{ deleted: boolean; friendGamesDeleted?: number }>()),
  profile: (handle: string, mine: Mine, recentLimit = 10, recentOffset = 0, refresh = true) =>
    call(rpc.friends_profile<Profile>({ handle, mine, recentLimit, recentOffset, refresh })),
  refresh: (handle: string, older = false) => rpc.friends_refresh<{ started: boolean }>({ handle, older }),
  game: (id: number) => rpc.friends_game<FriendGame>({ id }),
  // FRIENDS-2
  live: () => rpc.friends_live<LiveSnapshot>(),
  challenge: (handle: string, tc: TimeControl, colour: AskedColour) =>
    call(rpc.friends_challenge<{ challenge: Challenge }>({ handle, tc, colour })),
  challengeAnswer: (id: string, accept: boolean) =>
    call(rpc.friends_challenge_answer<{ game?: LiveGameRow; status?: string }>({ id, accept })),
  challengeCancel: (id: string) => call(rpc.friends_challenge_cancel<{ status: string }>({ id })),
  liveGame: (id: string) => rpc.friends_live_game<LiveGameView>({ id }),
  gameSend: (id: string, msg: GameMessage) => call(rpc.friends_game_send<{ sent: boolean }>({ id, msg })),
  gameClose: (id: string) => rpc.friends_game_close<{ ok: boolean }>({ id }),
  rematch: (id: string) => call(rpc.friends_rematch<{ challenge: Challenge }>({ id })),
  ratings: (handle: string, tc: TimeControl) =>
    call(rpc.friends_ratings<{ you: StartRating; them: StartRating }>({ handle, tc })),
  opening: (id: string) => rpc.friends_opening<{ eco: string | null; name: string | null }>({ id }),
}
