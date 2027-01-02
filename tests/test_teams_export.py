import codecs
import csv
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import teams_export


class TeamsExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "teams"
        # Exercise a genuinely legacy configuration, independent of the
        # current example config.py used by CI.
        settings = patch.object(
            teams_export,
            "config",
            SimpleNamespace(
                STAFF_GID_NUMBER=500,
                TEAMS_EXPORT_DIR=str(self.directory),
                TEAMS_STUDENT_DOMAIN="students.example.org",
                TEAMS_STAFF_DOMAIN="example.org",
                TEAMS_STATE_OR_PROVINCE="NSW",
                TEAMS_COUNTRY_OR_REGION="Australia",
            ),
        )
        settings.start()
        self.addCleanup(settings.stop)

    def export(self, **overrides):
        args = {
            "username": "alice",
            "given_name": "Alícia",
            "family_name": "O'Brien, Jr.",
            "display_name": 'Alícia "Ali" O\'Brien, Jr.',
            "password": 'Test, "password"?',
            "class_key": "Class 7",
            "gid_number": 2032,
        }
        args.update(overrides)
        teams_export.append_teams_exports(**args)

    def rows(self, name):
        file = self.directory / name
        with file.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.reader(stream))

    def test_exact_format_and_private_permissions(self):
        self.export()
        users = self.directory / "teams_users_class2032.csv"
        passwords = self.directory / "teams_passwords_class2032.csv"
        expected_header = [
            "Username",
            "First name",
            "Last name",
            "Display name",
            "Job title",
            "Department",
            "Office number",
            "Office phone",
            "Mobile phone",
            "Fax",
            "Alternate email address",
            "Address",
            "City",
            "State or province",
            "ZIP or postal code",
            "Country or region",
        ]
        self.assertEqual(
            self.rows(users.name),
            [
                expected_header,
                [
                    "alice@students.example.org",
                    "Alícia",
                    "O'Brien, Jr.",
                    'Alícia "Ali" O\'Brien, Jr.',
                    *([" "] * 9),
                    "NSW",
                    " ",
                    "Australia",
                ],
            ],
        )
        self.assertEqual(
            self.rows(passwords.name),
            [
                ["upn", "newpassword"],
                ["alice@students.example.org", 'Test, "password"?'],
            ],
        )
        for file in (users, passwords):
            self.assertTrue(file.read_bytes().startswith(codecs.BOM_UTF8))
            self.assertTrue(file.read_bytes().endswith(b"\r\n"))
            self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)

    def test_append_and_staff_class_separation(self):
        self.export()
        self.export(username="bob")
        self.export(username="carol", class_key="Class 8", gid_number=2031)
        self.export(username="david", class_key="Staff", gid_number=500)
        self.assertEqual(len(self.rows("teams_users_class2032.csv")), 3)
        self.assertEqual(len(self.rows("teams_passwords_class2032.csv")), 3)
        self.assertEqual(
            self.rows("teams_passwords_class2031.csv")[1][0], "carol@students.example.org"
        )
        self.assertEqual(self.rows("teams_users_staff.csv")[1][0], "david@example.org")
        self.assertEqual(self.rows("teams_passwords_staff.csv")[1][0], "david@example.org")
        for file in self.directory.glob("*.csv"):
            self.assertEqual(file.read_bytes().count(codecs.BOM_UTF8), 1)

    def test_rollover(self):
        with patch.object(teams_export, "MAX_USERS", 2):
            for username in ("one", "two", "three"):
                self.export(username=username)
        self.assertEqual(len(self.rows("teams_users_class2032.csv")), 3)
        self.assertEqual(len(self.rows("teams_passwords_class2032.csv")), 3)
        self.assertEqual(
            self.rows("teams_users_class2032_part2.csv")[1][0], "three@students.example.org"
        )
        self.assertEqual(
            self.rows("teams_passwords_class2032_part2.csv")[1][0], "three@students.example.org"
        )

    def test_disabled_does_not_create_directory(self):
        with patch.object(teams_export.config, "TEAMS_EXPORT_DIR", None):
            self.export()
        self.assertFalse(self.directory.exists())

    def test_requires_configured_domain(self):
        with patch.object(teams_export.config, "TEAMS_STUDENT_DOMAIN", None):
            with self.assertRaises(teams_export.TeamsExportError):
                self.export()
        self.assertFalse(self.directory.exists())

    def test_rejects_unprotected_directory(self):
        self.directory.mkdir(mode=0o755)
        self.directory.chmod(0o755)
        with self.assertRaises(teams_export.TeamsExportError):
            self.export()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_rejects_existing_world_readable_password_file(self):
        self.export()
        passwords = self.directory / "teams_passwords_class2032.csv"
        passwords.chmod(0o644)
        prior_data = passwords.read_bytes()
        with self.assertRaises(teams_export.TeamsExportError):
            self.export(username="bob")
        self.assertEqual(passwords.read_bytes(), prior_data)
        self.assertEqual(len(self.rows("teams_users_class2032.csv")), 2)

    def test_rejects_symlink(self):
        self.directory.mkdir(mode=0o700)
        other = Path(self.temp.name) / "other"
        other.write_text("leave unchanged")
        (self.directory / "teams_passwords_class2032.csv").symlink_to(other)
        with self.assertRaises(OSError):
            self.export()
        self.assertEqual(other.read_text(), "leave unchanged")

    def test_rejects_unpaired_files(self):
        self.export()
        (self.directory / "teams_users_class2032.csv").unlink()
        with self.assertRaises(teams_export.TeamsExportError):
            self.export(username="bob")

    def test_rejects_duplicate_pending_username(self):
        self.export()
        with self.assertRaises(teams_export.TeamsExportError):
            self.export(username="Alice")
        self.assertEqual(len(self.rows("teams_passwords_class2032.csv")), 2)


if __name__ == "__main__":
    unittest.main()
