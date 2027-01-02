"""
Example configuration for the LDAP Admin Flask application.

Run python3 tools/configure.py, or copy this file to config.py and edit it for your site.
Validate an existing configuration with python3 tools/configure.py --check.

Important:
- Do not commit your real config.py to Git.
- config.py may contain LDAP bind passwords, Flask secrets, internal paths,
  and site-specific policy choices.
- The public/default settings below favour a simple Classic Unix setup.
"""

from __future__ import annotations

import datetime
import stat
from pathlib import Path, PurePosixPath
from typing import Any

# -----------------------------------------------------------------------------
# Flask / application behaviour
# -----------------------------------------------------------------------------

# Generate a real secret for production, for example:
#   python3 - <<'PY'
#   import secrets
#   print(secrets.token_urlsafe(48))
#   PY
FLASK_SECRET_KEY = "change-me-generate-a-random-secret"

# Safe default for a new installation. In TEST_MODE the tool should preview
# changes without modifying LDAP.
TEST_MODE = True

LOG_FILE = "/var/log/ldap_admin_tool.log"

# Only these usernames may log into the admin UI. Leave empty only on a private
# test instance where every successful LDAP bind is allowed to administer users.
ADMIN_UID_ALLOWLIST = ["adminuser", "admin"]


# -----------------------------------------------------------------------------
# Student password generation
# -----------------------------------------------------------------------------

# Style used when the UI or bulk import asks for a "kid" password.
#   "passphrase" - three short words + three digits + ? (~40 bits)
#   "legacy"     - old adjective+noun+number scheme (~17 bits)
KID_PASSWORD_STYLE = "passphrase"

# Number of words in a passphrase. 3 is easier to type; 4 gives about 50 bits
# with three digits and is preferred where stronger passwords are needed.
KID_PASSWORD_WORDS = 3

# Number of trailing digits. Keep three digits for the shorter default.
KID_PASSWORD_DIGITS = 3


# -----------------------------------------------------------------------------
# LDAP connection / directory layout
# -----------------------------------------------------------------------------

LDAP_SERVER_URI = "ldap://ldap.example.org"
LDAP_BASE_DN = "dc=example,dc=org"
LDAP_BIND_DN = f"cn=admin,{LDAP_BASE_DN}"
LDAP_BIND_PASSWORD = "change-me"

LDAP_USER_BASE_DN = f"ou=people,{LDAP_BASE_DN}"
LDAP_GROUP_BASE_DN = f"ou=groups,{LDAP_BASE_DN}"
# Override the derived DNs individually if your directory layout differs.

# DN template used when creating new users.
#
# Many newer LDAP deployments prefer uid-based DNs, for example:
#   LDAP_USER_DN_TEMPLATE = "uid={uid},{base_dn}"
#
# Some older OpenLDAP deployments use full-name/CN based DNs, for example:
#   LDAP_USER_DN_TEMPLATE = "cn={cn},{base_dn}"
#
# Use the template matching your existing directory tree.
LDAP_USER_DN_TEMPLATE = "cn={cn},{base_dn}"

DEFAULT_LOGIN_SHELL = "/bin/bash"


# -----------------------------------------------------------------------------
# Numeric IDs / primary groups
# -----------------------------------------------------------------------------

# New uidNumber allocation starts at this value unless higher existing values
# are already present.
UID_BASE_NUMBER = 20000

# Staff primary group.
STAFF_GID_NUMBER = 500
STAFF_GROUP_CN = "staff"


# -----------------------------------------------------------------------------
# Home directory style
# -----------------------------------------------------------------------------
#
# HOME_STYLE controls how the app calculates LDAP homeDirectory values.
#
# classic_unix:
#   All users get:
#     /home/{username}
#
# graduation_year_group:
#   Useful for schools that organise student home directories by graduation
#   year, class group, or year group.
#
#   Staff:
#     {GRAD_YEAR_STAFF_HOME_BASE}/{username}
#
#   Students:
#     {GRAD_YEAR_CLASSES_HOME_BASE}/{GRAD_YEAR_CLASS_DIR_TEMPLATE}/{username}
#
#   Example:
#     /schoolNet/staff/teacher1
#     /schoolNet/classes/class2029/alices
#
# Valid values:
#   "classic_unix"
#   "graduation_year_group"
#
# For general use
# HOME_STYLE = "classic_unix"
# For Schools
HOME_STYLE = "graduation_year_group"

# Used when HOME_STYLE = "classic_unix".
CLASSIC_UNIX_HOME_BASE = "/home"

# Used when HOME_STYLE = "graduation_year_group".
# These paths are Unix LDAP homeDirectory values, even when editing the
# configuration from Windows.
HOME_BASE_DIR = PurePosixPath("/schoolNet")
GRAD_YEAR_STAFF_HOME_BASE = HOME_BASE_DIR / "staff"
GRAD_YEAR_CLASSES_HOME_BASE = HOME_BASE_DIR / "classes"
# GRAD_YEAR_CLASSES_HOME_BASE = PurePosixPath("/another/classes")
GRAD_YEAR_CLASS_DIR_TEMPLATE = "class{gidNumber}"

# Create home directories on the filesystem when creating users. This only works
# when the Flask/Gunicorn service account has suitable permissions, or when the
# path is mounted with permissions that allow creation.
CREATE_HOME_DIR = True
HOME_DIR_MODE = stat.S_IRWXU


# -----------------------------------------------------------------------------
# Class / graduation-year group options
# -----------------------------------------------------------------------------
#
# These options are shown in the New User and Check/Edit User screens.
# The key, e.g. "Class 12", is what forms submit as class_key.
# gidNumber becomes the user's primary gidNumber.
#
# For HOME_STYLE = "graduation_year_group", the gidNumber may also be used to
# create the class directory name, e.g. gidNumber 2029 -> class2029.
#
# The Staff option is handled separately by STAFF_GID_NUMBER and STAFF_GROUP_CN.

ACADEMIC_YEAR_START_MONTH = 1
MIN_CLASS = 7
MAX_CLASS = 12
DEFAULT_CLASS_OPTION = "Class 12"
CLASS_GROUP_CN_TEMPLATE = "class{gidNumber}"


def get_academic_year(today: datetime.date | None = None) -> int:
    """Return the academic year used for graduation-year calculations."""
    if today is None:
        today = datetime.date.today()

    year = today.year
    if today.month < ACADEMIC_YEAR_START_MONTH:
        year -= 1
    return year


def generate_class_options(
    today: datetime.date | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Build the class/graduation-year mapping.

    Example when academic_year is 2026:
      Class 12 -> gidNumber 2026 -> home_subdir class2026
      Class 11 -> gidNumber 2027 -> home_subdir class2027
    """
    academic_year = get_academic_year(today=today)
    options: dict[str, dict[str, Any]] = {}

    for class_num in range(MAX_CLASS, MIN_CLASS - 1, -1):
        graduation_year = academic_year + (MAX_CLASS - class_num)
        key = f"Class {class_num}"
        options[key] = {
            "gidNumber": graduation_year,
            # Kept for older templates/reports and for display purposes.
            "home_subdir": f"class{graduation_year}",
            "description": f"Graduating class of {graduation_year}",
        }

    return options


CLASS_OPTIONS = generate_class_options()


# -----------------------------------------------------------------------------
# Organisation / shared email domains
# -----------------------------------------------------------------------------
EMAIL_BASE_DOMAIN = "example.org"
STAFF_EMAIL_DOMAIN = EMAIL_BASE_DOMAIN
STUDENT_EMAIL_DOMAIN = f"students.{EMAIL_BASE_DOMAIN}"
# STUDENT_EMAIL_DOMAIN = "pupils.example.org"

# Optional site location (used by Microsoft 365 imports).
SITE_STATE = ""  # e.g. "NSW"
SITE_COUNTRY = ""  # e.g. "Australia"


# -----------------------------------------------------------------------------
# Account provisioning exports
# -----------------------------------------------------------------------------
# All of these files may contain private information or plaintext passwords.
# Configure a local, service-owned directory (mode 700). Each exporter uses a
# derived directory by default; override an individual path if needed.
EXPORT_BASE_DIR = Path("/var/lib/ldap_admin_flask/exports")

# Account spreadsheet / new-user CSV (one file per staff or class cohort).
EXPORT_ACCOUNTS_ENABLED = True
EXPORT_ACCOUNTS_DIR = EXPORT_BASE_DIR / "accounts"
# EXPORT_ACCOUNTS_DIR = Path("/another/private/accounts")

# Zimbra shell script provisioning.
EXPORT_ZIMBRA_ENABLED = False
EXPORT_ZIMBRA_DIR = EXPORT_BASE_DIR / "zimbra"
# EXPORT_ZIMBRA_DIR = Path("/another/private/zimbra")

EXPORT_ZIMBRA_STAFF_DOMAIN = STAFF_EMAIL_DOMAIN
EXPORT_ZIMBRA_STUDENT_DOMAIN = STUDENT_EMAIL_DOMAIN
# EXPORT_ZIMBRA_STUDENT_DOMAIN = "mail.students.example.org"

EXPORT_ZIMBRA_STAFF_SCRIPT = EXPORT_ZIMBRA_DIR / "zimbra_staff.sh"
EXPORT_ZIMBRA_STUDENT_SCRIPT = EXPORT_ZIMBRA_DIR / "zimbra_students.sh"
# EXPORT_ZIMBRA_STAFF_SCRIPT = EXPORT_ZIMBRA_DIR / "staff_accounts.sh"

# Microsoft 365 / Teams provisioning (paired user/password CSVs).
EXPORT_TEAMS_ENABLED = False
EXPORT_TEAMS_DIR = EXPORT_BASE_DIR / "teams"
# EXPORT_TEAMS_DIR = Path("/another/private/teams")

EXPORT_TEAMS_STAFF_DOMAIN = STAFF_EMAIL_DOMAIN
EXPORT_TEAMS_STUDENT_DOMAIN = STUDENT_EMAIL_DOMAIN
# EXPORT_TEAMS_STAFF_DOMAIN = "example.onmicrosoft.com"

# File modes are enforced by the application: CSVs 600, executable scripts 700.
# Keep the directory and backups private. Changing EXPORT_BASE_DIR does not
# move existing files. Older config.py files remain supported; see README.


# -----------------------------------------------------------------------------
# Public config hygiene notes
# -----------------------------------------------------------------------------
#
# Do not commit real values for:
#   FLASK_SECRET_KEY
#   LDAP_BIND_PASSWORD
#   site-specific private domains/paths if sensitive
#   generated CSV/script output containing passwords
