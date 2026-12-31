import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def checkout(tmp_path):
    source = Path(__file__).resolve().parents[1] / "install.sh"
    shutil.copyfile(source, tmp_path / "install.sh")
    (tmp_path / "config_example.py").write_text("EXAMPLE = True\n", encoding="utf-8")
    (tmp_path / "config_school.py").write_text("SCHOOL = True\n", encoding="utf-8")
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


@pytest.mark.parametrize("kind", ["missing", "symlink", "example", "invalid"])
def test_invalid_config_stops_before_installing(checkout, kind):
    config = checkout / "config.py"
    if kind == "symlink":
        config.symlink_to(checkout / "config_example.py")
    elif kind == "example":
        shutil.copyfile(checkout / "config_example.py", config)
    elif kind == "invalid":
        config.write_text("invalid =\n", encoding="utf-8")

    result = run_install(checkout)

    assert result.returncode != 0
    assert not (checkout / "calls.log").exists()


@pytest.mark.parametrize("dev", [False, True])
def test_install_protects_config_and_preserves_content(checkout, dev):
    config = checkout / "config.py"
    config.write_text("SITE = 'local'\n", encoding="utf-8")
    config.chmod(0o644)

    result = run_install(checkout, *(["--dev"] if dev else []))

    assert result.returncode == 0, result.stderr
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert config.read_text(encoding="utf-8") == "SITE = 'local'\n"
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
    (checkout / "config.py").write_text("SITE = 'local'\n", encoding="utf-8")

    result = run_install(checkout, FAIL_PIP="1")

    assert result.returncode != 0
    calls = (checkout / "calls.log").read_text(encoding="utf-8").splitlines()
    assert calls == ["-m pip install -r requirements.locked.txt"]
