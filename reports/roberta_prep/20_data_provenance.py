"""Step 2 (data provenance). Counts only. Never reads the text or note columns; never touches data/real, data/collected or data/probe.

Run:  .venv/bin/python -I -B reports/roberta_prep/20_data_provenance.py <json_out>

What it establishes
  * the three package files the Colab run used (hash-pinned in the bundle's shield_meta.json) are the on-disk corrected package;
  * the ZIP that was uploaded to Colab contains those same bytes;
  * row counts by source / split / language / label, and how many labels the relabel changed (by source, split, direction);
  * no family-phone / collected / pool origin is visible anywhere in the package metadata;
  * the trainer source embedded in the Colab notebook equals the repo files and the files at commit 3bd7004a.
Every count is a property of the training package, not a model result.
"""
import csv, hashlib, json, os, pathlib, re, subprocess, sys, zipfile
from collections import Counter

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
PKG = ROOT / "data/kaggle_upload/relabel_v1"
PKG_ZIP = ROOT / "data/kaggle_upload/scam-shield-relabel-v1.zip"
NOTEBOOK = ROOT / "notebooks/colab_roberta_base_len128_batch64.ipynb"
EXPECTED = {"messages.csv": "d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07",
            "split_map.csv": "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c",
            "build_meta.json": "5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5"}
PROTECTED = ("/data/real", "/data/collected", "/data/probe")


NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens"}


def audit(event, args):
    if event.startswith(("socket.", "http.client.")):
        raise PermissionError("network denied")
    if event == "import" and args and str(args[0]).split(".")[0] in NEVER_IMPORT:
        raise PermissionError(f"import of {args[0]} denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        # realguard.py is read here only as TEXT (to compare it with the notebook cell); it is never imported or executed.
        if any(x in p for x in PROTECTED) or p.endswith("/eval_real.py"):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write outside reports/roberta_prep denied")


sys.addaudithook(audit)
import pandas as pd  # noqa: E402  (after the audit hook)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(json_out):
    res = {"label": "training-package provenance (counts only)"}
    # ---- 1. package files and the ZIP that went to Colab
    res["package_file_sha256"] = {n: sha(PKG / n) for n in sorted(os.listdir(PKG))}
    assert {n: res["package_file_sha256"][n] for n in EXPECTED} == EXPECTED, "package differs from the pinned hashes"
    bm = json.loads((PKG / "build_meta.json").read_text())
    assert all(res["package_file_sha256"][n] == h for n, h in bm["csv_sha256"].items()), "build_meta csv_sha256 disagrees with the files"
    res["build_meta_claims"] = {k: bm[k] for k in ("mask_version", "pool_rows", "rows", "real_group_column", "direct_changes", "split_map_rows", "main_split_counts", "output_label_counts")}
    res["build_meta_phone_derived_rows"] = {k: v["phone_derived_rows"] for k, v in bm["provenance"].items()}
    res["package_zip"] = {"bytes": PKG_ZIP.stat().st_size, "sha256": sha(PKG_ZIP), "members": []}
    with zipfile.ZipFile(PKG_ZIP) as z:
        assert z.testzip() is None
        for i in z.infolist():
            if i.is_dir():
                continue
            h = hashlib.sha256()
            with z.open(i) as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            res["package_zip"]["members"].append({"name": i.filename, "bytes": i.file_size, "sha256": h.hexdigest()})
    zip_by_base = {pathlib.PurePosixPath(m["name"]).name: m["sha256"] for m in res["package_zip"]["members"]}
    res["zip_members_equal_disk_files"] = {n: zip_by_base.get(n) == res["package_file_sha256"][n] for n in EXPECTED}
    assert all(res["zip_members_equal_disk_files"].values()), "ZIP member differs from the on-disk package"
    # ---- 2. what Colab recorded about its inputs (bundle meta) must equal the package
    ident = json.loads((OUT / "10_identity.json").read_text())
    dm = ident["shield_meta_json"]["data_sha256"]
    res["colab_recorded_data_sha256_equal_package"] = {n: dm[n] == EXPECTED[n] for n in dm}
    res["colab_recorded_split_map_sha256_equal"] = ident["shield_meta_json"]["split_map_sha256"] == EXPECTED["split_map.csv"]
    assert all(res["colab_recorded_data_sha256_equal_package"].values()) and res["colab_recorded_split_map_sha256_equal"]
    # ---- 3. metadata-only counts (the text and note columns are NOT read)
    cols = ["text_hash", "label", "label_orig", "label_v2", "split", "source", "language", "is_synthetic", "provenance", "cluster_id", "translation_of", "dup_sources", "channel"]
    header = next(csv.reader(open(PKG / "messages.csv", newline="")))
    res["columns"] = header
    res["has_real_group_column"] = "real_group" in header
    df = pd.read_csv(PKG / "messages.csv", usecols=cols, low_memory=False)
    assert len(df) == 49931 and df.text_hash.is_unique
    sm = pd.read_csv(PKG / "split_map.csv")
    j = df.merge(sm, on="text_hash", how="left", suffixes=("", "_map"), validate="one_to_one")
    res["split_map_join"] = {"rows": int(len(j)), "missing": int(j.split_map.isna().sum()), "split_mismatch": int((j.split != j.split_map).sum())}
    assert res["split_map_join"]["missing"] == 0 and res["split_map_join"]["split_mismatch"] == 0
    res["rows_by_split"] = df.split.value_counts().to_dict()
    res["label_by_split"] = {s: g.label.value_counts().sort_index().to_dict() for s, g in df.groupby("split")}
    res["rows_by_source"] = df.source.value_counts().to_dict()
    res["rows_by_source_split"] = {s: g.split.value_counts().to_dict() for s, g in df.groupby("source")}
    res["scam_by_source_split"] = {s: g[g.label == 1].split.value_counts().to_dict() for s, g in df.groupby("source")}
    res["rows_by_language_split"] = {s: g.language.value_counts().to_dict() for s, g in df.groupby("split")}
    res["is_synthetic"] = df.is_synthetic.astype(str).value_counts().to_dict()
    res["provenance_column"] = df.provenance.fillna("<blank>").value_counts().to_dict()
    res["channel"] = df.channel.fillna("<blank>").value_counts().to_dict()
    # ---- 4. label changes the relabel made (training labels vs the original ones)
    chg = df[df.label != df.label_orig]
    assert (df.label == df.label_v2).all(), "label and label_v2 must be synchronised"
    res["label_changes"] = {"total": int(len(chg)),
                            "by_split": chg.split.value_counts().to_dict(),
                            "by_source_split": {s: g.split.value_counts().to_dict() for s, g in chg.groupby("source")},
                            "direction": {"1_to_0": int(((chg.label_orig == 1) & (chg.label == 0)).sum()), "0_to_1": int(((chg.label_orig == 0) & (chg.label == 1)).sum())},
                            "val_label_changes_by_source": chg[chg.split == "val"].source.value_counts().to_dict(),
                            "val_scam_original": int(df[df.split == "val"].label_orig.sum()), "val_scam_corrected": int(df[df.split == "val"].label.sum()),
                            "train_scam_original": int(df[df.split == "train"].label_orig.sum()), "train_scam_corrected": int(df[df.split == "train"].label.sum())}
    # ---- 5. family-phone / collected / pool visibility in metadata
    origins = set()
    for cell in df.dup_sources.dropna().astype(str):
        origins.update(cell.split("|"))
    rx = re.compile(r"phone|collected|pool|family|real_group|intake|screens", re.I)
    string_cols = ["source", "provenance", "channel", "language", "dup_sources", "translation_of"]
    res["phone_visibility"] = {
        "dup_source_origin_tokens": sorted(origins),
        "any_origin_or_source_matches_phone_pool_family": bool([o for o in origins | set(df.source.astype(str)) if rx.search(o)]),
        "rows_with_phone_pool_keyword_in_metadata_columns": int(sum(df[c].fillna("").astype(str).str.contains(rx).sum() for c in string_cols)),
        "source_values": sorted(df.source.unique().tolist()),
        "build_meta_pool_rows": bm["pool_rows"],
    }
    # ---- 6. Colab trainer source vs repo files vs git blob at the commit the notebook names
    nb = json.loads(NOTEBOOK.read_text())
    pin = {}
    for ci, c in enumerate(nb["cells"]):
        if c["cell_type"] != "code":
            continue
        src = "".join(c["source"])
        m = re.match(r"^%%writefile\s+(\S+)\n", src)
        if not m:
            continue
        name = m.group(1).split("/")[-1]
        body = src[m.end():]
        repo_text = (ROOT / "src" / name).read_text(encoding="utf-8")
        blob = subprocess.run(["git", "show", f"3bd7004a:src/{name}"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
        pin[name] = {"cell": ci, "notebook_body_sha256": hashlib.sha256(body.encode()).hexdigest(), "repo_sha256": hashlib.sha256(repo_text.encode()).hexdigest(),
                     "git_3bd7004a_sha256": hashlib.sha256(blob.encode()).hexdigest(),
                     "equal_repo_ignoring_trailing_newlines": body.rstrip("\n") == repo_text.rstrip("\n"),
                     "equal_git_3bd7004a_ignoring_trailing_newlines": body.rstrip("\n") == blob.rstrip("\n"),
                     "trailing_newlines": {"notebook": len(body) - len(body.rstrip("\n")), "repo": len(repo_text) - len(repo_text.rstrip("\n"))}}
    res["trainer_source_pin"] = pin
    assert set(pin) == {"realguard.py", "pii.py", "url_features.py", "textprep.py", "finetune.py"}
    assert all(v["equal_repo_ignoring_trailing_newlines"] and v["equal_git_3bd7004a_ignoring_trailing_newlines"] for v in pin.values())
    res["notebook"] = {"path": str(NOTEBOOK.relative_to(ROOT)), "sha256": sha(NOTEBOOK), "tracked_by_git": subprocess.run(["git", "ls-files", "--error-unmatch", str(NOTEBOOK.relative_to(ROOT))], cwd=ROOT, capture_output=True).returncode == 0}
    pathlib.Path(json_out).write_text(json.dumps(res, indent=2, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("package_file_sha256", "zip_members_equal_disk_files", "colab_recorded_data_sha256_equal_package", "split_map_join", "rows_by_split", "label_by_split", "rows_by_source", "label_changes", "phone_visibility", "has_real_group_column", "notebook")}, indent=1, default=str))
    print("trainer pin:", {k: (v["equal_repo_ignoring_trailing_newlines"], v["equal_git_3bd7004a_ignoring_trailing_newlines"]) for k, v in pin.items()})


if __name__ == "__main__":
    main(sys.argv[1])
