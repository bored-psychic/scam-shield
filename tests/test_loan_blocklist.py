"""D50 loan-app takedown list: validation, matching rules, RBI precedence, staleness and wording."""
import json
from datetime import date
import pytest
from shield.apps import loan_blocklist as lb
from shield.apps.engine import lookup


def test_shipped_list_is_valid_and_sourced():
    data = json.loads(lb.PATH.read_text())
    assert lb.validate(data) == []
    entries, reviewed = lb.load()
    assert entries and reviewed == data["reviewed"]
    assert all(e.url.startswith("https://") and e.source and e.action_date for e in entries)


@pytest.mark.parametrize("change, problem", [
    ({"url": ""}, "no entry without a source"),
    ({"url": "http://example.com"}, "https source URL"),
    ({"source_type": "blog"}, "source_type"),
    ({"value": "not a package"}, "Android package ID"),
    ({"action_date": "30/03/2026"}, "action_date"),
])
def test_validation_refuses_unsourced_or_malformed_rows(change, problem):
    row = {"match": "package", "value": "com.example.app", "source_type": "news", "authority": "I4C", "action_date": "2026-03-30",
           "source": "The Week", "reported_date": "2026-05-12", "url": "https://example.com/a", "note": ""}
    assert any(problem in b for b in lb.validate({"reviewed": "2026-12-10", "entries": [{**row, **change}]}))


def test_invalid_file_means_not_checked(tmp_path):
    bad = tmp_path / "list.json"
    bad.write_text('{"reviewed": "2026-12-10", "entries": [{"match": "package"}]}')
    assert lb.load(bad) == (None, None)


def test_staleness():
    assert not lb.stale("2026-12-10", today=date(2027, 6, 1))
    assert lb.stale("2026-12-10", today=date(2027, 6, 30))


def facts(r):
    return {f.key: f for f in r.details.facts}


@pytest.mark.parametrize("query", ["com.jackloans.potpro", "https://play.google.com/store/apps/details?id=com.jackloans.potpro"])
def test_package_entry_raises_to_likely_scam(query):
    r = lookup(query)
    assert r.level.value == "likely_scam"
    assert r.reasons == ["Named in a takedown direction by I4C (30 Mar 2026), reported by The Week (12 May 2026)."]
    ev = next(e for e in r.evidence if e.id == "apps.takedown_package")
    assert ev.effect.value == "danger" and ev.source.startswith("https://www.theweek.in/")
    assert facts(r)["takedown_list"].value == "Named in a takedown direction"


def test_package_entry_keeps_the_rbi_reason_first_when_d38_also_fires():
    r = lookup("com.ganeshfast.personal.loan.app")
    assert r.level.value == "likely_scam"
    assert r.evidence[0].id == "apps.rbi_unlisted_lending"
    assert any(e.id == "apps.takedown_package" for e in r.evidence)


def test_name_entry_is_only_a_note():
    r = lookup("Zelicredit")
    assert r.level.value == "cant_judge"
    note = next(e for e in r.evidence if e.id == "apps.takedown_note")
    assert note.effect.value == "caution" and "Only the name matched" in note.detail


def test_rbi_listed_package_turns_a_takedown_into_a_note(monkeypatch):
    real = lb.load()
    entries = real[0] + [lb.Entry("package", "com.example.listed", "news", "I4C", "2023-02-01", "Example", "2023-02-02", "https://example.com/x", "")]
    monkeypatch.setattr(lb, "load", lambda path=lb.PATH: (entries, real[1]))
    from shield.apps import apk
    monkeypatch.setattr(apk, "_local_entries", lambda path, signers=False: [{"package": "com.example.listed", "label": "Example Listed"}])
    r = lookup("com.example.listed")
    assert r.level.value == "no_warning_signs"
    note = next(e for e in r.evidence if e.id == "apps.takedown_note")
    assert note.effect.value == "neutral" and "RBI's directory lists this package today" in note.detail


def test_unlisted_app_says_not_on_the_list_and_wording_stays_neutral():
    r = lookup("com.example.notes")
    assert facts(r)["takedown_list"].value == "Not on the list"
    for q in ("com.jackloans.potpro", "Zelicredit"):
        text = json.dumps(lookup(q).model_dump(mode="json")).lower()
        assert "fake" not in text and "illegal" not in text
