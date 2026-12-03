from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

SQLCIPHER3_VERSION = "0.6.3"
SQLCIPHER3_URL = (
    "https://files.pythonhosted.org/packages/b0/96/9d9e5cf4cde0a0f4b61e4da97ae68670f0ad85802070cb131fb7274d4ceb/"
    "sqlcipher3-0.6.3.tar.gz"
)
SQLCIPHER3_SHA256 = "fcbb784663d21213563f3fbda392ffb5f9d7b84dff03d3d114be6bb54338a1ae"


def _checked_run(command: list[str], *, cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def _download_source(destination: Path) -> Path:
    archive = destination / f"sqlcipher3-{SQLCIPHER3_VERSION}.tar.gz"
    urllib.request.urlretrieve(SQLCIPHER3_URL, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SQLCIPHER3_SHA256:
        raise RuntimeError("The pinned sqlcipher3 source archive failed SHA-256 verification.")
    with tarfile.open(archive, "r:gz") as source:
        source.extractall(destination, filter="data")
    return destination / f"sqlcipher3-{SQLCIPHER3_VERSION}"


def _prepare_source(package: Path, amalgamation: Path) -> None:
    for name in ("sqlite3.c", "sqlite3.h"):
        source = amalgamation / name
        if not source.is_file():
            raise FileNotFoundError(f"Pinned SQLCipher amalgamation is missing {name}.")
        shutil.copyfile(source, package / "vendor" / name)

    setup = package / "setup.py"
    source = setup.read_text(encoding="utf-8")
    marker = "        ('SQLITE_HAS_CODEC', '1'),"
    if source.count(marker) != 1:
        raise RuntimeError("Unsupported pinned sqlcipher3 setup.py layout.")
    source = source.replace(
        marker,
        "        ('SQLCIPHER_CRYPTO_OPENSSL', '1'),\n" + marker,
    )
    setup.write_text(source, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--amalgamation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--openssl-include", type=Path)
    parser.add_argument("--openssl-lib", type=Path)
    args = parser.parse_args()

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lifeledger-sqlcipher3-") as directory:
        work = Path(directory)
        package = _download_source(work)
        _prepare_source(package, args.amalgamation.resolve())
        licenses = output / "licenses"
        licenses.mkdir(exist_ok=True)
        shutil.copyfile(package / "LICENSE", licenses / "sqlcipher3-LICENSE.txt")

        if args.openssl_include:
            current = os.environ.get("INCLUDE", "")
            os.environ["INCLUDE"] = str(args.openssl_include.resolve()) + (
                os.pathsep + current if current else ""
            )
        if args.openssl_lib:
            current = os.environ.get("LIB", "")
            os.environ["LIB"] = str(args.openssl_lib.resolve()) + (
                os.pathsep + current if current else ""
            )

        _checked_run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-deps",
                "--no-build-isolation",
                "--wheel-dir",
                str(output),
                str(package),
            ]
        )
        wheels = list(output.glob(f"sqlcipher3-{SQLCIPHER3_VERSION}-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError("Building the pinned SQLCipher DB-API wheel failed.")
        _checked_run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-deps",
                "--force-reinstall",
                str(wheels[0]),
            ]
        )

    smoke = r"""
import os
if os.name == "nt":
    dll_directory = os.add_dll_directory(os.path.dirname(os.environ["LIFELEDGER_SQLCIPHER_CRYPTO_DLL"]))
from sqlcipher3 import dbapi2 as sqlite
connection = sqlite.connect(":memory:")
connection.execute("PRAGMA key = \"x'1111111111111111111111111111111111111111111111111111111111111111'\"")
version = connection.execute("PRAGMA cipher_version").fetchone()
status = connection.execute("PRAGMA cipher_status").fetchone()
options = {row[0] for row in connection.execute("PRAGMA compile_options")}
if version != ("4.17.0 community",) or status != ("1",) or "TEMP_STORE=2" not in options:
    raise SystemExit("The SQLCipher DB-API extension failed its pinned-engine smoke test.")
connection.execute("CREATE TABLE probe(value TEXT)")
connection.execute("INSERT INTO probe VALUES ('synthetic')")
if connection.execute("SELECT value FROM probe").fetchone() != ("synthetic",):
    raise SystemExit("The SQLCipher DB-API extension could not read its test row.")
"""
    _checked_run([sys.executable, "-c", smoke])


if __name__ == "__main__":
    main()
