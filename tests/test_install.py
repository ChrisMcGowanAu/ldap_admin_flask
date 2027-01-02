import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

VALID_CONFIG = """
FLASK_SECRET_KEY = "a-test-secret-that-is-not-a-real-credential-123"
LDAP_SERVER_URI = "ldap://localhost"
LDAP_BIND_DN = "cn=admin,dc=test"
LDAP_BIND_PASSWORD = "test-only-password"
LDAP_USER_BASE_DN = "ou=people,dc=test"
LDAP_GROUP_BASE_DN = "ou=groups,dc=test"
LDAP_USER_DN_TEMPLATE = "cn={cn},{base_dn}"
DEFAULT_LOGIN_SHELL = "/bin/bash"
ADMIN_UID_ALLOWLIST = ["testadmin"]
TEST_MODE = True
STAFF_GID_NUMBER = 500
STAFF_GROUP_CN = "staff"
UID_BASE_NUMBER = 20000
CLASS_OPTIONS = {}
DEFAULT_CLASS_OPTION = "Staff"
EXPORT_ACCOUNTS_ENABLED = False
EXPORT_ZIMBRA_ENABLED = False
EXPORT_TEAMS_ENABLED = False
"""


@pytest.fixture
def checkout(tmp_path):
    source = Path(__file__).resolve().parents[1] / "install.sh"
    shutil.copyfile(source, tmp_path / "install.sh")
    (tmp_path / "config_example.py").write_text("EXAMPLE = True\n", encoding="utf-8")
    for module in ("config_validation.py", "export_config.py"):
        shutil.copyfile(source.parent / module, tmp_path / module)
    (tmp_path / "config_school.py").write_text("SCHOOL = True\n", encoding="utf-8")
    shutil.copytree(source.parent / "wordlists", tmp_path / "wordlists")
    (tmp_path / "requirements.locked.txt").touch()
    (tmp_path / "requirements-dev.txt").touch()

    # Stub dependency installation and smoke/QA checks; never use the network.
    bin_dir = tmp_path / "venv" / "bin"
    bin_dir.mkdir(parents=True)
    python = bin_dir / "python"
    python.write_text(
        '#!/bin/bash\nprintf "%s\\n" "$*" >> calls.log\nexit "${FAIL_PIP:-0}"\n',
        encoding="utf-8",
    )
    python.chmod(0o700)

    tools = tmp_path / "tools"
    tools.mkdir()
    shutil.copyfile(source.parent / "tools/configure.py", tools / "configure.py")
    for name in ("smoke_imports", "qa"):
        (tools / f"{name}.sh").write_text(f"echo {name} >> calls.log\n", encoding="utf-8")
    return tmp_path


def run_install(checkout, *args, **env):
    return subprocess.run(
        ["bash", str(checkout / "install.sh"), *args],
        cwd=checkout.parent,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("kind", ["missing", "symlink", "example", "invalid", "invalid_settings"])
def test_invalid_config_stops_before_installing(checkout, kind):
    config = checkout / "config.py"
    if kind == "symlink":
        config.symlink_to(checkout / "config_example.py")
    elif kind == "example":
        shutil.copyfile(checkout / "config_example.py", config)
    elif kind == "invalid":
        config.write_text("invalid =\n", encoding="utf-8")
    elif kind == "invalid_settings":
        config.write_text(
            VALID_CONFIG.replace("TEST_MODE = True", "TEST_MODE = 123"), encoding="utf-8"
        )

    result = run_install(checkout)

    assert result.returncode != 0
    assert not (checkout / "calls.log").exists()


@pytest.mark.parametrize("dev", [False, True])
def test_install_protects_config_and_preserves_content(checkout, dev):
    config = checkout / "config.py"
    config.write_text(VALID_CONFIG, encoding="utf-8")
    config.chmod(0o644)

    result = run_install(checkout, *(["--dev"] if dev else []))

    assert result.returncode == 0, result.stderr
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert config.read_text(encoding="utf-8") == VALID_CONFIG
    calls = (checkout / "calls.log").read_text(encoding="utf-8").splitlines()
    expected = ["-m pip install -r requirements.locked.txt", "-m pip check", "smoke_imports"]
    if dev:
        expected += [
            "-m pip install -r requirements.locked.txt -r requirements-dev.txt",
            "-m pip check",
            "qa",
        ]
    assert calls == expected


def test_failed_pip_stops_before_smoke_checks(checkout):
    (checkout / "config.py").write_text(VALID_CONFIG, encoding="utf-8")

    result = run_install(checkout, FAIL_PIP="1")

    assert result.returncode != 0
    calls = (checkout / "calls.log").read_text(encoding="utf-8").splitlines()
    assert calls == ["-m pip install -r requirements.locked.txt"]
