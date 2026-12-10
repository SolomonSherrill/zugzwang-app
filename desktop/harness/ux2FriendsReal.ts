/** UX-2 B friends: the one Friends state the real app reaches headless, sign-up, for harness/ux1Audit.ts (UX1_STATES). Friends' identity
 *  lives in the login keychain: these states give the sidecar a file keystore in a new temp folder (ZUGZWANG_KEYSTORE=file:…, no key in it,
 *  so signed out), never the keychain. The rest of Friends is shot from the fixture harness (harness/ux2Friends.ts). */
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import type { Page } from 'playwright'
import type { State } from './ux1Audit.ts'
const ks = () => ({ ZUGZWANG_KEYSTORE: 'file:' + join(mkdtempSync(join(tmpdir(), 'ux2-friends-ks-')), 'key.json') })
async function tabToCheckbox(p: Page) {
  for (let i = 0; i < 40; i++) {
    await p.keyboard.press('Tab')
    if (await p.evaluate(() => document.activeElement?.matches('.cb input') ?? false)) return
  }
  throw new Error('Tab never reached the first checkbox')
}
const states: State[] = [
  { name: 'i66-signup-real', url: 'real.html?screen=friends', env: ks() },
  { name: 'i09-signup-checkbox-focus-real', url: 'real.html?screen=friends', env: ks(), act: tabToCheckbox },
]
export default states
