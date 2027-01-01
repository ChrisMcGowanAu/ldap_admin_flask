"""Optional Microsoft 365 provisioning CSVs for newly created LDAP accounts."""

from __future__ import annotations

import codecs
import csv
import fcntl
import io
import os
import stat
from contextlib import contextmanager

import config

USER_HEADER = (
    "Username",
    "First name",
    "Last name",
    "Display name",
    "Job title",
    "Department",
    "Office number",
    "Office phone",
    "Mobile phone",
    "Fax",
    "Alternate email address",
    "Address",
    "City",
    "State or province",
    "ZIP or postal code",
    "Country or region",
)
PASSWORD_HEADER = ("upn", "newpassword")
MAX_USERS = 249


class TeamsExportError(Exception):
    """An export problem with a message that does not contain credentials."""


@contextmanager
def _private_directory(path):
    # Do not follow a symlink or write personal information into a shared directory.
    os.makedirs(path, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise TeamsExportError("TEAMS_EXPORT_DIR must be service-owned with mode 700")
        # Serialize append/rollover across Gunicorn workers.
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _private_file(dir_fd, name):
    fd = os.open(
        name,
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
        dir_fd=dir_fd,
    )
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise TeamsExportError("Existing Teams CSV must be service-owned with mode 600")
        with os.fdopen(fd, "r+b", closefd=False) as file:
            yield file
    finally:
        os.close(fd)


def _existing_rows(file, header):
    data = file.read()
    if not data:
        return []
    if not data.startswith(codecs.BOM_UTF8) or not data.endswith(b"\r\n"):
        raise TeamsExportError("Existing Teams CSV has an unexpected encoding or line ending")
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))
    if not rows or tuple(rows[0]) != header or any(len(r) != len(header) for r in rows[1:]):
        raise TeamsExportError("Existing Teams CSV has an unexpected header or row shape")
    return rows[1:]


def _record_bytes(header, row, *, new_file):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    if new_file:
        writer.writerow(header)
    writer.writerow(row)
    return output.getvalue().encode("utf-8-sig" if new_file else "utf-8")


def _append_pair(dir_fd, group, user_row, password_row):
    part = 1
    while True:
        suffix = "" if part == 1 else f"_part{part}"
        users_name = f"teams_users_{group}{suffix}.csv"
        passwords_name = f"teams_passwords_{group}{suffix}.csv"
        with (
            _private_file(dir_fd, users_name) as users,
            _private_file(dir_fd, passwords_name) as passwords,
        ):
            user_rows = _existing_rows(users, USER_HEADER)
            password_rows = _existing_rows(passwords, PASSWORD_HEADER)
            if [r[0] for r in user_rows] != [r[0] for r in password_rows]:
                raise TeamsExportError(
                    "Teams CSV pair is inconsistent; check and archive both files"
                )
            if any(r[0].casefold() == user_row[0].casefold() for r in user_rows):
                raise TeamsExportError("Username is already in the pending Teams CSV pair")
            if len(user_rows) >= MAX_USERS:
                part += 1
                continue

            # Open and validate *both* files before appending. Roll back both
            # appends on a write failure where possible.
            files = (users, passwords)
            offsets = tuple(file.seek(0, os.SEEK_END) for file in files)
            payloads = (
                _record_bytes(USER_HEADER, user_row, new_file=offsets[0] == 0),
                _record_bytes(PASSWORD_HEADER, password_row, new_file=offsets[1] == 0),
            )
            try:
                for file, payload in zip(files, payloads, strict=True):
                    file.write(payload)
                    file.flush()
                    os.fsync(file.fileno())
            except OSError:
                for file, offset in zip(files, offsets, strict=True):
                    # If rollback itself fails the caller reports failure, and
                    # the next append checks the pair for inconsistent rows.
                    file.seek(offset)
                    file.truncate()
                    file.flush()
                raise
            return


def append_teams_exports(
    *,
    username: str,
    given_name: str,
    family_name: str,
    display_name: str,
    password: str,
    class_key: str,
    gid_number: int,
) -> None:
    """Append one real creation to per-staff/class Microsoft 365 CSV pairs.

    Disabled unless TEAMS_EXPORT_DIR is set. Call only after LDAP add succeeds,
    never in TEST MODE. No Microsoft services are contacted.
    """
    directory = getattr(config, "TEAMS_EXPORT_DIR", None)
    if not directory:
        return

    staff = class_key == "Staff"
    domain_setting = "TEAMS_STAFF_DOMAIN" if staff else "TEAMS_STUDENT_DOMAIN"
    domain = getattr(config, domain_setting, None)
    if (
        not isinstance(domain, str)
        or not domain
        or "@" in domain
        or any(char.isspace() for char in domain)
    ):
        raise TeamsExportError(f"Configure {domain_setting} before exporting users")

    if not username or "@" in username or not display_name.strip() or not password:
        raise TeamsExportError("Missing or invalid required Teams account information")

    upn = f"{username}@{domain}"
    group = "staff" if staff else f"class{int(gid_number)}"
    state = getattr(config, "TEAMS_STATE_OR_PROVINCE", "") or " "
    country = getattr(config, "TEAMS_COUNTRY_OR_REGION", "") or " "
    # The supplied Microsoft template requires all 16 headings in order.
    # Use a literal single space for every unused optional cell.
    user_row = (
        upn,
        given_name or " ",
        family_name or " ",
        display_name,
        *(" ",) * 9,
        state,
        " ",
        country,
    )
    with _private_directory(directory) as dir_fd:
        _append_pair(dir_fd, group, user_row, (upn, password))
