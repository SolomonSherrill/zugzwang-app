/**
 * WEB-1 F (WEB.md Y13b): a report sent from the website. The core checks the text as the app does (report_send's web twin:
 * only a report Zugzwang makes, scrubbed) and answers where to post it; the page posts the text, as it is, the same request the
 * app's core makes (POST /v1/reports, JSON), with no cookie. Its failures say what the app's say.
 */
import { api } from '../api'

export async function sendFromWeb(text: string, post: typeof fetch = fetch): Promise<{ ok: boolean }> {
  const r = (await api.reportSend(text)) as { ok: boolean; post?: string }
  if (r.ok || !r.post) return { ok: r.ok }
  let res: Response
  try {
    res = await post(r.post, { method: 'POST', body: text, headers: { 'Content-Type': 'application/json' }, mode: 'cors', credentials: 'omit' })
  } catch {
    throw new Error("Not sent: Zugzwang's server could not be reached.")
  }
  if (res.status === 429) throw new Error('Not sent: too many reports from this network in the last minute. Try again later.')
  if (!res.ok) throw new Error(`Not sent: Zugzwang's server answered ${res.status}.`)
  return { ok: true }
}
