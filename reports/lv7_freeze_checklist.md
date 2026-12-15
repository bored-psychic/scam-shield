# Level 7 APK freeze checklist

**Preparation snapshot · 28 November 2026.** Reconciled against `apk-levels` at `027cb8e2b65d947ad588dc0e7dbba7c7465ab8bf`. Tracked files were checked against their committed blobs. Ignored paths were checked individually in `/Users/kiyo/scam-project`. **L7-D15 schedule revision · 1 December 2026 IST.** Capture the cutoff and record build finish on **Wed 2 December**. The exclusive merge boundary is `2026-12-02T18:30:00Z`. The owner freezes on **Thu 3 December**, first scores on **Fri 4 December**, and may use a still-unspent first attempt on **Sat 5 December** with a slip receipt. Lv7c analysis starts from **5 December**. [Level 7 design](../docs/plans/apk_lv7_design.md)

## Reconciliation

| Inventory | Unchanged | Changed | New |
|---|---:|---:|---:|
| Original file rows and additions | 60 | 16 | 129 |
| Derived ZIP members and recipe | 3 | 0 | 0 |

Of the 60 unchanged file rows, 56 matched by SHA-256. Four matched their registered pins and were checked for presence using filesystem metadata. Their bytes stayed sealed during preparation. The 129 new rows comprise 60 audit additions, 28 fit sidecars and provenance files, nine runner, proof and scaffold rows, and 32 other release source and gate inputs. The 36 bundle and cache paths the gap audit marked missing were present at their exact canonical paths. The 205 file rows include the mutable ledger scaffold, which has a separate pin. Cutoff additions and future receipts are outside these counts.

The locked Level 5 run accounts for 51 fit inputs, 13 cache files, the installed v2 triple and its provenance. The checklist retains the L3 and TUANDROMD fit records. The 16 changed rows cover Lv4b disconnect and worker retirement, Lv5b bundle and reference-path propagation, and split-loader, fixture and dependency updates. The Lv7b additions bind the runner, the three tagged proof routes and the empty ledger to the candidate.

`SHA-256` below is the preparation inventory. The proof-source rows reflect the integrated tree, the L7-D15 changes proposed in this worktree, and the three bank proof inputs from `cbcafc1`. The runtime schedule record must be tracked at cutoff. These source hashes are preparation pins. The builder rehashes at cutoff-approved `HEAD`, verifies pinned identities and uses the separate owner digest receipt for the four protected inputs. The file-row schema is also the builder's initial inventory declaration. [Original checklist at the preparation revision](../docs/plans/apk_lv7_design.md#33-checklist-migration)

## Artefact inventory

### Original 76 files

| Path | Git status | SHA-256 | Reconciliation | Role | Presence | Reader or consumer |
|---|---|---|---|---|---|---|
| `models/apk/permission_classifier_v1.json` | Git-ignored | `5a3d68c948a2b533a020d1a162e827b7c785ccd28325f1b30901b134207d6f1b` | unchanged | historical | optional | L3 fit provenance. Lv5b replaced the runtime bundle with permission_model_v2. |
| `models/apk/permission_classifier_v1.meta.json` | Git-ignored | `f038185d258c2412ad9e4ad17472050a4b26f8795556714d729e9ba660f2e393` | unchanged | historical | optional | L3 metadata written by scripts/train_apk_classifier.py. Historical fit provenance. |
| `data/reference/rbi_digital_lending_apps.json` | Git-ignored | `6b3990d614cd6d1045e7c7a216daed7fd7bda45c4d340158dbb325f811fd0b16` | unchanged | runtime | required | `src/shield/apps/apk.py:20,67,548–562` reads the lending list and may raise an unlisted-lending warning. `src/shield/apps/engine.py:27,34` also uses it for app-name lookup. |
| `data/reference/rbi_digital_lending_apps.meta.json` | Git-ignored | `d21367771149c9873d02818bf07d223356f219f2080f2d7c9268ab8b08426556` | unchanged | runtime | optional | `src/shield/apps/apk.py:124–141,565` reads the optional build timestamp for the scored Report’s RBI source fact. |
| `data/reference/apk_classifier/TUANDROMD.csv` | Git-ignored | `f8064f453de0cfe59e4ac26caf2f22ed107fb9a2b1dd23295532a4113f539844` | unchanged | historical | optional | L3 provenance. `scripts/train_apk_classifier.py:23,49–50` reads the source for the legacy permission model. |
| `data/reference/apk_kronodroid/real_malware_v1.zip` | Git-ignored | `03aa36a9c3aa3430523fcf87042659562e5af3219688562087107817095cb8cd` | unchanged | evaluation | required | src/apk_splits.py:93–105 and Lv7b source_pins verify the registered archive and member digests. |
| `data/reference/apk_kronodroid/real_legitimate_v1.zip` | Git-ignored | `21f6d507321856eefa6c40a31f484d3e532b5dea23144e3c2a9470161bd5f782` | unchanged | evaluation | required | src/apk_splits.py:93–105 and Lv7b source_pins verify the registered archive and member digests. |
| `data/reference/apk_benchmark/v1/train.csv` | Git-ignored | `bc15a76476e84cba53b73538cd1f0679e03f65d5710ab98d4a53ba95f24b2250` | unchanged | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/validation.csv` | Git-ignored | `e34993dca8fc6db9d16fd70ce2c510fd0b5ce2abdd3c354530d67650ddf05d3c` | unchanged | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/dev_test.csv` | Git-ignored | `343116251fa5c495c4fd78b915072c7b0246d268b833341b690b29eef6881066` | unchanged (registered pin) | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/final_holdout.csv` | Git-ignored | `62dea32bcdfe338479231eaefe60b2c25b5bf64e99ca0f7c031c5c72d04d920f` | unchanged (registered pin) | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/time_train.csv` | Git-ignored | `f9c391e918ce60d364c27347b8c31256f840d8abf0dbe9c64c2af283a4f591cd` | unchanged | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/time_validation.csv` | Git-ignored | `eef9ce92d3bb7043feab1e90e2ee9678141ec64c068e5df71e5bba916dd68e26` | unchanged | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/time_dev_test.csv` | Git-ignored | `ce0663036f89b970d823db8944493d8e054b8082f6a2e34c2480c7ae00db8fbd` | unchanged (registered pin) | evaluation | required | Pre-registration and Lv7b source_pins bind the membership. src/apk_splits.py:275–297 controls access. |
| `data/reference/apk_benchmark/v1/families.csv` | Git-ignored | `2fabc38678af9debd9caebab9d8e73305f6114bace1e0fd1bf0bba870884ca89` | unchanged (registered pin) | evaluation | required | Family registry digest in pre-registration and tests/test_apk_lv2c.py:84–91. Owner digests bytes at Lv7a. |
| `src/shield/apps/catalog.json` | Tracked | `03db69238295d574df1a71809041886de335c52035ac402cc7cc61f41d70bc8c` | unchanged | runtime | required | `src/shield/apps/apk.py:67,461–475` reads entries and uses them for signer and copycat checks. |
| `src/shield/apps/sdk_namespaces.json` | Tracked | `cc6570ef5569be3f898100fc83e36c8f00491c456e5e457604446c0bb289a1d1` | unchanged | runtime | required | `src/shield/apps/dex_structure.py:28,62–69` loads SDK prefixes. `src/shield/apps/apk.py:537–543` applies the weaker SDK-only tier. |
| `src/shield/apps/features_v2.py` | Tracked | `2f57a2b69658f78a7a3efb65727f913106ba4bdddf6fcadb466f0f86420649c3` | unchanged | runtime | required | `scripts/apk_validation_baselines.py:11,96–97` reads the ordered features. `src/shield/apps/features_v2.py:129–145` defines the canonical digest and manifest extractor. |
| `src/shield/apps/features_v2_columns.json` | Tracked | `4cceac0cdea120d8263c726e78b8d056a538e026f1e8099fdf425cbc342b36b4` | unchanged | runtime | required | `tests/test_apk_lv2b.py:25–27` reads the column and namespace reference. The executable mapping is in `features_v2.py`. |
| `docs/plans/apk_benchmark_prereg_v1.md` | Tracked | `265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556` | unchanged | review | required | `src/apk_splits.py:16,213–220` reads the registered membership digests. Sections A, B and Level 5 define scoring and acceptance. |
| `data/sources.yaml` | Tracked | `287b6c2ac8f376aec7cc376f799a784b5ad1ec2b6da5263279490a58531e8d1d` | unchanged | evaluation | required | `src/apk_splits.py:23–35` reads the registered archive, member and CSV digest fields. |
| `src/apk_splits.py` | Tracked | `d4238d34e5a7593746a668ff75be43465c88487f71efef080edc14b77e909eea` | changed | evaluation | required | src/apk_splits.py:93–105,275–297 verifies sources and memberships. The runner uses only the registered A loader after reservation. |
| `scripts/apk_validation_baselines.py` | Tracked | `e9f60728256cc20e8b4f7ff7f270c6677d04789d794cb0eae93f3321c09d8302` | unchanged | evaluation | required | CLI entry at line 134. Lines 84–116 select train and validation vectors, fit baselines and score validation. |
| `scripts/train_apk_classifier.py` | Tracked | `45f9ad5eab471988ea0c6248f5acf44e1b18fa8d3822d8c5c60d36fa45217b4e` | unchanged | historical | optional | Legacy L3 trainer. Line 49 reads its source CSV and lines 83–87 and 133–137 write the model and metadata. |
| `reports/apk_classifier_v1.md` | Tracked | `87f2221534211397c6c1215b98873fae493043b0821b90b016f46d2b9d949072` | unchanged | historical | optional | Legacy L3 fit provenance. `scripts/train_apk_classifier.py:43–48,74–87` uses the report during model-only reproduction. |
| `src/shield/__init__.py` | Tracked | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | unchanged | runtime | required | Package initialization on import of `shield.apps` in `src/shield/api/main.py:40–41` and `tests/test_apk_india_suite.py:6`. |
| `src/shield/apps/__init__.py` | Tracked | `b84af5b581ba5ff11d608b22b4fb10e5db02bc64f4e51f4c7ec4e3f76b85069f` | unchanged | runtime | required | Package initialization on import in `src/shield/api/main.py:40–41` and `tests/test_apk_india_suite.py:6`. Lines 2–3 import app context and engine. |
| `src/shield/apps/apk.py` | Tracked | `717bdabc265ecb59e1d23eef143954ac807c35777bacffd6cc23ed85f0317d40` | changed | runtime | required | check_apk and analyse_apk apply floors, eligibility, order and coverage. See lines 515–518,638–670 and the India suite. |
| `src/shield/apps/apk_bundle.py` | Tracked | `08e123c8e983d1a542702d5be32c3097179e9030447fd63a7cece57138c91d3f` | unchanged | runtime | required | `src/shield/apps/apk.py:397,409` reads the bundle and selects its base APK. |
| `src/shield/apps/apk_format.py` | Tracked | `8ed4fa2d6ecb299c4aba0824d392e9774dc4d2bb4a1c197903739b8a93fc25b3` | unchanged | runtime | required | `src/shield/apps/apk.py:13,391–409` uses the archive, size and manifest parser. Lines 655–666 of `apk_format.py` dispatch signature, DEX and resource scans. |
| `src/shield/apps/apk_signature.py` | Tracked | `fd265f6a7d956cc5fd61b7618d4323345570e4b7ba4e7995ff839da9c891f34c` | unchanged | runtime | required | `src/shield/apps/apk_format.py:655–656` imports and calls signature verification. `src/shield/apps/apk.py:458–460` applies signature failure. |
| `src/shield/apps/dex_strings.py` | Tracked | `b5e6918f3b9e7c7e1e1e844b76faf9770abaa4f1365a82004572cff46d40c97d` | unchanged | runtime | required | `src/shield/apps/apk_format.py:14,623–628,657–663` uses DEX counts, limits and string scanning. |
| `src/shield/apps/dex_structure.py` | Tracked | `1c05fd48b186f6d9611abee2c84fd0815ffea01690ab9664cd10eab28b627deb` | unchanged | runtime | required | `src/shield/apps/dex_strings.py:13` imports the structure scanner. `src/shield/apps/apk.py:539` uses its attribution in tiering. |
| `src/shield/apps/dex_opcodes.py` | Tracked | `0231334642f3fe96d7fc7c4abb03deb4d583336578acb8d1935f8a2079622f98` | unchanged | runtime | required | `src/shield/apps/dex_structure.py:13,267–280` reads the opcode tables during SDK attribution. |
| `src/shield/apps/framework_apis.py` | Tracked | `d19b2350bb71fe3c81baf402e68ade37f02ca36c5ce022d75c69dcf39f99185e` | unchanged | runtime | required | `src/shield/apps/dex_structure.py:14,219` and `src/shield/apps/apk.py:15,429–430` use the framework markers. |
| `src/shield/apps/manifest_signals.py` | Tracked | `8423efce45a2a44dbd45ac096aeb592940c02daa6f1a664170a4969d4bb25b5d` | unchanged | runtime | required | `src/shield/apps/apk.py:500` applies manifest-rule tiers. |
| `src/shield/apps/behaviour_terms.py` | Tracked | `5c02f1905e18185fdf051e7d0b24db29d19ffd7f7c8094c0e68eb9eae6fd4f5b` | unchanged | runtime | required | `src/shield/apps/apk_format.py:614`, `src/shield/apps/dex_strings.py:14` and `src/shield/apps/behaviour_signals.py:2` use the embedded packer, shortener and layout rules. |
| `src/shield/apps/behaviour_signals.py` | Tracked | `aec2410777e39b8d021a4cc8586d83103d6d0be4270383580978046bf37f40e0` | unchanged | runtime | required | `src/shield/apps/apk.py:537–545,634` applies behaviour tiers and the protected-code abstention rule. |
| `src/shield/apps/gambling_terms.py` | Tracked | `9b0ebdc4454e7bbc43f9dfbbe43c5c5cf2fba218588ca9884d7b491ee0289c58` | unchanged | runtime | required | `src/shield/apps/gambling.py:5` imports the embedded money, betting and rummy terms. |
| `src/shield/apps/gambling.py` | Tracked | `2d8496fd5086a8d2acf64b061126797deb2838fa4aa046b8d11eaa9e3ccfe4b2` | unchanged | runtime | required | `src/shield/apps/apk.py:480–499,577` applies wording and delivery-source rules. |
| `src/shield/apps/gambling_content.py` | Tracked | `f4582f028d4b21b1ef44ab607dbfbd34884c18b006df16092df36430167ef78a` | unchanged | runtime | required | `src/shield/apps/apk_format.py:665–666` scans supported app content. `src/shield/apps/apk.py:602–621` applies the resulting clues. |
| `src/shield/apps/lending.py` | Tracked | `60759122167903a63ecd5a36f20e77b6b80feeda2c94cc5c6368104145c604eb` | unchanged | runtime | required | `src/shield/apps/apk.py:480,490,527` uses the lending terms. |
| `src/shield/apps/catalog.py` | Tracked | `e68f43f727ea58a72b10b54d73d46358112c2473a777b12eb1cd376adf491fdf` | unchanged | runtime | required | `src/shield/apps/apk.py:75,461` uses the package validation pattern and catalogue path. |
| `src/shield/apps/permission_classifier.py` | Tracked | `3b6d10d6661b2ecdb7780e894c0e20956b5d02b5fa08ee34b273ac4e7b88fc2c` | changed | runtime | required | score at lines 47–68 wraps permission_model.py. Sparse inputs and permission floods are ineligible. |
| `src/shield/apps/hash_reputation.py` | Tracked | `d80a4cf4e9f100f1ae02f0bdede4fcb75c5513cfbdbb2de326d8e6990e86f1f3` | changed | runtime | required | Lines 18–20 gate opt-in lookup. Freeze with lookup off and the secret unset. |
| `src/shield/apps/context.py` | Tracked | `106456c0b874bb9c84e549f08a20955762b470fa82ec8c7ca07882003912f726` | unchanged | runtime | required | `src/shield/api/main.py:319–321` and `src/shield/apps/worker.py:58–59` validate supplied answers. `src/shield/apps/engine.py:4` imports answer and filename rules. |
| `src/shield/apps/engine.py` | Tracked | `03aa41a223523efff2772e62c315d31b0768f2742be38c9e759751eb7fe26b13` | unchanged | runtime | required | `src/shield/apps/apk.py:17,567–576,584–587` uses questionnaire and payment rules. |
| `src/shield/apps/evidence.py` | Tracked | `17f45ed8b10d96cc153c6db0495605c3148f064210abc3b4b9ac50bd76f9d905` | unchanged | runtime | required | `src/shield/apps/apk.py:651–661` consumes evidence and coverage to build the scored Report. |
| `src/shield/apps/threat_labels.py` | Tracked | `e2aae02297c6c4d5fc3e95b6f97c5ac756be091b3e163aa3498c2067cccd180e` | changed | runtime | required | `src/shield/apps/evidence.py:54–55,115,140` uses evidence IDs and category mapping. |
| `src/shield/apps/apk_summary.py` | Tracked | `53127d72f620693856b901103b87a91c8c28febeb693ec3f38076214682bace6` | unchanged | runtime | required | `src/shield/apps/apk.py:658–659` builds the category and coverage facts. `tests/test_apk_india_suite.py:24` checks categories. |
| `src/shield/apps/advice.py` | Tracked | `eab57b71af0d53f198972675887367482e0bab4aec604a32fee95854831c8b24` | unchanged | runtime | required | `src/shield/apps/apk.py:549–565,662` uses list status and final advice for the Report. |
| `src/pii.py` | Tracked | `e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57` | unchanged | runtime | required | `src/shield/apps/apk.py:10,167` reads the masking rules for rendered values. |
| `src/shield/contracts.py` | Tracked | `bd3a8273489aac7a4cc1404d1c097665e15529803a71018b5f3eec92461d0294` | unchanged | runtime | required | `src/shield/apps/apk.py:18,426–427,661–662` uses level order and constructs the Report. |
| `src/shield/core/__init__.py` | Tracked | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | unchanged | runtime | required | Package initialization when `src/shield/apps/hash_reputation.py:9` imports the network module. |
| `src/shield/core/net.py` | Tracked | `10fabbdd9e45eba908cc5dd040f269495053d9f04deebf9022b8e3ad367627db` | unchanged | runtime | required | `src/shield/apps/hash_reputation.py:9,31–32` calls the guarded request path if enabled. Freeze hash lookup disabled. |
| `src/shield/api/__init__.py` | Tracked | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | unchanged | runtime | required | Package initialization when `tests/test_apk.py:17` imports the API. |
| `src/shield/api/main.py` | Tracked | `3e3dd3500c456f805270c7b1db6917bb1a7a7c5eaf7c88679c796d4b51b0a112` | changed | runtime | required | Lines 304–320,364–388 handle upload dispatch, disconnect and cancellation. |
| `src/shield/api/upload.py` | Tracked | `f4f042cf512447277fd23c7c9781a841b5712ef267d2502f313e2867748bcaf2` | unchanged | runtime | required | `src/shield/api/main.py:31,298–299` uses the bounded multipart reader. |
| `src/shield/apps/pool.py` | Tracked | `c47a3a4aad9cfc70dd5c770ed5dd584c0eefe0e7bfb0c49d97fc12cb9f26b282` | changed | runtime | required | Lines 164–188,215–270 pin parent model/list paths and handle cancellation, deadlines and memory limits. |
| `src/shield/apps/worker.py` | Tracked | `b19e1dd0c714f5c134c25292abf0d5c13d5766616ff7fb1f259ca08344dca3f2` | changed | runtime | required | Lines 44–75 apply the parent model, RBI and catalogue paths and enforce the memory ceiling. |
| `src/shield/config.py` | Tracked | `6bcde3adaa90b753445cc2abcc12700987a9df06106934c21026aab9d75ffa6b` | changed | runtime | required | Lines 52–53 select the runtime v2 model switch and bundle path. |
| `tests/fixtures_apk_india.py` | Tracked | `e8c54c6295390cc3fc5af0bbde5d85537cbda0a8abf42891a8aa1146a72995cf` | unchanged | fixture | required | `tests/test_apk_india_suite.py:4,16–20` reads cases, builders, expected verdicts and fixture list data. |
| `tests/test_apk_india_suite.py` | Tracked | `e9a466d8195964dc6ff9099309f2f9fdf63c70b0bf9c8be23b5fd30801a9b428` | unchanged | fixture | required | Tagged direct fixture assertions and lv7_india_case JUnit projection. |
| `tests/test_apk.py` | Tracked | `d34f2375001841dc5a7d0a973c3baa1c63c80f6304aa0d769fceefc83f136112` | changed | fixture | required | Supplies synthetic archive/list/model fixtures and the in-process upload/API proof. |
| `tests/test_apk_l1a.py` | Tracked | `0a3e0266f906038ffdca4ad3b1f5fa54b950a5f2260c86cf27f722aec0a2cc03` | unchanged | fixture | required | `tests/fixtures_apk_india.py:7` uses the manifest XML and service builders. |
| `tests/test_gambling_content.py` | Tracked | `04b2eb2eb21aade5ab36bf4f077a3c5cb7cf417edb0efeb21b736c127c207e9d` | unchanged | fixture | required | `tests/fixtures_apk_india.py:8` uses the resource-table builder. |
| `tests/dex_helpers.py` | Tracked | `09b6427871c2662db97bc6b127f2745862bba48f0b217a6a04e6d6d24591c7a8` | unchanged | fixture | required | `tests/fixtures_apk_india.py:5` imports the DEX fixture builder. |
| `tests/test_api.py` | Tracked | `2999a06552b9bda451278ef46d66305dec40e0df2e4bd4c7687fb0dd3a5ed71e` | unchanged | fixture | required | `tests/test_apk.py:22` and `tests/test_apk_l1a.py:14` import the shared network guard with the fixture helpers. |
| `tests/tricky_inputs.py` | Tracked | `f79a93faa9c9d584afcdc8b92495213ef8a6e29ce4600f1593ca43e3554fd9ff` | unchanged | fixture | required | `tests/test_api.py:13` imports it through the shared fixture helpers. |
| `tests/conftest.py` | Tracked | `da16bf42d973b15b4762074201f9c1799df1823453193996a8306c4aa2067b09` | changed | fixture | required | Lines 5–14 isolate the default v2 fixture path and default to in-process analysis. |
| `tests/test_apk_lv2b.py` | Tracked | `8ddc7b18b39a62a5b54767801ab7c295e22116aa05e25e089aebaad0611dcb31` | changed | fixture | required | Checks the canonical recipe and the tracked column reference. |
| `tests/test_apk_lv2c.py` | Tracked | `d17a121e09f6fcd6f22236681bd6516d117ed897d0d1904447dd1d26cf80c9ce` | unchanged | fixture | required | Pytest collects the recipe, frozen membership, family/package separation and protected-key assertions at lines 11–33,63–104. |
| `pyproject.toml` | Tracked | `5d90e94803480a210f26748752446a7b7bbf7759ff8203f1ac0a0abb81151957` | changed | runtime | required | Pins the Python project, package data and dependency metadata. |
| `requirements.txt` | Tracked | `89f1ca7444f11d7a60eda34b660e09ed7e32ee541251fa1ce969f7fd65dd2837` | changed | runtime | required | Runtime package pins used by the canonical venv and runner LIBRARIES. |
| `requirements-dev.txt` | Tracked | `f6f3c0776a5452427cc75a9af00c2c240d9a8b8bf1bc69e2adfd5731df19b319` | changed | review | required | Test dependency pins, including the separate APK training requirements. |
| `docs/plans/apk_levels.md` | Tracked | `ebf319bd94c45b71fe2368036c73d6d025cdd946098543698924a4e4cf0f08d5` | changed | review | required | Sections 10, 12 and 15 define the split, cumulative gates and release schedule. |

### Level 5 and audit additions

| Path | Git status | SHA-256 | Reconciliation | Role | Presence | Reader or consumer |
|---|---|---|---|---|---|---|
| `src/shield/apps/permission_model.py` | Tracked | `02559cb268812e12afbac3e25c355c82f32f9ca7cb8a858b130f9620a24a7404` | new | runtime | required | Production v2 loader, P1-A acceptance, locked threshold and raw-margin inference. |
| `models/apk/permission_model_v2.lgbm.txt` | Git-ignored | `e9ce232ed8cab6f293571d3ba2340afb0db87a51ca3a9a17d2d42e965750b806` | new | runtime | required | Installed LightGBM bytes at config.APK_MODEL_BASE. Same hash as A_lightgbm. |
| `models/apk/permission_model_v2.meta.json` | Git-ignored | `13b8b20813bc69b8c0e918a58c75e2b2383ceb673e4c1be364a40ac3d05d79e3` | new | runtime | required | Installed metadata at config.APK_MODEL_BASE. Same hash as A_lightgbm metadata. |
| `models/apk/permission_model_v2.accept.json` | Git-ignored | `ba2743c3f5e729079663f57345896a267ebf02d37dd6ada715620dabf5848755` | new | runtime | required | Installed P1-A override. Binds row 1, the cache, the deviation and the 5% operating point. |
| `reports/apk_devtest_ledger.md` | Tracked | `d1bb58d0502560b6166fcdd280c948b397896cfd7e81b4eb8ddd1119f6eb027b` | new | review | required | Lv5 row 1 pins the original cache, all ten bundles, thresholds, recipe, scoring commit and scorer. |
| `frontend/src/lib/appFindings.ts` | Tracked | `7e7e558e29774001f4192c0dc113057f2dfb2c1fc105e0a7552d768681154edd` | new | runtime | required | `frontend/src/components/AppFileLayout.tsx:5` · `frontend/src/components/WhyPanel.tsx:5` (rendering) |
| `docs/plans/apk_benchmark_prereg_v1_amendment_1.md` | Tracked | `74a6b92fbf12865e879634ee25a0d8f01540c1199f763c13270c1efa10f0f92a` | new | review | required | `src/apk_models.py:703,721–734` |
| `docs/plans/apk_lv5a_design.md` | Tracked | `b3be0a4a034c833cb9016685d934a269f7e142c8fab503378df862286e629ae5` | new | review | required | `scripts/apk_lv5_score_devtest.py:3–25` (operator contract) |
| `docs/plans/apk_lv5a5_prereg.md` | Tracked | `24aba9116fb6771f62255a213f1487a57c1c365f6423ae1b7706ccdc7eb491c0` | new | review | required | `scripts/apk_lv5a5_tune.py:32,114–124` |
| `reports/apk_lv5_freeze.md` | Tracked | `ca03d8a050ca62a5bfcc518c334d7a4344ee5099988de3c6be5283d98a83bec8` | new | review | required | `scripts/apk_lv5_score_devtest.py:118–125,221–243` |
| `reports/apk_models_v2.md` | Tracked | `6f7e001b4af4b9d9aba1220fe55fc6d38719f75a223a077fa193a57241f21bd9` | new | review | required | `scripts/apk_lv5_score_devtest.py:1260–1280,1398–1404` |
| `reports/apk_lv5_run_log.md` | Tracked | `829dedcd2a3ae29001620bc1a53328153b3154d0ec0fe05a710e8c09bd9ecb92` | new | review | required | Owner provenance (`reports/apk_lv5_run_log.md:122–183`) |
| `reports/apk_lv5a5_tuning.md` | Tracked | `428555f8103192c4f15bc37398bc65ad13fce2f66ab644e4eefdd0fe94b292d1` | new | review | required | Owner KEEP_CURRENT provenance, `reports/apk_lv5a5_tuning.md:280–282` |
| `scripts/apk_lv5_score_devtest.py` | Tracked | `0c8254f85891ae71218d84906d4b3c31c587a7ce383739aa7db68cb37b0e54af` | new | evaluation | required | `tests/test_apk_lv5a4.py:26–41` (loads scorer); Lv7b reuse below |
| `scripts/apk_lv5_fit.py` | Tracked | `8ae410e13f05efea646a2fa59f65c166d7c270008ee9b33c3ce0c659a41f5a60` | new | evaluation | required | `reports/apk_lv5_freeze.md:3` (producer) |
| `src/apk_lv5_train.py` | Tracked | `36dac7c341fb0ce487815eef202a768aa5ec1ac6a914511269e2e76008e87cf0` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:55,68,715` · `scripts/apk_lv5_fit.py:155` |
| `src/apk_models.py` | Tracked | `76ae6d1f5a5ac6bc00da3fe1c7703db47a5a4f18561ee8ba376122f6bb9fff35` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:56,429–443,550–554` |
| `scripts/apk_lv5b_install.py` | Tracked | `0ba2bea65681e76373bc07d2fd8e695bfa0307fa627aaeba541eed4ad6bab6f3` | new | runtime | required | Owner install · `docs/plans/apk_lv5a_design.md:722` · `scripts/apk_lv5b_install.py:95–113` |
| `scripts/apk_lv5b_checks.py` | Tracked | `feaa37a8794b8f35ab3089450d19ba825557528f3bb4d57bb89fd367b4ec8074` | new | runtime | required | Owner checks, `docs/plans/apk_lv5a_design.md:700–709,722` · `scripts/apk_lv5b_checks.py:16–49,91–115` |
| `requirements-apk-train.txt` | Tracked | `40c9a09eaebc707b9c5be4db08704e5b1a1d082350c0379cfd037326e82f62c8` | new | review | required | requirements-dev.txt:7 |
| `tests/test_apk_lv4b.py` | Tracked | `5374f829add4d121473565d5a28b04aa87ffd953d225ba28cde558b90a85a824` | new | fixture | required | `docs/plans/apk_levels.md:215–225` |
| `tests/worker_faults.py` | Tracked | `b071f3e99abe5758c372b1d2b485e30c2453e583b79dd28759e66ca6b26c9323` | new | fixture | required | `tests/test_apk_lv4a.py:24` · `tests/test_apk_lv4b.py:3` |
| `tests/test_apk_lv5a4.py` | Tracked | `30e5dffb618daa86cb555aa2fb5e46ff00e7dfd758f8ffd5d846d7f25479c41b` | new | fixture | required | `docs/plans/apk_lv5a_design.md:602–609` · `scripts/apk_lv5_score_devtest.py:3–25` |
| `tests/test_apk_lv5b.py` | Tracked | `397c556f4e0eeaa3b4b41aa95c2f73e201eb060a3159ce188b256992d2fb19b9` | new | fixture | required | `docs/plans/apk_lv5a_design.md:722` |
| `models/apk/lv5/A_lr.skops` | Git-ignored | `7176d1f69d4c552174e36ef13a414252a946618c62a45eb43b593e08b5e0bd67` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/A_lr.meta.json` | Git-ignored | `abff9c23892320553d3b8fd16472954dc9eeabe8dc82b4fae8ea02936a8f88ed` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/A_hgb.skops` | Git-ignored | `87400dc20ee192e9486ef02eacd5856fd41377a44cbdd885fefdf74c08d330af` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/A_hgb.meta.json` | Git-ignored | `6c66c4426f406a4307a6f444271ee00098ed62ee2862e3e5d4d285b98ed43f3a` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/A_lightgbm.lgbm.txt` | Git-ignored | `e9ce232ed8cab6f293571d3ba2340afb0db87a51ca3a9a17d2d42e965750b806` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/A_lightgbm.meta.json` | Git-ignored | `13b8b20813bc69b8c0e918a58c75e2b2383ceb673e4c1be364a40ac3d05d79e3` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/A_baseline_count.skops` | Git-ignored | `18c19506a23566e55b433727b24f40de9eeaa1e24f6f35d66801b5b2ee8258de` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/A_baseline_count.meta.json` | Git-ignored | `3b3e1a7f38c622768a1d3e3cd868954db4b2621ea2b3da032a402aeeec95b997` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/A_baseline_recipe.skops` | Git-ignored | `fce18702bbcd95024d32b20d7aecc76283c026b46c06996f8f20e5cee30904d8` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/A_baseline_recipe.meta.json` | Git-ignored | `e741adc0078c9605c6c225cd6f1dd42384c680908d9733ed61a12fd4d025dda9` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/B_lr.skops` | Git-ignored | `d3a7a78a82b2636c9a0014d1cd0812e3b9313848c4b5f477eb253a719b7d4ca5` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/B_lr.meta.json` | Git-ignored | `76042ca0f6c37082b74ef55043cd05de45d97818e9ab9628ef3e80b418852a77` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/B_hgb.skops` | Git-ignored | `c89bf44c3954d53b77deeca6cae6e10930bff37e5fbeb941886cea960a3132ca` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/B_hgb.meta.json` | Git-ignored | `5f6a07a934b40de291b810e2c47e912e6e949767f33125919948258aeb2ad63b` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/B_lightgbm.lgbm.txt` | Git-ignored | `c572703c10beddb5f4f95ae8d45bdb9b72a21af97e0eef92a8b8637f797111f8` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/B_lightgbm.meta.json` | Git-ignored | `8222e36770d3ddf3764bfd54a2455e2e2ec80b17fd6ec1a613041b1cf70c6733` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/B_baseline_count.skops` | Git-ignored | `f6f31c338fe97a8d275048a207ebc5751d62be6cb458f5a989bff30d545ccb14` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/B_baseline_count.meta.json` | Git-ignored | `c6b7d8aa08d4e176f45d15048ba8bdbb4c13e02a1695938e81a72b1b55ecdded` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/B_baseline_recipe.skops` | Git-ignored | `c863a18296ec5eeaf22f46641f3501400e8bf5cc44d559a074aa464d1133a000` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–211,529–555` |
| `models/apk/lv5/B_baseline_recipe.meta.json` | Git-ignored | `1cc293c1b35fcbebfe73fe0729dcc014e7e39b93095eaea5123ed53e07d988bb` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:184–220` |
| `models/apk/lv5/folds_A.csv` | Git-ignored | `7f41b2662d2074e4313cc79f9b53afde3b95b915f18972fe330a750801663133` | new | evaluation | required | `scripts/apk_lv5_fit.py:142–145` · `docs/plans/apk_benchmark_prereg_v1_amendment_1.md:19` |
| `models/apk/lv5/folds_B.csv` | Git-ignored | `98461f18996ff664ffee8b46698dc4d1e55a7a6a7b523fe39f0443677c4759f6` | new | evaluation | required | `scripts/apk_lv5_fit.py:142–145` · `docs/plans/apk_benchmark_prereg_v1_amendment_1.md:20` |
| `models/apk/lv5/trials_lv5.json` | Git-ignored | `3b32b153c4595043cbf3d12bdc98246ee6dad5092021f20dee15cac6c9719f76` | new | evaluation | required | `src/apk_lv5_train.py:100–101` · `docs/plans/apk_benchmark_prereg_v1_amendment_1.md:21` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/manifest.json` | Git-ignored | `876a31833c0ec024b92a6d2f8044359dca47c9000d7f9bca1941fffdd9e425a4` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/rows_A.csv` | Git-ignored | `b19229bb6e50635b175072c08a85880a479f126f0cee706a80ba21776e08a74e` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/rows_B.csv` | Git-ignored | `eee2afb22547981d352a4fbffef1ac6c6e807252c1cfcfb0e68e55f9234fbecb` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_lr.csv` | Git-ignored | `5cd565f197e1d82cc1e7cf41fe8b9f421bf5c006e9615982d0c988cce23e6537` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_hgb.csv` | Git-ignored | `036f66eab627f8b8848ff3fb78abbb1009751e932beb08c722cb3d365b06a939` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_lightgbm.csv` | Git-ignored | `4c49e1a90e5a012ab78c362602f05cf736bffd059b386a1da2b26cbb85bd4376` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_baseline_count.csv` | Git-ignored | `4baf1e25e3ba230283517867395a681445cb19f13045949103a1460edbc625b1` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_A_baseline_recipe.csv` | Git-ignored | `d4dc2b98aadcf62f311745a65b566a85537f6c712d7b381acc7c92212462b098` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_B_lr.csv` | Git-ignored | `766509ea7f424c9ecabddef51f2ff5731c07d0267caa5056fbd3a40e11f51d86` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_B_hgb.csv` | Git-ignored | `5080d8795d2ad6bba8c2c7e6b46eefa163c68d2603a341f0fcd6bbcefbb9a9bf` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_B_lightgbm.csv` | Git-ignored | `bb7429dc70d72bdfeb16b1978ddeac9b6ac4743378be297216fab359a3e8feec` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_B_baseline_count.csv` | Git-ignored | `bb309275eef20158a9996d2b670b8216a9fdb10178cfc3c98314aa6acb21faea` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `data/reference/apk_benchmark/cache_lv5/run_0001/scores_B_baseline_recipe.csv` | Git-ignored | `2614ccbd6b898ca2ee6cb518c2edc2c33f9c16eb4e5564ed39743c23fc0e56ec` | new | evaluation | required | `scripts/apk_lv5_score_devtest.py:631–645,666–687,1043–1055` |
| `models/apk/lv5/A_lr.skops.sha256` | Git-ignored | `329e5f71875f3f4e8f02b2146a72ae9b602b9d07d82a1ab4029f2fd85057e333` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_lr.meta.json.sha256` | Git-ignored | `03ef422982684fa1c38fa447ac56879530e9134f7d23fa93856a7619a174f130` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_hgb.skops.sha256` | Git-ignored | `d9ba016924a29b4b880ff15826d418d875ec43c2178e0397abe6cc5784f53d57` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_hgb.meta.json.sha256` | Git-ignored | `1ed322d464f5e3aa4b53fd9383f81394848e45d6c45ed22643ac75a064fa6614` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_lightgbm.lgbm.txt.sha256` | Git-ignored | `91fca420be4b5b6bb147d2246330b5d26e6ab61f97e0a2e7ac005a02ebaa6cbe` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_lightgbm.meta.json.sha256` | Git-ignored | `1c00cad599dc6d2df1af42ea8c04c6d34d66c5caf0e088285ce98bb35fdf1fd1` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_baseline_count.skops.sha256` | Git-ignored | `2771430c0c68aac991fbedbee758ecc1e03a43b67a848475910def663eb14f00` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_baseline_count.meta.json.sha256` | Git-ignored | `d4a077ecf28b94ffa4a748c11a6c5dd6ed0c16309b79ad3a15b8023df3431d1a` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_baseline_recipe.skops.sha256` | Git-ignored | `7df50b7d48eb892f40c177eac042ddcfc5d05c86b41da76a16d12375dab6902b` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/A_baseline_recipe.meta.json.sha256` | Git-ignored | `e59ccc2fa1efee24f10654df2fbac205631f49ab1294301538c7b044313fb261` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_lr.skops.sha256` | Git-ignored | `18d73fa8ed0267406387c7fcc2f178b7162474eae7ae87cffdbd7bdbe98c63dd` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_lr.meta.json.sha256` | Git-ignored | `e33e19266757ff88def2f0645a31351f599fb679c3c4973cfb6ac7f3d4ea84ae` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_hgb.skops.sha256` | Git-ignored | `5e45921ab38c7f0e3a39658d92a135a071bb99946ac4db9dd10b99acbd93674d` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_hgb.meta.json.sha256` | Git-ignored | `ff075525be9bf53d6732dbbca702a4eb2cc70f50791674ad4294a6e27ceeb821` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_lightgbm.lgbm.txt.sha256` | Git-ignored | `ddf52e68a5048f6891d9e72aaf4aa484180f272f03eebf079ac56bfc8a6ccf47` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_lightgbm.meta.json.sha256` | Git-ignored | `eb85988ba2aa79e8fe535cfc232d688587a86e526816ca37cb8d9af752336c55` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_baseline_count.skops.sha256` | Git-ignored | `b611fa9f6d2e8c2c5ff0a3add0e8228183145a844f92cd66fe0476883b1db685` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_baseline_count.meta.json.sha256` | Git-ignored | `8a2b41339b4aed025fd0fa30229b1e8943236a925444dd4f8c30e7bab4fededa` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_baseline_recipe.skops.sha256` | Git-ignored | `078eaace9344b0e64d631874e3019328f1f328e1bd060bb712d57b6b9cf1079a` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/B_baseline_recipe.meta.json.sha256` | Git-ignored | `8082f7149cd0425d9f464fa3dcf788719ab9ef3ac34b71f50737e537431ad790` | new | evaluation | required | Lv7 runner check_inventory verifies the adjacent model or metadata pin. |
| `models/apk/lv5/cv_A_lr.json` | Git-ignored | `6b0c7a571d1c32e9ed3f4ca742f35f304aefc6659a302db62df3fa4a3bc65456` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/cv_A_hgb.json` | Git-ignored | `0c9b3b445903f3ff0ac7ff48ac3d62bad65c618e321963eee7533f97ccbe382b` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/cv_A_lightgbm.json` | Git-ignored | `878d079708460ed5c19702322208719b8f869de624f795d92f07d4601aeae78e` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/cv_B_lr.json` | Git-ignored | `fdc35904f23d6c6fdade9b644688c7ca36e396e3e4dfdcd6ffee544c8c0bf0ed` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/cv_B_hgb.json` | Git-ignored | `99e2f4077dd5e430bea5467d6b1bafdce3086ef2912a086b28cc238f0590ff89` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/cv_B_lightgbm.json` | Git-ignored | `130c0d8c8ed4975fb41cbf9c463fa8cbf666d1563b6816a423a39407ad82dc72` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/lv5a2_summary.json` | Git-ignored | `f63b65deecb253cfb7b7e692300e605e7f0e52d3d817966ecc6b6743d838caed` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |
| `models/apk/lv5/lv5a3_summary.json` | Git-ignored | `d371bcfb55fbd8cc796d70a4d1a5d413ee7970f592a976588fd122f0a23d6273` | new | historical | required | Run 2 cross-validation, preparation or fit provenance from the Level 5 run log. |

### Runner, proof and additional release inputs

| Path | Git status | SHA-256 | Reconciliation | Role | Presence | Reader or consumer |
|---|---|---|---|---|---|---|
| `tests/test_apk_lv5a.py` | Tracked | `3ab6b712308e5c7a076a915c3718f00a0d992beda09ef785459d876ceed56b8e` | new | fixture | required | Lv7b wiring JUnit source proof from PROOF_MODULES. |
| `tests/test_apk_lv3d.py` | Tracked | `1f26cfe103a6008fcad4391335a4abfe565bdc537fc6deef24770790cfe8c246` | new | fixture | required | Lv7b upload_api JUnit source proof from PROOF_MODULES. |
| `tests/test_apk_lv3e1.py` | Tracked | `38edc906e1319ac566611334ab5b83f1f613fa323fa2ea53b8854dda46d5ffbe` | new | fixture | required | Lv7b upload_api JUnit source proof from PROOF_MODULES. |
| `tests/test_apk_lv4a.py` | Tracked | `c54c3ba3e7c076b5b5402df69fc96a38576b904f71fd613f463ceabd2f17fea7` | new | fixture | required | Lv7b upload_api JUnit source proof from PROOF_MODULES. |
| `tests/apk_signing.py` | Tracked | `847209b640e9c7caf609c9aa2cffd0ca18d28f480a3d609ff72247de971d3435` | new | fixture | required | Lv7b upload_api JUnit source proof from PROOF_MODULES. |
| `scripts/apk_lv7_score_holdout.py` | Tracked | `fb0fdd507b5442c79d989ecfd7d430622857fc5035ae0cc7fbdeaecc6f208f43` | new | evaluation | required | Lv7b entry point, once-only state, admission, report and cache. |
| `tests/test_apk_lv7b.py` | Tracked | `6100234467759b6357d46f8f01d31f3905e9d07512e983d21962937a8e28d294` | new | fixture | required | Lv7b synthetic admission, refusal, concurrency and recovery tests. |
| `docs/plans/apk_lv7_design.md` | Tracked | `316e6ef94698744ea451e0b9c5709c43f30a6141ab2183acd59446220fbb0507` | new | review | required | Owner decisions L7-D1 to D15, safeguards S1 to S10 and exact commands. |
| `reports/apk_india_suite_v1.md` | Tracked | `6828541913cec66981e4726cdbcb4f9e9afd9bface02b7f6c4a121777a3eec30` | new | review | required | Historical India policy inventory, with tagged cases and JUnit authoritative at freeze. |
| `docs/handoff/apk_scan_worklog.md` | Tracked | `a9030622f7797fdc02f70c436d843ac392a1b1e872bb2d77b57f339eeff19e01` | new | review | required | Prior gate counts, signed APK differences and merge history. |
| `scripts/apk_lv5a5_tune.py` | Tracked | `a09bd7c6e3dbe945bc296aa603b9675c2edc56b2f3d8fd6bdf5e18f09db88f5c` | new | evaluation | required | Lv5a-5 validation-only KEEP_CURRENT comparison producer. |
| `tests/test_apk_lv5a5.py` | Tracked | `ea56ad8dd6c685a4632f8c903c22d53f7197fd065acc63d24770ddefc7c9c137` | new | fixture | required | Lv5 threshold and tuning contract. |
| `frontend/src/components/AppFileLayout.tsx` | Tracked | `7eedb0b55f844cd0ba0997da6d7dcaced47abe4d8e5c13d734a7112a443258e1` | new | runtime | required | APK Report rendering and coverage facts. |
| `frontend/src/components/WhyPanel.tsx` | Tracked | `80bec53389796bcc8d0283c8ea9594a84185899ee9b683619254a38292dab85c` | new | runtime | required | APK Report evidence presentation. |
| `frontend/src/components/Result.tsx` | Tracked | `91ea5b20bf655b4313afaf3669852fc9d68d11ab76c288baf99a004450797108` | new | runtime | required | APK Report result routing. |
| `frontend/src/lib/apkCopy.ts` | Tracked | `75f455a4ffe7b6d4da1a92bc5f5ed1e23d660018784771252067ac60db560a67` | new | runtime | required | APK result and case copy. |
| `frontend/src/lib/apk.test.tsx` | Tracked | `e61dc35a4ba118562df5ea7224e287b311b628507749eb9d0b03d923ea78013d` | new | fixture | required | APK rendering contracts. |
| `frontend/src/lib/apkLayout.test.tsx` | Tracked | `aa985d9fff94bffcfecb269424cdf1ce0db2f70ecd1615893d7101a86251ee3c` | new | fixture | required | APK layout and findings contracts. |
| `frontend/src/lib/__fixtures__/apk.json` | Tracked | `d292664134d698df6308e34560921625945346158973742c31f9728afcbab42f` | new | fixture | required | APK Report rendering fixture. |
| `frontend/src/styles/apk-result.css` | Tracked | `a083444bc450ad5b26e516a55663961719d86c9e7e35d2bbd3edca10099492e0` | new | runtime | required | APK result styles. |
| `frontend/package.json` | Tracked | `1a3d8a8754b015997476ddc2c98d11d0f503ee0e5d1140b04fd5f9c8b18803cf` | new | runtime | required | Frontend test and build entry points. |
| `frontend/package-lock.json` | Tracked | `b2690d8c95bae907d58c117b0a2918ad9fa4c9396fc45758ba580e2253bfae22` | new | runtime | required | Frontend dependency lock. |
| `frontend/e2e/apps.mjs` | Tracked | `878ff13723fbb07c64d00fb051df59bd96a51f9ba3ade12781a3222bf30e67b8` | new | fixture | required | Owner offline app browser gate. |
| `frontend/e2e/axe.mjs` | Tracked | `413ff67d932d29a94f37a29b98f1cdaa890996c6c8d2dfffed226c3f09dba47e` | new | fixture | required | Owner accessibility browser gate. |
| `frontend/e2e/contrast.mjs` | Tracked | `5b44c383804b02249819c94fdecbae3945e5635bb9938ad618ccc0a0a88ca976` | new | fixture | required | Owner contrast browser gate. |
| `docs/plans/apk_lv4b_design.md` | Tracked | `fb9bea0c791beadeb72a790aa798cb80d7496eda0c87e5784a8e5c14a44c53f1` | new | review | required | Lv4b disconnect, cancellation and development pool status gate. |
| `frontend/dev.html` | Tracked | `03d4a0ee6e3ce7b302762e3486f66e742bf479a4c8c504320111a77a327accea` | new | runtime | required | Lv4b development pool status entry point. |
| `frontend/src/dev/main.tsx` | Tracked | `1df885e0738d51116ce032f941b0247c19e8df5a9faf190f588bb0569905f1d9` | new | runtime | required | Mounts the Lv4b pool status view. |
| `frontend/src/dev/PoolStatus.tsx` | Tracked | `f21565f1c2f9a991f92337e0e21aec547360a878f603204f113a22df1d301bc3` | new | runtime | required | Renders the development-only worker counters. |
| `frontend/src/dev/poolStatus.ts` | Tracked | `9091299a66749def0ea1b6d155906b8678cc9da7578bdc8d83241c331b7247a9` | new | runtime | required | Worker counter endpoint, field order and response validation. Lv4b K22 checks the keys. |
| `frontend/src/dev/poolStatus.test.tsx` | Tracked | `e006cad81ca7639ae37dac8d92bf8914eed27708065bb0ce7163ba2f6d35a2fd` | new | fixture | required | Lv4b pool status gate for unavailable, malformed and valid replies. |
| `frontend/src/lib/appExpansion.test.tsx` | Tracked | `be68dc65dd0614a9b378ffcef2f15233a05405e44f36d4e8a375b7e56b5b90cd` | new | fixture | required | App upload answer, hash-consent and result coverage changed with the landed slices. |
| `tests/test_apk_lv1b.py` | Tracked | `a5edd28e32dce42759fc853fbd9ee38d3f0b89de9c52a1ad818d1d15b7d9f203` | new | fixture | required | Exact APK category and optional evidence checks changed on the product branch. |
| `tests/test_apk_lv3b.py` | Tracked | `872f2544096ea6c797f746db7241004efdd3a07a93cb22ff18437f4ba9bac4c2` | new | fixture | required | Signature and upload regression gate updated for context bounds. |
| `tests/test_apk_optional.py` | Tracked | `c4965200bddcc232ce7fe2987c044f19a3a96bc072b56c7c7aef566e3ce9f0ec` | new | fixture | required | Optional hash lookup and v2 model availability, ceiling and switch coverage. |
| `tests/test_apk_lv5a2.py` | Tracked | `c6525d46132742a19bed34c67b31afa85e13286294734f41115c93c91edca18e` | new | fixture | required | Lv5 preparation, registration and split refusal gate. |
| `tests/test_apk_lv5a3.py` | Tracked | `019c88e200672e09a39141ed284ffb295b7909f5d3d576ce42328354178ef9c5` | new | fixture | required | Locked fit and model bundle regression gate. |
| `frontend/scripts/dump_apk_fixture.py` | Tracked | `c67040bbd16bb31d90369688b376024704a6a5a21decb98bc0304fb08a2b7499` | new | fixture | required | Generates the frontend APK Report fixtures from synthetic archives. |
| `docs/apk_checks.md` | Tracked | `d76ace32e4fc7e921c1f90ca5af7202a3a345d9900aa7ce6c813ae2d0f57c351` | new | review | required | Records the 69-input message/link comparator and APK test commands. |
| `reports/l18_link_list_drift.md` | Tracked | `941fcdddf2b0d19705c940ed0cb8c653cac8bf3a27f49d9b005e4bd58dad6edd` | new | review | required | Offline list drift and known L18 gate dependency. |
| `docs/reference/apk_brand_aliases.json` | Tracked | `45cbfb46f99ff7c2e58a63e09794da3635389cb1e3bace521cc5657a432832dd` | new | runtime | required | Generated, reviewed alias map from cbcafc1. All three Lv7b proof routes. |
| `docs/reference/owner_bank_upi_packages.csv` | Tracked | `cacaccd4eced0ce8b68d01b9fbb0ccc6490ced927f3837c921264070cd22462a` | new | runtime | required | Verified bank and UPI packages from cbcafc1. All three Lv7b proof routes. |
| `reports/golden_message_links/baseline.json` | Tracked | `739fdc83fa3e686d021a1387173002f9ccb5363bc627eda612c1d04bddd829e9` | new | review | required | Reviewed 69-input reference for the baseline text head. |
| `reports/golden_message_links/default.json` | Tracked | `cf366b61544e0c2b9e19ff92c69971d88616113ca550fa183671ba770d7b24c0` | new | review | required | Reviewed 69-input reference for the default text head. |
| `scripts/apk_lv7_build_freeze_manifest.py` | Tracked | `be44bf7151c7ec280398b798921d17823d95781e500d33f74dc5d47cd5d6f3ae` | new | review | required | Lv7a manifest, checksum and lock setup checks. |
| `scripts/name_rbi_golden.py` | Tracked | `0a04d98a2f46c8264ce507aa7de4a054f2086f12309d4f02c54bfe72d3835594` | new | review | required | Offline comparator for the 69 synthetic message and link inputs. |
| `src/shield/apps/apk_assessment.py` | Tracked | `bc4b5bba81ff0e080f913a4cb423d6d08b184f4378e564a0f7cf7fac2826fd63` | new | runtime | required | Lv7b proof source for india, wiring, upload_api. |
| `src/shield/apps/apk_lv7_schedule.json` | Tracked | `64becd5018cee742d7601693bdf224f9931220526ebf133f4c0e298faad1c699` | new | runtime | required | Schedule record pinned by Lv7 and read by the Lv6b interlock. All three Lv7b proof routes. |
| `src/shield/apps/brand_identity.py` | Tracked | `5ff48788de767368154859f6803970f7c9cec7977db3ea8ceee095cd0bce83ff` | new | runtime | required | Lv7b proof source for india, wiring, upload_api. |
| `src/shield/core/fold.py` | Tracked | `caf646074933ceeedce39adb9b499911d315886b6d41a31679751a4c7af3f49f` | new | runtime | required | Lv7b proof source for india, wiring, upload_api. |
| `tests/fixtures_apk_lv6a.py` | Tracked | `c136bc3d11b9c907baf7e911856247f46a0657d12cfd7657138d17997836f2a8` | new | fixture | required | Lv7b proof source for india, wiring, upload_api. |
| `tests/test_apk_lv4c.py` | Tracked | `5c29ceb85c1d898ab68488408fefafe64c46b18e05763067f018ee36ef792037` | new | fixture | required | Lv7b proof source for india, wiring. |
| `tests/test_apk_lv6a.py` | Tracked | `1a495285fa98e0ca6f3f090bc263dcc89308c8ab86f78b393b09f01a5d4fe667` | new | fixture | required | Lv7b India proof source from the proposed bank update cbcafc1. |
| `tests/test_apk_lv7a.py` | Tracked | `59c8c9505fba3bb50405feb7553044f1c095134c6f4e31a71ae2854f3e1c523a` | new | fixture | required | Lv7a synthetic inventory and freeze admission tests. |

### Separately pinned mutable ledger

| Path | Git status | Scaffold SHA-256 | Reconciliation | Reader |
|---|---|---|---|---|
| `reports/apk_eval_ledger.md` | Tracked | `2b474bab270922c3dd240a95ab53f9cee61d365fb90893f37733c42b2993492d` | new | Empty scaffold pinned in paths.ledger_scaffold_sha256. Mutable after reservation. |

### Derived checks

| Registered input | SHA-256 | Reconciliation | Source |
|---|---|---|---|
| `data/reference/apk_kronodroid/real_malware_v1.zip!real_malware_v1.csv` | `157b1f7745a229ecca776e799fef59381c04cbb36c9aa83ef3c956f98edbf049` | unchanged | `src/apk_splits.py:32–40` and `scripts/apk_validation_baselines.py:93–97`. |
| `data/reference/apk_kronodroid/real_legitimate_v1.zip!real_legitimate_v1.csv` | `607bd44e494b1a230f999f65314361eed9105e799a8ac29ab8f079e4be462347` | unchanged | `src/apk_splits.py:32–40` and `scripts/apk_validation_baselines.py:93–97`. |
| `Canonical recipe v2.1 JSON` | `d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e` | unchanged | src/shield/apps/features_v2.py recipe_hash() and Lv7b RECIPE_SHA. |

## To be confirmed at the 2 Dec cutoff

Branch status below was refreshed on 30 November 2026 IST. The branch tips are pre-cutoff references. Reconcile the exact approved `apk-levels` tip, preserve the evidence listed here for landed slices, and supply any new files via `merge_review.json.additional_files`. A path already in the inventory is rehashed at the cutoff commit. Record a missed slice and its reason in `scope`.

| Slice | Paths and evidence to confirm at cutoff |
|---|---|
| Lv4c | Merged at `3513e20`. Preserve the 1,818 owner-approved comparison rows. Review additions `src/shield/apps/apk_assessment.py`, `tests/test_apk_lv4c.py`, `scripts/apk_lv4c_diff.py`, `reports/apk_lv4c_diff.md`, and `docs/plans/apk_lv4c_design.md`. Include `scripts/apk_lv4c_signoff.py`, `reports/apk_lv4c_row_signoff.md`, and `reports/apk_lv4c_row_signoff.csv`. Changed paths include `apk.py`, `behaviour_signals.py`, `dex_strings.py`, `engine.py`, `gambling.py`, `gambling_content.py`, `manifest_signals.py` under `src/shield/apps/`, plus `Result.tsx`, `AppFileLayout.tsx`, `WhyPanel.tsx`, `apk.json`, `apk.test.tsx` and `frontend/e2e/apps.mjs`. Confirm `scripts/apk_lv7_score_holdout.py`, `tests/test_apk_lv7b.py`, `tests/worker_faults.py` and the Lv1b, Lv1c, L2b, Lv3b, Lv3e1, Lv5b and gambling test changes. Require signed case-by-case verdict changes and documented reason-order, floor, cap, SDK and abstention coverage. |
| Lv6a | `apk-levels` includes merge `9a5352f` from `2bb3795`. The offline F-Droid gate checked 500 eligible titles and found zero matches. The bank update at `cbcafc1` brings the proposed cutoff coverage to 29 brand groups and 36 exact package IDs with the pinned RBI list. Inclusion of `cbcafc1` in the cutoff commit is pending. Reconcile the tracked brand references, their local RBI snapshot, runtime and fixture changes, and proof-route inputs against the cutoff commit. |
| Lv6b | `apk-levels` includes merge `549668b` from `fa02996` and the offline viewer brand-evidence update in `9a5352f`. Record the private endpoint, projection, writer, launcher, viewer and synthetic Python/browser tests as review evidence. Keep `.apk-research/` outside the candidate inventory. |
| Lv5c | Conditional/deferred under the approved scope. Record the exclusion reason. |
| Lv7a | Owner commits and merges this checklist, `scripts/apk_lv7_build_freeze_manifest.py` and `tests/test_apk_lv7a.py` before cutoff. The builder pins them from the product commit. The tracked 69-input comparator and both reference snapshots landed from `804929b`. The later freeze commit adds the generated manifest, checksum list and sanitized evidence only. |

Pre-cutoff check on `9a5352f` passed 3,055 backend tests on each text head, with two data-dependent skips on each head. Both heads matched all 69 message/link goldens. India, worker-wiring and upload/API receipts bind to `9a5352f`. Pending on the committed 2 Dec cutoff tip: fresh India, worker-wiring and upload/API proof receipts and both-head backend, golden and applicable frontend receipts. The owner records the actual cutoff capture and build-finish times, then follows the dated procedure below.

For Lv6a, confirm the cited RBI pairs and official-source package IDs with access dates, positive and near-miss fixtures, unsupported brands and the actual P1 coverage. The landed change includes `src/shield/apps/{apk,apk_assessment,evidence,threat_labels,apk_summary,pool,worker}.py`, uses `src/shield/core/fold.py`, and adds proof pins in `scripts/apk_lv7_score_holdout.py`. It also includes test changes in `tests/{fixtures_apk_india,test_apk_india_suite,test_apk_lv7b,test_apk_lv1b,test_apk_lv1c,test_apk_lv3c,test_apk_lv4c,test_apk,test_apk_lv5b}.py`, the India report and the APK fixture generator, frontend fixtures, tests and browser gate. Include the combined public/private worker regression in `tests/test_apk_lv6ab.py` and the viewer compatibility change in `scripts/apk_lv6b_view.html`. Verify the final landed delta and proof routes at cutoff.

## What the freeze records and verifies

| Record | Source and checks |
|---|---|
| Candidate, owner, topology and schedule | L7-D1, D2, D7 and D8. Capture the full product commit and scope at the 2 Dec cutoff, merge and exclusion reasons, owner UID and canonical checkout/data root, final build finish, freeze time and run dates. Use IST civil days and UTC receipt times. Require the freeze commit to have the cutoff commit as its only parent. S1 and S8. |
| Immutable files and dispositions | The file table, tagged `PROOF_MODULES` and `essential_paths()` determine exact inputs, readers and roles. Pin Git status, SHA-256 and byte lengths, effective RBI/catalogue/SDK lists and runtime inputs. Reconcile deliberately absent optional files and intentional exclusions. L7-D14 excludes `models/apk/lv5/lv5b_demo_checks.json`. The checksum list omits itself, the manifest, ledger, report, lock and future run caches. S1 and S3. |
| Registration | Pre-registration, amendment, `data/sources.yaml`, `source_pins()`, and the ordered recipe v2.1 from `features_v2.py`. Pin eight memberships, both ZIPs and members, 166 ordered bits, class order `[0, 1]` and malware positive. The owner records digest and byte count only for the four protected files. Never run the B time loader. S3, S7 and S10. |
| Models and locked points | `reports/apk_lv5_freeze.md`, `reports/apk_devtest_ledger.md` row 1, `ALL_STEMS`, `A_STEMS`, `A_CUTOFFS`, `ACCEPT_SHA` and `DEVIATION`. Verify ten model/meta pairs and every ledger model SHA, all sidecars, folds/trials and historical fit records. Record eligibility, validation-only Platt pairs and exact raw cutoffs. The shipped 5% override follows the OD15 failure (`gate_passed=false`), the 25–26 Nov owner decisions and Lv5a-5 `KEEP_CURRENT`. Require the installed triple and inclusive-threshold parity on generated vectors. S1 and S10. |
| B cached time readout | L7-D4, `B_FILES`, `B_MANIFEST_SHA`, `B_SNAPSHOT_SHA`, `B_COMMIT`, `B_SCORER_SHA` and `HELPERS`. Require every one of the 13 files and original historical helper blobs. Check all five B identities, schema and counts. The aggregate snapshot digest uses sorted `basename:sha256` lines with no terminal LF. Hash A cache files opaquely and parse B only. S7. |
| Runtime and measurement policy | `fixed_paths()`, `child_environment()`, `LIBRARIES`, `PRODUCT_SETTINGS`, `evaluation_fields()`, L7-D3 and D5. Pin owner interpreter, Python, OS, architecture, import roots, versions, exact argv, output schemas, seed 20261122 and 2,000 draws. Keep 5% headline, 1% reported, best-F1 secondary and stages at indicator. Use isolated Python and thread caps of 1, offline lookup and absent secret, with a 900 s evaluator deadline. Use model and classifier on, 30/15/5 s content/DEX/signature budgets, two workers, four queued, 60 s timeout and 1,536 MiB for the shipped API. The native package pins are LightGBM 4.7.0, scikit-learn 1.9.1, skops 0.16.0, NumPy 2.5.3, pandas 3.0.6 and threadpoolctl 3.7.0. S1, S6 and S10. |
| Gates and scope | `verify_release_gates()` requires both backend and golden heads, exact tested commit, offline environment, exit codes, counts and log digests, 69 message/link goldens per head with zero differences and zero network attempts, and owner-approved APK deltas. Record frontend applicability and five receipts when applicable. L7-D11 to D13 and S9. |
| Three fixture proof routes | L7-D9, `PROOF_MODULES`, `INDIA_ISOLATION`, `WIRING_CASES`, `UPLOAD_CASES`, `ROUTE_PROPERTY`, `DEPLOYMENT_PROPERTY` and `evidence_gate()`. Pin three independent tagged JUnit files, zero failures/errors/skips, actual per-case settings and module identities, and the separate shipped deployment property. Current India source has 21 cases: 20 policy matches, including P1, and the L6 known limit. Recount at cutoff. S9. |
| Once-only custody | `SCAFFOLD`, `lock_identity()`, `read_state()`, `spent_records()` and L7-D6. Pin the empty committed ledger digest. Bind the fixed lock device/inode and owner to the initial annotated tag/manifest and registered holdout digest. A receipt, ledger reservation, spent tag or independent home record is history for this dataset. S2, S4 and S5. |
| Reporting boundary | L7-D3, D5 and D10. A has 5,829 rows (2,651 malware, 3,178 benign, 24 retained malware families). B has 14,821 cached rows (11,159 malware, 3,662 benign, 10,085 packages). India is fixture evidence. Keep the A/B sparse-eligibility, vector abstention and India Can't judge denominators distinct. The owner reviews the errors and discloses the single-review limitation. S5, S9 and S10. |

Keep the research flag unset and the Lv6b viewer closed during all Level 7 invocations. The export and viewer interlocks cover all of 4–5 Dec IST, whether or not the fallback is used.

### Evidence to prepare on 2 December

Use `/Users/kiyo/scam-project` on the owner Mac. Close candidate merges and record `git rev-parse refs/heads/apk-levels` at the cutoff on 2 Dec IST, with the UTC capture time (`date -u +%Y-%m-%dT%H:%M:%SZ`). Stop for scope review if the cutoff was missed, the integrated Lv7b runner is absent, or a code, fixture, dependency or settings change is required after cutoff. Prepare the final gate evidence at that exact product commit. Record the actual latest candidate-affecting build finish on 2 Dec in UTC. The build finish must be at or after the cutoff capture.

1. Run the [cumulative Level 12 gates](../docs/plans/apk_levels.md#12-gates-for-every-slice) on both heads with every landed slice test, including `tests/test_apk_lv7a.py` and `tests/test_apk_lv7b.py`. Keep the registered digest-only owner check in `tests/test_apk_lv2c.py::test_local_freeze_matches_preregistration` with the authorized root. Run the message/link and APK golden checks and the frontend test/build/apps/axe/contrast gates when applicable. Keep the browser gate local and use `./run.sh --skip-update` with live checks and hash lookup off. Save sanitized logs in `data/reference/apk_benchmark/cache_lv7/freeze_evidence/` and capture actual counts and exits.

   Resolve the offline L18 list dependency before running the gates. Use the tracked `scripts/name_rbi_golden.py after`, with the per-head references in `reports/golden_message_links/`. Preserve the reviewed references. Resolve the separate APK golden dependency before the final gates. Stop on a missing reference, a failed gate or an unexplained difference. [APK check history](../docs/apk_checks.md) · [L18 list drift](l18_link_list_drift.md)
2. Collect these three exit-0 JUnit receipts at the cutoff commit. The first command is the design's India invocation. Use the same environment for the other two, with the upload pool and development overrides explicitly unset.

```sh
cd /Users/kiyo/scam-project &&
umask 077 &&
mkdir -p data/reference/apk_benchmark/cache_lv7/freeze_evidence reports/apk_candidate_v1_evidence &&
env -u SHIELD_APK_DATA_ROOT -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
  -u SHIELD_APK_SCAN_SECONDS -u SHIELD_APK_DEX_WALK_SECONDS -u SHIELD_APK_SIGNATURE_SECONDS \
  SHIELD_APK_MODEL=1 SHIELD_APK_CLASSIFIER=1 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_LIVE_CHECKS=0 \
  PYTHONPATH="$PWD/src" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -B -m pytest -q -p scripts.apk_lv7_score_holdout tests/test_apk_india_suite.py \
  -o junit_family=xunit1 --junitxml=data/reference/apk_benchmark/cache_lv7/freeze_evidence/india.xml
```

```sh
cd /Users/kiyo/scam-project &&
env -u SHIELD_APK_DATA_ROOT -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
  -u SHIELD_APK_SCAN_SECONDS -u SHIELD_APK_DEX_WALK_SECONDS -u SHIELD_APK_SIGNATURE_SECONDS \
  SHIELD_APK_MODEL=1 SHIELD_APK_CLASSIFIER=1 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_LIVE_CHECKS=0 \
  PYTHONPATH="$PWD/src" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -B -m pytest -q -p scripts.apk_lv7_score_holdout tests/test_apk_lv5b.py \
  -o junit_family=xunit1 --junitxml=data/reference/apk_benchmark/cache_lv7/freeze_evidence/wiring.xml
```

```sh
cd /Users/kiyo/scam-project &&
env -u SHIELD_APK_DATA_ROOT -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
  -u SHIELD_APK_SCAN_SECONDS -u SHIELD_APK_DEX_WALK_SECONDS -u SHIELD_APK_SIGNATURE_SECONDS \
  -u SHIELD_APK_WORKERS -u SHIELD_APK_QUEUE -u SHIELD_APK_WORKER_TIMEOUT -u SHIELD_APK_WORKER_MEMORY_MB \
  -u SHIELD_DEV_ENDPOINTS \
  SHIELD_APK_MODEL=1 SHIELD_APK_CLASSIFIER=1 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_LIVE_CHECKS=0 \
  PYTHONPATH="$PWD/src" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python -B -m pytest -q -p scripts.apk_lv7_score_holdout tests/test_apk.py tests/test_apk_lv4b.py \
  -o junit_family=xunit1 --junitxml=data/reference/apk_benchmark/cache_lv7/freeze_evidence/upload_api.xml
```

3. Review and save these two sanitized UTF-8/LF JSON files under `reports/apk_candidate_v1_evidence/`. Keep gate logs under the ignored evidence directory above. Each JSON file must end with LF. Fill the fields from observed records before the 3 Dec freeze.

| File | Exact input fields |
|---|---|
| `merge_review.json` | `product_commit`, `cutoff_capture_utc`, `latest_build_finish_utc`, `scope`, `additional_files`, `reference_pins`, `absent`, `excluded`. Each scope key is a slice such as `Lv4c`, `Lv5c`, `Lv6a`, `Lv6b` or `Lv7b`. Each value is `{"merge_commit":"<full SHA>"}` or `{"exclusion_reason":"<owner-approved reason>"}`. Include all four mandatory keys Lv4c, Lv6a, Lv6b and Lv7b. Lv7b requires a landed commit. Each new file key is a relative path with `git_status` (`tracked` or `ignored`), `role` (one of the inventory roles), `required` (boolean), and short `origin` and `reader` strings. `reference_pins` maps each present ignored runtime list and sidecar to its reviewed SHA-256, starting with the RBI list and its metadata. The installed triple has its own fixed pins. Record approved list hashes with `shasum -a 256 <reference-path>` before final gates. `absent` and `excluded` map owner-approved optional paths to reason strings. Use empty maps where applicable. |
| `release_gates.json` | `first_authorization` is `{"uid":<integer from id -u>,"reason":"First assessment of the frozen apk-candidate-v1 on the registered A family holdout"}`. `backend` and `goldens` each map `default` and `baseline` to `tested_commit`, `exit_code`, `count`, `path`, `sha256` and `environment` with `text_head` and `offline:true`. Each golden entry also has `message_link_count:69`, `message_link_differences:0`, `network_attempts:0`, and `approved_apk_differences` as an array of case records with at least `approval_commit` and `reason`. Set `frontend_applicable` to a boolean. If true, `frontend` maps `test`, `build`, `apps`, `axe` and `contrast` to entries with `tested_commit`, `exit_code`, `path` and `sha256`. Use `shasum -a 256 <gate-log-path>` for each log digest. Set `proof_exit_codes` to the observed command exits keyed by `india`, `wiring` and `upload_api`. All three must be integer zero. The builder checks these against the three JUnit receipts. |

4. Review physical paths and local free space. The canonical archived bundle directory must have the exact 51 files, plus the optional excluded demo diagnostic. The Level 5 cache must have the exact 13 files. Confirm the Level 7 cache parent is owned by the operator and has mode 0700 with `stat -f '%Sp %Su %N' data/reference/apk_benchmark/cache_lv7`. The evidence setup above creates it with that mode when absent. Keep the files at their effective checkout paths. Compare the final gate count to the applicable prior gate. Verify every required gate ran and the build-finish receipt is current. Stop before the freeze if the cutoff, receipts, cache permissions or any model/cache identity cannot be established.

### Synthetic rehearsal

Run `scripts/apk_lv7_build_freeze_manifest.py --repo-root <synthetic-git-root> --data-root <synthetic-data-root> --dry-run --scratch <existing-scratch-directory> --output <scratch-directory>/draft.json` with Python `-B` and physical paths such as those returned by `pwd -P`. A synthetic tree needs a committed ledger scaffold, a checklist using the inventory columns above, a runner defining the proof module paths and matching committed source files. The data root contains any ignored paths from the synthetic checklist and can be separate. The dry run writes only `draft.json` and `apk_candidate_v1_files.sha256` in scratch. It skips the four protected memberships, uses no owner receipt and skips release-only admissions. The draft has no freeze time and cannot be used as a tagged manifest. For separate synthetic roots, verify the tracked and ignored rows from their respective roots. The published checksum list uses the canonical same-root layout.

## Freeze day script

Only the owner runs these commands. Use 3 Dec 2026 IST, after the last recorded build day. Each numbered step has a stop condition. The first command builds and checks the freeze files as one operation. The owner then commits the artifacts, tags the checked commit and initializes the persistent lock.

### 1. Build and check the freeze files

Paste the block in a shell on the owner Mac. `build_lv7_freeze` is the checked command. It verifies the checkout, then calls the separate `owner_digest_protected_memberships` function for the owner-only digest receipt. That function streams bytes and records only hashes and lengths. The manifest builder consumes the receipt. The final `shasum -c` is the owner's independent byte verification over the assembled inventory.

```sh
owner_digest_protected_memberships() {
  env -u SHIELD_APK_FINAL_HOLDOUT .venv/bin/python -I -B -S - "$1" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

directory = Path("reports/apk_candidate_v1_evidence")
if any(not stat.S_ISDIR(path.lstat().st_mode) for path in (directory, *directory.parents)):
    raise SystemExit("Unsafe release evidence directory.")
review_path, gates_path = directory / "merge_review.json", directory / "release_gates.json"
prereg_path = Path("docs/plans/apk_benchmark_prereg_v1.md")
for control in (review_path, gates_path, prereg_path):
    info = control.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or any(
        not stat.S_ISDIR(parent.lstat().st_mode) for parent in control.parents
    ):
        raise SystemExit(f"Unsafe control input {control}")
review = json.loads(review_path.read_bytes())
if review["product_commit"] != sys.argv[1]:
    raise SystemExit("HEAD differs from the approved cutoff. Stop before checking memberships.")
gates = json.loads(gates_path.read_bytes())
if gates["first_authorization"]["uid"] != os.getuid():
    raise SystemExit("The prepared gate receipt names a different owner UID.")
prereg = prereg_path.read_text(encoding="utf-8")
pins = dict(re.findall(r"^\| `([a-z_]+\.csv)` \| `([0-9a-f]{64})` \|$", prereg, re.M))
names = ("dev_test.csv", "families.csv", "final_holdout.csv", "time_dev_test.csv")
receipt = directory / "protected_membership_digests.json"
if os.path.lexists(receipt):
    raise SystemExit("Protected membership receipt already exists. Preserve it for review.")
files = {}
for name in names:
    path = Path("data/reference/apk_benchmark/v1") / name
    if any(not stat.S_ISDIR(parent.lstat().st_mode) for parent in path.parents):
        raise SystemExit(f"Unsafe protected parent for {name}")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise SystemExit(f"Unsafe protected file {name}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        if (actual.st_dev, actual.st_ino, actual.st_size, actual.st_nlink) != (
            before.st_dev, before.st_ino, before.st_size, 1
        ):
            raise SystemExit(f"Protected file changed before checksum {name}")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise SystemExit(f"Protected file changed during checksum {name}")
    if digest != pins[name]:
        raise SystemExit(f"Registered checksum mismatch for {name}")
    files[path.as_posix()] = {"sha256": digest, "bytes": before.st_size}
with receipt.open("x", encoding="utf-8", newline="\n") as output:
    json.dump({"product_commit": review["product_commit"], "uid": os.getuid(), "files": files},
              output, sort_keys=True, allow_nan=False, separators=(",", ":"))
    output.write("\n")
    output.flush()
    os.fsync(output.fileno())
print(f"Protected membership receipt: {len(files)} registered files verified.")
PY
}

build_lv7_freeze() (
  set -eu
  umask 077
  cd /Users/kiyo/scam-project
  test "$(TZ=Asia/Kolkata date +%F)" = 2026-12-03
  test -z "${SHIELD_APK_FINAL_HOLDOUT+x}"
  product="$(git rev-parse HEAD)"
  tracked_changes="$(GIT_OPTIONAL_LOCKS=0 git -c core.fsmonitor=false status --porcelain=v1 \
    --untracked-files=no -- . ':(exclude,top)data/real' ':(exclude,top)data/reference/apk_benchmark/v1')"
  test -z "$tracked_changes"
  existing_tags="$(git tag --list 'apk-candidate-v1' 'apk-lv7-attempt-*')"
  test -z "$existing_tags"
  test ! -e .git/apk-lv7
  test ! -L .git/apk-lv7
  test -f reports/apk_candidate_v1_evidence/merge_review.json
  test -f reports/apk_candidate_v1_evidence/release_gates.json
  for output in reports/apk_candidate_v1_manifest.json reports/apk_candidate_v1_files.sha256; do
    test ! -e "$output" && test ! -L "$output" || exit 1
  done
  owner_digest_protected_memberships "$product"
  env -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
    SHIELD_APK_DATA_ROOT="$PWD" \
    SHIELD_APK_MODEL=1 SHIELD_APK_CLASSIFIER=1 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_LIVE_CHECKS=0 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
    .venv/bin/python -I -B -S scripts/apk_lv7_build_freeze_manifest.py \
    --repo-root "$PWD" --data-root "$PWD" --output "$PWD/reports/apk_candidate_v1_manifest.json"
  shasum -a 256 -c reports/apk_candidate_v1_files.sha256
)

build_lv7_freeze
```

Expected output is `Protected membership receipt: 4 registered files verified.`, then `Freeze manifest: <n> files, <n> absent, <n> excluded. Manifest SHA-256 <64 hex>.`, then one `<relative path>: OK` per immutable file. **Stop** on a nonzero exit, an unexpected inventory or output count, any failed checksum, or a change since the final review. Inspect the specific refusal and the existing output before continuing. Restore exact pinned bytes or correct the evidence on the approved commit. Preserve partial artifacts for review and move only the newly generated uncommitted artifacts out of the checkout if the owner approves a fresh build on the same date. A required product change stops v1.

### 2. Owner commits the freeze-only delta

```sh
cd /Users/kiyo/scam-project &&
git add -- reports/apk_candidate_v1_manifest.json reports/apk_candidate_v1_files.sha256 \
  reports/apk_candidate_v1_evidence/merge_review.json \
  reports/apk_candidate_v1_evidence/release_gates.json \
  reports/apk_candidate_v1_evidence/protected_membership_digests.json &&
git diff --cached --check &&
staged="$(git diff --cached --name-status --no-renames)" &&
printf '%s\n' "$staged" &&
test "$staged" = "$(printf 'A\t%s\n' \
  reports/apk_candidate_v1_evidence/merge_review.json \
  reports/apk_candidate_v1_evidence/protected_membership_digests.json \
  reports/apk_candidate_v1_evidence/release_gates.json \
  reports/apk_candidate_v1_files.sha256 \
  reports/apk_candidate_v1_manifest.json)"
```

Expected output is exactly five `A` rows for those paths. **Stop** on any other staged path, missing addition, warning about line endings, or nonzero exit. Review the staged files before the owner commits.

```sh
cd /Users/kiyo/scam-project &&
git commit -m "Freeze APK candidate v1" &&
git rev-list --parents -n 1 HEAD &&
git diff-tree --no-commit-id --name-status -r HEAD
```

Expected output includes the new full commit and its single parent (the recorded cutoff commit), then the five additions. **Stop** if the parent or delta differs.

### 3. Owner creates and checks the annotated tag

```sh
cd /Users/kiyo/scam-project &&
manifest_sum="$(shasum -a 256 reports/apk_candidate_v1_manifest.json)" &&
manifest_digest="${manifest_sum%% *}" &&
test "${#manifest_digest}" -eq 64 &&
git tag -a apk-candidate-v1 -m "manifest-sha256 $manifest_digest" HEAD &&
git cat-file -p refs/tags/apk-candidate-v1 &&
test "$(git rev-parse 'apk-candidate-v1^{commit}')" = "$(git rev-parse HEAD)"
```

Expected output is an annotated tag object of type `commit` with the freeze commit and exactly one `manifest-sha256 <64 hex>` line. **Stop** on any existing tag, mismatch, or nonzero exit. Preserve the existing tag.

### 4. Owner initializes the once-only lock

```sh
cd /Users/kiyo/scam-project &&
umask 077 &&
env -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY SHIELD_APK_DATA_ROOT="$PWD" \
  .venv/bin/python -I -B -S scripts/apk_lv7_build_freeze_manifest.py \
  --repo-root "$PWD" --data-root "$PWD" --initialize-lock
```

Expected output is `Once-only lock initialized. Candidate <full commit>. Manifest <64 hex>.` The command verifies the annotated tag, topology, owner UID, date and the tagged checksum list against the manifest. It requires the exact empty ledger and unused holdout state. It creates `.git/apk-lv7/` (0700), `ledger.lock` and `anchor.json` (0600), fsyncs the files and directory, then acquires the runner's shared lock and verifies empty state. The anchor pins the checkout, ledger, owner UID, holdout SHA, original tag and commit, manifest SHA and actual lock device/inode. Initialization creates no attempt. **Stop** on any existing or partial state, changed ledger, spent marker, or nonzero exit. Preserve the directory and lock inode for owner review. Never delete, recreate, chmod or substitute them as a retry. A later candidate for this holdout inherits the same state.

## 4 December · once-only owner run

1. Check the project build record and the successful 3 Dec checksum record. Stop if a candidate-affecting build finished after the frozen build receipt. Use the owner preflight below on 4 Dec IST.

```sh
cd /Users/kiyo/scam-project &&
test "$(TZ=Asia/Kolkata date +%F)" = 2026-12-04 &&
test "$(git rev-parse 'apk-candidate-v1^{commit}')" = "$(git rev-parse HEAD)" &&
env -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
  SHIELD_APK_DATA_ROOT="$PWD" \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  .venv/bin/python -I -B -S scripts/apk_lv7_score_holdout.py --preflight-only
```

Require exit 0 with `Preflight passed. Manifest <sha>. Holdout <sha>. Lv5 cache <sha>. Spent=False. Date and approval eligible=True.` Confirm the manifest SHA matches the annotation. The runner rechecks file pins and receipts, exact B snapshot, synthetic model smoke, state and date under a shared lock. **Stop** on any discrepancy, including a preflight with exit 0 that prints `Spent=True` or ineligibility.

2. The owner then runs the design's exact first invocation **once**.

```sh
cd /Users/kiyo/scam-project &&
env -u SHIELD_APK_FINAL_HOLDOUT -u SHIELD_HASH_API_KEY \
  SHIELD_APK_DATA_ROOT="$PWD" \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  .venv/bin/python -I -B -S scripts/apk_lv7_score_holdout.py --real \
  --reason "First assessment of the frozen apk-candidate-v1 on the registered A family holdout"
```

3. The runner obtains the exclusive lock, rechecks admission, and reserves the attempt before the protected read. On success require exit 0, `Attempt 1 completed and published.`, and a complete ledger row tied to the sealed cache and aggregate report. Stop and preserve the state on an interruption or failure. A durable reservation spends the attempt even if no membership read took place. The independent spent tag and home record also count as spent history. Follow [the design's recovery procedure](../docs/plans/apk_lv7_design.md#44-authoritative-state-ledger-columns-and-recovery) for a completed run that needs cache-only publication or a failed reservation that needs closure. A slip to 5 Dec requires still-unspent state and the owner's `fallback_0001.json` receipt in `.git/apk-lv7/`, with mode 0600 and these fields: `schema_version:1`, integer `uid`, `candidate_commit`, `manifest_sha256`, `holdout_sha256`, `run_date_ist` of `2026-12-05`, `approved_utc` and the written `slip_reason`.

## From 5 December · Lv7c analysis

Review the completed cache when available and document any slip or spent attempt without results. Record error analysis, limitations and category stages.
