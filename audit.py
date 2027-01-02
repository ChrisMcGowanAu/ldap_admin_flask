"""Account spreadsheet export (historically called the new-user audit CSV)."""

from __future__ import annotations

import os
from typing import Any

import config
from export_common import (
    account_address,
    append_bytes,
    csv_bytes,
    is_staff,
    private_directory,
    private_file,
)
from export_config import accounts_export
from ldap_core import logger

HEADER = (
    "Timestamp",
    "Admin",
    "Class",
    "First",
    "Last",
    "Username",
    "Password",
    "Email",
    "FullName",
)


def audit_log_new_user(row: dict[str, Any]) -> None:
    """Append a successful creation to the existing staff/class CSV format."""
    settings = accounts_export(config)
    if settings is None:
        return

    gid = int(row["gidNumber"])
    class_key = row.get("class_key", "")
    staff = is_staff(config, class_key, gid)
    name = "ldap_new_users_staff.csv" if staff else f"ldap_new_users_students_{gid}.csv"
    uid = row.get("uid", "")
    given = row.get("givenName", "")
    family = row.get("sn", "")
    email = account_address(uid, settings.domains, staff)
    values = (
        row.get("timestamp", ""),
        row.get("admin_user", ""),
        class_key,
        given,
        family,
        uid,
        row.get("password", ""),
        email,
        f"{given} {family}".strip(),
    )
    with private_directory(settings.directory, legacy=settings.legacy_path) as dir_fd:
        with private_file(dir_fd, name, legacy=settings.legacy_path) as file:
            empty = file.seek(0, os.SEEK_END) == 0
            append_bytes(file, csv_bytes(HEADER, values, new_file=empty))
    logger.info("Account spreadsheet record written for uid=%s", uid)
