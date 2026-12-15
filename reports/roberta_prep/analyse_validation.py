"""Validation (development) only. Fixed weights, cached validation predictions."""
import ast, csv, hashlib, json, os, pathlib, sys, tempfile, zipfile, struct
ROOT=pathlib.Path('/Users/kiyo/scam-project'); OUT=ROOT/'reports/roberta_prep'
sys.dont_write_bytecode=True
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TLDEXTRACT_CACHE=tempfile.mkdtemp(prefix='roberta-tld-'))
def audit(event,args):
    if event in ('open','os.listdir','os.scandir') and args and isinstance(args[0],(str,bytes,os.PathLike)):
        p=os.path.abspath(os.fsdecode(args[0]))
        if '/data/real' in p or '/data/collected/' in p or pathlib.Path(p).name in ('eval_real.py','realguard.py'):
            raise PermissionError('Protected input denied')
    if event.startswith('socket.'): raise PermissionError('Network denied')
sys.addaudithook(audit)
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.metrics import log_loss, brier_score_loss, roc_auc_score, f1_score, recall_score
inspection=json.loads((OUT/'inspection.json').read_text())
run=pathlib.Path(inspection['extracted_directory'])/'roberta_len128_b64_20261117T121457883495Z'
meta=json.loads((run/'shield_meta.json').read_text())
assert meta['model_name']=='FacebookAI/roberta-base' and meta['best_epoch']==3
assert meta['textprep']=={'url_token':'<URL>','max_chars':2000} and meta['mask_version']=='v2'
assert meta['settings']==dict(epochs=3,batch=64,lr=3e-5,max_len=128,seed=42,warmup=.06,weight_decay=.01,grad_clip=1.,optimizer='AdamW',schedule='linear warmup + linear decay',aug=False,smoke=False,limit=None,score_held_out=False)
assert 'calibration' not in meta
# Inspect safetensors format without executing any candidate code or pickle.
with (run/'model/model.safetensors').open('rb') as f:
    length=struct.unpack('<Q',f.read(8))[0]; tensor_meta=json.loads(f.read(length))
tensors={k:v for k,v in tensor_meta.items() if k!='__metadata__'}
assert tensors['classifier.out_proj.weight']['shape']==[2,768]
assert tensors['roberta.embeddings.word_embeddings.weight']['shape']==[50265,768]
assert all(t['dtype']=='F32' for t in tensors.values())
package=ROOT/'data/kaggle_upload/relabel_v1'
# Project metadata columns only. No message text is printed, retained or scored.
df=pd.read_csv(package/'messages.csv',usecols=['text_hash','label','split','source','language','is_synthetic','provenance','dup_sources'],low_memory=False)
assert len(df)==49931 and df.text_hash.is_unique
assert df.source.value_counts().to_dict()==inspection['build_meta']['provenance']['messages.csv']['source']
assert inspection['build_meta']['pool_rows']==0
assert all(v['phone_derived_rows']==0 for v in inspection['build_meta']['provenance'].values())
origins=set()
for cell in df.dup_sources.dropna().astype(str):
    origins.update(cell.split('|'))
# Record only aggregate identifiers; source metadata must not contain private origins.
assert not any('phone' in s.lower() or 'collected' in s.lower() for s in origins | set(df.source))
sm=pd.read_csv(package/'split_map.csv',usecols=['text_hash','split'])
joined=df.merge(sm,on='text_hash',validate='one_to_one',suffixes=('','_map'))
assert len(joined)==len(df) and (joined.split==joined.split_map).all()
v=pd.read_csv(run/'predictions_val.csv')
assert v.text_hash.is_unique and set(v.split)=={'val'}
val=df[df.split=='val']; assert set(v.text_hash)==set(val.text_hash)
v=v.merge(val,on='text_hash',validate='one_to_one',suffixes=('','_data'))
assert len(v)==5267 and (v.label==v.label_data).all() and (v.split_data=='val').all()
y=v.label.to_numpy(dtype=int); raw=v.score.to_numpy(dtype=float)
assert set(y)=={0,1} and np.isfinite(raw).all() and ((raw>=0)&(raw<=1)).all()
en=(v.language=='english').to_numpy(); jobs=en & (v.source=='fake_job_postings').to_numpy()
assert en.sum()==5165 and jobs.sum()==2042 and y[jobs].sum()==56
# ZIP member hashes bind the on-disk corrected package to the upload archive.
archive=ROOT/'data/kaggle_upload/scam-shield-relabel-v1.zip'
archive_hash=hashlib.sha256(archive.read_bytes()).hexdigest(); archive_members={}
with zipfile.ZipFile(archive) as z:
    for name in inspection['build_meta']['csv_sha256'] | {'build_meta.json':''}:
        matches=[i for i in z.infolist() if pathlib.PurePosixPath(i.filename).name==name]
        assert len(matches)==1
        with z.open(matches[0]) as f:
            h=hashlib.sha256()
            for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
        expected=inspection['data_hashes'].get(name,inspection['build_meta']['csv_sha256'].get(name))
        assert h.hexdigest()==expected
        archive_members[name]=h.hexdigest()
# Extract ONLY the reviewed pure threshold function. No finetune/realguard import.
tree=ast.parse((ROOT/'src/finetune.py').read_text())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='thresholds')
namespace={'np':np,'f1_score':f1_score,'recall_score':recall_score}
exec(compile(ast.Module(body=[fn],type_ignores=[]),'thresholds-reviewed','exec'),namespace)
recreated=namespace['thresholds'](y,raw.astype(np.float32))
saved=(meta['threshold_suspicious'],meta['threshold_likely'])
assert np.allclose(recreated,saved,rtol=0,atol=2e-7)
z=np.log(np.clip(raw,1e-12,1-1e-12)/(1-np.clip(raw,1e-12,1-1e-12)))
def fit(mask):
    result=minimize_scalar(lambda t:log_loss(y[mask],expit(z[mask]/t)),bounds=(.05,20),method='bounded',options={'xatol':1e-6})
    assert result.success
    return float(result.x)
T=fit(en); Tall=fit(np.ones(len(y),bool)); cal=expit(z/T)
mapped=tuple(float(expit(np.log(t/(1-t))/T)) for t in saved)
def metrics(mask,p):
    yy=y[mask]; pp=p[mask]
    rows=[]
    for b in range(10):
        hit=(pp>=b/10)&((pp<(b+1)/10) if b<9 else (pp<=1))
        rows.append(dict(bin=f'{b/10:.1f}-{(b+1)/10:.1f}',n=int(hit.sum()),mean_score=float(pp[hit].mean()) if hit.any() else None,scam_rate=float(yy[hit].mean()) if hit.any() else None))
    return dict(n=int(mask.sum()),scam=int(yy.sum()),log_loss=float(log_loss(yy,pp)),brier=float(brier_score_loss(yy,pp)),auroc=float(roc_auc_score(yy,pp)),reliability=rows)
def binary(mask,p,t):
    yy=y[mask]; pred=p[mask]>=t
    tn=int(((yy==0)&~pred).sum()); fp=int(((yy==0)&pred).sum()); fn=int(((yy==1)&~pred).sum()); tp=int(((yy==1)&pred).sum())
    return dict(threshold=t,TN=tn,FP=fp,FN=fn,TP=tp,F1=float(f1_score(yy,pred)),recall=tp/(tp+fn),false_alarm_rate=fp/(fp+tn))
policies={}
for name,p,pair in [('saved_raw',raw,saved),('single_0.5',raw,(.5,.5)),('recommended_temperature_mapped',cal,mapped),('development_F1_0.5711837',raw,(.5711837,.5711837))]:
    policies[name]={}
    for slice_name,mask in [('english',en),('job_posts',jobs),('all_validation',np.ones(len(y),bool))]:
        levels=(p>=pair[0]).astype(int)+(p>=pair[1]).astype(int)
        policies[name][slice_name]={'suspicious_or_above':binary(mask,p,pair[0]),'likely':binary(mask,p,pair[1]),'verdict_counts':np.bincount(levels[mask],minlength=3).tolist()}
levels_raw=(raw>=saved[0]).astype(int)+(raw>=saved[1]).astype(int)
levels_cal=(cal>=mapped[0]).astype(int)+(cal>=mapped[1]).astype(int)
assert (levels_raw==levels_cal).all()
round_levels=(np.round(cal,3)>=round(mapped[0],3)).astype(int)+(np.round(cal,3)>=round(mapped[1],3)).astype(int)
refpath=ROOT/'models/finetune/muril_len128_20261106T224613Z/predictions_val.csv'
ref=pd.read_csv(refpath); ref=val.merge(ref,on='text_hash',validate='one_to_one',suffixes=('','_pred'))
assert len(ref)==5267 and (ref.label==ref.label_pred).all() and (ref.split_pred=='val').all()
rmask=ref.language=='english'; rr=ref.loc[rmask,'score'].to_numpy(); ry=ref.loc[rmask,'label'].to_numpy()
result=dict(label='validation (development)',score_source='cached Colab predictions_val.csv; no new weight inference',identity={'model_name':meta['model_name'],'git_commit':meta['git_commit'],'settings':meta['settings'],'tensor_count':len(tensors),'all_tensor_dtypes':'F32'},family_data_verdict='No phone-derived or collected origins in the hash-matched corrected upload; metadata and source counts agree. No comparison to private phone text was performed.',archive_sha256=archive_hash,archive_member_sha256=archive_members,temperature_english=T,temperature_all_validation=Tall,recreated_thresholds=recreated,recommended_calibrated_thresholds=mapped,meter_ends_english=[float(expit(np.percentile(z[en]/T,q))) for q in (1,99)],calibration={name:{'raw':metrics(mask,raw),'temperature_english':metrics(mask,cal)} for name,mask in [('english',en),('job_posts',jobs),('all_validation',np.ones(len(y),bool))]},policies=policies,rounded_level_changes=int((round_levels!=levels_raw).sum()),reference_muril_english={'F1_0.5':float(f1_score(ry,rr>=.5)),'AUROC':float(roc_auc_score(ry,rr))},source_language_counts=v.groupby(['source','language']).size().to_dict().__str__())
(OUT/'validation_development.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ('label','identity','family_data_verdict','temperature_english','temperature_all_validation','recommended_calibrated_thresholds','rounded_level_changes','reference_muril_english')},indent=2))
print('English/raw', {k:v for k,v in metrics(en,raw).items() if k!='reliability'})
print('English/calibrated', {k:v for k,v in metrics(en,cal).items() if k!='reliability'})
print(json.dumps(policies,indent=2))
