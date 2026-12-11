// UPDATE-1 B1 (UPDATES.md U10): drive an installed Zugzwang's own updater on a Windows runner and say what it does.
// The app is started with WebView2's remote debugging port (WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS); this script reads the page over the
// DevTools protocol: the console (the updater's own warnings), the update notice's text, then presses "Update and restart" as a tester
// would, and follows the notice until the app exits. Never run on a person's machine: CI only (.github/workflows/windows-tests.yml).
// Usage: node tools/win_update_probe.mjs <port> <seconds to wait for the notice> <label>
const [port = '9222', waitS = '90', label = 'app'] = process.argv.slice(2)
const t0 = Date.now()
const ts = () => ((Date.now() - t0) / 1000).toFixed(1).padStart(6) + 's'
const log = (...a) => console.log(ts(), '[' + label + ']', ...a)

async function target() {
  for (let i = 0; i < 120; i++) {
    try {
      const list = await (await fetch('http://127.0.0.1:' + port + '/json')).json()
      const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl)
      if (page) return page
    } catch {}
    await new Promise((r) => setTimeout(r, 1000))
  }
  return null
}

const page = await target()
if (!page) {
  log('NO DEVTOOLS TARGET on port ' + port + ' within 120 s (the app did not start, or WebView2 ignored the argument)')
  process.exit(3)
}
log('page', page.url)
const ws = new WebSocket(page.webSocketDebuggerUrl)
let id = 0
const pending = new Map()
let closed = false
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) {
    pending.get(m.id)(m)
    pending.delete(m.id)
  } else if (m.method === 'Runtime.consoleAPICalled') {
    const text = m.params.args.map((a) => a.value ?? a.description ?? '').join(' ')
    log('console.' + m.params.type + ':', text.slice(0, 400))
  } else if (m.method === 'Runtime.exceptionThrown') {
    log('exception:', JSON.stringify(m.params.exceptionDetails).slice(0, 400))
  } else if (m.method === 'Log.entryAdded') {
    log('log.' + m.params.entry.level + ':', String(m.params.entry.text).slice(0, 400))
  }
}
ws.onclose = () => {
  closed = true
  log('DevTools connection closed (the app or its webview exited)')
}
await new Promise((r, j) => ((ws.onopen = r), (ws.onerror = j)))
const send = (method, params = {}) =>
  new Promise((r) => {
    if (closed) return r({ closed: true })
    const n = ++id
    pending.set(n, r)
    ws.send(JSON.stringify({ id: n, method, params }))
    setTimeout(() => pending.has(n) && (pending.delete(n), r({ timeout: true })), 10000)
  })
const evaluate = async (expr) => (await send('Runtime.evaluate', { expression: expr, returnByValue: true }))?.result?.result?.value
await send('Runtime.enable')
await send('Log.enable')

const NOTICE = "(document.querySelector('.update')||{}).innerText||''"
let last = ''
let clicked = false
const deadline = Date.now() + Number(waitS) * 1000
while (!closed && Date.now() < deadline + 600_000) {
  const text = String((await evaluate(NOTICE)) ?? '').replace(/\s+/g, ' ').trim()
  if (text !== last) {
    log('notice:', JSON.stringify(text))
    last = text
  }
  if (!clicked && /available/.test(text)) {
    const r = await evaluate("(()=>{const b=[...document.querySelectorAll('.update button')].find(b=>/Update and restart/.test(b.innerText));if(!b)return 'no button';b.click();return 'clicked'})()")
    log('press "Update and restart":', r)
    clicked = r === 'clicked'
  }
  if (!clicked && Date.now() > deadline) {
    const body = String((await evaluate('document.body.innerText')) ?? '').replace(/\s+/g, ' ').slice(0, 600)
    log('NO UPDATE OFFER within ' + waitS + ' s; the page reads:', JSON.stringify(body))
    break
  }
  await new Promise((r) => setTimeout(r, 500))
}
if (!closed) log('the app is still running at the end')
try { ws.close() } catch {}
process.exit(0)
