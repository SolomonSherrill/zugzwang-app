"""DF1 (FIX-B6, owner 2026-11-23): the packaged-build launch check runs the app with its home pointed at a temporary
folder, so the app's own path logic (config._user_dir, frozen) picks a temporary data folder, never a real one."""

import importlib.util
import os
import shutil
import sys
from pathlib import Path

import zugzwang.config as C

ROOT = Path(__file__).resolve().parents[1]


def _launch_check():
    spec = importlib.util.spec_from_file_location("launch_check", ROOT / "packaging" / "launch_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_app_finds_a_temporary_data_folder_through_its_own_path_logic(monkeypatch):
    lc = _launch_check()
    home, env = lc.temp_home()
    try:
        assert "ZUGZWANG_DATA_DIR" not in env and "ZUGZWANG_DB" not in env
        real_home = Path(os.path.expanduser("~"))
        for k in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "ZUGZWANG_DATA_DIR", "XDG_DATA_HOME"):
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            if k in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"):
                monkeypatch.setenv(k, v)
        monkeypatch.setattr(C, "FROZEN", True)
        chosen = C._user_dir()
        assert chosen == lc.data_dir(home)
        assert home in chosen.parents
        assert real_home not in chosen.parents or str(home).startswith(str(real_home))
        assert ".zugzwang" not in chosen.parts
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_the_check_never_names_a_real_folder():
    src = (ROOT / "packaging" / "launch_check.py").read_text()
    assert "Path.home()" not in src and 'os.environ["LOCALAPPDATA"]' not in src
    if sys.platform != "win32":
        assert "HOME" in src


def test_a_launch_check_asks_no_update_check():
    """SHIP-1 E2 (owner, 2026-12-10): the CI's launch of each new beta sent the install counter one count per platform and version
    (2026-12-09, beta.32-34); the check's environment turns the app's updater off (src-tauri/src/lib.rs NO_UPDATE_CHECK)."""
    lc = _launch_check()
    home, env = lc.temp_home()
    try:
        assert env[lc.NO_UPDATE_CHECK] == "1"
        assert 'pub const NO_UPDATE_CHECK: &str = "ZUGZWANG_NO_UPDATE_CHECK";' in (
            ROOT / "desktop" / "src-tauri" / "src" / "lib.rs").read_text()
        assert lc.NO_UPDATE_CHECK == "ZUGZWANG_NO_UPDATE_CHECK"
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_the_workflows_that_start_a_beta_keep_it_out_of_the_install_count():
    """SHIP-1 E2 (its checker): windows-tests.yml's update-install starts published betas (before beta.36 they ignore
    ZUGZWANG_NO_UPDATE_CHECK) and book-click.yml starts a beta build: both set the switch for the job and point the counter's
    host nowhere before any app starts; one env block per job"""
    root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name, job in (("windows-tests.yml", "  update-install:"), ("book-click.yml", "  click:")):
        text = (root / name).read_text(encoding="utf-8")
        body = text[text.index(job):]
        head = body[: body.index("    steps:")]
        assert head.count("\n    env:") == 1, name
        assert 'ZUGZWANG_NO_UPDATE_CHECK: "1"' in head, name
        steps = body[body.index("    steps:"):]
        block = steps.index("127.0.0.1 api.zugzwangapp.com")
        assert block < steps.index("Start-Process"), name
        assert "::1 api.zugzwangapp.com" in steps[block:steps.index("Start-Process")], name
        step = steps[steps.rindex("      - name:", 0, block):block]
        assert "shell: pwsh" in step, name
        assert "IsLoopback" in steps[block:steps.index("Start-Process")], name      # the step fails if the entry did not take
