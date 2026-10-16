"""OS exclusive file locks for the daily pipeline and the recovery coordinator.

The lock is a Windows ``CreateFileW`` opened with ``FILE_SHARE_NONE`` and an
inheritable handle. A second open fails with ``ERROR_SHARING_VIOLATION`` while
any handle is still open. The kernel releases the lock when the last handle
closes, including when that process dies. A sidecar note with a PID is not
the lock and is never read to decide whether the lock is free.

Two paths use two files:

* ``pipeline.lock`` — one daily stage at a time (the four wrappers and a
  coordinator stage run).
* ``coordinator.lock`` — one recovery orchestration at a time.

``try_acquire`` does not wait. Re-acquiring a lock this object already holds
raises ``LockReentryError`` instead of blocking.
"""

from __future__ import annotations

import ctypes
import json
import os
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

ERROR_SHARING_VIOLATION = 32
_INVALID = 0xFFFFFFFFFFFFFFFF
_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_OPEN_ALWAYS = 4
_FILE_ATTRIBUTE_NORMAL = 0x80
_FILE_TYPE_UNKNOWN = 0

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


if _kernel32 is not None:
    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_SecurityAttributes),
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.GetFileType.argtypes = [wintypes.HANDLE]
    _kernel32.GetFileType.restype = wintypes.DWORD


class LockReentryError(RuntimeError):
    """This process already holds the lock. Waiting would deadlock."""


class LockError(RuntimeError):
    """The lock file could not be opened, and not because it is busy."""

    def __init__(self, winerror: int) -> None:
        super().__init__(f"exclusive lock failed: winerror={winerror}")
        self.winerror = winerror


class LockToken:
    """Releases the lock once. A second release is a no-op."""

    def __init__(self, lock: ExclusiveFileLock) -> None:
        self._lock = lock
        self._open = True

    def release(self) -> None:
        if not self._open:
            return
        self._open = False
        self._lock.release()


class ExclusiveFileLock:
    """Non-blocking exclusive file open. One holder per path."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._handle: int | None = None

    @property
    def held_by_self(self) -> bool:
        return self._handle is not None

    @property
    def handle(self) -> int | None:
        """Inheritable handle value, for a child that must outlive this process."""
        return self._handle

    def try_acquire(self) -> LockToken | None:
        """Return a token, ``None`` if another opener holds the file, or raise."""
        if self._handle is not None:
            raise LockReentryError(f"lock already held: {self.path}")
        if _kernel32 is None:
            raise LockError(0)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, err = _open_exclusive(self.path)
        if handle is None:
            if err == ERROR_SHARING_VIOLATION:
                return None
            raise LockError(err)
        self._handle = handle
        _write_note(self.path)
        return LockToken(self)

    def adopt(self, handle: int) -> bool:
        """Hold an inherited handle. Does not open the file again."""
        if self._handle is not None:
            raise LockReentryError(f"lock already held: {self.path}")
        if _kernel32 is None:
            return False
        if not _handle_alive(handle):
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is None or _kernel32 is None:
            self._handle = None
            return
        handle = self._handle
        self._handle = None
        _kernel32.CloseHandle(wintypes.HANDLE(handle))
        note = _note_path(self.path)
        try:
            note.unlink(missing_ok=True)
        except OSError:
            return


def pipeline_lock_path(repo: Path) -> Path:
    return Path(repo) / "temp" / "recovery" / "pipeline.lock"


def coordinator_lock_path(repo: Path) -> Path:
    return Path(repo) / "temp" / "recovery" / "coordinator.lock"


def _note_path(lock_path: Path) -> Path:
    return lock_path.with_name(lock_path.name + ".note.json")


def _write_note(lock_path: Path) -> None:
    """Best-effort diagnostic. Acquisition never reads this file."""
    payload = {
        "pid": os.getpid(),
        "acquired_at": datetime.now().replace(microsecond=0).isoformat(sep=" "),
    }
    try:
        _note_path(lock_path).write_text(
            json.dumps(payload), encoding="utf-8"
        )
    except OSError:
        return


def _invalid(handle: int | None) -> bool:
    if handle is None or handle == 0:
        return True
    return int(handle) in (-1, 0xFFFFFFFF, _INVALID)


def _open_exclusive(path: Path) -> tuple[int | None, int]:
    assert _kernel32 is not None
    security = _SecurityAttributes()
    security.nLength = ctypes.sizeof(_SecurityAttributes)
    security.lpSecurityDescriptor = None
    security.bInheritHandle = 1
    ctypes.set_last_error(0)
    raw = _kernel32.CreateFileW(
        str(path),
        _GENERIC_READ | _GENERIC_WRITE,
        0,
        ctypes.byref(security),
        _OPEN_ALWAYS,
        _FILE_ATTRIBUTE_NORMAL,
        None,
    )
    err = ctypes.get_last_error()
    value = _as_int(raw)
    if _invalid(value):
        return None, err
    return value, 0


def _as_int(raw: int | None) -> int | None:
    if raw is None:
        return None
    return int(raw)


def _handle_alive(handle: int) -> bool:
    assert _kernel32 is not None
    ctypes.set_last_error(0)
    kind = int(_kernel32.GetFileType(wintypes.HANDLE(handle)))
    err = ctypes.get_last_error()
    if kind == _FILE_TYPE_UNKNOWN and err != 0:
        return False
    return True
