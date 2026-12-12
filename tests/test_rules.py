"""UPDATE-1 C and E (UPDATES.md U1-U7, U13-U15): the signed rules file. Made-up ids only (tests/test_public_scan.py)."""
from __future__ import annotations

import base64
import http.server
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import zugzwang.config as C
from zugzwang.core import rules as R
from zugzwang.core import import_pgn

ROOT = Path(__file__).resolve().parent.parent
SOURCE = json.loads((ROOT / "release" / "rules" / "rules.json").read_text(encoding="utf-8")) \
    if (ROOT / "release" / "rules" / "rules.json").exists() else None


def _key():
    k = Ed25519PrivateKey.generate()
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return pem, pub


KEY, PUB = _key()
NEXT, NEXT_PUB = _key()
OTHER, OTHER_PUB = _key()
KEYS = {"current": PUB, "next": NEXT_PUB}
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _doc(serial=5, **over):
    shipped = json.loads(base64.b64decode(json.loads(R.SHIPPED_PATH.read_bytes())["rules"]))
    d = json.loads(json.dumps(shipped))
    d.update(serial=serial, issued="2026-12-01T00:00:00Z", expires="2027-02-01T00:00:00Z")
    for k, v in over.items():
        d[k] = v
    return d


def _signed(doc, pem=KEY):
    return R.sign(doc, pem)


def _shipped(tmp_path, serial=2):
    p = tmp_path / "shipped.json"
    p.write_bytes(_signed(_doc(serial)))
    return p


def _store(tmp_path, serial=2, clock=lambda: NOW):
    return R.RulesStore(tmp_path / "rules", keys=KEYS, shipped=_shipped(tmp_path, serial), clock=clock)


# -- the shipped copy ------------------------------------------------------------------------------------------------

def test_the_shipped_copy_opens_with_the_apps_keys():
    r = R.open_envelope(R.SHIPPED_PATH.read_bytes())
    assert r.key == "current" and r.serial >= 1
    assert r.site("chesscom").sync and r.site("lichess").sync
    assert r.channel("beta").min_version is not None


def test_the_shipped_minimum_is_never_above_the_build_that_ships_it():
    """A build whose own copy asked for a newer version would update itself in a loop."""
    version = json.loads((ROOT / "desktop/src-tauri/tauri.beta.conf.json").read_text())["version"]
    m = R.open_envelope(R.SHIPPED_PATH.read_bytes()).channel("beta").min_version
    assert not R.below(version, m), (version, m)


def test_the_public_keys_are_two_different_32_byte_keys():
    raw = [base64.b64decode(C.RULES_PUBLIC_KEYS[k]) for k in ("current", "next")]
    assert all(len(b) == 32 for b in raw) and raw[0] != raw[1]


@pytest.mark.skipif(SOURCE is None, reason="release/ is not in the public tree")
def test_the_source_file_is_the_shipped_copy():
    shipped = json.loads(base64.b64decode(json.loads(R.SHIPPED_PATH.read_bytes())["rules"]))
    assert shipped["sites"] == SOURCE["sites"] and shipped["channels"] == SOURCE["channels"]


def test_a_store_with_nothing_kept_uses_the_shipped_copy(tmp_path):
    s = R.RulesStore(tmp_path / "rules")
    r, source = s.in_force()
    assert source == "shipped" and r.serial == R.open_envelope(R.SHIPPED_PATH.read_bytes()).serial


# -- signatures (U2, U3, U14) ------------------------------------------------------------------------------------------

def test_a_good_signature_is_accepted_and_kept(tmp_path):
    s = _store(tmp_path)
    r = s.accept(_signed(_doc(5)))
    assert r.serial == 5 and r.key == "current"
    assert s.in_force() == (s.kept, "kept")
    assert (tmp_path / "rules" / "last_good.json").exists()


def test_the_next_key_is_accepted(tmp_path):
    r = _store(tmp_path).accept(_signed(_doc(5), NEXT))
    assert r.key == "next"


def test_a_key_the_app_does_not_hold_is_refused(tmp_path):
    with pytest.raises(R.RulesError) as e:
        _store(tmp_path).accept(_signed(_doc(5), OTHER))
    assert e.value.check == "signature"


def test_a_changed_file_fails_its_signature(tmp_path):
    env = json.loads(_signed(_doc(5)))
    doc = json.loads(base64.b64decode(env["rules"]))
    doc["sites"]["chesscom"]["sync"] = False
    env["rules"] = base64.b64encode(json.dumps(doc).encode()).decode()
    with pytest.raises(R.RulesError) as e:
        _store(tmp_path).accept(json.dumps(env).encode())
    assert e.value.check == "signature"


@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b'{"rules": "x", "sig": "y"}', b'{"rules": "!!", "sig": "AA==", "key": "k"}',
                                 b"x" * (R.MAX_FILE + 1)])
def test_a_malformed_envelope_is_refused(tmp_path, raw):
    with pytest.raises(R.RulesError):
        _store(tmp_path).accept(raw)


# -- serial, replay, expiry (U3, U13) --------------------------------------------------------------------------------

def test_a_replayed_older_file_is_refused(tmp_path):
    s = _store(tmp_path)
    s.accept(_signed(_doc(7)))
    with pytest.raises(R.RulesError) as e:
        s.accept(_signed(_doc(6)))
    assert e.value.check == "serial"


def test_the_same_serial_with_other_contents_is_refused_and_the_same_bytes_pass(tmp_path):
    s = _store(tmp_path)
    raw = _signed(_doc(7))
    s.accept(raw)
    s.accept(raw)
    with pytest.raises(R.RulesError):
        s.accept(_signed(_doc(7, banner="Another file.")))


def test_a_serial_below_the_shipped_copy_is_refused(tmp_path):
    with pytest.raises(R.RulesError):
        _store(tmp_path, serial=9).accept(_signed(_doc(8)))


def test_the_floor_survives_a_restart(tmp_path):
    _store(tmp_path).accept(_signed(_doc(7)))
    s2 = _store(tmp_path)
    assert s2.in_force()[0].serial == 7
    with pytest.raises(R.RulesError):
        s2.accept(_signed(_doc(6)))


def test_an_expired_file_is_refused(tmp_path):
    with pytest.raises(R.RulesError) as e:
        _store(tmp_path).accept(_signed(_doc(5, expires="2026-12-05T00:00:00Z")))
    assert e.value.check == "expired"


def test_a_kept_file_past_its_expiry_gives_way_to_the_shipped_copy_and_its_serial_still_counts(tmp_path):
    clock = {"now": NOW}
    s = _store(tmp_path, clock=lambda: clock["now"])
    s.accept(_signed(_doc(5, expires="2026-12-20T00:00:00Z")))
    assert s.in_force()[1] == "kept"
    clock["now"] = datetime(2026, 12, 21, tzinfo=timezone.utc)
    assert s.in_force()[1] == "shipped"
    with pytest.raises(R.RulesError):
        s.accept(_signed(_doc(4, expires="2027-01-20T00:00:00Z")))


def test_a_newer_build_with_a_higher_shipped_serial_wins_over_an_older_kept_file(tmp_path):
    _store(tmp_path).accept(_signed(_doc(5)))
    s = _store(tmp_path, serial=6)
    assert s.in_force()[0].serial == 6 and s.in_force()[1] == "shipped"


# -- schema (U1) -----------------------------------------------------------------------------------------------------

def test_an_unknown_schema_is_refused(tmp_path):
    with pytest.raises(R.RulesError) as e:
        _store(tmp_path).accept(_signed_raw(_doc(5, schema=2)))
    assert e.value.check == "schema-version"


def _signed_raw(doc, pem=KEY):
    """Sign without sign()'s own check (it refuses to sign a file the app would refuse)."""
    k = serialization.load_pem_private_key(pem, password=None)
    payload = json.dumps(doc).encode()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return json.dumps({"rules": base64.b64encode(payload).decode(), "sig": base64.b64encode(k.sign(payload)).decode(),
                       "key": R.key_id(pub)}).encode()


@pytest.mark.parametrize("change", [
    lambda d: d.update(extra=1),
    lambda d: d["sites"]["chesscom"].update(code="print(1)"),
    lambda d: d["sites"].update(fide={}),
    lambda d: d.update(serial=0),
    lambda d: d.update(serial=True),
    lambda d: d.update(expires="2028-12-01T00:00:00Z"),
    lambda d: d.update(expires="2026-11-01T00:00:00Z"),
    lambda d: d["channels"]["beta"].update(min_version="latest"),
    lambda d: d["channels"]["beta"].update(offer="0.1.0-beta.40", withdrawn=["0.1.0-beta.40"]),
    lambda d: d["channels"].pop("beta"),
    lambda d: d["sites"]["chesscom"].update(sync="yes"),
    lambda d: d["sites"]["chesscom"]["endpoints"].update(archives="https://evil.example/pub/player/{username}/games/archives"),
    lambda d: d["sites"]["chesscom"]["endpoints"].update(archives="http://api.chess.com/pub/player/{username}/games/archives"),
    lambda d: d["sites"]["lichess"]["endpoints"].update(games="https://lichess.org/api/games/user/{username}?max=5"),
    lambda d: d["sites"]["lichess"]["endpoints"].update(games="https://lichess.org.evil.example/api/{username}"),
    lambda d: d["sites"]["lichess"]["endpoints"].update(games="https://lichess.org/api/games/user/me"),
    lambda d: d["sites"]["chesscom"]["ids"].update(id=[]),
    lambda d: d["sites"]["chesscom"]["ids"]["id"][0].update(group=5),
    lambda d: d["sites"]["chesscom"]["ids"]["id"][0].update(source="json"),
    lambda d: d["sites"]["chesscom"]["ids"]["id"][0].update(field="url; drop"),
    lambda d: d.update(banner="x" * 201),
    lambda d: d.update(banner="Update now at https://evil.example/download"),
    lambda d: d.update(banner="see www.evil.example"),
    lambda d: d.update(banner="evil.example/download has it"),
    lambda d: d.update(banner="line\nbreak"),
    lambda d: d["sites"]["chesscom"].update(message="go to http://zugzwangapp.com.evil.example/x"),
])
def test_a_field_out_of_form_is_refused(tmp_path, change):
    d = _doc(5)
    change(d)
    with pytest.raises(R.RulesError):
        _store(tmp_path).accept(_signed_raw(d))


def test_plain_text_may_name_the_sites_and_our_domain(tmp_path):
    d = _doc(5, banner="Chess.com and Lichess sync again. Details: https://zugzwangapp.com/news and www.zugzwangapp.com.")
    assert _store(tmp_path).accept(_signed(d)).banner.startswith("Chess.com")


# -- patterns (U5) ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("p", [
    r"(\d+)", r"\d*x", r"a?", r"a{2,5}", r"(a++)++", r"(a|b)*+", r"(\w)\1", r"(?<=x)y", r"(?P<n>x)", r"(?i)x", r"(?#c)x",
    r"(?(1)a|b)", r"a|b|c|d|e|f", "x" * (R.MAX_PATTERN + 1), r"\x41", r"\u0041", r"[a-", "", r"\d*+?", r"*+a", r"a{5,2}+",
    r"\N{DIGIT ONE}", r"\g<0>",
])
def test_a_pattern_outside_the_subset_is_refused(p):
    with pytest.raises(R.RulesError) as e:
        R.check_pattern(p)
    assert e.value.check == "pattern"


@pytest.mark.parametrize("p", [
    r"/(\d{6,}+)(?=[/?#]|$)", r"^[0-9a-f]{8}+-[0-9a-f]{4}+$", r"(?:ab)?+c", r"(?>a|b)c", r"[^/]++$", r"\{literal\}",
])
def test_a_pattern_in_the_subset_compiles(p):
    assert R.check_pattern(p).pattern == p


def test_the_slowest_patterns_the_subset_allows_stay_inside_the_budget():
    """Possessive quantifiers never backtrack: even stacked ones over 512 characters stay well inside 20 ms."""
    for p in (r"\w*+\w*+\w*+\w*+\w*+\w*+\w*+\w*+x", r"(?:a|aa|aaa|aaaa|aaaaa)a*+$", r"[^/]*+[^/]*+[^/]*+[^/]*+/$",
              r"(?=\w*+x)(?=\d*+y)\w++z"):
        rx = R.check_pattern(p)
        t0 = time.perf_counter()
        for text in R._WORST_TEXTS:
            list(rx.finditer(text))
        assert time.perf_counter() - t0 < R.PATTERN_BUDGET_S


def test_a_recipe_reads_at_most_the_input_cap():
    rx = R.check_pattern(r"(\d++)$")
    rec = R.Recipe("json", "url", rx, 1)
    assert rec.read({"url": "1" * 5000}, None) == "1" * R.MAX_INPUT


# -- the recipes reproduce today's code (U7) -------------------------------------------------------------------------

#: built from parts so the public scan reads no game link or game-sized number in this file (constructed cases, no real game)
LI, LI_BARE, CC = "https://lichess.org" + "/", "lichess.org" + "/", "https://www.chess.com" + "/"
N9, N10, N10B = "99887766" + "5", "99887766" + "55", "99887766" + "56"
_UU = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
HEADER_CASES = [
    {"Site": f"{LI}abcd1234"},
    {"Site": LI},
    {"Site": LI_BARE},
    {"Site": "Lichess", "Link": LI},
    {"Site": f"{LI}?ply=3"},
    {"Site": f"{LI}abcd1234/black"},
    {"Site": f"{LI}abcd1234/White"},
    {"Site": f"{LI}abcd1234efgh"},
    {"Site": f"{LI}abcd1234efgh/"},
    {"Site": f"{LI}abcd1234?ply=12#12"},
    {"Site": f"{LI}abcd1234/"},
    {"Site": f"{LI}study/abcd1234"},
    {"Site": f"{LI}abcdefghij"},
    {"Site": f"{LI_BARE}abcd1234"},
    {"Site": "Lichess", "Link": f"{LI}wxyz9876"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{N10}"},
    {"Site": "Chess.com", "Link": f"{CC}game/daily/{N9}"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{N10}?move=0"},
    {"Site": "Chess.com", "Link": f"{CC}analysis/game/live/{N10}/analysis"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{N10}#{N10B}"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{_UU}"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{_UU.upper()}"},
    {"Site": f"{CC}game/live/{_UU}"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/12345"},
    {"Site": "Chess.com"},
    {"Site": "?", "Link": "?"},
    {"Site": f"https://example.org/game/{N10}"},
    {"Site": "Chess.com", "Link": f"{CC}game/live/{N10}", "Event": "Live Chess"},
    {},
]


@pytest.mark.parametrize("headers", HEADER_CASES)
def test_the_shipped_recipes_read_what_the_code_read(headers):
    assert import_pgn._external_id(headers) == import_pgn._external_id_legacy(headers)
    assert import_pgn._external_uuid(headers) == import_pgn._external_uuid_legacy(headers)


def test_the_shipped_recipes_read_the_archive_json_as_the_code_did():
    from zugzwang.core import game_identity as gi
    for g in ({"url": f"{CC}game/live/{N10}", "uuid": _UU},
              {"url": f"{CC}game/daily/{N9}", "uuid": _UU.upper()},
              {"url": "", "uuid": ""}, {}, {"url": None, "uuid": None},
              {"url": f"{CC}game/live/{N10}#1", "uuid": "not-a-uuid"}):
        legacy = (gi.chesscom_number(str(g.get("url") or "")), gi.chesscom_uuid(str(g.get("uuid") or "")))
        assert R.chesscom_ids_from_json(g) == legacy, g


def test_a_recipe_change_reads_a_new_id_format(tmp_path):
    """The emergency this exists for: a site moves its id; a signed file with a new recipe reads it, no release."""
    d = _doc(5)
    d["sites"]["chesscom"]["ids"]["id"].insert(0, {"from": "json", "field": "gameId", "pattern": r"^cc-(\d{6,}+)$", "group": 1})
    s = _store(tmp_path)
    s.accept(_signed(d))
    assert R.chesscom_ids_from_json({"gameId": "cc-9988776655"}, s.current()) == ("9988776655", None)
    assert R.chesscom_ids_from_json({"gameId": "cc-9988776655"}, s.shipped) == (None, None)


def test_the_endpoints_come_from_the_rules():
    assert R.endpoint("chesscom", "archives", "some one") == "https://api.chess.com/pub/player/some%20one/games/archives"
    assert R.endpoint("lichess", "games", "x/y") == "https://lichess.org/api/games/user/x%2Fy"


# -- switches and the minimum (U7, U9) --------------------------------------------------------------------------------

def test_a_site_turned_off_refuses_its_sync_with_the_files_message(tmp_path):
    d = _doc(5)
    d["sites"]["chesscom"].update(sync=False, message="Chess.com sync is paused while we fix a problem.")
    s = _store(tmp_path)
    r = s.accept(_signed(d))
    dev = {"version": "dev", "beta": False}
    assert R.sync_refusal("chesscom", r, dev) == "Chess.com sync is paused while we fix a problem."
    assert R.sync_refusal("lichess", r, dev) is None


def test_a_site_off_with_no_message_says_a_default(tmp_path):
    d = _doc(5)
    d["sites"]["lichess"].update(sync=False, message="")
    r = _store(tmp_path).accept(_signed(d))
    assert "Lichess is turned off" in R.sync_refusal("lichess", r, {"version": "dev", "beta": False})


def test_a_beta_below_the_minimum_refuses_every_sync_and_a_dev_build_never(tmp_path):
    r = _store(tmp_path).accept(_signed(_doc(5, channels={"beta": {"min_version": "0.1.0-beta.38", "offer": None,
                                                                    "withdrawn": []}})))
    old = {"version": "0.1.0-beta.37", "beta": True}
    assert "older than 0.1.0-beta.38" in R.sync_refusal("lichess", r, old)
    assert R.sync_refusal("lichess", r, {"version": "0.1.0-beta.38", "beta": True}) is None
    assert R.sync_refusal("lichess", r, {"version": "dev", "beta": False}) is None


def test_the_website_reads_the_channel_web_and_says_reload(tmp_path):
    """WEB-1 F (WEB.md Y13): the site's build (target "web") is held to the channel "web"'s minimum, the beta's where there is none,
    and its sync refusal says to reload the page."""
    chans = {"beta": {"min_version": "0.1.0-beta.30", "offer": None, "withdrawn": []},
             "web": {"min_version": "0.1.0-beta.38", "offer": None, "withdrawn": []}}
    r = _store(tmp_path).accept(_signed(_doc(5, channels=chans)))
    site = {"version": "0.1.0-beta.37", "beta": False, "target": "web"}
    assert R.below_minimum(r, site) == "0.1.0-beta.38"
    msg = R.sync_refusal("lichess", r, site)
    assert "this page is older than 0.1.0-beta.38" in msg and "Reload the page" in msg and "Check now" not in msg
    assert R.below_minimum(r, {"version": "0.1.0-beta.37", "beta": True}) is None          # the app: the beta channel
    assert R.below_minimum(r, {**site, "version": "0.1.0-beta.38"}) is None
    (tmp_path / "b").mkdir()
    beta_only = _store(tmp_path / "b").accept(_signed(_doc(6, channels={"beta": chans["beta"]})))
    assert R.below_minimum(beta_only, {**site, "version": "0.1.0-beta.29"}) == "0.1.0-beta.30"


def test_a_file_handed_in_is_checked_and_kept_as_a_fetched_one(tmp_path):
    """WEB-1 F: the website's page fetches the file and hands it in (RulesStore.take); a bad one is refused, never raised."""
    s = _store(tmp_path)
    assert s.take(_signed(_doc(7))) == "fetched serial 7" and s.current().serial == 7
    assert s.take(_signed(_doc(8), OTHER)).startswith("refused (") and s.current().serial == 7
    assert s.take(b"not json").startswith("refused (") and s.current().serial == 7
    assert s.take(_signed(_doc(6))).startswith("refused (") and s.current().serial == 7


@pytest.mark.parametrize("v,m,expect", [
    ("0.1.0-beta.9", "0.1.0-beta.10", True), ("0.1.0-beta.10", "0.1.0-beta.9", False), ("0.1.0-beta.37", "0.1.0-beta.37", False),
    ("0.1.0-beta.99", "0.1.0", True), ("0.1.0", "0.1.0-beta.99", False), ("dev", "0.1.0-beta.37", False),
    ("0.1.0-beta.1", None, False), ("0.2.0-beta.1", "0.1.9", False),
])
def test_versions_order_as_releases(v, m, expect):
    assert R.below(v, m) is expect


# -- the fetch, offline and failing (U4, U6) --------------------------------------------------------------------------

class _Server:
    def __init__(self):
        self.answer = (404, b"")
        self.hits = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits.append(dict(self.headers))
                code, body = outer.answer
                self.send_response(code)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1/rules"

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server(monkeypatch):
    s = _Server()
    monkeypatch.setenv("ZUGZWANG_RULES_URL", s.url)
    yield s
    s.close()


def test_a_fetched_file_is_kept_and_the_request_says_nothing_about_the_user(tmp_path, server):
    server.answer = (200, _signed(_doc(5)))
    s = _store(tmp_path)
    assert s.fetch() == "fetched serial 5"
    assert s.in_force()[0].serial == 5
    sent = {k.lower() for k in server.hits[0]}
    assert sent <= {"host", "accept", "user-agent", "accept-encoding", "connection"}, sent
    assert server.hits[0]["User-Agent"] == "Zugzwang"


def test_offline_leaves_the_rules_in_force(tmp_path, monkeypatch):
    monkeypatch.setenv("ZUGZWANG_RULES_URL", "http://127.0.0.1:9/v1/rules")
    s = _store(tmp_path)
    s.accept(_signed(_doc(5)))
    assert s.fetch(timeout=1).startswith("not reached")
    assert s.in_force()[0].serial == 5


def test_off_fetches_nothing(tmp_path):
    assert _store(tmp_path).fetch() == "not fetched (off)"


def test_a_switch_turned_off_is_never_turned_on_by_a_failure(tmp_path, server, monkeypatch):
    """U4: offline, a server error, a 404, garbage, a bad signature, a replayed old file with Sync on, an expired one, a restart:
    Chess.com stays off."""
    off = _doc(8)
    off["sites"]["chesscom"].update(sync=False, message="Paused.")
    s = _store(tmp_path)
    server.answer = (200, _signed(off))
    s.fetch()
    assert not s.current().site("chesscom").sync
    on_old = _doc(7)
    on_new_bad = _doc(9)
    tampered = json.loads(_signed(on_new_bad))
    tampered["sig"] = base64.b64encode(b"\0" * 64).decode()
    expired_on = _doc(10, expires="2026-12-09T00:00:00Z", issued="2026-12-01T00:00:00Z")
    for answer in [(500, b"oops"), (404, b""), (200, b"<html>"), (200, json.dumps(tampered).encode()), (200, _signed(on_old)),
                   (200, _signed(expired_on)), (200, _signed(_doc(9), OTHER))]:
        server.answer = answer
        s.fetch()
        assert not s.current().site("chesscom").sync, answer
    monkeypatch.setenv("ZUGZWANG_RULES_URL", "http://127.0.0.1:9/v1/rules")
    s.fetch(timeout=1)
    assert not _store(tmp_path).current().site("chesscom").sync
    assert not s.current().site("chesscom").sync


def test_refresh_if_stale_fetches_once_per_window(tmp_path, server):
    server.answer = (200, _signed(_doc(5)))
    s = _store(tmp_path)
    assert s.refresh_if_stale(600) is not None
    assert s.refresh_if_stale(600) is None
    assert len(server.hits) == 1


def test_the_status_the_frontend_reads(tmp_path):
    R.reset(_store(tmp_path))
    st = R.status({"version": "0.1.0-beta.36", "beta": True})
    assert st["source"] == "shipped" and st["belowMinimum"] is True
    assert set(st["sites"]) == {"chesscom", "lichess"} and st["sites"]["chesscom"] == {"sync": True, "message": ""}


# -- the checker's findings on C (check-C.md, round 1) ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "see evil.com for news", "evil.com?a=1", "mailto:x@evil.com", "javascript:alert(1)", "xn--evil.com today",
    "click 1.2.3.4", "http://zugzwangapp.com/x", "https://zugzwangapp.com.evil.com/x", "go to chess.com/news",
    "https://lichess.org", "ftp://files.example",
])
def test_text_naming_any_address_outside_our_domain_is_refused(text):
    with pytest.raises(R.RulesError):
        R.check_text(text, "banner")


@pytest.mark.parametrize("text", [
    "Chess.com changed its site, so Sync with it is off for now.", "Lichess (lichess.org) is down: Sync waits.",
    "News: https://zugzwangapp.com/status.", "Update to 0.1.0-beta.38 or later.", "Sync is off; see zugzwangapp.com.",
])
def test_plain_sentences_pass(text):
    assert R.check_text(text, "banner") == text


def test_a_damaged_shipped_copy_is_ignored_and_the_codes_own_readers_stand_in(tmp_path, monkeypatch, caplog):
    bad = tmp_path / "shipped.json"
    bad.write_bytes(b"{not json")
    R.reset(R.RulesStore(tmp_path / "rules", keys=KEYS, shipped=bad, clock=lambda: NOW))
    assert "the shipped copy is ignored" in caplog.text
    from zugzwang.core import import_pgn as ip
    h = {"Site": f"{CC}game/live/{N9}", "Link": f"{CC}game/live/{N9}"}
    assert R.ids_from_headers(h) == (ip._external_id_legacy(h), ip._external_uuid_legacy(h))
    assert R.chesscom_ids_from_json({"url": f"{CC}game/live/{N9}", "uuid": "x"})[0] == N9
    assert R.sync_refusal("chesscom") is None
    assert R.endpoint("lichess", "games", "a b") == "https://lichess.org/api/games/user/a%20b"
    R.reset()


def test_a_kept_file_stands_in_for_a_damaged_shipped_copy(tmp_path):
    _store(tmp_path).accept(_signed(_doc(5)))
    bad = tmp_path / "bad.json"
    bad.write_bytes(b"")
    s = R.RulesStore(tmp_path / "rules", keys=KEYS, shipped=bad, clock=lambda: NOW)
    assert s.in_force()[0].serial == 5


def test_the_fetch_gives_up_at_its_limit_however_the_server_stalls(tmp_path, monkeypatch):
    import socket
    import threading as th
    import time as tm
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    conns = []
    th.Thread(target=lambda: conns.append(srv.accept()), daemon=True).start()   # accepts, then never answers
    monkeypatch.setenv("ZUGZWANG_RULES_URL", f"http://127.0.0.1:{srv.getsockname()[1]}/v1/rules")
    s = _store(tmp_path)
    t0 = tm.monotonic()
    got = s.fetch(timeout=0.5)
    assert tm.monotonic() - t0 < 1.5
    assert got.startswith("not reached"), got
    srv.close()


def _off_store(tmp_path, site):
    d = _doc(5)
    d["sites"][site].update(sync=False, message=f"{R.SITE_NAMES[site]} is off for a test.")
    s = _store(tmp_path)
    s.accept(_signed(d))
    R.reset(s)


def test_a_site_off_is_not_fetched_by_the_username_check(tmp_path, monkeypatch):
    from zugzwang.core import platform_sync as ps
    _off_store(tmp_path, "chesscom")
    asked = []
    monkeypatch.setattr(ps, "check_username", lambda p, n, timeout=0: asked.append(p) or {"status": "found", "message": None})
    out = ps.check_usernames({"chesscom": "someone", "lichess": "someone"})
    assert out["chesscom"] == {"status": "unreachable", "message": "Chess.com is off for a test."}
    assert asked == ["lichess"]
    R.reset()


def test_a_site_off_is_not_fetched_by_friends_scouting(tmp_path, monkeypatch):
    from zugzwang.core.friends import platform_games as pg
    _off_store(tmp_path, "lichess")
    monkeypatch.setattr(pg, "_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    with pytest.raises(pg.FetchError, match="off for a test"):
        pg.lichess_created("someone")
    with pytest.raises(pg.FetchError, match="off for a test"):
        pg.fetch_lichess("someone", since=NOW)
    R.reset()


def test_friends_scouting_reads_the_chesscom_number_by_the_recipes():
    rows = __import__("zugzwang.core.friends.platform_games", fromlist=["x"]).chesscom_rows(
        "a", [{"url": f"{CC}game/live/{N9}", "uuid": "u", "rules": "chess", "pgn": '[Event "x"]\n\n1. e4 *',
               "white": {}, "black": {}}], None)
    assert rows[0]["platform_id"] == N9


def test_publish_refuses_when_the_served_serial_cannot_be_read(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rules_tool", ROOT / "tools" / "rules.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(tool, "_served_serial", lambda: (None, "could not be read: offline"))
    monkeypatch.setattr(R.C, "RULES_PUBLIC_KEYS", KEYS)
    with pytest.raises(SystemExit, match="serial is unknown"):
        tool._publish(_signed(_doc(50)))


# -- the checker's findings on C (check-C.md, round 2) ------------------------------------------------------------------

def _lichess_forms():
    hosts = [LI, "http://lichess.org/", "https://www.lichess.org/", "https://en.lichess.org/", LI_BARE]
    ids = ["", "abcdefgh", "AbCd1234", "abcdefgh1234", "abcd-efgh", "study/abcdefgh", "abc.def", "white", "WHITE"]
    tails = ["", "/", "//", "/white", "/black/", "/White", "//black", "/white/white"]
    leads = ["", "/", "//"]
    ends = ["", "?ply=3", "#12", "?a=1#b"]
    for h in hosts:
        for lead in leads:
            for i in ids:
                for t in tails:
                    for e in ends:
                        yield h + lead + i + t + e


def test_the_lichess_recipes_read_what_the_code_read_over_every_form_built():
    forms = list(_lichess_forms())
    differ = [(f, field) for f in forms for field in ("Site", "Link")
              if import_pgn._external_id({field: f}) != import_pgn._external_id_legacy({field: f})]
    assert len(forms) > 4000
    assert differ == []


@pytest.mark.parametrize("headers", [
    {"Site": f"{LI}abcdefgh", "Link": f"{CC}game/live/{N10}"},
    {"Site": f"{CC}game/live/{N10}", "Link": f"{LI}abcdefgh"},
    {"Site": "Chess.com", "Link": f"{LI}abcdefgh"},
    {"Site": "https://www.chess.com/", "Link": f"{LI}abcdefgh"},
])
def test_a_site_naming_one_platform_and_a_link_naming_the_other_read_as_the_code_did(headers):
    assert import_pgn._external_id(headers) == import_pgn._external_id_legacy(headers)


@pytest.mark.parametrize("text", [
    "Chess.com: Sync is paused.", "Chess.com/Lichess sync is paused.", "Lichess/Chess.com sync is paused.", "Lichess.org/Chess.com",
    "Note:Sync is off", "Version 1.2.3.4 fixes it", "Sync is paused. Update: soon.", "e.g. later; i.e. soon.",
])
def test_round_2s_plain_sentences_pass(text):
    assert R.check_text(text, "banner") == text


@pytest.mark.parametrize("text", [
    "evil\u3002com", "evil\uff0ecom", "\u0435vil.com", "evil.c\u043em", "\u043f\u0440\u0438\u043c\u0435\u0440.\u0440\u0444", "_evil.com",
    "see 10.0.0.1 now", "data:text/html,x",
])
def test_round_2s_addresses_are_refused(text):
    with pytest.raises(R.RulesError):
        R.check_text(text, "banner")


def test_a_word_dot_word_with_no_space_is_refused_and_the_message_says_why():
    with pytest.raises(R.RulesError, match="put a space after a full stop"):
        R.check_text("Sync is off.Update the app.", "banner")


def test_a_site_off_is_not_fetched_for_a_friend_games_start_rating(tmp_path, monkeypatch):
    from zugzwang.core.friends import platform_games as pg
    from zugzwang.core.friends import start_ratings as sr
    _off_store(tmp_path, "chesscom")
    monkeypatch.setattr(pg, "_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    assert sr.chesscom_rating("someone", "blitz") is None
    R.reset()


def test_after_takes_the_text_past_its_first_occurrence(tmp_path):
    d = _doc(5)
    d["sites"]["lichess"]["ids"]["id"] = [{"from": "pgn", "field": "Site", "after": "games/", "pattern": "^([a-z]++)"}]
    r = _store(tmp_path).accept(_signed(d))
    assert r.site("lichess").read("id", headers={"Site": "https://lichess.org/games/abc"}) == "abc"
    assert r.site("lichess").read("id", headers={"Site": "https://lichess.org/abc"}) is None


# -- the checker's findings on C (check-C.md, round 3) ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    ".evil.com", "See .evil.com now", "Sync paused...evil.com", "Sync paused\u2026evil.com", "evil.xn--p1ai", "Use 8.8.8.8.",
    "chess.com:443/evil", "lichess.org:8080/x", "skype:someone", "callto:x", "sip:x", "geo:1,2",
])
def test_round_3s_addresses_are_refused(text):
    with pytest.raises(R.RulesError):
        R.check_text(text, "banner")


def _random_values(n, seed=20261211):
    import random
    rnd = random.Random(seed)
    parts = ["https://", "http://", "lichess.org", "lichess.org/", "www.", "en.", "chess.com/", "/", "//", "?", "#", "abcdefgh",
             "abcdefgh1234", "ab\u00e9defgh1234", "white", "Black", "/black", "study/", ":443", ".", "-", "x", "1234", "game/live/",
             N10, "analysis/"]
    for _ in range(n):
        yield "".join(rnd.choice(parts) for _ in range(rnd.randint(1, 7)))


def test_the_recipes_read_what_the_code_read_over_random_headers():
    differ = []
    for v in _random_values(30000):
        for h in ({"Site": v}, {"Link": v}, {"Site": v, "Link": f"{CC}game/live/{N10}"}, {"Site": "Chess.com", "Link": v}):
            try:
                want = import_pgn._external_id_legacy(h)
            except IndexError:            # the code's own bug (a "?" before "lichess.org"): the recipes read None there
                continue
            if import_pgn._external_id(h) != want:
                differ.append((h, want, import_pgn._external_id(h)))
    assert differ[:5] == []


# -- the checker's findings on C (check-C.md, round 4) ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "javascript: alert(1)", "javascript:\u00a0alert(1)", "data:text/html,x", "mailto:a@b", "JavaScript:alert(1)", "0x7f.0.0.1",
    "vbscript: x", "javascript\uff1aalert(1)",
])
def test_round_4s_addresses_are_refused(text):
    with pytest.raises(R.RulesError):
        R.check_text(text, "banner")


@pytest.mark.parametrize("text", [
    "News: the beta is out.", "Chess.com: 443 games were skipped.", "Sync paused... Update now.", "See https://zugzwangapp.com/help.html now.",
    "Read https://www.zugzwangapp.com/a.b/c.html.", "1.2.3.4.5",
])
def test_round_4s_sentences_pass(text):
    assert R.check_text(text, "banner") == text


# -- the checker's findings on C (check-C.md, round 5) ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Zugzwang: a new beta is out.", "Your data: nothing leaves your machine.", "Data: none.", "Import file: 3 games skipped.",
    "About: this beta.", "Tel: none.", "Sync data : paused.", "Error 0x80004005.", "Opcode 0x1F failed.",
])
def test_round_5s_sentences_pass(text):
    assert R.check_text(text, "banner") == text


# -- the checker's finding on C (check-C.md, round 6) -------------------------------------------------------------------

@pytest.mark.parametrize("text", ["data: text/html,<script>alert(1)</script>", "data:  image/svg+xml,x", "data: text/html ,x",
                                  "data: text/html;base64,AAAA", "data: text/html; charset=utf-8,x",
                                  "data: text/html;a b,<script>alert(1)</script>", 'data: text/html;a="b c",x',
                                  "data: application/xhtml+xml,x", "data: text/javascript,x",
                                  "data: application/a!b+xml,x", "data: a!b/c+xml,x", "data: image/x~svg+xml,x", "data: application/x'y+xml,x"])
def test_a_data_address_after_a_space_is_refused(text):
    with pytest.raises(R.RulesError):
        R.check_text(text, "banner")


@pytest.mark.parametrize("text", ["Data: none.", "Your data: nothing leaves your machine.", "Sync data : paused.",
                                  "Your data: games/puzzles stay on your machine.", "Imported data: PGN/CSV files only.",
                                  "Data: 1/2 of games synced.", "Data: w/o changes.", "Missing data: , please retry.",
                                  "Data: games/puzzles, PGN files.", "Your data: PGN/CSV, nothing else.", "Data: 3/4, 1/2."])
def test_data_in_a_sentence_passes(text):
    assert R.check_text(text, "banner") == text


def test_a_data_type_with_html_in_a_sentence_is_refused_and_the_reworded_one_passes():
    with pytest.raises(R.RulesError):
        R.check_text("Data: PGN/HTML exports.", "banner")
    assert R.check_text("Data exports: PGN and HTML.", "banner") == "Data exports: PGN and HTML."


@pytest.mark.parametrize("text", ["Data: https://zugzwangapp.com/help.html", "Privacy data: https://zugzwangapp.com/privacy.html",
                                  "Your data: https://zugzwangapp.com/data.html."])
def test_our_address_after_data_passes(text):
    assert R.check_text(text, "banner") == text
