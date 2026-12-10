/** UX-1 B: cold opens per screen (a fresh sidecar each; coldMs from the first request to settled, with the load) */
import type { State } from './ux1Audit.ts'
const S = ['home', 'games', 'play', 'puzzles', 'trainer', 'coach', 'insights', 'analysis', 'friends', 'settings']
const states: State[] = [...S.map((s) => ({ name: 'cold-' + s, url: 'real.html?screen=' + s })), { name: 'cold-review', url: 'real.html?screen=review&game=3761' }]
export default states
