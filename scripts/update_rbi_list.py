#!/usr/bin/env python3
"""Rebuild data/reference/rbi_digital_lending_apps.json from an RBI export.

Offline tool. It reads ONE local file that you downloaded yourself from RBI's
"DLAs deployed by Regulated Entities" page (.xlsx or .csv). It makes no network
calls, opens no links, and never reads data/real/.

Only the Android package id (taken from the text of Play Store links) with its
app name, and (D38) every "Name of the DLA" in the export, are kept: about half
the listed names have no Play Store package link, and the App lookup must still
find them. Grievance-officer names, e-mails and phone numbers in the export are
dropped on purpose.

Usage (from the repo root):
    python3 scripts/update_rbi_list.py ~/Downloads/Digital_Lending_App.xlsx
    python3 scripts/update_rbi_list.py ~/Downloads/Digital_Lending_App.xlsx --dry-run

The old list is backed up, the new one is validated with the same rules as the
app's loader, and the file is replaced only if validation passes.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+"  # same as shield.apps.catalog.PACKAGE
PLAY = re.compile(r"play\.google\.com/store/apps/details\?id=([A-Za-z0-9_.]+)")
MAX_ROWS, MAX_BYTES = 5000, 1024 * 1024
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REPO = Path(__file__).resolve().parents[1]
DEFAULT_DIR = REPO / "data" / "reference"
NAME_HEADS = ("name of the dla", "name of dla")
LINK_HEADS = ("link to dla",)


def die(msg: str) -> None:
    print("ERROR:", msg, file=sys.stderr)
    sys.exit(1)


def refuse_protected(path: Path) -> None:
    parts = [p.lower() for p in path.resolve().parts]
    for i in range(len(parts) - 1):
        if parts[i] == "data" and parts[i + 1] == "real":
            die("refusing to read anything under data/real/")


def col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        total = sum(i.file_size for i in z.infolist())
        if total > 200 * 1024 * 1024:
            die("spreadsheet is unexpectedly large")
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheets = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        if not sheets:
            die("no worksheet found in the spreadsheet")
        root = ET.fromstring(z.read(sheets[0]))
        rows: list[list[str]] = []
        for row in root.iter("{%s}row" % NS["m"]):
            cells: dict[int, str] = {}
            for c in row.findall("m:c", NS):
                idx = col_index(c.get("r", "A1"))
                t = c.get("t")
                v = c.find("m:v", NS)
                if t == "s" and v is not None and v.text is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                else:
                    val = v.text if v is not None and v.text is not None else ""
                cells[idx] = val
            if cells:
                width = max(cells) + 1
                rows.append([cells.get(i, "") for i in range(width)])
        return rows


def read_csv(path: Path) -> list[list[str]]:
    csv.field_size_limit(10_000_000)
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return [list(r) for r in csv.reader(io.StringIO(text))]


def name_key(value: str) -> str:
    """Same as shield.apps.apk._name: NFKC, casefolded, letters and digits only, at most 255 characters."""
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())[:255]


def extract_names(rows: list[list[str]], start: int, ncol: int) -> list[str]:
    """D38: every "Name of the DLA" in the export, whether or not its row has a Play Store package (643 of 1,183 names in the
    2026-11-19 export had none). One display name per name key (the first seen, whitespace collapsed), sorted by key."""
    seen: dict[str, str] = {}
    for r in rows[start + 1:]:
        if len(r) <= ncol:
            continue
        name = " ".join(r[ncol].split())
        key = name_key(name)
        if key and len(name) <= 255:
            seen.setdefault(key, name)
    return [seen[k] for k in sorted(seen)]


def extract(rows: list[list[str]]) -> tuple[list[dict], int]:
    apps, _names, data_rows = extract_all(rows)
    return apps, data_rows


def extract_all(rows: list[list[str]]) -> tuple[list[dict], list[str], int]:
    hdr = None
    for i, r in enumerate(rows[:30]):
        low = [c.strip().lower() for c in r]
        n = next((j for j, c in enumerate(low) if c.startswith(NAME_HEADS)), None)
        l = next((j for j, c in enumerate(low) if c.startswith(LINK_HEADS)), None)
        if n is not None and l is not None:
            hdr = (i, n, l)
            break
    if hdr is None:
        die('could not find the "Name of the DLA" and "Link to DLA" columns')
    start, ncol, lcol = hdr
    seen: dict[str, str] = {}
    data_rows = 0
    for r in rows[start + 1:]:
        if len(r) <= max(ncol, lcol):
            continue
        name = r[ncol].strip()
        link = r[lcol]
        if not name and not link.strip():
            continue
        data_rows += 1
        for m in PLAY.finditer(link):
            pkg = m.group(1).rstrip(".")
            if re.fullmatch(PACKAGE, pkg) and len(pkg) <= 255 and 1 <= len(name) <= 255:
                seen.setdefault(pkg, name)
    return [{"package": p, "label": seen[p]} for p in sorted(seen)], extract_names(rows, start, ncol), data_rows


def validate(obj: dict) -> None:
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_BYTES:
        die("list would exceed 1 MiB")
    apps = obj["apps"]
    if len(apps) > MAX_ROWS:
        die("list would exceed 5,000 rows")
    pk = [a["package"] for a in apps]
    if len(set(pk)) != len(pk):
        die("duplicate packages")
    for a in apps:
        if not re.fullmatch(PACKAGE, a["package"]) or len(a["package"]) > 255:
            die("invalid package id")
        if not 1 <= len(a["label"]) <= 255:
            die("invalid label length")
    names = obj["names"]   # same rules as shield.apps.apk._local_names
    if not 1 <= len(names) <= MAX_ROWS:
        die("names list is empty or exceeds 5,000 rows")
    if any(not isinstance(n, str) or not 1 <= len(n) <= 255 for n in names):
        die("invalid name")
    keys = [name_key(n) for n in names]
    if len(set(keys)) != len(keys) or "" in keys:
        die("duplicate or empty name keys")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export", type=Path, help="the .xlsx or .csv downloaded from RBI")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_DIR)
    ap.add_argument("--dry-run", action="store_true", help="validate and report only; write nothing")
    ap.add_argument("--allow-shrink", action="store_true", help="accept a list under half the old size")
    a = ap.parse_args()

    export = a.export.expanduser()
    refuse_protected(export)
    refuse_protected(a.out_dir)
    if not export.is_file():
        die(f"file not found: {export}")
    sha = hashlib.sha256(export.read_bytes()).hexdigest()
    ext = export.suffix.lower()
    if ext == ".xlsx":
        rows = read_xlsx(export)
    elif ext == ".csv":
        rows = read_csv(export)
    else:
        die("expected a .xlsx or .csv file")
    apps, names, data_rows = extract_all(rows)
    if not apps:
        die("no Android package ids found; the export format may have changed")
    new = {"version": 1, "apps": apps, "names": names}
    validate(new)

    target = a.out_dir / "rbi_digital_lending_apps.json"
    meta_path = a.out_dir / "rbi_digital_lending_apps.meta.json"
    changes_path = a.out_dir / "rbi_digital_lending_apps.changes.txt"
    old_pk: set[str] = set()
    old_names = 0
    if target.is_file():
        try:
            old = json.loads(target.read_bytes())
            old_pk = {x["package"] for x in old["apps"]}
            old_names = len(old.get("names", []))
        except Exception:
            old_pk = set()
    old_meta: dict = {}
    if meta_path.is_file():
        try:
            old_meta = json.loads(meta_path.read_bytes())
        except Exception:
            old_meta = {}
    new_pk = {x["package"] for x in apps}
    added, removed = sorted(new_pk - old_pk), sorted(old_pk - new_pk)
    if old_pk and len(new_pk) < len(old_pk) / 2 and not a.allow_shrink:
        die(f"new list has {len(new_pk)} apps, old had {len(old_pk)}; refusing (use --allow-shrink if intended)")

    print(f"export rows read   : {data_rows}")
    print(f"apps with package  : {len(apps)}")
    print(f"DLA names          : {len(names)} (previous list: {old_names})")
    print(f"previous list      : {len(old_pk)}")
    print(f"added / removed    : {len(added)} / {len(removed)}")
    if a.dry_run:
        print("dry run: nothing written")
        return

    a.out_dir.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    # The JSON, its meta and its change list are all backed up, so a rebuild never loses the previous build's record.
    for path, backup in ((target, f"rbi_digital_lending_apps.{stamp}.bak"), (meta_path, f"rbi_digital_lending_apps.meta.{stamp}.bak"),
                         (changes_path, f"rbi_digital_lending_apps.changes.{stamp}.bak")):
        if path.is_file():
            (a.out_dir / backup).write_bytes(path.read_bytes())
    tmp = a.out_dir / ".rbi_digital_lending_apps.tmp"
    tmp.write_text(json.dumps(new, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, target)
    # built_utc is what the app shows as "updated <date>". A rebuild from the same export (same SHA-256) keeps it: the data is as old as
    # the download, not the rebuild. The rebuild time goes into rebuilt_utc.
    same_input = old_meta.get("input_sha256") == sha and isinstance(old_meta.get("built_utc"), str)
    meta = {
        "source": "RBI directory: DLAs deployed by Regulated Entities (user-downloaded export)",
        "built_utc": old_meta["built_utc"] if same_input else now.isoformat(timespec="seconds"),
        "input_sha256": sha,
        "export_rows": data_rows,
        "apps": len(apps),
        "names": len(names),
        "added": len(added),
        "removed": len(removed),
    }
    if same_input:
        meta["rebuilt_utc"] = now.isoformat(timespec="seconds")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    changes_path.write_text(
        "ADDED\n" + "\n".join(added) + "\n\nREMOVED\n" + "\n".join(removed) + "\n"
        + f"\nNAMES\n{len(names)} DLA names (previous list: {old_names})\n", encoding="utf-8"
    )
    print(f"written: {target}")


if __name__ == "__main__":
    main()
