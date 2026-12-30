"""The two apps must run as installed packages outside the checkout working directory."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_apps_import_without_repository_pythonpath(tmp_path):
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import household; import receptionist; "
            "from receptionist.bootstrap import DEFAULT_CONFIG, load_json, validate_config; "
            "assert validate_config(load_json(DEFAULT_CONFIG)) == []",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_receptionist_cli_runs_outside_checkout(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "receptionist",
            "--suite",
            "--interpreter",
            "rules",
            "--report",
            str(tmp_path / "offline"),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "offline.json").is_file()


def test_legacy_bootstrap_command_still_works(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate_bootstrap.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
