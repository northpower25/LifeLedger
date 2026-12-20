"""Load the pinned SQLCipher DB-API extension and its packaged Windows runtime."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DLL_DIRECTORIES: list[object] = []


def load_driver():
    if os.name == "nt":
        runtime = os.environ.get("LIFELEDGER_SQLCIPHER_CRYPTO_DLL")
        if runtime:
            runtime_path = Path(runtime).resolve()
            if not runtime_path.is_file():
                raise RuntimeError(
                    "The configured SQLCipher crypto runtime is missing."
                )
            if not runtime_path.name.lower().startswith("libcrypto-3-"):
                raise RuntimeError(
                    "The configured SQLCipher crypto runtime has an unexpected name."
                )
            _DLL_DIRECTORIES.append(
                os.add_dll_directory(str(runtime_path.parent))
            )
        else:
            roots = []
            if hasattr(sys, "_MEIPASS"):
                roots.append(Path(sys._MEIPASS) / "lifeledger" / "sqlcipher")
            roots.append(Path(__file__).parent / "sqlcipher")
            for root in roots:
                runtime_paths = list(root.glob("libcrypto-3-*.dll"))
                if len(runtime_paths) == 1:
                    _DLL_DIRECTORIES.append(os.add_dll_directory(str(root)))
                    break
                if len(runtime_paths) > 1:
                    raise RuntimeError(
                        "Multiple packaged SQLCipher crypto runtimes are ambiguous."
                    )
            else:
                raise RuntimeError(
                    "The packaged SQLCipher crypto runtime was not found; "
                    "system DLL fallback is forbidden."
                )

    from sqlcipher3 import dbapi2

    return dbapi2


sqlite = load_driver()
