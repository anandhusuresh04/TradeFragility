import json
import io
import zipfile
from pathlib import Path
import pytest
import yaml
from tradefragility.acquisition import fetcher
from tradefragility.acquisition.config import AcquisitionError, load_config
from tradefragility.acquisition.validation import extract_selected, require_space
from tradefragility.acquisition.sources import read_page

class Response:
    def __init__(self, body, status=200, headers=None):
        self.body=body; self.status_code=status; self.headers=headers or {}; self.raw=io.BytesIO(body); self.url='https://example.test/data'
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self):
        if self.status_code>=400: raise AcquisitionError(f'HTTP {self.status_code}')
    def iter_content(self,n):
        for i in range(0,len(self.body),n): yield self.body[i:i+n]

class Session:
    def __init__(self, responses): self.responses=iter(responses)
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def get(self,*args,**kwargs): return next(self.responses)

@pytest.fixture
def root(tmp_path):
    (tmp_path/'configs').mkdir()
    cfg={'settings':{'reserve_bytes':1,'max_api_bytes':100000,'max_pages':5},'sources':{'test':{'kind':'zip','provider':'test','version':'1','url':'https://example.test/data','documentation':'test','license':'test','filename':'a.zip','members':{'x.csv':['a','b']}}},'profiles':{'foundation':['test']}}
    (tmp_path/'configs/sources.yaml').write_text(yaml.safe_dump(cfg))
    return tmp_path

def archive(name='x.csv',content='a,b\n1,2\n'):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z: z.writestr(name,content)
    return b.getvalue()

def responses(b):
    return [Response(b[:4],206,{'Content-Range':f'bytes 0-3/{len(b)}','ETag':'a'}),Response(b,headers={'ETag':'a'})]

def test_fetch_verify_skip(root,monkeypatch):
    b=archive(); monkeypatch.setattr(fetcher,'_session',lambda:Session(responses(b)))
    result=fetcher.fetch_dataset('test',root=root,max_archive_bytes=len(b))
    assert result['status']=='success'
    assert len(fetcher.verify_dataset('test',root=root))==1
    monkeypatch.setattr(fetcher,'_session',lambda:pytest.fail('unexpected network'))
    assert fetcher.fetch_dataset('test',root=root)['reused']
    (root/result['snapshot']/'x.csv').write_text('tampered')
    with pytest.raises(AcquisitionError): fetcher.verify_dataset('test',root=root)

@pytest.mark.parametrize('name,content',[('../x.csv','a,b\n1,2'),('x.csv','wrong\n1'),('y.csv','a,b\n1,2'),('x.csv','a,b\n')])
def test_bad_archive(tmp_path,name,content):
    p=tmp_path/'a.zip'; p.write_bytes(archive(name,content))
    with pytest.raises(AcquisitionError): extract_selected(p,tmp_path,{'x.csv':['a','b']},1)

def test_budget(root,monkeypatch):
    b=archive(); monkeypatch.setattr(fetcher,'_session',lambda:Session(responses(b)))
    with pytest.raises(AcquisitionError,match='explicit'): fetcher.fetch_dataset('test',root=root)
    assert not list((root/'data/raw/test').iterdir())

def test_truncated(root,monkeypatch):
    b=archive(); rs=responses(b); rs[1]=Response(b[:-5],headers={'ETag':'a'})
    monkeypatch.setattr(fetcher,'_session',lambda:Session(rs))
    with pytest.raises(AcquisitionError,match='Incomplete'): fetcher.fetch_dataset('test',root=root,max_archive_bytes=len(b))
    assert not list((root/'data/raw/test').iterdir())

def test_space(tmp_path):
    with pytest.raises(AcquisitionError): require_space(tmp_path,10**30,1)

@pytest.mark.parametrize('body',[b'<html>error</html>',b'{}',b'[{"page":1,"pages":1,"total":0},null]'])
def test_invalid_api(body):
    with pytest.raises(AcquisitionError): read_page(Session([Response(body)]),'https://example.test',{},1000)

def test_api_page():
    body=json.dumps([{'page':1,'pages':2,'total':2},[{'id':'IND'}]]).encode()
    assert read_page(Session([Response(body)]),'https://example.test',{},1000)[2:5]==(1,2,2)

def test_lock(root):
    (root/'data/raw/test/.acquisition.lock').mkdir(parents=True)
    with pytest.raises(AcquisitionError,match='locked'): fetcher.fetch_dataset('test',root=root)

def test_real_config():
    cfg=load_config(Path(__file__).resolve().parents[1]); assert set(cfg['sources'])=={'world_bank','baci_hs92'}

def test_wdi_pagination(tmp_path):
    from tradefragility.acquisition.sources import fetch_wdi
    def page(p,n,t,rows): return Response(json.dumps([{'page':p,'pages':n,'total':t},rows]).encode())
    s={'url':'https://example.test','years':[2024,2024],'indicators':['ABC']}
    country=lambda id: {'id':id,'name':id,'region':{}}
    row=lambda id: {'indicator':{'id':'ABC'},'country':{'id':id},'countryiso3code':id,'date':'2024','value':None}
    rs=[page(1,2,2,[country('IN')]),page(2,2,2,[country('US')]),page(1,1,1,[{'id':'ABC','name':'a','source':{}}]),page(1,1,2,[row('IN'),row('US')])]
    out=fetch_wdi(Session(rs),s,tmp_path,{'max_api_bytes':10000,'max_pages':5,'reserve_bytes':1})
    assert len(out)==4
    assert json.loads((tmp_path/'ABC_page001.json').read_bytes())[1][0]['value'] is None

@pytest.mark.parametrize('status',[403,404,429,500])
def test_http_failure(status):
    with pytest.raises(AcquisitionError): read_page(Session([Response(b'',status)]),'https://example.test',{},1000)

def test_preflight(root,monkeypatch):
    b=archive(); monkeypatch.setattr(fetcher,'_session',lambda:Session(responses(b)))
    r=fetcher.preflight('test',root=root)
    assert r['bytes']==len(b) and not r['extraction_size_verified']
    assert not (root/'data').exists()

def test_api_count_mismatch(tmp_path):
    from tradefragility.acquisition.sources import fetch_wdi
    r=Response(json.dumps([{'page':1,'pages':1,'total':2},[{'id':'IND','name':'India','region':{}}]]).encode())
    with pytest.raises(AcquisitionError,match='count mismatch'):
        fetch_wdi(Session([r]),{'url':'https://example.test','indicators':[]},tmp_path,{'max_api_bytes':10000,'max_pages':5,'reserve_bytes':1})
