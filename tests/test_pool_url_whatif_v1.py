"""Tests for src/pool_url_whatif_v1.py on INVENTED rows only. Nothing here opens the pool, data/real/ or any private file.

  W1  S0 is the router as shipped: same levels as a direct analyse() call, stub and real URL model
  W2  S1 and S2 change only what they should (clean text, suspicious text, bare link, shortener, no link)
  W3  the shipped values come back after a setting, also after an error
  W4  S0 checks: pass, and each way of failing; a failed check means S1 and S2 are never computed
  W5  link kinds, headroom and association counts
  W6  newly flagged precision and the decision rule
  W7  end to end on an invented pool: the report holds no message text, link or domain; a second run is refused
  W8  the guard names network calls and anything under data/real/
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import pool_url_whatif_v1 as W  # noqa: E402
from shield import config  # noqa: E402
from shield.core import router  # noqa: E402
from shield.links.lexical import UrlScorer  # noqa: E402

HOST = "qvxz-invented-host"


class Head:
    """Invented text head: the score is chosen by a word in the message."""
    mask_version, thresholds, meter_ends = "v2", (0.416, 0.78), None

    def __init__(self):
        self.calls = 0

    def score(self, text):
        self.calls += 1
        return 0.5 if "doubtful" in text else 0.01

    def explain(self, text, k=8):
        return []


class Urls(UrlScorer):
    """Invented URL model: the score is the number after 's' in the host, in thousandths."""

    def __init__(self):
        self.t_flag, self.t_bundle, self.t_high = 0.662, 0.537, 0.903

    def score_many(self, urls):
        scores = [int(u.split("-s")[1][:3]) / 1000 for u in urls]
        out = pd.DataFrame({"url": urls, "host": urls, "score": scores})
        out["level"] = [self.level(s) for s in scores]
        return out, pd.DataFrame({"i": range(len(urls))})

    def breakdown(self, x_row):
        return None


def link(score, n=0):
    return f"http://{HOST}{n}-s{score}.com/a"


CLEAN = "see the notes for our lunch plan " + "{}"
DOUBT = "this is a doubtful little message " + "{}"
CASES = {
    "clean_high": (CLEAN.format(link(700)), (0, 1, 1)),
    "clean_mid": (CLEAN.format(link(600)), (0, 0, 1)),
    "clean_low": (CLEAN.format(link(100)), (0, 0, 0)),
    "doubt_high": (DOUBT.format(link(700)), (2, 2, 2)),
    "doubt_mid": (DOUBT.format(link(600)), (1, 1, 2)),
    "bare_high": (link(700), (1, 1, 1)),
    "bare_mid": (link(600), (0, 0, 1)),
    "shortener": (CLEAN.format("http://bit.ly/qvxzq"), (0, 0, 0)),
    "no_link": (CLEAN.format("today"), (0, 0, 0)),
}


def level(text, name, urls, head=None):
    with W.setting(name, urls):
        return W.observe(text, head or Head(), urls)["level"]


# ---------------------------------------------------------------- W1, W2, W3
@pytest.mark.skipif(config.URL_FLAG_THRESHOLD != 0.662 or config.URL_ALONE_MAX_LEVEL != 1, reason="a SHIELD_URL_* override is set")
@pytest.mark.parametrize("case", sorted(CASES))
def test_settings_change_only_what_they_should(case):
    text, expected = CASES[case]
    urls = Urls()
    shipped = router.analyse(text, Head(), urls, live=False)["level"]
    got = tuple(level(text, name, urls) for name in W.SETTINGS)
    assert got == expected
    assert got[0] == shipped


@pytest.mark.skipif(not config.URL_MODEL_PATH.exists(), reason="URL model not built")
def test_s0_is_the_router_with_the_real_url_model():
    from shield.links.lexical import load_url_model
    urls = load_url_model()
    for text in (*W.INVENTED, CLEAN.format("http://secure-kyc-update.xyz/login"), DOUBT.format("http://bit.ly/qvxzq")):
        direct = router.analyse(text, Head(), urls, live=False)
        with W.setting("S0", urls):
            seen = W.observe(text, Head(), urls)
        assert (seen["level"], seen["text_level"]) == (direct["level"], direct["text_level"])
        assert [l["score"] for l in seen["links"]] == [l["score"] for l in direct["links"]]


def test_setting_restores_the_shipped_values_after_an_error():
    urls = Urls()
    rule = router.overrule_url_model
    with pytest.raises(RuntimeError):
        with W.setting("S2", urls):
            assert router.overrule_url_model is not rule and urls.t_flag == 0.537
            raise RuntimeError
    assert router.overrule_url_model is rule and urls.t_flag == 0.662


def test_observed_row_holds_no_text_or_link():
    urls = Urls()
    stored = json.dumps(W.observe(CASES["clean_high"][0], Head(), urls))
    assert HOST not in stored and "lunch" not in stored and "http" not in stored


# ---------------------------------------------------------------- W4
def s0_rows(y, flags, scores):
    return [dict(level=1 if f else 0, text_score=s, text_level=int(s >= W.P.SHIPPED_CUT)) for f, s in zip(flags, scores)]


def passing():
    y = np.r_[np.ones(20, dtype=int), np.zeros(100, dtype=int)]
    flags = np.zeros(120, dtype=bool)
    flags[:10] = True                                   # recall 0.5
    flags[20:30] = True                                 # false alarms 0.10
    a0 = np.where(flags, 0.9, 0.01)
    return y, flags, a0


def test_harness_checks_pass_and_fail():
    y, flags, a0 = passing()
    assert W.harness_checks(s0_rows(y, flags, a0), y, a0)["ok"]
    off = W.harness_checks(s0_rows(y, flags, a0 + np.r_[0.003, np.zeros(119)]), y, a0)
    assert not off["ok"] and off["rows_over_tolerance"] == 1
    near = np.where(np.arange(120) < 4, W.P.SHIPPED_CUT + 0.0005, a0)    # 4 rows cross the cut-off within tolerance
    four = W.harness_checks(s0_rows(y, flags, np.where(np.arange(120) < 4, W.P.SHIPPED_CUT - 0.0005, a0)), y, near)
    assert not four["ok"] and four["rows_over_tolerance"] == 0 and four["level_disagreements"] == 4
    low = W.harness_checks(s0_rows(y, np.where(np.arange(120) < 20, False, flags), a0), y, a0)
    assert not low["band_ok"] and low["score_ok"]
    noisy = W.harness_checks(s0_rows(y, np.where(np.arange(120) >= 20, True, flags), a0), y, a0)
    assert not noisy["band_ok"]


@pytest.mark.skipif(config.URL_FLAG_THRESHOLD != 0.662 or config.URL_ALONE_MAX_LEVEL != 1, reason="a SHIELD_URL_* override is set")
def test_failed_check_never_computes_s1_or_s2(tmp_path):
    texts = [CASES["clean_high"][0], CASES["no_link"][0]]
    head = Head()
    res = W.run_experiment(texts, [1, 0], [0, 1], [0.9, 0.9], head, Urls(), tmp_path, log=lambda m: None)
    assert "stopped" in res and (tmp_path / "s0.json").exists() and not (tmp_path / "s1_s2.json").exists()


# ---------------------------------------------------------------- W5
def test_link_kind_takes_the_first_that_applies():
    model = lambda s: dict(kind="model", score=s)
    short, free = dict(kind="shortener", score=None), dict(kind="free", score=None)
    assert W.link_kind([short, model(0.6), model(0.7)]) == "model >= 0.662"
    assert W.link_kind([short, model(0.662)]) == "model >= 0.662"
    assert W.link_kind([model(0.537), free]) == "model 0.537 to 0.662"
    assert W.link_kind([free, short, model(0.536)]) == "model below 0.537"
    assert W.link_kind([free, short]) == "shortener"
    assert W.link_kind([free]) == "free hosting"
    assert W.link_kind([model(None)]) == "model link not scored"


def row(level=0, text_level=0, rule=False, links=(), adverse=False, flagged_link=False, text_evidence=True):
    return dict(level=level, text_level=text_level, rule=rule, links=list(links), adverse_rule=adverse, flagged_link=flagged_link,
                text_evidence=text_evidence)


def test_headroom_and_association():
    url = dict(kind="model", score=0.7)
    rows = [row(1, 1, links=[url]), row(1, 0, rule=True, links=[url]), row(1, 0, links=[url]), row(0, 0, links=[url]), row(None, None, links=[url]),
            row(0, 0)]
    got = W.headroom(rows, [1] * 6)["scam"]
    assert (got["messages"], got["with_link"], got["by_text"], got["by_rule"], got["by_link"], got["not_flagged"]) == (6, 5, 1, 1, 1, 2)
    assert got["kinds"]["model >= 0.662"] == 2 and sum(got["kinds"].values()) == 2
    assert W.association(row(adverse=True, flagged_link=True)) == "Rule-and-link-associated"
    assert W.association(row(adverse=True)) == "Rule-associated"
    assert W.association(row(flagged_link=True)) == "Link-associated"
    assert W.association(row()) == "Text-associated only"
    assert W.association(row(text_evidence=False)) == "Other/unresolved"


# ---------------------------------------------------------------- W6
def test_newly_flagged_precision_and_decision():
    y = np.r_[np.ones(40, dtype=int), np.zeros(360, dtype=int)]
    groups = np.arange(400)
    s0 = np.zeros(400, dtype=bool)
    s0[:10] = True
    s0[40:70] = True
    good = s0.copy()
    good[10:30] = True                                   # 20 new scams, no new false alarm
    bad = good.copy()
    bad[70:120] = True                                   # then 50 new false alarms: the FA rate rises by 50/360
    flags = {"S0": s0, "S1": good, "S2": bad}
    res = W.bootstrap(y, groups, flags, flags, reps=200)
    assert (res["newly"]["S1"]["n"], res["newly"]["S1"]["scam"], res["newly"]["S1"]["precision"]) == (20, 20, 1.0)
    assert (res["newly"]["S2"]["n"], res["newly"]["S2"]["scam"]) == (70, 20)
    assert W.decide(res, "S1")["verdict"] == "worth a fresh-batch test"
    two = W.decide(res, "S2")
    assert two["verdict"] == "not shown" and not two["fa_rise_within"] and two["recall_not_below"]
    same = W.bootstrap(y, groups, {"S0": s0, "S1": s0, "S2": s0}, {"S0": s0, "S1": s0, "S2": s0}, reps=50)
    assert same["diff"]["S1"]["F1"]["ci"] == [0.0, 0.0] and W.decide(same, "S1")["verdict"] == "not shown"
    assert same["newly"]["S1"]["precision"] is None


def test_analyse_refuses_a_removed_flag():
    rows = {"S0": [row(1), row(0)], "S1": [row(0), row(0)], "S2": [row(0), row(0)]}
    with pytest.raises(W.P.CheckError):
        W.analyse([1, 0], [0, 1], rows)


# ---------------------------------------------------------------- W7
@pytest.mark.skipif(config.URL_FLAG_THRESHOLD != 0.662 or config.URL_ALONE_MAX_LEVEL != 1, reason="a SHIELD_URL_* override is set")
def test_end_to_end_report_holds_numbers_only(tmp_path):
    texts, y = [], []
    for i in range(10):                                  # 20 scams: 10 doubtful (flagged), 10 clean with a high-scoring link
        texts += [f"doubtful offer number zebraword {i} " + link(100, i), f"parcel zebraword notice number {i} " + link(700, i + 10)]
        y += [1, 1]
    for i in range(100):                                 # genuine: 10 doubtful, 90 clean, 5 of them with a middle-scoring link
        body = "doubtful zebraword" if i < 10 else "lunch zebraword"
        texts.append(f"{body} plan number {i} " + (link(600, i + 30) if 20 <= i < 25 else "today"))
        y.append(0)
    head = Head()
    a0 = [0.5 if "doubtful" in t else 0.01 for t in texts]
    res = W.run_experiment(texts, y, np.arange(len(y)), a0, head, Urls(), tmp_path, log=lambda m: None)
    assert head.calls == len(set(texts))                 # scored once, reused by S1 and S2
    assert res["confusion"]["S0"] == dict(TP=10, FP=10, TN=90, FN=10)
    assert res["confusion"]["S1"] == dict(TP=20, FP=10, TN=90, FN=0)
    assert res["confusion"]["S2"] == dict(TP=20, FP=15, TN=85, FN=0)
    assert res["headroom"]["scam"]["kinds"]["model >= 0.662"] == 10
    report = W.render(res, dict(prereg_commit="abc", prereg_time="t", provenance={"k": "v"}))
    for leak in ("zebraword", HOST, "http", "parcel", "lunch", ".com"):
        assert leak not in report
    assert "S1: worth a fresh-batch test" in report
    with pytest.raises(W.P.CheckError):
        W.run_experiment(texts, y, np.arange(len(y)), a0, head, Urls(), tmp_path, log=lambda m: None)


# ---------------------------------------------------------------- W8
def test_guard_names_network_and_real_data():
    assert W.forbidden("socket.connect", (None, ("203.0.113.1", 443))) == "network"
    assert W.forbidden("socket.getaddrinfo", ("example.invalid", 443)) == "network"
    assert W.forbidden("open", (str(ROOT / "data" / "real" / "anything.csv"), "r", 0)) == "data_real"
    assert W.forbidden("open", (str(ROOT / "DATA" / "Real" / "anything.csv"), "r", 0)) == "data_real"
    assert W.forbidden("os.listdir", (str(ROOT / "data" / "real"),)) == "data_real"
    assert W.forbidden("open", (str(ROOT / "data" / "final" / "urls.csv"), "r", 0)) is None
    assert W.forbidden("open", (3, "r", 0)) is None
    assert W.forbidden("os.scandir", (None,)) is None
