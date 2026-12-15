"""Invented-data checks only; no project data/model files are opened."""
import csv
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_relabel_dataset as build
import relabel_retrain_experiment as experiment


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def invented(tmp_path):
    rows, audit = [], []
    for i in range(1526):
        text = f'Invented notice {i}, "quoted"\nUnicode: café ಕನ್ನಡ'
        rows.append(dict(text=text, text_hash=hashlib.sha256(text.encode()).hexdigest(),
                         split="train" if i % 2 else "val", source="uci_sms_spam",
                         category="other", label="1" if i < 1524 else "0"))
        if i < 1524:
            audit.append(dict(row_index=str(i),source=rows[-1]["source"],split=rows[-1]["split"],
                              new_label="fraud" if i < 545 else "promo" if i < 1413 else "genuine",reason="invented"))
    paths = [tmp_path / n for n in ("messages.csv", "split_map.csv", "relabel.csv", "copy.csv")]
    write_csv(paths[0],list(rows[0]),rows)
    write_csv(paths[1],["text_hash","split"],[{k:r[k] for k in ("text_hash","split")} for r in rows])
    write_csv(paths[2],list(audit[0]),audit)
    return paths, rows, audit


def test_copy_and_tamper_detection(invented, monkeypatch):
    paths, rows, audit = invented
    monkeypatch.setattr(build,"OUTPUT",paths[3])
    # build's production defaults are intentionally fixed; use prepare/verify on
    # invented input and exercise exclusive creation without touching production.
    fields, original, targets, fingerprints, _ = build.prepare(*paths[:3])
    output = [dict(r,label_orig=r["label"],label_v2=t) for r,t in zip(original,targets)]
    write_csv(paths[3],fields+["label_orig","label_v2"],output)
    result = build.verify(paths[3],*paths[:3])
    assert result["rows"]==1526 and result["changed"]==979 and result["retained_fraud"]==545
    assert result["fingerprints"]==fingerprints and result["original_fields_byte_identical"]
    with pytest.raises(FileExistsError):
        paths[3].open("x")
    output[0]["text"] += " altered"
    write_csv(paths[3],fields+["label_orig","label_v2"],output)
    with pytest.raises(AssertionError):
        build.verify(paths[3],*paths[:3])


@pytest.mark.parametrize("damage",["duplicate_index","wrong_source","wrong_split","wrong_old_label"])
def test_bad_alignment_rejected(invented,damage):
    paths,rows,audit=invented
    if damage=="duplicate_index":
        audit[1]["row_index"]=audit[0]["row_index"]
    elif damage=="wrong_source":
        audit[0]["source"]="different"
    elif damage=="wrong_split":
        audit[0]["split"]="test"
    else:
        rows[0]["label"]="0"
        write_csv(paths[0],list(rows[0]),rows)
    write_csv(paths[2],list(audit[0]),audit)
    with pytest.raises(AssertionError):
        build.prepare(*paths[:3])


def test_paired_bootstrap_and_ties():
    experiment.b.libraries()
    experiment.np=experiment.b.np
    np=experiment.np
    y=np.array([0,0,1,1])
    groups=np.array([0,0,1,2])
    scores={h:np.tile([.1,.6,.7,.9],(3,1)) for h in experiment.HEADS}
    plan=dict(bootstrap_seed=11,replicates=50,implemented_thresholds=[.4,.7])
    result=experiment.stats(y,groups,scores,plan)
    for h in ("V4","V5"):
        for estimate in result["differences"][h].values():
            assert estimate["value"]==0 and estimate["ci"]==[0,0]
            assert 0 < estimate["valid"] <= 50
    m=experiment.b.metric(np.array([0,1]),np.array([.5,.5]),[.4,.7])
    assert m["FPR90"]==.9 and m["AUROC"]==.5
    # Single-class samples remain undefined rather than fabricating a metric.
    m=experiment.b.metric(np.array([0,0]),np.array([.1,.2]),[.4,.7])
    assert m["recall"] is None and m["FPR90"] is None


def test_pattern_never_copies_private_spans():
    text="PRIVATEPERSON 9876543210 https://example.invalid/private <PHONE>"
    pattern=experiment.pattern(dict(text=text))
    assert pattern=="length=<80; link=true; digits=true; masked_fields=true"
    assert all(token not in pattern for token in ("PRIVATEPERSON","9876543210","example.invalid","private"))


@pytest.mark.parametrize("cached_score, reaches_fit",[(.2,True),(.9,False)])
def test_run_accepts_missing_cache_but_rejects_scored_mismatch(monkeypatch,cached_score,reaches_fit):
    """Reach the real run's first fit using invented scores; never fit a model."""
    experiment.b.libraries()
    experiment.np=experiment.b.np
    np=experiment.np
    plan=dict(prereg_sha256="invented",mask_version="v2")
    cohort=dict(public_y=[1], public_ids=[0], val_ids=[1], val_text=["invented val"],
                public_text=["invented public"])
    monkeypatch.setattr(experiment.b,"read",lambda n:{"plan.json":plan,"cohorts.json":cohort,"folds.json":{}}[n])
    monkeypatch.setattr(experiment,"frozen",lambda p:None)
    monkeypatch.setattr(experiment.b,"sha",lambda p:"invented")
    monkeypatch.setattr(experiment.b,"dump",lambda *args:None)
    monkeypatch.setattr(experiment.b,"load_data",lambda:([{"text":"a"},{"text":"b"}],
                          np.array([0,1]),None,{"baseline":np.array([np.nan,cached_score])}))
    monkeypatch.setattr(experiment.b,"preprocess",lambda texts,mask:list(texts))
    monkeypatch.setattr(experiment,"read_csv",lambda p:([],[{"label_v2":"1"},{"label_v2":"0"}]))
    class Vectorizer:
        def transform(self,texts):
            return texts
    class Classifier:
        def predict_proba(self,texts):
            assert len(texts)==3
            return np.array([[.9,.1],[.8,.2],[.7,.3]])
    import joblib
    monkeypatch.setattr(joblib,"load",lambda p:{"vectorizer":Vectorizer(),"model":Classifier()})
    class ReachedFirstFit(Exception):
        pass
    def no_training(*args):
        raise ReachedFirstFit()
    monkeypatch.setattr(experiment.b,"fit_one",no_training)
    with pytest.raises(ReachedFirstFit if reaches_fit else AssertionError):
        experiment.run()
