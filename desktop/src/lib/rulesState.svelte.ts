/**
 * UPDATE-1 (UPDATES.md U7, U9): the rules file in force, as the launch read it (UpdateCheck.svelte asks the sidecar, fetching first),
 * for the notices: the banner and the message of a site whose Sync is off. Null until read, and in a build that never reads it.
 */
import type { RulesStatus } from './api'

export const rulesState = $state<{ status: RulesStatus | null; dismissed: string[] }>({ status: null, dismissed: [] })

/** the lines to show: the banner, then each site the user syncs whose switch is off (its message) */
export function rulesLines(s: RulesStatus | null, accounts: { chesscom: string; lichess: string }, dismissed: string[]): string[] {
  if (!s) return []
  const out: string[] = []
  if (s.banner) out.push(s.banner)
  for (const site of ['chesscom', 'lichess'] as const) {
    const st = s.sites?.[site]
    if (st && !st.sync && accounts[site] && st.message) out.push(st.message)
  }
  return out.filter((l) => !dismissed.includes(l))
}
