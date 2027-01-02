import csv
import shlex
import stat
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

import audit
import home_paths
import provisioning
import teams_export
from export_common import ExportError


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    settings = SimpleNamespace(
        STAFF_GID_NUMBER=500,
        EMAIL_BASE_DOMAIN="example.org",
        EXPORT_BASE_DIR=tmp_path / "generated",
        EXPORT_ACCOUNTS_ENABLED=True,
        EXPORT_ZIMBRA_ENABLED=True,
        EXPORT_TEAMS_ENABLED=True,
        SITE_STATE="NSW",
        SITE_COUNTRY="Australia",
    )
    for module in (audit, provisioning, teams_export):
        monkeypatch.setattr(module, "config", settings)
    return settings


def export_all(username="alice", staff=False):
    class_key = "Staff" if staff else "Class 7"
    gid = 500 if staff else 2032
    password = 'Test, "quoted" password?'
    audit.audit_log_new_user(
        {
            "timestamp": "2027-01-02T01:00:00+00:00",
            "admin_user": "admin",
            "uid": username,
            "givenName": "Alice",
            "sn": "Smith",
            "password": password,
            "class_key": class_key,
            "gidNumber": gid,
        }
    )
    provisioning._append_zimbra_command(
        username,
        "Alice",
        "Smith",
        class_key,
        password,
        display_name="Alice S.",
        admin_user="admin",
        gid_number=gid,
    )
    teams_export.append_teams_exports(
        username=username,
        given_name="Alice",
        family_name="Smith",
        display_name="Alice S.",
        password=password,
        class_key=class_key,
        gid_number=gid,
    )


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


def test_all_outputs_same_base_and_credential_values(cfg):
    export_all()
    export_all("bob", staff=True)
    export_all("carol")
    root = cfg.EXPORT_BASE_DIR
    assert {p.name for p in root.iterdir()} == {"accounts", "zimbra", "teams"}
    assert stat.S_IMODE(root.stat().st_mode) == 0o700

    accounts = read_csv(root / "accounts" / "ldap_new_users_students_2032.csv")
    assert accounts[0] == [
        "Timestamp",
        "Admin",
        "Class",
        "First",
        "Last",
        "Username",
        "Password",
        "Email",
        "FullName",
    ]
    assert len(accounts) == 3
    assert accounts[1][5:9] == [
        "alice",
        'Test, "quoted" password?',
        "alice@students.example.org",
        "Alice Smith",
    ]
    assert read_csv(root / "accounts" / "ldap_new_users_staff.csv")[1][7] == "bob@example.org"

    script = root / "zimbra" / "zimbra_students.sh"
    lines = script.read_text().splitlines()
    assert lines.count("#!/bin/bash") == 1
    commands = [shlex.split(line, comments=True) for line in lines if line.startswith("zmprov ")]
    assert commands[0] == [
        "zmprov",
        "ca",
        accounts[1][7],
        accounts[1][6],
        "displayName",
        "Alice S.",
        "givenName",
        "Alice",
        "sn",
        "Smith",
    ]
    assert commands[1][2] == "carol@students.example.org"

    users = read_csv(root / "teams" / "teams_users_class2032.csv")
    pw = read_csv(root / "teams" / "teams_passwords_class2032.csv")
    assert users[1][0] == accounts[1][7] == pw[1][0]
    assert pw[1][1] == accounts[1][6]
    assert users[1][-3:] == ["NSW", " ", "Australia"]
    assert read_csv(root / "teams" / "teams_passwords_staff.csv")[1][0] == "bob@example.org"

    for directory in root.iterdir():
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        for path in directory.iterdir():
            mode = 0o700 if path.suffix == ".sh" else 0o600
            assert stat.S_IMODE(path.stat().st_mode) == mode


def test_all_disabled_produce_no_output(cfg):
    cfg.EXPORT_ACCOUNTS_ENABLED = False
    cfg.EXPORT_ZIMBRA_ENABLED = False
    cfg.EXPORT_TEAMS_ENABLED = False
    export_all()
    assert not cfg.EXPORT_BASE_DIR.exists()


def test_optional_teams_domain_override_does_not_change_email(cfg):
    cfg.EXPORT_TEAMS_STUDENT_DOMAIN = "pupils.tenant.example.org"
    export_all()
    accounts = read_csv(cfg.EXPORT_BASE_DIR / "accounts" / "ldap_new_users_students_2032.csv")
    teams = read_csv(cfg.EXPORT_BASE_DIR / "teams" / "teams_passwords_class2032.csv")
    assert accounts[1][7] == "alice@students.example.org"
    assert teams[1][0] == "alice@pupils.tenant.example.org"


def test_legacy_directory_not_chmodded_but_old_files_protected(tmp_path, monkeypatch):
    directory = tmp_path / "legacy"
    directory.mkdir(mode=0o750)
    directory.chmod(0o750)
    legacy = SimpleNamespace(
        STAFF_GID_NUMBER=500,
        NEW_USERS_AUDIT_DIR=str(directory),
        ZIMBRA_STUDENT_SCRIPT=str(directory / "old_students.sh"),
        ZIMBRA_STAFF_SCRIPT=str(directory / "old_staff.sh"),
        ZIMBRA_STUDENT_DOMAIN="students.example.org",
        ZIMBRA_STAFF_DOMAIN="example.org",
    )
    for module in (audit, provisioning, teams_export):
        monkeypatch.setattr(module, "config", legacy)
    account = directory / "ldap_new_users_students_2032.csv"
    script = directory / "old_students.sh"
    account.touch(mode=0o644)
    account.chmod(0o644)
    script.touch(mode=0o755)
    script.chmod(0o755)
    export_all()
    assert stat.S_IMODE(directory.stat().st_mode) == 0o750
    assert stat.S_IMODE(account.stat().st_mode) == 0o600
    assert stat.S_IMODE(script.stat().st_mode) == 0o700
    assert read_csv(account)[1][5] == "alice"


def test_rejects_unsafe_new_directory_and_symlink(cfg, tmp_path):
    insecure = cfg.EXPORT_BASE_DIR / "accounts"
    insecure.mkdir(parents=True, mode=0o755)
    insecure.chmod(0o755)
    with pytest.raises(ExportError):
        audit.audit_log_new_user({"gidNumber": 2032, "uid": "alice"})
    insecure.chmod(0o700)
    victim = tmp_path / "unrelated"
    victim.write_text("unchanged")
    (insecure / "ldap_new_users_students_2032.csv").symlink_to(victim)
    with pytest.raises(OSError):
        audit.audit_log_new_user({"gidNumber": 2032, "uid": "alice"})
    assert victim.read_text() == "unchanged"


def test_home_directory_accepts_derived_posix_path(monkeypatch):
    settings = SimpleNamespace(
        HOME_STYLE="graduation_year_group",
        GRAD_YEAR_STAFF_HOME_BASE=PurePosixPath("/schoolNet/staff"),
        GRAD_YEAR_CLASSES_HOME_BASE=PurePosixPath("/schoolNet/classes"),
        GRAD_YEAR_CLASS_DIR_TEMPLATE="class{gidNumber}",
        STAFF_GID_NUMBER=500,
        CLASS_OPTIONS={"Class 7": {"gidNumber": 2032}},
    )
    monkeypatch.setattr(home_paths, "config", settings)
    assert home_paths.compute_home_directory("alice", "Class 7") == (
        2032,
        "/schoolNet/classes/class2032/alice",
    )
    assert home_paths.compute_home_directory("bob", "Staff") == (500, "/schoolNet/staff/bob")
