# The Zugzwang Friends server

A Cloudflare Worker over one D1 database: accounts, friend requests, friendships, blocks, presence and
linked Chess.com / Lichess accounts, for the app's Friends screens. Published with the app's source
(GPL-3.0-or-later). The plan and every ruling it follows: the private `FRIENDS.md` (FRIENDS-1 B).

- **Tables** (`migrations/0001_init.sql`): `accounts`, `linked_accounts`, `friend_requests`,
  `friendships`, `blocks`, `presence`; and (STATS-1, `0004_install_counts.sql`) `install_counts`, the anonymous count
  of active installs. Nothing else.
- **Every request but three is signed** with the account's Ed25519 key (`src/auth.ts`): the key, a
  timestamp and a nonce, valid for 60 s. The three unsigned ones: `GET /v1/health`,
  `GET /v1/handles/:handle` (is a handle free) and (STATS-1) `GET /v1/updates/…/latest.json` (the update feed).
- **No request or response bodies are logged and no IP address is stored** by this code. Rate limits
  per account (and per address for the unsigned routes and sign-up) use Cloudflare's rate-limit
  bindings, with an in-memory count when there is no binding.
- **Delete account** removes every row about the account, in every table.

## Endpoints

| Method | Path | What |
|---|---|---|
| GET | `/v1/health` | `{ ok, version }` |
| GET | `/v1/handles/:handle` | `{ handle, available, reason: null \| "invalid" \| "reserved" \| "taken" }` (unsigned) |
| POST | `/v1/signup` | `{ handle, age_confirmed: true, terms_accepted: true }`, signed with the new key |
| GET | `/v1/me` | your handle, sign-up date, Appear offline, linked accounts |
| GET | `/v1/friends` | friends (with presence and their verified linked accounts), incoming and outgoing requests, blocked |
| POST | `/v1/requests` | `{ handle }`: send (a request back to a pending sender makes you friends) |
| POST | `/v1/requests/:id/accept`, `/v1/requests/:id/decline` | answer a request to you |
| DELETE | `/v1/requests/:id` | cancel your request |
| DELETE | `/v1/friends/:handle` | remove a friend |
| POST, DELETE | `/v1/blocks` `{ handle }`, `/v1/blocks/:handle` | block (ends the friendship and requests), unblock |
| POST | `/v1/heartbeat` | you are online (the app sends one a minute) |
| PUT | `/v1/presence` | `{ appear_offline }` |
| POST | `/v1/link/lichess` | `{ token }` from Lichess's sign-in: the server reads your username with it, revokes it, never stores it |
| POST | `/v1/link/chesscom/start`, `/v1/link/chesscom/verify` | `{ username }`: a code to put in your Chess.com profile's Location, then the check |
| DELETE | `/v1/link/:site` | unlink |
| DELETE | `/v1/account` | delete the account and every row about it |
| GET | `/v1/updates/<target>/<arch>/<version>/latest.json` | STATS-1: GitHub's current `latest.json` (unsigned); with the app's `Zugzwang-Count` header, 1 added to each period's count (below) |
| POST | `/v1/reports` | REPORTS-1: an error report or a flag the user chose to send (unsigned; below) |
| GET | `/v1/rules` | UPDATE-1: the signed rules file (unsigned route; below), exactly as published; 404 before the first publish |
| POST | `/v1/admin/remove-handle` | `{ handle }`, signed with the owner's admin key only (`scripts/admin.mjs`) |

## Test and run locally (no network, no Cloudflare account)

```bash
cd server && npm ci
npm test            # the Workers runtime locally (@cloudflare/vitest-plugin, Miniflare)
npm run check       # tsc
npx wrangler d1 migrations apply zugzwang-friends --local
npx wrangler dev --local --var LINK_SECRET:dev   # http://localhost:8787
node scripts/live-check.mjs http://localhost:8787
```

## Live games (FRIENDS-2)

Two Durable Object classes, both SQLite-backed (the only kind the Workers Free plan has), their WebSockets
accepted through the Hibernation API: **`Lobby`** (`src/lobby.ts`, one for the server: pending challenges and
each open app's live connection, `GET /v1/live`) and **`Game`** (`src/game.ts`, one per live game,
`GET /v1/games/<id>/live`; the rules are `src/gamecore.ts`, legality by chess.js, BSD-2-Clause). Chat is held in
the game object's memory only. A challenge reaches the challenged app down its lobby socket at once. The
routes: `PUT /v1/settings` (chat; a `share_games` sent by an older app is ignored: BETA-6 ruling SG1 dropped shared games), `POST /v1/challenges`, `POST /v1/challenges/<id>/accept|decline`,
`DELETE /v1/challenges/<id>`, `GET /v1/games/<id>` (the view and, once over, the PGN), `POST /v1/games/<id>/ack`
(saved; the game is deleted once both saved), `POST /v1/games/<id>/rematch`. The socket messages are listed at the top of `src/game.ts`'s `webSocketMessage` and in
`zugzwang/core/friends/live.py`.

**The Free plan's limits** (read 2026-11-22 from developers.cloudflare.com, Durable Objects "Pricing" and
"Limits", Workers "Limits"): Durable Objects requests 100,000 a day (WebSocket messages received count 1 in
20; messages sent are free; alarms count), duration 13,000 GB-s a day (not billed while a hibernatable object
is idle), rows read 5 million and rows written 100,000 a day (each `setAlarm` a row), 5 GB stored; Workers
100,000 requests a day and 10 ms of CPU per invocation (the same per message for a Durable Object).

**A 10-minute game (10+0, about 80 plies), estimated from the code:** Worker requests about 8 (challenge,
accept, two game sockets, two results, two saves), plus the heartbeats there are anyway. Durable Object
requests about 135: about 12 calls from the Worker and between the objects, about 345 messages received
(80 moves, about 20 chat lines, a few offers, and the apps' pings every 10 s on four sockets if pings count)
= 17, and about 105 alarms (one per move for the flag, one every 25 s to look at silent sockets). Rows written
about 195 (the state once per move, the alarm once per move, the looks at the sockets; an alarm that changes
nothing writes only the next alarm). Duration: with hibernation only the handlers' time, about 300 events of a
few ms, under 1 GB-s; even an object that never hibernated would be 600 s × 128 MB = 77 GB-s. CPU per message:
the position is kept in the state, so no message replays the game (a full replay measured 4.7 ms for 115
plies in Node, 2026-11-22; `test/gamecore.test.ts` holds a move after a wake under 5 ms). **So the Free plan
runs it**: rows written bind first, at roughly 500 such games a day (100,000 / 195), then requests at
roughly 750 (100,000 / about 135); far above what Friends will see in beta.

## Active installs (STATS-1, STATS.md)

The beta's updater asks `/v1/updates/{{target}}/{{arch}}/{{current_version}}/latest.json` first and GitHub's own feed second
(`desktop/src-tauri/tauri.beta.conf.json`). The route (`src/updates.ts`) answers with GitHub's `latest.json` (the body, kept
five minutes in Cloudflare's cache; a 502 when GitHub does not answer, so the updater goes on to GitHub). On an app's first
update check of a day, an ISO week and a month (its own calendar) the request carries
`Zugzwang-Count: day=2026-12-09, week=2026-W50, month=2026-12` (the periods not yet sent), and 1 is added to
`install_counts` (period, version, platform). Nothing else is stored: no address, no install id, no user agent, no
account. A period that is not "now" somewhere between UTC-12 and UTC+14, a repeated kind, an unknown platform or a
version that is not a release is not counted. An address sending more than 20 requests a minute to the route gets a 429
and is not counted (the updater then goes on to GitHub's feed). The switch in the app: Settings → About, "Count this install in Zugzwang's anonymous daily
total"; dev builds never send the header.

**The totals** (with `CLOUDFLARE_API_TOKEN` exported as in Deploy step 2): `cd ~/zugzwang/server && npm run installs`
runs `scripts/installs.sql` on the deployed database: per period (days, then ISO weeks, then months, newest first) the
installs counted and their split by platform and version. A day's total is the installs that checked for updates that
day; a week's and a month's count each install once.

## Error reports (REPORTS-1, STATS.md "REPORTS-1")

`POST /v1/reports` (`src/reports.ts`) takes an error report or a sent flag exactly as the app showed it to the user
(`zugzwang/core/error_report.py` builds and scrubs it; the user pressed Send, or turned on "Send error reports automatically").
It checks it again: at most 8 KB (413); only an error report's fields or a flag's, of their types and lengths (400); none
holding a home folder's path (400 `not_scrubbed`); at most 20 a minute per address, counted under a hash by `ANON_LIMITER`
and never written (429). It stores the report as checked (the object written out again, two-space indent, so a key given twice in the raw body cannot
carry an unchecked value), the UTC day, its SHA-256 and a count in `error_reports`: identical reports
in a day are one row. At most 5,000 rows (`REPORTS_MAX`; 503 when full). Nothing else is stored. A daily cron
(`wrangler.toml` `[triggers]`, `src/index.ts`'s `scheduled`) deletes the rows received more than 90 days before.

**Reading them** (with `CLOUDFLARE_API_TOKEN` exported as in Deploy step 2): `cd ~/zugzwang/server && npm run reports` runs
`scripts/reports.sql` on the deployed database: identical reports grouped, newest first, with the last and the first day one
came, how many came, and the report.

## Deploy

**Deployed 2026-11-22** (FRIENDS-1B C; redeployed 2026-11-23 by BETA-5 C: the Chess.com code lasts 24 hours,
ruling K3; redeployed 2026-11-27 04:28 UTC by BRIL-2 D: a live socket retries a retryable Durable Object error once; redeployed
2026-12-10 06:01 UTC by REPORTS-1 D: `POST /v1/reports`, migration 0005 and the daily cleanup's cron, version 8860dc9e): the Worker `zugzwang-friends` over the D1 database
`zugzwang-friends` (region ENAM), served **only at https://api.zugzwangapp.com**, a Workers custom domain on
the owner's zone `zugzwangapp.com` (FRIENDS.md ruling V8). `workers_dev = false`: the Worker is not served on workers.dev.
The account's workers.dev subdomain (`zugzwangapp`) was created on 2026-11-23 by FRIENDS-2 B through the API
(`PUT /accounts/<id>/workers/subdomain`), because Cloudflare refuses to deploy Durable Objects without one
(error 10063); nothing is served there. The app's `config.FRIENDS_SERVER_URL` is that address.
**Email Routing on the domain is the owner's: nothing here touches it** (a custom domain adds only the
`api` record).

The steps, as run (and to redeploy). Nothing here prints or stores the token anywhere but its file.

1. **An API token** in `~/.config/zugzwang/cloudflare-token` (alone on one line, `chmod 600`). The one in use
   has, on the account, Workers Scripts and D1 edit, and on the zone `zugzwangapp.com`, Workers Routes,
   DNS and Zone Settings edit (`GET /zones?name=zugzwangapp.com` lists them: `#worker:edit`,
   `#dns_records:edit`, `#zone_settings:edit`, `#zone:read`). The custom domain needs the zone's Workers
   Routes edit and DNS edit; without them deploy to workers.dev instead (`workers_dev = true`, no `routes`).
2. **Install and sign in for this shell:**
   ```bash
   cd ~/zugzwang/server && npm ci
   export CLOUDFLARE_API_TOKEN="$(cat ~/.config/zugzwang/cloudflare-token)"
   npx wrangler whoami
   ```
3. **The database** (done once): `npx wrangler d1 create zugzwang-friends` printed the `database_id` that
   `wrangler.toml` holds; then `npx wrangler d1 migrations apply zugzwang-friends --remote` (and again after
   any new file in `migrations/`, **before** the deploy that reads it: FRIENDS-2's `0002_friends2.sql` adds
   columns the new code selects, and adding them does not disturb the code already deployed; STATS-1's
   `0004_install_counts.sql` adds the table the update route writes; REPORTS-1's `0005_error_reports.sql` the table
   `POST /v1/reports` writes). The Durable
   Object classes are created by the deploy itself (`[[migrations]]` in `wrangler.toml`).
4. **Your admin key** (done once; ruling A4): `node scripts/admin.mjs keygen` wrote
   `~/.config/zugzwang/friends-admin-key.json` (mode 600; back it up with the updater key, never commit it)
   and printed the `ADMIN_PUBLIC_KEY` that `wrangler.toml` holds.
5. **Deploy:** `npx wrangler deploy`. It ends with `api.zugzwangapp.com (custom domain)`.
6. **The Chess.com code secret** (done once; it survives deploys):
   `openssl rand -base64 32 | npx wrangler secret put LINK_SECRET`.
7. **The live checks:** `node scripts/live-check.mjs https://api.zugzwangapp.com` (every line PASS, then
   `live check: OK`), and from the app's own code, two sidecars against the server and every table counted
   after: `.venv/bin/python sidecar/friends_live_check.py https://api.zugzwangapp.com` (from the repository
   root, with `CLOUDFLARE_API_TOKEN` exported as in step 2; `--no-tables` without it).
8. **The app's address** is `FRIENDS_SERVER_URL` in `zugzwang/config.py`; `ZUGZWANG_FRIENDS_URL` overrides it
   (the tests, the end-to-end run).
9. **Remove an abusive handle:** `node scripts/admin.mjs remove <handle> https://api.zugzwangapp.com`.

## The rules file (UPDATE-1; UPDATES.md U8, U13-U15)

`GET /v1/rules` serves one row of `rules_file` (`0006_rules_file.sql`): the signed envelope `tools/rules.py` published, byte for byte,
read from D1 at most once a minute per instance and sent with `Cache-Control: public, max-age=60`. Nothing is logged and nothing is
written when it is read. The app checks the signature (Ed25519, its own key pair, not the updater's), the schema, the serial and the
expiry itself (`zugzwang/core/rules.py`). The update route reads the same file's `channels.beta`: `offer` replaces GitHub's latest
with that release's own `latest.json`, and a withdrawn latest with no offer answers 204 ("no update").

The owner's commands (from the repository root, with `~/.config/zugzwang/cloudflare-token` and the signing keys in place):
`.venv/bin/python tools/rules.py status | sign | publish | off <site> "<message>" | on <site> | minimum <version> |
withdraw <version> --offer <version> | banner "<text>" | ship` (the tool's docstring has each). `npm run installs` prints, after the
totals, each version's share of each day's checks (`scripts/uptake.sql`, U18).
