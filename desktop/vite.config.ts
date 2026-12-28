/// <reference types="vitest/config" />
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import tailwindcss from '@tailwindcss/vite'
import { hoverOnlyWhereHover } from './scripts/hoverMedia'

const here = dirname(fileURLToPath(import.meta.url))

/** Absolute path to the sidecar entry point, baked in at build time for the dev run.
 *  Derived from this config file's own location so a clone anywhere works
 *  without editing source; `ZUGZWANG_SIDECAR` overrides it for an unusual
 *  layout. The beta build does not use it: it spawns the bundled externalBin. */
const sidecarScript =
  process.env.ZUGZWANG_SIDECAR ?? resolve(here, '..', 'sidecar', 'main.py')

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [svelte(), tailwindcss()],
  // DESIGN-1 (DS-D): hover only where the pointer hovers (scripts/hoverMedia.ts)
  css: { postcss: { plugins: [hoverOnlyWhereHover()] } },
  define: {
    __SIDECAR_SCRIPT__: JSON.stringify(sidecarScript),
    /** The one build setting (BETA item 4): `vite build --mode beta`, which
     *  `src-tauri/tauri.beta.conf.json` runs. It spawns the bundled sidecar, hides the
     *  opening trainer, and shows "flag this", the version and the updater. Any other
     *  mode — the owner's `npm run tauri dev` — is unchanged. */
    __BETA__: JSON.stringify(mode === 'beta'),
    /** WEB-0 B1: the website's build (`vite build --mode web`; src/lib/platform.ts); every other mode is the desktop. */
    __PLATFORM__: JSON.stringify(mode === 'web' ? 'web' : 'desktop'),
    /** The local updater proof only (BETA item 8; src/lib/build.ts). */
    __UPDATE_AUTOCONFIRM__: JSON.stringify(process.env.ZUGZWANG_UPDATE_AUTOCONFIRM === '1'),
  },
  // POLISH-1 B3: this worktree's own dependency cache, not node_modules/.vite (node_modules may be one shared install)
  cacheDir: resolve(here, '.vite'),
  // POLISH-1 C: expect.poll waits for what it polls up to 10 s, not vitest's 1 s: under a gate's load a reply or a
  // redraw took longer than 1 s (promotion.browser.test.ts's knight on a8, gate 69172a803758; open2.browser.test.ts's
  // lobby, gate 10f9e166fe8c). A poll still ends at the first pass, so a quiet machine waits no longer than before.
  test: { expect: { poll: { timeout: 10_000 } } },
  // Tauri dev settings
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
  },
}))
