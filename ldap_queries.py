# ldap_queries.py
from __future__ import annotations

from typing import Any

from ldap_core import SUBTREE, config, escape_filter_chars, get_service_connection, logger


def ldap_list_users_by_gid(gid_number: int) -> tuple[list[dict[str, Any]], str]:
    gid_number = int(gid_number)
    try:
        conn = get_service_connection()
    except Exception as e:
        logger.error("Service bind failed in ldap_list_users_by_gid: %s", e)
        return [], f"Service bind failed: {e}"

    try:
        conn.search(
            search_base=config.LDAP_USER_BASE_DN,
            search_filter=f"(gidNumber={gid_number})",
            search_scope=SUBTREE,
            attributes=["uid", "cn", "gidNumber", "homeDirectory"],
        )
        users = []
        for e in sorted(conn.entries):
            users.append(
                {
                    "uid": getattr(e, "uid", None).value if hasattr(e, "uid") else None,
                    "cn": getattr(e, "cn", None).value if hasattr(e, "cn") else None,
                    "gidNumber": int(getattr(e, "gidNumber", gid_number).value),
                    "homeDirectory": (
                        getattr(e, "homeDirectory", None).value
                        if hasattr(e, "homeDirectory")
                        else None
                    ),
                    "dn": e.entry_dn,
                }
            )
        return users, "OK"
    except Exception as e:
        logger.error("Error in ldap_list_users_by_gid: %s", e)
        return [], f"Lookup failed: {e}"
    finally:
        conn.unbind()


def ldap_users_in_group(
    group_query: str, membership: str = "primary"
) -> tuple[dict[str, Any] | None, str]:
    """Read one group's primary and/or supplementary users without changing LDAP."""
    query = group_query.strip()
    if membership not in {"primary", "secondary", "both"}:
        return None, "Invalid membership type."
    if not query:
        return None, "Enter a group name or gidNumber."

    numeric = query.isdecimal()
    try:
        lookup = f"gidNumber={int(query)}" if numeric else f"cn={escape_filter_chars(query)}"
    except ValueError:
        return None, "Invalid gidNumber."
    try:
        conn = get_service_connection()
    except Exception as exc:
        logger.error("Service bind failed in ldap_users_in_group: %s", exc)
        return None, f"Service bind failed: {exc}"

    try:

        def search(base, ldap_filter, attributes, size_limit=0):
            conn.search(
                search_base=base,
                search_filter=ldap_filter,
                search_scope=SUBTREE,
                attributes=attributes,
                size_limit=size_limit,
            )
            if conn.result.get("result") != 0:
                raise RuntimeError(f"LDAP search failed: {conn.result}")
            return list(conn.entries)

        groups = search(
            config.LDAP_GROUP_BASE_DN,
            f"(&(objectClass=posixGroup)({lookup}))",
            ["cn", "gidNumber", "memberUid"],
            size_limit=2,
        )
        if len(groups) > 1:
            return None, f"Multiple groups match {query!r}; resolve the duplicate group objects."
        if not groups:
            if not numeric or membership != "primary":
                return None, f"No group object found for {query!r}."
            # Retain the existing primary-only orphan GID lookup.
            gid = int(query)
            cn = None
            members: set[str] = set()
        else:
            group = groups[0]
            gid = int(group.gidNumber.value)
            cn = str(group.cn.value)
            member_attr = getattr(group, "memberUid", None)
            members = set(member_attr.values) if member_attr is not None else set()

        rows: dict[str, dict[str, Any]] = {}
        found_members: set[str] = set()
        attrs = ["uid", "cn", "gidNumber", "homeDirectory"]

        def collect(entries, member_lookup=False):
            for entry in entries:
                uid = str(entry.uid.value)
                if member_lookup and uid not in members:
                    continue
                primary_gid = int(entry.gidNumber.value)
                kind = "primary" if primary_gid == gid else "secondary"
                if uid in members:
                    found_members.add(uid)
                if membership != "both" and kind != membership:
                    continue
                if uid in rows and rows[uid]["dn"] != entry.entry_dn:
                    raise RuntimeError(f"Multiple user entries found for uid {uid!r}")
                rows[uid] = {
                    "uid": uid,
                    "cn": entry.cn.value,
                    "gidNumber": primary_gid,
                    "homeDirectory": entry.homeDirectory.value,
                    "dn": entry.entry_dn,
                    "membership": kind,
                }

        if membership in {"primary", "both"}:
            collect(search(config.LDAP_USER_BASE_DN, f"(&(uid=*)(gidNumber={gid}))", attrs))
        if membership in {"secondary", "both"}:
            # Use bounded exact-UID searches rather than one query per member.
            member_uids = sorted(members)
            for start in range(0, len(member_uids), 100):
                filters = "".join(
                    f"(uid={escape_filter_chars(uid)})" for uid in member_uids[start : start + 100]
                )
                entries = search(config.LDAP_USER_BASE_DN, f"(|{filters})", attrs)
                collect(entries, member_lookup=True)

        result = {
            "gid": gid,
            "cn": cn,
            "users": sorted(rows.values(), key=lambda row: row["uid"].lower()),
            "missing_uids": sorted(members - found_members) if membership != "primary" else [],
        }
        return result, "OK"
    except Exception as exc:
        logger.error("Error in ldap_users_in_group: %s", exc)
        return None, f"Group membership lookup failed: {exc}"
    finally:
        conn.unbind()
