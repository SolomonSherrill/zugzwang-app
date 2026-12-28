// The browser harness (UI-BUILD A5): the app over a fake sidecar, for headless screenshots.
//   npx vite --config vite.harness.config.ts            (http://localhost:5174)
//   node harness/shoot.ts [filter]                      (Playwright: app beside its mockup)
// Fixtures are private (`review/ui_fixtures/`, never published); ZUGZWANG_UI_FIXTURES overrides.
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import { defineConfig, type Plugin, type ViteDevServer } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { hoverOnlyWhereHover } from './scripts/hoverMedia'

const here = dirname(fileURLToPath(import.meta.url))
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(here, '..', 'review', 'ui_fixtures')

/**
 * CHECK-1 E: under the test runner (VITEST set), a harness server compiles the app before listen() resolves: every module the
 * page can reach from main.ts, its static and dynamic imports, is transformed once, so a test's first visit to a screen no
 * longer waits for that screen's compile. Each browser test file starts its own server, and with a busy loop on every core the
 * on-demand compile outlasted the tests' waits (30 s for a first render, 10 s for an answer): gates 841ab0407336, 945e6e7c5848,
 * 92969c5f6ac9, b9306a5daca6 and CHECK-1 E's before-runs (review/scratch/check1/e/E.md). The compile now runs in each file's
 * beforeAll, whose wait is the setup's. The screenshot tools (no VITEST) keep compiling on demand.
 */
async function compileAll(server: ViteDevServer): Promise<number> {
  const env = server.environments.client
  const seen = new Set<string>()
  // pre-bundled dependencies are compiled already; html, markdown and ?raw are not modules to follow; a stylesheet's
  // "imports" are the files Tailwind scans (the whole tree, test tools included), not modules the page loads
  const skip = (u: string) => /\/deps\//.test(u) || /\.(html|md)$/.test(u.split('?')[0]) || /[?&]raw\b/.test(u)
  const leaf = (u: string) => /\.css($|\?)/.test(u) || /[?&]type=style\b/.test(u)
  const visit = async (url: string): Promise<void> => {
    if (seen.has(url) || skip(url)) return
    seen.add(url)
    const ok = await env.transformRequest(url).then(
      () => true,
      () => false,
    )
    const mod = await env.moduleGraph.getModuleByUrl(url)
    if (!ok || !mod || leaf(url)) return
    await Promise.all([...mod.importedModules].map((m) => visit(m.url)))
  }
  await visit('/main.ts')
  return seen.size
}
function compileBeforeTests(): Plugin {
  return {
    name: 'zugzwang-harness-compile-before-tests',
    apply: 'serve',
    configureServer(server) {
      if (!process.env.VITEST) return
      const listen = server.listen.bind(server)
      server.listen = async (...args: Parameters<ViteDevServer['listen']>) => {
        const r = await listen(...args)
        await compileAll(server)
        return r
      }
    },
  }
}

export default defineConfig({
  root: resolve(here, 'harness'),
  publicDir: fixtures,
  plugins: [svelte(), tailwindcss(), compileBeforeTests()],
  // DESIGN-1 (DS-D): hover only where the pointer hovers, as the app's build (scripts/hoverMedia.ts)
  css: { postcss: { plugins: [hoverOnlyWhereHover()] } },
  define: {
    __SIDECAR_SCRIPT__: JSON.stringify(''),
    // ZUGZWANG_HARNESS_BETA=1: a beta build's screens ("Flag this", the version line; BETA-4 B)
    __BETA__: JSON.stringify(process.env.ZUGZWANG_HARNESS_BETA === '1'),
    __UPDATE_AUTOCONFIRM__: JSON.stringify(false),
  },
  // ZUGZWANG_HARNESS_PORT lets two worktrees shoot at once (each its own port).
  server: { port: Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5174), strictPort: true, fs: { allow: [here, fixtures] } },
  clearScreen: false,
  // POLISH-1 B3: a cache per worktree and per test worker: the browser tests start harness servers side by side, and two
  // servers optimizing into one folder collided (ENOTEMPTY …/.vite/deps_ssr, gates 3c4eb4dfe3f6, 48c11677d293)
  cacheDir: resolve(here, '.vite-harness', process.env.VITEST_POOL_ID ? `w${process.env.VITEST_POOL_ID}` : 'cli'),
  logLevel: 'warn',
})
