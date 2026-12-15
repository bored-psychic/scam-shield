"""tools/check_fresh_url_eval.py on invented data in a temp folder: strings only, sockets are blocked, data/real is never touched."""
import socket
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
import check_fresh_url_eval as c


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)


def make(tmp_path, n_ph=800, n_path=1500, n_bare=1500, day="2026-11-10"):
    urls = pd.DataFrame({"reg_domain": ["old-a.com", "old-b.org"], "date_added": ["2026-10-09", "2026-10-05 12:00:00 UTC"]})
    urls.to_csv(tmp_path / "urls.csv", index=False)
    d = tmp_path / "fresh"
    d.mkdir()
    pd.DataFrame({"url": [f"http://ph{i}.bad-sites.net/login/x{i}" for i in range(n_ph)]}).assign(collected_on=day).to_csv(d / "phishing.csv", index=False)
    pd.DataFrame({"url": [f"https://good{i}.org/articles/{i}" for i in range(n_path)]}).assign(collected_on=day).to_csv(d / "benign_path.csv", index=False)
    pd.DataFrame({"url": [f"https://plain{i}.io" for i in range(n_bare)]}).assign(collected_on=day).to_csv(d / "benign_bare.csv", index=False)
    return d, tmp_path / "urls.csv"


def test_ok(tmp_path):
    d, u = make(tmp_path)
    # ph{i}.bad-sites.net share ONE registered domain, which is allowed inside a file
    lines, ok = c.check(str(d), str(u))
    assert ok, "\n".join(lines)


def test_missing_file_and_minimums(tmp_path):
    d, u = make(tmp_path, n_ph=799)
    assert not c.check(str(d), str(u))[1]
    (d / "benign_bare.csv").unlink()
    lines, ok = c.check(str(d), str(u))
    assert not ok and any("file missing" in x for x in lines)


def test_overlap_date_and_shape_failures(tmp_path):
    d, u = make(tmp_path)
    pd.DataFrame({"url": ["http://old-a.com/x"] * 1 + [f"https://good{i}.org/a/{i}" for i in range(1, 1600)], "collected_on": "2026-11-10"}).to_csv(d / "benign_path.csv", index=False)
    assert not c.check(str(d), str(u))[1], "a domain from urls.csv must fail"
    dx = tmp_path / "x"
    dx.mkdir()
    d, u = make(dx, day="2026-10-09")
    assert not c.check(str(d), str(u))[1], "collected_on not later than the latest pull must fail"
    d2 = tmp_path / "y"
    d2.mkdir()
    d, u = make(d2)
    pd.DataFrame({"url": [f"https://plain{i}.io/p" for i in range(1500)], "collected_on": "2026-11-10"}).to_csv(d / "benign_bare.csv", index=False)
    lines, ok = c.check(str(d), str(u))
    assert not ok and any("no URL has a path" in x and x.startswith("FAIL") for x in lines)


def test_domain_shared_between_files_fails(tmp_path):
    d, u = make(tmp_path)
    pd.DataFrame({"url": ["http://ph0.bad-sites.net/login/x0"] + [f"https://plain{i}.io" for i in range(1, 1500)], "collected_on": "2026-11-10"}).to_csv(d / "benign_bare.csv", index=False)
    lines, ok = c.check(str(d), str(u))
    assert not ok and any("more than one file" in x and x.startswith("FAIL") for x in lines)


def test_parse():
    assert c.parse("not a url") is None and c.parse("ftp://a.com/x") is None
    host, reg, has_path = c.parse("https://a.b.example.co.uk/x?y=1")
    assert (host, reg, has_path) == ("a.b.example.co.uk", "example.co.uk", True)
    assert c.parse("http://1.2.3.4/")[1:] == ("1.2.3.4", False)
