"""Offline, exclusive-create Kaggle packaging; never train or repair a package.

CLI inputs are fixed. CSV functions preserve decoded strings, including embedded
newlines; all comparisons use UTF-8 field bytes, not normalized text. The strict
public-parent gate requires the explicitly authorized public mapping files.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_NAMES = ("messages.csv", "messages_relabel_v1.csv", "messages_aug.csv",
               "messages_adv_test.csv", "split_map.csv")
CSV_NAMES = ("messages.csv", "messages_aug.csv", "messages_adv_test.csv", "split_map.csv")
NAMES = CSV_NAMES + ("build_meta.json",)
DEST = ROOT / "data/kaggle_upload/relabel_v1"
ORIGINAL_SHA = "1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700"
SPLIT_SHA = "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c"
MODULES = ("finetune", "realguard", "pii", "textprep", "url_features")
TRANSLATION_FILES = {
    "translated": ("data/external/indic/translated/translated_final_2026-10-21.csv",
                   ("text_hash", "parent_id", "parent_hash", "label")),
    "parents": ("data/external/indic/translate_in/parents_2026-10-07.csv",
                ("parent_id", "parent_hash", "label")),
}
# These are source-origin candidates established by build_text.py and sources.yaml.
# Membership alone never certifies a derived row: it must reach a verified parent.
PUBLIC_BASE = frozenset({"india_fraud_final", "scam_ham_india", "web_scams",
    "uci_sms_spam", "phishing_email", "ealvaradob_phishing", "fake_job_postings",
    "scam_dialogue", "synth_india", "cmu_hinglish_dog", "hinglish_conversations"})
DERIVED = frozenset({"translated_indic", "augmented"})
MAIN_FIELDS = ("text", "label", "category", "subcategory", "channel", "language", "source",
    "is_synthetic", "template_id", "template_family", "company_key", "provenance", "note",
    "translation_of", "script", "text_hash", "dup_sources", "cluster_id", "split")
AUG_FIELDS = ("orig_id", "parent_hash", "cluster_id", "text", "label", "category", "channel",
    "language", "source", "parent_source", "parent_is_synthetic", "aug_method", "is_synthetic",
    "provenance", "split")
csv.field_size_limit(100_000_000)


class IntegrityError(ValueError):
    pass


class ProvenanceError(IntegrityError):
    pass


def require(value):
    if not value:
        raise IntegrityError()


def no_symlinks(path):
    """Check the explicit path and ancestors; never walk unrelated directories."""
    p = Path(path).absolute()
    for part in (p, *p.parents):
        if part.is_symlink():
            raise IntegrityError()
    return p


def contained(path, root, forbidden=None):
    p, r = no_symlinks(path).resolve(), no_symlinks(root).resolve()
    require(p.is_relative_to(r))
    if forbidden is not None:
        require(not p.is_relative_to(Path(forbidden).resolve()))
    return p


def sha(path):
    h = hashlib.sha256()
    with no_symlinks(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path):
    with no_symlinks(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        require(fields and len(set(fields)) == len(fields))
        rows = list(reader)
        require(all(None not in r and None not in r.values() for r in rows))
    return tuple(fields), rows


def public_mapping_path(path):
    """Reject protected/phone paths and symlinks before opening any mapping."""
    # Lexical checks precede even lstat/is_symlink on the proposed path.
    p = Path(os.path.abspath(path))
    require(p.is_relative_to(ROOT.absolute() / "data/external/indic"))
    parts = p.relative_to(ROOT.absolute() / "data").parts
    if any(x.lower() in {"real", "collected"} or "phone" in x.lower() for x in parts):
        raise ProvenanceError()
    return no_symlinks(p)


def read_projection(path, columns):
    """Immediately discard unselected CSV fields; no messages retained or logged."""
    with public_mapping_path(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames))
        require(set(columns) <= set(reader.fieldnames))
        rows = []
        for raw in reader:
            require(None not in raw and None not in raw.values())
            rows.append({k: raw[k] for k in columns})
    digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    return rows, digest


def translation_parents(original, translated, parents, direct):
    """Exact two-manifest join, not a positional or fuzzy-parent inference.

    Source construction in translate_parents.py selects label-0 parents only
    from otp_sms_preview; label-1 parents must be actual public messages rows.
    The user authorized only id/hash/label projections, so no source/text field
    is read from either manifest. Public-origin interpretation is explicit here.
    """
    byid, byhash = {}, {}
    for r in parents:
        require(re.fullmatch(r"p[0-9]{5}", r["parent_id"]) is not None)
        require(re.fullmatch(r"[0-9a-f]{32}", r["parent_hash"]) is not None)
        require(r["label"] in {"0", "1"})
        require(r["parent_id"] not in byid)
        byid[r["parent_id"]] = r
    require(len({r["parent_hash"] for r in parents}) == len(parents))
    for r in translated:
        require(r["text_hash"] not in byhash)
        byhash[r["text_hash"]] = r
        require(r["parent_id"] in byid)
        p = byid[r["parent_id"]]
        require((p["parent_hash"], p["label"]) == (r["parent_hash"], r["label"]))
    main = {r["text_hash"]: (i, r) for i, r in enumerate(original)}
    require(len(main) == len(original))
    external, outcomes = {}, Counter()
    mapped = 0
    for r in original:
        if r["source"] != "translated_indic":
            continue
        if r["text_hash"] not in byhash:
            raise ProvenanceError()
        t = byhash[r["text_hash"]]
        p = byid[t["parent_id"]]
        require(p["parent_hash"] == r["translation_of"] and p["label"] == r["label"])
        if p["parent_hash"] in main:
            i, mr = main[p["parent_hash"]]
            require(mr["source"] in PUBLIC_BASE and mr["label"] == p["label"])
            outcomes["existing_main_parent/changed" if i in direct else "existing_main_parent/unchanged"] += 1
        else:
            # No guessed row: this exact English parent exists in both manifests.
            require(p["label"] == "0")
            external[p["parent_hash"]] = dict(p)
            outcomes["previously_missing_994/unchanged"] += 1
        mapped += 1
    return external, dict(mapped_translations=mapped, unresolved_translations=0,
        outcomes=dict(sorted(outcomes.items())), external_unique_parents=len(external),
        external_origin="otp_sms_preview: label-0 selection path in translate_parents.py",
        selected_columns_only=True)


def field_equal(a, b):
    return a.encode("utf-8") == b.encode("utf-8")


def compare_rows(fields, before, after, allowed=()):
    require(len(before) == len(after))
    for a, b in zip(before, after):
        require(all(field_equal(a[k], b[k]) for k in fields if k not in allowed))


def direct_map(fields, original, relabel_fields, relabel, expected=979):
    require(tuple(relabel_fields) == tuple(fields) + ("label_orig", "label_v2"))
    compare_rows(fields, original, relabel)
    require(len({r["text_hash"] for r in original}) == len(original))
    direct = {}
    for i, (a, b) in enumerate(zip(original, relabel)):
        require(a["label"] in {"0", "1"} and b["label_v2"] in {"0", "1"})
        require(b["label_orig"] == a["label"])
        if b["label_v2"] != a["label"]:
            require((a["label"], b["label_v2"]) == ("1", "0"))
            require(a["source"] in {"uci_sms_spam", "scam_ham_india"})
            require(a["category"] == "other")
            direct[i] = b["label_v2"]
    require(len(direct) == expected)
    return direct


def lineage(original, aug, adv, direct, external_parents=None):
    """Resolve stable hash links only. Positions corroborate hashes, never replace them.

    Return copies plus aggregate accounting. Unresolved ancestry is preserved,
    including all descendants of ambiguous, missing, conflicting or cyclic links.
    """
    files = {"messages.csv": original, "messages_aug.csv": aug, "messages_adv_test.csv": adv}
    nodes = {(f, i): r for f, rows in files.items() for i, r in enumerate(rows)}
    index = defaultdict(list)
    for i, r in enumerate(original):
        index[r["text_hash"]].append(("messages.csv", i))
    external_nodes = set()
    for i, (key, record) in enumerate(sorted((external_parents or {}).items())):
        require(record["parent_hash"] == key and record["label"] == "0" and key not in index)
        node = ("public_translation_parents", i)
        nodes[node] = dict(source="otp_sms_preview", text_hash=key, label="0")
        external_nodes.add(node)
        index[key].append(node)
    parent, issue = {}, {}
    for node, row in nodes.items():
        f, _ = node
        keys = [row[k] for k in ("translation_of", "parent_hash") if row.get(k)]
        is_child = row["source"] in DERIVED or bool(keys)
        if not is_child:
            continue
        if not keys:
            issue[node] = "missing"
            continue
        found = []
        for key in keys:
            matches = index.get(key, [])
            if len(matches) != 1:
                issue[node] = "ambiguous" if matches else "missing"
                break
            found.append(matches[0])
        if node in issue:
            continue
        if len(set(found)) != 1:
            issue[node] = "conflicting"
            continue
        p = found[0]
        pr = nodes[p]
        if p in external_nodes:
            require(f == "messages.csv" and row["source"] == "translated_indic")
            require(row["label"] == pr["label"])
            parent[node] = p
            continue
        if row.get("orig_id", ""):
            try:
                i = int(row["orig_id"])
                require(str(i) == row["orig_id"] and i >= 0)
                require(i < len(original) and ("messages.csv", i) == p)
                require(original[i]["text_hash"] == row["parent_hash"])
            except (ValueError, KeyError, IntegrityError):
                issue[node] = "conflicting"
                continue
        if (row.get("split") != pr.get("split")
                or (row.get("parent_source") and row["parent_source"] != pr["source"])
                or (row.get("parent_is_synthetic")
                    and row["parent_is_synthetic"] != pr["is_synthetic"])
                or (f != "messages.csv" and row.get("cluster_id") != pr.get("cluster_id"))):
            issue[node] = "conflicting"
            continue
        parent[node] = p
    state, roots, depths = {}, {}, {}

    def visit(node, trail):
        if node in state:
            return
        if node in trail:
            for cyclic in trail[trail.index(node):]:
                issue[cyclic] = "cyclic"
            return
        if node in issue:
            state[node] = False
            return
        if node in parent:
            visit(parent[node], trail + [node])
            if node in issue or not state.get(parent[node], False):
                issue.setdefault(node, "unresolved_ancestor")
                state[node] = False
                return
        state[node] = True
        if node[0] == "messages.csv" and node[1] in direct:
            roots[node], depths[node] = node, 0
        elif node in parent and parent[node] in roots:
            roots[node] = roots[parent[node]]
            depths[node] = depths[parent[node]] + 1

    for node in nodes:
        visit(node, [])
    copies = {f: [dict(r) for r in rows] for f, rows in files.items()}
    stats = {}
    for f, rows in files.items():
        linked = {n for n in roots if n[0] == f and depths[n] > 0}
        changed = {n for n in linked if nodes[n]["label"] != direct[roots[n][1]]}
        direct_nodes = {("messages.csv", i) for i in direct} if f == "messages.csv" else set()
        require(not direct_nodes & changed)
        for n in direct_nodes | changed:
            out = copies[f][n[1]]
            out["label"] = direct[roots[n][1]]
            if "label_v2" in out:
                out["label_v2"] = out["label"]
        stats[f] = dict(rows=len(rows), direct_changes=len(direct_nodes),
            affected_direct_parents=len({roots[n] for n in linked}),
            affected_immediate_parents=len({parent[n] for n in linked}),
            linked_children=len(linked), already_correct_children=len(linked - changed),
            actual_child_changes=len(changed), transitive_changes=sum(depths[n] > 1 for n in changed),
            total_label_changes=len(direct_nodes | changed),
            unresolved_children=sum(n[0] == f for n in issue),
            unresolved_reasons=dict(sorted(Counter(v for n, v in issue.items() if n[0] == f).items())))
        require(stats[f]["total_label_changes"] == stats[f]["direct_changes"] + stats[f]["actual_child_changes"])
    return copies, stats, parent, issue


def public_provenance(files, parent, issue, external_public=()):
    nodes = {(f, i): r for f, rows in files.items() for i, r in enumerate(rows)}
    bad = set()
    counts = {}
    for f, rows in files.items():
        sources, dups, parent_sources = Counter(), Counter(), Counter()
        private = unknown = 0
        for i, r in enumerate(rows):
            n = (f, i)
            source = r.get("source", "")
            # Do not print an untrusted source string. Counters have fixed safe keys.
            sources[source if source in PUBLIC_BASE | DERIVED else "UNRECOGNISED"] += 1
            known = source in PUBLIC_BASE | DERIVED
            for key in ("dup_sources", "parent_source"):
                tokens = r.get(key, "").split(",") if r.get(key) else []
                for token in tokens:
                    good = token in PUBLIC_BASE | DERIVED
                    known &= good
                    (dups if key == "dup_sources" else parent_sources)[token if good else "UNRECOGNISED"] += 1
            markers = [v for k, v in r.items() if re.search(r"phone|real_group|origin|lineage|source_type", k, re.I)]
            origin_tokens = {source, *r.get("dup_sources", "").split(","), *r.get("parent_source", "").split(",")}
            private_row = "phones_pool" in origin_tokens or any(v not in {"", "0", "False", "false"} for v in markers)
            private += private_row
            derived = source in DERIVED or bool(r.get("translation_of") or r.get("parent_hash"))
            unresolved = derived and (n in issue or n not in parent)
            if private_row or not known or unresolved:
                bad.add(n)
                unknown += int(not private_row)
        counts[f] = dict(source=dict(sorted(sources.items())), dup_source_origins=dict(sorted(dups.items())),
            parent_source=dict(sorted(parent_sources.items())), phone_derived_rows=private,
            unresolved_public_origin_rows=unknown,
            synthetic_rows=sum(r.get("is_synthetic") == "True" for r in rows),
            translated_rows=sum(r.get("source") == "translated_indic" for r in rows),
            provenance_unknown_rows=sum(r.get("provenance") == "unknown" for r in rows))
    # A child of a known public synthetic row still needs its complete ancestry.
    for n in nodes:
        seen, p = set(), n
        while p in parent and p not in seen:
            seen.add(p)
            p = parent[p]
        if p in bad or p in seen or (p not in nodes and p not in external_public):
            bad.add(n)
    require_bad = len(bad)
    return counts, require_bad


def local_analysis():
    paths = {n: ROOT / "data/final" / n for n in INPUT_NAMES}
    fingerprints = {n: sha(p) for n, p in paths.items()}
    require(fingerprints["messages.csv"] == ORIGINAL_SHA)
    require(fingerprints["split_map.csv"] == SPLIT_SHA)
    shipped = json.loads(no_symlinks(ROOT / "models/finetune/muril_len128_20261021T135255Z/shield_meta.json").read_text())
    require(shipped["data_sha256"]["messages.csv"] == ORIGINAL_SHA)
    require(ORIGINAL_SHA in no_symlinks(ROOT / "reports/relabel_retrain_v1.md").read_text())
    tables = {n: read_csv(p) for n, p in paths.items()}
    fields, original = tables["messages.csv"]
    rf, relabel = tables["messages_relabel_v1.csv"]
    require(fields == MAIN_FIELDS and len(original) == 49931)
    direct = direct_map(fields, original, rf, relabel)
    # Announce every exact path before opening either authorized mapping file.
    mapping_paths = {k: public_mapping_path(ROOT / spec[0]) for k, spec in TRANSLATION_FILES.items()}
    print(json.dumps({"public_mapping_reads": {k: {"path": str(p), "columns": TRANSLATION_FILES[k][1]}
        for k, p in mapping_paths.items()}}, sort_keys=True), flush=True)
    projections = {k: read_projection(p, TRANSLATION_FILES[k][1]) for k, p in mapping_paths.items()}
    external, mapping = translation_parents(original, projections["translated"][0], projections["parents"][0], direct)
    require(mapping["mapped_translations"] == 1142)
    mapping["files"] = {k: dict(path=TRANSLATION_FILES[k][0], columns=list(TRANSLATION_FILES[k][1]),
        projected_rows=len(v[0]), projected_sha256=v[1]) for k, v in projections.items()}
    mapping["evidence_sha256"] = {n: sha(ROOT / n) for n in ("src/translate_parents.py", "data/sources.yaml")}
    for n in ("messages_aug.csv", "messages_adv_test.csv"):
        require(tables[n][0] == AUG_FIELDS)
        require(all(r["label"] in {"0", "1"} for r in tables[n][1]))
    require(len(tables["messages_aug.csv"][1]) == 20022)
    require(len(tables["messages_adv_test.csv"][1]) == 1862)
    sf, splitrows = tables["split_map.csv"]
    require(sf == ("text_hash", "split") and len(splitrows) == len(original))
    frozen = {r["text_hash"]: r["split"] for r in splitrows}
    require(len(frozen) == len(splitrows))
    require(all(frozen.get(r["text_hash"]) == r["split"] for r in original))
    require(all(r["split"] in {"train", "val", "test"} for r in original))
    # Use the relabel copy as upload template; direct_map proved every old field.
    copies, stats, parent, issue = lineage(relabel, tables["messages_aug.csv"][1],
                                          tables["messages_adv_test.csv"][1], direct, external)
    external_nodes = {( "public_translation_parents", i) for i in range(len(external))}
    provenance, blocked = public_provenance({"messages.csv": original,
        "messages_aug.csv": tables["messages_aug.csv"][1],
        "messages_adv_test.csv": tables["messages_adv_test.csv"][1]}, parent, issue, external_nodes)
    result = dict(input_sha256=fingerprints, input_rows={n: len(v[1]) for n, v in tables.items()},
        original_fields_utf8_byte_equal=True, row_identity_and_order_equal=True,
        direct_changes=len(direct), direct_change_direction="1->0", lineage=stats,
        provenance=provenance, translation_mapping=mapping, unresolved_public_origin_rows=blocked,
        output_label_counts={n: dict(sorted(Counter(r["label"] for r in rows).items()))
                             for n, rows in copies.items()},
        main_split_counts=dict(sorted(Counter(r["split"] for r in original).items())),
        expected_datasets={
            "plain": {s: dict(rows=sum(r["split"] == s for r in copies["messages.csv"]),
                              fraud=sum(r["split"] == s and r["label"] == "1" for r in copies["messages.csv"]))
                      for s in ("train", "val")},
            "aug_extra": dict(rows=len(copies["messages_aug.csv"]),
                              fraud=sum(r["label"] == "1" for r in copies["messages_aug.csv"]))},
        input_hashes_unchanged={n: sha(p) == fingerprints[n] for n, p in paths.items()})
    require(all(result["input_hashes_unchanged"].values()))
    require(all(read_projection(mapping_paths[k], TRANSLATION_FILES[k][1])[1] == v[1]
                for k, v in projections.items()))
    return tables, copies, result


def inputs_unchanged(result):
    require(all(sha(ROOT / "data/final" / n) == h for n, h in result["input_sha256"].items()))
    for spec in result.get("translation_mapping", {}).get("files", {}).values():
        require(read_projection(ROOT / spec["path"], spec["columns"])[1] == spec["projected_sha256"])
    for name, digest in result.get("translation_mapping", {}).get("evidence_sha256", {}).items():
        require(sha(ROOT / name) == digest)


def require_public(result):
    if result["unresolved_public_origin_rows"]:
        raise ProvenanceError()


def inventory(directory):
    p = no_symlinks(directory)
    require(p.is_dir() and {x.name for x in p.iterdir()} == set(NAMES))
    return {n: {"bytes": no_symlinks(p / n).stat().st_size, "sha256": sha(p / n)} for n in NAMES}


def write_csv(path, fields, rows):
    with no_symlinks(path).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def metadata(tables, result, directory):
    return dict(mask_version="v2", rows=len(tables["messages.csv"][1]),
        split_map_rows=len(tables["split_map.csv"][1]), pool_rows=0,
        real_group_column=False, packaging_schema_version=1,
        purpose="Packaging metadata for stored splits-v2 masked text; no new masking or build_text run.",
        historical_build_flags="Not reconstructed or asserted",
        csv_sha256={n: sha(directory / n) for n in CSV_NAMES},
        input_sha256=result["input_sha256"], direct_changes=result["direct_changes"],
        lineage=result["lineage"], provenance=result["provenance"],
        translation_mapping=result.get("translation_mapping"),
        expected_datasets=result.get("expected_datasets"),
        main_split_counts=result.get("main_split_counts"),
        output_label_counts=result.get("output_label_counts"))


def build():
    no_symlinks(DEST)
    if DEST.exists():
        raise FileExistsError()
    tables, copies, result = local_analysis()
    print(json.dumps(result, sort_keys=True), flush=True)
    require_public(result)  # Before mkdir, writes, or any external copy.
    DEST.mkdir(parents=True, exist_ok=False)
    for n in CSV_NAMES:
        if n == "split_map.csv":
            with (DEST / n).open("xb") as out, (ROOT / "data/final" / n).open("rb") as src:
                shutil.copyfileobj(src, out)
        else:
            fields = tables["messages_relabel_v1.csv" if n == "messages.csv" else n][0]
            write_csv(DEST / n, fields, copies[n])
    with (DEST / "build_meta.json").open("x", encoding="utf-8") as stream:
        json.dump(metadata(tables, result, DEST), stream, indent=2, sort_keys=True)
        stream.write("\n")
    inputs_unchanged(result)
    print(json.dumps({"inventory": inventory(DEST)}, sort_keys=True))


# Executed only after complete local verification and positive provenance.
# -I -S excludes site initialization, .pth processing and editable finders.
# The parent supplies explicit third-party site-packages and stdlib paths only.
ISOLATED_RUNNER = r'''
import sys, os, json, hashlib, pathlib, contextlib, io
P = pathlib.Path
root = P(__file__).resolve().parent
config = json.loads((root / 'runner_config.json').read_text())
repo = P(config['repo']).resolve()
sys.path[:] = [str(root / 'src'), *config['library_paths']]
assert all(not P(p).resolve().is_relative_to(repo / 'src') for p in sys.path)
assert not any('editable' in type(f).__name__.lower() for f in sys.meta_path)
assert not any(p.is_symlink() for p in root.rglob('*'))
assert not (root / 'data/real').exists() and not (root / 'data/collected').exists()
library_roots = [P(p).resolve() for p in config['library_paths']]
read_roots = [root, *library_roots, P(sys.base_prefix).resolve(), P(sys.executable).resolve().parent,
              P('/System/Library'), P('/usr/lib'), P('/usr/share/zoneinfo'), P('/private/var/db/timezone')]
# These are interpreter/OS metadata, never application inputs.
read_files = {P(p).resolve() for p in ('/dev/null', '/dev/urandom', '/etc/localtime', '/private/etc/localtime')}

def under(p, r):
    return p == r or p.is_relative_to(r)

def audit(event, args):
    if event.startswith(('socket.', 'http.client.', 'urllib.Request', 'subprocess.', 'os.system', 'os.posix_spawn', 'os.exec', 'ctypes.dlopen')):
        # Shared libraries from installed third-party dependencies are permitted.
        if event == 'ctypes.dlopen':
            name = args[0]
            if name is None or (isinstance(name, str) and name.startswith('/usr/lib/')):
                return
            if isinstance(name, str) and any(under(P(name).resolve(), r) for r in read_roots):
                return
        raise PermissionError()
    if event == 'open':
        path, mode, flags = args
        if isinstance(path, int):
            return
        p = P(os.fsdecode(path)).resolve()
        writing = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        repo_code_or_data = under(p, repo) and not any(under(p, r) for r in library_roots)
        if repo_code_or_data or not (any(under(p, r) for r in read_roots) or p in read_files):
            raise PermissionError()
        if writing and not under(p, root):
            raise PermissionError()
    if event in {'os.listdir', 'os.scandir'} and args and not isinstance(args[0], int):
        p = P(os.fsdecode(args[0] or '.')).resolve()
        repo_code_or_data = under(p, repo) and not any(under(p, r) for r in library_roots)
        if repo_code_or_data or not any(under(p, r) for r in read_roots):
            raise PermissionError()
    if event in {'os.mkdir', 'os.remove', 'os.rmdir', 'os.rename', 'os.link', 'os.symlink'}:
        if event in {'os.link', 'os.symlink'}:
            raise PermissionError()
        for arg in args[:2 if event == 'os.rename' else 1]:
            if not under(P(os.fsdecode(arg)).resolve(), root):
                raise PermissionError()
sys.addaudithook(audit)

try:
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        import finetune as f
        import realguard, pii, textprep, url_features
        import pandas as pd
        modules = {m.__name__: str(P(m.__file__).resolve()) for m in (f, realguard, pii, textprep, url_features)}
        assert all(under(P(p), root / 'src') for p in modules.values())
        assert realguard.ROOT.resolve() == root
        paths = [realguard.ROOT, realguard.REAL_DIR, realguard.REAL_TEST_PATH, *realguard.PROBE_DIRS]
        data = (root / 'data/upload').resolve()
        assert all(under(p.resolve(), root) for p in paths + [data])
        version, mh, meta = f.read_mask_version(data)
        assert version == 'v2'
        outputs = []
        for use_aug in (False, True):
            df, aug, adv, files, hashes = f.load_data(data, use_aug=use_aug, held_out=False)
            assert adv is None and set(df['split']) == {'train', 'val'}
            tr, va = (df[df['split'] == s] for s in ('train', 'val'))
            if aug is not None:
                tr = pd.concat([tr, aug[['text','label','source','split']].assign(text_hash=None)], ignore_index=True)
            f.assert_no_test_rows(tr, va, hashes)
            ds = {}
            for name, frame in (('train', tr), ('val', va)):
                y = frame['label'].astype(int).to_numpy()
                assert set(y) <= {0, 1}
                x = [f.model_text(t) for t in frame['text']]
                # Batcher stores None; no collate/iteration/tokenizer is ever used.
                dl = f.loader(x, y.tolist(), f.Batcher(None, 128), 16, name == 'train', 42)
                assert dl.dataset == list(zip(x, y.tolist()))
                assert len(dl.dataset) == len(frame)
                ds[name] = {'rows': len(frame), 'fraud': int(y.sum()), 'dataset_pairs': len(dl.dataset)}
                expected = dict(meta['expected_datasets']['plain'][name])
                if use_aug and name == 'train':
                    for key in ('rows', 'fraud'):
                        expected[key] += meta['expected_datasets']['aug_extra'][key]
                assert ds[name]['rows'] == expected['rows'] and ds[name]['fraud'] == expected['fraud']
            outputs.append({'use_aug': use_aug, 'datasets': ds})
            assert all(under((data / n).resolve(), root) for n in files)
        held, _, adv, files, _ = f.load_data(data, use_aug=False, held_out=True)
        assert len(adv) == meta['lineage']['messages_adv_test.csv']['rows']
        # held-out frames are used only for integrity, never model_text or tokenization.
        del held, adv
    result = {'status': 'passed', 'modules': modules, 'realguard_ROOT': str(realguard.ROOT),
              'configured_paths': list(map(str, paths)), 'upload_paths': [str(data / n) for n in config['names']],
              'mask_version': version, 'build_meta_sha256': mh, 'loader_checks': outputs,
              'adv_integrity_only': True, 'private_overlap_guard': 'not run: dataset absent',
              'probe_overlap_guard': 'not run: probes absent'}
    (root / 'loadcheck_result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, sort_keys=True))
except BaseException as exc:
    print(type(exc).__name__)
    sys.exit(1)
'''


def isolated_check(package):
    """Never called until all local input/package/provenance checks pass."""
    package = contained(package, ROOT)
    # mkdtemp uses exclusive mkdir; canonical /private/tmp avoids /tmp symlinks.
    temp = Path(tempfile.mkdtemp(prefix="scam-shield-kaggle-loadcheck-", dir="/private/tmp")).resolve()
    require(not temp.is_relative_to(ROOT.resolve()))
    (temp / "src").mkdir()
    (temp / "data/upload").mkdir(parents=True)
    code = {}
    for name in MODULES:
        source, target = ROOT / "src" / (name + ".py"), temp / "src" / (name + ".py")
        before = sha(source)
        with target.open("xb") as out, no_symlinks(source).open("rb") as stream:
            shutil.copyfileobj(stream, out)
        require(before == sha(target) == sha(source))
        code[name] = {"original_sha256": before, "copy_sha256": sha(target)}
    for name in NAMES:
        with (temp / "data/upload" / name).open("xb") as out, (package / name).open("rb") as stream:
            shutil.copyfileobj(stream, out)
        require(sha(package / name) == sha(temp / "data/upload" / name))
    # No site initialization in the child. Paths are whitelisted explicitly.
    library_paths = [p for p in sys.path if p and ("site-packages" in Path(p).parts
        or p.startswith(sys.base_prefix)) and not Path(p).resolve().is_relative_to(ROOT / "src")]
    require(any("site-packages" in Path(p).parts for p in library_paths))
    config = dict(repo=str(ROOT), names=NAMES, library_paths=library_paths)
    with (temp / "runner_config.json").open("x") as out:
        json.dump(config, out)
    with (temp / "verify_loader.py").open("x") as out:
        out.write(ISOLATED_RUNNER)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
        CUDA_VISIBLE_DEVICES="", PYTHONDONTWRITEBYTECODE="1", HF_HOME=str(temp / "cache/hf"),
        TORCH_HOME=str(temp / "cache/torch"), TORCHINDUCTOR_CACHE_DIR=str(temp / "cache/inductor"),
        XDG_CACHE_HOME=str(temp / "cache/xdg"), TLDEXTRACT_CACHE=str(temp / "cache/tldextract"),
        MPLCONFIGDIR=str(temp / "cache/matplotlib"), TMPDIR=str(temp / "cache/tmp"))
    (temp / "cache/tmp").mkdir(parents=True)
    p = subprocess.run([str(ROOT / ".venv/bin/python"), "-I", "-S", "-B", str(temp / "verify_loader.py")],
        cwd=temp, env=env, capture_output=True, text=True)
    print(json.dumps({"isolated_tree": str(temp), "exit_code": p.returncode, "code_hashes": code}))
    if p.returncode:
        # A child/library exception must never expose message text in traceback.
        failure = p.stdout.strip()
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", failure):
            print(failure)
        raise IntegrityError()
    result = json.loads((temp / "loadcheck_result.json").read_text())
    require(result["status"] == "passed")
    require(not any(p.is_symlink() for p in temp.rglob("*")))
    return {"tree": str(temp), "code_hashes": code, "checks": result,
        "files": {str(p.relative_to(temp)): {"bytes": p.stat().st_size, "sha256": sha(p)}
                  for p in sorted(temp.rglob("*")) if p.is_file()}}


def verify():
    # This command never rebuilds, repairs, or writes within the upload directory.
    inv = inventory(DEST)
    tables, copies, result = local_analysis()
    print(json.dumps(result, sort_keys=True), flush=True)
    require_public(result)
    for n in CSV_NAMES:
        fields, rows = read_csv(DEST / n)
        if n == "split_map.csv":
            require(sha(DEST / n) == SPLIT_SHA == sha(ROOT / "data/final" / n))
        else:
            expected_fields = tables["messages_relabel_v1.csv" if n == "messages.csv" else n][0]
            require(fields == expected_fields)
            compare_rows(fields, copies[n], rows)
            source = tables["messages_relabel_v1.csv" if n == "messages.csv" else n][1]
            compare_rows(fields, source, rows, allowed=("label", "label_v2"))
            require(all(r["label"] == r["label_v2"] for r in rows) if n == "messages.csv" else True)
    bm = json.loads((DEST / "build_meta.json").read_text())
    require(bm == metadata(tables, result, DEST))
    isolated = isolated_check(DEST)
    require(inventory(DEST) == inv)
    inputs_unchanged(result)
    print(json.dumps({"inventory": inv, "total_bytes": sum(v["bytes"] for v in inv.values()),
        "isolated": isolated, "inputs_unchanged_after_isolation": True}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "verify"))
    args = parser.parse_args()
    try:
        {"build": build, "verify": verify}[args.command]()
    except BaseException as exc:
        print(type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
