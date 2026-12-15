"""Collect the owner-approved D39 search results using the app's DataForSEO request."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from decimal import Decimal
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from review_eval import (
    DOMAINS_PATH, LEGACY_ERROR, RAW_DIR, SAFE_RETRY_ERRORS, UNCERTAIN_ERRORS, ManifestError,
    attempt_error, error_label, load_manifest, status_code,
)
from review_eval_v2 import NEW_WORDINGS, RAW_V2_DIR, SPLIT_PATH
from shield.core import net
from shield.links import web_reviews

PRICE_PER_QUERY = Decimal("0.002")
SUCCESS_CODE = 20000
AUTH_CODE = 40100
RESERVED = "dispatch_unconfirmed"


def save_attempt(path, payload=None, **metadata):
    document = {"collected_at": datetime.now(timezone.utc).isoformat(), "response": payload, **metadata}
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(document, file)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def retry_state(path, *, require_auth_status=False):
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        category = attempt_error(document)
    except FileNotFoundError:
        return "missing"
    except (ValueError, KeyError, RecursionError):
        return None  # A damaged file may represent a paid attempt.
    if category and document.get("prior_uncertain") is True:
        return RESERVED
    if require_auth_status and category == "auth_failed":
        http = status_code(document.get("http_status"), 100, 599)
        provider = status_code(document.get("provider_status"), 10_000, 99_999)
        if provider == 40101 or (http != 401 and provider != AUTH_CODE):
            return None
    return category


def can_attempt(state, retry_uncertain):
    return (state in {"missing", LEGACY_ERROR} | SAFE_RETRY_ERRORS
            or retry_uncertain and state in UNCERTAIN_ERRORS)


def archive_attempt(path):
    # Keep the previous attempt available until the replacement is published atomically.
    history = path.parent / "history"
    history.mkdir(exist_ok=True)
    archived = history / f"{path.stem}.{uuid4().hex}.json"
    os.link(path, archived)
    return archived


def authorization_from_env():
    login, password = (os.getenv(name, "") for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"))
    if not login.strip() or not password.strip() or ":" in login:
        return None, ()
    try:
        authorization = web_reviews.basic_authorization(login, password)
    except UnicodeError:
        return None, ()
    secret_literals = tuple(json.dumps(secret)[1:-1] for secret in (login, password, authorization[6:]))
    return authorization, secret_literals


class AttemptFailure(Exception):
    """Only fixed categories and numeric status codes cross the collection boundary."""

    def __init__(self, category, http_status=None, provider_status=None):
        super().__init__(category)
        self.metadata = {"error_category": category, "http_status": http_status,
                         "provider_status": provider_status}


def provider_status(payload):
    if not isinstance(payload, dict):
        return None
    top = status_code(payload.get("status_code"), 10_000, 99_999)
    tasks = payload.get("tasks")
    task = tasks[0] if isinstance(tasks, list) and tasks and isinstance(tasks[0], dict) else {}
    task_code = status_code(task.get("status_code"), 10_000, 99_999)
    if AUTH_CODE in (top, task_code):
        return AUTH_CODE
    return next((code for code in (top, task_code) if code not in (None, SUCCESS_CODE)), top or task_code)


def decode_response(domain, response, secret_literals):
    http = status_code(response.status, 100, 599)
    try:
        payload = json.loads(response.body)
    except (ValueError, RecursionError):
        payload = None
    provider = provider_status(payload)
    if http == 401 or provider == AUTH_CODE:
        raise AttemptFailure("auth_failed", http, provider)
    if http != 200:
        raise AttemptFailure("http_error", http, provider)
    if provider not in (None, SUCCESS_CODE):
        raise AttemptFailure("provider_error", http, provider)
    try:
        captured = json.dumps(payload)
        if any(secret in captured for secret in secret_literals):
            raise ValueError
        web_reviews.parse(domain, payload)
    except Exception:
        # Decoder and parser errors may contain private data. Keep neither their text nor the body.
        raise AttemptFailure("bad_response", http, provider) from None
    return payload


def fetch(domain, authorization, secret_literals, reserve, *, request_review=None):
    if authorization is None:
        raise AttemptFailure("not_configured")
    dispatched = False

    def before_send(_deadline):
        nonlocal dispatched
        reserve()
        dispatched = True
        return True

    try:
        request = request_review or web_reviews.request_review
        response = request(domain, before_send, authorization=authorization)
    except net.NetError as exc:
        http = status_code(exc.http_status, 100, 599)
        if not dispatched:
            category = "refused_before_send"
        elif http == 401:
            category = "auth_failed"
        elif http is not None and http != 200:
            category = "http_error"
        else:
            category = {"timeout": "timeout", "offline": "transport_error"}.get(exc.status, "bad_response")
        raise AttemptFailure(category, http) from None
    except Exception:
        raise AttemptFailure("bad_response" if dispatched else "refused_before_send") from None
    return decode_response(domain, response, secret_literals)


def collect(domains, raw_dir, authorization, secret_literals, *, retry_uncertain=False, request_review=None,
            auth_recollections=()):
    queries_sent = errors = 0
    archived_auth_failures = []
    for domain in domains:
        path = domain.raw_file(raw_dir)
        state = retry_state(path)
        if not can_attempt(state, retry_uncertain):
            continue
        recollection = {}
        if state != "missing":
            archived = archive_attempt(path)
            if state == "auth_failed" and domain in auth_recollections:
                archived_auth_failures.append(archived.name)
                recollection["recollected_after_auth_failure"] = True
        # A later non-billable failure does not resolve an earlier possible charge.
        prior = {"prior_uncertain": True} if state in UNCERTAIN_ERRORS else {}

        def reserve():
            nonlocal queries_sent
            save_attempt(path, error_category=RESERVED, **prior, **recollection)
            queries_sent += 1

        try:
            payload = fetch(domain.target, authorization, secret_literals, reserve, request_review=request_review)
        except AttemptFailure as exc:
            category = exc.metadata["error_category"]
            save_attempt(path, **exc.metadata, **prior, **recollection)
            print(f"  {domain.name} — {error_label(category, exc.metadata)}")
            errors += 1
            if auth_recollections and category == "auth_failed" and queries_sent == 1:
                print("Stopped after the first query failed authentication.")
                break
        else:
            save_attempt(path, payload, error_category=None, http_status=200, provider_status=SUCCESS_CODE,
                         **recollection)
    summary = {
        "queries_sent": queries_sent,
        "errors": errors,
        "cost_estimate_usd": str(queries_sent * PRICE_PER_QUERY),
    }
    if archived_auth_failures:
        summary["auth_recollections"] = archived_auth_failures
    return summary


def main(argv=None, *, domains_path=DOMAINS_PATH, raw_dir=RAW_DIR, split_path=SPLIT_PATH, raw_v2_dir=RAW_V2_DIR):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="enable paid collection")
    parser.add_argument("--max-queries", type=int, help="hard cap on the number of eligible domains")
    parser.add_argument("--only", metavar="DOMAIN", help="select one eligible manifest domain")
    parser.add_argument("--retry-uncertain", action="store_true", help="retry failures that may have been billed")
    parser.add_argument("--wording", choices=(*NEW_WORDINGS, "all"),
                        help="use v2 wording B, C or D, or preview all three (A reuses v1 data)")
    args = parser.parse_args(argv)

    if args.wording is not None:
        from collect_web_reviews_v2 import run

        return run(args, domains_path, split_path, raw_v2_dir)

    try:
        manifest = load_manifest(domains_path)
        selected = manifest.domains
        if args.only is not None:
            selected = [domain for domain in selected if domain.name == args.only.lower()]
            if not selected or not selected[0].target:
                print("Collection refused. --only must designate an eligible domain in the manifest.")
                return 2
        eligible = [domain for domain in selected if domain.target]
        states = {domain: retry_state(domain.raw_file(raw_dir)) for domain in eligible}
        pending = [domain for domain in eligible if can_attempt(states[domain], args.retry_uncertain)]
    except ManifestError as exc:
        print(f"Collection refused. {exc}")
        return 2
    except (OSError, UnicodeError, csv.Error):
        print("Collection refused. Could not read the local manifest or app lists.")
        return 2

    print("Eligible domains")
    for domain in eligible:
        target = f" -> {domain.target}" if domain.name != domain.target else ""
        state = states[domain]
        note = f" ({state})" if state not in (None, "missing") else ""
        if state is None:
            note = " (raw file exists)"
        print(f"  {domain.name}{target}{note}")
    for domain in selected:
        if not domain.target:
            print(f"  {domain.name} ({domain.label}) — {domain.eligible}")
    print(f"Eligible domains: {len(eligible)}")
    print(f"Queries to send: {len(pending)}")
    print(f"Estimated cost at ${PRICE_PER_QUERY} per query: ${len(pending) * PRICE_PER_QUERY}")
    if args.retry_uncertain:
        print("Warning: Uncertain attempts may have already been billed. Retrying can incur another charge.")
    if any(states[domain] == LEGACY_ERROR for domain in pending):
        print("The old collector recorded no status for legacy attempts. Their billing status is unknown.")

    if blocker := manifest.collection_blocker():
        print(f"Collection refused. {blocker}")
        return 2
    if not args.run:
        print("Dry run only. Paid collection requires --run and --max-queries.")
        return 0
    if args.max_queries is None or args.max_queries < len(eligible):
        print(f"Collection refused. --max-queries must cover all {len(eligible)} eligible domains.")
        return 2
    if not pending:
        print("No queries are pending.")
        return 0

    authorization, secret_literals = authorization_from_env()
    if authorization is None:
        print("Collection refused. Set a valid DataForSEO login and password in the environment.")
    else:
        try:
            confirmation = input(f"Type {len(pending)} to confirm the number of paid queries: ")
        except (EOFError, KeyboardInterrupt):
            confirmation = ""
        if confirmation.strip() != str(len(pending)):
            print("Collection refused. The query count was not confirmed.")
            return 2

    try:
        raw_dir.mkdir(parents=True, exist_ok=True)
        with (raw_dir / ".collect.lock").open("a", encoding="utf-8") as lock:
            try:
                flock(lock, LOCK_EX | LOCK_NB)
            except BlockingIOError:
                print("Collection refused. Another collector is running for this raw directory.")
                return 2
            with ThreadPoolExecutor(max_workers=1, initializer=net.init_review_worker) as worker:
                summary = worker.submit(collect, pending, raw_dir, authorization, secret_literals,
                                        retry_uncertain=args.retry_uncertain).result()
            with (raw_dir / "runs.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(summary) + "\n")
    except OSError:
        print("Collection failed. Could not write the local results or run log.")
        return 1
    print(json.dumps(summary))
    return 2 if authorization is None else int(summary["errors"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
