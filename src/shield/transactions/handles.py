"""UPI handles this checker knows. PLACEHOLDER until W9 (docs/plans/multi_input.md 2.6 / 8.1): NOT the NPCI list.

The plan wants a sourced NPCI list (`npci_handles.json`: every entry with source URL, retrieved date and who filled it in) and a loader that refuses an
entry without them. That file does not exist yet, so this module holds a short list of well-known handles written from general knowledge. It carries no
claim to be complete: COMPLETE is False, and every user-facing sentence that depends on the list (UP1, UP2, the fact sheet's Handle row) says what the list
is, instead of "NPCI's list".

W9 replaces the table below with the loaded NPCI file and sets COMPLETE = True; nothing else in this package changes. What the rest of the package may use:
    HANDLES        dict, lower-case handle -> existing mapped name and display kind (app or bank)
    COMPLETE       True only when HANDLES is the full sourced list
    list_name()    how a sentence names the list ("this checker's short list" now, "NPCI's list of UPI handles" once COMPLETE is True)
    lookup(h)      the display text for a listed handle, else None
    kind(h)        the mapped name's display kind (app or bank), else None
    lookalike(h)   the listed handle that h imitates (see below), else None
"""
from typing import Literal, TypedDict


SOURCE = "Based on a built-in list of common handles, not the official NPCI list."
RETRIEVED = "2026-11-04"
BY = "W3 placeholder (no person has checked it)"
COMPLETE = False


class HandleEntry(TypedDict):
    name: str
    kind: Literal["app", "bank"]


HANDLES: dict[str, HandleEntry] = {
    "ybl": {"name": "PhonePe", "kind": "app"},
    "ibl": {"name": "PhonePe", "kind": "app"},
    "axl": {"name": "PhonePe", "kind": "app"},
    "okaxis": {"name": "Google Pay", "kind": "app"},
    "oksbi": {"name": "Google Pay", "kind": "app"},
    "okhdfcbank": {"name": "Google Pay", "kind": "app"},
    "okicici": {"name": "Google Pay", "kind": "app"},
    "paytm": {"name": "Paytm", "kind": "app"},
    "apl": {"name": "Amazon Pay", "kind": "app"},
    "yapl": {"name": "Amazon Pay", "kind": "app"},
    "upi": {"name": "BHIM", "kind": "app"},
    "ikwik": {"name": "MobiKwik", "kind": "app"},
    "freecharge": {"name": "Freecharge", "kind": "app"},
    "sbi": {"name": "State Bank of India", "kind": "bank"},
    "icici": {"name": "ICICI Bank", "kind": "bank"},
    "hdfcbank": {"name": "HDFC Bank", "kind": "bank"},
    "axisbank": {"name": "Axis Bank", "kind": "bank"},
    "kotak": {"name": "Kotak Mahindra Bank", "kind": "bank"},
    "pnb": {"name": "Punjab National Bank", "kind": "bank"},
    "boi": {"name": "Bank of India", "kind": "bank"},
    "cnrb": {"name": "Canara Bank", "kind": "bank"},
    "idfcbank": {"name": "IDFC FIRST Bank", "kind": "bank"},
    "yesbank": {"name": "Yes Bank", "kind": "bank"},
    "indus": {"name": "IndusInd Bank", "kind": "bank"},
    "federal": {"name": "Federal Bank", "kind": "bank"},
    "unionbank": {"name": "Union Bank of India", "kind": "bank"},
    "barodampay": {"name": "Bank of Baroda", "kind": "bank"},
    "postbank": {"name": "India Post Payments Bank", "kind": "bank"},
    "airtel": {"name": "Airtel Payments Bank", "kind": "bank"},
    "jio": {"name": "Jio Payments Bank", "kind": "bank"},
}

MIN_LOOKALIKE_LEN = 4   # plan UP1: edit distance 1 only for handles of 4+ letters (3-letter handles such as ybl / ibl / axl are all one edit apart)
_CHAR_SWAPS = {"0": ("o",), "1": ("l", "i"), "5": ("s",)}


def list_name() -> str:
    return "NPCI's list of UPI handles" if COMPLETE else "this checker's short list of well-known handles"


def lookup(handle: str) -> str | None:
    entry = HANDLES.get(handle.lower())
    return entry["name"] if entry is not None else None


def kind(handle: str) -> Literal["app", "bank"] | None:
    entry = HANDLES.get(handle.lower())
    return entry["kind"] if entry is not None else None


def _fold_variants(h: str) -> set[str]:
    """The plan's look-alike fold: 0 -> o, 1 -> l / i, 5 -> s, rn -> m, vv -> w (upper-case I -> l is applied by the caller on the typed case)."""
    out = {h}
    for src, dst in _CHAR_SWAPS.items():
        out |= {v.replace(src, d) for v in list(out) for d in dst}
    out |= {v.replace("rn", "m").replace("vv", "w") for v in list(out)}
    return out


def _within_one_edit(a: str, b: str) -> bool:
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    i = 0
    while i < len(short) and short[i] == long_[i]:
        i += 1
    return short[i:] == long_[i + 1:]


def lookalike(handle: str, folded: str | None = None) -> str | None:
    """The listed handle that `handle` imitates, or None. Only for a handle that is NOT itself listed. `handle` is the typed handle; `folded` the same
    handle after the D11 fold (a Cyrillic letter, a zero-width character), if different. A handle imitates a listed one when (a) it equals it after the
    look-alike fold or the D11 fold, or (b) it is one edit away from it and both have 4+ letters. Deterministic: ties go to the alphabetically first handle."""
    h = handle.lower()
    if not HANDLES or h in HANDLES:   # no list loaded: nothing can be said (fail closed)
        return None
    typed = {h} | _fold_variants(h) | _fold_variants(handle.replace("I", "l").lower())
    if folded:
        typed |= {folded.lower()} | _fold_variants(folded.lower())
    exact = sorted(c for c in typed if c in HANDLES and c != h)
    if exact:
        return exact[0]
    if len(h) >= MIN_LOOKALIKE_LEN:
        near = sorted(k for k in HANDLES if len(k) >= MIN_LOOKALIKE_LEN and _within_one_edit(h, k))
        if near:
            return near[0]
    return None
