"""Offline nested SMS v2 comparison. Import and test only with invented fixtures.

Owner's real run (CPU, no downloads):
  HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 \
    .venv/bin/python src/sms_v2_cv.py

This command alone opens the private development inputs. It never evaluates the
internal test split. Public messages.csv is streamed: only split=train is retained.
No model, vectorizer, category vocabulary, threshold or selection is fitted with
outer-test observations. C0 always uses saved full-app verdicts.
"""
from __future__ import annotations

import os
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      HF_HUB_DISABLE_PROGRESS_BARS="1", TOKENIZERS_PARALLELISM="false", TLDEXTRACT_CACHE="")

import argparse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass, replace
import csv
csv.field_size_limit(100_000_000)  # one public email row is about 17 MB
import hashlib
import io
import json
import math
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
import warnings

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from threadpoolctl import threadpool_limits

import review_pool as r
import pool_relabel_delta as delta_module
from pool_relabel_delta import wilson
from review_agreement import compare

ROOT = r.ROOT
OUT = ROOT / "data/collected/phones/experiments/sms_v2_cv_v1"
REPORT = ROOT / "reports/sms_v2_cv_v1.md"
DOCS = tuple(ROOT / "docs/plans" / name for name in (
    "sms_v2_prereg.md", "sms_v2_prereg_amendment_1.md", "sms_v2_prereg_amendment_2.md",
    "sms_v2_rubric_v1.md", "sms_v2_adjudication_v1.md"))
SEEDS = (20261110, 20261111, 20261112)
BOOT_SEED = 20261113
CS = (0.01, 0.1, 1.0, 10.0)
FAMILIES = ("C1", "C2", "C3")
HEADS = ("C0", *FAMILIES, "P", "C4")
FAMILY_ORDER = {"C2": 0, "C3": 1, "C1": 2}
NONE, SUSPICIOUS, LIKELY, CANT, PROMO = range(5)
LEVELS = ("no_warning_signs", "suspicious", "likely_scam", "cant_judge", "promotional")
DISABLED = np.nextafter(1.0, np.inf)
SHIPPED_T = 1.5065782143289785
CACHE_VERSION = 1


class Refusal(Exception):
    """Source-defined diagnostics; dependency write refusals include paths only."""


def require(condition, message="Input validation failed; no private details are displayed."):
    if not condition:
        raise Refusal(message)


def sha(path):
    path = r.checked_path(path)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(*args, root=ROOT):
    return subprocess.run(["git", "-C", str(root), *map(str, args)], capture_output=True, check=False)


def committed_documents(paths=DOCS, root=ROOT):
    """Untracked, staged, unstaged and missing documents all refuse before data IO."""
    fingerprints = {}
    for i, value in enumerate(paths):
        path = r.checked_path(value)
        require(path.is_file(), "A required pre-registration document is missing.")
        relative = path.relative_to(root)
        committed = git("show", f"HEAD:{relative.as_posix()}", root=root)
        require(committed.returncode == 0, "Pre-registration documents must be committed.")
        require(git("diff", "--exit-code", "HEAD", "--", relative, root=root).returncode == 0,
                "Pre-registration documents have uncommitted changes.")
        require(path.read_bytes() == committed.stdout, "Pre-registration documents changed during preflight.")
        fingerprints[f"document_{i}"] = hashlib.sha256(committed.stdout).hexdigest()
    return fingerprints


def ignored_output(path=OUT, root=ROOT, directory=OUT):
    path, directory = r.checked_path(path), r.checked_path(directory)
    require(path == directory or directory in path.parents,
            "Private output must stay in the fixed experiments directory.")
    require(git("check-ignore", "-q", "--", path, root=root).returncode == 0,
            "Private output must be git-ignored.")
    # A tracked descendant is unsafe even if the directory itself is ignored.
    require(not git("ls-files", "--", path, root=root).stdout,
            "Private output must not contain tracked files.")
    return path


@dataclass(frozen=True)
class Inputs:
    pool: Path = r.POOL
    scored: Path = r.SCORED
    labels: Path = r.REVIEW_DIR / "labels_prajval.jsonl"
    adjudicated: Path = r.REVIEW_DIR / "labels_adjudicated.jsonl"
    gambling: Path = r.REVIEW_DIR / "gambling_prajval.jsonl"
    reviewer2: Path = r.REVIEW_DIR / "labels_reviewer2.jsonl"
    reviewer3: Path = r.REVIEW_DIR / "labels_reviewer3.jsonl"
    sample: Path = r.REVIEW_DIR / "sample_second.json"
    shipped: Path = ROOT / "models/finetune/muril_len128_20261021T135255Z"
    run_a: Path = ROOT / "models/finetune/muril_len128_20261106T224613Z"
    baseline: Path = ROOT / "models/text_baseline.joblib"
    public: Path = ROOT / "data/kaggle_upload/relabel_v1/messages.csv"
    public_meta: Path = ROOT / "data/kaggle_upload/relabel_v1/build_meta.json"


@dataclass(frozen=True)
class Preflight:
    inputs: Inputs
    cohort: object
    delta: object
    fingerprints: dict
    base: Path
    kappas: tuple


def quality_gate(cohort, inputs, adjudication_doc):
    first, second, third, overrides = [r.read_log(p) for p in (
        inputs.labels, inputs.reviewer2, inputs.reviewer3, inputs.adjudicated)]
    for log, reviewer in ((first, "prajval"), (second, "reviewer2"),
                          (third, "reviewer3"), (overrides, "adjudicated")):
        r.validate_log(log, cohort, reviewer)
    require(all(g.id in first.members and first.complete(g.id) for g in cohort.groups),
            "Prajval must complete both questions for every group.")
    sample = json.loads(r.read_bytes(inputs.sample))
    ids = sample.get("groups")
    require(sample.get("pool_sha256") == cohort.pool_sha256 and sample.get("scored_sha256") == cohort.scored_sha256
            and sample.get("first_reviewer") == "prajval" and sample.get("seed") == SEEDS[0],
            "Second-review sample does not match the development snapshot.")
    require(isinstance(ids, list) and len(ids) == len(set(ids)) == min(60, len(cohort.groups))
            and all(type(g) is int for g in ids), "Second-review sample is incomplete.")
    require(set(second.members) == set(third.members) == set(ids)
            and all(second.complete(g) and third.complete(g) for g in ids),
            "Both quality comparisons must cover the complete fixed sample.")
    old, retest = compare(first, second), compare(first, third)
    require(retest.kappas["fraud"] is not None and retest.kappas["fraud"] >= .60,
            "Amendment 2 quality gate failed; no training is permitted.")
    disagreements = set().union(*(set(result.disagreements[axis])
                                for result in (old, retest) for axis in ("fraud", "purpose")))
    record = r.read_bytes(adjudication_doc).decode("utf-8")
    recorded = {}
    for match in re.finditer(r"^\|\s*(\d+)\s*\|\s*(fraud|non-fraud|unsure)\s*\|\s*"
                             r"(service|personal|promotion|other)\s*\|\s*([FN][1-6])\s*\|", record, re.M):
        gid = int(match[1])
        require(gid not in recorded, "Adjudication record contains duplicate group ids.")
        recorded[gid] = (match[2], match[3])
    require(disagreements <= set(recorded) and set(recorded) == set(overrides.members),
            "Every disagreement needs a committed adjudication and saved labels.")
    for gid in overrides.members:
        require(overrides.complete(gid) and all(
            (overrides.latest[(gid, row_id)]["fraud"], overrides.latest[(gid, row_id)]["purpose"]) == recorded[gid]
            for row_id in overrides.members[gid]), "Adjudicated labels disagree with the committed record.")
    return old.kappas["fraud"], retest.kappas["fraud"]


def is_model_artifact(name):
    return bool(re.fullmatch(
        r"(?:config|tokenizer|tokenizer_config|special_tokens_map|added_tokens|generation_config)\.json"
        r"|vocab\.txt|tokenizer\.model|sentencepiece\.bpe\.model"
        r"|model(?:-\d+-of-\d+)?\.safetensors|pytorch_model(?:-\d+-of-\d+)?\.bin"
        r"|(?:model\.safetensors|pytorch_model\.bin)\.index\.json", name))


def model_files(directory):
    """Only model/tokenizer artifacts; no val/test predictions or logs are read."""
    directory = r.checked_path(directory)
    require(directory.is_dir(), "A required model directory is missing.")
    files = sorted(p for p in directory.iterdir() if is_model_artifact(p.name) and p.is_file())
    for p in files:
        r.checked_path(p)
    require(any(p.name == "config.json" for p in files) and
            any(p.suffix in {".safetensors", ".bin"} for p in files),
            "Local model configuration and weights are required.")
    return files


def local_base_snapshot():
    """Resolve only an already cached base model. HF snapshots normally use symlinks."""
    from huggingface_hub import snapshot_download
    try:
        location = snapshot_download("google/muril-base-cased", local_files_only=True)
    except Refusal:
        # Preserve the guard's path-only diagnostic instead of calling it a cache miss.
        raise
    except Exception:
        raise Refusal("Base MuRIL weights are not cached locally; no download was attempted.") from None
    raw = r.lexical_path(location)
    # Permit HF's blob links only here; both lexical names and resolved targets
    # are checked against protected paths before opening any bytes.
    files = []
    for p in sorted(raw.iterdir()):
        if not is_model_artifact(p.name):
            continue
        r.lexical_path(p)
        resolved = r.checked_path(p.resolve())
        if resolved.is_file():
            files.append((p.relative_to(raw).as_posix(), resolved))
    require(any(name == "config.json" for name, _ in files) and
            any(name.endswith((".safetensors", ".bin")) for name, _ in files),
            "Base MuRIL weights are not cached locally; no download was attempted.")
    return raw, files


def preflight(inputs=Inputs(), *, docs=DOCS, root=ROOT):
    fingerprints = committed_documents(docs, root)
    ignored_output()
    # Validate all supplied names before touching any input data.
    for value in vars(inputs).values():
        r.checked_path(value)
    for i, key in enumerate(("pool", "scored", "labels", "adjudicated", "gambling", "reviewer2",
                             "reviewer3", "sample", "baseline", "public", "public_meta")):
        fingerprints[f"input_{key}"] = sha(getattr(inputs, key))
    cohort = r.load_cohort(inputs.pool, inputs.scored)
    kappas = quality_gate(cohort, inputs, docs[4])
    delta = delta_module.load_delta(inputs.pool, inputs.scored, inputs.labels, inputs.adjudicated, inputs.gambling)
    for name, directory in (("shipped", inputs.shipped), ("run_a", inputs.run_a)):
        fingerprints[f"{name}_metadata"] = sha(directory / "shield_meta.json")
        for i, p in enumerate(model_files(directory / "model")):
            fingerprints[f"{name}_artifact_{i}"] = sha(p)
    base, files = local_base_snapshot()
    for i, (_, p) in enumerate(files):
        fingerprints[f"base_artifact_{i}"] = sha(p)
    # Fingerprint every local reference that affects the fixed floor, too.
    from shield import config
    for i, p in enumerate((config.URL_MODEL_PATH, config.GAMBLING_DOMAINS_PATH,
                           config.GAMBLING_PLATFORM_HOSTS_PATH, config.GAMBLING_INDIA_PATH,
                           config.BRAND_TLDS_PATH, config.EXACT_BRANDS_PATH, config.BRANDS_INDIA_PATH,
                           config.RESTRICTED_ZONES_PATH, config.ABUSE_TLDS_PATH)):
        fingerprints[f"floor_input_{i}"] = sha(p)
    require(config.URL_ALONE_MAX_LEVEL == 1 and config.URL_FLAG_THRESHOLD == .662
            and config.LANG_CAP and config.INVEST_RULES and config.FOLD_RULES
            and not config.SAFETY_ADVICE_CAP and config.EXACT_BRAND_CHECK,
            "Router settings differ from the saved shipped scoring settings.")
    for i, p in enumerate(sorted(config.LINKLISTS_DIR.rglob("*"))):
        if p.is_file():
            fingerprints[f"link_list_{i}"] = sha(p)
    for i, p in enumerate(sorted((ROOT / "src/shield").rglob("*.py"))):
        fingerprints[f"app_source_{i}"] = sha(p)
    for i, name in enumerate(("sms_v2_cv.py", "review_pool.py", "review_agreement.py", "pool_relabel_delta.py",
                              "textprep.py", "pii.py", "neardup.py", "url_features.py")):
        fingerprints[f"analysis_source_{i}"] = sha(ROOT / "src" / name)
    # Exact snapshot equality is checked before any write.
    require(fingerprints["input_pool"] == cohort.pool_sha256 == delta.fingerprints["pool"]
            and fingerprints["input_scored"] == cohort.scored_sha256 == delta.fingerprints["scored"],
            "Inputs changed during preflight.")
    return Preflight(inputs, cohort, delta, fingerprints, base, kappas)


@contextmanager
def offline():
    """No network, even if a library ignores HF offline flags."""
    keys = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
            "HF_HUB_DISABLE_PROGRESS_BARS": "1", "TOKENIZERS_PARALLELISM": "false",
            "DO_NOT_TRACK": "1", "TLDEXTRACT_CACHE": "", "PYTHONDONTWRITEBYTECODE": "1"}
    previous = {k: os.environ.get(k) for k in keys}
    os.environ.update(keys)
    originals = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)
    def deny(*args, **kwargs):
        raise Refusal("Network access is forbidden in this experiment.")
    socket.socket.connect = socket.socket.connect_ex = deny
    socket.create_connection = socket.getaddrinfo = deny
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = originals
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@dataclass(frozen=True)
class Features:
    """No labels in the prediction interface. Indices are local row positions."""
    indices: np.ndarray
    texts: tuple
    logits: np.ndarray  # shipped, Run A (unscaled differences)
    baseline: np.ndarray
    embeddings: np.ndarray
    rules: tuple
    link: np.ndarray
    sender: tuple

    def take(self, indices):
        ix = np.asarray(indices, dtype=int)
        return Features(self.indices[ix], tuple(self.texts[i] for i in ix), self.logits[ix], self.baseline[ix],
                        self.embeddings[ix], tuple(self.rules[i] for i in ix), self.link[ix],
                        tuple(self.sender[i] for i in ix))


@dataclass(frozen=True)
class Training:
    features: Features
    fraud: np.ndarray
    promotion: np.ndarray


@dataclass(frozen=True)
class Pool:
    features: Features
    rows: tuple
    groups: tuple
    floor: np.ndarray
    capped: np.ndarray
    c0: np.ndarray

    @property
    def row_groups(self):
        return np.array([u.group_id for u in self.rows])

    def training(self, indices):
        # Group fraud has priority over unsure, then non-fraud, exactly as delta.
        by_group = {g.group_id: g for g in self.groups}
        ix = np.array([i for i in indices if by_group[self.rows[i].group_id].stratum != "Unsure"], dtype=int)
        return Training(self.features.take(ix), np.array([by_group[self.rows[i].group_id].fraud == "fraud" for i in ix], int),
                        np.array([self.rows[i].purpose == "promotion" for i in ix], int))


@dataclass(frozen=True)
class Public:
    embeddings: np.ndarray
    fraud: np.ndarray


class MinimumText:
    mask_version = "v2"
    thresholds = (.1, .9)  # to_report's meter requires 0 < lo < hi < 1
    meter_ends = None
    def score(self, text):
        return 0.
    def explain(self, text, k=8):
        return []


def floor_rows(texts, url_model):
    from shield import config
    from shield.core import router, report
    floors, capped, link = [], [], []
    english_only = config.ENGLISH_ONLY
    try:
        # The saved shipped verdicts used D5. check_floor compares against those verdicts.
        config.ENGLISH_ONLY = False
        for text in texts:
            result = router.analyse(text, MinimumText(), url_model, live=False)
            rep = report.to_report(text, result, input="message")
            floors.append(LEVELS.index(rep.level.value))
            # This is apply_language_cap's exact eligibility predicate, before the
            # candidate's text_level/level are known. Rules/link evidence is exempt.
            capped.append(result["lang"] in ("hi", "kn", "hinglish")
                          and (result["url_level"] or 0) < 1
                          and not any(hit["floor"] >= 2 for hit in result["invest_rules"]))
            link.append(max((LEVELS.index(child.level.value) for child in rep.children), default=0))
    finally:
        config.ENGLISH_ONLY = english_only
    require(all(f in (NONE, SUSPICIOUS, LIKELY, CANT) for f in floors), "Unexpected rule/link floor.")
    require(all(l in (NONE, SUSPICIOUS, LIKELY, CANT) for l in link), "Unexpected link verdict.")
    return np.array(floors), np.array(capped), np.array(link)


def check_floor(floor, observations, suspicious_cut):
    eligible = [i for i, row in enumerate(observations)
                if row["text_score"] is None or row["text_score"] < round(suspicious_cut, 3)]
    return sum(int(floor[i]) != LEVELS.index(observations[i]["level"]) for i in eligible), len(eligible)


def load_observations(path, count):
    rows = r.csv_rows(r.read_bytes(path), {"head", "row_id", "text_score", "evidence_ids", "link_levels", "lang_cap", "level", "status"})
    out = {}
    for row in rows:
        if row["head"] != "muril":
            continue
        index = int(row["row_id"])
        require(0 <= index < count and index not in out and row["status"] == "ok")
        score = float(row["text_score"]) if row["text_score"] else None
        require(score is None or math.isfinite(score) and 0 <= score <= 1)
        evidence, links = json.loads(row["evidence_ids"]), json.loads(row["link_levels"])
        require(isinstance(evidence, list) and all(isinstance(e, str) for e in evidence)
                and isinstance(links, list) and set(links) <= set(LEVELS))
        require(row["level"] in LEVELS and row["lang_cap"] in ("True", "False"))
        out[index] = dict(text_score=score, level=row["level"],
                          rules=tuple(sorted(set(e for e in evidence if e.startswith("rule.") and e != "rule.safety_advice"))))
    require(len(out) == count, "Saved shipped verdicts must cover every pool row once.")
    return [out[i] for i in range(count)]


def atomic_bytes(path, payload, private=True):
    path = ignored_output(path) if private else r.checked_path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".sms-v2-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def save_json(name, value):
    atomic_bytes(OUT / name, (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode())


def cached_arrays(name, identity, compute):
    path = ignored_output(OUT / name)
    if path.exists():
        with np.load(path, allow_pickle=False) as cache:
            require(str(cache["identity"].item()) == identity, "Feature cache belongs to different inputs; preserve it and use the original inputs.")
            values = {key: cache[key] for key in cache.files if key != "identity"}
    else:
        values = compute()
        stream = io.BytesIO()
        np.savez_compressed(stream, identity=np.array(identity), **values)
        atomic_bytes(path, stream.getvalue())
    require(all(np.isfinite(value).all() for value in values.values()), "Cached features contain invalid numeric values.")
    return values


def identity(fingerprints):
    return hashlib.sha256(json.dumps(dict(version=CACHE_VERSION, inputs=fingerprints), sort_keys=True).encode()).hexdigest()


def encode_batches(texts, tokenizer, model, *, embeddings=False, batch_size=16):
    import torch
    values = []
    with torch.inference_mode():
        for start in range(0, len(texts), batch_size):
            encoded = tokenizer(list(texts[start:start + batch_size]), truncation=True,
                                max_length=128, padding=True, return_tensors="pt")
            output = model(**encoded)
            if embeddings:
                mask = encoded["attention_mask"].unsqueeze(-1)
                hidden = output.last_hidden_state.float()
                value = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
            else:
                logits = output.logits.float()
                value = logits[:, 1] - logits[:, 0]
            values.append(value.cpu().numpy())
    return np.concatenate(values).astype(np.float32)


def sigmoid(values):
    from scipy.special import expit
    return expit(values)


def load_finetuned(directory):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    meta = json.loads(r.read_bytes(directory / "shield_meta.json"))
    settings = meta.get("settings", {})
    require(settings.get("max_len") == 128 and not settings.get("smoke")
            and settings.get("limit") is None and not meta.get("loso")
            and meta.get("mask_version", "v2") == "v2"
            and meta.get("textprep") == {"url_token": "<URL>", "max_chars": 2000},
            "A fine-tuned bundle does not match the registered input pipeline.")
    tokenizer = AutoTokenizer.from_pretrained(directory / "model", local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(directory / "model", local_files_only=True).float().cpu().eval()
    return tokenizer, model, meta


def public_training(inputs):
    """Project TRAIN only. Never retain, tokenize, score or evaluate val/test rows."""
    meta = json.loads(r.read_bytes(inputs.public_meta))
    require(meta.get("pool_rows") == 0 and meta.get("mask_version") == "v2"
            and meta.get("csv_sha256", {}).get("messages.csv") == sha(inputs.public),
            "Public relabel package metadata does not match its CSV.")
    texts, labels = [], []
    from textprep import model_text
    with r.checked_path(inputs.public).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        require({"split", "text", "label", "label_v2", "source"} <= set(reader.fieldnames or ()),
                "Relabelled public training schema is invalid.")
        for row in reader:
            if row["split"] != "train":
                continue
            require(row["label"] == row["label_v2"] and row["label"] in ("0", "1")
                    and row["source"] != "phones_pool", "Only relabelled public TRAIN rows may be fitted.")
            texts.append(model_text(row["text"], mask_pii=True, mask_version="v2"))
            labels.append(int(row["label"]))
    require(len(texts) >= 200 and set(labels) == {0, 1}, "Public training split needs both classes and at least 200 rows.")
    return texts, np.array(labels, dtype=int)


def public_embeddings(texts, labels, tokenizer, model, key):
    note_path = ignored_output(OUT / "embedding_plan.json")
    if note_path.exists():
        note = json.loads(note_path.read_bytes())
        validate_embedding_note(note)
        require(note.get("identity") == key and note.get("total") == len(texts), "Embedding plan belongs to different inputs.")
    else:
        # Seeded stratified probe; all embedding decisions precede metrics.
        probe, _ = train_test_split(np.arange(len(texts)), train_size=200,
                                    stratify=labels, random_state=SEEDS[0]) if len(texts) > 200 else (np.arange(200), None)
        started = time.monotonic()
        probe_embedding = encode_batches([texts[i] for i in probe], tokenizer, model, embeddings=True)
        elapsed = time.monotonic() - started
        projected = elapsed * len(texts) / len(probe)
        use_all = projected < 3600 or len(texts) <= 20000
        selected = np.arange(len(texts)) if use_all else np.sort(train_test_split(
            np.arange(len(texts)), train_size=20000, stratify=labels, random_state=SEEDS[0])[0])
        note = dict(identity=key, total=len(texts), selected=len(selected), mode="all" if use_all else "stratified_20000",
                    probe_rows=200, probe_seconds=elapsed, projected_seconds=projected, seed=SEEDS[0],
                    selected_sha256=hashlib.sha256(selected.astype("<i8").tobytes()).hexdigest())
        # Retain the probe's selected embeddings, so each selected row is encoded once.
        buffer = io.BytesIO()
        np.savez_compressed(buffer, indices=probe, embeddings=probe_embedding)
        atomic_bytes(OUT / "embedding_probe.npz", buffer.getvalue())
        save_json("embedding_plan.json", note)
    selected = np.arange(len(texts)) if note["mode"] == "all" else np.sort(train_test_split(
        np.arange(len(texts)), train_size=20000, stratify=labels, random_state=SEEDS[0])[0])
    require(hashlib.sha256(selected.astype("<i8").tobytes()).hexdigest() == note["selected_sha256"])
    def compute():
        with np.load(ignored_output(OUT / "embedding_probe.npz"), allow_pickle=False) as probe:
            mapping = {int(i): emb for i, emb in zip(probe["indices"], probe["embeddings"])}
        missing = [int(i) for i in selected if int(i) not in mapping]
        if missing:
            encoded = encode_batches([texts[i] for i in missing], tokenizer, model, embeddings=True)
            mapping.update(zip(missing, encoded))
        return dict(embeddings=np.stack([mapping[int(i)] for i in selected]), fraud=labels[selected])
    values = cached_arrays("public_features.npz", key, compute)
    return Public(values["embeddings"], values["fraud"]), note


def prepare_features(pre):
    import gc
    import joblib
    from textprep import model_text
    from shield.links.lexical import load_url_model
    from transformers import AutoModel, AutoTokenizer
    raw = r.csv_rows(r.read_bytes(pre.inputs.pool), {"id", "text", "sender_kind"})
    # Row order is delta's pool order, not the merged cohort's variant order.
    require(len(raw) == len(pre.delta.rows) and sha(pre.inputs.pool) == pre.fingerprints["input_pool"])
    texts = tuple(row["text"] for row in raw)
    prepared = tuple(model_text(text, mask_pii=True, mask_version="v2") for text in texts)
    observations = load_observations(pre.inputs.scored, len(texts))
    metadata = json.loads(r.read_bytes(pre.inputs.shipped / "shield_meta.json"))
    calibration = metadata.get("calibration", {})
    require(calibration.get("fit_on") == "val" and calibration.get("temperature") == SHIPPED_T,
            "Shipped calibration does not match the registered comparator.")
    # Before scoring or computing any metric, recompute the fixed floor.
    floors, capped, links = floor_rows(texts, load_url_model())
    mismatches, checked = check_floor(floors, observations, calibration["threshold_suspicious"])
    if mismatches:
        raise Refusal(f"Floor consistency failed: {mismatches} mismatches in {checked} checked rows; no metrics computed.")
    key = identity(pre.fingerprints)
    def compute():
        values = {}
        for name, directory, temperature in (("shipped", pre.inputs.shipped, SHIPPED_T), ("run_a", pre.inputs.run_a, 1.)):
            tokenizer, model, meta = load_finetuned(directory)
            logit = encode_batches(prepared, tokenizer, model)
            values[name + "_logit"] = logit
            values[name + "_probability"] = sigmoid(logit / temperature)
            del tokenizer, model
            gc.collect()
        bundle = joblib.load(pre.inputs.baseline)
        require(bundle.get("mask_version", "v2") == "v2" and bundle.get("textprep", {}).get("url_token") == "<URL>")
        values["baseline"] = bundle["model"].predict_proba(bundle["vectorizer"].transform(prepared))[:, 1]
        tokenizer = AutoTokenizer.from_pretrained(pre.base, local_files_only=True)
        model = AutoModel.from_pretrained(pre.base, local_files_only=True).float().cpu().eval()
        values["embeddings"] = encode_batches(prepared, tokenizer, model, embeddings=True)
        return values
    values = cached_arrays("pool_features.npz", key, compute)
    require(all(len(value) == len(texts) for value in values.values()), "Feature cache has incorrect row coverage.")
    tokenizer = AutoTokenizer.from_pretrained(pre.base, local_files_only=True)
    model = AutoModel.from_pretrained(pre.base, local_files_only=True).float().cpu().eval()
    public_text, public_labels = public_training(pre.inputs)
    public, note = public_embeddings(public_text, public_labels, tokenizer, model, key)
    features = Features(np.arange(len(texts)), prepared,
                        np.column_stack((values["shipped_logit"], values["run_a_logit"])),
                        values["baseline"], values["embeddings"], tuple(row["rules"] for row in observations),
                        links, tuple(row["sender_kind"] if row["sender_kind"] in r.SENDERS else "unknown" for row in raw))
    pool = Pool(features, pre.delta.rows, pre.delta.groups, floors, capped,
                np.array([LEVELS.index(row["level"]) for row in observations]))
    return pool, public, note, checked


@dataclass
class FraudFit:
    family: str
    model: object
    rules: tuple
    senders: tuple

    def matrix(self, features):
        if self.family == "C1":
            x = features.logits[:, 1:2]
        elif self.family == "C2":
            indicators = np.array([[float(rule in observed) for rule in self.rules] for observed in features.rules]).reshape(len(features.indices), len(self.rules))
            x = np.column_stack((features.logits, features.baseline, indicators, features.link))
        else:
            x = features.embeddings
        if self.senders:
            sender = np.array([[float(value == category) for category in self.senders] for value in features.sender])
            x = np.column_stack((x, sender))
        return x

    def predict(self, features):
        return self.model.predict_proba(self.matrix(features))[:, 1]


def fit_fraud(family, training, public, c, with_sender=False):
    require(family in FAMILIES and c in CS)
    require(set(training.fraud) == {0, 1}, "A fraud training fold lacks one class; no fallback is permitted.")
    features = training.features
    fitted = FraudFit(family, None,
                      tuple(sorted(rule for rule in set().union(*map(set, features.rules))
                                   if rule.startswith("rule.") and rule != "rule.safety_advice")) if family == "C2" else (),
                      tuple(sorted(set(features.sender))) if with_sender else ())
    x, y, weights = fitted.matrix(features), training.fraud, None
    if family == "C3":
        public_x = public.embeddings
        if with_sender:
            # Public split has no verified phone sender metadata. It gets the
            # all-zero unknown vector; pool sender categories come from train only.
            public_x = np.column_stack((public_x, np.zeros((len(public_x), len(fitted.senders)))))
        n_pool, n_public = len(y), len(public.fraud)
        total = n_pool + n_public
        weights = np.r_[np.full(n_pool, total / (2 * n_pool)), np.full(n_public, total / (2 * n_public))]
        x, y = np.vstack((x, public_x)), np.r_[y, public.fraud]
    fitted.model = LogisticRegression(C=c, class_weight="balanced", max_iter=3000,
                                      solver="lbfgs", random_state=SEEDS[0]).fit(x, y, sample_weight=weights)
    require(int(fitted.model.n_iter_.max()) < 3000, "A fraud model did not converge; no results reported.")
    return fitted


@dataclass
class PromoFit:
    vectorizer: object
    model: object
    constant: float | None = None

    def predict(self, features):
        if self.constant is not None:
            return np.full(len(features.indices), self.constant)
        return self.model.predict_proba(self.vectorizer.transform(features.texts))[:, 1]


def fit_promo(training):
    eligible = np.flatnonzero(training.fraud == 0)
    require(len(eligible) > 0, "The promotional training fold has no non-fraud rows.")
    y = training.promotion[eligible]
    # A single-class fold's MLE is constant; no vocabulary is learned from its test.
    if len(set(y)) == 1:
        return PromoFit(None, None, float(y[0]))
    texts = [training.features.texts[i] for i in eligible]
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    x = vectorizer.fit_transform(texts)
    model = LogisticRegression(C=1., max_iter=3000, solver="lbfgs", random_state=SEEDS[0]).fit(x, y)
    require(int(model.n_iter_.max()) < 3000, "The promotional model did not converge.")
    return PromoFit(vectorizer, model)


def verdicts(score, promo, floor, capped, suspicious, likely, promo_cut):
    score, promo, floor, capped = map(np.asarray, (score, promo, floor, capped))
    require(likely >= suspicious, "Likely threshold cannot be below Suspicious.")
    text = np.where(score >= likely, LIKELY, np.where(score >= suspicious, SUSPICIOUS, NONE))
    text = np.where((text == LIKELY) & capped, SUSPICIOUS, text)
    final = np.maximum(np.minimum(floor, LIKELY), text)
    final = np.where((final == NONE) & (floor == NONE) & (promo >= promo_cut), PROMO, final)
    return np.where(floor == CANT, CANT, final).astype(np.int8)


def group_events(pool, indices, levels):
    by_group = {g.group_id: g for g in pool.groups}
    members = {}
    for i, level in zip(indices, levels):
        members.setdefault(pool.rows[i].group_id, set()).add(int(level))
    return tuple(by_group[g] for g in members), tuple(frozenset(v) for v in members.values())


def group_max(pool, indices, scores, allowed):
    ids = sorted(set(pool.rows[i].group_id for i in indices))
    mapping = {gid: j for j, gid in enumerate(ids)}
    out = np.full(len(ids), -np.inf)
    for i, score, include in zip(indices, scores, allowed):
        if include:
            j = mapping[pool.rows[i].group_id]
            out[j] = max(out[j], score)
    by_group = {g.group_id: g for g in pool.groups}
    return tuple(by_group[g] for g in ids), out


@dataclass(frozen=True)
class Cuts:
    suspicious: float
    likely: float
    promo: float
    recall_feasible: bool
    likely_feasible: bool


def choose_cuts(pool, indices, score, promo):
    """Only pooled inner-validation predictions. Threshold comparisons use >=.

    Full verdict floors, abstention and language cap are included in the fraud
    constraints. DISABLED (>1) is the boundary that turns a text action off.
    """
    indices, score, promo = np.asarray(indices), np.asarray(score), np.asarray(promo)
    floor, capped = pool.floor[indices], pool.capped[indices]
    groups, maximum = group_max(pool, indices, score, floor != CANT)
    _, floor_flags = group_max(pool, indices, np.isin(floor, (SUSPICIOUS, LIKELY)).astype(float), np.ones(len(indices), bool))
    _, floor_likely = group_max(pool, indices, (floor == LIKELY).astype(float), np.ones(len(indices), bool))
    fraud = np.array([g.stratum == "Fraud" for g in groups])
    genuine = np.array([g.stratum == "Genuine" for g in groups])
    require(fraud.any(), "An inner validation pool has zero fraud groups.")
    candidates = np.unique(np.r_[0., score, DISABLED])
    recalls = np.array([np.mean((floor_flags[fraud] > 0) | (maximum[fraud] >= cut)) for cut in candidates])
    feasible = candidates[recalls >= .90]
    recall_feasible = bool(len(feasible))
    suspicious = float(feasible[-1]) if recall_feasible else 0.
    _, maximum_likely = group_max(pool, indices, score, (floor != CANT) & ~capped)
    # With >=, dropping a tied score requires its next representable float.
    # This is the lowest numerical cut-off, rather than the next observed score.
    boundaries = np.nextafter(maximum_likely[genuine & np.isfinite(maximum_likely)], np.inf)
    candidates_likely = np.unique(np.r_[suspicious, boundaries[boundaries >= suspicious], DISABLED])
    feasible_likely = [cut for cut in candidates_likely if genuine.any() and np.mean(
        (floor_likely[genuine] > 0) | (maximum_likely[genuine] >= cut)) <= .01]
    likely_feasible = bool(feasible_likely)
    # Fixed-floor infeasibility is recorded and never called a passing constraint.
    likely = float(feasible_likely[0]) if likely_feasible else float(DISABLED)
    _, promo_max = group_max(pool, indices, promo, np.ones(len(indices), bool))
    nonfraud = np.array([g.fraud == "non-fraud" for g in groups])
    target = np.array([g.purpose == "promotion" for g in groups])[nonfraud]
    promo_candidates = np.unique(np.r_[0., promo, DISABLED])
    f1 = []
    for cut in promo_candidates:
        predicted = promo_max[nonfraud] >= cut
        tp = np.sum(target & predicted)
        denominator = np.sum(target) + np.sum(predicted)
        f1.append(2 * tp / denominator if denominator else 0.)
    promo_cut = float(promo_candidates[np.flatnonzero(np.array(f1) == max(f1))[-1]])
    return Cuts(suspicious, likely, promo_cut, recall_feasible, likely_feasible)


def selection_key(pool, indices, levels, c=1.):
    groups, events = group_events(pool, indices, levels)
    genuine = [event for group, event in zip(groups, events) if group.stratum == "Genuine"]
    fraud = [event for group, event in zip(groups, events) if group.stratum == "Fraud"]
    require(genuine and fraud, "Inner validation needs genuine and fraud groups.")
    recall = np.mean([bool(e & {SUSPICIOUS, LIKELY}) for e in fraud])
    fa = np.mean([bool(e & {SUSPICIOUS, LIKELY}) for e in genuine])
    likely = np.mean([LIKELY in e for e in genuine])
    return (recall < .90, 0. if recall >= .90 else -recall, fa, likely, c)


def split_groups(pool, indices, n_splits, seed):
    indices = np.asarray(indices, dtype=int)
    gids = sorted(set(pool.rows[i].group_id for i in indices))
    by_group = {g.group_id: g for g in pool.groups}
    y = np.array([by_group[gid].stratum == "Fraud" for gid in gids], int)
    require(np.sum(y) >= n_splits, "Insufficient fraud groups for the registered grouped folds.")
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    folds = []
    for train, test in splitter.split(np.zeros((len(gids), 1)), y, np.array(gids)):
        train_groups, test_groups = set(np.array(gids)[train]), set(np.array(gids)[test])
        require(not train_groups & test_groups, "Group leakage in a cross-validation split.")
        require(np.sum(y[test]) > 0, "A validation fold has zero fraud groups; no fallback is permitted.")
        tr = np.array([i for i in indices if pool.rows[i].group_id in train_groups], int)
        te = np.array([i for i in indices if pool.rows[i].group_id in test_groups], int)
        require(set(tr).isdisjoint(te) and len(tr) + len(te) == len(indices))
        folds.append((tr, te))
    require(sorted(np.concatenate([te for _, te in folds])) == sorted(indices))
    return folds


@dataclass(frozen=True)
class Choice:
    family: str
    c: float
    cuts: Cuts
    key: tuple


def tune_family(pool, public, train_indices, inner, promo_oof, family, with_sender=False):
    positions = {int(i): j for j, i in enumerate(train_indices)}
    choices = []
    for c in CS:
        scores = np.full(len(train_indices), np.nan)
        for fit_indices, validation_indices in inner:
            fitted = fit_fraud(family, pool.training(fit_indices), public, c, with_sender)
            values = fitted.predict(pool.features.take(validation_indices))
            scores[[positions[int(i)] for i in validation_indices]] = values
        require(np.isfinite(scores).all(), "Inner predictions lack complete validation coverage.")
        cuts = choose_cuts(pool, train_indices, scores, promo_oof)
        levels = verdicts(scores, promo_oof, pool.floor[train_indices], pool.capped[train_indices],
                          cuts.suspicious, cuts.likely, cuts.promo)
        choices.append(Choice(family, c, cuts, selection_key(pool, train_indices, levels, c)))
    return min(choices, key=lambda choice: choice.key)


def choose_family(choices):
    # Family order applies before regularisation in a cross-family tie.
    return min(choices, key=lambda choice: (*choice.key[:-1], FAMILY_ORDER[choice.family]))


@dataclass(frozen=True)
class CVResult:
    predictions: dict  # seed -> head -> row verdicts, private only
    folds: tuple


def nested_cv(pool, public, seeds=SEEDS, *, outer_splits=5, inner_splits=3):
    result, audit = {}, []
    # Precompute every split before fitting anything: zero-fraud refuses early.
    plans = [(seed, [(tr, te, split_groups(pool, tr, inner_splits, seed))
                     for tr, te in split_groups(pool, np.arange(len(pool.rows)), outer_splits, seed)]) for seed in seeds]
    for seed, folds in plans:
        predictions = {head: np.full(len(pool.rows), -1, np.int8) for head in HEADS}
        predictions["C0"] = pool.c0.copy()
        for fold, (train_indices, test_indices, inner) in enumerate(folds):
            positions = {int(i): j for j, i in enumerate(train_indices)}
            promo_oof = np.full(len(train_indices), np.nan)
            for fit_indices, validation_indices in inner:
                fitted = fit_promo(pool.training(fit_indices))
                promo_oof[[positions[int(i)] for i in validation_indices]] = fitted.predict(pool.features.take(validation_indices))
            require(np.isfinite(promo_oof).all())
            choices = [tune_family(pool, public, train_indices, inner, promo_oof, family) for family in FAMILIES]
            selected = choose_family(choices)
            sender = tune_family(pool, public, train_indices, inner, promo_oof, selected.family, True)
            outer_training = pool.training(train_indices)
            promo_fitted = fit_promo(outer_training)
            test_features = pool.features.take(test_indices)
            promo_test = promo_fitted.predict(test_features)
            for head, choice, with_sender in [(c.family, c, False) for c in choices] + [("C4", sender, True)]:
                fitted = fit_fraud(choice.family, outer_training, public, choice.c, with_sender)
                cuts = choice.cuts
                predictions[head][test_indices] = verdicts(fitted.predict(test_features), promo_test,
                    pool.floor[test_indices], pool.capped[test_indices], cuts.suspicious, cuts.likely, cuts.promo)
            predictions["P"][test_indices] = predictions[selected.family][test_indices]
            def ids(ix):
                return sorted(set(int(pool.rows[i].group_id) for i in ix))
            audit.append(dict(seed=seed, fold=fold, chosen=selected.family, train_groups=ids(train_indices),
                              test_groups=ids(test_indices), overlap=0,
                              inner=[dict(train_groups=ids(tr), test_groups=ids(te), overlap=0) for tr, te in inner],
                              choices={head: dict(family=choice.family, c=choice.c, **vars(choice.cuts))
                                       for head, choice in [(c.family, c) for c in choices] + [("C4", sender)]}))
        require(all(np.all(values >= 0) for values in predictions.values()), "Outer predictions are incomplete.")
        result[seed] = predictions
    return CVResult(result, tuple(audit))


@dataclass(frozen=True)
class Metric:
    numerator: np.ndarray
    denominator: np.ndarray | None  # None means a count, not a rate


def metric_events(units, events):
    """Allowlisted metric names only; numerator events may overlap within a group."""
    genuine = np.array([u.stratum == "Genuine" for u in units])
    fraud = np.array([u.stratum == "Fraud" for u in units])
    gambling = np.array([u.stratum == "Gambling" for u in units])
    flagged = np.array([bool(e & {SUSPICIOUS, LIKELY}) for e in events])
    likely = np.array([LIKELY in e for e in events])
    cant = np.array([CANT in e for e in events])
    promotional = np.array([PROMO in e for e in events])
    no_warning = np.array([NONE in e for e in events])
    promotion = genuine & np.array([u.purpose == "promotion" for u in units])
    output = {"fa": Metric(genuine & flagged, genuine),
              "likely_fa": Metric(genuine & likely, genuine),
              "cant_judge": Metric(genuine & cant, genuine),
              "recall": Metric(fraud & flagged, fraud),
              "gambling_flagged": Metric(gambling & flagged, gambling),
              "promotion_rate": Metric(promotion & promotional, promotion),
              "fraud_promotional": Metric(fraud & promotional, None),
              "fraud_no_warning": Metric(fraud & no_warning, None),
              "fraud_promotional_or_no_warning": Metric(fraud & (promotional | no_warning), None)}
    for purpose in delta_module.PURPOSE:
        mask = genuine & np.array([u.purpose == purpose for u in units])
        output[f"fa_{purpose}"] = Metric(mask & flagged, mask)
        output[f"likely_fa_{purpose}"] = Metric(mask & likely, mask)
        output[f"cant_judge_{purpose}"] = Metric(mask & cant, mask)
    return output


def evaluate_metric(metric, weights=None):
    weights = np.ones(len(metric.numerator)) if weights is None else weights
    numerator = weights @ metric.numerator.astype(float)
    if metric.denominator is None:
        return numerator
    denominator = weights @ metric.denominator.astype(float)
    numerator, denominator = np.asarray(numerator), np.asarray(denominator)
    out = np.full(np.broadcast_shapes(numerator.shape, denominator.shape), np.nan)
    return np.divide(numerator, denominator, out=out, where=denominator > 0)


def observed(pool, result):
    output = {}
    for seed, predictions in result.predictions.items():
        for head in HEADS:
            levels = predictions[head]
            groups, group_levels = group_events(pool, np.arange(len(pool.rows)), levels)
            # Always align groups with pool.groups, including non-contiguous ids.
            group_map = {u.group_id: e for u, e in zip(groups, group_levels)}
            for unit_name, units, events in (
                ("group", pool.groups, tuple(group_map[u.group_id] for u in pool.groups)),
                ("row", pool.rows, tuple(frozenset({int(level)}) for level in levels))):
                output[(seed, head, unit_name)] = metric_events(units, events)
    return output


def finite_interval(values):
    values = np.asarray(values)
    valid = values[np.isfinite(values)]
    return (tuple(float(v) for v in np.quantile(valid, [.025, .975])), len(valid)) if len(valid) else (None, 0)


def seed_mean(values):
    """Do not silently drop a seed when a bootstrap denominator is empty."""
    return np.mean(np.stack(values), axis=0)


@dataclass(frozen=True)
class Summary:
    metrics: dict
    points: dict
    averaged: dict
    intervals: dict
    differences: dict
    wilson: dict
    draws: int


def summarize(pool, result, draws=2000, bootstrap_seed=BOOT_SEED):
    metrics = observed(pool, result)
    seeds = tuple(result.predictions)
    points = {key: {name: float(evaluate_metric(event)) for name, event in values.items()}
              for key, values in metrics.items()}
    averaged, intervals, differences, wilsons = {}, {}, {}, {}
    rng = np.random.default_rng(bootstrap_seed)
    n_groups = len(pool.groups)
    sampled = rng.integers(0, n_groups, size=(draws, n_groups))
    group_weights = np.stack([np.bincount(sample, minlength=n_groups) for sample in sampled]).astype(float)
    positions = {g.group_id: i for i, g in enumerate(pool.groups)}
    row_weights = group_weights[:, [positions[u.group_id] for u in pool.rows]]
    for unit_name, weights in (("group", group_weights), ("row", row_weights)):
        bootstrapped = {}
        for head in HEADS:
            names = metrics[(seeds[0], head, unit_name)]
            for name in names:
                averaged[(head, unit_name, name)] = float(seed_mean([points[(seed, head, unit_name)][name] for seed in seeds]))
                values = seed_mean([evaluate_metric(metrics[(seed, head, unit_name)][name], weights) for seed in seeds])
                bootstrapped[(head, name)] = values
                intervals[(head, unit_name, name)] = finite_interval(values)
        for head in HEADS[1:]:
            for name in metrics[(seeds[0], head, unit_name)]:
                differences[(head, unit_name, name)] = finite_interval(bootstrapped[(head, name)] - bootstrapped[("C0", name)])
    for unit_name in ("group", "row"):
        for head in HEADS:
            for seed in seeds:
                event = metrics[(seed, head, unit_name)]["recall"]
                wilsons[(seed, head, unit_name)] = wilson(int(event.numerator.sum()), int(event.denominator.sum()))
            event = metrics[(seeds[0], head, unit_name)]["recall"]
            n = int(event.denominator.sum())
            # Effective sample size remains n unique groups (or rows), not 3*n.
            wilsons[("mean", head, unit_name)] = wilson(averaged[(head, unit_name, "recall")] * n, n)
    return Summary(metrics, points, averaged, intervals, differences, wilsons, draws)


def gates(fa_upper, likely_fa, recall, recall_lower, cant_judge, paired_interval):
    def finite(value):
        return value is not None and math.isfinite(value)
    recall_point = finite(recall) and recall >= .90
    recall_bound = finite(recall_lower) and recall_lower >= .70
    a = {"FA upper bound <= 0.05": finite(fa_upper) and fa_upper <= .05,
         "Likely-FA point <= 0.01": finite(likely_fa) and likely_fa <= .01,
         "Recall point >= 0.90": recall_point,
         "Recall Wilson lower >= 0.70": recall_bound,
         "Can\u0027t judge <= 0.10": finite(cant_judge) and cant_judge <= .10}
    b = {"Paired FA interval entirely below 0": paired_interval is not None
         and all(finite(v) for v in paired_interval) and paired_interval[1] < 0,
         "Recall point >= 0.90": recall_point, "Recall Wilson lower >= 0.70": recall_bound}
    passed_a, passed_b = all(a.values()), all(b.values())
    return a, b, "Gate A pass" if passed_a else "Gate B pass" if passed_b else "neither"


def report_gates(summary):
    interval = summary.intervals[("P", "group", "fa")][0]
    recall_interval = summary.wilson[("mean", "P", "group")]
    return gates(None if interval is None else interval[1], summary.averaged[("P", "group", "likely_fa")],
                 summary.averaged[("P", "group", "recall")], None if recall_interval is None else recall_interval[0],
                 summary.averaged[("P", "group", "cant_judge")], summary.differences[("P", "group", "fa")][0])


def verify_c0(pool, expected=(350, 557, 15, 16)):
    groups, events = group_events(pool, np.arange(len(pool.rows)), pool.c0)
    metrics = metric_events(groups, events)
    counts = (int(metrics["fa"].numerator.sum()), int(metrics["fa"].denominator.sum()),
              int(metrics["recall"].numerator.sum()), int(metrics["recall"].denominator.sum()))
    # The saved delta's outcomes and strata are the independent comparison.
    for name, units, values in (("group", pool.groups, events),):
        by_id = {g.group_id: e for g, e in zip(groups, values)}
        require(all(by_id[u.group_id] == frozenset(LEVELS.index(l) for l in u.levels["muril"]) for u in units),
                "C0 does not reproduce the label-delta saved verdicts.")
    require(counts == expected, "C0 does not reproduce 350/557 genuine FA and 15/16 fraud recall; no candidate metrics reported.")
    return counts


def number(value):
    return f"{value:.6f}" if value is not None and math.isfinite(value) else "NA"


def interval_text(value):
    return "NA" if value is None else f"[{number(value[0])}, {number(value[1])}]"


def fingerprint_lines(fingerprints):
    require(all(re.fullmatch(r"[a-z0-9_]+", k) and re.fullmatch(r"[a-f0-9]{64}", v) for k, v in fingerprints.items()),
            "Report fingerprints have an invalid schema.")
    return [f"- {key}: {value}" for key, value in sorted(fingerprints.items())]


def validate_embedding_note(note):
    require(note.get("mode") in ("all", "stratified_20000")
            and all(type(note.get(k)) is int for k in ("total", "selected", "seed", "probe_rows"))
            and note["total"] >= 200 and 200 <= note["selected"] <= note["total"]
            and note["seed"] == SEEDS[0] and note["probe_rows"] == 200
            and (note["selected"] == note["total"] if note["mode"] == "all" else note["selected"] == 20000)
            and all(type(note.get(k)) in (int, float) and math.isfinite(note[k]) and note[k] >= 0
                    for k in ("probe_seconds", "projected_seconds"))
            and isinstance(note.get("selected_sha256"), str) and re.fullmatch(r"[a-f0-9]{64}", note["selected_sha256"]),
            "Embedding plan has an invalid metrics-only schema.")


def render_pending_report(pre, note):
    validate_embedding_note(note)
    return "\n".join(["# SMS v2 nested grouped CV v1", "", "SHA-256 fingerprints:", "",
                       *fingerprint_lines(pre.fingerprints), "", "Run incomplete; no metrics or gate decision.", "",
                       "Embedding plan fixed before metrics:",
                       f"Mode={note['mode']}; total={note['total']}; selected={note['selected']}; seed={note['seed']}.",
                       f"Probe rows=200; probe seconds={number(note['probe_seconds'])}; projected seconds={number(note['projected_seconds'])}.",
                       f"Selected TRAIN positions SHA-256: {note['selected_sha256']}.", ""])


def render_report(pre, pool, result, summary, note, floor_checked):
    validate_embedding_note(note)
    comparator = summary.metrics[(next(iter(result.predictions)), "C0", "group")]
    fa, recall = comparator["fa"], comparator["recall"]
    lines = ["# SMS v2 nested grouped CV v1", "", "SHA-256 fingerprints:", "", *fingerprint_lines(pre.fingerprints), "",
             "Document keys 0–4: original pre-registration, amendment 1, amendment 2, rubric, adjudication.",
             "Model artifact keys index sorted local model files; no validation or test prediction files were loaded.",
             "Public input fingerprint covers the packaged CSV bytes; modelling projects TRAIN rows only.", "",
             f"Fraud-axis quality comparisons: first={number(pre.kappas[0])}; re-test={number(pre.kappas[1])}; minimum=0.600000.",
             "Latest Prajval labels, adjudicated per-row overrides and explicit gambling tags use pool_relabel_delta semantics.",
             "Group fraud priority: fraud, unsure, non-fraud; mixed purposes count as other.",
             "Fraud fitting propagates the resolved group fraud label to variants; unsure groups are excluded from all fitting.",
             "C3 uses sklearn balanced class weights and source sample weights of equal total mass for pool and public TRAIN.",
             "C1 uses balanced logistic regression on Run A logit; C4 adds training-only sender categories to the selected family.",
             "The shared promo head uses char_wb 3–5 TF-IDF and logistic regression, C=1; a one-class training fold uses its constant target.",
             "Inner thresholds use complete verdicts; promo F1 uses non-fraud group purposes and any-variant promo-head predictions.",
             "Promo F1 ties use the highest threshold; C ties use the smallest C. Family ties use C2, C3, C1.",
             "A fixed-floor Likely-FA constraint that cannot be met disables text-only Likely and is explicitly marked infeasible below.", "",
             "## Embedding plan (fixed before metrics)", "",
             f"Mode: {note['mode']}; total public TRAIN rows={note['total']}; selected={note['selected']}; seed={note['seed']}.",
             f"200-row probe seconds={number(note['probe_seconds'])}; projected full seconds={number(note['projected_seconds'])}.",
             f"Selected TRAIN positions SHA-256: {note['selected_sha256']}.",
             "Base MuRIL, attention-mask mean pooling; float32 CPU eval; max length 128; local files only.", "",
             "## Integrity and counts", "",
             f"Floor consistency: mismatches=0; checked rows={floor_checked}; all rows were analysed with minimum-score text stub and live=False.",
             f"C0 saved verdicts independently match the label-delta events: genuine FA {int(fa.numerator.sum())}/{int(fa.denominator.sum())}; "
             f"fraud recall {int(recall.numerator.sum())}/{int(recall.denominator.sum())}.",
             "Five outer and three inner StratifiedGroupKFold splits per seed, stratified on resolved group fraud.",
             "All train/test group intersections are empty; every outer and inner validation fold contains fraud.",
             "Only training slices enter fit functions. C, cut-offs and family choice use pooled inner-validation predictions only.",
             "Group events mean any variant; flagged, Likely, abstention and Promotional events can overlap across variants.",
             "Group and row strata use their respective label-delta definitions; row results are descriptive.", "",
             "| Unit | Fraud | Gambling | Unsure | Genuine | Total |", "|---|---:|---:|---:|---:|---:|"]
    for unit_name, units in (("group", pool.groups), ("row", pool.rows)):
        counts = [sum(u.stratum == value for u in units) for value in delta_module.STRATA]
        lines.append(f"| {unit_name} | " + " | ".join(map(str, counts)) + f" | {len(units)} |")
    lines.extend(["", "## Fold choices and constraints", "",
                  "| Seed | Outer fold | P family | Train groups | Test groups | Outer overlap | Inner overlaps |",
                  "|---:|---:|---|---:|---:|---:|---|"])
    for fold in result.folds:
        require(fold["chosen"] in FAMILIES and fold["overlap"] == 0 and all(f["overlap"] == 0 for f in fold["inner"]))
        lines.append(f"| {fold['seed']} | {fold['fold']} | {fold['chosen']} | {len(fold['train_groups'])} | "
                     f"{len(fold['test_groups'])} | 0 | 0, 0, 0 |")
    lines.extend(["", "| Seed | Fold | Head | C | Suspicious cut | Likely cut | Promo cut | Recall feasible | Likely-FA feasible |",
                  "|---:|---:|---|---:|---:|---:|---:|---|---|"])
    for fold in result.folds:
        for head in (*FAMILIES, "C4"):
            choice = fold["choices"][head]
            lines.append(f"| {fold['seed']} | {fold['fold']} | {head} | {choice['c']} | "
                         f"{choice['suspicious']:.17g} | {choice['likely']:.17g} | {choice['promo']:.17g} | "
                         f"{choice['recall_feasible']} | {choice['likely_feasible']} |")
    lines.extend(["", "A cut above 1 disables that text/head action. Thresholds are compared without display rounding.",
                  "Infeasible recall configurations rank after feasible ones; if all fail, highest recall precedes FA.",
                  "Detailed split membership contains local integer group ids only in the ignored fold audit.", "",
                  "## Per-seed metrics", "",
                  "Rates are proportions. Count metrics have denominator 1. No unsure or gambling unit enters FA/recall.", "",
                  "| Unit | Seed | Head | Metric | Numerator | Denominator | Point | Wilson 95% (recall) |",
                  "|---|---:|---|---|---:|---:|---:|---|"])
    for unit_name in ("group", "row"):
        for seed in result.predictions:
            for head in HEADS:
                key = (seed, head, unit_name)
                for name, metric in summary.metrics[key].items():
                    bound = interval_text(summary.wilson[key]) if name == "recall" else ""
                    denominator = int(metric.denominator.sum()) if metric.denominator is not None else 1
                    lines.append(f"| {unit_name} | {seed} | {head} | {name} | {int(metric.numerator.sum())} | "
                                 f"{denominator} | {number(summary.points[key][name])} | {bound} |")
    lines.extend(["", "## Seed-averaged metrics and paired whole-group bootstrap", "",
                  f"Percentile 95% intervals; {summary.draws} whole-group draws, seed {BOOT_SEED}; every head and seed shares each draw.",
                  "Metrics are averaged over seeds inside each draw. Row intervals resample complete groups with all variants.",
                  "Zero-denominator draws are undefined for that metric; the valid draw count is shown. No draw is replaced.",
                  "Seed-averaged Wilson uses mean successes and the original unique-unit denominator, never three times that denominator.", "",
                  "| Unit | Head | Metric | Mean numerator | Denominator | Mean point | Bootstrap 95% | Valid draws | Wilson 95% (recall) |",
                  "|---|---|---|---:|---:|---:|---|---:|---|"])
    for unit_name in ("group", "row"):
        for head in HEADS:
            first = summary.metrics[(next(iter(result.predictions)), head, unit_name)]
            for name, metric in first.items():
                key = (head, unit_name, name)
                mean_n = np.mean([summary.metrics[(seed, head, unit_name)][name].numerator.sum() for seed in result.predictions])
                denominator = int(metric.denominator.sum()) if metric.denominator is not None else 1
                bound = interval_text(summary.wilson[("mean", head, unit_name)]) if name == "recall" else ""
                interval, valid = summary.intervals[key]
                lines.append(f"| {unit_name} | {head} | {name} | {number(mean_n)} | {denominator} | "
                             f"{number(summary.averaged[key])} | {interval_text(interval)} | {valid} | {bound} |")
    lines.extend(["", "## Paired differences against C0", "",
                  "Differences are candidate minus C0; FA differences are absolute proportion differences.", "",
                  "| Unit | Comparison | Metric | Mean difference | Paired 95% | Valid draws |",
                  "|---|---|---|---:|---|---:|"])
    for unit_name in ("group", "row"):
        for head in HEADS[1:]:
            for name in summary.metrics[(next(iter(result.predictions)), head, unit_name)]:
                key = (head, unit_name, name)
                interval, valid = summary.differences[key]
                difference = summary.averaged[key] - summary.averaged[("C0", unit_name, name)]
                lines.append(f"| {unit_name} | {head} - C0 | {name} | {number(difference)} | {interval_text(interval)} | {valid} |")
    a, b, decision = report_gates(summary)
    lines.extend(["", "## Pre-registered gates for P", "", "| Gate | Condition | Result |", "|---|---|---|"])
    for gate, conditions in (("A", a), ("B", b)):
        lines.extend(f"| {gate} | {name} | {'PASS' if passed else 'FAIL'} |" for name, passed in conditions.items())
        lines.append(f"| {gate} | Overall | {'PASS' if all(conditions.values()) else 'FAIL'} |")
    lines.extend(["", f"Decision: {decision}", "", "The human decides release.", "", "## What failed", ""])
    failed = [f"Gate {gate}: {name}" for gate, conditions in (("A", a), ("B", b)) for name, passed in conditions.items() if not passed]
    infeasible = sum(not c["likely_feasible"] for fold in result.folds for c in fold["choices"].values())
    if infeasible:
        failed.append(f"Fixed-floor inner Likely-FA constraint infeasible in {infeasible} fitted configurations.")
    failed.extend(f"Inner recall constraint infeasible: seed {fold['seed']}, fold {fold['fold']}, {head}."
                  for fold in result.folds for head, c in fold["choices"].items() if not c["recall_feasible"])
    lines.extend(f"- {item}" for item in failed or ["None."])
    return "\n".join(lines) + "\n"


def install_access_guard():
    """Process-only guard: protected names before access; writes restricted to outputs.

    Trusted third-party native code is not OS-sandboxed by a Python audit hook.
    The command also blocks network sockets and suppresses native stdout/stderr.
    """
    out, report = OUT.absolute(), REPORT.absolute()
    def audit(event, args):
        if event == "open" or event in ("os.listdir", "os.scandir"):
            value = args[0]
            if isinstance(value, (str, bytes, os.PathLike)):
                path = r.lexical_path(os.fsdecode(value))
                require(path.name not in {"eval_real.py", "realguard.py"}, "Protected evaluation code is refused.")
                if event == "open":
                    mode, flags = args[1:3]
                    writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                        isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)))
                    if writing and path != Path(os.devnull):
                        require(out in path.parents or path == report or
                                path.parent == report.parent and path.name.startswith(".sms-v2-"),
                                f"A dependency attempted to write outside the experiment outputs: {path}")
    sys.addaudithook(audit)
    # filelock probes filesystem support during transformers imports, and Torch
    # creates an Inductor cache there too. Keep both inside the existing boundary,
    # before importing either dependency; HF's existing model cache stays readable.
    scratch = r.checked_path(out / ".dependency-tmp")
    inductor = r.checked_path(scratch / "torchinductor")
    for directory in (scratch, inductor):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory.chmod(0o700)
    os.environ.update(TMPDIR=str(scratch), TORCHINDUCTOR_CACHE_DIR=str(inductor))
    # tempfile may already have memoized the system directory during earlier imports.
    tempfile.tempdir = str(scratch)


@contextmanager
def silent_dependencies():
    """Suppress Python and native dependency output, including private exceptions."""
    saved = [os.dup(1), os.dup(2)]
    with open(os.devnull, "w") as sink:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(sink.fileno(), 1)
            os.dup2(sink.fileno(), 2)
            with redirect_stdout(sink), redirect_stderr(sink), warnings.catch_warnings():
                warnings.simplefilter("ignore")
                yield
        finally:
            for fd, source in zip((1, 2), saved):
                os.dup2(source, fd)
                os.close(source)


def execute():
    pre = preflight()
    import torch
    torch.set_num_threads(1)
    pool, public, note, floor_checked = prepare_features(pre)
    # Every input is re-fingerprinted before fitting; a stale cache never wins.
    require(preflight().fingerprints == pre.fingerprints, "Inputs changed during feature preparation.")
    atomic_bytes(REPORT, render_pending_report(pre, note).encode("utf-8"), private=False)
    verify_c0(pool)
    result = nested_cv(pool, public)
    save_json("fold_audit.json", list(result.folds))
    cache = io.BytesIO()
    np.savez_compressed(cache, **{f"s{seed}_{head}": values for seed, heads in result.predictions.items() for head, values in heads.items()})
    atomic_bytes(OUT / "outer_verdicts.npz", cache.getvalue())
    summary = summarize(pool, result)
    require(preflight().fingerprints == pre.fingerprints, "Inputs changed during cross-validation; report refused.")
    report = render_report(pre, pool, result, summary, note, floor_checked)
    atomic_bytes(REPORT, report.encode("utf-8"), private=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args(argv)
    sys.dont_write_bytecode = True
    try:
        install_access_guard()
        with offline(), silent_dependencies(), threadpool_limits(limits=1):
            execute()
        print("SMS v2 CV complete: reports/sms_v2_cv_v1.md. Metrics only; release remains a human decision.")
        return 0
    except Refusal as error:
        print(str(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("SMS v2 CV interrupted; completed private feature caches are preserved.", file=sys.stderr)
        return 130
    except BaseException:
        print("SMS v2 CV stopped on an invalid or unavailable local input. No private details are displayed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
