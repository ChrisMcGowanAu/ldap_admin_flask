from unittest.mock import Mock

import pytest
from flask import Flask

import ldap_groups
import ldap_users


@pytest.fixture
def creation(monkeypatch):
    connection = Mock()
    connection.result = {"description": "success"}
    monkeypatch.setattr(ldap_users, "_get_service_connection", lambda: connection)
    monkeypatch.setattr(ldap_users, "_find_available_username", lambda conn, uid: uid + "1")
    monkeypatch.setattr(
        ldap_users, "compute_home_directory", lambda uid, cls: (2032, "/home/" + uid)
    )
    monkeypatch.setattr(ldap_users, "_get_next_uid_number", lambda conn: 22000)
    monkeypatch.setattr(ldap_users, "hash_password_for_ldap", lambda password: "fake-hash")
    monkeypatch.setattr(ldap_groups, "ldap_add_user_to_group", lambda *args, **kwargs: (True, "OK"))
    monkeypatch.setattr(ldap_users.config, "CREATE_HOME_DIR", False)
    audit = Mock()
    zimbra = Mock()
    teams = Mock()
    monkeypatch.setattr(ldap_users, "audit_log_new_user", audit)
    monkeypatch.setattr(ldap_users, "_append_zimbra_command", zimbra)
    monkeypatch.setattr(ldap_users, "append_teams_exports", teams)
    app = Flask(__name__)
    app.secret_key = "test-only"
    with app.test_request_context():
        yield connection, audit, zimbra, teams


def create(**kwargs):
    return ldap_users.ldap_create_user(
        given_name="Alice",
        family_name="Smith",
        username="alice",
        password="Test-password?",
        class_key="Class 7",
        home="",
        display_name="Alice S.",
        **kwargs,
    )


def test_exports_use_actual_allocated_username(creation):
    connection, audit, zimbra, teams = creation
    ok, message = create()
    assert ok
    assert "alice1" in message
    connection.add.assert_called_once()
    audit.assert_called_once()
    zimbra.assert_called_once()
    teams.assert_called_once_with(
        username="alice1",
        given_name="Alice",
        family_name="Smith",
        display_name="Alice S.",
        password="Test-password?",
        class_key="Class 7",
        gid_number=2032,
    )


def test_test_mode_does_not_export(creation):
    connection, audit, zimbra, teams = creation
    ok, message = create(test_mode=True)
    assert ok and "TEST_MODE" in message
    connection.add.assert_not_called()
    audit.assert_not_called()
    zimbra.assert_not_called()
    teams.assert_not_called()


def test_unsuccessful_ldap_add_does_not_export(creation):
    connection, audit, zimbra, teams = creation
    connection.result = {"description": "entryAlreadyExists"}
    ok, _ = create()
    assert not ok
    audit.assert_not_called()
    zimbra.assert_not_called()
    teams.assert_not_called()


def test_export_failure_warns_but_does_not_report_ldap_failure(creation):
    _, audit, zimbra, teams = creation
    teams.side_effect = OSError("sensitive details")
    ok, message = create()
    assert ok
    assert "CSV export failed" in message
    assert "already created" in message
    assert "sensitive details" not in message
    audit.assert_called_once()
    zimbra.assert_called_once()


def test_independent_export_failures_do_not_repeat_ldap_creation(creation):
    connection, audit, zimbra, teams = creation
    audit.side_effect = OSError("private details")
    zimbra.side_effect = OSError("private details")
    ok, message = create()
    assert ok
    assert "Account CSV export failed" in message
    assert "Zimbra export failed" in message
    assert "private details" not in message
    connection.add.assert_called_once()
    teams.assert_called_once()


def test_uid_dn_template_uses_resolved_uid(creation, monkeypatch):
    connection, *_ = creation
    monkeypatch.setattr(ldap_users.config, "LDAP_USER_DN_TEMPLATE", "uid={uid},{base_dn}")
    ok, _ = create()
    assert ok
    assert (
        connection.add.call_args.kwargs["dn"] == f"uid=alice1,{ldap_users.config.LDAP_USER_BASE_DN}"
    )


def test_cn_dn_template_escapes_special_characters(creation, monkeypatch):
    connection, *_ = creation
    monkeypatch.setattr(ldap_users.config, "LDAP_USER_DN_TEMPLATE", "cn={cn},{base_dn}")
    ok, _ = ldap_users.ldap_create_user(
        given_name="Alice",
        family_name="Smith",
        username="alice",
        password="Test-password?",
        class_key="Class 7",
        home="",
        display_name="Smith, Alice",
    )
    assert ok
    assert connection.add.call_args.kwargs["dn"] == (
        r"cn=Smith\, Alice," + ldap_users.config.LDAP_USER_BASE_DN
    )
