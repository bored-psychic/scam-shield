import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "tests"))
cases = {}
_installed = False

# Exact, case-sensitive regex: (?<!\w)updated -?[0-9]+ (?:min|h|days?|months|years) ago(?!\w)
# _updated emits h/days; min is explicitly covered, as are _ago's day/months/years
# only when prefixed by "updated". Bare registration/certificate ages stay intact.
RELATIVE_AGE = re.compile(r"(?<!\w)updated -?[0-9]+ (?:min|h|days?|months|years) ago(?!\w)")
RELATIVE_AGE_TOKEN = "<relative-list-age>"


# Deliberate copy changes after the reference was captured: an exact string equal to a new line is read as the old line, so every other byte is
# still compared. Same table as test_contracts.CT08_ADVICE_RENAMES; add an entry only for a reviewed copy change.
COPY_RENAMES = {
    # 2026-12-08: the third Suspicious advice line told people to ask someone before acting (project rule 10).
    "Do not pay, share details or install anything the message asks for.": "If you're unsure, ask someone you trust before acting.",
}


def normalise_relative_age(value):
    """Copy JSON values, replacing only the exact relative list-age phrase (and mapping a renamed copy line back, COPY_RENAMES)."""
    if isinstance(value, str):
        return RELATIVE_AGE.sub(RELATIVE_AGE_TOKEN, COPY_RENAMES.get(value, value))
    if isinstance(value, list):
        return [normalise_relative_age(item) for item in value]
    if isinstance(value, dict):
        return {key: normalise_relative_age(item) for key, item in value.items()}
    return value


def report_digest(report):
    import hashlib

    data = json.dumps(normalise_relative_age(report), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()

def pytest_collection_modifyitems():
    install_capture()


def install_capture():
    global _installed
    if _installed:
        return
    _installed = True
    import test_contracts as contracts
    import test_demo as demo
    import tricky_inputs
    from shield import config

    contract_run = contracts.run
    check = contracts.check
    demo_run = demo.run
    input_reader = contracts.inputs

    def run_contract(cap):
        # Ordinary contract tests must still exercise the app's current mode.
        if getattr(config, "ENGLISH_ONLY", False):
            return contract_run(cap)
        seen = {}
        source = []

        def inputs():
            items = input_reader()
            source.extend(items)
            return items

        def capture(text, raw, report):
            if raw.get("sender") is None and text not in seen:
                seen[text] = report.model_dump(mode="json", exclude={"meta": {"ms"}})
            return check(text, raw, report)

        contracts.inputs, contracts.check = inputs, capture
        try:
            result = contract_run(cap)
        finally:
            contracts.inputs, contracts.check = input_reader, check
        cases[f"contract_cap_{cap}"] = {
            "counts": dict(Counter(kind for kind, _, _ in source)),
            "rows": [[kind, name, seen[text]] for kind, name, text in source],
        }
        assert {x["id"] for x in tricky_inputs.INPUTS} == {name for kind, name, _ in source if kind == "tricky"}
        return result

    def run_demo():
        entries, rows = demo_run()
        if not getattr(config, "ENGLISH_ONLY", False):
            cases["demo"] = [[row["id"], row["report"].model_dump(mode="json", exclude={"meta": {"ms"}})] for row in rows]
        return entries, rows

    contracts.run = run_contract
    demo.run = run_demo


def compact(captured):
    result = {}
    for group, data in captured.items():
        rows = data if group == "demo" else data["rows"]
        result[group] = {"counts": {} if group == "demo" else data["counts"],
                         "rows": [list(row[:-1]) + [report_digest(row[-1])] for row in rows]}
    return result


def text_head():
    """The reference head for the head this process loaded (config.text_head_choice), never the environment variable: since D51 an unset
    SHIELD_TEXT_HEAD loads RoBERTa. email_reference.json names MuRIL "default" (recorded when MuRIL was the default) and the TF-IDF head
    "baseline". RoBERTa did not exist at the pre-email reference commit, so its reference is its own file, roberta_reference.json, captured on the
    current code by capture_roberta_reference.py (2026-12-09)."""
    from shield import config
    kind = config.text_head_choice()[0]
    return {config.MURIL_KIND: "default", config.ROBERTA_KIND: "roberta", config.TEXT_MODEL_KIND: "baseline"}[kind]


def reference_path(head):
    return Path(__file__).with_name("roberta_reference.json" if head == "roberta" else "email_reference.json")


def assert_reference():
    head = text_head()
    reference = json.loads(reference_path(head).read_text())
    actual = compact(cases)
    expected = reference["heads"][head]
    # Reviewed behaviour changes after the reference (email_reference_reviewed.json): one Report digest per (group, row name), each read before it was
    # recorded. The row is still compared byte for byte, against the reviewed digest instead of the old one.
    reviewed = json.loads(Path(__file__).with_name("email_reference_reviewed.json").read_text())["heads"].get(head, {})
    for group, rows in reviewed.items():
        for row in expected[group]["rows"]:
            if row[-2] in rows:   # the row name (contract rows are [kind, name, digest], demo rows [id, digest])
                row[-1] = rows[row[-2]]["digest"]
    assert actual == expected, "Non-email Report bytes/case coverage differ from the pre-email reference; do not regenerate it to pass."
    total = sum(len(group["rows"]) for group in actual.values())
    print(f"Golden {head}: {total} Reports identical to {reference['base_commit']} "
          "(only meta.ms excluded and relative list-age phrases normalised)")
