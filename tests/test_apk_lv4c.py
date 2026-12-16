"""Lv4c assessment policy and bounded observation provenance."""

import ast
import asyncio
import importlib.util
import subprocess
import sys
from dataclasses import replace
from itertools import permutations, product
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from _history import commit_state
from dex_helpers import dex
from fixtures_apk_india import CASES, LISTED
from shield.apps import apk, apk_assessment as assessment, catalog, evidence, gambling_content, permission_classifier
from shield.apps.context import Answers
from shield.contracts import Effect, Level, LEVEL_RANK
from test_apk import archive, local_lists, save_list
from test_apk_l1a import component, intent, launcher, receiver, service, xml
from test_apk_lv4a import pool_context
from test_gambling_content import resources


N = Level.NO_WARNING_SIGNS
C = Level.CANT_JUDGE
S = Level.SUSPICIOUS
L = Level.LIKELY_SCAM
LEVEL_AT = (N, S, L)
KEY = assessment.observations
COVERED = assessment.ApkCoverage((), has_dex=True)


def finding(name, effect, *support):
    record = evidence.direct(name, name, "Fixed detail", tag="Fixed tag", effect=effect, shown_source=None)
    return assessment.Finding(record, frozenset(support))


def combine(findings=(), *, coverage=COVERED, protection=frozenset(), model=None, answers=None, gambling=None):
    return assessment.combine_apk_assessment(
        tuple(findings), assessment.ApkFacts(protection), coverage, gambling or assessment.Gambling(),
        model or assessment.Model(), answers or assessment.ApkAnswers())


def ids(records):
    return tuple(record.id.removeprefix("apps.") for record in records)


def entries(result):
    return {item.record.id.removeprefix("apps."): item for item in result.ordered_findings}


@pytest.mark.parametrize("early,late", tuple(product(range(3), repeat=2)))
@pytest.mark.parametrize("has_dex,protected", tuple(product((False, True), repeat=2)))
def test_phase_equivalence_and_monotonicity(early, late, has_dex, protected):
    early_floors = ((), (finding("sms", Effect.CAUTION),), (finding("notification_sms", Effect.DANGER),))
    late_floors = ((), (finding("disguised_name", Effect.CAUTION),), (finding("hash_malicious", Effect.DANGER),))
    protection = KEY("packer_library", "present") if protected else frozenset()
    coverage = replace(COVERED, has_dex=has_dex)
    for (loan, deposit, fee), flag in product(product((False, True), repeat=3), (None, False, True)):
        answers = assessment.ApkAnswers(loan=loan, deposit=deposit, fee=fee)
        records = (*early_floors[early], *late_floors[late])
        result = combine(records, coverage=coverage, protection=protection, answers=answers, model=assessment.Model(flag))
        after_answers = min(2, early + loan + deposit + fee)
        rank = max(after_answers, late, int(flag is True))
        expected = C if not rank and (protected or not has_dex) else LEVEL_AT[rank]
        assert result.level == expected
        answer_rank = early
        for name, answer in (("loan_answer", loan), ("deposit_answer", deposit), ("advance_fee_answer", fee)):
            if answer:
                answer_rank = min(answer_rank + 1, 2)
                assert entries(result)[name].record.effect == (Effect.DANGER if answer_rank == 2 else Effect.CAUTION)
            else:
                assert name not in entries(result)
        # Compare raising the cover-independent phases with distinct IDs.
        variants = (
            combine((*records, finding("permission_flood", Effect.CAUTION)), coverage=coverage,
                    protection=protection, answers=answers, model=assessment.Model(flag)),
            combine(records, coverage=coverage, protection=protection,
                    answers=answers, model=assessment.Model(True)),
            *(combine(records, coverage=coverage, protection=protection, answers=replace(answers, **{slot: True}),
                      model=assessment.Model(flag)) for slot in ("loan", "deposit", "fee")),
        )
        assert all(LEVEL_RANK.get(new.level, 0) >= rank for new in variants)


def test_permutations_keep_tiers_payload_and_one_owner_per_observation():
    sms = ("sms_permission", "READ_SMS")
    contacts = ("contacts_permission", "READ_CONTACTS")
    endpoint = ("dex_url", 9)
    findings = (
        finding("sms", Effect.CAUTION, sms),
        finding("contacts_sms", Effect.CAUTION, sms, contacts),
        finding("dex_telegram", Effect.DANGER, sms, endpoint),
        finding("delivery", Effect.CAUTION, ("delivery_source", "message")),
    )
    reference = combine(findings)
    assert reference.level == L
    assert ids(reference.top_reasons) == ("dex_telegram", "contacts_sms", "delivery")
    assert all(combine(order) == reference for order in permutations(findings))
    assert entries(reference)["sms"].folded_under == ("apps.contacts_sms",)
    assert entries(reference)["contacts_sms"].credited == {contacts}
    assert len({key for item in reference.ordered_findings for key in item.credited}) == 4
    assert sum(len(item.credited) for item in reference.ordered_findings) == 4
    assert {item.record.id: item.record for item in reference.ordered_findings} == {f.record.id: f.record for f in findings}


def test_equal_support_folds_identical_copy_and_keeps_distinct_explanations():
    shared = ("finding", "synthetic")
    listener = finding("notification_listener", Effect.CAUTION, shared)
    duplicate = replace(listener, record=replace(listener.record, id="apps.sms_interception"))
    findings = (
        finding("hidden_sensitive", Effect.CAUTION, shared),
        listener,
        duplicate,
    )
    result = combine(findings)
    assert ids(result.top_reasons) == ("notification_listener", "hidden_sensitive")
    assert entries(result)["notification_listener"].credited == {shared}
    assert entries(result)["hidden_sensitive"].folded_under == ()
    assert entries(result)["hidden_sensitive"].credited == frozenset()
    assert entries(result)["sms_interception"].folded_under == ("apps.notification_listener",)
    assert entries(result)["sms_interception"].credited == frozenset()
    assert combine(reversed(findings)) == result


@pytest.mark.parametrize("model_keys,residual", [
    (frozenset(), frozenset()),
    (KEY("sms_permission", "READ_SMS"), frozenset()),
    (KEY("sms_permission", "READ_SMS") | KEY("requested_permission", "android.permission.INTERNET"),
     KEY("requested_permission", "android.permission.INTERNET")),
])
def test_model_credit_and_cap(model_keys, residual):
    model = assessment.Model(True, model_keys)
    rule = finding("sms", Effect.CAUTION, ("sms_permission", "READ_SMS"))
    assert combine(model=model).level == S
    combined = combine((rule,), model=model)
    assert combined.level == S
    profile = entries(combined)["permission_profile"]
    assert profile.folded_under == ()
    assert ids(combined.top_reasons) == ("sms", "permission_profile")
    assert profile.credited == residual
    assert profile.record.effect == Effect.CAUTION


def test_model_explanation_stays_eligible_when_other_reasons_own_all_inputs():
    sms = ("sms_permission", "READ_SMS")
    overlay = ("overlay_permission", "SYSTEM_ALERT_WINDOW")
    findings = (finding("sms", Effect.CAUTION, sms), finding("overlay", Effect.CAUTION, overlay))
    result = combine(findings, model=assessment.Model(True, frozenset((overlay, sms))))
    assert ids(result.top_reasons) == ("sms", "overlay", "permission_profile")
    assert entries(result)["permission_profile"].folded_under == ()
    assert entries(result)["permission_profile"].credited == frozenset()


def test_likely_scam_keeps_info_findings_out_of_top_reasons_after_folding():
    sms = ("sms_permission", "READ_SMS")
    findings = (
        finding("no_launcher", Effect.NEUTRAL),
        finding("sms", Effect.CAUTION, sms),
        finding("icon_label_metadata", Effect.NEUTRAL),
        finding("contacts_sms", Effect.DANGER, sms, ("contacts_permission", "READ_CONTACTS")),
        finding("delivery", Effect.CAUTION),
    )
    result = combine(findings)
    assert result.level == L
    assert ids(result.top_reasons) == ("contacts_sms", "delivery")
    assert entries(result)["sms"].folded_under == ("apps.contacts_sms",)
    assert {item.record for item in result.ordered_findings} == {item.record for item in findings}


def test_suspicious_with_one_warning_has_one_top_reason():
    result = combine((finding("sms", Effect.CAUTION), finding("no_launcher", Effect.NEUTRAL)))
    assert result.level == S
    assert ids(result.top_reasons) == ("sms",)
    assert ids(item.record for item in result.ordered_findings) == ("sms", "no_launcher")


def test_no_warning_signs_keeps_info_in_top_reasons():
    result = combine((finding("no_launcher", Effect.NEUTRAL), finding("icon_label_metadata", Effect.NEUTRAL)))
    assert result.level == N
    assert ids(result.top_reasons) == ("apk_no_signals", "no_launcher", "icon_label_metadata")


def test_special_ranking_and_unreadable_outputs():
    warnings = tuple(finding(name, Effect.DANGER, ("finding", name))
                     for name in ("hash_malicious", "signature_invalid", "signer_mismatch", "notification_sms"))
    assert ids(combine(warnings).top_reasons) == ("signature_invalid", "hash_malicious", "signer_mismatch")
    assert ids(combine((finding("delivery", Effect.CAUTION),)).top_reasons) == ("delivery",)
    failure = finding("apk_unreadable", Effect.UNKNOWN).record
    failed = assessment.ApkCoverage((), unreadable=failure)
    extras = (finding("unexpected_name", Effect.NEUTRAL), finding("disguised_name", Effect.CAUTION), *warnings)
    result = combine(extras, coverage=failed, answers=assessment.ApkAnswers(loan=True, deposit=True, fee=True))
    assert result.level == L
    assert ids(result.top_reasons) == ("hash_malicious", "disguised_name")
    assert ids(item.record for item in result.ordered_findings) == (
        "hash_malicious", "disguised_name", "apk_unreadable", "unexpected_name")
    cant_judge = combine((warnings[1],), coverage=failed)
    assert cant_judge.level == C
    assert ids(cant_judge.top_reasons) == ("apk_unreadable",)


def test_coverage_keeps_protection_detail_and_warned_missing_code_at_end():
    protection = KEY("packer_library", "present")
    packer = finding("packed_library", Effect.NEUTRAL, *protection)
    outcome = combine((packer,), protection=protection, coverage=replace(COVERED, has_dex=False))
    assert outcome.level == C
    assert ids(outcome.top_reasons) == ("code_visibility", "packed_library")
    assert entries(outcome)["packed_library"].folded_under == ()
    assert entries(outcome)["packed_library"].credited == frozenset()
    sms = finding("sms", Effect.CAUTION)
    warned = combine((sms, packer), protection=protection, coverage=replace(COVERED, has_dex=False))
    assert warned.level == S
    assert ids(warned.top_reasons) == ("sms",)
    assert entries(warned)["packed_library"].record == packer.record
    assert warned.ordered_findings[-1].record.id == "apps.code_visibility"
    assert entries(warned)["code_visibility"].record.effect == Effect.NEUTRAL
    assert "code_visibility" not in entries(combine((sms, packer), protection=protection))


@pytest.fixture
def capture(monkeypatch):
    calls = []
    original = apk.combine_apk_assessment

    def record(*args):
        result = original(*args)
        calls.append(result)
        return result

    monkeypatch.setattr(apk, "combine_apk_assessment", record)
    return calls


@pytest.mark.parametrize("permissions,has_service,has_launcher,legacy_level,requested,why,folded", [
    (("READ_SMS", "SYSTEM_ALERT_WINDOW"), True, False, L, "read SMS and draw over other apps",
     ("accessibility_sensitive", "hidden_sensitive"), ("sms", "overlay")),
    (("READ_SMS",), True, True, L, "read SMS", ("accessibility_sensitive",), ("sms",)),
    (("SYSTEM_ALERT_WINDOW",), True, True, L, "draw over other apps", ("accessibility_sensitive",), ("overlay",)),
    (("READ_SMS",), False, True, S, None, ("sms",), ()),
    (("RECEIVE_SMS",), True, True, S, None, ("sms", "accessibility"), ()),
    (("RECEIVE_SMS", "SYSTEM_ALERT_WINDOW"), True, False, L, "receive SMS and draw over other apps",
     ("accessibility_sensitive", "hidden_sensitive"), ("sms", "overlay")),
    (("READ_SMS", "RECEIVE_SMS"), True, True, L, "read SMS and receive SMS", ("accessibility_sensitive",), ("sms",)),
    (("READ_SMS", "RECEIVE_SMS", "SYSTEM_ALERT_WINDOW"), True, False, L,
     "read SMS, receive SMS, and draw over other apps", ("accessibility_sensitive", "hidden_sensitive"), ("sms", "overlay")),
])
def test_accessibility_why_names_and_folds_only_declared_companions(
    capture, local_lists, permissions, has_service, has_launcher, legacy_level, requested, why, folded,
):
    components = [service("BIND_ACCESSIBILITY_SERVICE")] if has_service else []
    if has_launcher:
        components.append(launcher())
    report = apk.check_apk(archive(xml(components=components, permissions=permissions)))
    result, = capture
    assert report.level == result.level == legacy_level
    assert ids(result.top_reasons) == why
    assert report.reasons == [record.title for record in result.top_reasons]
    by_id = entries(result)
    if requested is None:
        assert "accessibility_sensitive" not in by_id
    else:
        detail = (
            "The declared accessibility service could interact with screens. "
            f"The manifest also requests permission to {requested}. This is a warning sign, not proof of behaviour."
        )
        assert by_id["accessibility_sensitive"].record.title == "Accessibility and sensitive permissions are declared together."
        assert by_id["accessibility_sensitive"].record.detail == detail
        assert next(item.detail for item in report.evidence if item.id == "apps.accessibility_sensitive") == detail
    assert {name: by_id[name].folded_under for name in ("sms", "overlay") if name in by_id} == {
        name: ("apps.accessibility_sensitive",) if name in folded else ()
        for name, declared in (("sms", ("READ_SMS", "RECEIVE_SMS")), ("overlay", ("SYSTEM_ALERT_WINDOW",)))
        if set(declared) & set(permissions)
    }


def test_accessibility_fold_requires_every_named_permission():
    read = ("sms_permission", "READ_SMS")
    receive = ("sms_permission", "RECEIVE_SMS")
    overlay = ("overlay_permission", "SYSTEM_ALERT_WINDOW")
    combo = finding("accessibility_sensitive", Effect.DANGER,
                    ("accessibility_service", "service"), read, receive, overlay)
    combo = replace(combo, record=replace(combo.record, detail="The manifest also requests permission to read SMS."))
    result = combine((combo, finding("sms", Effect.CAUTION, read, receive), finding("overlay", Effect.CAUTION, overlay)))
    assert result.level == L
    assert ids(result.top_reasons) == ("accessibility_sensitive", "sms", "overlay")
    assert entries(result)["sms"].folded_under == entries(result)["overlay"].folded_under == ()


def test_row_checker_requires_the_specific_permission_in_why():
    from scripts.apk_lv4c_signoff import ACCESSIBILITY, verified_cover

    read = ("sms_permission", "READ_SMS")
    receive = ("sms_permission", "RECEIVE_SMS")
    overlay = ("overlay_permission", "SYSTEM_ALERT_WINDOW")
    copy = (
        "The declared accessibility service could interact with screens. "
        "The manifest also requests permission to read SMS. This is a warning sign, not proof of behaviour."
    )
    new = {
        "reasons": [(ACCESSIBILITY, "Accessibility and sensitive permissions are declared together.")],
        "accessibility_copy": {"detail": copy},
    }
    reps = ((ACCESSIBILITY, (read, receive, overlay)),)
    assert verified_cover("apps.sms", reps, (read,), new) == ACCESSIBILITY
    assert verified_cover("apps.sms", reps, (read, receive), new) is None
    assert verified_cover("apps.overlay", reps, (overlay,), new) is None
    assert verified_cover("apps.sms", reps, (read,), {**new, "reasons": []}) is None


def test_row_checker_rejects_disguise_absent_from_call_trace():
    from scripts.apk_lv4c_signoff import verified_cover

    new = {"reasons": [
        ("apps.gambling_disguised", "The gambling-related app label shares no word with the package name."),
    ]}
    cue = (("same_gambling_name", "label:teenpatti"),)
    assert verified_cover("apps.gambling_keywords", (("apps.gambling_content", cue),), cue, new) is None


def test_row_checker_rejects_mixed_support():
    from scripts.apk_lv4c_signoff import verified_cover

    new = {"reasons": [("apps.contacts_sms", "The manifest combines contacts and SMS access.")]}
    keys = (("sms_permission", "READ_SMS"), ("delivery_source", "telegram"))
    assert verified_cover("apps.sms", (("apps.contacts_sms", keys),), keys, new) is None
    assert verified_cover("apps.sms", (("apps.contacts_sms", keys[:1]),),
                          (*keys[:1], ("sms_permission", "RECEIVE_SMS")), new) is None


def test_row_checker_tracks_approved_and_pending_rows(tmp_path):
    import json
    from scripts.apk_lv4c_diff import compare, digest
    from scripts.apk_lv4c_signoff import write_signoff

    evidence_ids = ["apps.sms", "apps.delivery"]
    old = {
        "level": S.value, "reasons": list(zip(evidence_ids, ("SMS warning", "Delivery warning"))),
        "evidence_order": evidence_ids, "evidence_payload": dict.fromkeys(evidence_ids, "payload"),
        "permissions": [], "categories": [],
    }
    new = {**old, "reasons": old["reasons"][::-1]}
    key = ("synthetic::approval", "check_apk", 1)
    effects = dict.fromkeys(evidence_ids, Effect.CAUTION.value)
    capture = {"other_goldens": dict.fromkeys(range(69), "same"), "warning_cases": 1, "info_reasons": [],
               "traces": [], "exit": 0, "effects": [(key, effects)]}
    before = {**capture, "rows": [(key, old)]}
    after = {**capture, "rows": [(key, new)]}
    pair = (({key: old}, 0, 0, before), ({key: new}, 0, 0, after))
    rows = dict.fromkeys(("default", "baseline"), pair)
    for head in rows:
        for side, content in (("before", before), ("after", after)):
            (tmp_path / f"{head}-{side}.json").write_text(json.dumps(content))
    report = tmp_path / "comparison.md"
    row = "L4C-" + digest(("default", key))[:14]
    change = digest((old, new))
    assert compare(rows, "test", {row: {"digest": change, "owner_approval": "test owner reference"}}, report)
    assert write_signoff(report, tmp_path) == 0
    assert compare(rows, "test", {row: {"digest": change}}, report)
    with pytest.raises(SystemExit, match="stale or incomplete approvals"):
        write_signoff(report, tmp_path)


def test_fold_trace_belongs_to_one_call(tmp_path):
    from scripts.apk_lv4c_diff import Recorder

    recorder = Recorder(tmp_path, tmp_path / "capture.json", False)
    report = apk.unreadable().model_dump(mode="json")
    trace = [("apps.sms", [("apps.contacts_sms", [("sms_permission", "READ_SMS")])],
              [("sms_permission", "READ_SMS")])]
    source = ("fixture::source", "check_apk", 1)
    other = ("fixture::other", "worker", 1)
    recorder.add(source, report, trace)
    recorder.add(other, report)
    assert recorder.rows[source] == recorder.rows[other]
    assert recorder.traces == {source: trace}


@pytest.mark.parametrize("filename", (None, "invitation.apk"))
def test_upload_api_fallback_describes_warnings_in_why(monkeypatch, local_lists, filename):
    from fastapi.testclient import TestClient
    from shield.api import main as api
    from test_apk_lv3e1 import multipart

    monkeypatch.setattr(permission_classifier, "score", lambda _: True)
    fields = {"delivery_source": "message", "context": "invite"}
    warnings = {"apps.ap11_context", "apps.delivery", "apps.permission_profile"}
    if filename:
        fields["file_name"] = filename
        warnings.add("apps.ap11_filename")
    response = multipart(TestClient(api.app), archive(), fields)
    assert response.status_code == 200
    report = response.json()
    assert report["schema_version"] == "6" and report["level"] == L.value
    assert len(report["reasons"]) == 3
    assert {item["id"] for item in report["evidence"] if item["effect"] in {"caution", "danger"}} == warnings
    categories = [f for f in report["details"]["facts"] if f["key"].startswith("category_")]
    category, = categories
    assert category["key"] == "category_none"
    ending = "See Why and Other observations." if filename else "Each one is listed under Why."
    assert category["value"] == "The warning signs found do not match a specific threat category. " + ending


def test_india_and_source_examples_are_ranked(capture, local_lists, monkeypatch, tmp_path):
    from fixtures_apk_lv6a import SBI, seed_brands

    seed_brands(monkeypatch, tmp_path, [SBI])
    save_list(apk.RBI_PATH, [LISTED])
    for case in CASES:
        sample = case.build()
        save_list(catalog.CATALOG_PATH, sample.catalogue)
        report = apk.check_apk(sample.data, **sample.options)
        assert report.schema_version == "6"
        assert report.level.value == case.current
        assert report.reasons == [record.title for record in capture[-1].top_reasons]
        assert report.evidence == [item.record.to_evidence() for item in capture[-1].ordered_findings]
        assert len({item.id for item in report.evidence}) == len(report.evidence)
        if case.id == "G7":
            detail = entries(capture[-1])
            assert ids(capture[-1].top_reasons)[0] == "gambling_source"
            for name in ("delivery", "gambling_keywords"):
                assert detail[name].folded_under == ("apps.gambling_source",)
    assert len(capture) == 21


@pytest.mark.parametrize("source,exact_source", [
    ("telegram", "Telegram"),
    ("whatsapp", "WhatsApp"),
    ("external_link", "a direct link"),
    ("message", "a message"),
    ("play_store", None),
    ("website", None),
    ("unknown", None),
])
def test_gambling_delivery_source_in_why(source, exact_source, capture, local_lists):
    data = archive(xml(package="com.example.casino", app={"label": "Casino"}))
    report = apk.check_apk(data, Answers(delivery_source=source, context="other"))
    selected = "gambling_source" if source in {"telegram", "whatsapp", "external_link"} else "delivery"
    result = capture[-1]
    why = {item.id: item.title + " " + item.detail for item in report.evidence if item.title in report.reasons}
    assert len(why) <= 3
    if exact_source is None:
        assert "delivery" not in entries(result) and "gambling_source" not in entries(result)
        assert all("outside the Play Store" not in line for line in why.values())
    else:
        assert f"through {exact_source}" in why[f"apps.{selected}"]
        assert "outside the Play Store" in why[f"apps.{selected}"]
    if selected == "gambling_source":
        assert report.level == L
        for name in ("delivery", "gambling_keywords"):
            assert entries(result)[name].folded_under == ("apps.gambling_source",)
    else:
        assert report.level == S


@pytest.mark.parametrize("receive", (False, True))
def test_manifest_branches_and_requested_component_distinction(capture, local_lists, monkeypatch, receive):
    monkeypatch.setattr(permission_classifier, "score", lambda _: True)
    perms = ["READ_SMS", "SEND_SMS", "READ_CONTACTS", "CAMERA", "QUERY_ALL_PACKAGES", "BIND_DEVICE_ADMIN"]
    filters = [intent(["android.provider.Telephony.SMS_RECEIVED"], priority=(16, 999))]
    if receive:
        perms.append("RECEIVE_SMS")
    parts = [receiver("BIND_DEVICE_ADMIN"), service("BIND_ACCESSIBILITY_SERVICE"),
             component("receiver", {"name": ".Sms"}, filters=filters),
             service("BIND_NOTIFICATION_LISTENER_SERVICE")]
    apk.check_apk(archive(xml(components=parts, permissions=perms, sdk=(16, 22)),
                          dex=dex(["SmsManager", "ContactsContract", "okhttp"])))
    items = entries(capture[-1])
    sms = ("READ_SMS", "RECEIVE_SMS") if receive else ("READ_SMS",)
    assert items["accessibility_sensitive"].support == KEY("accessibility_service", "service") | KEY("sms_permission", *sms)
    assert items["accessibility_packages"].support == KEY("accessibility_service", "service") | KEY("package_management", "QUERY_ALL_PACKAGES")
    assert ("requested_permission", "android.permission.BIND_DEVICE_ADMIN") in items["device_admin"].support
    assert ("device_admin", "receiver") in items["device_admin"].support
    assert ("requested_permission", "android.permission.BIND_ACCESSIBILITY_SERVICE") not in items["permission_profile"].support
    assert ("notification_listener", "service") in items["hidden_sensitive"].support
    assert ("old_target_sdk", 22) in items["old_target_dangerous"].support
    priority = ("sms_receiver_priority", "high")
    assert (priority in items["sms_interception"].support) is receive
    assert (priority in items["dex_sms"].support) is receive
    assert items["contacts_sms"].support <= items["loan_profile"].support <= items["dex_contacts_network"].support


def test_dex_and_resource_observation_identity(capture, local_lists):
    code = dex(["https://t.co/api.telegram.org/botSYNTHETIC_ONLY", "https://example.invalid", "WebView", "loadUrl"], classes=1)
    apk.check_apk(archive(xml(permissions=["INTERNET"]), dex=code))
    detail = entries(capture[-1])
    mask = ("dex_url", 13)
    for name in ("dex_destination", "dex_telegram", "dex_webview"):
        assert mask in detail[name].support
    assert ("dex_url", 1) in detail["dex_webview"].support - detail["dex_destination"].support
    code = dex(["api.telegram.org/botSYNTHETIC_ONLY", "https://t.co/example"])
    report = apk.check_apk(archive(xml(permissions=["READ_SMS"]), dex=code))
    detail = entries(capture[-1])
    assert ids(capture[-1].top_reasons) == ("dex_telegram", "sms", "dex_destination")
    assert report.reasons == [
        "The code strings contain a Telegram bot endpoint clue.",
        "The manifest requests access to read or receive SMS.",
        "The code strings contain an IP-address URL or a hand-listed shortener.",
    ]
    assert detail["sms"].folded_under == ()
    assert ("dex_marker", "api.telegram.org/bot") in detail["dex_telegram"].support

    for bundled in (False, True):
        extra = [("resources.arsc", resources("real money betting"))]
        if bundled:
            extra.append(("assets/a.txt", b"real money betting"))
        apk.check_apk(archive(xml(app={"label": (1, 0x7f010000)}), extras=extra))
        detail = entries(capture[-1])
        support = detail["gambling_content"].support
        assert ("same_gambling_name", "label:betting") in support
        assert len(support) == 1 + bundled
    assert "SYNTHETIC_ONLY" not in repr(capture[-1].ordered_findings)


def test_loan_profile_keeps_manifest_detail_alongside_generic_dex_profile(capture, local_lists):
    data = archive(xml(permissions=["READ_CONTACTS", "READ_SMS", "CAMERA"]),
                   dex=dex(["ContactsContract", "okhttp"]))
    report = apk.check_apk(data)
    assert report.level == L
    assert ids(capture[-1].top_reasons) == ("dex_contacts_network", "loan_profile", "contacts_sms")
    assert entries(capture[-1])["loan_profile"].folded_under == ()
    assert entries(capture[-1])["sms"].folded_under == ("apps.contacts_sms",)
    assert report.reasons[1] == "The manifest combines contacts, SMS and additional personal-data access."
    assert {"android.permission." + permission for permission in ("READ_CONTACTS", "READ_SMS", "CAMERA")} == set(
        next(f.value for f in report.details.facts if f.key == "permissions").splitlines())


@pytest.mark.parametrize("label", ("TEENPatti minimum deposit", "Teenpatti minimum deposit"))
def test_resolved_resource_label_has_one_credited_teen_patti_warning(capture, local_lists, label):
    data = archive(xml(package="com.example.deposit", app={"label": (1, 0x7f010000)}),
                   extras=[("resources.arsc", resources(label, "withdraw winnings"))])
    report = apk.check_apk(data)
    result, = capture
    detail = entries(result)
    alias = ("same_gambling_name", "label:teenpatti")
    assert report.level == S
    assert ids(result.top_reasons) == ("gambling_content",)
    assert detail["gambling_content"].credited == {
        alias, ("gambling_text", "Resource text:payment:minimum deposit"),
        ("gambling_text", "Resource text:payment:withdraw winnings"),
    }
    assert detail["gambling_keywords"].support == {alias}
    assert detail["gambling_keywords"].credited == frozenset()
    assert detail["gambling_keywords"].folded_under == ("apps.gambling_content",)


@pytest.mark.parametrize("target", [
    "example", "casino", "place bet", "bet amount", "minimum deposit",
    "ordinary text", "privacy policy casino", "casino withdrawal amount",
])
def test_gambling_deadline_matches_41ab106_at_each_window(monkeypatch, local_lists, target):
    root = Path(__file__).resolve().parents[1]
    legacy = ModuleType("lv4c_legacy_gambling_content")
    monkeypatch.setitem(sys.modules, legacy.__name__, legacy)
    if commit_state("41ab106") == "absent":
        pytest.skip("commit 41ab106 is not in this repository (history reset 2026-12-16); see BUGS.md")
    source = subprocess.check_output(
        ["git", "show", "41ab106:src/shield/apps/gambling_content.py"], cwd=root)
    exec(compile(source, "41ab106:gambling_content.py", "exec"), legacy.__dict__)
    legacy.Clues.support = lambda *_: frozenset()

    data = archive(xml(app={"label": (1, 0x7f010000)}), extras=[
        ("resources.arsc", resources("Example", "casino", "place bet")),
        ("assets/betting.txt", b"bet amount"),
        ("assets/payment.txt", b"minimum deposit"),
        ("assets/last.txt", b"ordinary text"),
        ("assets/excluded.txt", b"privacy policy casino"),
        ("assets/combined.txt", b"casino withdrawal amount"),
    ])
    current_scan = gambling_content.scan_archive

    def run(module, scan, deadline):
        ticks = 0
        checks = []
        last_check = 0
        reads = []
        provenance = []
        original_exclude = module.EXCLUDE
        code = getattr(module, "_scan_archive", scan).__code__
        timed = False

        def enter(code_entered, _):
            nonlocal timed
            if code_entered is code:
                timed = True
            elif code_entered.co_name == "_phrase_support":
                provenance.append(timed)

        def leave(code_left, _, result):
            nonlocal timed
            if code_left is code:
                timed = False

        def measure(code_executed, _):
            nonlocal ticks
            if code_executed.co_filename != __file__:
                # Each opcode includes the C operation it invokes. Appends
                # and phrase enumeration cost time just like regex searches.
                ticks += 1

        def monotonic():
            nonlocal last_check
            last_check = ticks
            if timed:
                checks.append(ticks)
            return ticks

        def exclude(text):
            if timed and sys._getframe(1).f_locals.get("source") in gambling_content.APP_TEXT:
                reads.append((text.strip(), last_check))
            return original_exclude.search(text)

        def tracked_scan(*args):
            monitor = sys.monitoring
            tool = monitor.PROFILER_ID
            events = monitor.events
            monitor.use_tool_id(tool, "APK clock test")
            monitor.register_callback(tool, events.PY_START, enter)
            monitor.register_callback(tool, events.PY_RETURN, leave)
            monitor.register_callback(tool, events.PY_UNWIND, leave)
            monitor.register_callback(tool, events.INSTRUCTION, measure)
            try:
                monitor.set_events(tool, events.PY_START | events.PY_RETURN | events.PY_UNWIND | events.INSTRUCTION)
                return scan(*args)
            finally:
                monitor.set_events(tool, 0)
                for event in (events.PY_START, events.PY_RETURN, events.PY_UNWIND, events.INSTRUCTION):
                    monitor.register_callback(tool, event, None)
                monitor.free_tool_id(tool)

        with monkeypatch.context() as patch:
            patch.setattr(module, "time", SimpleNamespace(monotonic=monotonic))
            patch.setattr(module, "scan_seconds", lambda: deadline)
            patch.setattr(module, "EXCLUDE", SimpleNamespace(search=exclude))
            patch.setattr(gambling_content, "scan_archive", tracked_scan)
            report = apk.check_apk(data)
        coverage = next(f.value for f in report.details.facts if f.key == "gambling_coverage")
        return report.level, coverage, [(text, tick - checks[0]) for text, tick in reads], provenance

    run(legacy, legacy.scan_archive, float("inf"))
    run(gambling_content, current_scan, float("inf"))
    full = run(legacy, legacy.scan_archive, float("inf"))
    candidate_full = run(gambling_content, current_scan, float("inf"))
    # A deadline at the target check misses that window. One instruction later
    # allows it through, even if it repeats a betting clue already recorded.
    index = next(i for i, (text, _) in enumerate(full[2]) if text == target)
    cutoff = full[2][index][1]
    for allowance, end in ((cutoff + 1, index + 1), (cutoff, index)):
        old = run(legacy, legacy.scan_archive, allowance)
        new = run(gambling_content, current_scan, allowance)
        assert old[2] == full[2][:end]
        if target == "minimum deposit":
            # Losing this one window changes the level, even though betting
            # wording was already found in two earlier resource windows.
            assert old[0] == (S if end > index else N)
        assert new[:3] == old[:3]
    assert full[:3] == candidate_full[:3]
    assert candidate_full[3] and not any(candidate_full[3])


@pytest.mark.parametrize("before_reply_cutoff", (True, False))
def test_optional_resource_provenance_respects_worker_deadline(monkeypatch, local_lists, before_reply_cutoff):
    data = archive(xml(app={"label": (1, 0x7f010000)}),
                   extras=[("resources.arsc", resources("Casino deposit to play"))])
    clock = 0.0
    scans = []
    timed = gambling_content._scan_archive
    add = gambling_content._ResourcePhrases.add

    def finish_timed_scan(*args):
        nonlocal clock
        clues = timed(*args)
        clock = 58.0 if before_reply_cutoff else 59.9
        return clues

    def record_replay(self, value, source):
        nonlocal clock
        scans.append(value)
        clock += 0.2
        return add(self, value, source)

    monkeypatch.setattr(gambling_content, "time", SimpleNamespace(monotonic=lambda: clock))
    monkeypatch.setattr(gambling_content, "_scan_archive", finish_timed_scan)
    monkeypatch.setattr(gambling_content._ResourcePhrases, "add", record_replay)
    token = gambling_content._worker_deadline.set(60.0)
    try:
        report = apk.check_apk(data)
    finally:
        gambling_content._worker_deadline.reset(token)
    assert report.level == S and clock < 60.0
    assert bool(scans) is before_reply_cutoff


def test_comparator_out_preserves_default_report(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("lv4c_diff", root / "scripts/apk_lv4c_diff.py")
    comparator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(comparator)
    tracked = tmp_path / "default.md"
    replay = tmp_path / "replay.md"
    tracked.write_text("Original report\n")
    capture = {"other_goldens": dict.fromkeys(range(69), "same"), "warning_cases": 0, "info_reasons": []}
    monkeypatch.setattr(comparator, "ROOT", tmp_path)
    monkeypatch.setattr(comparator, "REPORT", tracked)
    monkeypatch.setattr(comparator, "snapshot", Path.mkdir)
    monkeypatch.setattr(comparator, "run_pytest", lambda *args, **kwargs: ({}, 0, 0, capture))
    monkeypatch.setattr(comparator.subprocess, "check_output", lambda *args, **kwargs: "abc123\n")
    monkeypatch.setattr(sys, "argv", ["apk_lv4c_diff.py", "--out", str(replay)])
    assert comparator.main() == 0
    assert tracked.read_text() == "Original report\n"
    contents = replay.read_text()
    assert contents.startswith("# Lv4c APK fixture comparison\n")
    assert "**Level changes: 0. Reason-list changes: 0.**" in contents
    monkeypatch.setattr(sys, "argv", ["apk_lv4c_diff.py"])
    assert comparator.main() == 0
    assert tracked.read_text() == contents


def test_one_parser_and_one_production_call_site(capture, local_lists, monkeypatch):
    original = apk.read_open_apk
    runs = []

    def read(*args, **kwargs):
        runs.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(apk, "read_open_apk", read)
    args = Answers(delivery_source="unknown", context="other", deposit_to_play="yes", advance_fee="yes")
    report = apk.check_apk(archive(xml(components=[launcher()])), answers=args, loan_access="yes")
    assert len(runs) == len(capture) == 1
    assert report.level == L
    detail = entries(capture[0])
    assert "loan_answer" not in detail
    assert detail["deposit_answer"].support.isdisjoint(detail["advance_fee_answer"].support)
    assert detail["deposit_answer"].record.effect == Effect.CAUTION
    assert detail["advance_fee_answer"].record.effect == Effect.DANGER

    root = Path(apk.__file__).parent
    callers = []
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text())
        for fn in (node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)):
            for call in (node for node in ast.walk(fn) if isinstance(node, ast.Call)):
                if isinstance(call.func, ast.Name) and call.func.id == "combine_apk_assessment":
                    callers.append((path.name, fn.name))
    assert callers == [("apk.py", "_finish_apk_assessment")]


def test_worker_and_direct_agree_on_model_and_late_answer_phase(local_lists, monkeypatch):
    monkeypatch.setattr(permission_classifier, "score", lambda _: True)
    cases = (
        (archive(xml()), S),
        (archive(xml(permissions=["READ_SMS"])), L),
    )

    async def compare():
        async with pool_context(job_path="worker_faults.check_with_permission_flag") as pool:
            for data, level in cases:
                direct = apk.check_apk(data, loan_access="yes")
                worker = await pool.submit(data, {"loan_access": "yes"})
                assert worker.model_dump_json() == direct.model_dump_json()
                assert direct.level == level
                assert any(item.id == "apps.permission_profile" for item in direct.evidence)

    asyncio.run(compare())


@pytest.mark.parametrize("source,level,loan_tier", [
    ("model", S, "suspicious"),
    ("content", S, "suspicious"),
    ("filename", S, "suspicious"),
    ("hash", L, "suspicious"),
    ("delivery", L, "likely"),
])
def test_upload_answers_run_between_early_and_late_findings(source, level, loan_tier, capture, local_lists, monkeypatch):
    data = archive(xml())
    options = {"loan_access": "yes"}
    if source == "model":
        monkeypatch.setattr(permission_classifier, "score", lambda _: True)
    elif source == "content":
        data = archive(xml(), extras=[("assets/game.txt", b"casino minimum deposit")])
    elif source == "filename":
        options["declared_type"] = "pdf"
    elif source == "hash":
        monkeypatch.setattr(apk.hash_reputation, "lookup", lambda _: ("malicious", True))
        options["hash_lookup"] = True
    else:
        data = archive(xml(app={"label": "Casino"}))
        options["answers"] = Answers(delivery_source="whatsapp", context="other", loan_access="yes")
    report = apk.check_apk(data, **options)
    assert report.level == level
    assert entries(capture[-1])["loan_answer"].record.tier == loan_tier
