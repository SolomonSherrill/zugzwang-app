/** Build-time facts (BETA item 4). `__BETA__` is injected by `vite.config.ts`: true only
 *  for `vite build --mode beta`, which the packaged build runs. Read it from here, never
 *  from the global, so tests can see one place. */
declare const __BETA__: boolean

export const BETA: boolean = typeof __BETA__ === 'boolean' ? __BETA__ : false

/** Whether the opening trainer (Openings in the sidebar and ⌘K, Home's Train, the trainer
 *  route) is shown. Beta builds hid it until beta.4 (BETA scope item 2: there was no book);
 *  beta.4 shows it in every build (DESIGN.md ruling 13, FIXPLAN BETA-4-TRAINER): with no book
 *  installed the trainer offers the book download (BOOK-DL). One switch, so a later build can
 *  hide it again in one place. */
export const SHOW_TRAINER: boolean = true

/** Whether Friends is shown (the sidebar item, its screens, Settings → Friends, ⌘K): in every build
 *  since the owner approved the Privacy policy and the Terms of use (FRIENDS.md ruling L9, 2026-11-22;
 *  ruling L4 kept it out of beta builds until then). The sidecar's switch is config.FRIENDS_ENABLED. */
export const SHOW_FRIENDS: boolean = true

/** Whether Check my line is shown (the question, the card, L and R, ⌘K's entry, Settings' kept checks and "Ask to check
 *  lines I play"): in every build since FIX-2 C (owner, 2026-12-06, CHECK.md "FIX-2": "its wording is fine for release"; CHECK-2
 *  B kept it to dev builds until round 3 passed). One switch, so a build can hide it again in one place. The sidecar's switch
 *  is config.LINE_CHECK_ENABLED; the kept checks' table is untouched. */
export const SHOW_LINE_CHECK: boolean = true

/** COST-3 C (owner, 2026-12-07: "go", EXPLANATIONS.md "COST-3"): the move's cost, an opening or endgame mistake's sentence after
 *  Review's card and the good-and-bad line under a bad move (Review and Analysis).
 *  The sidecar's switch is config.COST_ENABLED. COST-4 E (EXPLANATIONS.md "COST-4 E"): the same
 *  sentence slot carries a good move's and a missed chance's sentence (the sidecar's sets, off). COST-5 E: and a middlegame
 *  mistake's (what the move allowed), with its marks. COST-6 E: the frontend asks in every build, and which sets answer is the sidecar's one switch
 *  each (config.COST_SETS). SHIP-2 C (owner, 2026-12-27; EXPLANATIONS.md "SHIP-2", S5): all three sets answer in every build. False hides them all. */
export const SHOW_COST: boolean = true
/** WHY-NOW-2 E (EXPLANATIONS.md "WHY-NOW-2", Y7): "why it works now" in Review's card (the sentence, their last move, the tactic's red
 *  squares and the yellow "what changed" square) on his good moves and missed chances. SHIP-1 Z4 (his read passed both sets,
 *  2026-12-10): in every build, beta builds too. One switch, so a build can hide it again in one place. The sidecar's switch is
 *  config.WHY_NOW_SETS. */
export const SHOW_WHY_NOW: boolean = true

/** LEVEL-1 D3 (FIXPLAN LV1-GLYPHS; his words: "explorer stops annotating moves with glyphs for some reason when i wait a bit between
 *  making moves"; not reproduced in the real app over a copy of his data, pauses up to 10 minutes, the page visible and hidden): in a dev
 *  build only, Analysis's move list counts the move labels asked of the sidecar and answered, and the last answer's time, and how
 *  many of the lines shown are still waiting: a stop shows as a line that keeps waiting. A packaged (beta) build shows nothing new. */
export const SHOW_LABEL_COUNTER: boolean = !BETA

/** Only for the local end-to-end updater proof (BETA item 8): a build made with
 *  `ZUGZWANG_UPDATE_AUTOCONFIRM=1` installs an offered update without the click. Never
 *  set in CI or for testers. */
declare const __UPDATE_AUTOCONFIRM__: boolean

export const UPDATE_AUTOCONFIRM: boolean =
  typeof __UPDATE_AUTOCONFIRM__ === 'boolean' ? __UPDATE_AUTOCONFIRM__ : false
