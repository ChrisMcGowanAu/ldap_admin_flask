from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ldap_groups


@pytest.fixture
def conn(monkeypatch):
    connection = Mock()
    connection.result = {"result": 0, "description": "success"}
    connection.entries = []
    connection.search.return_value = False
    connection.add.return_value = True
    monkeypatch.setattr(ldap_groups, "_get_service_connection", lambda: connection)
    monkeypatch.setattr(ldap_groups.config, "LDAP_GROUP_BASE_DN", "ou=groups,dc=example")
    return connection


def group(cn, gid):
    return SimpleNamespace(
        cn=SimpleNamespace(value=cn),
        gidNumber=SimpleNamespace(value=gid),
    )


def test_short_gid_does_not_match_longer_gid(conn):
    # Simulate the directory's exact filter matching an existing class2027.
    existing = group("class2027", 2027)

    def search(**kwargs):
        assert kwargs["search_filter"] == "(|(cn=audio)(gidNumber=27))"
        conn.entries = [
            item for item in [existing] if item.cn.value == "audio" or item.gidNumber.value == 27
        ]
        return bool(conn.entries)

    conn.search.side_effect = search
    ok, message = ldap_groups.ldap_create_group("audio", 27)

    assert ok, message
    conn.add.assert_called_once_with(
        "cn=audio,ou=groups,dc=example",
        attributes={"objectClass": ["top", "posixGroup"], "cn": "audio", "gidNumber": "27"},
    )
    conn.unbind.assert_called_once()


@pytest.mark.parametrize("test_mode", [False, True])
@pytest.mark.parametrize("existing", [group("audio", 99), group("another", 27)])
def test_duplicate_cn_or_gid_rejected(conn, test_mode, existing):
    conn.entries = [existing]
    conn.search.return_value = True

    ok, message = ldap_groups.ldap_create_group("audio", 27, test_mode=test_mode)

    assert not ok
    assert "already in use" in message
    assert existing.cn.value in message
    conn.add.assert_not_called()
    conn.unbind.assert_called_once()


@pytest.mark.parametrize("result", [3, 4, 32, 50, 80])
def test_failed_search_does_not_permit_creation(conn, result):
    conn.result = {"result": result, "description": "search failed"}

    ok, message = ldap_groups.ldap_create_group("audio", 27)

    assert not ok
    assert "uniqueness search failed" in message
    conn.add.assert_not_called()
    conn.unbind.assert_called_once()


def test_search_exception_does_not_permit_creation(conn):
    conn.search.side_effect = RuntimeError("LDAP unavailable")

    ok, message = ldap_groups.ldap_create_group("audio", 27)

    assert not ok
    assert "LDAP unavailable" in message
    conn.add.assert_not_called()
    conn.unbind.assert_called_once()


def test_bind_failure_does_not_permit_creation(conn, monkeypatch):
    def unavailable():
        raise RuntimeError("bind failed")

    monkeypatch.setattr(ldap_groups, "_get_service_connection", unavailable)

    ok, message = ldap_groups.ldap_create_group("audio", 27)

    assert not ok
    assert "bind failed" in message
    conn.add.assert_not_called()


def test_test_mode_never_adds_group(conn):
    ok, message = ldap_groups.ldap_create_group("audio", 27, test_mode=True)

    assert ok
    assert "TEST_MODE" in message
    conn.search.assert_called_once()
    conn.add.assert_not_called()
    conn.unbind.assert_called_once()


def test_filter_and_dn_escape_special_characters(conn):
    ok, message = ldap_groups.ldap_create_group("Music, Drama*", 27)

    assert ok, message
    assert conn.search.call_args.kwargs["search_filter"] == r"(|(cn=Music, Drama\2a)(gidNumber=27))"
    assert conn.add.call_args.args[0] == r"cn=Music\, Drama*,ou=groups,dc=example"


@pytest.mark.parametrize("name,gid", [("", 27), ("audio", "bad"), ("audio", -1)])
def test_invalid_input_does_not_search(conn, name, gid):
    ok, _ = ldap_groups.ldap_create_group(name, gid)

    assert not ok
    conn.search.assert_not_called()
    conn.add.assert_not_called()


def test_add_failure_reported(conn):
    def fail_add(*args, **kwargs):
        conn.result = {"result": 68, "description": "entryAlreadyExists"}
        return False

    conn.add.side_effect = fail_add

    ok, message = ldap_groups.ldap_create_group("audio", 27)

    assert not ok
    assert "LDAP add failed" in message
    conn.unbind.assert_called_once()
