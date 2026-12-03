"""Verify SQLCipher page integrity across the 4-GiB file boundary."""

import argparse
import os
import shutil
import tempfile
import time
from pathlib import Path

from lifeledger.database import verify_integrity
from lifeledger.sqlcipher_driver import sqlite


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size-mib", type=int, default=4100)
    args = parser.parse_args()
    if args.size_mib < 1:
        parser.error("--size-mib must be positive")

    parent = Path(tempfile.gettempdir())
    required = (args.size_mib + 1024) * 1024 * 1024
    if shutil.disk_usage(parent).free < required:
        raise RuntimeError("Insufficient free disk space for the synthetic integrity test.")

    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="lifeledger-large-db-", dir=parent) as work:
        path = Path(work) / "synthetic.sqlite3"
        key = os.urandom(32)
        db = sqlite.connect(str(path))
        try:
            db.execute(f'''PRAGMA key = "x'{key.hex()}'"''')
            version = db.execute("PRAGMA cipher_version").fetchone()[0]
            cipher_status = db.execute("PRAGMA cipher_status").fetchone()[0]
            if version != "4.17.0 community" or cipher_status != "1":
                raise RuntimeError("Unexpected SQLCipher engine or disabled codec.")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("CREATE TABLE synthetic_probe (id INTEGER PRIMARY KEY, payload BLOB)")
            block = b"synthetic-large-database-only" * (1024 * 1024 // 29)
            for index in range(args.size_mib + 1):
                db.execute("INSERT INTO synthetic_probe(payload) VALUES (?)", (block,))
                if index % 16 == 15:
                    db.commit()
            db.commit()
            size = path.stat().st_size
            if args.size_mib >= 4097 and size <= 4 * 1024**3:
                raise RuntimeError("Database did not exceed the 4-GiB boundary.")
            verify_start = time.monotonic()
            verify_integrity(db)
            verify_seconds = time.monotonic() - verify_start
        finally:
            db.close()

        with path.open("r+b") as output:
            output.seek(-100, os.SEEK_END)
            byte = output.read(1)
            output.seek(-1, os.SEEK_CUR)
            output.write(bytes([byte[0] ^ 1]))
        db = sqlite.connect(str(path))
        try:
            db.execute(f'''PRAGMA key = "x'{key.hex()}'"''')
            try:
                verify_integrity(db)
            except sqlite.DatabaseError:
                pass
            else:
                raise RuntimeError("A tampered database page passed integrity checks.")
        finally:
            db.close()

        print(
            f"engine={version}; database_bytes={size}; "
            f"integrity_seconds={verify_seconds:.2f}; total_seconds={time.monotonic() - started:.2f}; "
            "tampered_page_rejected=yes"
        )


if __name__ == "__main__":
    main()
