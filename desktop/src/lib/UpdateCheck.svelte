<script lang="ts">
  /** The updater (BETA item 8). Beta builds check once on launch; when a newer version is
   *  published it says which, and installs only when the tester confirms, then restarts.
   *  A failed check (offline, or no update feed reachable) stays silent — it is logged to
   *  the console, not shown: the app works the same without it. Settings → About this
   *  build has a "Check for updates" button that calls `checkNow`, which does report. */
  import { onMount } from 'svelte'
  import { check, type Update } from '@tauri-apps/plugin-updater'
  import { relaunch } from '@tauri-apps/plugin-process'
  import { getVersion } from '@tauri-apps/api/app'
  import { BETA, UPDATE_AUTOCONFIRM } from './build'
  import { updateState } from './updateState.svelte'
  import { api } from './api'
  import { installAfterBackup, type UpdatePhase } from './updateFlow'
  import UpdateNotice from './UpdateNotice.svelte'
  import { prefs } from './prefs.svelte'
  import { CHECK_TIMEOUT_MS, DOWNLOAD_OPTIONS, checkWithCount, localStore } from './installCount'

  let update = $state<Update | null>(null)
  let current = $state('')
  let phase = $state<UpdatePhase>('hidden')
  let got = $state(0)
  let total = $state(0)
  let error = $state('')

  async function find(report: boolean) {
    try {
      current = await getVersion()
      // STATS-1: the counter first, GitHub second (tauri.beta.conf.json); the day's, week's and month's markers on their first
      // check, never with Settings → About's count switch off (installCount.ts)
      const u = await checkWithCount({
        beta: BETA,
        on: prefs.countInstall,
        now: new Date(),
        store: localStore,
        check: (o) => check({ ...o, timeout: CHECK_TIMEOUT_MS }),
      })
      updateState.lastCheck = u ? `Version ${u.version} is available.` : `Up to date (${current}).`
      if (u) {
        update = u
        phase = 'offer'
        if (UPDATE_AUTOCONFIRM) void install()     // local end-to-end proof builds only
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e)
      console.warn('[updater] check failed:', msg)
      if (report) updateState.lastCheck = `Could not check for updates: ${msg}`
    }
  }

  /** FIX-1 E4: the database backed up before the update installs (updateFlow.ts, its order tested there) */
  async function install() {
    if (!update) return
    await installAfterBackup({
      backup: () => api.backupNow('update'),
      install: download,
      phase: (p, e) => {
        phase = p
        if (e) error = e
      },
    })
  }

  async function download() {
    if (!update) return
    phase = 'downloading'
    got = 0
    total = 0
    try {
      await update.downloadAndInstall((ev) => {
        if (ev.event === 'Started') total = ev.data.contentLength ?? 0
        else if (ev.event === 'Progress') got += ev.data.chunkLength
        else if (ev.event === 'Finished') phase = 'installing'
      }, DOWNLOAD_OPTIONS)
      await relaunch()
    } catch (e) {
      error = e instanceof Error ? e.message : String(e)
      phase = 'error'
    }
  }

  onMount(() => {
    if (!BETA) return
    updateState.checkNow = () => find(true)
    void find(false)
  })
</script>

{#if BETA && phase !== 'hidden'}
  <UpdateNotice
    {phase}
    version={update?.version ?? ''}
    {current}
    {got}
    {total}
    {error}
    oninstall={install}
    onanyway={download}
    onlater={() => (phase = 'hidden')}
  />
{/if}
