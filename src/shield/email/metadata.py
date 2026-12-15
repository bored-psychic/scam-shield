"""Bounded, in-memory email metadata and header parsing."""
import re
import unicodedata
from dataclasses import dataclass
from email import policy
from email.errors import MessageError
from email.parser import HeaderParser

import idna
from pydantic import BaseModel, Field, StrictStr

EMAIL_FIELDS = frozenset({"from_address", "reply_to", "display_name", "headers", "attachment_names"})
INVALID_EMAIL_FIELDS = "Check the email fields and their size limits."
MAX_ADDRESS_BYTES = 320
MAX_DISPLAY_BYTES = 256
MAX_HEADER_BYTES = 65_536
MAX_ATTACHMENT_BYTES = 255
MAX_ATTACHMENTS = 10
MAX_METADATA_BYTES = 67_584


class EmailFields(BaseModel):
    from_address: StrictStr | None = None
    reply_to: StrictStr | None = None
    display_name: StrictStr | None = None
    headers: StrictStr | None = None
    attachment_names: list[StrictStr] | None = Field(default=None, strict=True, max_length=MAX_ATTACHMENTS)

    def email_metadata(self):
        names = tuple(self.attachment_names or ())
        fields = (
            (self.from_address or "", MAX_ADDRESS_BYTES, True),
            (self.reply_to or "", MAX_ADDRESS_BYTES, True),
            (self.display_name or "", MAX_DISPLAY_BYTES, True),
            (self.headers or "", MAX_HEADER_BYTES, False),
            *((name, MAX_ATTACHMENT_BYTES, True) for name in names),
        )
        total = 0
        for value, limit, one_line in fields:
            size = len(value.encode("utf-8"))
            if size > limit or (one_line and control(value)):
                raise ValueError(INVALID_EMAIL_FIELDS)
            total += size
        if total > MAX_METADATA_BYTES or any(
            not name.strip() or "/" in name or chr(92) in name or name.strip() in {".", ".."}
            for name in names
        ):
            raise ValueError(INVALID_EMAIL_FIELDS)
        if not total:
            return None
        return EmailMeta(
            from_address=self.from_address or "", display_name=self.display_name or "",
            reply_to=self.reply_to or "", attachment_names=names, headers=self.headers or "",
        )


@dataclass(frozen=True)
class EmailMeta:
    from_address: str = ""
    display_name: str = ""
    reply_to: str = ""
    attachment_names: tuple[str, ...] = ()
    headers: str = ""


@dataclass(frozen=True)
class Mailbox:
    local: str
    domain: str
    display_name: str


@dataclass(frozen=True)
class Authentication:
    method: str
    result: str
    properties: dict[str, str]


@dataclass(frozen=True)
class ParsedMetadata:
    sender: Mailbox | None = None
    reply: Mailbox | None = None
    display_name: str = ""
    authentication: tuple[Authentication, ...] = ()
    issues: tuple[str, ...] = ()
    missing_from: bool = True


def control(text, allowed=""):
    return any(unicodedata.category(c) == "Cc" and c not in allowed for c in text)


def domain(value):
    """Canonical ASCII DNS name. No literals, URLs, or DNS lookups."""
    try:
        host = idna.encode(value.removesuffix("."), uts46=True, std3_rules=True).decode("ascii").lower()
    except (idna.IDNAError, UnicodeError):
        return None
    return host if "." in host and not host.rsplit(".", 1)[1].isdigit() else None


def _mailbox(message, field, values):
    if not values:
        return None, False
    if len(values) != 1:
        return None, True
    try:
        header = message[field]
        if header.defects or any(group.display_name is not None for group in header.groups):
            return None, True
        if len(header.addresses) != 1:
            return None, True
        address = header.addresses[0]
        host = domain(address.domain)
        if not address.username or not host or control(address.display_name) or control(address.username):
            return None, True
        return Mailbox(address.username, host, address.display_name), False
    except (MessageError, ValueError, TypeError, AttributeError, IndexError, RecursionError):
        return None, True


_METHODS = frozenset({"spf", "dkim", "dmarc"})
_RESULT = re.compile(r"\s*([a-z][\w-]*)(?:/\d+)?\s*=\s*([a-z][\w-]*)\b", re.I | re.ASCII)
_PROPERTY = re.compile(r'\s+([a-z][\w.-]*)\s*=\s*("(?:[^"\\]|\\.)*"|[^\s"]+)', re.I | re.ASCII)


def _clauses(value):
    """Remove comments and split on semicolons outside comments and quoted values."""
    clauses, part = [], []
    depth, quoted, escape = 0, False, False
    for char in value:
        if escape:
            escape = False
            if not depth:
                part.append(char)
        elif char == "\\" and (quoted or depth):
            escape = True
            if not depth:
                part.append(char)
        elif not quoted and char == "(":
            if not depth:
                part.append(" ")
            depth += 1
        elif depth:
            if char == ")":
                depth -= 1
        elif char == '"':
            quoted = not quoted
            part.append(char)
        elif char == ";" and not quoted:
            clauses.append("".join(part).strip())
            part.clear()
        else:
            part.append(char)
    if depth or quoted or escape:
        return []
    clauses.append("".join(part).strip())
    return clauses


def _authentication(value):
    clauses = _clauses(value)
    # Require an authserv-id rather than treating a result-like first token as one.
    if not clauses or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\s+\d+)?", clauses[0]):
        return (), False
    out = []
    for clause in clauses[1:]:
        match = _RESULT.match(clause)
        if not match or match[1].lower() not in _METHODS:
            continue
        method, result = match[1].lower(), match[2].lower()
        cursor = match.end()
        properties = {}
        while cursor < len(clause):
            prop = _PROPERTY.match(clause, cursor)
            if not prop or prop[1].lower() in properties or prop[1].lower() in _METHODS:
                return (), False
            properties[prop[1].lower()] = prop[2].strip('"')
            cursor = prop.end()
        out.append(Authentication(method, result, properties))
    return tuple(out), True


def parse_metadata(meta):
    """Never parse past the first blank line. Pasted addresses take precedence."""
    parser = HeaderParser(policy=policy.default)
    pasted = bool(meta.headers.strip())
    if pasted:
        normalized = meta.headers.replace("\r\n", "\n").replace("\r", "\n")
        block = re.split(r"(?m)^\n", normalized, maxsplit=1)[0]
        if not block or control(block, "\t\n"):
            return ParsedMetadata(issues=("headers",), missing_from=False)
    else:
        block = f"From: {meta.from_address}\nReply-To: {meta.reply_to}\n"
    try:
        message = parser.parsestr(block)
        raw = list(message.raw_items())
    except (MessageError, ValueError, TypeError, IndexError, RecursionError):
        return ParsedMetadata(issues=("headers",), missing_from=False)
    if pasted and (message.defects or not raw or message.get_payload()):
        return ParsedMetadata(issues=("headers",), missing_from=False)
    from_values = [v for k, v in raw if k.lower() == "from" and (pasted or v.strip())]
    reply_values = [v for k, v in raw if k.lower() == "reply-to" and (pasted or v.strip())]
    sender, bad_from = _mailbox(message, "From", from_values)
    reply, bad_reply = _mailbox(message, "Reply-To", reply_values)
    issues = [key for key, bad in (("from_address", bad_from), ("reply_to", bad_reply)) if bad]
    auth_value = next((v for k, v in raw if k.lower() == "authentication-results"), None)
    auth = ()
    if auth_value is not None:
        auth, valid = _authentication(auth_value)
        if not valid:
            issues.append("authentication")
    display = sender.display_name if sender else ""
    if not pasted and meta.display_name.strip():
        display = meta.display_name
    return ParsedMetadata(sender, reply, display, auth, tuple(issues), missing_from=not from_values)
