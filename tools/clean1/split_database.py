"""CLEAN-1 D: split zugzwang/core/database.py by area, mechanically (FIXPLAN CLEAN-1-RUN).

  python tools/clean1/split_database.py <tree>

Moves each Database method, with the comment lines above it, unchanged, into a mixin class in zugzwang/core/db/<area>.py;
the module-level types and helpers into db/model.py and the schema text into db/schema.py. database.py keeps the
connection (open, attach, snapshot, interrupt, close) and re-exports every module-level name, so every import of
zugzwang.core.database works as before. The migrations go to db/migrations.py in version order; _apply_schema, which
calls them, is unchanged. Each new module logs as "zugzwang.core.database", the name the log lines carry today.
"""
import ast
import re
import sys
from pathlib import Path

tree = Path(sys.argv[1])
src_path = tree / "zugzwang/core/database.py"
src = src_path.read_text()
lines = src.split("\n")
mod = ast.parse(src)

CORE = {"__init__", "_attach_puzzles", "replace_puzzles_file", "_main_has_puzzles", "_vacuum_after_move",
        "_set_busy_timeout", "snapshot", "interrupt", "close"}
SCHEMA_NAMES = {"SCHEMA_VERSION", "_SCHEMA", "PUZZLE_DDL", "PUZZLE_COLUMNS"}
AREAS = [  # (module, mixin, docstring, predicate)
    ("migrations", "MigrationsMixin", "The schema's migrations, v3 to v32, in version order; _apply_schema runs them on every open.",
     lambda n: n == "_apply_schema" or n.startswith("_migrate_v")),
    ("games", "GamesMixin", "Games: saving, listing, reading, deleting; the ids sync and analysis look for.",
     lambda n: n in {"save_game", "_set_start_ratings", "existing_external_ids", "all_external_ids", "games_pending_analysis",
                     "games_pending_for_sync", "games_with_standard_run", "list_games", "list_games_with_runs", "get_game",
                     "update_game_opening", "repair_player_colors", "delete_game"}),
    ("attribution", "AttributionMixin", "Which games are the user's own (attribution) and the SQL that filters on it.",
     lambda n: n in {"attribution_migrated", "_not_foreign_sql", "_owned_sql", "migrate_attribution"}),
    ("runs", "RunsMixin", "Analysis runs and their per-ply rows: saving, completing, auditing, loading.",
     lambda n: n in {"_RUN_COLS", "save_analysis_run", "save_move_analysis", "_insert_move_analysis", "complete_analysis_run",
                     "audit_run_completeness", "record_engine_failure", "discard_analysis_run", "needs_attention_ids",
                     "update_analysis_summary", "load_latest_run", "load_review_run", "load_standard_run",
                     "list_complete_runs", "load_move_analyses"}),
    ("insights", "InsightsMixin", "The Insights screen's aggregates.",
     lambda n: n in {"_WIN_SQL", "_LOSS_SQL", "_DRAW_SQL"} or (
         (n.startswith("insights_") or n.startswith("_insights_")) and n != "insights_pattern_facts")),
    ("patterns", "PatternsMixin", "R6's per-run pattern facts.",
     lambda n: n in {"save_pattern_facts", "runs_without_pattern_facts", "save_current_pattern_facts", "insights_pattern_facts"}),
    ("coach", "CoachMixin", "The coach's moments per run (COACH-1).",
     lambda n: n in {"COACH_INPUT_COLUMNS", "runs_without_coach_moments", "coach_input_fingerprints", "save_coach_moments", "coach_rows",
                     "coach_run_inputs", "coach_moments_for_run"}),
    ("timeline", "TimelineMixin", "The tactical timeline's cache (TIMELINE-1) and the rows it reads.",
     lambda n: n in {"runs_without_timeline", "timeline_inputs", "save_timeline", "timeline_for_run", "run_fens", "run_losses"}),
    ("practice", "PracticeMixin", "Practice's items and its append-only attempt log (COACH-2).",
     lambda n: n in {"_ITEM_COLS", "add_practice_items", "practice_items", "practice_attempt_rows", "add_practice_attempt",
                     "practice_keys_for_game", "pick_probe_puzzle"}),
    ("opponents", "OpponentsMixin", "Games against Spar's coach and Play's Humanlike (COACH-3).",
     lambda n: n in {"save_opponent_game", "opponent_scores", "opponent_games", "opponent_game"}),
    ("friends", "FriendsMixin", "Friends' public games, stored apart from the user's (FRIENDS-1).",
     lambda n: n in {"_FRIEND_COLS", "save_friend_games", "friend_player", "set_friend_player", "friend_games_of", "friend_game",
                     "latest_friend_game", "delete_friend_data", "friend_game_saved"}),
    ("puzzles", "PuzzlesMixin", "Puzzles: the set's import state, selection, rating, attempts, sessions, leaderboard.",
     lambda n: n in {"puzzles_imported", "mark_puzzles_imported", "get_puzzle_rating", "save_puzzle_rating",
                     "count_puzzles_for_themes", "select_puzzles", "save_puzzle_attempt", "save_puzzle_session",
                     "update_puzzle_session", "get_leaderboard"}),
    ("repertoire", "RepertoireMixin", "The repertoire: openings saved per opening and colour (OPEN-6).",
     lambda n: n.startswith("repertoire_")),
    ("trainer", "TrainerMixin", "The opening trainer: book coverage, progress, the line schedule, runs, engine checks, choices.",
     lambda n: n in {"map_trainer_progress_to_schedule", "coverage_indexed", "save_coverage_batch", "get_coverage",
                     "record_trainer_attempt", "save_trainer_completion", "get_trainer_progress",
                     "get_all_trainer_progress", "get_family_drilled_count", "_write_schedule", "get_line_schedule",
                     "all_line_schedules", "record_trainer_run", "trainer_runs", "trainer_checks", "put_trainer_checks",
                     "trainer_choices", "set_trainer_choice", "trainer_replies", "set_trainer_replies", "_schedule_row",
                     "merge_line_schedules", "reset_line_schedule", "trainer_line_events"}),
]


def area_of(name):
    if name in CORE:
        return None
    hits = [a for a in AREAS if a[3](name)]
    if len(hits) != 1:
        raise SystemExit(f"{name}: {len(hits)} areas")
    return hits[0][0]


# ── spans: each statement from the line after the previous one ends (its comments go with it) ──
body = mod.body
doc_end = body[0].end_lineno  # the module docstring
imports, model, schema = [], [], []
cls = None
trailing = []
prev_end = doc_end
for st in body[1:]:
    start = prev_end + 1
    span = (start, st.end_lineno)
    prev_end = st.end_lineno
    if isinstance(st, (ast.Import, ast.ImportFrom)):
        imports.append((st, span))
    elif isinstance(st, ast.ClassDef) and st.name == "Database":
        cls = (st, span)
    elif cls is not None:
        trailing.append((st, span))
    else:
        names = {t.id for t in getattr(st, "targets", []) if isinstance(t, ast.Name)} | (
            {st.target.id} if isinstance(st, ast.AnnAssign) else set())
        (schema if names & SCHEMA_NAMES else model).append((st, span))


def text(span):
    return "\n".join(lines[span[0] - 1:span[1]])


def defined(st):
    if isinstance(st, (ast.FunctionDef, ast.ClassDef)):
        return {st.name}
    if isinstance(st, ast.Assign):
        return {t.id for t in st.targets if isinstance(t, ast.Name)}
    if isinstance(st, ast.AnnAssign):
        return {st.target.id}
    return set()


import_names = {}
for st, _ in imports:
    for a in st.names:
        import_names[(a.asname or a.name).split(".")[0]] = st
logger_stmt = [s for s in model if "logger" in defined(s[0])]
model = [s for s in model if "logger" not in defined(s[0])]
helpers = model + trailing  # module-level types and helpers
helper_names = set().union(*(defined(s[0]) for s in helpers))
schema_names = set().union(*(defined(s[0]) for s in schema))


def used(nodes):
    out = set()
    for n in nodes:
        for x in ast.walk(n):
            if isinstance(x, ast.Name):
                out.add(x.id)
            # names inside quoted annotations ("InsightsFilter | None")
            ann = [x.annotation] if isinstance(x, (ast.arg, ast.AnnAssign)) else [x.returns] if isinstance(x, ast.FunctionDef) else []
            for a in ann:
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    out |= used([ast.parse(a.value, mode="eval")])
    return out


def import_block(names_used):
    out = []
    for st, span in imports:
        if out and out[-1] != "" and lines[span[0] - 1].strip() == "":
            out.append("")  # the original's groups: standard library, third party, the app
        keep = [a for a in st.names if (a.asname or a.name).split(".")[0] in names_used]
        if not keep:
            continue
        if isinstance(st, ast.Import):
            for a in keep:
                out.append(f"import {a.name}" + (f" as {a.asname}" if a.asname else ""))
        else:
            out.append(f"from {st.module} import " + ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in keep))
    while out and out[-1] == "":
        out.pop()
    return out


def own_imports(names_used, exclude=()):
    out = import_block(names_used)
    h = sorted((names_used & helper_names) - set(exclude))
    s = sorted((names_used & schema_names) - set(exclude))
    if h:
        out.append("from zugzwang.core.db.model import " + ", ".join(h))
    if s:
        out.append("from zugzwang.core.db.schema import " + ", ".join(s))
    return out


LOGGER = 'logger = logging.getLogger("zugzwang.core.database")  # the name these log lines have always carried'

# ── class members ──
cst, cspan = cls
members = []
prev = cst.body[0].lineno - 1  # the line after "class Database:"
prev = cst.lineno
for m in cst.body:
    start = prev + 1
    first = min([m.lineno] + [d.lineno for d in getattr(m, "decorator_list", [])])
    members.append((m, (start, m.end_lineno)))
    prev = m.end_lineno
def member_name(m):
    if isinstance(m, ast.FunctionDef):
        return m.name
    if isinstance(m, ast.Assign) and len(m.targets) == 1 and isinstance(m.targets[0], ast.Name):
        return m.targets[0].id
    raise SystemExit(f"class-level statement at {m.lineno}: not a method or a named constant")

out_dir = tree / "zugzwang/core/db"
out_dir.mkdir(exist_ok=True)
by_area = {a[0]: [] for a in AREAS}
core = []
for m, span in members:
    a = area_of(member_name(m))
    (core if a is None else by_area[a]).append((m, span))


def mig_key(item):
    n = member_name(item[0])
    return -1 if n == "_apply_schema" else int(n[len("_migrate_v"):])


by_area["migrations"].sort(key=mig_key)


def strip_blank(t):
    return t.strip("\n")


written = {}
for modname, mixin, doc, _ in AREAS:
    items = by_area[modname]
    u = used([m for m, _ in items])
    if "logger" in u:
        u.add("logging")
    hdr = [f'"""{doc}', "", f"Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.", '"""']
    imps = own_imports(u)
    parts = ["\n".join(hdr), "", "\n".join(imps)]
    if "logger" in u:
        parts += ["", LOGGER]
    parts += ["", "", f"class {mixin}:"]
    parts.append(strip_blank("\n".join(text(span) for _, span in items)))
    written[modname] = "\n".join(parts) + "\n"

# model.py: the module-level types and helpers, in their order
mu = used([s for s, _ in helpers])
mhdr = '"""The database\'s module-level types and helpers (zugzwang/core/database.py re-exports every one).\n\nSplit out in CLEAN-1 D; unchanged."""'
mimps = import_block(mu) + (["from zugzwang.core.db.schema import " + ", ".join(sorted(mu & schema_names))] if mu & schema_names else [])
model_txt = [mhdr, "", "\n".join(mimps)]
if "logger" in mu:
    model_txt += ["", LOGGER]
model_txt += ["", "", strip_blank("\n".join(text(sp) for _, sp in helpers))]
written["model"] = "\n".join(model_txt) + "\n"

su = used([s for s, _ in schema])
shdr = '"""The schema: its version, the main database\'s tables, the puzzle file\'s (zugzwang/core/database.py re-exports\nthem).\n\nSplit out in CLEAN-1 D; unchanged."""'
simps = import_block(su) + (["from zugzwang.core.db.model import " + ", ".join(sorted(su & helper_names))] if su & helper_names else [])
written["schema"] = "\n".join([shdr, "", "\n".join(simps), "", "", strip_blank("\n".join(text(sp) for _, sp in schema))]).rstrip() + "\n"

for k, v in written.items():
    # a relative import inside a moved method ("from .import_pgn import ...") is one package deeper now
    v = re.sub(r"^(\s*)from \.(?=\w)", r"\1from ..", v, flags=re.M)
    (out_dir / f"{k}.py").write_text(re.sub(r"\n{4,}", "\n\n\n", v))
(out_dir / "__init__.py").write_text('"""The database by area (CLEAN-1 D): zugzwang/core/database.py\'s Database is these mixins plus the connection."""\n')

# ── database.py: the facade ──
cu = used([m for m, _ in core])
doc = text((1, doc_end))
reexp_h = sorted(helper_names)
reexp_s = sorted(schema_names)
mixins = [a[1] for a in AREAS]
facade = [doc.rstrip(), "",
          "\n".join(import_block(cu | {"logging"})),
          "from zugzwang.core.db.model import (  # noqa: F401  (re-exported: the module's names before CLEAN-1 D)\n    "
          + ",\n    ".join(reexp_h) + ",\n)",
          "from zugzwang.core.db.schema import " + ", ".join(reexp_s) + "  # noqa: F401  (re-exported)",
          ] + [f"from zugzwang.core.db.{a[0]} import {a[1]}" for a in AREAS] + [
          "", strip_blank(text(logger_stmt[0][1])) if logger_stmt else "", "", "",
          "# CLEAN-1 D: Database is its connection (below) plus one mixin per area (zugzwang/core/db/); the migrations are\n"
          "# db/migrations.py, run in order by _apply_schema. Every public method is where it was: Database.<name>.",
          "class Database(\n    " + ",\n    ".join(mixins) + ",\n):"]
facade.append(strip_blank("\n".join(text(sp) for _, sp in core)))
src_path.write_text(re.sub(r"\n{4,}", "\n\n\n", "\n".join(facade) + "\n"))
print({k: v.count("\n") for k, v in written.items()}, "database.py", src_path.read_text().count("\n"))
