"""F1-L §A3.3 tests. All inputs are invented or frozen Appendix A examples."""
import ast
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import sys
from time import perf_counter

import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sms_v2_f1_loan as loan

EXAMPLES = json.loads((ROOT / "tests/fixtures/sms_v2_f1_loan_examples.json").read_bytes())


@pytest.mark.parametrize("row", EXAMPLES, ids=[r["id"] for r in EXAMPLES])
def test_appendix(row):
    hit = loan.detect(row["text"])
    assert (hit.fraud, hit.offer) == (row["fraud"], row["offer"])


@pytest.mark.parametrize("claim", [
    "pre-approved loan", "pre approved loan", "preapproved loan", "get your personal loan approved",
    "loan could be sanctioned", "loan will be disbursed", "loan to be released",
    "loan subject to approval", "loan not approved", "loan could not be approved",
    "loan rejected", "loan declined",
])
def test_unrealized_claim_has_no_d(claim):
    hit = loan.detect(claim + ". Tap to withdraw.")
    assert not hit.parts.D and not hit.fraud


@pytest.mark.parametrize("action", ["https://sample.example.test/claim/loan-approved",
                                    "<PHONE>", "call for queries", "for queries call <PHONE>"])
def test_contact_is_not_receive_push(action):
    hit = loan.detect("Karz approved. " + action)
    assert hit.parts.D and not hit.parts.A1 and not hit.fraud


def test_action_window_and_global_offer_veto():
    for action, part in [("Reply to collect the amount.", "A1"),
                         ("A charge has to be paid.", "A3")]:
        prefix = "Eligible loan approved. "
        outside = loan.detect(prefix + "Archive this notice. " + action)
        assert outside.parts.O and getattr(outside.parts, part)
        assert (outside.fraud, outside.offer) == (0, 0)
        assert loan.detect(prefix + action).fraud == 1


def test_warning_uses_one_sentence_without_extending_the_window():
    hit = loan.detect("Loan approved. Caution: pay a service fee to release it. Reply to receive.")
    assert hit.parts.W and not hit.parts.A3 and hit.parts.A1 and not hit.fraud
    hit = loan.detect("Report fraud at 1930: loan ready for release. Udhar sanctioned. Accept it.")
    assert len(hit.parts.D) == len(hit.parts.L) == 1 and hit.fraud


@pytest.mark.parametrize("reference", ["Your application", "application ABC-77", "loan account",
    "LAN XXXX", "LAN 3471", "as per your request", "you applied", "you requested"])
def test_application_reference_window(reference):
    claim = "The loan is sanctioned. "
    push = "Verify to get the funds."
    assert not loan.detect(reference + ": " + claim + push).fraud
    assert loan.detect(reference + ". " + claim + push).fraud
    assert loan.detect(reference + ": " + claim + "Pay insurance charges to receive the funds.").fraud


def test_reference_uses_folded_view():
    raw = "LAN XX34: Loan sanctioned. Verify to receive."
    assert loan.view(raw).startswith("LAN XXea:")
    assert not loan.detect(raw).parts.Q


def test_fee_must_be_demanded():
    for msg in ["A processing fee is displayed.", "Do not pay the processing fee to receive it."]:
        assert not loan.detect("Loan approved. " + msg).parts.A3
    assert loan.detect("Loan approved. Fee needs to be paid.").fraud


def test_scoped_loan_cues():
    hit = loan.detect("Credit card approved. Click to receive.")
    assert hit.parts.A1 and (hit.fraud, hit.offer) == (0, 0)
    gap = "The " + "blue " * 16 + "paper. "
    hit = loan.detect("Loan. " + gap + "Approved and eligible. Reply to get it.")
    assert hit.parts.L and not hit.parts.D and not hit.parts.O
    assert loan.detect("Loan. Approved. Reply to receive.").fraud  # _near across a stop


@pytest.mark.parametrize("word", ["loan", "loans", "karz", "udhaar", "udhar"])
def test_loan_words_and_mixed_case(word):
    hit = loan.detect(f"{word.upper()} SANCTION HO CHUKA. Paise LENE KE LIYE call kariye.")
    assert hit.fraud


@pytest.mark.parametrize("offer", ["pre approved", "eligible hain", "up to ₹", "get a home loan",
    "check your limit", "interest rate as low as", "9% p.a.", "2% per month", "terms and conditions apply",
    "offer valid", "quick approval", "approval in 3 hours", "apply karo", "avail"])
def test_offer_framing(offer):
    assert loan.detect("Loan: " + offer).offer


def test_view_spans_and_immutable_result():
    raw = "9876501234 — LOAN sanctioned. Call to receive."
    v = loan.view(raw)
    assert "<PHONE>" in v and "9876501234" not in v
    hit = loan.detect(raw)
    for name, wording in [("L", "loan"), ("D", "sanctioned"), ("A1", "call to receive")]:
        (span,) = getattr(hit.parts, name)
        assert v[slice(*span)].lower() == wording
    with pytest.raises(FrozenInstanceError):
        hit.parts.D = ()


def test_50k_partial_matches():
    text = ("Loan approved. Call to receiv. Pay processing fe. " * 1050)[:50_000]
    assert len(text) == 50_000
    start = perf_counter()
    hit = loan.detect(text)
    elapsed = perf_counter() - start
    assert hit.parts.D and not hit.fraud
    assert elapsed < 1.0, elapsed


def test_detector_has_no_io_or_network_imports():
    tree = ast.parse(Path(loan.__file__).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not {a.name.split(".")[0] for a in node.names} & {"requests", "socket", "pathlib"}
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] not in {"requests", "socket", "pathlib"}
        if isinstance(node, ast.Call):
            assert getattr(node.func, "id", "") != "open"
            assert getattr(node.func, "attr", "") not in {"open", "read_text", "read_bytes"}


@pytest.mark.parametrize("warning", ["beware", "fraud alert", "scam alert", "caution", "be careful",
    "never click", "do not respond", "report at", "1930", "cybercrime.gov.in"])
def test_all_warning_forms_suppress_the_sentence(warning):
    hit = loan.detect(f"{warning}: loan approved, pay registration fee to receive it")
    assert hit.parts.W and not any((hit.parts.L, hit.parts.D, hit.parts.A1, hit.parts.A3))


@pytest.mark.parametrize("state", ["released", "credited", "transferred", "processed", "activated",
    "ready for withdrawal", "credit ho gayi", "mil gaya"])
def test_completed_vocabulary(state):
    assert loan.detect(f"Loan {state}. Tap to get the amount.").fraud


def test_warning_request_does_not_join_purpose_or_veto_offer():
    hit = loan.detect("Eligible loan. Caution: install to receive.")
    assert not hit.parts.A1 and hit.offer


def test_support_call_is_not_a_request_even_near_a_receive_phrase():
    assert not loan.detect("To receive funds is optional. For queries call <PHONE>.").parts.A1
