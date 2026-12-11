<script lang="ts">
  /** The updater (BETA item 8; FIX-1 E4 backs up first; UPDATE-1 D, D2). A beta build:
   *  - at launch reads the rules file (the sidecar fetches it, 5 s at most: UPDATES.md U6) beside the update check;
   *  - below the file's minimum version (U9) updates before it opens: RequiredUpdate.svelte over the window, the backup, the
   *    download, the install and the restart, each with a time limit (requiredUpdate.ts); a failure opens the app with Sync off
   *    (the sidecar refuses it) and says why, with "Send a report" for a failed download or install (REPORTS-1);
   *  - otherwise offers a newer version with a line of its notes (U16) and downloads it in the background at once, clicked or not;
   *    "Update and restart" installs it (the backup first), and otherwise it installs when the window closes, after the backup. A quit
   *    that does not close the window first (Cmd+Q on a Mac: the predefined Quit item, which tao 0.37 does not pass to the app) leaves
   *    it to the next launch's check (decided for the owner: UPDATES.md "D as built");
   *  - checks again every 4 hours while it stays open (U16).
   *  A failed check stays silent (logged to the console); Settings → About → Updates "Check now" calls checkNow, which reports. */
  import { onMount } from 'svelte'
  import { check, type Update } from '@tauri-apps/plugin-updater'
  import { exit, relaunch } from '@tauri-apps/plugin-process'
  import { getVersion } from '@tauri-apps/api/app'
  import { getCurrentWindow } from '@tauri-apps/api/window'
  import { BETA, UPDATE_AUTOCONFIRM } from './build'
  import { updateState } from './updateState.svelte'
  import { api, type RulesStatus } from './api'
  import { installAfterBackup, type UpdatePhase } from './updateFlow'
  import UpdateNotice from './UpdateNotice.svelte'
  import RequiredUpdate from './RequiredUpdate.svelte'
  import { prefs } from './prefs.svelte'
  import { CHECK_TIMEOUT_MS, DOWNLOAD_OPTIONS, checkWithCount, localStore } from './installCount'
  import { rulesState } from './rulesState.svelte'
  import {
    CHECK_EVERY_MS, REQUIRED_DEFAULT_REASON, REQUIRED_LIMITS, notesLine, runRequired, withLimit, type RequiredPhase, type RequiredStep,
  } from './requiredUpdate'
  import { openOffer } from './reports/reports.svelte'
  import { accounts } from './settings.svelte'

  let update = $state<Update | null>(null)
  let current = $state('')
  let phase = $state<UpdatePhase>('hidden')
  let got = $state(0)
  let total = $state(0)
  let error = $state('')
  let notes = $state('')
  /** the required update's overlay: its phase, or null when it is not running */
  let required = $state<RequiredPhase | null>(null)
  let requiredReason = $state('')
  let failedStep = $state<RequiredStep | null>(null)
  /** downloaded in the background (U16): it installs when the window closes */
  let ready = false
  let background: Promise<void> | null = null
  /** a backup and an install under way (Restart now, or the close): one at a time (check-D.md round 2, 3) */
  let busy = false
  /** the check in flight, shared: the required update takes the very Update the launch's check found (check-D.md round 2, 2) */
  let checking: Promise<Update | null> | null = null

  const counted = (u: { timeout?: number }) =>
    checkWithCount({ beta: BETA, on: prefs.countInstall, now: new Date(), store: localStore, check: (o) => check({ ...o, ...u }) })

  async function find(report: boolean) {
    if (ready || background || required) {        // one update at a time
      if (report && update) {
        updateState.lastCheck = ready ? `Version ${update.version} is downloaded: it installs when you close the Zugzwang window.`
          : `Version ${update.version} is downloading.`
      }
      return
    }
    try {
      current = await getVersion()
      // STATS-1: the counter first, GitHub second (tauri.beta.conf.json); the day's, week's and month's markers on their first
      // check, never with Settings → About's count switch off (installCount.ts)
      checking = counted({ timeout: CHECK_TIMEOUT_MS })
      const u = await checking.finally(() => (checking = null))
      updateState.lastCheck = u ? `Version ${u.version} is available.` : `Up to date (${current}).`
      if (u && (await rulesRead)) {      // below the minimum: the required update takes it (launch)
        update = update ?? u
        return
      }
      if (required) return
      if (u) {
        update = u
        notes = notesLine(u.body)
        phase = 'offer'
        if (UPDATE_AUTOCONFIRM) void install()     // local end-to-end proof builds only
        else startBackground()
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
    if (background) {               // U16: the background download, shown, then installed
      phase = 'downloading'
      await background
    }
    if (ready) return installNow(true)
    // no background download (it failed, or a proof build): the download and the install in one, the backup first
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

  /** U16: "Later" is not forever: the download goes on (or starts again), and the update waits for the window to close */
  function later() {
    phase = 'hidden'
    startBackground()
  }

  /** U16: the update downloads in the background from the moment it is offered; ready, it installs when the window closes */
  function startBackground() {
    const u = update
    if (!u || background || ready) return
    got = 0
    total = 0
    background = u
      .download((ev) => {
        if (ev.event === 'Started') total = ev.data.contentLength ?? 0
        else if (ev.event === 'Progress') got += ev.data.chunkLength
      }, DOWNLOAD_OPTIONS)
      .then(() => {
        ready = true
        if (phase === 'hidden') phase = 'ready'      // after "Later": say it waits for the close; an offer still showing stays
      })
      .catch((e) => {
        console.warn('[updater] background download failed:', e instanceof Error ? e.message : String(e))
      })
      .finally(() => {
        background = null
      })
  }

  /** the downloaded update installed: now (Restart now), or as the window closes. The backup first; a failed backup at a close
   *  closes without installing (the offer comes back at the next launch: decided for the owner, UPDATES.md U16). */
  async function installNow(restart: boolean) {
    if (!update || busy) return
    busy = true
    phase = 'backing-up'
    try {
      await withLimit(api.backupNow('update'), REQUIRED_LIMITS.backup, 'the backup')
    } catch (e) {
      if (!restart) return exit(0)
      busy = false
      error = e instanceof Error ? e.message : String(e)
      phase = 'backup-failed'
      return
    }
    phase = 'installing'
    try {
      await update.install({ restartAfterInstall: restart })   // Windows: the installer runs and this process ends here
      if (restart) await relaunch()
      else await exit(0)
    } catch (e) {
      console.warn('[updater] install failed:', e instanceof Error ? e.message : String(e))
      if (!restart) return exit(0)
      busy = false
      error = e instanceof Error ? e.message : String(e)
      phase = 'error'
    }
  }

  /** U9: below the minimum version, the update runs before the app opens */
  async function runRequiredUpdate(skipBackup = false) {
    phase = 'hidden'
    failedStep = null
    current = current || (await getVersion().catch(() => ''))
    const o = await runRequired({
      check: async () => {
        const u = update ?? (checking ? await checking : await counted({ timeout: CHECK_TIMEOUT_MS }))
        update = u
        return u
      },
      backup: () => api.backupNow('update'),
      download: (progress) => {
        let g = 0
        let t = 0
        return update!.download((ev) => {
          if (ev.event === 'Started') t = ev.data.contentLength ?? 0
          else if (ev.event === 'Progress') g += ev.data.chunkLength
          progress(g, t)
        }, DOWNLOAD_OPTIONS)
      },
      install: () => update!.install(),
      relaunch: () => relaunch(),
      phase: (p, g, t) => {
        required = p
        if (g !== undefined) got = g
        if (t !== undefined) total = t
      },
      skipBackup,
    })
    required = null
    if (!o.ok) {
      failedStep = o.step ?? null
      error = o.reason ?? ''
      phase = 'required-failed'
      console.warn('[updater] the required update failed:', o.step, o.reason)
    }
  }

  /** REPORTS-1: a required update that failed at its download or install, offered as a report (sent only on Send) */
  async function reportFailure() {
    try {
      const r = await api.reportBuild({
        where: 'app', screen: '', kind: 'UpdateFailed', message: `${failedStep}: ${error}`, stack: '',
        usernames: [accounts.chesscom, accounts.lichess].filter((u) => !!u),
      })
      openOffer({ text: r.text, canSend: r.canSend, sent: false })
    } catch {
      // the sidecar is down: nothing to offer
    }
  }

  /** the rules in force: what the sidecar holds at once (the kept file or the shipped copy), then the file fetched again (5 s at most:
   *  U6); true when this build is below the minimum */
  async function readRules(): Promise<boolean> {
    const take = (s: RulesStatus) => {
      rulesState.status = s
      requiredReason = s.banner || REQUIRED_DEFAULT_REASON
      return s.belowMinimum
    }
    // the file is fetched even when the copy held is below the minimum: the owner may have lowered it (check-D.md round 2, 5)
    let held = false
    try {
      held = take(await withLimit(api.rulesStatus(false), 8_000, 'the rules in force'))
    } catch (e) {
      console.warn('[rules] not read:', e instanceof Error ? e.message : String(e))
    }
    // below the minimum by the copy held: the cover goes up at once, before the fetch; down again if the fetched file lowered the
    // minimum (check-D.md round 3, 1)
    if (held && !required) required = 'checking'
    try {
      const below = take(await withLimit(api.rulesStatus(true), 8_000, 'the rules file'))
      if (!below && required === 'checking') required = null
      return below
    } catch (e) {
      console.warn('[rules] not fetched:', e instanceof Error ? e.message : String(e))
      return held
    }
  }

  /** U6: the rules read beside the update check; the offer waits for them, and below the minimum the required update runs instead */
  let rulesRead: Promise<boolean> = Promise.resolve(false)

  async function launch() {
    current = await getVersion().catch(() => '')
    rulesRead = readRules()
    void find(false)
    if (await rulesRead) await runRequiredUpdate()
  }

  onMount(() => {
    if (!BETA) return
    updateState.checkNow = () => find(true)
    void launch()
    const every = setInterval(() => void find(false), CHECK_EVERY_MS)
    // U16: the downloaded update installs as the window closes
    const unlisten: Array<() => void> = []
    void getCurrentWindow()
      .onCloseRequested((ev) => {
        if (!ready) return
        ev.preventDefault()
        if (!busy) void installNow(false)     // a backup and an install already under way end the app themselves
      })
      .then((u) => unlisten.push(u))
      .catch(() => {})
    return () => {
      clearInterval(every)
      for (const u of unlisten) u()
    }
  })
</script>

{#if BETA && required}
  <RequiredUpdate phase={required} reason={requiredReason} version={update?.version ?? ''} {current} {got} {total} />
{/if}
{#if BETA && phase !== 'hidden'}
  <UpdateNotice
    {phase}
    version={update?.version ?? ''}
    {current}
    {got}
    {total}
    {error}
    {notes}
    anyway={failedStep === 'backup'}
    canReport={failedStep === 'download' || failedStep === 'install'}
    oninstall={phase === 'required-failed' ? () => runRequiredUpdate() : phase === 'ready' ? () => installNow(true) : install}
    onanyway={phase === 'required-failed' ? () => runRequiredUpdate(true) : download}
    onlater={phase === 'offer' ? later : () => (phase = 'hidden')}
    onreport={reportFailure}
  />
{/if}
