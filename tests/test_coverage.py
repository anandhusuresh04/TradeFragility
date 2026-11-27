"""Phase 02C tests: full synthetic pipeline, exact coverage and temporal safeguards."""
import csv
import io
import json
import zipfile
from collections import defaultdict

import pytest

from tradefragility.acquisition.manifest import file_records, verify_folder, write_json
from tradefragility.exploration.inventory import integration_preview, run_inventory
from tradefragility.exploration.quality import run_quality
from tradefragility.exploration.coverage import (
    annual_members, scan_annual, mapping_for_year, coverage_rows, endpoint_patterns,
    strategic_rows, bundles, run_coverage, verify_coverage, read_table, wdi_states,
    reference_label_year, BASELINE)
from test_inventory import publish, page

HEADER='t,i,j,k,v,q\n'


def test_streaming_order_and_exact_duplicates():
    a,_,g,p,pairs,_=scan_annual(io.StringIO(HEADER+'2000,2,10,010101,1,\n2000,2,10,010101,2,3\n2000,10,2,010101,4,1\n'),2000,{'2':{},'10':{}},{'010101':{}})
    assert a['rows']==3 and a['descending_key_transitions']==0 and a['exact_duplicate_excess']==1
    assert a['duplicate_evidence']=='exact_by_verified_order'
    assert a['blank_q_value_share']==pytest.approx(1/7)
    assert list(p)==['010101'] and len(pairs)==2 and g['exporter']['2'][3]==3


def test_unsorted_duplicate_not_claimed_unique():
    a,*_=scan_annual(io.StringIO(HEADER+'2000,1,2,010101,1,1\n2000,2,1,010101,1,1\n2000,1,2,010101,1,1\n'),2000,{'1':{},'2':{}},{'010101':{}})
    assert a['descending_key_transitions']==1 and a['adjacent_duplicate_excess']==0
    assert a['exact_duplicate_excess'] is None and a['duplicate_evidence']=='adjacent_lower_bound_only'


def test_structural_exceptions_preserved():
    a,t,g,p,_,_=scan_annual(io.StringIO(HEADER+'1999,1,9,9999AA,NaN,-2\n2000,1,1,010101,3,\n2000,1\n'),2000,{'1':{}},{'010101':{},'9999AA':{}})
    assert a['rows']==3 and a['width_valid_rows']==2 and a['malformed_rows']==1
    assert a['issues']=={'year_mismatch':1,'unknown_importer':1,'invalid_hs6':1,'v_nonfinite':1,'q_negative':1,'self_trade':1,'q_blank':1,'malformed_rows':1}
    assert set(p)=={'010101','9999AA'} and '9' in g['importer'] and t[3]==3


def test_schema_drift_and_missing_field():
    a,*_=scan_annual(io.StringIO('q,k,j,i,t,v,x\n1,010101,2,1,2000,2,z\n'),2000,{'1':{},'2':{}},{'010101':{}})
    assert a['issues']=={'extra_columns':1} and a['positive_value_native']==2
    with pytest.raises(ValueError,match='unexpected trade header'):
        scan_annual(io.StringIO('t,i,j,k,v\n'),2000,{}, {})


def test_duplicate_archive_year_rejected(tmp_path):
    p=tmp_path/'a.zip'
    with zipfile.ZipFile(p,'w') as z:
        z.writestr('BACI_HS92_Y2024_V202601.csv',HEADER)
        z.writestr('other/BACI_HS92_Y2024_V202601.csv',HEADER)
    with zipfile.ZipFile(p) as z, pytest.raises(ValueError,match='Duplicate archive year'):
        annual_members(z,None)


def test_release_scope_and_invalid_member(tmp_path):
    p=tmp_path/'a.zip'
    with zipfile.ZipFile(p,'w') as z: z.writestr('BACI_HS92_Y2024_V202501.csv',HEADER)
    with zipfile.ZipFile(p) as z, pytest.raises(ValueError,match='Mixed BACI release'):
        annual_members(z,'202601')
    with zipfile.ZipFile(p,'w') as z: z.writestr('BACI_HS92_Y2024_V202601.csv',HEADER)
    with zipfile.ZipFile(p) as z, pytest.raises(ValueError,match='complete 1995'):
        annual_members(z,'202601')


def country(name,iso,iso2): return {'country_name':name,'country_iso3':iso,'country_iso2':iso2}
def meta(name,iso2,aggregate=False): return {'name':name,'iso2Code':iso2,'region':{'id':'NA' if aggregate else 'X','value':'Aggregates' if aggregate else 'Region'}}


def test_temporal_mapping_no_exception_extrapolation():
    c={'1':country('A','AAA','AA'),'276':country('Germany','DEU','DE'),'280':country('Fed. Rep. of Germany (...1990)','DEU','DE'),
       '516':country('Namibia','NAM',''),'9':country('Group','AGG','AG'),'8':country('Old (...2010)','OLD','OL')}
    m={'AAA':meta('A','AA'),'DEU':meta('Germany','DE'),'NAM':meta('Namibia','NA'),'AGG':meta('Group','AG',True),'OLD':meta('Old (...2010)','OL')}
    p={r['baci_code']:r for r in integration_preview(c,m,{'AGG'})['rows']}
    prior={'1':{'status':'exact_match','eligible_wdi_id':'AAA'},'276':{'status':'reviewed_2024_match','eligible_wdi_id':'DEU'},'280':{'status':'historical_excluded','eligible_wdi_id':''},'516':{'status':'reviewed_2024_match','eligible_wdi_id':'NAM'},'9':{'status':'aggregate_excluded','eligible_wdi_id':''},'8':{'status':'exact_match','eligible_wdi_id':'OLD'}}
    scope,mapping,d=mapping_for_year(2024,set(c),c,m,p,prior,{2010,2024})
    assert scope=='reviewed_2024_scope' and mapping=={'1':'AAA','276':'DEU','516':'NAM','8':'OLD'} and d['280']=='historical_excluded'
    scope,mapping,d=mapping_for_year(2010,set(c),c,m,p,prior,{2010,2024})
    assert scope=='historical_identifier_only_scenario' and mapping=={'1':'AAA'}
    assert d['280']==d['8']=='historical_reference_entity_withheld' and d['516']=='reviewed_2024_exception_withheld'
    assert reference_label_year(c['280'])==1990
    assert mapping_for_year(1995,set(c),c,m,p,prior,{2010,2024})[1]=={}
    bad={**prior,'276':{'status':'reviewed_2024_match','eligible_wdi_id':'AAA'}}
    with pytest.raises(ValueError,match='differs from accepted'): mapping_for_year(2024,set(c),c,m,p,bad,{2024})


def test_joint_endpoint_and_bundle_coverage():
    a,t,g,p,pairs,target=scan_annual(io.StringIO(HEADER+'2024,1,2,271600,40,\n2024,2,3,271600,30,\n2024,3,1,271600,20,\n2024,2,1,271600,10,\n'),2024,{'1':{},'2':{},'3':{}},{'271600':{'description':'Electrical energy'}})
    f=defaultdict(set,{('I','2024'):{'AAA','BBB'},('J','2024'):{'BBB','CCC'}})
    d=defaultdict(set,{'2024':{'AAA','BBB','CCC'}}); ids={'1':'AAA','2':'BBB','3':'CCC'}
    rows,usable=coverage_rows(2024,'reviewed_2024_scope',ids,f,d,{'mapping_only':[],'I':['I'],'J':['J'],'joint':['I','J']},pairs,t,g,set(ids.values()))
    r={x['bundle']:x for x in rows}
    assert r['I']['exporter_value_share']==pytest.approx(.8)
    assert r['I']['importer_value_share']==pytest.approx(.7)
    assert r['I']['both_value_share']==pytest.approx(.5)  # not min(direction shares)
    assert r['joint']['both_value_share']==0 and r['joint']['eligible_active_entities']==1 and usable['joint']=={'2'}
    patterns=endpoint_patterns(2024,'reviewed_2024_scope',ids,f,['I','J'],pairs,t)
    assert sum(x['positive_value_native'] for x in patterns if x['exporter_mask']&3==3 and x['importer_mask']&3==3)==50
    ranked=strategic_rows(2024,'reviewed_2024_scope',pairs,target,{'271600':{'description':'Electrical energy'}},usable['I'],targets=['271600'])
    ex=next(x for x in ranked if x['product']=='271600' and x['dimension']=='exporter' and x['exporter']=='2')
    assert ex['positive_value_native']==40 and ex['baseline_both_value_native']==10 and ex['unusable_q_value_share']==1


def test_wdi_matrix_states_and_aggregates(tmp_path):
    page(tmp_path,'countries',[{'id':'AAA',**meta('A','AA')},{'id':'BBB',**meta('B','BB')},{'id':'CCC',**meta('C','CC')},{'id':'HIC',**meta('High income','XD',True)}])
    page(tmp_path,'I_metadata',[{'id':'I','name':'Test'}])
    def row(iso,nested,name,value): return {'indicator':{'id':'I'},'countryiso3code':iso,'country':{'id':nested,'value':name},'date':'2024','value':value}
    page(tmp_path,'I',[row('AAA','AA','A',2),row('BBB','BB','B',None),row('','XD','High income',4)])
    _,_,finite,_,matrix=wdi_states(tmp_path,{'configuration':{'years':[2024,2024],'indicators':['I']}})
    assert {r['wdi_id']:r['I'] for r in matrix}=={'AAA':'finite','BBB':'null','CCC':'absent'}
    assert finite['I','2024']=={'AAA'}


@pytest.fixture
def coverage_project(tmp_path):
    b=tmp_path/'data/raw/baci_hs92/b'; w=tmp_path/'data/raw/world_bank/w'; b.mkdir(parents=True); w.mkdir(parents=True)
    members={'BACI_HS92_Y2024_V202601.csv':['t','i','j','k','v','q'],'country_codes_x.csv':['country_code','country_name'],'product_codes_x.csv':['code','description']}
    files={
      'BACI_HS92_Y2024_V202601.csv':HEADER+'2024,1,2,010101,10,2\n2024,1,2,271600,20,\n2024,2,3,010101,30,3\n2024,3,1,010101,40,4\n',
      'country_codes_x.csv':'country_code,country_name,country_iso3,country_iso2\n1,A,AAA,AA\n2,B,BBB,BB\n3,C,CCC,CC\n',
      'product_codes_x.csv':'code,description\n010101,Test product\n271600,Electrical energy\n'}
    with zipfile.ZipFile(b/'a.zip','w') as z:
        for name,text in files.items():
            payload=text.encode('utf-8'); (b/name).write_bytes(payload); z.writestr(name,payload)
        z.writestr('BACI_HS92_Y1995_V202601.csv',HEADER+'1995,1,3,010101,5,1\n')
        z.writestr('BACI_HS92_Y2023_V202601.csv',HEADER+'2023,1,2,010101,10,1\n2023,1,2,010101,10,1\n2023,3,2,271600,20,\n')
        z.writestr('Readme.txt','Values in thousand USD and quantities in metric tons.')
    publish(tmp_path,'baci_hs92',b,{'members':members,'filename':'a.zip'})
    page(w,'countries',[{'id':'AAA',**meta('A','AA')},{'id':'BBB',**meta('B','BB')},{'id':'ZZZ',**meta('Absent','ZZ')},{'id':'HIC',**meta('High income','XD',True)}])
    indicators=['NY.GDP.MKTP.CD','SP.POP.TOTL','DT.DOD.DECT.CD']
    for code in indicators:
        page(w,code+'_metadata',[{'id':code,'name':code}]); rows=[]
        for year in (2023,2024):
            for iso,nested,name,val in [('AAA','AA','A',1),('BBB','BB','B',None if code=='DT.DOD.DECT.CD' or year==2023 else 2),('','XD','High income',3)]:
                rows.append({'indicator':{'id':code},'countryiso3code':iso,'country':{'id':nested,'value':name},'date':str(year),'value':val})
        page(w,code,rows)
    publish(tmp_path,'world_bank',w,{'indicators':indicators,'years':[2023,2024]})
    prior,_=run_inventory(tmp_path); audit,s=run_quality(tmp_path,prior)
    assert s['status']=='AUDIT_COMPLETE_REVIEW_REQUIRED'
    return tmp_path,b,w,prior,audit


def test_full_pipeline_and_reconciliation(coverage_project):
    root,b,w,prior,audit=coverage_project; before=[file_records(x) for x in (b,w,prior,audit)]
    out,s=run_coverage(root,audit)
    assert s['status']=='COVERAGE_COMPLETE_REVIEW_REQUIRED' and s['selected_years']==[1995,2023,2024]
    assert s['checks']['2024']=={'status':'PASS','grouped_rows_reconciled':10,'indicator_direction_rows_reconciled':6,'exact_key_uniqueness':'reused_02B_exact_audit'}
    assert s['structural_review_years']==[2023]
    assert s['annual'][0]['integration_scope']=='outside_acquired_wdi_period'
    assert s['annual'][1]['integration_scope']=='historical_identifier_only_scenario'
    assert s['annual'][2]['mapped_active_entities']==2
    rows=read_table(out/'integration_coverage.csv'); r=next(x for x in rows if x['year']=='2024' and x['bundle']==BASELINE)
    assert float(r['both_value_share'])==pytest.approx(.3)
    assert not any(x['year']=='1995' for x in rows)
    assert {x['wdi_id'] for x in read_table(out/'wdi_availability.csv')}=={'AAA','BBB','ZZZ'}
    assert verify_coverage(out)==s and len(verify_folder(out)['files'])==10
    assert before==[file_records(x) for x in (b,w,prior,audit)]
    assert not list(out.glob('*.sqlite')) and not list(out.glob('*.zip'))


def test_pilot_scope_and_artifact_tamper(coverage_project):
    root,_,_,_,audit=coverage_project; out,s=run_coverage(root,audit,years=[2024])
    assert s['status']=='PILOT_COMPLETE_REVIEW_REQUIRED' and s['selected_years']==[2024]
    assert verify_coverage(out)==s
    (out/'summary.json').write_text('{}',encoding='utf-8')
    with pytest.raises(Exception,match='Integrity mismatch'): verify_coverage(out)


def test_semantic_tamper_rehashed_manifest(coverage_project):
    root,_,_,_,audit=coverage_project; out,_=run_coverage(root,audit,years=[2024])
    path=out/'integration_coverage.csv'; rows=read_table(path)
    rows[0]['both_value_native']='0'; rows[0]['both_value_share']='0'
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    write_json(out/'manifest.json',{'status':'success','files':file_records(out)})
    assert verify_folder(out)
    with pytest.raises(ValueError,match='pattern recomputation mismatch'): verify_coverage(out)


def test_archive_member_must_equal_audited_extracted_csv(coverage_project):
    root,b,w,_,_=coverage_project
    p=b/'BACI_HS92_Y2024_V202601.csv'; p.write_bytes(p.read_bytes().replace(b',10,2',b',11,2'))
    cfg=json.loads((b/'manifest.json').read_text())['configuration']; publish(root,'baci_hs92',b,cfg)
    prior,_=run_inventory(root); audit,_=run_quality(root,prior)
    with pytest.raises(ValueError,match='archived CSV differs'): run_coverage(root,audit,years=[2024])


def test_unavailable_year_rejected(coverage_project):
    root,_,_,_,audit=coverage_project
    with pytest.raises(ValueError,match='Requested years unavailable'): run_coverage(root,audit,years=[2001])


def test_outside_wdi_pilot_only(coverage_project):
    root,_,_,_,audit=coverage_project; out,s=run_coverage(root,audit,years=[1995])
    assert s['status']=='PILOT_COMPLETE_REVIEW_REQUIRED' and s['annual'][0]['mapped_active_entities'] is None
    assert not read_table(out/'endpoint_patterns.csv') and not read_table(out/'integration_coverage.csv')
    assert verify_coverage(out)==s


def test_zero_value_denominator_is_not_zero_percent():
    a,t,g,p,pairs,target=scan_annual(io.StringIO(HEADER+'2024,1,2,010101,0,1\n'),2024,{'1':{},'2':{}},{'010101':{}})
    f=defaultdict(set); d=defaultdict(set); ids={'1':'AAA'}
    rows,_=coverage_rows(2024,'reviewed_2024_scope',ids,f,d,{'mapping_only':[]},pairs,t,g,{'AAA'})
    assert rows[0]['exporter_rows']==1 and rows[0]['both_rows']==0
    assert rows[0]['exporter_value_share'] is None and rows[0]['both_value_share'] is None


def test_wdi_year_mismatch_withholds_integration(coverage_project):
    root,b,_,_,_=coverage_project
    # Create a new, coherent synthetic acquisition snapshot with a wrong-year historical row.
    archive=b/'a.zip'
    with zipfile.ZipFile(archive) as z: contents={i.filename:z.read(i) for i in z.infolist()}
    contents['BACI_HS92_Y2023_V202601.csv']=HEADER.encode()+b'2022,1,2,010101,2,1\n'
    with zipfile.ZipFile(archive,'w') as z:
        for name,data in contents.items(): z.writestr(name,data)
    cfg=json.loads((b/'manifest.json').read_text())['configuration']; publish(root,'baci_hs92',b,cfg)
    prior,_=run_inventory(root); audit,_=run_quality(root,prior)
    out,s=run_coverage(root,audit,years=[2023]); a=s['annual'][0]
    assert a['integration_scope']=='withheld_year_mismatch' and a['issues']['year_mismatch']==1
    assert s['structural_review_years']==[2023] and not read_table(out/'integration_coverage.csv')
    assert verify_coverage(out)==s
