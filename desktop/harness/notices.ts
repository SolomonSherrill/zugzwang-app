/**
 * FIX-1 E4: the updater's notice in one state (?phase=offer|backing-up|backup-failed|downloading|installing|error), as a beta
 * build shows it (UpdateNotice.svelte), for the run's screenshots. Sample versions only. UPDATE-1 D adds ?phase=ready and
 * ?phase=required-failed, &notes=1 (a line of the release's notes in the offer), &anyway=1 and &report=1 (the failed step's
 * buttons), and ?rules=1 (the rules file's banner and a site's off message under it: RulesNotice.svelte).
 */
import { mount } from 'svelte'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import UpdateNotice from '../src/lib/UpdateNotice.svelte'
import type { UpdatePhase } from '../src/lib/updateFlow'

const q = new URLSearchParams(location.search)
const clicks: string[] = []
;(window as unknown as { __clicks: string[] }).__clicks = clicks
mount(UpdateNotice, {
  target: document.getElementById('app')!,
  props: {
    phase: (q.get('phase') ?? 'offer') as UpdatePhase,
    version: '0.1.0-beta.27',
    current: '0.1.0-beta.26',
    got: 3_200_000,
    total: 9_600_000,
    error: q.get('phase') === 'backup-failed' ? 'disk full' : q.get('phase') === 'error' ? 'the download was interrupted'
      : q.get('phase') === 'required-failed' ? (q.get('anyway') ? 'The backup before the update failed (disk full).'
        : 'The download of 0.1.0-beta.27 failed (the download stopped moving for 60 s).') : '',
    notes: q.get('notes') ? 'Sync can be paused for one site when its format changes, and old versions update by themselves.' : '',
    anyway: !!q.get('anyway'),
    canReport: !!q.get('report'),
    onreport: () => clicks.push('report'),
    // the buttons' calls, for desktop/src/lib/updateNotice.browser.test.ts
    oninstall: () => clicks.push('install'),
    onanyway: () => clicks.push('anyway'),
    onlater: () => clicks.push('later'),
  },
})

if (q.get('rules')) {
  const { rulesState } = await import('../src/lib/rulesState.svelte')
  const { accounts } = await import('../src/lib/settings.svelte')
  const RulesNotice = (await import('../src/lib/RulesNotice.svelte')).default
  accounts.chesscom = 'sample'
  rulesState.status = {
    serial: 6, source: 'kept', key: 'current', issued: '', expires: '', fetch: '', minVersion: '0.1.0-beta.37', offer: null,
    withdrawn: [], version: '0.1.0-beta.38', beta: true, belowMinimum: false,
    banner: 'Lichess is slow to answer today: a sync may take longer than usual.',
    sites: { chesscom: { sync: false, message: 'Chess.com changed its game data, so Sync with Chess.com is paused until we fix it. Your games are safe.' }, lichess: { sync: true, message: '' } },
  }
  const host = document.createElement('div')
  host.className = 'rules-host'
  // the app's notice column (shell/NoticeStack.svelte) holds it at the window's foot; here, the same place
  Object.assign(host.style, { position: 'fixed', left: '16px', bottom: '16px', display: 'flex', flexDirection: 'column', gap: '8px' })
  document.body.appendChild(host)
  mount(RulesNotice, { target: host })
}
