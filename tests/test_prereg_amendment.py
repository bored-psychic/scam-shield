"""The amendment is fixed verbatim; the original pre-registration is frozen."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).absolute().parents[1]


def test_amendment_is_verbatim_and_ordered():
    path = ROOT / "docs/plans/sms_v2_prereg_amendment_1.md"
    assert path.is_file()
    payload = path.read_bytes()
    assert payload == (ROOT / "tests/fixtures/sms_v2_prereg_amendment_1.md").read_bytes()
    assert re.findall(rb"^- M([1-8]) ", payload, re.MULTILINE) == [str(i).encode() for i in range(1, 9)]
    assert b"Wilson 95% lower bound >= 0.70" in payload
    assert b"Promotional never overrides a fraud flag" in payload


def test_original_prereg_is_byte_identical_to_head():
    result = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:docs/plans/sms_v2_prereg.md"],
                            capture_output=True, check=True)
    assert (ROOT / "docs/plans/sms_v2_prereg.md").read_bytes() == result.stdout
