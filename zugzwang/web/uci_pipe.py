"""WEB-0b (WEB.md X6): a UCI engine process as the web adapter's synchronous `run(command) -> lines`, for measuring in Node.

The browser hands `LiteEngine` a JavaScript function that runs one command and returns what the engine printed; here the same
contract is kept over a pipe to `node tools/web0b/full_uci.cjs <kind>` (the browser's own .wasm files and driver), so the
measurements run the browser's adapter and engine, not python-chess's. A command answers with every line up to its terminator:
`go` → `bestmove`, `isready` → `readyok`, `uci` → `uciok`; any other command prints nothing (setoption, position, ucinewgame)."""
from __future__ import annotations

import subprocess

_TERMINATOR = {"go": "bestmove", "isready": "readyok", "uci": "uciok"}


class UciPipe:
    def __init__(self, cmd: list[str]) -> None:
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.pid = self.proc.pid

    def run(self, command: str) -> list[str]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        end = _TERMINATOR.get(command.split(" ", 1)[0])
        if end is None:
            return []
        out = []
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"the engine ended during {command!r}")
            line = line.rstrip("\n")
            out.append(line)
            if line.split(" ", 1)[0] == end:
                return out

    def close(self) -> None:
        try:
            self.proc.stdin.write("quit\n")       # type: ignore[union-attr]
            self.proc.stdin.flush()               # type: ignore[union-attr]
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
