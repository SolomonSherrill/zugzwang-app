// WEB-0 B5 (WEB.md W7): a local static server for the website's files, with HTTP Range support (the data on demand reads by
// range) and Cloudflare Pages' default caching (ETag, "public, max-age=0, must-revalidate"), so a cached load revalidates as on
// Pages. --isolate adds the cross-origin isolation headers. Every request is logged as one JSON line (path, status, bytes,
// range) to --log, which the measurements read (requests and bytes per load or lookup).
//
//   node desktop/web/serve.mjs <root> [--port 8787] [--log file] [--isolate] [--extra /data=<dir>]
import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import crypto from 'node:crypto'

const args = process.argv.slice(2)
const root = path.resolve(args[0] || '.')
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const port = Number(opt('--port', 8787))
const logFile = opt('--log', null)
const isolate = args.includes('--isolate')
// A missing file, as Cloudflare Pages answers it (WEB-1c C5, WEB.md V9): the nearest 404.html up the path, with the status 404
// (the site has one at its root). With no 404.html anywhere: --pages answers as Pages then does, the root's index.html with 200
// (WEB-1b B: the site before C5), and without --pages an empty 404.
const pagesLike = args.includes('--pages')
function notFoundPage(urlPath) {
  for (let d = path.posix.dirname(urlPath); ; d = path.posix.dirname(d)) {
    const f = path.join(root, d, '404.html')
    if (f.startsWith(root) && fs.existsSync(f)) return f
    if (d === '/' || d === '.') return null
  }
}
const extras = []
args.forEach((a, i) => { if (a === '--extra') { const [p, d] = args[i + 1].split('='); extras.push([p, path.resolve(d)]) } })
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.cjs': 'text/javascript',
  '.wasm': 'application/wasm', '.json': 'application/json', '.zip': 'application/zip', '.whl': 'application/zip',
  '.txt': 'text/plain; charset=utf-8', '.css': 'text/css', '.bin': 'application/octet-stream', '.zex': 'application/octet-stream',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' }

function log(rec) { if (logFile) fs.appendFileSync(logFile, JSON.stringify(rec) + '\n') }

function resolve(urlPath) {
  for (const [prefix, dir] of extras) {
    if (urlPath.startsWith(prefix + '/')) return path.join(dir, urlPath.slice(prefix.length + 1))
  }
  return path.join(root, urlPath)
}

function notFound(req, res, p, t0) {
  const nf = notFoundPage(p)
  if (nf) {
    const html = fs.readFileSync(nf)
    const h = { 'Content-Type': 'text/html; charset=utf-8', 'Content-Length': html.length, 'Cache-Control': 'no-store' }  // as Pages sends it
    if (isolate) { h['Cross-Origin-Opener-Policy'] = 'same-origin'; h['Cross-Origin-Embedder-Policy'] = 'require-corp' }
    res.writeHead(404, h)
    res.end(req.method === 'HEAD' ? undefined : html)
    log({ path: p, status: 404, bytes: html.length, page: path.relative(root, nf), t: t0 })
    return
  }
  if (pagesLike) {
    const html = fs.readFileSync(path.join(root, 'index.html'))
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Content-Length': html.length })
    res.end(req.method === 'HEAD' ? undefined : html)
    log({ path: p, status: 200, bytes: html.length, fallback: 'index.html', t: t0 })
    return
  }
  res.writeHead(404); res.end(); log({ path: p, status: 404, bytes: 0, t: t0 })
}

http.createServer((req, res) => {
  const t0 = Date.now()
  const url = new URL(req.url, 'http://x')
  const asked = decodeURIComponent(url.pathname)
  // --pages: Pages' own address rules (WEB-1c C5, measured on a preview): "x/index" and "x/index/" redirect (308) to "x/" always;
  // for files that exist, "x/index.html" to "x/", "x.html" to "x", "x/" to "x" when only x.html is there; "x" answers x.html; a folder
  // with no index.html is a missing file. Without --pages the .html addresses answer as files (the measurement pages, dev.html and phone.html, are opened by them).
  if (pagesLike) {
    const real = (u) => { try { return fs.statSync(resolve(u)).isFile() } catch { return false } }
    let to = null
    const ix = /^(.*\/)index\/?$/.exec(asked)
    if (ix) to = ix[1]
    else if (asked.endsWith('/index.html') && real(asked)) to = asked.slice(0, -'index.html'.length)
    else if (asked.endsWith('.html') && real(asked)) to = asked.slice(0, -'.html'.length)
    else if (asked.length > 1 && asked.endsWith('/') && !real(asked + 'index.html') && real(asked.slice(0, -1) + '.html')) to = asked.slice(0, -1)
    if (to !== null) { res.writeHead(308, { Location: encodeURI(to) + url.search }); res.end(); log({ path: asked, status: 308, bytes: 0, t: t0 }); return }
  }
  let p = asked
  if (p.endsWith('/')) p += 'index.html'
  // --pages: Pages reads _headers and _redirects and never serves them
  if (pagesLike && (p === '/_headers' || p === '/_redirects')) { notFound(req, res, p, t0); return }
  let file = resolve(p)
  if (!file.startsWith(root) && !extras.some(([, d]) => file.startsWith(d))) { res.writeHead(403); res.end(); return }
  let st
  try { st = fs.statSync(file) } catch {
    if (pagesLike && !p.endsWith('/index.html') && fs.existsSync(file + '.html')) { file += '.html'; st = fs.statSync(file) }
    else { notFound(req, res, p, t0); return }
  }
  if (st.isDirectory()) {
    if (pagesLike && !fs.existsSync(path.join(file, 'index.html'))) { notFound(req, res, p, t0); return }
    // WEB-1b B: a folder asked without its slash is redirected to it, as Pages does (308), so "/download" opens the page
    res.writeHead(308, { Location: url.pathname + '/' + url.search }); res.end(); log({ path: p, status: 308, bytes: 0, t: t0 }); return
  }
  const etag = '"' + crypto.createHash('sha1').update(file + st.size + st.mtimeMs).digest('hex').slice(0, 16) + '"'
  const headers = { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream', 'Accept-Ranges': 'bytes',
    'Cache-Control': 'public, max-age=0, must-revalidate', ETag: etag, 'Access-Control-Allow-Origin': '*' }
  if (isolate) { headers['Cross-Origin-Opener-Policy'] = 'same-origin'; headers['Cross-Origin-Embedder-Policy'] = 'require-corp' }
  if (req.headers['if-none-match'] === etag && !req.headers.range) {
    res.writeHead(304, headers); res.end(); log({ path: p, status: 304, bytes: 0, t: t0 }); return
  }
  const range = req.headers.range && /bytes=(\d*)-(\d*)/.exec(req.headers.range)
  if (range) {
    let start = range[1] === '' ? st.size - Number(range[2]) : Number(range[1])
    let end = range[1] === '' || range[2] === '' ? st.size - 1 : Number(range[2])
    end = Math.min(end, st.size - 1)
    if (start > end || start >= st.size) { res.writeHead(416, { 'Content-Range': 'bytes */' + st.size }); res.end(); return }
    res.writeHead(206, Object.assign(headers, { 'Content-Range': `bytes ${start}-${end}/${st.size}`, 'Content-Length': end - start + 1 }))
    fs.createReadStream(file, { start, end }).pipe(res)
    log({ path: p, status: 206, bytes: end - start + 1, range: [start, end], t: t0 })
    return
  }
  res.writeHead(200, Object.assign(headers, { 'Content-Length': st.size }))
  if (req.method === 'HEAD') { res.end(); return }
  fs.createReadStream(file).pipe(res)
  log({ path: p, status: 200, bytes: st.size, t: t0 })
}).listen(port, '127.0.0.1', () => console.log('serving ' + root + ' on http://127.0.0.1:' + port + (isolate ? ' (isolated)' : '')))
