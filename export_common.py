"""Shared identity, CSV and private filesystem helpers for account exports."""

from __future__ import annotations

import csv
import fcntl
import io
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from export_config import Domains, ExportConfigError


class ExportError(Exception):
    """An export failure whose message is safe for the administrator log."""


def is_staff(cfg, class_key: str | None = None, gid_number: int | str | None = None) -> bool:
    # The resolved primary GID is authoritative. Callers without a GID may
    # still classify a user using the form's Staff option.
    if gid_number is not None:
        try:
            return int(gid_number) == int(cfg.STAFF_GID_NUMBER)
        except (TypeError, ValueError):
            raise ExportError("Invalid primary GID for export") from None
    return (class_key or "").strip().casefold() == "staff"


def account_address(username: str, domains: Domains, staff: bool) -> str:
    domain = domains.for_staff(staff)
    if (
        not isinstance(domain, str)
        or not domain
        or "@" in domain
        or any(char.isspace() for char in domain)
    ):
        raise ExportConfigError("Configure a valid staff/student domain for this export")
    if not username or "@" in username or any(char.isspace() for char in username):
        raise ExportError("Invalid account username for export")
    return f"{username}@{domain}"


def safe_error(exc: Exception) -> str:
    if isinstance(exc, (ExportError, ExportConfigError)):
        return str(exc)
    if isinstance(exc, OSError):
        return f"{type(exc).__name__} (errno {exc.errno})"
    return type(exc).__name__


def _mkdir_private(path: Path) -> None:
    # Create missing ancestors privately rather than using mkdir(parents=True),
    # which creates intermediate directories with its default mode.
    try:
        path.mkdir(mode=0o700)
    except FileNotFoundError:
        _mkdir_private(path.parent)
        path.mkdir(mode=0o700, exist_ok=True)
    except FileExistsError:
        # The subsequent non-following open verifies the final directory.
        if not path.is_dir():
            raise


@contextmanager
def private_directory(path: Path, *, legacy: bool = False):
    """Serialize output writes across workers, without following a leaf symlink.

    Older audit/Zimbra configurations can use an existing searchable directory
    (e.g. 750). It must still be service-owned and not group/world-writable.
    Never chmod an existing directory: it may contain unrelated data.
    """
    path = Path(path)
    _mkdir_private(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        mode = stat.S_IMODE(info.st_mode)
        if info.st_uid != os.geteuid():
            raise ExportError("Export directory must be owned by the service account")
        if (legacy and (mode & 0o022 or mode & 0o700 != 0o700)) or (not legacy and mode != 0o700):
            raise ExportError("Export directory must be private (mode 700 recommended)")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def private_file(dir_fd, name: str, *, executable: bool = False, legacy: bool = False):
    """Open a single service-owned regular file with owner-only permissions."""
    mode = 0o700 if executable else 0o600
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        fd = os.open(name, flags | os.O_CREAT | os.O_EXCL, mode, dir_fd=dir_fd)
        created = True
    except FileExistsError:
        fd = os.open(name, flags, dir_fd=dir_fd)
        created = False
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
            raise ExportError("Export must be a service-owned regular file, not a link")
        if stat.S_IMODE(info.st_mode) != mode:
            if created or legacy:
                # Old CSV/script writers allowed broader permissions. Tighten
                # only service-owned, single-link output files, not directories.
                os.fchmod(fd, mode)
            else:
                raise ExportError(f"Existing export requires mode {mode:o}")
        with os.fdopen(fd, "r+b", closefd=False) as file:
            yield file
    finally:
        os.close(fd)


def csv_bytes(header, row, *, new_file: bool, bom: bool = False) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    if new_file:
        writer.writerow(header)
    writer.writerow(row)
    return output.getvalue().encode("utf-8-sig" if new_file and bom else "utf-8")


def append_bytes(file, payload: bytes) -> None:
    """Append and flush one record; callers hold the directory lock."""
    offset = file.seek(0, os.SEEK_END)
    try:
        file.write(payload)
        file.flush()
        os.fsync(file.fileno())
    except OSError:
        file.seek(offset)
        file.truncate()
        file.flush()
        raise
