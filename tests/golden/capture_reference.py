"""Capture a selected checkout offline; never refresh a reference from current code implicitly."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

BASE_COMMIT = 'b5053091c5a7b337974a70d7167421b7a19ac13b'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def deny_external_access(source):
    protected = [str(root / 'data' / 'real') for root in (source, Path(__file__).resolve().parents[2])]

    def guard(event, args):
        if event in {'socket.connect', 'socket.sendto', 'socket.getaddrinfo',
                     'socket.gethostbyname', 'socket.gethostbyaddr'}:
            raise AssertionError('Golden capture must not use the network')
        if event in {'open', 'os.listdir', 'os.scandir'} and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.abspath(os.fsdecode(args[0]))
            if any(path == root or path.startswith(root + os.sep) for root in protected):
                raise AssertionError('Protected path access denied')

    sys.addaudithook(guard)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', required=True, type=Path)
    parser.add_argument('--previous-reference', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    source = args.source_root.resolve()
    commit = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    assert commit == BASE_COMMIT, 'Reference capture must use the pre-email commit'
    assert not subprocess.check_output(['git', '-C', str(source), 'diff', '--', 'src', 'tests', 'docs/demo'], text=True)
    deny_external_access(source)
    os.chdir(source)
    sys.path[:0] = [str(source / 'src'), str(source / 'tests')]
    import shield
    import email_golden
    import test_contracts
    import test_demo
    from shield import config

    assert Path(shield.__file__).resolve() == source / 'src/shield/__init__.py'
    assert Path(test_contracts.__file__).resolve() == source / 'tests/test_contracts.py'
    assert Path(test_demo.__file__).resolve() == source / 'tests/test_demo.py'
    print(f'Capture commit: {commit}; shield.__file__: {shield.__file__}', flush=True)
    email_golden.install_capture()
    for cap in (False, True):
        _, failures, _ = test_contracts.run(cap)
        assert not any(failures.values()), 'Original contract assertions failed'
    entries, rows = test_demo.run()
    assert not test_demo.set_problems(entries)
    assert not any(test_demo.level_problem(row) for row in rows)
    assert not test_demo.rule_problems(rows)

    head = 'baseline' if os.environ.get('SHIELD_TEXT_HEAD') == 'baseline' else 'default'
    previous = json.loads(args.previous_reference.read_text())
    assert previous['base_commit'] == commit
    normalised = email_golden.compact(email_golden.cases)
    raw, consistency = {}, {}
    # Only for proving compatibility with the old raw hashes, never for new hashing.
    ages = [f'updated {n} h ago' for n in range(48)] + [f'updated {n} days ago' for n in range(2, 366)]
    for group, captured in email_golden.cases.items():
        captured_rows = captured if group == 'demo' else captured['rows']
        expected = previous['heads'][head][group]
        assert [row[:-1] for row in captured_rows] == [row[:-1] for row in expected['rows']]
        counts = {} if group == 'demo' else captured['counts']
        assert counts == expected['counts']
        raw_rows, changed = [], []
        for row, old in zip(captured_rows, expected['rows'], strict=True):
            data = canonical(row[-1])
            digest = hashlib.sha256(data).hexdigest()
            raw_rows.append(row[:-1] + [digest])
            if digest != old[-1]:
                text = data.decode('utf-8')
                assert email_golden.RELATIVE_AGE.search(text), f'Unexplained raw change: {group}/{row[:-1]}'
                restored = [age for age in ages if hashlib.sha256(
                    email_golden.RELATIVE_AGE.sub(lambda _: age, text).encode('utf-8')).hexdigest() == old[-1]]
                assert restored, f'Raw change is not age-only: {group}/{row[:-1]}'
                changed.append(row[:-1])
        raw[group] = {'counts': counts, 'rows': raw_rows}
        consistency[group] = {'cases': len(raw_rows), 'raw_identical': len(raw_rows) - len(changed),
                              'raw_different': len(changed), 'age_only_proven': len(changed), 'changed_ids': changed}
    assert sum(len(group['rows']) for group in normalised.values()) == 775
    result = {'base_commit': commit, 'head': head, 'shield_file': shield.__file__,
              'harness_sha256': hashlib.sha256(Path(email_golden.__file__).read_bytes()).hexdigest(),
              'source_capture_sha256': hashlib.sha256(canonical(email_golden.cases)).hexdigest(),
              'model_versions': config.model_versions(), 'normalised': normalised, 'raw': raw,
              'previous_reference_consistency': consistency}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'head': head, 'old_reference_consistency': consistency}), flush=True)


if __name__ == '__main__':
    main()
