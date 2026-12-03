/**
 * FIX-1 E4: restarting the backend after a restore is asked for: the sidecar stopped (a deliberate stop, never taken for
 * a crash), then the window reloaded, whose start spawns a new backend; that start puts the chosen backup in place before
 * it opens the database (core/backups.apply_pending_restore). An object, so a browser test can stand in for the reload.
 */
import { sidecar } from '../api'

export const restart = {
  async run(): Promise<void> {
    await sidecar.stop()
    location.reload()
  },
}
