<script lang="ts">
  import TrainerFamilies from '../trainer/TrainerFamilies.svelte'
  import TrainerLine from '../trainer/TrainerLine.svelte'
  import { api, type Color, type TrainerDueItem, type TrainerFamilySummary } from '../api'

  interface Props {
    onplayfen: (fen: string) => void
    /** deep-link from Insights: jump straight into this opening's family */
    openingRequest?: { eco: string; name: string; family?: string; line?: { uci: string[]; fen: string; startFen?: string } | null } | null
    /** fired once the request has been consumed, so the parent can clear it */
    onrequesthandled?: () => void
    /** the no-book state's action: the books are downloaded in Settings */
    onsettings?: () => void
    /** OPEN-2: Home's Review: start the review queue as soon as the screen opens (one-shot, like openingRequest) */
    reviewRequest?: boolean
    onreviewhandled?: () => void
  }
  let { onplayfen, openingRequest = null, onrequesthandled, onsettings = () => {}, reviewRequest = false, onreviewhandled }: Props = $props()

  /** OPEN-2 Review: the due lines, oldest due first (the sidecar's trainer_due), one after another as Tests */
  let review = $state<{ queue: TrainerDueItem[]; index: number; families: TrainerFamilySummary[] } | null>(null)
  let reviewError = $state<string | null>(null)
  /** known: the lobby's families when Openings has them (its Review button); Home's Review asks the lobby itself */
  async function startReview(known?: TrainerFamilySummary[]) {
    reviewError = null
    try {
      // UX-1 C: no second trainer_lobby (seconds on a large library) when the lobby on screen already has the families
      const [{ queue }, { families }] = await Promise.all([api.trainerDue(), known?.length ? { families: known } : api.trainerLobby()])
      if (!queue.length) return
      review = { queue, index: 0, families }
      family = familyFor(queue[0])
    } catch (e) {
      reviewError = e instanceof Error ? e.message : String(e)
    }
  }
  function familyFor(item: TrainerDueItem): TrainerFamilySummary {
    // the lobby's summary when it has the family (it always should: the queue holds only the book's lines)
    return review?.families.find((f) => f.name === item.family) ?? ({ name: item.family } as TrainerFamilySummary)
  }
  function nextReview() {
    if (!review) return
    const index = review.index + 1
    if (index >= review.queue.length) return endReview()
    review = { ...review, index }
    family = familyFor(review.queue[index])
  }
  function endReview() {
    review = null
    family = null
    focusLine = null
  }
  $effect(() => {
    if (reviewRequest) {
      onreviewhandled?.()
      void startReview()
    }
  })

  let family = $state<TrainerFamilySummary | null>(null)
  /** OPEN-6 C: the colour the opening was opened in from Openings' tabs */
  let startColor = $state<Color | null>(null)
  /** ANALYSIS-2 B7: the exact line from Analysis, for the family it belongs to */
  let focusLine = $state<{ uci: string[]; eco: string; name: string; fen: string; startFen?: string } | null>(null)

  /** Best family for a played opening: the one whose ECO range contains the
   *  opening's code, tie-broken by name overlap then popularity; falls back to
   *  a plain name match. Returns null when nothing lines up (→ show lobby). */
  function matchFamily(
    families: TrainerFamilySummary[],
    req: { eco: string; name: string; family?: string },
  ): TrainerFamilySummary | null {
    // OPEN-3: a request that names its family (Analysis's "more", the family whose description it shows) opens that one
    if (req.family) {
      const named = families.find((f) => f.name === req.family)
      if (named) return named
    }
    const eco = (req.eco || '').toUpperCase().trim()
    const name = req.name.toLowerCase()
    const inRange = families.filter((f) => eco && f.ecoLo <= eco && eco <= f.ecoHi)
    if (inRange.length) {
      return [...inRange].sort((a, b) => {
        const an = name.includes(a.name.toLowerCase()) ? 1 : 0
        const bn = name.includes(b.name.toLowerCase()) ? 1 : 0
        return bn - an || b.popularity - a.popularity
      })[0]
    }
    const byName = families.filter((f) => name.includes(f.name.toLowerCase()))
    if (byName.length) {
      return [...byName].sort((a, b) => b.popularity - a.popularity)[0]
    }
    return null
  }

  async function resolve(req: { eco: string; name: string; family?: string; line?: { uci: string[]; fen: string; startFen?: string } | null }) {
    try {
      const { families } = await api.trainerLobby()
      const match = matchFamily(families, req)
      // the line only with the family it belongs to (none matched: the lobby, and no line carried into another family)
      focusLine = match && req.line ? { ...req.line, eco: req.eco, name: req.name } : null
      if (match) {
        startColor = null
        family = match
      }
    } catch {
      // fall through to the lobby on any error
    }
  }

  // One-shot: consume the deep-link as soon as it arrives. Clearing it in the
  // parent means backing out of the workspace returns to the normal lobby
  // instead of bouncing straight back in.
  $effect(() => {
    if (openingRequest) {
      const req = openingRequest
      onrequesthandled?.()
      void resolve(req)
    }
  })
</script>

{#if family && review}
  {#key review.index}
    <TrainerLine
      {family}
      review={{ item: review.queue[review.index], index: review.index, queue: review.queue }}
      onreviewnext={nextReview}
      onback={endReview}
      {onplayfen}
    />
  {/key}
{:else if family}
  {#key family.name}
    <TrainerLine {family} {focusLine} {startColor} onback={() => {
      family = null
      focusLine = null
      startColor = null
    }} {onplayfen} />
  {/key}
{:else}
  <TrainerFamilies onselect={(f, c) => ((startColor = c ?? null), (family = f))} {onsettings} onreview={(fs) => void startReview(fs)} {reviewError} />
{/if}
