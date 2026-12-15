# Level 5 APK data readiness

O5 compares logistic regression, scikit-learn `HistGradientBoostingClassifier` and LightGBM on the frozen KronoDroid real-device v1 family and time protocols. The local data and recipe are verifiable. The temporal validation set has a much higher malware prior than temporal training, and temporal training shares packages with the family final holdout. The checked-in upload parser can supply the requested-permission inputs, but the benchmark extractor has yet to be wired into the app. See the [APK plan, including O5 and the design schedule](../docs/plans/apk_levels.md) and the [plan and pin commands](#plan-and-pin-commands).

The parent checkout at `/Users/kiyo/scam-project` supplied the benchmark CSVs, source archives and frozen classifier JSON. Those ignored files and the virtual environment are absent from `/Users/kiyo/scam-lv5prep`. The source tables are CSV members of feature archives. The corresponding standalone CSVs are absent in both checkouts. The audit read CSV members in memory and used only aggregate membership and source metadata. It did not call the builder, scorer, or final-holdout loader. See the [file location commands](#file-location-commands).

## Files and label balance

Paths below are relative to `/Users/kiyo/scam-project`. Counts exclude headers. Membership rows point to the source CSV by `file` and zero-based `row_index`. The other membership fields are `side` and `group_id`. `families.csv` contains `MalFamily`, `side` and `rows`. Label counts come from joining memberships to the source CSVs in memory. All file digests below matched the [frozen pre-registration](../docs/plans/apk_benchmark_prereg_v1.md) using the [membership and source audit command](#membership-and-source-audit-command).

| File | Rows | Columns | Split or role | Malware | Benign | Malware share |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| `data/reference/apk_benchmark/v1/train.csv` | 51,164 | 4 | A train | 28,840 | 22,324 | 56.37% |
| `data/reference/apk_benchmark/v1/validation.csv` | 5,837 | 4 | A validation | 2,657 | 3,180 | 45.52% |
| `data/reference/apk_benchmark/v1/dev_test.csv` | 5,698 | 4 | A dev-test | 2,515 | 3,183 | 44.14% |
| `data/reference/apk_benchmark/v1/final_holdout.csv` | 5,829 | 4 | A final holdout, reserved for Level 7 | 2,651 | 3,178 | 45.48% |
| `data/reference/apk_benchmark/v1/time_train.csv` | 39,838 | 4 | B train | 17,047 | 22,791 | 42.79% |
| `data/reference/apk_benchmark/v1/time_validation.csv` | 8,471 | 4 | B validation | 7,841 | 630 | 92.56% |
| `data/reference/apk_benchmark/v1/time_dev_test.csv` | 14,821 | 4 | B dev-test | 11,159 | 3,662 | 75.29% |
| `data/reference/apk_benchmark/v1/families.csv` | 235 | 3 | A malware-family inventory across all sides | — | — | — |
| `data/reference/apk_kronodroid/real_malware_v1.zip` → `real_malware_v1.csv` | 41,382 | 484 | Raw malware source | 41,382 | 0 | — |
| `data/reference/apk_kronodroid/real_legitimate_v1.zip` → `real_legitimate_v1.csv` | 36,755 | 484 | Raw benign source | 0 | 36,755 | — |

| File or archive member | SHA-256 from the [membership and source audit](#membership-and-source-audit-command) |
| --- | --- |
| `train.csv` | `bc15a76476e84cba53b73538cd1f0679e03f65d5710ab98d4a53ba95f24b2250` |
| `validation.csv` | `e34993dca8fc6db9d16fd70ce2c510fd0b5ce2abdd3c354530d67650ddf05d3c` |
| `dev_test.csv` | `343116251fa5c495c4fd78b915072c7b0246d268b833341b690b29eef6881066` |
| `final_holdout.csv` | `62dea32bcdfe338479231eaefe60b2c25b5bf64e99ca0f7c031c5c72d04d920f` |
| `time_train.csv` | `f9c391e918ce60d364c27347b8c31256f840d8abf0dbe9c64c2af283a4f591cd` |
| `time_validation.csv` | `eef9ce92d3bb7043feab1e90e2ee9678141ec64c068e5df71e5bba916dd68e26` |
| `time_dev_test.csv` | `ce0663036f89b970d823db8944493d8e054b8082f6a2e34c2480c7ae00db8fbd` |
| `families.csv` | `2fabc38678af9debd9caebab9d8e73305f6114bace1e0fd1bf0bba870884ca89` |
| `real_malware_v1.zip` | `03aa36a9c3aa3430523fcf87042659562e5af3219688562087107817095cb8cd` |
| `real_malware_v1.csv` | `157b1f7745a229ecca776e799fef59381c04cbb36c9aa83ef3c956f98edbf049` |
| `real_legitimate_v1.zip` | `21f6d507321856eefa6c40a31f484d3e532b5dea23144e3c2a9470161bd5f782` |
| `real_legitimate_v1.csv` | `607bd44e494b1a230f999f65314361eed9105e799a8ac29ab8f079e4be462347` |

[src/apk_splits.py](../src/apk_splits.py) built the memberships through `write_build` and reads the frozen maps through `load_split`. [scripts/apk_validation_baselines.py](../scripts/apk_validation_baselines.py) joins the maps back to the archives to read permission features. [scripts/kronodroid_schema.py](../scripts/kronodroid_schema.py) produced the schema inventory. The builder assigns the label from the source file and retains malware with a positive detection ratio and a nonempty family, and benign rows with a zero detection ratio. That leaves **41,217 malware and 31,898 benign** before each protocol's filtering. The raw `Malware` field agreed with source labels throughout, with `1` in the malware source and `0` in the benign source. [Source discovery and build commands](#source-discovery-and-build-commands) · [Membership and source audit](#membership-and-source-audit-command).

## Groups and leakage checks

Group IDs are scoped to a protocol. A groups malware by family and benign rows by package, then resolves packages that would span sides. B groups all rows by package and drops packages spanning the registered date cuts. In each membership, the audit checked the mapping between stored group IDs and the relevant family or package. It also matched the A family inventory to member counts. [Builder and pre-registration commands](#source-discovery-and-build-commands) · [Membership and source audit](#membership-and-source-audit-command).

| Split | Distinct group IDs | Distinct packages | Distinct APK SHA-256 values | Malware families |
| --- | ---: | ---: | ---: | ---: |
| A train | 19,159 | 39,466 | 51,164 | 172 |
| A validation | 2,747 | 4,759 | 5,837 | 19 |
| A dev-test | 2,736 | 4,560 | 5,698 | 20 |
| A final holdout | 2,724 | 4,776 | 5,829 | 24 |
| B train | 32,361 | 32,361 | 39,838 | 165 |
| B validation | 7,409 | 7,409 | 8,471 | 84 |
| B dev-test | 10,085 | 10,085 | 14,821 | 86 |

| Distinct values appearing on multiple sides | Row keys | Group IDs | Packages | APK SHA-256 values | Malware families |
| --- | ---: | ---: | ---: | ---: | ---: |
| Within A | 0 | 0 | 0 | 0 | 0 |
| Within B | 0 | 0 | 0 | 0 | 75 |
| Across A and B, any side | 59,006 | Protocol-local | 47,562 | 59,006 | 218 |

| A final holdout overlaps with | Row keys | Packages | APK SHA-256 values | Malware families |
| --- | ---: | ---: | ---: | ---: |
| B train | 0 | 35 | 0 | 13 |
| B validation | 0 | 0 | 0 | 4 |
| B dev-test | 0 | 11 | 0 | 6 |

All three tables use the [membership and source audit command](#membership-and-source-audit-command). The protected holdout guarantee across protocols is row-key isolation. The observed APK hashes were also disjoint. Package and family overlap means a future score from a temporal fit on the family holdout would have weaker isolation than a score from a family fit. The protocols also reuse each other's dev-test rows. A dev-test shares **4,015** rows with B train and **402** with B validation. B dev-test shares **11,694** rows with A train and **795** with A validation. The pre-registration calls for distinct fits and thresholds and uses A for acceptance. [Membership and source audit](#membership-and-source-audit-command) · [Registered evaluation rules](../docs/plans/apk_benchmark_prereg_v1.md#level-5-evaluation-and-acceptance).

## Upload feature availability

Both source headers match the [checked-in column manifest](../src/shield/apps/features_v2_columns.json) in full and in order. Its `columns` array lists every released field, and `recipe.features` lists every predictor in order with its exact Android permission name. The [recipe code](../src/shield/apps/features_v2.py) and the manifest agree on **v2.1**, **166** aligned request bits and recipe SHA-256 `d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e`. The recorded upstream revision is `c6ec342167bc449967a802824d068900ac8120c5`. The local archive and CSV digests match the registered values. [Membership and source audit](#membership-and-source-audit-command) · [Feature and artifact comparison](#feature-and-artifact-comparison-command).

| Released column groups | Columns from the [feature comparison](#feature-and-artifact-comparison-command) | Upload availability and role |
| --- | ---: | --- |
| Requested-permission bits | 166 | `Manifest.permissions` supplies exact requested names, including the exceptional namespaces below. These are the registered predictors. |
| Permission summaries, `nr_permissions`, `normal`, `dangerous`, `signature`, `custom_yes`, `nr_custom`, `total_perm` | 7 | The app can count observed requests. Matching the release's protection-level and custom-permission definitions is unverified. Excluded. |
| Component counts, `Activities`, `NrServices` | 2 | The parser enumerates manifest components. Count parity is unverified for aliases, disabled components and duplicate names. Both source fields contain the text `None` for 368 malware and 274 benign rows. Excluded. [Membership and source audit](#membership-and-source-audit-command) |
| Intent-filter counts, `NrIntServices`, `NrIntServicesActions`, `NrIntActivities`, `NrIntActivitiesActions`, `NrIntReceivers`, `NrIntReceiversActions`, `TotalIntentFilters` | 7 | The parser reads actions and filters. The release has aggregate counts with unverified definitions and lacks named action indicators. Excluded. |
| Archive sizes and file count, `CFileSize`, `UFileSize`, `FilesInsideAPK` | 3 | Static ZIP metadata is available to the upload scanner. Excluded as shortcut-prone metadata. |
| File dates, `EarliestModDate`, `HighestModDate` | 2 | Static archive timestamps can be inspected. Exact extraction parity is unverified. The benchmark uses `HighestModDate` as a split proxy only. |
| Identifiers, `Package`, `sha256` | 2 | The manifest exposes the package and the upload bytes can be hashed. Split or audit metadata only. |
| `Malware`, `MalFamily`, `TimesSubmitted`, `Scanners`, `Detection_Ratio` | 5 | Target, family metadata and VirusTotal counts are unavailable from static upload bytes and would expose or proxy the target. |
| System-call columns through `nr_syscalls` and `NrContactedIps` | 290 | Require execution data unavailable to the static upload path. Excluded. |

The upload path runs `check_apk` through the API or worker pool. The parser reads manifest `uses-permission`, `uses-permission-sdk-23` and `uses-permission-sdk-m` declarations. `extract_v2` uses case-sensitive exact names in that set and inspects at most **4,096** entries. A request bit describes the declaration. Runtime grants, service guards, and permissions hidden by an unreadable manifest are outside that input. `extract_v2` can return all zeros for missing manifest data. A failed parse needs an explicit scoring policy. The app currently calls `permission_classifier.score`. It already extracts SDK levels, DEX references and signer or native-library evidence. The release lacks aligned columns for these signals. [Upload path commands](#upload-path-commands) · [Feature comparison](#feature-and-artifact-comparison-command).

### Frozen L3 model versus the benchmark recipe

The ignored `models/apk/permission_classifier_v1.json` read from the parent checkout has SHA-256 `5a3d68c948a2b533a020d1a162e827b7c785ccd28325f1b30901b134207d6f1b`. It has **209** features from TUNADROMD. The benchmark recipe shares **117** suffixes with it and **114** exact runtime names. There are **92** L3-only suffixes and **49** benchmark-only suffixes. The older Lv2b status in the plan and the [schema report](kronodroid_schema_v1.md) describe **160** predictors. The preregistration and the current code include the corrected namespace mappings below. [Feature comparison](#feature-and-artifact-comparison-command) · [Plan and pin commands](#plan-and-pin-commands).

| Permission in [BUGS.md](../BUGS.md) | Exact name in the current recipe | Frozen L3 runtime |
| --- | --- | --- |
| `ADD_VOICEMAIL` | `com.android.voicemail.permission.ADD_VOICEMAIL` | Correct declarations cannot set the bit. L3 looks under `android.permission`. |
| `READ_VOICEMAIL` | `com.android.voicemail.permission.READ_VOICEMAIL` | Correct declarations cannot set the bit. L3 looks under `android.permission`. |
| `WRITE_VOICEMAIL` | `com.android.voicemail.permission.WRITE_VOICEMAIL` | Correct declarations cannot set the bit. L3 looks under `android.permission`. |
| `INSTALL_SHORTCUT` | `com.android.launcher.permission.INSTALL_SHORTCUT` | Absent from the frozen feature list. |
| `UNINSTALL_SHORTCUT` | `com.android.launcher.permission.UNINSTALL_SHORTCUT` | Absent from the frozen feature list. |
| `SET_ALARM` | `com.android.alarm.permission.SET_ALARM` | Absent from the frozen feature list. |

All six corrected bits can be set by corresponding manifest requests with the current extractor. The old training script explicitly excluded the launcher shortcut and alarm suffixes. The frozen L3 evaluation grouped and weighted exact profiles from TUNADROMD, and its app gate requires at least two aligned requests. The registered comparison uses unit-weight KronoDroid rows and its own fixed recipe logistic and permission-count baselines. Its family dev-test acceptance compares paired average precision against both baselines. The old L3 report measures a different population and protocol. [Feature comparison](#feature-and-artifact-comparison-command) · [Upload path commands](#upload-path-commands) · [Registered evaluation rules](../docs/plans/apk_benchmark_prereg_v1.md#level-5-evaluation-and-acceptance).

## Readiness gaps and risks

- **Temporal class balance.** B shifts from **42.79%** malware in training to **92.56%** in validation and **75.29%** in dev-test. Only **630** validation rows are benign. Validation-derived calibration and thresholds will reflect that sample. The family dev-test is **44.14%** malware. The registered time comparison is reporting-only and uses a file-modification date proxy. [Membership and source audit](#membership-and-source-audit-command) · [Registered protocol](../docs/plans/apk_benchmark_prereg_v1.md#b-time-split-and-cross-split-protection).
- **Repeated permission profiles and source shortcuts.** The registered validation audit found exact training profiles for **56.76%** of A malware and **82.01%** of A benign, and **58.37%** of B malware and **64.13%** of B benign. These are existing validation measurements. Distinct package and APK hashes leave identical feature vectors possible. Source membership determines the label and permission count already performs strongly on validation. The preregistration requires a novel-profile readout. [Registered validation checks command](#registered-validation-checks-command).
- **Coverage and applicability.** The registered data supports binary global malware labels. It lacks a curated Indian loan, betting, or KYC cohort and labels for those product categories. The family evaluation excludes the largest families and caps support per family. Static permission bits leave execution, payload behavior, and most other upload evidence outside the comparison. KronoDroid's handling of SDK-qualified declarations is unverified. The dataset approval is for local research use. [APK plan and approval](../docs/plans/apk_levels.md#13-open-owner-decisions) · [Registered protocol](../docs/plans/apk_benchmark_prereg_v1.md).
- **Dependency and runtime wiring.** O5 approves the model comparison. `codex-pins:requirements.txt` pins `lightgbm==4.7.0` and `scikit-learn==1.9.1`. This branch's requirements list the same scikit-learn pin and lack LightGBM. Runtime loading and warning-only integration are design work if a candidate passes. [Plan and pin commands](#plan-and-pin-commands) · [Upload path commands](#upload-path-commands).

## Verification commands

### File location commands

```zsh
pwd && git branch --show-current
for p in data/reference/apk_benchmark/v1/{train,validation,dev_test,final_holdout,time_train,time_validation,time_dev_test,families}.csv data/reference/apk_kronodroid/{real_malware_v1,real_legitimate_v1}.{zip,csv} models/apk/permission_classifier_v1.json; do
  for root in "$PWD" /Users/kiyo/scam-project; do
    if test -f "$root/$p"; then print -r -- "present $root/$p"; else print -r -- "missing $root/$p"; fi
  done
  git check-ignore -v -- "$p"
done
ls -ld .venv .venv/bin/python
```

### Source discovery and build commands

```zsh
git grep -l KronoDroid -- scripts src
git grep -l permission_classifier -- scripts src
git log -1 --format='%h %s' -- src/apk_splits.py
cat src/apk_splits.py
rg -n '^(def |class |[A-Z][A-Z0-9_]+\s*[:=])|\.csv|\.json|parquet' src/apk_splits.py scripts/kronodroid_schema.py scripts/apk_validation_baselines.py scripts/train_apk_classifier.py src/shield/apps/features_v2.py src/shield/apps/permission_classifier.py
sed -n '35,78p' docs/plans/apk_benchmark_prereg_v1.md
```

### Membership and source audit command

This command counts shared identifiers without printing them. It reads the protected membership's metadata for the requested inventory.

```zsh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

root = Path('/Users/kiyo/scam-project')
prereg = Path('docs/plans/apk_benchmark_prereg_v1.md').read_text()
def digest(raw):
    return hashlib.sha256(raw).hexdigest()

names = ('train', 'validation', 'dev_test', 'final_holdout',
         'time_train', 'time_validation', 'time_dev_test')
members = {}
directory = root / 'data/reference/apk_benchmark/v1'
for side in (*names, 'families'):
    path = directory / (side + '.csv')
    raw = path.read_bytes()
    sha = digest(raw)
    assert f'| `{path.name}` | `{sha}` |' in prereg
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8'), newline=''))
    rows = list(reader)
    assert all(None not in row and None not in row.values() for row in rows)
    print(path.name, len(rows), len(reader.fieldnames), ','.join(reader.fieldnames), sha)
    if side == 'families':
        family_inventory = Counter({(r['side'], r['MalFamily']): int(r['rows']) for r in rows})
        assert len(family_inventory) == len(rows)
    else:
        assert all(r['side'] == side.removeprefix('time_') for r in rows)
        members[side] = {(r['file'], int(r['row_index'])): int(r['group_id']) for r in rows}
        assert len(members[side]) == len(rows)

metadata = {}
schema = []
for stem, label in (('real_malware_v1', 'malware'), ('real_legitimate_v1', 'benign')):
    archive = root / 'data/reference/apk_kronodroid' / (stem + '.zip')
    member = stem + '.csv'
    archive_sha = digest(archive.read_bytes())
    with ZipFile(archive) as zipped:
        assert zipped.namelist() == [member]
        raw = zipped.read(member)
    csv_sha = digest(raw)
    assert f'| {label.title()} | `{archive_sha}` | `{csv_sha}` |' in prereg
    reader = csv.reader(io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8-sig', newline=''))
    header = next(reader)
    schema.append(header)
    idx = {c: header.index(c) for c in
           ('Package', 'sha256', 'MalFamily', 'Malware', 'Detection_Ratio',
            'Activities', 'NrServices')}
    labels = Counter()
    definite = missing_component = 0
    for row_index, row in enumerate(reader):
        assert len(row) == len(header)
        labels[row[idx['Malware']]] += 1
        family = row[idx['MalFamily']] if label == 'malware' else ''
        ratio = float(row[idx['Detection_Ratio']] or 'nan')
        eligible = bool(family) and ratio > 0 if label == 'malware' else ratio == 0
        definite += eligible
        missing_component += (row[idx['Activities']] == 'None'
                              and row[idx['NrServices']] == 'None')
        metadata[member, row_index] = (label, row[idx['Package']],
                                      row[idx['sha256']].strip().lower(), family, eligible)
    print(archive.name, member, sum(labels.values()), len(header), dict(labels),
          'definite', definite, 'both component counts None', missing_component,
          archive_sha, csv_sha)
manifest = json.loads(Path('src/shield/apps/features_v2_columns.json').read_bytes())
assert schema[0] == schema[1] == manifest['columns']
print('both source headers match recorded column order')

sets = {}
families_seen = Counter()
for side, membership in members.items():
    keys = ('row_key', 'group_id', 'package', 'sha256', 'malware_family')
    values = {key: set() for key in keys}
    labels = Counter()
    group_to_unit = defaultdict(set)
    unit_to_group = defaultdict(set)
    for row_key, group in membership.items():
        label, package, sha, family, eligible = metadata[row_key]
        assert eligible and package and re.fullmatch(r'[0-9a-f]{64}', sha)
        labels[label] += 1
        unit = ('family', family) if family and not side.startswith('time_') else ('package', package)
        group_to_unit[group].add(unit)
        unit_to_group[unit].add(group)
        if family and not side.startswith('time_'):
            families_seen[side, family] += 1
        for key, value in zip(keys, (row_key, group, package, sha, family)):
            if key != 'malware_family' or value:
                values[key].add(value)
    assert all(len(v) == 1 for v in (*group_to_unit.values(), *unit_to_group.values()))
    sets[side] = values
    total = sum(labels.values())
    print(side, total, labels['malware'], labels['benign'],
          f"{100*labels['malware']/total:.2f}%",
          {k: len(values[k]) for k in keys[1:]})
assert family_inventory == families_seen
print('family inventory agrees', family_inventory == families_seen)

def crossings(sides, keys):
    seen = {k: Counter() for k in keys}
    for side in sides:
        for key in keys:
            seen[key].update(sets[side][key])
    return {k: sum(n > 1 for n in counts.values()) for k, counts in seen.items()}

keys = tuple(sets['train'])
print('A cross-side', crossings(names[:4], keys))
print('B cross-side', crossings(names[4:], keys))
for other in names[4:]:
    print('A final versus', other, {k: len(sets['final_holdout'][k] & sets[other][k])
                                  for k in keys if k != 'group_id'})
for left, rights in [('dev_test', ('time_train', 'time_validation')),
                     ('time_dev_test', ('train', 'validation'))]:
    print(left, 'versus other training and validation row keys',
          {right: len(sets[left]['row_key'] & sets[right]['row_key']) for right in rights})
print('A versus B, any side', {
    key: len(set.union(*(sets[s][key] for s in names[:4]))
             & set.union(*(sets[s][key] for s in names[4:])))
    for key in keys if key != 'group_id'})
PY
```

### Feature and artifact comparison command

```zsh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
from collections import Counter
import hashlib
import json
from pathlib import Path
from runpy import run_path

f = run_path('src/shield/apps/features_v2.py')
manifest = json.loads(Path('src/shield/apps/features_v2_columns.json').read_bytes())
recipe = manifest['recipe']
assert recipe['version'] == f['RECIPE_VERSION'] and recipe['hash'] == f['RECIPE_HASH']
assert [(r['name'], r['full_name']) for r in recipe['features']] == [
    (r['name'], r['full_name']) for r in f['FEATURES']]
v2 = {r['name']: r['full_name'] for r in recipe['features']}
groups = f['classify_columns'](manifest['columns'])
assert {col for col, group in groups.items() if group == 'permission_bit'} == v2.keys()
print('recipe', recipe['version'], recipe['hash'])
print('column groups', sorted(Counter(groups.values()).items()))
print('aligned namespace counts', Counter(name.rsplit('.', 1)[0] for name in v2.values()))
print('extractor permission input cap', f['MAX_PERMISSIONS'])
print('source revision', manifest['repository_revision'])
path = Path('/Users/kiyo/scam-project/models/apk/permission_classifier_v1.json')
raw = path.read_bytes()
model = json.loads(raw)
old = set(model['features'])
common = old & v2.keys()
same = sum(v2[name] == f['PERMISSION_PREFIX'] + name for name in common)
print('frozen L3', len(old), 'artifact digest', hashlib.sha256(raw).hexdigest())
print('shared suffixes', len(common), 'shared exact names', same,
      'L3-only suffixes', len(old - v2.keys()), 'v2.1-only suffixes', len(v2.keys() - old))
for name, full in sorted(f['VERIFIED_NAMES'].items()):
    print(name, full, 'L3 feature' if name in old else 'absent from L3')
PY
```

### Upload path commands

```zsh
sed -n '150,176p;269,308p;600,647p' src/shield/apps/apk_format.py
sed -n '310,342p' src/shield/api/main.py
sed -n '370,447p;575,605p' src/shield/apps/apk.py
cat src/shield/apps/{permission_classifier,features_v2}.py
git grep -n 'extract_v2' -- src scripts
rg -n 'bytes.*sha256|sha256\(' src/shield/apps/hash_reputation.py
rg -n '/api/check-file|@app.post' src/shield/api/main.py
rg -n 'TUNADROMD|profile|eligibility' reports/apk_classifier_v1.md | head -17
rg -n 'wrong namespace' BUGS.md
```

### Registered validation checks command

```zsh
sed -n '52,104p' docs/plans/apk_benchmark_prereg_v1.md
```

### Plan and pin commands

```zsh
sed -n '125,136p;166,179p;225,235p;243,285p' docs/plans/apk_levels.md
sed -n '583,633p' reports/kronodroid_schema_v1.md
git show codex-pins:requirements.txt | rg -in 'lightgbm|scikit-learn'
rg -n 'lightgbm|scikit-learn' requirements.txt
```

## Open questions for the Level 5 design

- Which family-trained artifact will be eligible for the final holdout, given the temporal fits' package and family overlap?
- How will the comparison quantify calibration and threshold stability under the temporal class-prior shift and small validation negative class?
- How will repeated profiles and the permission-count shortcut be interpreted alongside the registered novel-profile and family-macro results?
- What should the app do when the manifest is unreadable, the request vector is all zeros, or very few aligned permissions are present?
- What evidence will establish extraction parity for the corrected namespaces, SDK-qualified permission tags, and bundle base manifests?
- How will the training entry point locate and verify the ignored frozen files, and how will the model bundle record the recipe, split hashes and pins?
- What evidence would support any future claims about Indian scam categories or additional static features?
