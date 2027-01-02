import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from config_validation import ConfigFileError, evaluate_config, load_config, validate_config
from tools import configure

ROOT = Path(__file__).resolve().parents[1]


def sample_settings():
    source = (ROOT / "config_school.py").read_text()
    source = configure.replace_assignments(
        source,
        {
            "FLASK_SECRET_KEY": repr("test-fixture-random-secret-at-least-32"),
            "LDAP_BIND_PASSWORD": repr("test-only-password"),
            "EXPORT_ACCOUNTS_ENABLED": "False",
        },
    )
    return source


def test_read_only_checks_and_redaction(tmp_path, capsys):
    path = tmp_path / "config.py"
    original = sample_settings()
    path.write_text(original)
    path.chmod(0o600)
    assert configure.main(["--check", "--config", str(path)]) == 0
    out = capsys.readouterr()
    assert "test-only-password" not in out.out + out.err
    assert "test-fixture-random-secret" not in out.out + out.err
    assert path.read_text() == original
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert list(tmp_path.iterdir()) == [path]


def test_protect_config_only_when_explicitly_requested(tmp_path):
    path = tmp_path / "config.py"
    path.write_text(sample_settings())
    path.chmod(0o644)
    assert configure.main(["--check", "--config", str(path)]) == 1
    assert stat.S_IMODE(path.stat().st_mode) == 0o644
    assert configure.main(["--check", "--fix-permissions", "--config", str(path)]) == 0
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_rejects_symlink_and_hardlink(tmp_path):
    path = tmp_path / "config.py"
    path.write_text(sample_settings())
    path.chmod(0o644)
    link = tmp_path / "link.py"
    link.symlink_to(path)
    with pytest.raises(ConfigFileError):
        load_config(link, fix_permissions=True)
    link.unlink()
    link.hardlink_to(path)
    with pytest.raises(ConfigFileError):
        load_config(path, fix_permissions=True)
    assert stat.S_IMODE(path.stat().st_mode) == 0o644


def test_syntax_and_runtime_errors_never_print_credentials(tmp_path, capsys):
    path = tmp_path / "config.py"
    for source in (
        "PASSWORD = 'my-private-password'\ninvalid = ",
        "print('my-private-password')\nraise ValueError('my-private-password')",
    ):
        path.write_text(source)
        path.chmod(0o600)
        assert configure.main(["--check", "--config", str(path)]) == 1
        result = capsys.readouterr()
        assert "my-private-password" not in result.out + result.err


def test_wizard_school_defaults_and_all_export_overrides(tmp_path, monkeypatch, capsys):
    answers = iter(
        [
            "",
            "ldaps://ldap.test.edu",
            "dc=test,dc=edu",
            "",
            "",
            "",
            "y",
            "admin1,admin2",
            "500",
            "staff",
            "20000",
            "",
            "",
            "n",
            "/schoolNet",
            "y",
            "7",
            "12",
            "1",
            "",
            "3",
            "3",
            "y",
            "y",
            "y",
            str(tmp_path / "exports"),
            "test.edu",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "tenant.example.org",
            "",
            "NSW",
            "Australia",
            "y",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    monkeypatch.setattr(configure.getpass, "getpass", lambda prompt: "test '\\ unusual password")
    path = tmp_path / "config.py"
    assert configure.main(["--config", str(path)]) == 0
    cfg = load_config(path)
    assert cfg.LDAP_BIND_DN == "cn=admin,dc=test,dc=edu"
    assert cfg.LDAP_USER_DN_TEMPLATE == "uid={uid},{base_dn}"
    assert cfg.LDAP_BIND_PASSWORD == "test '\\ unusual password"
    assert cfg.ADMIN_UID_ALLOWLIST == ["admin1", "admin2"]
    assert cfg.TEST_MODE is True
    assert cfg.EXPORT_ACCOUNTS_ENABLED and cfg.EXPORT_ZIMBRA_ENABLED and cfg.EXPORT_TEAMS_ENABLED
    assert cfg.EXPORT_TEAMS_STAFF_DOMAIN == "tenant.example.org"
    assert cfg.EXPORT_TEAMS_STUDENT_DOMAIN == "students.test.edu"
    assert cfg.SITE_STATE == "NSW" and cfg.SITE_COUNTRY == "Australia"
    assert len(cfg.FLASK_SECRET_KEY) >= 32
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not (tmp_path / "exports").exists()
    assert "unusual password" not in capsys.readouterr().out
    assert "# EXPORT_TEAMS_DIR = Path" in path.read_text()
    assert list(tmp_path.iterdir()) == [path]


def test_existing_target_and_atomic_save_refuse_overwrite(tmp_path, monkeypatch):
    target = tmp_path / "config.py"
    target.write_text("original")
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("should not prompt"))
    assert configure.main(["--config", str(target)]) == 1
    with pytest.raises(ConfigFileError, match="not been overwritten"):
        configure.save_new_config(target, "new")
    assert target.read_text() == "original"
    assert list(tmp_path.iterdir()) == [target]


def test_cancel_before_save_leaves_no_file(tmp_path, monkeypatch):
    target = tmp_path / "config.py"
    monkeypatch.setattr(configure, "build_config", sample_settings)
    monkeypatch.setattr(configure, "yes", lambda *args: False)
    assert configure.main(["--config", str(target)]) == 1
    assert not target.exists()


def test_checker_rejects_invalid_class_mapping_and_export_flag(tmp_path):
    cfg = evaluate_config(sample_settings(), tmp_path / "config.py")
    cfg.CLASS_OPTIONS = {"Class 7": {"gidNumber": 500}, "Class 8": {"gidNumber": 500}}
    cfg.EXPORT_TEAMS_ENABLED = "False"
    failures = {c.name for c in validate_config(cfg) if c.status == "FAIL"}
    assert "Class/GID mapping" in failures
    assert "Teams export" in failures


def test_empty_allowlist_and_live_mode_warn_not_crash(tmp_path):
    cfg = evaluate_config(sample_settings(), tmp_path / "config.py")
    cfg.ADMIN_UID_ALLOWLIST = []
    cfg.TEST_MODE = False
    warnings = {c.name for c in validate_config(cfg) if c.status == "WARN"}
    assert {"Administrator access", "TEST_MODE safety"} <= warnings


def test_ldap_check_requires_explicit_plaintext_permission():
    cfg = SimpleNamespace(LDAP_SERVER_URI="ldap://localhost")
    assert configure.test_ldap(cfg)[0].status == "FAIL"


def test_ldap_check_is_bind_and_two_read_only_searches(monkeypatch):
    import ldap3

    connection = Mock()
    connection.bind.return_value = True
    connection.result = {"result": 0}
    connection.entries = [object()]
    factory = Mock(return_value=connection)
    monkeypatch.setattr(ldap3, "Connection", factory)
    monkeypatch.setattr(ldap3, "Server", Mock())
    cfg = SimpleNamespace(
        LDAP_SERVER_URI="ldaps://ldap.test.edu",
        LDAP_BIND_DN="cn=admin,dc=test",
        LDAP_BIND_PASSWORD="test-only",
        LDAP_USER_BASE_DN="ou=people,dc=test",
        LDAP_GROUP_BASE_DN="ou=groups,dc=test",
    )
    assert all(check.status == "PASS" for check in configure.test_ldap(cfg))
    assert factory.call_args.kwargs["read_only"] is True
    assert connection.search.call_count == 2
    connection.unbind.assert_called_once()
    connection.modify.assert_not_called()
    connection.add.assert_not_called()


def test_wizard_classic_unix_staff_only(tmp_path, monkeypatch):
    answers = iter(
        [
            "n",
            "ldap://localhost",
            "dc=local",
            "",
            "",
            "",
            "n",
            "operator",
            "",
            "",
            "",
            "",
            "",
            "n",
            "/home",
            "n",
            "",
            "",
            "n",
            "n",
            "n",
            "y",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(configure.getpass, "getpass", lambda _: "test-only")
    target = tmp_path / "config.py"
    assert configure.main(["--config", str(target)]) == 0
    cfg = load_config(target)
    assert cfg.HOME_STYLE == "classic_unix"
    assert not cfg.CLASS_OPTIONS and cfg.DEFAULT_CLASS_OPTION == "Staff"
    assert (
        not cfg.EXPORT_ACCOUNTS_ENABLED
        and not cfg.EXPORT_ZIMBRA_ENABLED
        and not cfg.EXPORT_TEAMS_ENABLED
    )


def test_configure_cancelled_input_does_not_write(tmp_path, monkeypatch):
    def cancelled(_prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", cancelled)
    path = tmp_path / "config.py"
    assert configure.main(["--config", str(path)]) == 1
    assert not path.exists()
