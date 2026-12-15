#!/usr/bin/env python3
"""Run one owner-only static APK check and save its private projection."""
import os
from pathlib import Path
import re
import sys
import termios

ROOT = Path(__file__).resolve().parents[1]
_FIXED = {
    "saved": "Saved research record.",
    "write_failed": "The analysis finished. The record could not be saved.",
    "projection_refused": "The analysis did not produce a valid research record.",
    "analysis_unavailable": "The file could not be analysed.",
    "input_too_large": "The file exceeds the supported size.",
    "invalid_input": "The file path or upload settings are invalid.",
    "unavailable": "APK research export is disabled.",
    "already_used": "This research invocation already received an upload.",
}


def _prompt():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("A terminal is required")
    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd)
    settings = list(original)
    settings[3] &= ~(termios.ECHO | termios.ECHONL)
    termios.tcsetattr(fd, termios.TCSAFLUSH, settings)
    try:
        print("Absolute path to the app file: ", end="", file=sys.stderr, flush=True)
        path = sys.stdin.buffer.readline(4098)
        print("\nOptional upload settings as JSON (press Enter to omit): ", end="", file=sys.stderr, flush=True)
        metadata = sys.stdin.buffer.readline(4098)
        if (not path.endswith(b"\n") or not metadata.endswith(b"\n")
                or len(path) > 4097 or len(metadata) > 4097):
            raise ValueError("Research input exceeds the limit")
        return os.fsdecode(path[:-1]), metadata[:-1]
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, original)
        print(file=sys.stderr)


def main():
    # These changes are confined to the one-shot launcher and its descendants.
    for name in ("SHIELD_LIVE_CHECKS", "SHIELD_HASH_LOOKUP_ENABLED", "SHIELD_HASH_LIVE_APPROVED"):
        os.environ[name] = "0"
    os.environ.pop("SHIELD_HASH_API_KEY", None)
    sys.path.insert(0, str(ROOT / "src"))
    from shield.apps.apk_research import LEVELS, allowed

    if len(sys.argv) != 1 or not allowed():
        print(_FIXED["unavailable"])
        return 2
    from fastapi.testclient import TestClient
    from shield.api.apk_research import ROUTE, create_app, in_process, parse_metadata
    from shield.apps.apk_research_store import read_input

    try:
        path, settings = _prompt()
        parse_metadata(settings)
        payload = read_input(path)
    except (OSError, ValueError, RecursionError, termios.error):
        print(_FIXED["invalid_input"])
        return 2
    except KeyboardInterrupt:
        print(_FIXED["analysis_unavailable"])
        return 1
    capability = object()
    try:
        with TestClient(in_process(create_app(ROOT, capability), capability), raise_server_exceptions=False) as client:
            reply = client.post(ROUTE, files={
                "apk": ("input.apk", payload, "application/octet-stream"),
                "metadata": (None, settings, "application/json"),
            }).json()
        if (not isinstance(reply, dict) or set(reply) != {"status", "level", "analysis_id"}
                or type(reply["status"]) is not str or reply["status"] not in _FIXED
                or (reply["level"] is not None and reply["level"] not in LEVELS)):
            raise ValueError("Invalid research status")
        identifier = reply["analysis_id"]
        if reply["status"] == "saved":
            if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
                raise ValueError("Invalid research identifier")
        elif identifier is not None:
            raise ValueError("Unexpected research identifier")
    except (Exception, KeyboardInterrupt):
        print(_FIXED["analysis_unavailable"])
        return 1
    status = reply["status"]
    print(_FIXED[status])
    level = reply["level"]
    if level in LEVELS:
        print(level)
    if status == "saved":
        print("apk-" + identifier + ".json")
        return 0
    return 2 if status in {"invalid_input", "input_too_large", "unavailable", "already_used"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
