"""Dependency-free validation of trusted local LDAP Admin configuration."""

from __future__ import annotations

import contextlib
import io
import os
import re
import stat
import string
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from urllib.parse import urlsplit

from export_config import ExportConfigError, accounts_export, teams_export, zimbra_export


class ConfigFileError(Exception):
    """Safe diagnostic: never include configuration source or secrets."""


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # PASS, WARN or FAIL
    detail: str = ""


def load_config(path: Path, *, fix_permissions: bool = False):
    """Load an owner-only, trusted Python config without compiling bytecode.

    A Python configuration is executable code. Only inspect a file deliberately
    supplied by its trusted local owner. Do not print exception source or values.
    """
    if os.name != "posix":
        raise ConfigFileError(
            "Use Linux/WSL or an SSH terminal on the server to verify owner permissions."
        )
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        fd = os.open(path, flags)
    except OSError:
        raise ConfigFileError(
            "Configuration must exist as a readable, regular, non-symlink file."
        ) from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
            raise ConfigFileError(
                "Configuration must be a regular file owned by the current service user (not a link)."
            )
        if stat.S_IMODE(info.st_mode) != 0o600:
            if not fix_permissions:
                raise ConfigFileError(
                    "Configuration permissions must be 600. Run chmod 600 on the file as its owner."
                )
            try:
                os.fchmod(fd, 0o600)
            except OSError:
                raise ConfigFileError(
                    "Could not protect the configuration with mode 600."
                ) from None
        with os.fdopen(fd, "rb", closefd=False) as stream:
            content = stream.read()
    finally:
        os.close(fd)
    return evaluate_config(content, path)


def evaluate_config(source: str | bytes, path: Path):
    """Evaluate trusted settings, suppressing incidental output and tracebacks."""
    namespace = {"__name__": "config", "__file__": str(path)}
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(source, str(path), "exec"), namespace)
    except SyntaxError as exc:
        raise ConfigFileError(f"Configuration syntax is invalid (line {exc.lineno}).") from None
    except (Exception, SystemExit):
        raise ConfigFileError(
            "Configuration could not be evaluated. Check its Python expressions/imports."
        ) from None
    return SimpleNamespace(**namespace)


def nonempty(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def integer(value, lo: int, hi: int) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return False
    try:
        number = int(value)
    except ValueError:
        return False
    return lo <= number <= hi


def ldap_uri(value) -> tuple[str, bool] | None:
    """A basic URI check before ldap3 has been installed."""
    if not nonempty(value) or any(c.isspace() for c in value):
        return None
    explicit = "://" in value
    uri = value if explicit else "ldap://" + value
    try:
        parsed = urlsplit(uri)
        if (
            parsed.scheme not in {"ldap", "ldaps"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.port == 0
        ):
            return None
    except ValueError:
        return None
    return uri, parsed.scheme == "ldaps"


def valid_dn(value) -> bool:
    # This is a preliminary shape check, not a full LDAP DN parser.
    return nonempty(value) and "=" in value and not any(c in value for c in "\r\n\0")


def valid_dn_template(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        fields = {field for _, field, _, _ in string.Formatter().parse(value) if field is not None}
        return (
            bool(fields & {"uid", "cn"})
            and fields <= {"uid", "cn", "base_dn"}
            and valid_dn(
                value.format(uid="exampleuser", cn="Example User", base_dn="dc=example,dc=org")
            )
        )
    except (ValueError, KeyError, IndexError, AttributeError):
        return False


def valid_domain(value) -> bool:
    if not nonempty(value) or len(value) > 253:
        return False
    return all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
        for label in value.split(".")
    )


def posix_path(value) -> bool:
    return isinstance(value, (str, PurePosixPath, Path)) and PurePosixPath(value).is_absolute()


def directory_check(path: Path, *, legacy: bool, name: str) -> Check:
    """Read-only readiness check, never create/chmod a destination."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return Check(
            name,
            "WARN",
            "Directory does not exist; create it privately as the service user before LIVE use.",
        )
    except OSError:
        return Check(name, "FAIL", "Cannot inspect export directory.")
    mode = stat.S_IMODE(info.st_mode)
    private = mode & 0o700 == 0o700 and mode & 0o022 == 0 if legacy else mode == 0o700
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or not private:
        return Check(
            name,
            "FAIL",
            "Directory must be service-owned with private permissions (700 for new paths).",
        )
    return Check(name, "PASS")


def file_check(path: Path, *, legacy: bool, mode: int, name: str) -> Check | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        return Check(name, "FAIL", "Cannot inspect existing export file.")
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
        return Check(
            name, "FAIL", "Existing export must be a service-owned regular file, not a link."
        )
    if stat.S_IMODE(info.st_mode) != mode:
        return Check(name, "WARN" if legacy else "FAIL", f"Existing export requires mode {mode:o}.")
    return Check(name, "PASS")


def validate_config(cfg) -> list[Check]:
    """Static checks for both current and historical configuration names."""
    checks = []

    def add(name, passed, detail):
        checks.append(Check(name, "PASS" if passed else "FAIL", "" if passed else detail))

    secret = getattr(cfg, "FLASK_SECRET_KEY", None)
    valid_secret = nonempty(secret) and secret.strip().lower() not in {
        "change-me",
        "changeme",
        "secret",
        "change-me-generate-a-random-secret",
    }
    add("Flask secret", valid_secret, "Set a unique, randomly generated Flask secret.")
    if valid_secret and len(secret) < 32:
        checks.append(
            Check(
                "Flask secret length",
                "WARN",
                "Use a randomly generated secret of at least 32 characters.",
            )
        )

    uri = ldap_uri(getattr(cfg, "LDAP_SERVER_URI", None))
    add("LDAP URI", uri is not None, "Use ldap:// or ldaps:// with a valid host and optional port.")
    if uri and not uri[1]:
        checks.append(
            Check(
                "LDAP transport",
                "WARN",
                "Plain LDAP is unencrypted; use LDAPS on untrusted networks.",
            )
        )
    for name in ("LDAP_BIND_DN", "LDAP_USER_BASE_DN", "LDAP_GROUP_BASE_DN"):
        add(name, valid_dn(getattr(cfg, name, None)), "Set a valid non-empty distinguished name.")
    bind_password = getattr(cfg, "LDAP_BIND_PASSWORD", None)
    add(
        "LDAP bind password",
        nonempty(bind_password) and bind_password != "change-me",
        "Set the actual bind password.",
    )
    add(
        "User DN template",
        valid_dn_template(getattr(cfg, "LDAP_USER_DN_TEMPLATE", None)),
        "Use a template containing {cn} or {uid}; {base_dn} is recommended.",
    )
    template = getattr(cfg, "LDAP_USER_DN_TEMPLATE", None)
    if valid_dn_template(template) and "{base_dn}" not in template:
        checks.append(
            Check(
                "User DN template base",
                "WARN",
                "Fixed DN suffix; verify it matches the configured users base.",
            )
        )
    add(
        "Login shell",
        posix_path(getattr(cfg, "DEFAULT_LOGIN_SHELL", None)),
        "Set an absolute Unix login shell path.",
    )

    allow = getattr(cfg, "ADMIN_UID_ALLOWLIST", [])
    good_allow = isinstance(allow, (list, tuple, set)) and all(
        nonempty(uid) and "," not in uid and not any(c.isspace() for c in uid) for uid in allow
    )
    add("Administrator allowlist", good_allow, "Use a list of individual non-empty usernames.")
    if good_allow and not allow:
        checks.append(
            Check(
                "Administrator access",
                "WARN",
                "Empty allowlist permits any authenticated LDAP user to administer the tool.",
            )
        )

    mode = getattr(cfg, "TEST_MODE", None)
    add("TEST_MODE", isinstance(mode, bool), "Set TEST_MODE to True or False.")
    if mode is False:
        checks.append(Check("TEST_MODE safety", "WARN", "New sessions default to LIVE MODE."))

    staff = getattr(cfg, "STAFF_GID_NUMBER", None)
    add("Staff GID", integer(staff, 1, 4294967294), "Set a positive Unix group ID.")
    add(
        "Staff group name",
        nonempty(getattr(cfg, "STAFF_GROUP_CN", "staff")),
        "Set the existing staff group name.",
    )
    add(
        "UID base",
        type(getattr(cfg, "UID_BASE_NUMBER", None)) is int
        and integer(cfg.UID_BASE_NUMBER, 1, 4294967294),
        "Set a positive starting UID.",
    )
    classes = getattr(cfg, "CLASS_OPTIONS", None)
    good_classes = isinstance(classes, dict)
    gids = set()
    if good_classes:
        for key, item in classes.items():
            if (
                not nonempty(key)
                or key.casefold() == "staff"
                or not isinstance(item, dict)
                or not integer(item.get("gidNumber"), 1, 4294967294)
            ):
                good_classes = False
                break
            gid = int(item["gidNumber"])
            if gid in gids or (integer(staff, 1, 4294967294) and gid == int(staff)):
                good_classes = False
                break
            gids.add(gid)
    add(
        "Class/GID mapping",
        good_classes,
        "Use unique valid class GIDs distinct from the staff GID.",
    )
    default = getattr(cfg, "DEFAULT_CLASS_OPTION", None)
    add(
        "Default class",
        isinstance(default, str) and (default == "Staff" or (good_classes and default in classes)),
        "Select Staff or an existing class option.",
    )

    style = getattr(cfg, "HOME_STYLE", "classic_unix")
    add(
        "Home directory style",
        style in ("classic_unix", "graduation_year_group"),
        "Use classic_unix or graduation_year_group.",
    )
    if style == "classic_unix":
        add(
            "Unix home path",
            posix_path(getattr(cfg, "CLASSIC_UNIX_HOME_BASE", "/home")),
            "Use an absolute Unix path.",
        )
    elif style == "graduation_year_group":
        for key in ("GRAD_YEAR_STAFF_HOME_BASE", "GRAD_YEAR_CLASSES_HOME_BASE"):
            add(
                key,
                posix_path(
                    getattr(
                        cfg,
                        key,
                        (
                            "/lorienNet/staff"
                            if key == "GRAD_YEAR_STAFF_HOME_BASE"
                            else "/lorienNet/classes"
                        ),
                    )
                ),
                "Use an absolute Unix path.",
            )
        template = getattr(cfg, "GRAD_YEAR_CLASS_DIR_TEMPLATE", "class{gidNumber}")
        try:
            rendered = template.format(gidNumber=2032)
            valid = (
                "{gidNumber}" in template
                and rendered not in ("", ".", "..")
                and "/" not in rendered
                and "\\" not in rendered
            )
        except (AttributeError, KeyError, ValueError, IndexError):
            valid = False
        add(
            "Class directory template", valid, "Use a single directory name containing {gidNumber}."
        )
    add(
        "Create home directories",
        isinstance(getattr(cfg, "CREATE_HOME_DIR", False), bool),
        "Use True or False.",
    )

    if getattr(cfg, "CREATE_HOME_DIR", False):
        home_mode = getattr(cfg, "HOME_DIR_MODE", 0o700)
        add(
            "Home directory permissions",
            type(home_mode) is int and 0 <= home_mode <= 0o777 and home_mode & 0o700 == 0o700,
            "Set a Unix mode giving the home owner full access.",
        )
        if type(home_mode) is int and home_mode & 0o077:
            checks.append(
                Check(
                    "Home directory privacy",
                    "WARN",
                    "Configured home mode allows group or other access.",
                )
            )

    log = getattr(cfg, "LOG_FILE", None)
    if not posix_path(log):
        checks.append(
            Check(
                "Log file",
                "WARN",
                "Set an absolute log path, or review the service's stream logging.",
            )
        )
    elif not Path(log).exists() and not os.access(Path(log).parent, os.W_OK):
        checks.append(
            Check(
                "Log file",
                "WARN",
                "Log parent is not writable; the application will use its stream handler.",
            )
        )
    add(
        "Student password style",
        str(getattr(cfg, "KID_PASSWORD_STYLE", "passphrase")).strip().lower()
        in {"passphrase", "legacy"},
        "Use passphrase or legacy.",
    )
    try:
        word_count = sum(
            bool(line.strip())
            for line in (Path(__file__).resolve().parent / "wordlists" / "kid_words.txt")
            .read_text(encoding="utf-8")
            .splitlines()
        )
    except (OSError, UnicodeError):
        word_count = 0
    add("Student wordlist", word_count >= 512, "Restore the application wordlist.")
    add(
        "Passphrase words",
        integer(getattr(cfg, "KID_PASSWORD_WORDS", 3), 3, word_count),
        "Choose 3 or more words up to the available wordlist size.",
    )
    add(
        "Passphrase digits",
        integer(getattr(cfg, "KID_PASSWORD_DIGITS", 3), 1, 100),
        "Choose a positive, practical number of digits.",
    )

    for name, resolve in (
        ("Accounts", accounts_export),
        ("Zimbra", zimbra_export),
        ("Teams", teams_export),
    ):
        try:
            settings = resolve(cfg)
        except (ExportConfigError, TypeError, ValueError):
            checks.append(
                Check(
                    name + " export", "FAIL", "Check this export's enable flag, paths and settings."
                )
            )
            continue
        if settings is None:
            checks.append(Check(name + " export", "PASS", "Disabled."))
            continue
        add(
            name + " domains",
            valid_domain(settings.domains.staff) and valid_domain(settings.domains.student),
            "Set valid staff and student domains.",
        )
        if any(
            isinstance(domain, str)
            and any(
                domain.casefold() == sample or domain.casefold().endswith("." + sample)
                for sample in ("example.org", "example.net", "example.com")
            )
            for domain in (settings.domains.staff, settings.domains.student)
        ):
            checks.append(
                Check(
                    name + " domain examples",
                    "WARN",
                    "Review example email/UPN domains before LIVE use.",
                )
            )
        if os.name != "posix":
            checks.append(
                Check(
                    name + " permissions",
                    "WARN",
                    "Check Unix file permissions on the target server.",
                )
            )
            continue
        if name == "Zimbra":
            for cohort, path, legacy in (
                ("staff", settings.staff_script, settings.legacy_staff_path),
                ("student", settings.student_script, settings.legacy_student_path),
            ):
                checks.append(
                    directory_check(path.parent, legacy=legacy, name=f"Zimbra {cohort} directory")
                )
                result = file_check(path, legacy=legacy, mode=0o700, name=f"Zimbra {cohort} script")
                if result:
                    checks.append(result)
        else:
            legacy = settings.legacy_path if name == "Accounts" else False
            checks.append(
                directory_check(settings.directory, legacy=legacy, name=name + " export directory")
            )
            # Inspect only our output names, not unrelated files in a legacy directory.
            pattern = "ldap_new_users_*.csv" if name == "Accounts" else "teams_*.csv"
            if settings.directory.is_dir() and not settings.directory.is_symlink():
                try:
                    for path in settings.directory.glob(pattern):
                        result = file_check(
                            path, legacy=legacy, mode=0o600, name=name + " existing CSV"
                        )
                        if result and result.status != "PASS":
                            checks.append(result)
                except OSError:
                    checks.append(
                        Check(
                            name + " existing CSVs",
                            "WARN",
                            "Could not inspect all existing CSV files.",
                        )
                    )
    return checks
