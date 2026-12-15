"""One-time RoBERTa vs MuRIL evaluation on the internal public TEST split. Rule: reports/roberta_test_prereg.md. Prints aggregates only, never text.

Run once:  .venv/bin/python -B reports/roberta_test_run.py
Dry run:   .venv/bin/python -B reports/roberta_test_run.py --dry-run <dir>   (no TEST row is scored; made-up scores, nothing printed but "ok")
"""
import datetime, hashlib, os, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PREREG, SCRIPT = "reports/roberta_test_prereg.md", "reports/roberta_test_run.py"
REPORT, LEDGER = ROOT / "reports/roberta_test_v1.md", ROOT / "reports/roberta_test_ledger.md"
SCORES = ROOT / "data/tmp_roberta_test/scores.csv"   # git-ignored; text_hash, labels and scores only
VERDICT_FILE, ORIG_FILE = "data/kaggle_upload/relabel_v1/messages.csv", "data/final/messages.csv"
HASHES = {
    "data/final/split_map.csv": "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c",
    VERDICT_FILE: "d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07",
    ORIG_FILE: "1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700",
    "models/finetune/roberta_len128_b64_20261117T121457883495Z/model/model.safetensors": "e3df7bfdc468b7cbed68df1ab5be650c5f7f3af389a497f28aad150fff02bb21",
    "models/finetune/muril_len128_20261021T135255Z/model/model.safetensors": "fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9",
}
EXPECT_CAL = {"RoBERTa": (1.5222, 0.4163, 0.7797), "MuRIL": (1.5066, 0.1032, 0.4365)}   # T, Suspicious, Likely
N_ROWS, N_SCAM, N_SCAM_ORIG = 4995, 1187, 1266


def audit(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise PermissionError("network denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if p.endswith("/data/real") or "/data/real/" in p:
            raise PermissionError("data/real denied")


os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
sys.addaudithook(audit)

import numpy as np                                   # noqa: E402  (after the audit hook)
import pandas as pd                                  # noqa: E402
from sklearn.metrics import roc_auc_score            # noqa: E402
from textprep import model_text                      # noqa: E402
from shield import config                            # noqa: E402
from shield.messages import text_head                # noqa: E402


def sha(path):
    h = hashlib.sha256()
    with open(ROOT / path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def load_rows():
    sm = pd.read_csv(ROOT / "data/final/split_map.csv")
    test = set(sm.loc[sm["split"] == "test", "text_hash"])
    cols = ["text_hash", "text", "label", "language", "source", "channel", "is_synthetic"]
    d = pd.read_csv(ROOT / VERDICT_FILE, usecols=cols, low_memory=False)
    d = d[d["text_hash"].isin(test) & (d["language"] == "english")].reset_index(drop=True)
    o = pd.read_csv(ROOT / ORIG_FILE, usecols=["text_hash", "text", "label"], low_memory=False).set_index("text_hash").loc[d["text_hash"]]
    assert d["text_hash"].is_unique and (o["text"].to_numpy() == d["text"].to_numpy()).all(), "the two label files disagree on rows or text"
    d["label_orig"] = o["label"].to_numpy()
    assert (len(d), int(d["label"].sum()), int(d["label_orig"].sum())) == (N_ROWS, N_SCAM, N_SCAM_ORIG), "row counts differ from the pre-registration"
    return d


def load_heads():
    heads = {"RoBERTa": text_head.RobertaScorer(config.ROBERTA_DIR, "auto"), "MuRIL": text_head.MurilScorer(config.MURIL_DIR, "auto")}
    for name, h in heads.items():
        got = (h.T, *h.thresholds)
        assert all(abs(a - b) < 6e-5 for a, b in zip(got, EXPECT_CAL[name])), f"{name} calibration differs from the pre-registration"
    return heads


def metrics(y, score, cut):
    y, f = np.asarray(y, int), np.asarray(score) >= cut
    tp, fp = int((f & (y == 1)).sum()), int((f & (y == 0)).sum())
    fn, tn = int((~f & (y == 1)).sum()), int((~f & (y == 0)).sum())
    return {"n": len(y), "scam": tp + fn, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "far": fp / (fp + tn) if fp + tn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if tp + fn else None,   # undefined without a scam row
            "auroc": float(roc_auc_score(y, score)) if 0 < y.sum() < len(y) else None}


def fmt(v, pct=False):
    return "n/a" if v is None else f"{100 * v:.2f}%" if pct else f"{v:.4f}"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def overall(d, label, cuts):
    m = {k: metrics(d[label], d[f"score_{k}"], cuts[k]) for k in cuts}
    rows = [[k, fmt(v["f1"]), fmt(v["precision"]), fmt(v["recall"]), fmt(v["far"], True), fmt(v["auroc"]), v["tp"], v["fp"], v["fn"], v["tn"]] for k, v in m.items()]
    return m, table(["head", "F1", "precision", "recall", "false-alarm rate", "AUROC", "TP", "FP", "FN", "TN"], rows)


def grouped(d, key, cuts):
    rows = []
    for g, s in sorted(d.groupby(key), key=lambda t: -len(t[1])):
        r, u = (metrics(s["label"], s[f"score_{k}"], cuts[k]) for k in ("RoBERTa", "MuRIL"))
        rows.append([g, r["n"], r["scam"], fmt(r["f1"]), fmt(u["f1"]), fmt(r["recall"]), fmt(u["recall"]), fmt(r["far"], True), fmt(u["far"], True)])
    return table([key, "rows", "scam", "F1 RoBERTa", "F1 MuRIL", "recall RoBERTa", "recall MuRIL", "false alarms RoBERTa", "false alarms MuRIL"], rows)


def build_report(d, cuts, commit, device):
    main, main_tab = overall(d, "label", cuts)
    r, m = main["RoBERTa"], main["MuRIL"]
    checks = [("(a) RoBERTa F1 >= MuRIL F1", fmt(r["f1"]), f">= {fmt(m['f1'])}", r["f1"] >= m["f1"]),
              ("(b) RoBERTa false-alarm rate <= MuRIL + 1.0 pp", fmt(r["far"], True), f"<= {fmt(m['far'] + 0.01, True)}", r["far"] <= m["far"] + 0.01),
              ("(c) RoBERTa recall >= MuRIL - 2.0 pp", fmt(r["recall"], True), f">= {fmt(m['recall'] - 0.02, True)}", r["recall"] >= m["recall"] - 0.02)]
    verdict = "PASS" if all(c[3] for c in checks) else "FAIL"
    _, orig_tab = overall(d, "label_orig", cuts)
    d = d.assign(channel_group=d["channel"].where(d["channel"].isin(["sms", "email"]), "other"))
    real = d[~d["is_synthetic"].astype(bool)]
    _, real_tab = overall(real, "label", cuts)
    moved = d[d["label"] != d["label_orig"]]
    rounding = {k: int(((d[f"score_{k}"] >= c) != (d[f"score_{k}"].round(3) >= round(c, 3))).sum()) for k, c in cuts.items()}
    lines = [
        "# RoBERTa vs MuRIL on the internal public TEST split (D31 item 1)", "",
        f"**Verdict: {verdict}** (rule in `reports/roberta_test_prereg.md`, committed as `{commit}` before scoring).", "",
        f"Rows: {len(d)} English TEST rows of splits-v2, {int(d['label'].sum())} scam / {int((d['label'] == 0).sum())} genuine (corrected labels, which decide). "
        f"Text head alone, `score(model_text(text))`, device {device}. Suspicious cut-offs: RoBERTa {cuts['RoBERTa']:.4f}, MuRIL {cuts['MuRIL']:.4f}.", "",
        "## Verdict metrics (corrected labels)", "", *main_tab, "",
        "## Checks", "", *table(["check", "RoBERTa", "required", "result"], [[c[0], c[1], c[2], "holds" if c[3] else "does not hold"] for c in checks]), "",
        "## Report-only (none of this is part of the verdict)", "",
        f"### Original labels (`data/final/messages.csv`, {int(d['label_orig'].sum())} scam)", "", *orig_tab, "",
        f"Of the {len(moved)} rows that the corrected package moved from scam to genuine, RoBERTa flags {int((moved['score_RoBERTa'] >= cuts['RoBERTa']).sum())} "
        f"and MuRIL flags {int((moved['score_MuRIL'] >= cuts['MuRIL']).sum())}.", "",
        "### Per source (corrected labels; F1 is n/a where a source has no scam row)", "", *grouped(d, "source", cuts), "",
        "### Per channel (corrected labels)", "", *grouped(d, "channel_group", cuts), "",
        f"### Non-synthetic rows only (corrected labels; {len(real)} rows, {int(real['label'].sum())} scam)", "", *real_tab, "",
        "\"Non-synthetic\" is the `is_synthetic` flag. These are public datasets, not messages collected from real people for this project.", "",
        f"App rounding: comparing at 3 decimals, as the router does, would change the flag on {rounding['RoBERTa']} RoBERTa rows and {rounding['MuRIL']} MuRIL rows.", "",
        "## Caveats", "",
        "- **Leave-one-source-out is not done** (D31 item 2, the `india_fraud_final` fold). Both heads were trained on other rows of these same sources, "
        "so these numbers do not show how either behaves on an unseen source.",
        "- **The fresh real-message gate is not done** (D31 item 3). Public-test results say little about false alarms on real phone SMS.",
        "- The corrected labels are kinder to RoBERTa: it was trained and calibrated on them, the shipped MuRIL on the original ones.",
        "- This is the text head alone, not the app's final verdict (rules, link model and guards are not applied).",
        "- No threshold, calibration, rule or model was changed after seeing these numbers.", ""]
    ledger_row = f"{N_ROWS} English TEST rows ({N_SCAM} scam, corrected labels)"
    return verdict, "\n".join(lines), ledger_row


def main():
    dry = len(sys.argv) == 3 and sys.argv[1] == "--dry-run"
    for path, want in HASHES.items():
        assert sha(path) == want, f"hash mismatch: {path}"
    d = load_rows()
    if not dry:
        assert not any(p.exists() for p in (SCORES, REPORT, LEDGER)), "this test has already been run (scores, report or ledger exists)"
        assert not git("status", "--porcelain", "--", PREREG, SCRIPT), "the pre-registration or this script is not committed"
        commit = git("log", "-1", "--format=%h", "--", PREREG, SCRIPT)
    heads = load_heads()
    cuts = {k: h.thresholds[0] for k, h in heads.items()}
    if dry:
        for h in heads.values():
            h.score(model_text("Your parcel is waiting, pay the fee at example.com today"))
        rng = np.random.default_rng(0)
        for k in heads:
            d[f"score_{k}"] = rng.random(len(d))
        out = pathlib.Path(sys.argv[2])
        d.drop(columns="text").to_csv(out / "dry_scores.csv", index=False)
        (out / "dry_report.md").write_text(build_report(d, cuts, "dry", "dry")[1], encoding="utf-8")
        print("ok")
        return
    device = "/".join(sorted({h.device for h in heads.values()}))
    texts = d["text"].tolist()
    for k, h in heads.items():
        scores = []
        for i, t in enumerate(texts):
            try:
                scores.append(h.score(model_text(t)))
            except Exception as e:   # never let a traceback carry message text
                raise SystemExit(f"{k}: scoring failed at row {i} with {type(e).__name__}") from None
        d[f"score_{k}"] = scores
        print(f"{k}: scored {len(scores)} rows", flush=True)
    SCORES.parent.mkdir(parents=True, exist_ok=True)
    d[["text_hash", "label", "label_orig", "source", "channel", "is_synthetic", "score_RoBERTa", "score_MuRIL"]].to_csv(SCORES, index=False)
    verdict, report, rows = build_report(d, cuts, commit, device)
    REPORT.write_text(report, encoding="utf-8")
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    LEDGER.write_text("# RoBERTa public-test ledger\n\nOne line per run of `reports/roberta_test_run.py` on the splits-v2 TEST split. Never edit a line.\n\n"
                      "| UTC | commit | rows | verdict |\n|---|---|---|---|\n"
                      f"| {now} | {commit} | {rows} | {verdict} |\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
