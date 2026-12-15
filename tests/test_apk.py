"""Synthetic binary XML / ZIP / DER only. No real APK, keys or malware."""
import builtins
import hashlib
import io
import json
import os
from pathlib import Path
import random
import struct
import sys
import zipfile

os.environ.setdefault('TLDEXTRACT_CACHE', '')
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'src'), str(Path(__file__).resolve().parent)]
import pytest
from fastapi.testclient import TestClient
from shield.api import main as api
from shield.apps import apk, apk_format as fmt, brand_identity, catalog, dex_strings
from shield.apps.context import Answers
from shield.apps.engine import questionnaire
from shield.contracts import LEVEL_RANK, Level, Report
from test_api import network_gate
from dex_helpers import MINIMAL_DEX, dex


def chunk(kind, header, body):
    return struct.pack('<HHI', kind, header, len(body)+8)+body


def manifest(package='com.example.client', label='Example Client', permissions=(), components=(), utf8=True):
    pool = []
    def idx(s):
        if s not in pool:
            pool.append(s)
        return pool.index(s)
    def start(name, attrs=()):
        name_id = idx(name)
        raw = b''
        for key, value in attrs:
            ns = 0xffffffff if key == 'package' else idx(fmt.ANDROID)
            raw += struct.pack('<IIIHBBI', ns, idx(key), idx(value), 8, 0, 3, idx(value))
        return chunk(0x102, 16, struct.pack('<4I6H', 1, 0xffffffff, 0xffffffff, name_id, 20, 20, len(attrs), 0, 0, 0)+raw)
    def end(name):
        return chunk(0x103, 16, struct.pack('<4I', 1, 0xffffffff, 0xffffffff, idx(name)))
    xml = start('manifest', [('package',package), ('versionName','1.2')])
    xml += start('uses-sdk', [('minSdkVersion','23'), ('targetSdkVersion','35')])+end('uses-sdk')
    for p in permissions:
        xml += start('uses-permission', [('name', 'android.permission.'+p)])+end('uses-permission')
    xml += start('application', [('label',label)])
    for name, permission in components:
        xml += start(name, [('permission','android.permission.'+permission)])+end(name)
    xml += end('application')+end('manifest')
    data = b''; offsets=[]
    for value in pool:
        offsets.append(len(data)); encoded=value.encode('utf-8' if utf8 else 'utf-16le'); n=len(value.encode('utf-16le'))//2
        def length(n):
            return bytes([n]) if n < 128 else bytes([0x80 | (n >> 8), n & 255])
        data += (length(n)+length(len(encoded))+encoded+b'\0') if utf8 else struct.pack('<H',n)+encoded+b'\0\0'
    data += b'\0' * (-len(data)%4)
    sp = chunk(1, 28, struct.pack('<5I',len(pool),0,0x100 if utf8 else 0,28+4*len(pool),0)+struct.pack('<'+'I'*len(pool),*offsets)+data)
    return chunk(3,8,sp+xml)


def archive(xml=None, extras=(), compression=zipfile.ZIP_STORED, *, dex=MINIMAL_DEX):
    """Build an APK with minimal code unless DEX members are explicit or dex is None."""
    extras = tuple(extras)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=compression) as z:
        if xml is not False:
            z.writestr('AndroidManifest.xml', manifest() if xml is None else xml)
            if dex is not None and not any(dex_strings.member_name(name) for name, _ in extras):
                z.writestr('classes.dex', dex)
        for name,value in extras:
            z.writestr(name,value)
    return out.getvalue()


def der(tag, data):
    n=len(data); encoded=n.to_bytes((n.bit_length()+7)//8 or 1,'big')
    return bytes([tag])+(bytes([n]) if n<128 else bytes([128+len(encoded)])+encoded)+data


def certificate_block(serial=1):
    seq=lambda b: der(0x30,b)
    integer=lambda n: der(2,bytes([n]))
    issuer=seq(der(0x31,seq(der(6,b'\x55\x04\x03')+der(12,b'Synthetic Issuer'))))
    algorithm=seq(der(6,bytes.fromhex('2a864886f70d01010b'))+der(5,b''))
    cert=seq(seq(integer(serial)+algorithm+issuer+seq(der(23,b'260101000000Z')+der(23,b'270101000000Z'))+issuer+seq(algorithm+der(3,b'\0\x01')))+algorithm+der(3,b'\0\x01'))
    signer=seq(integer(1)+seq(issuer+integer(serial))+algorithm+algorithm+der(4,b'synthetic signature'))
    signed=seq(integer(1)+der(0x31,algorithm)+seq(der(6,bytes.fromhex('2a864886f70d010701')))+der(0xa0,cert)+der(0x31,signer))
    return seq(der(6,bytes.fromhex('2a864886f70d010702'))+der(0xa0,signed)), hashlib.sha256(cert).hexdigest()


@pytest.fixture(autouse=True)
def local_lists(tmp_path, monkeypatch):
    monkeypatch.setattr(apk, 'RBI_PATH',tmp_path/'rbi.json')
    monkeypatch.setattr(catalog,'CATALOG_PATH',tmp_path/'catalog.json')
    monkeypatch.setattr(brand_identity, 'OWNER_PATH', tmp_path / 'owner_bank_upi_packages.csv')
    monkeypatch.setattr(brand_identity, 'ALIASES_PATH', tmp_path / 'apk_brand_aliases.json')


def save_list(path, rows):
    path.write_text(json.dumps({'version':1,'apps':rows}))


def facts(r):
    return {f.key:f.value for f in r.details.facts}


def ids(r):
    return {e.id for e in r.evidence}


@pytest.mark.parametrize('utf8',[True,False])
def test_readable(utf8):
    r=apk.check_apk(archive(manifest(utf8=utf8)))
    assert r.level == Level.NO_WARNING_SIGNS and r.reasons[0] == 'No warning signs found'
    # The original fixture has no launcher or application icon: H1/H6 are neutral.
    assert {'apps.no_launcher', 'apps.icon_label_metadata'} <= ids(r)
    assert all(e.effect.value == 'neutral' for e in r.evidence)
    f=facts(r)
    assert f['package']=='com.example.client' and f['label']=='Example Client'
    assert f['version']=='1.2' and f['min_sdk']=='23' and f['target_sdk']=='35'
    assert f['signer']=='Signer not readable here' and 'not compared' in f['signer_comparison']
    assert 'RBI list not checked' in f['rbi']
    assert Report.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize('data, reason', [
    (b'', apk.READ_ERROR), (b'not a zip', apk.NOT_APP), (b'PK\x03\x04junk', apk.READ_ERROR),
    (archive(xml=False), apk.NOT_APP), (archive(b'invalid manifest'), apk.READ_ERROR),
    (archive(b'<manifest package="com.example.fake"/>'), apk.READ_ERROR),
])
def test_unreadable(data, reason):
    r=apk.check_apk(data)
    assert r.level == Level.CANT_JUDGE and r.reasons == [reason]
    assert 'No warning signs found' not in r.model_dump_json()


def test_oversized(monkeypatch):
    monkeypatch.setattr(apk,'MAX_BYTES',10)
    assert '100 MiB' in apk.check_apk(b'x'*11).reasons[0]


@pytest.mark.parametrize('case',['entries','total','ratio','member','duplicate','encrypted','compression','central_count'])
def test_zip_limits(case, monkeypatch):
    if case=='entries':
        monkeypatch.setattr(fmt,'MAX_ENTRIES',2); data=archive(extras=[('a',b''),('b',b'')])
    elif case=='total':
        monkeypatch.setattr(fmt,'MAX_TOTAL',2048); data=archive(extras=[('unused',b'x'*2049)])
    elif case=='ratio':
        data=archive(extras=[('unused',b'x'*(2*1024*1024))],compression=zipfile.ZIP_DEFLATED)
    elif case=='member':
        monkeypatch.setattr(fmt,'MAX_MANIFEST',10); data=archive()
    elif case=='duplicate':
        with pytest.warns(UserWarning):
            data=archive(extras=[('AndroidManifest.xml',manifest())])
    elif case=='compression':
        data=archive(compression=zipfile.ZIP_BZIP2)
    else:
        data=bytearray(archive()); pos=data.index(b'PK\x01\x02')
        if case=='encrypted':
            struct.pack_into('<H',data,pos+8,1)
        else:
            e=data.index(b'PK\x05\x06')
            wrong_count = struct.unpack_from('<H', data, e + 10)[0] + 1
            struct.pack_into('<HH', data, e + 8, wrong_count, wrong_count)
        data=bytes(data)
    assert apk.check_apk(data).level == Level.CANT_JUDGE


@pytest.mark.parametrize('data',[b'invalid',b'\x30\x80',b'\x30\x84\xff\xff\xff\xff'])
def test_unreadable_signature(data):
    r=apk.check_apk(archive(extras=[('META-INF/CERT.RSA',data)]))
    assert r.level == Level.NO_WARNING_SIGNS and facts(r)['signer']=='Signer not readable here'


@pytest.mark.parametrize('suffix',['RSA','DSA','EC'])
def test_certificate_fingerprint(suffix):
    block,fingerprint=certificate_block()
    r=apk.check_apk(archive(extras=[('META-INF/CERT.'+suffix,block)]))
    assert facts(r)['signer']==f'{fingerprint} (v1)'
    assert 'not compared' in facts(r)['signer_comparison']


@pytest.mark.parametrize('comparison',['match','mismatch','unreadable','no_stored'])
def test_catalog_signers(comparison):
    block,fingerprint=certificate_block()
    row={'package':'com.example.client','label':'Example Client','signers_sha256':[fingerprint if comparison=='match' else 'a'*64]}
    if comparison=='no_stored': row.pop('signers_sha256')
    save_list(catalog.CATALOG_PATH,[row])
    r=apk.check_apk(archive(extras=[('META-INF/CERT.RSA',b'bad' if comparison=='unreadable' else block)]))
    assert ('apps.signer_mismatch' in ids(r)) == (comparison=='mismatch')
    if comparison=='match':
        assert 'fingerprint matches' in facts(r)['signer_comparison']
        assert 'Matches the known app' not in r.model_dump_json()  # A copied certificate is not APK verification.
    if comparison=='unreadable': assert 'not compared' in facts(r)['signer_comparison']


@pytest.mark.parametrize('permissions,key',[
    (['READ_SMS'],'sms'), (['RECEIVE_SMS'],'sms'), (['READ_CONTACTS','READ_SMS'],'contacts_sms'),
    (['BIND_ACCESSIBILITY_SERVICE'],'accessibility'), (['SYSTEM_ALERT_WINDOW'],'overlay'),
    (['BIND_DEVICE_ADMIN'],'device_admin'), (['REQUEST_INSTALL_PACKAGES'],'install'), (['INSTALL_PACKAGES'],'privileged_install')])
def test_permissions(permissions,key):
    r=apk.check_apk(archive(manifest(permissions=permissions)))
    assert r.level==Level.SUSPICIOUS and 'apps.'+key in ids(r)
    assert all(e.detail for e in r.evidence)


@pytest.mark.parametrize('kind,permission,key',[('service','BIND_ACCESSIBILITY_SERVICE','accessibility'),('receiver','BIND_DEVICE_ADMIN','device_admin')])
def test_component_permissions(kind,permission,key):
    r=apk.check_apk(archive(manifest(components=[(kind,permission)])))
    assert 'apps.'+key in ids(r)


@pytest.mark.parametrize('extra',['READ_CALL_LOG','READ_EXTERNAL_STORAGE','READ_MEDIA_IMAGES','CAMERA','ACCESS_FINE_LOCATION'])
@pytest.mark.parametrize('loan',[False,True])
def test_loan_profile(extra,loan):
    r=apk.check_apk(archive(manifest(label='Quick Loan' if loan else 'Example', permissions=['READ_CONTACTS','READ_SMS',extra])))
    assert 'apps.loan_profile' in ids(r)
    assert r.level == (Level.LIKELY_SCAM if loan else Level.SUSPICIOUS)
    assert any('not proof of data theft' in e.detail for e in r.evidence)


@pytest.mark.parametrize('label,permissions',[('Quick Cash',[]),('Example',['READ_CONTACTS','CAMERA']),('Example',['READ_SMS','CAMERA'])])
def test_no_incomplete_profile(label,permissions):
    assert 'apps.loan_profile' not in ids(apk.check_apk(archive(manifest(label=label,permissions=permissions))))


@pytest.mark.parametrize('state',['absent','malformed','listed','unlisted','label_only','empty'])
def test_rbi(state):
    if state=='malformed': apk.RBI_PATH.write_text('{')
    elif state!='absent':
        rows=[] if state=='empty' else [{'package':'com.example.client' if state=='listed' else 'org.example.other','label':'Quick Loan' if state=='label_only' else 'Other'}]
        save_list(apk.RBI_PATH,rows)
    r=apk.check_apk(archive(manifest(label='Quick Loan')))
    rbi = next(f for f in r.details.facts if f.key == 'rbi')
    assert rbi.source == (None if state in ('absent', 'malformed') else 'Source: RBI directory copy')
    assert ('apps.rbi_unlisted' in ids(r)) == (state in ('unlisted','label_only','empty'))
    if state=='listed': assert facts(r)['rbi']==apk.advice.RBI_RECOGNISED
    if state in ('absent','malformed'): assert 'RBI list not checked' in facts(r)['rbi']
    if state=='label_only': assert 'labels can be copied' in rbi.value


@pytest.mark.parametrize('package,label,expected',[
    ('org.example.clone','Sample Wallet',True),('com.sample.wallett','Unrelated',True),
    ('org.example.different','Other tool',False),('com.sample.wallet','Sample Wallet',False)])
def test_copycat(package,label,expected):
    save_list(catalog.CATALOG_PATH,[{'package':'com.sample.wallet','label':'Sample Wallet'}])
    assert ('apps.copycat' in ids(apk.check_apk(archive(manifest(package,label))))) == expected


@pytest.mark.parametrize('answer',['yes','no','not_sure'])
@pytest.mark.parametrize('permissions',[[],['READ_SMS'],['READ_SMS','READ_CONTACTS','CAMERA']])
def test_monotonic(answer,permissions):
    data=archive(manifest(label='Loan',permissions=permissions)); base=apk.check_apk(data)
    for source,context in [('website','other'),('whatsapp','other'),('website','kyc')]:
        r=apk.check_apk(data,Answers(delivery_source=source,context=context,loan_access=answer))
        assert LEVEL_RANK[r.level]>=LEVEL_RANK[base.level]
        assert 'no file contents were examined' not in r.model_dump_json()
    r=apk.check_apk(data,loan_access=answer)
    assert LEVEL_RANK[r.level]>=LEVEL_RANK[base.level]
    if answer=='yes': assert LEVEL_RANK[r.level]==min(2,LEVEL_RANK[base.level]+1)
    else: assert r.level==base.level
    assert apk.check_apk(b'bad',loan_access=answer).level==Level.CANT_JUDGE


def test_questionnaire_loan_answer():
    assert questionnaire('website','other',loan_access='yes').level==Level.SUSPICIOUS
    for value in ['no','not_sure',None]:
        assert questionnaire('website','other',loan_access=value).level==Level.NO_WARNING_SIGNS


def test_no_network_no_writes_no_execution(monkeypatch, tmp_path):
    from fixtures_apk_lv6a import SBI, seed_brands

    owner, aliases = seed_brands(monkeypatch, tmp_path, [SBI])
    unseeded_rbi = apk.RBI_PATH
    brand_rbi = tmp_path / 'brand-rbi.json'
    save_list(brand_rbi, [{'package': 'in.example.lender', 'label': 'Example lender'}])
    block,_=certificate_block()
    data=archive(manifest(label='https://example.invalid/ 9876543210',permissions=['READ_SMS']),extras=[('META-INF/CERT.RSA',block),('classes.dex',dex(['synthetic string']))])
    brand_data = archive(manifest(package='in.example.test', label='SBI Rewards'))
    import tempfile
    original_os_open=os.open
    descriptors = []
    def os_guard(path, flags, *args, **kwargs):
        assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        descriptors.append(str(path))
        return original_os_open(path, flags, *args, **kwargs)
    def no_temp(*args, **kwargs):
        raise AssertionError('Temporary files are forbidden')
    monkeypatch.setattr(os,'open',os_guard)
    for name in ('mkstemp','mkdtemp','TemporaryFile','NamedTemporaryFile','SpooledTemporaryFile'):
        monkeypatch.setattr(tempfile,name,no_temp)
    original_open=builtins.open; original_io=io.open; opened=[]
    def guard(original):
        def wrapped(file,mode='r',*args,**kwargs):
            assert not any(c in mode for c in 'wax+')
            if not isinstance(file, int):
                opened.append(str(file))
            return original(file,mode,*args,**kwargs)
        return wrapped
    monkeypatch.setattr(builtins,'open',guard(original_open)); monkeypatch.setattr(io,'open',guard(original_io))
    original_zip_open=zipfile.ZipFile.open
    def member(self,name,*a,**kw):
        assert (name.filename if isinstance(name,zipfile.ZipInfo) else name) in ('AndroidManifest.xml','META-INF/CERT.RSA')
        return original_zip_open(self,name,*a,**kw)
    monkeypatch.setattr(zipfile.ZipFile,'open',member)
    with network_gate() as attempts:
        client = TestClient(api.app)
        response=client.post('/api/check?kind=apk',files={'apk':('synthetic.apk',data,'application/octet-stream')})
        monkeypatch.setattr(apk, 'RBI_PATH', brand_rbi)
        brand_response = client.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', brand_data, 'application/octet-stream')})
    assert response.status_code==200 and response.json()['level']=='suspicious'
    assert brand_response.status_code == 200 and brand_response.json()['level'] == 'likely_scam'
    assert sum(row['id'] == 'apps.brand_package_mismatch' for row in brand_response.json()['evidence']) == 1
    assert attempts==[] and '9876543210' not in response.text
    assert set(opened) <= {str(path) for path in (unseeded_rbi, brand_rbi, brand_rbi.with_suffix('.meta.json'), catalog.CATALOG_PATH)}
    assert set(descriptors) == {str(owner), str(aliases)}


@pytest.mark.parametrize('query,status',[
    ('kind=apk',200),('kind=apk&loan_access=yes',200),('kind=apk&loan_access=no',200),
    ('kind=apk&loan_access=not_sure',200),('kind=apk&loan_access=invalid',422),
    ('kind=app',422),('kind=apk&live=true',422),('kind=apk&kind=apk',422),
    ('kind=apk&delivery_source=website',422),
    ('kind=apk&delivery_source=website&context=other&loan_access=yes',200)])
def test_upload_api(query,status):
    from urllib.parse import parse_qsl
    pairs=parse_qsl(query)
    metadata={k:v for k,v in pairs if k in ('loan_access','delivery_source','context')}
    query='&'.join(k+'='+v for k,v in pairs if k not in metadata)
    response=TestClient(api.app).post('/api/check?'+query, files={
        'apk':('synthetic.apk',archive(),'application/octet-stream'),
        'metadata':(None,json.dumps(metadata),'application/json')})
    assert response.status_code==status
    if status==200:
        assert response.json()['schema_version']=='6'
        assert response.json()['level']==('suspicious' if metadata.get('loan_access')=='yes' else 'no_warning_signs')


@pytest.mark.parametrize('kind',['apk','app','message','payment_request'])
def test_json_loan_field(kind):
    body={'kind':kind,'text':'example','loan_access':'yes'}
    if kind=='apk': body.update(delivery_source='website',context='other')
    response=TestClient(api.app).post('/api/check',json=body)
    assert response.status_code==(200 if kind=='apk' else 422)
    if kind=='apk': assert response.json()['level']=='suspicious'


@pytest.mark.parametrize('case',['truncated','wrong_field','duplicate','oversize','declared_oversize','headers'])
def test_upload_rejections(case,monkeypatch):
    c=TestClient(api.app)
    if case in ('oversize','declared_oversize'):
        monkeypatch.setattr(apk,'MAX_BYTES',10)
        response=c.post('/api/check?kind=apk',files={'apk':('a.apk',archive())},
                        headers={'content-length':'999999'} if case=='declared_oversize' else {})
    elif case=='wrong_field':
        response=c.post('/api/check?kind=apk',files={'wrong':('a.apk',archive())})
    elif case=='duplicate':
        response=c.post('/api/check?kind=apk',files=[('apk',('a.apk',archive())),('apk',('b.apk',archive()))])
    else:
        body=b'--boundary\r\nContent-Disposition: form-data; name="apk"; filename="a.apk"\r\n'
        if case=='headers': body+=b'X-Large: '+b'x'*9000+b'\r\n'
        body+=b'\r\n'+archive()
        if case=='headers': body+=b'\r\n--boundary--\r\n'
        response=c.post('/api/check?kind=apk',content=body,headers={'content-type':'multipart/form-data; boundary=boundary'})
    assert response.status_code==200 and response.json()['level']=='cant_judge'


def test_all_generated_copy_formal():
    import re
    for data in [b'bad',archive(),archive(manifest(label='Quick Loan',permissions=['READ_CONTACTS','READ_SMS','CAMERA']))]:
        r=apk.check_apk(data,loan_access='yes')
        assert not re.search(r'\b(safe|genuine)\b',r.model_dump_json(),re.I)
        assert not re.search(r"\b(don't|can't|isn't|won't|doesn't)\b",r.model_dump_json(),re.I)


def test_malformed_manifest_mutations_never_crash():
    original=manifest(); rng=random.Random(19)
    cases=[original[:i] for i in range(0,len(original),17)]
    for _ in range(200):
        data=bytearray(original); pos=rng.randrange(len(data)); data[pos:pos+4]=rng.randbytes(min(4,len(data)-pos)); cases.append(bytes(data))
    for data in cases:
        result=apk.check_apk(archive(data))
        assert isinstance(result,Report)
        assert result.level in (Level.NO_WARNING_SIGNS,Level.CANT_JUDGE)


def test_trailing_corrupt_signature_invalidates_signer_set():
    block,_=certificate_block()
    result=apk.check_apk(archive(extras=[('META-INF/A.RSA',block),('META-INF/B.EC',b'bad')]))
    assert facts(result)['signer']=='Signer not readable here'


def test_local_list_invalid_schema_fails_closed():
    for value in [{'version':2,'apps':[]},{'version':1,'apps':[{'package':'x','label':'Loan'}]}, {'version':1,'apps':'wrong'}]:
        apk.RBI_PATH.write_text(json.dumps(value))
        assert 'RBI list not checked' in facts(apk.check_apk(archive()))['rbi']


@pytest.mark.parametrize('value',[None,[],{'loan_access':None},{'loan_access':True},{'loan_access':'maybe'},{'unknown':'MARKER'},{'file_name':'x'*256,'delivery_source':'website','context':'other'}])
def test_metadata_validation(value):
    response=TestClient(api.app).post('/api/check?kind=apk',files={
        'apk':('synthetic.apk',archive()),'metadata':(None,json.dumps(value))})
    assert response.status_code==422 and response.json()=={'detail':api.INVALID_APP_FIELDS}
    assert 'MARKER' not in response.text


@pytest.mark.parametrize('first',[True,False])
def test_metadata_part_order(first):
    parts=[('metadata',(None,json.dumps({'loan_access':'yes'}))),('apk',('a.apk',archive()))]
    if not first: parts.reverse()
    r=TestClient(api.app).post('/api/check?kind=apk',files=parts)
    assert r.status_code==200 and r.json()['level']=='suspicious'


def test_metadata_cap():
    r=TestClient(api.app).post('/api/check?kind=apk',files={'apk':('a.apk',archive()),'metadata':(None,'x'*4097)})
    assert r.status_code==200 and r.json()['level']=='cant_judge'


def test_stream_cap_stops_before_next_chunk():
    import asyncio
    from shield.api.upload import read_part, UploadTooLarge
    class Request:
        headers={'content-type':'multipart/form-data; boundary=x'}
        async def stream(self):
            yield b'--x\r\nContent-Disposition: form-data; name="apk"\r\n\r\n'+b'a'*11
            raise AssertionError('Stream read beyond cap')
    with pytest.raises(UploadTooLarge):
        asyncio.run(read_part(Request(),'apk',10,strict=True))


def test_deflated_manifest_and_resource_label():
    data=bytearray(manifest())
    # Replace label typed string with resource reference, leaving the raw string
    # index present just as a compiled binary manifest can do.
    # Locate application start by walking chunks, then its first attribute.
    p=8
    while p<len(data):
        kind,header,size=struct.unpack_from('<HHI',data,p)
        if kind==0x102 and struct.unpack_from('<H',data,p+28)[0]==1:
            # uses-permission absent; application is the only one-attribute node.
            offset=struct.unpack_from('<H',data,p+24)[0]; attr=p+16+offset
            data[attr+15]=1; struct.pack_into('<I',data,attr+16,0x7f010001)
        p+=size
    r=apk.check_apk(archive(bytes(data),compression=zipfile.ZIP_DEFLATED))
    assert r.level==Level.NO_WARNING_SIGNS and facts(r)['label']=='Not readable'


def test_bad_archive_never_reads_other_members(monkeypatch):
    def forbid(*args,**kwargs):
        raise AssertionError('Extraction is forbidden')
    monkeypatch.setattr(zipfile.ZipFile,'extract',forbid)
    monkeypatch.setattr(zipfile.ZipFile,'extractall',forbid)
    for payload, level in ((dex(['synthetic string']), Level.NO_WARNING_SIGNS), (b'not executable', Level.CANT_JUDGE)):
        r=apk.check_apk(archive(extras=[('../../payload.py',b'not executable'),('classes.dex',payload)]))
        assert r.level==level


def test_unexpected_multipart_failure_is_fixed(monkeypatch):
    async def broken(*args,**kwargs):
        raise ValueError('PRIVATE_MARKER')
    monkeypatch.setattr(api,'read_part',broken)
    r=TestClient(api.app).post('/api/check?kind=apk',files={'apk':('a.apk',archive())})
    assert r.status_code==200 and r.json()['level']=='cant_judge' and 'PRIVATE_MARKER' not in r.text


def test_legacy_image_reader_still_reads_in_memory():
    import asyncio
    from shield.api.upload import read_part
    class Request:
        headers={'content-type':'multipart/form-data; boundary=x'}
        async def stream(self):
            yield b'--x\r\nContent-Disposition: form-data; name="image"\r\n\r\nsynthetic image\r\n--x--\r\n'
    assert asyncio.run(read_part(Request(),'image',100))==b'synthetic image'


def test_duplicate_application_is_unreadable():
    data=manifest(); parts=[]; p=8
    while p<len(data):
        size=struct.unpack_from('<I',data,p+4)[0]; parts.append(data[p:p+size]); p+=size
    # Final parts are application start, application end, manifest end.
    duplicate=chunk(3,8,b''.join(parts[:-1]+parts[-3:-1]+parts[-1:]))
    assert apk.check_apk(archive(duplicate)).level==Level.CANT_JUDGE


def test_malformed_upload_does_not_log_input(caplog):
    import logging
    with caplog.at_level(logging.DEBUG,logger='python_multipart.multipart'):
        r=TestClient(api.app).post('/api/check?kind=apk',content=b'PRIVATE_FILE_BYTES',
                                  headers={'content-type':'multipart/form-data; boundary=PRIVATE_BOUNDARY'})
    assert r.status_code==200 and r.json()['level']=='cant_judge'
    assert not [record for record in caplog.records if record.name.startswith('python_multipart')]
    assert 'PRIVATE' not in r.text


@pytest.mark.parametrize('content,expected', [
    (None, 'copy'), ('{', 'copy'), ('[]', 'copy'), ('{}', 'copy'),
    ('{"built_utc": null}', 'copy'), ('{"built_utc": 20261108}', 'copy'),
    ('{"built_utc": "2026-02-30T12:00:00+00:00"}', 'copy'),
    ('{"built_utc": "2026-11-07"}', 'copy'),
    ('{"built_utc": "2026-11-07T12:00:00"}', 'copy'),
    ('{"built_utc": "9999-11-07T12:00:00+00:00"}', 'copy'),
    ('{"built_utc": "2026-11-07T12:00:00+05:30"}', 'copy'),
    ('{"built_utc": "2026-11-07T12:00:00+00:00 MARKER"}', 'copy'),
    ('{"updated": "2026-11-07"}', 'copy'),
    ('x' * 4097, 'copy'), ('{"built_utc": "\\ud800"}', 'copy'),
    ('{"built_utc": "2024-02-29T23:59:59+00:00", "source": "MARKER"}', 'updated 2024-02-29'),
])
def test_rbi_source_metadata(content, expected):
    from shield.apps.engine import lookup
    save_list(apk.RBI_PATH, [{'package': 'com.example.client', 'label': 'Example Client'}])
    meta = apk.RBI_PATH.with_suffix('.meta.json')
    if content is not None:
        meta.write_text(content)
    with network_gate() as attempts:
        reports = [lookup('com.example.client'), apk.check_apk(archive())]
    assert attempts == []
    for report in reports:
        fact = next(f for f in report.details.facts if f.key == 'rbi')
        assert fact.source == 'Source: RBI directory' + (' copy' if expected == 'copy' else ', ' + expected)
        assert fact.value == apk.advice.RBI_RECOGNISED
        assert report.schema_version == '6'
        assert 'MARKER' not in report.model_dump_json()


def test_rbi_metadata_read_is_bounded(monkeypatch):
    reads = []
    class Stream(io.BytesIO):
        def read(self, size=-1):
            reads.append(size)
            return super().read(size)
    monkeypatch.setattr(Path, 'open', lambda *a, **kw: Stream(b' ' * 5000))
    assert apk._rbi_source() == 'Source: RBI directory copy'
    assert reads == [4097]


@pytest.mark.parametrize('state', ['absent', 'invalid'])
def test_unchecked_rbi_never_reads_metadata(state, monkeypatch):
    from shield.apps.engine import lookup
    if state == 'invalid':
        apk.RBI_PATH.write_text('{')
    def forbidden():
        raise AssertionError('Unchecked list must not read metadata')
    monkeypatch.setattr(apk, '_rbi_source', forbidden)
    for report in [lookup('Example Client'), apk.check_apk(archive())]:
        fact = next(f for f in report.details.facts if f.key == 'rbi')
        assert fact.value == 'RBI list not checked' and fact.source is None


@pytest.mark.parametrize('warning', ['sms', 'signer', 'copycat', 'loan', 'questionnaire'])
@pytest.mark.parametrize('loan_access', [None, 'no', 'not_sure', 'yes'])
def test_uploaded_recognition_preserves_warnings(warning, loan_access):
    permissions = ['READ_SMS'] if warning in ('sms', 'loan') else []
    if warning == 'loan':
        permissions += ['READ_CONTACTS', 'CAMERA']
    label = 'Quick Loan' if warning == 'loan' else 'Example Client'
    block, digest = certificate_block()
    if warning == 'signer':
        save_list(catalog.CATALOG_PATH, [{'package': 'com.example.client', 'label': label,
                                        'signers_sha256': ['0' * 64]}])
    if warning == 'copycat':
        save_list(catalog.CATALOG_PATH, [{'package': 'org.example.other', 'label': label}])
    answers = Answers(delivery_source='whatsapp', context='kyc', loan_access=loan_access) if warning == 'questionnaire' else None
    data = archive(manifest(label=label, permissions=permissions), extras=[('META-INF/A.RSA', block)])
    before = apk.check_apk(data, answers, loan_access)
    save_list(apk.RBI_PATH, [{'package': 'com.example.client', 'label': label}])
    after = apk.check_apk(data, answers, loan_access)
    assert before.level == after.level
    assert before.evidence == after.evidence and before.reasons == after.reasons
    assert after.level in (Level.SUSPICIOUS, Level.LIKELY_SCAM)
    assert facts(after)['rbi'] == apk.advice.RBI_RECOGNISED
    assert after.schema_version == '6'
    assert 'Matches the known app' not in after.model_dump_json()
