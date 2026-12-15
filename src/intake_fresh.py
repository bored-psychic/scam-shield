"""Separate, offline SMS fresh-cohort intake; never run the legacy intake.

Place consenting NEW phones' XML exports in data/collected/fresh_v1/raw/.
The operator confirms phone eligibility; this tool cannot verify phone ownership
against the spent test set without breaking the prohibition on reading that set.

    .venv/bin/python src/intake_fresh.py --confirm-new-consenting-phones
    .venv/bin/python src/intake_fresh.py --review-names
    .venv/bin/python src/intake_fresh.py --confirm-new-consenting-phones

Pure helpers from intake_real are reused; its main/run/freeze/realguard paths are
never called. Labels and model scores are never read or written by this intake.
All private outputs remain in fresh_v1; the public report contains counts only.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import tldextract
import textprep
import url_features

# Importing this module defines helpers only; its entry point is main-guarded.
import intake_real as legacy
import pii
from neardup import CLUSTER_SEED, near_dup_pairs_any
from textprep import model_text
from review_pool import ReviewError, checked_path, lexical_path, require, terminal_text

ROOT = Path(__file__).absolute().parents[1]
FRESH_DIR = ROOT / "data/collected/fresh_v1"
POOL = ROOT / "data/collected/phones/pool.csv"
TRAIN = ROOT / "data/final/messages.csv"
REPORT = ROOT / "reports/fresh_intake_v1.md"
FIXTURE_ROOT = ROOT / "tests/fixtures"
SEED = 20261110
CAP = 3
FIELDS = ("id", "text", "group_id", "group_size", "source", "sender_kind", "language",
          "selected", "inclusion_prob", "overlap_pool", "overlap_train")
NAME_FIELDS = ("id", "token", "context", "replace_with")


@contextmanager
def offline_preprocessing():
    """Same bundled suffix list, with no persistent cache or network access.

    Both modules retain an alias to the extractor. Restore them on exit, so
    importing/running this separate tool does not change the legacy pipeline.
    """
    previous_url, previous_text = url_features.tld_ext, textprep.tld_ext
    extractor = tldextract.TLDExtract(cache_dir=None, suffix_list_urls=())
    url_features.tld_ext = textprep.tld_ext = extractor
    try:
        yield
    finally:
        url_features.tld_ext, textprep.tld_ext = previous_url, previous_text


def ignored(path):
    result = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(path)],
                            capture_output=True, check=False)
    require(result.returncode == 0, "Fresh private outputs must be git-ignored.")


def private_path(value):
    path = lexical_path(value)
    require(str(path).casefold() != str(lexical_path(POOL)).casefold(),
            "The development pool is never an output of fresh intake.")
    directory = lexical_path(FRESH_DIR)
    require(path == directory or directory in path.parents, "Private outputs must stay under fresh_v1.")
    path = checked_path(path)
    ignored(path)
    return path


def secure_mkdir(path):
    path = private_path(path)
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
    # A pre-existing fresh directory may have been made by Finder or mkdir -p.
    # Restrict only directories inside this intake's private root.
    root = lexical_path(FRESH_DIR)
    current = path
    while current == root or root in current.parents:
        current.chmod(0o700)
        current = current.parent


def atomic_write(path, payload, public=False):
    path = checked_path(path) if public else private_path(path)
    if public:
        require(path == checked_path(REPORT), "Only the counts report may be written outside fresh_v1.")
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        secure_mkdir(path.parent)
    # Every transient private path is checked too; tempfile creates mode 0600.
    fd, temporary = tempfile.mkstemp(prefix=".fresh-intake-", dir=path.parent)
    temp = Path(temporary)
    try:
        if not public:
            private_path(temp)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def csv_bytes(fields, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows({key: row.get(key, "") for key in fields} for row in rows)
    return stream.getvalue().encode("utf-8")


def read_csv(path, fields):
    path = checked_path(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        require(set(fields) <= set(columns) and len(columns) == len(set(columns)), "Local CSV schema is invalid.")
        rows = list(reader)
    require(all(None not in row and all(v is not None for v in row.values()) for row in rows),
            "Local CSV rows are invalid.")
    return rows


def source_labels(paths):
    explicit, used = {}, set()
    for path in paths:
        match = re.fullmatch(r"fresh_([1-9]\d*)", path.stem)
        if match:
            source = f"fresh_{int(match[1])}"
            require(source not in used, "Phone file labels must be unique.")
            explicit[path] = source
            used.add(source)
    result = {}
    for position, path in enumerate(paths, 1):
        if path in explicit:
            result[path] = explicit[path]
        else:
            while f"fresh_{position}" in used:
                position += 1
            result[path] = f"fresh_{position}"
            used.add(result[path])
    return result


def parse_exports(paths):
    """Received SMS only; sensitive attributes are held only in masking memory."""
    sensitive, addresses, contacts = legacy.Sensitive(), set(), set()
    records, counts = [], Counter()
    for path, source in source_labels(paths).items():
        payload = checked_path(path).read_bytes()
        # ElementTree does not fetch external entities; refuse DTDs altogether.
        require(b"<!DOCTYPE" not in payload.upper() and b"<!ENTITY" not in payload.upper(),
                "XML declarations with entities are refused.")
        try:
            root = ET.fromstring(payload)
        except ET.ParseError:
            root = ET.fromstring(legacy.sanitize_xml(payload))
        require(root.tag == "smses", "Input must be an SMS Backup & Restore XML export.")
        for element in root:
            counts["elements"] += 1
            if element.tag != "sms" or element.get("type") != "1":
                counts["not_received_sms"] += 1
                continue
            counts["received"] += 1
            address = (element.get("address") or "").strip()
            contact = (element.get("contact_name") or "").strip()
            if address and address.lower() not in {"null", "unknown", "(unknown)"}:
                addresses.add(address)
                sensitive.add_phone(address)
            if contact and contact.lower() not in {"null", "unknown", "(unknown)", "you"}:
                contacts.add(contact)
                sensitive.add_name(contact, min_len=2)
            body = element.get("body")
            text = legacy.clean("" if body in (None, "null") else body)
            if len(text) < legacy.MIN_CHARS:
                counts["short_or_empty"] += 1
                continue
            for number in re.findall(r"(?<!\w)(?:\+?91[ -]?)?[6-9](?:[ -]?\d){9}(?!\d)", text):
                sensitive.add_phone(number)
            records.append(dict(text=text, source=source, sender_kind=legacy.sender_kind(address),
                                language=legacy.script_language(text)))
    return records, sensitive, addresses, contacts, counts


def literal_rx(values, boundaries=False):
    if not values:
        return None
    pattern = "(?:" + "|".join(re.escape(value) for value in sorted(values, key=lambda x: (-len(x), x))) + ")"
    return re.compile(r"(?<!\w)" + pattern + r"(?!\w)" if boundaries else pattern, re.I)


def make_masker(sensitive, addresses, contacts):
    name_rx = literal_rx(set(sensitive.names) | contacts, boundaries=True)
    address_rx = literal_rx(addresses)
    phone_rx = sensitive.phone_rx()

    def mask(text):
        # Mask complete identifiers first, so a short-code substring cannot
        # interrupt an account/email mask. Then discard any remaining address.
        text = pii.MASKS_INTAKE_V1(text, name_rx=name_rx, phone_rx=phone_rx)
        if address_rx:
            text = address_rx.sub(lambda m: "<PHONE>" if re.search(r"\d", m.group()) and
                                 not re.search(r"[A-Za-z]", m.group()) else "<NAME>", text)
        return text

    return mask


def read_name_review(path):
    if not path.exists():
        return {}
    rows = read_csv(path, NAME_FIELDS)
    answers = {}
    for row in rows:
        key = (row["id"], row["token"])
        require(key not in answers and all(key), "Name-review entries must be unique.")
        answer = row["replace_with"].strip()
        normalized = {"": "", "<NAME>": "<NAME>", "DROP": "DROP", "OK": "ok"}.get(answer.upper())
        require(normalized is not None, "Name-review answers must be <NAME>, DROP or ok.")
        answers[key] = normalized
    return answers


def group_selection(groups):
    """Per-phone draws, combined for shared templates without losing their weight.

    Each phone draws all mobile/short-code groups and min(150,N) other groups.
    A template shared by phones is selected if ANY phone draws it, with inclusion
    probability 1-product(1-p_phone). This gives one consistent probability per
    merged group, rather than labelling some copies and hiding other copies.
    """
    phones = defaultdict(dict)
    for gid, members in groups.items():
        for row in members:
            phone = phones[row["source"]]
            priority = row["sender_kind"] in {"mobile_number", "short_code"}
            phone[gid] = phone.get(gid, False) or priority
    chosen, probabilities, stats = set(), defaultdict(list), {}
    for phone in sorted(phones):
        priority = {gid for gid, value in phones[phone].items() if value}
        rest = sorted(set(phones[phone]) - priority)
        take = min(150, len(rest))
        # Stable separate random stream for each phone, derived from the fixed seed.
        drawn = set(random.Random(f"{SEED}:{phone}").sample(rest, take)) | priority
        chosen.update(drawn)
        for gid in phones[phone]:
            probabilities[gid].append(1.0 if gid in priority else take / len(rest))
        stats[phone] = dict(groups=len(phones[phone]), priority=len(priority), remaining=len(rest),
                            random_drawn=take, drawn=len(drawn))
    result = {gid: (int(gid in chosen), 1 - math.prod(1-p for p in values))
              for gid, values in probabilities.items()}
    for phone, values in phones.items():
        stats[phone]["covered_after_union"] = len(set(values) & chosen)
    return result, stats


def near_flags(texts, references):
    if not texts or not references:
        return [False] * len(texts)
    n = len(references)
    all_text = [model_text(t) for t in references] + [model_text(t, mask_pii=True) for t in texts]
    flags = [False] * len(texts)
    for i, j, _, _ in near_dup_pairs_any(all_text, ["x"] * len(all_text), CLUSTER_SEED,
            skip=lambda i, j: (i < n) == (j < n), queries=range(n, len(all_text))):
        if j < n <= i:
            flags[i-n] = True
        elif i < n <= j:
            flags[j-n] = True
    return flags


def references(pool, train):
    pool_rows = read_csv(pool, {"text"})
    # Inspect split before taking a reference text; only TRAIN contributes.
    train_rows = read_csv(train, {"text", "split"})
    return [row["text"] for row in pool_rows], [row["text"] for row in train_rows if row["split"] == "train"]


def scan_outputs(sensitive, addresses, contacts, rows, review):
    known_address = literal_rx(addresses)
    known_name = literal_rx(contacts | set(sensitive.names), boundaries=True)
    for row in rows + review:
        for value in row.values():
            value = str(value)
            require(not sensitive.leaks(value) and not (known_address and known_address.search(value))
                    and not (known_name and known_name.search(value)),
                    "A sensitive input value survived masking; nothing was written.")
    for row in rows:
        require(not pii.MISS_RX.search(row["text"]) and not re.search(r"\d{9,}", row["text"]),
                "A private identifier survived masking; nothing was written.")


def counts_report(counts, phone_stats):
    lines = ["# Fresh cohort intake v1", "", "Counts only. No labels or model scores.", "",
             "Phone eligibility is confirmed by the operator; the spent test set is never read.", "",
             "| Count | Value |", "| --- | ---: |"]
    lines += [f"| {key} | {value} |" for key, value in sorted(counts.items())]
    lines += ["", "| Phone | Groups | Priority | Remaining | Random drawn | Drawn | Covered after union |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for phone, stats in sorted(phone_stats.items()):
        lines.append("| " + " | ".join(map(str, [phone, stats["groups"], stats["priority"], stats["remaining"],
            stats["random_drawn"], stats["drawn"], stats["covered_after_union"]])) + " |")
    lines += ["", "Per phone: all mobile/short-code groups plus a random 150 remaining groups (or all if fewer).",
              "Shared templates use the union of phone draws; group inclusion probability is 1-product(1-p_phone).",
              "Overlap flags are descriptive; no row is dropped for overlap.",
              "Hindi and Kannada language metadata is experimental. No fresh scoring was performed.", ""]
    return "\n".join(lines).encode("utf-8")


@offline_preprocessing()
def run(raw_dir=None, out_dir=None, pool=None, train=None, report=None, confirmed=False):
    require(confirmed, "Confirm that every export is from a consenting phone absent from the pool and spent test set.")
    raw_dir = lexical_path(raw_dir if raw_dir is not None else FRESH_DIR / "raw")
    out_dir = lexical_path(out_dir if out_dir is not None else FRESH_DIR)
    pool, train = lexical_path(POOL if pool is None else pool), lexical_path(TRAIN if train is None else train)
    report = lexical_path(REPORT if report is None else report)
    # The sole alternate input location is the explicitly synthetic fixture tree.
    allowed_raw = raw_dir == lexical_path(FRESH_DIR / "raw") or lexical_path(FIXTURE_ROOT) in raw_dir.parents
    require(allowed_raw, "XML inputs must come from fresh_v1/raw or synthetic test fixtures.")
    out_dir = private_path(out_dir)
    raw_dir, pool, train = checked_path(raw_dir), checked_path(pool), checked_path(train)
    require(report == lexical_path(REPORT), "Only the counts report may be written outside fresh_v1.")
    report = checked_path(report)
    outputs = {name: private_path(out_dir / name) for name in ("fresh.csv", "review_names.csv", "intake_state.json")}
    secure_mkdir(out_dir)
    if raw_dir == lexical_path(FRESH_DIR / "raw"):
        secure_mkdir(raw_dir)
    require(raw_dir.is_dir(), "The fresh XML input directory is missing.")
    paths = sorted(raw_dir.glob("*.xml"))
    # No export is opened until EVERY discovered path is checked for symlinks.
    paths = [checked_path(path) for path in paths]
    require(paths, "Place SMS Backup & Restore XML exports in fresh_v1/raw, then rerun.")
    for path in paths:
        require(path.parent == raw_dir and path.is_file(), "XML inputs must be regular files directly in raw.")
    state = json.loads(outputs["intake_state.json"].read_bytes()) if outputs["intake_state.json"].exists() else {"version": 1, "keys": {}}
    require(state.get("version") == 1 and isinstance(state.get("keys"), dict)
            and set(state) <= {"version", "keys", "seed", "confirmed_new_consenting_phones"},
            "Fresh intake state is invalid.")
    require(all(isinstance(key, str) and re.fullmatch(r"[0-9a-f]{16}", key)
                and isinstance(value, str) and re.fullmatch(r"G[0-9a-f]{8}", value)
                for key, value in state["keys"].items()), "Fresh intake group registry is invalid.")
    records, sensitive, addresses, contacts, counts = parse_exports(paths)
    mask = make_masker(sensitive, addresses, contacts)
    for row in records:
        row["masked"] = mask(row["text"])
    for name in legacy.auto_names(records):
        sensitive.add_name(name, min_len=3)
    mask = make_masker(sensitive, addresses, contacts)
    for row in records:
        row["masked"] = mask(row["text"])
        row["id"] = "F" + hashlib.sha256((row["source"] + "\0" + row["masked"].lower()).encode()).hexdigest()[:20]
    groups = legacy.make_groups(records, state["keys"])
    selection, phone_stats = group_selection(groups)
    answers = read_name_review(outputs["review_names.csv"])
    review, ready = {}, defaultdict(list)
    vocab = legacy.vocab_stats(records)
    for row in records:
        edits = {}
        for token in legacy.name_tokens(row["masked"], vocab):
            key = (row["id"], token)
            answer = answers.get(key, "")
            context = legacy.contexts(row["masked"], token)[0]
            review[key] = dict(id=row["id"], token=token, context=terminal_text(context), replace_with=answer)
            edits[token] = answer
        if "DROP" in edits.values():
            counts["name_review_dropped"] += 1
            continue
        if "" in edits.values():
            counts["name_review_held"] += 1
            continue
        text = row["masked"]
        for token, answer in edits.items():
            if answer == "<NAME>":
                text = re.sub(rf"(?<!\w){re.escape(token)}(?!\w)", "<NAME>", text)
        ready[row["group"]].append(dict(row, final=text))
    rows = []
    for gid, members in sorted(ready.items()):
        seen, kept = set(), []
        for row in sorted(members, key=lambda r: (r["source"], legacy.realguard.norm_key(r["final"]), r["id"])):
            key = legacy.realguard.norm_key(row["final"])
            if key in seen:
                counts["exact_duplicate"] += 1
            elif len(kept) >= CAP:
                counts["over_cap"] += 1
            else:
                kept.append(row)
            seen.add(key)
        for row in kept:
            selected, probability = selection[gid]
            rows.append(dict(id=row["id"], text=row["final"], group_id=gid, group_size=len(groups[gid]),
                source=row["source"], sender_kind=row["sender_kind"], language=row["language"],
                selected=selected, inclusion_prob=probability, overlap_pool=0, overlap_train=0))
    require(len({row["id"] for row in rows}) == len(rows), "Fresh row identifiers collided.")
    pool_text, train_text = references(pool, train)
    for column, reference in (("overlap_pool", pool_text), ("overlap_train", train_text)):
        for row, flag in zip(rows, near_flags([row["text"] for row in rows], reference)):
            row[column] = int(flag)
    review_rows = [review[key] for key in sorted(review)]
    scan_outputs(sensitive, addresses, contacts, rows, review_rows)
    scan_outputs(sensitive, addresses, contacts, [], [{"source": source} for source in phone_stats])
    counts.update(files=len(paths), groups=len(groups), output_rows=len(rows),
                  output_groups=len({row["group_id"] for row in rows}),
                  selected_groups=len({row["group_id"] for row in rows if row["selected"]}),
                  unselected_groups=len({row["group_id"] for row in rows if not row["selected"]}),
                  open_name_reviews=sum(not row["replace_with"] for row in review_rows),
                  overlap_pool_rows=sum(row["overlap_pool"] for row in rows),
                  overlap_train_rows=sum(row["overlap_train"] for row in rows))
    state["seed"], state["confirmed_new_consenting_phones"] = SEED, True
    payload = csv_bytes(FIELDS, rows)
    # Once hand labelling starts, an altered fresh snapshot must not replace it.
    labelled = any(path.stat().st_size for path in out_dir.glob("labels_*.jsonl") if checked_path(path).is_file())
    if labelled:
        require(outputs["fresh.csv"].exists() and outputs["fresh.csv"].read_bytes() == payload,
                "Fresh judgements already exist; intake cannot change their cohort snapshot.")
    atomic_write(outputs["review_names.csv"], csv_bytes(NAME_FIELDS, review_rows))
    atomic_write(outputs["intake_state.json"], (json.dumps(state, sort_keys=True) + "\n").encode())
    atomic_write(outputs["fresh.csv"], payload)
    atomic_write(report, counts_report(counts, phone_stats), public=True)
    return counts


def review_names(input_fn=input, output_fn=print):
    path = private_path(FRESH_DIR / "review_names.csv")
    rows = read_csv(path, NAME_FIELDS)
    read_name_review(path)  # Validate the entire existing sheet before editing.
    for row in rows:
        if row["replace_with"].strip():
            continue
        output_fn("Name candidate: " + terminal_text(row["token"]))
        output_fn(terminal_text(row["context"]))
        while True:
            try:
                key = input_fn("[m] mask as <NAME> / [d] DROP row / [o] ok / [q] quit: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return
            if key == "q":
                return
            if key in {"m", "d", "o"}:
                row["replace_with"] = {"m": "<NAME>", "d": "DROP", "o": "ok"}[key]
                atomic_write(path, csv_bytes(NAME_FIELDS, rows))
                break
    output_fn("Name review complete. Rerun intake before labelling the fresh cohort.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirm-new-consenting-phones", action="store_true")
    parser.add_argument("--review-names", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.review_names:
            review_names()
        else:
            counts = run(confirmed=args.confirm_new_consenting_phones)
            print(f"Fresh intake: {counts['output_rows']} rows; {counts['selected_groups']} selected groups; "
                  f"{counts['open_name_reviews']} name reviews pending. No scoring performed.")
        return 0
    except ReviewError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Fresh intake could not process local inputs. No private error details are displayed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
