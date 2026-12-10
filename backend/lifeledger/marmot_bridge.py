"""Subprocess bridge to the LifeLedger Marmot host (MDK ``marmot-app`` runtime).

The host speaks one JSON object per line over stdin/stdout. Secrets (NIP-49
export strings, passphrases, ``nsec``) only travel through this private pipe
and are never logged or written to disk by this module.
"""

import json
import os
import shlex
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

HOST_NAME = "lifeledger-marmot-host"
DEFAULT_TIMEOUT = 150.0


class MarmotHostError(Exception):
    """Host-side failure with a stable error code and no secret material."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.message = message


def host_command() -> list[str] | None:
    configured = os.environ.get("LIFELEDGER_MARMOT_HOST")
    if configured:
        if configured.lstrip().startswith("["):
            return [str(part) for part in json.loads(configured)]
        return shlex.split(configured, posix=os.name != "nt")
    executable = HOST_NAME + (".exe" if os.name == "nt" else "")
    roots = [Path(sys.executable).resolve().parent]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        roots.append(Path(bundle))
    for root in roots:
        for candidate in (root / executable, root / "resources" / executable):
            if candidate.is_file():
                return [str(candidate)]
    return None


class MarmotBridge:
    def __init__(self, home: Path) -> None:
        self._home = home
        self._process: subprocess.Popen[str] | None = None
        self._relays: tuple[str, ...] | None = None
        self._lock = threading.RLock()
        self._counter = 0

    def available(self) -> bool:
        return host_command() is not None

    def stop(self) -> None:
        with self._lock:
            process, self._process, self._relays = self._process, None, None
        if process is None:
            return
        try:
            if process.stdin and process.poll() is None:
                process.stdin.write(json.dumps({"id": 0, "cmd": "shutdown"}) + "\n")
                process.stdin.flush()
            process.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()

    def _spawn(self, relays: list[str]) -> None:
        command = host_command()
        if command is None:
            raise MarmotHostError("marmot_host_unavailable")
        self._home.mkdir(parents=True, exist_ok=True)
        self._process = subprocess.Popen(  # noqa: S603 - fixed local executable
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._relays = tuple(relays)
        try:
            self._exchange("init", {"home": str(self._home), "relays": relays})
        except Exception:
            self.stop()
            raise

    def _exchange(self, cmd: str, args: dict[str, Any], timeout: float = DEFAULT_TIMEOUT) -> Any:
        process = self._process
        if process is None or process.stdin is None or process.stdout is None:
            raise MarmotHostError("marmot_host_unavailable")
        self._counter += 1
        request_id = self._counter
        done = threading.Event()
        outcome: dict[str, Any] = {}

        def read() -> None:
            try:
                outcome["line"] = process.stdout.readline()  # type: ignore[union-attr]
            except (OSError, ValueError):
                outcome["line"] = ""
            done.set()

        try:
            process.stdin.write(json.dumps({"id": request_id, "cmd": cmd, "args": args}) + "\n")
            process.stdin.flush()
        except OSError as exc:
            self.stop()
            raise MarmotHostError("marmot_host_unavailable") from exc
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        if not done.wait(timeout):
            process.kill()
            self.stop()
            raise MarmotHostError("marmot_host_timeout")
        line = outcome.get("line", "")
        if not line:
            self.stop()
            raise MarmotHostError("marmot_host_unavailable")
        try:
            response = json.loads(line)
        except json.JSONDecodeError as exc:
            self.stop()
            raise MarmotHostError("marmot_host_protocol_error") from exc
        if not response.get("ok"):
            raise MarmotHostError(str(response.get("error", "host_error")), str(response.get("message", "")))
        return response.get("result")

    def call(
        self,
        cmd: str,
        args: dict[str, Any] | None = None,
        *,
        relays: list[str],
        timeout: float = DEFAULT_TIMEOUT,
    ) -> Any:
        with self._lock:
            if self._process is not None and (
                self._process.poll() is not None or self._relays != tuple(relays)
            ):
                self.stop()
            if self._process is None:
                self._spawn(relays)
            return self._exchange(cmd, args or {}, timeout)

    def probe(self, relays: list[str]) -> list[dict[str, Any]]:
        """Relay reachability; works without an identity or running account."""
        with self._lock:
            if self._process is None:
                command = host_command()
                if command is None:
                    raise MarmotHostError("marmot_host_unavailable")
                self._home.mkdir(parents=True, exist_ok=True)
                self._process = subprocess.Popen(  # noqa: S603
                    command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self._relays = None
            return self._exchange("relay.probe", {"relays": relays}, 60.0)["results"]
