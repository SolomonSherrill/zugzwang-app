/* WEB-0: the developer page's client. `window.dev` is the web twin of the desktop's transport (desktop/src/lib/sidecar.ts)
 * in its plainest form: request(method, params) -> promise, events to listeners; plus the measurements' helpers. */
'use strict'
;(function () {
  const worker = new Worker('core.worker.js' + location.search, { type: 'module' })
  // WEB-0b X4: the full engine is downloaded by the page (its network settings apply: X8) and handed to the worker
  const q = new URLSearchParams(location.search)
  const full = q.get('engine') === 'full' && q.get('download') !== 'worker'
  const base = /^threads:/.test(q.get('layout') || '') ? 'stockfish-18' : 'stockfish-18-single'
  const downloadState = { progress: null, result: null, error: null }
  const download = !full ? Promise.resolve(null) : self.zugzwangEngineStore.load(base, { onProgress: (p) => { downloadState.progress = p } })
    .then((r) => {
      downloadState.result = { fromCache: r.fromCache, bytes: r.downloadedBytes, ms: r.ms, sha256: r.sha256, parts: r.manifest.parts.length,
        total: r.manifest.bytes, by: 'page' }
      worker.postMessage({ webEngineBinary: r.bytes.buffer, download: downloadState.result }, [r.bytes.buffer])
      return downloadState.result
    }, (e) => { downloadState.error = String(e && e.message || e); throw e })
  let nextId = 1
  const pending = new Map()
  const listeners = new Set()
  const events = []
  let readyResolve, readyReject
  const ready = new Promise((r, j) => { readyResolve = r; readyReject = j })
  worker.onmessage = (e) => {
    const m = e.data
    if (m && m.id != null && pending.has(m.id)) {
      const { resolve, reject, t0 } = pending.get(m.id)
      pending.delete(m.id)
      m.ms = performance.now() - t0
      if (m.error) reject(Object.assign(new Error(m.error.message), { reply: m })); else resolve(m.result)
      return
    }
    if (m && m.event) {
      events.push({ t: performance.now(), event: m.event })
      if (m.event === 'web_ready') readyResolve(m.data)
      if (m.event === 'web_fatal') readyReject(new Error(m.data.message))
      if (m.event === 'web_fatal') console.error('web_fatal', m.data)
      for (const f of listeners) f(m)
    }
  }
  worker.onerror = (e) => {
    readyReject && readyReject(new Error('worker error: ' + (e.message || e)))
    const m = { event: 'web_fatal', data: { message: 'worker error: ' + (e.message || e) + ' at ' + e.filename + ':' + e.lineno } }
    console.error(m.data.message)
    events.push({ t: performance.now(), event: m.event, data: m.data })
    for (const f of listeners) f(m)
  }
  function request(method, params) {
    const id = nextId++
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject, t0: performance.now() })
      worker.postMessage({ id, method, params: params || {} })
    })
  }
  function on(f) { listeners.add(f); return () => listeners.delete(f) }
  function raw(msg) { worker.postMessage(msg) }
  /** One game brought in and reviewed; with `probe`, a request's round trip every `probe` ms while it runs (C7). */
  async function review(pgn, depth, probe) {
    const imp = await request('import_pgn', { pgn })
    const gameId = imp.gameId
    const t0 = performance.now()
    const waits = []
    let timer = null
    const done = new Promise((resolve, reject) => {
      const off = on((m) => {
        if (m.event === 'analysis_done' && m.data.gameId === gameId) { off(); resolve(m.data) }
        if ((m.event === 'analysis_error' || m.event === 'web_fatal') && (!m.data.gameId || m.data.gameId === gameId)) { off(); reject(new Error(JSON.stringify(m.data))) }
      })
    })
    const started = await request('analyze_game', { game_id: gameId, depth })
    if (probe) {
      timer = setInterval(() => { const s = performance.now(); request('ping').then(() => waits.push(performance.now() - s)) }, probe)
    }
    const summary = await done
    const seconds = (performance.now() - t0) / 1000
    if (timer) clearInterval(timer)
    const game = await request('get_game', { game_id: gameId, run_id: started.runId })
    const labels = ((game.analysis && game.analysis.moves) || []).map((a) => a.classification)
    return { gameId, runId: started.runId, depth, seconds, plies: labels.length, labels, waits, summary }
  }
  window.dev = { request, on, raw, events, ready, review, download, downloadState }

  const status = document.getElementById('status')
  if (status) {
    ready.then((d) => { status.textContent = 'Ready (' + Math.round(d.ms) + ' ms, storage ' + d.storage + ', Pyodide ' + d.pyodide + ')'; document.getElementById('go').disabled = false })
    document.getElementById('go').onclick = async () => {
      const out = document.getElementById('out')
      out.textContent = 'Reviewing…'
      try {
        const r = await review(document.getElementById('pgn').value, Number(document.getElementById('depth').value))
        out.textContent = JSON.stringify({ seconds: r.seconds, plies: r.plies, labels: r.labels.join(' ') }, null, 1)
      } catch (e) { out.textContent = String(e) }
    }
  }
})()
