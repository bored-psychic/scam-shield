"""Is a commit some test reads with `git show` in this repository at all? (history reset 2026-12-16, BUGS.md)"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def commit_state(commit, root=ROOT):
    """"absent" only when git works in `root` and says it has no such commit; "present or unknown" otherwise."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True).returncode

    try:
        if git("rev-parse", "--git-dir") == 0 and git("cat-file", "-e", f"{commit}^{{commit}}") != 0:
            return "absent"
    except OSError:   # no git to ask
        pass
    return "present or unknown"
