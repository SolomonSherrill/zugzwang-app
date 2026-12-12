/** WEB-0 B1 (WEB.md "WEB-0", B1): the capabilities layer. One Svelte app, two builds: the desktop app (Tauri over the Python
 *  sidecar) and the website (the same core in a worker under Pyodide, `vite build --mode web`). What each platform can do
 *  decides what the shell offers: the sidebar's sections and the Settings sections come from here, never from a list kept in a
 *  screen. `__PLATFORM__` is injected by `vite.config.ts` ("web" only for `--mode web`); read it from here.
 *
 *  The desktop's lists are exactly the ones the sidebar and Settings showed before this layer (platform.test.ts holds them). The
 *  website's: the design's four sections (Home, Games, Practice, Puzzles; Practice is the Coach screen, named for what it holds on
 *  the web) and, with no "Settings on the web" in the repository to follow, the Settings sections that need nothing the browser
 *  lacks (decided for the owner, WEB-0 report: no engine choice, the lite engine is the site's; no book download, the book is read
 *  where it is served; no Friends, Humanlike model or Backups yet). */
import type { NavRoute } from './shell/Sidebar.svelte'

declare const __PLATFORM__: string

export type Platform = 'desktop' | 'web'
export const PLATFORM: Platform = typeof __PLATFORM__ === 'string' && __PLATFORM__ === 'web' ? 'web' : 'desktop'

export type SettingsSection =
  | 'accounts' | 'sync' | 'engine' | 'book' | 'appearance' | 'boardPlay' | 'review' | 'sound' | 'friends' | 'maia' | 'backups'
  | 'tour' | 'about' | 'library'

export interface NavEntry {
  route: NavRoute
  label: string
}

export interface Capabilities {
  platform: Platform
  /** the sidebar's sections, in order (the trainer only where a build shows it: Sidebar's showOpenings) */
  nav: NavEntry[]
  /** the sidebar's foot: Friends */
  friends: boolean
  /** Settings' sections, in order */
  settings: SettingsSection[]
  /** the engine the platform analyses with: the app's Stockfish 18, or the site's Stockfish 18 lite */
  engine: 'full' | 'lite'
}

const DESKTOP: Capabilities = {
  platform: 'desktop',
  nav: [
    { route: 'home', label: 'Home' },
    { route: 'play', label: 'Play' },
    { route: 'puzzles', label: 'Puzzles' },
    { route: 'trainer', label: 'Openings' },
    { route: 'coach', label: 'Coach' },
    { route: 'games', label: 'Games' },
    // ANALYSIS-1 ruling 1: its own section, after Games
    { route: 'analysis', label: 'Analysis' },
    { route: 'insights', label: 'Insights' },
  ],
  friends: true,
  settings: ['accounts', 'sync', 'engine', 'book', 'appearance', 'boardPlay', 'review', 'sound', 'friends', 'maia', 'backups', 'tour',
    'about'],
  engine: 'full',
}

const WEB: Capabilities = {
  platform: 'web',
  nav: [
    { route: 'home', label: 'Home' },
    { route: 'games', label: 'Games' },
    { route: 'coach', label: 'Practice' },
    { route: 'puzzles', label: 'Puzzles' },
  ],
  friends: false,
  // WEB-1 E: the prompt's order (Accounts, Game sync, Appearance, Board and play, Review, Sound, Getting started, Your library,
  // About); Your library (WEB-1 D: download, import, delete everything on this browser) was after Game sync
  settings: ['accounts', 'sync', 'appearance', 'boardPlay', 'review', 'sound', 'tour', 'library', 'about'],
  engine: 'lite',
}

export function capabilitiesFor(p: Platform): Capabilities {
  return p === 'web' ? WEB : DESKTOP
}

export const capabilities: Capabilities = capabilitiesFor(PLATFORM)

/** Whether *route* is one this platform offers (Settings always is; Review opens from Games). */
export function offers(c: Capabilities, route: string): boolean {
  return route === 'settings' || route === 'review' || route === 'welcome' || c.nav.some((n) => n.route === route)
    || (route === 'friends' && c.friends)
}
