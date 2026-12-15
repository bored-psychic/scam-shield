"""Lv2b: KronoDroid-aligned feature recipe v2 (src/shield/apps/features_v2.py) and its fetch guard.

Everything here runs without the dataset except one test that is skipped when the local zips are absent. Synthetic manifests only;
no network (net.allowed is a pure check), nothing written outside tmp_path.
"""
import ast
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from test_apk import archive
from test_apk_l1a import binary_tree, node, xml
from shield.apps import apk_format as fmt, features_v2 as f2
from shield.core import net

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src/shield'
COLUMNS_JSON = SRC / 'apps/features_v2_columns.json'
DATA = ROOT / 'data/reference/apk_kronodroid'
RECORD = json.loads(COLUMNS_JSON.read_text())
REVISION = 'c6ec342167bc449967a802824d068900ac8120c5'
BASE = '/aleguma/kronodroid/' + REVISION + '/real_device/'


def parsed(*permissions, tag='uses-permission', components=()):
    """A Manifest parsed from a synthetic binary manifest; names are written exactly as given."""
    tree = node('manifest', {'package': 'com.example.client'}, [
        node('uses-sdk', {'targetSdkVersion': '35', 'minSdkVersion': '23'}),
        *[node(tag, {'name': p}) for p in permissions],
        node('application', {'label': 'Example Client'}, list(components))])
    return fmt.parse_manifest(binary_tree(tree))


# ---- the committed column list and the hash -------------------------------------------------------------------------------------

def test_recipe_hash_recomputed_from_the_json_equals_recipe_hash():
    recipe = RECORD['recipe']
    definitions = recipe['definitions']
    features = [{'name': f['name'], 'source': f['source'], 'full_name': f['full_name'],
                 'kronodroid': definitions['kronodroid'], 'ours': definitions['ours']} for f in recipe['features']]
    canonical = json.dumps({'version': recipe['version'], 'features': features}, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    assert hashlib.sha256(canonical.encode('ascii')).hexdigest() == recipe['hash'] == f2.RECIPE_HASH
    assert recipe['version'] == f2.RECIPE_VERSION == 'v2.1'
    assert [f['name'] for f in recipe['features']] == list(f2.NAMES)
    assert definitions == {'kronodroid': f2.KRONODROID_DEFINITION, 'ours': f2.OUR_DEFINITION}


def test_the_hash_moves_when_a_definition_or_the_order_moves(monkeypatch):
    base = f2.recipe_hash()
    monkeypatch.setattr(f2, 'FEATURES', tuple(reversed(f2.FEATURES)))
    assert f2.recipe_hash() != base
    monkeypatch.setattr(f2, 'FEATURES', tuple({**f, 'ours': f['ours'] + ' '} for f in f2.FEATURES))
    assert f2.recipe_hash() != base


def test_every_recipe_feature_is_a_released_permission_column():
    columns = RECORD['columns']
    groups = f2.classify_columns(columns)
    assert len(columns) == 484 and len(set(columns)) == 484
    assert len(f2.NAMES) == 166 and len(set(f2.NAMES)) == 166
    assert all(n in columns and groups[n] == 'permission_bit' for n in f2.NAMES)
    assert list(f2.NAMES) == [c for c in columns if groups[c] == 'permission_bit']      # released order
    for feature in f2.FEATURES:
        assert feature['full_name'] == f2.VERIFIED_NAMES.get(feature['name'], 'android.permission.' + feature['name']) and feature['source'] == 'permission'


def test_no_excluded_group_appears_in_the_recipe():
    columns = RECORD['columns']
    groups = f2.classify_columns(columns)
    assert 'unclassified' not in groups.values()                      # a new released column must be reviewed, not absorbed
    assert set(groups.values()) <= set(f2.EXCLUDED_GROUPS) | {'permission_bit'}
    for column, group in groups.items():
        if group != 'permission_bit':
            assert column not in f2.NAMES, (column, group)
    assert not set(f2.NAMESPACE_UNPROVEN) & set(f2.NAMES) and set(f2.NAMESPACE_UNPROVEN) <= set(columns)
    for column in ('Package', 'sha256', 'Malware', 'MalFamily', 'EarliestModDate', 'HighestModDate', 'Detection_Ratio', 'Scanners',
                   'TimesSubmitted', 'CFileSize', 'UFileSize', 'FilesInsideAPK', 'Activities', 'NrServices', 'NrContactedIps',
                   'execve', 'nr_syscalls', 'SYS_369', 'nr_permissions', 'total_perm', 'TotalIntentFilters'):
        assert column in columns and column not in f2.NAMES
    counts = RECORD['column_group_counts']
    assert sum(counts.values()) + len(f2.NAMES) == len(columns)
    assert counts['dynamic_syscall'] == 289 and 'permission_unproven_namespace' not in counts


def test_classify_columns_flags_anything_it_has_never_seen():
    columns = RECORD['columns'] + ['SomethingNew']
    assert f2.classify_columns(columns)['SomethingNew'] == 'unclassified'
    assert f2.classify_columns(['no', 'anchor'])['no'] == 'unclassified'        # a header without the anchors classifies nothing as a predictor


# ---- extract_v2 on synthetic manifests ----------------------------------------------------------------------------------------------

def test_requested_permissions_are_one_and_the_rest_zero():
    manifest, _hashes = fmt.read_apk(archive(xml(permissions=['READ_SMS', 'CAMERA', 'INTERNET'])))     # the whole-APK path, not just the manifest parser
    vector = f2.extract_v2(manifest)
    assert list(vector) == list(f2.NAMES) and set(vector.values()) == {0, 1}
    assert [k for k, v in vector.items() if v] == ['CAMERA', 'INTERNET', 'READ_SMS']
    assert vector['SEND_SMS'] == 0 and len(vector) == 166


def test_namespaces_are_matched_exactly_and_case_sensitively():
    vector = f2.extract_v2(parsed('com.example.permission.READ_SMS', 'READ_SMS', 'android.permission.read_sms',
                                  'android.permission.ADD_VOICEMAIL', 'android.permission.CAMERA ', 'android.hardware.camera'))
    assert sum(vector.values()) == 0
    assert f2.extract_v2(parsed('android.permission.CAMERA'))['CAMERA'] == 1


@pytest.mark.parametrize('column, full_name', [('ADD_VOICEMAIL', 'com.android.voicemail.permission.ADD_VOICEMAIL'), ('READ_VOICEMAIL', 'com.android.voicemail.permission.READ_VOICEMAIL'), ('WRITE_VOICEMAIL', 'com.android.voicemail.permission.WRITE_VOICEMAIL'), ('INSTALL_SHORTCUT', 'com.android.launcher.permission.INSTALL_SHORTCUT'), ('UNINSTALL_SHORTCUT', 'com.android.launcher.permission.UNINSTALL_SHORTCUT'), ('SET_ALARM', 'com.android.alarm.permission.SET_ALARM')])
def test_verified_permission_requires_exact_namespace(column, full_name):
    assert f2.extract_v2(parsed(full_name))[column] == 1
    assert f2.extract_v2(parsed('android.permission.' + column))[column] == 0


@pytest.mark.parametrize('tag', ['uses-permission', 'uses-permission-sdk-23', 'uses-permission-sdk-m'])
def test_our_definition_takes_every_uses_permission_variant(tag):
    # This documents OUR_DEFINITION: the parser merges the three tags into Manifest.permissions.
    assert f2.extract_v2(parsed('android.permission.READ_SMS', tag=tag))['READ_SMS'] == 1


def test_component_counts_are_not_part_of_the_vector():
    many = [node('activity', {'name': '.A' + str(i)}) for i in range(5)] + [node('service', {'name': '.S'})]
    with_components = f2.extract_v2(parsed('android.permission.CAMERA', components=many))
    assert with_components == f2.extract_v2(parsed('android.permission.CAMERA')) and len(with_components) == 166


@pytest.mark.parametrize('bad', [None, object(), 5, 'text', SimpleNamespace(), SimpleNamespace(permissions=None),
                                 SimpleNamespace(permissions=5), SimpleNamespace(permissions=[None, 3, b'x', ('a',)]),
                                 fmt.Manifest('com.example.minimal')])
def test_unreadable_or_minimal_manifest_gives_a_full_vector_of_zeros(bad):
    vector = f2.extract_v2(bad)
    assert list(vector) == list(f2.NAMES) and set(vector.values()) == {0}


def test_non_string_entries_are_ignored_and_the_rest_still_counts():
    manifest = SimpleNamespace(permissions=[None, 3, b'android.permission.CAMERA', 'android.permission.READ_SMS'])
    vector = f2.extract_v2(manifest)
    assert vector['READ_SMS'] == 1 and vector['CAMERA'] == 0


def test_the_permission_read_is_bounded():
    padding = ['x.' + str(i) for i in range(f2.MAX_PERMISSIONS)]
    assert f2.extract_v2(SimpleNamespace(permissions=padding + ['android.permission.CAMERA']))['CAMERA'] == 0
    assert f2.extract_v2(SimpleNamespace(permissions=['android.permission.CAMERA'] + padding))['CAMERA'] == 1


def test_order_and_length_are_fixed_across_inputs():
    expected = [f['name'] for f in RECORD['recipe']['features']]
    for manifest in (None, parsed(), parsed('android.permission.CAMERA'), parsed(*(f['full_name'] for f in f2.FEATURES))):
        vector = f2.extract_v2(manifest)
        assert list(vector) == expected and len(vector) == 166
    assert set(f2.extract_v2(parsed(*(f['full_name'] for f in f2.FEATURES))).values()) == {1}


# ---- scope: not wired, no I/O --------------------------------------------------------------------------------------------------

def test_features_v2_is_not_wired_into_the_app():
    users = []
    for path in SRC.rglob('*.py'):
        if path.name != 'features_v2.py' and 'features_v2' in path.read_text():
            users.append(path.relative_to(SRC).as_posix())
    assert sorted(users) == ['apps/apk.py', 'apps/permission_model.py']


def test_features_v2_has_no_io_process_or_dynamic_code():
    tree = ast.parse((SRC / 'apps/features_v2.py').read_text())
    imports = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imports |= {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert imports <= {'hashlib', 'itertools', 'json'}
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not called & {'open', 'eval', 'exec', '__import__', 'compile', 'input'}
    assert not any(isinstance(n, ast.Attribute) and n.attr in ('system', 'Popen', 'run', 'read_text', 'write_text', 'urlopen')
                   for n in ast.walk(tree))


# ---- the download guard (net.py) and the fetch script ----------------------------------------------------------------------------

@pytest.fixture
def approved(monkeypatch):
    monkeypatch.setenv('SHIELD_APK_DATA_DOWNLOAD_APPROVED', '1')


@pytest.mark.parametrize('name', ['real_malware_v1.zip', 'real_legitimate_v1.zip'])
def test_net_allows_only_the_two_approved_paths_and_only_when_approved(name, approved, monkeypatch):
    good = 'https://raw.githubusercontent.com' + BASE + name
    assert net.allowed(good, 'apk_training_data') == 'raw.githubusercontent.com'
    monkeypatch.delenv('SHIELD_APK_DATA_DOWNLOAD_APPROVED')
    assert net.allowed(good, 'apk_training_data') is None
    monkeypatch.setenv('SHIELD_APK_DATA_DOWNLOAD_APPROVED', '0')
    assert net.allowed(good, 'apk_training_data') is None


@pytest.mark.parametrize('url', [
    'https://raw.githubusercontent.com' + BASE + 'real_malware_v1.zip?x=1',
    'https://raw.githubusercontent.com' + BASE + 'real_malware_v1.zip#frag',
    'https://raw.githubusercontent.com' + BASE + 'emulator_malware_v1.zip',
    'https://raw.githubusercontent.com' + BASE.replace(REVISION, 'master') + 'real_malware_v1.zip',
    'https://raw.githubusercontent.com' + BASE.replace(REVISION, REVISION[:-1] + '0') + 'real_malware_v1.zip',
    'https://raw.githubusercontent.com/aleguma/kronodroid/' + REVISION + '/real_malware_v1.zip',
    'http://raw.githubusercontent.com' + BASE + 'real_malware_v1.zip',
    'https://github.com' + BASE + 'real_malware_v1.zip',
    'https://raw.githubusercontent.com:8443' + BASE + 'real_malware_v1.zip',
    'https://user@raw.githubusercontent.com' + BASE + 'real_malware_v1.zip',
])
def test_net_refuses_anything_else(url, approved):
    assert net.allowed(url, 'apk_training_data') is None
    assert net.allowed(url, 'check') is None and net.allowed(url, 'expand') is None     # the approval does not leak to other kinds


def test_the_tunadromd_path_is_unchanged(approved):
    assert net.allowed('https://archive.ics.uci.edu/static/public/813/tunadromd.zip', 'apk_training_data') == 'archive.ics.uci.edu'
    assert net.allowed('https://archive.ics.uci.edu/static/public/813/other.zip', 'apk_training_data') is None
    with pytest.raises(net.NetError):
        net.request('https://raw.githubusercontent.com' + BASE + 'real_malware_v1.zip', kind='apk_training_data', method='POST')


def load_fetch():
    spec = importlib.util.spec_from_file_location('fetch_apk_features', ROOT / 'scripts/fetch_apk_features.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def zip_of(members, body=b'a,b\n1,0\n'):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name in members:
            z.writestr(name, body)
    return out.getvalue()


def stage(tmp_path, monkeypatch, wrong_hash=False, body=b'a,b\n1,0\n'):
    module = load_fetch()
    monkeypatch.setattr(module, 'KRONO_DIR', tmp_path)
    known = {}
    for name, filename in module.KRONO_FILES.items():
        data = zip_of([filename.replace('.zip', '.csv')], body)
        (tmp_path / filename).write_bytes(data)
        known[name] = {'name': name, 'sha256': ('0' * 64) if wrong_hash else hashlib.sha256(data).hexdigest(),
                       'csv_sha256': hashlib.sha256(body).hexdigest()}
    monkeypatch.setattr(module, 'recorded', lambda: known)
    return module


def test_fetch_checks_the_hashes_of_files_already_present_without_downloading(tmp_path, monkeypatch, capsys):
    module = stage(tmp_path, monkeypatch)
    monkeypatch.setattr(module.net, 'request', lambda *a, **k: pytest.fail('a download was attempted'))
    module.fetch_kronodroid()
    assert capsys.readouterr().out.count('present, not downloaded') == 2


def test_fetch_fails_on_a_mismatching_hash(tmp_path, monkeypatch):
    module = stage(tmp_path, monkeypatch, wrong_hash=True)
    monkeypatch.setattr(module.net, 'request', lambda *a, **k: pytest.fail('a download was attempted'))
    with pytest.raises(SystemExit, match='does not match'):
        module.fetch_kronodroid()


def test_fetch_fails_on_a_changed_csv_inside_a_matching_zip_hash(tmp_path, monkeypatch):
    module = stage(tmp_path, monkeypatch)
    known = module.recorded()
    for entry in known.values():
        entry['csv_sha256'] = '1' * 64
    monkeypatch.setattr(module, 'recorded', lambda: known)
    with pytest.raises(SystemExit, match='does not match'):
        module.fetch_kronodroid()


@pytest.mark.parametrize('members', [['one.csv', 'two.csv'], ['notes.txt'], ['../escape.csv'], ['dir/real.csv']])
def test_fetch_refuses_an_unexpected_archive_layout(members, tmp_path, monkeypatch):
    module = load_fetch()
    with pytest.raises(SystemExit, match='unexpected archive layout'):
        module.csv_digest(io.BytesIO(zip_of(members)))


def test_fetch_enforces_the_decompressed_size_cap(tmp_path, monkeypatch):
    module = load_fetch()
    monkeypatch.setattr(module, 'CSV_CAP', 10)
    with pytest.raises(SystemExit, match='unexpected archive layout'):
        module.csv_digest(io.BytesIO(zip_of(['x.csv'], body=b'0' * 100)))


def test_fetch_does_not_download_without_the_approval_variable(tmp_path, monkeypatch):
    module = load_fetch()
    monkeypatch.setattr(module, 'KRONO_DIR', tmp_path)
    monkeypatch.setattr(module, 'recorded', lambda: {})
    monkeypatch.delenv('SHIELD_APK_DATA_DOWNLOAD_APPROVED', raising=False)
    monkeypatch.setattr(module.net, 'request', lambda *a, **k: pytest.fail('a download was attempted'))
    with pytest.raises(SystemExit, match='APPROVED'):
        module.fetch_kronodroid()
    assert list(tmp_path.iterdir()) == []


# ---- optional: needs the local zips (data-dependent) ------------------------------------------------------------------------------

ZIPS = [DATA / 'real_malware_v1.zip', DATA / 'real_legitimate_v1.zip']


@pytest.mark.skipif(not all(z.exists() for z in ZIPS), reason='data-dependent: KronoDroid zips are not under data/reference/apk_kronodroid/')
def test_every_recipe_column_exists_in_both_csvs_and_is_binary():
    for path in ZIPS:
        with zipfile.ZipFile(path) as archive_, archive_.open(path.stem + '.csv') as stream:
            reader = csv.reader(io.TextIOWrapper(stream, encoding='utf-8', newline=''))
            header = next(reader)
            assert header == RECORD['columns']
            positions = [header.index(n) for n in f2.NAMES]
            seen = set()
            for row in reader:
                seen.update(row[p] for p in positions)
            assert seen <= {'0', '1'}, path.name
