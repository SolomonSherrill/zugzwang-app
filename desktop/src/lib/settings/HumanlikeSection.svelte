<script lang="ts">
  /** Settings → Humanlike model (COACH-3 C; COACH.md "COACH-3: the spec"): Maia-3, which plays Spar's coach and Play's
   *  Humanlike opponent. The standard model (23M) downloads with the first such game, or here; Remove deletes it. The larger
   *  model (79M) is an optional download, with the sentence the owner approved beside it (2026-12-01). When both are
   *  installed the larger one plays. On a Mac with Apple silicon before macOS 14 Maia cannot run: the section says so and
   *  Spar and Humanlike play Stockfish there. */
  import { onMount } from 'svelte'
  import Button from '../ui/Button.svelte'
  import EmptyState from '../ui/EmptyState.svelte'
  import Placeholder from '../ui/Placeholder.svelte'
  import { maia, refreshMaia, downloadModel, cancelDownload, removeModel } from '../maia/maiaState.svelte'
  import { LARGER_MODEL_SENTENCE, jobLine, maiaSize, playsLine, standardAndLarger } from '../maia/maiaModel'

  let readError = $state<string | null>(null)
  let actError = $state<string | null>(null)
  const st = $derived(maia.status)
  const pair = $derived(st && st.enabled ? standardAndLarger(st) : { standard: null, larger: null })

  async function act(run: () => Promise<void>) {
    actError = null
    try {
      await run()
    } catch (e) {
      actError = e instanceof Error ? e.message : String(e)
    }
  }
  onMount(() => {
    void refreshMaia().then((s) => (readError = s ? null : 'The sidecar did not answer.'))
  })
  const fraction = $derived(maia.job && maia.job.total ? maia.job.done / maia.job.total : null)
</script>

{#if !st && readError}
  <EmptyState tone="error" sentence="The humanlike model's status could not be read." sub={readError} action={{ label: 'Try again', run: () => void refreshMaia() }} />
{:else if !st}
  <ul class="models" data-section="maia" role="status" aria-busy="true" aria-label="Reading the humanlike model">
    {#each [0, 1] as i (i)}
      <li>
        <span class="what"
          ><span class="label"><Placeholder w="{[96, 96][i]}px" /></span> <span class="floor"><Placeholder w="120px" /></span
          >{#if i === 1}<span class="note">{LARGER_MODEL_SENTENCE}</span>{/if}</span
        >
        <span class="size"><Placeholder w="48px" /></span>
        <span class="act"><Button size="sm" disabled>Download</Button></span>
      </li>
    {/each}
  </ul>
  <!-- UX-1 C settings#2: the fixed sentence and the plays line as they will stand, so nothing below moves on the reply -->
  <p class="quiet"><Placeholder w="320px" /></p>
{:else if !st.enabled}
  <p class="quiet">The humanlike model is off in this build: Spar and Humanlike play Stockfish.</p>
{:else if !st.available}
  <p class="none" data-testid="maia-unavailable">{st.reason} Spar and Humanlike play Stockfish on this computer.</p>
{:else}
  <!-- DESIGN-1 C4 (DS-D): the list fades in slightly as it replaces its placeholder rows -->
  <ul class="models arrive" aria-label="Humanlike models" data-section="maia">
    {#each [pair.standard, pair.larger] as m, i (i)}
      {#if m}
        <li class:active={st.plays === m.id} data-model={m.id}>
          <span class="what">
            <span class="label">{m.label}</span>
            <span class="floor">{i === 0 ? 'The standard model' : 'The larger model, optional'}</span>
            {#if i === 1}<span class="note" data-testid="maia-larger-sentence">{LARGER_MODEL_SENTENCE}</span>{/if}
          </span>
          <span class="size">{maiaSize(m.bytes)}</span>
          <span class="act">
            {#if m.installed}
              {#if st.plays === m.id}<span class="inuse"><span class="dot" aria-hidden="true"></span>Plays</span>{:else}<span class="inuse">Installed</span>{/if}
              <Button size="sm" disabled={!!maia.job} onclick={() => act(() => removeModel(m.id))}>Remove</Button>
            {:else}
              <Button size="sm" disabled={!!maia.job} onclick={() => act(() => downloadModel(m.id))}>Download</Button>
            {/if}
          </span>
        </li>
      {/if}
    {/each}
  </ul>
  {#if maia.job}
    <EmptyState
      sentence={jobLine(maia.job) ?? 'Downloading…'}
      sub="It resumes where it stopped if it is interrupted."
      progress={fraction}
      action={{ label: 'Cancel download', run: () => void act(cancelDownload) }}
    />
  {:else if maia.error && /cancel/i.test(maia.error.message)}
    <EmptyState sentence="Download cancelled." sub="The part already downloaded is kept: Download resumes where it stopped." />
  {:else if maia.error}
    <EmptyState
      tone="error"
      sentence="The model could not be downloaded."
      sub={maia.error.message}
      action={{ label: 'Try again', run: () => void act(() => downloadModel(maia.error!.id)) }}
    />
  {/if}
  {#if actError}<p class="quiet err">{actError}</p>{/if}
  <p class="quiet" data-testid="maia-plays">{playsLine(st)}</p>
{/if}

<style>
  .models {
    list-style: none;
    margin: 0;
    padding: 0;
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    overflow: hidden;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 72px auto;
    column-gap: var(--space-4);
  }
  li {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: subgrid;
    column-gap: var(--space-4);
    align-items: center;
    padding: var(--space-3) var(--space-4); /* UX-2 B (58): 10 px 12 px → 8 px 12 px */
    min-height: 26px;
  }
  li + li {
    border-top: 1px solid var(--divider);
  }
  li.active {
    background: var(--surface);
  }
  .label {
    font-weight: 500;
  }
  .floor {
    color: var(--text-3);
    font: var(--secondary);
  }
  .note {
    display: block;
    margin-top: var(--space-1);
    color: var(--text-3);
    font: var(--secondary);
  }
  .size {
    text-align: right;
    color: var(--text-2);
    align-self: center;
  }
  .act {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: var(--space-3); /* UX-2 B (58): 10 px → 8 px */
  }
  .inuse {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    font: var(--secondary);
    color: var(--text);
    white-space: nowrap;
  }
  .dot {
    width: 6px;
    height: 6px;
    border-radius: var(--radius-round);
    background: var(--win);
  }
  .none {
    margin: 0;
  }
  .quiet {
    margin: 0;
    color: var(--text-3);
    font: var(--secondary);
  }
  .err {
    color: var(--loss);
  }
</style>
