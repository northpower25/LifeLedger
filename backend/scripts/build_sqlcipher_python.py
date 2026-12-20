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
import urllib.request
import zipfile
from pathlib import Path

TOOLCHAIN = json.loads(
    (Path(__file__).parents[1] / "toolchain" / "sqlcipher.json").read_text(
        encoding="utf-8"
    )
)
SQLCIPHER3_VERSION = TOOLCHAIN["sqlcipher3"]["version"]
SQLCIPHER3_URL = TOOLCHAIN["sqlcipher3"]["archive_url"]
SQLCIPHER3_SHA256 = TOOLCHAIN["sqlcipher3"]["archive_sha256"]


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


def _prepare_source(
    package: Path,
    amalgamation: Path,
    openssl_static_library: Path | None,
) -> None:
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
    if openssl_static_library is not None:
        marker = "        extra_link_args.extend(['-lm', '-lcrypto'])"
        replacement = (
            "        extra_link_args.extend("
            f"['-lm', {str(openssl_static_library)!r}, '-ldl', '-pthread'])"
        )
        if source.count(marker) != 1:
            raise RuntimeError("Unsupported pinned sqlcipher3 Linux linker layout.")
        source = source.replace(marker, replacement)
    setup.write_text(source, encoding="utf-8", newline="\n")


def _normalize_wheel(wheel: Path) -> None:
    normalized = wheel.with_suffix(".normalized.whl")
    with zipfile.ZipFile(wheel, "r") as source, zipfile.ZipFile(
        normalized, "w"
    ) as destination:
        for name in sorted(source.namelist()):
            original = source.getinfo(name)
            payload = source.read(name)
            entry = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
            entry.compress_type = original.compress_type
            entry.external_attr = original.external_attr
            entry.create_system = original.create_system
            destination.writestr(entry, payload)
    normalized.replace(wheel)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--amalgamation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--openssl-include", type=Path)
    parser.add_argument("--openssl-lib", type=Path)
    parser.add_argument("--openssl-static-library", type=Path)
    args = parser.parse_args()

    if args.openssl_static_library and not args.openssl_static_library.is_file():
        raise FileNotFoundError("Pinned OpenSSL static library is missing.")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lifeledger-sqlcipher3-") as directory:
        work = Path(directory)
        current_cflags = os.environ.get("CFLAGS", "")
        os.environ["CFLAGS"] = (
            f"{current_cflags} "
            f"-ffile-prefix-map={work}=/build/lifeledger-sqlcipher3 "
            f"-fmacro-prefix-map={work}=/build/lifeledger-sqlcipher3"
        ).strip()
        package = _download_source(work)
        _prepare_source(
            package,
            args.amalgamation.resolve(),
            args.openssl_static_library.resolve()
            if args.openssl_static_library
            else None,
        )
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
                "--no-cache-dir",
                "--no-build-isolation",
                "--wheel-dir",
                str(output),
                str(package),
            ]
        )
        wheels = list(output.glob(f"sqlcipher3-{SQLCIPHER3_VERSION}-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError("Building the pinned SQLCipher DB-API wheel failed.")
        _normalize_wheel(wheels[0])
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
provider = connection.execute("PRAGMA cipher_provider").fetchone()
provider_version = connection.execute("PRAGMA cipher_provider_version").fetchone()
if version != ("4.17.0 community",) or status != ("1",) or not {"TEMP_STORE=2", "TEMP_STORE=3"} & options:
    raise SystemExit("The SQLCipher DB-API extension failed its pinned-engine smoke test.")
if provider != ("openssl",) or not provider_version or not provider_version[0].startswith("OpenSSL 3.0.13"):
    raise SystemExit("The SQLCipher DB-API extension failed its pinned crypto-provider smoke test.")
connection.execute("CREATE TABLE probe(value TEXT)")
connection.execute("INSERT INTO probe VALUES ('synthetic')")
if connection.execute("SELECT value FROM probe").fetchone() != ("synthetic",):
    raise SystemExit("The SQLCipher DB-API extension could not read its test row.")
"""
    _checked_run([sys.executable, "-c", smoke])


if __name__ == "__main__":
    main()
