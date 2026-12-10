/**
 * REPORTS-1 C (STATS.md "REPORTS-1", rulings R4-R7; owner 2026-12-10): error reports the user chooses to send. The words the line,
 * the dialog and the switch say, and which reports are offered or sent automatically. The sidecar builds every report's text
 * (zugzwang/core/error_report.py); this side only shows it and passes it back on Send.
 */

/** R6: at most this many reports sent automatically in a session */
export const AUTO_MAX = 10

export const LINE_OFFER = 'Something went wrong.'
export const LINE_SENT = 'Something went wrong. A report was sent.'
export const SEND_A_REPORT = 'Send a report'
export const SEE_WHAT_WAS_SENT = 'See what was sent'
export const DIALOG_TITLE = 'Send a report'
export const DIALOG_LEAD =
  "This is exactly what will be sent to Zugzwang's developer. Nothing else is sent, and nothing identifies you or this computer."
/** "See what was sent" (decided by this run): the same dialog, in the past tense, with Close only */
export const SENT_TITLE = 'What was sent'
export const SENT_LEAD = "This is exactly what was sent to Zugzwang's developer. Nothing else was sent."
export const DEV_NEVER = 'A development build never sends reports.'
export const SENT_THANKS = 'Sent. Thank you.'
export const LINK_LABEL = "Include the game's link"
export const LINK_SUB = "The link opens the game's page, which shows the players' names."
export const SEND_TO_DEVELOPER = 'Send to the developer'
export const SWITCH_LABEL = 'Send error reports automatically'
export const SWITCH_SUB = 'When something goes wrong, send the report without asking. A report holds only what Send a report shows.'

/** "Not sent: <why>" from the sidecar's sentence (which may start with "Not sent:" already) */
export function notSent(why: string): string {
  const w = why.replace(/^Not sent:\s*/i, '').trim()
  return `Not sent: ${w || 'the report could not be sent.'}`
}

/** R4 and R6: what happens to a report: offered once a session, sent without asking when the switch is on (at most AUTO_MAX) */
export class ReportSession {
  private seen = new Set<string>()
  autoSent = 0
  decide(text: string, auto: boolean): 'skip' | 'auto' | 'offer' {
    if (!text || this.seen.has(text)) return 'skip'
    this.seen.add(text)
    if (auto && this.autoSent < AUTO_MAX) {
      this.autoSent += 1
      return 'auto'
    }
    return 'offer'
  }
}

/** An error the sidecar answered with (sidecar.ts marks it): its report, if any, came with the reply */
export interface SidecarError extends Error {
  fromSidecar: true
  report?: string
}
export function isSidecarError(e: unknown): e is SidecarError {
  return e instanceof Error && (e as Partial<SidecarError>).fromSidecar === true
}

/** R4: an error the window caught that is not offered: the sidecar's own (offered with its reply, or deliberate), the browser's
 *  ResizeObserver notice (not an error of the app's), and a script error with no details (another origin's) */
export function ignoredWindowError(e: unknown, message = ''): boolean {
  if (isSidecarError(e)) return true
  const m = e instanceof Error ? e.message : typeof e === 'string' ? e : message
  if (/ResizeObserver loop/.test(m || message)) return true
  return !e && (message === 'Script error.' || message === '')
}

/** the error's kind, message and stack, as report_build takes them */
export function errorParts(e: unknown, message = ''): { kind: string; message: string; stack: string } {
  if (e instanceof Error) return { kind: e.name || 'Error', message: e.message || '', stack: e.stack ?? '' }
  if (typeof e === 'string') return { kind: 'Error', message: e, stack: '' }
  return { kind: 'Error', message: message || String(e), stack: '' }
}
