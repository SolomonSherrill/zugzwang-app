/** WEB-1 E: "Get the app" on the website only after the first review (the prompt). The core says how many reviews have
 *  finished (web_has_games); asked at the start and again when a review finishes. */
import { sidecar } from '../api'

export const getApp = $state({ show: false })

let started = false
function ask() {
  void sidecar
    .request<{ games: number; reviews?: number }>('web_has_games')
    .then((r) => (getApp.show = (r.reviews ?? 0) > 0))
    .catch(() => {})
}

export function initGetApp(): void {
  if (started) return
  started = true
  ask()
  sidecar.on('analysis_done', () => {
    if (!getApp.show) ask()
  })
  sidecar.on('web_ready', ask)
  // a library brought in (WEB-1 D) can hold reviews: asked again then (the visual check found it missing after an import)
  sidecar.on('library_imported', ask)
  sidecar.on('sync_finished', ask)
}
