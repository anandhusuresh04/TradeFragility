import csv
import json
from pathlib import Path
import pytest
from tradefragility.exploration.quality import trade_audit, reconcile_entity, wdi_audit, run_quality, number
from tradefragility.exploration.inventory import run_inventory
from tradefragility.acquisition.manifest import file_records, verify_folder
from test_inventory import project, publish, page


def test_exact_duplicates_and_exposure(tmp_path):
    p=tmp_path/'BACI_HS92_Y2024_V202601.csv'
    p.write_text('t,i,j,k,v,q\n2024,1,2,010101,10,\n2024,1,2,010101,10,\n2024,1,2,010101,20,2\n2024,2,1,010101,60,3\n2024,2,1,010102,NaN,-1\n2024,1\n')
    r,d=trade_audit(p,{'1':{},'2':{}},{'010101':{},'010102':{}},tmp_path/'keys.db')
    assert r['rows']==6 and r['width_valid_rows']==5
    assert r['keys']['distinct']==3 and r['keys']['duplicate_groups']==1 and r['keys']['excess_rows']==2
    assert r['keys']['groups_with_different_raw_payload']==1 and r['keys']['rows_different_from_first_raw_payload']==1
    assert r['quantity']['positive_value_native']==100 and r['quantity']['blank_q_value_share']==pytest.approx(.2)
    assert r['quantity']['blank_q_row_share']==pytest.approx(.4)
    assert r['issues']=={'q_blank':2,'v_nonfinite':1,'q_negative':1,'malformed_rows':1}
    assert d['product']['010101'][0]==4


@pytest.mark.parametrize('raw,status', [('','blank'),('NaN','nonfinite'),('inf','nonfinite'),('x','nonnumeric'),('-1','negative'),('0','zero'),('1','positive')])
def test_numeric(raw,status): assert number(raw)[0]==status


def test_identity_reconciliation():
    meta={'AAA':{'name':'Alpha','iso2Code':'AA','region':{'id':'X'}},'AGG':{'name':'Group','iso2Code':'AG','region':{'id':'NA'}}}
    by={'AA':['AAA'],'AG':['AGG']}
    def row(iso,nested,name): return {'countryiso3code':iso,'country':{'id':nested,'value':name}}
    assert reconcile_entity(row('AAA','AA','Alpha'),meta,by)==('economy','AAA','direct_id')
    assert reconcile_entity(row('','AG','Group'),meta,by)==('candidate_aggregate','AGG','missing_iso3_unique_iso2_name')
    assert reconcile_entity(row('','AA','Wrong'),meta,by)[0]=='unresolved'
    assert reconcile_entity(row('AAA','AG','Group'),meta,by)[0]=='conflict'
    assert reconcile_entity(row('XXX','AA','Alpha'),meta,by)[0]=='unresolved'
    assert reconcile_entity(row('','AA','Alpha'),meta,{'AA':['AAA','AGG']})[0]=='unresolved'


def test_wdi_metadata_presence_and_missing_ids(tmp_path):
    page(tmp_path,'countries',[{'id':'AAA','iso2Code':'AA','name':'Alpha','region':{'id':'X'}},{'id':'AGG','iso2Code':'AG','name':'Group','region':{'id':'NA'}},{'id':'ZZZ','iso2Code':'ZZ','name':'Absent','region':{'id':'NA'}}])
    page(tmp_path,'I_metadata',[{'id':'I','name':'Test'}])
    page(tmp_path,'I',[{'indicator':{'id':'I'},'country':{'id':'AA','value':'Alpha'},'countryiso3code':'AAA','date':'2024','value':3}, {'indicator':{'id':'I'},'country':{'id':'AG','value':'Group'},'countryiso3code':'','date':'2024','value':None}])
    r,_,finite,_=wdi_audit(tmp_path,{'configuration':{'indicators':['I'],'years':[2024,2024]}})
    assert r['reconciliation'][0]['returned_rows']==2 and r['reconciliation'][0]['metadata_absent_after_candidates']==1
    assert r['reconciliation'][0]['candidate_only_metadata_ids']==1
    assert r['identifier_exceptions'][0]['candidate_metadata_id']=='AGG'
    assert finite[('I','2024')]=={'AAA'}
    assert r['problems']=={}


def test_full_pipeline_and_integrity(project):
    root,b,w=project; before=(file_records(b),file_records(w))
    prior,_=run_inventory(root)
    out,s=run_quality(root,prior)
    assert s['status']=='REVIEW_REQUIRED'  # zero v and negative q in fixture
    assert s['scientific_readiness']=='NOT_ESTABLISHED'
    assert s['trade'][0]['keys']['excess_rows']==0
    assert s['integration']['counts']=={'exact_match':1,'unmatched':1}
    assert len(verify_folder(out)['files'])==10
    assert before==(file_records(b),file_records(w))
    assert not list(out.glob('*.sqlite'))
    (out/'summary.json').write_text('{}')
    with pytest.raises(Exception,match='Integrity mismatch'): verify_folder(out)


def test_clean_audit_still_requires_review(project):
    root,b,w=project; p=b/'BACI_HS92_Y2024_V202601.csv'
    p.write_text('t,i,j,k,v,q\n2024,1,2,010101,10,\n')
    cfg=json.loads((b/'manifest.json').read_text())['configuration']; publish(root,'baci_hs92',b,cfg)
    prior,_=run_inventory(root); _,s=run_quality(root,prior)
    assert s['status']=='AUDIT_COMPLETE_REVIEW_REQUIRED' and s['blockers']==[]
    assert s['scientific_readiness']=='NOT_ESTABLISHED'


def test_reject_stale_integration(project):
    root,_,_=project; prior,_=run_inventory(root)
    r=json.loads((prior/'inventory.json').read_text()); r['integration']={'status':'unresolved'}
    (prior/'inventory.json').write_text(json.dumps(r)); (prior/'manifest.json').write_text(json.dumps({'status':'success','files':file_records(prior)}))
    with pytest.raises(ValueError,match='Regenerate Phase 02A'): run_quality(root,prior)


def test_release_notes_and_reference_validation(tmp_path):
    import zipfile
    from tradefragility.exploration.quality import read_release_notes, reference
    with zipfile.ZipFile(tmp_path/'source.zip','w') as z:
        z.writestr('Readme.txt','Synthetic unit documentation')
    assert read_release_notes(tmp_path,{'configuration':{'filename':'source.zip'}})['text']=='Synthetic unit documentation'
    p=tmp_path/'codes.csv';p.write_text('code,name\n001,A\n001,B\n')
    with pytest.raises(ValueError,match='duplicate reference key'): reference(p,'code')


def test_wdi_duplicate_and_nonfinite(tmp_path):
    page(tmp_path,'countries',[{'id':'AAA','iso2Code':'AA','name':'Alpha','region':{'id':'X'}}])
    page(tmp_path,'I_metadata',[{'id':'I','name':'Test'}])
    row={'indicator':{'id':'I'},'country':{'id':'AA','value':'Alpha'},'countryiso3code':'AAA','date':'2024','value':3}
    page(tmp_path,'I',[row,{**row,'value':True}])
    r,_,_,_=wdi_audit(tmp_path,{'configuration':{'indicators':['I'],'years':[2024,2024]}})
    assert r['problems']=={'duplicate_nested_id_year':1,'duplicate_resolved_id_year':1,'invalid_or_absent_value':1}
    assert r['economy_coverage'][0]['invalid_rows']==1


def test_quality_rejects_raw_tamper(project):
    root,b,_=project; prior,_=run_inventory(root)
    (b/'country_codes_x.csv').write_text('tampered')
    with pytest.raises(Exception,match='Integrity mismatch'): run_quality(root,prior)


@pytest.mark.parametrize('code,iso,iso2,name,historical', [
    ('276','DEU','DE','Germany','280'),('56','BEL','BE','Belgium','58'),('729','SDN','SD','Sudan','736')])
def test_reviewed_contemporary_and_historical(code,iso,iso2,name,historical):
    from tradefragility.exploration.quality import reviewed_country_match
    r={'baci_code':code,'iso3':iso,'status':'ambiguous_baci_iso3'}
    c={'country_iso2':iso2,'country_name':name}
    m={iso:{'iso2Code':iso2,'name':name,'region':{'id':'X'}}}
    assert reviewed_country_match(r,c,m,2024,True)[::3]==('reviewed_2024_match',iso)
    assert reviewed_country_match(r,c,m,2010,True)[3] is None
    assert reviewed_country_match(r,c,m,2024,False)[3] is None
    assert reviewed_country_match(r,{**c,'country_iso2':'XX'},m,2024,True)[3] is None
    assert reviewed_country_match(r,{**c,'country_name':'Wrong'},m,2024,True)[3] is None
    assert reviewed_country_match({**r,'baci_code':historical},c,m,2024,True)[0]=='historical_excluded'
    assert reviewed_country_match({**r,'baci_code':historical,'status':'exact_match'},c,m,1995,True)[3] is None
    assert reviewed_country_match(r,c,{iso:{**m[iso],'region':{'id':'NA'}}},2024,True)[3] is None


def test_namibia_evidence_and_no_unsupported_join():
    from tradefragility.exploration.quality import reviewed_country_match
    r={'baci_code':'516','iso3':'NAM','status':'exact_match'}
    c={'country_iso2':'','country_name':'Namibia'}
    m={'NAM':{'iso2Code':'NA','name':'Namibia','region':{'id':'X'}}}
    assert reviewed_country_match(r,c,m,2024,True)[::3]==('reviewed_2024_match','NAM')
    assert reviewed_country_match(r,c,m,2023,True)[3] is None
    assert reviewed_country_match(r,{**c,'country_name':'Other'},m,2024,True)[3] is None
    assert reviewed_country_match({**r,'baci_code':'999'},c,m,2024,True)[3] is None
    assert reviewed_country_match({**r,'status':'unmatched'},c,m,2024,True)[3] is None


def test_source_encoding_evidence_and_exact_repairs(tmp_path):
    import zipfile
    from tradefragility.exploration.quality import country_display_names, reference, NAME_REPAIRS
    p=tmp_path/'country_codes_x.csv'; data='country_code,country_name\n'+''.join(f'{k},{v.encode("utf-8").decode("latin-1")}\n' for k,v in NAME_REPAIRS.items())+'1,Éire\n2,FÃ¶o\n'
    p.write_bytes(data.encode('utf-8')); before=p.read_bytes()
    with zipfile.ZipFile(tmp_path/'a.zip','w') as z: z.writestr(p.name,before)
    m={'configuration':{'filename':'a.zip'}}
    names,e=country_display_names(tmp_path,m,p.name,reference(p,'country_code'))
    assert e['origin']=='mojibake_already_in_source_text' and e['archive_bytes_equal']
    assert len(e['repairs'])==4 and all(names[k]==v for k,v in NAME_REPAIRS.items())
    assert names['1']=='Éire' and names['2']=='FÃ¶o' and len(e['unresolved_suspect_labels'])==1
    assert p.read_bytes()==before
    p.write_bytes(before+b'3,Other\n')
    with pytest.raises(ValueError,match='bytes differ'): country_display_names(tmp_path,m,p.name,reference(p,'country_code'))


def test_measurement_confirmation_requires_release_text():
    from tradefragility.exploration.quality import measurement_review
    assert measurement_review({'status':'captured_for_review','text':'Values in thousand USD and quantities in metric tons.'})['status']=='RELEASE_UNITS_CONFIRMED'
    assert measurement_review({'status':'captured_for_review','text':'Values in USD.'})['status']=='REVIEW_REQUIRED'


def test_all_five_aggregate_candidates_never_enter_economy_sets(tmp_path):
    from tradefragility.exploration.quality import AGGREGATE_CANDIDATES
    metadata=[{'id':iso,'name':name,'iso2Code':nested,'region':{'id':'NA'}} for nested,(iso,name) in AGGREGATE_CANDIDATES.items()]
    metadata.append({'id':'AAA','name':'Alpha','iso2Code':'AA','region':{'id':'X'}})
    page(tmp_path,'countries',metadata); page(tmp_path,'I_metadata',[{'id':'I'}])
    rows=[{'indicator':{'id':'I'},'country':{'id':m['iso2Code'],'value':m['name']},'countryiso3code':'' if m['id']!='AAA' else 'AAA','date':'2024','value':10} for m in metadata]
    page(tmp_path,'I',rows)
    r,_,finite,direct=wdi_audit(tmp_path,{'configuration':{'indicators':['I'],'years':[2024,2024]}})
    assert finite[('I','2024')]==direct['2024']=={'AAA'}
    assert {(x['nested_id'],x['candidate_metadata_id']) for x in r['identifier_exceptions']}=={(k,v[0]) for k,v in AGGREGATE_CANDIDATES.items()}
    assert all(x['category']=='candidate_aggregate' for x in r['identifier_exceptions'])
    assert len(r['economy_coverage'])==1


def test_revised_full_pipeline_coverage(project):
    import zipfile
    root,b,w=project
    cfg=json.loads((b/'manifest.json').read_text())['configuration']
    cn='country_codes_x.csv'; tn='BACI_HS92_Y2024_V202601.csv'
    country='country_code,country_name,country_iso3,country_iso2\n276,Germany,DEU,DE\n280,Historical Germany,DEU,DE\n516,Namibia,NAM,\n490,Other Asia,S19,\n'
    trade='t,i,j,k,v,q\n2024,276,516,010101,80,1\n2024,490,276,010101,20,\n'
    (b/cn).write_text(country,encoding='utf-8'); (b/tn).write_text(trade,encoding='utf-8')
    with zipfile.ZipFile(b/'a.zip','w') as z:
        for name in cfg['members']: z.write(b/name,name)
        z.writestr('Readme.txt','Values in thousand USD and quantities in metric tons.')
    publish(root,'baci_hs92',b,cfg)
    page(w,'countries',[{'id':'DEU','name':'Germany','iso2Code':'DE','region':{'id':'X'}},{'id':'NAM','name':'Namibia','iso2Code':'NA','region':{'id':'X'}},{'id':'HIC','name':'High income','iso2Code':'XD','region':{'id':'NA'}}])
    page(w,'ABC',[{'indicator':{'id':'ABC'},'country':{'id':nested,'value':name},'countryiso3code':iso,'date':'2024','value':val} for nested,name,iso,val in [('DE','Germany','DEU',3),('NA','Namibia','NAM',None),('XD','High income','',99)]])
    publish(root,'world_bank',w,{'indicators':['ABC'],'years':[2024,2024]})
    before=(file_records(b),file_records(w)); prior,_=run_inventory(root); out,s=run_quality(root,prior)
    assert s['blockers']==[] and s['scientific_readiness']=='NOT_ESTABLISHED'
    assert s['reviewed_mapping_counts_by_year']['2024']=={'reviewed_2024_match':2,'historical_excluded':1,'unmatched':1}
    assert [x['eligible_value_share'] for x in s['directional_mapping_coverage']]==[.8,1.0]
    with (out/'matched_trade_wdi_coverage.csv').open() as f: rows=list(csv.DictReader(f))
    assert [float(x['covered_value_share']) for x in rows]==[.8,.2]
    assert s['aggregate_mapping_review'][0]['review_status']=='confirmed_aggregate_only'
    assert before==(file_records(b),file_records(w)) and len(verify_folder(out)['files'])==10
    assert run_quality(root,prior)[0]!=out


def test_direct_aggregate_is_not_direct_economy(tmp_path):
    page(tmp_path,'countries',[{'id':'HIC','name':'High income','iso2Code':'XD','region':{'id':'NA'}}])
    page(tmp_path,'I_metadata',[{'id':'I'}])
    page(tmp_path,'I',[{'indicator':{'id':'I'},'country':{'id':'XD','value':'High income'},'countryiso3code':'HIC','date':'2024','value':1}])
    r,_,finite,direct=wdi_audit(tmp_path,{'configuration':{'indicators':['I'],'years':[2024,2024]}})
    assert not finite[('I','2024')] and not direct['2024']
    assert r['reconciliation'][0]['direct_aggregates']==1 and not r['economy_coverage']
