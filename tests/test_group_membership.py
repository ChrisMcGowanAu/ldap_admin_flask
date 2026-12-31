import io
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree

import pytest

import ldap_queries
from ldap_reports import build_group_membership_export


def user(uid, gid):
    return SimpleNamespace(
        uid=SimpleNamespace(value=uid),
        cn=SimpleNamespace(value=uid.capitalize()),
        gidNumber=SimpleNamespace(value=gid),
        homeDirectory=SimpleNamespace(value=f"/home/{uid}"),
        entry_dn=f"uid={uid},ou=people,dc=example",
    )


def group():
    return SimpleNamespace(
        cn=SimpleNamespace(value="class2027"),
        gidNumber=SimpleNamespace(value=2027),
        memberUid=SimpleNamespace(values=["alice", "bob", "bob", "missing"]),
    )


@pytest.fixture
def conn(monkeypatch):
    connection = Mock()
    monkeypatch.setattr(ldap_queries, "get_service_connection", lambda: connection)
    monkeypatch.setattr(ldap_queries.config, "LDAP_GROUP_BASE_DN", "ou=groups,dc=example")
    monkeypatch.setattr(ldap_queries.config, "LDAP_USER_BASE_DN", "ou=people,dc=example")
    return connection


def responses(conn, *pages):
    """Simulate consecutive LDAP searches with explicit result codes."""
    pending = iter(pages)

    def search(**kwargs):
        entries, result_code = next(pending)
        conn.entries = entries
        conn.result = {"result": result_code}
        return bool(entries)

    conn.search.side_effect = search


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("primary", [("alice", "primary"), ("carol", "primary")]),
        ("secondary", [("bob", "secondary")]),
        ("both", [("alice", "primary"), ("bob", "secondary"), ("carol", "primary")]),
    ],
)
def test_membership_modes(conn, mode, expected):
    alice, bob, carol = user("alice", 2027), user("bob", 500), user("carol", 2027)
    pages = [([group()], 0)]
    if mode in {"primary", "both"}:
        pages.append(([carol, alice], 0))
    if mode in {"secondary", "both"}:
        pages.append(([bob, alice], 0))
    responses(conn, *pages)

    result, message = ldap_queries.ldap_users_in_group("2027", mode)

    assert message == "OK"
    assert result["gid"] == 2027
    assert [(u["uid"], u["membership"]) for u in result["users"]] == expected
    assert result["missing_uids"] == ([] if mode == "primary" else ["missing"])
    assert (
        conn.search.call_args_list[0].kwargs["search_filter"]
        == "(&(objectClass=posixGroup)(gidNumber=2027))"
    )
    if mode != "primary":
        expected_filter = "(|(uid=alice)(uid=bob)(uid=missing))"
        assert conn.search.call_args.kwargs["search_filter"] == expected_filter
    conn.unbind.assert_called_once()
    conn.modify.assert_not_called()
    conn.add.assert_not_called()


def test_exact_group_name_and_default_primary(conn):
    responses(conn, ([group()], 0), ([user("alice", 2027)], 0))

    result, message = ldap_queries.ldap_users_in_group("class2027")

    assert message == "OK"
    assert len(result["users"]) == 1
    assert (
        conn.search.call_args_list[0].kwargs["search_filter"]
        == "(&(objectClass=posixGroup)(cn=class2027))"
    )


def test_group_name_is_escaped(conn):
    responses(conn, ([], 0))

    result, _ = ldap_queries.ldap_users_in_group("class*")

    assert result is None
    expected_filter = r"(&(objectClass=posixGroup)(cn=class\2a))"
    assert conn.search.call_args.kwargs["search_filter"] == expected_filter


def test_orphan_gid_primary_search(conn):
    responses(conn, ([], 0), ([user("alice", 27)], 0))

    result, message = ldap_queries.ldap_users_in_group("27")

    assert message == "OK"
    assert result["cn"] is None
    assert result["users"][0]["uid"] == "alice"
    assert conn.search.call_args.kwargs["search_filter"] == "(&(uid=*)(gidNumber=27))"


@pytest.mark.parametrize("mode", ["secondary", "both"])
def test_missing_group_rejects_secondary_search(conn, mode):
    responses(conn, ([], 0))

    result, message = ldap_queries.ldap_users_in_group("27", mode)

    assert result is None
    assert "No group object" in message
    conn.search.assert_called_once()


def test_duplicate_group_objects_are_rejected(conn):
    responses(conn, ([group(), group()], 0))

    result, message = ldap_queries.ldap_users_in_group("2027", "both")

    assert result is None
    assert "Multiple groups" in message


def test_failed_secondary_search_returns_no_partial_result(conn):
    responses(conn, ([group()], 0), ([user("alice", 2027)], 0), ([], 4))

    result, message = ldap_queries.ldap_users_in_group("2027", "both")

    assert result is None
    assert "LDAP search failed" in message
    conn.unbind.assert_called_once()


def test_empty_group(conn):
    empty = group()
    empty.memberUid.values = []
    responses(conn, ([empty], 0))

    result, message = ldap_queries.ldap_users_in_group("2027", "secondary")

    assert message == "OK"
    assert result["users"] == []
    assert result["missing_uids"] == []
    conn.search.assert_called_once()


def test_invalid_membership_never_connects(conn):
    result, message = ldap_queries.ldap_users_in_group("2027", "invalid")

    assert result is None
    assert "Invalid membership" in message
    conn.search.assert_not_called()


def test_excel_export_contains_membership_and_unresolved_entries(conn):
    alice, bob = user("alice", 2027), user("bob", 500)
    responses(conn, ([group()], 0), ([alice], 0), ([alice, bob], 0))
    result, message = ldap_queries.ldap_users_in_group("2027", "both")
    assert message == "OK"

    data, filename = build_group_membership_export(result, "both")

    assert filename.startswith("ldap_group_2027_both_")
    ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(data)) as workbook:
        sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
        rows = sheet.findall("x:sheetData/x:row", ns)
        assert len(rows) == 3
        values = [[t.text for t in row.findall(".//x:t", ns)] for row in rows]
        assert "primary" in values[1]
        assert "secondary" in values[2]
        assert "both" in values[1]
        assert "missing" in workbook.read("xl/worksheets/sheet3.xml").decode()
