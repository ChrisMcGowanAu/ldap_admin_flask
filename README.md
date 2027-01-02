[![Automatic Dependency Submission](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependency-graph/auto-submission/badge.svg)](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependency-graph/auto-submission)
[![Dependabot Updates](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependabot/dependabot-updates/badge.svg)](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependabot/dependabot-updates)
[![Dependency Graph](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependabot/update-graph/badge.svg)](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/dependabot/update-graph)
[![Python application](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/python-app.yml/badge.svg)](https://github.com/ChrisMcGowanAu/ldap_admin_flask/actions/workflows/python-app.yml)
# LDAP Admin Flask Tool

A Flask-based LDAP administration tool for schools and small organisations.

This project was originally built for Lorien Novalis School in NSW, Australia, to make common OpenLDAP administration tasks safer and easier than one-off shell scripts.

## Using LDAP Admin?

We would love to hear from you, especially if you use LDAP Admin in a school
or another educational environment. Bug reports, feature suggestions and
feedback are welcome — even if everything is working well!

Please use [GitHub Issues](https://github.com/ChrisMcGowanAu/ldap_admin_flask/issues)
to tell us about your experience. When reporting a problem, please do not include
passwords, LDAP credentials or personal student/staff information.

## Features

- Create LDAP users.
- Check and edit user attributes.
- Change user passwords.
- Bulk import users from CSV.
- Bulk change passwords from CSV.
- Manage supplementary `memberUid` groups.
- Browse primary, secondary or combined group membership by name or GID, and export the selected group to Excel.
- Bulk add users to supplementary groups from CSV.
- Audit primary `gidNumber` / `posixGroup` / `memberUid` consistency.
- Export users to an XLSX spreadsheet grouped by primary group.
- Generate kid-friendly or stronger temporary passwords.
- Support different home-directory styles:
  - `classic_unix`: `/home/{username}`
  - `graduation_year_group`: school-style staff/class-year paths
- Optional generated password/export files for school environments.
- Optional Zimbra provisioning output for sites that need it.
- Optional Microsoft 365 / Teams account and password CSVs, separated by staff or class cohort.

## Screenshots

### Dashboard

The dashboard provides quick access to the main LDAP administration workflows.

![Dashboard](docs/screenshots/ldap_dashboard.png)

### Check / Edit User

Search for users by username fragment, review LDAP attributes, update editable fields, verify group membership, and recompute home-directory paths from the configured home style.

![Check and edit user](docs/screenshots/ldap_user_edit.png)

### Group Audit

Audit primary `gidNumber`, missing `posixGroup` objects, and supplementary `memberUid` consistency before making changes.

![Group audit](docs/screenshots/ldap_group_audit.png)

### Group Membership

Add or remove supplementary groups for individual users, or bulk add group memberships from a CSV file.

![Manage user groups](docs/screenshots/ldap_manage_groups.png)

### Additional screenshots

- [Create New User](docs/screenshots/ldap_new_user.png)
- [Bulk Import Users](docs/screenshots/ldap_bulk_import.png)
- [Delete Users](docs/screenshots/ldap_delete_users.png)

## Status

This project is useful, but still site-admin oriented. Read the configuration and installation notes carefully before using it against a live LDAP directory.

Start in TEST mode.

## Installation

See [INSTALL.md](INSTALL.md) for installation and upgrade instructions, and [CHANGELOG.md](CHANGELOG.md) for release notes.

## Configuration

`config.py` is intentionally not tracked by git. Create it from one of the example files:

```bash
install -m 600 config_example.py config.py
```

or, for a school-style setup if provided:

```bash
install -m 600 config_school.py config.py
```

Then edit it for your LDAP tree, bind account, admin allowlist, classes/groups, and home-directory style. Keep `config.py` at mode `600`, owned by the account running Gunicorn. Run `./install.sh` as that account (or `./install.sh --dev` to include QA tools).

## Optional Microsoft 365 / Teams provisioning

The application can append two CSVs whenever an individual or bulk LDAP user
is successfully created in LIVE MODE. Existing audit CSVs and Zimbra scripts
are unchanged. No Microsoft credentials or API connection are required.

The feature is disabled by default. Set the following in your existing
private `config.py` (replace the domains and location with your own):

```python
TEAMS_EXPORT_DIR = "/var/lib/ldap_admin_flask/teams"
TEAMS_STUDENT_DOMAIN = "students.example.org"
TEAMS_STAFF_DOMAIN = "example.org"
TEAMS_STATE_OR_PROVINCE = "NSW"
TEAMS_COUNTRY_OR_REGION = "Australia"
```

Create the export directory with mode 700, owned by the account running
Gunicorn. The app creates its files with mode 600 and rejects unprotected
existing files/directories. Restart the service after updating the config.

Files are grouped by the primary staff/class cohort, for example:

- `teams_users_class2032.csv` and `teams_passwords_class2032.csv`
- `teams_users_staff.csv` and `teams_passwords_staff.csv`

Both have UTF-8 BOM and CRLF line endings. Import the user CSV into Microsoft
365 first; it contains the full 16-column template with unused fields set to
one literal space, and no passwords. Then use the matching password CSV
(`upn,newpassword`) in your approved bulk password reset process. Verify
your Microsoft tenant accepts the supplied passwords and use a currently
supported PowerShell module (the MSOnline module is retired).

A pair holds at most 249 users; additional users go into matching
`_part2`, `_part3`, etc. files. Pause user creation when processing the
pending exports, then securely archive or remove **both** files together
after confirming both imports. Inconsistent pairs are rejected rather than
appending to them. Export failures are reported after LDAP creation;
check the log and recover the records from the original protected audit CSV
without trying to create the LDAP user again.

Never commit these files or send password CSVs by ordinary email. No
Microsoft exports are generated in TEST MODE or for unsuccessful LDAP adds.

## Password generation

Student temporary passwords default to three short words plus a three-digit
number and a fixed question mark, for example `River-fox-leaf-482?`.

- Words come from `wordlists/kid_words.txt`, a school-filtered subset of the
  EFF Short Wordlist 1 (CC BY 3.0). The list has 1,114 words of 3-5 letters.
- The default scheme has about 40 bits of entropy, compared with about 17 bits
  for the old adjective+noun+number scheme. Four words and three digits give
  about 50 bits and are preferred when students can manage the extra length.
- The old scheme is still available as `generate_password("legacy")` for
  existing bulk-import workflows.

The default is set in `config.py`:

```python
KID_PASSWORD_STYLE = "passphrase"   # or "legacy"
KID_PASSWORD_WORDS = 3
KID_PASSWORD_DIGITS = 3
```

`KID_PASSWORD_STYLE` controls what the UI and bulk import mean by a "kid"
password. `KID_PASSWORD_WORDS` and `KID_PASSWORD_DIGITS` tune the passphrase
length; the values are validated at startup. Existing local configuration
settings override these defaults. Restart the application after editing them.
Bulk imports without a supplied password use the adult generator for staff.

Because the same password is used for several services, the generator only
helps if the generated files are protected and accounts are rate-limited. See
the security notes below.

## Security notes

This tool can create, modify, and delete LDAP users/groups. Treat it like an administrative tool.

Recommended precautions:

- Run behind HTTPS.
- Restrict access to trusted networks or VPNs.
- Use `ADMIN_UID_ALLOWLIST`.
- Use TEST mode before LIVE mode.
- Do not commit `config.py`.
- Do not commit generated password CSV files.
- Use a least-privilege LDAP bind account where practical.

## Development checks

```bash
venv/bin/python -m pip install -r requirements.locked.txt -r requirements-dev.txt
tools/qa.sh
```

Use `tools/format.sh` only when you explicitly want to reformat source code.
The QA script checks import ordering, formatting, static analysis, module imports
and unit tests without automatically fixing source files. GitHub Actions uses
the same direct tool versions and QA script, with an example `config.py` and
no live LDAP credentials. It runs on branch pushes and pull requests to `main`.
Development tools are pinned separately from runtime dependencies; transitive
QA dependencies are not fully locked.

## Acknowledgements

This project was developed with assistance from ChatGPT, which helped with code review, refactoring, documentation, testing workflows, UI improvements, and the occasional LDAP/JavaScript rabbit hole.

## Licence

This project is licensed under the GNU General Public License v3.0.

See [LICENSE](LICENSE) or the GNU GPL v3.0 text:
https://www.gnu.org/licenses/gpl-3.0.en.html
