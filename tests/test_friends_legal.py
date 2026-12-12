"""FRIENDS-1 D (ruling L4), BETA-5 (rulings L7, L8): the app shows the same Privacy policy and Terms of use as
the repository publishes, both approved as version 1 (no longer DRAFT), and the policy names every server
table."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_app_ships_the_published_texts():
    """L7: desktop/src/assets/legal/ is legal/ (README aside), byte for byte, with no file missing or extra."""
    app = ROOT / "desktop/src/assets/legal"
    published = {p.name for p in (ROOT / "legal").glob("*.md")} - {"README.md"}
    assert published == {"PRIVACY.md", "TERMS.md"}
    assert {p.name for p in app.iterdir()} == published
    for name in sorted(published):
        assert (app / name).read_bytes() == (ROOT / "legal" / name).read_bytes(), name


def test_the_versions_and_no_drafts():
    """L7 (owner, 2026-11-22): approved as draft 2; version 1, effective the day beta.5 is published. FRIENDS-2 B
    (2026-11-22): the policy's version 2 adds what games against friends store, effective with beta.6 (decided,
    for the owner to confirm: review/reports/FRIENDS-2.md); the Terms stay version 1."""
    for name in ("PRIVACY.md", "TERMS.md"):
        text = (ROOT / "legal" / name).read_text()
        assert "DRAFT" not in text and "draft 2" not in text
    # STATS-1 (owner, 2026-12-09; STATS.md): the policy's version 3 adds the update check's anonymous install count, effective
    # with beta.33 (the owner approves it by publishing that release, ruling L11; beta.32 was tagged and never released)
    # REPORTS-1 (owner, 2026-12-10; STATS.md R10): version 4 adds error reports and sent flags, effective with the first release
    # that carries them (the owner approves it by publishing that release); version 3's line is kept in its history
    policy = (ROOT / "legal/PRIVACY.md").read_text()
    # UPDATE-1 C (UPDATES.md U8; decided, for the owner to confirm: the rules fetch is a new request to our server): version 5 adds
    # the rules file, effective with the first release that reads it (the owner approves it by publishing that release)
    # WEB-1 F (WEB.md Y13, Y13b; orchestrator 2026-12-12): version 6 adds the website (what the browser fetches, nothing uploaded,
    # the visit count, error reports from it), effective when the owner opens the website (his production deploy); version 5's
    # line is kept in its history
    assert "Version 6, effective the day Zugzwang's **website** (https://zugzwangapp.com) opens with the app in the browser" in policy
    assert "Version 5 (effective with the first release that reads the rules file)" in " ".join(policy.split())
    assert "Version 4 (effective with 0.1.0-beta.36)" in " ".join(policy.split())
    assert "Version 3 (effective with 0.1.0-beta.33)" in policy
    # BETA-6 ruling L10 (owner, 2026-11-23): Terms version 2, "(when they arrive)" removed in both places
    terms = (ROOT / "legal/TERMS.md").read_text()
    assert "Version 2, effective the day Zugzwang 0.1.0-beta.6 is published" in terms
    assert "when they arrive" not in terms


def test_the_terms_name_the_venue():
    """L8 (owner, 2026-11-22): TERMS §8's venue."""
    text = " ".join((ROOT / "legal/TERMS.md").read_text().split())
    assert "the state and federal courts located in Kings County, New York" in text


def test_the_blanks_are_filled_in():
    """FRIENDS-1B rulings L5, L6 (2026-11-22): the contact address and the governing law."""
    for name in ("PRIVACY.md", "TERMS.md"):
        text = (ROOT / "legal" / name).read_text()
        assert "to be set before approval" not in text
        assert "privacy@zugzwangapp.com" in text
    assert "laws of the State of New York" in (ROOT / "legal/TERMS.md").read_text()


def test_the_policy_covers_every_server_table():
    import re
    sql = "".join(p.read_text() for p in sorted((ROOT / "server/migrations").glob("*.sql")))
    dropped = re.findall(r"DROP TABLE (\w+)", sql)
    tables = [t for t in re.findall(r"CREATE TABLE (\w+)", sql) if t not in dropped]
    assert tables == ["accounts", "linked_accounts", "friend_requests", "friendships", "blocks", "presence", "install_counts",
                      "error_reports", "rules_file"]
    columns = [c for c in re.findall(r"ADD COLUMN (\w+)", sql) if c not in re.findall(r"DROP COLUMN (\w+)", sql)]
    assert columns == ["chat_on"]
    policy = " ".join((ROOT / "legal/PRIVACY.md").read_text().lower().split())
    for words in ("handle", "public key", "signed up", "linked accounts", "friend requests", "friendships",
                  "blocks", "presence", "chat in friend games", "challenges", "live games",
                  "error reports", "deleted 90 days after the day they arrived", "send error reports automatically",
                  "the rules file", "nothing about who reads it"):
        assert words in policy, words
    # BETA-6 ruling SG1: the server keeps no shared games, and the policy names none
    assert dropped == ["shared_games"]
    for words in ("shared games", "share the games you play in zugzwang", "games you share"):
        assert words not in policy, words
    # the Durable Objects' own storage (FRIENDS-2): each table they create is named in the policy
    for src, names in (("lobby.ts", ["challenges", "games"]),):
        made = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", (ROOT / "server/src" / src).read_text())
        assert made == names, src
    for never in ("email", "password", "ip address", "chat messages"):
        assert never in policy
    # STATS-1 (rulings S2, S5, S6): the install count, what it stores, what it never stores, and the switch by its words
    for words in ("anonymous count of active installs", "day=2026-12-09, week=2026-w50, month=2026-12",
                  "no network address, no identifier of your computer or of your install, no account and no user agent",
                  "count this install in zugzwang's anonymous daily total", "development builds of the app never send them"):
        assert words in policy, words
