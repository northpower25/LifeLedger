from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import importlib
import urllib.request
from pathlib import Path


BACKEND = Path(__file__).parents[1]
TOOLCHAIN_PATH = BACKEND / "toolchain" / "sqlcipher.json"


def _toolchain() -> dict:
    return json.loads(TOOLCHAIN_PATH.read_text(encoding="utf-8"))


def _checked_run(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> None:
    subprocess.run(command, cwd=cwd, env=env, check=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download_and_extract(
    destination: Path, *, url: str, expected_sha256: str, name: str
) -> Path:
    archive = destination / f"{name}.tar.gz"
    urllib.request.urlretrieve(url, archive)
    actual = _sha256(archive)
    if actual != expected_sha256:
        raise RuntimeError(f"{name} source archive failed SHA-256 verification.")
    before = set(destination.iterdir())
    with tarfile.open(archive, "r:gz") as source:
        source.extractall(destination, filter="data")
    extracted = [path for path in destination.iterdir() if path not in before]
    roots = [path for path in extracted if path.is_dir()]
    if len(roots) != 1:
        raise RuntimeError(f"{name} source archive has an unexpected directory layout.")
    return roots[0]


def _copy_licenses(
    output: Path, sqlcipher_source: Path, openssl_source: Path
) -> None:
    licenses = output / "licenses"
    licenses.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sqlcipher_source / "LICENSE.md", licenses / "SQLCipher-LICENSE.txt")
    shutil.copyfile(openssl_source / "LICENSE.txt", licenses / "OpenSSL-LICENSE.txt")


def _find(path: Path, names: tuple[str, ...]) -> Path:
    for name in names:
        candidates = list(path.rglob(name))
        if len(candidates) == 1:
            return candidates[0]
    raise FileNotFoundError(f"Expected one of {names} below {path}.")


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("The pinned Linux SQLCipher builder requires Linux.")

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    toolchain = _toolchain()
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("The SQLCipher output directory must be empty.")
    output.mkdir(parents=True, exist_ok=True)

    jobs = str(min(max(os.cpu_count() or 2, 1), 8))
    source_date_epoch = str(toolchain["source_date_epoch"])
    os.environ["SOURCE_DATE_EPOCH"] = source_date_epoch
    os.environ["LC_ALL"] = "C"
    os.environ["TZ"] = "UTC"
    for variable in ("CFLAGS", "CPPFLAGS", "LDFLAGS", "LD_LIBRARY_PATH"):
        os.environ.pop(variable, None)
    with tempfile.TemporaryDirectory(prefix="lifeledger-sqlcipher-build-") as work_name:
        work = Path(work_name)
        openssl_source = _download_and_extract(
            work,
            url=toolchain["openssl"]["archive_url"],
            expected_sha256=toolchain["openssl"]["archive_sha256"],
            name="openssl",
        )
        openssl_prefix = Path("/opt/lifeledger/sqlcipher-4.17.0")
        openssl_stage = work / "openssl-stage"
        openssl_install = openssl_stage / openssl_prefix.relative_to("/")
        _checked_run(
            [
                "./Configure",
                "linux-x86_64",
                "no-shared",
                "no-pinshared",
                "-fPIC",
                f"--prefix={openssl_prefix}",
                f"--openssldir={openssl_prefix / 'ssl'}",
            ],
            cwd=openssl_source,
        )
        _checked_run(["make", f"-j{jobs}"], cwd=openssl_source)
        _checked_run(
            ["make", "install_sw", f"DESTDIR={openssl_stage}"],
            cwd=openssl_source,
        )

        sqlcipher_source = _download_and_extract(
            work,
            url=toolchain["sqlcipher"]["archive_url"],
            expected_sha256=toolchain["sqlcipher"]["archive_sha256"],
            name="sqlcipher",
        )
        cflags = (
            "-DSQLITE_HAS_CODEC "
            "-DSQLITE_TEMP_STORE=2 "
            "-DSQLCIPHER_CRYPTO_OPENSSL "
            "-DSQLITE_EXTRA_INIT=sqlcipher_extra_init "
            "-DSQLITE_EXTRA_SHUTDOWN=sqlcipher_extra_shutdown"
        )
        environment = os.environ.copy()
        environment.update(
            {
                "CFLAGS": cflags,
                "CPPFLAGS": f"-I{openssl_install / 'include'}",
            }
        )
        _checked_run(
            [
                "./configure",
                "--disable-shared",
                "--with-tempstore=always",
            ],
            cwd=sqlcipher_source,
            env=environment,
        )
        crypto_archive = _find(openssl_install, ("libcrypto.a",))
        _checked_run(
            [
                "make",
                f"-j{jobs}",
                "sqlite3",
                f"LDFLAGS.configure={crypto_archive} -ldl -pthread",
            ],
            cwd=sqlcipher_source,
        )

        _checked_run(
            [
                sys.executable,
                str(Path(__file__).with_name("build_sqlcipher_python.py")),
                "--amalgamation",
                str(sqlcipher_source),
                "--output",
                str(output),
                "--openssl-include",
                str(openssl_install / "include"),
                "--openssl-lib",
                str(crypto_archive.parent),
                "--openssl-static-library",
                str(crypto_archive),
            ]
        )

        shutil.copyfile(sqlcipher_source / "sqlite3", output / "sqlite3")
        (output / "sqlite3").chmod(0o755)
        _copy_licenses(output, sqlcipher_source, openssl_source)

        wheel_paths = sorted(output.glob("sqlcipher3-*.whl"))
        if len(wheel_paths) != 1:
            raise RuntimeError("Expected exactly one pinned sqlcipher3 wheel.")
        importlib.invalidate_caches()
        from sqlcipher3 import _sqlite3

        native_binding = Path(_sqlite3.__file__).resolve()
        inventory = {
            "inventory_version": 1,
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "source_archives": {
                "sqlcipher": toolchain["sqlcipher"]["archive_sha256"],
                "openssl": toolchain["openssl"]["archive_sha256"],
                "sqlcipher3": toolchain["sqlcipher3"]["archive_sha256"],
            },
            "source_commits": {
                "sqlcipher": toolchain["sqlcipher"]["commit"],
                "openssl": toolchain["openssl"]["commit"],
            },
            "input_files": {
                "toolchain": _sha256(TOOLCHAIN_PATH),
                "requirements_test_lock": _sha256(
                    BACKEND / "requirements-test.lock.txt"
                ),
                "requirements_build_lock": _sha256(
                    BACKEND / "requirements-build.lock.txt"
                ),
            },
            "native_binding_sha256": _sha256(native_binding),
            "artifacts": {
                str(path.relative_to(output)): {
                    "sha256": _sha256(path),
                    "bytes": path.stat().st_size,
                }
                for path in sorted(output.rglob("*"))
                if path.is_file()
                and path.name != "build-inventory.json"
            },
        }
        (output / "build-inventory.json").write_text(
            json.dumps(inventory, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
