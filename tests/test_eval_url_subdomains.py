"""src/eval_url_subdomains.py (stage 1, report only): grouping, labels, the TEST guard and the counting helpers. Strings only, no model, no network."""
import os
import sys
from pathlib import Path

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import pandas as pd
import pytest

import eval_url_subdomains as S
from url_features import host_row


@pytest.mark.parametrize("url, labels, group", [
    ("https://example.com/a", [], "no subdomain"), ("https://www.example.com/", [], "no subdomain"), ("www2.example.co.in", [], "no subdomain"),
    ("https://mail.example.com", ["mail"], "one extra label"), ("https://www.mail.example.co.in/x", ["mail"], "one extra label"),
    ("http://a.b.example.com", ["a", "b"], "two or more"), ("a.b.c.example.com", ["a", "b", "c"], "two or more"),
    ("https://www.www.example.com", ["www"], "one extra label"), ("https://www.com/", [], "no subdomain"), ("https://www.co.uk/", [], "no subdomain"),
])
def test_groups_after_www_stripping(url, labels, group):
    assert S.sub_labels(url) == labels and S.group_of(url) == group
    assert host_row(url, ["com"], host_norm="strip_www")["subdomain_depth"] == len(labels)      # the same count the URL model reads


@pytest.mark.parametrize("url", ["http://192.168.1.10/x", "http://117.82.160.238:59175/bin.sh", "8.8.8.8"])
def test_ip_address_counts_as_no_subdomain(url):
    assert S.is_ip(url) and S.sub_labels(url) == [] and S.group_of(url) == "no subdomain" and S.with_label(url, "mail") is None


@pytest.mark.parametrize("url, want", [
    ("https://evil.xyz/a?b=1", "https://mail.evil.xyz/a?b=1"), ("https://www.evil.xyz/", "https://mail.evil.xyz/"), ("http://WWW1.Evil.xyz:8080/a", "http://mail.Evil.xyz:8080/a"),
    ("login.evil.co.in", "mail.login.evil.co.in"), ("https://www.com/", "https://mail.www.com/"), ("https://user@www.evil.xyz/", "https://user@mail.evil.xyz/"),
])
def test_with_label(url, want):
    assert S.with_label(url, "mail") == want
    assert S.sub_labels(want)[0] == "mail" and len(S.sub_labels(want)) == len(S.sub_labels(url)) + 1


def test_labels_are_the_requested_sixteen():
    assert S.OLD_LABELS == ("mail", "blog", "support", "app", "m", "docs", "shop", "news")
    assert S.NEW_LABELS == ("netbanking", "portal", "student", "results", "careers", "api", "cdn", "en") and len(set(S.LABELS)) == 16


def by_bucket(lo, hi, n):
    return [d for i in range(4000) if lo <= S.bucket(d := f"site{i}.com") < hi][:n]


def frame():
    regs = [("train", d) for d in by_bucket(0, 80, 3)] + [("val", d) for d in by_bucket(80, 90, 2)] + [("test", d) for d in by_bucket(90, 100, 4)]
    return pd.DataFrame({"split": [s for s, _ in regs], "reg_domain": [d for _, d in regs], "url": ["https://" + d for _, d in regs]})


def test_test_rows_are_dropped():
    out = S.drop_test(frame())
    assert len(out) == 5 and set(out["split"]) == {"train", "val"}


def test_a_mislabelled_test_domain_stops_the_run():
    df = frame()
    df.loc[df["split"] == "test", "split"] = "val"
    with pytest.raises(AssertionError):
        S.drop_test(df)


def test_unknown_split_stops_the_run():
    df = frame()
    df.loc[0, "split"] = "nan"
    with pytest.raises(AssertionError):
        S.drop_test(df)


def test_every_row_gets_one_role():
    rows = [("ealvaradob", "benign", False, "source_label", "train", "training split (steps 2 and 3)"), ("tranco", "benign", False, "source_label", "val", "validation split (step 1)"),
            ("ealvaradob", "phishing", True, "source_label", "val", "dropped: domain with both good and bad rows (domain_conflict)"),
            ("tranco", "gambling_spam", False, "list_confirmed", "val", "dropped: gambling class, not in this task"),
            ("tranco", "benign", False, "pending_review", "train", "dropped: gambling review pending"), ("openphish", "phishing", True, "source_label", "train", "feed, never trained on (step 1)")]
    df = pd.DataFrame([r[:5] for r in rows], columns=["source", "label", "domain_conflict", "provenance", "split"])
    assert list(S.role(df)) == [r[5] for r in rows]


def test_auroc_counts_pairs():
    assert S.auroc([2, 3], [0, 1]) == 1.0 and S.auroc([0], [1]) == 0.0 and S.auroc([1, 1], [1, 1]) == 0.5
    assert S.auroc([1, 3], [2]) == 0.5 and S.auroc([1, 3], [2], wb=[1, 3], wg=[1]) == 0.75


def test_script_never_writes_into_the_repo_or_fits():
    src = (ROOT / "src/eval_url_subdomains.py").read_text(encoding="utf-8")
    assert not any(x in src for x in (".fit(", ".to_csv(", "joblib.dump"))
    assert src.count("write_text(") == src.count("(work / ") - 2      # every write goes to the work folder; two reads
