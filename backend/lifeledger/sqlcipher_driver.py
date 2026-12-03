"""Load the pinned SQLCipher DB-API extension and its packaged Windows runtime."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_DLL_DIRECTORIES: list[object] = []


def load_driver():
    if os.name == "nt":
        roots = []
        if hasattr(sys, "_MEIPASS"):
            roots.append(Path(sys._MEIPASS) / "lifeledger" / "sqlcipher")
        roots.append(Path(__file__).parent / "sqlcipher")
        runtime = os.environ.get("LIFELEDGER_SQLCIPHER_CRYPTO_DLL")
        if runtime:
            roots.append(Path(runtime).parent)
        for root in roots:
            if any(root.glob("libcrypto-3-*.dll")):
                _DLL_DIRECTORIES.append(os.add_dll_directory(str(root)))
                break

    from sqlcipher3 import dbapi2

    return dbapi2


sqlite = load_driver()
