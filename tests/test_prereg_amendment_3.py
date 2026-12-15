"""Check both fixtures against the independent committed source."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).absolute().parents[1]
AMENDMENT = Path("docs/plans/sms_v2_prereg_amendment_3.md")
FIXTURES = ROOT / "tests/fixtures"


def committed():
    return subprocess.check_output(["git", "show", f"HEAD:{AMENDMENT}"], cwd=ROOT)


def test_frozen_bytes():
    assert (FIXTURES / AMENDMENT.name).read_bytes() == (ROOT / AMENDMENT).read_bytes() == committed()


def test_appendix_json():
    appendix = committed().decode().split("## Appendix A: synthetic examples\n", 1)[1]
    table = appendix.split("|---|---|---|---|---|---|\n", 1)[1]
    expected = []
    for row in table.strip().splitlines():
        identifier, text, fraud, offer, rubric, tests = (c.strip() for c in row.split("|")[1:-1])
        expected.append(dict(id=identifier, text=text, fraud=int(fraud), offer=int(offer),
                             rubric=rubric, tests=tests))
    fixture = json.loads((FIXTURES / "sms_v2_f1_loan_examples.json").read_bytes())
    assert len(expected) == len({r["id"] for r in expected}) == 37
    assert not {"F12", "F13"} & {r["id"] for r in expected}
    assert all(type(r[k]) is int for r in fixture for k in ("fraud", "offer"))
    assert fixture == expected
