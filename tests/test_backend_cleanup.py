"""The test setup itself, and the one script that needs a commit this repository no longer has. No data file is read."""
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

import textprep_drift  # noqa: E402
from conftest import SHELL_KEYS  # noqa: E402


def test_keys_from_the_shell_do_not_reach_the_tests():
    assert "SAFE_BROWSING_KEY" in SHELL_KEYS
    assert [k for k in SHELL_KEYS if k in os.environ] == []


def test_plain_pytest_collects_only_the_tests_folder():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert config["tool"]["pytest"]["ini_options"]["testpaths"] == ["tests"]


def unknown_commit(*cmd):
    raise subprocess.CalledProcessError(128, ["git", *cmd])


def test_the_drift_script_reads_the_frozen_copy_when_git_has_no_such_commit(monkeypatch):
    monkeypatch.setattr(textprep_drift, "git", unknown_commit)
    df = pd.DataFrame({"text": ["hello world, your OTP is <OTP>", "pay to rajesh.trade88@ybl now"], "source": "a", "split": "val"})
    assert textprep_drift.drift(df, ["a"]) == {"a": {"rows": 2, "changed": 1}}   # the old code read 'rajesh.trade' as a link


def test_the_drift_script_still_fails_on_any_other_unknown_commit(monkeypatch):
    monkeypatch.setattr(textprep_drift, "git", unknown_commit)
    with pytest.raises(subprocess.CalledProcessError):
        textprep_drift.old_source("abc1234", "pii.py")
