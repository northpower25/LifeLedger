"""Fail-closed SQLCipher runtime verification for test and CI environments."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import ctypes
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path
from typing import Any


BACKEND = Path(__file__).parents[1]
DEFAULT_MANIFEST = BACKEND / "toolchain" / "sqlcipher.json"


class SqlcipherPreflightError(RuntimeError):
    def __init__(self, message: str, *, winerror: int | None = None):
        super().__init__(message)
        self.winerror = winerror


@dataclass(frozen=True)
class RuntimeFacts:
    python_version: str
    platform: str
    binding_version: str
    native_library: str
    native_library_sha256: str
    cli_library: str | None
    cli_library_sha256: str | None
    sqlcipher_version: str | None
    sqlite_version: str | None
    cipher_status: str | None
    compile_options: tuple[str, ...]
    temp_store: int | None
    crypto_provider: str | None
    crypto_provider_version: str | None
    native_dependencies: tuple[str, ...]
    crypto_runtime: str | None
    crypto_runtime_sha256: str | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class _WindowsApi:
    get_current_process: Any
    enum_process_modules: Any
    get_module_filename: Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _single_value(database, pragma: str) -> str | None:
    value = database.execute(f"PRAGMA {pragma}").fetchone()
    if value is None:
        return None
    return str(value[0])


def _last_win32_error() -> int | None:
    get_last_error = getattr(ctypes, "get_last_error", None)
    if get_last_error is None:
        return None
    error = int(get_last_error())
    return error or None


def _load_windows_api() -> _WindowsApi:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]

    get_current_process = kernel32.GetCurrentProcess
    get_current_process.argtypes = []
    get_current_process.restype = ctypes.c_void_p

    enum_process_modules = psapi.EnumProcessModules
    enum_process_modules.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    enum_process_modules.restype = ctypes.c_int

    get_module_filename = kernel32.GetModuleFileNameW
    get_module_filename.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_uint32,
    ]
    get_module_filename.restype = ctypes.c_uint32

    return _WindowsApi(
        get_current_process=get_current_process,
        enum_process_modules=enum_process_modules,
        get_module_filename=get_module_filename,
    )


def _loaded_windows_modules(api: _WindowsApi | None = None) -> tuple[Path, ...]:
    if api is None and os.name != "nt":
        return ()
    api = api or _load_windows_api()
    process = api.get_current_process()
    if not process:
        raise SqlcipherPreflightError(
            "The current Windows process handle could not be obtained.",
            winerror=_last_win32_error(),
        )

    module_size = ctypes.sizeof(ctypes.c_void_p)
    capacity = 256
    maximum_capacity = 1024 * 1024
    while True:
        modules = (ctypes.c_void_p * capacity)()
        needed = ctypes.c_uint32()
        enumerated = api.enum_process_modules(
            process,
            modules,
            capacity * module_size,
            ctypes.byref(needed),
        )
        if not enumerated and needed.value <= capacity * module_size:
            raise SqlcipherPreflightError(
                "Loaded Windows modules could not be enumerated.",
                winerror=_last_win32_error(),
            )
        if enumerated and needed.value <= capacity * module_size:
            break
        required_capacity = (needed.value + module_size - 1) // module_size
        if required_capacity > maximum_capacity:
            raise SqlcipherPreflightError(
                "Windows reported an unreasonably large loaded-module list."
            )
        capacity = max(required_capacity, capacity * 2)

    count = needed.value // module_size
    loaded = []
    for index in range(count):
        buffer = ctypes.create_unicode_buffer(32768)
        length = api.get_module_filename(
            modules[index], buffer, len(buffer)
        )
        if length == 0:
            raise SqlcipherPreflightError(
                "A loaded Windows module path could not be resolved.",
                winerror=_last_win32_error(),
            )
        if length >= len(buffer):
            raise SqlcipherPreflightError(
                "A loaded Windows module path exceeded the supported path buffer."
            )
        loaded.append(Path(buffer.value).resolve())
    return tuple(loaded)


def _select_windows_crypto_runtime(
    configured_path: Path, loaded_modules: tuple[Path, ...] | None = None
) -> Path:
    configured_path = configured_path.resolve()
    loaded_modules = (
        _loaded_windows_modules() if loaded_modules is None else loaded_modules
    )
    loaded_crypto = tuple(
        path
        for path in loaded_modules
        if path.name.lower() == configured_path.name.lower()
    )
    if len(loaded_crypto) != 1:
        raise SqlcipherPreflightError(
            "The configured SQLCipher crypto runtime is not uniquely loaded."
        )
    if loaded_crypto[0].resolve() != configured_path:
        raise SqlcipherPreflightError(
            "Windows loaded a different crypto runtime than the configured DLL."
        )
    return configured_path


def collect_runtime_facts() -> RuntimeFacts:
    try:
        from .sqlcipher_driver import sqlite
        from sqlcipher3 import _sqlite3
    except ImportError as exc:
        raise SqlcipherPreflightError(
            "sqlcipher3 binding is unavailable; no standard-SQLite fallback is permitted."
        ) from exc

    native_path = Path(_sqlite3.__file__).resolve()
    cli_path_configured = os.environ.get("LIFELEDGER_SQLCIPHER_CLI")
    if not cli_path_configured:
        raise SqlcipherPreflightError(
            "LIFELEDGER_SQLCIPHER_CLI is required for runtime verification."
        )
    cli_path = Path(cli_path_configured).resolve()
    if not cli_path.is_file():
        raise SqlcipherPreflightError(
            "The configured SQLCipher CLI is missing."
        )
    connection = sqlite.connect(":memory:")
    try:
        connection.execute(
            "PRAGMA key = \"x'000102030405060708090a0b0c0d0e0f"
            "101112131415161718191a1b1c1d1e1f'\""
        )
        connection.execute("PRAGMA temp_store = MEMORY")
        facts = {
            "sqlcipher_version": _single_value(connection, "cipher_version"),
            "sqlite_version": connection.execute(
                "SELECT sqlite_version()"
            ).fetchone()[0],
            "cipher_status": _single_value(connection, "cipher_status"),
            "compile_options": tuple(
                sorted(
                    row[0]
                    for row in connection.execute("PRAGMA compile_options").fetchall()
                )
            ),
            "temp_store": int(
                connection.execute("PRAGMA temp_store").fetchone()[0]
            ),
            "crypto_provider": _single_value(connection, "cipher_provider"),
            "crypto_provider_version": _single_value(
                connection, "cipher_provider_version"
            ),
        }
    finally:
        connection.close()

    dependencies: tuple[str, ...] = ()
    crypto_runtime = None
    crypto_runtime_sha256 = None
    if sys.platform.startswith("linux"):
        command = subprocess.run(
            ["ldd", str(native_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        if command.returncode != 0:
            raise SqlcipherPreflightError(
                "The native SQLCipher binding dependency graph could not be inspected."
            )
        dependencies = tuple(
            line.strip() for line in command.stdout.splitlines() if line.strip()
        )
    elif os.name == "nt":
        configured = os.environ.get("LIFELEDGER_SQLCIPHER_CRYPTO_DLL")
        if not configured:
            raise SqlcipherPreflightError(
                "LIFELEDGER_SQLCIPHER_CRYPTO_DLL is required on Windows."
            )
        configured_path = Path(configured).resolve()
        if not configured_path.is_file():
            raise SqlcipherPreflightError(
                "The configured SQLCipher crypto runtime is missing."
            )
        crypto_path = _select_windows_crypto_runtime(configured_path)
        crypto_runtime = str(crypto_path)
        crypto_runtime_sha256 = _sha256(crypto_path)

    return RuntimeFacts(
        python_version=platform.python_version(),
        platform=f"{sys.platform}/{platform.machine()}",
        binding_version=metadata.version("sqlcipher3"),
        native_library=str(native_path),
        native_library_sha256=_sha256(native_path),
        cli_library=str(cli_path),
        cli_library_sha256=_sha256(cli_path),
        native_dependencies=dependencies,
        crypto_runtime=crypto_runtime,
        crypto_runtime_sha256=crypto_runtime_sha256,
        **facts,
    )


def verify_runtime_facts(
    facts: RuntimeFacts,
    manifest: dict[str, Any],
    inventory: dict[str, Any],
) -> None:
    sqlcipher = manifest["sqlcipher"]
    openssl = manifest["openssl"]
    expected = {
        "Python": (
            facts.python_version,
            manifest["python"]["version"],
        ),
        "sqlcipher3": (
            facts.binding_version,
            manifest["sqlcipher3"]["version"],
        ),
        "SQLCipher": (
            facts.sqlcipher_version,
            sqlcipher["runtime_version"],
        ),
        "SQLite": (
            facts.sqlite_version,
            sqlcipher["sqlite_version"],
        ),
        "cipher_status": (facts.cipher_status, "1"),
        "crypto_provider": (facts.crypto_provider, openssl["provider"]),
    }
    for name, (actual, required) in expected.items():
        if actual != required:
            raise SqlcipherPreflightError(
                f"{name} mismatch: required {required!r}, got {actual!r}."
            )

    if not facts.crypto_provider_version or not facts.crypto_provider_version.startswith(
        openssl["provider_version_prefix"]
    ):
        raise SqlcipherPreflightError(
            "OpenSSL provider version does not match the pinned 3.0.13 runtime."
        )
    options = set(facts.compile_options)
    if not options.intersection(sqlcipher["compile_temp_store_options"]):
        raise SqlcipherPreflightError(
            "SQLCipher lacks an approved TEMP_STORE compile option."
        )
    missing = set(sqlcipher["required_compile_options"]) - options
    if missing:
        raise SqlcipherPreflightError(
            f"SQLCipher compile options are incomplete: {sorted(missing)}."
        )
    if facts.platform.startswith("linux"):
        missing_linux = set(sqlcipher["required_linux_compile_options"]) - options
        if missing_linux:
            raise SqlcipherPreflightError(
                "SQLCipher Linux compiler identity is incomplete: "
                f"{sorted(missing_linux)}."
            )
    if facts.temp_store != 2:
        raise SqlcipherPreflightError(
            "PRAGMA temp_store is not MEMORY (2) after connection initialization."
        )
    if inventory.get("inventory_version") != 1:
        raise SqlcipherPreflightError(
            "SQLCipher build inventory version is unsupported."
        )
    if inventory.get("platform") != facts.platform.split("/", 1)[0]:
        raise SqlcipherPreflightError(
            "SQLCipher build inventory platform does not match the runtime."
        )
    if facts.native_library_sha256 != inventory.get("native_binding_sha256"):
        raise SqlcipherPreflightError(
            "Loaded SQLCipher binding hash does not match the build inventory."
        )
    artifacts = inventory.get("artifacts")
    if not isinstance(artifacts, dict):
        raise SqlcipherPreflightError(
            "SQLCipher build inventory has no artifact hashes."
        )
    if not facts.cli_library or not facts.cli_library_sha256:
        raise SqlcipherPreflightError("SQLCipher CLI identity is unavailable.")
    cli_name = Path(facts.cli_library).name
    cli_artifact = artifacts.get(cli_name)
    if (
        not isinstance(cli_artifact, dict)
        or cli_artifact.get("sha256") != facts.cli_library_sha256
    ):
        raise SqlcipherPreflightError(
            "SQLCipher CLI hash does not match the build inventory."
        )
    if facts.platform.startswith("linux") and any(
        "libcrypto.so" in dependency
        or "libsqlcipher" in dependency.lower()
        for dependency in facts.native_dependencies
    ):
        raise SqlcipherPreflightError(
            "Linux binding is dynamically linked to an unpinned crypto or "
            "SQLCipher library."
        )
    if facts.platform.startswith("win32") and (
        not facts.crypto_runtime
        or not facts.crypto_runtime_sha256
    ):
        raise SqlcipherPreflightError(
            "Windows crypto runtime identity is unavailable."
        )
    if facts.platform.startswith("win32"):
        crypto_name = Path(facts.crypto_runtime).name
        crypto_artifact = artifacts.get(crypto_name)
        if (
            not isinstance(crypto_artifact, dict)
            or crypto_artifact.get("sha256") != facts.crypto_runtime_sha256
        ):
            raise SqlcipherPreflightError(
                "Loaded Windows crypto DLL hash does not match the build inventory."
            )


def run_preflight(manifest_path: Path = DEFAULT_MANIFEST) -> RuntimeFacts:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inventory_path = os.environ.get("LIFELEDGER_SQLCIPHER_BUILD_INVENTORY")
    if not inventory_path:
        raise SqlcipherPreflightError(
            "LIFELEDGER_SQLCIPHER_BUILD_INVENTORY is required."
        )
    inventory_file = Path(inventory_path).resolve()
    if not inventory_file.is_file():
        raise SqlcipherPreflightError(
            "The configured SQLCipher build inventory is missing."
        )
    try:
        inventory = json.loads(inventory_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SqlcipherPreflightError(
            "The SQLCipher build inventory is invalid."
        ) from exc
    expected_inputs = {
        "toolchain": _sha256(manifest_path),
        "requirements_test_lock": _sha256(BACKEND / "requirements-test.lock.txt"),
        "requirements_build_lock": _sha256(BACKEND / "requirements-build.lock.txt"),
    }
    if inventory.get("platform") == "win32":
        expected_inputs["requirements_package_lock"] = _sha256(
            BACKEND / "requirements-package.lock.txt"
        )
    input_files = inventory.get("input_files")
    if (
        not isinstance(input_files, dict)
        or any(input_files.get(name) != digest for name, digest in expected_inputs.items())
    ):
        raise SqlcipherPreflightError(
            "SQLCipher build inventory does not match the current pinned inputs."
        )
    source_archives = inventory.get("source_archives")
    source_commits = inventory.get("source_commits")
    if (
        not isinstance(source_archives, dict)
        or not isinstance(source_commits, dict)
        or source_archives.get("sqlcipher") != manifest["sqlcipher"]["archive_sha256"]
        or source_archives.get("openssl") != manifest["openssl"]["archive_sha256"]
        or source_archives.get("sqlcipher3") != manifest["sqlcipher3"]["archive_sha256"]
        or source_commits.get("sqlcipher") != manifest["sqlcipher"]["commit"]
        or source_commits.get("openssl") != manifest["openssl"]["commit"]
    ):
        raise SqlcipherPreflightError(
            "SQLCipher build inventory source pins do not match the toolchain manifest."
        )
    facts = collect_runtime_facts()
    verify_runtime_facts(facts, manifest, inventory)
    return facts
