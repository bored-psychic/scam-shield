"""Word lists for the UPI-ID rules (docs/plans/multi_input.md 3.2 "Impersonation words" and "Name tokens, three lists").

The plan puts GOVT / BRANDS / PAY_APPS in `shield/core/claims.py`. W3 may only add files under `shield/transactions/`, so they live here until a later work
item moves them (nothing imports this module from outside the package). BRANDS is read from the link engine's brand file (`links/brands_india.json`,
read-only): tokens of 3+ letters minus PAY_APPS and GOVT, because a payment app's or a government body's name is in ordinary shop IDs and must not count as a
brand claim by itself.
"""
import json
import re
from pathlib import Path

# Words a refund / prize / KYC script puts in the ID itself (plan: whole tokens; 5+ letters also at the start or end of a longer token).
ID_WORDS = frozenset("refund cashback reward rewards prize lottery lucky kyc ekyc verify verification support customercare care helpdesk helpline "
                     "complaint unblock reactivate claim".split())
GOVT = frozenset("police cyber court rbi npci uidai aadhaar aadhar incometax itr gst epfo rto challan parivahan customs traffic govt gov pmkisan".split())
# Payment apps and aggregators (names reviewed by Prajval, plan section 9 -- the list below is the plan's, not extended).
PAY_APPS = frozenset("paytm phonepe gpay googlepay bhim bharatpe razorpay payu cashfree mobikwik freecharge cred amazonpay pinelabs instamojo".split())

_BRANDS_FILE = Path(__file__).resolve().parents[1] / "links" / "brands_india.json"


def _load_brands() -> frozenset[str]:
    try:
        entries = json.loads(_BRANDS_FILE.read_text(encoding="utf-8"))["brands"]
    except (OSError, ValueError, KeyError):
        return frozenset()   # fail closed: no brand tokens means UP4b does not fire, never a crash
    return frozenset(t for b in entries for t in b["tokens"] if len(t) >= 3 and t.isalpha()) - PAY_APPS - GOVT


BRANDS = _load_brands()
MIN_EDGE_LEN = 5   # an ID word this long also counts at the start or end of a longer token ("itrefund" -> refund); shorter words only as whole tokens
_LEXICON = (ID_WORDS | GOVT | BRANDS | PAY_APPS)
_PIECE_MIN = 3


def tokens(local: str) -> list[str]:
    """Letter tokens of a UPI local part: split on . _ - and at letter/digit boundaries; digits are dropped (a phone number has no words in it)."""
    return re.findall(r"[a-z]+", local.lower())


def segment(token: str) -> list[str] | None:
    """token as the fewest lexicon words (each 3+ letters) that spell it exactly ("amazonrefund" -> amazon, refund), or None."""
    n = len(token)
    best: list[list[str] | None] = [None] * (n + 1)
    best[0] = []
    for i in range(1, n + 1):
        for j in range(max(0, i - 24), i - _PIECE_MIN + 1):
            if best[j] is not None and token[j:i] in _LEXICON:
                cand = best[j] + [token[j:i]]
                if best[i] is None or len(cand) < len(best[i]):
                    best[i] = cand
    return best[n]


def words_in(local: str) -> dict[str, list[str]]:
    """The lexicon words in a UPI local part, by list: {"id": [...], "govt": [...], "brand": [...], "payapp": [...]}, each in first-seen order, no repeats."""
    found: dict[str, list[str]] = {"id": [], "govt": [], "brand": [], "payapp": []}

    def add(kind: str, w: str) -> None:
        if w not in found[kind]:
            found[kind].append(w)

    for tok in tokens(local):
        parts = segment(tok)
        if parts is not None:
            for w in parts:
                for kind, lex in (("id", ID_WORDS), ("govt", GOVT), ("brand", BRANDS), ("payapp", PAY_APPS)):
                    if w in lex:
                        add(kind, w)
            continue
        for w in sorted(ID_WORDS):   # sorted: the same answer on every run
            if len(w) >= MIN_EDGE_LEN and len(tok) > len(w) and (tok.startswith(w) or tok.endswith(w)):
                add("id", w)
    return found
