"""Offline tests for the pre-registered warning article candidate."""

import json

import pytest

import eval_web_reviews as evaluator
import eval_web_reviews_v2 as pilot
from review_eval import DOMAINS_PATH
from review_eval_v2 import SPLIT_PATH, load_sample
from review_warning_v2 import label_publishers, warning_publishers
from test_web_reviews_v2 import local_only  # Reuse the local eligibility lists and network tripwire.


def payload(*items):
    return {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": list(items)}]}]}


@pytest.mark.parametrize("verdict", ["scam store", "scam site", "fraudulent", "exposed", "do not buy", "SCAM ALERT"])
def test_verdict_words_count(verdict):
    item = {"type": "organic", "url": "https://malwaretips.com/blogs/warning/", "title": f"Shop.example: {verdict}"}
    assert warning_publishers("shop.example", payload(item)) == {"MalwareTips"}


@pytest.mark.parametrize(("title", "description", "expected"), [
    ("Is shop.example legit or a scam site?", "Read the details here.", set()),
    ("Review: shop.example legit or scam store", "", set()),
    ("Is shop.example a scam store", "", set()),
    ("“Is shop.example a scam store”", "", set()),
    ("Shop.example is not a scam store", "", set()),
    ("How the shop.example scam store works", "", {"BBB"}),
    ("Is shop.example legit or a scam site?", "Do not buy from this site.", {"BBB"}),
    ("Is shop.example legit or a scam site? Shop.example exposed.", "", {"BBB"}),
    ("other-shop.example is a scam store", "Do not buy.", set()),
    ("shop.example.other is a scam store", "Do not buy.", set()),
    ("Shop review", "Shop.example is a scam store.", set()),
])
def test_question_only_and_wrong_domain_do_not_count(title, description, expected):
    item = {"type": "organic", "url": "https://www.bbb.org/scamtracker/report/123",
            "title": title, "description": description}
    assert warning_publishers("shop.example", payload(item)) == expected


def test_article_requires_publisher_path_and_organic_result():
    item = {"type": "organic", "title": "Scam Alert", "url": "https://malwaretips.com/blogs/shop.example/"}
    assert warning_publishers("shop.example", payload(item)) == {"MalwareTips"}
    wrong = [
        dict(item, type="paid"),
        dict(item, url="https://malwaretips.com/forums/shop.example/"),
        dict(item, url="https://malwaretips.com.other.example/blogs/shop.example/"),
        dict(item, url="https://malwaretips.com/blogs/other-shop.example/"),
        dict(item, url="https://malwaretips.com/blogs/shop.example.other/"),
        dict(item, url="https://www.bbb.org/scamtracker-like/shop.example/"),
    ]
    assert warning_publishers("shop.example", payload(*wrong)) == set()


@pytest.mark.parametrize(("rating", "title", "description", "expected"), [
    ({"value": 2.5, "votes_count": 1, "rating_max": 5}, "Shop reviews", "", {"Trustpilot"}),
    ({"value": 2, "votes_count": 0}, "Shop reviews", "", {"Trustpilot"}),
    ({"value": 2.51, "votes_count": 40}, "Shop reviews", "", set()),
    ({"value": 2.5, "rating_max": 10}, "Shop reviews", "", set()),
    ({"value": True}, "Shop reviews", "", set()),
    ({"value": "2.5"}, "Shop reviews", "", set()),
    (None, "Shop reviews", "Rating: 2.5 out of 5", {"Trustpilot"}),
    (None, "Shop reviews – TrustScore 2.4/5", "", {"Trustpilot"}),
    (None, "Shop reviews", "Rating: 2.5 out of 5.1", set()),
    (None, "Shop reviews", "2 reviews available", set()),
])
def test_trustpilot_rating(rating, title, description, expected):
    item = {"type": "organic", "url": "https://ie.trustpilot.com/review/shop.example?sort=recent",
            "title": title, "description": description, "rating": rating}
    assert warning_publishers("shop.example", payload(item)) == expected
    for url in ("https://trustpilot.com/review/other-shop.example", "https://trustpilot.com/review/shop.example.other",
                "https://trustpilot.com/profile/shop.example", "https://trustpilot.com/review/shop.example/details",
                "https://trustpilot.com.other.example/review/shop.example"):
        assert warning_publishers("shop.example", payload(dict(item, url=url))) == set()


def test_source_note_understands_publisher_names():
    assert label_publishers("Malware Tips; Better Business Bureau; Trustpilot reviews") == {
        "MalwareTips", "BBB", "Trustpilot",
    }
    assert label_publishers("Other complaints and BBBish") == set()


def test_w_candidates_use_four_wordings_for_tie_breaks():
    w = pilot.Score("W", 0, 3)
    combined = pilot.Score("Production rule OR W", 0, 3)
    assert pilot.choose([w, combined, pilot.Score("AB", 0, 3)]) == pilot.Score("AB", 0, 3)
    assert pilot.choose([w, pilot.Score("ABCD", 0, 3)]) == pilot.Score("ABCD", 0, 3)
    assert pilot.choose([w, combined]) == combined


def test_report_audits_same_publisher_and_counts_partial_warnings(tmp_path):
    raw_a, raw_v2, report = tmp_path / "A", tmp_path / "v2", tmp_path / "report.md"
    directories = {"A": raw_a, **{wording: raw_v2 / wording for wording in "BCD"}}
    for directory in directories.values():
        directory.mkdir(parents=True)
    for shop in load_sample(DOMAINS_PATH, SPLIT_PATH):
        domain = shop.domain
        for wording, directory in directories.items():
            items = []
            if (wording, domain.name) in {("B", "nutdry.in"), ("D", "mssense.com"), ("C", "okhai.org")}:
                items.append({"type": "organic", "title": f"Scam alert: {domain.name}",
                              "url": "https://malwaretips.com/blogs/warning/"})
            if (wording, domain.name) in {("D", "nutdry.in"), ("A", "jackmarc.com")}:
                items.append({"type": "organic", "title": f"{domain.name} exposed",
                              "url": "https://www.bbb.org/scamtracker/report/123"})
            if (wording, domain.name) == ("A", "webbuyer.in"):
                items.extend([
                    {"type": "organic", "title": "Webbuyer is a scam", "website_name": "Reddit"},
                    {"type": "organic", "title": "Webbuyer never delivered", "website_name": "Reddit"},
                ])
            incomplete = wording == "B" and domain.name in {"okhai.org", "mssense.com", "bewakoof.com"}
            record = {"response": None, "error_category": "timeout"} if incomplete else {"response": payload(*items)}
            domain.raw_file(directory).write_text(json.dumps(record), encoding="utf-8")

    assert evaluator.main(["--v2"], raw_dir=raw_a, raw_v2_dir=raw_v2, report_v2_path=report) == 0
    result = report.read_text(encoding="utf-8")
    assert "Selected **Production rule OR W**" in result
    assert "| W | 0 | 1 |" in result and "| Production rule OR W | 0 | 2 |" in result
    assert "| tune | `nutdry.in` | BBB, MalwareTips | Yes (MalwareTips) |" in result
    assert "| holdout | `mssense.com` | MalwareTips | Yes (MalwareTips) |" in result
    assert "| holdout | `jackmarc.com` | BBB | No |" in result
    assert "| All | Scored | 2 / 14 (14.3%) | 1 / 13 (7.7%) | 0 |" in result
    assert "| All | Sampled | 3 / 15 (20.0%) | 1 / 13 (7.7%) | 0 |" in result
    assert "| tune | 15 | 1 / 7 | 0 |" in result
    assert "| holdout | 15 | 0 / 8 | 1 |" in result
    assert "| All | 30 | 1 / 15 | 1 |" in result
