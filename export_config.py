"""Resolve account-export settings in one place, including pre-v0.9.1 configs.

This module deliberately does not import config or LDAP/Flask so it can also
be used by a future configuration checker or setup wizard.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_EXPORT_BASE_DIR = Path("/var/lib/ldap_admin_flask/exports")


class ExportConfigError(ValueError):
    """A configuration problem whose message never includes secret values."""


@dataclass(frozen=True)
class Domains:
    staff: str | None
    student: str | None

    def for_staff(self, staff: bool) -> str | None:
        return self.staff if staff else self.student


@dataclass(frozen=True)
class AccountsExport:
    directory: Path
    domains: Domains
    legacy_path: bool


@dataclass(frozen=True)
class ZimbraExport:
    staff_script: Path
    student_script: Path
    domains: Domains
    legacy_staff_path: bool
    legacy_student_path: bool

    def script_for(self, staff: bool) -> tuple[Path, bool]:
        if staff:
            return self.staff_script, self.legacy_staff_path
        return self.student_script, self.legacy_student_path


@dataclass(frozen=True)
class TeamsExport:
    directory: Path
    domains: Domains
    state: str
    country: str


def _flag(cfg: Any, name: str, default: bool) -> bool:
    value = getattr(cfg, name, default)
    if not isinstance(value, bool):
        raise ExportConfigError(f"{name} must be True or False")
    return value


def _path(cfg: Any, name: str, default=None, *, legacy: bool = False) -> Path:
    value = getattr(cfg, name, default)
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ExportConfigError(f"{name} must be a non-empty path")
    path = Path(value)
    if not path.is_absolute():
        if legacy:
            return Path.cwd() / path
        raise ExportConfigError(f"{name} must be an absolute path")
    return path


def _base(cfg: Any) -> Path:
    return _path(cfg, "EXPORT_BASE_DIR", DEFAULT_EXPORT_BASE_DIR)


def common_email_domains(cfg: Any, defaults: Domains = Domains(None, None)) -> Domains:
    """New common domains first; older Zimbra domains remain valid aliases."""
    base = getattr(cfg, "EMAIL_BASE_DOMAIN", None)
    staff_default = (
        base if base is not None else getattr(cfg, "ZIMBRA_STAFF_DOMAIN", defaults.staff)
    )
    student_default = (
        f"students.{base}"
        if base is not None
        else getattr(cfg, "ZIMBRA_STUDENT_DOMAIN", defaults.student)
    )
    return Domains(
        getattr(cfg, "STAFF_EMAIL_DOMAIN", staff_default),
        getattr(cfg, "STUDENT_EMAIL_DOMAIN", student_default),
    )


def _service_domains(cfg: Any, service: str, defaults: Domains) -> Domains:
    return Domains(
        getattr(
            cfg,
            f"EXPORT_{service}_STAFF_DOMAIN",
            getattr(cfg, f"{service}_STAFF_DOMAIN", defaults.staff),
        ),
        getattr(
            cfg,
            f"EXPORT_{service}_STUDENT_DOMAIN",
            getattr(cfg, f"{service}_STUDENT_DOMAIN", defaults.student),
        ),
    )


def accounts_export(cfg: Any) -> AccountsExport | None:
    # Account CSVs were always generated before explicit export flags existed.
    if not _flag(cfg, "EXPORT_ACCOUNTS_ENABLED", True):
        return None
    if hasattr(cfg, "EXPORT_ACCOUNTS_DIR"):
        directory = _path(cfg, "EXPORT_ACCOUNTS_DIR")
        legacy = False
    elif hasattr(cfg, "NEW_USERS_AUDIT_DIR"):
        directory = _path(cfg, "NEW_USERS_AUDIT_DIR", legacy=True)
        legacy = True
    elif hasattr(cfg, "EXPORT_BASE_DIR") or hasattr(cfg, "EXPORT_ACCOUNTS_ENABLED"):
        directory = _base(cfg) / "accounts"
        legacy = False
    else:
        directory = Path("/var/log/ldap_admin")
        legacy = True
    # Preserve the historical spreadsheet email defaults for older sites.
    domains = common_email_domains(cfg, Domains("example.org", "students.example.org"))
    return AccountsExport(directory, domains, legacy)


def _zimbra_script(cfg: Any, cohort: str) -> tuple[Path, bool]:
    new_name = f"EXPORT_ZIMBRA_{cohort}_SCRIPT"
    old_name = f"ZIMBRA_{cohort}_SCRIPT"
    filename = "zimbra_students.sh" if cohort == "STUDENT" else "zimbra_staff.sh"
    if hasattr(cfg, new_name):
        return _path(cfg, new_name), False
    if hasattr(cfg, "EXPORT_ZIMBRA_DIR"):
        return _path(cfg, "EXPORT_ZIMBRA_DIR") / filename, False
    if getattr(cfg, old_name, None):
        return _path(cfg, old_name, legacy=True), True
    return _base(cfg) / "zimbra" / filename, False


def zimbra_export(cfg: Any) -> ZimbraExport | None:
    # The previous implementation required *both* scripts to enable Zimbra.
    legacy_enabled = bool(
        getattr(cfg, "ZIMBRA_STAFF_SCRIPT", None) and getattr(cfg, "ZIMBRA_STUDENT_SCRIPT", None)
    )
    if not _flag(cfg, "EXPORT_ZIMBRA_ENABLED", legacy_enabled):
        return None
    staff, legacy_staff = _zimbra_script(cfg, "STAFF")
    student, legacy_student = _zimbra_script(cfg, "STUDENT")
    domains = _service_domains(cfg, "ZIMBRA", common_email_domains(cfg))
    return ZimbraExport(staff, student, domains, legacy_staff, legacy_student)


def teams_export(cfg: Any) -> TeamsExport | None:
    legacy_enabled = bool(getattr(cfg, "TEAMS_EXPORT_DIR", None))
    if not _flag(cfg, "EXPORT_TEAMS_ENABLED", legacy_enabled):
        return None
    if hasattr(cfg, "EXPORT_TEAMS_DIR"):
        directory = _path(cfg, "EXPORT_TEAMS_DIR")
    elif legacy_enabled:
        directory = _path(cfg, "TEAMS_EXPORT_DIR", legacy=True)
    else:
        directory = _base(cfg) / "teams"

    # Legacy Teams configurations required explicit Teams domains. Only adopt
    # common domains when the administrator opts in to the new configuration.
    use_common = hasattr(cfg, "EXPORT_TEAMS_ENABLED") or any(
        hasattr(cfg, name)
        for name in ("EMAIL_BASE_DOMAIN", "STAFF_EMAIL_DOMAIN", "STUDENT_EMAIL_DOMAIN")
    )
    defaults = common_email_domains(cfg) if use_common else Domains(None, None)
    return TeamsExport(
        directory,
        _service_domains(cfg, "TEAMS", defaults),
        getattr(cfg, "SITE_STATE", getattr(cfg, "TEAMS_STATE_OR_PROVINCE", "")),
        getattr(cfg, "SITE_COUNTRY", getattr(cfg, "TEAMS_COUNTRY_OR_REGION", "")),
    )
