/**
 * OPEN-6 C: what the Openings tabs keep while the app runs: the tab chosen (null: the rule, Your repertoire once one is saved),
 * Explore's colour and a Find one filter. Coming back from an opening's page returns to them.
 */
import type { Color } from '../api'
import type { OpeningsTab } from './repertoireModel'

export const kept = $state<{
  tab: OpeningsTab | null
  exploreColor: Color
  at: { uci: string[]; text: string } | null
  /** CHECK-1 C: the Standard book's download was cancelled: Openings offers its button instead of starting it again */
  bookCancelled: boolean
}>({
  tab: null,
  exploreColor: 'white',
  at: null,
  bookCancelled: false,
})
