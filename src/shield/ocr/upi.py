"""Read candidate payment addresses from OCR text without following URIs."""

import re
from urllib.parse import parse_qsl, urlsplit

from shield.transactions.vpa import parse_upi_id


_TOKEN = re.compile(r"""[a-z][a-z0-9+.-]*://[^\s<>"'`]+|[^\s,:;()\[\]{}<>"'`]+""", re.I)
_URI = re.compile(r"^upi://pay/?\?", re.I)
_BAD_ESCAPE = re.compile(r"%(?![0-9a-f]{2})", re.I)
_URI_EDGE = ".,:;!?|()[]{}<>\"'`"


def _address_from_uri(token: str) -> str | None:
    if not _URI.match(token) or _BAD_ESCAPE.search(token):
        return None
    try:
        uri = urlsplit(token)
        if uri.fragment:
            return None
        fields = parse_qsl(uri.query, keep_blank_values=True, errors="strict", max_num_fields=32)
    except ValueError:
        return None
    addresses = [value for key, value in fields if key == "pa"]
    return addresses[0] if len(addresses) == 1 else None


def upi_ids_from_screenshot(text: str) -> list[str]:
    ids: dict[str, str] = {}
    for match in _TOKEN.finditer(text):
        token = match.group()
        address = _address_from_uri(token.rstrip(_URI_EDGE)) if "://" in token else token
        vpa = parse_upi_id(address)
        if vpa is not None:
            ids.setdefault(vpa.canonical, vpa.shown)
    return list(ids.values())
