"""The real-message gate v2: test-batch intake, tripwire, size check, freeze and once-only scoring. Everything is invented and lives in a
temporary project (its own git repo); nothing here touches data/real/ or loads a model."""
import csv, hashlib, io, json, os, random, re, socket, subprocess, sys
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import intake_batch
import intake_real as I
import label_real
import real_gate_v2 as G
import realguard
from shield.core.lang import NON_ENGLISH_LANGS

MOBILE, CONTACT = "+919812345670", "Zubeida Farzandi"
GENUINE = [
    "Your electricity bill for October is ready. Please view it in the supplier portal before the due date.",
    "The library book you reserved has arrived and will be held at the front desk until Saturday evening.",
    "Reminder: your dentist appointment is tomorrow at ten in the morning. Call the clinic to reschedule.",
    "Grandma says the mango pickle is finished, bring the big glass jar when you visit this weekend.",
]
SCAM = [
    "Congratulations you won a lottery of ten lakh rupees. Send the processing fee today to claim your prize money.",
    "Your parcel is held by customs officers. Pay the clearance charge now at http://parcel-clear.example.invalid/pay",
]
HINDI = "आपका खाता बंद कर दिया जाएगा, तुरंत अपनी जानकारी भेजें वरना सेवा रुक जाएगी।"
TEMPLATE = "Rs {} spent on your travel card at the metro station kiosk. Available balance is shown in the app."
IN_V1 = "Your gas cylinder booking is confirmed and the delivery agent will visit during daytime hours this week."
IN_POOL = "Dear member your gymnasium subscription of 1200 rupees expires on 14 November, renew at the reception counter."
IN_TRAIN = "Free entry in a weekly competition to win cricket final tickets, text the word PLAY to join the draw now."
IN_REGISTRY = "Water supply to your block will be interrupted on Friday morning for maintenance of the overhead tank."
MESSAGES_IN_BATCH = GENUINE + SCAM + [HINDI] + [TEMPLATE.format(n) for n in (111, 222, 333, 444, 555)]
SECRETS = GENUINE + SCAM + [HINDI, IN_V1, IN_POOL, IN_TRAIN, IN_REGISTRY]


def write_xml(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f'<sms type="{t}" address={quoteattr(a)} contact_name={quoteattr(c)} body={quoteattr(b)} />' for a, c, b, t in rows)
    path.write_text(f'<?xml version="1.0" encoding="UTF-8"?><smses count="{len(rows)}">{body}</smses>', encoding="utf-8")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def rows_of(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git(root, *args, date=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    if date:
        env["GIT_COMMITTER_DATE"] = date
    subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)


def make_world(root):
    """A project with a frozen v1 test file, a pool, a training file, a committed pre-registration and the phone_4 export."""
    real = root / "data" / "real"
    v1 = [{"id": "R1", "text": IN_V1, "source": "phone_1", "group_id": "Gv1", "source_row_hash": realguard.norm_key(IN_V1)}]
    write_csv(real / "real_test_v1.csv", v1)
    pool = [{"id": "R2", "text": IN_POOL, "source": "phone_2", "group_id": "Gpool", "source_row_hash": realguard.norm_key(IN_POOL)}]
    write_csv(root / "data" / "collected" / "phones" / "pool.csv", pool)
    write_csv(root / "data" / "final" / "messages.csv", [{"text": IN_TRAIN, "split": "train"}, {"text": "An unrelated line about a cat on a mat.", "split": "val"}])
    registry_key = I.key_hash(I.group_key(I.mask(IN_REGISTRY)))   # a TEST group's message that is not among the stored v1 rows
    (real / "freeze_manifest.json").write_text(json.dumps({"test_group_ids": ["Gv1"], "pool_group_ids": ["Gpool"], "test_key_hashes": [registry_key],
                                                           "test_sha256": sha(real / "real_test_v1.csv"), "test_rows": 1, "pool_rows_at_freeze": 1,
                                                           "frozen_utc": "2026-10-30T00:00Z"}), encoding="utf-8")
    sms = [("AX-HDFCBK", "(Unknown)", t, "1") for t in MESSAGES_IN_BATCH]
    sms += [("AX-HDFCBK", "(Unknown)", GENUINE[0], "1")]                                   # exact duplicate
    sms += [("AX-HDFCBK", "(Unknown)", t, "1") for t in (IN_V1, IN_REGISTRY, IN_TRAIN)]
    sms += [("AX-HDFCBK", "(Unknown)", IN_POOL.replace("1200", "1500").replace("14", "19"), "1")]
    sms += [("AX-HDFCBK", "(Unknown)", "This one was sent by the owner, not received.", "2")]
    sms += [(MOBILE, CONTACT, f"Hello it is {CONTACT} here, ring me on {MOBILE} about the badminton court booking.", "1")]
    write_xml(real / "raw" / "phone_4.xml", sms)
    model = root / "models" / "fake.bin"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"weights")
    prereg = root / "reports" / "real_gate_v2_prereg.md"
    prereg.parent.mkdir(parents=True)
    prereg.write_text(f"# prereg\n\n| artefact | path | SHA-256 |\n|---|---|---|\n| fake | `models/fake.bin` | `{sha(model)}` |\n", encoding="utf-8")
    (root / ".gitignore").write_text("data/\nmodels/\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "reports", ".gitignore")
    git(root, "commit", "-q", "-m", "prereg", date="2026-01-01T00:00:00Z")
    return root


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "MIN_GENUINE_GROUPS", 3)
    monkeypatch.setattr(G, "MIN_SCAM_GROUPS", 2)   # the registered value is 0 (2026-12-12); these small worlds still exercise the minimum's mechanism
    return make_world(tmp_path / "project")


def intake(root, *names):
    return intake_batch.run_batch([f"data/real/raw/{n}" for n in (names or ("phone_4.xml",))], root)


def label_all(root, scam_words=("lottery", "customs"), skip_words=("badminton",)):
    """Fill the sheet as the owner would."""
    path = G.Paths(root).sheet
    rows = rows_of(path)
    for r in rows:
        t = r["example_1"]
        r["label"] = "scam" if any(w in t for w in scam_words) else "skip" if any(w in t for w in skip_words) else "genuine"
    I.atomic_write(path, I.csv_text(I.BATCH_SHEET_COLS, rows))


def ordered(root):
    """--make-order, then the commit of the pre-registration it appends to."""
    order = G.make_order(G.Paths(root))
    git(root, "commit", "-q", "-am", "order", date="2026-01-02T00:00:00Z")
    return order


def ready(root):
    intake(root)
    ordered(root)
    label_all(root)
    G.freeze(G.Paths(root), allow_open_names=True)
    return G.Paths(root)


def fake_engine(roberta=("lottery", "customs"), muril=("lottery", "customs", "electricity")):
    def factory(root):
        def head(words):
            def score(text):
                lang = G.detect_lang(text)
                if lang in NON_ENGLISH_LANGS:
                    return "cant_judge", lang
                return ("likely_scam" if any(w in text for w in words) else "no_warning_signs"), lang
            return score
        return {"roberta": head(roberta), "muril": head(muril)}
    return factory


def run_final(P, **kw):
    kw.setdefault("engine_factory", fake_engine())
    kw.setdefault("env", {})
    return G.final(P, **kw)


def assert_no_text(*blobs):
    for blob in blobs:
        for t in SECRETS:
            assert t[:30] not in blob
        assert CONTACT not in blob and MOBILE[-10:] not in blob


def untouched(root):
    return {p: sha(p) for p in (root / "data" / "real" / "real_test_v1.csv", root / "data" / "real" / "freeze_manifest.json",
                                root / "data" / "collected" / "phones" / "pool.csv", root / "data" / "final" / "messages.csv")}


def test_registered_constants():
    # amended 2026-12-12: no scam minimum, no recall criterion; the genuine minimum, the false-alarm margin and both floors are as registered
    assert (G.MIN_GENUINE_GROUPS, G.MIN_SCAM_GROUPS, G.RECALL_MIN_GROUPS, G.FA_MARGIN, G.FA_FLOOR, G.RECALL_FLOOR) == (300, 0, 30, 0.02, 0.20, 0.85)
    assert not hasattr(G, "RECALL_MARGIN")
    prereg = (ROOT / "reports" / "real_gate_v2_prereg.md").read_text(encoding="utf-8")
    assert len(re.findall(r"^\|[^|]+\|\s*`models/[^`]+`\s*\|\s*`[0-9a-f]{64}`\s*\|", prereg, re.M)) == 5
    assert len(G.ORDER_LINE.findall(prereg)) == 1                                  # the amendment adds no second order line
    amendment = prereg.split("## Amendment of 2026-12-12", 1)[1]
    for phrase in ("nothing has been scored", "recall not measured", "at most MuRIL's + 2.0 percentage points", "dropped for this run",
                   "could pass this gate by missing scams", "roberta_test_v1.md", "leave-one-source-out", "about 97% registered-header SMS",
                   "1,168 of the 1,206", "ordinary phone numbers", "300 English template groups", "20% false-alarm floor stays report-only"):
        assert phrase in amendment or phrase.lower() in amendment.lower(), phrase


def test_intake_drops_overlaps_and_never_touches_the_pool(world, capsys):
    before = untouched(world)
    counts = intake(world)
    out = capsys.readouterr().out
    assert untouched(world) == before
    assert counts["dropped"] == {"overlaps real_test_v1.csv": 2, "overlaps pool.csv": 1, "overlaps a training file": 1, "exact duplicate": 1,
                                 "over the 3-per-group cap": 2, "not a received message (type != 1)": 1}
    assert counts["read"] == counts["kept"] + sum(counts["dropped"].values())
    P = G.Paths(world)
    rows = rows_of(P.test)
    assert list(rows[0]) == I.BATCH_COLS and {r["label"] for r in rows} == {""} and {r["source"] for r in rows} == {"phone_4"}
    assert counts["kept"] == len(rows) == len(GENUINE) + len(SCAM) + 1 + 3 + 1
    assert counts["not_english"] == 1
    assert all(r["source_row_hash"] == realguard.norm_key(r["text"]) for r in rows)
    stored = P.test.read_text(encoding="utf-8") + P.sheet.read_text(encoding="utf-8") + P.review.read_text(encoding="utf-8")
    assert CONTACT not in stored and MOBILE[-10:] not in stored
    assert_no_text(out, P.manifest.read_text(encoding="utf-8"))
    sheet = rows_of(P.sheet)
    assert len(sheet) == len(rows) and "hxxp" in P.sheet.read_text(encoding="utf-8")


def test_labeller_shows_the_registered_rule_and_labels_every_message(world):
    intake(world)
    sheet = G.Paths(world).sheet
    n = len(rows_of(sheet))
    out = io.StringIO()
    assert label_real.walk(sheet, 3, io.StringIO("g" * n), out) == "done"
    assert "promotional spam and genuine alerts are NOT scam" in out.getvalue()
    assert "src/real_gate_v2.py --freeze" in out.getvalue() and "--allow-unlabelled" not in out.getvalue()
    assert {r["label"] for r in rows_of(sheet)} == {"genuine"}


def test_rerun_keeps_labels_and_a_top_up_needs_every_file(world):
    intake(world)
    label_all(world)
    raw = world / "data" / "real" / "raw"
    write_xml(raw / "test_v2" / "phone_5.xml", [("AX-AIRTEL", "(Unknown)", "Your broadband technician will reach between two and four this afternoon.", "1")])
    with pytest.raises(I.Stop, match="pass every file"):
        intake_batch.run_batch(["data/real/raw/test_v2/phone_5.xml"], world)
    counts = intake_batch.run_batch(["data/real/raw/phone_4.xml", "data/real/raw/test_v2/phone_5.xml"], world)
    sheet = rows_of(G.Paths(world).sheet)
    assert counts["labels_carried"] == len(sheet) - 1
    assert [r["sources"] for r in sheet if not r["label"]] == ["phone_5:1"]
    write_xml(raw / "phone_2.xml", [("AX-AIRTEL", "(Unknown)", "A message from a phone that is already in the pool file.", "1")])
    with pytest.raises(I.Stop, match="already in"):
        intake(world, "phone_4.xml", "phone_2.xml")


def test_plain_intake_skips_the_batch_and_keeps_its_templates_out_of_the_pool(world, monkeypatch):
    real = world / "data" / "real"
    monkeypatch.setattr(I, "OUT", real / "real_test_v1.csv")      # this world is "the project's own data" for the plain run
    monkeypatch.setattr(I, "CLAUDE", world / "CLAUDE.md")
    monkeypatch.setattr(I, "frozen_hash", lambda: None)
    files = I.discover([real / "raw"])
    assert I.hold_batch_files(files, real / I.BATCH_MANIFEST_NAME, by_number=True) == 1 and not files["xml"]   # before any batch intake
    intake(world)
    twin = TEMPLATE.format(999)
    fresh = "The cobbler has finished repairing your brown shoes, collect them any day after lunch."
    write_xml(real / "raw" / "phone_6.xml", [("AX-HDFCBK", "(Unknown)", twin, "1"), ("AX-HDFCBK", "(Unknown)", fresh, "1")])
    write_xml(real / "raw" / "test_v2" / "phone_7.xml", [("AX-HDFCBK", "(Unknown)", "A held back top up message about a lost umbrella.", "1")])
    sheet = real / "label_me.csv"
    args = dict(inputs=[real / "raw"], out=real / "real_test_v1.csv", review=real / "review_names.csv", report=world / "reports" / "intake.md",
                messages=world / "data" / "final" / "messages.csv", label_file=sheet, names_file=real / "none.txt",
                pool_dir=world / "data" / "collected" / "phones", allow_open_names=True)
    I.run(**args)
    rows = rows_of(sheet)
    assert {r["sources"] for r in rows} == {"phone_6:1"}   # phone_4 and raw/test_v2/ were not read
    for r in rows:
        r["label"] = "genuine"
    I.atomic_write(sheet, I.csv_text(I.LABEL_COLS, rows))
    I.run(**args)
    pooled = [r["text"] for r in rows_of(world / "data" / "collected" / "phones" / "pool.csv")]
    assert pooled == [fresh]   # the batch's template twin was dropped


def test_realguard_refuses_the_batch(world, monkeypatch):
    intake(world)
    P = G.Paths(world)
    row = rows_of(P.test)[0]
    monkeypatch.setattr(realguard, "REAL_DIR", world / "data" / "real")
    monkeypatch.setattr(realguard, "REAL_TEST_PATH", world / "data" / "real" / "real_test_v1.csv")
    monkeypatch.setattr(realguard, "REAL_TEST_V2_PATH", P.test)
    import pandas as pd
    with pytest.raises(realguard.RealDataTripwire):
        realguard.guard_inputs([P.test])
    for frame in (pd.DataFrame({"text": [row["text"]]}), pd.DataFrame({"text_hash": [row["source_row_hash"]]}), pd.DataFrame({"text": [IN_V1]})):
        with pytest.raises(realguard.RealDataTripwire):
            realguard.guard_inputs([], [("train", frame)])
    realguard.guard_inputs([], [("train", pd.DataFrame({"text": ["an ordinary training message"]}))])
    assert realguard.real_hashes() >= {row["source_row_hash"], realguard.norm_key(IN_V1)}


def test_size_check_and_freeze_refusals(world, monkeypatch, capsys):
    intake(world)
    P = G.Paths(world)
    with pytest.raises(I.Stop, match="--make-order"):
        G.size_check(P)
    ordered(world)
    assert G.size_check(P)["unlabelled"] == len(rows_of(P.test))
    with pytest.raises(I.Stop, match="unlabelled"):
        G.freeze(P, True)
    label_all(world)
    capsys.readouterr()
    s = G.size_check(P)
    assert s["met"] and s["scam_groups"] == 2 and s["unsure"] == 1 and s["genuine_groups"] == len(GENUINE) + 1   # Hindi does not count
    assert_no_text(capsys.readouterr().out)
    monkeypatch.setattr(G, "MIN_SCAM_GROUPS", 3)
    with pytest.raises(I.Stop, match="below the minimum"):
        G.freeze(P, True)
    monkeypatch.setattr(G, "MIN_SCAM_GROUPS", 2)
    G.freeze(P, True)
    man = json.loads(P.manifest.read_text())
    assert man["test_sha256"] == sha(P.test) and man["sheet_sha256"] == sha(P.sheet)
    assert {r["label"] for r in rows_of(P.test)} == {"0", "1", "unsure"}
    with pytest.raises(I.Stop, match="second freeze"):
        G.freeze(P, True)
    with pytest.raises(I.Stop, match="frozen"):
        intake(world)


def test_name_review_blocks_the_freeze_until_applied(world):
    intake(world)
    P = G.Paths(world)
    ordered(world)
    label_all(world)
    rid = rows_of(P.test)[0]["id"]
    word = max(re.findall(r"[A-Za-z]{5,}", rows_of(P.test)[0]["text"]), key=len)
    review = [{"id": rid, "token": word, "context": "x", "replace_with": ""}]
    I.write_review(P.review, review)
    with pytest.raises(I.Stop, match="blank"):
        G.freeze(P)
    review[0]["replace_with"] = "<NAME>"
    I.write_review(P.review, review)
    with pytest.raises(I.Stop, match="not applied"):
        G.freeze(P, True)
    intake(world)
    assert "<NAME>" in next(r["text"] for r in rows_of(P.test) if r["id"] == rid)
    G.freeze(P, True)


def test_final_scores_once_and_writes_aggregates_only(world, capsys):
    P = ready(world)
    capsys.readouterr()
    m = run_final(P)
    out = capsys.readouterr().out
    r, mu = m["heads"]["roberta"], m["heads"]["muril"]
    assert (r["fa"], r["recall"], mu["recall"]) == (0.0, 1.0, 1.0) and mu["fa"] > 0
    assert m["a"] and "b" not in m and m["default"] == "roberta" and m["reliable"]
    assert not m["recall_measured"] and m["scam_groups"] == 2
    assert m["primary"] == len(rows_of(P.test)) - 1   # one unsure; the Hindi group is not in the TEST
    assert m["non_english"] == [] and [r["text"] for r in rows_of(P.pool)] == [HINDI]
    report, ledger = P.report.read_text(encoding="utf-8"), P.ledger.read_text(encoding="utf-8")
    assert "| **all** | | 0 | 0 | 0 |" in report and "POOL 1 rows in 1 groups" in report
    assert "PASS" in report and len(G.ledger_rows(P)) == 1 and G.STARTED not in ledger and "default RoBERTa" in ledger
    # below 30 scam groups no recall number (the fake heads catch every scam: 100.00%) and no scam row appears in the report, the ledger or on screen
    assert "Recall not measured" in report and "2 English scam template group" in report
    for blob in (report, ledger, out):
        assert "100.00%" not in blob and "| scam |" not in blob and "recall 1" not in blob.lower()
    assert "recall not measured" in ledger and "recall not measured" in out and "(b)" not in ledger and "(b)" not in report
    assert_no_text(out, report, ledger)
    for again in (None, "once more"):
        with pytest.raises(I.Stop):
            run_final(P, again=again)
    P.report.unlink()
    with pytest.raises(I.Stop, match="results already"):
        run_final(P, again="report deleted")
    assert len(G.ledger_rows(P)) == 1


def test_a_crash_before_any_metric_may_be_rerun_and_is_logged(world, capsys):
    P = ready(world)

    def exploding(root):
        def boom(text):
            print(text)
            raise ValueError(text)
        return {"roberta": boom, "muril": boom}
    capsys.readouterr()
    with pytest.raises(I.Stop) as e:
        run_final(P, engine_factory=exploding)
    printed = capsys.readouterr()
    assert "ValueError at row 1" in str(e.value) and e.value.__context__ is None
    assert_no_text(str(e.value), printed.out, printed.err)
    assert not P.report.exists() and len(G.ledger_rows(P)) == 1 and G.STARTED in G.ledger_rows(P)[0]
    with pytest.raises(I.Stop, match="scored once"):
        run_final(P)
    run_final(P, again="crash in the fake head")
    lines = G.ledger_rows(P)
    assert len(lines) == 2 and G.STARTED in lines[0] and "crash in the fake head" in lines[1]


def test_a_load_failure_costs_no_ledger_line(world):
    P = ready(world)

    def missing(root):
        raise SystemExit("bundle not found")
    with pytest.raises(SystemExit, match="bundle"):
        run_final(P, engine_factory=missing)
    assert not P.ledger.exists()


def test_final_refusals(world, monkeypatch):
    P = G.Paths(world)
    intake(world)
    ordered(world)
    label_all(world)
    with pytest.raises(I.Stop, match="not frozen"):
        run_final(P)
    G.freeze(P, True)
    with pytest.raises(I.Stop, match="SHIELD_TEXT_HEAD"):
        run_final(P, env={"SHIELD_TEXT_HEAD": "muril"})
    monkeypatch.setattr(G, "MIN_GENUINE_GROUPS", 300)
    with pytest.raises(I.Stop, match="below the minimum"):
        run_final(P)
    monkeypatch.setattr(G, "MIN_GENUINE_GROUPS", 3)

    sheet = P.sheet.read_bytes()
    rows = rows_of(P.sheet)
    rows[0]["label"] = ""
    I.atomic_write(P.sheet, I.csv_text(I.BATCH_SHEET_COLS, rows))
    with pytest.raises(I.Stop, match="unlabelled"):
        run_final(P)
    rows[0]["label"] = "scam" if rows_of(P.test)[0]["label"] != "1" else "genuine"
    I.atomic_write(P.sheet, I.csv_text(I.BATCH_SHEET_COLS, rows))
    with pytest.raises(I.Stop, match="changed after the freeze"):
        run_final(P)
    P.sheet.write_bytes(sheet)

    (world / "models" / "fake.bin").write_bytes(b"other weights")
    with pytest.raises(I.Stop, match="pre-registered file"):
        run_final(P)
    (world / "models" / "fake.bin").write_bytes(b"weights")

    original = P.prereg.read_text(encoding="utf-8")
    P.prereg.write_text(original + "\nedited\n", encoding="utf-8")
    with pytest.raises(I.Stop, match="uncommitted"):
        run_final(P)
    git(world, "commit", "-q", "-am", "late change", date="2099-01-01T00:00:00Z")
    with pytest.raises(I.Stop, match="after the labelled file was frozen"):
        run_final(P)
    assert not P.ledger.exists() and not P.report.exists()


def synthetic_results(n_genuine, n_scam, fa, missed):
    """rows and results where each head flags `fa[head]` genuine messages and misses `missed[head]` scams; every message its own group."""
    rows = [{"label": "0" if i < n_genuine else "1", "group_id": f"G{i}", "sender_kind": "other"} for i in range(n_genuine + n_scam)]
    results = {}
    for k in G.HEADS:
        flagged = [i < fa[k] if i < n_genuine else i - n_genuine >= missed[k] for i in range(n_genuine + n_scam)]
        results[k] = [("suspicious" if f else "promotional", "en") for f in flagged]
    return rows, results


@pytest.mark.parametrize("fa_r,missed_r,a,default", [
    (2, 0, True, "roberta"),          # level with MuRIL: pass
    (11, 0, True, "roberta"),         # +1.8 pp: pass
    (12, 5, True, "roberta"),         # exactly +2.0 pp: the tie at the margin passes
    (13, 5, False, "muril"),          # +2.2 pp: fail
    (12, 100, True, "roberta"),       # misses every scam and still passes: recall is no part of the decision (the limitation the report states)
    (13, 0, False, "muril"),          # perfect recall does not rescue a false-alarm rate over the margin
])
def test_decision_boundaries(fa_r, missed_r, a, default):
    rows, results = synthetic_results(500, 100, {"roberta": fa_r, "muril": 2}, {"roberta": missed_r, "muril": 0})
    m = G.evaluate(rows, results)
    assert (m["a"], m["default"]) == (a, default) and "b" not in m
    assert m["recall_measured"]                      # 100 scam groups: recall is only a report-only number here
    c = m["ci"]["roberta"]["fa"]
    assert c[0] <= m["heads"]["roberta"]["fa"] <= c[1]
    diff = m["ci"]["diff"]["fa"]                     # the paired interval of RoBERTa minus MuRIL contains the point difference
    assert diff[0] <= m["heads"]["roberta"]["fa"] - m["heads"]["muril"]["fa"] <= diff[1]


def test_non_english_messages_never_reach_the_primary_numbers_or_the_decision():
    rows, results = synthetic_results(500, 100, {"roberta": 12, "muril": 2}, {"roberta": 5, "muril": 0})   # (a) and (b) exactly on the line
    base = G.evaluate(rows, results)
    # flagged and unflagged, both labels, both a script language and "unknown": all of it would move (a) or (b) if it were counted
    extra = [("hi", "0", "suspicious", "no_warning_signs")] * 40 + [("unknown", "1", "no_warning_signs", "likely_scam")] * 30 \
        + [("hinglish", "0", "cant_judge", "cant_judge")] * 7 + [("hi", "1", "likely_scam", "likely_scam")] * 3
    for i, (lang, label, r_level, m_level) in enumerate(extra):
        rows.append({"label": label, "group_id": f"X{i}", "sender_kind": "other"})
        results["roberta"].append((r_level, lang))
        results["muril"].append((m_level, lang))
    m = G.evaluate(rows, results)
    for key in ("primary", "genuine", "scam", "groups", "genuine_groups", "scam_groups", "recall_measured", "heads", "ci", "a", "default", "reliable", "disagree"):
        assert m[key] == base[key], key
    assert m["scored"] == base["scored"] + len(extra)
    assert m["non_english"] == [{"language": "hi", "label": "genuine", "count": 40, "roberta": 40, "muril": 0},
                                {"language": "hi", "label": "scam", "count": 3, "roberta": 3, "muril": 3},
                                {"language": "hinglish", "label": "genuine", "count": 7, "roberta": 0, "muril": 0},
                                {"language": "unknown", "label": "scam", "count": 30, "roberta": 0, "muril": 30}]


def test_the_report_lists_non_english_messages_apart():
    rows, results = synthetic_results(10, 10, {"roberta": 0, "muril": 0}, {"roberta": 0, "muril": 0})
    rows.append({"label": "0", "group_id": "Xh", "sender_kind": "other"})
    for k in G.HEADS:
        results[k].append(("cant_judge", "hi"))
    split = dict.fromkeys(("test_groups", "counted_groups", "order_position", "order_groups", "moved_groups", "pool_rows", "pool_groups",
                           "later_rows", "later_groups", "unsure_left_out"), 0)
    man = {"prereg_commit": "x", "frozen_utc": "x", "counts": {"read": 21, "kept": 21, "dropped": {}}, "split": split}
    text = G.report_text(G.evaluate(rows, results), man, 0, "x", "x", None)
    assert "| hi | genuine | 1 | 0 | 0 |" in text and "| **all** | | 1 | 0 | 0 |" in text


def test_an_english_cant_judge_stays_in_as_not_flagged():
    rows, results = synthetic_results(10, 10, {"roberta": 0, "muril": 0}, {"roberta": 0, "muril": 0})
    for k in G.HEADS:
        results[k][-1] = ("cant_judge", "en")
    m = G.evaluate(rows, results)
    assert m["primary"] == 20 and m["heads"]["roberta"]["recall"] == pytest.approx(0.9) and m["non_english"] == []


def test_floors_follow_the_default_and_groups_weigh_one():
    rows, results = synthetic_results(10, 10, {"roberta": 3, "muril": 3}, {"roberta": 2, "muril": 2})
    m = G.evaluate(rows, results)
    assert m["default"] == "roberta" and not m["reliable"]   # 30% false alarms, 80% recall
    for r in rows[:3]:
        r["group_id"] = "Gbig"                               # the three flagged genuine messages become one template
    m = G.evaluate(rows, results)
    h = m["heads"]["roberta"]
    assert h["fa"] == pytest.approx(0.3) and h["group_fa"] == pytest.approx(1 / 8)


def fake_manifest():
    split = dict.fromkeys(("test_groups", "counted_groups", "order_position", "order_groups", "moved_groups", "pool_rows", "pool_groups",
                           "later_rows", "later_groups", "unsure_left_out"), 0)
    return {"prereg_commit": "x", "frozen_utc": "x", "counts": {"read": 1, "kept": 1, "dropped": {}}, "split": split}


def report_of(n_genuine, n_scam, fa, missed, kinds=None):
    rows, results = synthetic_results(n_genuine, n_scam, fa, missed)
    for r, kind in zip(rows, kinds or []):
        r["sender_kind"] = kind
    m = G.evaluate(rows, results)
    return m, G.report_text(m, fake_manifest(), 0, "x", "x", None)


def test_size_text_names_the_amended_minimums():
    s = {"genuine_groups": 410, "scam_groups": 4, "mixed_groups": 0, "messages": 1206, "genuine": 1200, "scam": 6, "unsure": 0, "unlabelled": 0}
    text = G.size_lines(s)
    assert "genuine 410 (minimum 300)" in text and "scam 4 (no minimum: recall is not measured)" in text and "minimum 30)" not in text and "minimum 30," not in text


def test_the_registered_minimums_need_300_genuine_groups_and_no_scam(tmp_path, monkeypatch, capsys):
    """The registered MIN_SCAM_GROUPS (0) is not patched here; only the genuine minimum and the cut are scaled down."""
    make_world(tmp_path / "p")
    write_xml(tmp_path / "p" / "data" / "real" / "raw" / "phone_4.xml", [("AX-HDFCBK", "(Unknown)", t, "1") for t in PLAIN + [HINDI]])
    monkeypatch.setattr(G, "TEST_GROUPS", 3)
    monkeypatch.setattr(G, "MIN_GENUINE_GROUPS", 6)
    P = G.Paths(tmp_path / "p")
    intake(P.root)
    order = ordered(P.root)
    set_labels(P, lambda g, t: "genuine" if g in order[:5] else "")      # five genuine groups, no scam group at all
    capsys.readouterr()
    s = G.size_check(P)
    assert not s["complete"] and s["genuine_groups"] == 5 and s["scam_groups"] == 0 and not s["met"]
    assert "scam 0 (no minimum: recall is not measured)" in capsys.readouterr().out
    with pytest.raises(I.Stop, match="TEST is not complete"):
        G.freeze(P, True)                                                  # 3 groups would do for the cut; the genuine minimum of 6 does not
    set_labels(P, lambda g, t: "genuine" if g in order[:6] else "")
    s = G.size_check(P)
    assert s["complete"] and s["met"] and s["genuine_groups"] == 6 and s["scam_groups"] == 0
    man = G.freeze(P, True)
    assert man["sizes"]["scam_groups"] == 0 and man["split"]["test_groups"] == 6 and {r["label"] for r in rows_of(P.test)} == {"0"}
    monkeypatch.setattr(G, "MIN_GENUINE_GROUPS", 300)                      # the registered genuine minimum still stops --final
    with pytest.raises(I.Stop, match="below the minimum"):
        run_final(P)
    assert not P.ledger.exists() and not P.report.exists()


def test_freeze_still_refuses_when_the_genuine_minimum_cannot_be_met(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN[:6], test_groups=3, genuine=300, scam=0)
    ordered(P.root)
    set_labels(P, lambda g, t: "genuine")
    with pytest.raises(I.Stop, match="used up"):
        G.freeze(P, True)


def test_the_report_below_30_scam_groups_says_recall_not_measured_and_prints_no_recall():
    kinds = ["dlt_header"] * 500 + ["mobile_number"] * 6 + ["short_code"] * 4 + ["dlt_header"] * 29
    m, text = report_of(500, 29, {"roberta": 3, "muril": 3}, {"roberta": 10, "muril": 4}, kinds[:529])
    assert not m["recall_measured"] and m["scam_groups"] == 29
    assert "Recall not measured" in text and "29 English scam template group" in text
    # what remains of the scam side is the count; every number a recall could be read from is absent
    for banned in ("precision", "F1 ", "group-level recall", "recall (n scam)", "| scam |", "(b)", "-5.0 pp"):
        assert banned not in text, banned
    assert "not measured" in text.split("## Health floors", 1)[1].split("## Primary", 1)[0]
    assert "recall floor is not evaluated" in text
    # the amended rule and what is measured: both heads' false alarms with intervals, the paired difference, the limitation, the scope
    assert "at most MuRIL's + 2.0 percentage points" in text and "at most +2.0 pp" in text and "Nothing else enters the decision" in text
    assert re.search(r"\| false alarms on genuine messages \| 0\.60% \(.+ to .+\) \| 0\.60% \(.+ to .+\) \| \+0\.00 pp \(.+ to .+\) \| at most \+2\.0 pp \| met \|", text)
    assert "a head could pass this gate by missing scams" in text and "roberta_test_v1.md" in text and "leave-one-source-out" in text
    assert "say nothing about scams sent from ordinary phone numbers" in text
    assert "registered-header SMS 519 (98.1%), phone-number SMS 6 (1.1%), short-code SMS 4 (0.8%) (of 529)" in text
    assert "n/a" not in text.split("false alarms (n genuine) |", 1)[1]                  # no sender row without a genuine message


def test_the_report_with_30_scam_groups_prints_recall_only_as_report_only():
    m, text = report_of(500, 30, {"roberta": 3, "muril": 3}, {"roberta": 10, "muril": 4})
    assert m["recall_measured"] and "Recall not measured" not in text
    assert "Scam recall, report only and not part of the decision" in text and "over 30 English scam template groups" in text
    assert m["default"] == "roberta"
    m2, text2 = report_of(500, 29, {"roberta": 3, "muril": 3}, {"roberta": 10, "muril": 4})
    assert m2["default"] == m["default"]                                  # the same decision with and without recall


def test_the_decision_text_follows_only_the_amended_rule():
    m, text = report_of(500, 100, {"roberta": 13, "muril": 2}, {"roberta": 0, "muril": 0})
    assert m["default"] == "muril" and "**FAIL: the default rolls back to MuRIL" in text and "NOT met" in text
    m, text = report_of(500, 100, {"roberta": 12, "muril": 2}, {"roberta": 100, "muril": 0})
    assert m["default"] == "roberta" and "**PASS: RoBERTa stays the default.**" in text and "(b)" not in text


def test_floors_read_the_recall_floor_only_when_recall_is_measured():
    m, _ = report_of(10, 10, {"roberta": 1, "muril": 1}, {"roberta": 5, "muril": 5})       # 10% false alarms, 50% recall, 10 scam groups
    assert not m["recall_measured"] and m["reliable"] and m["heads"]["roberta"]["floor_recall"] is None and m["heads"]["roberta"]["floor_fa"]
    m, text = report_of(500, 40, {"roberta": 10, "muril": 10}, {"roberta": 20, "muril": 20})   # 2% false alarms, 50% recall, 40 scam groups
    assert m["recall_measured"] and not m["reliable"] and m["heads"]["roberta"]["floor_recall"] is False and "MISSED" in text
    m, _ = report_of(10, 10, {"roberta": 3, "muril": 3}, {"roberta": 0, "muril": 0})
    assert not m["reliable"]                                                                # the false-alarm floor is read either way


def test_network_is_refused():
    with I.no_network():
        with pytest.raises(RuntimeError):
            socket.create_connection(("example.invalid", 443))
        with pytest.raises(RuntimeError):
            socket.getaddrinfo("example.invalid", 443)


def test_the_intake_command_reaches_the_batch_intake_offline(monkeypatch):
    seen = {}

    def stub(paths):
        with pytest.raises(RuntimeError):
            socket.getaddrinfo("example.invalid", 443)
        seen["paths"] = [str(p) for p in paths]
    monkeypatch.setattr(intake_batch, "run_batch", stub)
    monkeypatch.setattr(sys, "argv", ["intake_real.py", "--test-batch", "v2", "--phone", "data/real/raw/phone_4.xml"])
    I.main()
    assert seen["paths"] == ["data/real/raw/phone_4.xml"]
    monkeypatch.setattr(sys, "argv", ["intake_real.py", "--test-batch", "v2", "--phone", "x.xml", "--freeze"])
    with pytest.raises(SystemExit):
        I.main()


# ---------------------------------------------------------------------------------------------------------------- the 400-group split (rules 11 to 17)

WORDS = """amber basket cedar dolphin ember falcon garnet harbour indigo juniper kettle lagoon meadow nectar orchard pebble quartz raven saffron
tulip umbrella violet walnut yarrow zephyr anchor bramble clover drizzle elm fennel glacier hazel ivory jasmine kelp lantern maple nutmeg opal
pepper quill ripple sorrel thistle urchin velvet willow yonder acorn beacon cobalt dune estuary flint grove heron islet jetty knoll lichen""".split()


def sentence(i):
    """An invented message unlike every other one, so each is its own template group."""
    rng = random.Random(f"s{i}")
    return " ".join(rng.sample(WORDS, 14)).capitalize() + "."


PLAIN = [sentence(i) for i in range(24)]
CHEATS = [f"Lottery: {sentence(100 + i)}" for i in range(6)]


def big_world(root, monkeypatch, texts, test_groups=8, genuine=4, scam=2):
    """The world with a batch of `texts` (every one its own template group) and small registered numbers."""
    make_world(root)
    write_xml(root / "data" / "real" / "raw" / "phone_4.xml", [("AX-HDFCBK" if i % 2 else "+919812345671", "(Unknown)", t, "1") for i, t in enumerate(texts)])
    for name, value in (("TEST_GROUPS", test_groups), ("MIN_GENUINE_GROUPS", genuine), ("MIN_SCAM_GROUPS", scam)):
        monkeypatch.setattr(G, name, value)
    intake(root)
    return G.Paths(root)


def set_labels(P, word_of):
    """word_of(group id, text) -> a label word, or '' to leave the message unlabelled."""
    rows = rows_of(P.sheet)
    for r in rows:
        r["label"] = word_of(r["template_group"], r["example_1"])
    I.atomic_write(P.sheet, I.csv_text(I.BATCH_SHEET_COLS, rows))


def usual(gid, text):
    return "scam" if "Lottery" in text else "genuine"


def split_files(P):
    return rows_of(P.test), rows_of(P.pool), rows_of(P.later)


def test_the_registered_split_numbers():
    assert (G.TEST_GROUPS, G.ORDER_SEED) == (400, 20261211)
    prereg = (ROOT / "reports" / "real_gate_v2_prereg.md").read_text(encoding="utf-8")
    assert "400 groups" in prereg and "`20261211`" in prereg and "nothing has been scored" in prereg


def test_the_order_is_balanced_over_the_strata_and_fixed():
    shares = {("1", "dlt_header", "kyc-bank"): 300, ("1", "mobile_number", "other"): 90, ("1", "short_code", "loan"): 10}
    features = {f"G{k}{i:04d}": key for k, (key, n) in enumerate(shares.items()) for i in range(n)}
    order = G.balanced_order(features)
    assert sorted(order) == sorted(features) and order == G.balanced_order(dict(reversed(list(features.items()))))
    assert order != G.balanced_order(features, seed=1)
    for cut in (40, 100, 200):
        seen = Counter(features[g] for g in order[:cut])
        for key, n in shares.items():
            assert abs(seen[key] - cut * n / 400) <= 2, (cut, key)


def test_make_order_writes_ids_only_once_and_needs_a_committed_rule(world, capsys):
    intake(world)
    P = G.Paths(world)
    original = P.prereg.read_text(encoding="utf-8")
    P.prereg.write_text(original + "edit\n", encoding="utf-8")
    with pytest.raises(I.Stop, match="uncommitted"):
        G.make_order(P)
    P.prereg.write_text(original, encoding="utf-8")
    capsys.readouterr()
    order = ordered(world)
    assert_no_text(capsys.readouterr().out, P.order.read_text(encoding="utf-8"))
    rows = rows_of(P.test)
    english = {r["group_id"] for r in rows if G.detect_lang(r["text"]) == "en"}
    assert sorted(order) == sorted(english) and len(english) == len({r["group_id"] for r in rows}) - 1   # not the Hindi group
    assert all(re.fullmatch(r"G[0-9a-f]{8}", line) for line in P.order.read_text().split())
    assert f"SHA-256 `{sha(P.order)}`" in P.prereg.read_text(encoding="utf-8")
    with pytest.raises(I.Stop, match="written once"):
        G.make_order(P)
    P.order.write_text("\n".join(reversed(order)) + "\n")
    with pytest.raises(I.Stop, match="not the order"):
        G.size_check(P)


def test_split_sizes_follow_the_order_and_every_row_is_accounted_for(tmp_path, monkeypatch, capsys):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS + [HINDI])
    order = ordered(P.root)
    assert len(order) == len(PLAIN + CHEATS)
    batch = {r["id"]: r for r in rows_of(P.test)}
    text_of = {r["group_id"]: r["text"] for r in batch.values()}
    assert len(text_of) == len(batch)                                          # the fixture: one message per group
    labelled = set(order[:22]) | set(order[-3:]) | {r["group_id"] for r in batch.values() if r["text"] == HINDI}
    set_labels(P, lambda g, t: usual(g, t) if g in labelled else "")
    s = G.size_check(P)
    assert s["complete"] and s["counted"] >= 8 and s["further"] >= 3
    man = G.freeze(P, True)
    test, pool, later = split_files(P)
    parts = man["split"]
    cut = parts["order_position"]
    assert parts["counted_groups"] == max(8, cut) and parts["moved_groups"] == 0 and cut >= 8
    assert {r["group_id"] for r in test} == set(order[:cut])                   # exactly the start of the order
    first = lambda n: sum("Lottery" in text_of[g] for g in order[:n])
    assert first(cut) >= 2 and (cut == 8 or first(cut - 1) < 2)                # no further than the minimums need
    assert {r["group_id"] for r in pool} == labelled - set(order[:cut])        # labelled further down, and the Hindi group
    assert len(batch) == len(test) + len(pool) + len(later) == parts["batch_rows"]
    assert {g for g in text_of if g not in labelled} == {r["template_group"] for r in later}
    assert {r["text"] for r in later} == {text_of[r["template_group"]] for r in later} and {r["label"] for r in later} == {""}
    assert man["test_sha256"] == sha(P.test) and man["pool_sha256_at_freeze"] == sha(P.pool) and man["order_sha256"] == sha(P.order)
    assert list(pool[0]) == I.POOL_COLS and {r["label"] for r in pool} <= {"0", "1"} and {r["label"] for r in test} <= {"0", "1"}


def test_the_minimums_are_checked_on_the_test_half(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS, test_groups=6, genuine=3, scam=3)
    order = ordered(P.root)
    text_of = {r["group_id"]: r["text"] for r in rows_of(P.test)}
    third = [i for i, g in enumerate(order) if "Lottery" in text_of[g]][2]      # position of the third scam group
    assert third >= 6                                                          # the seed puts it past the 6: the cut must move on
    set_labels(P, lambda g, t: usual(g, t) if g in order[:third] or ("Lottery" in t and g != order[third]) else "")
    s = G.size_check(P)
    assert not s["complete"] and s["position"] == third and s["scam_groups"] == 2 and s["further"] > 0   # five scams labelled, two count: no skipping down
    with pytest.raises(I.Stop, match="unlabelled"):
        G.freeze(P, True)
    set_labels(P, usual)
    man = G.freeze(P, True)
    assert man["split"]["order_position"] == third + 1 and man["sizes"]["scam_groups"] == 3
    assert sum(r["label"] == "1" for r in split_files(P)[0]) == 3 and sum(r["label"] == "1" for r in split_files(P)[1]) == 3


def test_an_unsure_group_is_replaced_by_the_next_in_order(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS, test_groups=8, genuine=1, scam=0)
    order = ordered(P.root)
    set_labels(P, lambda g, t: "skip" if g in (order[0], order[3], order[-1]) else "genuine")
    man = G.freeze(P, True)
    test, pool, later = split_files(P)
    assert man["split"]["order_position"] == 10 and man["split"]["counted_groups"] == 8
    assert sorted(r["group_id"] for r in test if r["label"] == "unsure") == sorted([order[0], order[3]])
    assert order[-1] not in {r["group_id"] for r in test + pool} and man["split"]["unsure_left_out"] == 1 and not later


def test_the_labeller_walks_the_order_and_stops_when_the_test_is_complete(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS, test_groups=5, genuine=1, scam=0)
    order = ordered(P.root)
    out = io.StringIO()
    assert G.label(P, io.StringIO("g" * 100), out) == "done"
    assert {r["template_group"] for r in rows_of(P.sheet) if r["label"]} == set(order[:5])
    assert "--size-check" in out.getvalue() and label_real.order.__module__ == "label_real"
    assert G.size_check(P)["complete"]


def test_a_near_duplicate_outside_the_test_is_moved_into_it(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN, test_groups=5, genuine=1, scam=0)
    order = ordered(P.root)
    rows = rows_of(P.test)
    inside = next(r for r in rows if r["group_id"] == order[0])
    outside = next(r for r in rows if r["group_id"] == order[-1])
    outside["text"] = inside["text"] + " Ok."    # two groups that the grouping kept apart
    outside["source_row_hash"] = realguard.norm_key(outside["text"])
    I.atomic_write(P.test, I.csv_text(I.BATCH_COLS, rows))
    set_labels(P, lambda g, t: "genuine" if g in order[:5] else "")
    s = G.size_check(P)
    assert (s["moved"], s["moved_open"], s["complete"]) == (1, 1, False)
    with pytest.raises(I.Stop, match="rule 15"):
        G.freeze(P, True)
    assert G.label(P, io.StringIO("g"), io.StringIO()) == "done"
    man = G.freeze(P, True)
    test, pool, later = split_files(P)
    assert man["split"]["moved_groups"] == 1 and {r["group_id"] for r in test} == set(order[:5]) | {order[-1]}
    others = pool + later
    assert not {r["group_id"] for r in test} & {r["group_id"] for r in others}  # no group on both sides
    texts = [r["text"] for r in test] + [r["text"] for r in others]
    assert not I.text_pairs(texts, ["t"] * len(test) + ["p"] * len(others), (7, 11))


def test_the_split_check_fails_loudly_on_a_leak():
    row = lambda i, g, t: {"id": i, "group_id": g, "text": t, "source_row_hash": realguard.norm_key(t)}
    a, b = row("1", "Ga", PLAIN[0]), row("2", "Gb", PLAIN[1])
    twin, same_group = row("3", "Gc", PLAIN[0] + " Ok."), row("4", "Ga", PLAIN[2])
    G.assert_split([a, b], [a], [b])
    for bad in (twin, same_group, row("5", "Gd", PLAIN[0])):
        with pytest.raises(I.Stop, match="failed its own check"):
            G.assert_split([a, bad], [a], [bad])


def test_after_the_freeze_the_guard_refuses_the_test_half_and_allows_pool_v2(tmp_path, monkeypatch):
    import pandas as pd
    import pool as pool_loader
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS)
    ordered(P.root)
    set_labels(P, usual)
    G.freeze(P, True)
    test, pool, _ = split_files(P)
    real = P.root / "data" / "real"
    monkeypatch.setattr(realguard, "REAL_DIR", real)
    monkeypatch.setattr(realguard, "REAL_TEST_PATH", real / "real_test_v1.csv")
    monkeypatch.setattr(realguard, "REAL_TEST_V2_PATH", P.test)
    for row in test:
        with pytest.raises(realguard.RealDataTripwire):
            realguard.guard_inputs([], [("train", pd.DataFrame({"text": [row["text"]]}))])
    assert pool
    realguard.guard_inputs([P.pool], [("pool_v2", pd.read_csv(P.pool))])
    with pytest.raises(realguard.RealDataTripwire):
        realguard.guard_inputs([P.later])                                       # still under data/real/
    frame = pool_loader.load_pool(str(P.pool), manifest_path=str(real / "freeze_manifest.json"))
    assert len(frame) == len(pool) and not frame["_real_match"].any()


def test_a_plain_intake_keeps_the_test_half_and_pool_v2_out_of_the_pool(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS)
    root, real = P.root, P.root / "data" / "real"
    ordered(root)
    set_labels(P, usual)
    G.freeze(P, True)
    test, pool, _ = split_files(P)
    monkeypatch.setattr(I, "OUT", real / "real_test_v1.csv")
    monkeypatch.setattr(I, "CLAUDE", root / "CLAUDE.md")
    monkeypatch.setattr(I, "frozen_hash", lambda: None)
    held, again = test[0]["text"], pool[0]["text"]
    fresh = "The cobbler has finished stitching your brown shoes, pick them up any day after lunch."
    assert pool and test
    write_xml(real / "raw" / "phone_6.xml", [("AX-HDFCBK", "(Unknown)", t, "1") for t in (held, held + " Thanks.", again, fresh)])
    sheet = real / "label_me.csv"
    args = dict(inputs=[real / "raw"], out=real / "real_test_v1.csv", review=real / "review_names.csv", report=root / "reports" / "intake.md",
                messages=root / "data" / "final" / "messages.csv", label_file=sheet, names_file=real / "none.txt",
                pool_dir=root / "data" / "collected" / "phones", allow_open_names=True)
    before = sha(P.pool)
    I.run(**args)
    rows = rows_of(sheet)
    for r in rows:
        r["label"] = "genuine"
    I.atomic_write(sheet, I.csv_text(I.LABEL_COLS, rows))
    I.run(**args)
    assert [r["text"] for r in rows_of(root / "data" / "collected" / "phones" / "pool.csv")] == [fresh]
    assert sha(P.pool) == before and "already in pool_v2.csv" in (root / "reports" / "intake.md").read_text(encoding="utf-8")


def test_a_batch_rerun_never_treats_its_own_pool_as_training(world):
    intake(world)
    P = G.Paths(world)
    kept = sha(P.test)
    write_csv(P.pool, [{"text": GENUINE[0]}])        # left by a freeze that stopped half way
    intake(world)
    assert sha(P.test) == kept


def test_final_refuses_an_edited_prereg_or_order(tmp_path, monkeypatch):
    P = big_world(tmp_path / "p", monkeypatch, PLAIN + CHEATS)
    order = ordered(P.root)
    set_labels(P, usual)
    G.freeze(P, True)
    prereg = P.prereg.read_text(encoding="utf-8")
    P.prereg.write_text(prereg + "\nbackdated edit\n", encoding="utf-8")
    git(P.root, "commit", "-q", "-am", "backdated", date="2026-01-03T00:00:00Z")
    with pytest.raises(I.Stop, match="edited after the freeze"):
        run_final(P)
    P.prereg.write_text(prereg, encoding="utf-8")
    git(P.root, "commit", "-q", "-am", "restore", date="2026-01-04T00:00:00Z")
    P.order.write_text("\n".join(order[1:]) + "\n")
    with pytest.raises(I.Stop, match="not the order"):
        run_final(P)
    assert not P.ledger.exists() and not P.report.exists()
