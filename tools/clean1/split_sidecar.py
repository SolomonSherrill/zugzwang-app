#!/usr/bin/env python3
"""CLEAN-1 C: split sidecar/main.py into one module per feature, mechanically (FIXPLAN CLEAN-1-RUN, part C).

    .venv/bin/python tools/clean1/split_sidecar.py <tree>

Reads <tree>/sidecar/main.py and writes <tree>/sidecar/features/*.py and a new main.py. Every moved piece is the
source text as it was (a method keeps its comments, decorators and body), moved by the table below: `Server`'s
members into a mixin class of their feature's module, module-level classes and functions into the module of the feature
that owns them. The only edit inside moved code: the protocol's writers and the clock (`_send`, `_reply`,
`_reply_error`, `_emit`, `_today`, `_utcnow`) are called through `common.`, so one patch (a test's) reaches every
module. Each module's imports are the ones main.py had for the names it uses. Run once, on the commit before part C;
kept as the record of how the split was made.
"""
from __future__ import annotations

import ast
import re
import sys
import textwrap
from pathlib import Path

COMMON = {"_send", "_reply", "_reply_error", "_emit", "_today", "_utcnow"}

# module -> (docstring, mixin class name or None, Server members, module-level names)
TABLE = {
    "common": ("What every feature module shares: the protocol's writers (one lock, one stream), the clock the trainer "
               "and Practice read, and the log's path.", None, [],
               ["PROTOCOL_VERSION", "_out_lock", "_send", "_today", "_reply", "_reply_error", "_emit", "_utcnow",
                "_log_path"]),
    "engine": ("The engines' shared pieces: the core budget every bulk engine asks, how a bulk engine is opened, and "
               "the message when one dies.", None, [],
               ["_analysis_engine_starter", "_move_label", "_death_message", "EngineBudget"]),
    "records": ("The stored records kept up in the background: pattern facts, the brilliant backfill, the coach's "
                "moments and the tactical timeline, refilled for the runs that lack them.", "RecordsMixin",
                ["_start_facts_refill", "_start_brilliant_backfill", "_start_coach_refill", "_coach_scanned",
                 "_timeline", "_timeline_busy", "_timeline_again", "_start_timeline_refill", "_save_timeline_rows",
                 "_timeline_done", "_refill_dirty_facts"],
                ["_stamp_brilliant", "_write_pattern_facts"]),
    "app": ("The app itself: ping, what this build is, the engine's state and path, the background jobs, flags and "
            "client errors, the active screen.", "AppMixin",
            ["rpc_ping", "rpc_app_info", "_flags_path", "_flags_dir_ready", "rpc_flag_item", "rpc_client_error",
             "rpc_set_active_screen", "rpc_engine_status", "rpc_set_stockfish_path", "rpc_background_jobs"], []),
    "play": ("Play against Stockfish: the game engine's thread, the session's moves, draws, resignations and the "
             "clock's flag.", "PlayMixin",
             ["rpc_new_game", "rpc_user_move", "rpc_resign", "rpc_draw", "rpc_flag", "rpc_abandon", "rpc_get_state",
              "_request_engine_move", "_apply_engine_move", "_finish", "_require_session"],
             ["draw_decision", "EngineWorker"]),
    "games": ("Your games: the list and its pages, Home's summary, PGN import, syncing from Lichess and Chess.com and "
              "analysing what was synced.", "GamesMixin",
              ["rpc_list_games", "rpc_games_page", "rpc_home_summary", "rpc_import_pgn", "_clamp_depth",
               "rpc_sync_status", "rpc_check_usernames", "rpc_start_sync", "rpc_analyze_pending", "rpc_cancel_sync",
               "rpc_repair_colors", "_after_sync"],
              ["RunHalted", "_pgn_label", "SyncRunner", "_parse_elo", "_game_names", "_game_dict"]),
    "review": ("Review and Analysis: a game's moves and analysis, the cards, the report, the extras, a game analysed "
               "on request, and the live engine on a position (the lines, labels on dragged moves, threats, Try "
               "it).", "ReviewMixin",
               ["_analysis_jobs", "rpc_get_game", "rpc_explain_move", "_panel_plan", "_timeline_record",
                "rpc_game_report", "_spar_report", "rpc_review_extras", "rpc_analyze_game", "rpc_cancel_analysis",
                "_on_analysis_event", "_live_engine_version", "_analysis_engine_version", "rpc_analyze_fen",
                "rpc_threat", "rpc_judge_move", "rpc_probe_move", "rpc_analysis_live", "_analysis_stream",
                "_label_background", "_analysis_rating", "rpc_label_line", "rpc_analysis_live_stop"],
               ["AnalysisRunner", "FenAnalysisRunner", "_ma_dict"]),
    "coach": ("The coach and Practice: Focus and what is behind it, today's Practice queue and its answers.",
              "CoachMixin",
              ["_coach_reading", "rpc_coach_overview", "_save_practice_items", "_practice_state", "_probes_possible",
               "_practice_counts", "rpc_practice_status", "rpc_practice_session", "rpc_practice_answer",
               "_coach_patterns"],
              ["_HEADER", "_coach_games", "_practice_items_for", "CoachRunner"]),
    "insights": ("Insights: the aggregate over your games, built off the dispatch thread.", "InsightsMixin",
                 ["rpc_insights"], ["InsightsRunner"]),
    "spar": ("Spar and Humanlike: the user's level, the opponent's plans, a game against the coach or Maia and its "
             "end.", "SparMixin",
             ["_user_level", "_opponent_plans", "_spar_focus", "_level_json", "rpc_spar_setup", "rpc_spar_games",
              "rpc_spar_new_game", "_spar_request", "_spar_apply", "_spar_finish"], []),
    "maia": ("Maia: its runtime, its models' download and removal, and its predictions.", "MaiaMixin",
             ["_maia_rt", "_maia_dl", "_maia_on", "_maia_runtime", "rpc_maia_status", "rpc_maia_download",
              "rpc_maia_cancel", "rpc_maia_remove", "rpc_maia_unload", "rpc_maia_predict"],
             ["MaiaDownloadRunner"]),
    "puzzles": ("Puzzles: the Lichess file's import and update, the rating, the next puzzles, attempts, sessions, the "
                "summary and the leaderboard.", "PuzzlesMixin",
                ["_install_puzzles_file", "rpc_puzzle_status", "rpc_import_puzzles", "rpc_download_puzzles",
                 "rpc_puzzle_check_update", "rpc_cancel_puzzle_import", "_on_import_done", "rpc_get_puzzle_rating",
                 "rpc_next_puzzles", "rpc_rate_puzzle", "rpc_save_puzzle_attempt", "rpc_start_puzzle_session",
                 "rpc_update_puzzle_session", "rpc_puzzle_summary", "rpc_count_theme_puzzles",
                 "rpc_puzzle_leaderboard"],
                ["PuzzleImportRunner"]),
    "trainer": ("The opening trainer: its book, the lobby, an opening's lines and progress, the schedule and the "
                "review queue, book moves and replies, the engine's check of a line and the background check.",
                "TrainerMixin",
                ["rpc_trainer_book_install", "_trainer_book_installed", "_trainer_path", "_trainer_ob",
                 "_load_trainer_book", "_line_progress", "_family_progress", "_schedule_view", "_line_schedule",
                 "_due_queue", "rpc_trainer_due", "rpc_trainer_run", "rpc_trainer_lobby", "rpc_trainer_index_coverage",
                 "rpc_book_moves", "rpc_book_reply", "rpc_opening_family_at", "rpc_opening_at",
                 "rpc_opening_descriptions", "rpc_trainer_attempt", "rpc_trainer_complete", "_t2_state", "_t2_place",
                 "_t2_elite", "_t2_sources", "_t2_family", "_t2_keep", "_t2_build", "_t2_default_color",
                 "_t2_progress", "_t2_line", "_t2_payload", "_t2_record_counts", "rpc_trainer_family",
                 "rpc_trainer_choose", "rpc_trainer_replies", "rpc_trainer_check", "_t2_resume_check",
                 "rpc_trainer_check_line", "_t2_lobby", "_bg_state", "_bg_targets", "_bg_busy",
                 "rpc_trainer_background"],
                ["CoverageRunner", "TrainerBookRunner"]),
    "repertoire": ("Openings' two tabs: Your repertoire (saved openings, the lines due, Not covered yet) and "
                   "Explore.", "RepertoireMixin",
                   ["_rp_state", "_rp_eco_rows", "_rp_side", "_rp_games_sig", "_rp_with_games", "_rp_join_trained",
                    "_rp_removed", "_rp_saved_card", "_rp_gaps", "rpc_repertoire", "rpc_openings_explore",
                    "rpc_repertoire_save", "rpc_repertoire_join", "rpc_repertoire_remove",
                    "rpc_repertoire_change_color"], []),
    "explorer": ("The explorer: its files, the user's place in the bands, Your games by position, lookups and "
                 "downloads.", "ExplorerMixin",
                 ["_explorer", "_explorer_place", "rpc_explorer_status", "_explorer_games_refresh",
                  "_explorer_games_start", "rpc_explorer_lookup", "rpc_explorer_download", "rpc_explorer_cancel"], []),
    "friends": ("Friends: the account, the list, requests, challenges, live games and their saving, profiles and "
                "a friend's game.", "FriendsMixin", ["_friends_call", "_friends_then_app"], ["_FRIEND_TERMINATION"]),
    "books": ("Opening books and the relabel on update: the books' state, a switch (and the once-per-install switch "
              "to the default), and what follows a relabel.", "BooksMixin",
              ["_default_wanted", "_default_timer", "_book_resume_pending", "DEFAULT_RETRY_S", "_after_relabel",
               "_book_switched", "_refuse_during_book_relabel", "_resume_book_switch", "_switch_done_callback",
               "_book_switch_blocked", "rpc_book_default", "_try_default_switch", "rpc_books_status", "rpc_book_use",
               "rpc_book_cancel", "rpc_relabel_status"],
              ["RelabelRunner", "BookRunner"]),
}
#: the order of the mixins in Server's bases (no member is in two, so the order changes nothing)
ORDER = ["app", "books", "play", "games", "review", "records", "coach", "insights", "spar", "maia", "puzzles",
         "trainer", "repertoire", "explorer", "friends"]


def member_name(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return None


def spans(body, lines, first_line):
    """Each statement's text: from the line after the one before it ends (the comments and blank lines between belong
    to the next), to its own end; leading blank lines dropped."""
    out = []
    prev_end = first_line - 1
    for node in body:
        text = lines[prev_end:node.end_lineno]
        while text and not text[0].strip():
            text = text[1:]
        out.append((node, "".join(text)))
        prev_end = node.end_lineno
    return out


def import_map(tree):
    """name -> the import line binding it, for main.py's module-level imports."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    out[a.asname] = f"import {a.name} as {a.asname}"
                else:
                    out[a.name.split(".")[0]] = f"import {a.name}"
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for a in node.names:
                out[a.asname or a.name] = f"from {node.module} import {a.name}" + (f" as {a.asname}" if a.asname else "")
    return out


def merge_imports(lines_):
    """`import x` lines first, then one `from m import a, b` per module (wrapped at 120)."""
    plain = sorted({l for l in lines_ if l.startswith("import ")})
    froms = {}
    for l in lines_:
        if l.startswith("from "):
            mod, names = l[5:].split(" import ", 1)
            froms.setdefault(mod, set()).add(names)
    out = list(plain)
    for mod in sorted(froms):
        body = ", ".join(sorted(froms[mod], key=lambda s: (s.lower(), s)))
        line = f"from {mod} import {body}"
        if len(line) > 120:
            line = f"from {mod} import (\n    " + textwrap.fill(body, 116).replace("\n", "\n    ") + ",\n)"
        out.append(line)
    return "\n".join(out)


def loads(text):
    tree = ast.parse(textwrap.dedent(text))
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def via_common(text, in_class):
    """`_emit(...)` -> `common._emit(...)` (and the bare names), at the AST's positions, the last first."""
    src = textwrap.dedent(text) if in_class else text
    shift = (len(text.splitlines()[0]) - len(text.splitlines()[0].lstrip())) if in_class else 0
    tree = ast.parse(src)
    hits = sorted(((n.lineno, n.col_offset) for n in ast.walk(tree)
                   if isinstance(n, ast.Name) and n.id in COMMON and isinstance(n.ctx, ast.Load)), reverse=True)
    ls = text.splitlines(keepends=True)
    for ln, col in hits:
        b = ls[ln - 1].encode("utf-8")
        c = col + shift
        ls[ln - 1] = (b[:c] + b"common." + b[c:]).decode("utf-8")
    return "".join(ls)


def split(tree_dir):
    main_py = tree_dir / "sidecar" / "main.py"
    src = main_py.read_text()
    lines = src.splitlines(keepends=True)
    tree = ast.parse(src)
    imports = import_map(tree)
    server = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Server")
    top_spans = spans(tree.body, lines, 1)
    doc = server.body[0]
    srv_spans = spans(server.body[1:], lines, doc.end_lineno + 1)

    owner_top, owner_mem = {}, {}
    for mod, (_d, _c, mems, tops) in TABLE.items():
        for m in mems:
            assert m not in owner_mem, m
            owner_mem[m] = mod
        for t in tops:
            assert t not in owner_top, t
            owner_top[t] = mod
    for node, _t in srv_spans:
        nm = member_name(node)
        if nm and (nm.startswith("rpc_friends_") or nm == "_save_friend_game"):
            owner_mem[nm] = "friends"
    srv_names = [member_name(n) for n, _ in srv_spans]
    assert len(srv_names) == len(set(srv_names)), "a Server member defined twice"
    for m in owner_mem:
        assert m in srv_names, f"no Server member {m}"
    top_names = {member_name(n) for n, _ in top_spans}
    for t in owner_top:
        assert t in top_names, f"no module-level {t}"

    pieces = {m: {"top": [], "mem": []} for m in TABLE}
    main_top, main_mem = [], []
    for node, text in top_spans:
        nm = member_name(node)
        if node is server:
            main_top.append((node, None))
        elif nm in owner_top:
            pieces[owner_top[nm]]["top"].append(text)
        else:
            main_top.append((node, text))
    for node, text in srv_spans:
        nm = member_name(node)
        (pieces[owner_mem[nm]]["mem"] if nm in owner_mem else main_mem).append(text)

    deferred_src = next(t for n, t in top_spans if member_name(n) == "_DEFERRED_METHODS")
    deferred = set(re.findall(r'"([a-z_]+)"', deferred_src))
    feat = tree_dir / "sidecar" / "features"
    feat.mkdir(exist_ok=True)
    deps, texts, report = {}, {}, {}
    for mod, (doc_, cls, _m, _t) in TABLE.items():
        tops = [t if mod == "common" else via_common(t, False) for t in pieces[mod]["top"]]
        mems = [via_common(t, True) for t in pieces[mod]["mem"]]
        used = set()
        for t in tops:
            used |= loads(t)
        for t in mems:
            used |= loads(t)
        own = {n for n, m in owner_top.items() if m == mod}
        need_imp = sorted({imports[n] for n in used if n in imports and n not in own and n != "logger"})
        need_feat = {}
        for n in used:
            if n in owner_top and owner_top[n] != mod and n not in COMMON:
                need_feat.setdefault(owner_top[n], set()).add(n)
        uses_common = mod != "common" and any("common." in t for t in tops + mems)
        uses_logger = "logger" in used
        deps[mod] = set(need_feat) | ({"common"} if uses_common else set())
        rpcs = sorted(m[4:] for m in srv_names if m.startswith("rpc_") and owner_mem.get(m) == mod)
        dfr = sorted(r for r in rpcs if r in deferred)
        out = ['"""' + textwrap.fill(doc_, 116) + '\n\nPart of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).\n"""\n',
               "from __future__ import annotations\n\n"]
        std = [i for i in need_imp if not i.split()[1].split(".")[0] in ("zugzwang", "chess")]
        if uses_logger and "import logging" not in std:
            std.append("import logging")
        third = [i for i in need_imp if i.split()[1].split(".")[0] == "chess"]
        ours = [i for i in need_imp if i.split()[1].split(".")[0] == "zugzwang"]
        groups = [merge_imports(g) for g in (std, third, ours) if g]
        out.append("\n\n".join(groups) + "\n\n")
        fl = (["from features import common"] if uses_common else []) + [
            f"from features.{fm} import {', '.join(sorted(need_feat[fm]))}" for fm in sorted(need_feat)]
        if fl:
            out.append("\n".join(fl) + "\n\n")
        if uses_logger:
            out.append('#: the sidecar\'s one logger, named as main.py\'s ("__main__" when the app runs it): the log reads as before\n'
                       'logger = logging.getLogger("__main__")\n\n')
        if cls:
            out.append("#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)\n")
            out.append(f"DEFERRED = frozenset({{{', '.join(repr(d) for d in dfr)}}})\n\n\n" if dfr else "DEFERRED: frozenset[str] = frozenset()\n\n\n")
        if tops:
            out.append("\n\n".join(t.rstrip("\n") + "\n" for t in tops))
        if cls:
            out.append(("\n\n" if tops else "") + f"class {cls}:\n    \"\"\"{doc_.split(':')[0]}: Server's methods for it, mixed into "
                       "sidecar/main.py's Server.\"\"\"\n\n")
            out.append("\n".join(t.rstrip("\n") + "\n" for t in mems))
        texts[mod] = "".join(out).rstrip("\n") + "\n"
        report[mod] = (len(rpcs), len(mems), len(tops))

    def visit(m, stack):
        if m in stack:
            raise SystemExit(f"import cycle: {' -> '.join(stack + [m])}")
        for d in deps.get(m, ()):
            visit(d, stack + [m])
    for m in deps:
        visit(m, [])
    (feat / "__init__.py").write_text(
        '"""The sidecar\'s features, one module each (CLEAN-1 C). Each owns its RPC methods (a mixin of sidecar/main.py\'s\n'
        'Server) and the runners and helpers only it uses: a run that adds or changes a feature changes its own file.\n'
        '`common` holds what they all share (the protocol\'s writers, the clock), `engine` the engines\' shared pieces."""\n'.replace("`", chr(96)))
    for mod, text in texts.items():
        (feat / f"{mod}.py").write_text(text)

    # main.py: its own text, the moved spans taken out; its imports pruned to what it still uses; the features imported
    keep = [True] * (len(lines) + 1)
    first_srv = srv_spans[0][0]
    for node, _t in top_spans:
        if member_name(node) in owner_top:
            for i in range(_start_line(node, tree.body, 1), node.end_lineno + 1):
                keep[i] = False
    for node, _t in srv_spans:
        if member_name(node) in owner_mem:
            for i in range(_start_line(node, server.body[1:], doc.end_lineno + 1), node.end_lineno + 1):
                keep[i] = False
    imp_nodes = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) and n.lineno > 1]
    imp_lo, imp_hi = imp_nodes[0].lineno, imp_nodes[-1].end_lineno
    deferred_node = next(n for n in tree.body if member_name(n) == "_DEFERRED_METHODS")
    body_text = "".join(lines[i - 1] for i in range(1, len(lines) + 1)
                        if keep[i] and not imp_lo <= i <= imp_hi
                        and not deferred_node.lineno <= i <= deferred_node.end_lineno)
    used = loads_module(via_common(body_text, False))
    mixins = [(m, TABLE[m][1]) for m in ORDER]
    used_feat = {}
    for n in used:
        if n in owner_top and n not in COMMON:
            used_feat.setdefault(owner_top[n], set()).add(n)
    # main.py's own imports, each statement kept with the names it still uses
    imp_out = []
    i = imp_lo
    for node in imp_nodes:
        seg = "".join(lines[node.lineno - 1:node.end_lineno])
        pre = "".join(lines[i - 1:node.lineno - 1])        # comments and blank lines before it
        i = node.end_lineno + 1
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            imp_out.append(pre + seg)
            continue
        names = [(a, a.asname or (a.name.split(".")[0] if isinstance(node, ast.Import) else a.name)) for a in node.names]
        kept = [a for a, nm in names if nm in used]
        if not kept:
            imp_out.append(pre if pre.strip() else pre)
            continue
        if len(kept) == len(node.names):
            imp_out.append(pre + seg)
        elif isinstance(node, ast.ImportFrom):
            body = ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in kept)
            line = f"from {node.module} import {body}"
            if len(line) > 120:
                line = f"from {node.module} import (\n    " + textwrap.fill(body, 116).replace("\n", "\n    ") + ",\n)"
            imp_out.append(pre + line + "\n")
        else:
            imp_out.append(pre + "import " + ", ".join(a.name for a in kept) + "\n")
    feat_imports = ("# CLEAN-1 C: the features, one module each in sidecar/features/ (its folder on the path: a test loads this file by\n"
                    "# its path, not as a script)\n"
                    "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
                    "from features import common  # noqa: E402\n" +
                    "".join(f"from features import {m} as F_{m}  # noqa: E402\n" for m, _c in mixins) +
                    "".join(f"from features.{fm} import {', '.join(sorted(used_feat[fm]))}  # noqa: E402\n"
                            for fm in sorted(used_feat)))
    out = []
    for ln in range(1, len(lines) + 1):
        if ln == imp_lo:
            out.append("".join(imp_out))
            out.append("\n" + feat_imports)
        if imp_lo <= ln <= imp_hi:
            continue
        if ln == deferred_node.lineno:
            out.append("#: the RPC methods answered from a thread of their own: each feature module's `DEFERRED` (the dispatch passes\n"
                       "#: them the request's id)\n"
                       "_DEFERRED_METHODS = frozenset().union(*(m.DEFERRED for m in (\n    " +
                       textwrap.fill(", ".join(f"F_{m}" for m, _c in mixins), 112).replace("\n", "\n    ") + ")))\n")
        if deferred_node.lineno <= ln <= deferred_node.end_lineno:
            continue
        if ln == server.lineno:
            bases = ", ".join(f"F_{m}.{c}" for m, c in mixins)
            out.append(textwrap.fill(f"class Server({bases}):", width=120, subsequent_indent="             ") + "\n")
            continue
        if keep[ln]:
            out.append(lines[ln - 1])
    text = via_common("".join(out), False)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    # a method's span may leave its class's blank-line rhythm: at most one blank line inside the class body
    return text, report


def _start_line(node, body, first_line):
    """The first line of *node*'s span (the line after the statement before it ends)."""
    prev_end = first_line - 1
    for n in body:
        if n is node:
            return prev_end + 1
        prev_end = n.end_lineno
    raise KeyError(node)


def loads_module(text):
    tree = ast.parse(text)
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def main():
    tree_dir = Path(sys.argv[1]).resolve()
    text, report = split(tree_dir)
    (tree_dir / "sidecar" / "main.py").write_text(text)
    for m, (r, mm, t) in report.items():
        print(f"{m}: {r} RPC methods, {mm} Server members, {t} module-level")


if __name__ == "__main__":
    main()
