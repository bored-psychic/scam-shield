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


HEAD = b"# abuse.ch URLhaus\n# id,dateadded,url,url_status\n"


def rows(n, newest_first=True):
    days = [f"2026-12-{d:02d} 00:00:00" for d in range(28, 0, -1)]
    dates = [days[i * 28 // n] for i in range(n)]
    return b"".join(f'"{i}","{d}","http://h{i}.invalid/x","online"\n'.encode() for i, d in enumerate(dates if newest_first else dates[::-1]))


def pull_cut_off(monkeypatch, tmp_path, partial):
    calls = []

    def request(url, kind, **kw):
        calls.append(url)
        err = u.net.NetError("bad_response")
        err.partial = partial
        raise err
    monkeypatch.setenv("URLHAUS_AUTH_KEY", "SECRETKEY")
    monkeypatch.setattr(u.net, "request", request)
    run(monkeypatch, tmp_path, {"urlhaus": u.pull_urlhaus})
    return calls


def test_a_cut_off_urlhaus_download_keeps_its_complete_rows(monkeypatch, tmp_path, capsys):
    whole = HEAD + rows(25_000)
    calls = pull_cut_off(monkeypatch, tmp_path, whole + b'"25000","2026-12-01 00:00:00","http://half')
    assert len(calls) == 1
    assert (tmp_path / "urlhaus_recent.csv").read_bytes() == whole
    entry = json.loads((tmp_path / "manifest.json").read_text())["urlhaus"]
    assert entry["rows"] == 25_000 and entry["partial"] is True and entry["oldest_row"] == "2026-12-01 00:00:00"
    assert "SECRETKEY" not in capsys.readouterr().out + (tmp_path / "manifest.json").read_text()


@pytest.mark.parametrize("partial", [b"", HEAD, HEAD + rows(500), HEAD + rows(25_000, newest_first=False)])
def test_a_useless_part_leaves_the_old_list_and_date(monkeypatch, tmp_path, partial):
    (tmp_path / "urlhaus_recent.csv").write_bytes(b"old")
    (tmp_path / "manifest.json").write_text(json.dumps({"urlhaus": {"sha256": "old"}}))
    pull_cut_off(monkeypatch, tmp_path, partial)
    assert (tmp_path / "urlhaus_recent.csv").read_bytes() == b"old"
    assert json.loads((tmp_path / "manifest.json").read_text()) == {"urlhaus": {"sha256": "old"}}


def test_a_list_updated_by_another_process_meanwhile_keeps_its_date(monkeypatch, tmp_path):
    def slow(manifest):
        u.write_manifest("openphish", {"sha256": "newer"})   # the other process
        u.save("urlhaus", "urlhaus_recent.csv", b"x", "https://list.invalid", 1, manifest)
    (tmp_path / "manifest.json").write_text(json.dumps({"openphish": {"sha256": "old"}}))
    run(monkeypatch, tmp_path, {"urlhaus": slow})
    assert json.loads((tmp_path / "manifest.json").read_text())["openphish"] == {"sha256": "newer"}


@pytest.mark.parametrize("kind, url, want", [("update", "https://openphish.com/feed.txt", b"first"), ("check", "https://cloudflare-dns.com/dns-query", b"")])
def test_only_list_downloads_hand_back_what_arrived(monkeypatch, kind, url, want):
    import httpx
    monkeypatch.setattr(u.net, "_updates_forbidden", False)   # set by the API when another test has loaded it

    class Drops(httpx.SyncByteStream):
        def __iter__(self):
            yield b"first"
            raise httpx.RemoteProtocolError("closed")
    u.net.set_transport(httpx.MockTransport(lambda request: httpx.Response(200, stream=Drops())))
    try:
        with pytest.raises(u.net.NetError, match="bad_response") as e:
            u.net.request(url, kind)
    finally:
        u.net.set_transport(None)
    assert e.value.partial == want
