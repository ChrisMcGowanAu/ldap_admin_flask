"""Shared email-address policy (compatible with existing callers)."""

import config
from export_common import account_address, is_staff
from export_config import Domains, common_email_domains


def compute_email_for_uid(
    uid: str, class_key: str | None = None, gid_number: int | None = None
) -> str:
    """Return the configured common email address for this account."""
    uid = (uid or "").strip()
    if not uid:
        return ""
    domains = common_email_domains(config, Domains("example.org", "students.example.org"))
    return account_address(uid, domains, is_staff(config, class_key, gid_number))
