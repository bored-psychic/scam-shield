import csv,hashlib,json,os,re,unicodedata
from collections import Counter,defaultdict
from pathlib import Path
import pandas as pd
csv.field_size_limit(2**31-1)
base=Path('docs/demo'); chips=json.loads((base/'samples_by_level.json').read_text())['chips']
def norm(s):
 s=unicodedata.normalize('NFKC',s).casefold().replace('hxxps://','https://').replace('hxxp://','http://').replace('[.]','.')
 s=re.sub(r'\d+','0',s)
 return ' '.join(re.findall(r'\w+',s))
def grams(s):return {s[i:i+5] for i in range(max(1,len(s)-4))}
def text(p):return p.get('text') or ('\n\n'.join([p['subject'],p['body']]) if 'subject' in p else p.get('file_name',''))
queries=[text(c['request']) for c in chips]; norms=[norm(s) for s in queries]; gs=[grams(s) for s in norms]
index=defaultdict(list)
for i,g in enumerate(gs):
 for part in g:index[part].append(i)
fields={'text','message','sms','body','subject','content','description','raw_text','translated_text','translation','url','urls','host','domain','reg_domain','app_name','file_name','filename','app','message_text','sms_text','original_text','quote','title','v2','v1'}
counts=[defaultdict(Counter) for _ in chips];scanned=[];skipped=[];errors=[];cells=0

def inspect(value,path):
 global cells
 if not isinstance(value,str) or not value.strip():return
 cells+=1
 n=norm(value)
 if not n:return
 exact=[i for i,q in enumerate(queries) if value==q]
 normalized=[i for i,q in enumerate(norms) if n==q]
 for i in exact:counts[i][path]['exact']+=1
 for i in normalized:counts[i][path]['normalized_exact']+=1
 # Whole-field character 5-gram Jaccard >= .85; short strings require normalized equality.
 possible=[i for i,q in enumerate(norms) if len(n)>=10 and len(q)>=10 and min(len(n),len(q))/max(len(n),len(q))>=.75]
 if not possible:return
 g=grams(n); overlaps=Counter(i for part in g for i in index.get(part,()))
 for i in possible:
  if i in normalized:continue
  shared=overlaps[i];similarity=shared/(len(g)+len(gs[i])-shared)
  if similarity>=.85:counts[i][path]['near']+=1

def jsonwalk(obj,path,key=''):
 if isinstance(obj,dict):
  for k,v in obj.items():jsonwalk(v,path,k.casefold())
 elif isinstance(obj,list):
  for v in obj:jsonwalk(v,path,key)
 elif key in fields:inspect(obj,path)

files=[]
for root,dirs,names in os.walk('data',topdown=True,followlinks=False):
 dirs[:]=[d for d in dirs if d!='real' and not Path(root,d).is_symlink()]
 for name in names:
  p=Path(root,name)
  if p.is_symlink():continue
  if p.suffix.lower() in {'.csv','.tsv','.parquet','.json','.jsonl'}:files.append(p)
files.append(base/'demo_set.json')
for p in sorted(files):
 try:
  before=cells
  if p.suffix in ('.csv','.tsv'):
   with p.open(encoding='utf-8-sig',errors='replace',newline='') as f:
    rows=csv.DictReader(f,delimiter='\t' if p.suffix=='.tsv' else ',')
    cols=[c for c in rows.fieldnames or [] if c and c.casefold() in fields]
    if not cols:skipped.append(str(p));continue
    for row in rows:
     for col in cols:inspect(row.get(col),str(p)+(f"::split={row['split']}" if row.get('split') else ""))
  elif p.suffix=='.parquet':
   frame=pd.read_parquet(p)
   cols=[c for c in frame.columns if str(c).casefold() in fields]
   if not cols:skipped.append(str(p));continue
   for col in cols:
    for value in frame[col]:inspect(value,str(p))
  elif p.suffix=='.jsonl':
   with p.open() as f:
    for line in f:
     if line.strip():jsonwalk(json.loads(line),str(p))
  else:
   raw=p.read_text()
   try:jsonwalk(json.loads(raw),str(p))
   except json.JSONDecodeError:
    for line in raw.splitlines():
     if line.strip():jsonwalk(json.loads(line),str(p))
  scanned.append({'path':str(p),'cells':cells-before})
 except Exception as e:errors.append({'path':str(p),'error':type(e).__name__,'detail':str(e)[:120]})
result={'method':'Whole-field exact; NFKC/casefold/defang/digit-run normalization; normalized character 5-gram Jaccard >= 0.85 (minimum 10 characters); short strings require normalized equality. Counts are matching fields, including duplicated exports; no source content leaves this Mac.','excluded':'data/real pruned before traversal; symlinks not followed','scope':'CSV, TSV, parquet, JSON, JSONL named text/URL fields under data plus docs/demo/demo_set.json; split-bearing final corpora include training, validation and test. No model evaluation on these corpora.','scanned_cells':cells,'scanned_files':scanned,'skipped_no_text_fields':skipped,'errors':errors,'chips':[{'id':c['id'],'totals':dict(sum((Counter(v) for v in hits.values()),Counter())),'hits':[{'path':p,**dict(v)} for p,v in sorted(hits.items())]} for c,hits in zip(chips,counts)]}
(base/'samples_by_level_leakage.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'cells':cells,'files':len(scanned),'skipped':len(skipped),'errors':errors,'chips':[{k:v for k,v in r.items() if k!='hits'} for r in result['chips']]},indent=2))
