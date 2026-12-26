"""The only code in src/shield (and src/update_link_lists.py) that may talk to the network (CLAUDE.md rule 8, decision D23).

What goes out, and where:
  * checks  (the live link checks, src/shield/links/live.py): a registered domain to its TLD registry over RDAP (hosts from IANA's RDAP bootstrap
             file, added by add_check_hosts()), the same domain to Cloudflare DNS-over-HTTPS and, only when RDAP has no registration date, to crt.sh;
             4-byte hash prefixes to Google Safe Browsing when SAFE_BROWSING_KEY is set. The link's own server or IP is never contacted.
  * expand  (the automatic live re-check or a retry): the short URL to a known link shortener, one HEAD request per hop, redirects off;
             the destination is never requested.
  * web_reviews (D39, dedicated worker only): one authenticated JSON POST to the fixed DataForSEO endpoint, with a total deadline.
  * update  (src/update_link_lists.py only, refused once forbid_updates() is called, which the API does at start-up): the list hosts.

Every call: https only, the host must match an allowlist exactly, IP literals are refused, redirects are off, no cookies, proxies or .netrc
(trust_env=False), a fixed User-Agent, a bounded response size and a timeout (ordinary link checks: at most 2 s). Nothing is logged: the httpx /
httpcore loggers are switched off below, and a failure becomes a NetError with a fixed status word, never the exception's text (which
contains the URL). Tests swap the transport with set_transport() so no test touches the real network.
"""
import asyncio
from contextlib import aclosing
import ipaddress
import logging
import math
import os
import re
import threading
from time import monotonic

import httpx

CALL_TIMEOUT = 2.0             # seconds, per call (D23: <= 2 s per call, <= 4 s per message; the message deadline is live.py's)
USER_AGENT = "ScamShield-linkcheck/1 (student project; domain lookups only)"
UPDATE_TIMEOUT = 120.0         # list downloads (update_link_lists.py) are large; never used by a check
REVIEW_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"
_worker = threading.local()


CHECK_HOSTS = {"cloudflare-dns.com", "crt.sh", "safebrowsing.googleapis.com"}
UPDATE_HOSTS = {"tranco-list.eu", "openphish.com", "raw.githubusercontent.com", "urlhaus-api.abuse.ch", "data.iana.org", "www.iana.org", "www.icann.org", "iptoasn.com"}
_rdap_hosts: set[str] = set()      # filled from the RDAP bootstrap file by add_check_hosts()
_expand_hosts: set[str] = set()    # the link shorteners (shield.links.platforms.SHORTENERS), filled by add_expand_hosts()
_updates_forbidden = False
# Owner-approved feature tables (apk_training_data), exact (host, path) pairs. Also needs SHIELD_APK_DATA_DOWNLOAD_APPROVED=1.
# The KronoDroid paths pin repository revision c6ec342167bc449967a802824d068900ac8120c5 (decision O3, docs/plans/apk_levels.md).
_KRONO = "/aleguma/kronodroid/c6ec342167bc449967a802824d068900ac8120c5/real_device/"
APK_TRAINING_DATA = frozenset({
    ("archive.ics.uci.edu", "/static/public/813/tunadromd.zip"),
    ("raw.githubusercontent.com", _KRONO + "real_malware_v1.zip"),
    ("raw.githubusercontent.com", _KRONO + "real_legitimate_v1.zip"),
})
_transport = None                  # tests: an httpx.MockTransport

# Off for good: at INFO httpx writes "HTTP Request: GET <url>", at DEBUG httpcore writes the host it connects to.
for _name in ("httpx", "httpcore"):
    _lg = logging.getLogger(_name)
    _lg.setLevel(logging.CRITICAL + 1)
    _lg.propagate = False
    _lg.addFilter(lambda record: False)


class NetError(Exception):
    """A failed call. .status is one of: refused (not allowed: never sent), offline, timeout, http_<code>, too_large, bad_response.
    The message is the status word only, so it can never carry a URL into a log or a traceback."""
    def __init__(self, status: str, *, http_status: int | None = None):
        super().__init__(status)
        self.status = status
        self.http_status = http_status
        self.partial = b""   # kind "update" only: what arrived before the connection was lost


class Response:
    def __init__(self, status: int, headers: dict, body: bytes, host: str):
        self.status, self.headers, self.body, self.host = status, headers, body, host


def init_review_worker():
    """Only the dedicated review pool initializes this thread-local permission."""
    _worker.reviews = True


def add_check_hosts(hosts):
    _rdap_hosts.update(h.lower() for h in hosts)

def add_expand_hosts(hosts):
    _expand_hosts.update(h.lower() for h in hosts)

def forbid_updates():
    global _updates_forbidden
    _updates_forbidden = True

def set_transport(transport):
    """Tests only: route every call through this httpx transport (None = the real network)."""
    global _transport
    _transport = transport


def allowed(url: str, kind: str, method: str = "GET") -> str | None:
    """The host if url may be requested for this kind of call, else None."""
    try:
        u = httpx.URL(url)
    except Exception:
        return None
    host = (u.host or "").lower()
    if u.scheme != "https" or not host or u.userinfo or u.port not in (None, 443):
        return None
    try:
        ipaddress.ip_address(host.strip("[]"))
        return None                      # an IP literal is never requested, whatever the list says
    except ValueError:
        pass
    if kind == "check":
        ok = host in CHECK_HOSTS or host in _rdap_hosts
    elif kind == "expand":
        ok = host in _expand_hosts
    elif kind == "update":
        ok = host in UPDATE_HOSTS and not _updates_forbidden
    elif kind == "web_reviews":
        ok = method == "POST" and url == REVIEW_URL
    elif kind == "apk_hash":
        ok = (method == "GET" and host == "www.virustotal.com" and re.fullmatch(r'/api/v3/files/[0-9a-f]{64}', u.path)
              and not u.query and not u.fragment)
    elif kind == "apk_training_data":
        ok = (method == "GET" and os.environ.get("SHIELD_APK_DATA_DOWNLOAD_APPROVED") == "1"
              and (host, u.path) in APK_TRAINING_DATA
              and not u.query and not u.fragment)
    else:
        ok = False
    return host if ok else None


def _transport_error(exc, *, http_status=None):
    if isinstance(exc, NetError):
        status = exc.status
    elif isinstance(exc, httpx.TimeoutException):
        status = "timeout"
    elif isinstance(exc, (httpx.ConnectError, httpx.NetworkError)):
        status = "offline"
    else:
        status = "bad_response"
    return NetError(status, http_status=http_status)


async def _review_post(url, host, headers, payload, timeout, max_bytes, before_send):
    end = monotonic() + timeout
    status = None
    try:
        async with asyncio.timeout(timeout) as deadline:
            async with httpx.AsyncClient(transport=_transport, follow_redirects=False, trust_env=False,
                                         timeout=timeout, cookies=None) as client:
                prepared = client.build_request("POST", url, headers=headers, json=payload)
                if monotonic() >= end:
                    raise TimeoutError
                if before_send is not None and not before_send(end):
                    raise NetError("refused")
                response = await client.send(prepared, stream=True)
                status = response.status_code
                try:
                    body = bytearray()
                    async with aclosing(response.aiter_bytes()) as chunks:
                        async for chunk in chunks:
                            if monotonic() >= end:
                                raise TimeoutError
                            body += chunk
                            if len(body) > max_bytes:
                                raise NetError("too_large")
                    result = Response(status, {k.lower(): v for k, v in response.headers.items()}, bytes(body), host)
                finally:
                    await response.aclose()
        # Discard a response even if the transport handled cancellation and returned data.
        if deadline.expired() or monotonic() >= end:
            raise TimeoutError
        return result
    except TimeoutError:
        raise NetError("timeout", http_status=status) from None
    except Exception as exc:
        raise _transport_error(exc, http_status=status) from None


def _review_request(url, host, headers, payload, timeout, max_bytes, before_send):
    loop = asyncio.new_event_loop()
    # A transport finalizer exception can include private request details.
    loop.set_exception_handler(lambda _loop, _context: None)
    try:
        return loop.run_until_complete(_review_post(url, host, headers, payload, timeout, max_bytes, before_send))
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            # Closing the loop does not wait for a cancelled system DNS lookup to finish.
            loop.close()


def request(url: str, kind: str = "check", *, method: str = "GET", params=None, headers=None, timeout: float = CALL_TIMEOUT,
            max_bytes: int = 2_000_000, json=None, before_review_send=None) -> Response:
    """One call with redirects disabled. The review dispatch hook receives the monotonic deadline."""
    host = allowed(url, kind, method)
    if host is None:
        raise NetError("refused")
    if kind == "web_reviews":
        if (not getattr(_worker, "reviews", False) or params is not None or json is None
                or not re.fullmatch(r"Basic [A-Za-z0-9+/]+=*", (headers or {}).get("Authorization", ""))):
            raise NetError("refused")
        try:
            timeout = float(os.environ.get("SHIELD_REVIEW_TIMEOUT_S", "30"))
        except ValueError:
            raise NetError("timeout") from None
        if not math.isfinite(timeout):
            raise NetError("timeout")
    elif json is not None or before_review_send is not None:
        raise NetError("refused")
    elif kind not in ("update", "apk_training_data"):
        timeout = min(timeout, CALL_TIMEOUT)
    if kind in ("apk_hash", "apk_training_data") and params:
        raise NetError("refused")
    if timeout <= 0:
        raise NetError("timeout")
    hdrs = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    hdrs.update(headers or {})
    body, ok = bytearray(), False
    try:
        if kind == "web_reviews":
            return _review_request(url, host, hdrs, json, timeout, max_bytes, before_review_send)
        with httpx.Client(transport=_transport, follow_redirects=False, trust_env=False, timeout=timeout, cookies=None) as client:
            with client.stream(method, url, params=params, headers=hdrs, json=json) as r:
                ok = r.status_code == 200
                if method != "HEAD":
                    for chunk in r.iter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            raise NetError("too_large")
                return Response(r.status_code, {k.lower(): v for k, v in r.headers.items()}, bytes(body), host)
    except NetError:
        raise
    except Exception as exc:
        err = _transport_error(exc)
        if kind == "update" and ok:
            err.partial = bytes(body)
        raise err from None
