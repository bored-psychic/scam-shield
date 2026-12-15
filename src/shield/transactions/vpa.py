"""UPI ID (VPA) grammar and lookup of one in a text (docs/plans/multi_input.md 3.2). String work only: no network, no files.

Grammar: `local@handle`, case-insensitive. local = [A-Za-z0-9][A-Za-z0-9._-]{1,63}; handle = [A-Za-z][A-Za-z0-9]{1,31}, no dot (a dot after the @ makes it an
e-mail address, as in pii.py). The handle is normalised to lower case; the local part keeps its case for display and is lower-cased for the rules.

The D11 fold (shield.core.fold) is applied to the two sides SEPARATELY, never to the whole string: the fold reads "@" as a leet "a", so folding
"name@0kaxis" in one piece gives "nameaokaxis". Each side is folded on its own and joined with the "@" the user typed (a full-width or small "@" counts as
an at-sign). `shown` is always the user's own characters and `span` its position in the text that was searched, so a quote and an underline are the user's.
"""
import re
from dataclasses import dataclass

from shield.core.fold import fold

AT_SIGNS = "@＠﹫"   # @, full-width @, small @
_LOCAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}")
_HANDLE = re.compile(r"[A-Za-z][A-Za-z0-9]{1,31}")
_TOKEN = re.compile(rf"[^\s{AT_SIGNS}]+[{AT_SIGNS}][^\s{AT_SIGNS}]+")
_EDGE_PUNCT = "()[]{}<>\"'`,;:!?.|"
MAX_ID_CHARS = 97   # 64 + @ + 32


@dataclass(frozen=True)
class Vpa:
    shown: str          # the ID as the user typed it (trimmed)
    span: tuple[int, int]   # [start, end) of `shown` in the text that was searched (code points)
    local: str          # folded local part, lower case
    typed_local: str    # the local part exactly as typed, lower-cased only (the raw view of the rules)
    handle: str         # folded handle, lower case: what the grammar and the rules read
    typed_handle: str   # the handle exactly as typed, lower-cased only: what the list lookup reads (a look-alike letter must not match a listed handle)
    cased_handle: str   # the handle exactly as typed, case kept (a capital I is a look-alike of l)
    disguised: bool     # the fold changed a character of the ID (a look-alike letter, an invisible character, a digit read as a letter)

    @property
    def canonical(self) -> str:
        return f"{self.local}@{self.handle}"


def read_vpa(s: str, base: int = 0) -> Vpa | None:
    """Parse one string as a UPI ID, or None if it is not one (no @, two @, a dot in the handle, a part outside the grammar, longer than MAX_ID_CHARS).
    base is the position of s[0] in the text s came from; spaces and edge punctuation are trimmed and the span counts from the first kept character."""
    chars = " \t\r\n" + _EDGE_PUNCT
    offset = base + len(s) - len(s.lstrip(chars))
    s = s.strip(chars)
    if not s or len(s) > 2 * MAX_ID_CHARS:
        return None
    ats = [i for i, c in enumerate(s) if c in AT_SIGNS]
    if len(ats) != 1:
        return None
    at = ats[0]
    raw_local, raw_handle = s[:at], s[at + 1:]
    local, _ = fold(raw_local)
    handle, _ = fold(raw_handle)
    local, handle = local.strip(), handle.strip()
    if not (_LOCAL.fullmatch(local) and _HANDLE.fullmatch(handle)):
        return None
    disguised = (local != raw_local) or (handle != raw_handle) or s[at] != "@"
    return Vpa(shown=s, span=(offset, offset + len(s)), local=local.lower(), typed_local=raw_local.lower(), handle=handle.lower(), typed_handle=raw_handle.lower(), cased_handle=raw_handle, disguised=disguised)


def parse_upi_id(field: str | None) -> Vpa | None:
    """The whole field must be one UPI ID (surrounding spaces and quotes are ignored)."""
    return None if field is None else read_vpa(field)


def find_upi_ids(text: str) -> list[Vpa]:
    """Every UPI ID in a free text, in order, no repeats (by canonical form). A token with a dot in what would be its handle is an e-mail address and is skipped."""
    out: list[Vpa] = []
    seen: set[str] = set()
    for m in _TOKEN.finditer(text or ""):
        v = read_vpa(m.group(0), m.start())
        if v is not None and v.canonical not in seen:
            seen.add(v.canonical)
            out.append(v)
    return out


def phone_number(v: Vpa) -> bool:
    """Whether the local part is a 10-digit Indian mobile number (UP6: shown as a fact, never raises a level)."""
    return bool(re.fullmatch(r"[6-9][0-9]{9}", v.local))
