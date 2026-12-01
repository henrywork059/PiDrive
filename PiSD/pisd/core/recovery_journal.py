"""Restart inhibition candidate, for explicitly isolated virtual qualification only.

A durable open marker precedes all claims. No disk I/O on motor STOP/fault
paths. Only a confirmed orderly shutdown can write a clean checkpoint.
"""
from __future__ import annotations

import json
import os
import secrets
import stat
import tempfile
from pathlib import Path


class RecoveryJournal:
    DIRECTORY = ".ai03-persistent-recovery"

    def __init__(self, root):
        self.directory = Path(root) / self.DIRECTORY
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if self.directory.is_symlink() or not self.directory.is_dir():
            raise RuntimeError("Invalid recovery journal directory.")
        self.path = self.directory / "state.json"
        self._lock_file = None
        self.blocked = True
        self.reason = "Recovery state missing, corrupt or uncertain."
        self.session = secrets.token_hex(16)
        try:
            lock_path = self.directory / "owner.lock"
            if os.path.lexists(lock_path) and not stat.S_ISREG(lock_path.lstat().st_mode):
                raise RuntimeError("Invalid recovery owner lock.")
            self._lock_file = lock_path.open("a+b")
            self._take_lock()
            try:
                if not stat.S_ISREG(self.path.lstat().st_mode) or self.path.stat().st_size > 4096:
                    raise ValueError("Invalid recovery state file.")
                previous = json.loads(self.path.read_text(encoding="utf-8"))
                if previous == {"schema": 1, "state": "clean"} and type(previous["schema"]) is int:
                    self.blocked = False
                    self.reason = ""
            except (OSError, ValueError, TypeError):
                pass
            try:
                self._write("open")
            except OSError:
                self._failed_checkpoint("Recovery journal could not be persisted.")
        except BaseException:
            self.close()
            raise

    def _take_lock(self):
        if os.name == "nt":
            import msvcrt
            self._lock_file.seek(0, os.SEEK_END)
            if self._lock_file.tell() == 0:
                self._lock_file.write(b"0")
                self._lock_file.flush()
            self._lock_file.seek(0)
            msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _write(self, state):
        if self._lock_file is None:
            raise OSError("Recovery owner is closed.")
        if os.path.lexists(self.path) and not stat.S_ISREG(self.path.lstat().st_mode):
            raise OSError("Invalid recovery state destination.")
        fd, temporary = tempfile.mkstemp(prefix=".state-", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"schema": 1, "state": state}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            self._sync_directory()
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _sync_directory(self):
        if os.name != "nt":
            directory_fd = os.open(self.directory, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)

    def _failed_checkpoint(self, reason):
        # replace() may already have published a clean state before the
        # directory fsync raises. An earlier clean state can also survive a
        # failed startup write. In either case, never intentionally leave it
        # eligible for the next startup. This is compensating invalidation,
        # not a retry that can turn a failed checkpoint into success.
        self.inhibit(reason)
        try:
            if stat.S_ISREG(self.path.lstat().st_mode):
                self.path.unlink()
                self._sync_directory()
        except FileNotFoundError:
            pass
        except OSError:
            self.reason += " Checkpoint invalidation durability is unconfirmed."

    def inhibit(self, reason):
        self.blocked = True
        self.reason = str(reason)

    def recover(self):
        """Caller must hold the fence and verify neutral and explicit intent."""
        try:
            self._write("open")
        except OSError:
            self._failed_checkpoint("Recovery journal write failed; driving remains inhibited.")
            return False
        self.blocked = False
        self.reason = ""
        return True

    def finish(self, *, clean):
        """Called after fenced shutdown and confirmed adapter closure only."""
        try:
            if clean is True and not self.blocked:
                self._write("clean")
            return clean is True and not self.blocked
        except OSError:
            self._failed_checkpoint("Clean shutdown checkpoint failed.")
            return False
        finally:
            self.close()

    def close(self):
        if self._lock_file is not None:
            self._lock_file.close()
            self._lock_file = None
