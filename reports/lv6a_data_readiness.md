# Lv6a bank-name impersonation data readiness

The local RBI lending directory can supply app-name and package pairs for a limited Lv6a comparison. The raw workbook also has regulated-entity and app-owner fields. The inspected lists do not supply trusted signer fingerprints or a verified mapping from general bank-brand aliases to official Android packages. The APK catalogue in this checkout is empty. [Prior inventory](lv6a_impersonation_inventory.md) · [Level plan](../docs/plans/apk_levels.md#9-level-6-indicators-and-evidence-explorer)

The checkout guard `pwd && git branch --show-current` returned `/Users/kiyo/scam-lv6data` and `codex-lv6data`. The ignored RBI JSON files and the two requested CSVs were absent from this checkout. Their same-relative-path copies were read from `/Users/kiyo/scam-project`. The count commands that needed Python used that checkout’s existing `.venv` because this checkout has none. The raw RBI downloads were read where they already reside. The work used local files and static source review. APK runtime behavior is **not verified** because no APK was opened and no tests were run.

## Local lists

Counts exclude headers. For source literals, the columns are the fields represented by each entry. The identity column reports the package, app-label, issuer and signer fields in that order. For the workbook, issuer means the regulated entity or listed app owner. It does not mean the issuer of a signing certificate. The workbook headers are shown below the table.

| Local path or source list | Git status | Rows and command | Columns or fields | Package / app label / issuer / signer | Use in the APK path |
| --- | --- | --- | --- | --- | --- |
| `/Users/kiyo/Downloads/Digital Lending App (1).xlsx` and `/Users/kiyo/Downloads/Digital Lending App.xlsx` | Outside both Git worktrees | **3,091** and **3,038**, respectively ([Workbook](#workbook)) | Shared header below | Package is embedded in supported store-link text according to the builder / yes, DLA name / yes, regulated entity and DLA owner fields / no | The APK scanner reads the normalized JSON. The workbook can supply an entity/owner cross-reference alongside listed lending-app names and package IDs where present. |
| `data/reference/rbi_digital_lending_apps.json` | Git-ignored, sibling copy | **441** package rows and **1,183** name entries ([JSON](#json)) | `version`, `apps` (`package`, `label`), `names` (strings) | Yes, in `apps` / yes / no / no | With the file at the configured path, APK analysis compares the manifest package and the normalized literal label against `apps`. The separate App name lookup can use `names`. Name-only entries cannot supply an expected package. |
| `data/reference/rbi_digital_lending_apps.meta.json` | Git-ignored, sibling copy | One metadata object recording **3,091** export rows, **441** package rows and **1,183** names ([JSON](#json)) | `source`, `built_utc`, `input_sha256`, `export_rows`, `apps`, `names`, `added`, `removed`, `rebuilt_utc` | No / no / no / no | Provides source-date context. `input_sha256` describes the export file. |
| `data/final/apps.csv` | Git-ignored, sibling copy | **7,299** ([CSV](#csv)) | `permissions`, `n_permissions`, `label`, `source`, `perm_hash`, `split` | No / no, `label` is a numeric dataset class / no / no | Permission dataset. `perm_hash` identifies a permission set. The CSV supplies no identity comparison. |
| `data/final/typosquat_candidates.csv` | Git-ignored, sibling copy | **975** ([CSV](#csv)) | `seed`, `domain`, `punycode`, `method`, `is_idn` | No / no / no / no | Generated web-domain lookalikes. A domain or its Punycode representation supplies no Android package ownership evidence. |
| `src/gen_typosquat.py` `SEEDS` | Tracked | **18** ([Source lists](#source-lists)) | Seed domain | No / no / no / no | Web-domain inputs to the typosquat generator. |
| `src/shield/apps/sdk_namespaces.json` | Tracked | **34** ([JSON](#json)) | `prefix`, `library`, `vendor`, `kind`, `source` | DEX class prefix only / no, library name / no, SDK vendor only / no | The DEX scanner uses prefixes to attribute code to SDKs. A bundled SDK prefix says nothing about ownership of the manifest package. |
| `reports/sdk_namespaces_candidates.md` | Tracked | **16** ([SDK tables](#sdk-tables)) | `Library`, `Vendor`, `Kind`, `Package prefix`, `Source URL`, `Status` | DEX class prefix only / no, library name / no, SDK vendor only / no | Review notes. The scanner reads the active JSON registry. |
| `reports/sdk_namespaces_proposed_rows.md` | Tracked | **3** ([SDK tables](#sdk-tables)) | `SDK`, `Proposed prefix`, `Official source`, `Read date`, `Confidence and scope` | Proposed DEX class prefix only / no, SDK name / no / no | Proposed SDK attribution rows. They supply no app identity comparison. |
| `src/shield/messages/invest_rules.py` `RULES` | Tracked | **12** ([Source lists](#source-lists)) | Rule code, evidence ID, detector, verdict floor, radar tag, display title | No / no / no, includes authority-claim wording / no | Investment tactics and registration claims are text evidence. The APK identity matcher does not consume these rules. |
| `src/shield/apps/lending.py` `WORDS`, `CORE_WORDS` | Tracked | **13** and **8** ([Source lists](#source-lists)) | Lending word | No / no, generic words / no / no | Already used for lending clues, including the loan-label/package mismatch and the conditions for an RBI directory miss to raise concern. |
| `src/shield/apps/manifest_signals.py` `SYSTEM_NAMES` | Tracked | **5** ([Source lists](#source-lists)) | System-like label | No / yes, literal system-style terms / no / no | Already checked against the literal manifest label for the unusual-label finding. Supplies no bank identities. |
| `src/shield/links/brands_india.json` | Tracked | **22** ([JSON](#json)) | `brand`, `tokens`, `tlds`, `owned` | No / brand aliases only / brand name without a regulated-entity or Android publisher mapping / no | Web brand words can seed claim detection. The existing ownership fields describe domains. |
| `src/shield/links/exact_brands.json` | Tracked | **41** ([JSON](#json)) | `brand`, `labels`, `official`, `source` | No / registered-domain aliases only / brand name without a regulated-entity or Android publisher mapping / no | Web aliases and official domains. APK code would need a separate package reference for the claim. |
| `src/url_features.py` `BRANDS` | Tracked | **26** ([Source lists](#source-lists)) | Brand token, associated registered domains | No / brand tokens only / no / no | URL features and lexical checks. The APK identity matcher does not use the mapping. |
| `src/shield/transactions/claims.py` `ID_WORDS`, `PAY_APPS`, `GOVT`, `BRANDS` | Tracked | **20**, **15**, **20**, **33**, respectively ([Source lists](#source-lists)) | Payment cue, app/service token, authority token, or brand token | No / app or brand wording only / authority wording only / no | UPI local-part wording. The named terms can suggest claims. A claimed name supplies no package or signer association. |
| `src/shield/transactions/handles.py` `HANDLES` | Tracked | **30** ([Source lists](#source-lists)) | UPI handle, `name`, `kind` | No / bank or service display name / UPI handle’s named bank or service only / no | UPI handle attribution, with no Android identity fields. |
| `src/shield/email/rules.py` `_AGENCY_NAMES` | Tracked | **5** ([Source lists](#source-lists)) | Agency alias, display name | No / agency names only / agency wording only / no | Email claim detection. The APK identity matcher does not consume these aliases. |
| `src/shield/apps/catalog.json` | Tracked | **0** ([JSON](#json)) | `version`, `apps`. APK loader accepts `package`, `label` and optional `signers_sha256` per app row. | No populated fields | The upload path reads the catalogue for copycat and exact-package signer comparison. The separate name-lookup screen has its own empty-catalogue behavior. |

**Workbook columns** · unnamed first column, `Sr. No`, `Entity Name`, `Website of RE`, `Entity Type`, `Name of the DLA`, `Name of the owner of DLA (Self-owned/ name of LSP in case DLA is of LSP)`, `Available on (Website/ Name of app store)`, `Link to DLA`, `Name of Grievance Redressal Officer`, `Email id of Grievance Redressal Officer`, `Telephone number of Grievance Redressal Officer`, `Mobile number of Grievance Redressal Officer`. The newer workbook’s count agrees with the stored metadata and the D33–D35 note. The exact file association is **not verified** because the audit was limited to headers and counts. Which entries cover a given bank brand is **not verified** for the same reason. [Project note](../CLAUDE.md#L63) · [Decisions](../docs/decisions/README.md) · [RBI copy builder](../scripts/update_rbi_list.py)

## Could make today / missing

- **Label vs package today, in the current scanner.** A readable literal or supported resolved label can produce the informational `apps.label_package_mismatch` when it shares no significant word with the manifest package. The catalogue’s stronger `apps.copycat` comparison uses the literal manifest label or package similarity and requires populated reference rows. The empty catalogue supplies none. [APK scanner](../src/shield/apps/apk.py#L463)
- **Label vs package today, with local data for Lv6a.** The sibling RBI `apps` rows supply a cited, limited set of listed lending-app names and expected packages. The existing RBI upload code checks exact package membership and notes a normalized literal-label match when the package is absent from the directory. Lv6a could compare a recognized listed label to the package or packages linked to that label specifically. Two packages can both appear in the directory while belonging to different app labels. Name-only rows and brand wording lists can recognize possible claims and leave package ownership unknown. The existing catalogue and RBI label comparisons take the literal label, so matching a resource-resolved label or other resolved strings would need a Lv6a code change. [APK scanner](../src/shield/apps/apk.py#L550) · [Name lookup](../src/shield/apps/engine.py#L27)
- **Label vs signer.** The APK reader can obtain certificate fingerprints from supported containers and separately check signature integrity. The catalogue signer comparison is keyed by an exact package, then compares the APK fingerprints with that package’s `signers_sha256` set. A label alone cannot select a reliable signer. A copied label on an unrelated package can be assessed against a known package mapping, while a reused official package string with a different signer needs an independently established reference fingerprint set. The inspected lists contain no such sets. [APK scanner](../src/shield/apps/apk.py#L463) · [APK format reader](../src/shield/apps/apk_format.py#L608)
- **Missing for general bank coverage.** A cited mapping from bank-brand aliases to their official Android packages or validated namespaces, including multiple legitimate packages per brand, is still needed for cases the lending directory does not cover. The raw workbook can inform entity ownership for its lending entries. Domain aliases, UPI handles and SDK prefixes supply no Android ownership evidence. Completeness of the RBI snapshot for any particular brand and reuse terms for distributing its rows are **not verified**. This audit checked the local table structure and recorded provenance. [Level plan](../docs/plans/apk_levels.md#9-level-6-indicators-and-evidence-explorer) · [RBI copy builder](../scripts/update_rbi_list.py)

## Verification commands

### Git and file locations

```sh
pwd && git branch --show-current
git ls-files -- scripts/update_rbi_list.py src/shield/{apps/{catalog.json,sdk_namespaces.json,manifest_signals.py,lending.py},messages/invest_rules.py,links/{brands_india.json,exact_brands.json},transactions/{claims,handles}.py,email/rules.py} reports/sdk_namespaces_{candidates,proposed_rows}.md src/{url_features,gen_typosquat}.py
git check-ignore -v -- data/reference/rbi_digital_lending_apps{,.meta}.json data/final/{apps,typosquat_candidates}.csv
git -C /Users/kiyo/scam-project check-ignore -v -- data/reference/rbi_digital_lending_apps{,.meta}.json data/final/{apps,typosquat_candidates}.csv
for relative in data/reference/rbi_digital_lending_apps.json data/reference/rbi_digital_lending_apps.meta.json data/final/apps.csv data/final/typosquat_candidates.csv .venv/bin/python; do
  for root in "$PWD" /Users/kiyo/scam-project; do
    if test -f "$root/$relative"; then printf 'present %s\n' "$root/$relative"; else printf 'missing %s\n' "$root/$relative"; fi
  done
done
```

### Workbook

The count follows the builder’s worksheet and data-row rule. A row after the header counts when the DLA name or link column is nonblank. The command prints header strings and aggregate counts.

```sh
/Users/kiyo/scam-project/.venv/bin/python -I -B - <<'PY'
import runpy
from pathlib import Path

reader = runpy.run_path('scripts/update_rbi_list.py')
downloads = Path('/Users/kiyo/Downloads').resolve()
for filename in ('Digital Lending App.xlsx', 'Digital Lending App (1).xlsx'):
    path = (downloads / filename).resolve(strict=True)
    assert path.parent == downloads
    rows = reader['read_xlsx'](path)
    for index, row in enumerate(rows[:30]):
        fields = [' '.join(cell.split()) for cell in row]
        name = next((i for i, field in enumerate(fields) if field.lower().startswith(reader['NAME_HEADS'])), None)
        link = next((i for i, field in enumerate(fields) if field.lower().startswith(reader['LINK_HEADS'])), None)
        if name is not None and link is not None:
            count = sum(len(item) > max(name, link) and bool(item[name].strip() or item[link].strip())
                        for item in rows[index + 1:])
            print(filename, count, fields)
            break
    else:
        raise SystemExit(f'DLA header not found in {filename}')
PY
```

### JSON

```sh
jq -c '{container_fields:keys_unsorted, rows:(.apps|length)}' src/shield/apps/catalog.json
jq -c '{container_fields:keys_unsorted, packages:(.apps|length), package_row_fields:(.apps|map(keys_unsorted)|unique), names:(.names|length), name_row_types:(.names|map(type)|unique)}' /Users/kiyo/scam-project/data/reference/rbi_digital_lending_apps.json
jq -c '{fields:keys_unsorted, export_rows, apps, names}' /Users/kiyo/scam-project/data/reference/rbi_digital_lending_apps.meta.json
jq -c '{rows:length, fields:(map(keys_unsorted)|unique)}' src/shield/apps/sdk_namespaces.json
jq -c '{rows:(.brands|length), fields:(.brands|map(keys_unsorted)|unique)}' src/shield/links/{brands_india,exact_brands}.json
```

### CSV

```sh
/Users/kiyo/scam-project/.venv/bin/python -I -B - <<'PY'
import csv
from pathlib import Path

base = Path('/Users/kiyo/scam-project/data/final')
for name in ('apps.csv', 'typosquat_candidates.csv'):
    with (base / name).open(newline='', encoding='utf-8-sig') as stream:
        rows = csv.reader(stream)
        print(name, next(rows), sum(1 for row in rows if row))
PY
```

### SDK tables

```sh
for file in reports/sdk_namespaces_{candidates,proposed_rows}.md; do
  awk '/^\|/ {if (!n++) print FILENAME, $0} END {print FILENAME, n-2}' "$file"
done
```

### Source lists

The AST count reads declarations without importing the project’s runtime modules. During source inspection, a terminal excerpt displayed more than three values from the built-in lending and system-word lists. The table and count commands omit example values.

```sh
/Users/kiyo/scam-project/.venv/bin/python -I -B - <<'PY'
import ast
import json
from pathlib import Path

checks = {
    'src/shield/apps/lending.py': ('WORDS', 'CORE_WORDS'),
    'src/shield/apps/manifest_signals.py': ('SYSTEM_NAMES',),
    'src/shield/messages/invest_rules.py': ('RULES',),
    'src/shield/email/rules.py': ('_AGENCY_NAMES',),
    'src/shield/transactions/claims.py': ('ID_WORDS', 'PAY_APPS', 'GOVT'),
    'src/shield/transactions/handles.py': ('HANDLES',),
    'src/url_features.py': ('BRANDS',),
    'src/gen_typosquat.py': ('SEEDS',),
}
word_sets = {}
for filename, names in checks.items():
    counted = set()
    for item in ast.parse(Path(filename).read_text()).body:
        if isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name):
            name = item.targets[0].id
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            name = item.target.id
        else:
            continue
        if name not in names:
            continue
        value = item.value
        if isinstance(value, ast.Call):
            words = value.args[0]
            if isinstance(words, ast.Call):
                entries = set(ast.literal_eval(words.func.value).split())
            else:
                entries = set(ast.literal_eval(words))
            word_sets[name] = entries
        else:
            entries = value.keys if isinstance(value, ast.Dict) else value.elts
        counted.add(name)
        print(filename, name, len(entries))
    assert counted == set(names)
brands = json.loads(Path('src/shield/links/brands_india.json').read_text())['brands']
tokens = {token for row in brands for token in row['tokens'] if len(token) >= 3 and token.isalpha()}
print('src/shield/transactions/claims.py', 'BRANDS', len(tokens - word_sets['GOVT'] - word_sets['PAY_APPS']))
PY
```

### Workspace status

```text
$ GIT_OPTIONAL_LOCKS=0 git status --short
?? reports/lv6a_data_readiness.md
```

## Open questions for Lv6a

- Should the initial indicator cover only lending-app identities supported by the local RBI copy, with other bank-name claims left informational?
- What evidence is sufficient to connect a bank alias to listed packages, including apps operated by a service provider or a related entity?
- Which listed packages should be accepted together when a bank or app name maps to multiple legitimate editions?
- Which literal labels, resource-resolved labels or other resolved strings should count as an app’s own claim?
- How should the indicator handle ambiguous aliases, name-only listings and absent or stale reference coverage?
- If trusted signer references become available locally, how should key rotation and different distribution channels be represented?
