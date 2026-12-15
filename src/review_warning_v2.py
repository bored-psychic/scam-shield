"""Rule W for the offline D39 pilot. Result URLs are examined as strings."""

import re
from urllib.parse import unquote, urlsplit

from shield.links.web_reviews import _items

ARTICLE_PATHS = {"malwaretips.com": ("/blogs/", "MalwareTips"), "bbb.org": ("/scamtracker/", "BBB")}
SOURCE_NAMES = {
    "MalwareTips": re.compile(r"\bmalware\s*tips\b", re.I),
    "BBB": re.compile(r"\b(?:bbb|better business bureau)\b", re.I),
    "Trustpilot": re.compile(r"\btrust\s*pilot\b", re.I),
}
VERDICT_PHRASES = r"scam[\s-]+(?:store|site|alert)|fraudulent|exposed|do\s+not\s+buy"
VERDICT = re.compile(rf"\b(?:{VERDICT_PHRASES})\b", re.I)
NEGATED = re.compile(rf"\b(?:not|never|no)(?:\s+(?:a|an|the))?\s+(?:{VERDICT_PHRASES})\b", re.I)
SENTENCE = re.compile(r"(?:[^.!?]|\.(?=\S))+[.!?]?")
QUESTION_START = re.compile(r"^[\s\"'“‘]*(?:is|are|was|were|could|can|should|does|did|whether)\b", re.I)
QUESTION_CHOICE = re.compile(r"\b(?:legit(?:imate)?\s+or\s+(?:a\s+)?scam|scam\s+or\s+legit(?:imate)?)\b", re.I)
TEXT_RATING = re.compile(
    r"\b(?:rating|rated|trustscore)\s*:?\s*(\d+(?:\.\d+)?)\s*(?:/\s*|out of\s+)5(?:\.0+)?(?!\d|\.\d)", re.I,
)
MAX_RATING = 2.5


def label_publishers(source_note):
    return {publisher for publisher, pattern in SOURCE_NAMES.items() if pattern.search(source_note)}


def has_verdict(text):
    for match in SENTENCE.finditer(text):
        sentence = match[0].strip()
        if sentence.endswith("?") or QUESTION_START.match(sentence):
            continue
        if VERDICT.search(QUESTION_CHOICE.sub(" ", NEGATED.sub(" ", sentence))):
            return True
    return False


def has_low_rating(item, title, snippet):
    rating = item.get("rating")
    if rating is not None:
        if not isinstance(rating, dict) or rating.get("rating_max") not in (None, 5):
            return False
        value = rating.get("value")
        return type(value) in (int, float) and 0 <= value <= MAX_RATING
    values = [float(value) for text in (title, snippet) for value in TEXT_RATING.findall(text)]
    return bool(values) and max(values) <= MAX_RATING


def warning_publishers(domain, payload):
    # Match the whole DNS name, allowing the usual www prefix and sentence punctuation.
    exact_domain = re.compile(rf"(?<![\w.-])(?:www\.)?{re.escape(domain)}(?![\w-]|\.[\w.-])", re.I)
    publishers = set()
    for item in _items(payload):
        url = item.get("url")
        if item["type"] != "organic" or not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url)
            host = parsed.hostname or ""
        except ValueError:
            continue
        if parsed.scheme not in {"https", "http"} or parsed.username is not None:
            continue
        path = unquote(parsed.path)
        title = item["title"]
        snippet = item.get("description")
        snippet = snippet if isinstance(snippet, str) else ""
        article = ARTICLE_PATHS.get(host.removeprefix("www."))
        if article:
            prefix, publisher = article
            if (path.startswith(prefix) and (exact_domain.search(title) or exact_domain.search(unquote(url)))
                    and (has_verdict(title) or has_verdict(snippet))):
                publishers.add(publisher)
        elif host == "trustpilot.com" or host.endswith(".trustpilot.com"):
            if path.rstrip("/").lower() == f"/review/{domain.lower()}" and has_low_rating(item, title, snippet):
                publishers.add("Trustpilot")
    return publishers
