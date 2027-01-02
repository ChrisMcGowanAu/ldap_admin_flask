"""Optional Microsoft 365 provisioning CSVs for newly created LDAP accounts."""

from __future__ import annotations

import codecs
import csv
import io
import os

import config
from export_common import ExportError as TeamsExportError
from export_common import account_address, csv_bytes, is_staff, private_directory, private_file
from export_config import ExportConfigError, teams_export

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


def _append_pair(dir_fd, group, user_row, password_row):
    part = 1
    while True:
        suffix = "" if part == 1 else f"_part{part}"
        users_name = f"teams_users_{group}{suffix}.csv"
        passwords_name = f"teams_passwords_{group}{suffix}.csv"
        with (
            private_file(dir_fd, users_name) as users,
            private_file(dir_fd, passwords_name) as passwords,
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
                csv_bytes(USER_HEADER, user_row, new_file=offsets[0] == 0, bom=True),
                csv_bytes(PASSWORD_HEADER, password_row, new_file=offsets[1] == 0, bom=True),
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

    Disabled unless configured for Microsoft 365. Call only after LDAP add succeeds,
    never in TEST MODE. No Microsoft services are contacted.
    """
    settings = teams_export(config)
    if settings is None:
        return
    staff = is_staff(config, class_key, gid_number)
    try:
        upn = account_address(username, settings.domains, staff)
    except ExportConfigError as exc:
        raise TeamsExportError(str(exc)) from None
    if not display_name.strip() or not password:
        raise TeamsExportError("Missing or invalid required Teams account information")
    group = "staff" if staff else f"class{int(gid_number)}"
    state = settings.state or " "
    country = settings.country or " "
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
    with private_directory(settings.directory) as dir_fd:
        _append_pair(dir_fd, group, user_row, (upn, password))
