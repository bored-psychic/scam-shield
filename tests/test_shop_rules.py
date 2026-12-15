import pytest

from shield.contracts import Effect, Level, Report
from shield.core.fold import fold
from shield.core.report import to_report
from shield.core.router import analyse
from shield.messages.shop_rules import shop_rule_hits


S1_FIRES = [
    "Store policy: No refunds or returns.",
    "NO REFUND / NO RETURN / NO CANCELLATION",
    "We never accept returns.",
    "Our shop does not offer any refunds.",
    "Cancellations are not allowed under any circumstances.",
    "No orders can be refunded.",
    "Orders cannot be cancelled.",
    "All purchases are non-refundable.",
    "All orders are non-returnable, even if the item arrives damaged.",
    "Refund nahi milega. Yeh shop ka rule hai.",
    "Return ya cancellation bilkul nahi hota hai.",
    "No refunds, even if you receive the wrong item.",
    "No refunds for any reason.",
    "No returns on orders.",
]

S1_QUIET = [
    "No returns on sale items.",
    "Non-refundable shipping fee.",
    "Refund within 7 days if damaged.",
    "No refunds after 30 days.",
    "No cancellation once the parcel ships.",
    "No refunds unless the product is faulty.",
    "No returns.\nException: damaged or defective goods.",
    "Clearance items:\nNo returns.",
    "No return without proof of purchase.",
    "Our store does not have a no-refund policy.",
    "We don't have a no-refund policy.",
    "No cancellation fee applies to this order.",
    "No return label is needed.",
    "No refunds have been issued yet.",
    "This is the point of no return.",
    "Return nahi milega after 7 days.",
    "Read the policy at https://example.invalid/help/no-refund.",
    "No refunds for gift wrap.",
    "Our shop does not offer refunds for made-to-order pieces.",
]

S2_FIRES = [
    "COD: Pay the Rs 49 shipping fee before dispatch.",
    "Cash on delivery: send ₹99 in advance for shipping.",
    "Pay Rs 199 to confirm your COD order.",
    "The COD charge is payable before we ship.",
    "Send the booking charge upfront for cash-on-delivery.",
    "Rs. 299 confirmation fee required before dispatch for COD.",
    "COD available. Advance shipping charge: Rs 79.",
    "COD confirm karne ke liye Rs 99 bhejo.",
    "COD order dispatch se pehle ₹149 booking charge bhar do.",
    "Cash on delivery\nPay Rs 69 in advance, balance at delivery.",
    "COD: advance fee required.",
    "COD Rs 49 advance.",
    "Do not hesitate to pay Rs 99 in advance for COD shipping.",
    "For COD, the ₹99 handling fee must be paid before delivery.",
    "COD confirmation ke liye Rs 149 bhej do.",
    "For COD, pay the Rs 99 booking fee in advance and the balance at delivery.",
    "Pay ₹99 in advance for cash on delivery.",
]

S2_QUIET = [
    "Rs 49 COD charge payable at delivery.",
    "COD fee added to your bill.",
    "Cash-on-delivery fee is collected upon delivery.",
    "Prepaid orders get a Rs 99 discount. COD is also available.",
    "For prepaid orders, pay the Rs 99 shipping fee upfront. COD is also available.",
    "COD remains available, or pay online in advance to save Rs 99.",
    "Do not pay any advance for a cash-on-delivery order.",
    "Never send a shipping charge before dispatch for COD.",
    "There is no need to pay the booking fee in advance for COD.",
    "Do not, under any circumstances, send ₹99 upfront for COD.",
    "No advance shipping charge for COD.",
    "For COD, advance shipping charges are not required.",
    "COD ke liye pehle Rs 99 mat bhejo.",
    "COD ke liye advance Rs 99 pay mat karo.",
    "Beware of scammers who ask you to pay Rs 99 in advance for COD.",
    "Pay the Rs 49 shipping fee before dispatch for your prepaid order.",
    "Pay Rs 99 on delivery for COD orders.",
    "Confirm your COD order by replying YES before dispatch.",
    "Never pay COD charges in advance, pay the full order amount at delivery.",
    "For COD, you may pay the Rs 49 shipping fee upfront if you prefer.",
    "Pay the Rs 99 shipping fee in advance for preorders: https://example.invalid/help/cod.",
]


@pytest.mark.parametrize("text", S1_FIRES)
def test_absolute_shop_policy(text):
    assert [hit["code"] for hit in shop_rule_hits(fold(text)[0])] == ["S1"]


@pytest.mark.parametrize("text", S2_FIRES)
def test_cod_advance_request(text):
    assert [hit["code"] for hit in shop_rule_hits(fold(text)[0])] == ["S2"]


def test_shop_rule_titles_fit_evidence_limit():
    text = "No refunds. COD: pay Rs 99 in advance for shipping."
    hits = shop_rule_hits(fold(text)[0])
    assert [hit["code"] for hit in hits] == ["S1", "S2"]
    for hit in hits:
        assert len(hit["title"]) <= 120


@pytest.mark.parametrize("text", S1_QUIET + S2_QUIET)
def test_honest_shop_wording(text):
    assert shop_rule_hits(fold(text)[0]) == []


class FixedTextHead:
    thresholds = (0.4, 0.8)

    def __init__(self, score):
        self.score_value = score

    def score(self, text):
        return self.score_value


@pytest.mark.parametrize("text, evidence_id, reason", [
    ("Shop policy: Nо rеfu\u200bnds or returns.", "rule.shop_no_refund",
     "The shop states that it gives no refunds or returns under any condition, which is common in fake online shops."),
    ("СОD: Pay ₹99 in advаnce for shipping.", "rule.shop_cod_advance",
     "The seller requests advance payment for a cash-on-delivery order, for which payment is due at delivery."),
])
def test_folded_shop_evidence(text, evidence_id, reason):
    head = FixedTextHead(0.0)
    assert not analyse(text, head, None, fold=False)["shop_rules"]
    report = to_report(text, analyse(text, head, None, fold=True), input="message")
    evidence = next(e for e in report.evidence if e.id == evidence_id)
    assert report.level == Level.SUSPICIOUS
    assert reason in report.reasons
    assert evidence.title == reason and evidence.effect == Effect.CAUTION
    assert evidence.quote == text[slice(*evidence.span)]
    assert any(e.id == "fold.hidden" for e in report.evidence)
    advice = "Do not pay any advance for a cash-on-delivery order."
    assert (advice in report.advice) == (evidence_id == "rule.shop_cod_advance")
    assert Report.model_validate_json(report.model_dump_json()) == report


@pytest.mark.parametrize("score, expected", [(0.0, 1), (0.5, 1), (1.0, 2)])
def test_shop_rules_only_floor_at_suspicious(score, expected):
    text = "No refunds. COD: pay Rs 99 in advance for shipping."
    result = analyse(text, FixedTextHead(score), None)
    assert result["level"] == expected
    assert [hit["code"] for hit in result["shop_rules"]] == ["S1", "S2"]


def test_shop_floor_also_applies_after_advice_and_sender_rules():
    text = "Never share your OTP. No refunds."
    head = FixedTextHead(0.5)
    result = analyse(text, head, None, safety_cap=True, sender="JM-JIOCPN-P")
    assert result["level"] == 1
    assert to_report(text, result).level == Level.SUSPICIOUS


@pytest.mark.parametrize("text", [
    "COD: Pay Rs 20 in advance.",
    "Cash on delivery: pay Rs 500 before dispatch.",
    "Pay Rs 1,200 to confirm your COD order.",
    "COD: Pay ₹0.50 upfront.",
    "COD: Send 150000 rupees before we ship.",
    f"COD: Pay Rs {'9' * 150} before dispatch.",
    f"COD available for an order of Rs {'9' * 150}. Pay a small advance before dispatch.",
    "COD: Pay 500 before dispatch.",
    "COD: Pay a small advance before we ship.",
    "Cash on delivery: pay a small token amount upfront.",
    "COD: Send a small advance to confirm your order.",
    "COD: Small token amount upfront.",
    "COD available. Advance shipping charge.",
    "COD: Advance is required.",
    "COD ke liye pehle ₹7 pay karo.",
    "COD confirm karne ke liye Rs 2,500 bhej do.",
    "COD ke liye pehle pay karna hoga.",
    "COD ke liye thoda advance dena hoga.",
    "COD order ke liye dispatch se pehle advance bhejo.",
    "COD order dispatch se pehle shipping charge bhar do.",
])
def test_cod_advance_works_with_any_amount_or_without_one(text):
    assert [hit["code"] for hit in shop_rule_hits(fold(text)[0])] == ["S2"]


@pytest.mark.parametrize("text", [
    "Pay the Rs 1,200 COD charge at delivery to confirm your order.",
    f"Pay the Rs {'9' * 150} COD charge at delivery to confirm your order.",
    "Please pay the COD fee upon delivery.",
    "Pay a small handling fee at delivery for COD orders.",
    "Pay in advance for a discount on prepaid orders, or choose COD.",
    "Cash on delivery is available. Save on prepaid orders when you pay upfront.",
    "For COD orders, please do not pay before dispatch.",
    "COD ke liye pehle pay mat karo.",
    f"COD: Advance Rs {'9' * 150} is optional.",
    "COD: An advance notice is required before dispatch.",
    "COD: Send your shipping address before dispatch.",
])
def test_cod_without_an_advance_payment_request_is_quiet(text):
    assert shop_rule_hits(fold(text)[0]) == []
