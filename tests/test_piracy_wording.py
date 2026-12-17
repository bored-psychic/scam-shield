"""Cracked / modded wording in the App lookup: a warning sign that raises to Suspicious at most and never lowers a level.

Synthetic RBI copy and takedown entries only. No network: every lookup runs inside test_api.network_gate. Lookup strings are read as text.
"""
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import pytest
from fastapi.testclient import TestClient
from shield import apps
from shield.api import main as api
from shield.apps import advice, apk, gambling, loan_blocklist, piracy
from shield.contracts import LEVEL_RANK
from test_api import network_gate

LISTED = [{"package": "org.example.lender", "label": "Example Lender"},
          {"package": "org.example.modded.lender", "label": "Modded Example Lender"}]
TAKEN_DOWN = loan_blocklist.Entry("package", "com.example.cracked.app", "news", "I4C", "2026-03-30", "Example", "2026-05-12",
                                  "https://example.com/a", "")
PIRACY_ID = "apps.piracy_wording"


@pytest.fixture(autouse=True)
def local_lists(tmp_path, monkeypatch):
    path = tmp_path / "rbi.json"
    path.write_text(json.dumps({"version": 1, "apps": LISTED, "names": [row["label"] for row in LISTED]}))
    monkeypatch.setattr(apk, "RBI_PATH", path)
    monkeypatch.setattr(loan_blocklist, "load", lambda path=loan_blocklist.PATH: ([TAKEN_DOWN], "2026-12-10"))


def look(text):
    with network_gate() as attempts:
        report = apps.lookup(text)
    assert attempts == []
    return report


def without_rule(text):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(piracy, "has_wording", lambda value: False)
        return look(text)


@pytest.mark.parametrize("text", [
    "Example Mod APK", "Example MODAPK", "ExampleModApk",             # mod apk
    "Example Modded", "EXAMPLE modded",                              # modded
    "Example Cracked", "example-cracked",                            # cracked
    "Example Premium Unlocked",                                      # premium unlocked
    "Example Unlimited Coins", "Example Unlimited Gems",             # unlimited coins / gems
    "Example Hack", "Example_HACK",                                  # hack
    "Example Free Premium",                                          # free premium
    "Ｅｘａｍｐｌｅ ｍｏｄ ａｐｋ",                                          # NFKC
])
def test_each_phrase_raises_a_name_to_suspicious(text):
    r = look(text)
    assert r.level.value == "suspicious"
    assert r.reasons == [piracy.TITLE]
    assert [e.id for e in r.evidence] == [PIRACY_ID, "apps.catalog_miss"]
    first = r.evidence[0]
    assert (first.title, first.detail, first.tag, first.effect.value) == (piracy.TITLE, piracy.DETAIL, piracy.TAG, "caution")
    assert r.advice == advice.advice_for(r.level)


@pytest.mark.parametrize("text", [
    "com.example.game.mod.apk", "com.example.modded", "org.example.PremiumUnlocked",
    "https://play.google.com/store/apps/details?id=com.example.game.hack", "market://details?id=com.example.unlimited.coins",
])
def test_package_and_store_link_text(text):
    r = look(text)
    assert r.level.value == "suspicious" and r.reasons == [piracy.TITLE]


@pytest.mark.parametrize("text", [
    # whole words only
    "Hackathon Companion", "Hack-a-thon Planner", "HackAthon Hub", "Hacker News Reader", "Shack Finder", "Life Hacks Daily",
    "Crackers Recipe Book", "Modern Apk Info",
    # "mods" guides and mod managers
    "Minecraft Mods Guide", "Mods for Minecraft", "Mod Manager", "Vortex Mod Manager", "Minecraft Mod Loader",
    # guide wording cancels the single words
    "Minecraft Modded Server Guide", "Cracked Egg Tutorial", "Game Hack Wiki",
    # allowed phrases
    "Cracked Screen Prank", "Cracked Glass Repair", "Hack and Slash Heroes", "Hack & Slash RPG", "Hack n Slash Arena",
    "Life Hack Daily", "Growth Hack Weekly", "Hack The Box", "Hack Club", "Ethical Hack Course", "AntiHack Security",
    "Free Premium Calculator", "Example Ad-Free Premium", "Ads Free Premium Radio",
    # part of a phrase only
    "Premium Wallpapers", "Unlimited Cloud Storage", "Free Music", "Coins Collector", "APK Info",
])
def test_legitimate_wording_does_not_match(text):
    assert not piracy.has_wording(text)
    r = look(text)
    assert all(e.id != PIRACY_ID for e in r.evidence) and piracy.TITLE not in r.reasons
    assert r.model_dump(mode="json") == without_rule(text).model_dump(mode="json")


@pytest.mark.parametrize("text", [
    "Cracked Screen Mod APK",     # an allowed phrase covers only its own words
    "Hack and Slash Modded",
    "Example Mod APK Guide",      # guide wording does not cancel the explicit phrases
    "Premium Unlocked Tutorial",
])
def test_allowances_do_not_hide_other_wording(text):
    assert look(text).level.value == "suspicious"


@pytest.mark.parametrize("text", ["WhatsApp", "Google Calendar", "Blender", "com.whatsapp", "org.example.lender", "Example Lender",
                                  "Teen Patti Club", "Example Instant Loan"])
def test_plain_names_and_other_rules_are_unchanged(text):
    assert look(text).model_dump(mode="json") == without_rule(text).model_dump(mode="json")


@pytest.mark.parametrize("text", [
    "Example Hack", "org.example.modded.lender", "Modded Example Lender", "Teen Patti Mod APK", "Example Instant Loan Mod APK",
    "com.example.cracked.app", "com.example.hack.lender",
])
def test_no_existing_level_is_lowered(text):
    before, after = without_rule(text), look(text)
    assert LEVEL_RANK[after.level] >= LEVEL_RANK.get(before.level, 0)
    assert {e.id for e in after.evidence} == {e.id for e in before.evidence} | {PIRACY_ID}
    assert set(before.advice) <= set(after.advice)


def test_rbi_listed_package_is_raised_and_keeps_its_directory_fact():
    r = look("org.example.modded.lender")
    assert r.level.value == "suspicious" and r.reasons == [piracy.TITLE]
    assert [e.id for e in r.evidence] == [PIRACY_ID, "apps.rbi_package"]
    assert r.evidence[1].title == "The package is listed in the supplied RBI copy."
    assert next(f for f in r.details.facts if f.key == "rbi").value == advice.RBI_RECOGNISED


def test_gambling_and_piracy_wording_stay_suspicious_with_both_reasons():
    r = look("Teen Patti Mod APK")
    assert r.level.value == "suspicious" and r.reasons == [gambling.TITLE, piracy.TITLE]
    assert [e.id for e in r.evidence] == ["apps.gambling_keywords", PIRACY_ID, "apps.catalog_miss"]


def test_lending_miss_stays_likely_scam():
    r = look("Example Instant Loan Mod APK")
    assert r.level.value == "likely_scam"
    assert r.reasons == [advice.RBI_UNLISTED_LENDING, piracy.TITLE]
    assert [e.id for e in r.evidence] == ["apps.rbi_unlisted_lending", PIRACY_ID, "apps.catalog_miss"]


def test_three_rules_together_fit_the_reason_limit():
    r = look("Rummy Cash Mod APK")
    assert r.level.value == "likely_scam"
    assert r.reasons == [advice.RBI_UNLISTED_LENDING, gambling.TITLE, piracy.TITLE]


def test_takedown_package_stays_likely_scam():
    text = "com.example.cracked.app"
    before, after = without_rule(text), look(text)
    assert before.level.value == after.level.value == "likely_scam"
    assert after.reasons[0] == before.reasons[0] == loan_blocklist.describe(TAKEN_DOWN)
    assert piracy.TITLE in after.reasons


def test_an_unrecognised_link_is_not_read_for_wording():
    text = "https://example.com/game-mod-apk"
    r = look(text)
    assert r.level.value == "cant_judge" and all(e.id != PIRACY_ID for e in r.evidence)


def test_wording_is_formal_and_within_limits():
    copy = " ".join((piracy.TITLE, piracy.DETAIL, piracy.TAG)).lower()
    assert not any(word in copy for word in ("safe", "illegal", "fake"))
    assert "official app store" in copy and "malware" in copy
    assert len(piracy.TITLE) <= 120 and len(piracy.TAG) <= 24


def test_api_returns_the_engine_report():
    with network_gate() as attempts:
        response = TestClient(api.app).post("/api/check", json={"kind": "app", "text": "Example Mod APK"})
    assert attempts == [] and response.status_code == 200
    body = response.json()
    body["meta"]["ms"] = None   # the API adds the request time
    assert body == look("Example Mod APK").model_dump(mode="json")
