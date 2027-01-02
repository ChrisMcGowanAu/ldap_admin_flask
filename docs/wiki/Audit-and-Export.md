# Audit and Export

The app produces **new-user audit CSVs**, an **XLSX user export**, and optional provisioning files.

---

## New-user audit CSV

When `EXPORT_ACCOUNTS_ENABLED` is true, a successful **LIVE MODE** user creation appends a record to a CSV file in `EXPORT_ACCOUNTS_DIR`.

### File naming

| User type | Filename |
|---|---|
| Staff | `ldap_new_users_staff.csv` |
| Students (gidNumber 2026) | `ldap_new_users_students_2026.csv` |
| Students (gidNumber 2027) | `ldap_new_users_students_2027.csv` |

One file per class cohort — at end of year you get a neat per-class record of all accounts created.

### Columns

| Column | Description |
|---|---|
| Timestamp | ISO 8601 datetime of when the account was created |
| Admin | uid of the admin who performed the creation |
| Class | Class key (e.g. `Class 12`) |
| First | `givenName` |
| Last | `sn` |
| Username | LDAP `uid` |
| Password | **Plaintext** temporary password assigned at creation |
| Email | Derived from `STAFF_EMAIL_DOMAIN` / `STUDENT_EMAIL_DOMAIN` (legacy Zimbra domains still recognised) |
| FullName | `givenName sn` |

### Security

All provisioning outputs contain personal information or plaintext passwords.
Create the base directory as the Gunicorn service account (e.g. `ldap-admin`):

```bash
sudo install -d -m 700 -o ldap-admin /var/lib/ldap_admin_flask/exports
```

The app creates private subdirectories (mode 700), CSVs (mode 600), and
executable scripts (mode 700). Do not serve these files via the web server.
Legacy account CSV and Zimbra paths remain supported; see the README's
upgrade notes for permission checks. Securely archive or delete exports only
after processing and follow your institution's retention policy.

### Use cases

- Print per-class CSV to give students their login details on paper
- Import into a student information system
- Provide to teachers for their records
- Keep as an audit trail of who created which account

---

## XLSX user export

**Path:** Dashboard → *Export Users*  
**URL:** `GET /export/users_by_primary_group.xlsx`

Downloads an Excel workbook with a snapshot of all LDAP users.

### Workbook structure

| Sheet | Contents |
|---|---|
| All Users | Every user, sorted by `uid` |
| `2026_class2026` | Users whose primary `gidNumber` is 2026 |
| `2027_class2027` | Users whose primary `gidNumber` is 2027 |
| `500_staff` | Staff users |
| `MISSING_gid_999` | Users with a `gidNumber` that has no matching `posixGroup` |

One sheet per group that has at least one user. Groups with no users are not included.

### Columns

| Column | Description |
|---|---|
| uid | LDAP username |
| cn | Full name |
| givenName | First name |
| sn | Surname |
| gidNumber | Primary group ID |
| primaryGroup | `cn` of the primary `posixGroup` (or an error description) |
| primaryGroupStatus | `OK`, `Missing primary group object`, `Duplicate gidNumber objects`, `Invalid/missing primary gidNumber` |
| secondaryGroups | Semicolon-separated list of supplementary group `cn` values |
| homeDirectory | LDAP `homeDirectory` attribute |
| loginShell | LDAP `loginShell` attribute |
| dn | Full LDAP DN |

### Use cases

- Annual account audit — verify every student is in the right class group
- Cross-check against a student information system or enrolment database
- Hand a per-class tab to the IT support team or school administration
- Identify accounts with missing or incorrect group membership before doing cleanup

### Notes

- The export is generated live from LDAP each time — it is always current.
- The XLSX is built without third-party libraries (pure Python + zipfile + XML) so there are no extra dependencies.
- Row 1 of each sheet is a bold header with freeze-pane and autofilter applied.
- The filename includes a timestamp: `ldap_users_by_primary_group_20260601_1430.xlsx`

---

## Zimbra provisioning scripts (optional)

If `EXPORT_ZIMBRA_ENABLED = True` in `config.py`, the app appends a `zmprov ca` command to the relevant script file each time a user is created in LIVE MODE.

```bash
# Example line appended to the script
zmprov ca 'alices@students.school.edu' 'HappyKoala42?' displayName 'Alice Smith' givenName 'Alice' sn 'Smith' # created_by=dlee
```

These scripts are ready to run against a Zimbra server to provision matching email accounts.

**Protect script files the same way as audit CSVs** — they contain plaintext passwords.


---

## Microsoft 365 / Teams provisioning CSVs (optional)

Enable `EXPORT_TEAMS_ENABLED` and configure the common or service-specific UPN domains in
[Configuration Reference](Configuration-Reference). A successful LIVE MODE
creation (individual or bulk) appends the actual allocated username and
display name to a user import CSV, and its original password to a separate
password CSV:

| Cohort | User import | Password import |
|---|---|---|
| Staff | `teams_users_staff.csv` | `teams_passwords_staff.csv` |
| class2032 | `teams_users_class2032.csv` | `teams_passwords_class2032.csv` |

The user CSV matches the 16-column Microsoft import template, with a single
space in unused optional fields. The password CSV has the header
`upn,newpassword`. Both use UTF-8 BOM and CRLF. Import users first, then
reset their passwords with your supported Microsoft administration workflow.
Each pair holds up to 249 users; additional pairs use `_part2`, etc.

Protect the directory (service owner, mode 700) and files (mode 600). Pause
creation during imports, and archive or remove both files of each pair
together after they have been processed. Never commit or email password files.
The export does not contact Microsoft and does not change existing LDAP
credentials. If exporting fails, the LDAP account still exists; inspect
the log and recover from the protected account CSV if it was enabled and written successfully.
