#!/usr/bin/env python3
"""Interactive, non-destructive configuration wizard and sanity checker."""

from __future__ import annotations

import argparse
import getpass
import os
import re
import secrets
import ssl
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from config_validation import (  # noqa: E402
    Check,
    ConfigFileError,
    evaluate_config,
    ldap_uri,
    load_config,
    nonempty,
    posix_path,
    valid_dn,
    valid_domain,
    validate_config,
)


def ask(label, default=None, *, valid=nonempty):
    while True:
        suffix = (
            f" [{default}]" if default not in (None, "") else " [optional]" if default == "" else ""
        )
        text = input(label + suffix + ": ").strip()
        value = text if text else default
        if valid(value):
            return value
        print("Please enter a valid value.")


def yes(label, default=False):
    while True:
        value = input(label + (" [Y/n]: " if default else " [y/N]: ")).strip().lower()
        if not value:
            return default
        if value in {"y", "yes", "n", "no"}:
            return value in {"y", "yes"}
        print("Please answer yes or no.")


def number(label, default, minimum, maximum):
    value = ask(
        label,
        str(default),
        valid=lambda v: isinstance(v, str)
        and v.isascii()
        and v.isdecimal()
        and len(v) <= 10
        and minimum <= int(v) <= maximum,
    )
    return int(value)


def secret_password():
    # getpass may otherwise fall back to echoed input when no terminal is
    # available. Fail closed rather than exposing a directory bind password.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        while True:
            password = getpass.getpass("LDAP bind password (hidden): ")
            if not password.strip() or password == "change-me":
                print("Please enter the actual non-empty bind password.")
                continue
            if password == getpass.getpass("Confirm bind password (hidden): "):
                return password
            print("Passwords did not match.")


def admins(value):
    return (
        isinstance(value, str)
        and all(
            name.strip() and not any(c.isspace() for c in name.strip()) for name in value.split(",")
        )
        and bool(value)
    )


def path_expr(value, kind="Path"):
    return f"{kind}({value!r})"


def replace_assignments(template: str, expressions: dict[str, str]) -> str:
    """Keep the example's explanatory comments and derived assignments."""
    for name, expression in expressions.items():
        pattern = re.compile(rf"^{re.escape(name)}\s*=.*$", re.MULTILINE)
        template, count = pattern.subn(lambda _: f"{name} = {expression}", template)
        if count != 1:
            raise ConfigFileError(f"Example template requires exactly one {name} assignment.")
    return template


def build_config():
    print("LDAP Admin Configuration Wizard")
    print("Creates a new configuration in TEST MODE; no LDAP writes or service changes.")
    print("\nOrganisation and directory")
    school = yes("Use a school-style graduation-year home layout", True)
    template = (ROOT / ("config_school.py" if school else "config_example.py")).read_text(
        encoding="utf-8"
    )
    values = {"FLASK_SECRET_KEY": repr(secrets.token_urlsafe(48)), "TEST_MODE": "True"}
    uri = ask("LDAP server URI", "ldap://localhost", valid=lambda v: ldap_uri(v) is not None)
    base = ask("LDAP base DN", valid=valid_dn)
    bind_default = f"cn=admin,{base}"
    bind_dn = ask("LDAP bind DN", bind_default, valid=valid_dn)
    bind_password = secret_password()
    user_default = f"ou=people,{base}"
    group_default = f"ou=groups,{base}"
    user_dn = ask("LDAP users base DN", user_default, valid=valid_dn)
    group_dn = ask("LDAP groups base DN", group_default, valid=valid_dn)
    uid_dn = yes("Use uid rather than cn for new user DNs", False)
    allow = ask("Administrator usernames (comma separated)", valid=admins)
    values.update(
        LDAP_SERVER_URI=repr(uri),
        LDAP_BASE_DN=repr(base),
        LDAP_BIND_PASSWORD=repr(bind_password),
        LDAP_USER_DN_TEMPLATE=repr("uid={uid},{base_dn}" if uid_dn else "cn={cn},{base_dn}"),
        ADMIN_UID_ALLOWLIST=repr([item.strip() for item in allow.split(",")]),
    )
    for key, value, default in (
        ("LDAP_BIND_DN", bind_dn, bind_default),
        ("LDAP_USER_BASE_DN", user_dn, user_default),
        ("LDAP_GROUP_BASE_DN", group_dn, group_default),
    ):
        if value != default:
            values[key] = repr(value)

    print("\nUsers, groups and home directories")
    staff_gid = number("Staff group GID", 500, 1, 4294967294)
    values.update(
        STAFF_GID_NUMBER=repr(staff_gid),
        STAFF_GROUP_CN=repr(ask("Staff group name", "staff")),
        UID_BASE_NUMBER=repr(number("Starting Unix UID", 20000, 1, 4294967294)),
        DEFAULT_LOGIN_SHELL=repr(ask("Default login shell", "/bin/bash", valid=posix_path)),
        LOG_FILE=repr(
            ask("Application log file", "/var/log/ldap_admin_tool.log", valid=posix_path)
        ),
        CREATE_HOME_DIR=repr(yes("Create home directories automatically", True)),
    )
    if school:
        home = ask("School network home base", "/schoolNet", valid=posix_path)
        values["HOME_BASE_DIR"] = path_expr(home, "PurePosixPath")
    else:
        values["CLASSIC_UNIX_HOME_BASE"] = repr(ask("Unix home base", "/home", valid=posix_path))
    if yes("Configure graduation-year class groups", school):
        minimum = number("Lowest class/year level", 7, 1, 20)
        maximum = number("Highest class/year level", max(12, minimum), minimum, 20)
        month = number("Academic year start month (1-12)", 1, 1, 12)
        options = {"Staff", *(f"Class {i}" for i in range(minimum, maximum + 1))}
        default = ask("Default class", f"Class {maximum}", valid=lambda v: v in options)
        values.update(
            MIN_CLASS=repr(minimum),
            MAX_CLASS=repr(maximum),
            ACADEMIC_YEAR_START_MONTH=repr(month),
            DEFAULT_CLASS_OPTION=repr(default),
        )
    else:
        values["CLASS_OPTIONS"] = "{}"
        values["DEFAULT_CLASS_OPTION"] = repr("Staff")

    print("\nPassword policy")
    # Keep the recommended passphrase scheme; advanced legacy style remains in config.py.
    values["KID_PASSWORD_WORDS"] = repr(number("Words in student passphrase", 3, 3, 10))
    values["KID_PASSWORD_DIGITS"] = repr(number("Trailing digits", 3, 1, 10))

    print("\nProvisioning exports")
    enabled = {
        "ACCOUNTS": yes("Generate account spreadsheet CSVs", True),
        "ZIMBRA": yes("Generate Zimbra provisioning scripts", False),
        "TEAMS": yes("Generate Microsoft 365 / Teams CSV pairs", False),
    }
    for name, flag in enabled.items():
        values[f"EXPORT_{name}_ENABLED"] = repr(flag)
    if any(enabled.values()):
        base_dir = ask(
            "Private export base directory", "/var/lib/ldap_admin_flask/exports", valid=posix_path
        )
        values["EXPORT_BASE_DIR"] = path_expr(base_dir)
        common_domain = ask("Base email domain (without @)", valid=valid_domain)
        staff_domain = ask("Staff email domain", common_domain, valid=valid_domain)
        student_domain = ask(
            "Student email domain", f"students.{common_domain}", valid=valid_domain
        )
        values["EMAIL_BASE_DOMAIN"] = repr(common_domain)
        if staff_domain != common_domain:
            values["STAFF_EMAIL_DOMAIN"] = repr(staff_domain)
        if student_domain != f"students.{common_domain}":
            values["STUDENT_EMAIL_DOMAIN"] = repr(student_domain)
        for name, flag in enabled.items():
            if not flag:
                continue
            derived_dir = str(Path(base_dir) / name.lower())
            directory = ask(f"{name.title()} output directory", derived_dir, valid=posix_path)
            if directory != derived_dir:
                values[f"EXPORT_{name}_DIR"] = path_expr(directory)
            if name in {"ZIMBRA", "TEAMS"}:
                staff_override = ask(
                    f"{name.title()} staff domain", staff_domain, valid=valid_domain
                )
                student_override = ask(
                    f"{name.title()} student domain", student_domain, valid=valid_domain
                )
                if staff_override != staff_domain:
                    values[f"EXPORT_{name}_STAFF_DOMAIN"] = repr(staff_override)
                if student_override != student_domain:
                    values[f"EXPORT_{name}_STUDENT_DOMAIN"] = repr(student_override)
        if enabled["TEAMS"]:
            values["SITE_STATE"] = repr(
                ask("State/province (optional)", "", valid=lambda v: isinstance(v, str))
            )
            values["SITE_COUNTRY"] = repr(
                ask("Country/region (optional)", "", valid=lambda v: isinstance(v, str))
            )
    return replace_assignments(template, values)


def save_new_config(path: Path, content: str):
    """Write once, atomically, without replacing any existing file or link."""
    if os.name != "posix":
        raise ConfigFileError(
            "Use Linux/WSL or SSH to create a configuration with verified owner-only permissions."
        )
    fd, temp = tempfile.mkstemp(prefix=".ldap-config-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        # Unlike os.replace(), a hard-link operation fails if the target exists.
        # The temporary file is on the same filesystem and is private throughout.
        os.link(temp, path)
    except FileExistsError:
        raise ConfigFileError(
            "Configuration already exists; it has not been overwritten."
        ) from None
    except OSError:
        raise ConfigFileError("Could not securely save the new configuration.") from None
    finally:
        Path(temp).unlink(missing_ok=True)


def test_ldap(cfg, *, allow_plaintext=False) -> list[Check]:
    """Optional read-only bind and base-DN existence checks using ldap3."""
    uri = ldap_uri(cfg.LDAP_SERVER_URI)
    if not uri:
        return [Check("LDAP connection", "FAIL", "Invalid LDAP server URI.")]
    if not uri[1] and not allow_plaintext:
        return [
            Check(
                "LDAP connection",
                "FAIL",
                "Plain LDAP sends bind credentials without TLS. Use LDAPS or explicitly allow plaintext on a trusted network.",
            )
        ]
    try:
        from ldap3 import BASE, NONE, Connection, Server, Tls
    except ImportError:
        return [
            Check(
                "LDAP connection",
                "FAIL",
                "Install runtime dependencies and use venv/bin/python for this optional test.",
            )
        ]
    conn = None
    try:
        tls = Tls(validate=ssl.CERT_REQUIRED) if uri[1] else None
        server = Server(uri[0], get_info=NONE, tls=tls, connect_timeout=5)
        conn = Connection(
            server,
            user=cfg.LDAP_BIND_DN,
            password=cfg.LDAP_BIND_PASSWORD,
            read_only=True,
            receive_timeout=5,
        )
        if not conn.bind():
            return [
                Check(
                    "LDAP bind",
                    "FAIL",
                    "Bind failed; verify credentials, network and TLS settings.",
                )
            ]
        results = [Check("LDAP bind", "PASS")]
        for label, dn in (
            ("LDAP users base", cfg.LDAP_USER_BASE_DN),
            ("LDAP groups base", cfg.LDAP_GROUP_BASE_DN),
        ):
            conn.search(
                search_base=dn,
                search_filter="(objectClass=*)",
                search_scope=BASE,
                attributes=["1.1"],
                size_limit=1,
                time_limit=5,
            )
            ok = conn.result.get("result") == 0 and bool(conn.entries)
            results.append(
                Check(
                    label,
                    "PASS" if ok else "FAIL",
                    "" if ok else "Base not found or not readable by the bind account.",
                )
            )
        return results
    except Exception:
        return [
            Check(
                "LDAP connection",
                "FAIL",
                "Could not complete the bind/search; verify the server, certificate trust and credentials.",
            )
        ]
    finally:
        if conn is not None:
            try:
                conn.unbind()
            except Exception:  # noqa: S110
                # Connection is ending; no further requests or changes occur.
                pass


def report(checks: list[Check]) -> bool:
    print("\nLDAP Admin configuration checks")
    for check in checks:
        detail = f" — {check.detail}" if check.detail else ""
        print(f"{check.name:34} {check.status:4}{detail}")
    failures = sum(check.status == "FAIL" for check in checks)
    cautions = sum(check.status == "WARN" for check in checks)
    print(f"\n{failures} failed, {cautions} warnings.")
    return failures == 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config.py",
        help="Configuration path (default: project config.py).",
    )
    parser.add_argument(
        "--check", action="store_true", help="Check an existing configuration without modifying it."
    )
    parser.add_argument(
        "--fix-permissions",
        action="store_true",
        help="With --check, protect an owner-owned config file with mode 600.",
    )
    parser.add_argument(
        "--test-ldap",
        action="store_true",
        help="With --check, additionally bind and read the base DNs (requires ldap3).",
    )
    parser.add_argument(
        "--allow-plaintext-ldap",
        action="store_true",
        help="Explicitly permit unencrypted bind for --test-ldap on a trusted network.",
    )
    args = parser.parse_args(argv)
    if (args.fix_permissions or args.test_ldap) and not args.check:
        parser.error("--fix-permissions and --test-ldap require --check")
    if args.allow_plaintext_ldap and not args.test_ldap:
        parser.error("--allow-plaintext-ldap requires --test-ldap")
    if os.name != "posix":
        print(
            "Run this wizard on the Linux server (directly, via SSH, or using WSL on a Linux filesystem). Native Windows owner-only file ACLs are not implemented.",
            file=sys.stderr,
        )
        return 1
    try:
        if args.check:
            cfg = load_config(args.config, fix_permissions=args.fix_permissions)
            checks = [Check("Configuration file (mode 600)", "PASS"), *validate_config(cfg)]
            if args.test_ldap and not any(check.status == "FAIL" for check in checks):
                checks.extend(test_ldap(cfg, allow_plaintext=args.allow_plaintext_ldap))
            return 0 if report(checks) else 1
        if os.path.lexists(args.config):
            raise ConfigFileError(
                "Configuration already exists. Run with --check to inspect it, or --config PATH to create a separate trial configuration."
            )
        if not args.config.parent.is_dir():
            raise ConfigFileError("The destination directory must already exist.")
        source = build_config()
        cfg = evaluate_config(source, args.config)
        if not report(validate_config(cfg)):
            print("Configuration not saved. Correct the settings and rerun.")
            return 1
        if not yes("Save this new private configuration", True):
            print("Cancelled; no configuration written.")
            return 1
        save_new_config(args.config, source)
        print("Configuration saved with mode 600. TEST MODE is enabled.")
        print("Review any warnings and run --check before installation. No service started.")
        return 0
    except (ConfigFileError, getpass.GetPassWarning) as exc:
        # GetPassWarning itself may be implementation-specific. No input values
        # or arbitrary tracebacks are written to the terminal.
        detail = (
            str(exc)
            if isinstance(exc, ConfigFileError)
            else "A private terminal is required for the bind password."
        )
        print("Configuration stopped: " + detail, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print(
            "\nCancelled. If interrupted during the final save, check the destination.",
            file=sys.stderr,
        )
        return 1
    except OSError:
        print("Configuration stopped: filesystem access failed.", file=sys.stderr)
        return 1
    except Exception:
        print(
            "Configuration stopped: an unexpected configuration error occurred (no values displayed).",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
