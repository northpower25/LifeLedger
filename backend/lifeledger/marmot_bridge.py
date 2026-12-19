"""Subprocess bridge to the LifeLedger Marmot host (MDK ``marmot-app`` runtime).

The host speaks one JSON object per line over stdin/stdout. Secrets (NIP-49
export strings, passphrases, ``nsec``) only travel through this private pipe
and are never logged or written to disk by this module.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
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


class DiagnosticLog:
    MAX_BYTES = 2 * 1024 * 1024

    def __init__(self, home: Path) -> None:
        self.path = Path(f"{home}.debug.jsonl")
        self.marker = Path(f"{home}.debug-enabled")
        self._lock = threading.Lock()

    def enabled(self) -> bool:
        return (
            os.environ.get("LIFELEDGER_DEBUG_LOG", "").lower()
            in {"1", "true", "yes", "on"}
            or self.marker.exists()
        )

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self.marker.parent.mkdir(parents=True, exist_ok=True)
            self.marker.touch(mode=0o600, exist_ok=True)
            self.write("diagnostics.enabled")
        else:
            self.write("diagnostics.disabled")
            self.marker.unlink(missing_ok=True)

    @staticmethod
    def _redact(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: (
                    "<redacted-secret>"
                    if key.lower() in {
                        "password", "passphrase", "nsec", "signature",
                        "challenge", "response", "token", "payload",
                        "plaintext", "ciphertext", "recovery_key",
                    }
                    else DiagnosticLog._redact(item)
                )
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [DiagnosticLog._redact(item) for item in value]
        if not isinstance(value, str):
            return value
        text = re.sub(
            r"(?i)(?:npub|nsec)1[a-z0-9]{12,}",
            "<redacted-public-identifier>",
            value,
        )
        text = re.sub(r"(?i)\b[0-9a-f]{16,}\b", "<redacted-id>", text)
        return text[:512]

    def write(
        self, event: str, *, correlation_id: str | None = None,
        **fields: Any,
    ) -> str | None:
        if not self.enabled() and event != "diagnostics.enabled":
            return None
        identifier = correlation_id or uuid.uuid4().hex
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "correlation_id": identifier,
            **self._redact(fields),
        }
        encoded = (
            json.dumps(
                record, sort_keys=True, ensure_ascii=True,
                separators=(",", ":"),
            ) + "\n"
        )
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size > self.MAX_BYTES:
                old = Path(f"{self.path}.1")
                old.unlink(missing_ok=True)
                os.replace(self.path, old)
            with self.path.open("a", encoding="utf-8") as stream:
                os.chmod(self.path, 0o600)
                stream.write(encoded)
        return identifier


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
        self.diagnostics = DiagnosticLog(home)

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
        correlation_id = uuid.uuid4().hex
        started = time.monotonic()
        safe_args = {
            "arg_keys": sorted(args),
            "group_id": args.get("group_id_hex"),
            "device_id": args.get("device_id"),
            "member": args.get("member_npub"),
            "after": args.get("after"),
        }
        self.diagnostics.write(
            "marmot.command.start",
            correlation_id=correlation_id,
            command=cmd,
            request_id=request_id,
            timeout=timeout,
            **safe_args,
        )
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
            self.diagnostics.write(
                "marmot.command.timeout",
                correlation_id=correlation_id,
                command=cmd,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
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
            self.diagnostics.write(
                "marmot.command.failed",
                correlation_id=correlation_id,
                command=cmd,
                duration_ms=round((time.monotonic() - started) * 1000),
                code=str(response.get("error", "host_error")),
                message=str(response.get("message", "")),
            )
            raise MarmotHostError(str(response.get("error", "host_error")), str(response.get("message", "")))
        result = response.get("result")
        summary: dict[str, Any] = {}
        if isinstance(result, dict):
            for key in (
                "published", "created", "resumed", "group_id_hex",
                "sync_enabled", "bootstrap_pending",
            ):
                if key in result:
                    summary[key] = result[key]
            for key in ("messages", "invites", "devices", "member_outcomes"):
                if isinstance(result.get(key), list):
                    summary[f"{key}_count"] = len(result[key])
        self.diagnostics.write(
            "marmot.command.succeeded",
            correlation_id=correlation_id,
            command=cmd,
            duration_ms=round((time.monotonic() - started) * 1000),
            result=summary,
        )
        return result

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
