"""KronoDroid benchmark policy, using synthetic identifiers only."""
import hashlib

import pandas as pd
import pytest

import apk_splits as splits
from shield.apps import features_v2


def test_recipe_digest():
    assert features_v2.RECIPE_HASH == "d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e"


def test_deterministic_build_with_whole_units():
    size = 30000
    index = pd.RangeIndex(size * 2)
    rows = pd.DataFrame({
        "row_index": index, "file": "synthetic", "label": (index < size).astype(int),
        "Package": index.astype(str), "MalFamily": (index // 100).astype(str),
        "HighestModDate": (pd.Timestamp("2009-01-01") +
                           pd.to_timedelta(index % 4000, unit="D")).strftime("%m/%d/%Y"),
    })
    rows.loc[[100, size], "Package"] = rows.at[0, "Package"]
    first = splits.build(rows)
    second = splits.build(rows.sample(frac=1, random_state=37))
    for name in first:
        assert first[name].to_csv(index=False) == second[name].to_csv(index=False)
    for names in [splits.SIDES, ["time_" + s for s in splits.SIDES[:3]]]:
        joined = pd.concat([first[name] for name in names]).merge(rows, on=["file", "row_index"])
        assert joined.groupby("Package").side.nunique().max() == 1
        if names == splits.SIDES:
            assert joined[joined.label.eq(1)].groupby("MalFamily").side.nunique().max() == 1


def test_dedup_removes_losers_and_breaks_ties():
    rows = pd.DataFrame({"Package": ["1"] * 4 + ["2"] * 3 + ["3"] * 3,
                         "label": [1, 1, 0, 1, 0, 1, 1, 1, 1, 1]})
    before = pd.Series([*splits.SIDES, "train", "dev_test", "dev_test",
                        "validation", "dev_test", "final_holdout"])
    after = splits.deduplicate(rows, before)
    assert list(after.dropna().index) == [0, 5, 6, 7]
    assert after.dropna().equals(before[after.notna()])


def test_removal_gate_fires_even_above_count_floor():
    sides = pd.Series([side for side in splits.SIDES for _ in range(10000)])
    rows = pd.DataFrame({"label": [0, 1] * 20000})
    after = sides.mask(sides.eq("dev_test") & rows.label.eq(1) & (rows.index % 10000 < 4000))
    with pytest.raises(ValueError, match="removal gate failed on dev_test"):
        splits.check_family(rows, sides, after)


def test_straddling_package_excluded_even_with_valid_early_row():
    rows = pd.DataFrame({"Package": [str(i) for i in range(20)] + ["0", "1"],
                         "HighestModDate": [f"1/{i+1}/2015" for i in range(20)]
                         + ["1/20/2015", "1980-00-00"]})
    sides, cuts = splits.time_sides(rows)
    assert cuts == (pd.Timestamp("2015-01-14"), pd.Timestamp("2015-01-17"))
    assert sides.isna().to_list() == [True] + [False] * 19 + [True, True]


def test_protected_loader_checks_reason_and_digest(monkeypatch, tmp_path):
    monkeypatch.setattr(splits, "OUTPUT", tmp_path)
    prereg = tmp_path / "protocol.md"
    monkeypatch.setattr(splits, "PREREG", prereg)
    monkeypatch.delenv("SHIELD_APK_FINAL_HOLDOUT", raising=False)
    with pytest.raises(PermissionError):
        splits.load_split("final_holdout", reason="synthetic check")
    monkeypatch.setenv("SHIELD_APK_FINAL_HOLDOUT", "1")
    with pytest.raises(PermissionError):
        splits.load_split("final_holdout", reason=" ")
    raw = b"file,row_index,side,group_id\n"
    digest = hashlib.sha256(raw).hexdigest()
    prereg.write_text(f"| `final_holdout.csv` | `{digest}` |\n")
    path = tmp_path / "final_holdout.csv"
    path.write_bytes(raw)
    assert splits.load_split("final_holdout", reason="synthetic check").empty
    path.write_bytes(raw + b"\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        splits.load_split("final_holdout", reason="synthetic check")


def test_local_freeze_matches_preregistration():
    if not splits.OUTPUT.exists():
        pytest.skip("Local KronoDroid benchmark freeze is absent")
    record = splits.PREREG.read_text()
    for name in (*splits.NAMES, "families"):
        path = splits.OUTPUT / (name + ".csv")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert f"| `{path.name}` | `{digest}` |" in record


def test_time_loader_rejects_registered_but_protected_key(monkeypatch, tmp_path):
    monkeypatch.setattr(splits, "OUTPUT", tmp_path)
    monkeypatch.setattr(splits, "PREREG", tmp_path / "protocol.md")
    entries = []
    for name, side in [("time_train", "train"), ("final_holdout", "final_holdout")]:
        raw = f"file,row_index,side,group_id\nsynthetic,0,{side},1\n".encode()
        (tmp_path / (name + ".csv")).write_bytes(raw)
        entries.append(f"| `{name}.csv` | `{hashlib.sha256(raw).hexdigest()}` |")
    splits.PREREG.write_text("\n".join(entries))
    with pytest.raises(ValueError, match="protected final-holdout key"):
        splits.load_split("time_train")


def synthetic_families(sizes):
    families = [str(i) for i, size in enumerate(sizes) for _ in range(size)]
    benign = 22000
    rows = pd.DataFrame({"MalFamily": families + [""] * benign,
                         "label": [1] * len(families) + [0] * benign})
    return rows.assign(Package=rows.index.astype(str), row_index=rows.index, file="synthetic")


def test_draw_order_bounds_and_cap():
    import random

    sizes = [19, 20, 400, 401, 1500, 1501] + [401] * 41
    # All 45 eligible families are needed for the family floor.
    rows = synthetic_families(sizes)
    eligible = sorted(str(i) for i, n in enumerate(sizes) if 20 <= n <= 1500)
    random.Random(splits.SEED).shuffle(eligible)
    initial, capped, kept, extra = splits.draw_family_split(rows)
    assert not any(extra.values())
    for i, name in enumerate(eligible):
        side = ("final_holdout", "dev_test", "validation")[i % 3]
        members = rows.MalFamily.eq(name)
        assert initial[members].eq(side).all()
        assert kept[members].dropna().eq(side).all()
        assert kept[members].count() == min(400, sizes[int(name)])
    assert kept[rows.MalFamily.isin(["0", "5"])].eq("train").all()
    assert kept.equals(capped)
    assert splits.cap_families(rows.sample(frac=1, random_state=9), initial).equals(capped)


def test_top_up_after_dedup_and_exhaustion():
    rows = synthetic_families([200] * 46 + [1600])
    initial, _ = splits.initial_family_draw(rows)
    target = rows[initial.eq("final_holdout") & rows.label.eq(1)].MalFamily.iloc[0]
    # Train wins these shared packages. A whole evaluation family disappears.
    rows.loc[rows.MalFamily.isin([target, "46"]), "Package"] = "shared"
    _, _, kept, extra = splits.draw_family_split(rows)
    assert extra == {"final_holdout": 1, "dev_test": 0, "validation": 0}
    for side in splits.SIDES[1:]:
        malware = rows[kept.eq(side) & rows.label.eq(1)]
        assert malware.MalFamily.nunique() >= 15
        assert len(malware) >= 2500
    # Eliminate the same family's support in a draw with no spare family.
    rows = synthetic_families([200] * 45 + [1600])
    initial, _ = splits.initial_family_draw(rows)
    target = rows[initial.eq("final_holdout") & rows.label.eq(1)].MalFamily.iloc[0]
    rows.loc[rows.MalFamily.isin([target, "45"]), "Package"] = "shared"
    with pytest.raises(ValueError, match="exhausted"):
        splits.draw_family_split(rows)


def test_total_drop_gate_counts_cap_losses():
    rows = synthetic_families([1000] * 45 + [1600])
    with pytest.raises(ValueError, match="Total dropped malware"):
        splits.draw_family_split(rows)


def test_top_up_rechecks_row_floor_with_enough_families():
    rows = synthetic_families([100] * 76 + [1600])
    initial, _ = splits.initial_family_draw(rows)
    members = rows.index[initial.eq("dev_test") & rows.label.eq(1)]
    rows.loc[[members[0], *rows.index[rows.MalFamily.eq("76")]], "Package"] = "shared"
    _, _, kept, extra = splits.draw_family_split(rows)
    assert extra == {"final_holdout": 0, "dev_test": 1, "validation": 0}
    assert (kept.eq("dev_test") & rows.label.eq(1)).sum() == 2599


def test_same_seed_writes_identical_files(tmp_path, monkeypatch):
    rows = synthetic_families([410] * 45 + [1600])
    rows["HighestModDate"] = (pd.Timestamp("2010-01-01") +
                              pd.to_timedelta(rows.index % 1000, unit="D")).strftime("%m/%d/%Y")
    monkeypatch.setattr(splits, "read_definite", lambda: rows)
    paths = [tmp_path / name for name in ("first", "second")]
    for directory in paths:
        splits.write_build(directory, splits.SEED)
    for name in (*splits.NAMES, "families"):
        assert (paths[0] / (name + ".csv")).read_bytes() == (paths[1] / (name + ".csv")).read_bytes()
