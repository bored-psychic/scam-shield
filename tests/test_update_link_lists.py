"""src/update_link_lists.py: the manifest keeps up with the files when the update is stopped half way. No network: the download steps are stand-ins."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import update_link_lists as u


def run(monkeypatch, tmp_path, steps):
    monkeypatch.setattr(u, "LINKLISTS_DIR", tmp_path)
    monkeypatch.setattr(u, "STEPS", steps)
    monkeypatch.setattr(sys, "argv", ["update_link_lists.py", "--only", *steps])
    u.main()


def step(name):
    return lambda manifest: u.save(name, f"{name}.txt", b"new", "https://list.invalid", 1, manifest)


def test_a_stopped_update_keeps_the_dates_of_the_lists_it_finished(monkeypatch, tmp_path):
    old = {n: {"downloaded_utc": "2020-01-01T00:00:00+00:00", "sha256": "old"} for n in ("openphish", "urlhaus")}
    (tmp_path / "manifest.json").write_text(json.dumps(old))

    def stopped(manifest):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        run(monkeypatch, tmp_path, {"openphish": step("openphish"), "urlhaus": stopped})
    got = json.loads((tmp_path / "manifest.json").read_text())
    assert got["openphish"]["sha256"] != "old" and got["openphish"]["downloaded_utc"] > "2020-01-02"
    assert got["urlhaus"] == old["urlhaus"]   # not downloaded, so its old date stays


def test_a_failed_list_does_not_stop_the_others(monkeypatch, tmp_path):
    def failed(manifest):
        raise u.net.NetError("timeout")
    with pytest.raises(SystemExit, match="openphish"):
        run(monkeypatch, tmp_path, {"openphish": failed, "tranco": step("tranco")})
    assert list(json.loads((tmp_path / "manifest.json").read_text())) == ["tranco"]
    assert not (tmp_path / "manifest.json.tmp").exists()
