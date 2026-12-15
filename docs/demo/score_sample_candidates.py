import hashlib,json,socket
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from shield.api.main import app
from shield import config
# The results file follows the head this process loads. 'default' holds MuRIL's values (recorded when MuRIL was the default); since D51 an
# unset SHIELD_TEXT_HEAD loads RoBERTa, which has no file here (its chip values: tests/fixtures/sample_chips_roberta.json).
head={config.MURIL_KIND:'default',config.TEXT_MODEL_KIND:'baseline'}.get(config.text_head_choice()[0])
if head is None: raise SystemExit('RoBERTa is loaded (the default since D51): set SHIELD_TEXT_HEAD=muril or baseline')
p=Path('docs/demo/samples_by_level_candidates.json')
source=json.loads(p.read_text()); results=[]
def deny(*a,**k):raise AssertionError('Outbound network forbidden during sample audit')
with patch.object(socket.socket,'connect',deny),TestClient(app) as c:
 for slot in source['slots']:
  measured=[]
  for payload in slot['candidates']:
   payload=dict(payload)
   fixture=payload.pop('fixture',None)
   if fixture:
    r=c.post('/api/ocr?extract=upi',files={'image':('synthetic',Path(fixture).read_bytes(),'image/png')})
    assert r.status_code==200,r.status_code
    assert r.json()['upi_ids']==[payload['text']]
   r=c.post('/api/check',json=payload)
   assert r.status_code==200,(slot['id'],r.status_code)
   d=r.json(); measured.append({k:d[k] for k in ('level','score','risk_score')})
  results.append({'id':slot['id'],'results':measured})
Path(f'docs/demo/samples_by_level_{head}_results.json').write_text(json.dumps({'candidate_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'head':head,'slots':results},indent=2)+'\n')
print(json.dumps(results,indent=2))
