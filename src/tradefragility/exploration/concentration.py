"""Notebook 02 pilot only. Native BACI monetary values, no WDI filtering.
One annual member in compact arrays; exact key bitmap; deterministic grouped reductions.
"""
import csv
import io
import json
import logging
import math
import platform
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
from tradefragility.acquisition.manifest import verify_folder, file_records, write_json, now
from .coverage import annual_members, require
from .inventory import select_snapshot
from .quality import reference

PILOT = (1999, 2000, 2023, 2024)
HISTORICAL = tuple(range(1995, 2025))
HISTORICAL_STATUS = 'HISTORICAL_COMPLETE_REVIEW_REQUIRED'
HISTORICAL_AUTHORIZATION = 'AUTHORIZE_N02_1995_2024'
ACCEPTED_PILOT = '02e-n02-pilot-5889a8ac2cc2'

HISTORICAL_QUALIFICATIONS = [
    'Recorded concentration is not domestic economic dependency.',
    'HHI and top shares do not establish vulnerability or substitutability.',
    'Nominal current USD is not real trade volume.',
    'Persistent populations are retrospective.',
    'Historical territorial and product semantics remain qualified.',
    '1999–2000 observation discontinuity requires sensitivity treatment.',
    'The UAE-associated reporting mechanism remains unresolved.',
    'Neither-endpoint UAE is conditional, not corrected global data.',
    'Historical accounting is descriptive, not causal.',
    'Reference markets are targeted validation cases, not a representative sample.',
    'Complete partner membership is not independently reconstructed for every market.',
    'No independent exhaustive raw-source reauthentication is claimed.',
]
C_RUN = '02c-b3966815882a'
D_RUN = '02d-a766aec8645c'
N_RUN = '02e-n01-342c2dd44f30'
STATUS = 'PILOT_COMPLETE_REVIEW_REQUIRED'
VALUE = 'positive_value_native'
EPS = 1e-12
MONEY_ATOL = 1e-8
MONEY_RTOL = 1e-12
MIN_NORMAL = np.finfo(np.float64).tiny
MIN_FREE = 8 * 1024**3  # conservative operational guard, not predicted output size
MIN_RAM = 3 * 1024**3
LOG = logging.getLogger(__name__)
SCOPES = ('full', 'persistent_both_endpoints', 'neither_endpoint_uae')
FIELDS = ['market_value','partner_value_sq_sum','partner_count','top1_value','top3_value','dominant_partner_code','dominant_tie_count','hhi']
MARKET_COLS = ['entity_code','product_code'] + FIELDS
PAIR_COLS = ['exporter_code','importer_code','record_count','trade_value']
STRING_COLS = ['entity_code','product_code','dominant_partner_code','exporter_code','importer_code','code','exporter','importer','partner_code','source_product_code']
LIMITATIONS = ['Recorded positive-value merchandise relationships, not actual zero trade or domestic dependence.', 'Nominal thousands USD; quantities and WDI eligibility not used.', 'Original reporting and product codes retained; persistence is retrospective, not territorial or semantic equivalence.', '1999–2000 comparability discontinuity; UAE-specific mechanism unresolved. Neither-endpoint is conditional, not corrected trade.', 'No inference of substitutability, disruption losses, resilience or fragility.']


def read(path, usecols=None):
    return pd.read_csv(path, usecols=usecols, dtype={k:str for k in STRING_COLS}, keep_default_na=False, float_precision='round_trip')


def money(a,b, upstream=False):
    return math.isclose(float(a),float(b),rel_tol=1e-9 if upstream else MONEY_RTOL,abs_tol=1e-6 if upstream else MONEY_ATOL)


def guard(base):
    require(shutil.disk_usage(base).free >= MIN_FREE, 'Less than 8 GiB free on artifact volume; stop safely')
    require(psutil.virtual_memory().available >= MIN_RAM, 'Less than 3 GiB available RAM; stop safely')


class Monitor:
    """Sample RSS and stage disk bytes, not an instantaneous OS peak."""
    def __init__(self, stage):
        self.stage=stage; self.stop=threading.Event(); self.peak=0; self.disk=0
    def sample(self):
        self.peak=max(self.peak,psutil.Process().memory_info().rss)
        self.disk=max(self.disk,sum(p.stat().st_size for p in self.stage.rglob('*') if p.is_file()))
    def loop(self):
        while not self.stop.wait(.5):
            try: self.sample()
            except FileNotFoundError: pass
    def __enter__(self):
        self.sample(); self.thread=threading.Thread(target=self.loop,daemon=True); self.thread.start(); return self
    def __exit__(self,*args):
        self.stop.set(); self.thread.join(); self.sample()


def parse_annual(stream, year, entities, products, expected, chunk_size=100000, resource_guard=None):
    """Preallocate exact accepted row count. Bitmap checks exact raw keys even if unsorted.
    Chunk-local unique plus prior bitmap prevents intra/inter-chunk repeats.
    """
    require(expected>0 and chunk_size>0,'Invalid row budget/chunk size')
    e={c:n for n,c in enumerate(entities)}; k={c:n for n,c in enumerate(products)}
    ne,nk=len(e),len(k)
    require(len(e)==len(entities) and len(k)==len(products),'Duplicate reference identifiers')
    # One bit per possible exact joint key (approx 36 MB for frozen release).
    seen=np.zeros((ne*ne*nk+7)//8,dtype=np.uint8)
    a=np.empty((3,expected),dtype=np.int32); values=np.empty(expected,dtype=np.float64)
    reader=csv.reader(stream,strict=True); header=next(reader,None)
    require(header is not None and len(header)==6 and set(header)==set('tijkvq'),'Invalid BACI header')
    ix=[header.index(c) for c in 'tijkv']; n=0; start=0
    def check_chunk(end):
        ids=(a[0,start:end].astype(np.int64)*ne+a[1,start:end])*nk+a[2,start:end]
        require(len(np.unique(ids))==len(ids),f'{year}: repeated key within chunk')
        byte=ids//8; bit=(1 << (ids%8)).astype(np.uint8)
        require(not np.any(seen[byte]&bit),f'{year}: repeated key across chunks')
        np.bitwise_or.at(seen,byte,bit)
        if resource_guard: resource_guard()
    for row in reader:
        require(len(row)==6 and n<expected,f'{year}: malformed row or excess source records')
        t,i,j,p,v=(row[x] for x in ix)
        require(t==str(year) and i in e and j in e and p in k and i!=j,f'{year}: invalid raw identifier/year')
        val=float(v)
        require(math.isfinite(val) and val>0 and math.isfinite(val*val) and val*val>=MIN_NORMAL,'Unsafe/nonpositive monetary contribution')
        a[:,n]=(e[i],e[j],k[p]); values[n]=val; n+=1
        if n-start==chunk_size:
            check_chunk(n); start=n
            if n%1000000==0: LOG.info('%s: %s rows read',year,f'{n:,}')
    if n>start: check_chunk(n)
    require(n==expected,f'{year}: source row count differs: {n} vs {expected}')
    return a,values


def reduce_markets(group, partner, value):
    """Unique partner contributions; deterministic market/descending value/lexical partner sort."""
    if len(value)==0:
        return pd.DataFrame(columns=['group']+FIELDS)
    require(np.isfinite(value).all() and (value>0).all(),'Invalid partner value')
    order=np.lexsort((partner,-value,group)); g=group[order]; p=partner[order]; v=value[order]
    starts=np.r_[0,np.flatnonzero(g[1:]!=g[:-1])+1]; counts=np.diff(np.r_[starts,len(g)])
    # caller guarantees unique partner per group, e.g. raw-key bitmap or unique pair reduction
    total=np.add.reduceat(v,starts); top=v[starts]; top3=top.copy()
    for rank in (1,2):
        mask=counts>rank; top3[mask]+=v[starts[mask]+rank]
    with np.errstate(over='ignore',under='ignore',invalid='ignore',divide='ignore'):
        sq=v*v; q=np.add.reduceat(sq,starts); den=total*total; h=q/den
    require(np.isfinite(sq).all() and (sq>=MIN_NORMAL).all() and np.isfinite(den).all() and (den>=MIN_NORMAL).all() and np.isfinite(q).all() and (q>0).all(),'Unsafe squared reduction')
    ties=np.add.reduceat((v==np.repeat(top,counts)).astype(np.int32),starts)
    return pd.DataFrame(dict(group=g[starts],market_value=total,partner_value_sq_sum=q,partner_count=counts,top1_value=top,top3_value=top3,dominant_partner_code=p[starts],dominant_tie_count=ties,hhi=h))


def market_table(a,v,entities,products,direction):
    focal,partner=(1,0) if direction=='import' else (0,1)
    nk=len(products); group=a[focal].astype(np.int64)*nk+a[2]
    r=reduce_markets(group,a[partner],v)
    if len(r)==0: return pd.DataFrame(columns=MARKET_COLS)
    ids=r.pop('group').to_numpy(); r.insert(0,'product_code',np.asarray(products)[ids%nk]); r.insert(0,'entity_code',np.asarray(entities)[ids//nk]); r['dominant_partner_code']=np.asarray(entities)[r.dominant_partner_code.to_numpy()]
    validate_markets(r); return r[MARKET_COLS]


def pair_table(a,v,entities):
    if not len(v): return pd.DataFrame(columns=PAIR_COLS)
    ne=len(entities); g=a[0].astype(np.int64)*ne+a[1]
    # Fix summation order by product, independently of input ordering/chunk size.
    order=np.lexsort((a[2],g)); g=g[order]; starts=np.r_[0,np.flatnonzero(g[1:]!=g[:-1])+1]; ids=g[starts]
    return pd.DataFrame(dict(exporter_code=np.asarray(entities)[ids//ne],importer_code=np.asarray(entities)[ids%ne],record_count=np.diff(np.r_[starts,len(g)]),trade_value=np.add.reduceat(v[order],starts)))


def validate_markets(m):
    require(list(m.columns)==MARKET_COLS,'Market schema mismatch')
    require(not m.duplicated(['entity_code','product_code']).any(),'Duplicate market key')
    if not len(m): return
    v=m.market_value.to_numpy(float); q=m.partner_value_sq_sum.to_numpy(float); n=m.partner_count.to_numpy(float); h=m.hhi.to_numpy(float); t=m.dominant_tie_count.to_numpy(float)
    require(np.isfinite(v).all() and (v>0).all() and np.isfinite(h).all() and (h>0).all() and np.isfinite(n).all() and (n>=1).all(),'Market invariant violation: nonpositive/nonfinite denominator, HHI or count')
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        den=v*v
    require(np.isfinite(den).all() and (den>=MIN_NORMAL).all(),'Unsafe market squared denominator')
    c1=m.top1_value.to_numpy(float)/v; c3=m.top3_value.to_numpy(float)/v
    require(all(np.isfinite(x).all() for x in (v,q,n,h,t,c1,c3)),'Nonfinite market statistic')
    checks=(v>0,q>0,n>=1,n==np.floor(n),t>=1,t<=n,t==np.floor(t),h>0,h<=1+EPS,h>=1/n-EPS,c1>0,c1*c1<=h+EPS,h<=c1+EPS,c1<=c3+EPS,c3<=1+EPS,c3>=np.minimum(1,3/n)-EPS,t*c1<=1+EPS,np.abs(h-q/den)<=EPS,1/h<=n*(1+1e-10),np.where(n==1,np.abs(h-1)<=EPS,True))
    require(all(x.all() for x in checks),'Market invariant violation')


def entity_table(p,m,direction):
    focal,partner=('importer_code','exporter_code') if direction=='import' else ('exporter_code','importer_code')
    codes=sorted(set(p[focal])|set(p[partner])); lookup={k:i for i,k in enumerate(codes)}
    if not codes: return pd.DataFrame()
    r=reduce_markets(p[focal].map(lookup).to_numpy(),p[partner].map(lookup).to_numpy(),p.trade_value.to_numpy(float))
    r['entity_code']=np.asarray(codes)[r.pop('group').to_numpy()]; r['dominant_partner_code']=np.asarray(codes)[r.dominant_partner_code.to_numpy()]
    w=m.assign(weighted=m.market_value*m.hhi).groupby('entity_code').agg(product_market_value=('market_value','sum'),weighted=('weighted','sum'),observed_product_markets=('hhi','size')).reset_index()
    r=r.merge(w,on='entity_code',validate='one_to_one',how='outer'); require(r.notna().all().all(),'Entity/product population mismatch')
    require(all(money(x,y) for x,y in zip(r.market_value,r.product_market_value)),'Entity aggregation denominator mismatch')
    validate_markets(r.assign(product_code='*')[MARKET_COLS]); r['weighted_product_hhi']=r.pop('weighted')/r.product_market_value; r['aggregation_gap']=r.weighted_product_hhi-r.hhi
    require((r.aggregation_gap>=-EPS).all(),'Aggregation-gap inequality failed')
    # Aggregate ranking uses deterministic product summation; flag near-leading ties separately.
    sorted_pairs=p.sort_values([focal,'trade_value',partner],ascending=[True,False,True]); second=sorted_pairs[sorted_pairs.groupby(focal).cumcount()==1].set_index(focal).trade_value
    r['near_leading_tie']=r.apply(lambda x: x.entity_code in second.index and money(x.top1_value,second[x.entity_code]),axis=1)
    return r.rename(columns={'market_value':'trade_value','hhi':'aggregate_hhi'})


def compare_history(a,b):
    keys=['entity_code','product_code']; a=a[keys+['market_value','hhi']]; b=b[keys+['market_value','hhi']]; z=a.merge(b,on=keys,how='inner',suffixes=('_a','_b'),validate='one_to_one')
    va=math.fsum(a.market_value); vb=math.fsum(b.market_value); sa=math.fsum(z.market_value_a); sb=math.fsum(z.market_value_b)
    ka=pd.MultiIndex.from_frame(a[keys]); kb=pd.MultiIndex.from_frame(b[keys]); entered=math.fsum(b.loc[~kb.isin(ka),'market_value']); exited=math.fsum(a.loc[~ka.isin(kb),'market_value'])
    require(money(va,sa+exited) and money(vb,sb+entered),'Market entry/exit value mismatch')
    def weighted(m): return math.fsum(m.market_value*m.hhi)/math.fsum(m.market_value) if len(m) else None
    fa,fb=weighted(a),weighted(b)
    r=dict(markets_from=len(a),markets_to=len(b),shared_markets=len(z),entered_markets=len(b)-len(z),exited_markets=len(a)-len(z),shared_value_from=sa,shared_value_to=sb,entered_value_to=entered,exited_value_from=exited,shared_coverage_from=sa/va if va else None,shared_coverage_to=sb/vb if vb else None,full_weighted_hhi_from=fa,full_weighted_hhi_to=fb)
    if not len(z): return dict(r,matched_weighted_hhi_from=None,matched_weighted_hhi_to=None,within_market_component=None,monetary_composition_component=None,earlier_population_bridge=None,later_population_bridge=None,decomposition_residual=None)
    wa=z.market_value_a/sa; wb=z.market_value_b/sb; ha=z.hhi_a; hb=z.hhi_b
    ma=math.fsum(wa*ha); mb=math.fsum(wb*hb); w=math.fsum((wa+wb)/2*(hb-ha)); c=math.fsum((ha+hb)/2*(wb-wa)); ea=ma-fa; lb=fb-mb; resid=fb-fa-ea-w-c-lb
    require(abs(mb-ma-w-c)<=EPS and abs(resid)<=EPS,'Historical accounting failure')
    return dict(r,matched_weighted_hhi_from=ma,matched_weighted_hhi_to=mb,within_market_component=w,monetary_composition_component=c,earlier_population_bridge=ea,later_population_bridge=lb,decomposition_residual=resid)


def coverage_row(full,m):
    val=math.fsum(m.market_value); total=math.fsum(full.market_value)
    return dict(full_market_count=len(full),retained_market_count=len(m),removed_market_count=len(full)-len(m),full_record_count=int(full.partner_count.sum()),retained_record_count=int(m.partner_count.sum()),full_value=total,retained_value=val,retained_value_share=val/total,mean_hhi_unweighted=float(m.hhi.mean()) if len(m) else None,mean_hhi_value_weighted=math.fsum(m.market_value*m.hhi)/val if val else None)


def upstream(coverage,integration,notebook01):
    paths={C_RUN:Path(coverage),D_RUN:Path(integration),N_RUN:Path(notebook01)}
    require(all(p.name==k for k,p in paths.items()),'Explicit accepted evidence run directories required')
    manifests={k:verify_folder(p) for k,p in paths.items()}
    c=json.loads((paths[C_RUN]/'summary.json').read_text(encoding='utf-8')); d=json.loads((paths[D_RUN]/'summary.json').read_text(encoding='utf-8')); n=json.loads((paths[N_RUN]/'notebook_summary.json').read_text(encoding='utf-8'))
    require(c['status']=='COVERAGE_COMPLETE_REVIEW_REQUIRED' and c['selected_years']==list(range(1995,2025)) and not c['structural_review_years'] and c['measurement']['baci_value_unit']=='thousand USD','Invalid accepted coverage')
    require(d['status']=='INTEGRATION_COMPLETE_REVIEW_REQUIRED' and d['selected_years']==list(range(2010,2025)) and d['prior_coverage']['manifest']==manifests[C_RUN] and d['prior_coverage']['path']==C_RUN,'Invalid integration lineage')
    require(c['source_snapshots']==d['source_snapshots']==n['source_snapshots'] and n['source_manifests']=={k:manifests[k] for k in (C_RUN,D_RUN)} and n['revision']=='N01-R1' and n['status']=='EXECUTED_REVIEW_REQUIRED','Notebook 01 lineage mismatch')
    a=read(paths[C_RUN]/'annual_coverage.csv').set_index('year'); g=read(paths[C_RUN]/'geographic_coverage.csv'); p=read(paths[C_RUN]/'product_coverage.csv'); b=read(paths[D_RUN]/'pair_totals.csv'); h=read(paths[C_RUN]/'code_history.csv'); ep=read(paths[N_RUN]/'endpoint_annual.csv'); et=read(paths[N_RUN]/'endpoint_transitions.csv')
    require(a.index.is_unique and list(a.index)==list(range(1995,2025)) and a.rows.sum()==269894500 and a.rows.eq(a.positive_value_rows).all() and a.exact_duplicate_excess.eq(0).all() and a.malformed_rows.eq(0).all(),'Accepted source key/row prerequisites fail')
    stable={dim:set.intersection(*(set(f.code) for _,f in table.groupby('year'))) for dim,table in [('exporter',g[g.role=='exporter']),('importer',g[g.role=='importer']),('product',p)]}
    for dim,s in stable.items():
        require(s==set(h[(h.dimension==dim)&(h.observed_year_count==30)].code),'Persistent history mismatch')
    entities=stable['exporter']&stable['importer']; products=stable['product']; require(len(entities)==207 and len(products)==4615 and n['persistent_both_roles']==207,'Persistent benchmark mismatch')
    return dict(manifests=manifests,prior_audit=c['prior_audit'],source=c['source_snapshots']['baci'],annual=a,geo=g,products=p,pairs=b,ep=ep,et=et,persistent_entities=entities,persistent_products=products)


def compare_keys(actual,expected,keys,count,value,label,upstream_tol=True):
    x=actual.set_index(keys).sort_index(); y=expected.set_index(keys).sort_index()
    require(x.index.is_unique and y.index.is_unique and x.index.equals(y.index),f'{label}: population mismatch')
    require(np.array_equal(x[count].to_numpy(),y[count].to_numpy()),f'{label}: counts differ')
    av=x[value].to_numpy(float); bv=y[value].to_numpy(float); require(np.isfinite(av).all() and np.isfinite(bv).all(),'Nonfinite reconciliation value'); residual=np.abs(av-bv); allowed=np.maximum(1e-6,1e-9*np.maximum(abs(av),abs(bv))) if upstream_tol else np.maximum(MONEY_ATOL,MONEY_RTOL*np.maximum(abs(av),abs(bv)))
    bad=np.flatnonzero(residual>allowed)
    require(not len(bad),f'{label}: monetary mismatch at {x.index[bad[:5]].tolist()}')
    return dict(check=label,keys=len(x),actual_count=int(x[count].sum()),reference_count=int(y[count].sum()),actual_value_native=math.fsum(av),reference_value_native=math.fsum(bv),max_absolute_residual_native=float(residual.max()) if len(x) else 0.,max_relative_residual=float(np.max(residual/np.maximum(abs(av),abs(bv)))) if len(x) else 0.,absolute_tolerance=1e-6 if upstream_tol else MONEY_ATOL,relative_tolerance=1e-9 if upstream_tol else MONEY_RTOL,status='PASS')


def reconcile(year,markets,pairs,up):
    a=up['annual'].loc[year]; out=[]
    def check(m,label,count,value):
        require(int(m[count].sum())==int(a.rows),f'{label}: annual counts differ')
        v=math.fsum(m[value]); require(money(v,a[VALUE],True),f'{label}: annual values differ')
        out.append(dict(check=label,keys=len(m),actual_count=int(m[count].sum()),reference_count=int(a.rows),actual_value_native=v,reference_value_native=float(a[VALUE]),max_absolute_residual_native=abs(v-a[VALUE]),max_relative_residual=abs(v-a[VALUE])/a[VALUE],absolute_tolerance=1e-6,relative_tolerance=1e-9,status='PASS'))
    require(len(pairs)==a.distinct_bilateral_pairs,'Annual pair count differs'); check(pairs,'pair_annual','record_count','trade_value')
    for direction,m in markets.items():
        require(money(math.fsum(m.market_value),math.fsum(pairs.trade_value)),'Internal annual monetary conservation mismatch')
    for direction,m in markets.items():
        validate_markets(m); check(m,direction+'_annual','partner_count','market_value')
        partner_codes=set(up['geo'][(up['geo'].year==year)&(up['geo'].role==('exporter' if direction=='import' else 'importer'))].code)
        require(set(m.dominant_partner_code)<=partner_codes and (m.entity_code!=m.dominant_partner_code).all() and (m.partner_count<=len(partner_codes)).all(),'Dominant partner identity/count mismatch')
        require(m.entity_code.nunique()==a['distinct_importers' if direction=='import' else 'distinct_exporters'] and m.product_code.nunique()==a.distinct_products,'Annual market marginal cardinality mismatch')
        for key,ref in [('entity_code',up['geo'][(up['geo'].year==year)&(up['geo'].role==('importer' if direction=='import' else 'exporter'))]),('product_code',up['products'][up['products'].year==year])]:
            agg=m.groupby(key,as_index=False)[['partner_count','market_value']].sum()
            old=ref.rename(columns={'code':key,'rows':'partner_count',VALUE:'market_value'})
            out.append(compare_keys(agg,old,[key],'partner_count','market_value',direction+'_'+key))
        focal='importer_code' if direction=='import' else 'exporter_code'
        agg=pairs.groupby(focal,as_index=False)[['record_count','trade_value']].sum().rename(columns={focal:'entity_code','record_count':'partner_count','trade_value':'market_value'})
        out.append(compare_keys(m.groupby('entity_code',as_index=False)[['partner_count','market_value']].sum(),agg,['entity_code'],'partner_count','market_value',direction+'_pairs_internal',False))
    x=markets['import'].groupby('product_code',as_index=False)[['partner_count','market_value']].sum(); y=markets['export'].groupby('product_code',as_index=False)[['partner_count','market_value']].sum(); out.append(compare_keys(x,y,['product_code'],'partner_count','market_value','directional_product_internal',False))
    if year>=2010:
        old=up['pairs'][up['pairs'].year==year].rename(columns={'exporter':'exporter_code','importer':'importer_code','rows':'record_count','value_native':'trade_value'})
        out.append(compare_keys(pairs,old,['exporter_code','importer_code'],'record_count','trade_value','phase02d_pairs'))
    return [dict(year=year,scope='full',**r) for r in out]


def scopes_for(year, historical=False):
    threshold = 2022 if historical else 2023
    return SCOPES if year >= threshold else SCOPES[:2]


def scope_mask(a,entities,products,up,scope):
    if scope=='full': return np.ones(a.shape[1],dtype=bool)
    if scope=='persistent_both_endpoints':
        keep=np.array([e in up['persistent_entities'] for e in entities]); return keep[a[0]]&keep[a[1]]
    if scope=='neither_endpoint_uae':
        keep=np.array([e!='784' for e in entities]); return keep[a[0]]&keep[a[1]]
    if scope=='persistent_products': return np.array([k in up['persistent_products'] for k in products])[a[2]]
    raise ValueError('Unknown scope')


def pair_scope(p,up,scope):
    if scope=='full': return p
    if scope=='persistent_both_endpoints': return p[p.exporter_code.isin(up['persistent_entities'])&p.importer_code.isin(up['persistent_entities'])]
    if scope=='neither_endpoint_uae': return p[(p.exporter_code!='784')&(p.importer_code!='784')]
    raise ValueError(scope)


def market_path(stage,year,direction,scope,*,schema=None):
    suffix = '.npz' if schema is not None else '.csv.gz'
    return stage/'markets'/f'{year}_{direction}_{scope}{suffix}'


def load_market(stage,year,direction,scope,usecols=None,*,schema=None):
    path = market_path(stage,year,direction,scope,schema=schema)
    if schema is None:
        return read(path,usecols)
    return schema.read(path,usecols)


def save_market(frame,stage,year,direction,scope,*,schema=None):
    path = market_path(stage,year,direction,scope,schema=schema)
    if schema is None:
        write_frame(frame,path)
    else:
        schema.write(path,frame)


def digest_file(path):
    import hashlib
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def historical_schema(root,up):
    from .market_npz import MarketNPZ

    root = Path(root).resolve()
    source = up['source']
    snap = (root/source['snapshot']).resolve()

    require(
        snap.is_relative_to(root) and snap.is_dir(),
        'Invalid frozen snapshot location',
    )

    cfg = source['configuration']
    require(cfg['version']=='202601','Unexpected BACI release')

    registered = {x['path']:x for x in source['files']}

    tables = []

    for prefix,column in (
        ('country_codes_','country_code'),
        ('product_codes_','code'),
    ):
        names = [n for n in cfg['members'] if n.startswith(prefix)]
        require(len(names)==1,'Codebook inventory mismatch')

        name = names[0]
        path = snap/name
        item = registered[name]

        require(
            path.resolve().is_relative_to(snap)
            and path.stat().st_size==int(item['bytes'])
            and digest_file(path)==item['sha256'],
            'Frozen codebook integrity mismatch',
        )

        tables.append(sorted(reference(path,column)))

    entities,products = tables

    require(
        up['persistent_entities']<=set(entities)
        and up['persistent_products']<=set(products),
        'Persistent codebook membership mismatch',
    )

    return MarketNPZ(
        entities,products,up['persistent_entities']
    )


def accepted_pilot_identity(root,up):
    base = Path(root)/'artifacts/exploration'
    folder = base/ACCEPTED_PILOT

    verify_folder(folder)

    summary = json.loads(
        (folder/'summary.json').read_text(encoding='utf-8')
    )

    require(
        summary['run_id']==ACCEPTED_PILOT
        and summary['contract_version']=='N02-P1'
        and summary['status']==STATUS
        and summary['selected_years']==list(PILOT)
        and summary['source_manifest']==up['source']
        and summary['upstream_manifests']==up['manifests']
        and summary['prior_audit']==up['prior_audit'],
        'Accepted pilot provenance mismatch',
    )

    return {
        'run_id':ACCEPTED_PILOT,
        'manifest_sha256':digest_file(folder/'manifest.json'),
        'recorded_acceptance':'PILOT_ACCEPTED_WITH_QUALIFICATIONS',
        'accepted_independent_audit':'N02-A2',
    }


def history_periods(years,historical=False):
    if historical:
        return tuple(zip(years,years[1:]))
    return ((1999,2000),(2023,2024))


def focal_subset(frame,scope,up):
    if scope=='full':
        return frame
    if scope=='persistent_products':
        return frame[frame.product_code.isin(up['persistent_products'])]
    if scope=='persistent_focal_entities':
        return frame[frame.entity_code.isin(up['persistent_entities'])]
    if scope=='uae_focal_entities':
        return frame[frame.entity_code=='784']
    if scope=='non_uae_focal_entities':
        return frame[frame.entity_code!='784']
    raise ValueError(scope)


def historical_inventory(stage,schema):
    expected = {
        market_path(stage,y,d,s,schema=schema)
        .relative_to(stage).as_posix()
        for y in HISTORICAL
        for d in ('import','export')
        for s in scopes_for(y,True)
    }

    expected |= {
        pair_path(stage,y,s).relative_to(stage).as_posix()
        for y in HISTORICAL
        for s in ('full','persistent_products')
    }

    expected |= {
        f'references/{y}_{kind}'
        for y in HISTORICAL
        for kind in ('vectors.csv.gz','checks.csv')
    }

    expected |= set(SUMMARY_KEYS)
    expected |= {
        'summary.json','manifest.json','resources.csv',
        'algorithm_benchmark.csv','storage_benchmark.csv',
    }

    return expected


def verify_historical_inventory(stage,schema,derived):
    actual = {
        p.relative_to(stage).as_posix()
        for p in stage.rglob('*') if p.is_file()
    }

    expected = historical_inventory(stage,schema)

    require(
        actual==expected,
        'Historical artifact inventory mismatch: '
        f'missing={sorted(expected-actual)[:10]}, '
        f'extra={sorted(actual-expected)[:10]}',
    )

    focal = (
        'full','persistent_products',
        'persistent_focal_entities','uae_focal_entities',
        'non_uae_focal_entities',
    )

    population_keys = {
        (y,d,s)
        for y in HISTORICAL
        for d in ('import','export')
        for s in (*focal,*scopes_for(y,True)[1:])
    }

    history_keys = {
        (a,b,d,s)
        for a,b in history_periods(HISTORICAL,True)
        for d in ('import','export')
        for s in (
            *focal,
            *(k for k in scopes_for(a,True)[1:]
              if k in scopes_for(b,True)),
        )
    }

    p = derived['population_coverage.csv']
    h = derived['historical_comparisons.csv']
    e = derived['entity_concentration.csv']

    require(
        len(p)==len(population_keys)
        and set(map(tuple,p[['year','direction','scope']].to_numpy()))
            ==population_keys,
        'Historical population summary inventory mismatch',
    )

    require(
        len(h)==len(history_keys)
        and set(map(tuple,h[
            ['year_from','year_to','direction','scope']
        ].to_numpy()))==history_keys,
        'Historical comparison inventory mismatch',
    )

    aggregate_scopes = {
        'full','persistent_products',
        'persistent_both_endpoints','neither_endpoint_uae',
    }

    nonempty = p[
        p.scope.isin(aggregate_scopes)
        & p.retained_market_count.gt(0)
    ]

    expected_entities = set(map(tuple,nonempty[
        ['year','direction','scope']
    ].to_numpy()))

    actual_entities = set(map(tuple,e[
        ['year','direction','scope']
    ].drop_duplicates().to_numpy()))

    require(
        actual_entities==expected_entities,
        'Historical entity summary group inventory mismatch',
    )
def pair_path(stage,year,scope): return stage/'pair_totals'/f'{year}_{scope}.csv.gz'


def write_frame(frame,path):
    path.parent.mkdir(parents=True,exist_ok=True); frame.to_csv(path,index=False,compression={'method':'gzip','compresslevel':3,'mtime':0} if path.suffix=='.gz' else None)


def equivalent(a,b,keys):
    a=a.sort_values(keys).reset_index(drop=True); b=b.sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(a,b,check_dtype=False,check_exact=False,rtol=1e-12,atol=1e-12)


def reference_metrics(contributions):
    """Independent scalar grouping and normalized shares, no production reducer."""
    grouped=defaultdict(list)
    for partner,val in contributions: grouped[partner].append(float(val))
    vals={p:math.fsum(v) for p,v in grouped.items()}; ranked=sorted(vals.items(),key=lambda x:(-x[1],x[0])); total=math.fsum(vals.values()); top=ranked[0][1]
    return dict(market_value=total,partner_value_sq_sum=math.fsum(v*v for v in vals.values()),partner_count=len(vals),top1_value=top,top3_value=math.fsum(v for _,v in ranked[:3]),dominant_partner_code=ranked[0][0],dominant_tie_count=sum(v==top for v in vals.values()),hhi=math.fsum((v/total)**2 for v in vals.values()))


def compare_reference(row,ref):
    require(int(row['partner_count'])==ref['partner_count'],'Reference count mismatch')
    # Aggregate sums can have near ties; deterministic product ordering is production policy.
    ambiguous=bool(row.get('near_leading_tie',False))
    if not ambiguous:
        require(row['dominant_partner_code']==ref['dominant_partner_code'] and int(row['dominant_tie_count'])==ref['dominant_tie_count'],'Reference dominant identity/tie mismatch')
    for key in ('market_value','partner_value_sq_sum','top1_value','top3_value'):
        require(math.isclose(float(row[key]),float(ref[key]),rel_tol=MONEY_RTOL,abs_tol=1e-16 if key=='partner_value_sq_sum' else MONEY_ATOL),f'Reference {key} mismatch')
    cr1=abs(row['top1_value']/row['market_value']-ref['top1_value']/ref['market_value']); cr3=abs(row['top3_value']/row['market_value']-ref['top3_value']/ref['market_value']); effective=abs(1/row['hhi']-1/ref['hhi'])
    require(abs(row['hhi']-ref['hhi'])<=EPS and cr1<=EPS and cr3<=EPS and math.isclose(1/row['hhi'],1/ref['hhi'],rel_tol=1e-10,abs_tol=EPS),'Reference concentration mismatch')
    return dict(hhi_residual=abs(row['hhi']-ref['hhi']),cr1_residual=cr1,cr3_residual=cr3,effective_count_residual=effective,value_residual_native=abs(row['market_value']-ref['market_value']),sq_sum_residual_native_squared=abs(row['partner_value_sq_sum']-ref['partner_value_sq_sum']),top1_residual_native=abs(row['top1_value']-ref['top1_value']),top3_residual_native=abs(row['top3_value']-ref['top3_value']),dominant_identity_qualified=ambiguous)


def selected(m):
    """Deterministic boundary, scale, ordinary and UAE cases, deduplicated."""
    if not len(m): return []
    idx=[m.market_value.idxmin(),m.market_value.idxmax(),m.partner_count.idxmin(),m.partner_count.idxmax(),m.hhi.idxmin(),m.hhi.idxmax(),m.index[len(m)//2]]
    for mask in (m.dominant_tie_count>1,m.partner_count==2,m.product_code.str.startswith('0'),m.product_code.str.contains(r'[^0-9]'),m.entity_code.eq('784'),m.dominant_partner_code.eq('784'),m.entity_code.isin({'58','711','736','530','891','280','56','516','729'}),m.dominant_partner_code.isin({'58','711','736','530','891','280','56','516','729'})):
        if mask.any(): idx.append(m.index[mask][0])
    return list(dict.fromkeys(idx))


def reference_extract(stream,year,targets,up):
    """Read selected original source vectors independently; no production array dependency.
    targets maps (direction, scope, entity, product or '*') to expected metrics.
    """
    index=defaultdict(list)
    for key in targets:
        direction,scope,e,k=key; index[direction,e,k].append(key)
    contrib=defaultdict(list); evidence=[]; reader=csv.DictReader(stream,strict=True)
    require(reader.fieldnames and set(reader.fieldnames)==set('tijkvq'),'Reference source header invalid')
    rows_read=0
    for row in reader:
        rows_read+=1
        require(None not in row and None not in row.values() and row['t']==str(year),'Reference row/year differs')
        i,j,k=row['i'],row['j'],row['k']
        for direction,e,partner in [('import',j,i),('export',i,j)]:
            for key in (*index.get((direction,e,k),()),*index.get((direction,e,'*'),())):
                scope=key[1]
                if scope=='persistent_both_endpoints' and not (i in up['persistent_entities'] and j in up['persistent_entities']): continue
                if scope=='neither_endpoint_uae' and '784' in (i,j): continue
                if scope=='persistent_products' and k not in up['persistent_products']: continue
                val=float(row['v']); contrib[key].append((partner,val)); evidence.append(dict(year=year,direction=direction,scope=scope,entity_code=e,product_code=key[3],partner_code=partner,source_product_code=k,partner_value=val))
    if 'annual' in up: require(rows_read==int(up['annual'].loc[year,'rows']),'Reference source record count mismatch')
    reports=[]
    for key,expected in targets.items():
        require(key in contrib,'Reference market absent'); ref=reference_metrics(contrib[key]); res=compare_reference(expected,ref)
        reports.append(dict(year=year,direction=key[0],scope=key[1],entity_code=key[2],product_code=key[3],**res,status='PASS'))
    return pd.DataFrame(evidence),reports


def benchmark(frame,stage,year,*,schema=None):
    """Same representative table, gzip CSV and typed NPZ; both verified. No new dependency."""
    results=[]; sample=frame # complete representative annual direction
    for kind in ('gzip_csv','npz'):
        path=stage/('_benchmark.csv.gz' if kind=='gzip_csv' else '_benchmark.npz')
        if schema is not None and kind=='npz':
            path=stage/'_benchmark'/f'{year}_import_full.npz'
            path.parent.mkdir(exist_ok=True)
        start=time.perf_counter()
        if kind=='gzip_csv': write_frame(sample,path)
        elif schema is not None:
            schema.write(path,sample)
        else:
            arrays={c:(sample[c].to_numpy(dtype=str) if sample[c].dtype==object else sample[c].to_numpy()) for c in sample.columns}; np.savez_compressed(path,**arrays)
        wt=time.perf_counter()-start; size=path.stat().st_size; start=time.perf_counter()
        if kind=='gzip_csv': back=read(path)
        elif schema is not None:
            back=schema.read(path)
        else:
            with np.load(path,allow_pickle=False) as z: back=pd.DataFrame({c:z[c] for c in sample.columns})
        rt=time.perf_counter()-start; equivalent(sample,back,['entity_code','product_code']); path.unlink()
        if schema is not None and kind=='npz': path.parent.rmdir()
        results.append(dict(year=year,format=kind,rows=len(sample),bytes=size,write_seconds=wt,read_seconds=rt,status='PASS'))
    return results


def algorithm_benchmark(a,v,entities,products,year):
    """Bounded same-input comparison; timings are not full-year forecasts."""
    n=min(300000,len(v)); sample=np.linspace(0,len(v)-1,n,dtype=np.int64); a=a[:,sample]; v=v[sample]; out=[]
    t=time.perf_counter(); actual=market_table(a,v,entities,products,'import'); grouped_seconds=time.perf_counter()-t
    t=time.perf_counter(); groups=defaultdict(list)
    for i,j,k,x in zip(*a,v): groups[entities[j],products[k]].append((entities[i],x))
    ref=pd.DataFrame([dict(entity_code=j,product_code=k,**reference_metrics(rows)) for (j,k),rows in groups.items()])[MARKET_COLS]
    scalar_seconds=time.perf_counter()-t; equivalent(actual,ref,['entity_code','product_code'])
    out.extend([dict(year=year,algorithm='annual_grouped_numpy',rows=n,seconds=grouped_seconds,status='PASS'),dict(year=year,algorithm='scalar_dictionary_reference',rows=n,seconds=scalar_seconds,status='PASS')])
    # Same source-equivalent values through actual parser at several boundaries and shuffled order.
    rng=np.random.default_rng(202601); indexes=rng.permutation(n)
    for chunk,order in [(25000,np.arange(n)),(100000,indexes),(250000,indexes),(137,indexes)]:
        buf=io.StringIO(); w=csv.writer(buf); w.writerow(list('tijkvq'))
        for x in order: w.writerow([year,entities[a[0,x]],entities[a[1,x]],products[a[2,x]],repr(float(v[x])),''])
        buf.seek(0); t=time.perf_counter(); aa,vv=parse_annual(buf,year,entities,products,n,chunk)
        for direction in ('import','export'): equivalent(market_table(a,v,entities,products,direction),market_table(aa,vv,entities,products,direction),['entity_code','product_code'])
        equivalent(pair_table(a,v,entities),pair_table(aa,vv,entities),['exporter_code','importer_code'])
        out.append(dict(year=year,algorithm=f'parser_chunk_{chunk}_'+('ordered' if chunk==25000 else 'shuffled'),rows=n,seconds=time.perf_counter()-t,status='PASS'))
    return out


def validate_pairs(p):
    require(list(p.columns)==PAIR_COLS and not p.duplicated(PAIR_COLS[:2]).any(),'Pair schema/key mismatch')
    require((p.exporter_code!=p.importer_code).all(),'Self-pair found')
    require(np.isfinite(p.trade_value.to_numpy(float)).all() and (p.trade_value>0).all() and (p.record_count>0).all() and (p.record_count==np.floor(p.record_count)).all(),'Invalid pair values/counts')


def restricted_check(full,m,scope,up,pairs,direction):
    validate_markets(m)
    focal='importer_code' if direction=='import' else 'exporter_code'
    ref=pairs.groupby(focal,as_index=False)[['record_count','trade_value']].sum().rename(columns={focal:'entity_code','record_count':'partner_count','trade_value':'market_value'})
    agg=m.groupby('entity_code',as_index=False)[['partner_count','market_value']].sum()
    check=compare_keys(agg,ref,['entity_code'],'partner_count','market_value',direction+'_restricted_pairs',False)
    cols=['entity_code','product_code','market_value','partner_count']; joined=m[cols].merge(full[cols],on=['entity_code','product_code'],how='left',suffixes=('','_full'),validate='one_to_one')
    require(joined.market_value_full.notna().all() and (joined.partner_count<=joined.partner_count_full).all() and (joined.market_value<=joined.market_value_full*(1+MONEY_RTOL)+MONEY_ATOL).all(),'Restricted market is not a subset')
    if scope=='persistent_both_endpoints': require(set(m.entity_code)|set(m.dominant_partner_code)<=up['persistent_entities'],'Persistent endpoint scope invalid')
    if scope=='neither_endpoint_uae': require('784' not in set(m.entity_code)|set(m.dominant_partner_code),'UAE endpoint scope invalid')
    return check


def endpoint_checks(stage,up,*,historical=False):
    from .exploratory import endpoint_review, pair_transitions
    ps=[]
    # 2022 is accepted derived pair evidence ONLY, no raw year processed.
    if not historical:
        p22=up['pairs'][up['pairs'].year==2022]
        ps.append(p22[['year','exporter','importer','rows','value_native']])
    for y in ((2022,2023,2024) if historical else (2023,2024)):
        p=read(pair_path(stage,y,'full')).rename(columns={'exporter_code':'exporter','importer_code':'importer','record_count':'rows','trade_value':'value_native'}); p['year']=y; ps.append(p)
    p=pd.concat(ps,ignore_index=True); a=up['annual'].loc[[2022,2023,2024]]; t=pair_transitions(p,a); ep,et,_=endpoint_review(p,a,t)
    # inherited tolerance for monetary source sums; null retention preserved.
    for new,old,keys in [(ep,up['ep'],['year','scope']),(et,up['et'],['from_year','to_year','scope'])]:
        new=new.sort_values(keys).reset_index(drop=True); old=old.sort_values(keys).reset_index(drop=True)
        require(len(new)==len(old),'Endpoint population mismatch')
        for col in new.columns:
            if col.endswith('_native'): require(all(money(x,y,True) for x,y in zip(new[col],old[col])),f'Endpoint {col} mismatch')
            elif col=='retention': require(all((pd.isna(x) and y=='') or (not pd.isna(x) and y!='' and abs(float(x)-float(y))<=EPS) for x,y in zip(new[col],old[col])),'Retention mismatch')
            else: require(new[col].tolist()==old[col].tolist(),f'Endpoint {col} mismatch')
    return ep,et


def derive(stage,up,timings=None,*,years=PILOT,schema=None,checkpoint=None):
    """Re-read actual partitions, regenerate all small summaries and verify conserved counts."""
    entities=[]; pop=[]; checks=[]; transitions=[]
    historical = schema is not None
    for year in years:
        if checkpoint: checkpoint()
        started=time.perf_counter(); p=read(pair_path(stage,year,'full')); validate_pairs(p)
        pm=read(pair_path(stage,year,'persistent_products')); validate_pairs(pm)
        pair_join=pm.merge(p,on=PAIR_COLS[:2],how='left',suffixes=('','_full'),validate='one_to_one')
        require(pair_join.trade_value_full.notna().all() and (pair_join.record_count<=pair_join.record_count_full).all() and (pair_join.trade_value<=pair_join.trade_value_full*(1+MONEY_RTOL)+MONEY_ATOL).all(),'Persistent-product pair subset mismatch')
        full={d:load_market(stage,year,d,'full',schema=schema) for d in ('import','export')}
        checks.extend(reconcile(year,full,p,up))
        restricted_products={}
        for d,m in full.items():
            # Product and focal-only restrictions retain their complete within-market denominators.
            subsets={'full':m,'persistent_products':m[m.product_code.isin(up['persistent_products'])], 'persistent_focal_entities':m[m.entity_code.isin(up['persistent_entities'])], 'uae_focal_entities':m[m.entity_code=='784'], 'non_uae_focal_entities':m[m.entity_code!='784']}
            for scope in scopes_for(year,historical)[1:]:
                q=load_market(stage,year,d,scope,schema=schema); subsets[scope]=q
                checks.append(dict(year=year,scope=scope,**restricted_check(m,q,scope,up,pair_scope(p,up,scope),d)))
            for scope,q in subsets.items():
                pop.append(dict(year=year,direction=d,scope=scope,market_restriction={'full':'none','persistent_products':'persistent product','persistent_focal_entities':'persistent focal entity','persistent_both_endpoints':'persistent focal entity','uae_focal_entities':'UAE focal entity','non_uae_focal_entities':'non-UAE focal entity','neither_endpoint_uae':'non-UAE focal entity'}[scope],partner_restriction={'persistent_both_endpoints':'persistent partner','neither_endpoint_uae':'non-UAE partner'}.get(scope,'none'),**coverage_row(m,q)))
                if scope in ('full','persistent_products','persistent_both_endpoints','neither_endpoint_uae'):
                    if scope!='full':
                        g=q.groupby('product_code',as_index=False)[['partner_count','market_value']].sum()
                        if d=='import': restricted_products[scope]=g
                        else: checks.append(dict(year=year,scope=scope,**compare_keys(g,restricted_products[scope],['product_code'],'partner_count','market_value','restricted_directional_product_internal',False)))
                    pp=pm if scope=='persistent_products' else pair_scope(p,up,scope)
                    if scope=='persistent_products': checks.append(dict(year=year,scope=scope,**restricted_check(m,q,scope,up,pp,d)))
                    r=entity_table(pp,q,d)
                    if len(r): r.insert(0,'scope',scope); r.insert(0,'direction',d); r.insert(0,'year',year); entities.append(r)
        del full,subsets,m,q,restricted_products
        if timings is not None: timings[year]=time.perf_counter()-started
    for a,b in history_periods(years,historical):
        for d in ('import','export'):
            if checkpoint: checkpoint()

            cols=['entity_code','product_code','market_value','hhi']

            ma=load_market(stage,a,d,'full',cols,schema=schema)
            mb=load_market(stage,b,d,'full',cols,schema=schema)

            focal_scopes=(
                'full','persistent_products',
                'persistent_focal_entities','uae_focal_entities',
                'non_uae_focal_entities',
            )

            for scope in focal_scopes:
                x=focal_subset(ma,scope,up)
                y=focal_subset(mb,scope,up)
                transitions.append(dict(
                    year_from=a,year_to=b,direction=d,scope=scope,
                    **compare_history(x,y)
                ))
                del x,y

            for scope in scopes_for(a,historical)[1:]:
                if scope not in scopes_for(b,historical):
                    continue
                if checkpoint: checkpoint()

                x=load_market(stage,a,d,scope,cols,schema=schema)
                y=load_market(stage,b,d,scope,cols,schema=schema)

                transitions.append(dict(
                    year_from=a,year_to=b,direction=d,scope=scope,
                    **compare_history(x,y)
                ))
                del x,y

            del ma,mb

    ep,et=endpoint_checks(stage,up,historical=historical)
    return {'entity_concentration.csv':pd.concat(entities,ignore_index=True),'annual_reconciliation.csv':pd.DataFrame(checks),'population_coverage.csv':pd.DataFrame(pop),'historical_comparisons.csv':pd.DataFrame(transitions),'endpoint_annual.csv':ep,'endpoint_transitions.csv':et}


SUMMARY_KEYS={'entity_concentration.csv':['year','direction','scope','entity_code'],'annual_reconciliation.csv':['year','scope','check'],'population_coverage.csv':['year','direction','scope'],'historical_comparisons.csv':['year_from','year_to','direction','scope'],'endpoint_annual.csv':['year','scope'],'endpoint_transitions.csv':['from_year','to_year','scope']}


def reference_readback(stage,year,derived,*,complete=True,schema=None):
    vectors=read(stage/'references'/f'{year}_vectors.csv.gz'); reports=read(stage/'references'/f'{year}_checks.csv')
    if schema is not None:
        require(
            reports.year.eq(year).all()
            and vectors.year.eq(year).all()
            and vectors.entity_code.isin(schema.entities).all()
            and vectors.partner_code.isin(schema.entities).all()
            and vectors.source_product_code.isin(schema.products).all()
            and vectors.entity_code.ne(vectors.partner_code).all()
            and vectors.direction.isin(['import','export']).all()
            and vectors.scope.isin(scopes_for(year,True)).all(),
            'Historical reference identifier or scope mismatch',
        )

        require(
            (
                vectors.product_code.eq('*')
                | vectors.product_code.eq(vectors.source_product_code)
            ).all()
            and np.isfinite(vectors.partner_value.to_numpy(float)).all()
            and vectors.partner_value.gt(0).all(),
            'Historical reference contribution mismatch',
        )

        r=vectors[vectors.scope=='persistent_both_endpoints']
        require(
            r.entity_code.isin(schema.persistent).all()
            and r.partner_code.isin(schema.persistent).all(),
            'Historical persistent reference mismatch',
        )

        r=vectors[vectors.scope=='neither_endpoint_uae']
        require(
            r.entity_code.ne('784').all()
            and r.partner_code.ne('784').all(),
            'Historical UAE reference mismatch',
        )

    keys=['direction','scope','entity_code','product_code']; found=[]; expected=set()
    require(not reports.duplicated(keys).any() and not vectors.duplicated(keys+['partner_code','source_product_code']).any(),'Repeated reference key')
    groups=[(d,scope) for d in ('import','export') for scope in scopes_for(year,schema is not None)] if complete else list(reports.groupby(['direction','scope']).groups)
    pairs=read(pair_path(stage,year,'full')) if complete else None
    for d,scope in groups:
        frame=load_market(stage,year,d,scope,schema=schema); r=reports[(reports.direction==d)&(reports.scope==scope)]
        if complete:
            expected.update((d,scope,frame.loc[i,'entity_code'],frame.loc[i,'product_code']) for i in selected(frame))
            if scope=='full':
                focal='importer_code' if d=='import' else 'exporter_code'; counts=pairs.groupby(focal).record_count.sum(); eligible=counts[(counts>=1000)&(counts<=20000)]; code=(eligible.idxmax() if len(eligible) else counts.idxmin()); expected.add((d,scope,code,'*'))
        for row in r.itertuples(index=False):
            e,k=row.entity_code,row.product_code; q=vectors[(vectors.direction==d)&(vectors.scope==scope)&(vectors.entity_code==e)&(vectors.product_code==k)]
            require(len(q)>0 and (q.year==year).all(),'Reference vector absent/wrong year')
            if k=='*':
                m=derived['entity_concentration.csv']; m=m[(m.year==year)&(m.direction==d)&(m.scope==scope)&(m.entity_code==e)].rename(columns={'trade_value':'market_value','aggregate_hhi':'hhi'})
            else:
                m=frame[(frame.entity_code==e)&(frame.product_code==k)]
            require(len(m)==1,'Reference expected market absent'); res=compare_reference(m.iloc[0],reference_metrics(zip(q.partner_code,q.partner_value)))
            found.append(dict(year=year,direction=d,scope=scope,entity_code=e,product_code=k,**res,status='PASS'))
        del frame
    if complete: require(set(map(tuple,reports[keys].to_numpy()))==expected,'Reference target inventory mismatch')
    require(set(map(tuple,vectors[keys].drop_duplicates().to_numpy()))==set(map(tuple,reports[keys].to_numpy())),'Reference target set mismatch')
    equivalent(pd.DataFrame(found),reports,['year']+keys)


def compare_summary(actual,saved,keys):
    # CSV blank numeric fields represent undefined statistics; normalize them to NaN on both sides.
    saved=saved.copy(); actual=actual.copy()
    for c in actual.columns:
        if pd.api.types.is_numeric_dtype(actual[c]): saved[c]=pd.to_numeric(saved[c].replace('',np.nan),errors='raise')
        else: saved[c]=saved[c].replace('',None); actual[c]=actual[c].where(actual[c].notna(),None)
    equivalent(actual,saved,keys)


def _verify_run(folder,coverage,integration,notebook01,*,_up=None,historical=False,root=None,_schema=None,_pilot=None):
    stage=Path(folder); verify_folder(stage); s=json.loads((stage/'summary.json').read_text(encoding='utf-8')); up=_up or upstream(coverage,integration,notebook01)
    years=HISTORICAL if historical else PILOT
    schema=None
    pilot=None

    if historical:
        require(root is not None,'Historical verifier requires project root')
        root=Path(root).resolve()
        checkpoint=lambda:guard(stage.parent)
        checkpoint()

        audit=up['prior_audit']
        require(
            audit['path']=='02b-a7d74ccbd56b'
            and verify_folder(
                root/'artifacts/exploration'/audit['path']
            )==audit['manifest'],
            'Historical upstream audit integrity mismatch',
        )

        schema=_schema or historical_schema(root,up)
        pilot=_pilot or accepted_pilot_identity(root,up)

        require(
            s['contract_version']=='N02-H1'
            and s['storage']=='typed_npz_v1'
            and s['market_npz_schema']==schema.describe()
            and s['accepted_pilot']==pilot
            and s['persistent_entities']==sorted(up['persistent_entities'])
            and s['persistent_products']==sorted(up['persistent_products'])
            and s['scientific_qualifications']==HISTORICAL_QUALIFICATIONS
            and s['unit']=='thousand current USD'
            and s['hhi_scale']=='0–1',
            'Historical schema, lineage or scientific contract mismatch',
        )

        expected_members=[
            (y,up['annual'].loc[y,'archive_member'],
             int(up['annual'].loc[y,'archive_uncompressed_bytes']))
            for y in years
        ]

        require(
            [(x['year'],x['name'],x['bytes'])
             for x in s['source_members']]==expected_members,
            'Historical annual member inventory mismatch',
        )

    require(s['status']==(HISTORICAL_STATUS if historical else STATUS) and s['phase']==('02E-N02-HISTORICAL' if historical else '02E-N02-PILOT') and s['selected_years']==list(years) and s['source_manifest']==up['source'] and s['upstream_manifests']==up['manifests'] and s['prior_audit']==up['prior_audit'] and s['scientific_readiness']=='NOT_ESTABLISHED','Pilot scope/provenance mismatch')
    require((_up is not None and stage.name.startswith('.n02-historical-' if historical else '.n02-pilot-')) or stage.name==s['run_id'],'Run directory identity mismatch')
    expected={market_path(stage,y,d,k,schema=schema).relative_to(stage).as_posix() for y in years for d in ('import','export') for k in scopes_for(y,historical)}
    require({p.relative_to(stage).as_posix() for p in (stage/'markets').glob('*')}==expected,'Market partition inventory mismatch')
    expected={pair_path(stage,y,k).relative_to(stage).as_posix() for y in years for k in ('full','persistent_products')}
    require({p.relative_to(stage).as_posix() for p in (stage/'pair_totals').glob('*')}==expected,'Pair partition inventory mismatch')
    expected_refs={f'references/{y}_{kind}' for y in years for kind in ('vectors.csv.gz','checks.csv')}
    require({p.relative_to(stage).as_posix() for p in (stage/'references').glob('*')}==expected_refs,'Reference partition inventory mismatch')
    derived=derive(
        stage,up,years=years,schema=schema,
        checkpoint=(lambda:guard(stage.parent)) if historical else None
    )
    if historical:
        verify_historical_inventory(stage,schema,derived)
    for file,keys in SUMMARY_KEYS.items(): compare_summary(derived[file],read(stage/file),keys)
    for year in years:
        if historical: guard(stage.parent)
        reference_readback(stage,year,derived,schema=schema)
    telemetry=read(stage/'resources.csv'); require(telemetry.year.tolist()==list(years) and telemetry.source_rows.tolist()==[int(up['annual'].loc[y,'rows']) for y in years] and (telemetry.peak_sampled_rss_bytes>0).all() and (telemetry.elapsed_seconds>0).all(),'Resource inventory mismatch')
    coverage_table=derived['population_coverage.csv']; require((telemetry.reference_markets>0).all() and (telemetry.readback_reconciliation_seconds>0).all(),'Missing reference/readback telemetry')
    for year in years:
        r=telemetry[telemetry.year==year].iloc[0]; rows=coverage_table[coverage_table.year==year]
        for d in ('import','export'):
            for scope in scopes_for(year,historical):
                expected_count=int(rows[(rows.direction==d)&(rows.scope==scope)].retained_market_count.iloc[0]); require(float(r[d+'_'+scope])==expected_count,'Telemetry market count mismatch')
        require(int(r.reference_markets)==len(read(stage/'references'/f'{year}_checks.csv')),'Reference count telemetry mismatch')
    algorithms=read(stage/'algorithm_benchmark.csv'); storage=read(stage/'storage_benchmark.csv')
    require(set(algorithms.year)=={1999,2024} and len(algorithms)==12 and not algorithms.duplicated(['year','algorithm']).any() and algorithms.status.eq('PASS').all() and (algorithms.rows>0).all() and (algorithms.seconds>=0).all(),'Algorithm benchmark inventory invalid')
    require(set(map(tuple,storage[['year','format']].to_numpy()))=={(y,k) for y in (1999,2024) for k in ('gzip_csv','npz')} and len(storage)==4 and storage.status.eq('PASS').all() and (storage.bytes>0).all() and (storage.rows>0).all() and (storage.write_seconds>=0).all() and (storage.read_seconds>=0).all(),'Storage benchmark inventory invalid')
    return s


def verify_pilot(folder,coverage,integration,notebook01,*,_up=None):
    return _verify_run(
        folder,coverage,integration,notebook01,_up=_up
    )


def verify_historical(folder,coverage,integration,notebook01,*,root):
    return _verify_run(
        folder,coverage,integration,notebook01,
        historical=True,root=root
    )


def _run(root,coverage,integration,notebook01,years=PILOT,chunk_size=100000,*,historical=False,authorization=None):
    years=tuple(years)

    if historical:
        require(
            authorization==HISTORICAL_AUTHORIZATION
            and years==HISTORICAL,
            'Explicit authorization for all thirty historical years required',
        )
    else:
        require(
            years==PILOT,
            'Only the explicitly authorized ordered four-year pilot is implemented',
        )
    root=Path(root).resolve(); base=root/'artifacts/exploration'; base.mkdir(parents=True,exist_ok=True); guard(base)
    require(0<chunk_size<=1000000,'Chunk size must be between 1 and 1,000,000')
    up=upstream(coverage,integration,notebook01)
    c=json.loads((Path(coverage)/'summary.json').read_text(encoding='utf-8')); audit=c['prior_audit']; require(audit['path']=='02b-a7d74ccbd56b' and verify_folder(base/audit['path'])==audit['manifest'],'Accepted Phase 02B integrity mismatch')
    snap,manifest=select_snapshot(root,'baci_hs92',Path(up['source']['snapshot']).name); require(manifest==up['source'],'Frozen BACI manifest differs')
    cfg=manifest['configuration']; require(cfg['version']=='202601','Unexpected release'); entities=sorted(reference(snap/next(n for n in cfg['members'] if n.startswith('country_codes_')),'country_code')); products=sorted(reference(snap/next(n for n in cfg['members'] if n.startswith('product_codes_')),'code'))
    require(up['persistent_entities']<=set(entities) and up['persistent_products']<=set(products),'Reference universe mismatch')
    schema=None
    pilot=None

    if historical:
        schema=historical_schema(root,up)
        pilot=accepted_pilot_identity(root,up)

        require(
            schema.entities==set(entities)
            and schema.products==set(products),
            'Historical storage/source universe mismatch',
        )

    initial=dict(available_ram_bytes=psutil.virtual_memory().available,free_artifact_volume_bytes=shutil.disk_usage(base).free)
    resources=[]; algorithms=[]; storage=[]; start_all=time.perf_counter()
    with zipfile.ZipFile(snap/cfg['filename']) as z, tempfile.TemporaryDirectory(prefix='.n02-historical-' if historical else '.n02-pilot-',dir=base) as temp:
        stage=Path(temp); members=annual_members(z,cfg['version'])
        for y in years:
            LOG.info('Starting authorized concentration year %s',y); guard(base); begin=time.perf_counter(); starting_disk=sum(p.stat().st_size for p in stage.rglob('*') if p.is_file()); targets={}; agg_seconds=write_seconds=benchmark_seconds=0.
            with Monitor(stage) as monitor:
                t=time.perf_counter(); member=members[y]; old=up['annual'].loc[y]; require(member.filename==old.archive_member and member.file_size==old.archive_uncompressed_bytes,'Annual member inventory mismatch')
                with z.open(member) as f, io.TextIOWrapper(f,encoding='utf-8-sig',newline='') as stream:
                    a,v=parse_annual(stream,y,entities,products,int(old.rows),chunk_size,lambda:guard(base))
                read_seconds=time.perf_counter()-t
                if y in (1999,2024):
                    t=time.perf_counter(); algorithms.extend(algorithm_benchmark(a,v,entities,products,y)); benchmark_seconds+=time.perf_counter()-t
                t=time.perf_counter(); pairs=pair_table(a,v,entities); validate_pairs(pairs); mask=scope_mask(a,entities,products,up,'persistent_products'); persistent_pairs=pair_table(a[:,mask],v[mask],entities); del mask; agg_seconds+=time.perf_counter()-t
                t=time.perf_counter(); write_frame(pairs,pair_path(stage,y,'full')); write_frame(persistent_pairs,pair_path(stage,y,'persistent_products')); write_seconds+=time.perf_counter()-t
                market_counts={}
                for scope in scopes_for(y,historical):
                    guard(base); mask=scope_mask(a,entities,products,up,scope) if scope!='full' else None
                    aa,vv=(a,v) if mask is None else (a[:,mask],v[mask]); del mask
                    for d in ('import','export'):
                        t=time.perf_counter(); m=market_table(aa,vv,entities,products,d); market_counts[d+'_'+scope]=len(m)
                        for idx in selected(m):
                            row=m.loc[idx]; targets[d,scope,row.entity_code,row.product_code]=row.to_dict()
                        if scope=='full':
                            pp=entity_table(pairs,m,d); focal='importer_code' if d=='import' else 'exporter_code'; counts=pairs.groupby(focal).record_count.sum(); # bounded but nontrivial actual aggregate case
                            eligible=counts[(counts>=1000)&(counts<=20000)]; code=(eligible.idxmax() if len(eligible) else counts.idxmin()); row=pp[pp.entity_code==code].iloc[0].rename({'trade_value':'market_value','aggregate_hhi':'hhi'}); targets[d,scope,code,'*']=row.to_dict()
                        agg_seconds+=time.perf_counter()-t; t=time.perf_counter(); save_market(m,stage,y,d,scope,schema=schema); write_seconds+=time.perf_counter()-t
                        if scope=='full' and d=='import' and y in (1999,2024):
                            t=time.perf_counter(); storage.extend(benchmark(m,stage,y,schema=schema)); benchmark_seconds+=time.perf_counter()-t
                        del m
                    del aa,vv
                del a,v,pairs,persistent_pairs
                t=time.perf_counter()
                with z.open(member) as f,io.TextIOWrapper(f,encoding='utf-8-sig',newline='') as stream: vectors,reports=reference_extract(stream,y,targets,up)
                reference_seconds=time.perf_counter()-t; t=time.perf_counter(); write_frame(vectors,stage/'references'/f'{y}_vectors.csv.gz'); write_frame(pd.DataFrame(reports),stage/'references'/f'{y}_checks.csv'); write_seconds+=time.perf_counter()-t; del vectors,reports
            ending_disk=sum(p.stat().st_size for p in stage.rglob('*') if p.is_file()); resources.append(dict(year=y,source_rows=int(old.rows),source_read_seconds=read_seconds,aggregation_seconds=agg_seconds,serialization_seconds=write_seconds,reference_seconds=reference_seconds,benchmark_seconds=benchmark_seconds,elapsed_seconds=time.perf_counter()-begin,peak_sampled_rss_bytes=monitor.peak,peak_stage_bytes=monitor.disk,peak_incremental_stage_bytes=max(0,monitor.disk-starting_disk),final_year_bytes=ending_disk-starting_disk,reference_markets=len(targets),**market_counts)); LOG.info('Year %s complete: %s records; %s markets; sampled RSS %.1f MiB',y,f'{int(old.rows):,}',market_counts,monitor.peak/2**20)
        # Shared validation measured separately from per-year processing.
        t=time.perf_counter(); guard(base)
        with Monitor(stage) as validation_monitor:
            timings={}
            derived=derive(
                stage,up,timings,years=years,schema=schema,
                checkpoint=(lambda:guard(base)) if historical else None
            )
            for r in resources: r['readback_reconciliation_seconds']=timings[r['year']]
            for name,frame in derived.items(): write_frame(frame,stage/name)
            for y in years:
                if historical: guard(base)
                reference_readback(stage,y,derived,schema=schema)
        validation_seconds=time.perf_counter()-t
        write_frame(pd.DataFrame(resources),stage/'resources.csv'); write_frame(pd.DataFrame(algorithms),stage/'algorithm_benchmark.csv'); write_frame(pd.DataFrame(storage),stage/'storage_benchmark.csv')
        run_id=('02e-n02-historical-' if historical else '02e-n02-pilot-')+uuid.uuid4().hex[:12]
        summary=dict(phase='02E-N02-HISTORICAL' if historical else '02E-N02-PILOT',contract_version='N02-H1' if historical else 'N02-P1',status=HISTORICAL_STATUS if historical else STATUS,scientific_readiness='NOT_ESTABLISHED',run_id=run_id,created_at=now(),selected_years=list(years),source_manifest=manifest,upstream_manifests=up['manifests'],prior_audit=audit,source_members=[dict(year=y,name=members[y].filename,bytes=members[y].file_size,crc32=f'{members[y].CRC:08x}') for y in years],environment=dict(python=platform.python_version(),numpy=np.__version__,pandas=pd.__version__,psutil=psutil.__version__,platform=platform.platform()),algorithm='annual_compact_arrays_grouped_sort_exact_bitmap',chunk_size=chunk_size,storage='typed_npz_v1' if historical else 'gzip_csv',storage_decision='Pilot reference format; compare measured alternatives before historical authorization',unit='thousand current USD',hhi_scale='0–1',tolerances=dict(money_absolute=MONEY_ATOL,money_relative=MONEY_RTOL,upstream_absolute=1e-6,upstream_relative=1e-9,dimensionless_absolute=EPS,squared_value_absolute=1e-16,effective_count_relative=1e-10),persistent_entities=sorted(up['persistent_entities']),persistent_products=sorted(up['persistent_products']),resource_start=initial,validation_seconds=validation_seconds,validation_peak_sampled_rss_bytes=validation_monitor.peak,stage_peak_sampled_bytes=validation_monitor.disk,elapsed_before_final_verification_seconds=time.perf_counter()-start_all,limitations=LIMITATIONS,reference_note='Selected actual source rows independently read; full partner distributions only for selected markets. 2022 endpoint comparator uses accepted derived Phase 02D pairs; no 2022 raw read.',resource_note='RSS and stage bytes sampled every 0.5 seconds; not OS high-water marks. Final verification time reported in terminal separately.')
        if historical:
            summary.update(
                market_npz_schema=schema.describe(),
                accepted_pilot=pilot,
                scientific_qualifications=HISTORICAL_QUALIFICATIONS,
                storage_decision='Typed compressed NPZ, exact full readback',
                reference_note=(
                    'All thirty annual members independently reread '
                    'for selected reference vectors. 2022 endpoint '
                    'totals are freshly reconstructed and reconciled.'
                ),
                historical_comparisons='All 29 adjacent annual periods',
                uae_partner_sensitivity_years=[2022,2023,2024],
                benchmark_note=(
                    'Historical NPZ write timing includes exact '
                    'readback validation.'
                ),
            )

        write_json(stage/'summary.json',summary); write_json(stage/'manifest.json',{'status':'success','files':file_records(stage)})
        t=time.perf_counter(); _verify_run(stage,coverage,integration,notebook01,_up=up,historical=historical,root=root,_schema=schema,_pilot=pilot); LOG.info('Final readback verification seconds: %.2f',time.perf_counter()-t)
        final=base/run_id; require(not final.exists(),'Run collision'); stage.rename(final)
    return final,summary


def run_pilot(root,coverage,integration,notebook01,years=PILOT,chunk_size=100000):
    return _run(
        root,coverage,integration,notebook01,years,chunk_size
    )


def run_historical(root,coverage,integration,notebook01,*,authorization,chunk_size=100000):
    return _run(
        root,coverage,integration,notebook01,
        HISTORICAL,chunk_size,
        historical=True,authorization=authorization
    )
