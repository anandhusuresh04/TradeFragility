"""Independent mathematical and integration-path tests; no live BACI scan."""
import io
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from tradefragility.exploration import concentration as c

E=['01','02','03','04','784']; K=['010111','010112','9999AA']
ROWS=[('01','02','010111',30),('03','02','010111',50),('01','02','010112',20),('784','02','010111',50),('04','02','010111',50),('02','01','9999AA',7),('03','04','010111',1e-8)]

def parse(rows=ROWS,chunk=2,expected=None):
    stream=io.StringIO('t,i,j,k,v,q\n'+''.join(f'1999,{i},{j},{k},{v},\n' for i,j,k,v in rows))
    return c.parse_annual(stream,1999,E,K,len(rows) if expected is None else expected,chunk)

@pytest.mark.parametrize('values,h', [([1],1),([1,1],.5),([1,1,1,1],.25),([80,10,10],.66),([70,20,10],.54),([90,8,1,1],.8166)])
def test_known_concentration(values,h):
    v=np.array(values,dtype=float); r=c.reduce_markets(np.zeros(len(v),dtype=int),np.arange(len(v)),v).iloc[0]
    assert r.hhi==pytest.approx(h) and 1/r.hhi==pytest.approx(1/h)
    assert r.top3_value==sum(sorted(values,reverse=True)[:3])

@pytest.mark.parametrize('chunk',[1,2,3,50])
def test_invariance_and_ties(chunk):
    a,v=parse(); b,w=parse(list(reversed(ROWS)),chunk)
    for d in ['import','export']:
        m=c.market_table(a,v,E,K,d); n=c.market_table(b,w,E,K,d); c.equivalent(m,n,['entity_code','product_code'])
        assert m.partner_count.sum()==len(ROWS) and math.isclose(m.market_value.sum(),sum(v))
    m=c.market_table(a,v,E,K,'import'); r=m[(m.entity_code=='02')&(m.product_code=='010111')].iloc[0]
    assert (r.partner_count,r.top1_value,r.top3_value,r.dominant_tie_count,r.dominant_partner_code)==(4,50,150,3,'03')
    assert r.hhi==pytest.approx((30**2+3*50**2)/180**2)
    assert '9999AA' in set(m.product_code) and '010111' in set(m.product_code)
    c.equivalent(c.pair_table(a,v,E),c.pair_table(b,w,E),['exporter_code','importer_code'])

@pytest.mark.parametrize('chunk',[1,2,100])
def test_duplicate_rejected(chunk):
    with pytest.raises(ValueError,match='repeated key'): parse(ROWS+[ROWS[0]],chunk)

@pytest.mark.parametrize('value',[0,-1,float('nan'),float('inf'),1e200,1e-200,1e-161])
def test_invalid_values(value):
    with pytest.raises(ValueError): parse([('01','02','010111',value)])

@pytest.mark.parametrize('row',[('1','02','010111',1),('01','01','010111',1),('01','02','10111',1)])
def test_invalid_identifiers(row):
    with pytest.raises(ValueError): parse([row])

def test_wrong_row_count():
    with pytest.raises(ValueError): parse(expected=len(ROWS)+1)
    with pytest.raises(ValueError): parse(expected=len(ROWS)-1)

def test_aggregate_before_square_and_gap():
    a,v=parse([('01','02','010111',30),('01','02','010112',20),('03','02','010111',50)])
    m=c.market_table(a,v,E,K,'import'); p=c.pair_table(a,v,E); r=c.entity_table(p,m,'import').iloc[0]
    assert r.aggregate_hhi==.5 and r.dominant_tie_count==2 and r.dominant_partner_code=='01'
    assert r.weighted_product_hhi==pytest.approx(.625) and r.aggregation_gap==pytest.approx(.125)
    assert c.reference_metrics([('01',30),('01',20),('03',50)])['hhi']==.5
    with pytest.raises(ValueError): c.entity_table(p,m.iloc[:1],'import')

def test_restricted_denominator_and_coverage():
    a,v=parse(); up={'persistent_entities':{'01','02','03','04'},'persistent_products':{'010111'}}
    full=c.market_table(a,v,E,K,'import'); mask=c.scope_mask(a,E,K,up,'neither_endpoint_uae'); m=c.market_table(a[:,mask],v[mask],E,K,'import'); p=c.pair_scope(c.pair_table(a,v,E),up,'neither_endpoint_uae')
    c.restricted_check(full,m,'neither_endpoint_uae',up,p,'import'); r=m[(m.entity_code=='02')&(m.product_code=='010111')].iloc[0]
    assert r.market_value==130 and r.top3_value==130 and r.hhi==pytest.approx((30**2+50**2+50**2)/130**2)
    assert c.coverage_row(full,m)['retained_record_count']==len(ROWS)-1
    with pytest.raises(ValueError): c.restricted_check(full,full,'neither_endpoint_uae',up,p,'import')

def test_empty_market_is_absent():
    a,v=parse(); r=c.market_table(a[:,:0],v[:0],E,K,'import'); assert len(r)==0

def test_history_decomposition_and_entry_exit():
    a=pd.DataFrame({'entity_code':['A','B','X'],'product_code':['P']*3,'market_value':[25.,75.,10.],'hhi':[.8,.2,1.]})
    b=pd.DataFrame({'entity_code':['A','B','E'],'product_code':['P']*3,'market_value':[50.,50.,20.],'hhi':[.7,.3,1.]})
    r=c.compare_history(a,b); assert r['shared_markets']==2 and r['entered_markets']==r['exited_markets']==1
    assert r['within_market_component']==pytest.approx(.025) and r['monetary_composition_component']==pytest.approx(.125)
    assert r['entered_value_to']==20 and r['exited_value_from']==10 and abs(r['decomposition_residual'])<1e-12
    r=c.compare_history(a,b[b.entity_code=='E']); assert r['matched_weighted_hhi_from'] is None

def test_roundtrip_and_benchmarks(tmp_path):
    a,v=parse(); m=c.market_table(a,v,E,K,'import'); p=tmp_path/'test.csv.gz'; c.write_frame(m,p); c.equivalent(m,c.read(p),['entity_code','product_code']); assert set(c.read(p).product_code)==set(m.product_code)
    assert len(c.benchmark(m,tmp_path,1999))==2 and len(c.algorithm_benchmark(a,v,E,K,1999))==6

def test_source_reference_and_readback(tmp_path):
    a,v=parse(); m=c.market_table(a,v,E,K,'import'); p=c.pair_table(a,v,E); r=c.entity_table(p,m,'import'); x=m[m.product_code=='010111'].iloc[0]; entity=r[r.entity_code==x.entity_code].iloc[0]; targets={('import','full',x.entity_code,x.product_code):x.to_dict(),('import','full',entity.entity_code,'*'):entity.rename({'trade_value':'market_value','aggregate_hhi':'hhi'}).to_dict()}
    stream=io.StringIO('t,i,j,k,v,q\n'+''.join(f'1999,{i},{j},{k},{v},\n' for i,j,k,v in ROWS))
    vectors,checks=c.reference_extract(stream,1999,targets,{}); c.write_frame(vectors,tmp_path/'references/1999_vectors.csv.gz'); c.write_frame(pd.DataFrame(checks),tmp_path/'references/1999_checks.csv'); c.write_frame(m,c.market_path(tmp_path,1999,'import','full'))
    r=r.assign(year=1999,direction='import',scope='full'); c.reference_readback(tmp_path,1999,{'entity_concentration.csv':r},complete=False); assert '010111' in set(c.read(tmp_path/'references/1999_vectors.csv.gz').source_product_code)

def test_conservation_and_bad_market():
    a,v=parse(); p=c.pair_table(a,v,E); i=c.market_table(a,v,E,K,'import'); e=c.market_table(a,v,E,K,'export')
    assert i.partner_count.sum()==e.partner_count.sum()==p.record_count.sum()==len(v)
    assert math.isclose(i.market_value.sum(),p.trade_value.sum()) and math.isclose(e.market_value.sum(),p.trade_value.sum())
    i.loc[0,'hhi']=0
    with pytest.raises(ValueError): c.validate_markets(i)

def test_scope_is_not_default(tmp_path):
    with pytest.raises(ValueError,match='four-year'): c.run_pilot(tmp_path,None,None,None,range(1995,2025))


def test_synthetic_end_to_end_pilot_and_verifier(tmp_path,monkeypatch):
    """Exercise all publication/readback paths on synthetic inputs; real provenance tested separately."""
    import zipfile
    from tradefragility.exploration.exploratory import endpoint_review,pair_transitions
    root=tmp_path; base=root/'artifacts/exploration'; base.mkdir(parents=True); cov=base/c.C_RUN; cov.mkdir(); audit=base/'02b-a7d74ccbd56b'; audit.mkdir(); (audit/'a').write_text('fixture'); am={'status':'success','files':c.file_records(audit)}; c.write_json(audit/'manifest.json',am); c.write_json(cov/'summary.json',{'prior_audit':{'path':audit.name,'manifest':am}})
    snap=root/'snapshot'; snap.mkdir(); (snap/'country_codes_fixture.csv').write_text('country_code\n'+'\n'.join(E)+'\n'); (snap/'product_codes_fixture.csv').write_text('code\n'+'\n'.join(K)+'\n')
    annual=[]; geo=[]; prod=[]; pair=[]
    with zipfile.ZipFile(snap/'baci.zip','w') as z:
        for y in range(1995,2025):
            # Only the authorized fixture years are read by the pilot. 2022 is derived comparator.
            rows=ROWS if y!=2024 else [r for r in ROWS if r[0]!='784']; data='t,i,j,k,v,q\n'+''.join(f'{y},{i},{j},{k},{v},\n' for i,j,k,v in rows); name=f'BACI_HS92_Y{y}_V202601.csv'; z.writestr(name,data)
            if y not in (*c.PILOT,2022): continue
            a,v=c.parse_annual(io.StringIO(data),y,E,K,len(rows),2); p=c.pair_table(a,v,E); i=c.market_table(a,v,E,K,'import'); e=c.market_table(a,v,E,K,'export')
            annual.append(dict(year=y,rows=len(rows),positive_value_native=math.fsum(v),distinct_importers=i.entity_code.nunique(),distinct_exporters=e.entity_code.nunique(),distinct_products=i.product_code.nunique(),distinct_bilateral_pairs=len(p),archive_member=name,archive_uncompressed_bytes=len(data.encode())))
            for role,m in [('importer',i),('exporter',e)]:
                for code,g in m.groupby('entity_code'): geo.append(dict(year=y,role=role,code=code,rows=int(g.partner_count.sum()),positive_value_native=math.fsum(g.market_value)))
            for code,g in i.groupby('product_code'): prod.append(dict(year=y,code=code,rows=int(g.partner_count.sum()),positive_value_native=math.fsum(g.market_value)))
            pair.append(p.rename(columns={'exporter_code':'exporter','importer_code':'importer','record_count':'rows','trade_value':'value_native'}).assign(year=y))
    annual=pd.DataFrame(annual).set_index('year'); pairs=pd.concat(pair,ignore_index=True); latest=pairs[pairs.year>=2022]; ep,et,_=endpoint_review(latest,annual,pair_transitions(latest,annual)); et['retention']=et.retention.map(lambda x:'' if pd.isna(x) else x)
    manifest={'snapshot':'data/raw/baci_hs92/snapshot','configuration':{'version':'202601','filename':'baci.zip','members':{'country_codes_fixture.csv':[],'product_codes_fixture.csv':[]}}}; up=dict(source=manifest,manifests={},prior_audit={'path':audit.name,'manifest':am},annual=annual,geo=pd.DataFrame(geo),products=pd.DataFrame(prod),pairs=pairs,ep=ep,et=et,persistent_entities=set(E)-{'784'},persistent_products={'010111','010112'})
    monkeypatch.setattr(c,'upstream',lambda *args:up); monkeypatch.setattr(c,'select_snapshot',lambda *args:(snap,manifest)); monkeypatch.setattr(c,'guard',lambda *args:None)
    out,s=c.run_pilot(root,cov,None,None,chunk_size=2); assert s['status']==c.STATUS and out.name==s['run_id']
    assert c.verify_pilot(out,cov,None,None)['selected_years']==list(c.PILOT)
    # Mutate numerical evidence and rehash: verifier must reject beyond mere hash verification.
    m=c.read(c.market_path(out,1999,'import','full')); m.loc[0,'hhi']=0.; c.write_frame(m,c.market_path(out,1999,'import','full')); c.write_json(out/'manifest.json',{'status':'success','files':c.file_records(out)})
    with pytest.raises(ValueError,match='invariant'): c.verify_pilot(out,cov,None,None)


def test_unsafe_aggregate_square_rejected():
    # Each input square is representable, but squaring a grouped total is not.
    with pytest.raises(ValueError,match='Unsafe squared'):
        c.reduce_markets(np.array([0,0]),np.array([0,1]),np.array([8e153,8e153]))
