"""Lv5a-2 harness checks on synthetic data roots in tmp_path (design section 12.1: D1-D7, D12, D13, K1, K2).

No test reads the real KronoDroid data: every data root here is built in tmp_path.
"""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

import apk_models as models
import apk_splits as splits
from shield.apps import features_v2 as recipe

ROOT = Path(__file__).resolve().parents[1]
MEMBERSHIPS = ("train", "validation", "dev_test", "final_holdout", "time_train", "time_validation", "time_dev_test")


def _load_trainer():
    spec = importlib.util.spec_from_file_location("apk_lv5_fit", ROOT / "scripts/apk_lv5_fit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _source_csv(label, count):
    rng = np.random.default_rng(label)
    bits = rng.integers(0, 2, size=(count, len(recipe.NAMES)))
    frame = pd.DataFrame(bits, columns=list(recipe.NAMES))
    frame.insert(0, "Package", [f"{'m' if label else 'b'}{i // 2}" for i in range(count)])
    frame.insert(1, "MalFamily", [f"fam{i % 3}" if label else "" for i in range(count)])
    frame.insert(2, "Detection_Ratio", ["0.5" if label else "0" for _ in range(count)])
    frame.insert(3, "HighestModDate", [f"{1 + i % 12}/1/{2010 + i // 12}" for i in range(count)])
    frame.insert(4, "nr_permissions", [str(int(row.sum())) for row in bits])
    frame.insert(5, "total_perm", [str(int(row.sum()) + 1) for row in bits])
    return frame.to_csv(index=False, lineterminator="\n").encode()


def _membership(rows):
    frame = pd.DataFrame(rows, columns=["file", "row_index", "side", "group_id"])
    return frame.sort_values(["file", "row_index"]).to_csv(index=False, lineterminator="\n").encode()


def synthetic_layout(tmp_path, *, protected_overlap=False):
    """A fake repository (tracked inputs) and a fake data checkout, with consistent digests."""
    repo, checkout = tmp_path / "repo", tmp_path / "checkout"
    kronodroid = checkout / splits.KRONODROID_DIR
    benchmark = checkout / splits.BENCHMARK_DIR
    for directory in (repo / "data", kronodroid, benchmark):
        directory.mkdir(parents=True)
    digests, sources = {}, []
    for name, label in (("real_malware_v1", 1), ("real_legitimate_v1", 0)):
        csv = _source_csv(label, 60)
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as zipped:
            zipped.writestr(name + ".csv", csv)
        (kronodroid / (name + ".zip")).write_bytes(buffer.getvalue())
        digests[name] = (hashlib.sha256(buffer.getvalue()).hexdigest(), hashlib.sha256(csv).hexdigest())
        sources.append(f"- name: kronodroid_{name}\n  member: {name}.csv\n  sha256: {digests[name][0]}\n"
                       f"  csv_sha256: {digests[name][1]}\n")
    (repo / "data/sources.yaml").write_text("".join(sources))

    malware, benign = "real_malware_v1.csv", "real_legitimate_v1.csv"
    # A: families by MalFamily (row % 3), benign packages by row // 2; validation is family 2 only.
    a_train = [(malware, i, "train", i % 3) for i in range(40) if i % 3 != 2] + \
              [(benign, i, "train", 10 + i // 2) for i in range(30)]
    a_val = [(malware, i, "validation", 2) for i in range(40) if i % 3 == 2] + \
            [(benign, i, "validation", 10 + i // 2) for i in range(30, 40)]
    holdout = [(malware, i, "final_holdout", 50) for i in range(40, 50)] + \
              [(benign, i, "final_holdout", 60) for i in range(40, 50)]
    dev = [(malware, i, "dev_test", 70) for i in range(50, 60)] + [(benign, i, "dev_test", 80) for i in range(50, 60)]
    time_train = [(f, i, "train", i // 2) for f in (malware, benign) for i in range(30)]
    if protected_overlap:
        time_train.append((malware, 45, "train", 99))
    time_val = [(f, i, "validation", 100 + i // 2) for f in (malware, benign) for i in range(30, 40)]
    time_dev = [(f, i, "dev_test", 200 + i // 2) for f in (malware, benign) for i in range(50, 60)]
    rows = {"train": a_train, "validation": a_val, "dev_test": dev, "final_holdout": holdout,
            "time_train": time_train, "time_validation": time_val, "time_dev_test": time_dev}
    table = []
    for name in MEMBERSHIPS:
        raw = _membership(rows[name])
        (benchmark / (name + ".csv")).write_bytes(raw)
        table.append(f"| `{name}.csv` | `{hashlib.sha256(raw).hexdigest()}` |")
    text = "\n".join(table) + "\n\n| Source | ZIP SHA-256 | CSV SHA-256 |\n|---|---|---|\n"
    text += f"| Malware | `{digests['real_malware_v1'][0]}` | `{digests['real_malware_v1'][1]}` |\n"
    text += f"| Benign | `{digests['real_legitimate_v1'][0]}` | `{digests['real_legitimate_v1'][1]}` |\n"
    (repo / "prereg.md").write_text(text)
    return repo, checkout


@pytest.fixture
def layout(tmp_path, monkeypatch):
    repo, checkout = synthetic_layout(tmp_path)
    _use(monkeypatch, repo, checkout)
    return repo, checkout


def _use(monkeypatch, repo, checkout):
    monkeypatch.setattr(splits, "ROOT", repo)
    monkeypatch.setattr(splits, "PREREG", repo / "prereg.md")
    monkeypatch.setattr(splits, "INPUT", splits.INPUT)
    monkeypatch.setattr(splits, "OUTPUT", splits.OUTPUT)
    monkeypatch.setattr(models, "check_versions", lambda: {})
    monkeypatch.delenv(models.HOLDOUT_ENV, raising=False)
    monkeypatch.setenv(splits.DATA_ROOT_ENV, str(checkout))
    splits.use_data_root()


# D6 -------------------------------------------------------------------------------------------------

def test_data_root_unset_relative_or_empty_is_refused(tmp_path):
    with pytest.raises(splits.DataRootError, match=splits.DATA_ROOT_ENV):
        splits.data_root({})
    with pytest.raises(splits.DataRootError, match=splits.DATA_ROOT_ENV):
        splits.data_root({splits.DATA_ROOT_ENV: ""})
    with pytest.raises(splits.DataRootError, match="absolute"):
        splits.data_root({splits.DATA_ROOT_ENV: "relative/checkout"})
    (tmp_path / splits.KRONODROID_DIR).mkdir(parents=True)
    with pytest.raises(splits.DataRootError, match="apk_benchmark"):
        splits.data_root({splits.DATA_ROOT_ENV: str(tmp_path)})
    (tmp_path / splits.BENCHMARK_DIR).mkdir(parents=True)
    assert splits.data_root({splits.DATA_ROOT_ENV: str(tmp_path)}) == tmp_path


def test_unresolved_root_never_guesses_a_location():
    unresolved = splits._Unresolved("SHIELD_APK_DATA_ROOT is not set")
    assert not unresolved.exists()
    with pytest.raises(splits.DataRootError, match="SHIELD_APK_DATA_ROOT"):
        unresolved / "train.csv"
    with pytest.raises(splits.DataRootError, match="SHIELD_APK_DATA_ROOT"):
        Path(unresolved)


def test_harness_refuses_without_data_root(monkeypatch):
    monkeypatch.delenv(models.HOLDOUT_ENV, raising=False)
    monkeypatch.setattr(splits, "INPUT", splits.INPUT)
    monkeypatch.setattr(splits, "OUTPUT", splits.OUTPUT)
    with pytest.raises(splits.DataRootError, match=splits.DATA_ROOT_ENV):
        models.check_environment({})


# D2 (K2) ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["0", "1", ""])
def test_holdout_flag_stops_the_harness_before_any_read(monkeypatch, value):
    calls = []
    monkeypatch.setattr(splits, "use_data_root", lambda *a: calls.append("root"))
    with pytest.raises(models.HarnessError, match=models.HOLDOUT_ENV):
        models.check_environment({models.HOLDOUT_ENV: value, splits.DATA_ROOT_ENV: "/x"})
    assert calls == []


# D7 --------------------------------------------------------------------------------------------------

def test_version_pin_mismatch_is_refused():
    pins = models.requirement_pins()
    assert set(pins) == set(models.PINNED)
    assert models.check_versions(lambda name: pins[name]) == pins
    with pytest.raises(models.HarnessError, match="scikit-learn"):
        models.check_versions(lambda name: "0.0" if name == "scikit-learn" else pins[name])


# D1 and the source digests ---------------------------------------------------------------------------

def test_changed_membership_byte_is_refused_and_nothing_is_fitted(layout, monkeypatch):
    _, checkout = layout
    path = checkout / splits.BENCHMARK_DIR / "train.csv"
    path.write_bytes(path.read_bytes().replace(b",train,", b",train ,", 1))
    fitted = []
    monkeypatch.setattr(models, "fit_baselines", lambda *a: fitted.append(1))
    with pytest.raises(ValueError, match="Split digest mismatch"):
        models.load_protocol("A")
    assert fitted == []


def test_changed_source_archive_is_refused(layout):
    _, checkout = layout
    path = checkout / splits.KRONODROID_DIR / "real_malware_v1.zip"
    path.write_bytes(path.read_bytes() + b"\0")
    with pytest.raises(ValueError, match="source archive digest"):
        models.load_protocol("A")


def test_source_digests_must_agree_with_the_preregistration(layout):
    repo, _ = layout
    prereg = repo / "prereg.md"
    zip_digest = splits.prereg_source_digests()["real_malware_v1"][0]
    prereg.write_text(prereg.read_text().replace(zip_digest, "f" * 64))
    with pytest.raises(ValueError, match="source archive digest"):
        models.load_protocol("A")


def test_tracked_preregistration_names_both_sources():
    digests = splits.prereg_source_digests()
    assert set(digests) == set(splits.FILES)
    assert digests["real_malware_v1"][0].startswith("03aa36a9")


# D3 (K1), D5 (K5) ------------------------------------------------------------------------------------

def test_protocol_a_never_requests_the_final_holdout(layout, monkeypatch):
    requested = []
    original = splits._verified_membership
    monkeypatch.setattr(splits, "_verified_membership", lambda name: requested.append(name) or original(name))
    (train, x), (val, v), headers = models.load_protocol("A")
    assert requested == ["train", "validation"]
    assert len(train) == len(x) and len(val) == len(v) and x.shape[1] == len(recipe.NAMES)
    assert set(train.label) == {0, 1} and set(headers) == set(models.SOURCE_FILES)


@pytest.mark.parametrize("name", ["dev_test", "final_holdout", "time_dev_test", "families", "everything"])
def test_only_train_and_validation_memberships_are_available(layout, name):
    with pytest.raises(models.HarnessError, match="not available"):
        models.load_membership(name)


def test_unknown_protocol_is_refused():
    with pytest.raises(models.HarnessError, match="Unknown protocol"):
        models.load_protocol("C")


def test_rows_come_from_the_membership_only(layout):
    (train, x), _, _ = models.load_protocol("A")
    membership = splits.load_split("train")
    assert train[["file", "row_index", "group_id"]].equals(membership[["file", "row_index", "group_id"]])
    source = pd.read_csv(io.BytesIO(splits.read_source("real_malware_v1")[1]))
    malware = train.label.eq(1).to_numpy()
    expected = source.loc[train.row_index[malware], list(recipe.NAMES)].to_numpy()
    assert (x[malware] == expected).all()


# D4 (K1 guard) and the file guard --------------------------------------------------------------------

def test_protected_time_key_error_reaches_the_trainer(tmp_path, monkeypatch):
    repo, checkout = synthetic_layout(tmp_path, protected_overlap=True)
    _use(monkeypatch, repo, checkout)
    monkeypatch.setattr(models, "registered_tables", lambda: {})
    monkeypatch.setattr(models, "registered_counts", lambda: {})
    monkeypatch.setattr(models, "pooled_readout", lambda *a: [])
    monkeypatch.setattr(models, "family_readout", lambda *a: [])
    trainer = _load_trainer()
    with pytest.raises(ValueError, match="protected final-holdout key"):
        trainer.reproduce(tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_guard_allows_only_the_k1_read_of_the_holdout(layout):
    _, checkout = layout
    benchmark = checkout / splits.BENCHMARK_DIR
    with models.guarded(checkout) as guard:
        frame = splits.load_split("time_train")
        assert frame.equals(pd.read_csv(benchmark / "time_train.csv"))
    roles = dict(guard.opened)
    holdout = "$" + splits.DATA_ROOT_ENV + "/" + splits.BENCHMARK_DIR + "/final_holdout.csv"
    assert roles[holdout].startswith("K1 guard read")
    assert not any("dev_test" in path for path, _ in guard.opened)


@pytest.mark.parametrize("target", ["final_holdout.csv", "dev_test.csv", "time_dev_test.csv", "families.csv"])
def test_guard_refuses_direct_opens_of_protected_files(layout, target):
    _, checkout = layout
    with models.guarded(checkout) as guard:
        with pytest.raises(models.ForbiddenRead):
            open(checkout / splits.BENCHMARK_DIR / target, "rb")
        with pytest.raises(models.ForbiddenRead):
            (checkout / splits.BENCHMARK_DIR / target).read_bytes()
    assert guard.opened == [] and len(guard.refused) == 2


def test_guard_refuses_holdout_and_dev_test_through_the_loader(layout, monkeypatch):
    _, checkout = layout
    monkeypatch.setenv(models.HOLDOUT_ENV, "1")
    with models.guarded(checkout) as guard:
        with pytest.raises(models.ForbiddenRead):
            splits.load_split("final_holdout", reason="synthetic check")
        for name in ("dev_test", "time_dev_test"):
            with pytest.raises(models.ForbiddenRead):
                splits.load_split(name)
    assert guard.opened == []


def test_guard_refuses_real_message_paths_and_writes(layout, tmp_path):
    _, checkout = layout
    with models.guarded(checkout):
        for path in (checkout / "data/real/real_test_v1.csv", tmp_path / "elsewhere/data/real/x.csv"):
            with pytest.raises(models.ForbiddenRead, match="data/real"):
                open(path, "rb")
        with pytest.raises(models.ForbiddenRead, match="read only"):
            open(checkout / splits.BENCHMARK_DIR / "train.csv", "ab")
        with pytest.raises(models.ForbiddenRead, match="read only"):
            open(checkout / "data/new.csv", "w")
    assert not (checkout / "data/new.csv").exists()


def test_guard_is_inactive_outside_its_block(layout):
    _, checkout = layout
    with models.guarded(checkout):
        pass
    assert (checkout / splits.BENCHMARK_DIR / "dev_test.csv").read_bytes().startswith(b"file,")


# D13: A folds ------------------------------------------------------------------------------------------

def _a_train(sizes_malware, sizes_benign):
    groups, labels = [], []
    for group, size in enumerate(sizes_malware):
        groups += [group] * size
        labels += [1] * size
    for group, size in enumerate(sizes_benign, start=len(sizes_malware)):
        groups += [group] * size
        labels += [0] * size
    return pd.DataFrame({"file": "s", "row_index": range(len(groups)), "group_id": groups, "label": labels})


def test_a_folds_follow_the_registered_rule():
    train = _a_train([9, 5, 5, 4, 3, 1, 1], [2, 2, 2, 2, 2, 1])
    folds = models.build_a_folds(train)
    by_group = folds.groupby("group_id").fold.first().to_dict()
    # Malware: 9->1, 5->2, 5->3, 4->4, 3->5, then 1->5 (fold 5 holds 3), 1->4 (folds 4 and 5 hold 4).
    assert [by_group[g] for g in range(7)] == [1, 2, 3, 4, 5, 5, 4]
    # Benign units of 2 fill folds 1-5, the unit of 1 goes to fold 1.
    assert [by_group[g] for g in range(7, 13)] == [1, 2, 3, 4, 5, 1]
    assert folds.equals(models.build_a_folds(train))


def test_a_fold_check_rejects_a_straddling_unit():
    train = _a_train([4, 4, 4, 4, 4, 4], [3, 3, 3, 3, 3])
    folds = models.build_a_folds(train)
    broken = folds.copy()
    first = broken.index[broken.group_id.eq(0)][0]
    broken.loc[first, "fold"] = broken.fold[first] % 5 + 1
    with pytest.raises(AssertionError, match="straddles"):
        models.check_a_folds(broken, train)


def test_a_units_must_be_single_class():
    train = _a_train([3], [3]).assign(group_id=0)
    with pytest.raises(models.HarnessError, match="both classes"):
        models.build_a_folds(train)


# D12: B blocks and time folds ---------------------------------------------------------------------------

def _b_train(dates_by_package):
    rows = [(package, date) for package, dates in enumerate(dates_by_package) for date in dates]
    frame = pd.DataFrame(rows, columns=["group_id", "HighestModDate"])
    return frame.assign(file="s", row_index=range(len(frame)), label=[i % 2 for i in range(len(frame))])


def test_b_blocks_cut_by_package_count_and_keep_equal_dates_together():
    dates = [[f"1/{d}/2012"] for d in range(1, 21)]
    dates[3] = ["1/3/2012"]                    # equal to package 2's date: both join the later block
    dates[0] = ["1/1/2012", "1/8/2012"]        # latest date in a later block: left out of the folds
    assignment, cuts = models.build_b_blocks(_b_train(dates))
    block = assignment.groupby("group_id").block.first()
    assert list(cuts.astype("datetime64[D]").astype(str)) == [
        "2012-01-03", "2012-01-05", "2012-01-07", "2012-01-09", "2012-01-11", "2012-01-13", "2012-01-15",
        "2012-01-17", "2012-01-19"]
    assert block[2] == block[3] == 2 and block[1] == 1
    assert assignment.groupby("group_id").in_cv.first()[0] == 0
    assert assignment.in_cv.sum() == len(assignment) - 2


def test_b_fold_check_rejects_split_package_and_time_travel():
    dates = [[f"1/{d}/2012"] for d in range(1, 21)]
    train = _b_train(dates)
    assignment, _ = models.build_b_blocks(train)
    parsed = models.parse_dates(train.HighestModDate)
    split = pd.concat([assignment, assignment.iloc[[0]].assign(block=9)], ignore_index=True)
    with pytest.raises(AssertionError, match="split across blocks"):
        models.check_b_folds(split, pd.concat([parsed, parsed.iloc[[0]]], ignore_index=True))
    # A block-1 row dated after block 2 starts, but before any test block: only block order catches it.
    late = parsed.copy()
    late.iloc[0] = pd.Timestamp("2012-01-04")
    with pytest.raises(AssertionError, match="not time ordered"):
        models.check_b_folds(assignment, late)
    late.iloc[0] = pd.Timestamp("2019-01-01")
    with pytest.raises(AssertionError, match="time ordered|at or after"):
        models.check_b_folds(assignment, late)


def test_b_fold_rows_train_on_earlier_blocks_only():
    assignment = pd.DataFrame({"block": list(range(1, 11)), "in_cv": [1] * 9 + [0]})
    for fold in range(1, 6):
        train_rows, test_rows = models.b_fold_rows(assignment, fold)
        assert list(assignment.block[test_rows]) == ([5 + fold] if fold < 5 else [])
        assert list(assignment.block[train_rows]) == list(range(1, 5 + fold))


def test_b_rows_need_a_valid_date():
    with pytest.raises(models.HarnessError, match="valid date"):
        models.build_b_blocks(_b_train([["1/1/2012"], ["0/0/0000"]]))


# Trial lists (OD4) ------------------------------------------------------------------------------------

def test_trial_lists_are_deterministic_and_inside_the_spaces():
    first, second = models.draw_trials(), models.draw_trials()
    assert models.trial_bytes(first) == models.trial_bytes(second)
    trials = first["trials"]
    assert [len(trials[m]) for m in ("lr", "hgb", "lightgbm")] == [30, 30, 30]
    for trial in trials["lr"]:
        assert 1e-3 <= trial["C"] <= 1e3 and trial["penalty"] in ("l1", "l2")
    for hgb, lgbm in zip(trials["hgb"], trials["lightgbm"]):
        assert 0.01 <= hgb["learning_rate"] <= 0.3 and 1e-3 <= hgb["l2_regularization"] <= 10
        assert 0.5 <= hgb["max_features"] <= 1.0
        for name, (lo, hi) in {"max_leaf_nodes": (4, 128), "max_iter": (50, 1000), "min_samples_leaf": (5, 200)}.items():
            assert isinstance(hgb[name], int) and lo <= hgb[name] <= hi
        assert {models.GBM_TO_LIGHTGBM[k]: v for k, v in hgb.items() if k != "trial"} == \
            {k: v for k, v in lgbm.items() if k != "trial"}
    assert first["fixed"]["hgb"]["early_stopping"] is False
    assert models.trial_bytes(models.draw_trials(seed=43)) != models.trial_bytes(first)


def test_outputs_are_never_overwritten_with_different_bytes(tmp_path):
    path = tmp_path / "lv5/folds_A.csv"
    assert models.write_once(path, b"a\n") == "written"
    assert models.write_once(path, b"a\n") == "unchanged"
    with pytest.raises(models.HarnessError, match="different SHA-256"):
        models.write_once(path, b"b\n")
    assert path.read_bytes() == b"a\n"


# The registered tables and the three-decimal comparison -----------------------------------------------

def _observed_from(registered):
    def values(text):
        return [float(v) for v in text]

    observed = {}
    for protocol in ("A", "B"):
        pooled = []
        for name in ("Prior", "Count", "Recipe"):
            v = values(registered["pooled"][(protocol, name)]["values"])
            pooled.append({"roc": v[0], "roc_ci": v[1:3], "ap": v[3], "ap_ci": v[4:6], "valid": 2000})
        prior = float(registered["pooled"][(protocol, "Prior")]["prior"]) / 100
        observed[protocol] = {"val_prior": prior, "pooled": pooled, "overlap": registered["overlap"][protocol]}
    family = []
    for name in ("Prior", "Count", "Recipe"):
        v = values(registered["macro"][name])
        family.append({"macro": v[0::3], "macro_ci": [v[1::3], v[2::3]], "macro_valid": 2000,
                       "contributing": 18, "families": 19})
    family[2]["per_family"] = []
    for group, entry in registered["family"].items():
        v = values(entry["values"])
        family[2]["per_family"].append({"group_id": group, "support": int(entry["support"]),
                                        "metrics": [v[0], v[3], v[6], v[7]], "ci": [[v[1], v[4]], [v[2], v[5]]],
                                        "valid": int(v[8])})
    observed["A"]["family"] = family
    return observed


def test_registered_tables_parse_every_validation_number():
    registered = models.registered_tables()
    assert len(registered["pooled"]) == 6 and len(registered["macro"]) == 3 and len(registered["family"]) == 19
    assert registered["pooled"][("A", "Recipe")]["values"] == [".954", ".927", ".975", ".950", ".881", ".976"]
    rows = models.compare(_observed_from(registered), registered)
    # 2 x (prior + 3 x 7 + 2 overlap) + 3 x (12 + 2) macro + 1 + 19 x 10 per family
    assert len(rows) == 281 and all(row["match"] for row in rows)


def test_one_digit_in_the_third_decimal_is_a_mismatch():
    registered = models.registered_tables()
    observed = _observed_from(registered)
    observed["B"]["pooled"][2]["ap_ci"][0] += 0.001
    rows = models.compare(observed, registered)
    assert [row["metric"] for row in rows if not row["match"]] == ["B Recipe PR AUC low"]


def test_registered_counts_match_the_design():
    assert models.registered_counts() == {
        "A": {"train": (28840, 22324), "validation": (2657, 3180)},
        "B": {"train": (32361, 17047, 22791), "validation": (7409, 7841, 630)}}


# Aggregate readouts ---------------------------------------------------------------------------------

def test_x8_and_flood_counts_are_aggregates_only():
    names = list(recipe.NAMES)
    bits = np.zeros((4, len(names)), dtype=np.uint8)
    bits[0, names.index("SET_ALARM")] = 1
    headers = {"a.csv": names, "b.csv": names}
    result = models.x8_counts(headers, {"A": bits, "B": bits})
    assert result["present_in_both_headers"] and result["set_counts"]["A"]["SET_ALARM"] == 1
    assert "ADD_VOICEMAIL" in result["never_set"] and "SET_ALARM" not in result["never_set"]
    without = [name for name in names if name != "SET_ALARM"]
    assert not models.x8_counts({"a.csv": without, "b.csv": names}, {"A": bits})["present_in_both_headers"]
    frame = pd.DataFrame({"label": [1, 1, 0], "nr_permissions": ["4097", "None", "4096"], "total_perm": ["1", "2", "3"]})
    counts = models.flood_counts({"A train": frame})
    assert counts[("A train", "nr_permissions", "malware")]["above_4096"] == 1
    assert counts[("A train", "nr_permissions", "malware")]["not_numeric"] == 1
    assert counts[("A train", "nr_permissions", "benign")]["above_4096"] == 0


@pytest.fixture
def synthetic_reproduction(tmp_path, monkeypatch):
    observed = _observed_from(models.registered_tables())
    names = list(recipe.NAMES)
    # The synthetic validation class counts round to the registered priors.
    frames = {
        "A": (_a_train([1] * 5, [1] * 5), _a_train([61], [73])),
        "B": (_b_train([[f"1/{day}/2012"] for day in range(1, 11)]), _a_train([112], [9])),
    }

    def with_features(frame):
        frame = frame.assign(Package=frame.group_id.map(str), nr_permissions=0, total_perm=0)
        return frame, np.zeros((len(frame), len(names)), dtype=np.uint8)

    def load_protocol(protocol):
        train, val = frames[protocol]
        val.attrs["protocol"] = protocol
        return with_features(train), with_features(val), {"synthetic.csv": names}

    monkeypatch.setattr(models, "check_environment", lambda: (tmp_path / "synthetic-data", {}))
    monkeypatch.setattr(models, "load_protocol", load_protocol)
    monkeypatch.setattr(models, "fit_baselines", lambda train, x: lambda v: None)
    monkeypatch.setattr(models, "pooled_readout", lambda val, scores: observed[val.attrs["protocol"]]["pooled"])
    monkeypatch.setattr(models, "profile_overlap", lambda x, v, val: observed[val.attrs["protocol"]]["overlap"])
    monkeypatch.setattr(models, "family_readout", lambda val, scores: observed["A"]["family"])
    return observed


def test_registered_mismatch_writes_only_stopped_summary(tmp_path, monkeypatch, capsys, synthetic_reproduction):
    trainer = _load_trainer()
    monkeypatch.setattr(models, "registered_counts", lambda: {
        "A": {"train": (5, 5), "validation": (61, 73)},
        "B": {"train": (10, 5, 5), "validation": (2, 112, 9)},
    })
    stopped_dir = tmp_path / "stopped"
    monkeypatch.setattr(models, "OUT_DIR", stopped_dir)
    args = ["--reproduce-baselines"]
    first_difference = {"metric": "A Prior ROC AUC", "expected": "0.500", "observed": "0.501", "match": False}

    with monkeypatch.context() as mismatch:
        mismatch.setitem(synthetic_reproduction["A"]["pooled"][0], "roc", 0.501)
        direct_summary = trainer.reproduce(tmp_path / "direct")
        assert direct_summary["verdict"] == "STOPPED"
        assert direct_summary["first_difference"] == first_difference
        assert trainer.main(args) == 1

    assert capsys.readouterr().out.splitlines()[0] == "STOPPED"
    assert {path.name for path in stopped_dir.iterdir()} == {"lv5a2_summary.json"}
    stopped = json.loads((stopped_dir / "lv5a2_summary.json").read_text())
    assert stopped["verdict"] == "STOPPED"
    assert stopped["first_difference"] == first_difference

    matching_dir = tmp_path / "matching"
    monkeypatch.setattr(models, "OUT_DIR", matching_dir)
    assert trainer.main(args) == 0
    assert {path.name for path in matching_dir.iterdir()} == {
        "folds_A.csv", "folds_B.csv", "trials_lv5.json", "lv5a2_summary.json",
    }
    matching = json.loads((matching_dir / "lv5a2_summary.json").read_text())
    assert matching["verdict"] == "BASELINES REPRODUCED"


def test_reproduction_covers_exactly_287_registered_values(tmp_path, synthetic_reproduction):
    # Use the full trainer table so the count includes the registered membership totals.
    summary = _load_trainer().reproduce(tmp_path / "out")
    expected = [row["expected"] for row in summary["rows"]]
    decimals = sum(re.fullmatch(r"\d+\.\d{3}", value) is not None for value in expected)
    assert (len(expected), decimals, len(expected) - decimals) == (287, 224, 63)

    text = splits.PREREG.read_text()
    tables = models.registered_tables(text)
    for table, count, prefix in (
        ("pooled", 6, "| A | 45.52% | Prior | "),
        ("macro", 3, "| Prior | 0.500 ["),
        ("family", 19, "| validation | 7 | "),
        ("overlap", 2, "| A, all | "),
    ):
        assert len(tables[table]) == count
        row = next(line for line in text.splitlines() if line.startswith(prefix))
        with pytest.raises(models.HarnessError, match="Could not parse the registered validation tables"):
            models.registered_tables(text.replace(row + "\n", "", 1))
