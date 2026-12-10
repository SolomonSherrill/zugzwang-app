-- REPORTS-1 (STATS.md "REPORTS-1", ruling R8; owner 2026-12-10): error reports the user chose to send (src/reports.ts). One row
-- per UTC day received (2026-12-10) and identical report (digest: the SHA-256 of the body, hex), the report exactly as the app
-- showed it and sent it (body: JSON, its fields in STATS.md R1 and R2), and how many identical ones came that day (count).
-- Nothing else: no address, no install id, no user agent, no account. Rows received more than 90 days before are deleted
-- by a daily scheduled cleanup (src/index.ts, wrangler.toml [triggers]). The Privacy policy, version 4, names it
-- (legal/PRIVACY.md "Error reports"; FRIENDS.md "What is stored, field by field").
CREATE TABLE error_reports (
  day TEXT NOT NULL,
  digest TEXT NOT NULL,
  body TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (day, digest)
) WITHOUT ROWID;
