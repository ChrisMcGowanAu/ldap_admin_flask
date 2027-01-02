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

The local `config.py` is intentionally not tracked by git: it contains
site-specific settings and secrets. Run the terminal configuration wizard as
the account that will own the checkout and run Gunicorn:

```bash
python3 tools/configure.py
```

It uses Python 3.10+ and the standard library, so it works before the virtual
environment or runtime dependencies are installed. Choose a school or
classic Unix layout, enter LDAP and administrator settings, configure exports,
and review the sanity checks. The bind password is entered without echoing,
a random Flask secret is generated, and the new configuration starts in
TEST MODE. The wizard saves atomically with mode 600 and **never overwrites
an existing config.py**. It does not create directories, install dependencies,
contact LDAP or start a service.

Check an existing configuration without changing its contents or permissions:

```bash
python3 tools/configure.py --check
```

An optional read-only LDAP check is available after installing dependencies:

```bash
venv/bin/python tools/configure.py --check --test-ldap
```

The LDAP check verifies the bind and reads only the user/group base entries.
Use LDAPS with a trusted certificate. For an existing private-network
plaintext LDAP installation, explicitly add `--allow-plaintext-ldap` if you
accept that bind credentials travel without TLS. The wizard and normal
installer never perform this network check.

Use `--config /path/to/private/trial_config.py` to create or check a separate
file without disturbing your live configuration. Keep trial files outside
the repository (or explicitly ignored); they contain real secrets if you
enter them. The program runs on Linux/WSL using a Linux filesystem; Windows
administrators can use PowerShell SSH to the Linux server. Native Windows ACL
handling is not implemented. Only check trusted, owner-controlled Python
configuration files, since evaluating `config.py` runs its expressions.

The manual method remains supported for site-specific/custom Python settings:
copy `config_example.py` or `config_school.py` to a **new** `config.py` with
mode 600, edit it, then run `--check`. Never overwrite an existing configuration.
Run `./install.sh` as the service account afterwards (or `./install.sh --dev`
to include QA tools). It uses the same static checks, correcting the local
configuration's permissions to mode 600 before reading it.

## Account provisioning exports

All optional provisioning files share a base directory and common email
domains. The example configuration files explicitly define every derived path
and domain, with commented examples for overrides.

```python
from pathlib import Path

EMAIL_BASE_DOMAIN = "example.org"
STAFF_EMAIL_DOMAIN = EMAIL_BASE_DOMAIN
STUDENT_EMAIL_DOMAIN = f"students.{EMAIL_BASE_DOMAIN}"
SITE_STATE = "NSW"
SITE_COUNTRY = "Australia"

EXPORT_BASE_DIR = Path("/var/lib/ldap_admin_flask/exports")
EXPORT_ACCOUNTS_ENABLED = True
EXPORT_ACCOUNTS_DIR = EXPORT_BASE_DIR / "accounts"
EXPORT_ZIMBRA_ENABLED = False
EXPORT_ZIMBRA_DIR = EXPORT_BASE_DIR / "zimbra"
EXPORT_TEAMS_ENABLED = False
EXPORT_TEAMS_DIR = EXPORT_BASE_DIR / "teams"
EXPORT_ZIMBRA_STAFF_DOMAIN = STAFF_EMAIL_DOMAIN
EXPORT_ZIMBRA_STUDENT_DOMAIN = STUDENT_EMAIL_DOMAIN
EXPORT_TEAMS_STAFF_DOMAIN = STAFF_EMAIL_DOMAIN
EXPORT_TEAMS_STUDENT_DOMAIN = STUDENT_EMAIL_DOMAIN
EXPORT_ZIMBRA_STAFF_SCRIPT = EXPORT_ZIMBRA_DIR / "zimbra_staff.sh"
EXPORT_ZIMBRA_STUDENT_SCRIPT = EXPORT_ZIMBRA_DIR / "zimbra_students.sh"
```

Enable only the desired exporters. The account CSV uses the common email
domains; Zimbra and Teams may override their respective domains independently.
Create the base directory with mode 700 and ownership matching the Gunicorn
service user, for example (replace `ldap-admin` with your service account):

```bash
sudo install -d -m 700 -o ldap-admin /var/lib/ldap_admin_flask/exports
```

The app creates private subdirectories, CSVs (mode 600), and executable Zimbra
scripts (mode 700). Writes are serialized across Gunicorn workers. New output
directories must be mode 700; unsafe files or directories are rejected, and
the administrator is warned without falsely reporting LDAP creation failure.
These are server-side exports, not a public download directory.

### Upgrading an existing configuration

Do not overwrite your private `config.py` with an example. Old settings still
work, including `NEW_USERS_AUDIT_DIR`, `ZIMBRA_*_SCRIPT`, `ZIMBRA_*_DOMAIN`,
and `TEAMS_EXPORT_DIR` / `TEAMS_*_DOMAIN` / location settings. They retain their
existing paths and old enablement rules until you explicitly migrate:

- Account CSVs remain enabled unless explicitly disabled.
- Legacy Zimbra requires both old script paths; Teams requires the old
  directory setting. Merely defining the new base directory does not enable
  either optional exporter.
- New explicit settings take precedence over their legacy counterparts;
  legacy destinations are retained when only the common base changes.
- The two common domains are used for the account CSV; explicit service
  domain overrides (new, then legacy) are used by that service.
- For older Zimbra settings, explicitly configure the actual mail domains;
  the previous implicit Lorien-specific fallback is no longer used.

For legacy audit/Zimbra paths, existing service-owned directories with
owner access and no group/other write permission (e.g. mode 750) remain
accepted. Service-owned existing output files are tightened to mode 600
(CSV) or 700 (script) before an append. This may remove group access to
older files. Teams retains its previous strict permission checks.
Symlinks, hard-linked files and unsafe directory permissions are rejected.
Existing directories are not silently chmodded, and no old files are moved
or scanned. Secure and archive them yourself when migrating. For the new
settings, prepare the chosen destination and any existing files with the
required private permissions before enabling exports.

### Microsoft 365 / Teams provisioning

Set `EXPORT_TEAMS_ENABLED = True` and configure the common domains,
or override `EXPORT_TEAMS_STAFF_DOMAIN` and `EXPORT_TEAMS_STUDENT_DOMAIN`.
Restart the service after updating the configuration. No Microsoft
credentials or API connection are required.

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
check the log and recover the records from the original protected account CSV
(if enabled and successfully written) without trying to create the LDAP user again.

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
