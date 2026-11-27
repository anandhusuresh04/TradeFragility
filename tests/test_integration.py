"""Targeted tests for temporal identity, cardinality, scope and reconciliation."""
import io
import json
import zipfile
import pytest
from tradefragility.exploration.integration import *
from tradefragility.exploration.inventory import run_inventory
from tradefragility.exploration.quality import run_quality
from tradefragility.exploration.coverage import run_coverage
from test_inventory import page,publish
from test_coverage import country,meta


def mapping_fixture():
    c={'276':country('Germany','DEU','DE'),'280':country('Fed. Rep. of Germany (...1990)','DEU','DE'),
       '56':country('Belgium','BEL','BE'),'58':country('Belgium-Luxembourg (...1998)','BEL','BE'),
       '729':country('Sudan','SDN','SD'),'736':country('Sudan (...2011)','SDN','SD'),
       '516':country('Namibia','NAM',''),'711':country('SACU (...1999)','SAC',''),'1':country('A','AAA','AA'),
       '728':country('South Sudan','SSD','SS')}
    m={i:meta(n,b) for i,b,n,*_ in RULES.values()}; m.update(AAA=meta('A','AA'),SSD=meta('South Sudan','SS'))
    p={r['baci_code']:r for r in integration_preview(c,m,set())['rows']}
    prior={k:{'status':'reviewed_2024_match','eligible_wdi_id':r[0]} for k,r in RULES.items()}
    prior.update({'1':{'status':'exact_match','eligible_wdi_id':'AAA'},'728':{'status':'exact_match','eligible_wdi_id':'SSD'}})
    for k in ('280','58','736','711'): prior[k]={'status':'historical_excluded','eligible_wdi_id':''}
    return c,m,p,prior


def test_temporal_rules_and_transition_year():
    c,m,p,prior=mapping_fixture(); active={'276','56','729','516','1','728'}
    for y in (2010,2011,2012,2024):
        r=temporal_mapping(y,active,c,m,p,prior,set(range(2010,2025)))
        assert all(r[k]['status']=='reviewed_temporal_identity' for k in ('276','56','516'))
        assert r['729']['wdi_id']==('SDN' if y>=2012 else '')
        assert r['728']['wdi_id']==('SSD' if y>=2012 else '')
        assert r['1']['status']=='provisional_identifier_match'
    assert not temporal_mapping(1995,active,c,m,p,prior,{2010})['276']['wdi_id']


@pytest.mark.parametrize('code,pred',[('276','280'),('56','58'),('729','736'),('516','711')])
def test_predecessor_overlap_withheld(code,pred):
    c,m,p,prior=mapping_fixture(); r=temporal_mapping(2012,{code,pred},c,m,p,prior,{2012})
    assert not r[code]['wdi_id'] and not r[pred]['wdi_id']


def test_no_mapping_on_conflicting_evidence():
    c,m,p,prior=mapping_fixture(); m['DEU']['name']='Different'
    assert not temporal_mapping(2012,{'276'},c,m,p,prior,{2012})['276']['wdi_id']
    m['NAM']['region']['id']='NA'
    assert not temporal_mapping(2012,{'516'},c,m,p,prior,{2012})['516']['wdi_id']


def test_join_retains_raw_keys_and_no_implicit_provisional():
    row=dict(t='2024',i='1',j='2',k='010101',v='5.001',q='')
    c={(2024,'1'):{'wdi_id':'AAA','status':'reviewed_temporal_identity'},(2024,'2'):{'wdi_id':'BBB','status':'provisional_identifier_match'}}
    idx={(2024,'AAA','I'):('finite',0),(2023,'BBB','I'):('finite',3)}
    x=endpoint_join(row,c,idx,['I']); assert x['trade']==row and x['exporter']['indicators']['I']==('finite',0) and x['importer']['indicators']['I']==('unmapped',None)
    assert endpoint_join(row,c,idx,['I'],allow_provisional=True)['importer']['indicators']['I']==('absent',None)


def test_duplicate_panel_rejected_and_zero_distinct_from_missing():
    row=dict(year=2024,wdi_id='AAA',indicator='NY.GDP.MKTP.CD',state='finite',value=0,scale_valid=False)
    idx=index_panel([row]); assert idx[2024,'AAA',row['indicator']]==('finite',0)
    with pytest.raises(ValueError,match='Duplicate'): index_panel([row,row])
    with pytest.raises(ValueError,match='Missing state'): index_panel([{**row,'state':'null'}])


def test_positive_denominator_and_joint_coverage():
    defs=definitions_for(['NY.GDP.MKTP.CD','SP.POP.TOTL']); idx={(2024,e,k):('finite',v) for e,v in [('AAA',1),('BBB',0)] for k in defs[BASELINE]}
    m={c:{'wdi_id':e} for c,e in [('1','AAA'),('2','BBB')]}; masks=eligible_masks(2024,m,idx,defs)
    assert masks['1'] & (1<<list(defs).index('scale_positive_gdp_population')) and not masks['2'] & (1<<list(defs).index('scale_positive_gdp_population'))
    text='t,i,j,k,v,q\n2024,1,2,010101,30,\n2024,2,1,020202,70,2\n'
    p,prod=scan_trade(io.StringIO(text),2024,masks,defs,{'010101','020202'}); d={r['bundle']:r for r in diagnostics(2024,p,prod,masks,defs)}
    r=d['scale_positive_gdp_population']; assert r['exporter_value_share']==.3 and r['importer_value_share']==.7 and r['both_value_share']==0 and r['both_products']==0
    assert d[BASELINE]['both_value_share']==1 and d[BASELINE]['both_products']==2


def test_pair_product_selection_same_product_different_endpoints():
    defs={'mapping_only':[],BASELINE:['I']}; masks={'1':3,'2':1,'3':3}
    p,prod=scan_trade(io.StringIO('t,i,j,k,v,q\n2024,1,2,010101,10,\n2024,1,3,010101,20,\n2024,2,3,020202,30,\n'),2024,masks,defs,{'010101','020202'})
    r=diagnostics(2024,p,prod,masks,defs)[1]; assert r['both_pairs']==1 and r['both_products']==1 and r['both_value_native']==20 and r['importer_value_native']==50
    assert prod['010101'][-2:]==[1,20]


@pytest.fixture
def integration_project(tmp_path):
    b=tmp_path/'data/raw/baci_hs92/b'; w=tmp_path/'data/raw/world_bank/w'; b.mkdir(parents=True); w.mkdir(parents=True)
    files={'BACI_HS92_Y2024_V202601.csv':'t,i,j,k,v,q\n2024,1,2,010101,10,\n2024,2,1,010101,20,2\n',
           'country_codes_x.csv':'country_code,country_name,country_iso3,country_iso2\n1,A,AAA,AA\n2,B,BBB,BB\n',
           'product_codes_x.csv':'code,description\n010101,Test\n'}
    members={n:s.splitlines()[0].split(',') for n,s in files.items()}
    with zipfile.ZipFile(b/'a.zip','w') as z:
        for n,s in files.items(): payload=s.encode(); (b/n).write_bytes(payload); z.writestr(n,payload)
        z.writestr('BACI_HS92_Y2023_V202601.csv','t,i,j,k,v,q\n2023,1,2,010101,40,1\n2023,2,1,010101,60,2\n')
        z.writestr('Readme.txt','Values in thousand USD and quantities in metric tons.')
    publish(tmp_path,'baci_hs92',b,{'members':members,'filename':'a.zip'})
    page(w,'countries',[{'id':'AAA',**meta('A','AA')},{'id':'BBB',**meta('B','BB')},{'id':'HIC',**meta('High income','XD',True)}])
    indicators=['NY.GDP.MKTP.CD','SP.POP.TOTL','DT.DOD.DECT.CD']
    for k in indicators:
        page(w,k+'_metadata',[{'id':k,'name':SEMANTICS[k][0],'unit':'','sourceNote':'Synthetic fixture'}]); data=[]
        for y in (2023,2024):
            for e,b2,n,v in [('AAA','AA','A',1),('BBB','BB','B',None if k=='DT.DOD.DECT.CD' else 2),('','XD','High income',4)]:
                data.append(dict(indicator={'id':k},countryiso3code=e,country={'id':b2,'value':n},date=str(y),value=v))
        page(w,k,data)
    publish(tmp_path,'world_bank',w,{'indicators':indicators,'years':[2023,2024]})
    inv,_=run_inventory(tmp_path); aud,_=run_quality(tmp_path,inv); cov,_=run_coverage(tmp_path,aud)
    return tmp_path,b,w,inv,aud,cov


def test_end_to_end_and_preservation(integration_project):
    root,b,w,inv,aud,cov=integration_project; before=[file_records(x) for x in (b,w,inv,aud,cov)]
    out,s=run_integration(root,cov,aud); assert s['status']=='INTEGRATION_COMPLETE_REVIEW_REQUIRED'
    assert sum(r['rows'] for r in s['checks'])==4 and verify_integration(out,cov)['selected_years']==[2023,2024]
    assert len(read_table(out/'economy_indicator_year.csv'))==12 and all(r['wdi_id']!='HIC' for r in read_table(out/'economy_indicator_year.csv'))
    assert before==[file_records(x) for x in (b,w,inv,aud,cov)]
    assert run_integration(root,cov,aud,years=[2024])[1]['status']=='PILOT_COMPLETE_REVIEW_REQUIRED'


def test_rehashed_incorrect_coverage_rejected(integration_project):
    root,_,_,_,aud,cov=integration_project; out,_=run_integration(root,cov,aud)
    path=out/'population_coverage.csv'; rows=read_table(path); rows[0]['both_value_share']='0.123'; write_table(path,rows,list(rows[0])); write_json(out/'manifest.json',{'status':'success','files':file_records(out)})
    with pytest.raises(ValueError,match='Diagnostic mismatch'): verify_integration(out,cov)


def test_crosswalk_index_refuses_duplicate_and_aggregate():
    r=dict(year=2024,baci_code='1',wdi_id='AAA',status='provisional_identifier_match')
    assert index_crosswalk([r],{'AAA'})[2024,'1']==r
    with pytest.raises(ValueError,match='Duplicate crosswalk key'): index_crosswalk([r,r],{'AAA'})
    with pytest.raises(ValueError,match='duplicate WDI target'): index_crosswalk([r,{**r,'baci_code':'2'}],{'AAA'})
    with pytest.raises(ValueError,match='aggregate'): index_crosswalk([{**r,'wdi_id':'HIC'}],{'AAA'})
