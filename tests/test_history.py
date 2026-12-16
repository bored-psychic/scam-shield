import pytest

from _history import commit_state

MADE_UP = "deadbeef" * 5


def test_made_up_commit_is_absent():
    assert commit_state(MADE_UP) == "absent"


def test_head_is_present_or_unknown():
    assert commit_state("HEAD") == "present or unknown"


def test_folder_that_is_not_a_repository_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert commit_state(MADE_UP, root=tmp_path) == "present or unknown"


def test_missing_git_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert commit_state(MADE_UP) == "present or unknown"
