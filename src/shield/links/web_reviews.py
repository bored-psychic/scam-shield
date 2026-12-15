"""D39. Background search for aggregate domain review evidence. All result URLs are opaque."""
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
import re
import secrets
from threading import Lock, Timer
from time import monotonic
import unicodedata
from urllib.parse import urlsplit
from weakref import WeakKeyDictionary

import idna

from shield import config
from shield.contracts import Effect, Evidence, Level, Report, ReviewCounts, ReviewStatus, TrustpilotRating, WebReviews
from shield.core import net
from shield.core.advice import advice_for
from shield.core.risk import BANDS
from shield.links.lists import TOP_POPULAR, load_lists
from shield.links.lookalike import link_domain, raw_ip
from shield.links.platforms import SHORTENERS, platform_of, suffix_match
from textprep import extract_urls
from url_features import tld_ext

REVIEW_WINDOW_S = 45
REVIEW_WORKERS = 2
MARKETPLACES = {"amazon.in", "amazon.com", "flipkart.com", "meesho.com", "etsy.com", "ebay.com", "ebay.in"}
STRONG = re.compile(r"\b(?:scam|scammed|scammers?|fraud|fraudulent|fake|cheated|cheat|(?:not|never) received|"
                    r"(?:did not|didn t) receive|(?:not|never) delivered|no refund|refund not)\b")
NEGATED = re.compile(r"\b(?:not (?:a )?scam|no scam|isn t a scam|not fraud|not fake)\b")
FAKE_QUESTION = re.compile(r"\b(?:real or fake|fake or real)\b")
QUESTION = re.compile(r"\b(?:legit|legitimate|trustworthy|trusted)\b")
FLOORS = {"scam_talk", "low_rating"}
TRUSTPILOT_HOST = re.compile(r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*trustpilot\.com/?", re.I)
LINES = {
    "scam_talk": "Public discussion titles about this website raise concerns about possible scams or undelivered orders.",
    "low_rating": "Trustpilot shows an average rating of {value} from {votes} reviews for this website.",
    "legit_questions": "Some public discussion titles raise questions about this website.",
    "few_reviews": "Trustpilot lists fewer than 5 reviews for this website.",
    "none_found": "The search results checked did not meet the threshold for a review warning.",
}


def enabled():
    return (os.getenv("SHIELD_SELLER_REVIEWS") == "1" and bool(os.getenv("DATAFORSEO_LOGIN", "").strip())
            and bool(os.getenv("DATAFORSEO_PASSWORD", "").strip()))


def _hostname(value):
    """Canonical DNS name with a known suffix. Reject paths, credentials, ports and IP literals."""
    if not isinstance(value, str) or len(value) > 253:
        return None
    try:
        domain = idna.encode(value, uts46=True).decode("ascii")
    except idna.IDNAError:
        return None
    if domain.endswith(".") or raw_ip(domain) or not tld_ext(domain).top_domain_under_public_suffix:
        return None
    return domain


def _live_enabled():
    return config.LIVE_CHECKS and os.getenv("SHIELD_LIVE_CHECKS") != "0"


def review_target(host, *, shortener=False, destination=None):
    """Return the production search key and its exclusion reason, if any."""
    if shortener:
        if not destination:
            return None, "unresolved shortener"
        host, _ = link_domain(destination)
    original_host = host
    host = _hostname(host)
    if host is None:
        return None, "IP host" if isinstance(original_host, str) and raw_ip(original_host) else "invalid hostname"
    if suffix_match(host, SHORTENERS):
        return None, "unresolved shortener"
    _, reg = link_domain(host)
    if reg in MARKETPLACES:
        return None, "marketplace"
    domain = host if not shortener and platform_of(host) else reg
    rank = load_lists().tranco_rank(domain)
    if rank is not None and rank <= TOP_POPULAR:
        return None, f"Tranco top {TOP_POPULAR:,} (rank {rank:,})"
    return domain, None


def _target(link):
    domain, _ = review_target(link.host, shortener=link.shortener, destination=link.destination)
    return domain


def _publisher(item, domain):
    breadcrumb = item.get("breadcrumb") or ""
    if breadcrumb.startswith("https://"):
        host = urlsplit(breadcrumb.partition(" › ")[0]).hostname or ""
        if host == domain or host.endswith("." + domain):
            return None
        source = config.REVIEW_PUBLISHERS.get(suffix_match(host, config.REVIEW_PUBLISHERS))
    else:
        words = (item.get("website_name") or "").lower().split()
        name = words[0] if words else ""
        source = config.REVIEW_PUBLISHERS.get(name, name)
    if source in config.REVIEW_EXCLUDED or source not in config.REVIEW_PUBLISHERS.values():
        return None
    return source if config.REVIEW_PUBLISHERS.get(domain) != source else None


def _organic(item):
    if not isinstance(item.get("title"), str) or any(
            item.get(k) is not None and not isinstance(item[k], str) for k in ("website_name", "breadcrumb")):
        raise ValueError
    links = item.get("links")
    if links is not None and (not isinstance(links, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("title"), str) for row in links)):
        raise ValueError
    return (item["title"], *(row["title"] for row in links or [])), _rating(item.get("rating"))


def _rating(rating):
    if rating is None:
        return None
    if not isinstance(rating, dict):
        raise ValueError
    value, votes = rating.get("value"), rating.get("votes_count")
    if (type(value) not in (float, int) or type(votes) is not int
            or rating.get("rating_max") not in (None, 5) or not 0 <= value <= 5 or votes < 0):
        raise ValueError
    return TrustpilotRating(value=value, votes=votes)


def _compact(text):
    return re.sub("[^a-z0-9]", "", text)


def _first_result(rows):
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise ValueError
    return rows[0]


def _items(payload):
    if not isinstance(payload, dict) or type(payload.get("status_code")) is not int or payload["status_code"] != 20000:
        raise ValueError
    task = _first_result(payload.get("tasks"))
    if type(task.get("status_code")) is not int or task["status_code"] != 20000:
        raise ValueError
    items = _first_result(task.get("result")).get("items")
    if not isinstance(items, list):
        raise ValueError
    return items


def _trustpilot_paths(breadcrumb):
    parts = (breadcrumb or "").split(" › ")
    if not TRUSTPILOT_HOST.fullmatch(parts[0]):
        return [], False
    hosts = [_hostname(host) for part, host in zip(parts[1:], parts[2:]) if part == "review"]
    return hosts, len(parts) == 3 and len(hosts) == 1 and hosts[0] is not None


def _identity(host, domain):
    return domain if host in (domain, "www." + domain) else host


def _normal_title(raw):
    return " ".join(unicodedata.normalize("NFKC", raw.casefold()).replace("’", "'").split())


def _title_key(title):
    words = "".join(" " if unicodedata.category(char).startswith("P") else char for char in title)
    return " ".join(words.split())


def _summary(state, *, signals=(), **fields):
    rating = fields.get("trustpilot")
    reasons = [LINES[code].format(value=rating.value, votes=rating.votes) if code == "low_rating" else LINES[code]
               for code in signals]
    return ReviewStatus(state=state, signals=list(signals), reasons=reasons, floor=bool(FLOORS.intersection(signals)),
                        **fields)


@dataclass(frozen=True)
class ReviewThresholds:
    min_strong: int
    min_titles: int
    min_votes: int
    max_rating: float


def current_thresholds():
    return ReviewThresholds(config.REVIEW_MIN_STRONG, config.REVIEW_MIN_TITLES,
                            config.REVIEW_MIN_VOTES, config.REVIEW_LOW_VALUE)


def parse(domain, payload, *, thresholds=None):
    """Reduce one successful SERP task to counts and codes before anything is cached."""
    thresholds = thresholds if thresholds is not None else current_thresholds()
    label = _compact(domain.split(".")[0])
    # Match letters across spaces while rejecting matches inside a longer word.
    brand = r"(?<![^\W_])" + r"\s*".join(label) + r"(?![^\W_])"
    brand_match = re.compile(brand)
    copies = re.compile(r"\b(?:impersonat\w*|not the official|beware of fake " + brand
                        + r"|fake " + brand + r" (?:websites?|sites?|pages?|accounts?)|" + brand + r" clones?)\b")
    seen, publishers = set(), set()
    strong = questions = 0
    ratings = []
    review_paths = set()
    conflicting_identity = False
    for item in _items(payload):
        if not isinstance(item, dict) or not isinstance(item.get("type"), str):
            raise ValueError
        if item["type"] != "organic":
            continue
        titles, rating = _organic(item)
        publisher = _publisher(item, domain)
        if not publisher:
            continue
        if publisher == "trustpilot":
            paths, exact_path = _trustpilot_paths(item.get("breadcrumb"))
            paths = {_identity(host, domain) for host in paths if host is not None}
            review_paths.update(paths)
            title_hosts = {_hostname(link_domain(url)[0]) for url in extract_urls(_normal_title(titles[0]))} - {None}
            if paths and any(_identity(host, domain) not in paths for host in title_hosts):
                conflicting_identity = True
            if exact_path and paths == {domain} and rating is not None:
                ratings.append(rating)
        for raw in titles:
            title = _normal_title(raw)
            if title.startswith(("more results from", "read more")):
                continue
            words = _title_key(title)
            if len(label) < config.REVIEW_MIN_LABEL or not brand_match.search(words):
                continue
            publishers.add(publisher)
            key = brand_match.sub(label, words)
            if key in seen:
                continue
            seen.add(key)
            if copies.search(words):
                continue
            if STRONG.search(FAKE_QUESTION.sub(" ", NEGATED.sub(" ", words))):
                strong += 1
            elif QUESTION.search(words) or FAKE_QUESTION.search(words):
                questions += 1
    signals = []
    if strong >= thresholds.min_strong and strong + questions >= thresholds.min_titles:
        signals.append("scam_talk")
    elif strong == 0 and questions >= thresholds.min_titles:
        signals.append("legit_questions")
    if conflicting_identity or len(review_paths) > 1:
        ratings.clear()
    # Regional entries may repeat the same shop. Report one qualifying row without summing votes.
    ratings.sort(key=lambda rating: rating.votes, reverse=True)
    low = next((r for r in ratings if len(label) >= config.REVIEW_MIN_LABEL and r.votes >= thresholds.min_votes
                and r.value <= thresholds.max_rating), None)
    few = next((r for r in ratings if r.votes < config.REVIEW_FEW_VOTES), None)
    if low:
        signals.append("low_rating")
    elif few:
        signals.append("few_reviews")
    trustpilot = low or few or next(iter(ratings), None)
    return _summary("ready", counts=ReviewCounts(strong_titles=strong, question_titles=questions,
                    discussion_publishers=len(publishers)), trustpilot=trustpilot, signals=signals or ["none_found"])


def basic_authorization(login, password):
    return "Basic " + base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")


def request_review(domain, before_send, *, authorization):
    """Send the production search task through the dedicated review transport."""
    task = {"keyword": domain + " reviews", "location_code": int(os.getenv("SHIELD_REVIEW_LOCATION_CODE", "2840")),
            "language_code": "en", "device": "desktop", "depth": 10}
    return net.request(net.REVIEW_URL, "web_reviews", method="POST", json=[task],
                       headers={"Authorization": authorization}, before_review_send=before_send)


def fetch_payload(domain, before_send):
    """Send the production search task and return its decoded provider response."""
    authorization = basic_authorization(os.environ["DATAFORSEO_LOGIN"], os.environ["DATAFORSEO_PASSWORD"])
    response = request_review(domain, before_send, authorization=authorization)
    if response.status != 200:
        raise ValueError
    return json.loads(response.body)


def _lookup(domain, before_send):
    return parse(domain, fetch_payload(domain, before_send))


def _utcnow():
    return datetime.now(timezone.utc)


@dataclass(eq=False)
class ReviewKey:
    domain: str


@dataclass
class Entry:
    review: ReviewStatus
    deadline: float
    expiry: datetime | None = None
    sent: bool = False


def _disclosure(domain):
    return f"Google search via DataForSEO: '{domain} reviews'"


class ReviewCache:
    """One lock covers cache, tickets, dispatch reservations and shutdown."""
    def __init__(self, clock=_utcnow, capacity=5000, ticket_capacity=5000):
        self.clock = clock
        self.capacity = capacity
        self.ticket_capacity = ticket_capacity
        self.entries = OrderedDict()
        self.tickets = OrderedDict()
        # A job has one key for its lifetime. Active tickets keep that result available after
        # eviction or expiry from the reusable domain cache, even when the same domain is checked again.
        self._results = WeakKeyDictionary()
        self.lock = Lock()
        self.day = None
        self.attempts = 0
        self.closed = False
        self._jobs = 0
        self._watchdog = None
        self.pool = ThreadPoolExecutor(max_workers=REVIEW_WORKERS, thread_name_prefix="web-reviews", initializer=net.init_review_worker)

    def _fail(self, entry, now):
        entry.review = ReviewStatus(state="error", checked_at=now.date())
        entry.expiry = now + timedelta(hours=1)

    def _expire_pending(self, entry, now):
        if entry.review.state == "pending" and monotonic() >= entry.deadline:
            self._fail(entry, now)

    def _arm_deadline(self, deadline):
        # One watchdog publishes deadlines independently of the executor and status requests.
        if self._watchdog is not None:
            next_deadline, previous = self._watchdog
            if next_deadline <= deadline:
                return
            previous.cancel()

        def expire():
            with self.lock:
                if self._watchdog is None or self._watchdog[1] is not timer:
                    return
                self._watchdog = None
                now = self.clock()
                next_deadline = None
                for key in self.entries.values():
                    entry = self._results[key]
                    self._expire_pending(entry, now)
                    if entry.review.state == "pending" and (next_deadline is None or entry.deadline < next_deadline):
                        next_deadline = entry.deadline
                if next_deadline is not None:
                    self._arm_deadline(next_deadline)

        timer = Timer(max(0, deadline - monotonic()), expire)
        timer.daemon = True
        self._watchdog = deadline, timer
        timer.start()

    def _read(self, domain, now):
        key = self.entries.get(domain)
        if key is not None:
            entry = self._results[key]
            self._expire_pending(entry, now)
            expiry = entry.expiry
            if expiry is None or expiry > now:
                self.entries.move_to_end(domain)
                return key
            del self.entries[domain]
        return None

    def _expire_tickets(self, now):
        for ticket, (_, expiry) in list(self.tickets.items()):
            if expiry <= now:
                del self.tickets[ticket]

    def _ticket(self, key, now):
        self._expire_tickets(now)
        if len(self.tickets) >= self.ticket_capacity:
            self.tickets.popitem(last=False)
        ticket = secrets.token_urlsafe(24)
        while ticket in self.tickets:
            ticket = secrets.token_urlsafe(24)
        self.tickets[ticket] = key, now + timedelta(minutes=15)
        return ticket

    def status(self, ticket):
        with self.lock:
            now = self.clock()
            self._expire_tickets(now)
            issued = self.tickets.get(ticket)
            if issued is None:
                return None, None
            if not enabled() or not _live_enabled():
                return ReviewStatus(state="disabled"), None
            key, _ = issued
            entry = self._results[key]
            self._expire_pending(entry, now)
            return entry.review, _disclosure(key.domain) if entry.sent else None

    def _make_room(self, now):
        if len(self.entries) < self.capacity:
            return True
        for domain, key in list(self.entries.items()):
            expiry = self._results[key].expiry
            if expiry is not None and expiry <= now:
                del self.entries[domain]
        if len(self.entries) < self.capacity:
            return True
        victim = next((domain for domain, key in self.entries.items()
                       if self._results[key].review.state != "pending"), None)
        if victim is None:
            return False
        del self.entries[victim]
        return True

    def check(self, domain):
        future = None
        with self.lock:
            now = self.clock()
            if self.closed or not _live_enabled():
                return WebReviews(state="disabled"), None
            key = self._read(domain, now)
            if key is None:
                # Timed-out jobs can still occupy executor slots until the worker returns.
                if self._jobs >= self.capacity + REVIEW_WORKERS or not self._make_room(now):
                    return WebReviews(state="limited"), None
                key = ReviewKey(domain)
                self.entries[domain] = key
                entry = Entry(ReviewStatus(state="pending"), deadline=monotonic() + REVIEW_WINDOW_S)
                self._results[key] = entry
                try:
                    future = self.pool.submit(self._work, key)
                except RuntimeError:
                    self._fail(entry, now)
                else:
                    self._jobs += 1
                    self._arm_deadline(entry.deadline)
            entry = self._results[key]
            ticket = self._ticket(key, now)
            review = WebReviews(**entry.review.model_dump(), ticket=ticket)
            disclosure = _disclosure(domain) if entry.sent else None
        if future is not None:
            future.add_done_callback(lambda _: self._work_done(key))
        return review, disclosure

    def _work_done(self, key):
        with self.lock:
            self._jobs -= 1
            entry = self._results[key]
            if entry.review.state == "pending":
                # An initializer failure or cancellation can prevent the worker from running.
                self._fail(entry, self.clock())

    def _reserve(self, key, deadline):
        with self.lock:
            now = self.clock()
            entry = self._results[key]
            if entry.review.state != "pending":
                return False
            if deadline is not None:
                entry.deadline = min(entry.deadline, deadline)
            self._expire_pending(entry, now)
            if entry.review.state != "pending":
                return False
            if self.closed or not enabled() or not _live_enabled():
                entry.review, entry.expiry = ReviewStatus(state="disabled"), now
                return False
            if self.day != now.date():
                self.day, self.attempts = now.date(), 0
            try:
                cap = int(os.getenv("SHIELD_REVIEW_DAILY_CAP", "50"))
            except ValueError:
                cap = 0
            if self.attempts >= cap:
                entry.review = ReviewStatus(state="limited")
                entry.expiry = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                return False
            self.attempts += 1
            entry.sent = True
            self._arm_deadline(entry.deadline)
            return True

    def _work(self, key):
        with self.lock:
            entry = self._results[key]
            self._expire_pending(entry, self.clock())
            if entry.review.state != "pending":
                return
        try:
            review = _lookup(key.domain, lambda deadline=None: self._reserve(key, deadline))
        except Exception:
            # A provider, decoder or transport exception may contain private input. Do not retain or log it.
            review = ReviewStatus(state="error")
        with self.lock:
            entry = self._results[key]
            now = self.clock()
            self._expire_pending(entry, now)
            if entry.review.state != "pending":
                return  # Timeout, shutdown, the master stop or a quota denial already set the result.
            entry.review = review.model_copy(update={"checked_at": now.date()})
            entry.expiry = now + timedelta(hours=24 if review.state == "ready" else 1)

    def shutdown(self):
        with self.lock:
            self.closed = True
            now = self.clock()
            dispatched = False
            for key in self.entries.values():
                entry = self._results[key]
                if entry.review.state == "pending":
                    if entry.sent:
                        dispatched = True
                    else:
                        entry.review, entry.expiry = ReviewStatus(state="disabled"), now
            if not dispatched and self._watchdog is not None:
                self._watchdog[1].cancel()
                self._watchdog = None
        self.pool.shutdown(wait=False, cancel_futures=True)


CACHE = ReviewCache()


def apply(report: Report, *, allowed: bool):
    """Called only after /api/check has built the standalone link Report, including the ordinary fusion and meter."""
    child, = report.children
    link = child.link
    if link is None:
        return
    if not _live_enabled() or not allowed:
        link.web_reviews = WebReviews(state="disabled")
        return
    domain = _target(link)
    review, disclosure = CACHE.check(domain) if domain else (WebReviews(state="ineligible"), None)
    link.web_reviews = review
    if disclosure:
        link.sent.append(disclosure)
    child.evidence.extend(Evidence(id="web_reviews." + code, module="links", title=line, tag="Web reviews",
                                   effect=Effect.CAUTION if code in FLOORS else Effect.NEUTRAL)
                          for code, line in zip(review.signals, review.reasons, strict=True))
    report.reasons.extend(review.reasons[:max(0, 3 - len(report.reasons))])
    if review.floor:
        if child.level != Level.LIKELY_SCAM:
            child.level = Level.SUSPICIOUS
        if report.level not in (Level.SUSPICIOUS, Level.LIKELY_SCAM):
            report.level = Level.SUSPICIOUS
            report.risk_score = max(report.risk_score or 0, BANDS[report.level][0])
            report.advice = advice_for(report.level, report.category, input=report.input)
