/** WEB-1b C1: what the core worker says about its start (WorkerTransport's onStatus): waiting for the library while another page
 *  of the site lets go of it, and a start that failed because it never did. Website only. */
export const webStart = $state({ waiting: false, held: false, memory: false })

export function onWorkerStatus(event: string, data: Record<string, unknown>): void {
  if (event === 'web_progress' && data.stage === 'library-wait') webStart.waiting = true
  else if (event === 'web_progress' && data.stage === 'library-free') webStart.waiting = false
  else if (event === 'web_ready') {
    webStart.waiting = false
    // DESIGN-1 C5 (DS-G 2): the browser gave no private file system (private browsing): the library is in memory
    webStart.memory = !!data.memoryWhy
  }
  else if (event === 'web_fatal') {
    webStart.waiting = false
    if (data.held) webStart.held = true
  }
}
