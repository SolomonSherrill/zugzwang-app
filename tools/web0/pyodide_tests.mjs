// WEB-0 C1 (WEB.md W3): the core's test suite under Pyodide, one test file per Pyodide (in Node), each with a time limit.
//
//   node tools/web0/pyodide_tests.mjs <pyodide dir> <vendor dir> <scratch dir> <out.json> [--jobs 3] [--timeout 600] [--only a,b] [--packages a,b] [--sqlite <sqlite-wasm dist>]
//
// The repository is mounted read-only in spirit at /repo (no bytecode written, no pytest cache); a copy of the opening book in
// use is at <scratch>/book.bin (ZUGZWANG_TEST_BOOK). Per file: passed, failed, errors, skipped, and each failure's first line
// (from pytest's JUnit XML), or "timeout"/"crash". Packages: Pyodide's pytest, numpy, cryptography, certifi, typing-extensions.
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const [pyDir, vendor, scratch, outFile] = args
const jobs = Number(opt('--jobs', '3'))
const timeoutS = Number(opt('--timeout', '600'))
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
let files = fs.readdirSync(path.join(repo, 'tests')).filter((f) => /^test_.*\.py$/.test(f)).sort()
const only = opt('--only', '')
if (only) files = files.filter((f) => only.split(',').some((o) => f.includes(o)))
fs.mkdirSync(path.join(scratch, 'junit'), { recursive: true })
const results = {}
const t0 = Date.now()

function runOne(f) {
  return new Promise((resolve) => {
    const xml = 'junit/' + f.replace('.py', '.xml')
    const code = [
      'import os, sys',
      'sys.dont_write_bytecode = True',
      'os.environ["ZUGZWANG_TEST_BOOK"] = "/scratch/book.bin"',
      'os.environ["PYTHONDONTWRITEBYTECODE"] = "1"',
      'os.chdir("/repo")',
      'import pytest',
      'rc = pytest.main(["tests/' + f + '", "-q", "-p", "no:cacheprovider", "--junitxml=/scratch/' + xml + '", "-o", "junit_family=xunit1"])',
      'print("PYTEST_RC", int(rc))',
    ].join('\n')
    const pyFile = path.join(scratch, 'run_' + f)
    fs.writeFileSync(pyFile, code)
    const started = Date.now()
    const child = spawn(process.execPath, [path.join(repo, 'tools', 'web0', 'pyodide_node.mjs'), pyDir, vendor, scratch, pyFile,
      opt('--packages', 'pytest,numpy,cryptography,certifi,typing-extensions'),
      ...(opt('--sqlite') ? ['--sqlite', opt('--sqlite')] : [])], { stdio: ['ignore', 'pipe', 'pipe'] })
    let out = ''
    child.stdout.on('data', (d) => { out += d; if (out.length > 200000) out = out.slice(-100000) })
    child.stderr.on('data', (d) => { out += d; if (out.length > 200000) out = out.slice(-100000) })
    const timer = setTimeout(() => { child.kill('SIGKILL'); results[f] = { status: 'timeout', seconds: timeoutS } ; resolve() }, timeoutS * 1000)
    child.on('exit', () => {
      clearTimeout(timer)
      if (results[f]) return
      const rec = { seconds: (Date.now() - started) / 1000 }
      const m = /PYTEST_RC (\d+)/.exec(out)
      rec.rc = m ? Number(m[1]) : null
      const xp = path.join(scratch, xml)
      if (fs.existsSync(xp)) {
        const x = fs.readFileSync(xp, 'utf8')
        const s = /<testsuite[^>]*errors="(\d+)"[^>]*failures="(\d+)"[^>]*skipped="(\d+)"[^>]*tests="(\d+)"/.exec(x)
        if (s) Object.assign(rec, { errors: +s[1], failures: +s[2], skipped: +s[3], tests: +s[4] })
        rec.failed = []
        const re = /<testcase classname="([^"]*)" name="([^"]*)"[^>]*>\s*<(failure|error) message="([^"]*)"/g
        let mm
        while ((mm = re.exec(x))) rec.failed.push({ test: mm[2], kind: mm[3], message: mm[4].replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').slice(0, 300) })
      } else {
        rec.status = 'crash'
        rec.tail = out.slice(-1500)
      }
      results[f] = rec
      resolve()
    })
  })
}

const queue = files.slice()
await Promise.all(Array.from({ length: jobs }, async () => {
  while (queue.length) {
    const f = queue.shift()
    await runOne(f)
    const done = Object.keys(results).length
    if (done % 10 === 0) console.log(done + '/' + files.length + ' files, ' + Math.round((Date.now() - t0) / 1000) + ' s')
    fs.writeFileSync(outFile, JSON.stringify({ pyodide: pyDir, files: files.length, seconds: (Date.now() - t0) / 1000, results }, null, 1))
  }
}))
fs.writeFileSync(outFile, JSON.stringify({ pyodide: pyDir, files: files.length, seconds: (Date.now() - t0) / 1000, results }, null, 1))
console.log('done in ' + Math.round((Date.now() - t0) / 1000) + ' s')
