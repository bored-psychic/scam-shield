"""Synthetic-only checks: no experiment imports, original datasets or network."""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("kaggle_prep", Path(__file__).resolve().parents[1] / "src/prepare_kaggle_relabel_v1.py")
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)


def row(i, source="uci_sms_spam", label="1", parent="", split="train"):
    r = dict.fromkeys(p.MAIN_FIELDS, "")
    r.update(text=f"Invented fixture {i}: NA café\r\nsecond line\n", label=label,
        category="other", source=source, is_synthetic="True" if source in p.DERIVED else "False",
        text_hash=f"{i + 1:032x}", cluster_id="fixture_cluster", split=split, translation_of=parent,
        dup_sources=source, language="english")
    return r


def augmented(parent, index, label="1"):
    r = dict.fromkeys(p.AUG_FIELDS, "")
    r.update(orig_id=str(index), parent_hash=parent["text_hash"], cluster_id=parent["cluster_id"],
        text="Invented obfuscated fixture\n", label=label, source="augmented",
        parent_source=parent["source"], parent_is_synthetic=parent["is_synthetic"],
        is_synthetic="True", split=parent["split"])
    return r


def relabel(rows, changes=(0,)):
    return [dict(r, label_orig=r["label"], label_v2="0" if i in changes else r["label"])
            for i, r in enumerate(rows)]


def test_direct_mapping_and_retained_original_labels():
    rows = [row(0), row(1, label="0")]
    audit = relabel(rows)
    direct = p.direct_map(p.MAIN_FIELDS, rows, p.MAIN_FIELDS + ("label_orig", "label_v2"), audit, expected=1)
    out, stats, _, _ = p.lineage(audit, [], [], direct)
    assert out["messages.csv"][0]["label"] == out["messages.csv"][0]["label_v2"] == "0"
    assert out["messages.csv"][0]["label_orig"] == "1"
    assert stats["messages.csv"]["direct_changes"] == 1
    assert rows[0]["label"] == "1"


def test_direct_transitive_translation_and_already_correct():
    a = row(0)
    t = row(1, source="translated_indic", parent=a["text_hash"])
    correct = row(2, source="translated_indic", label="0", parent=a["text_hash"])
    rows = relabel([a, t, correct])
    aug = [augmented(a, 0), augmented(t, 1), augmented(correct, 2, label="0")]
    out, stats, _, issues = p.lineage(rows, aug, [], {0: "0"})
    assert issues == {}
    assert [r["label"] for r in out["messages.csv"]] == ["0", "0", "0"]
    assert [r["label_orig"] for r in out["messages.csv"]] == ["1", "1", "0"]
    assert all(r["label"] == r["label_v2"] for r in out["messages.csv"])
    assert stats["messages.csv"]["actual_child_changes"] == 1
    assert stats["messages.csv"]["already_correct_children"] == 1
    assert stats["messages.csv"]["total_label_changes"] == 2
    assert stats["messages_aug.csv"]["actual_child_changes"] == 2
    assert stats["messages_aug.csv"]["already_correct_children"] == 1
    assert stats["messages_aug.csv"]["transitive_changes"] == 1
    assert [r["label"] for r in aug] == ["1", "1", "0"]


def test_held_out_child_label_correction_without_scoring():
    a = row(0, split="test")
    adv = [augmented(a, 0)]
    out, stats, _, _ = p.lineage([a], [], adv, {0: "0"})
    assert out["messages_adv_test.csv"][0]["label"] == "0"
    assert stats["messages_adv_test.csv"]["actual_child_changes"] == 1


@pytest.mark.parametrize("kind", ["missing", "ambiguous", "conflicting", "cyclic"])
def test_unresolved_lineage_unchanged_and_counted(kind):
    a, b = row(0), row(1)
    t = row(2, source="translated_indic", parent=a["text_hash"])
    rows = [a, b, t]
    if kind == "missing":
        t["translation_of"] = "f" * 32
    elif kind == "ambiguous":
        b["text_hash"] = a["text_hash"]
    elif kind == "conflicting":
        t["parent_hash"] = b["text_hash"]
    else:
        t["translation_of"] = t["text_hash"]
    before = copy.deepcopy(rows)
    out, stats, _, issue = p.lineage(rows, [], [], {0: "0"})
    assert issue[("messages.csv", 2)] == kind
    assert out["messages.csv"][2] == before[2]
    assert stats["messages.csv"]["unresolved_children"] == 1
    assert rows == before


def test_conflicting_position_never_used_as_parent_fallback():
    a, b = row(0), row(1)
    aug = [augmented(a, 1)]
    out, stats, _, issue = p.lineage([a, b], aug, [], {0: "0"})
    assert out["messages_aug.csv"] == aug
    assert issue[("messages_aug.csv", 0)] == "conflicting"
    assert stats["messages_aug.csv"]["unresolved_children"] == 1


def test_unresolved_ancestor_blocks_transitive_change():
    t = row(0, source="translated_indic", parent="e" * 32)
    aug = [augmented(t, 0)]
    out, stats, _, issue = p.lineage([t], aug, [], {})
    assert out["messages_aug.csv"] == aug
    assert issue[("messages_aug.csv", 0)] == "unresolved_ancestor"
    assert stats["messages_aug.csv"]["actual_child_changes"] == 0


@pytest.mark.parametrize("change", ["unknown_source", "private_source", "private_dup", "phone_marker", "missing_translation"])
def test_reject_unknown_or_private_public_origin(change):
    a = row(0)
    if change == "unknown_source":
        a["source"] = "unverified"
    elif change == "private_source":
        a["source"] = "phones_pool"
    elif change == "private_dup":
        a["dup_sources"] = "uci_sms_spam,phones_pool"
    elif change == "phone_marker":
        a["real_group"] = "invented_private_marker"
    else:
        a.update(source="translated_indic", translation_of="e" * 32)
    _, _, parents, issues = p.lineage([a], [], [], {})
    _, bad = p.public_provenance({"messages.csv": [a]}, parents, issues)
    assert bad == 1
    with pytest.raises(p.ProvenanceError):
        p.require_public({"unresolved_public_origin_rows": bad})


def test_unknown_authenticity_does_not_replace_origin_check():
    a = row(0)
    a["provenance"] = "unknown"
    t = row(1, source="translated_indic", parent=a["text_hash"])
    _, _, parents, issues = p.lineage([a, t], [], [], {})
    counts, bad = p.public_provenance({"messages.csv": [a, t]}, parents, issues)
    assert bad == 0
    assert counts["messages.csv"]["provenance_unknown_rows"] == 1


def test_csv_field_bytes_embedded_newlines_and_na(tmp_path):
    path = tmp_path / "fixture.csv"
    rows = [row(0), row(1)]
    rows[0]["note"] = "NA"
    p.write_csv(path, p.MAIN_FIELDS, rows)
    fields, read = p.read_csv(path)
    p.compare_rows(fields, rows, read)
    assert read[0]["note"] == "NA"
    assert read[0]["text"].encode() == rows[0]["text"].encode()
    assert "\r\n" in read[0]["text"]
    assert not p.field_equal("é", "e\u0301")


@pytest.mark.parametrize("field", ["text", "split", "text_hash", "label_orig"])
def test_altered_fields_rejected(field):
    rows = [row(0)]
    audit = relabel(rows)
    audit[0][field] += "altered"
    with pytest.raises(p.IntegrityError):
        p.direct_map(p.MAIN_FIELDS, rows, p.MAIN_FIELDS + ("label_orig", "label_v2"), audit, expected=1)


def test_wrong_counts_and_relabel_direction_rejected():
    rows = [row(0)]
    audit = relabel(rows)
    with pytest.raises(p.IntegrityError):
        p.direct_map(p.MAIN_FIELDS, rows, p.MAIN_FIELDS + ("label_orig", "label_v2"), audit, expected=979)
    rows[0]["label"] = "0"
    audit = relabel(rows, changes=())
    audit[0]["label_v2"] = "1"
    with pytest.raises(p.IntegrityError):
        p.direct_map(p.MAIN_FIELDS, rows, p.MAIN_FIELDS + ("label_orig", "label_v2"), audit, expected=1)


def test_symlink_file_and_ancestor_rejected(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "f.csv").write_text("text,label\nfixture,0\n")
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(p.IntegrityError):
        p.read_csv(link / "f.csv")
    (tmp_path / "filelink").symlink_to(target / "f.csv")
    with pytest.raises(p.IntegrityError):
        p.sha(tmp_path / "filelink")


def test_build_collision_stops_before_input_reads(tmp_path, monkeypatch):
    dest = tmp_path / "existing"
    dest.mkdir()
    sentinel = dest / "sentinel"
    sentinel.write_bytes(b"preserved")
    monkeypatch.setattr(p, "DEST", dest)
    with pytest.raises(FileExistsError):
        p.build()
    assert sentinel.read_bytes() == b"preserved"
    assert list(dest.iterdir()) == [sentinel]


def test_inventory_exactly_five_files_and_stale_hash(tmp_path):
    for name in p.NAMES:
        (tmp_path / name).write_bytes(b"fixture")
    before = p.inventory(tmp_path)
    (tmp_path / "messages.csv").write_bytes(b"changed")
    assert p.inventory(tmp_path) != before
    (tmp_path / "extra").write_bytes(b"extra")
    with pytest.raises(p.IntegrityError):
        p.inventory(tmp_path)


def test_verify_rejects_stale_hash_without_repair(tmp_path, monkeypatch):
    package = tmp_path / "package"
    package.mkdir()
    a = row(0)
    fields = p.MAIN_FIELDS + ("label_orig", "label_v2")
    rows = relabel([a])
    copies, stats, _, _ = p.lineage(rows, [], [], {0: "0"})
    tables = {"messages.csv": (p.MAIN_FIELDS, [a]), "messages_relabel_v1.csv": (fields, rows),
        "messages_aug.csv": (p.AUG_FIELDS, []), "messages_adv_test.csv": (p.AUG_FIELDS, []),
        "split_map.csv": (("text_hash", "split"), [{"text_hash": a["text_hash"], "split": "train"}])}
    for name in p.CSV_NAMES:
        fs = fields if name == "messages.csv" else tables[name][0]
        rs = copies[name] if name != "split_map.csv" else tables[name][1]
        p.write_csv(package / name, fs, rs)
    result = dict(input_sha256={}, direct_changes=1, lineage=stats, provenance={}, unresolved_public_origin_rows=0)
    meta = p.metadata(tables, result, package)
    meta["csv_sha256"]["messages.csv"] = "0" * 64
    (package / "build_meta.json").write_text(json.dumps(meta))
    before = p.inventory(package)
    monkeypatch.setattr(p, "DEST", package)
    monkeypatch.setattr(p, "SPLIT_SHA", p.sha(package / "split_map.csv"))
    monkeypatch.setattr(p, "ROOT", tmp_path)
    (tmp_path / "data/final").mkdir(parents=True)
    (tmp_path / "data/final/split_map.csv").write_bytes((package / "split_map.csv").read_bytes())
    monkeypatch.setattr(p, "local_analysis", lambda: (tables, copies, result))
    with pytest.raises(p.IntegrityError):
        p.verify()
    assert p.inventory(package) == before


def test_isolation_paths_reject_repository_fallback_and_escape(tmp_path):
    repo, external = tmp_path / "repo", tmp_path / "external"
    repo.mkdir()
    external.mkdir()
    for kind in ("src/finetune.py", "data/upload/messages.csv"):
        assert p.contained(external / kind, external, forbidden=repo).is_relative_to(external)
        with pytest.raises(p.IntegrityError):
            p.contained(repo / kind, external, forbidden=repo)
        with pytest.raises(p.IntegrityError):
            p.contained(external / ".." / "repo" / kind, external, forbidden=repo)
    (external / "fallback").symlink_to(repo, target_is_directory=True)
    with pytest.raises(p.IntegrityError):
        p.contained(external / "fallback/src/finetune.py", external, forbidden=repo)


def test_verified_external_public_parent_keeps_label_and_maps_all():
    a = row(0)
    changed_child = row(1, source="translated_indic", parent=a["text_hash"])
    preview_hash = "f" * 32
    unchanged_child = row(2, source="translated_indic", label="0", parent=preview_hash)
    original = [a, changed_child, unchanged_child]
    parents = [dict(parent_id="p00000", parent_hash=a["text_hash"], label="1"),
               dict(parent_id="p00001", parent_hash=preview_hash, label="0")]
    translated = [dict(parents[0], text_hash=changed_child["text_hash"]),
                  dict(parents[1], text_hash=unchanged_child["text_hash"])]
    external, mapping = p.translation_parents(original, translated, parents, {0: "0"})
    out, stats, links, issues = p.lineage(relabel(original), [], [], {0: "0"}, external)
    counts, bad = p.public_provenance({"messages.csv": original}, links, issues,
                                      {("public_translation_parents", 0)})
    assert mapping["mapped_translations"] == 2 and mapping["unresolved_translations"] == 0
    assert mapping["outcomes"] == {"existing_main_parent/changed": 1, "previously_missing_994/unchanged": 1}
    assert out["messages.csv"][1]["label"] == "0"
    assert out["messages.csv"][2] == relabel(original)[2]
    assert stats["messages.csv"]["unresolved_children"] == bad == 0
    assert counts["messages.csv"]["unresolved_public_origin_rows"] == 0


@pytest.mark.parametrize("failure", ["missing_translation", "missing_parent_id", "conflicting_parent_hash", "conflicting_label", "ambiguous_id", "unknown_external_fraud"])
def test_translation_manifest_failures_block_without_guessing(failure):
    a = row(0)
    t = row(1, source="translated_indic", label="0", parent="f" * 32)
    parent = dict(parent_id="p00000", parent_hash="f" * 32, label="0")
    parents = [parent]
    translated = [dict(parent, text_hash=t["text_hash"])]
    if failure == "missing_translation":
        translated = []
    elif failure == "missing_parent_id":
        parents = []
    elif failure == "conflicting_parent_hash":
        translated[0]["parent_hash"] = "e" * 32
    elif failure == "conflicting_label":
        translated[0]["label"] = "1"
    elif failure == "ambiguous_id":
        parents.append(dict(parent))
    else:
        parent["label"] = translated[0]["label"] = t["label"] = "1"
    with pytest.raises(p.IntegrityError):
        p.translation_parents([a, t], translated, parents, {0: "0"})


def test_manifest_projection_omits_text_and_fingerprints_selected_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "ROOT", tmp_path)
    path = tmp_path / "data/external/indic/translated/fixture.csv"
    path.parent.mkdir(parents=True)
    path.write_text("parent_id,parent_hash,label,text\np00000,fixture_hash,0,INVENTED TEXT\n")
    columns = ("parent_id", "parent_hash", "label")
    rows, digest = p.read_projection(path, columns)
    assert set(rows[0]) == set(columns) and "text" not in rows[0]
    path.write_text("parent_id,parent_hash,label,text\np00000,fixture_hash,0,DIFFERENT INVENTED TEXT\n")
    assert p.read_projection(path, columns)[1] == digest
    path.write_text("parent_id,parent_hash,label,text\np00000,fixture_hash,1,INVENTED TEXT\n")
    assert p.read_projection(path, columns)[1] != digest


@pytest.mark.parametrize("relative", ["data/real/never.csv", "data/collected/never.csv", "data/external/indic/phone_archive/never.csv"])
def test_mapping_path_refuses_protected_and_phone_locations_before_read(tmp_path, monkeypatch, relative):
    monkeypatch.setattr(p, "ROOT", tmp_path)
    with pytest.raises(p.IntegrityError):
        p.public_mapping_path(tmp_path / relative)
