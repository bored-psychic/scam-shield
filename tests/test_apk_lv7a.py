"""Lv7a inventory, output and lock checks using only invented filesystem inputs."""

import builtins
from datetime import datetime
import io
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys

import pytest

from scripts import apk_lv7_build_freeze_manifest as freeze


ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "a" * 40
HOLDOUT_SHA = "c" * 64


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)
    return path


def row(path, storage="Tracked", role="runtime", required="required"):
    return f"| `{path}` | {storage} | `{'0' * 64}` | new | {role} | {required} | Fixture reader. |\n"


def table(*rows):
    return (freeze.INVENTORY_HEADER + "\n|---|---|---|---|---|---|---|\n" + "".join(rows)).encode()


@pytest.fixture
def tree(tmp_path, monkeypatch):
    repo = tmp_path.resolve() / "repo"
    repo.mkdir()
    source = b'''raise AssertionError("The target runner must not execute")
PROOF_HELPERS = ("src/proof.py",)
INDIA_MODULES = (*PROOF_HELPERS,)
PROOF_MODULES = {"india": INDIA_MODULES, "wiring": (), "upload_api": ()}
'''
    write(repo, freeze.RUNNER, source)
    lv7 = freeze.runner_at(ROOT)
    write(repo, lv7.LEDGER, lv7.SCAFFOLD)
    write(repo, "src/proof.py", b"# proof\n")
    write(repo, "src/checker.py", b"# checker\n")
    write(repo, "data/reference/train.csv", b"synthetic train\n")
    names = ["data/reference/train.csv", *(f"{lv7.MEMBERSHIP_DIR}/{p}" for p in sorted(freeze.PROTECTED))]
    write(repo, freeze.CHECKLIST, table(row("src/checker.py"), *(
        row(path, "Git-ignored", "evaluation") for path in names)))
    tracked = {name: (repo / name).read_bytes() for name in (lv7.LEDGER, "src/proof.py", "src/checker.py")}

    def fixture_git(root, *args, phase="tag"):
        assert root == repo
        if args == ("rev-parse", "HEAD"):
            return PRODUCT.encode() + b"\n"
        if args == ("rev-parse", "--show-toplevel"):
            return os.fsencode(repo) + b"\n"
        if args[0] == "check-ignore":
            assert args[2] in names
            return args[2].encode() + b"\n"
        if args[:2] == ("cat-file", "blob"):
            commit, name = args[2].split(":", 1)
            assert commit == PRODUCT
            return tracked[name]
        if args[:2] == ("cat-file", "tag"):
            assert args[2] == f"refs/tags/{lv7.TAG}"
            digest = lv7.sha(tracked[lv7.MANIFEST])
            return f"object {PRODUCT}\ntype commit\n\nmanifest-sha256 {digest}\n".encode()
        if args[:2] == ("for-each-ref", "--format=%(refname)"):
            return b""
        pytest.fail(f"Unexpected Git operation {args}")

    monkeypatch.setattr(lv7, "git", fixture_git)
    monkeypatch.setattr(freeze, "runner_at", lambda root: lv7 if root == ROOT else pytest.fail("Wrong root"))
    return lv7, repo, tracked


def run_dry(repo, scratch, *, data=None):
    return freeze.main(["--repo-root", str(repo), "--data-root", str(data or repo),
                        "--dry-run", "--scratch", str(scratch), "--output", str(scratch / "draft.json")])


@pytest.mark.parametrize(("now", "admitted"), [
    ("2026-12-01T18:29:59+00:00", False),  # Before the cutoff day.
    ("2026-12-02T18:29:59+00:00", False),  # Still the build-finish day in IST.
    ("2026-12-02T18:30:00+00:00", True),
    ("2026-12-03T18:29:59+00:00", True),
    ("2026-12-03T18:30:00+00:00", False),
])
def test_freeze_and_lock_admission_on_scheduled_ist_day(now, admitted):
    lv7 = freeze.runner_at(ROOT)
    now = datetime.fromisoformat(now)
    if admitted:
        freeze.require_freeze_day(lv7, now)
    else:
        with pytest.raises(freeze.FreezeRefusal, match="scheduled"):
            freeze.require_freeze_day(lv7, now)


def test_dry_run_is_deterministic_and_uses_runner_proof_lists(tree, tmp_path, capsys):
    lv7, repo, _ = tree
    scratch = tmp_path.resolve() / "scratch"
    scratch.mkdir()
    assert run_dry(repo, scratch) == 0
    path = scratch / "draft.json"
    first = path.read_bytes()
    checks = scratch / Path(lv7.CHECKSUMS).name
    first_sums = checks.read_bytes()
    assert "Synthetic draft. Protected memberships and release admission were skipped." in capsys.readouterr().out
    manifest = lv7.strict_json(first)
    assert manifest.keys() == lv7.MANIFEST_KEYS
    assert manifest["dates"] == {"timezone": "Asia/Kolkata", "cutoff_utc": "2026-12-02T18:30:00Z",
                                 "scheduled_first_date": "2026-12-04", "fallback_first_date": "2026-12-05"}
    assert manifest["files"].keys() == {"data/reference/train.csv", "src/checker.py", "src/proof.py"}
    assert manifest["files"]["src/proof.py"]["reader"] == "Lv7b india proof"
    assert first_sums == freeze.checksum_bytes(manifest["files"])
    assert first_sums.endswith(b"\n")
    assert manifest["paths"]["checksums_sha256"] == lv7.sha(first_sums)

    path.unlink()
    checks.unlink()
    assert run_dry(repo, scratch) == 0
    assert path.read_bytes() == first
    assert checks.read_bytes() == first_sums


def test_dry_run_command_with_real_git_and_a_synthetic_tree(tmp_path):
    repo, scratch = (tmp_path.resolve() / name for name in ("synthetic-repo", "scratch"))
    repo.mkdir()
    scratch.mkdir()
    lv7 = freeze.runner_at(ROOT)
    write(repo, ".gitignore", b"/data/\n")
    write(repo, freeze.RUNNER, b'''raise AssertionError("Synthetic runner source is inert")
PROOF_MODULES = {"india": ("src/proof.py",), "wiring": (), "upload_api": ()}
''')
    write(repo, lv7.LEDGER, lv7.SCAFFOLD)
    write(repo, "src/proof.py", b"# Synthetic proof source\n")
    write(repo, "data/train.csv", b"invented bytes\n")
    write(repo, freeze.CHECKLIST, table(row("data/train.csv", "Git-ignored", "evaluation")))
    git_env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
               "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
               "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
               "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}

    def git(*args):
        subprocess.run(["/usr/bin/git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo, env=git_env, check=True)

    git("init", "-q", "--template=")
    git("add", "--", ".gitignore", freeze.RUNNER, lv7.LEDGER, "src/proof.py", freeze.CHECKLIST)
    git("commit", "-qm", "Temporary synthetic fixture")
    output = scratch / "draft.json"
    command = [sys.executable, "-I", "-B", "-S", str(ROOT / "scripts/apk_lv7_build_freeze_manifest.py"),
               "--repo-root", str(repo), "--data-root", str(repo), "--dry-run", "--scratch", str(scratch),
               "--output", str(output)]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(output.read_bytes())["files"].keys() == {"data/train.csv", "src/proof.py"}
    checksums = scratch / Path(lv7.CHECKSUMS).name
    verified = subprocess.run(["/usr/bin/shasum", "-a", "256", "-c", str(checksums)], cwd=repo,
                              capture_output=True, text=True)
    assert verified.returncode == 0, verified.stderr
    assert verified.stdout.splitlines() == ["data/train.csv: OK", "src/proof.py: OK"]
    (repo / lv7.CACHE_ROOT).mkdir(parents=True, mode=0o700)
    freeze.check_release_checkout(lv7, repo, repo)
    write(repo, "src/proof.py", b"# Dirty tracked input\n")
    with pytest.raises(ValueError, match="Tracked checkout differs"):
        freeze.check_release_checkout(lv7, repo, repo)


def test_malformed_inventory_refuses_instead_of_dropping_a_row(tree, tmp_path, capsys):
    _, repo, _ = tree
    scratch = tmp_path.resolve() / "scratch"
    scratch.mkdir()
    write(repo, freeze.CHECKLIST, table(row("src/checker.py"), row("src/bad.py", role="typo")))
    assert run_dry(repo, scratch) == 1
    assert "Malformed inventory row" in capsys.readouterr().err
    assert list(scratch.iterdir()) == []


@pytest.mark.parametrize("existing", ["draft.json", "apk_candidate_v1_files.sha256"])
def test_outputs_are_exclusive(tree, tmp_path, existing):
    _, repo, _ = tree
    scratch = tmp_path.resolve() / "scratch"
    scratch.mkdir()
    write(scratch, existing, b"keep me\n")
    assert run_dry(repo, scratch) == 1
    assert sorted(p.name for p in scratch.iterdir()) == [existing]
    assert (scratch / existing).read_bytes() == b"keep me\n"


def test_checksum_tool_passes_and_detects_changed_files(tree, tmp_path):
    lv7, repo, _ = tree
    one = tmp_path.resolve() / "one"
    two = tmp_path.resolve() / "two"
    one.mkdir()
    two.mkdir()
    assert run_dry(repo, one) == 0

    def verify():
        return subprocess.run(["/usr/bin/shasum", "-a", "256", "-c", str(one / Path(lv7.CHECKSUMS).name)],
                              cwd=repo, capture_output=True, text=True)

    assert verify().returncode == 0
    changed = "data/reference/train.csv"
    write(repo, changed, b"different synthetic bytes\n")
    result = verify()
    assert result.returncode == 1 and f"{changed}: FAILED" in result.stdout
    assert run_dry(repo, two) == 0
    before = json.loads((one / "draft.json").read_bytes())
    after = json.loads((two / "draft.json").read_bytes())
    assert before["files"][changed]["sha256"] != after["files"][changed]["sha256"]
    assert after["files"][changed]["bytes"] == len(b"different synthetic bytes\n")


def test_dry_run_uses_separate_data_root_and_only_writes_inside_scratch(tree, tmp_path, monkeypatch):
    lv7, repo, _ = tree
    scratch, data = (tmp_path.resolve() / name for name in ("scratch", "data-root"))
    scratch.mkdir()
    write(data, "data/reference/train.csv", b"separate synthetic tree\n")
    # The files exist and contain distinct sentinels. The dry run must never inspect them.
    for name in freeze.PROTECTED:
        write(data, f"{lv7.MEMBERSHIP_DIR}/{name}", b"protected fixture sentinel\n")
    write(data, "data/real/never-read", b"real-path fixture sentinel\n")

    def guard(destination, *, writing=False):
        if isinstance(destination, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(destination)).absolute()
            assert ("data", "real") not in list(zip(path.parts, path.parts[1:]))
            assert not freeze.PROTECTED.intersection(path.parts)
            if writing:
                assert path.is_relative_to(scratch)

    def guard_file(open_file):
        def open_checked(destination, mode="r", *args, **kwargs):
            guard(destination, writing=bool(set(mode) & set("wax+")))
            return open_file(destination, mode, *args, **kwargs)
        return open_checked

    open_fd, lstat = os.open, os.lstat

    def open_checked_fd(destination, flags, *args, **kwargs):
        guard(destination, writing=bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)))
        return open_fd(destination, flags, *args, **kwargs)

    def lstat_checked(destination, *args, **kwargs):
        guard(destination)
        return lstat(destination, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", guard_file(builtins.open))
        patch.setattr(io, "open", guard_file(io.open))
        patch.setattr(os, "open", open_checked_fd)
        patch.setattr(os, "lstat", lstat_checked)
        patch.setattr(socket, "socket", lambda *a, **kw: pytest.fail("Network socket was attempted"))
        patch.setattr(socket, "getaddrinfo", lambda *a, **kw: pytest.fail("DNS was attempted"))
        patch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("Unexpected process"))
        assert run_dry(repo, scratch, data=data) == 0
    result = json.loads((scratch / "draft.json").read_bytes())
    assert result["files"]["data/reference/train.csv"]["sha256"] == lv7.sha(b"separate synthetic tree\n")
    assert sorted(path.name for path in scratch.iterdir()) == ["apk_candidate_v1_files.sha256", "draft.json"]


def test_dry_run_denies_output_under_the_input_roots(tree):
    _, repo, _ = tree
    assert run_dry(repo, repo / "src") == 1
    assert not (repo / "src/draft.json").exists()


@pytest.mark.parametrize("alias", ["symlink", "hardlink"])
def test_aliases_are_denied_without_reading_the_target(tree, tmp_path, alias):
    _, repo, _ = tree
    scratch = tmp_path.resolve() / "scratch"
    scratch.mkdir()
    target = write(repo, "other/final_holdout.csv", b"protected fixture sentinel\n")
    public = repo / "data/reference/train.csv"
    public.unlink()
    if alias == "symlink":
        public.symlink_to(target)
    else:
        os.link(target, public)
    assert run_dry(repo, scratch) == 1
    assert list(scratch.iterdir()) == []


def test_receipt_binds_protected_pins_without_touching_memberships(tree):
    lv7, repo, _ = tree
    receipt_path = lv7.EVIDENCE + "protected_membership_digests.json"
    pins = {Path(name).stem: lv7.sha(name.encode()) for name in freeze.PROTECTED}
    entries = {f"{lv7.MEMBERSHIP_DIR}/{name}": {"sha256": pins[Path(name).stem], "bytes": 19}
               for name in freeze.PROTECTED}
    receipt = {"product_commit": PRODUCT, "uid": os.getuid(), "files": entries}
    write(repo, receipt_path, lv7.encode_json(receipt))
    verified = freeze.owner_membership_receipt(lv7, repo, pins, PRODUCT, os.getuid())
    assert verified == entries
    specs = {name: freeze.file_spec("evaluation", True, "Fixture", "Fixture", "ignored") for name in entries}
    # The four synthetic membership paths are deliberately absent. Release inventory uses the receipt.
    files = freeze.inventory(lv7, repo, repo, PRODUCT, specs, {}, {}, verified, dry_run=False)
    assert files == {name: specs[name] | entry for name, entry in entries.items()}
    entries[f"{lv7.MEMBERSHIP_DIR}/families.csv"]["bytes"] = True
    write(repo, receipt_path, lv7.encode_json(receipt))
    with pytest.raises(ValueError, match="Membership receipt mismatch"):
        freeze.owner_membership_receipt(lv7, repo, pins, PRODUCT, os.getuid())


def test_release_reference_pin_cannot_change_after_review(tree):
    lv7, _, _ = tree
    path = "data/reference/local-list.json"
    approved = {path: lv7.sha(b"reviewed bytes")}
    files = {
        path: {"git_status": "ignored", "role": "runtime", "sha256": approved[path]},
        lv7.INSTALL + ".lgbm.txt": {"git_status": "ignored", "role": "runtime", "sha256": "a" * 64},
        "src/proof.py": {"git_status": "tracked", "role": "runtime", "sha256": "b" * 64},
    }
    freeze.check_reference_pins(lv7, files, approved)
    files[path]["sha256"] = lv7.sha(b"drifted bytes")
    with pytest.raises(ValueError, match="Reviewed reference digest mismatch"):
        freeze.check_reference_pins(lv7, files, approved)
    with pytest.raises(ValueError, match="cover every present local runtime list"):
        freeze.check_reference_pins(lv7, files, {})


def lock_candidate(lv7, repo, tracked, tmp_path, monkeypatch):
    common = repo / "git-common"
    common.mkdir()
    home = tmp_path.resolve() / "invented-home"
    home.mkdir()
    monkeypatch.setattr(lv7, "owner_home", lambda: home)
    files = {"src/checker.py": {"sha256": lv7.sha(tracked["src/checker.py"])}}
    tracked[lv7.CHECKSUMS] = freeze.checksum_bytes(files)
    write(repo, lv7.CHECKSUMS, tracked[lv7.CHECKSUMS])
    paths = {"ledger_scaffold_sha256": lv7.sha(lv7.SCAFFOLD),
             "checksums_sha256": lv7.sha(tracked[lv7.CHECKSUMS])}
    manifest = {"candidate_tag": lv7.TAG, "paths": paths, "files": files,
                "registration": {"memberships": {"final_holdout": HOLDOUT_SHA}}}
    tracked[lv7.MANIFEST] = lv7.encode_json(manifest)
    digest = lv7.sha(tracked[lv7.MANIFEST])
    return lv7.Candidate(repo, common, lv7.TAG, PRODUCT, PRODUCT, digest, manifest, None, None), home


def test_lock_initialization_uses_private_modes_is_once_only_and_leaves_home_empty(tree, tmp_path, monkeypatch):
    lv7, repo, tracked = tree
    candidate, home = lock_candidate(lv7, repo, tracked, tmp_path, monkeypatch)
    freeze.initialize_lock(lv7, candidate)
    path = candidate.state / "ledger.lock"
    anchor_path = candidate.state / "anchor.json"
    assert stat.S_IMODE(candidate.state.stat().st_mode) == 0o700
    assert stat.S_IMODE(path.stat().st_mode) == stat.S_IMODE(anchor_path.stat().st_mode) == 0o600
    anchor = lv7.strict_json(anchor_path.read_bytes())
    assert (anchor["lock_device"], anchor["lock_inode"]) == (path.stat().st_dev, path.stat().st_ino)
    with lv7.locked(candidate, read_only=True):
        assert lv7.read_state(candidate) == []
    with pytest.raises(ValueError, match="already exists"):
        freeze.initialize_lock(lv7, candidate)
    assert path.stat().st_ino == anchor["lock_inode"]
    assert list(home.iterdir()) == []
    assert {p.name for p in candidate.state.iterdir()} == {"ledger.lock", "anchor.json"}
    path.rename(path.with_suffix(".old"))
    path.touch(mode=0o600)
    with pytest.raises(lv7.Refusal, match="anchor-mismatch"):
        with lv7.locked(candidate, read_only=True):
            pytest.fail("Replaced lock was accepted")


def test_lock_initialization_refuses_changed_ledger_before_creating_state(tree, tmp_path, monkeypatch):
    lv7, repo, tracked = tree
    candidate, home = lock_candidate(lv7, repo, tracked, tmp_path, monkeypatch)
    write(repo, lv7.LEDGER, lv7.SCAFFOLD + b"unexpected tail\n")
    with pytest.raises(ValueError, match="Ledger already has history"):
        freeze.initialize_lock(lv7, candidate)
    assert not candidate.state.exists()
    assert list(home.iterdir()) == []


def test_lock_initialization_refuses_changed_checksum_list(tree, tmp_path, monkeypatch):
    lv7, repo, tracked = tree
    candidate, home = lock_candidate(lv7, repo, tracked, tmp_path, monkeypatch)
    write(repo, lv7.CHECKSUMS, b"broken\n")
    with pytest.raises(ValueError, match="tagged checksum list does not match"):
        freeze.initialize_lock(lv7, candidate)
    assert not candidate.state.exists()
    assert list(home.iterdir()) == []


def test_lock_initialization_refuses_reported_prior_history(tree, tmp_path, monkeypatch):
    lv7, repo, tracked = tree
    candidate, home = lock_candidate(lv7, repo, tracked, tmp_path, monkeypatch)
    monkeypatch.setattr(lv7, "spent_records", lambda _: ({1}, {}))
    with pytest.raises(ValueError, match="Existing spent history"):
        freeze.initialize_lock(lv7, candidate)
    assert not candidate.state.exists()
    assert list(home.iterdir()) == []
