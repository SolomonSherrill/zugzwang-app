/** WEB-1c C4 (WEB.md V8): the website on a touch screen (a phone or a tablet, held either way): no command menu, no button for it, no
 *  key hints and no shortcut sheet, and no key a phone keyboard fires opens either. The desktop app and the website on a computer
 *  keep them (`touch.on` is false there: a mouse or a trackpad hovers and points finely). */
import { PLATFORM } from '../platform'

export const TOUCH_QUERY = '(hover: none) and (pointer: coarse)'

export const touch = $state({ on: false })

if (PLATFORM === 'web' && typeof window !== 'undefined' && window.matchMedia) {
  const mq = window.matchMedia(TOUCH_QUERY)
  touch.on = mq.matches
  mq.addEventListener('change', () => (touch.on = mq.matches))
}
