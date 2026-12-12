"""FIX-1 E4 (APPROVED 2026-12-02): the app's own backups of the database.

Weekly (a check a little after each start), before every update installs (the frontend asks), and when the user asks
("Back up now" in Settings). Each is `relabel.backup_database`'s verified copy (the backup API, one self-contained file,
integrity and row counts checked) in the backups folder beside the database, named
`zugzwang-<YYYYmmdd-HHMMSS>-app-<kind>.db`. The newest KEEP of the app's own are kept; nothing else in the folder
(scripts/backup-db.sh's `zugzwang-<stamp>.db`, a relabel's or a book switch's) is ever removed here.

Measured before choosing KEEP (2026-12-02, review/scratch/fix1/e_backup_measure.out): on a copy of the newest backup
(324,325,376 bytes, 3761 games) a backup took 0.53 to 0.63 s and was the database's size. Three kept is about 1 GB at
that size: three weeks of weekly ones when nothing else backs up. The kinds share the three (a "Back up now", the one
before an update and the one before a restore count too, so a few of those in a week leave fewer weekly ones; decided for
the owner, FIX-1 E4: the newest three of the app's own, whatever their kind).

Restore: the current database is backed up first (kind "restore"), the chosen file is checked (PRAGMA quick_check) and
named in `restore-pending.json`; the backend is then restarted by the app, and the new process puts the chosen file in
the database's place before it opens it (apply_pending_restore), so no open connection sees the swap. The puzzle file is
not part of a backup (the set is downloaded again, never restored: .claude/rules/puzzles.md) and stays as it is.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from zugzwang.core.relabel import backup_database

#: how many of the app's own backups are kept (FIX-1 E4: measured first, then chosen; the module's docstring)
KEEP = 3
#: a weekly backup is due when the app's newest is this old (or there is none)
WEEK = timedelta(days=7)
KINDS = ("weekly", "update", "manual", "restore", "import")     # import: WEB-1 D, before a library is merged in
_NAME = re.compile(r"^zugzwang-(\d{8}-\d{6})(?:-(.+))?\.db$")
PENDING = "restore-pending.json"
RESULT = "restore-result.json"


def backup_dir(db_path: Path) -> Path:
    """The backups folder beside the database (`<data>/backups`, where scripts/backup-db.sh writes too)."""
    return Path(db_path).parent / "backups"


@dataclass(frozen=True)
class Backup:
    path: Path
    at: datetime
    kind: str          # one of KINDS for the app's own, else "other"
    app: bool
    bytes: int

    def as_dict(self) -> dict:
        return {"file": self.path.name, "at": self.at.isoformat(timespec="seconds"), "kind": self.kind,
                "app": self.app, "bytes": self.bytes}


def _parse(p: Path) -> Backup | None:
    m = _NAME.match(p.name)
    if not m:
        return None
    try:
        at = datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
        size = p.stat().st_size
    except (ValueError, OSError):
        return None
    tag = m.group(2) or ""
    app = tag.startswith("app-") and tag[4:] in KINDS
    return Backup(p, at, tag[4:] if app else "other", app, size)


def list_backups(db_path: Path) -> list[Backup]:
    """Every database backup in the folder, newest first (the app's own and any other `zugzwang-<stamp>[-tag].db`)."""
    d = backup_dir(db_path)
    if not d.is_dir():
        return []
    out = [b for b in (_parse(p) for p in d.glob("zugzwang-*.db")) if b is not None]
    return sorted(out, key=lambda b: (b.at, b.path.name), reverse=True)


def prune(db_path: Path, keep: int = KEEP, spare: Path | None = None) -> list[Path]:
    """Remove the app's own backups past the newest *keep*; never anything else, and never *spare* (the backup a
    restore was asked for). Returns what was removed."""
    mine = [b for b in list_backups(db_path) if b.app]
    gone = []
    for b in mine[keep:]:
        if spare is not None and b.path.name == Path(spare).name:
            continue
        try:
            b.path.unlink()
            gone.append(b.path)
        except OSError:
            pass
    return gone


def back_up(db_path: Path, kind: str, spare: Path | None = None) -> Backup:
    """A verified backup of *kind* (one of KINDS), then the app's own past KEEP removed (never *spare*). Raises
    relabel.BackupFailed on a copy that does not verify."""
    if kind not in KINDS:
        raise ValueError(f"unknown backup kind: {kind}")
    p = backup_database(Path(db_path), backup_dir(db_path), f"app-{kind}")
    b = _parse(p)
    assert b is not None
    prune(db_path, spare=spare)
    return b


def weekly_due(db_path: Path, now: datetime | None = None) -> bool:
    """True when the app's newest backup (any kind) is a week old or more, or there is none."""
    mine = [b for b in list_backups(db_path) if b.app]
    return not mine or (now or datetime.now()) - mine[0].at >= WEEK


def _check(p: Path) -> None:
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        ok = con.execute("PRAGMA quick_check").fetchone()[0]
        con.execute("SELECT COUNT(*) FROM games").fetchone()
    finally:
        con.close()
    if ok != "ok":
        raise ValueError(f"{p.name} did not pass its check ({ok})")


def request_restore(db_path: Path, file: str) -> Backup:
    """Back up the current database (kind "restore"), check the chosen backup, and leave it named for the next start.
    *file* is a name in the backups folder, nothing else. Returns the backup just made of the current database."""
    d = backup_dir(db_path)
    chosen = d / Path(file).name
    if Path(file).name != file or _parse(chosen) is None or not chosen.is_file():
        raise ValueError(f"not a backup in {d}: {file}")
    _check(chosen)
    before = back_up(db_path, "restore", spare=chosen)
    (d / PENDING).write_text(json.dumps({"file": chosen.name, "before": before.path.name,
                                         "asked": datetime.now().isoformat(timespec="seconds")}))
    return before


_SIDE = ("", "-wal", "-shm", "-journal")


def _retry(fn, tries: int, wait_s: float):
    """*fn*, retried on PermissionError for a few seconds: on Windows the old backend may hold the files a moment after
    the app stopped it (a file open elsewhere can be neither moved nor replaced there)."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait_s)


def _swap(src: Path, db: Path, tries: int = 20, wait_s: float = 0.25) -> None:
    """Put *src* in the database's place, leaving the database as it was if any step fails.

    The database and its -wal, -shm and -journal are first moved aside (`<name>.before-restore`), so the old log is never
    replayed onto the restored file and is never lost: a committed transaction still in the old -wal stays with the old
    database. Then *src* is moved in. If that fails, the moved files are put back where they were. The set aside is
    removed only once the restored file is in place."""
    aside: list[tuple[Path, Path]] = []
    try:
        for ext in _SIDE:
            p = Path(str(db) + ext)
            if p.exists():
                q = Path(str(db) + ".before-restore" + ext)
                _retry(lambda p=p, q=q: os.replace(p, q), tries, wait_s)
                aside.append((p, q))
        _retry(lambda: os.replace(src, db), tries, wait_s)
    except BaseException:
        for p, q in reversed(aside):
            try:
                os.replace(q, p)
            except OSError:
                pass
        raise
    for _, q in aside:
        q.unlink(missing_ok=True)


def apply_pending_restore(db_path: Path) -> dict | None:
    """At the backend's start, before the database is opened: put a requested backup in the database's place.

    The chosen file is copied beside the database (`.restoring`) and put in its place by _swap: the database and its
    -wal, -shm and -journal moved aside together first (an old log replayed onto another file would corrupt it), put back
    if the move in fails, removed once it is in place. The outcome is written to restore-result.json for Settings and the
    request removed, whether it worked or not. Returns the outcome, or None with nothing requested."""
    d = backup_dir(db_path)
    req = d / PENDING
    if not req.is_file():
        return None
    try:
        ask = json.loads(req.read_text())
        chosen = d / Path(str(ask.get("file", ""))).name
        _check(chosen)
        tmp = Path(str(db_path) + ".restoring")
        shutil.copyfile(chosen, tmp)
        _swap(tmp, Path(db_path))
        out = {"ok": True, "file": chosen.name, "before": ask.get("before"), "error": None}
    except Exception as exc:  # the database stays as it was (_swap puts back what it moved)
        Path(str(db_path) + ".restoring").unlink(missing_ok=True)
        out = {"ok": False, "file": None, "before": None, "error": str(exc)}
    out["at"] = datetime.now().isoformat(timespec="seconds")
    (d / RESULT).write_text(json.dumps(out))
    req.unlink(missing_ok=True)
    return out


def last_restore(db_path: Path) -> dict | None:
    p = backup_dir(db_path) / RESULT
    try:
        return json.loads(p.read_text()) if p.is_file() else None
    except (OSError, ValueError):
        return None


def status(db_path: Path) -> dict:
    """What Settings shows: the newest backup of any kind, the list to restore from, how many of its own the app keeps,
    and the last restore's outcome."""
    all_ = list_backups(db_path)
    return {"dir": str(backup_dir(db_path)), "keep": KEEP, "last": all_[0].as_dict() if all_ else None,
            "backups": [b.as_dict() for b in all_], "lastRestore": last_restore(db_path)}
