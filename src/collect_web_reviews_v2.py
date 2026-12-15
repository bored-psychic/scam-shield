"""Collect only the additional wordings in the pre-registered D39 pilot."""

from concurrent.futures import ThreadPoolExecutor
import csv
from functools import partial
import json

from collect_web_reviews import PRICE_PER_QUERY, authorization_from_env, collect, retry_state
from review_eval import SAFE_RETRY_ERRORS, ManifestError
from review_eval_v2 import MAX_QUERIES, MAX_QUERIES_PER_WORDING, NEW_WORDINGS, WORDINGS, load_sample, lock_results
from shield.core import net

def send_wording(wording, domain, before_send, *, authorization):
    task = {"keyword": WORDINGS[wording].format(domain=domain), "location_code": 2840,
            "language_code": "en", "device": "desktop", "depth": 10}
    return net.request(net.REVIEW_URL, "web_reviews", method="POST", json=[task],
                       headers={"Authorization": authorization}, before_review_send=before_send)


def pending_states(domains, raw_dir):
    pending = {}
    for domain in domains:
        path = domain.raw_file(raw_dir)
        state = retry_state(path, require_auth_status=True)
        if state == "missing":
            pending[domain] = state
        elif state in SAFE_RETRY_ERRORS:
            history = (raw_dir / "history").glob(f"{path.stem}.*.json")
            if state == "auth_failed":
                # A credential rejection does not clear an earlier possible charge.
                if all(retry_state(archived, require_auth_status=True) in SAFE_RETRY_ERRORS
                       for archived in history):
                    pending[domain] = state
            elif next(history, None) is None:
                pending[domain] = state
    return pending


def run(args, domains_path, split_path, raw_dir):
    try:
        if args.only is not None or args.retry_uncertain:
            raise ManifestError("The v2 sample is fixed and possibly dispatched attempts cannot be retried.")
        if args.run and args.wording == "all":
            raise ManifestError("Choose B, C or D for a paid run. 'all' is for dry runs.")
        domains = [shop.domain for shop in load_sample(domains_path, split_path)]
        wordings = NEW_WORDINGS if args.wording == "all" else (args.wording,)
        plan = {wording: pending_states(domains, raw_dir / wording) for wording in wordings}
        for wording, pending in plan.items():
            print(f"Wording {wording} ({WORDINGS[wording].format(domain='<domain>')}): {len(pending)}")
        count = sum(len(pending) for pending in plan.values())
        print(f"Queries to send: {count}")
        print(f"Estimated cost at ${PRICE_PER_QUERY} per query: ${count * PRICE_PER_QUERY}")
        print(f"Experiment cap: {MAX_QUERIES} searches across B, C and D.")
        if not args.run:
            print("Dry run only. Paid collection requires --run and --max-queries.")
            return 0
        if args.max_queries is None or not max(1, count) <= args.max_queries <= MAX_QUERIES_PER_WORDING:
            raise ManifestError(f"--max-queries must cover the pending count and be between 1 and "
                                f"{MAX_QUERIES_PER_WORDING}.")
        if not count:
            print("No queries are pending.")
            return 0
        authorization, secret_literals = authorization_from_env()
        if authorization is None:
            raise ManifestError("Set a valid DataForSEO login and password in the environment.")
        try:
            confirmation = input(f"Type {count} to confirm the number of paid queries: ")
        except (EOFError, KeyboardInterrupt):
            confirmation = ""
        if confirmation.strip() != str(count):
            raise ManifestError("The query count was not confirmed.")

        wording = args.wording
        output = raw_dir / wording
        raw_dir.mkdir(parents=True, exist_ok=True)
        with lock_results(raw_dir):
            pending = plan[wording]
            if pending_states(domains, output) != pending:
                raise ManifestError("Pending queries changed. Run again to confirm the updated count.")
            output.mkdir(exist_ok=True)
            auth_recollections = {domain for domain, state in pending.items() if state == "auth_failed"}
            with ThreadPoolExecutor(max_workers=1, initializer=net.init_review_worker) as worker:
                summary = worker.submit(collect, pending, output, authorization, secret_literals,
                                        request_review=partial(send_wording, wording),
                                        auth_recollections=auth_recollections).result()
            with (output / "runs.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(summary) + "\n")
    except ManifestError as exc:
        print(f"Collection refused. {exc}")
        return 2
    except (OSError, UnicodeError, csv.Error):
        print("Collection failed. Could not read the local inputs or write the results.")
        return 1
    print(json.dumps(summary))
    return int(summary["errors"] > 0)
