"""Intake of the real-message gate's TEST batch v2 (reports/real_gate_v2_prereg.md). Run it through the intake:

    .venv/bin/python src/intake_real.py --test-batch v2 --phone data/real/raw/phone_4.xml

Writes only the batch's own files under data/real/ (real_test_v2.csv, label_me_v2.csv, review_names_v2.csv, the group registry and the
manifest); pool.csv, the v1 test file and the v1 sheet are read, never written. Prints counts only. No model, no score, no network.
Until src/real_gate_v2.py --freeze, real_test_v2.csv holds the whole batch; the freeze cuts it down to the TEST half.
"""
import csv, datetime as dt, functools, hashlib, json, re
from collections import Counter
from pathlib import Path

from intake_real import (
    BATCH, BATCH_COLS, BATCH_MANIFEST_NAME, BATCH_ORDER_NAME, BATCH_POOL_NAME, BATCH_REVIEW_NAME, BATCH_SHEET_COLS, BATCH_SHEET_NAME, BATCH_STATE_NAME, BATCH_TEST_NAME, CAP,
    CLUSTER_SEED, LABEL_ME, MANIFEST_NAME, NAMES_FILE, OUT, PHONE_LABEL, ROOT, WA_LABEL, Sensitive, assign_labels, atomic_write,
    check_input_path, contexts, csv_text, defang, defang_span, discover, file_sha256, flat, group_key, key_hash, make_groups, mask,
    mask_records, model_text, name_tokens, near_dup_pairs_any, read_json, read_label_file, read_review, read_rows, read_sms, read_whatsapp,
    realguard, scan_outputs, stop, vocab_stats, write_review)
from shield.core.lang import detect_lang



def text_column(path):
    """The 'text' values of a CSV, or None when it has no such column."""
    csv.field_size_limit(10 ** 8)
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        if "text" not in (reader.fieldnames or []):
            return None
        return [r["text"] for r in reader if r.get("text")]


def training_files(root):
    """Every CSV with a text column under data/final/ and data/collected/ (pool.csv is taken separately; pool_v2.csv is this batch's own
    POOL half, which a freeze that stopped half way would otherwise turn against the batch). -> {path: texts}."""
    pool = root / "data" / "collected" / "phones" / "pool.csv"
    paths = sorted((root / "data" / "final").glob("*.csv")) + sorted((root / "data" / "collected").rglob("*.csv"))
    out = {}
    for p in paths:
        if p != pool and p != pool.with_name(BATCH_POOL_NAME):
            texts = text_column(p)
            if texts is not None:
                out[p] = texts
    return out


def overlap_any(texts, ref_texts):
    """True for each text with an exact or near-duplicate among ref_texts (src/neardup.py), on three views: links as <URL>, the digit-collapsed
    template key, and with the model's PII masks applied."""
    flags = [False] * len(texts)
    if not texts or not ref_texts:
        return flags
    ref_texts = sorted(set(ref_texts))   # the training files repeat each other
    for view in (model_text, group_key, functools.partial(model_text, mask_pii=True)):
        refs = sorted({view(t) for t in ref_texts})
        mine = [view(t) for t in texts]
        known, n0 = set(refs), len(refs)
        flags = [f or v in known for f, v in zip(flags, mine)]
        allt = refs + mine
        for i, j, _, _ in near_dup_pairs_any(allt, ["x"] * len(allt), CLUSTER_SEED, skip=lambda i, j: (i < n0) == (j < n0), queries=range(n0, len(allt))):
            flags[max(i, j) - n0] = True
    return flags


def v1_template_keys(real, pool_rows):
    """(template key hashes of the v1 TEST groups, of the POOL groups) from the v1 freeze manifest and group registry. Read only."""
    man = read_json(real / MANIFEST_NAME)
    registry = (read_json(real / (LABEL_ME.stem + "_state.json")) or {}).get("keys", {})
    test_g = set(man["test_group_ids"])
    pool_g = set(man["pool_group_ids"]) | {r["group_id"] for r in pool_rows if r.get("group_id")}
    test = set(man.get("test_key_hashes", [])) | {h for h, g in registry.items() if g in test_g}
    return test, {h for h, g in registry.items() if g in pool_g}


def batch_sheet_text(text):
    """The whole message as one cell: links defanged, never starting like a formula."""
    t = defang(text)
    return " " + t if t[:1] in "=+-@" else t


def run_batch(inputs, root=ROOT):
    """Intake of test batch v2 (see the module docstring). Writes only the batch's own files under data/real/; prints counts only. -> counts."""
    root = Path(root).resolve()
    real = root / "data" / "real"
    v1_test, pool_path = real / OUT.name, root / "data" / "collected" / "phones" / "pool.csv"
    messages = root / "data" / "final" / "messages.csv"
    man_path = real / BATCH_MANIFEST_NAME
    old_man = read_json(man_path) or {}
    if old_man.get("frozen_utc"):
        stop(f"test batch {BATCH} is frozen ({man_path.name}); it cannot be taken in again")
    missing = [str(p.relative_to(root)) for p in (v1_test, real / MANIFEST_NAME, pool_path, messages) if not p.exists()]
    if missing:
        stop(f"the overlap check needs {', '.join(missing)}; run from the checkout that holds the data")
    if not inputs:
        stop("--test-batch needs --phone FILE [FILE ...]")
    inputs = [Path(p) if Path(p).is_absolute() else root / p for p in inputs]
    for p in inputs:
        if not p.is_file():
            stop(f"{p.name} is not a file")
        check_input_path(p)
        if p.suffix.lower() not in (".xml", ".txt"):
            stop(f"{p.name}: the batch takes SMS Backup & Restore .xml and WhatsApp .txt exports only")

    pool_rows = read_rows(pool_path)
    v1_rows = read_rows(v1_test)
    seen_sources = {r["source"] for r in v1_rows + pool_rows}
    files = discover(inputs)
    labelled_files = [(p, s, read_sms) for p, s in assign_labels(files["xml"], "phone", PHONE_LABEL).items()]
    labelled_files += [(p, s, read_whatsapp) for p, s in assign_labels(files["txt"], "wa", WA_LABEL).items()]
    for p, src, reader in labelled_files:
        rx = PHONE_LABEL if reader is read_sms else WA_LABEL
        if not rx.search(p.stem):
            stop(f"name each batch file with its number (phone_4.xml, wa_9.txt): {p.name} has none")
        if src in seen_sources:
            stop(f"{src} is already in real_test_v1.csv or pool.csv; the batch takes new sources only")
    sources = sorted(src for _, src, _ in labelled_files)
    gone = sorted(set(old_man.get("sources", [])) - set(sources))
    if gone:
        stop(f"pass every file of the batch: {', '.join(gone)} was in the last run and is not in this one")

    sens, drops, read = Sensitive(), Counter(), Counter()
    recs = []
    for p, src, reader in labelled_files:
        recs += reader(p, src, drops, read, sens)
    for r in recs:
        r["id"] = "T" + hashlib.md5(r["text"].encode()).hexdigest()[:12]   # from the unmasked text, so a new mask never loses a label
    _, _, nrx, prx = mask_records(recs, sens, real / NAMES_FILE.name)
    state = read_json(real / BATCH_STATE_NAME) or {"keys": {}}
    groups = make_groups(recs, state["keys"])

    # overlap: a template group is dropped whole when any of its messages overlaps; the first reason that applies is the one counted
    test_kh, pool_kh = v1_template_keys(real, pool_rows)
    trained = training_files(root)
    if messages not in trained:
        stop("data/final/messages.csv has no text column; the overlap check cannot run")
    trained_texts = [t for texts in trained.values() for t in texts]
    print(f"checking overlap against {len(v1_rows)} v1 test rows, {len(pool_rows)} pool rows and {len(trained_texts)} rows of {len(trained)} training files (a few minutes)")
    masked = [r["masked"] for r in recs]
    reasons = (("overlaps real_test_v1.csv", test_kh, [r["text"] for r in v1_rows]),
               ("overlaps pool.csv", pool_kh, [r["text"] for r in pool_rows]),
               ("overlaps a training file", set(), trained_texts))
    dropped_groups = {}
    for why, key_hashes, ref in reasons:
        for r, hit in zip(recs, overlap_any(masked, ref)):
            if hit or key_hash(r["gkey"]) in key_hashes:
                dropped_groups.setdefault(r["group"], why)
    for gid, why in dropped_groups.items():
        for r in groups[gid]:
            drops[(r["source"], why)] += 1

    sheet_path = real / BATCH_SHEET_NAME
    old_labels, _ = read_label_file(sheet_path)
    old_labels = {k.split(".", 1)[-1]: v for k, v in old_labels.items()}
    cands = []
    for gid, members in groups.items():
        if gid in dropped_groups:
            continue
        seen, kept = set(), []
        for r in sorted(members, key=lambda r: (r["id"] not in old_labels, realguard.norm_key(r["masked"]), r["source"], r["id"])):
            k = realguard.norm_key(r["masked"])
            if k in seen:
                drops[(r["source"], "exact duplicate")] += 1
            elif len(kept) >= CAP:
                drops[(r["source"], f"over the {CAP}-per-group cap")] += 1
            else:
                kept.append(r)
            seen.add(k)
        for r in kept:
            r["group_size"] = len(members)
        cands += kept

    review_path = real / BATCH_REVIEW_NAME
    review_rows = read_review(review_path)
    vocab = vocab_stats(recs)
    final, new_review = [], {}
    for r in cands:
        edits = {tok: v["replace_with"].strip() for (rid, tok), v in review_rows.items() if rid == r["id"]}
        if any(rep.upper() == "DROP" for rep in edits.values()):
            drops[(r["source"], "review: marked DROP")] += 1
            continue
        for tok in name_tokens(r["masked"], vocab):
            ctx = contexts(r["masked"], tok)
            if ctx and (r["id"], tok) not in review_rows:
                new_review[(r["id"], tok)] = {"id": r["id"], "token": tok, "context": ctx[0], "replace_with": ""}
        t = r["masked"]
        for tok, rep in edits.items():
            if rep and rep.upper() not in ("OK", "KEEP") and tok:
                t = re.sub(rf"(?<!\w){re.escape(tok)}(?!\w)", rep, t)
        r["final"] = t
        final.append(r)
    if sum(read.values()) != len(final) + sum(drops.values()):
        stop(f"row accounting does not balance: read {sum(read.values())}, kept {len(final)}, dropped {sum(drops.values())}")
    if len({r["id"] for r in final}) != len(final):
        stop("two kept messages got the same row id (hash collision)")
    final.sort(key=lambda r: (-r["group_size"], r["group"], r["id"]))

    out_rows = [{"id": r["id"], "text": r["final"], "label": "", "language": detect_lang(r["final"]), "source": r["source"], "source_type": r["source_type"],
                 "sender_kind": r["sender_kind"], "group_id": r["group"], "group_size": r["group_size"], "source_row_hash": realguard.norm_key(r["final"]),
                 "provenance": "real_circulating", "is_synthetic": False} for r in final]
    sheet = [{"group_id": f"{r['group']}.{r['id']}", "template_group": r["group"], "size": r["group_size"], "label_priority": 1,
              "example_1": batch_sheet_text(r["final"]), "example_2": "", "example_similarity": "", "sender_kind_mix": f"{r['sender_kind']}:1",
              "sources": f"{r['source']}:1", "label": old_labels.get(r["id"], ""), "batch": BATCH} for r in final]
    merged_review = {**review_rows, **new_review}
    for v in merged_review.values():
        v["context"] = defang_span(mask(v["context"], nrx, prx))
    ids = {r["id"] for r in final}
    open_names = sum(1 for (rid, _), v in merged_review.items() if rid in ids and not v["replace_with"].strip())

    kept_groups = {r["group"] for r in final}
    english = [r for r in out_rows if r["language"] == "en"]
    by_reason = Counter()
    for (_, why), n in drops.items():
        by_reason[why] += n
    counts = {"read": sum(read.values()), "kept": len(final), "dropped": dict(by_reason), "english": len(english), "not_english": len(out_rows) - len(english),
              "groups_before_drop": len(groups), "groups_kept": len(kept_groups), "groups_english": len({r["group_id"] for r in english}),
              "labels_carried": sum(bool(r["label"]) for r in sheet), "open_name_candidates": open_names}
    rel = lambda p: str(p.relative_to(root))
    man = {"batch": BATCH, "intake_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "sources": sources,
           "inputs": [{"source": src, "sha256": file_sha256(p)} for p, src, _ in labelled_files],
           "reference_files": {rel(p): file_sha256(p) for p in [v1_test, pool_path, *trained]},
           "counts": counts, "key_hashes": sorted({key_hash(r["gkey"]) for g in kept_groups for r in groups[g]})}
    test_path = real / BATCH_TEST_NAME
    scan_outputs(sens, {test_path.name: [r["text"] for r in out_rows], sheet_path.name: [r["example_1"] for r in sheet],
                        review_path.name: [v["context"] for v in merged_review.values()], BATCH_STATE_NAME: flat(state),
                        man_path.name: flat({"counts": counts})})
    atomic_write(sheet_path, csv_text(BATCH_SHEET_COLS, sheet))
    atomic_write(test_path, csv_text(BATCH_COLS, out_rows))
    atomic_write(real / BATCH_STATE_NAME, json.dumps(state, indent=1, sort_keys=True))
    write_review(review_path, list(merged_review.values()))
    atomic_write(man_path, json.dumps(man, indent=1))

    print(f"test batch {BATCH}: read {counts['read']}, kept {counts['kept']}, dropped {sum(by_reason.values())}")
    for why, n in sorted(by_reason.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  dropped, {why}: {n}")
    print(f"template groups: {counts['groups_before_drop']} before the drops, {counts['groups_kept']} kept ({counts['groups_english']} with an English message)")
    print(f"kept messages: {counts['english']} English, {counts['not_english']} not English; labels carried over: {counts['labels_carried']}")
    print(f"name candidates still blank in data/real/{review_path.name}: {open_names}")
    step = "--label" if (real / BATCH_ORDER_NAME).exists() else "--make-order (once), commit the pre-registration, then --label"
    print(f"next: .venv/bin/python src/real_gate_v2.py {step}")
    return counts
