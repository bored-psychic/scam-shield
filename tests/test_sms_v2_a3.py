"""Invented fixtures only. No production entry point runs against private paths."""
from collections import Counter
from dataclasses import replace
import os
from pathlib import Path
import socket
import subprocess
import sys

import numpy as np
import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sms_v2_a3 as a
import sms_v2_cv as cv
from pool_relabel_delta import Unit


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "ROOT", tmp_path)
    monkeypatch.setattr(a, "OUT", tmp_path / "experiment")
    monkeypatch.setattr(a, "REPORT", tmp_path / "reports/a3.md")
    monkeypatch.setattr(a, "REFERENCE", tmp_path / "reports/reference.md")
    monkeypatch.setattr(cv, "OUT", tmp_path / "slice2")
    def deny(*args, **kwargs):
        pytest.fail("network attempt")
    for func in ("getaddrinfo", "create_connection"):
        monkeypatch.setattr(socket, func, deny)
    monkeypatch.setattr(socket.socket, "connect", deny)


@pytest.fixture
def pool(tmp_path):
    rows, groups, texts, rules = [], [], [], []
    for i in range(75):
        stratum = "Unsure" if i == 74 else "Gambling" if i == 73 else "Fraud" if i % 3 == 0 else "Genuine"
        fraud = {"Fraud": "fraud", "Unsure": "unsure"}.get(stratum, "non-fraud")
        g = Unit(2*i, 0, fraud, cv.delta_module.PURPOSE[i % 4], stratum, {})
        groups.append(g)
        for j in range(1 + (i % 7 == 0)):
            rows.append(g)
            texts.append(f"Invented-private-token-{i}-{j} " + ("quiet service" if i % 4 else "apply now"))
            rules.append(("rule.fixture",) if i % 3 else ())
    rng = np.random.default_rng(17)
    n = len(rows)
    x = cv.Features(np.arange(n), tuple(texts), rng.normal(size=(n,2)), rng.uniform(size=n),
                    np.empty((n,0)), tuple(rules), rng.integers(0,3,n), ("fictional-sender",)*n)
    return cv.Pool(x, tuple(rows), tuple(groups), rng.choice([cv.NONE,cv.SUSPICIOUS,cv.LIKELY,cv.CANT], n),
                   np.arange(n)%9 == 0, np.zeros(n,int))


def fake_reference():
    metrics = {}
    for s, values in a.EXPECTED.items():
        metrics[s] = {m: cv.Metric(np.arange(n) < value, np.ones(n,bool))
                      for m, n, value in zip(a.COUNTS, a.DENOM, values)}
    return a.Arm(metrics, {}, [])


@pytest.mark.parametrize("seed", cv.SEEDS)
@pytest.mark.parametrize("metric", a.COUNTS)
def test_each_frozen_count_stops_before_other_arms(seed, metric, monkeypatch, pool):
    ref = fake_reference()
    ref.metrics[seed][metric].numerator[0] = False
    calls = []
    monkeypatch.setattr(a, "plans", lambda p: {})
    def only_r(pool, plan, columns=None):
        assert not calls and columns is None
        calls.append("R")
        return ref
    monkeypatch.setattr(a, "run_arm", only_r)
    monkeypatch.setattr(a, "detect", lambda _: pytest.fail("detector ran before reproduction"))
    with pytest.raises(cv.Refusal, match="reproduction"):
        a.comparison(pool, pool.features.texts, (), {"fixture": "abc"}, {})
    text = a.REPORT.read_text()
    assert calls == ["R"] and text.count("## ") == 2
    assert "## Fingerprints" in text and "## Reproduction" in text
    assert str(seed) in text and metric in text and "C5" not in text and "Invented-private" not in text


def test_reproduction_checks_denominators():
    ref = fake_reference()
    a.verify_r([], ref)
    ref.metrics[cv.SEEDS[0]]["fa"].denominator[0] = False
    with pytest.raises(cv.Refusal, match="reproduction"):
        a.verify_r([], ref)


def test_design_matrix_and_h_floor(pool):
    n = len(pool.rows)
    flags = np.column_stack((np.arange(n)%2, np.arange(n)%3 == 0))
    ix = np.arange(n)[::2]
    model = cv.FraudFit("C2", None, ("rule.fixture",), ())
    base = model.matrix(pool.features.take(ix))
    added = model.matrix(a.augmented(pool, flags).features.take(ix))
    np.testing.assert_array_equal(added, np.column_stack((base, flags[ix])))
    floor = np.tile(np.arange(5), n//5+1)[:n]
    changed = a.hard_floor(replace(pool, floor=floor), flags[:,0])
    expected = [cv.SUSPICIOUS if flag and f in (cv.NONE,cv.PROMO) else f for f,flag in zip(floor,flags[:,0])]
    np.testing.assert_array_equal(changed.floor, expected)
    assert changed.features is pool.features


def test_null_arms_real_nested_machinery(pool):
    # Full registered splits, grid, solver and threshold selection.
    plan = a.plans(pool)
    ref = a.run_arm(pool, plan)
    z = np.zeros((len(pool.rows),2), dtype=np.int8)
    for null in (a.run_arm(pool, plan, dict.fromkeys(plan,z)), a.run_arm(a.hard_floor(pool,z[:,0]),plan)):
        assert a.counts(null) == a.counts(ref)
        assert a.denominators(null) == a.denominators(ref)


def test_permutation_keeps_group_pairs_within_each_fold(pool):
    rng = np.random.default_rng(9)
    flags = rng.integers(0,2,(len(pool.rows),2))
    seed = cv.SEEDS[0]
    folds = [a.Fold(tr,te,[],None,None) for tr,te in cv.split_groups(pool,np.arange(len(pool.rows)),5,seed)]
    out = a.permuted(pool,folds,flags,seed,0)
    np.testing.assert_array_equal(out, a.permuted(pool,folds,flags,seed,0))
    assert not np.array_equal(out, a.permuted(pool,folds,flags,seed,1))
    for fold in folds:
        before, after = [], []
        for gid in np.unique(pool.row_groups[fold.test]):
            mask = pool.row_groups == gid
            before.append(tuple(flags[mask].max(axis=0)))
            assigned = np.unique(out[mask],axis=0)
            assert len(assigned) == 1
            after.append(tuple(assigned[0]))
        assert Counter(before) == Counter(after)


@pytest.mark.parametrize("g,o,hits,f,h,expected", [
    (5,1,1,(0,1),(-1,0),"F"), (6,1,1,(-1,1),(-1,1),"none"),
    (5,2,1,(-1,1),(-1,1),"none"), (5,1,0,(0,1),(-1,0),"H"),
    (5,1,1,(0,0),(0,0),"none"), (5,1,1,(-1,-1),(1,1),"none"),
    (0,0,0,(-1,0),(0,2),"F"), (0,0,1,(1,2),(0,1),"H"),
])
def test_kc_decision(g,o,hits,f,h,expected):
    assert a.decisions(g,o,hits,f,h)[-1] == expected


def test_preconditions_refuse_each_modified_file(tmp_path,monkeypatch):
    root = tmp_path
    subprocess.run(["git","init","-q",str(root)], check=True)
    docs = tuple(root / p.name for p in cv.DOCS)
    monkeypatch.setattr(cv, "DOCS", docs)
    paths = (*docs, *(root / p for p in a.FILES))
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("invented\n")
    # Create a synthetic HEAD via git plumbing. No user working tree/index involved.
    def git(*args, payload=None):
        return subprocess.check_output(["git","-C",str(root),*args],input=payload).strip()
    # Write a tree with the fixture files via a disposable index.
    git("add","--",".")
    tree = git("write-tree").decode()
    commit = git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit-tree",tree,"-m","fixture")
    git("update-ref","HEAD",commit.decode())
    assert len(a.frozen_files()) == len(paths)
    monkeypatch.setattr(a, "install_guard", lambda: pytest.fail("touched output before preconditions"))
    monkeypatch.setattr(cv, "preflight", lambda: pytest.fail("private preflight ran early"))
    for p in paths:
        p.write_text("changed fixture\n")
        assert a.main() == 1
        p.write_text("invented\n")


def test_guard_write_boundaries(tmp_path):
    for deny in (a.REFERENCE, cv.OUT/"pool_features.npz", tmp_path/"src/test.py", Path.home()/"invented-denied-file"):
        with pytest.raises(cv.Refusal):
            a.guard("open",(str(deny),"w",os.O_CREAT|os.O_WRONLY))
        with pytest.raises(cv.Refusal):
            a.guard("os.rename",(str(a.OUT/"temp"),str(deny),-1,-1))
    for path in (a.OUT/"safe", a.REPORT, a.REPORT.parent/".sms-v2-tmp"):
        a.guard("open",(str(path),"w",os.O_WRONLY))
    a.guard("open",(str(cv.OUT/"pool_features.npz"),"r",os.O_RDONLY))


def test_cache_identity_and_selective_read(tmp_path):
    cache = tmp_path/"invented.npz"
    np.savez(cache,identity="a",shipped_logit=[1,2],embeddings=["never needed"])
    before = cache.read_bytes()
    assert a.cached(cache,"b",("shipped_logit",)) is None
    assert a.cached(cache,"a",("shipped_logit",))["shipped_logit"].tolist() == [1,2]
    assert cache.read_bytes() == before


def test_synthetic_complete_report(pool,monkeypatch):
    # Exercise the reporting/orchestration path through all 20 permutations;
    # full-size registration mechanics are exercised separately by the null test.
    monkeypatch.setattr(cv,"SEEDS",(20261110,))
    monkeypatch.setattr(cv,"CS",(1.0,))
    plan = a.plans(pool)
    ref = a.run_arm(pool,plan)
    monkeypatch.setattr(a,"EXPECTED",a.counts(ref))
    monkeypatch.setattr(a,"DENOM",next(iter(a.denominators(ref).values())))
    texts = ["Your loan was sanctioned. Click to receive it." if i%3 == 0 else "Eligible for a loan."
             for i in range(len(pool.rows))]
    langs = ["en" if i%2 else "SYNTHETIC_LANGUAGE_SECRET" for i in range(len(texts))]
    lines,outcome = a.comparison(pool,texts,langs,{"fixture":"abc"},ref.choices)
    a.report(lines)
    report = a.REPORT.read_text()
    assert all(secret not in report for secret in [*texts,"Invented-private","fictional-sender","SYNTHETIC_LANGUAGE_SECRET"])
    assert outcome in report and report.endswith("Release is not decided here.\n")
    assert "| 20261133 |" in report and "Paired whole-group bootstrap" in report


def test_bootstrap_alignment_and_undefined_strata(pool):
    ix = np.arange(len(pool.rows))
    units,events = cv.group_events(pool,ix,np.zeros(len(ix),int))
    event_by_id = dict(zip((g.group_id for g in units),events))
    metrics = cv.metric_events(pool.groups,[event_by_id[g.group_id] for g in pool.groups])
    ref = a.Arm({s:metrics for s in cv.SEEDS},{},[])
    arms = dict.fromkeys(("R","F","H"),ref)
    for bounds,valid in a.intervals(pool,arms).values():
        assert valid > 0 and bounds == (0,0)


@pytest.mark.parametrize("match", [True, False])
def test_prepare_c2_from_old_cache_or_a3_only_fallback(tmp_path, monkeypatch, pool, match):
    import csv
    import json
    from types import SimpleNamespace
    from shield.links import lexical

    def invented_csv(path, rows):
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    p, scored = tmp_path / "invented.csv", tmp_path / "invented-scored.csv"
    texts = tuple(f"private invented string {i}" for i in range(len(pool.rows)))
    invented_csv(p, [dict(id=i, text=t) for i, t in enumerate(texts)])
    observations = [dict(head="muril", row_id=i, language="en", text_score=".8", level="no_warning_signs",
                         status="ok", lang_cap="False", evidence_ids="[]", link_levels="[]") for i in range(len(texts))]
    invented_csv(scored, observations)
    (tmp_path / "shield_meta.json").write_text(json.dumps(dict(calibration=dict(fit_on="val", temperature=cv.SHIPPED_T,
                                                                               threshold_suspicious=.1))))
    hashes = {"input_pool": cv.sha(p)}
    pre = SimpleNamespace(inputs=SimpleNamespace(pool=p, scored=scored, shipped=tmp_path),
                          fingerprints=hashes, delta=pool)
    monkeypatch.setattr(cv, "ignored_output", lambda path, root, directory: path)
    monkeypatch.setattr(lexical, "load_url_model", lambda: object())
    monkeypatch.setattr(cv, "floor_rows", lambda *args: (pool.floor, pool.capped, pool.features.link))
    arrays = dict(shipped_logit=pool.features.logits[:,0], run_a_logit=pool.features.logits[:,1],
                  baseline=pool.features.baseline)
    calls = []
    def compute(*args):
        calls.append(1)
        return dict(arrays)
    monkeypatch.setattr(a, "compute_scores", compute)
    cv.OUT.mkdir()
    path = cv.OUT / "pool_features.npz"
    np.savez(path, identity=cv.identity(hashes) if match else "stale", **arrays)
    original = path.read_bytes()
    for _ in range(2):
        actual, raw, lang = a.prepare_c2(pre)
        np.testing.assert_array_equal(actual.features.logits, pool.features.logits)
        assert raw == texts and set(lang) == {"en"}
        assert actual.features.embeddings.shape == (len(texts), 0)
    assert len(calls) == (0 if match else 1)
    assert path.read_bytes() == original and (a.OUT / "c2_features.npz").is_file()
