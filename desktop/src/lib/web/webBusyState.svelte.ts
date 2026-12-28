/** WEB-1b C2, C5: flags the screens set for what a hand-over or a reload would stop (webBusy.svelte.ts reads them): a Practice item
 *  on the board not yet answered, an import running. A module of its own, so a screen that sets a flag imports nothing else. */
export const webBusy = $state({ practice: false, importing: false })
