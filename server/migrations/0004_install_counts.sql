-- STATS-1 (STATS.md, ruling S2; owner 2026-12-09): the anonymous count of active installs, through the update check
-- (src/updates.ts). One row per period (a day 2026-12-09, an ISO week 2026-W50 or a month 2026-12), app version and
-- platform (the updater's target and arch, darwin-aarch64), and how many installs were counted in it. Nothing else:
-- no address, no install id, no user agent, no account. The Privacy policy, version 3, names it (legal/PRIVACY.md;
-- FRIENDS.md "What is stored, field by field").
CREATE TABLE install_counts (
  period TEXT NOT NULL,
  version TEXT NOT NULL,
  platform TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (period, version, platform)
) WITHOUT ROWID;
