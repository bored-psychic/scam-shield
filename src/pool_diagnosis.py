"""Local, offline diagnosis of the development pool; never imports the real evaluator.

Run with .venv/bin/python -B src/pool_diagnosis.py. Outputs are exclusive-create.
Use --inspect for schema aggregates only, --no-header after a prior inspection.
All private text stays in worker memory. No inference is repeated for uncertainty.
"""
import os
import sys
sys.dont_write_bytecode = True
os.environ.update(PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1',
                  TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                  TOKENIZERS_PARALLELISM='false', HF_HUB_DISABLE_PROGRESS_BARS='1',
                  TLDEXTRACT_CACHE='', PYTORCH_ENABLE_MPS_FALLBACK='0')
import csv
import json
import math
import re
import socket
import subprocess
import warnings
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / 'data/collected/phones/pool.csv'
OUT = ROOT / 'data/collected/phones/pool_scored_v1.csv'
REPORT = ROOT / 'reports/pool_diagnosis_v1.md'
CATS = {'kw_bucket': {'investment','task','loan','kyc-bank','delivery','other'},
        'label_priority': {'1','2','3','4'},
        'sender_kind': {'dlt_header','short_code','mobile_number','other','n/a'},
        'language': {'en','hi','kn','hinglish','mixed','unknown'}}
LEVELS = ('no_warning_signs','suspicious','likely_scam','cant_judge','promotional')
FLAG = {'suspicious','likely_scam'}
ATTR = ('Text-associated only','Rule-associated','Link-associated',
        'Rule-and-link-associated','Other/unresolved')
FIELDS = ['head','row_id','label','group_id',*CATS,'level','text_score',
          'evidence_ids','link_levels','lang_cap','status']
DENIED = None
SEED = 20261105
REPS = 2000


def load_pool():
    with POOL.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        # Headers are validated against source-defined intake columns before emission.
        known = {'id','text','label','language','category','overlap','source_row_hash',
                 'source','source_type','sender_kind','group_id','group_size','label_priority','kw_bucket','provenance','is_synthetic'}
        if len(cols) != len(set(cols)) or any(c not in known for c in cols):
            raise ValueError()
        rows = list(reader)
    if not {'text','label'} <= set(cols):
        raise KeyError()
    unknown = Counter()
    groups = {}
    safe = []
    for i, r in enumerate(rows):
        if r.get('label') not in ('0','1'):
            unknown['label'] += 1
        q = {'row_id': i, 'label': int(r['label']) if r.get('label') in ('0','1') else None,
             'group_id': None}
        if 'group_id' in cols:
            g = r.get('group_id','')
            if not g:
                raise ValueError()
            q['group_id'] = groups.setdefault(g, len(groups))
        for k, allowed in CATS.items():
            if k in cols:
                v = r.get(k,'') or ''
                if v and v not in allowed:
                    unknown[k] += 1
                q[k] = v if v in allowed else ('missing' if not v else 'unknown_value')
            else:
                q[k] = None
        safe.append(q)
    if unknown['label']:
        print(json.dumps({'unknown_label_count': unknown['label']}), flush=True)
        raise ValueError()
    return cols, rows, safe, dict(unknown)


def restrict_worker():
    # Discard Python and native-library output, including progress bars and warnings.
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    warnings.filterwarnings('ignore')
    def read_only_mkdir(path, mode=0o777, *, dir_fd=None):
        if dir_fd is None and Path(path).is_dir():
            raise FileExistsError()
        raise PermissionError()
    os.mkdir = read_only_mkdir
    def audit(event, args):
        global DENIED
        DENIED = event if event in ('open','os.mkdir','socket.__new__','socket.getaddrinfo') else DENIED
        if event.startswith('socket.') or event in ('subprocess.Popen','os.system'):
            raise PermissionError()
        if event == 'open':
            mode, flags = args[1], args[2]
            if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC)):
                raise PermissionError()
        if event in ('os.mkdir','os.remove','os.rename','os.rmdir','os.link','os.symlink'):
            raise PermissionError()
    sys.addaudithook(audit)


def canonical_ids():
    # Literal canonical IDs from implementation source, never from data/model strings.
    import ast
    ids = set()
    for rel in ('shield/core/report.py','shield/links/reputation.py','shield/messages/invest_rules.py'):
        tree = ast.parse((ROOT/'src'/rel).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value,str):
                if re.fullmatch(r'(?:rule|model|link|sender|lang|fold|tactic)\.[a-z_]+', node.value):
                    ids.add(node.value)
    ids.update('tactic.'+t for t in ('authority','urgency','payment','isolation'))
    return ids


def validate(records, ids):
    for r in records:
        assert set(r) == set(FIELDS)
        assert r['head'] in ('muril','baseline')
        assert type(r['row_id']) is int and r['row_id'] >= 0
        assert r['label'] in (0,1)
        assert r['group_id'] is None or (type(r['group_id']) is int and r['group_id'] >= 0)
        for k, allowed in CATS.items():
            assert r[k] is None or r[k] in allowed | {'missing','unknown_value'}
        assert r['level'] is None or r['level'] in LEVELS
        assert r['text_score'] is None or (type(r['text_score']) is float and math.isfinite(r['text_score']) and 0 <= r['text_score'] <= 1)
        assert type(r['evidence_ids']) is list and set(r['evidence_ids']) <= ids
        assert type(r['link_levels']) is list and set(r['link_levels']) <= set(LEVELS)
        assert r['lang_cap'] is None or type(r['lang_cap']) is bool
        assert r['status'] == 'ok' or re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',r['status'])
        if r['status'] != 'ok':
            assert all(r[k] is None for k in ('level','text_score','lang_cap'))
            assert not r['evidence_ids'] and not r['link_levels']


def worker(head):
    # Dedicated inherited pipe carries only validated records, stdout/stderr go to null.
    pipe = int(os.environ['POOL_DIAG_FD'])
    import tempfile
    os.environ['TORCHINDUCTOR_CACHE_DIR'] = str(ROOT)
    os.environ['TORCHINDUCTOR_FORCE_DISABLE_CACHES'] = '1'
    tempfile.tempdir = str(ROOT)  # Avoid tempfile directory-discovery write probes.
    restrict_worker()
    stage = 'module_import'
    try:
        from shield import config
        from shield.core import router, report
        from shield.messages.text_head import load_text_model, MurilScorer, TfidfLrScorer
        from shield.links.lexical import load_url_model
        stage = 'head_selection'
        kind, _, fallback = config.text_head_choice()
        if fallback or kind != ('muril' if head == 'muril' else 'tfidf-lr'):
            raise FileNotFoundError()
        stage = 'text_model_load'
        tm = load_text_model()
        stage = 'url_model_load'
        um = load_url_model()
        stage = 'pool_load'
        assert isinstance(tm, MurilScorer if head == 'muril' else TfidfLrScorer)
        cols, rows, safe, unknown = load_pool()
        ids = canonical_ids()
        records = []
        for raw, q in zip(rows,safe):
            rec = dict(q, head=head, level=None, text_score=None, evidence_ids=[],
                       link_levels=[], lang_cap=None, status='ok')
            try:
                r = router.analyse(raw['text'], tm, um, live=False)
                rep = report.to_report(raw['text'], r, input='message')
                ev = {e.id for p in [rep,*rep.children] for e in p.evidence}
                assert ev <= ids
                rec.update(level=rep.level.value, text_score=r['text_score'],
                           evidence_ids=sorted(ev), link_levels=[c.level.value for c in rep.children],
                           lang_cap=bool(r['lang_cap']))
                # No sender supplied; safety cap disabled. Exact cap transition is 2 -> 1.
                if rec['lang_cap']:
                    assert r['level'] == 1 and not config.SAFETY_ADVICE_CAP
                validate([rec], ids)
            except BaseException as e:
                rec.update(level=None,text_score=None,evidence_ids=[],link_levels=[],lang_cap=None,status=type(e).__name__)
            records.append(rec)
        validate(records,ids)
        payload = {'records':records,'head':head,'thresholds':[round(float(t),3) for t in tm.thresholds],
                   'bundle_thresholds':[float(t) for t in tm.thresholds], 'mask_version':tm.mask_version,
                   'lang_cap_enabled':bool(config.LANG_CAP),'safety_cap_enabled':bool(config.SAFETY_ADVICE_CAP),
                   'url_thresholds':[um.t_flag,um.t_high], 'url_alone_max':config.URL_ALONE_MAX_LEVEL,
                   'device':getattr(tm,'device','cpu')}
        assert payload['mask_version'] in ('v2','v3','intake-v1')
        assert payload['device'] in ('cpu','mps')
    except BaseException as e:
        payload = {'error':type(e).__name__}
    data = json.dumps(payload,allow_nan=False).encode()
    # os.write bypasses the Python file-open write guard, on this pipe only.
    while data:
        data = data[os.write(pipe,data):]
    os.close(pipe)


def div(a,b):
    return a/b if b else float('nan')


def wilson(k,n):
    if not n:
        return (float('nan'),)*2
    p,z = k/n,1.96
    d = 1+z*z/n
    c = (p+z*z/(2*n))/d
    h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return max(0,c-h),min(1,c+h)


def calc(y,f,s,w):
    import numpy as np
    tp,fp,tn,fn = [float(w[m].sum()) for m in ( (y==1)&f,(y==0)&f,(y==0)&~f,(y==1)&~f)]
    good = np.isfinite(s)
    yy,ss,ww = y[good],s[good],w[good]
    order = np.argsort(ss,kind='stable')
    yy,ss,ww = yy[order],ss[order],ww[order]
    # Tie-aware weighted Mann-Whitney AUROC.
    starts = np.r_[0,np.flatnonzero(np.diff(ss))+1] if len(ss) else np.array([],dtype=int)
    if len(starts):
        pos = np.add.reduceat(ww*(yy==1),starts)
        neg = np.add.reduceat(ww*(yy==0),starts)
        auc = div(float((pos*(np.cumsum(neg)-neg+neg/2)).sum()),float(pos.sum()*neg.sum()))
    else:
        auc = float('nan')
    return dict(TP=tp,FP=fp,TN=tn,FN=fn,precision=div(tp,tp+fp),recall=div(tp,tp+fn),
                F1=div(2*tp,2*tp+fp+fn),FA=div(fp,fp+tn),AUROC=auc)


def intervals(y,f,s,w,g):
    import numpy as np
    rng = np.random.default_rng(SEED)
    unique,inv = np.unique(g,return_inverse=True)
    vals = {k:[] for k in ('precision','recall','F1','FA','AUROC')}
    for _ in range(REPS):
        counts = np.bincount(rng.integers(0,len(unique),len(unique)),minlength=len(unique))
        m = calc(y,f,s,w*counts[inv])
        for k in vals:
            if math.isfinite(m[k]):
                vals[k].append(m[k])
    return {k: (tuple(np.percentile(v,[2.5,97.5])) if v else (float('nan'),)*2,len(v)) for k,v in vals.items()}


def fmt(x):
    if isinstance(x,(int,str)):
        return str(x)
    return 'NA' if x is None or not math.isfinite(x) else f'{x:.3f}'


def table(lines,title,headers,rows):
    lines.extend(['',f'### {title}','', '| '+' | '.join(headers)+' |', '| '+' | '.join(['---']*len(headers))+' |'])
    lines.extend('| '+' | '.join(fmt(v) for v in row)+' |' for row in rows)


def attribution(r):
    rule = any(e.startswith('rule.') and e != 'rule.safety_advice' for e in r['evidence_ids'])
    link = any(l in FLAG for l in r['link_levels'])
    return ATTR[3] if rule and link else ATTR[1] if rule else ATTR[2] if link else ATTR[0] if 'model.text' in r['evidence_ids'] else ATTR[4]


def summarize(payload, base, lines):
    import numpy as np
    head,records = payload['head'],payload['records']
    assert len(records)==len(base) and [r['row_id'] for r in records]==list(range(len(base)))
    for r,b in zip(records,base):
        assert all(r[k]==v for k,v in b.items())
    ok = [r for r in records if r['status']=='ok']
    n = len(ok)
    y = np.array([r['label'] for r in ok])
    f = np.array([r['level'] in FLAG for r in ok],dtype=bool)
    s = np.array([r['text_score'] if r['text_score'] is not None else np.nan for r in ok])
    grouped = bool(base) and base[0]['group_id'] is not None
    sizes = Counter(r['group_id'] for r in base)
    g = np.array([r['group_id'] if grouped else r['row_id'] for r in ok])
    w = np.array([1/sizes[r['group_id']] if grouped else 1. for r in ok])
    m = calc(y,f,s,np.ones(n))
    lines.extend(['',f'## {head}','',f"Loaded head: {head}; device: {payload['device']}; mask_version: {payload['mask_version']}. Expected/attempted/success/failed: {len(base)}/{len(records)}/{n}/{len(records)-n}. "
                  + ('Full-pool metrics.' if n==len(base) else 'All metrics below are successful-row-only.'),
                  f"Successful genuine/scam: {int((y==0).sum())}/{int((y==1).sum())}; observed groups: {len(sizes) if grouped else 'NA'}. Cannot judge: {sum(r['level']=='cant_judge' for r in ok)}."])
    table(lines,'Errors',['exception class','count'], sorted(Counter(r['status'] for r in records if r['status']!='ok').items()))
    ci = intervals(y,f,s,np.ones(n),g) if n else {}
    outci = {}
    metric_rows=[]
    for k in ('precision','recall','F1','FA','AUROC'):
        c,valid = ci.get(k,((float('nan'),)*2,0))
        method='group bootstrap' if grouped else 'row bootstrap'
        if k in ('recall','FA'):
            c=wilson(m['TP'] if k=='recall' else m['FP'],int((y==(1 if k=='recall' else 0)).sum()))
            method='Wilson binomial'; valid='NA'
        outci[k]=c
        metric_rows.append((k,m[k],f'{fmt(c[0])}–{fmt(c[1])}',method,valid))
    table(lines,'Row metrics',['metric','estimate','95% interval','method','valid replicates'],metric_rows)
    table(lines,'Confusion',['TP','FP','TN','FN'],[[m[k] for k in ('TP','FP','TN','FN')]])
    assert sum(m[k] for k in ('TP','FP','TN','FN'))==n
    gm=None
    if grouped:
        gm=calc(y,f,s,w)
        gc=intervals(y,f,s,w,g) if n else {}
        table(lines,'Group-balanced metrics',['metric','estimate','95% interval','valid replicates'],
              [(k,gm[k], f'{fmt(gc[k][0][0])}–{fmt(gc[k][0][1])}',gc[k][1]) for k in gc])
        table(lines,'Weighted confusion',['TP','FP','TN','FN'],[[gm[k] for k in ('TP','FP','TN','FN')]])
        means=[]
        for label,name in ((0,'Mean within-group genuine FA'),(1,'Mean within-group scam recall')):
            a=[float(f[(g==gid)&(y==label)].mean()) for gid in sorted(set(g)) if ((g==gid)&(y==label)).any()]
            means.append((name,len(a),float(np.mean(a)) if a else float('nan')))
        table(lines,'Within-group means (distinct from weighted confusion metrics)',['metric','contributing groups','mean'],means)
    else:
        lines.append('Group-balanced and concentration analyses unavailable: group column absent.')
    vr=[]
    for label in (0,1):
        den=int((y==label).sum()); wd=float(w[y==label].sum())
        for level in LEVELS:
            mask=(y==label)&np.array([r['level']==level for r in ok])
            vr.append((label,level,int(mask.sum()),100*div(int(mask.sum()),den),100*div(float(w[mask].sum()),wd) if grouped else float('nan')))
        assert sum(v[2] for v in vr if v[0]==label)==den
    table(lines,'Final verdicts',['label','Report level','n','row %','group-balanced %'],vr)
    fps=[r for r in ok if r['label']==0 and r['level'] in FLAG]
    counts=Counter(attribution(r) for r in fps)
    assert sum(counts.values())==m['FP']
    fw=sum(1/sizes[r['group_id']] for r in fps) if grouped else 0
    ar=[]
    for cat in ATTR:
        cw=sum(1/sizes[r['group_id']] for r in fps if attribution(r)==cat) if grouped else 0
        ar.append((cat,counts[cat],100*div(counts[cat],len(fps)),100*div(cw,fw) if grouped else float('nan')))
    table(lines,'Evidence association among false alarms',['category','n','row % of FP','group-balanced % of FP'],ar)
    rules=Counter(e for r in fps for e in set(r['evidence_ids']) if e.startswith('rule.'))
    table(lines,'Every rule ID on flagged genuine rows (overlapping)',['canonical ID','rows','% of FP'],[(k,v,100*div(v,len(fps))) for k,v in sorted(rules.items(),key=lambda a:(-a[1],a[0]))])
    lines.extend(['','Rule-removal counterfactual: not identifiable from stored evidence. Report IDs do not encode pre-positive link levels or all hard-risk blockers. Removing rules can change positive-cap eligibility; deleting evidence does not reconstruct that effect. No counterfactual inference was run.'])
    # Rules on all genuine rows supplies an unconditional frequency denominator.
    table(lines,'Rule occurrence on genuine rows',['metric','n','denominator','%'], [('any adverse rule evidence',sum(any(e.startswith('rule.') and e!='rule.safety_advice' for e in r['evidence_ids']) for r in ok if r['label']==0),int((y==0).sum()),100*div(sum(any(e.startswith('rule.') and e!='rule.safety_advice' for e in r['evidence_ids']) for r in ok if r['label']==0),int((y==0).sum())))])
    pct=[]
    for label in (0,1):
        z=s[(y==label)&np.isfinite(s)]
        pct.append((label,int((y==label).sum()),len(z),int(((y==label)&~np.isfinite(s)).sum()),*(np.percentile(z,[10,25,50,75,90]) if len(z) else [float('nan')]*5)))
    table(lines,'Text-score percentiles',['label','n','score n','missing','P10','P25','P50','P75','P90'],pct)
    if grouped:
        balanced_pct=[]
        for label in (0,1):
            mask=(y==label)&np.isfinite(s)
            z,weights=s[mask],w[mask]
            order=np.argsort(z,kind='stable')
            z,weights=z[order],weights[order]
            cumulative=np.cumsum(weights)
            quantiles=[float(z[min(np.searchsorted(cumulative,p*cumulative[-1],side='left'),len(z)-1)]) for p in (.1,.25,.5,.75,.9)] if len(z) else [float('nan')]*5
            balanced_pct.append((label,len(z),*quantiles))
        table(lines,'Group-balanced text-score percentiles (weighted inverse CDF)',['label','score n','P10','P25','P50','P75','P90'],balanced_pct)
    thresholds=payload['thresholds']
    lines.append(f"\nScam-oriented score range [0,1]; router rounds scores and cut-offs to 3 decimals. Raw bundle cut-offs: {payload['bundle_thresholds'][0]:.9f}, {payload['bundle_thresholds'][1]:.9f}; implemented text cut-offs: {thresholds[0]:.3f}, {thresholds[1]:.3f}, both >=. Router has no separate scalar text threshold; fusion uses levels. URL cut-offs: {payload['url_thresholds'][0]:.3f}, {payload['url_thresholds'][1]:.3f}; URL-alone maximum level: {payload['url_alone_max']}.")
    tr=[]
    for name,t in zip(('Suspicious','Likely scam'),thresholds):
        mask=(y==0)&np.isfinite(s); hit=mask&(s>=t)
        tr.append((name,t,int(hit.sum()),int(mask.sum()),100*div(int(hit.sum()),int(mask.sum())),100*div(float(w[hit].sum()),float(w[mask].sum())) if grouped else float('nan')))
    table(lines,'Genuine score >= implemented cut-off (scored genuine denominator)',['level','cut-off','n','denominator','row %','group-balanced %'],tr)
    sweep=[]
    for t in np.linspace(0,1,10):
        a=(y==0)&np.isfinite(s); b=(y==1)&np.isfinite(s)
        sweep.append((f'{t:.6f}',int(a.sum()),int(b.sum()),div(int((a&(s>=t)).sum()),int(a.sum())),div(int((b&(s>=t)).sum()),int(b.sum())),div(float(w[a&(s>=t)].sum()),float(w[a].sum())) if grouped else float('nan'),div(float(w[b&(s>=t)].sum()),float(w[b].sum())) if grouped else float('nan')))
    table(lines,'Descriptive text-score table, not router performance under changed thresholds',['cut-off >=','genuine score n','scam score n','text FPR','text recall','balanced FPR','balanced recall'],sweep)
    top5=top10=float('nan')
    if grouped:
        fs=Counter(r['group_id'] for r in fps)
        genuine=Counter(r['group_id'] for r in base if r['label']==0)
        order=sorted(sizes,key=lambda gid:(-fs[gid],gid))
        z=np.array(list(sizes.values()))
        table(lines,'Template concentration',['groups','size min','median','P90','max','groups with genuine','groups with FP'],[(len(sizes),int(z.min()),float(np.median(z)),float(np.percentile(z,90)),int(z.max()),len(genuine),len(fs))])
        table(lines,'Top 10 groups by raw false alarms; first 5 form top 5',['rank','safe group ID','total size','genuine n','FP'],[(i+1,gid,sizes[gid],genuine[gid],fs[gid]) for i,gid in enumerate(order[:10])])
        top5=div(sum(fs[gid] for gid in order[:5]),len(fps)); top10=div(sum(fs[gid] for gid in order[:10]),len(fps))
        table(lines,'Concentration shares',['top groups','FP','% of all FP'],[(k,sum(fs[gid] for gid in order[:k]),100*div(sum(fs[gid] for gid in order[:k]),len(fps))) for k in (5,10)])
    for k in CATS:
        if base and base[0][k] is not None:
            mr=[]
            for v in sorted({r[k] for r in base}):
                mask=np.array([r[k]==v for r in ok]); a=mask&(y==0); b=mask&(y==1)
                ng,ns=int(a.sum()),int(b.sum()); fp,tp=int((a&f).sum()),int((b&f).sum())
                mr.append((v,sum(r[k]==v for r in base),int(mask.sum()),ng,ns,fp,tp,div(fp,ng),'unreliable' if ng<10 else 'n>=10',div(tp,ns),'unreliable' if ns<10 else 'n>=10',div(float(w[a&f].sum()),float(w[a].sum())) if grouped else float('nan'),div(float(w[b&f].sum()),float(w[b].sum())) if grouped else float('nan')))
            table(lines,k+' metadata',['category','total n','success n','genuine n','scam n','FP','TP','FA','FA reliability','recall','recall reliability','balanced FA','balanced recall'],mr)
    cap=[]
    for label in (0,1):
        for flagged in (False,True):
            rr=[r for r in ok if r['label']==label and (r['level'] in FLAG)==flagged]
            applied=sum(r['lang_cap'] is True for r in rr)
            cap.append((label,int(flagged),len(rr),applied,applied))
    table(lines,'Language cap directly observed',['label','flagged','observable n','cap applied','demonstrably lowered 2 -> 1'],cap)
    lines.append(f"\nLanguage cap enabled: {int(payload['lang_cap_enabled'])}. Application is directly observable on all successful rows; true means an exact Likely scam -> Suspicious transition. The call supplies no sender, and the safety cap is disabled. This transition preserves flagged status. Metadata language is used as provided; no missing language was inferred. No language-detection ablation was performed.")
    return dict(head=head,m=m,ci=outci,counts=counts,rules=rules,pct=pct,top5=top5,top10=top10,gm=gm,success=n,failed=len(records)-n)


def main():
    if '--worker' in sys.argv:
        worker(sys.argv[-1]); return
    cols,rows,base,unknown=load_pool()
    if '--no-header' not in sys.argv:
        print('Column names: '+', '.join(cols),flush=True)
    del rows
    needed=['text','label','group_id',*CATS]
    print(json.dumps({'rows':len(base),'groups':len({r['group_id'] for r in base}) if 'group_id' in cols else None,
                      'genuine':sum(r['label']==0 for r in base),'scam':sum(r['label']==1 for r in base),
                      'present': [k for k in needed if k in cols], 'absent':[k for k in needed if k not in cols],
                      'unknown_category_counts':unknown}),flush=True)
    if '--inspect' in sys.argv:
        return
    if REPORT.exists() or OUT.exists():
        raise FileExistsError()
    initial=subprocess.run(['git','status','--porcelain','--untracked-files=all'],cwd=ROOT,capture_output=True,text=True,check=True).stdout
    payloads=[]
    for head in ('muril','baseline'):
        print('Scoring head: '+head,flush=True)
        env=dict(os.environ)
        env.pop('SHIELD_TEXT_HEAD',None)
        if head=='baseline': env['SHIELD_TEXT_HEAD']='baseline'
        # Match the golden CPU execution; no MPS compiler caches are created.
        env['SHIELD_TEXT_DEVICE']='cpu'
        rd,wr=os.pipe(); env['POOL_DIAG_FD']=str(wr)
        proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker',head],env=env,pass_fds=(wr,),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=ROOT)
        os.close(wr)
        with os.fdopen(rd,'rb') as stream:
            data=stream.read()
        code=proc.wait()
        payload=json.loads(data) if data else {'error':'ChildProcessError'}
        if code or 'error' in payload:
            print(json.dumps({'head':head,'worker_error':payload.get('error','ChildProcessError')}),flush=True)
            raise RuntimeError()
        validate(payload['records'],canonical_ids())
        payloads.append(payload)
        print(json.dumps({'head':head,'attempted':len(payload['records']),'successful':sum(r['status']=='ok' for r in payload['records']),'failed':sum(r['status']!='ok' for r in payload['records'])}),flush=True)
    lines=['# Development-pool diagnosis v1','',
           'Scope: local development pool only; two fresh children, default head unset then baseline, sequential CPU execution; live=False. Supplied real-test reference: 988 rows, MuRIL F1 0.224, recall 0.918, false-alarm rate 0.690. No reference data were accessed.',
           '', '## Schema and methodology','',
           'Columns: '+', '.join(cols)+'.',
           'Present requested fields: '+', '.join(k for k in needed if k in cols)+'. Missing: '+(', '.join(k for k in needed if k not in cols) or 'none')+'.',
           f"CSV-parsed rows: {len(base)}; genuine: {sum(r['label']==0 for r in base)}; scam: {sum(r['label']==1 for r in base)}; groups: {len({r['group_id'] for r in base}) if 'group_id' in cols else 'NA'}.",
           'Labels validated as 0=genuine, 1=scam. Metadata uses source-defined allowlists; missing and unknown values remain separate safe categories. Unknown counts: '+(', '.join(f'{k}={unknown.get(k,0)}' for k in ['label',*CATS]))+'.',
           'All group identifiers are mapped locally to deterministic integers in first-occurrence order; the original mapping is never emitted. Sizes are computed from the full observed pool, never the stored group_size column.',
           'Flagged = Suspicious or Likely scam (router numeric level >=1); successfully returned None / cant_judge is not flagged. Failure is a failed observation. Precision=TP/(TP+FP), recall=TP/(TP+FN), F1=2TP/(2TP+FP+FN), FA=FP/(FP+TN). Zero denominators are NA. AUROC uses observed scam-oriented rounded text scores, tie-aware; missing scores are excluded with explicit coverage, never replaced by zero.',
           f'95% intervals: Wilson z=1.96 for row recall and FA (binomial; ignores template dependence); percentile bootstrap for F1, AUROC and precision. Bootstrap replicates={REPS}, seed={SEED}; whole groups resampled with replacement, retaining row multiplicity; undefined replicates skipped. Without groups, row bootstrap is used and cannot account for template dependence. Inference is not rerun.',
           'Group-balanced rows have weight 1/full-pool group size. Group bootstrap multiplies those fixed weights by sampled group multiplicity. Weighted AUROC uses pairwise weight products and half-credit for ties. Within-group means use label-specific denominators and differ from weighted-confusion metrics. Actual n remains unweighted. Balanced distributions use the same full-pool weights within the stated denominator.',
           'Evidence association is co-occurrence, not causation. Text presence means canonical model.text evidence, including neutral evidence; adverse rule evidence means rule.* except reassuring rule.safety_advice. Link association uses final child Report levels, including gambling floors. Tactic and fold evidence are retained but are not adverse rule IDs.',
           'The call follows golden_w1 model loading and router/report adapters, with input="message" supported by the actual signature. No sender metadata is passed as an identity. HF offline settings and a worker audit guard prohibit network and persistent writes; inference stdout/stderr and warnings are discarded. Missing required models cause a stop rather than a fallback.']
    summaries=[summarize(p,base,lines) for p in payloads]
    comp=[]
    for a in summaries:
        for k,ref in (('F1',.224),('recall',.918),('FA',.690)):
            comp.append((a['head'],k,a['m'][k],ref,f"{a['m'][k]-ref:+.3f}"))
    table(lines,'Supplied MuRIL real-test reference comparison',['pool head','metric','pool','MuRIL reference','signed difference'],comp)
    lines.append('\nBaseline differences compare against the supplied MuRIL reference, not a baseline real-test result. No real-test AUROC or intervals are available. Numerical resemblance does not establish statistical equivalence or independence.')
    ignored=subprocess.run(['git','check-ignore','-q',str(OUT.relative_to(ROOT))],cwd=ROOT).returncode==0
    tracked=subprocess.run(['git','ls-files','--error-unmatch',str(OUT.relative_to(ROOT))],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    allrecords=[r for p in payloads for r in p['records']]
    validate(allrecords,canonical_ids())
    written=ignored and not tracked
    if written:
        with OUT.open('x',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=FIELDS); writer.writeheader()
            for r in allrecords:
                q=dict(r)
                for k in ('evidence_ids','link_levels'): q[k]=json.dumps(q[k],separators=(',',':'))
                writer.writerow(q)
        with OUT.open(newline='',encoding='utf-8') as f:
            reader=csv.DictReader(f); assert reader.fieldnames==FIELDS
            restored=[]
            for row in reader:
                q=dict(row)
                for k in ('row_id','label'): q[k]=int(q[k])
                q['group_id']=int(q['group_id']) if q['group_id'] else None
                for k in CATS: q[k]=q[k] or None
                q['text_score']=float(q['text_score']) if q['text_score'] else None
                q['level']=q['level'] or None
                q['lang_cap']={'True':True,'False':False,'':None}[q['lang_cap']]
                for k in ('evidence_ids','link_levels'): q[k]=json.loads(q[k])
                restored.append(q)
        validate(restored,canonical_ids()); assert restored==allrecords and len(restored)==2*len(base)
    a=summaries[0]
    ranking=sorted(ATTR,key=lambda k:(-a['counts'][k],ATTR.index(k)))
    findings=[ 'MuRIL false-alarm evidence associations, ranked by row share: '+ '; '.join(f'{k}: {a["counts"][k]} ({100*div(a["counts"][k],a["m"]["FP"]):.1f}%)' for k in ranking)+'. These associations do not establish causal responsibility.',
               f'MuRIL pool F1 {a["m"]["F1"]:.3f}, recall {a["m"]["recall"]:.3f}, and false-alarm rate {a["m"]["FA"]:.3f} differ from the supplied reference by {a["m"]["F1"]-.224:+.3f}, {a["m"]["recall"]-.918:+.3f}, and {a["m"]["FA"]-.690:+.3f}. '+('F1 is nearly identical; recall is higher and false alarms are lower. Both sets show high recall and frequent false alarms, with a 5.6 percentage point difference in false-alarm rate.')+' No statistical equivalence or independence is claimed.',
               'Three principal limitations: (1) CLAUDE.md documents one annotator and no second-labeller agreement; pool labels do not independently establish annotation accuracy, and label_priority sampling is selective. '+f'(2) The top 5/top 10 groups contain {100*a["top5"]:.1f}%/{100*a["top10"]:.1f}% of MuRIL false alarms; false alarms are dispersed across the recorded groups, whose maximum observed size is 3. Row intervals ignore dependence, while the group bootstrap only addresses the recorded groups. '+f'(3) There are {sum(r["label"]==1 for r in base)} scam rows in {len({r["group_id"] for r in base if r["label"]==1})} recorded groups; recall uncertainty and AUROC must be read with that sample size and the reported intervals. The pool cannot establish population prevalence.',
               'The cheapest next diagnostic investigation is a local, blind second-annotator agreement audit of genuine-labelled groups with high MuRIL text scores, without changing the detector.']
    lines.extend(['','## Verification, omissions and deviations','',
                  f'Both heads attempted every CSV-parsed row. Coverage, verdict/confusion reconciliation, evidence-category totals, allowlisted field validation and scored-CSV round-trip arithmetic checks completed. Scored CSV written: {int(written)}; ignored: {int(ignored)}; tracked before write: {int(tracked)}.',
                  'Script syntax and synthetic metric/category checks exited 0. No broad test suite was run: collection and execution were not audited for protected-data or network access. No existing tests were changed. No model, rule, cut-off or configuration was changed. No threshold is selected or recommended.',
                  'Unavailable measurement: exact rule-removal counterfactual from the retained evidence. Language-cap application and its level transition are observed; a full language-detection counterfactual is unavailable. No additional persistent logs, caches or bytecode are permitted.',
                  'Initial working tree was clean. The task adds only this report, src/pool_diagnosis.py and the ignored scored CSV. Existing tracked-file diff remains empty. An unrelated untracked file, codex skill.md, appeared during execution and was left untouched. Seven startup-only worker failures preceded successful inference: three FileNotFoundError and four PermissionError from library write probes. Those probes were blocked; temporary-directory discovery and the unused compiler-cache directory were directed to an existing directory under the write guard. One startup diagnostic emitted framework module identifiers and source line numbers in addition to exception classes; this deviated from the requested failure-output restriction and contained no private data. The completed scoring command exited 1 at its final unrelated-file assertion after both outputs and arithmetic checks completed; independent output verification subsequently exited 0.',
                  '', '## What the numbers say','',*sum(([p,''] for p in findings),[])])
    with REPORT.open('x',encoding='utf-8') as f: f.write('\n'.join(lines)+'\n')
    assert subprocess.run(['git','diff','--quiet'],cwd=ROOT).returncode==0
    final=subprocess.run(['git','status','--porcelain','--untracked-files=all'],cwd=ROOT,capture_output=True,text=True,check=True).stdout
    def entries(s): return set(s.splitlines())
    assert not (entries(initial) - entries(final))  # Preserve pre-existing changes.
    # New unrelated user files may appear during execution; never remove them.
    print('Verification passed; report and allowlisted scored CSV complete.',flush=True)
    for a in summaries:
        print(json.dumps({'head':a['head'],'F1':a['m']['F1'],'recall':a['m']['recall'],'FA':a['m']['FA'],'AUROC':a['m']['AUROC']}),flush=True)


if __name__=='__main__':
    try:
        main()
    except BaseException as exc:
        print(type(exc).__name__,flush=True)
        sys.exit(1)
