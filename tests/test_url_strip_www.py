"""The URL model ignores one leading www label when scoring (config.URL_STRIP_WWW, SHIELD_URL_STRIP_WWW; reports/url_www_v1.md).
Strings only: nothing is fetched."""
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import numpy as np
import pandas as pd
import pytest

from shield import config
from shield.core.router import assess_links
from shield.links.lexical import load_url_model
from url_features import host_row

BARE = ["goodsite.in", "https://example.com/about?x=1", "http://sbi-kyc-update.xyz/login", "https://shop.mervaline.co.in/", "torquinet.top"]
MIXED = BARE + ["www.goodsite.in", "https://www.example.com/", "http://www2.sbi-kyc-update.xyz/a", "https://www.com/", "http://192.168.1.10/x",
                "https://www.www.mervaline.com/", "WWW.Example.COM", "https://wwwbank.example.com/"]


@pytest.fixture(scope="module")
def um():
    return load_url_model()


@pytest.fixture
def strip_on(monkeypatch):
    monkeypatch.setattr(config, "URL_STRIP_WWW", True)


@pytest.fixture
def strip_off(monkeypatch):
    monkeypatch.setattr(config, "URL_STRIP_WWW", False)


def with_label(url, label):
    scheme, sep, rest = url.rpartition("://")
    return scheme + sep + label + "." + rest


def scores(um, urls):
    out, _ = um.score_many(urls)
    assert list(out["url"]) == list(urls)
    return list(zip(out["score"], out["level"]))


def old_path(um, urls):
    """The features and scores of score_many before the switch: host_row with its default host_norm."""
    X = pd.DataFrame([host_row(u, um.top_tld) for u in urls])[um.features]
    return X, np.round(um.model.predict_proba(X)[:, 1], 3)


@pytest.mark.parametrize("label", ["www", "www1", "www2", "www9", "WWW"])
def test_on_www_label_does_not_change_the_score(um, strip_on, label):
    assert scores(um, [with_label(u, label) for u in BARE]) == scores(um, BARE)


def test_on_only_one_www_label_is_removed(um, strip_on):
    _, X = um.score_many(["https://www.www.mervaline.com/", "https://www.mervaline.com/", "https://www10.mervaline.com/", "https://wwwbank.mervaline.com/"])
    assert list(X["subdomain_depth"]) == [1, 0, 1, 1]


@pytest.mark.parametrize("url, host", [("https://www.com/", "www.com"), ("https://www.co.uk/", "www.co.uk"), ("https://www1.in/", "www1.in")])
def test_on_registered_domain_that_is_www_is_left_alone(um, strip_on, url, host):
    out, X = um.score_many([url])
    old_X, old_s = old_path(um, [url])
    assert out.loc[0, "host"] == host and X.loc[0, "host_len"] == len(host)
    pd.testing.assert_frame_equal(X, old_X)
    assert out.loc[0, "score"] == old_s[0]


def test_on_displayed_host_keeps_www(um, strip_on):
    out, _ = um.score_many(["https://www.goodsite.in/a", "http://www1.goodsite.in"])
    assert list(out["host"]) == ["www.goodsite.in", "www1.goodsite.in"]
    link = assess_links(["https://www.goodsite.in/a"], um, offline_only=True)["links"][0]
    assert (link["host"], link["url"]) == ("www.goodsite.in", "https://www.goodsite.in/a")


def test_off_is_the_old_path_exactly(um, strip_off):
    out, X = um.score_many(MIXED)
    old_X, old_s = old_path(um, MIXED)
    pd.testing.assert_frame_equal(X, old_X)
    assert list(out["score"]) == list(old_s)
    assert list(out["level"]) == [um.level(s) for s in old_s]


def test_switch_is_read_at_call_time(um, monkeypatch):
    depth = []
    for on in (True, False, True):
        monkeypatch.setattr(config, "URL_STRIP_WWW", on)
        depth.append(int(um.score_many(["https://www.goodsite.in/"])[1].loc[0, "subdomain_depth"]))
    assert depth == [0, 1, 0]


@pytest.mark.parametrize("value, expected", [(None, True), ("1", True), ("0", False)])
def test_environment_value(value, expected):
    env = {k: v for k, v in os.environ.items() if k != "SHIELD_URL_STRIP_WWW"}
    if value is not None:
        env["SHIELD_URL_STRIP_WWW"] = value
    env["PYTHONPATH"] = str(ROOT / "src")
    got = subprocess.run([sys.executable, "-c", "from shield import config; print(config.URL_STRIP_WWW)"], cwd=ROOT, env=env,
                         capture_output=True, text=True, check=True).stdout.strip()
    assert got == str(expected)
