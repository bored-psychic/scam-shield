"""Counts reconcile on invented fixtures; private inputs and network are forbidden."""
from collections import Counter
import csv
import json
import os

import pytest

from test_review_pool import storage, private_input_and_network_tripwire, save_answers
from test_review_modes import no_private_review_inputs
import review_pool as r
import pool_relabel_delta as d


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def inputs(storage, tmp_path, monkeypatch):
    # Distinct invented strings; only explicit original groups merge.
    texts = ["Invented RUMMY offer from the purple dragon", "Synthetic casino invitation for a blue phoenix",
             "Fixture advance fee demanded by a silver robot", "Imaginary lottery notice from an orange moon",
             "Completely fake dinner invitation beside the green meadow",
             "Fictional discount on notebooks at the amber store", "Unreal shopping promotion for violet umbrellas",
             "Manufactured service notification about a crimson submarine"]
    ids, groups, old = list("abcdefgh"), [0, 0, 1, 2, 3, 4, 4, 5], [1, 1, 0, 1, 0, 0, 0, 1]
    rows = [dict(id=row_id, text=text, group_id=f"ORIGINAL_SECRET_{gid}", label=str(label),
                 language="en", sender_kind="other") for row_id, text, gid, label in zip(ids, texts, groups, old)]
    pool, scored = tmp_path / "fixture_pool.csv", tmp_path / "fixture_scored.csv"
    write_csv(pool, rows)
    muril = ["likely_scam", "promotional", "suspicious", "likely_scam", "cant_judge", "suspicious", "likely_scam", "promotional"]
    baseline = ["no_warning_signs", "suspicious", "promotional", "no_warning_signs", "likely_scam", "promotional", "cant_judge", "suspicious"]
    observations = [dict(head=head, row_id=str(i), label=str(old[i]), group_id=str(groups[i]), level=level,
                         status="ok") for head, levels in (("muril", muril), ("baseline", baseline))
                    for i, level in enumerate(levels)]
    write_csv(scored, observations)
    cohort = r.load_cohort(pool, scored)
    assert [g.id for g in cohort.groups] == list(range(6))
    answers = [("non-fraud", "promotion"), ("fraud", "service"), ("unsure", "other"),
               ("non-fraud", "personal"), ("non-fraud", "promotion"), ("fraud", "other")]
    labels = save_answers(cohort, "prajval", [(g, f, p) for g, (f, p) in zip(cohort.groups, answers)])
    # A correction tests latest-wins before the adjudicated override.
    adjudicated = save_answers(cohort, "adjudicated", [(cohort.groups[5], "unsure", "other")])
    save_answers(cohort, "adjudicated", [(cohort.groups[5], "non-fraud", "service")])
    tags = r.gambling_path("prajval")
    fd = os.open(tags, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        for gid, value in ((0, False), (0, True), (2, True)):
            r.append_records(fd, [dict(version=1, group_id=gid, ids=list(cohort.groups[gid].ids),
                gambling=value, reviewer="prajval", pool_sha256=cohort.pool_sha256,
                utc_time="2026-11-10T00:00:00+00:00")])
    finally:
        os.close(fd)
    monkeypatch.setattr(d, "REPORT", tmp_path / "reports/pool_relabel_delta_v1.md")
    return dict(pool=pool, scored=scored, labels=labels, adjudicated=adjudicated, gambling=tags,
                cohort=cohort, texts=texts, observations=observations)


def load(inputs):
    return d.load_delta(**{key: inputs[key] for key in ("pool", "scored", "labels", "adjudicated", "gambling")})


def argv(inputs):
    return [item for key in ("pool", "scored", "labels", "adjudicated", "gambling")
            for item in ("--" + key, str(inputs[key]))]


def test_amendment_required_before_any_input_or_output(inputs, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(d, "AMENDMENT", tmp_path / "missing-amendment.md")
    def forbidden(*args):
        pytest.fail("No cohort may be opened before the amendment exists")
    monkeypatch.setattr(r, "load_cohort", forbidden)
    with pytest.raises(r.ReviewError, match="amendment 1"):
        load(inputs)
    assert d.main(argv(inputs)) == 1
    assert "amendment 1" in capsys.readouterr().err and not d.REPORT.exists()


def test_totals_overrides_strata_cross_tabs_and_fingerprints(inputs):
    delta = load(inputs)
    assert len(delta.groups) == 6 and len(delta.rows) == 8
    assert Counter(unit.stratum for unit in delta.groups) == {"Fraud": 1, "Gambling": 1, "Unsure": 1, "Genuine": 3}
    assert Counter(unit.stratum for unit in delta.rows) == {"Fraud": 1, "Gambling": 2, "Unsure": 1, "Genuine": 4}
    assert delta.groups[5].fraud == "non-fraud" and delta.groups[5].purpose == "service"
    assert delta.groups[2].stratum == "Unsure"  # True tag does not turn unsure into gambling.
    assert delta.tagged_groups == 2
    for units in (delta.groups, delta.rows):
        assert sum(Counter(unit.stratum for unit in units).values()) == len(units)
        assert sum(Counter((unit.old, unit.fraud) for unit in units).values()) == len(units)
        assert sum(Counter((unit.old, unit.purpose) for unit in units).values()) == len(units)
    report = d.render_report(delta)
    assert "| 0 | 1 | 2 | 0 | 3 |" in report
    assert "| 1 | 0 | 2 | 1 | 3 |" in report
    assert "| 0 | 1 | 1 | 1 | 0 | 3 |" in report  # old x group purpose
    assert "| pooled | 1/3 (33.33%) | 1/3 (33.33%) | 1/3 (33.33%) |" in report
    assert "| pooled | 2/4 (50.00%) | 1/4 (25.00%) | 1/4 (25.00%) |" in report
    assert "| promotion | 1/1 (100.00%) | 1/1 (100.00%) | 0/1 (0.00%) |" in report
    assert "- old=1 & new non-fraud: 0, 5\n" in report
    assert "- old=0 & new fraud: 1\n" in report
    assert "- genuine-flagged-by-muril: 4\n" in report
    assert "Fraud recall: 1/1 (100.00%)." in report
    assert "Fraud recall: 0/1 (0.00%)." in report
    assert "Wilson 95% interval for group fraud recall: [0.206549, 1.000000]." in report
    assert "Wilson 95% interval for group fraud recall: [0.000000, 0.793451]." in report
    for name in ("labels", "adjudicated", "gambling"):
        assert r.digest(inputs[name].read_bytes()) in report
    assert r.digest(d.AMENDMENT.read_bytes()) in report
    assert report.index("amendment_1:") < report.index("## Counts")


def test_cli_writes_only_counts_no_text_no_row_files_and_changes_no_inputs(inputs, capsys):
    before = {key: inputs[key].read_bytes() for key in ("pool", "scored", "labels", "adjudicated", "gambling")}
    assert d.main(argv(inputs)) == 0
    captured = capsys.readouterr()
    report = d.REPORT.read_text()
    assert "6 groups; 8 rows" in captured.out and not captured.err
    for text in inputs["texts"]:
        assert text not in report and text not in captured.out and text not in captured.err
    assert "ORIGINAL_SECRET" not in report and str(inputs["pool"]) not in report
    assert "row_id" not in report and "utc_time" not in report
    assert list(d.REPORT.parent.iterdir()) == [d.REPORT]
    for key, value in before.items():
        assert inputs[key].read_bytes() == value


def test_optional_files_absent_missing_tags_are_not_inferred(inputs):
    inputs["adjudicated"].unlink()
    inputs["gambling"].unlink()
    delta = load(inputs)
    assert delta.groups[5].fraud == "fraud"
    assert delta.groups[0].stratum == "Genuine"  # RUMMY keyword is not a human tag.
    assert delta.tagged_groups == 0
    assert set(delta.fingerprints) == {"amendment_1", "pool", "scored", "labels_prajval"}


def test_mixed_variants_keep_row_answers_and_explicit_conservative_group_rule(inputs):
    group = inputs["cohort"].groups[0]
    fd = os.open(inputs["labels"], os.O_WRONLY | os.O_APPEND)
    try:
        r.append_records(fd, [r.judgement(group, [group.ids[0]], "unsure", "service", "prajval",
                                          inputs["cohort"].pool_sha256, 1)])
    finally:
        os.close(fd)
    delta = load(inputs)
    assert delta.groups[0].stratum == "Unsure" and delta.groups[0].purpose == "other"
    assert [row.stratum for row in delta.rows[:2]] == ["Unsure", "Gambling"]
    assert delta.mixed_fraud_groups == delta.mixed_purpose_groups == 1
    assert sum(Counter(row.stratum for row in delta.rows).values()) == 8


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "bad_status", "bad_label", "bad_group", "bad_level"])
def test_baseline_coverage_alignment_and_errors_are_private(inputs, mutation, capsys):
    observations = inputs["observations"]
    row = next(row for row in observations if row["head"] == "baseline")
    if mutation == "missing":
        observations.remove(row)
    elif mutation == "duplicate":
        observations.append(row)
    else:
        key = {"bad_status": "status", "bad_label": "label", "bad_group": "group_id", "bad_level": "level"}[mutation]
        row[key] = "PRIVATE_MALFORMED_VALUE"
    write_csv(inputs["scored"], observations)
    assert d.main(argv(inputs)) == 1
    assert "PRIVATE_MALFORMED_VALUE" not in capsys.readouterr().err
    assert not d.REPORT.exists()


@pytest.mark.parametrize("which", ["labels", "adjudicated", "gambling"])
def test_wrong_snapshot_or_membership_is_refused(inputs, which):
    records = [json.loads(line) for line in inputs[which].read_bytes().splitlines()]
    for record in records:
        record["pool_sha256"] = "0" * 64
    inputs[which].write_bytes(b"".join(r.json_bytes(record) for record in records))
    with pytest.raises(r.ReviewError):
        load(inputs)


def test_partial_adjudication_overrides_only_covered_rows(inputs):
    group = inputs["cohort"].groups[0]
    fd = os.open(inputs["adjudicated"], os.O_WRONLY | os.O_APPEND)
    try:
        r.append_records(fd, [r.judgement(group, [group.ids[0]], "fraud", "service", "adjudicated",
                                          inputs["cohort"].pool_sha256, 1)])
    finally:
        os.close(fd)
    delta = load(inputs)
    assert delta.rows[0].fraud == "fraud" and delta.rows[1].fraud == "non-fraud"
    assert delta.groups[0].stratum == "Fraud"  # Fraud takes precedence over gambling.


def test_incomplete_prajval_refused(inputs):
    lines = inputs["labels"].read_bytes().splitlines(keepends=True)
    inputs["labels"].write_bytes(b"".join(lines[:-1]))
    with pytest.raises(r.ReviewError, match="complete both"):
        load(inputs)


@pytest.mark.parametrize("which", ["pool", "scored", "labels", "adjudicated", "gambling"])
def test_protected_paths_checked_before_cohort_reads(inputs, monkeypatch, which):
    inputs[which] = "data/real/forbidden.csv"
    def forbidden(*args):
        pytest.fail("All paths must be checked before cohort loading")
    monkeypatch.setattr(r, "load_cohort", forbidden)
    with pytest.raises(r.ReviewError, match="Protected"):
        load(inputs)


def test_symlinks_for_optional_inputs_and_report_are_refused(inputs, tmp_path, monkeypatch):
    inputs["gambling"].unlink()
    inputs["gambling"].symlink_to(tmp_path / "missing-private-target")
    with pytest.raises(r.ReviewError, match="Symlink"):
        load(inputs)
    report = tmp_path / "linked-report.md"
    report.symlink_to(tmp_path / "missing-report-target")
    monkeypatch.setattr(d, "REPORT", report)
    assert d.main(argv(inputs)) == 1 and not (tmp_path / "missing-report-target").exists()


def test_zero_denominators_are_na_and_wilson_boundary_values(inputs):
    for reviewer in ("prajval", "adjudicated"):
        save_answers(inputs["cohort"], reviewer, [(g, "unsure", "other") for g in inputs["cohort"].groups])
    report = d.render_report(load(inputs))
    assert "Fraud recall: 0/0 (NA (zero denominator))." in report
    assert "NA (zero fraud groups)" in report
    assert "| pooled | 0/0 (NA (zero denominator))" in report
    assert d.wilson(0, 0) is None
    assert d.wilson(18, 18)[0] == pytest.approx(0.8241207763533424)
    assert d.wilson(17, 18)[0] == pytest.approx(0.742426992181274)
    assert d.wilson(16, 18)[0] == pytest.approx(0.672002348680244)
