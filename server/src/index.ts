/** The Worker's entry point. The Workers runtime allows only handlers as this module's exports (and the
 *  Durable Object classes it binds), so the logic and its constants live in app.ts, lobby.ts, game.ts and reports.ts. */
import { handle, type Env } from './app'
import { cleanup } from './reports'

export { Lobby } from './lobby'
export { Game } from './game'

export default {
  fetch(req: Request, env: Env): Promise<Response> {
    return handle(req, env)
  },
  /** REPORTS-1 (ruling R8): the daily cleanup, wrangler.toml's cron: error reports received more than 90 days before go */
  scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): void {
    ctx.waitUntil(
      cleanup(env, controller.scheduledTime).then(
        (n) => console.log('cleanup', 'error_reports', n),
        (e) => console.error('error', 'cleanup', e instanceof Error ? e.message : 'unknown'),
      ),
    )
  },
} satisfies ExportedHandler<Env>
