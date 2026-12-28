/** WEB-1 E: the website on a phone (390 x 844 is the reference): at 600 px wide or less the sidebar gives way to a bar of
 *  labelled tabs at the bottom (PhoneTabs), and screens with a phone layout use it (the games list's rows, Review). */
import { PLATFORM } from '../platform'

// WEB-1c C1 (WEB.md V5): and a phone turned sideways (WB8): short and touch-first, so 844 x 390 keeps the phone's screens
export const PHONE_QUERY = '(max-width: 600px), (max-height: 500px) and (pointer: coarse)'

export const phone = $state({ on: false })

if (PLATFORM === 'web' && typeof window !== 'undefined' && window.matchMedia) {
  const mq = window.matchMedia(PHONE_QUERY)
  phone.on = mq.matches
  mq.addEventListener('change', () => (phone.on = mq.matches))
}
