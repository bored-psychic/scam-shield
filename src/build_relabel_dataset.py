"""Build an exclusive-create label-policy copy; never alter frozen inputs.

All original CSV field values (including label) remain unchanged. label_orig is
the original binary target; label_v2 is the fraud-only target. The 1,524 audited
rows include 545 retained fraud labels, so exactly 979 binary targets change.
"""
import csv
import hashlib
from collections import Counter
from pathlib import Path

csv.field_size_limit(100_000_000)
ROOT = Path(__file__).resolve().parents[1]
MESSAGES = ROOT / "data/final/messages.csv"
SPLITS = ROOT / "data/final/split_map.csv"
RELABEL = ROOT / "data/final/relabel_v1_sms.csv"
OUTPUT = ROOT / "data/final/messages_relabel_v1.csv"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames)
        rows = list(reader)
        assert all(None not in r and None not in r.values() for r in rows)
        return reader.fieldnames, rows


def prepare(messages=MESSAGES, splits=SPLITS, relabel=RELABEL):
    fingerprints = {str(p): sha(p) for p in (messages, splits, relabel)}
    fields, rows = read_csv(messages)
    assert not {"label_orig", "label_v2"} & set(fields)
    rf, audit = read_csv(relabel)
    assert set(rf) == {"row_index", "source", "split", "new_label", "reason"}
    indices = [int(r["row_index"]) for r in audit]
    assert len(indices) == len(set(indices)) == 1524
    assert Counter(r["new_label"] for r in audit) == {"fraud": 545, "promo": 868, "genuine": 111}
    eligible = {i for i, r in enumerate(rows) if r["label"] == "1" and r["category"] == "other"
                and r["source"] in {"uci_sms_spam", "scam_ham_india"}}
    assert set(indices) == eligible
    _, splitrows = read_csv(splits)
    membership = {r["text_hash"]: r["split"] for r in splitrows}
    assert len(membership) == len(splitrows)
    targets = [r["label"] for r in rows]
    ledger = Counter()
    for r in audit:
        i = int(r["row_index"])
        old = rows[i]
        assert old["label"] == "1" and old["category"] == "other"
        assert (r["source"], r["split"]) == (old["source"], old["split"])
        assert membership[old["text_hash"]] == old["split"]
        targets[i] = "1" if r["new_label"] == "fraud" else "0"
        ledger[old["split"], r["new_label"]] += 1
    changed = {i for i, r in enumerate(rows) if targets[i] != r["label"]}
    assert changed == {int(r["row_index"]) for r in audit if r["new_label"] != "fraud"}
    assert len(changed) == 979
    return fields, rows, targets, fingerprints, ledger


def verify(output=OUTPUT, messages=MESSAGES, splits=SPLITS, relabel=RELABEL):
    fields, rows, targets, fingerprints, ledger = prepare(messages, splits, relabel)
    of, built = read_csv(output)
    assert of == fields + ["label_orig", "label_v2"] and len(rows) == len(built)
    for i, (a, b) in enumerate(zip(rows, built)):
        assert all(a[k].encode("utf8") == b[k].encode("utf8") for k in fields)
        assert b["label_orig"] == a["label"] and b["label_v2"] == targets[i]
    # Sample positional hash identity against a second CSV read and split map.
    # The audit CSV has no historical text_hash; this checks internal alignment,
    # not independent proof of the text seen by the original annotator.
    _, audit = read_csv(relabel)
    selected = sorted(int(r["row_index"]) for r in audit)[::30]
    samples = [{"row_index": i, "text_hash": rows[i]["text_hash"],
                "text_sha256": hashlib.sha256(rows[i]["text"].encode()).hexdigest()}
               for i in selected]
    assert all(rows[i]["text_hash"] == built[i]["text_hash"] for i in selected)
    assert all(sha(p) == h for p, h in fingerprints.items())
    return dict(rows=len(rows), audited=1524, changed=979, retained_fraud=545,
                original_fields_byte_identical=True, fingerprints=fingerprints,
                output_sha256=sha(output), positional_hash_samples=samples,
                ledger={f"{s}/{label}": n for (s, label), n in sorted(ledger.items())},
                historical_hash_anchor_available=False)


def build():
    fields, rows, targets, fingerprints, _ = prepare()
    assert not OUTPUT.exists() and not OUTPUT.is_symlink()
    with OUTPUT.open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields + ["label_orig", "label_v2"])
        writer.writeheader()
        for row, target in zip(rows, targets):
            writer.writerow(dict(row, label_orig=row["label"], label_v2=target))
    result = verify()
    assert result["fingerprints"] == fingerprints
    return result


if __name__ == "__main__":
    import json
    result = build()
    print(json.dumps({k: result[k] for k in ("rows", "audited", "changed", "retained_fraud",
                                              "original_fields_byte_identical")}))
