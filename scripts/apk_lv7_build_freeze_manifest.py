#!/usr/bin/env python3
"""Build the Lv7 provenance manifest offline. Protected digests come from an owner receipt."""

import argparse
import ast
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import sys
from types import ModuleType, SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile


RUNNER = "scripts/apk_lv7_score_holdout.py"
CHECKLIST = "reports/lv7_freeze_checklist.md"
PROTECTED = {"dev_test.csv", "time_dev_test.csv", "final_holdout.csv", "families.csv"}
ROLES = {"runtime", "evaluation", "fixture", "review", "historical"}
INVENTORY_HEADER = "| Path | Git status | SHA-256 | Reconciliation | Role | Presence | Reader or consumer |"
ROW = re.compile(r"^\| `([^`]+)` \| (Tracked|Git-ignored) \| `[0-9a-f]{64}` \| "
                 r"(?:unchanged(?: \(registered pin\))?|changed|new) \| "
                 r"(runtime|evaluation|fixture|review|historical) \| (required|optional) \| (.*) \|$")


class FreezeRefusal(ValueError):
    """A diagnostic suitable for the owner log."""


def check(condition, message):
    if not condition:
        raise FreezeRefusal(message)


def require_freeze_day(lv7, now):
    check(now.astimezone(lv7.IST).date() == lv7.FREEZE_DAY,
          f"Freeze and lock setup are scheduled for {lv7.FREEZE_DAY} IST")


def safe_path(path, *, directory=False):
    """Check components before opening anything, including outputs supplied on the CLI."""
    parts = [part.casefold() for part in path.parts]
    check(path.is_absolute() and not {"..", ".scam-shield", *PROTECTED}.intersection(parts)
          and ("data", "real") not in zip(parts, parts[1:]), "Forbidden or noncanonical path")
    for parent in reversed(path.parents):
        check(stat.S_ISDIR(parent.lstat().st_mode), "Symlink or nondirectory component")
    info = path.lstat()
    check(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
          "Expected a regular unlinked input or a directory")
    return info


def runner_at(root):
    path = root / RUNNER
    info = safe_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        check(stat.S_ISREG(actual.st_mode)
              and (actual.st_dev, actual.st_ino, actual.st_nlink) == (info.st_dev, info.st_ino, 1),
              "Runner changed while opening")
        raw = stream.read()
    module = ModuleType("_lv7_freeze_runner")
    module.__file__ = str(path)
    sys.modules[module.__name__] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def declarations(text):
    files = {}
    in_inventory = False
    for line in text.splitlines():
        if line == INVENTORY_HEADER:
            in_inventory = True
        elif not line.startswith("|"):
            in_inventory = False
        elif in_inventory and not line.startswith("|---"):
            match = ROW.fullmatch(line)
            check(match is not None, "Malformed inventory row in the freeze checklist")
            path, storage, role, presence, reader = match.groups()
            check(path not in files, f"Duplicate checklist row: {path}")
            files[path] = file_spec(role, presence == "required", reader, "Lv7 freeze checklist",
                                    "tracked" if storage == "Tracked" else "ignored")
    check(files, "No inventory rows in checklist")
    return files


def file_spec(role, required, reader, origin, git_status="tracked"):
    return dict(role=role, required=required, reader=reader, origin=origin, git_status=git_status)


def add_file(files, path, spec):
    # A proof-list entry may make an existing documented file mandatory.
    if path in files:
        check(files[path]["git_status"] == spec["git_status"], f"Conflicting Git status: {path}")
        if spec["required"]:
            files[path]["required"] = True
    else:
        files[path] = spec


def read_input(lv7, path, *, limit=None):
    safe_path(path)
    return lv7.read_file(path, limit=limit if limit is not None else lv7.CAP)


def read_json(lv7, path):
    return lv7.strict_json(read_input(lv7, path))


def proof_modules_at(lv7, repo):
    """Read literal proof declarations from the target without executing its code."""
    tree = ast.parse(read_input(lv7, repo / RUNNER), filename=RUNNER)
    values = {statement.targets[0].id: statement.value for statement in tree.body
              if isinstance(statement, ast.Assign) and len(statement.targets) == 1
              and isinstance(statement.targets[0], ast.Name)}

    def value(node):
        if isinstance(node, ast.Name):
            return value(values[node.id])
        if isinstance(node, ast.Tuple):
            result = []
            for item in node.elts:
                if isinstance(item, ast.Starred):
                    result.extend(value(item.value))
                else:
                    result.append(value(item))
            return tuple(result)
        if isinstance(node, ast.Dict):
            return {ast.literal_eval(key): value(item) for key, item in zip(node.keys, node.values)}
        return ast.literal_eval(node)

    routes = value(values["PROOF_MODULES"])
    check(isinstance(routes, dict) and routes.keys() == lv7.PROOF_MODULES.keys()
          and all(isinstance(paths, tuple) and all(isinstance(path, str) for path in paths)
                  for paths in routes.values()), "Invalid runner proof declarations")
    return routes


def checksum_bytes(files):
    return "".join(f"{files[path]['sha256']}  {path}\n" for path in sorted(files)).encode("utf-8")


def write_pair(lv7, output, raw, sums):
    checksums = output.with_name(Path(lv7.CHECKSUMS).name)
    check(output != checksums and not any(os.path.lexists(p) for p in (output, checksums)),
          "Manifest or checksum output already exists")
    # Exclusive publication also refuses a concurrent writer after the precheck.
    lv7.atomic_file(checksums, sums)
    try:
        lv7.atomic_file(output, raw)
    except Exception:
        # A directory fsync can fail after publication. Preserve the pair in that case.
        if not os.path.lexists(output):
            checksums.unlink()
            lv7.sync_dir(checksums.parent)
        raise


def inventory(lv7, repo, data, product, specs, absent, excluded, protected, *, dry_run):
    files = {}
    normalized = set()
    for name in (*specs, *absent, *excluded):
        lv7.relpath(name)
        key = lv7.unicodedata.normalize("NFC", name).casefold()
        check(key not in normalized, f"Repeated or aliased inventory path: {name}")
        normalized.add(key)
        check(not {".git", ".scam-shield"}.intersection(PurePosixPath(key).parts)
              and key not in {p.casefold() for p in (lv7.MANIFEST, lv7.CHECKSUMS, lv7.LEDGER, lv7.REPORT)}
              and (not key.startswith(lv7.CACHE_ROOT + "/")
                   or key.startswith(lv7.CACHE_ROOT + "/freeze_evidence/")), f"Control or output path: {name}")
    for name, reason in {**absent, **excluded}.items():
        check(lv7.reason_text(reason) and PurePosixPath(name).name.casefold() not in PROTECTED,
              f"Invalid disposition: {name}")
    for name in absent:
        for root in {repo, data}:
            path = root / name
            try:
                safe_path(path.parent, directory=True)
            except FileNotFoundError:
                continue
            check(not os.path.lexists(path), f"Declared absent path exists: {name}")
    for name, spec in sorted(specs.items()):
        check(spec.keys() == {"role", "required", "reader", "origin", "git_status"}
              and spec["role"] in ROLES and type(spec["required"]) is bool
              and all(lv7.reason_text(spec[key]) for key in ("reader", "origin"))
              and spec["git_status"] in {"tracked", "ignored"}, f"Invalid inventory declaration: {name}")
        if PurePosixPath(name).name.casefold() in PROTECTED:
            check(name in {f"{lv7.MEMBERSHIP_DIR}/{basename}" for basename in PROTECTED}
                  and spec["git_status"] == "ignored", f"Unsupported protected path: {name}")
            if not dry_run:
                files[name] = {**spec, **protected[name]}
            continue
        tracked = spec["git_status"] == "tracked"
        location = (repo if tracked else data) / name
        raw = read_input(lv7, location, limit=256 * 1024 * 1024 if name in lv7.ARCHIVES else None)
        if tracked and not name.startswith(lv7.EVIDENCE):
            check(raw == lv7.committed(repo, product, name), f"Working file differs from product commit: {name}")
        elif not tracked:
            lv7.git(repo, "check-ignore", "--", name, phase="inventory")
        files[name] = {**spec, "sha256": lv7.sha(raw), "bytes": len(raw)}
    return files


def owner_membership_receipt(lv7, repo, memberships, product, uid):
    """Consume the separate owner digest-only result without opening those memberships."""
    receipt = read_json(lv7, repo / (lv7.EVIDENCE + "protected_membership_digests.json"))
    entries = receipt["files"]
    check(receipt.keys() == {"product_commit", "uid", "files"}
          and receipt["product_commit"] == product and type(receipt["uid"]) is int
          and receipt["uid"] == uid
          and entries.keys() == {f"{lv7.MEMBERSHIP_DIR}/{name}" for name in PROTECTED},
          "Invalid owner membership receipt")
    for name, entry in entries.items():
        lv7.git(repo, "check-ignore", "--", name, phase="inventory")
        check(entry.keys() == {"bytes", "sha256"} and type(entry["bytes"]) is int and entry["bytes"] > 0
              and entry["sha256"] == memberships[Path(name).stem], f"Membership receipt mismatch: {name}")
    return entries


def check_reference_pins(lv7, files, approved):
    installed = {lv7.INSTALL + suffix for suffix in (".lgbm.txt", ".meta.json", ".accept.json")}
    expected = {path: entry["sha256"] for path, entry in files.items()
                if path not in installed and entry["git_status"] == "ignored" and entry["role"] == "runtime"}
    check(approved.keys() == expected.keys(), "Reviewed reference pins must cover every present local runtime list")
    for path, digest in expected.items():
        check(approved[path] == digest, f"Reviewed reference digest mismatch: {path}")


def registration_pins(lv7, repo):
    prereg = read_input(lv7, repo / lv7.REGISTRATION)
    amendment = read_input(lv7, repo / lv7.AMENDMENT)
    memberships = dict(re.findall(r"^\| `([a-z_]+)\.csv` \| `([0-9a-f]{64})` \|$", prereg.decode(), re.M))
    archive_names = {"Malware": "real_malware_v1", "Benign": "real_legitimate_v1"}
    archives = {}
    for label, archive, member in re.findall(
            r"^\| (Malware|Benign) \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|$", prereg.decode(), re.M):
        name = archive_names[label]
        archives[f"{lv7.SOURCE_DIR}/{name}.zip"] = {"sha256": archive, "member": name + ".csv",
                                                   "member_sha256": member}
    check(memberships.keys() == set(lv7.MEMBERSHIPS) and archives.keys() == lv7.ARCHIVES,
          "Incomplete registration pins")
    return {"prereg_sha256": lv7.sha(prereg), "amendment_sha256": lv7.sha(amendment),
            "recipe_sha256": lv7.RECIPE_SHA, "class_order": [0, 1], "memberships": memberships,
            "archives": archives}


def model_pins(lv7, candidate, freeze):
    specs = {}
    for stem, locked in freeze["bundles"].items():
        model, meta = lv7.model_path(stem), lv7.meta_path(stem)
        metadata = lv7.strict_json(candidate.bytes(meta))
        side, name = stem.split("_", 1)
        specs[stem] = {key: locked[key] for key in
                       ("model_sha256", "meta_sha256", "app_eligible", "final_holdout_eligible")}
        specs[stem].update(
            protocol=side, name=name, model_path=model, meta_path=meta,
            split="final_holdout" if stem in lv7.A_STEMS else ("time_dev_test" if side == "B" else "dev_test"),
            library=metadata["library"], library_version=metadata["library_version"], score=metadata["score"],
            thresholds=freeze["cutoffs"][stem], platt={key: metadata["calibration"][key] for key in ("a", "b")})
        for path in (model, meta):
            digest = candidate.manifest["files"][path]["sha256"]
            check(candidate.bytes(path + ".sha256") in {
                f"{digest}  {Path(path).name}\n".encode(), f"{digest}  {path}\n".encode()},
                f"Invalid Level 5 checksum sidecar: {path}")
    shipped = specs["A_lightgbm"]
    installed = {"model_sha256": shipped["model_sha256"], "meta_sha256": shipped["meta_sha256"],
                 "accept_sha256": lv7.ACCEPT_SHA, "operating_point": "5%", "gate_passed": False,
                 "deviation_commit": lv7.DEVIATION}
    return {"bundles": specs, "installed": installed, "lv5_freeze_sha256": lv7.FREEZE_SHA,
            "lv5_ledger": lv7.LV5_LEDGER}


def proof_receipts(lv7, candidate):
    exits = candidate.manifest["gates"].pop("proof_exit_codes")
    check(exits.keys() == lv7.PROOF_MODULES.keys() and all(type(code) is int and code == 0 for code in exits.values()),
          "Each fixture proof requires a recorded exit of zero")
    for route, sources in lv7.PROOF_MODULES.items():
        path = f"{lv7.CACHE_ROOT}/freeze_evidence/{route}.xml"
        raw = lv7.gate_log(candidate, path, junit=True)
        check(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, f"Nonlocal JUnit XML: {route}")
        count = len(list(ElementTree.fromstring(raw).iter("testcase")))
        _, suites = lv7.junit_cases(raw, count)
        identity = lv7.junit_property(suites, f"lv7_{route}_sources", "missing-proof-source-identity")
        candidate.manifest["gates"][route] = {
            "path": path, "sha256": lv7.sha(raw), "exit_code": exits[route], "count": count,
            "product_commit": identity["product_commit"], "versions": lv7.LIBRARIES,
            "modules": identity["modules"],
            "settings": lv7.INDIA_ISOLATION if route == "india" else lv7.PRODUCT_SETTINGS,
        }
        check(set(sources) == identity["modules"].keys(), f"Proof source list mismatch: {route}")


def validate_release(lv7, candidate):
    manifest = candidate.manifest
    lv7.check_paths(candidate)
    lv7.check_scope(candidate)
    lv7.date_basis(candidate, candidate.tagged_at)
    check(candidate.holdout == lv7.HOLDOUT_SHA, "Registered holdout identity differs from the runner")
    check_unused_state(lv7, candidate)
    lv7.check_runtime(candidate, os.environ)
    helper = lv7.import_helpers(candidate)
    freeze = lv7.lv5_freeze(candidate, helper)
    lv7.source_pins(candidate, freeze)
    check(helper.recipe.RECIPE_HASH == lv7.RECIPE_SHA and len(helper.recipe.NAMES) == lv7.WIDTH,
          "Canonical recipe mismatch")
    for path, pin in manifest["registration"]["archives"].items():
        archive_bytes = candidate.bytes(path, limit=256 * 1024 * 1024)
        with ZipFile(BytesIO(archive_bytes)) as archive:
            check(archive.namelist().count(pin["member"]) == 1, f"Ambiguous registered ZIP member: {path}")
            with archive.open(pin["member"]) as stream:
                check(hashlib.file_digest(stream, "sha256").hexdigest() == pin["member_sha256"],
                      f"ZIP member hash mismatch: {path}")
    manifest["models"] = model_pins(lv7, candidate, freeze)
    specs = lv7.model_specs(candidate, freeze)
    ledger_row = lv7.lv5_entry(candidate.bytes(lv7.LV5_LEDGER))
    check(lv7.assignments(ledger_row["bundles"], ":") ==
          {stem: spec["model_sha256"] for stem, spec in specs.items()}, "Level 5 ledger model hashes differ")
    for stem, spec in specs.items():
        lv7.validate_metadata(stem, spec, lv7.strict_json(candidate.bytes(spec["meta_path"])),
                              helper.recipe, helper.pm)
    lv7.admit_time_cache(candidate, freeze, specs)
    proof_receipts(lv7, candidate)
    lv7.verify_release_gates(candidate)
    lv7.evidence_gate(candidate)
    # Only generated vectors reach an estimator here. No split loader or worker entry point runs.
    bundles = {stem: lv7.bundle_buffer(candidate, stem, specs[stem], helper) for stem in lv7.A_STEMS}
    lv7.installed_smoke(candidate, bundles, helper.smoke_bundles(bundles), helper)


def check_release_checkout(lv7, repo, data):
    check(lv7.git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
          == str(repo / ".git"), "Release requires the canonical Git directory")
    private_paths = ("data/real", lv7.MEMBERSHIP_DIR, lv7.SOURCE_DIR, lv7.B_CACHE, lv7.BUNDLE_DIR,
                     lv7.INSTALL + ".lgbm.txt")
    check(not lv7.git(repo, "ls-files", "-z", "--", *private_paths, lv7.EVIDENCE, lv7.MANIFEST, lv7.CHECKSUMS),
          "A protected input or a freeze-only addition is already tracked or staged")
    check(not lv7.git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=no", "--", ":/",
                      *(f":(exclude,top){name}" for name in private_paths)),
          "Tracked checkout differs from the cutoff commit")
    cache_root = data / lv7.CACHE_ROOT
    lv7.private_dir(cache_root)
    check(not any(path.name.startswith(("run_", ".stage-")) for path in cache_root.iterdir()),
          "Existing Level 7 cache or staging history. Preserve it for review.")


def build(lv7, repo, data, output, *, scratch=None):
    dry_run = scratch is not None
    for root in (repo, data, output.parent):
        safe_path(root, directory=True)
    check(output.name.casefold() not in PROTECTED, "Protected output name")
    check(output.name != Path(lv7.CHECKSUMS).name
          and not any(os.path.lexists(p) for p in (output, output.with_name(Path(lv7.CHECKSUMS).name))),
          "Manifest or checksum output already exists")
    if dry_run:
        check(output.parent == scratch and not any(scratch.is_relative_to(root) for root in (repo, data)),
              "Dry-run output must be directly inside a scratch directory outside both roots")
    else:
        check(repo == data == lv7.ROOT == Path.cwd() and output == repo / lv7.MANIFEST,
              "Release requires the canonical checkout, data and output paths")
        check(os.environ.get(lv7.DATA_ENV) == str(data), "Pin SHIELD_APK_DATA_ROOT to the canonical checkout")
    product = lv7.git(repo, "rev-parse", "HEAD").decode().strip()
    check(lv7.git(repo, "rev-parse", "--show-toplevel").decode().strip() == str(repo), "Wrong repository root")
    specs = declarations(read_input(lv7, repo / CHECKLIST).decode("utf-8"))
    checklist_paths = set(specs)
    demo = f"{lv7.BUNDLE_DIR}/lv5b_demo_checks.json"
    excluded = {demo: "Prior local demo diagnostics, outside the Lv7 evaluation inputs."}
    proof = proof_modules_at(lv7, repo)
    check(dry_run or proof == lv7.PROOF_MODULES, "The builder and candidate must use the same runner")
    for route, paths in proof.items():
        for path in paths:
            add_file(specs, path, file_spec("fixture" if path.startswith("tests/") else "runtime", True,
                                           f"Lv7b {route} proof", "Tagged runner PROOF_MODULES"))
    scaffold = read_input(lv7, repo / lv7.LEDGER)
    check(scaffold == lv7.SCAFFOLD == lv7.committed(repo, product, lv7.LEDGER), "Ledger is not the empty scaffold")
    dates = lv7.SCHEDULE_DATES.copy()
    uid = os.getuid()
    scope, gates, absent, registration, protected, reference_pins = {}, {}, {}, {}, {}, {}
    freeze = datetime.now(timezone.utc).replace(microsecond=0)
    if not dry_run:
        require_freeze_day(lv7, freeze)
        check_release_checkout(lv7, repo, data)
        merge_path = lv7.EVIDENCE + "merge_review.json"
        gates_path = lv7.EVIDENCE + "release_gates.json"
        protected_path = lv7.EVIDENCE + "protected_membership_digests.json"
        review = read_json(lv7, repo / merge_path)
        gates = read_json(lv7, repo / gates_path)
        check(review.keys() == {"product_commit", "cutoff_capture_utc", "latest_build_finish_utc",
                                "scope", "additional_files", "reference_pins", "absent", "excluded"},
              "Unexpected merge review fields")
        check(review["product_commit"] == product, "Cutoff product is not HEAD")
        check(gates["first_authorization"] == {"uid": uid, "reason": lv7.FIRST_REASON},
              "Missing owner first-run approval")
        dates.update({key: review[key] for key in ("cutoff_capture_utc", "latest_build_finish_utc")})
        scope = review["scope"]
        absent, reference_pins = review["absent"], review["reference_pins"]
        check(demo not in review["excluded"] and demo not in review["absent"],
              "The registered demo exclusion is fixed")
        excluded.update(review["excluded"])
        registration = registration_pins(lv7, repo)
        protected = owner_membership_receipt(lv7, repo, registration["memberships"], product, uid)
        for path, spec in review["additional_files"].items():
            check(path not in checklist_paths and not path.startswith(lv7.EVIDENCE),
                  f"Additional file duplicates the checklist or freeze evidence: {path}")
            if path in specs:
                check(spec["git_status"] == "tracked" and spec["required"] is True,
                      f"Proof source must be tracked and required: {path}")
            specs[path] = spec
        for path in {*absent, *excluded}:
            if path in specs:
                check(not specs[path]["required"] and path not in lv7.essential_paths(),
                      f"Required file has a disposition: {path}")
                del specs[path]
        for path in (merge_path, gates_path, protected_path):
            check(path not in specs, f"Duplicate freeze evidence declaration: {path}")
            specs[path] = file_spec("review", True, "Lv7 manifest and audit", "Owner freeze evidence")
        for route in lv7.PROOF_MODULES:
            path = f"{lv7.CACHE_ROOT}/freeze_evidence/{route}.xml"
            check(path not in specs, f"Duplicate proof receipt declaration: {path}")
            specs[path] = file_spec("review", True, "Lv7b proof admission", "Tagged pytest collector", "ignored")
        for group in ("backend", "goldens", "frontend"):
            for gate in gates.get(group, {}).values():
                path = gate["path"]
                check(path.startswith(lv7.CACHE_ROOT + "/freeze_evidence/"),
                      f"Unapproved gate log path: {path}")
                add_file(specs, path, file_spec("review", True, "Lv7b release gates", "Owner gate receipt", "ignored"))
        for path in (CHECKLIST, "scripts/apk_lv7_build_freeze_manifest.py", "tests/test_apk_lv7a.py"):
            add_file(specs, path, file_spec("review", True, "Lv7 freeze review", "Lv7a"))
        check(lv7.essential_paths() <= specs.keys() and all(specs[path]["required"] for path in lv7.essential_paths()),
              "Missing essential inputs in the checklist or cutoff additions")
        bundle_dir = data / lv7.BUNDLE_DIR
        safe_path(bundle_dir, directory=True)
        check({f"{lv7.BUNDLE_DIR}/{p.name}" for p in bundle_dir.iterdir()} - {demo} == lv7.fit_paths(),
              "Level 5 bundle directory must contain the exact 51 required files")
    files = inventory(lv7, repo, data, product, specs, absent, excluded, protected, dry_run=dry_run)
    sums = checksum_bytes(files)
    paths = {**lv7.fixed_paths(repo), "data_root": str(data),
             "checksums_sha256": lv7.sha(sums), "ledger_scaffold_sha256": lv7.sha(scaffold)}
    runtime = {"interpreter": str(lv7.interpreter(repo)), "python": platform.python_version(),
               "os": platform.system(), "arch": platform.machine(), "packages": lv7.LIBRARIES,
               "import_roots": [str(repo / "src"), str(repo / "scripts")],
               "environment": lv7.child_environment(SimpleNamespace(root=repo)),
               "worker_deadline_seconds": lv7.DEADLINE,
               "product": lv7.PRODUCT_SETTINGS}
    manifest = {
        "schema_version": 1, "candidate_tag": lv7.TAG, "product_commit": product,
        "freeze_utc": None if dry_run else lv7.iso(freeze), "owner": {"uid": uid, "checkout": str(repo)},
        "dates": dates, "scope": scope, "gates": gates, "paths": paths, "files": files, "absent": absent,
        "excluded": {path: {"reason": reason} for path, reason in excluded.items()}, "registration": registration,
        "models": {}, "time_cache": lv7.lv5_reference(), "runtime": runtime, "evaluation": lv7.evaluation_fields(),
    }
    check(manifest.keys() == lv7.MANIFEST_KEYS, "Runner manifest schema changed")
    if not dry_run:
        check_reference_pins(lv7, files, reference_pins)
        check(all(os.environ.get(key) == value for key, value in lv7.THREAD_CAPS.items()),
              "Set the four native thread caps to 1 before freeze")
        check(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,
              "Use the pinned Python with -I -B -S for the release build")
        packages = repo / ".venv" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
        sys.path.append(str(packages.resolve(strict=True)))
        product_at = datetime.fromtimestamp(int(lv7.git(repo, "show", "-s", "--format=%ct", product)), timezone.utc)
        candidate = lv7.Candidate(repo, repo / ".git", lv7.TAG, product, product, "", manifest, freeze, product_at)
        validate_release(lv7, candidate)
        check(lv7.git(repo, "rev-parse", "HEAD").decode().strip() == product, "HEAD changed during freeze checks")
        check(lv7.now_utc().astimezone(lv7.IST).date() == freeze.astimezone(lv7.IST).date(),
              "The IST date changed during freeze checks")
    raw = lv7.encode_json(manifest)
    write_pair(lv7, output, raw, sums)
    print(f"{'Dry run' if dry_run else 'Freeze manifest'}: {len(files)} files, {len(absent)} absent, "
          f"{len(excluded)} excluded. Manifest SHA-256 {lv7.sha(raw)}.")
    if dry_run:
        print("Synthetic draft. Protected memberships and release admission were skipped.")
    return manifest


def check_unused_state(lv7, candidate):
    check(not os.path.lexists(candidate.state), "Once-only state already exists. Preserve it for review.")
    tags, home_records = lv7.spent_records(candidate)
    check(not tags and not home_records, "Existing spent history. Preserve it for review.")


def initialize_lock(lv7, candidate):
    """Create the persistent lock and anchor once. Never create an attempt or a home record."""
    check_unused_state(lv7, candidate)
    check(lv7.read_file(candidate.root / lv7.LEDGER) == lv7.SCAFFOLD
          and lv7.committed(candidate.root, candidate.commit, lv7.LEDGER) == lv7.SCAFFOLD
          and lv7.sha(lv7.SCAFFOLD) == candidate.manifest["paths"]["ledger_scaffold_sha256"],
          "Ledger already has history or has changed")
    checksums = lv7.read_file(candidate.root / lv7.CHECKSUMS)
    check(checksums == checksum_bytes(candidate.manifest["files"])
          == lv7.committed(candidate.root, candidate.commit, lv7.CHECKSUMS)
          and lv7.sha(checksums) == candidate.manifest["paths"]["checksums_sha256"],
          "The tagged checksum list does not match the manifest")
    candidate.state.mkdir(mode=0o700)
    lv7.private_dir(candidate.state)
    lv7.sync_dir(candidate.state.parent)
    lock = candidate.state / "ledger.lock"
    lv7.atomic_file(lock, b"")
    info = lv7.checked_stat(lock)
    anchor = {"schema_version": 1, "uid": os.getuid(), "checkout": str(candidate.root),
              "ledger": lv7.LEDGER, "holdout_sha256": candidate.holdout, "candidate_tag": candidate.tag,
              "candidate_commit": candidate.commit, "manifest_sha256": candidate.digest,
              "lock_device": info.st_dev, "lock_inode": info.st_ino}
    lv7.atomic_file(candidate.state / "anchor.json", lv7.encode_json(anchor))
    with lv7.locked(candidate, read_only=True):
        check(not lv7.read_state(candidate), "Unexpected attempt history")
    print(f"Once-only lock initialized. Candidate {candidate.commit}. Manifest {candidate.digest}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--data-root", required=True, type=Path, help="Root containing data/ and models/")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--initialize-lock", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--scratch", type=Path)
    args = parser.parse_args(argv)
    if args.dry_run != bool(args.scratch) or args.initialize_lock == bool(args.output):
        parser.error("Provide --output for builds and --scratch for dry runs only")
    lv7 = None
    try:
        check("SHIELD_APK_FINAL_HOLDOUT" not in os.environ, "Inherited holdout authorization")
        sys.dont_write_bytecode = True
        repo, data = args.repo_root.absolute(), args.data_root.absolute()
        safe_path(repo, directory=True)
        lv7 = runner_at(Path(__file__).resolve().parents[1])
        with lv7.audited(lv7.Offline()):
            if args.initialize_lock:
                check(repo == data == lv7.ROOT == Path.cwd(), "Lock setup requires the canonical checkout")
                require_freeze_day(lv7, lv7.now_utc())
                candidate = lv7.candidate(repo, lv7.now_utc)
                initialize_lock(lv7, candidate)
            else:
                build(lv7, repo, data, args.output.absolute(),
                      scratch=args.scratch.absolute() if args.scratch else None)
    except Exception as exc:
        if isinstance(exc, FreezeRefusal) or (lv7 is not None and isinstance(exc, lv7.Refusal)):
            detail = str(exc)
        elif isinstance(exc, FileNotFoundError) and exc.filename is not None:
            detail = f"Missing path: {exc.filename}"
        else:
            detail = f"Input or runtime failure ({type(exc).__name__})"
        print(f"Freeze refused: {detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
