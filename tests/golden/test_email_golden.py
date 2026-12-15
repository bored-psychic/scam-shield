"""Non-email Report byte hashes captured before the email implementation."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import email_golden
from shield import config
from shield.core import router
from shield.links.lists import LinkLists

# Use the reference commit's clock for the original local link-list snapshot.
REFERENCE_LIST_TIME = datetime(2026, 11, 15, 22, 46, 2, tzinfo=timezone.utc)  # c1102a9
# The reference was captured against the local lists in data/final/linklists/ of that time. This run reads them only through Tranco
# ranks (54 registered domains looked up, 26 ranked; no blocklist hit, no top-10k label query, no RDAP / ASN lookup), so the snapshot
# holds those 26 ranks as they were at capture (recovered from the recorded digests) and empty blocklists. Reading the real lists made
# 81 Reports differ after the 2026-11-20 23:01 UTC refresh: only the shown Tranco ranks had moved (BUGS.md).
FROZEN_LISTS = Path(__file__).with_name("linklists")
LEGACY_DEMO = Path(__file__).with_name("legacy_demo_entries.json")


def historical_demo_entries(entries):
    entries = list(entries)
    for position, entry in json.loads(LEGACY_DEMO.read_text(encoding="utf-8")):
        entries.insert(position, entry)
    return entries


def test_non_email_reports_match_pre_email_reference():
    import test_contracts
    import test_demo

    email_golden.install_capture()
    entries = historical_demo_entries(test_demo.load_demo())
    lists = LinkLists(root=FROZEN_LISTS, now=REFERENCE_LIST_TIME)
    # Capture fresh Reports under the reference policy and list freshness.
    with (
        patch.object(config, "ENGLISH_ONLY", False),
        patch.object(router, "load_lists", return_value=lists),
        patch.object(test_demo, "load_demo", return_value=entries),
    ):
        for cap in (False, True):
            test_contracts.run(cap)
        test_demo.run()
    email_golden.assert_reference()
