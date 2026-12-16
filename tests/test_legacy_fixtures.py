"""Frozen copies of old source files that two tests compare the current code with. The commits are not in this repository (history reset 2026-12-16,
BUGS.md), so the files were copied byte for byte from the pre-reset repository (scam-shield-old; local copy scam-project-archive). Never edit a copy."""
import hashlib
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"
# frozen file: (origin commit, origin path, sha256, git blob id)
FROZEN = {
    "legacy_gambling_content_41ab106.py": ("41ab1064f3093c6290ebd9e403e1dddf4bcc46e4", "src/shield/apps/gambling_content.py",
                                           "1623422b6d73e414fa2cbd746f858e9b3535be08a2092bb91ff461544a861e73", "6859cab1f85edc468f3a83759718e10ba20bb339"),
    "legacy_textprep_06f402e.py": ("06f402e2cb4464f0bce565cb8f07cee8f5d4ad0f", "src/textprep.py",
                                   "af713d790351ea5216c819bfcdd745cf112565af5ee29c800d4c424319734b9c", "ba6ccc02d60d24effefdb3fdb7fcc3aff7600cc0"),
    "legacy_pii_06f402e.py": ("06f402e2cb4464f0bce565cb8f07cee8f5d4ad0f", "src/pii.py",
                              "d82e60330cff5891de52a7ef701c80c8e8349a080a30c2692d1239d6795b503b", "6f9901861e8a81eebd6b65680be42bf74dd60eca"),
    "legacy_url_features_06f402e.py": ("06f402e2cb4464f0bce565cb8f07cee8f5d4ad0f", "src/url_features.py",
                                       "48a4b0fe3020c0d5c7b59b6834fc4e5c6389da97d3c36a4596a354ed1db913d4", "828dafad0e7862a2fb504fcd7f1c599ed8820897"),
}


def test_every_legacy_fixture_is_recorded():
    assert sorted(p.name for p in FIXTURES.glob("legacy_*")) == sorted(FROZEN)


@pytest.mark.parametrize("name", sorted(FROZEN))
def test_frozen_file_is_unchanged(name):
    data = (FIXTURES / name).read_bytes()
    _, _, sha256, blob = FROZEN[name]
    assert hashlib.sha256(data).hexdigest() == sha256
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == blob
