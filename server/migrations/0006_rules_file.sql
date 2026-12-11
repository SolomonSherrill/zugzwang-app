-- UPDATE-1 C (UPDATES.md U8; owner's go 2026-12-10): the rules file the app reads (src/rules.ts, GET /v1/rules). One row: the
-- signed envelope exactly as tools/rules.py publishes it (body: {"rules", "sig", "key"}), its serial and when it was published (epoch
-- seconds). Nothing about anyone: no address, no install id, no user agent, no account; nothing is written when the file is read.
-- The Privacy policy, version 5, names it (legal/PRIVACY.md "The rules file"; FRIENDS.md "What is stored, field by field").
CREATE TABLE rules_file (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  serial INTEGER NOT NULL,
  body TEXT NOT NULL,
  published INTEGER NOT NULL
);
