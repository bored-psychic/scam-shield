"""The real-message gate v2 (D31 item 3; reports/real_gate_v2_prereg.md). No network. Run from the checkout that holds data/ and models/:

    .venv/bin/python src/real_gate_v2.py --make-order   # ONCE: the fixed order of the English template groups (ids only), SHA-256 into the pre-registration
    .venv/bin/python src/real_gate_v2.py --label        # label down that order until the TEST is complete (src/label_real.py's screen and keys)
    .venv/bin/python src/real_gate_v2.py --size-check   # how far down the order is labelled, and the minimums; loads no model
    .venv/bin/python src/real_gate_v2.py --freeze       # ONCE: TEST -> data/real/real_test_v2.csv (SHA-256), the rest -> pool_v2.csv and label_later_v2.csv
    .venv/bin/python src/real_gate_v2.py --final        # ONCE: both text heads through the app (analyse + to_report), report + ledger line

The batch is made by src/intake_real.py --test-batch v2. The TEST is the start of the fixed order that holds 400 groups (more if the genuine
minimum needs it), plus any group with a near-duplicate of a TEST message (pre-registration rules 11 to 17).
Amended 2026-12-12 (owner decision, from label counts only, before any freeze or score): a FALSE-ALARM-ONLY gate. The minimum is 300 genuine English
template groups and no scam minimum; the one decision rule is RoBERTa's false-alarm rate on genuine messages <= MuRIL's + 2.0 pp; recall is
not part of the decision and, below 30 English scam template groups, is printed nowhere ("recall not measured").
--final refuses: a batch that is not frozen or changed since, unlabelled rows, a TEST below the genuine minimum, a pre-registration committed after the
freeze (or edited), model files other than the pre-registered ones, uncommitted changes under src/, app settings overridden by SHIELD_*, and a
second run. The ledger line is written before the first message is scored, so a crash leaves it as "started"; only then may --again "reason" rerun.
Output holds aggregate numbers only: never message text, a number or a name.
"""
import argparse, contextlib, datetime as dt, hashlib, json, os, random, re, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import numpy as np

import intake_real as intake
import label_real
from neardup import CHECK_SEED, CLUSTER_SEED
import realguard
from shield.core.lang import detect_lang

BATCH_ID = "real-gate-v2"
MIN_GENUINE_GROUPS, MIN_SCAM_GROUPS = 300, 0   # amended 2026-12-12: no scam minimum (the TEST cannot hold 30 scam groups after the overlap drop)
RECALL_MIN_GROUPS = 30                  # below this many English scam template groups the report says "recall not measured" and prints no recall
TEST_GROUPS = 400                       # counted groups in the TEST (rule 12)
ORDER_SEED = 20261211                   # rule 11
ORDER_LINE = re.compile(rf"^Order file `data/real/{re.escape(intake.BATCH_ORDER_NAME)}`.*SHA-256 `([0-9a-f]{{64}})`", re.M)
HEADS = ("roberta", "muril")            # the default (D51) first
NAMES = {"roberta": "RoBERTa", "muril": "MuRIL"}
FA_MARGIN = 0.02                        # the only decision rule (a); the recall criterion (b) was dropped on 2026-12-12
FA_FLOOR, RECALL_FLOOR = 0.20, 0.85     # health floors, report only; the recall floor is read only when recall is measured
SENDER_NAMES = {"dlt_header": "registered-header SMS", "mobile_number": "phone-number SMS", "short_code": "short-code SMS", "other": "other senders"}
RESAMPLES, SEED = 2000, 0
LEVELS = ("likely_scam", "suspicious", "promotional", "no_warning_signs", "cant_judge")
FLAGGED = ("likely_scam", "suspicious")
# SHIELD_* variables that change what the app answers: the gate scores the code's defaults
OVERRIDES = ("SHIELD_TEXT_HEAD", "SHIELD_ENGLISH_ONLY", "SHIELD_FOLD", "SHIELD_URL_ALONE_MAX", "SHIELD_URL_FLAG", "SHIELD_EXACT_BRAND",
             "SHIELD_CRTSH", "SHIELD_LANG_CAP")
LEDGER_HEAD = ("# Real-message gate ledger\n\nOne line per `src/real_gate_v2.py --final` run, written before scoring and completed after it. Never edit. "
               "A rerun is possible only after a run that stopped before any metric, with a reason (last column).\n\n"
               "| UTC | batch | commit | labelled file SHA-256 | settings | result | reason for rerun |\n|---|---|---|---|---|---|---|\n")
STARTED = "started, no metric computed"


class Paths:
    def __init__(self, root=ROOT):
        self.root = Path(root).resolve()
        real = self.root / "data" / "real"
        self.test, self.sheet = real / intake.BATCH_TEST_NAME, real / intake.BATCH_SHEET_NAME
        self.review, self.manifest = real / intake.BATCH_REVIEW_NAME, real / intake.BATCH_MANIFEST_NAME
        self.order, self.later, self.state = real / intake.BATCH_ORDER_NAME, real / intake.BATCH_LATER_NAME, real / intake.BATCH_STATE_NAME
        self.pool = self.root / "data" / "collected" / "phones" / intake.BATCH_POOL_NAME
        self.prereg = self.root / "reports" / "real_gate_v2_prereg.md"
        self.report = self.root / "reports" / "real_gate_v2.md"
        self.ledger = self.root / "reports" / "real_gate_ledger.md"


def now():
    return dt.datetime.now(dt.timezone.utc)


def git(root, *args):
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if p.returncode != 0:
        intake.stop(f"git {args[0]} failed in {root}: {p.stderr.strip()[:200]}")
    return p.stdout.strip()


def prereg_commit(P):
    """(short hash, committer time) of the last commit of the pre-registration; it must be committed and unchanged."""
    rel = str(P.prereg.relative_to(P.root))
    if not P.prereg.exists():
        intake.stop(f"{rel} is missing")
    line = git(P.root, "log", "-1", "--format=%h %ct", "--", rel)
    if not line:
        intake.stop(f"{rel} is not committed")
    if git(P.root, "status", "--porcelain", "--", rel):
        intake.stop(f"{rel} has uncommitted changes")
    h, t = line.split()
    return h, int(t)


def load_batch(P):
    """(manifest, test rows, {message id: 'scam' | 'genuine' | 'skip' | None}). Before the freeze the test file holds the whole batch and must
    list the same messages as the sheet; after it, it holds the TEST half only."""
    man = intake.read_json(P.manifest)
    if not man or not P.test.exists() or not P.sheet.exists():
        intake.stop("no test batch: run src/intake_real.py --test-batch v2 --phone ... first")
    rows = intake.read_rows(P.test)
    labels, sheet = intake.read_label_file(P.sheet)
    by_id = {k.split(".", 1)[-1]: labels.get(k) for k in sheet}
    ids = {r["id"] for r in rows}
    if not (ids <= set(by_id) if man.get("frozen_utc") else ids == set(by_id)):
        intake.stop(f"{P.sheet.name} and {P.test.name} do not list the same messages; rerun the intake")
    return man, rows, by_id


def english_ids(rows):
    return {r["id"] for r in rows if detect_lang(r["text"]) == "en"}


def sizes(rows, labels, english=None):
    """Template groups with at least one English message of each label, and what is still open."""
    english = english_ids(rows) if english is None else english
    of = lambda word: {r["group_id"] for r in rows if r["id"] in english and labels[r["id"]] == word}
    genuine, scam = of("genuine"), of("scam")
    count = Counter(labels[r["id"]] or "blank" for r in rows)
    return {"genuine_groups": len(genuine), "scam_groups": len(scam), "mixed_groups": len(genuine & scam), "messages": len(rows),
            "genuine": count["genuine"], "scam": count["scam"], "unsure": count["skip"], "unlabelled": count["blank"],
            "met": len(genuine) >= MIN_GENUINE_GROUPS and len(scam) >= MIN_SCAM_GROUPS}


def size_lines(s):
    scam_min = f"minimum {MIN_SCAM_GROUPS}" if MIN_SCAM_GROUPS else "no minimum: recall is not measured"
    return (f"English template groups: genuine {s['genuine_groups']} (minimum {MIN_GENUINE_GROUPS}), scam {s['scam_groups']} ({scam_min}); "
            f"{s['mixed_groups']} hold both\nmessages {s['messages']}: genuine {s['genuine']}, scam {s['scam']}, unsure {s['unsure']}, unlabelled {s['unlabelled']}")


def require_ready(s):
    if s["unlabelled"]:
        intake.stop(f"{s['unlabelled']} messages are still unlabelled (src/real_gate_v2.py --label)")
    if not s["met"]:
        intake.stop(f"below the minimum; top up with new consented messages. No score is computed before it is met.\n{size_lines(s)}")


# ---------------------------------------------------------------------------------------------------------------- the fixed order and the split

def by_group(rows):
    out = defaultdict(list)
    for r in rows:
        out[r["group_id"]].append(r)
    return out


def group_bucket(members):
    """The keyword bucket of a group: of its first text by row key, so it never depends on a label or on the file order."""
    return intake.kw_bucket(min((r["text"] for r in members), key=realguard.norm_key))


def balanced_order(features, seed=ORDER_SEED):
    """{group id: stratum} -> every group id once: each stratum shuffled, then the strata interleaved in proportion to their size, so any start
    of the order holds each stratum in about its share."""
    strata = defaultdict(list)
    for g in sorted(features):
        strata[features[g]].append(g)
    keyed = []
    for key in sorted(strata):
        gs = strata[key]
        rng = random.Random(f"{seed}|{'|'.join(map(str, key))}")
        rng.shuffle(gs)
        offset = rng.random()
        keyed += [((i + offset) / len(gs), intake.hkey(g, seed), g) for i, g in enumerate(gs)]
    return [g for _, _, g in sorted(keyed)]


def make_order(P):
    man, rows, _ = load_batch(P)
    if man.get("frozen_utc"):
        intake.stop(f"already frozen on {man['frozen_utc']}")
    prereg_commit(P)   # the rule and its seed are committed before the order exists
    if P.order.exists() or ORDER_LINE.search(P.prereg.read_text(encoding="utf-8")):
        intake.stop(f"the order is written once: {P.order.name} exists or the pre-registration already records one")
    _, sheet = intake.read_label_file(P.sheet)
    priority = {k.split(".", 1)[-1]: label_real.priority(r) for k, r in sheet.items()}
    english = english_ids(rows)
    features = {}
    for g, members in by_group(rows).items():
        if not any(r["id"] in english for r in members):
            continue
        kinds = Counter(r["sender_kind"] for r in members)
        features[g] = (min(priority[r["id"]] for r in members), min(kinds, key=lambda k: (-kinds[k], k)), group_bucket(members))
    if not features:
        intake.stop("no English template group in the batch")
    order = balanced_order(features)
    intake.atomic_write(P.order, "".join(g + "\n" for g in order))
    sha = intake.file_sha256(P.order)
    intake.atomic_write(P.prereg, P.prereg.read_text(encoding="utf-8").rstrip("\n") +
                        f"\n\nOrder file `data/real/{P.order.name}`: {len(order)} group ids, seed {ORDER_SEED}, SHA-256 `{sha}`.\n")
    print(f"order written: {len(order)} English template groups in {len(set(features.values()))} strata -> data/real/{P.order.name}\nsha256 {sha}")
    print(f"next: commit {P.prereg.relative_to(P.root)} (before --freeze), then --label")
    return order


def load_order(P):
    """The group ids in the pre-registered order; the file must be the one whose hash the pre-registration records."""
    recorded = ORDER_LINE.findall(P.prereg.read_text(encoding="utf-8")) if P.prereg.exists() else []
    if not P.order.exists() and not recorded:
        intake.stop("no order yet: run --make-order first")
    if len(recorded) != 1 or not P.order.exists() or intake.file_sha256(P.order) != recorded[0]:
        intake.stop(f"data/real/{P.order.name} is missing or is not the order the pre-registration records")
    return P.order.read_text(encoding="utf-8").split()


class Split:
    """The pre-registered cut over one batch. The language of each message and the near-duplicate pairs are computed once: texts do not change
    while labels do."""
    def __init__(self, rows, order):
        self.rows, self.groups = rows, by_group(rows)
        self.english = english_ids(rows)
        self.order = [g for g in order if any(r["id"] in self.english for r in self.groups.get(g, ()))]
        self._near = None

    def near(self):
        """{group: groups holding a near-duplicate of one of its messages}."""
        if self._near is None:
            owners = [r["group_id"] for r in self.rows]
            self._near = defaultdict(set)
            for i, j in intake.text_pairs([r["text"] for r in self.rows], owners, (CLUSTER_SEED, CHECK_SEED)):
                self._near[owners[i]].add(owners[j])
                self._near[owners[j]].add(owners[i])
        return self._near

    def done(self, labels, g):
        return all(labels.get(r["id"]) for r in self.groups[g])

    def plan(self, labels):
        """prefix: the start of the order that is labelled, up to the cut. complete: the TEST is decided. moved: the groups rule 15 adds."""
        prefix, counted, genuine, scam = [], 0, 0, 0
        met = lambda: genuine >= MIN_GENUINE_GROUPS and scam >= MIN_SCAM_GROUPS
        cut = False
        for g in self.order:
            if not self.done(labels, g):
                break
            prefix.append(g)
            words = {labels[r["id"]] for r in self.groups[g] if r["id"] in self.english}
            counted += bool(words & {"genuine", "scam"})
            genuine += "genuine" in words
            scam += "scam" in words
            if counted >= TEST_GROUPS and met():
                cut = True
                break
        exhausted = len(prefix) == len(self.order)
        complete = cut or (exhausted and met())
        moved, todo = set(), list(prefix) if complete else []
        start = set(prefix)
        while todo:
            for h in self.near().get(todo.pop(), ()):
                if h not in start and h not in moved:
                    moved.add(h)
                    todo.append(h)
        return {"prefix": prefix, "counted": counted, "exhausted": exhausted, "complete": complete, "moved": sorted(moved),
                "moved_open": sorted(g for g in moved if not self.done(labels, g)), "test": start | moved}

    def to_label(self, labels):
        """The groups the labeller walks, in order: everything the TEST is already known to need."""
        p = self.plan(labels)
        if p["complete"]:
            return p["prefix"] + p["moved"]
        uncounted = len(p["prefix"]) - p["counted"]
        return self.order[:max(len(p["prefix"]) + 1, min(len(self.order), TEST_GROUPS + uncounted))]


def report_progress(split, labels, p):
    s = sizes([r for r in split.rows if r["group_id"] in p["test"]], labels, split.english)
    batch = sizes(split.rows, labels, split.english)
    s.update({k: batch[k] for k in ("messages", "genuine", "scam", "unsure", "unlabelled")})
    s.update(position=len(p["prefix"]), order=len(split.order), counted=p["counted"], moved=len(p["moved"]), moved_open=len(p["moved_open"]),
             complete=p["complete"] and not p["moved_open"],
             further=sum(split.done(labels, g) for g in split.order[len(p["prefix"]):] if g not in p["test"]))
    return s


def progress_lines(s):
    return (f"fixed order: {s['order']} English template groups; labelled without a gap down to position {s['position']}; "
            f"{s['further']} more labelled further down\n"
            f"TEST so far: {s['counted']} of {TEST_GROUPS} groups labelled genuine or scam; moved in as near-duplicates: {s['moved']} ({s['moved_open']} still to label)\n"
            + size_lines(s))


def size_check(P):
    man, rows, labels = load_batch(P)
    if man.get("frozen_utc"):
        intake.stop(f"already frozen on {man['frozen_utc']}")
    split = Split(rows, load_order(P))
    p = split.plan(labels)
    s = report_progress(split, labels, p)
    print(progress_lines(s))
    if s["complete"]:
        print("TEST complete, minimum MET: next, the name review, then --freeze")
    elif p["exhausted"] and not p["complete"]:
        print("minimum NOT met and the order is used up: nothing can be frozen without a further dated amendment (rule 16)")
    elif p["moved_open"]:
        print(f"label the {len(p['moved_open'])} near-duplicate group(s) rule 15 moves into the TEST (--label)")
    else:
        print("TEST not complete: keep labelling down the order (--label)")
    return s


def label(P, stdin=None, out=None):
    """src/label_real.py's screen and keys, walking the fixed order instead of the biggest groups first, and stopping when the TEST is complete."""
    stdin = stdin or sys.stdin
    man, rows, _ = load_batch(P)
    if man.get("frozen_utc"):
        intake.stop(f"already frozen on {man['frozen_utc']}")
    split = Split(rows, load_order(P))

    def walk_order(sheet_rows, max_bucket):
        mine = defaultdict(list)
        labels = {}
        for r in sheet_rows:
            gid, rid = r["group_id"].split(".", 1)
            mine[gid].append(r)
            labels[rid] = intake.LABEL_WORDS.get((r.get("label") or "").strip().lower())
        return [r for g in split.to_label(labels) for r in sorted(mine[g], key=lambda r: r["group_id"])]

    saved = label_real.order, label_real.BATCH_NEXT_STEPS
    label_real.order = walk_order
    label_real.BATCH_NEXT_STEPS = ("Nothing left to label down the order. Next: .venv/bin/python src/real_gate_v2.py --size-check\n"
                                   "(then data/real/review_names_v2.csv, the intake again if you changed any, and --freeze)")
    try:
        with label_real.key_mode(stdin):
            return label_real.walk(P.sheet, 4, stdin, out)
    except KeyboardInterrupt:
        print("\nstopped; every label so far is already saved.")
        return "quit"
    finally:
        label_real.order, label_real.BATCH_NEXT_STEPS = saved


def check_names(P, rows, allow_open, shared):
    """The name review of the intake: every filled edit must be applied, and none left blank in a row that is written to the TEST or the POOL
    (ids in `shared`) unless allowed."""
    review = intake.read_review(P.review)
    text = {r["id"]: r["text"] for r in rows}
    blank = unapplied = 0
    for (rid, tok), v in review.items():
        if rid not in text:
            continue
        rep = v["replace_with"].strip()
        if not rep:
            blank += rid in shared
        elif rep.upper() not in ("OK", "KEEP") and (rep.upper() == "DROP" or (tok not in rep and re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", text[rid]))):
            unapplied += 1
    if unapplied:
        intake.stop(f"{unapplied} edits in {P.review.name} are not applied yet: rerun the intake with every file of the batch")
    if blank and not allow_open:
        intake.stop(f"{blank} name candidates in {P.review.name} are blank (<NAME> masks, DROP drops the row, ok = not a name), then rerun the intake; "
                    "or --freeze --allow-open-names to keep them as written")
    return blank


def assert_split(rows, test_rows, other_rows):
    """The two sides share no template group, no text and no near-duplicate (a seed the move into the TEST did not use); every row is accounted
    for at most once."""
    ids = [r["id"] for r in test_rows + other_rows]
    if len(ids) != len(set(ids)) or not set(ids) <= {r["id"] for r in rows}:
        intake.stop("the split lists a message twice; nothing was written")
    both = {r["group_id"] for r in test_rows} & {r["group_id"] for r in other_rows}
    same = {r["source_row_hash"] for r in test_rows} & {r["source_row_hash"] for r in other_rows}
    texts = [r["text"] for r in test_rows + other_rows]
    near = intake.text_pairs(texts, ["test"] * len(test_rows) + ["pool"] * len(other_rows), (CHECK_SEED + 1,))
    if both or same or near:
        intake.stop(f"the split failed its own check ({len(both)} groups on both sides, {len(same)} texts on both, {len(near)} near-duplicate pairs "
                    "across it); nothing was written")


def pool_row(r, word, priority, bucket):
    """One row of pool_v2.csv, in pool.csv's columns (src/pool.py reads them; its language codes are the script-based ones)."""
    return {**{c: r.get(c, "") for c in intake.POOL_COLS}, "label": {"scam": "1", "genuine": "0"}[word], "language": intake.script_language(r["text"]),
            "category": "unspecified", "overlap": False, "label_priority": priority, "kw_bucket": bucket}


def freeze(P, allow_open_names=False):
    man, rows, labels = load_batch(P)
    if man.get("frozen_utc"):
        intake.stop(f"already frozen on {man['frozen_utc']}; a second freeze is refused")
    split = Split(rows, load_order(P))
    p = split.plan(labels)
    s = report_progress(split, labels, p)
    if not p["complete"]:
        if p["exhausted"]:
            intake.stop(f"below the minimum and the order is used up: nothing is frozen without a further dated amendment (rule 16)\n{progress_lines(s)}")
        open_next = sum(not labels[r["id"]] for r in split.groups[split.order[len(p["prefix"])]])
        intake.stop(f"the TEST is not complete: {open_next} messages of the next group down the order are unlabelled (--label)\n{progress_lines(s)}")
    if p["moved_open"]:
        n = sum(not labels[r["id"]] for g in p["moved_open"] for r in split.groups[g])
        intake.stop(f"{n} messages in near-duplicate groups of the TEST are unlabelled (rule 15; --label)")

    test = p["test"]
    later = {g for g in split.groups if g not in test and not split.done(labels, g)}
    test_rows = [r for r in rows if r["group_id"] in test]
    pool_rows = [r for r in rows if r["group_id"] not in test | later and labels[r["id"]] != "skip"]
    later_rows = [r for r in rows if r["group_id"] in later]
    unsure_out = [r for r in rows if r["group_id"] not in test | later and labels[r["id"]] == "skip"]
    t = sizes(test_rows, labels, split.english)
    require_ready(t)   # on the TEST half
    blank_names = check_names(P, rows, allow_open_names, {r["id"] for r in test_rows + pool_rows})
    assert_split(rows, test_rows, pool_rows + later_rows)
    if len(rows) != len(test_rows) + len(pool_rows) + len(later_rows) + len(unsure_out):
        intake.stop("row accounting does not balance; nothing was written")
    commit, committed = prereg_commit(P)
    stamp = now()
    if committed > stamp.timestamp():
        intake.stop("the pre-registration's commit is dated after now; check the clock")

    _, sheet = intake.read_label_file(P.sheet)
    sheet_of = {k.split(".", 1)[-1]: v for k, v in sheet.items()}
    bucket = {g: group_bucket(m) for g, m in split.groups.items()}
    out_pool = [pool_row(r, labels[r["id"]], label_real.priority(sheet_of[r["id"]]), bucket[r["group_id"]]) for r in pool_rows]
    out_later = [{**sheet_of[r["id"]], "text": r["text"]} for r in later_rows]
    registry = (intake.read_json(P.state) or {}).get("keys", {})
    keys_of = lambda part: sorted({h for h, g in registry.items() if g in {r["group_id"] for r in part}}
                                  | {intake.key_hash(intake.group_key(r["text"])) for r in part})
    for r in test_rows:
        r["label"] = {"scam": "1", "genuine": "0", "skip": "unsure"}[labels[r["id"]]]

    # the manifest last: until it says frozen, a rerun of the intake puts the whole batch back
    intake.atomic_write(P.pool, intake.csv_text(intake.POOL_COLS, out_pool))
    intake.atomic_write(P.later, intake.csv_text(intake.BATCH_SHEET_COLS + ["text"], out_later))
    intake.atomic_write(P.test, intake.csv_text(intake.BATCH_COLS, test_rows))
    parts = {"order_groups": len(split.order), "order_position": len(p["prefix"]), "counted_groups": p["counted"], "moved_groups": len(p["moved"]),
             "test_groups": len(test), "test_rows": len(test_rows), "pool_groups": len({r["group_id"] for r in pool_rows}), "pool_rows": len(pool_rows),
             "later_groups": len(later), "later_rows": len(later_rows), "unsure_left_out": len(unsure_out), "batch_rows": len(rows)}
    man.update(frozen_utc=stamp.strftime("%Y-%m-%dT%H:%M:%SZ"), frozen_epoch=int(stamp.timestamp()), prereg_commit=commit,
               prereg_sha256=intake.file_sha256(P.prereg), order_sha256=intake.file_sha256(P.order), test_sha256=intake.file_sha256(P.test),
               sheet_sha256=intake.file_sha256(P.sheet), pool_sha256_at_freeze=intake.file_sha256(P.pool), test_key_hashes=keys_of(test_rows),
               pool_key_hashes=keys_of(pool_rows), sizes=t, split=parts, open_name_candidates=blank_names)
    intake.atomic_write(P.manifest, json.dumps(man, indent=1))
    print(size_lines(t))
    print(f"FROZEN: TEST data/real/{P.test.name}: {parts['test_rows']} rows in {parts['test_groups']} groups (order down to position {parts['order_position']}, "
          f"{parts['moved_groups']} moved in)\nsha256 {man['test_sha256']}")
    print(f"POOL {P.pool.relative_to(P.root)}: {parts['pool_rows']} rows in {parts['pool_groups']} groups; "
          f"label later data/real/{P.later.name}: {parts['later_rows']} rows in {parts['later_groups']} groups; unsure, in neither: {parts['unsure_left_out']} rows")
    print(f"batch rows {parts['batch_rows']} = {parts['test_rows']} + {parts['pool_rows']} + {parts['later_rows']} + {parts['unsure_left_out']}\nnext: --final (once)")
    return man


# ---------------------------------------------------------------------------------------------------------------- scoring

def check_artefacts(P):
    """The model files must be the ones the pre-registration names."""
    table = re.findall(r"^\|[^|]+\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", P.prereg.read_text(encoding="utf-8"), re.M)
    if not table:
        intake.stop("the pre-registration lists no frozen artefact")
    for rel, sha in table:
        path = P.root / rel
        if not path.exists() or intake.file_sha256(path) != sha:
            intake.stop(f"{rel} is missing or is not the pre-registered file")
    return len(table)


def load_engine(root):
    """{head: callable(text) -> (verdict level, language)} through the app's own loaders and pipeline, offline. Both heads are loaded here."""
    from shield import config
    if config.ROOT.resolve() != Path(root).resolve():
        intake.stop(f"the app code ({config.ROOT}) and the data ({root}) are different checkouts; run from the one that holds the data")
    from shield.core import net, router
    from shield.core.report import to_report
    from shield.links.gambling import load_gambling
    from shield.links.lexical import load_url_model
    from shield.links.lists import warm as warm_lists
    from shield.messages.text_head import load_text_model

    def select(kind):
        config.TEXT_HEAD = kind
        config.text_head_choice.cache_clear()
        config.model_versions.cache_clear()
        if config.text_head_choice()[0] != kind:   # MuRIL falls back to the baseline when its bundle is missing: that is not this gate
            intake.stop(f"the {kind} head cannot be loaded: {config.text_head_choice()[2]}")

    config.LIVE_CHECKS = False
    url_model = load_url_model()
    load_gambling()
    warm_lists()
    net.forbid_updates()
    engine = {}
    for kind in HEADS:
        select(kind)
        head = load_text_model()
        config.model_versions()

        def score(text, kind=kind, head=head):
            select(kind)
            res = router.analyse(text, head, url_model, live=False)
            return to_report(text, res, input="message").level.value, res["lang"]
        engine[kind] = score
    return engine


def score_all(engine, rows):
    """{head: [(level, lang)]}. An error is reported by type and position only: its message could quote the text."""
    out = {}
    for kind in HEADS:
        out[kind] = []
        failed = None
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            for i, r in enumerate(rows):
                try:
                    out[kind].append(engine[kind](r["text"]))
                except BaseException as e:   # SystemExit too: the details stay unprinted
                    failed = f"{type(e).__name__} at row {i + 1} of {len(rows)}, {NAMES[kind]}"
                    break
        if failed:
            intake.stop(f"scoring failed ({failed}); no metric was computed. The ledger shows this run as started: rerun with --again \"reason\"")
    return out


def rate(num, den):
    return float(num / den) if den else float("nan")


def group_table(y, flag, gid):
    """Per template group: genuine messages, genuine flagged, scam messages, scam flagged."""
    ids = {g: i for i, g in enumerate(sorted(set(gid)))}
    t = np.zeros((len(ids), 4))
    for label, f, g in zip(y, flag, gid):
        row = t[ids[g]]
        row[2 * label] += 1
        row[2 * label + 1] += f
    return t


def point(t):
    """Message-level and group-level false-alarm rate and recall of a group table (or of a resample of it)."""
    s = t.sum(axis=0)
    share = lambda n, f: float(np.mean(t[t[:, n] > 0, f] / t[t[:, n] > 0, n])) if (t[:, n] > 0).any() else float("nan")
    return {"fa": rate(s[1], s[0]), "recall": rate(s[3], s[2]), "group_fa": share(0, 1), "group_recall": share(2, 3)}


def bootstrap(tables, n=RESAMPLES, seed=SEED):
    """95% percentile intervals over resamples of template groups, the same resamples for both heads (so the differences are paired)."""
    rng = np.random.default_rng(seed)
    m = len(next(iter(tables.values())))
    draws = {k: {x: [] for x in ("fa", "recall", "group_fa", "group_recall")} for k in tables}
    for _ in range(n):
        ix = rng.integers(0, m, m)
        for k, t in tables.items():
            for x, v in point(t[ix]).items():
                draws[k][x].append(v)

    def ci(values):
        v = np.array(values)
        v = v[~np.isnan(v)]
        return (float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))) if len(v) > 20 else (float("nan"), float("nan"))
    out = {k: {x: ci(v) for x, v in d.items()} for k, d in draws.items()}
    out["diff"] = {x: ci(np.array(draws["roberta"][x]) - np.array(draws["muril"][x])) for x in ("fa", "recall")}
    return out


def evaluate(rows, results):
    """Everything the report shows, as numbers. rows: the labelled messages that were scored (unsure ones never are). The primary numbers and the
    decision use English messages only (definition 5); every other message, flagged or not, is counted apart in m["non_english"]."""
    y = np.array([int(r["label"]) for r in rows])
    langs = [np.array([lang for _, lang in results[k]]) for k in HEADS]
    if not np.array_equal(*langs):
        intake.stop("the two heads report different languages; the detector should not depend on the head")
    lang = langs[0]
    keep = lang == "en"
    gid = np.array([r["group_id"] for r in rows])
    kinds = np.array([r["sender_kind"] for r in rows])
    m = {"scored": len(rows), "primary": int(keep.sum()), "scam": int((y[keep] == 1).sum()), "genuine": int((y[keep] == 0).sum()), "groups": len(set(gid[keep])),
         "genuine_groups": len(set(gid[keep & (y == 0)])), "scam_groups": len(set(gid[keep & (y == 1)])),
         "sender_mix": dict(Counter(kinds.tolist())), "heads": {}}
    m["recall_measured"] = m["scam_groups"] >= RECALL_MIN_GROUPS   # below it, no recall number is printed anywhere (report_text, the ledger, stdout)
    flags, tables = {}, {}
    for k in HEADS:
        level = np.array([lvl for lvl, _ in results[k]])
        flag = np.isin(level, FLAGGED)
        flags[k] = flag
        tables[k] = group_table(y[keep], flag[keep], gid[keep])
        h = point(tables[k])
        tp, fp = int((flag & (y == 1) & keep).sum()), int((flag & (y == 0) & keep).sum())
        h.update(tp=tp, fp=fp, precision=rate(tp, tp + fp), f1=rate(2 * tp, tp + fp + m["scam"]))
        h["levels"] = {lab: {lv: int(((level == lv) & (y == v) & keep).sum()) for lv in LEVELS} for lab, v in (("genuine", 0), ("scam", 1))}
        sub = lambda mask: (rate((flag & mask & (y == 0)).sum(), (mask & (y == 0)).sum()), int((mask & (y == 0)).sum()),
                            rate((flag & mask & (y == 1)).sum(), (mask & (y == 1)).sum()), int((mask & (y == 1)).sum()))
        h["subsets"] = {f"sender {s}": sub(keep & (kinds == s)) for s in sorted(set(kinds[keep]))}
        m["heads"][k] = h
    m["ci"] = bootstrap(tables)
    m["non_english"] = [{"language": str(code), "label": label, "count": int(sel.sum()), **{k: int((flags[k] & sel).sum()) for k in HEADS}}
                        for code in sorted(set(lang[~keep])) for label, v in (("genuine", 0), ("scam", 1))
                        for sel in [(lang == code) & (y == v)] if sel.any()]
    r, mu = m["heads"]["roberta"], m["heads"]["muril"]
    m["a"] = bool(r["fa"] <= mu["fa"] + FA_MARGIN + 1e-12)   # the only decision rule; equality passes
    m["default"] = "roberta" if m["a"] else "muril"
    for h in m["heads"].values():
        h["floor_fa"] = bool(h["fa"] <= FA_FLOOR + 1e-12)
        h["floor_recall"] = bool(h["recall"] >= RECALL_FLOOR - 1e-12) if m["recall_measured"] else None   # None = not measured
    d = m["heads"][m["default"]]
    m["reliable"] = d["floor_fa"] and d["floor_recall"] is not False
    m["disagree"] = {lab: {"RoBERTa only": int((flags["roberta"] & ~flags["muril"] & keep & (y == v)).sum()),
                           "MuRIL only": int((flags["muril"] & ~flags["roberta"] & keep & (y == v)).sum())} for lab, v in (("genuine", 0), ("scam", 1))}
    return m


def pct(v):
    return "n/a" if v != v else f"{100 * v:.2f}%"


def with_ci(v, ci):
    return f"{pct(v)} ({pct(ci[0])} to {pct(ci[1])})"


def verdict_line(m):
    return ("PASS: RoBERTa stays the default." if m["default"] == "roberta"
            else "FAIL: the default rolls back to MuRIL (to be recorded as a new decision).")


def recall_note(m):
    """The only thing the report says about scams when recall is not measured: the count of template groups."""
    return (f"**Recall not measured.** The TEST holds {m['scam_groups']} English scam template group(s), fewer than {RECALL_MIN_GROUPS}; "
            "that count is the only scam figure in this report.")


def report_text(m, man, unsure, commit, sha, again):
    meas = m["recall_measured"]
    labs = ("genuine", "scam") if meas else ("genuine",)   # below RECALL_MIN_GROUPS no table shows a scam row: a flagged-scam count is recall
    r, mu, d = m["heads"]["roberta"], m["heads"]["muril"], m["ci"]["diff"]
    L = ["# Real-message gate v2 (phone_4), once-only, false-alarm gate\n",
         f"*{now().strftime('%Y-%m-%d %H:%M')} UTC, commit {commit}, labelled file SHA-256 `{sha}`, pre-registration commit {man['prereg_commit']}, "
         f"frozen {man['frozen_utc']}. Offline link checks (SHIELD_LIVE_CHECKS=0). Aggregates only.*\n",
         "Rule: `reports/real_gate_v2_prereg.md`, amended 2026-12-12 (false-alarm-only gate). Single annotator (no second-labeller kappa recorded).\n",
         "## Verdict\n", f"**{verdict_line(m)}**\n",
         f"Decision rule: RoBERTa stays the default if its false-alarm rate on genuine messages is at most MuRIL's + {100 * FA_MARGIN:.1f} percentage points. "
         "Nothing else enters the decision.\n",
         "| check | RoBERTa | MuRIL | RoBERTa minus MuRIL, paired (95% interval) | limit | result |", "|---|---:|---:|---|---|---|",
         f"| false alarms on genuine messages | {with_ci(r['fa'], m['ci']['roberta']['fa'])} | {with_ci(mu['fa'], m['ci']['muril']['fa'])} "
         f"| {100 * (r['fa'] - mu['fa']):+.2f} pp ({100 * d['fa'][0]:+.2f} to {100 * d['fa'][1]:+.2f}) "
         f"| at most +{100 * FA_MARGIN:.1f} pp | {'met' if m['a'] else 'NOT met'} |\n"]
    if meas:
        L.append(f"Scam recall, report only and not part of the decision: RoBERTa {with_ci(r['recall'], m['ci']['roberta']['recall'])}, "
                 f"MuRIL {with_ci(mu['recall'], m['ci']['muril']['recall'])}, RoBERTa minus MuRIL {100 * (r['recall'] - mu['recall']):+.2f} pp "
                 f"({100 * d['recall'][0]:+.2f} to {100 * d['recall'][1]:+.2f}) over {m['scam_groups']} English scam template groups.\n")
    else:
        L.append(recall_note(m) + "\n")
    L += ["## What this result can and cannot say\n",
          "- The recall criterion was dropped for this run, so a head could pass this gate by missing scams. Recall evidence for RoBERTa remains the "
          "pre-registered public test (`reports/roberta_test_v1.md`) and the leave-one-source-out fold (D31 item 2), not this gate.",
          "- Scope: the false-alarm figures describe the senders that dominate the TEST (counts below, scored messages) and say nothing about scams sent "
          "from ordinary phone numbers.",
          "- Scored messages by sender: " + ", ".join(f"{SENDER_NAMES.get(k, k)} {n} ({100 * n / m['scored']:.1f}%)"
                                                      for k, n in sorted(m["sender_mix"].items(), key=lambda kv: (-kv[1], kv[0])))
          + f" (of {m['scored']}).\n"]
    L += ["## Health floors (report only)\n", "| head | false alarms <= 20% | scam recall >= 85% |", "|---|---|---|"]
    recall_cell = lambda h: "not measured" if h["floor_recall"] is None else f"{'met' if h['floor_recall'] else 'MISSED'} ({pct(h['recall'])})"
    L += [f"| {NAMES[k]}{' (default after the decision)' if k == m['default'] else ''} | {'met' if h['floor_fa'] else 'MISSED'} ({pct(h['fa'])}) "
          f"| {recall_cell(h)} |" for k, h in m["heads"].items()]
    L.append("\n" + (("The default meets both floors." if meas else "The default meets the false-alarm floor; the recall floor is not evaluated, because recall is not measured.")
                     if m["reliable"] else
                     "The default misses a floor: the app is recorded as not yet reliable on real phone messages, and training on real genuine messages "
                     "(splits-v3 POOL) becomes the next work item.") + "\n")
    L.append("## Primary numbers (unit = message; 95% intervals by bootstrap over template groups)\n")
    if meas:
        L += [f"English messages only: {m['primary']} messages in {m['groups']} template groups, {m['genuine']} genuine and {m['scam']} scam.\n",
              "| head | false alarms | scam recall | precision | F1 | group-level false alarms | group-level recall |", "|---|---|---|---:|---:|---|---|"]
        for k, h in m["heads"].items():
            c = m["ci"][k]
            L.append(f"| {NAMES[k]} | {with_ci(h['fa'], c['fa'])} | {with_ci(h['recall'], c['recall'])} | {pct(h['precision'])} | {h['f1']:.3f} "
                     f"| {with_ci(h['group_fa'], c['group_fa'])} | {with_ci(h['group_recall'], c['group_recall'])} |")
    else:
        L += [f"English genuine messages only: {m['genuine']} messages in {m['genuine_groups']} template groups. English scam template groups: "
              f"{m['scam_groups']} (a count only).\n",
              "| head | false alarms | group-level false alarms |", "|---|---|---|"]
        L += [f"| {NAMES[k]} | {with_ci(h['fa'], m['ci'][k]['fa'])} | {with_ci(h['group_fa'], m['ci'][k]['group_fa'])} |" for k, h in m["heads"].items()]
    rows_ne = [row for row in m["non_english"] if row["label"] in labs]
    total = {k: sum(row[k] for row in rows_ne) for k in ("count", *HEADS)}
    L += ["\n## Non-English messages (excluded from the primary numbers and the decision)\n",
          "Every message the app's detector does not call `en`, whatever its verdict. `unknown` = no letters (a bare link or only digits)."
          + ("" if meas else " Genuine messages only, because recall is not measured.") + "\n",
          "| language | true label | count | RoBERTa flagged | MuRIL flagged |", "|---|---|---:|---:|---:|"]
    L += [f"| {row['language']} | {row['label']} | {row['count']} | {row['roberta']} | {row['muril']} |" for row in rows_ne]
    L.append(f"| **all** | | {total['count']} | {total['roberta']} | {total['muril']} |")
    L += ["\n## Report-only extras (English messages)\n",
          f"- Messages labelled unsure, excluded before scoring: {unsure}.",
          f"- Intake: read {man['counts']['read']}, kept {man['counts']['kept']}; dropped: "
          + "; ".join(f"{k} {v}" for k, v in sorted(man["counts"]["dropped"].items())) + ".",
          f"- Name candidates left blank at the freeze: {man.get('open_name_candidates', 0)}.",
          "- Split (rules 11 to 16): TEST {test_groups} template groups ({counted_groups} counted towards the 400; order down to position {order_position} of "
          "{order_groups}; {moved_groups} moved in as near-duplicates). Not scored: POOL {pool_rows} rows in {pool_groups} groups, {later_rows} rows in "
          "{later_groups} groups left to label later, {unsure_left_out} unsure rows outside the TEST.\n".format(**man["split"]),
          "| head | true label | " + " | ".join(LEVELS) + " |", "|---|---|" + "---:|" * len(LEVELS)]
    for k, h in m["heads"].items():
        L += [f"| {NAMES[k]} | {lab} | " + " | ".join(str(h["levels"][lab][lv]) for lv in LEVELS) + " |" for lab in labs]
    if meas:
        L += ["\n| head | subset | false alarms (n genuine) | recall (n scam) |", "|---|---|---|---|"]
        for k, h in m["heads"].items():
            L += [f"| {NAMES[k]} | {name} | {pct(fa)} ({ng}) | {pct(rc)} ({ns}) |" for name, (fa, ng, rc, ns) in h["subsets"].items()]
    else:
        L += ["\n| head | subset | false alarms (n genuine) |", "|---|---|---|"]
        for k, h in m["heads"].items():
            L += [f"| {NAMES[k]} | {name} | {pct(fa)} ({ng}) |" for name, (fa, ng, _, _) in h["subsets"].items() if ng]   # a sender with no genuine message would only show that it has scams
    L.append("\nFlagged by one head only: " + "; ".join(f"{lab}: " + ", ".join(f"{k} {v}" for k, v in m["disagree"][lab].items()) for lab in labs) + ".")
    if again:
        L.append(f"\nRerun reason: {again}")
    return "\n".join(L) + "\n"


def ledger_rows(P):
    text = P.ledger.read_text(encoding="utf-8") if P.ledger.exists() else ""
    return [l for l in text.splitlines() if f"| {BATCH_ID} |" in l]


def final(P, again=None, engine_factory=load_engine, env=None):
    env = os.environ if env is None else env
    man, rows, labels = load_batch(P)
    runs = ledger_rows(P)
    if runs and not again:
        intake.stop(f"{P.ledger.name} already has a {BATCH_ID} line: the batch is scored once. Only a run that crashed before any metric may be rerun, "
                    "with --again \"reason\"")
    if P.report.exists() or any(STARTED not in l for l in runs):
        intake.stop(f"{BATCH_ID} has results already; --again is only for a crash before any metric")
    if again is not None and (not again.strip() or "|" in again or "\n" in again):
        intake.stop("--again needs a one-line reason without '|'")
    if not man.get("frozen_utc"):
        intake.stop("the batch is not frozen (--freeze first)")
    s = sizes(rows, labels)
    require_ready(s)
    if intake.file_sha256(P.test) != man["test_sha256"] or intake.file_sha256(P.sheet) != man["sheet_sha256"]:
        intake.stop("the labelled file or the sheet changed after the freeze")
    _, committed = prereg_commit(P)
    if committed > man["frozen_epoch"]:
        intake.stop("the pre-registration was committed after the labelled file was frozen")
    if intake.file_sha256(P.prereg) != man["prereg_sha256"]:
        intake.stop("the pre-registration was edited after the freeze")
    load_order(P)
    if intake.file_sha256(P.order) != man["order_sha256"]:
        intake.stop("the order file changed after the freeze")
    overridden = [v for v in OVERRIDES if env.get(v)]
    if overridden:
        intake.stop(f"unset {', '.join(overridden)}: the gate scores the app's own settings")
    if git(P.root, "status", "--porcelain", "--untracked-files=no", "--", "src"):
        intake.stop("src/ has uncommitted changes; the gate scores committed code")
    check_artefacts(P)
    os.environ.update(SHIELD_LIVE_CHECKS="0", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    os.environ.pop("SAFE_BROWSING_KEY", None)

    used = [r for r in rows if r["label"] != "unsure"]
    commit = git(P.root, "rev-parse", "--short", "HEAD")
    sha = man["test_sha256"]
    with intake.no_network():
        engine = engine_factory(P.root)   # every file is loaded before the run is logged, so a missing one costs nothing
        stamp = now().strftime("%Y-%m-%dT%H:%MZ")
        line = lambda result: f"| {stamp} | {BATCH_ID} | {commit} | `{sha}` | heads RoBERTa + MuRIL; live=no; n={len(used)} | {result} | {again or ''} |"
        if not P.ledger.exists():
            intake.atomic_write(P.ledger, LEDGER_HEAD)
        before = P.ledger.read_text(encoding="utf-8")
        intake.atomic_write(P.ledger, before + line(STARTED) + "\n")
        m = evaluate(used, score_all(engine, used))
    text = report_text(m, man, len(rows) - len(used), commit, sha, again)
    if any(len(r["text"]) >= 20 and r["text"] in text for r in rows):
        intake.stop("a message text is in the report; nothing was written")
    intake.atomic_write(P.report, text)
    recall = (lambda h: f", recall {pct(h['recall'])}") if m["recall_measured"] else (lambda h: "")
    short = "; ".join(f"{NAMES[k]} false alarms {pct(h['fa'])}{recall(h)}" for k, h in m["heads"].items())
    short += "" if m["recall_measured"] else f"; recall not measured ({m['scam_groups']} scam groups)"
    intake.atomic_write(P.ledger, before + line(f"{short}; (a) {'met' if m['a'] else 'not met'}; default {NAMES[m['default']]}") + "\n")
    print(short)
    print(verdict_line(m))
    print("floors (default): " + ("met" if m["reliable"] else "MISSED: not yet reliable on real phone messages")
          + ("" if m["recall_measured"] else " (false-alarm floor only; recall not measured)"))
    print(f"wrote {P.report.relative_to(P.root)} and one line to {P.ledger.relative_to(P.root)}")
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    step = ap.add_mutually_exclusive_group(required=True)
    step.add_argument("--make-order", action="store_true", help="once: the fixed order of the English template groups; records its SHA-256 in the pre-registration")
    step.add_argument("--label", action="store_true", help="label down the fixed order until the TEST is complete")
    step.add_argument("--size-check", action="store_true", help="how far down the order is labelled, and the minimums; no scores")
    step.add_argument("--freeze", action="store_true", help="once: split into TEST (SHA-256 recorded), pool_v2.csv and label_later_v2.csv")
    step.add_argument("--final", action="store_true", help="once: score both heads, write the report and the ledger line")
    ap.add_argument("--again", metavar="REASON", help="with --final: rerun a run that stopped before any metric")
    ap.add_argument("--allow-open-names", action="store_true", help="with --freeze: keep blank name candidates as written")
    a = ap.parse_args()
    if a.again is not None and not a.final:
        ap.error("--again goes with --final")
    P = Paths()
    if a.make_order:
        make_order(P)
    elif a.label:
        for stream in (sys.stdout, sys.stdin):
            stream.reconfigure(encoding="utf-8")
        label(P)
    elif a.size_check:
        size_check(P)
    elif a.freeze:
        freeze(P, a.allow_open_names)
    else:
        final(P, a.again)


if __name__ == "__main__":
    try:
        main()
    except intake.Stop as e:
        print(e, file=sys.stderr)
        sys.exit(2)
