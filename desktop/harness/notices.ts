/**
 * FIX-1 E4: the updater's notice in one state (?phase=offer|backing-up|backup-failed|downloading|installing|error), as a beta
 * build shows it (UpdateNotice.svelte), for the run's screenshots. Sample versions only.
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
    error: q.get('phase') === 'backup-failed' ? 'disk full' : q.get('phase') === 'error' ? 'the download was interrupted' : '',
    // the buttons' calls, for desktop/src/lib/updateNotice.browser.test.ts
    oninstall: () => clicks.push('install'),
    onanyway: () => clicks.push('anyway'),
    onlater: () => clicks.push('later'),
  },
})
