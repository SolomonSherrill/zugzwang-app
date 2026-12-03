"""ANALYSIS-1 B: the explorer (OPENING_DATA.md "Explorer slices"; DESIGN.md ANALYSIS-1 rulings 4 and 5).

The ZEX1 file format, Polyglot moves, rows, the verified download, placing the user (a Lichess user, a Chess.com-only
user, below the ChessGoals floor, no rating, a chosen band), your games (either colour, cached, incremental) and the
sidecar's methods. Constructed data only; the figures against the real index are `tools/explorer/check_explorer.py`.
"""
import hashlib
import io
import json
import sqlite3
from tests.sidecar_patch import patch_sidecar

import chess
import chess.polyglot
import pytest

import sidecar.main as sidecar
from zugzwang.core import explorer as E
from zugzwang.core.database import Database


def _board(*sans):
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return b


def _records(pairs):
    """[(board, san, n, w, d)] → sorted ZEX1 records."""
    out = []
    for b, san, n, w, d in pairs:
        out.append((E.poly_key(b), E.poly_move(b, b.parse_san(san)), n, w, d))
    return sorted(out)


# ── the file format ───────────────────────────────────────────────────────────

def test_round_trip_and_blocks_hold_whole_positions(tmp_path):
    start, e4, d4 = _board(), _board("e4"), _board("d4")
    pairs = [(start, "e4", 100, 40, 20), (start, "d4", 80, 30, 30), (start, "c4", 3, 1, 1),
             (e4, "e5", 50, 20, 10), (e4, "c5", 40, 15, 5), (d4, "d5", 70, 25, 25)]
    recs = _records(pairs)
    p = tmp_path / "t.zex"
    E.write_records(p, recs, {"kind": "elite"}, block_records=2)    # tiny blocks: positions must not straddle
    f = E.ExplorerFile(p)
    assert f.meta == {"kind": "elite"} and f.n_records == 6
    for k in {r[0] for r in recs}:
        assert sorted(f.moves(k)) == sorted((r[1], r[2], r[3], r[4]) for r in recs if r[0] == k)
    assert f.moves(E.poly_key(_board("Nf3"))) == []
    assert f.moves(0) == [] and f.moves(2 ** 64 - 1) == []
    f.close()


def test_not_an_explorer_file(tmp_path):
    p = tmp_path / "x.zex"
    p.write_bytes(b"\0" * 64)
    with pytest.raises(ValueError):
        E.ExplorerFile(p)


def test_polyglot_moves_castling_and_promotion():
    b = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    # castling is the king taking its rook (OPENING_DATA.md "The index")
    assert E.poly_move(b, chess.Move.from_uci("e1g1")) == (7 | 0 << 3 | 4 << 6 | 0 << 9)
    assert E.poly_move(b, chess.Move.from_uci("e1c1")) == (0 | 0 << 3 | 4 << 6 | 0 << 9)
    p = chess.Board("8/P7/8/8/8/8/8/k6K w - - 0 1")
    assert E.poly_move(p, chess.Move.from_uci("a7a8q")) >> 12 == 4
    assert E.poly_move(p, chess.Move.from_uci("a7a8n")) >> 12 == 1
    # the key is python-chess's Polyglot hash
    assert E.poly_key(chess.Board()) == 0x463B96181691FC9C


def test_rows_legal_only_most_played_first():
    b = chess.Board()
    stats = {E.poly_move(b, b.parse_san("d4")): [80, 30, 30], E.poly_move(b, b.parse_san("e4")): [100, 40, 20],
             12345: [9, 1, 1]}                     # not a legal move here: dropped
    r = E.rows_for(b, stats)
    assert [x["san"] for x in r["rows"]] == ["e4", "d4"]
    assert r["rows"][0] == {"uci": "e2e4", "san": "e4", "games": 100, "white": 40, "draws": 20, "black": 40}
    assert (r["total"], r["white"], r["draws"], r["black"]) == (180, 70, 50, 60)


# ── the download ──────────────────────────────────────────────────────────────

class _Resp(io.BytesIO):
    pass


def _spec(tmp_path, data):
    return E.ExplorerSpec("elite", "elite", "zugzwang-explorer-elite.zex", len(data),
                          hashlib.sha256(data).hexdigest(), "https://example.invalid/x")


def test_download_verifies_and_installs(tmp_path):
    data = b"ZEX1" + b"x" * 5000
    s = _spec(tmp_path, data)
    seen = []
    path = E.download(s, progress=lambda g, n: seen.append((g, n)), opener=lambda u, t: _Resp(data))
    assert path.read_bytes() == data and E.installed(s) and seen[-1] == (len(data), len(data))
    assert path.parent == E.explorer_dir()


def test_download_corrupt_or_cancelled_leaves_nothing(tmp_path):
    data = b"ZEX1" + b"x" * 5000
    s = _spec(tmp_path, data)
    with pytest.raises(E.DownloadFailed):
        E.download(s, opener=lambda u, t: _Resp(data[:-1] + b"y"))
    with pytest.raises(E.Cancelled):
        E.download(s, opener=lambda u, t: _Resp(data), cancelled=lambda: True)
    with pytest.raises(E.DownloadFailed):
        E.download(s, opener=lambda u, t: _Resp(data[:100]))
    assert not E.installed(s) and list(E.explorer_dir().glob("*")) == []


# ── placing the user (ruling 5) ───────────────────────────────────────────────

def _r(platform, speed, games, rating):
    return {"platform": platform, "speed": speed, "games": games, "rating": rating, "at": None}


def test_band_of_matches_the_index():
    assert [E.band_of(r) for r in (599, 600, 799, 1199, 1200, 2599, 2600, 3200)] == [0, 1, 1, 3, 4, 10, 11, 11]
    assert E.band_range(0) == (None, 599) and E.band_range(5) == (1400, 1599) and E.band_range(11) == (2600, None)


def test_a_lichess_user_uses_their_own_rating():
    p = E.place_user([_r("lichess", "blitz", 300, 1523), _r("chesscom", "blitz", 900, 700)])
    assert p["origin"] == "lichess" and p["speed"] == "blitz" and p["bands"] == [4, 5, 6]
    assert p["label"] == "Lichess blitz games 1200–1799"
    assert p["source"] == "From your Lichess blitz rating, 1523"
    assert p["files"] == ["level-blitz-4", "level-blitz-5", "level-blitz-6"]


def test_a_chesscom_only_user_is_converted_with_chessgoals():
    # ChessGoals (the dated copy): Chess.com blitz 600 = Lichess blitz 1160, 700 = 1225
    p = E.place_user([_r("chesscom", "blitz", 2263, 600), _r("chesscom", "rapid", 857, 900)])
    assert p["origin"] == "chesscom" and p["mostPlayed"] == "blitz" and p["lichessRating"] == 1160
    assert p["band"] == 3 and p["bands"] == [2, 3, 4] and p["label"] == "Lichess blitz games 800–1399"
    assert p["source"] == "From your Chess.com Blitz rating, 600 (≈ Lichess 1160, ChessGoals)"
    assert E.chesscom_to_lichess(650, "blitz") == (1192, "ok")         # halfway between rows, rounded
    # classical converts from the Chess.com Rapid column (as friends/rating_compare.py)
    q = E.place_user([_r("chesscom", "classical", 5, 905)], speed="classical")
    assert q["lichessRating"] == 1540 and "Chess.com Rapid rating, 905" in q["source"]


def test_below_the_floor_takes_the_lowest_bands_labelled():
    # floor: Chess.com blitz 500 (= Lichess 1090, band 3); rapid 815 (= Lichess 1290, band 4)
    p = E.place_user([_r("chesscom", "blitz", 50, 420)])
    assert p["belowFloor"] and p["bands"] == [0, 1, 2, 3] and p["label"] == "Lichess blitz games under 1200"
    assert "below the ChessGoals table's floor (500)" in p["source"]
    q = E.place_user([_r("chesscom", "rapid", 50, 700)])
    assert q["belowFloor"] and q["label"] == "Lichess rapid games under 1400"


def test_no_rating_and_a_chosen_band_and_a_chosen_speed():
    p = E.place_user([])
    assert p["origin"] == "none" and p["speed"] == "blitz" and p["bands"] == [4, 5, 6]
    assert p["source"].startswith("No rating of yours")
    c = E.place_user([_r("chesscom", "blitz", 50, 600)], band=0)
    assert c["origin"] == "chosen" and c["bands"] == [0, 1] and c["label"] == "Lichess blitz games under 800"
    top = E.place_user([], band=11)
    assert top["bands"] == [10, 11] and top["label"] == "Lichess blitz games 2400+"
    s = E.place_user([_r("chesscom", "blitz", 50, 600), _r("chesscom", "bullet", 9, 600)], speed="bullet")
    assert s["speed"] == "bullet" and s["mostPlayed"] == "blitz" and s["files"][0].startswith("level-bullet-")


# ── your games ────────────────────────────────────────────────────────────────

def _pgn(moves, result, white="me", black="them", welo=1000, belo=1000):
    return (f'[Event "Rated"]\n[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n'
            f'[WhiteElo "{welo}"]\n[BlackElo "{belo}"]\n[TimeControl "180"]\n\n{moves} {result}\n')


def _add_game(db_path, moves, result, color, source="chesscom", speed="blitz", played="2026-11-01T10:00:00+00:00",
              **kw):
    con = sqlite3.connect(db_path)
    con.execute("INSERT INTO games (played_at, player_color, skill_level, result, termination, move_count, pgn, "
                "final_fen, source, speed) VALUES (?, ?, 0, ?, 'normal', 0, ?, '', ?, ?)",
                (played, color, result, _pgn(moves, result, **kw), source, speed))
    con.commit()
    con.close()


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "zugzwang.db"
    Database(p).close()
    return p


def test_your_games_either_colour_cached_and_incremental(db, tmp_path):
    _add_game(db, "1. e4 e5 2. Nf3", "1-0", "white")
    _add_game(db, "1. e4 c5", "0-1", "black")
    _add_game(db, "1. d4 d5", "1/2-1/2", "white")
    cache = tmp_path / "cache" / "g.bin"
    g = E.GamesIndex(cache)
    g.ensure(db)
    assert g.ready(db) and g.walked == 3
    r = E.lookup(chess.Board(), "games", library=E.Library(), games=g)
    assert [(x["san"], x["games"], x["white"], x["draws"], x["black"]) for x in r["rows"]] == [
        ("e4", 2, 1, 0, 1), ("d4", 1, 0, 1, 0)]
    assert r["asWhite"] == 2
    # a new game: only it is walked
    _add_game(db, "1. e4 e5", "0-1", "black")
    g.ensure(db)
    assert g.walked == 4
    assert E.lookup(_board("e4"), "games", library=E.Library(), games=g)["rows"][0]["games"] == 2
    # read back from the cache: nothing walked
    g2 = E.GamesIndex(cache)
    g2.ensure(db)
    assert g2.walked == 0 and g2._pos == g._pos
    # a game removed: rebuilt
    con = sqlite3.connect(db)
    con.execute("DELETE FROM games WHERE id = 1")
    con.commit()
    con.close()
    g2.ensure(db)
    assert g2.walked == 3


def test_your_games_leave_out_games_attributed_to_someone_else(db, tmp_path):
    _add_game(db, "1. e4 e5", "1-0", "white")
    _add_game(db, "1. d4 d5", "1-0", "white")
    con = sqlite3.connect(db)
    con.execute("ALTER TABLE games ADD COLUMN not_owner INTEGER NOT NULL DEFAULT 0")   # the attribution schema's column
    con.execute("UPDATE games SET not_owner = 1 WHERE id = 2")
    con.commit()
    con.close()
    g = E.GamesIndex(tmp_path / "g.bin")
    g.ensure(db)
    assert [x["san"] for x in E.lookup(chess.Board(), "games", library=E.Library(), games=g)["rows"]] == ["e4"]
    assert g.signature(db) == (1, 1)


def test_user_ratings_from_the_database(db):
    _add_game(db, "1. e4 e5", "1-0", "white", welo=640, played="2026-11-01T10:00:00+00:00")
    _add_game(db, "1. e4 e5", "1-0", "black", belo=655, played="2026-11-02T10:00:00+00:00")
    _add_game(db, "1. e4 e5", "1-0", "white", source="lichess", speed="rapid", welo=1490)
    _add_game(db, "1. e4 e5", "1-0", "white", source="local", speed="rapid", welo=0)
    rs = {(r["platform"], r["speed"]): r for r in E.user_ratings(db)}
    assert set(rs) == {("chesscom", "blitz"), ("lichess", "rapid")}
    assert rs[("chesscom", "blitz")]["rating"] == 655 and rs[("chesscom", "blitz")]["games"] == 2
    p = E.place_user(list(rs.values()))
    assert p["speed"] == "blitz" and p["origin"] == "chesscom"
    assert E.place_user(list(rs.values()), speed="rapid")["origin"] == "lichess"


# ── the sidecar ───────────────────────────────────────────────────────────────

@pytest.fixture
def sent(monkeypatch):
    frames = []
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: frames.append(obj))
    return frames


@pytest.fixture
def manifest(tmp_path, monkeypatch):
    """A manifest naming an elite file and the three blitz slices around band 5, served from memory."""
    start = chess.Board()
    files = {"elite": _records([(start, "e4", 100, 40, 20), (start, "d4", 80, 30, 30)])}
    for band, n in ((4, 10), (5, 20), (6, 30)):
        files[f"level-blitz-{band}"] = _records([(start, "e4", n, n // 2, 0), (start, "d4", n // 10, 0, 0)])
    blobs, entries = {}, []
    for fid, recs in files.items():
        p = tmp_path / "src" / f"{fid}.zex"
        p.parent.mkdir(exist_ok=True)
        E.write_records(p, recs, {"kind": "x"})
        data = p.read_bytes()
        blobs[fid] = data
        e = {"id": fid, "kind": "elite" if fid == "elite" else "level", "file": p.name, "bytes": len(data),
             "sha256": hashlib.sha256(data).hexdigest()}
        if fid != "elite":
            e.update(band=int(fid.rsplit("-", 1)[1]), speed="blitz")
        entries.append(e)
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps({"release": "explorer-v1", "release_base": "https://example.invalid/", "files": entries,
                              "sources": {}}))
    monkeypatch.setattr(E, "MANIFEST_PATH", mp)
    E._manifest.cache_clear()
    yield blobs
    E._manifest.cache_clear()


def test_the_shipped_manifest_names_every_slice():
    E._manifest.cache_clear()
    info = E.manifest_info()
    ids = {s.id for s in E.manifest()}
    assert info["release"] == "explorer-v1" and "/latest/" not in info["release_base"]
    assert info["release_base"].endswith("/releases/download/explorer-v1/")
    assert "elite" in ids
    assert ids == {"elite"} | {E.level_id(b, sp) for b in range(E.N_BANDS) for sp in E.SPEEDS}
    for s in E.manifest():
        assert len(s.sha256) == 64 and s.bytes > 0 and s.file.endswith(".zex")


def test_the_analysis_screen_counts_as_a_live_screen():
    # the engine budget reserves for Analysis as for Review's FEN path, and the activity line names it
    b = sidecar.EngineBudget()
    b.set_screen("analysis")
    assert b.screen_name() == "Analysis" and b.reserved() == 1


def test_sidecar_status_lookup_and_download(manifest, sent, db, monkeypatch, tmp_path):
    srv = object.__new__(sidecar.Server)
    srv._db_path = db
    _add_game(db, "1. e4 e5", "1-0", "white", welo=1450)      # Chess.com blitz 1450: Lichess ≈ 1825, band 7
    srv._handle_request({"id": 1, "method": "explorer_status", "params": {"band": 5}})
    st = sent[-1]["result"]
    assert st["placement"]["files"] == ["level-blitz-4", "level-blitz-5", "level-blitz-6"]
    assert not any(f["installed"] for f in st["files"]) and st["job"] is None
    srv._handle_request({"id": 2, "method": "explorer_lookup",
                         "params": {"fen": chess.STARTING_FEN, "source": "level", "band": 5}})
    r = sent[-1]["result"]
    assert r["rows"] == [] and r["missing"] == ["level-blitz-4", "level-blitz-5", "level-blitz-6"]
    # download, served from memory, then the lookup sums the three bands
    monkeypatch.setattr("zugzwang.core.books._default_open",
                        lambda url, timeout: _Resp(manifest[next(k for k in manifest if url.endswith(k + ".zex"))]))
    srv._handle_request({"id": 3, "method": "explorer_download",
                         "params": {"ids": ["elite", "level-blitz-4", "level-blitz-5", "level-blitz-6"]}})
    assert sent[-1]["result"]["started"] is True
    srv._explorer()["job_thread"].join(5)
    assert any(f.get("event") == "explorer_done" for f in sent)
    srv._handle_request({"id": 4, "method": "explorer_lookup",
                         "params": {"fen": chess.STARTING_FEN, "source": "level", "band": 5}})
    r = sent[-1]["result"]
    assert [(x["san"], x["games"]) for x in r["rows"]] == [("e4", 60), ("d4", 6)]
    assert r["placement"]["label"] == "Lichess blitz games 1200–1799"
    srv._handle_request({"id": 5, "method": "explorer_lookup", "params": {"fen": chess.STARTING_FEN, "source": "elite"}})
    assert sent[-1]["result"]["total"] == 180
    # your games: pending while indexed, then the rows
    srv._handle_request({"id": 6, "method": "explorer_lookup", "params": {"fen": chess.STARTING_FEN, "source": "games"}})
    assert sent[-1]["result"]["pending"] is True
    srv._explorer()["games_thread"].join(10)
    assert any(f.get("event") == "explorer_games_ready" for f in sent)
    srv._handle_request({"id": 7, "method": "explorer_lookup", "params": {"fen": chess.STARTING_FEN, "source": "games"}})
    assert sent[-1]["result"]["rows"][0]["san"] == "e4"
    assert (tmp_path / "cache" / "explorer_games.bin").exists()      # beside the database, as Insights' cache
