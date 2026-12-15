"""D38 (2026-11-21): in the App lookup, a lending app that is not in RBI's directory of digital lending apps is Likely scam.

Synthetic RBI copies only (a temporary file; the git-ignored data/reference copy is measured by tests/test_sample_chips.py through the chips).
No network: every lookup runs inside test_api.network_gate. No link or page is opened; lookup strings are read as text.
  D1  a lending-word name that is in neither the packages nor the names -> Likely scam, the RBI reason, its detail, the advice line
  D2  a lending-word package and Play Store link -> Likely scam
  D3  a non-lending miss (WhatsApp, Google Calendar, Blender, Example Local Services) keeps today's Can't judge and reasons
  D4  a listed lending app keeps today's result: package -> No warning signs, label name -> Can't judge with the publisher advice
  D5  a name listed only in the export's names (no Play Store package), and the brand before ':' / ' - ' on either side -> listed
  D6  no names list (the pre-D38 file) or an invalid one: the raise never fires (fail closed for the raise, not the listed check)
  D7  gambling and lending wording together: Likely scam, the RBI reason first, then the gambling reason
  D8  lending words are whole words; name keys and brand rule
  D9  the API returns the same Report as the engine for a lending miss
  U1  update_rbi_list.py keeps every DLA name (with or without a package), deduplicated by name key, whitespace collapsed
  U2  a rebuild from the same export keeps built_utc (adds rebuilt_utc) and backs up the JSON, meta and change list
"""
import csv
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "scripts")]
import pytest
from fastapi.testclient import TestClient
from shield import apps
from shield.api import main as api
from shield.apps import advice, apk, lending
from test_api import network_gate
import update_rbi_list as updater

REASON = "Not found in RBI's directory of digital lending apps."
DETAIL = "RBI asks borrowers to check this directory before using a loan app; an unlisted loan app is a major warning sign."
LISTED = [{"package": "org.example.lender", "label": "Example Lender"},
          {"package": "org.example.rupee", "label": "Rupee Example: Instant Loans"}]
NAMES = ["Example Lender", "Rupee Example: Instant Loans", "Example Cash Loans", "Example Credit - Personal Loan App"]


@pytest.fixture
def rbi(tmp_path, monkeypatch):
    def write(content):
        path = tmp_path / "rbi.json"
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        monkeypatch.setattr(apk, "RBI_PATH", path)
    write({"version": 1, "apps": LISTED, "names": NAMES})
    return write


def look(text):
    with network_gate() as attempts:
        report = apps.lookup(text)
    assert attempts == []
    return report


def facts(report):
    return {f.key: f for f in report.details.facts}


@pytest.mark.parametrize("text,words", [("Example Instant Loan", "loan"), ("QuickRupee Cash", "cash, rupee"), ("Example Lending Hub", "lending")])
def test_d1_lending_name_miss_is_likely_scam(rbi, text, words):
    r = look(text)
    assert r.level.value == "likely_scam"
    assert r.reasons == [REASON] == [advice.RBI_UNLISTED_LENDING]
    first = r.evidence[0]
    assert (first.id, first.effect.value, first.title, first.detail, first.tag) == ("apps.rbi_unlisted_lending", "danger", REASON, DETAIL, "RBI directory")
    assert REASON + " " + DETAIL == ("Not found in RBI's directory of digital lending apps. RBI asks borrowers to check this directory before using a loan app; "
                                     "an unlisted loan app is a major warning sign.")   # the decision's reason line, word for word
    f = facts(r)
    assert f["rbi"].value == advice.RBI_MISSING and f["rbi"].effect.value == "danger"
    assert f["lending_words"].value == words and f["lending_words"].effect.value == "caution"
    assert r.advice[0] == advice.RBI_UNLISTED_ADVICE
    assert advice.RBI_PUBLISHER not in r.advice
    assert "Not in our list yet" not in r.reasons   # the questionnaire / upload buttons key off this reason; a Likely scam lookup has none
    assert r.score is r.risk_score is None
    assert not any(w in json.dumps(r.model_dump(mode="json")).lower() for w in ("fake", "illegal", "safe"))


@pytest.mark.parametrize("text", ["org.example.instant.loan", "https://play.google.com/store/apps/details?id=org.example.instant.loan",
                                  "market://details?id=org.example.instant.loan", "org.example.PersonalLoan"])
def test_d2_lending_package_miss_is_likely_scam(rbi, text):
    r = look(text)
    assert r.level.value == "likely_scam" and r.reasons == [REASON]
    assert facts(r)["lending_words"].value == "loan"


@pytest.mark.parametrize("text", ["WhatsApp", "com.whatsapp", "Google Calendar", "Blender", "Example Local Services", "Cashify",
                                  "Loanword", "org.example.calendar"])
def test_d3_non_lending_miss_unchanged(rbi, text):
    r = look(text)
    assert r.level.value == "cant_judge"
    assert r.reasons == [advice.MISS]
    assert [e.id for e in r.evidence] == ["apps.catalog_miss"]
    f = facts(r)
    assert f["rbi"].value == advice.RBI_MISSING and f["rbi"].effect.value == "neutral"
    assert "lending_words" not in f
    assert r.advice == advice.advice_for(r.level)


def test_d4_listed_lending_app_unchanged(rbi):
    package = look("org.example.lender")
    assert package.level.value == "no_warning_signs" and package.reasons == ["No warning signs found"]
    assert facts(package)["rbi"].value == advice.RBI_RECOGNISED and facts(package)["rbi"].effect.value == "neutral"
    name = look("Example Lender")
    assert name.level.value == "cant_judge" and name.reasons == [advice.MISS]
    assert facts(name)["rbi"].value == advice.RBI_RECOGNISED
    assert name.advice == advice.advice_for(name.level) + [advice.RBI_PUBLISHER, advice.RBI_PACKAGE_HINT]
    assert all(e.id != "apps.rbi_unlisted_lending" for r in (package, name) for e in r.evidence)


@pytest.mark.parametrize("text", [
    "Example Cash Loans",                         # in the names only (no Play Store package in the export)
    "  ＥＸＡＭＰＬＥ cash-loans ",                 # same name key (NFKC, case, punctuation)
    "Example Cash Loans: Instant Personal Loan",  # query brand before ':'
    "Example Cash Loans - Instant Personal Loan",  # query brand before ' - '
    "Example Cash Loans – Instant Personal Loan",  # and before an en dash
    "Rupee Example",                              # the export name's own brand ("Rupee Example: Instant Loans")
    "Example Credit",                             # "Example Credit - Personal Loan App"
])
def test_d5_names_and_brands_count_as_listed(rbi, text):
    r = look(text)
    assert r.level.value == "cant_judge" and r.reasons == [advice.MISS]
    assert facts(r)["rbi"].value == advice.RBI_RECOGNISED
    assert advice.RBI_PUBLISHER in r.advice


@pytest.mark.parametrize("content", [
    {"version": 1, "apps": LISTED},                                   # the pre-D38 file: no names
    {"version": 1, "apps": LISTED, "names": []},
    {"version": 1, "apps": LISTED, "names": ["Example Lender", 7]},
    {"version": 1, "apps": LISTED, "names": ["x" * 256]},
    {"version": 1, "apps": LISTED, "names": "Example Lender"},
    {"version": 1, "apps": LISTED, "names": ["Example Lender"] * 5001},
])
def test_d6_no_valid_names_list_never_raises(rbi, content):
    rbi(content)
    r = look("Example Instant Loan")
    assert r.level.value == "cant_judge" and r.reasons == [advice.MISS]
    assert facts(r)["rbi"].value == advice.RBI_MISSING and facts(r)["rbi"].effect.value == "neutral"
    assert look("Example Lender").level.value == "cant_judge" and facts(look("Example Lender"))["rbi"].value == advice.RBI_RECOGNISED
    assert look("org.example.lender").level.value == "no_warning_signs"


def test_d6_unreadable_list_never_raises(rbi):
    for content in ("{", json.dumps({"version": 2, "apps": LISTED, "names": NAMES})):
        rbi(content)
        r = look("Example Instant Loan")
        assert r.level.value == "cant_judge" and facts(r)["rbi"].value == advice.RBI_UNCHECKED


def test_d7_gambling_and_lending(rbi):
    r = look("Rummy Cash Loan")
    assert r.level.value == "likely_scam"
    assert r.reasons == [REASON, "The app name or package contains gambling-related wording."]
    assert [e.id for e in r.evidence] == ["apps.rbi_unlisted_lending", "apps.gambling_keywords", "apps.catalog_miss"]
    gambling_only = look("Rummy Cash Club")   # "cash" alone is lending wording too
    assert gambling_only.level.value == "likely_scam"
    assert look("Teen Patti Club").level.value == "suspicious"   # gambling without lending wording: unchanged


def test_d8_whole_words_and_brand_keys():
    assert lending.words("GoCredit") == ["credit"]
    assert lending.words("com.example.personal.loan") == ["loan"]
    assert lending.words("Stashfin: Personal Loan, Bonds") == ["loan"]
    assert lending.words("Instant Loans") == ["loans"] and lending.words("XYZ Lending") == ["lending"]
    assert lending.words("UdhaarBook") == ["udhaar"] and lending.words("Rupee Plus") == ["rupee"]
    for text in ("WhatsApp", "Google Calendar", "Blender", "Splendid", "Cashify", "Loanword", "Creditable", "KreditBee", "Paytm"):
        assert lending.words(text) == [], text
    assert apk.name_keys("KreditBee: Personal Loan App") == {"kreditbeepersonalloanapp", "kreditbee"}
    assert apk.name_keys("KreditBee - Instant Personal Loan Online") == {"kreditbeeinstantpersonalloanonline", "kreditbee"}
    assert apk.name_keys("Example-Lender") == {"examplelender"}   # an unspaced hyphen is part of the name
    assert apk.name_keys("AB: Loan") == {"abloan"}                # a brand needs at least 3 letters or digits
    assert apk.name_keys("!!!") == set()


def test_d9_api_matches_engine(rbi):
    with network_gate() as attempts:
        with TestClient(api.app) as client:
            response = client.post("/api/check", json={"kind": "app", "text": "Example Instant Loan"})
    assert attempts == [] and response.status_code == 200
    body = response.json()
    body["meta"]["ms"] = None
    assert body == apps.lookup("Example Instant Loan").model_dump(mode="json")


def write_export(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Sr. No", "Entity Name", "Name of the DLA", "Link to DLA", "Email ID of Grievance Redressal Officer"])
        w.writerows(rows)


EXPORT = [
    ["1", "Example Finance Ltd", "Example Lender", "https://play.google.com/store/apps/details?id=org.example.lender", "officer@example.invalid"],
    ["2", "Example Finance Ltd", "Example  Lender", "https://example.invalid/", ""],              # same key, no second name
    ["3", "Other NBFC", "Stash Example: Loans,\nBonds", "https://play.google.com/store/search?q=x", ""],   # no package: kept as a name
    ["4", "Other NBFC", "Web Only Credit", "", ""],
    ["5", "Other NBFC", "", "https://play.google.com/store/apps/details?id=org.example.noname", ""],   # no name: no package row, no name
]


def test_u1_updater_keeps_every_name():
    rows = [["Sr. No", "Entity Name", "Name of the DLA", "Link to DLA", "Email"]] + EXPORT
    found, names, data_rows = updater.extract_all(rows)
    assert found == [{"package": "org.example.lender", "label": "Example Lender"}]
    assert names == ["Example Lender", "Stash Example: Loans, Bonds", "Web Only Credit"]
    assert data_rows == 5
    assert updater.extract(rows) == (found, data_rows)   # the old interface is unchanged
    assert all(updater.name_key(n) == apk._name(n) for n in names + ["  ＥＸＡＭＰＬＥ-lender "])
    for bad in ([], ["Example", "EXAMPLE"], ["x" * 256]):
        with pytest.raises(SystemExit):
            updater.validate({"version": 1, "apps": found, "names": bad})


def test_u2_same_export_rebuild_keeps_built_utc(tmp_path, monkeypatch, capsys):
    export, out = tmp_path / "export.csv", tmp_path / "out"
    write_export(export, EXPORT)
    for _ in range(2):
        monkeypatch.setattr(sys, "argv", ["update_rbi_list.py", str(export), "--out-dir", str(out)])
        updater.main()
    first, second = sorted(out.glob("rbi_digital_lending_apps.meta.*.bak")), json.loads((out / "rbi_digital_lending_apps.meta.json").read_text())
    assert len(first) == 1 and len(list(out.glob("rbi_digital_lending_apps.changes.*.bak"))) == 1
    assert len([p for p in out.glob("rbi_digital_lending_apps.*.bak") if ".meta." not in p.name and ".changes." not in p.name]) == 1
    assert second["built_utc"] == json.loads(first[0].read_text())["built_utc"] and "rebuilt_utc" in second
    assert second["names"] == 3 and second["apps"] == 1
    data = json.loads((out / "rbi_digital_lending_apps.json").read_text())
    assert data == {"version": 1, "apps": [{"package": "org.example.lender", "label": "Example Lender"}],
                    "names": ["Example Lender", "Stash Example: Loans, Bonds", "Web Only Credit"]}
    monkeypatch.setattr(apk, "RBI_PATH", out / "rbi_digital_lending_apps.json")
    assert look("Stash Example: Personal Loan").level.value == "cant_judge"   # a name with no package, matched through the brand
    assert look("Web Only Credit").level.value == "cant_judge"
    assert look("Other Credit Example").level.value == "likely_scam"
    assert "officer" not in (out / "rbi_digital_lending_apps.json").read_text()
