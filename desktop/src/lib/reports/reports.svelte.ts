/**
 * REPORTS-1 C (STATS.md "REPORTS-1", R4-R7): the reports offered this session, the quiet line (the latest one), each failed
 * screen's offer, and the dialog. startReports() (App.svelte) listens for the sidecar's reports and the window's errors.
 */
import { api, sidecar } from '../api'
import { BETA } from '../build'
import { PLATFORM } from '../platform'
import { sendFromWeb } from './webSend'
import { prefs } from '../prefs.svelte'
import { accounts } from '../settings.svelte'
import { ReportSession, errorParts, ignoredWindowError, notSent } from './reportsModel'

export interface Offer {
  text: string
  canSend: boolean
  sent: boolean
}
export interface FlagArgs {
  kind: string
  shown: string
  note: string
  gameId: number | null
  ply: number | null
  label: string | null
}
export interface ReportDialog {
  text: string
  canSend: boolean
  /** sending, then sent or failed (why) */
  state: 'idle' | 'sending' | 'sent' | 'failed'
  why: string
  /** "See what was sent": the text only, Close */
  viewOnly: boolean
  /** Flag this → Send to the developer: the flag, whether the game has a page, the checkbox */
  flag: FlagArgs | null
  linkAvailable: boolean
  includeLink: boolean
  /** the text is being rebuilt for the checkbox: Send and the box wait for it (R7: the link never goes unticked) */
  refreshing: boolean
  /** the offer it came from, marked sent when it is */
  offer: Offer | null
}

export const reports = $state<{ line: Offer | null; screens: Record<string, Offer>; dialog: ReportDialog | null }>({
  line: null,
  screens: {},
  dialog: null,
})

const session = new ReportSession()
let canSendCache: Promise<boolean> | null = null

/** the report sent: by the core (the app), or (WEB-1 F) checked by the core and posted by the page (the website) */
const send = (text: string) => (PLATFORM === 'web' ? sendFromWeb(text) : api.reportSend(text))

function usernames(): string[] {
  return [accounts.chesscom, accounts.lichess].filter((u) => !!u)
}

function canSend(): Promise<boolean> {
  const p =
    canSendCache ??
    api.reportStatus().then(
      (r) => r.canSend,
      () => {
        canSendCache = null
        return false
      },
    )
  canSendCache = p
  return p
}

/** R4/R6: offer a report (the latest on the line, or under its failed screen), or send it when the switch is on */
export async function offer(text: string, can: boolean, screen?: string): Promise<void> {
  const d = session.decide(text, BETA && prefs.sendReports && can)
  if (d === 'skip') return
  const o: Offer = { text, canSend: can, sent: false }
  if (d === 'auto') {
    try {
      await send(text)
      o.sent = true
    } catch {
      // not sent: offered as if the switch were off
    }
  }
  if (screen) reports.screens[screen] = o
  else reports.line = o
}

/** a sidecar method's reply carried a report (an exception that was not a deliberate one) */
export async function offerSidecar(text: string): Promise<void> {
  await offer(text, await canSend())
}

/** an error the webview caught: a screen that failed while drawing, or one caught nowhere else ('app') */
export async function offerWebview(e: unknown, screen?: string, message = ''): Promise<void> {
  if (!screen && ignoredWindowError(e, message)) return
  const p = errorParts(e, message)
  try {
    const r = await api.reportBuild({ where: screen ? 'screen' : 'app', screen: screen ?? '', ...p, usernames: usernames() })
    await offer(r.text, r.canSend, screen)
  } catch {
    // the sidecar is down too: nothing to offer (the console has the error)
  }
}

export function dismissLine(): void {
  reports.line = null
}

export function openOffer(o: Offer): void {
  reports.dialog = { text: o.text, canSend: o.canSend, state: o.sent ? 'sent' : 'idle', why: '', viewOnly: o.sent, flag: null, linkAvailable: false, includeLink: false, refreshing: false, offer: o }
}

/** R7: Flag this → "Send to the developer": the flag's text, the link off */
export async function openFlag(f: FlagArgs): Promise<void> {
  const r = await api.flagReport({ ...f, includeLink: false, usernames: usernames() })
  reports.dialog = { text: r.text, canSend: r.canSend, state: 'idle', why: '', viewOnly: false, flag: f, linkAvailable: r.linkAvailable, includeLink: false, refreshing: false, offer: null }
}

export async function setIncludeLink(on: boolean): Promise<void> {
  const d = reports.dialog
  if (!d?.flag) return
  if (d.refreshing) return
  d.includeLink = on
  d.refreshing = true
  try {
    const r = await api.flagReport({ ...d.flag, includeLink: on, usernames: usernames() })
    d.text = r.text
  } catch (e) {
    // the text could not be rebuilt: the box goes back to what the text holds
    d.includeLink = !on
    d.state = 'failed'
    d.why = notSent(e instanceof Error ? e.message : String(e))
  } finally {
    d.refreshing = false
  }
}

export async function sendDialog(): Promise<void> {
  const d = reports.dialog
  if (!d || !d.canSend || d.refreshing || d.state === 'sending' || d.state === 'sent') return
  d.state = 'sending'
  try {
    await send(d.text)
    d.state = 'sent'
    if (d.offer) d.offer.sent = true
  } catch (e) {
    d.state = 'failed'
    d.why = notSent(e instanceof Error ? e.message : String(e))
  }
}

export function closeDialog(): void {
  const d = reports.dialog
  reports.dialog = null
  // the line goes once its report was sent from the dialog
  if (d?.offer && d.offer.sent && reports.line?.text === d.offer.text && d.state === 'sent' && !d.viewOnly) reports.line = null
}

let started = false
/** App.svelte, once: the sidecar's reports and the window's errors (R4) */
export function startReports(): () => void {
  if (started) return () => {}
  started = true
  const off = sidecar.onReport((text) => void offerSidecar(text))
  // the Settings usernames, for the reports the sidecar builds itself (an exception's): given at start and whenever they change
  const offNames = $effect.root(() => {
    $effect(() => {
      const u = usernames()
      void api.reportNames(u).catch(() => {})
    })
  })
  // ... and again to a sidecar started anew (a restart forgets them)
  let was = sidecar.status
  const offStatus = sidecar.onStatus((s) => {
    if (s === 'up' && was !== 'up') void api.reportNames(usernames()).catch(() => {})
    was = s
  })
  const onError = (ev: ErrorEvent) => void offerWebview(ev.error, undefined, ev.message)
  const onRejection = (ev: PromiseRejectionEvent) => void offerWebview(ev.reason)
  addEventListener('error', onError)
  addEventListener('unhandledrejection', onRejection)
  return () => {
    started = false
    off()
    offNames()
    offStatus()
    removeEventListener('error', onError)
    removeEventListener('unhandledrejection', onRejection)
  }
}

/** tests: a new session */
export function resetReports(): void {
  reports.line = null
  reports.screens = {}
  reports.dialog = null
  canSendCache = null
  Object.assign(session, new ReportSession())
}
