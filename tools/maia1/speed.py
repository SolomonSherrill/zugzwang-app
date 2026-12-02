"""MAIA-1B D, E: Maia's speed and memory as the app sees them, through a sidecar's RPC (the checkout's or a frozen one).

    python tools/maia1/speed.py --models <dir with maia3-23m.npz, maia3-79m.npz> [--sidecar <frozen exe>]
                                [--threads N] [--sizes 23m 79m] [--n 500] [--json out.json]

Starts the sidecar with its home folder (HOME; on Windows USERPROFILE, LOCALAPPDATA, APPDATA) pointed at a new temporary
folder, so the data folder it opens is a throwaway one through the app's own path logic (DF1), with Maia's switch on
(ZUGZWANG_MAIA=1) and its thread count (ZUGZWANG_MAIA_THREADS). A frozen sidecar gets `--app`, as the app starts it.
The data folder it reports (app_info) must be inside the temporary folder, or the run stops. The models are copied into
its `maia/` folder (each checked by size and sha256 against the manifest when first loaded).

Per size, one model in memory at a time:
- memory (`rss`: macOS the physical footprint, Windows the working set): the sidecar's before the model, once loaded, its peak during the batches, and after maia_unload;
- load: the first prediction's load time (the sidecar's own figure: verify + read);
- one position: maia_predict for each of review/scratch/maia1/speed_set.set.txt's 500 positions (20 first as warm-up),
  timed at this end (the RPC round trip): median and p90 over the 500;
- batches of 64: plies 0..63 of each of the set's eight whole games in one maia_predict: positions per second.
Prints one JSON object: the machine (CPU, cores, OS, load where the OS has one) and a row per size.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SET = ROOT / "review" / "scratch" / "maia1" / "speed_set.set.txt"
SIZES = {"23m": ("maia3-23m.npz", 90_756_674), "79m": ("maia3-79m.npz", 311_459_394)}


class Client:
    def __init__(self, cmd: list[str], env: dict) -> None:
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, bufsize=1, env=env, encoding="utf-8")
        self.responses: dict = {}
        self.events: list = []
        self.stderr: list[str] = []          # the sidecar's last 200 stderr lines, for a failure's report
        self._cond = threading.Condition()
        self._id = 0
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._err, daemon=True).start()

    def _read(self) -> None:
        for line in self.proc.stdout:
            msg = json.loads(line)
            with self._cond:
                if "event" in msg:
                    self.events.append(msg)
                else:
                    self.responses[msg["id"]] = msg
                self._cond.notify_all()

    def _err(self) -> None:
        for line in self.proc.stderr:
            self.stderr = (self.stderr + [line.rstrip()])[-200:]
            if os.environ.get("MAIA_SPEED_VERBOSE"):
                print("  sidecar: " + line.rstrip(), file=sys.stderr)

    def wait_ready(self, timeout: float = 120.0) -> dict:
        with self._cond:
            ok = self._cond.wait_for(lambda: any(e["event"] == "ready" for e in self.events), timeout)
        if not ok:
            raise TimeoutError("the sidecar never said ready")
        return next(e for e in self.events if e["event"] == "ready")["data"]

    def request(self, method: str, params: dict | None = None, timeout: float = 300.0) -> dict:
        self._id += 1
        rid = self._id
        self.proc.stdin.write(json.dumps({"id": rid, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        with self._cond:
            if not self._cond.wait_for(lambda: rid in self.responses, timeout):
                alive = self.proc.poll() is None
                tail = "\n    ".join(self.stderr[-150:])
                raise TimeoutError(f"no response to {method} in {timeout:.0f} s; the sidecar "
                                   f"{'is still running' if alive else f'exited with {self.proc.returncode}'}; "
                                   f"its last stderr lines:\n    {tail}")
            msg = self.responses.pop(rid)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']['message']}")
        return msg["result"]

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:
            self.proc.kill()


def rss(pid: int) -> int:
    """The memory the process holds, bytes: macOS its physical footprint (what Activity Monitor shows as Memory; the
    resident set there keeps pages freed by the allocator until the system wants them), Windows its working set."""
    if sys.platform == "darwin":
        import ctypes
        buf = ctypes.create_string_buffer(16 + 8 * 10)          # struct rusage_info_v0
        if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 0, buf) != 0:
            raise OSError("proc_pid_rusage failed")
        return int.from_bytes(buf.raw[16 + 8 * 7:16 + 8 * 8], "little")    # ri_phys_footprint
    if sys.platform == "win32":
        out = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {pid}).WorkingSet64"],
                             capture_output=True, text=True).stdout.strip()
        return int(out)
    return int(subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()) * 1024


def resident(pid: int) -> int:
    """The resident set, bytes (macOS and Linux: ps; Windows: the working set). On macOS it includes the model file's
    mapped pages, which the footprint (rss) leaves out."""
    if sys.platform == "win32":
        return rss(pid)
    return int(subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()) * 1024


def machine() -> dict:
    info = {"os": platform.platform(), "machine": platform.machine(), "logical_cpus": os.cpu_count(),
            "python": platform.python_version()}
    try:
        if sys.platform == "darwin":
            info["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                         text=True).stdout.strip()
            info["physical_cpus"] = int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True,
                                                       text=True).stdout.strip())
            info["memory_bytes"] = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True,
                                                      text=True).stdout.strip())
        elif sys.platform == "win32":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "$p = Get-CimInstance Win32_Processor; $m = Get-CimInstance Win32_ComputerSystem; "
                                  "\"$($p.Name)|$($p.NumberOfCores)|$($m.TotalPhysicalMemory)\""],
                                 capture_output=True, text=True).stdout.strip().split("|")
            info["cpu"], info["physical_cpus"], info["memory_bytes"] = out[0].strip(), int(out[1]), int(out[2])
        else:
            info["cpu"] = next((ln.split(":", 1)[1].strip() for ln in open("/proc/cpuinfo")
                                if ln.startswith("model name")), None)
    except Exception as exc:
        info["cpu_error"] = str(exc)
    return info


def load() -> list[float] | None:
    try:
        return [round(v, 2) for v in os.getloadavg()]
    except (OSError, AttributeError):
        return None


def temp_env(home: Path, threads: int) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("ZUGZWANG_DB", "ZUGZWANG_DATA_DIR")}
    (home / "AppData" / "Local").mkdir(parents=True)
    (home / "AppData" / "Roaming").mkdir(parents=True)
    env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home / "AppData" / "Local"),
               APPDATA=str(home / "AppData" / "Roaming"), ZUGZWANG_MAIA="1", ZUGZWANG_MAIA_THREADS=str(threads),
               PYTHONUTF8="1", PYTHONFAULTHANDLER="1", ZUGZWANG_MAIA_WATCHDOG="30")
    return env


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--sidecar")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--batch", type=int, help="the runtime's own batch (default: the app's, runtime.BATCH)")
    ap.add_argument("--priority", help="Maia's thread's class: utility, background or '' (default: the app's)")
    ap.add_argument("--sizes", nargs="+", default=["23m", "79m"])
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = [json.loads(ln) for ln in SET.read_text().splitlines()]
    singles = [r for r in rows if not r.get("batch")][: a.n]
    games = [r for r in rows if r.get("batch")]
    tmp = Path(tempfile.mkdtemp(prefix="zugzwang-maia-speed-"))
    home = tmp / "home"
    env = temp_env(home, a.threads)
    if a.batch:
        env["ZUGZWANG_MAIA_BATCH"] = str(a.batch)
    if a.priority is not None:
        env["ZUGZWANG_MAIA_PRIORITY"] = a.priority
    cmd = [a.sidecar, "--app"] if a.sidecar else [sys.executable, str(ROOT / "sidecar" / "main.py")]
    out: dict = {"machine": machine(), "sidecar": "frozen" if a.sidecar else "checkout", "threads": a.threads,
                 "load_before": load(), "set": str(SET.relative_to(ROOT)), "rows": []}
    c = Client(cmd, env)
    try:
        c.wait_ready()
        info = c.request("app_info")
        data = Path(info["dataDir"]).resolve()
        if home.resolve() not in data.parents and data != home.resolve():
            raise SystemExit(f"the sidecar's data folder {data} is not inside the temporary home {home}: stopped")
        (data / "maia").mkdir(parents=True, exist_ok=True)
        for size in a.sizes:
            name, nbytes = SIZES[size]
            shutil.copyfile(Path(a.models) / name, data / "maia" / name)
        st = c.request("maia_status")
        assert st["enabled"], st
        out["installed"] = {m["id"]: m["installed"] for m in st["models"]}
        pid = c.proc.pid
        for size in a.sizes:
            row: dict = {"size": size, "download_bytes": SIZES[size][1]}
            row["rss_before"] = rss(pid)
            resident_before = resident(pid)
            t = time.perf_counter()
            c.request("maia_predict", {"model": size, "moves": []})
            row["first_call_s"] = round(time.perf_counter() - t, 3)
            rs = c.request("maia_status")["runtime"]
            row["load_s"] = rs["loadSeconds"]
            row["threads_applied"] = rs["threadsApplied"]
            row["runtime_batch"] = rs["batch"]
            row["priority"] = rs["priority"]
            row["rss_loaded"] = rss(pid)
            row["resident_before"] = resident_before
            row["resident_loaded"] = resident(pid)
            lat = []
            for i, r in enumerate(singles):
                t = time.perf_counter()
                c.request("maia_predict", {"model": size, "moves": r["moves"], "white_elo": r["white_elo"],
                                           "black_elo": r["black_elo"]})
                if i >= 20 or len(singles) <= 20:
                    lat.append(time.perf_counter() - t)
            lat2 = []
            for r in singles[:20]:                     # the 20 warm-up positions, timed once warm
                t = time.perf_counter()
                c.request("maia_predict", {"model": size, "moves": r["moves"], "white_elo": r["white_elo"],
                                           "black_elo": r["black_elo"]})
                lat2.append(time.perf_counter() - t)
            lat += lat2
            lat.sort()
            row["one_position_calls"] = len(lat)
            row["one_position_ms_median"] = round(1000 * statistics.median(lat), 2)
            row["one_position_ms_p90"] = round(1000 * lat[int(0.9 * len(lat))], 2)
            peak = {"v": 0, "run": True}

            def poll() -> None:
                while peak["run"]:
                    peak["v"] = max(peak["v"], rss(pid))
                    time.sleep(0.05)
            th = threading.Thread(target=poll, daemon=True)
            th.start()
            t = time.perf_counter()
            n = 0
            for g in games:
                res = c.request("maia_predict", {"model": size, "moves": g["moves"], "plies": list(range(64)),
                                                 "white_elo": g["white_elo"], "black_elo": g["black_elo"]})
                n += len(res["positions"])
            dt = time.perf_counter() - t
            peak["run"] = False
            th.join()
            row["batch64_positions"] = n
            row["batch64_pos_per_s"] = round(n / dt, 1)
            row["rss_peak_batches"] = peak["v"]
            c.request("maia_unload")
            time.sleep(0.5)
            row["rss_after_unload"] = rss(pid)
            row["resident_after_unload"] = resident(pid)
            row["resident_added_loaded_mb"] = round((row["resident_loaded"] - resident_before) / 1e6, 1)
            row["resident_left_after_unload_mb"] = round((row["resident_after_unload"] - resident_before) / 1e6, 1)
            row["added_loaded_mb"] = round((row["rss_loaded"] - row["rss_before"]) / 1e6, 1)
            row["added_peak_mb"] = round((row["rss_peak_batches"] - row["rss_before"]) / 1e6, 1)
            row["left_after_unload_mb"] = round((row["rss_after_unload"] - row["rss_before"]) / 1e6, 1)
            out["rows"].append(row)
    finally:
        c.close()
        shutil.rmtree(tmp, ignore_errors=True)
    out["load_after"] = load()
    text = json.dumps(out)
    print(text)
    if a.json:
        Path(a.json).write_text(text + "\n")


if __name__ == "__main__":
    main()
