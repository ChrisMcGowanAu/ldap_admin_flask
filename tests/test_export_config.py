from pathlib import Path
from types import SimpleNamespace

import pytest

from export_config import (
    DEFAULT_EXPORT_BASE_DIR,
    Domains,
    ExportConfigError,
    accounts_export,
    common_email_domains,
    teams_export,
    zimbra_export,
)


def test_new_example_style_config_uses_shared_base_and_domains(tmp_path):
    cfg = SimpleNamespace(
        EXPORT_BASE_DIR=tmp_path / "exports",
        EMAIL_BASE_DOMAIN="example.edu",
        EXPORT_ACCOUNTS_ENABLED=True,
        EXPORT_ZIMBRA_ENABLED=True,
        EXPORT_TEAMS_ENABLED=True,
        SITE_STATE="NSW",
        SITE_COUNTRY="Australia",
    )
    expected = Domains("example.edu", "students.example.edu")
    accounts = accounts_export(cfg)
    assert accounts.directory == cfg.EXPORT_BASE_DIR / "accounts"
    assert accounts.domains == expected
    assert not accounts.legacy_path
    zimbra = zimbra_export(cfg)
    assert zimbra.student_script == cfg.EXPORT_BASE_DIR / "zimbra" / "zimbra_students.sh"
    assert zimbra.staff_script == cfg.EXPORT_BASE_DIR / "zimbra" / "zimbra_staff.sh"
    assert zimbra.domains == expected
    teams = teams_export(cfg)
    assert teams.directory == cfg.EXPORT_BASE_DIR / "teams"
    assert teams.domains == expected
    assert (teams.state, teams.country) == ("NSW", "Australia")


def test_legacy_paths_domains_and_enablement_remain_unchanged(tmp_path):
    cfg = SimpleNamespace(
        NEW_USERS_AUDIT_DIR=str(tmp_path / "old_audit"),
        ZIMBRA_STAFF_SCRIPT=str(tmp_path / "old_staff.sh"),
        ZIMBRA_STUDENT_SCRIPT=str(tmp_path / "old_students.sh"),
        ZIMBRA_STAFF_DOMAIN="mail.example.net",
        ZIMBRA_STUDENT_DOMAIN="students.mail.example.net",
        TEAMS_EXPORT_DIR=str(tmp_path / "old_teams"),
        TEAMS_STAFF_DOMAIN="teams.example.net",
        TEAMS_STUDENT_DOMAIN="students.teams.example.net",
        TEAMS_STATE_OR_PROVINCE="Victoria",
        TEAMS_COUNTRY_OR_REGION="Australia",
    )
    accounts = accounts_export(cfg)
    assert accounts.directory == Path(cfg.NEW_USERS_AUDIT_DIR)
    assert accounts.legacy_path
    assert accounts.domains == Domains("mail.example.net", "students.mail.example.net")
    zimbra = zimbra_export(cfg)
    assert zimbra.script_for(True) == (Path(cfg.ZIMBRA_STAFF_SCRIPT), True)
    assert zimbra.script_for(False) == (Path(cfg.ZIMBRA_STUDENT_SCRIPT), True)
    assert zimbra.domains == accounts.domains
    teams = teams_export(cfg)
    assert teams.directory == Path(cfg.TEAMS_EXPORT_DIR)
    assert teams.domains == Domains("teams.example.net", "students.teams.example.net")
    assert (teams.state, teams.country) == ("Victoria", "Australia")


def test_new_explicit_settings_override_legacy(tmp_path):
    cfg = SimpleNamespace(
        EXPORT_BASE_DIR=tmp_path,
        EXPORT_ACCOUNTS_DIR=tmp_path / "new_accounts",
        NEW_USERS_AUDIT_DIR=tmp_path / "old_accounts",
        EMAIL_BASE_DOMAIN="new.example.net",
        ZIMBRA_STAFF_DOMAIN="old.example.net",
        ZIMBRA_STAFF_SCRIPT=tmp_path / "old_staff.sh",
        ZIMBRA_STUDENT_SCRIPT=tmp_path / "old_students.sh",
        EXPORT_ZIMBRA_DIR=tmp_path / "new_zimbra",
        EXPORT_ZIMBRA_STAFF_SCRIPT=tmp_path / "custom_staff.sh",
        EXPORT_ZIMBRA_STAFF_DOMAIN="mail.example.net",
        EXPORT_ZIMBRA_ENABLED=True,
        TEAMS_EXPORT_DIR=tmp_path / "old_teams",
        EXPORT_TEAMS_DIR=tmp_path / "new_teams",
        TEAMS_STAFF_DOMAIN="old-teams.example.net",
        EXPORT_TEAMS_STAFF_DOMAIN="upn.example.net",
        EXPORT_TEAMS_ENABLED=True,
        TEAMS_COUNTRY_OR_REGION="old",
        SITE_COUNTRY="new",
    )
    assert accounts_export(cfg).directory == cfg.EXPORT_ACCOUNTS_DIR
    assert accounts_export(cfg).domains.staff == "new.example.net"
    zimbra = zimbra_export(cfg)
    assert zimbra.staff_script == cfg.EXPORT_ZIMBRA_STAFF_SCRIPT
    assert zimbra.student_script == cfg.EXPORT_ZIMBRA_DIR / "zimbra_students.sh"
    assert zimbra.domains.staff == "mail.example.net"
    assert not zimbra.legacy_staff_path
    teams = teams_export(cfg)
    assert teams.directory == cfg.EXPORT_TEAMS_DIR
    assert teams.domains.staff == "upn.example.net"
    assert teams.country == "new"


def test_base_path_alone_does_not_relocate_legacy_outputs_or_enable_others(tmp_path):
    cfg = SimpleNamespace(
        EXPORT_BASE_DIR=tmp_path / "new",
        NEW_USERS_AUDIT_DIR=tmp_path / "old",
        EXPORT_ZIMBRA_DIR=tmp_path / "zimbra",
        EXPORT_TEAMS_DIR=tmp_path / "teams",
        ZIMBRA_STAFF_SCRIPT=tmp_path / "only_staff.sh",
    )
    assert accounts_export(cfg).directory == cfg.NEW_USERS_AUDIT_DIR
    assert zimbra_export(cfg) is None
    assert teams_export(cfg) is None


def test_explicit_disable_wins_even_if_legacy_paths_exist(tmp_path):
    cfg = SimpleNamespace(
        EXPORT_ACCOUNTS_ENABLED=False,
        EXPORT_ZIMBRA_ENABLED=False,
        EXPORT_TEAMS_ENABLED=False,
        NEW_USERS_AUDIT_DIR=tmp_path / "old",
        ZIMBRA_STAFF_SCRIPT=tmp_path / "staff.sh",
        ZIMBRA_STUDENT_SCRIPT=tmp_path / "students.sh",
        TEAMS_EXPORT_DIR=tmp_path,
    )
    assert accounts_export(cfg) is None
    assert zimbra_export(cfg) is None
    assert teams_export(cfg) is None


def test_no_config_retains_old_account_default():
    cfg = SimpleNamespace()
    assert accounts_export(cfg).directory == Path("/var/log/ldap_admin")
    assert accounts_export(cfg).legacy_path
    assert zimbra_export(cfg) is None
    assert teams_export(cfg) is None
    cfg.EXPORT_ACCOUNTS_ENABLED = True
    assert accounts_export(cfg).directory == DEFAULT_EXPORT_BASE_DIR / "accounts"


def test_legacy_relative_paths_are_resolved_in_working_directory():
    cfg = SimpleNamespace(NEW_USERS_AUDIT_DIR="audit")
    assert accounts_export(cfg).directory == Path.cwd() / "audit"


def test_legacy_teams_missing_domain_does_not_silently_use_mail_domain(tmp_path):
    cfg = SimpleNamespace(
        TEAMS_EXPORT_DIR=tmp_path,
        ZIMBRA_STAFF_DOMAIN="email.example.net",
        ZIMBRA_STUDENT_DOMAIN="students.email.example.net",
    )
    assert teams_export(cfg).domains == Domains(None, None)


def test_explicit_canonical_domain_overrides_base():
    cfg = SimpleNamespace(
        EMAIL_BASE_DOMAIN="example.org",
        STUDENT_EMAIL_DOMAIN="pupils.example.org",
    )
    assert common_email_domains(cfg) == Domains("example.org", "pupils.example.org")


def test_invalid_enable_flag_or_relative_new_path_rejected():
    with pytest.raises(ExportConfigError, match="must be True or False"):
        teams_export(SimpleNamespace(EXPORT_TEAMS_ENABLED="False"))
    with pytest.raises(ExportConfigError, match="absolute path"):
        accounts_export(SimpleNamespace(EXPORT_ACCOUNTS_DIR="relative"))
