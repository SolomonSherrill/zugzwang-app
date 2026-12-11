/**
 * UPDATE-1 D (UPDATES.md U9): the required update's overlay in one state (?phase=checking|backing-up|downloading|installing|restarting,
 * &banner=1 for the rules file's own reason), as a beta build below the minimum shows it (RequiredUpdate.svelte), over a sample page
 * so the overlay's cover shows. Sample versions only.
 */
import { mount } from 'svelte'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import RequiredUpdate from '../src/lib/RequiredUpdate.svelte'
import type { RequiredPhase } from '../src/lib/requiredUpdate'
import { REQUIRED_DEFAULT_REASON } from '../src/lib/requiredUpdate'

const q = new URLSearchParams(location.search)
const phase = (q.get('phase') ?? 'downloading') as RequiredPhase
document.getElementById('app')!.innerHTML = '<p style="padding:24px">The app behind the overlay.</p>'
// mounted where the app mounts it: inside the bottom notices' column, a transformed box (shell/NoticeStack.svelte's own styles), so
// the shots prove the cover leaves it for the body (check-D.md 1)
const column = document.createElement('div')
Object.assign(column.style, { position: 'fixed', left: '50%', bottom: '16px', transform: 'translateX(-50%)', zIndex: '1050', width: 'max-content', pointerEvents: 'none' })
document.body.appendChild(column)
mount(RequiredUpdate, {
  target: column,
  props: {
    phase,
    reason: q.get('banner') ? 'Chess.com changed how it names games. This update reads the new names, so your games sync again.' : REQUIRED_DEFAULT_REASON,
    version: phase === 'checking' ? '' : '0.1.0-beta.38',
    current: '0.1.0-beta.36',
    got: 4_100_000,
    total: 10_250_000,
  },
})
