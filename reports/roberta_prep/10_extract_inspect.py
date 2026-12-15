"""Step 1 (identity). Verify the ZIP, extract it into an EMPTY directory, checksum and inspect every file.

Run:  .venv/bin/python -I -B reports/roberta_prep/10_extract_inspect.py <zip> <empty_extract_dir> <json_out>

Standard library only. No model is loaded, no pickle is read (safetensors header is parsed as JSON).
The extracted tree is untrusted data: it is never put on sys.path and no code from it is executed.
Label for every number produced elsewhere in this folder: validation (development).
"""
import csv, hashlib, json, os, pathlib, stat, struct, sys, zipfile

EXPECTED_ZIP_SHA256 = "3dae9e4bdde048f183e98c534d7d7849b0a06f3a2d8f73c92ce388c575fa0ef6"
RUN = "roberta_len128_b64_20261117T121457883495Z"
EXPECTED_MEMBERS = {f"{RUN}/{n}" for n in (
    "model/config.json", "model/model.safetensors", "model/tokenizer.json", "model/tokenizer_config.json",
    "predictions_val.csv", "shield_meta.json", "train_log.txt", "val_metrics.csv")}


def audit(event, args):
    # Defence in depth, not an OS sandbox: this step needs neither the network nor any protected data.
    if event.startswith("socket."):
        raise PermissionError("network denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if "/data/real" in p or "/data/collected" in p or p.endswith("/eval_real.py"):
            raise PermissionError("protected input denied")


sys.addaudithook(audit)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(zip_path, out_dir, json_out):
    zip_path, out_dir = pathlib.Path(zip_path), pathlib.Path(out_dir)
    assert out_dir.is_dir() and not any(out_dir.iterdir()), "extraction directory must exist and be empty"
    zip_hash = sha256(zip_path)
    assert zip_hash == EXPECTED_ZIP_SHA256, f"ZIP hash differs: {zip_hash}"
    result = {"zip_path": str(zip_path), "zip_bytes": zip_path.stat().st_size, "zip_sha256": zip_hash, "members": [], "files": {}}
    with zipfile.ZipFile(zip_path) as z:
        assert z.testzip() is None, "CRC failure"
        names = {i.filename for i in z.infolist() if not i.is_dir()}
        assert names == EXPECTED_MEMBERS, f"unexpected ZIP members: {sorted(names ^ EXPECTED_MEMBERS)}"
        for i in z.infolist():
            p = pathlib.PurePosixPath(i.filename)
            assert not p.is_absolute() and ".." not in p.parts, i.filename
            assert not stat.S_ISLNK(i.external_attr >> 16), "symlink in ZIP"
            result["members"].append({"name": i.filename, "bytes": i.file_size, "compressed": i.compress_size, "crc32": f"{i.CRC:08x}",
                                      "zip_date_time": list(i.date_time)})
            if i.is_dir():
                continue
            dest = out_dir / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(dest, "xb") as dst:
                while block := src.read(1 << 20):
                    dst.write(block)
            assert dest.stat().st_size == i.file_size
            result["files"][str(p.relative_to(RUN))] = {"bytes": i.file_size, "sha256": sha256(dest)}
    root = out_dir / RUN
    # ---- text / JSON files
    config = json.loads((root / "model/config.json").read_text())
    tok_cfg = json.loads((root / "model/tokenizer_config.json").read_text())
    meta = json.loads((root / "shield_meta.json").read_text())
    result["config_json"] = config
    result["tokenizer_config_json"] = tok_cfg
    result["shield_meta_json"] = meta
    result["code_hooks"] = {"auto_map_in_config": "auto_map" in config, "custom_code_keys_in_config": sorted(k for k in config if "code" in k.lower() or "remote" in k.lower()),
                            "tokenizer_class": tok_cfg.get("tokenizer_class")}
    with open(root / "val_metrics.csv", newline="") as f:
        result["val_metrics_csv"] = list(csv.DictReader(f))
    result["train_log_txt"] = (root / "train_log.txt").read_text().splitlines()
    # ---- predictions_val.csv: header and row count only here (analysis is in step 3)
    with open(root / "predictions_val.csv", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        rows = sum(1 for _ in rd)
    result["predictions_val_csv"] = {"header": header, "rows": rows}
    # ---- safetensors header (JSON), no tensor data is read
    with open(root / "model/model.safetensors", "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        header = json.loads(f.read(n))
    st_meta = header.pop("__metadata__", None)
    params = 0
    dtypes = {}
    for name, t in header.items():
        count = 1
        for d in t["shape"]:
            count *= d
        params += count
        dtypes[t["dtype"]] = dtypes.get(t["dtype"], 0) + 1
    result["safetensors"] = {"header_bytes": n, "metadata": st_meta, "tensor_count": len(header), "parameters": params, "dtype_counts": dtypes,
                             "classifier_shapes": {k: v["shape"] for k, v in header.items() if k.startswith("classifier.")},
                             "embedding_shape": header["roberta.embeddings.word_embeddings.weight"]["shape"],
                             "position_embedding_shape": header["roberta.embeddings.position_embeddings.weight"]["shape"],
                             "top_level_prefixes": sorted({k.split(".")[0] for k in header})}
    pathlib.Path(json_out).write_text(json.dumps(result, indent=2, default=str) + "\n")
    print(json.dumps({"zip_sha256": zip_hash, "extracted_to": str(root), "files": result["files"], "code_hooks": result["code_hooks"],
                      "safetensors": result["safetensors"], "predictions_val_csv": result["predictions_val_csv"]}, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:4])
