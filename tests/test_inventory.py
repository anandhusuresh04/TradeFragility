import json
import zipfile
from pathlib import Path
import pytest
from tradefragility.acquisition.manifest import file_records, verify_folder
from tradefragility.exploration.inventory import (run_inventory, scan_csv, select_snapshot,
    read_wdi_group, integration_preview, lexical_type)


def page(folder,prefix,rows):
    (folder/f'{prefix}_page001.json').write_text(json.dumps([{'page':1,'pages':1,'total':len(rows)},rows]),encoding='utf-8')


def publish(root,source,folder,cfg):
    m={'status':'success','source':source,'snapshot':folder.relative_to(root).as_posix(),'configuration':cfg,'files':file_records(folder)}
    (folder/'manifest.json').write_text(json.dumps(m),encoding='utf-8')


@pytest.fixture
def project(tmp_path):
    b=tmp_path/'data/raw/baci_hs92/b'; w=tmp_path/'data/raw/world_bank/w'
    b.mkdir(parents=True); w.mkdir(parents=True)
    members={'BACI_HS92_Y2024_V202601.csv':['t','i','j','k','v','q'],'country_codes_x.csv':['country_code','country_name'],'product_codes_x.csv':['code','description']}
    content=['t,i,j,k,v,q\n2024,1,2,010101,2.5,\n2024,2,1,010101,0,-1\n','country_code,country_name,country_iso3_code\n1,A,AAA\n2,B,BBB\n','code,description\n010101,Example\n']
    with zipfile.ZipFile(b/'a.zip','w') as z:
        for name,data in zip(members,content):
            payload = data.encode('utf-8')
            (b/name).write_bytes(payload); z.writestr(name,payload)
        z.writestr('BACI_HS92_Y2023_V202601.csv','t,i,j,k,v,q\n')
    publish(tmp_path,'baci_hs92',b,{'members':members,'filename':'a.zip'})
    page(w,'countries',[{'id':'AAA','name':'A','region':{'id':'X','value':'Region'}},{'id':'AGG','name':'Aggregate','region':{'id':'NA','value':'Aggregates'}}])
    page(w,'ABC_metadata',[{'id':'ABC','name':'Indicator','sourceNote':'Example'}])
    page(w,'ABC',[{'indicator':{'id':'ABC'},'country':{'id':'AA'},'countryiso3code':'AAA','date':'2024','value':None},{'indicator':{'id':'ABC'},'country':{'id':'AG'},'countryiso3code':'AGG','date':'2024','value':10}])
    publish(tmp_path,'world_bank',w,{'indicators':['ABC'],'years':[2024,2024]})
    return tmp_path,b,w


def test_end_to_end(project):
    root,b,w=project; before=(file_records(b),file_records(w))
    output,r=run_inventory(root)
    assert r['status']=='READY_FOR_02B_STRUCTURAL_ONLY'
    assert r['baci']['archive_years']==[2023,2024]
    t=r['baci']['trade_tables'][0]
    assert t['rows']==2 and t['issues']=={'q_blank':1,'v_zero':1,'q_negative':1}
    assert t['samples'][0]['k']=='010101'
    assert r['world_bank']['indicators'][0]['coverage_by_year']['2024']['aggregate_finite']==1
    assert r['integration']['counts']=={'exact_match':1,'unmatched':1}
    assert before==(file_records(b),file_records(w))
    assert len(verify_folder(output)['files'])==9
    assert json.loads((output/'inventory.json').read_text())['status']==r['status']
    assert run_inventory(root)[0]!=output


def test_raw_tamper(project):
    root,b,w=project; (b/'country_codes_x.csv').write_text('tampered')
    with pytest.raises(Exception,match='Integrity mismatch'): run_inventory(root)
    assert not (root/'artifacts').exists()


def test_output_tamper(project):
    output,_=run_inventory(project[0]); (output/'inventory.json').write_text('{}')
    with pytest.raises(Exception,match='Integrity mismatch'): verify_folder(output)


def test_snapshot_ambiguity(project):
    root,b,w=project; (b.parent/'other').mkdir(); (b.parent/'.stage-test').mkdir()
    with pytest.raises(ValueError,match='exactly one'): select_snapshot(root,'baci_hs92')
    assert select_snapshot(root,'baci_hs92','b')[0]==b
    with pytest.raises(ValueError): select_snapshot(root,'baci_hs92','../b')


def test_malformed_csv(tmp_path):
    p=tmp_path/'a.csv'; p.write_text('a,b\n1,2\n3\n')
    r=scan_csv(p,['a']); assert r['rows']==2 and r['malformed_rows']==1
    with pytest.raises(ValueError): scan_csv(p,['absent'])


def test_wdi_count(tmp_path):
    (tmp_path/'a_page001.json').write_text('[{"page":1,"pages":2,"total":2},[{"id":"a"}]]')
    with pytest.raises(ValueError,match='count mismatch'): read_wdi_group(tmp_path,'a')


def test_crosswalk_unresolved():
    assert integration_preview({'1':{'country_name':'A'}},{},set())['status']=='unresolved'
    r=integration_preview({'1':{'iso3':'AAA'},'2':{'iso3':'AAA'}},{'AAA':{}},set())
    assert r['counts']=={'ambiguous_baci_iso3':2}


@pytest.mark.parametrize('value,expected',[('001','integer_text'),('','blank'),('1.5','numeric_text'),('NaN','nonfinite_text'),('a','text')])
def test_lexical_type(value,expected):
    assert lexical_type(value)==expected


def test_structural_blocker(project):
    root,b,w=project
    p=b/'BACI_HS92_Y2024_V202601.csv'
    p.write_text('t,i,j,k,v,q\n2023,1,2,010101,1,2\n2024,1\n',encoding='utf-8')
    cfg=json.loads((b/'manifest.json').read_text())['configuration']
    publish(root,'baci_hs92',b,cfg)
    output,r=run_inventory(root)
    assert r['status']=='REVIEW_REQUIRED' and len(r['blockers'])==2
    assert verify_folder(output)['status']=='success'


def test_actual_baci_iso3_header():
    r=integration_preview({'4':{'country_iso3':'AFG','country_name':'Afghanistan'}}, {'AFG':{'name':'Afghanistan'}}, set())
    assert r['iso3_field']=='country_iso3'
    assert r['counts']=={'exact_match':1}
    assert integration_preview({'4':{'country_iso3':'AFG','iso3':'AFG'}},{},set())['status']=='unresolved'

@pytest.mark.parametrize('newline', ['\n', '\r\n'], ids=['LF','CRLF'])
def test_country_reference_archive_byte_identity(project, newline):
    from tradefragility.exploration.quality import country_display_names, reference
    _, b, _ = project
    p = b/'country_codes_x.csv'
    payload = p.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', newline.encode('ascii'))
    p.write_bytes(payload)
    with zipfile.ZipFile(b/'a.zip', 'w') as z:
        z.writestr(p.name, payload)
    manifest = {'configuration': {'filename': 'a.zip'}}
    _, evidence = country_display_names(b, manifest, p.name, reference(p, 'country_code'))
    assert evidence['archive_bytes_equal']
    # Different line endings must still fail the strict production byte check.
    p.write_bytes(payload.replace(b'\r\n', b'\n') if newline == '\r\n' else payload.replace(b'\n', b'\r\n'))
    with pytest.raises(ValueError, match='bytes differ'):
        country_display_names(b, manifest, p.name, reference(p, 'country_code'))
