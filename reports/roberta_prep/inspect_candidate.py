"""Isolated standard-library identity/provenance inspection. No model execution."""
import csv, hashlib, json, os, pathlib, stat, sys, tempfile, zipfile
from collections import Counter
csv.field_size_limit(sys.maxsize)
ROOT = pathlib.Path('/Users/kiyo/scam-project')
OUT = ROOT / 'reports/roberta_prep'
ZIP = pathlib.Path('/Users/kiyo/Downloads/roberta_len128_b64_20261117T121457883495Z.zip')
def audit(event, args):
    if event in ('open', 'os.listdir', 'os.scandir') and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if '/data/real' in p or p.endswith('/eval_real.py') or '/data/collected/' in p:
            raise PermissionError('Protected input denied')
    if event.startswith('socket.'):
        raise PermissionError('Network denied')
sys.addaudithook(audit)
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()
assert sha(ZIP)=='3dae9e4bdde048f183e98c534d7d7849b0a06f3a2d8f73c92ce388c575fa0ef6'
target=pathlib.Path(tempfile.mkdtemp(prefix='roberta-prep-'))
files=[]
with zipfile.ZipFile(ZIP) as z:
    for i in z.infolist():
        p=pathlib.PurePosixPath(i.filename)
        assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(i.external_attr>>16)
        if i.is_dir(): continue
        dest=target / p
        dest.parent.mkdir(parents=True,exist_ok=True)
        with z.open(i) as source, dest.open('wb') as sink:
            import shutil
            shutil.copyfileobj(source,sink)
        files.append(dict(path=str(p),bytes=i.file_size,sha256=sha(dest)))
package=ROOT/'data/kaggle_upload/relabel_v1'
expected={'messages.csv':'d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07','split_map.csv':'8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c','build_meta.json':'5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5'}
hashes={n:sha(package/n) for n in expected}
assert hashes==expected
meta=json.loads((package/'build_meta.json').read_text())
with (package/'messages.csv').open() as f:
    reader=csv.DictReader(f); columns=reader.fieldnames
    safe=[k for k in ('source','dataset','lang','language','is_synthetic','provenance','split') if k in columns]
    counts={k:Counter() for k in safe}; count=0
    for row in reader:
        count+=1
        for k in safe: counts[k][row[k]]+=1
result={'zip_sha256':sha(ZIP),'extracted_directory':str(target),'candidate_files':files,'data_hashes':hashes,'rows':count,'columns':columns,'counts':counts,'build_meta':meta}
(OUT/'inspection.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
