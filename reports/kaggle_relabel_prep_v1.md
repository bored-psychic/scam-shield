# Kaggle relabel preparation v1

2026-11-07. **Packaging acceptance completed. No upload or training occurred.**
The resumed build and verify exited 0 after the user authorized guarded,
read-only public translation-parent mapping inspection. The five-file package
is at `data/kaggle_upload/relabel_v1/`. Both revised focused test runs passed
37 tests each. The unchanged loader passed the isolated CPU-only load check.
The original provenance-blocked build and all earlier failures are recorded
below; nothing was concealed or treated as a pass.

## Package inventory

Exactly these five regular files exist at the package root. Byte sizes and
hashes were independently checked by verify; metadata hashes the four CSVs,
while its own SHA-256 is recorded externally here.

| Upload file | Bytes | SHA-256 |
| --- | ---: | --- |
| build_meta.json | 6660 | 5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5 |
| messages.csv | 107954393 | d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07 |
| messages_adv_test.csv | 737052 | d254d17ff0a76f43832e4c5597fedd679636cafdbb1696d57ea2edd1b5476eb0 |
| messages_aug.csv | 9925157 | 7ad90d06e7afeab76a5d446626bef93fa0f5f4cb0bd6748b5f35a9da1dc248b6 |
| split_map.csv | 1931080 | 8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c |

Total package bytes: **120554342**. No parent manifests, private data,
source code, cache, report or extra file is in the upload folder.

## Original inputs, identities and exact field bytes

All five original inputs are unchanged. SHA-256 before and after build and
verify matches; the final scope check also verifies these exact fingerprints.
Input paths below are under data/final/.

| Original input | Rows | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| messages.csv | 49931 | 107754649 | 1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700 |
| messages_adv_test.csv | 1862 | 737052 | bf80b7ab1a82dcdf3c2f386b8699c2855384b6af0a13e8c440f8e02853b0dd1c |
| messages_aug.csv | 20022 | 9925157 | 220982fd972373df8490b8fde821b9615255b530bff9820dd652f614306ab5e2 |
| messages_relabel_v1.csv | 49931 | 108004325 | dfc69c488dc5942e2c15873a7ae939df929d794c4b13ec996367f7b2140e93e2 |
| split_map.csv | 49931 | 1931080 | 8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c |

The original messages hash equals the shipped MuRIL metadata and the prior
relabel report: 1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700.
The split-map whole-file hash equals both original and trainer/notebook
tripwire: 8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c.
Split-map whole-file bytes are preserved. All 49,931 main identities are unique
and remain in original order, with train 38,953 / val 5,267 / test 5,711. All
20,022 augmentation and 1,862 adversarial rows remain in original order.

The supplied relabel copy has exactly the original 19 fields in original order,
then label_orig and label_v2. Every original field, including original label,
was checked against the original CSV as UTF-8 field bytes. label_orig matches
the original target for every row. Exactly 979 label_v2 values differ, all 1 → 0
in category-other uci_sms_spam/scam_ham_india rows. The prior report describes
1,524 audited rows: 868 promo + 111 genuine changes, 545 retained fraud labels.
The separate original audit dataset was not opened. Historical annotation
identity still has no independent historical text-hash anchor.

All upload text and split field UTF-8 bytes compare exactly with their original
inputs, preserving embedded newlines without normalization. Every other
non-label field, row and ordering is unchanged. Main label_orig is retained;
label becomes the relabelled target and label_v2 is synchronized. Only two
label_v2 fields change relative to the supplied relabel copy, for translations.
Derived files change label only. No translation or augmentation was regenerated.
CSV uses stdlib csv, UTF-8, newline="", with no NA coercion. Synthetic tests
exercise literal NA, Unicode, CRLF/LF and byte equality. Field-byte preservation
is distinct from whole-CSV equality: messages/derived CSV hashes change; only
split_map.csv is claimed as a whole-file byte-identical copy.

## Authorized translation mapping: every row resolved

Before content reads, the exact paths below were announced. Directory discovery
listed only allowed public indic folders; no protected or phone folder was
listed. The older translated_final_2026-10-07.csv was discovered by name but
not opened. No raw public parent source file was needed. The only new data
reads were these immediately projected columns, not message/source/sender/note
fields. Guard checks are lexical before lstat/open, reject protected/phone
locations and symlinks, then enforce the public indic subtree.

| Mapping file | Selected columns | Rows | Projected SHA-256 |
| --- | --- | ---: | --- |
| data/external/indic/translate_in/parents_2026-10-07.csv | parent_id, parent_hash, label | 735 | 481206421582cc9ae047e0d88efffe15d7b7c9a86381d56f8a12505b28fe1164 |
| data/external/indic/translated/translated_final_2026-10-21.csv | text_hash, parent_id, parent_hash, label | 1202 | 93da2a94d029281efc5cde708d74ff9c0d804d7d2699c55eef569456f42f49c6 |

Fingerprints above hash canonical JSON of the selected columns in CSV order,
not entire manifest bytes. Selected-column fingerprints were unchanged before
and after package construction and the isolated check. Unselected message
fields were discarded during CSV parsing and never retained in results/logs.
The parent list has 735 rows (625 label 0, 110 label 1); the final translation
manifest has 1,202 rows. Only the 1,142 translations already in the frozen main
CSV are packaged; the other 60 were already absent and were not deleted here.
The 1,142 rows use 622 distinct English parent hashes.

Each stored translation hash joins exactly to the final manifest; parent_id
joins uniquely to the parent list; parent hashes and original labels agree
across both manifests and the main translation_of field. The former 994 missing
rows map to 544 English parents outside the main cohort. All are label 0.
The inspected select_benign/build_pool construction assigns label 0 only to
public otp_sms_preview parents; fraud-parent selection comes from existing
public main rows. This is source-code-supported public origin, not a claim
that raw preview text or authenticity was independently revalidated. No parent
source field or text was read from the manifests under the user projection rule.
Evidence fingerprints:

- data/sources.yaml: ad4a4d919115c6ba42b573364b8d3f2a67aabfce1278bb8463899da879611849
- src/translate_parents.py: e0cf0f288a34c4fc6290245d58d4fe10214fc1972cd9db241a347dbbf9369dd6

| Translation outcome | Rows | Label action |
| --- | ---: | --- |
| Previously unresolved, parent not relabelled | 994 | Retain existing label |
| Existing main parent not relabelled | 146 | Retain existing label |
| Existing main parent relabelled | 2 | Correct child to 0 in upload copy |
| Still unresolved | 0 | None |

A missing, ambiguous or conflicting mapping still fails rather than guessing.
No private comparison, fuzzy text, shared cluster or unverified position is
used to establish parenthood. All translations are now mapped to public parents.

## Applied lineage changes and reconciled counts

Unique stable text_hash identities resolve parent_hash/translation_of. Where
both links exist they must agree. orig_id corroborates original row position
and parent_hash; it never replaces a missing stable link. Augmentation source,
synthetic flag, cluster and split metadata also agree. All links resolve, with
zero ambiguous, missing, conflicting or cyclic links in the final analysis.

| File | Direct changes | Direct roots affecting children | Immediate parents of affected children | Affected linked children | Already correct affected children | Child changes | Transitive changes | Total target changes | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| messages.csv | 979 | 1 | 1 | 2 | 0 | 2 | 0 | 981 | 0 |
| messages_aug.csv | 0 | 807 | 809 | 2402 | 0 | 2402 | 2 | 2402 | 0 |
| messages_adv_test.csv | 0 | 79 | 79 | 141 | 0 | 141 | 0 | 141 | 0 |

Main reconciliation is **979 direct + 2 additional translations = 981**.
The two translations descend from one changed parent. Training augmentation
changes **2,400 direct-parent children + 2 transitive children = 2,402**; those
two augment the corrected translations. Adversarial changes are 141 children
of 79 directly relabelled test parents. Transitive counts are a subset of child
counts. Direct and child sets are disjoint (file,row identities); no row is
counted twice. Total changed target rows across the three files is **3,524**.
The affected-child counts above exclude unchanged-parent translations; their
complete mapping outcomes are separately reported. No affected child was
already correct. The unchanged 994 are not relabelled or silently removed.

| Output CSV | Label 0 | Label 1 |
| --- | ---: | ---: |
| messages.csv | 38263 | 11668 |
| messages_adv_test.csv | 141 | 1721 |
| messages_aug.csv | 2402 | 17620 |

## Provenance aggregates and remaining provenance limits

Public base origins follow build_text.py and local sources.yaml: local public
India corpora, published text corpora, local synth_india templates and public
synthetic/dialogue corpora. Derived origins are proved through parents rather
than the labels augmented/translated_indic alone. No builder, augmenter or
experiment module was imported or executed.

| Main source | Rows |
| --- | ---: |
| cmu_hinglish_dog | 478 |
| ealvaradob_phishing | 573 |
| fake_job_postings | 15966 |
| hinglish_conversations | 500 |
| india_fraud_final | 3200 |
| phishing_email | 17499 |
| scam_dialogue | 1598 |
| scam_ham_india | 2240 |
| synth_india | 1577 |
| translated_indic | 1142 |
| uci_sms_spam | 5141 |
| web_scams | 17 |

| Derived parent source | Training augmentation | Adversarial |
| --- | ---: | ---: |
| ealvaradob_phishing | 958 | 50 |
| fake_job_postings | 501 | 11 |
| india_fraud_final | 3867 | 222 |
| phishing_email | 9452 | 464 |
| scam_dialogue | 78 | 3 |
| scam_ham_india | 2225 | 141 |
| synth_india | 1174 | 919 |
| translated_indic | 188 | 0 |
| uci_sms_spam | 1531 | 50 |
| web_scams | 48 | 2 |

Both derived-file source columns are augmented throughout. All 188 augmented
translation parents also resolve upstream; none depends on an unverified
origin. Synthetic status and translation origin are distinct counts:

| File | Synthetic rows | Translation rows | Stored provenance unknown | Phone-derived markers | Unresolved public origin |
| --- | ---: | ---: | ---: | ---: | ---: |
| messages.csv | 7554 | 1142 | 1142 | 0 | 0 |
| messages_adv_test.csv | 1862 | 0 | 0 | 0 | 0 |
| messages_aug.csv | 20022 | 0 | 188 | 0 | 0 |

Main non-synthetic-flagged rows: 42,377. Derived parent-synthetic True/False
counts: augmentation 4,759/15,263; adversarial 1,116/746. Main stored provenance
counts remain empty 48,769; real_circulating 5; illustrative 13; generic_script 2;
unknown 1,142. These fields are preserved, not relabelled as authentic.

All source/dup_sources/parent_source values and origin/phone/real-group markers
were checked. No phone-derived row was detected; public origins resolve.
That establishes the requested local public-only lineage contract, not proof
of authentic circulation, exhaustive PII masking, copyright permission for
public redistribution, or private-text non-overlap. The preview record says
authenticity and underlying source licences are uncertain. Keep the Kaggle
dataset private. No original raw public source texts were re-ingested.

Duplicate-source memberships overlap and can exceed retained-row totals:

| dup_sources membership | Rows |
| --- | ---: |
| cmu_hinglish_dog | 478 |
| ealvaradob_phishing | 19898 |
| fake_job_postings | 15966 |
| hinglish_conversations | 500 |
| india_fraud_final | 3200 |
| phishing_email | 17499 |
| scam_dialogue | 1598 |
| scam_ham_india | 2240 |
| synth_india | 1577 |
| translated_indic | 1142 |
| uci_sms_spam | 5141 |
| web_scams | 20 |

## Actual notebook/trainer contract


Notebook cell 1 consumes the five filenames, common parent directory, split-map
hash and metadata `mask_version`. It requires exactly one copy of each filename
under `/kaggle/input` and automatically discovers `DATA_DIR`.

| Path | Required by actual path | Optional/conditional | Retained beyond that path |
| --- | --- | --- | --- |
| Main integrity | text_hash, split, source, cluster_id, template_family, company_key, translation_of | real_group optional unless phones_pool exists, when it is required | all remaining columns |
| Main training/validation and reporting | text, label, source, split, text_hash, language; grouping keys above | parent_hash checked by assert_no_test_rows if present; LOSO is disabled in primary plan | category, subcategory, channel, is_synthetic, template_id, provenance, note, script, dup_sources, label_orig, label_v2 |
| Augmentation integrity | parent_hash, cluster_id, split | file opened only with use_aug=True | all remaining columns |
| Augmentation training | text, label, source, split | appended with text_hash=None in main's construction | orig_id, category, channel, language, parent_source, parent_is_synthetic, aug_method, is_synthetic, provenance; packager uses several for lineage |
| Adv integrity | parent_hash | opened only with held_out=True | all remaining columns |
| Adv downstream scoring | text, label, parent_hash, aug_method; metadata for source/language/synthetic summaries | scoring is not authorized now | orig_id, cluster_id, category, channel, language, source, parent_source, parent_is_synthetic, is_synthetic, provenance, split |
| split_map.csv | text_hash, split | none | no extra columns; whole-file copy |
| build_meta.json | mask_version for read_mask_version; matching rows and split_map_rows when supplied | loader defaults absent count keys to observed counts; packager requires both; pool_rows/real_group_column supported by builder schema | packaging rationale, current/input hashes, lineage/provenance counts |

`GROUP_KEYS` is cluster_id/template_family/company_key/translation_of/real_group.
There is no separate trainer Dataset class. Actual loader wraps a list of
`(model_text(text), int(label))` pairs in DataLoader. The isolated check successfully used this exact construction with unchanged
preprocessing and integer label conversion, without tokenizer loading or
DataLoader iteration. Actual frames passed assert_no_test_rows.

## Packaging metadata and shipped recipe interpretation

build_meta.json says mask_version v2; rows 49,931; split_map_rows 49,931;
pool_rows 0; real_group_column false. Metadata is for stored v2-masked text,
not a new masking/build_text run. Historical build flags are explicitly not
reconstructed. Its four CSV hashes, selected mapping fingerprints, input hashes,
output-label counts and direct/child counts independently match the package.
No metadata self-hash is embedded. Its own SHA-256 appears in the inventory.
The shipped MuRIL metadata records the original messages hash but has **no
explicit mask_version**. pii.py/textprep.py document the historical missing
bundle-version interpretation as v2; the report does not invent that field.
The manual document preserves the shipped no-augmentation max-length-128 recipe
and pre-registers full-precision softmax candidate versus calibrated shipped
probability, exact trainer threshold grid/ties/cap, and future evaluation.

## Acceptance commands, status and execution history

Working directory: /Users/kiyo/scam-project. Commands were sequential; no
sub-agents or parallel tasks. Python used .venv only. Build/verify/tests set
HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1, HF_HUB_DISABLE_TELEMETRY=1,
CUDA_VISIBLE_DEVICES="", PYTHONDONTWRITEBYTECODE=1. Tests additionally used
PYTEST_ADDOPTS="-p no:cacheprovider" to avoid repository cache writes.

| Resumed acceptance command | Exit | Result |
| --- | --- | --- |
| .venv/bin/python src/prepare_kaggle_relabel_v1.py build | 0 | Exclusive creation; 5 files; every translation mapped; inputs unchanged |
| .venv/bin/python src/prepare_kaggle_relabel_v1.py verify | 0 | Independent package/field/hash/count/provenance checks; unchanged isolated loader; inputs unchanged |
| .venv/bin/python -m pytest -q tests/test_kaggle_relabel_prep_v1.py | 0 | **37 passed in 0.06s**, once on revised helper |
| SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q tests/test_kaggle_relabel_prep_v1.py | 0 | **37 passed in 0.05s**, once on revised helper |
| git check-ignore, exact command below | 0 | Printed all five existing upload paths |
| Final scoped diff/inventory/document check | 0 | Recorded after report/document completion below |

```sh
git check-ignore data/kaggle_upload/relabel_v1/messages.csv data/kaggle_upload/relabel_v1/messages_aug.csv data/kaggle_upload/relabel_v1/messages_adv_test.csv data/kaggle_upload/relabel_v1/split_map.csv data/kaggle_upload/relabel_v1/build_meta.json
```

Before the authorization, build exited 1 with ProvenanceError for the 994
missing parents; it created no output. Verify was not run then. Earlier focused
tests passed 26 tests per configuration (0.05s/0.04s, each exit 0, once). The
user then explicitly authorized mapping reads and continued the task; the
revised commands above are that authorized continuation, not hidden retries.
No test run failed, skipped a case, or was rerun after failure. No full suite,
bare pytest, experiment import or production model-head test occurred.

Tests retain prior coverage and add public external-parent mapping, missing/
conflicting/ambiguous manifests, no guessed fraud parents, omitted text fields,
projection fingerprints and lexical protected/phone path rejection. Synthetic
fixtures alone use helper monkeypatches; trainer/realguard are never patched.
Setup inspection found no applicable conftest or pyproject pytest hooks; the
only installed pytest entry-point plugin was anyio. AST syntax checks covered
helper, runner and test source.

Incidental tooling history: one first-turn report-generation JavaScript syntax
error happened before any tool ran; an initial scope assertion misinterpreted
git diff --no-index --check exit 1 as failure before being corrected; no files
were changed by those calls. Exit 1 with no diagnostics is expected for new
files against /dev/null. One follow-up apply_patch context did not match and
made no change; it was corrected before acceptance. No acceptance failure was
hidden, no guard weakened, and no existing test changed.

## Retained isolated load-only tree

Canonical path: /private/tmp/scam-shield-kaggle-loadcheck-x715_dxy. It is outside the repository,
was created exclusively, contains no symlink, copied environment or private
dataset, and remains available. Only five unchanged first-party modules and
five verified upload files were copied. All copied modules matched source
SHA-256 before/after copy, explicitly including finetune.py:

| Module | Original SHA-256 = copied SHA-256 |
| --- | --- |
| finetune.py | ef57651e7f495cbc7d69c28eff81de752aa4535858ba61cdf91b465455cd4e5c |
| pii.py | e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57 |
| realguard.py | f9ae2e9a5ca814fb7f49cda712020123e5703805c1dd4d2654005e6a02d98749 |
| textprep.py | 5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d |
| url_features.py | be7ca72632d0c274b3170529eb19ad5f072ced2c6cb80d76ee0d5e23de64ab60 |

All module __file__ values resolve to <temp>/src/<module>.py.
realguard.ROOT resolves exactly to the retained root. Configured private-test
and probe paths resolve only under <temp>/data/real, <temp>/data/probe and
<temp>/data/probes; those dataset directories were absent and never created.
All five upload paths resolve under <temp>/data/upload. The only actual data
directory is data/upload. No original protected path was accessed.

The fresh interpreter command used the existing repository .venv/bin/python
with -I -S -B, cwd=<temp>. Site startup, .pth/editable fallbacks and repository
source paths were excluded. Its explicit search list was <temp>/src plus:

```text
/Library/Frameworks/Python.framework/Versions/3.13/lib/python313.zip
/Library/Frameworks/Python.framework/Versions/3.13/lib/python3.13
/Library/Frameworks/Python.framework/Versions/3.13/lib/python3.13/lib-dynload
/Users/kiyo/scam-project/.venv/lib/python3.13/site-packages
```

Third-party site-packages and the interpreter/stdlib are necessarily outside
the tree; they are not first-party code or data. The audit boundary rejects
network, subprocesses, unauthorized reads and out-of-tree writes; it permits
interpreter/third-party libraries and specific OS metadata. Caches remain
inside the retained tree. url_features uses bundled suffix data with no network.
No model/tokenizer construction, from_pretrained, main, train, predict, GPU
operation, DataLoader iteration or guard substitution occurred.

read_mask_version returned v2 and the metadata hash in the inventory.
load_data ran with held_out=False, both use_aug settings. Actual train/val
frames passed assert_no_test_rows, integer labels were checked, unchanged
model_text built the actual pair lists, and loader wrapped those lists with
Batcher(None,128) without tokenization/iteration. Counts and positive-label
totals matched package metadata. held_out=True was used solely to validate
the adversarial parent integrity; no held-out preprocessing or scoring.

| use_aug | Train pairs | Train fraud | Val pairs | Val fraud |
| --- | ---: | ---: | ---: | ---: |
| False | 38953 | 9063 | 5267 | 1061 |
| True | 58975 | 26683 | 5267 | 1061 |

Complete regular-file inventory under the retained tree (no hidden files
omitted; directories listed immediately after):

| Relative file | Bytes | SHA-256 |
| --- | ---: | --- |
| cache/tldextract/publicsuffix.org-tlds/906337bdfc421126a1477ade77793840.tldextract.json | 166169 | e421a456eefb70c85de6788ff253652339a2314a0552473ea62c607b748cb8cd |
| cache/tldextract/publicsuffix.org-tlds/906337bdfc421126a1477ade77793840.tldextract.json.lock | 0 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
| data/upload/build_meta.json | 6660 | 5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5 |
| data/upload/messages.csv | 107954393 | d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07 |
| data/upload/messages_adv_test.csv | 737052 | d254d17ff0a76f43832e4c5597fedd679636cafdbb1696d57ea2edd1b5476eb0 |
| data/upload/messages_aug.csv | 9925157 | 7ad90d06e7afeab76a5d446626bef93fa0f5f4cb0bd6748b5f35a9da1dc248b6 |
| data/upload/split_map.csv | 1931080 | 8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c |
| loadcheck_result.json | 2228 | 3ff4a386cd215622db3607a79e6bceba2109acefdcd289a84400a00c5ff818da |
| runner_config.json | 448 | 0b1797e32a35e7085d3951093163c279df19119bdc48716e921c98d1d1401ba9 |
| src/finetune.py | 41505 | ef57651e7f495cbc7d69c28eff81de752aa4535858ba61cdf91b465455cd4e5c |
| src/pii.py | 25215 | e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57 |
| src/realguard.py | 4177 | f9ae2e9a5ca814fb7f49cda712020123e5703805c1dd4d2654005e6a02d98749 |
| src/textprep.py | 6722 | 5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d |
| src/url_features.py | 7152 | be7ca72632d0c274b3170529eb19ad5f072ced2c6cb80d76ee0d5e23de64ab60 |
| verify_loader.py | 6273 | 3ba9e59f415cd3039b7cbc44704d40eb18f3a2b75697d31b16ab0624c35d57e7 |

```text
cache/
cache/inductor/
cache/tldextract/
cache/tldextract/publicsuffix.org-tlds/
cache/tmp/
data/
data/upload/
src/
```

The tldextract cache and empty lock came from its installed bundled suffix
snapshot, not a download. No parent mapping manifest was copied to isolation.

## Explicit overlap and provenance limitations

The real-test overlap guard did not run in this check because the isolated
copy contained no private test dataset. It is not reported as passed. Upload
text and split columns are byte-identical to the originals, and only labels
changed apart from audit/metadata fields, so real-test overlap cannot have
changed. This supports low incremental overlap risk; it does not prove zero
existing overlap.

Probe files were also absent, so probe-text overlap checking is limited in the
same way. Successful path guards and public-file integrity are not reported
as successful private/probe text-overlap tests. No private dataset was inspected.
Public-parent identity is now complete; authenticity/underlying licences,
inherited overlap, heuristic grouping and single-annotator label limitations
remain. Hindi/Kannada translations are experimental. The frozen full public
cohort retains the six pool-neighbor rows excluded by the prior baseline;
future evaluation must disclose that training-cohort difference.

## Scope, pre-existing state and files created

The initial scoped git status excluded data/real and data/collected without
traversing them. Original tracked diff SHA-256:
`b5ae220ececf15af1f8a0c2491ed9d19c72867a2a936e42b8bbb0d7b4a06e70c`.
Pre-existing status entries were preserved:

```text
 M docs/app_checks_v1.md
 M docs/decisions/README.md
 M frontend/e2e/axe.mjs
 M frontend/e2e/contrast.mjs
 M frontend/e2e/tabs.mjs
 M frontend/src/App.tsx
 M frontend/src/api.ts
 M frontend/src/components/AppBox.tsx
 M frontend/src/components/Checking.tsx
 M frontend/src/components/Home.tsx
 M frontend/src/components/Result.tsx
 M frontend/src/components/VerdictPanel.tsx
 M frontend/src/lib/check.test.tsx
 M frontend/src/lib/details.test.tsx
 M frontend/src/lib/levels.ts
 M frontend/src/lib/tabs.test.tsx
 M frontend/src/lib/tabs.ts
 M frontend/src/lib/wording.test.tsx
 M src/shield/transactions/check.py
 M src/shield/transactions/handles.py
 M tests/test_api.py
 M tests/test_payments.py
?? .codex/config.toml
?? .hallmark/w6b-b2a-preflight.json
?? .hallmark/w6b-b2a-review.md
?? "Claude outputs/label_audit_v1.csv"
?? "Claude outputs/relabel_sms_v1.py"
?? "Claude outputs/run-all.sh"
?? "codex skill.md"
?? frontend/e2e/apps.mjs
?? frontend/src/lib/__fixtures__/apps.json
?? frontend/src/lib/__fixtures__/payments.json
?? frontend/src/lib/apps.test.tsx
?? frontend/src/styles/apps.css
?? reports/relabel_retrain_v1.md
?? reports/w6b_frontend_a_v1.md
?? src/build_relabel_dataset.py
?? src/relabel_retrain_experiment.py
?? tests/test_relabel_retrain.py
```

This continuation amended only the four task-owned helper/test/report/doc
files created earlier, and created the five authorized upload files. No
original data, source, model, notebook, existing test or instruction changed.
No output collision was overwritten. The user-authorized mapping paths were
the only expansion of read inputs; no other raw dataset was needed.

All repository files created by this task:

- src/prepare_kaggle_relabel_v1.py
- tests/test_kaggle_relabel_prep_v1.py
- reports/kaggle_relabel_prep_v1.md
- docs/kaggle_relabel_v1.md
- data/kaggle_upload/relabel_v1/messages.csv
- data/kaggle_upload/relabel_v1/messages_aug.csv
- data/kaggle_upload/relabel_v1/messages_adv_test.csv
- data/kaggle_upload/relabel_v1/split_map.csv
- data/kaggle_upload/relabel_v1/build_meta.json

All external loader-tree files/directories are inventoried above and retained.
Pytest also generated only synthetic fixture temporary files under tmp_path.
The steps document contains complete manual private-Kaggle setup and the
pre-registered future evaluation: frozen cohort/folds/seeds; exact score and
threshold spaces; grouped bootstrap; conjunctive PASS; subgroup denominators;
exploratory/refitting and six-neighbor limitations; no final test/app switch.
UI labels are based on the checked-in notebook, not live Kaggle inspection.

No training, evaluation/model scoring, download, network, Kaggle access/upload,
dependency installation, server start, credit spend or model switch occurred.
No family-phone data was read, listed, changed or copied. No sub-agents ran.

**Nothing committed, nothing pushed.**

## Final scoped verification

Final acceptance aggregation exited **0** after document inspection. Original
tracked diff hash and all pre-existing status entries are unchanged. Only the
four authorized task source/test/document/report files and five upload files
were created. All five original input hashes, package sizes/hashes and every
retained-tree file/hash match the observed checks. The external tree has no
symlinks and remains available. The four new-file whitespace checks returned
the expected no-index difference code 1 with empty diagnostics; direct checks
also found no trailing whitespace. Both documents retain full manual steps,
pre-registration and honest overlap/provenance limitations. No required
packaging acceptance check remains incomplete after the authorized mapping.
Nothing committed, nothing pushed.
