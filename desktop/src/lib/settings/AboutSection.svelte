<script lang="ts">
  /** Settings → About, at the foot (UI-BUILD-2 E1): what was "About this build" (BETA items 2,
   *  4, 6 and 8), in the redesign's language. Every build shows its version and licences; a beta
   *  build also shows where its log, flags and data live, each revealable, and the update check. */
  import Placeholder from '../ui/Placeholder.svelte'
  import { onMount } from 'svelte'
  import { openUrl, revealItemInDir } from '@tauri-apps/plugin-opener'
  import Button from '../ui/Button.svelte'
  import { api, type AppInfo } from '../api'
  import { BETA, SHOW_FRIENDS } from '../build'
  import { PLATFORM } from '../platform'
  import { updateState } from '../updateState.svelte'
  import Switch from '../friends/Switch.svelte'
  import { prefs, setPref } from '../prefs.svelte'
  import { SWITCH_LABEL, SWITCH_SUB } from '../reports/reportsModel'

  /** MAIA-1B D: Maia-3's code at the commit Zugzwang's port follows (zugzwang/maia/net.py, encode.py) */
  const MAIA3_SOURCE = 'https://github.com/CSSLab/maia3/tree/1e13597c42d4858b7cfd7cfdae01e297263364b2'

  let info = $state<AppInfo | null>(null)
  let error = $state<string | null>(null)
  let revealError = $state<string | null>(null)
  let linkError = $state<string | null>(null)
  let licence = $state<{ name: string; text: string } | null>(null)
  // OPEN-3: the opening descriptions the owner approved (none until he has; then the credit below shows)
  let descriptions = $state<{ count: number; adapted: number; licenceUrl: string } | null>(null)

  async function load() {
    // OPEN-5 F2: both asked at once and shown together, so the descriptions' credit does not push the section down after it
    const [i, d] = await Promise.allSettled([api.appInfo(), api.openingDescriptions()])
    if (d.status === 'fulfilled') {
      const all = Object.values(d.value.entries)
      descriptions = { count: all.length, adapted: all.filter((x) => x.adapted).length, licenceUrl: d.value.licenceUrl }
    } else descriptions = null
    if (i.status === 'fulfilled') {
      info = i.value
      error = null
    } else error = i.reason instanceof Error ? i.reason.message : String(i.reason)
  }
  async function reveal(path: string) {
    revealError = null
    try {
      await revealItemInDir(path)
    } catch (e) {
      revealError = e instanceof Error ? e.message : String(e)
    }
  }
  /** UX-1 C settings#17: a link the system could not open is said, not left as an unhandled rejection */
  async function open(url: string) {
    linkError = null
    try {
      await openUrl(url)
    } catch (e) {
      linkError = e instanceof Error ? e.message : String(e)
    }
  }
  // The licence texts ship in the app (public/licenses/).
  async function showLicence(name: string, file: string) {
    if (licence?.name === name) {
      licence = null
      return
    }
    try {
      const res = await fetch(`/licenses/${file}`)
      // DESIGN-1 C4: a missing file is an error here, not a 404 page's text shown as the licence
      if (!res.ok) throw new Error(`The licence file did not load (${res.status}).`)
      licence = { name, text: await res.text() }
    } catch (e) {
      licence = { name, text: String(e) }
    }
  }
  onMount(load)
  /** UX-2 B (54): the build's details could not be read (the rest of the section needs nothing from them) */
  const failed = $derived(error !== null && !info)
  const reading = $derived(!info && !failed)
</script>

  <!-- OPEN-5 F2 (POLISH-1's rule for every screen, its decided item 14 undone): while the build's details are read, the
       section's own layout, each value a placeholder in its place and the fixed words as they will stand -->
  <div class="about" data-section="about" data-testid={reading ? 'skeleton' : undefined} role={reading ? 'status' : undefined} aria-busy={reading} aria-label={reading ? "Reading the build's details" : undefined}>
  {#if failed}
  <!-- UX-2 B (the read's 54, P19): app_info failed: the error in place of the version and classifier lines only; the licences,
       the credits and the links stay (Source code and Stockfish 18 source wait for the build's details, disabled) -->
  <p class="quiet" data-part="version">The build's details could not be read: {error} <Button size="sm" variant="quiet" onclick={load}>Try again</Button></p>
  {:else}
  <!-- DESIGN-1 C4 (DS-D): the values fade in slightly as they replace their placeholders (a class added to a kept element starts
       its animation then) -->
  <div class="strong" class:arrive={!!info} data-part="version">
    {#if info}Zugzwang {info.version}{info.commit ? ` · ${info.commit.slice(0, 7)}` : ''}{BETA ? ' · beta' : ''}{:else}<Placeholder w={BETA ? '250px' : '90px'} />{/if}
  </div>
  <div class="sub" class:arrive={!!info} data-part="classifier">{#if info}Classifier version {info.classifierVersion}, rules version {info.ruleVersion}{:else}<Placeholder w="205px" />{/if}</div>
  {/if}

  {#if BETA}
    <dl class="files">
      <!-- the files are the build's details: not drawn when they could not be read (the update check needs nothing from them) -->
      {#if !failed}
      <div><dt>Log file</dt><dd class:arrive={!!info} title={info?.logPath}>{#if info}{info.logPath}{:else}<Placeholder w="70%" />{/if}</dd><Button size="sm" disabled={!info} onclick={() => info && reveal(info.logPath)}>Show in folder</Button></div>
      <div><dt>Flags</dt><dd class:arrive={!!info} title={info?.flagsPath}>{#if info}{info.flagsPath}{:else}<Placeholder w="70%" />{/if}</dd><Button size="sm" disabled={!info} onclick={() => info && reveal(info.flagsDir)}>Show in folder</Button></div>
      <div><dt>Data folder</dt><dd class:arrive={!!info} title={info?.dataDir}>{#if info}{info.dataDir}{:else}<Placeholder w="70%" />{/if}</dd><Button size="sm" disabled={!info} onclick={() => info && reveal(info.dbPath ?? info.dataDir)}>Show in folder</Button></div>
      {/if}
      <div>
        <dt>Updates</dt><dd>{updateState.lastCheck || 'Checked when Zugzwang starts and every 4 hours while it is open.'}</dd>
        <Button size="sm" disabled={!updateState.checkNow} onclick={() => updateState.checkNow?.()}>Check now</Button>
      </div>
    </dl>
    <!-- STATS-1 (STATS.md, ruling S5; owner 2026-12-09): the anonymous count, on by default; the Privacy policy says what is sent -->
    <div class="count" data-part="count">
      <Switch
        checked={prefs.countInstall}
        label="Count this install in Zugzwang's anonymous daily total"
        sub="On the first update check of each day, week and month, Zugzwang's server adds 1 to a count by version and platform. Nothing that identifies you or this computer is sent, and updates work the same with it off."
        onchange={(v) => setPref('countInstall', v)}
      />
    </div>
    <!-- REPORTS-1 (STATS.md "REPORTS-1", R6; owner 2026-12-10): reports sent without asking, off by default -->
    <div class="count" data-part="reports">
      <Switch checked={prefs.sendReports} label={SWITCH_LABEL} sub={SWITCH_SUB} onchange={(v) => setPref('sendReports', v)} />
    </div>
    <!-- UX-2 B (54, checker): the sentence points at the Flags row, so it is drawn only where that row is -->
    {#if !failed}
    <p class="quiet">
      Flag any label, explanation or report line with ⚑. Flags are saved to the file above, on this computer only; "Send to the
      developer" beside Save flag shows exactly what it would send before anything is sent.
    </p>
    {/if}
    {#if revealError}<p class="err">{revealError}</p>{/if}
  {:else if PLATFORM === 'web'}
    <!-- WEB-1 F (WEB.md Y13): the website's anonymous visit count, on by default (STATS-1's switch, its own words) -->
    <div class="count" data-part="count">
      <Switch
        checked={prefs.countInstall}
        label="Count this browser in Zugzwang's anonymous daily total"
        sub="On your first visit of each day, week and month, Zugzwang's server adds 1 to a count by the site's version. Nothing that identifies you or this browser is sent, and no cookie is set."
        onchange={(v) => setPref('countInstall', v)}
      />
    </div>
  {/if}

  <p class="quiet">
    Zugzwang is free software under the GNU General Public License, version 3 or later. It bundles Stockfish 18 (GPLv3),
    unmodified from the official release.
  </p>
  <p class="quiet">
    Puzzles come from the Lichess puzzle database (database.lichess.org), downloaded from Lichess and released by
    Lichess under CC0. Thank you, Lichess.
  </p>
  <p class="quiet">
    Opening book built from the Lichess Elite Database by nikonoel (database.nikonoel.fr), from Lichess's CC0 game database.
  </p>
  <p class="quiet">
    The analysis board's explorer: Elite from the Lichess Elite Database by nikonoel (public domain), players rated 2400+
    against 2200+, since December 2021 2500+ against 2300+; Your level from the Lichess open database (database.lichess.org),
    rated games of August and September 2026, released by Lichess under CC0, moves played at least 3 times in positions
    reached at least 10 times, the first 24 plies; Your games from your games in Zugzwang, either colour, the first 60 plies;
    a Chess.com rating placed on Lichess's scale with the ChessGoals rating comparison (chessgoals.com/rating-comparison),
    a copy taken on 21 November 2026.
  </p>
  {#if descriptions && descriptions.count > 0}
    <p class="quiet" data-testid="about-descriptions">
      Opening descriptions are from Wikipedia, the lead of each opening's article, trimmed (for an opening without an article
      of its own, its parent opening's article or a section of a broader one, named in its credit){descriptions.adapted > 0
        ? ', and some adapted (marked "Adapted from Wikipedia")'
        : ''}; each links to the revision of the article it came from. They are under the Creative Commons
      Attribution-ShareAlike 4.0 licence (CC BY-SA 4.0).
    </p>
  {/if}
  <p class="quiet" data-testid="about-maia">
    Maia-3, a model of the moves people play at each rating, by the Computational Social Science Lab at the University of
    Toronto (github.com/CSSLab/maia3): its code, ported to numpy in Zugzwang's source (zugzwang/maia/), is under the GNU
    Affero General Public License, version 3 (AGPL-3.0). Its models are downloaded only when a feature needs one, from
    Zugzwang's maia-v1 release: Maia-3 23M, whose model card says "CC BY 4.0 (paper); see repo for code/weights license"
    (the repository's licence is AGPL-3.0), and Maia-3 79M, whose model card says "AGPLv3". It runs on numpy (BSD-3-Clause
    and others). On Windows and Intel Macs numpy bundles OpenBLAS (BSD-3-Clause) with LAPACK (BSD-3-Clause-Open-MPI) and
    the GCC runtime (GPL-3.0-or-later with the GCC Runtime Library Exception), and on Windows also mingw-w64's winpthreads
    (MIT and BSD-3-Clause) and Microsoft's C++ runtime (msvcp140.dll, under Microsoft's redistribution terms); on Macs with
    Apple silicon it uses Apple's Accelerate framework, part of macOS.
  </p>
  {#if SHOW_FRIENDS}
    <p class="quiet">
      Friends' "≈" ratings convert Lichess ratings to Chess.com's scale with the ChessGoals rating comparison
      (chessgoals.com/rating-comparison), a copy taken on 21 November 2026. The app's ℤ mark is the msbm10 font of the
      American Mathematical Society (SIL Open Font License 1.1).
    </p>
  {/if}
  <!-- OPEN-6 F1: the licences on one row, the links (quiet) on their own, so no button wraps alone onto a line of its own
       (one flex row of ten put "Maia-3 source" alone on the second line); harness/open6AboutShots.ts checks it at every width -->
  <div class="rows">
  <div class="acts" data-part="licences">
    <Button size="sm" ariaExpanded={licence?.name === 'own'} onclick={() => showLicence('own', 'zugzwang-LICENSE.txt')}>Zugzwang licence</Button>
    <Button size="sm" ariaExpanded={licence?.name === 'gpl'} onclick={() => showLicence('gpl', 'stockfish-COPYING.txt')}>Stockfish licence</Button>
    <Button size="sm" ariaExpanded={licence?.name === 'sounds'} onclick={() => showLicence('sounds', 'sounds.txt')}>Sound licences</Button>
    <Button size="sm" ariaExpanded={licence?.name === 'agpl'} onclick={() => showLicence('agpl', 'agpl-3.0.txt')}>AGPL licence (the sounds, Maia-3)</Button>
    <Button size="sm" ariaExpanded={licence?.name === 'numpy'} onclick={() => showLicence('numpy', 'numpy-LICENSE.txt')}>numpy licence</Button>
    <Button size="sm" ariaExpanded={licence?.name === 'third'} onclick={() => showLicence('third', 'THIRD-PARTY.txt')}>All third-party software</Button>
  </div>
  <div class="acts" data-part="links">
    {#if descriptions && descriptions.count > 0}
      <Button size="sm" variant="quiet" onclick={() => open(descriptions!.licenceUrl)}>CC BY-SA 4.0 (opening descriptions)</Button>
    {/if}
    <Button size="sm" variant="quiet" disabled={!info} onclick={() => info && open(info.source)}>Source code</Button>
    <Button size="sm" variant="quiet" disabled={!info} onclick={() => info && open(info.stockfishSource)}>Stockfish 18 source</Button>
    <Button size="sm" variant="quiet" onclick={() => open(MAIA3_SOURCE)}>Maia-3 source</Button>
  </div>
  </div>
  {#if linkError}<p class="err">The link could not be opened: {linkError}</p>{/if}
  {#if licence}<pre class="lic">{licence.text}</pre>{/if}
  </div>

<style>
  /* the section body's own rhythm (SettingsView's .body), kept inside the wrapper */
  .about {
    display: contents;
  }
  .strong {
    font-weight: 500;
  }
  .sub,
  .quiet {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .err {
    margin: 0;
    color: var(--loss);
    font: var(--secondary);
  }
  .files {
    margin: 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .files > div {
    display: grid;
    grid-template-columns: 92px minmax(0, 1fr) auto;
    gap: var(--space-4);
    align-items: center;
    padding: var(--space-3) var(--space-4);
  }
  .count {
    padding: var(--space-3) var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
  }
  .files > div + div {
    border-top: 1px solid var(--divider);
  }
  dt {
    color: var(--text-3);
    font: var(--secondary);
  }
  dd {
    margin: 0;
    color: var(--text-2);
    font: var(--secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    user-select: text;
  }
  .acts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
  .rows {
    display: flex;
    flex-direction: column;
    gap: var(--space-2);
  }
  .lic {
    max-height: 260px;
    overflow: auto;
    margin: 0;
    padding: var(--space-3) var(--space-4); /* UX-2 B (58): 10 px 12 px → 8 px 12 px */
    font: var(--secondary);
    white-space: pre-wrap;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    color: var(--text-2);
    user-select: text;
  }
</style>
