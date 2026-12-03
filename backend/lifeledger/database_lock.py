"""Process-shared lock for database access and generation changes."""

import os
import threading
import time
from pathlib import Path
from types import TracebackType
from typing import BinaryIO


class DatabaseStateLock:
    def __init__(self, database_path: Path):
        self.path = Path(f"{database_path}.lock")
        self._thread_lock = threading.RLock()
        self._depth = 0
        self._file: BinaryIO | None = None

    def __enter__(self):
        self._thread_lock.acquire()
        try:
            if self._depth == 0:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                lock_file = self.path.open("a+b")
                try:
                    if os.name == "nt":
                        import msvcrt

                        if lock_file.seek(0, os.SEEK_END) == 0:
                            lock_file.write(b"\0")
                            lock_file.flush()
                        deadline = time.monotonic() + 60
                        while True:
                            lock_file.seek(0)
                            try:
                                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                                break
                            except OSError:
                                if time.monotonic() >= deadline:
                                    raise TimeoutError("Database is locked by another process.")
                                time.sleep(0.1)
                    else:
                        import fcntl

                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                except BaseException:
                    lock_file.close()
                    raise
                self._file = lock_file
            self._depth += 1
            return self
        except BaseException:
            self._thread_lock.release()
            raise

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        try:
            self._depth -= 1
            if self._depth == 0:
                assert self._file is not None
                try:
                    if os.name == "nt":
                        import msvcrt

                        self._file.seek(0)
                        msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
                finally:
                    self._file.close()
                    self._file = None
        finally:
            self._thread_lock.release()
