"""Independent V2 readback: original archive, actual source rows, visual contracts, numerical expectations. No Desktop engine."""
from pathlib import Path
import argparse,json,hashlib,zipfile,io,math,re,collections
import pandas as pd
ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path,required=True);ap.add_argument('--project',type=Path,required=True);a=ap.parse_args();r=a.project;base=a.inputs;dd=r/'dashboard_data';md=r/'TradeFragility.SemanticModel/definition';sha=lambda b:hashlib.sha256(b).hexdigest();checks=[];records=0
def ck(n,v):checks.append({'check':n,'pass':bool(v)});assert v,n
def rd(t):return pd.read_csv(dd/(t+'.csv'),dtype=str,keep_default_na=False)
def same_numeric(a,b,tol=2e-12):
 a=pd.to_numeric(a);b=pd.to_numeric(b);return ((a-b).abs()<=tol+2e-14*b.abs()).all()
def source(pattern,suffix,hash_expected):
 p=next(base.glob(pattern));ck(p.name+' exact archive',sha(p.read_bytes())==hash_expected);z=zipfile.ZipFile(p);n=[x for x in z.namelist() if x==suffix or x.endswith('/'+suffix)];ck(suffix+' member unique',len(n)==1);b=z.read(n[0]);return pd.read_csv(io.BytesIO(b),dtype=str,keep_default_na=False),sha(b)
# Read original ZIP itself, rather than builder's expectations.
p=base/'TradeFragility_PBI_Complete_Candidate.zip';ck('original full package exact',sha(p.read_bytes())=='5a05ab6b182bb7f9354cd87fc2a90c42d679725fdd37d8c6843c9c551699c910');z=zipfile.ZipFile(p);prefix=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(prefix+'package_manifest.json'));orig_expr=0;orig_tables=0
for n,h in m['files'].items():
 if n.startswith('dashboard_data/'):
  ck('original fact/dimension bytes '+n,sha((r/n).read_bytes())==h['sha256']);orig_tables+=1
 if n.startswith('TradeFragility.SemanticModel/definition/tables/'):
  o=z.read(prefix+n).decode();new=(r/n).read_text();ls=[l for l in o.splitlines() if l.startswith('\tmeasure ')];orig_expr+=len(ls);ck('original expressions '+n,all(l in new.splitlines() for l in ls));ck('original column definitions '+n,o[o.index('\n\tcolumn '):]==new[new.index('\n\tcolumn '):])
ck('all 30 tables preserved',orig_tables==30);ck('93 original measures preserved',orig_expr==93)
# Independently match the new product dictionary to original accepted HS records.
s,hs_hash=source('TradeFragility_PBI_Source_Inputs*.zip','product_exposure_profiles.csv','47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8');d=rd('ProductNames');o=s[['product_code','product_description']].drop_duplicates();q=d.merge(o,left_on='Code',right_on='product_code',validate='one_to_one');ck('product dictionary exact full description',len(q)==len(d)==len(o)==5018 and (q.Description==q.product_description).all());ck('short labels unique',d.ShortLabel.is_unique);ck('original lexical labels exact',set(d.Label)==set(rd('ProductExposure').Label));records+=len(q)
# C1 accepted directional source, independent support reconciliation for all five archived economic outcomes.
s,econ_hash=source('TradeFragility_N04_C1_Evidence*.zip','directional_trade_context.csv','f38639cb14d5b9ea9ffde9b15616f8944300e1a2bbb2d38ae54faa24713b20c9');receipt=json.loads(next(base.glob('N06_CONTROLLED_INSTALL*.json')).read_text());h=[v['sha256'] for k,v in receipt['after']['files'].items() if k.endswith('\\directional_trade_context.csv')];ck('C1 member matches installed accepted receipt',econ_hash in h);s=s[s.eligible_EQ01_joint.str.lower()=='true'];d=rd('EconProfiles');q=d.merge(s,left_on=['Year','Role','Code'],right_on=['year','direction','entity_code'],validate='one_to_one');ck('accepted joint support exact keys',len(q)==len(d)==len(s)==6054);records+=len(q)
for x,y in [('GDP','NY.GDP.MKTP.CD'),('HHI','aggregate_hhi'),('Partners','partner_count'),('Effective','effective_partner_count'),('Markets','observed_product_markets'),('Native','trade_value')]:ck('economic '+x+' exact values',same_numeric(q[x],q[y]))
ck('GDP log10 verified',same_numeric(q.GDPLog,pd.to_numeric(q['NY.GDP.MKTP.CD']).map(math.log10)));ck('mapping classes unchanged',(q.Mapping==q.audit_mapping_class).all());ck('effective / observed ratio verified',same_numeric(q.Ratio,pd.to_numeric(q.effective_partner_count)/pd.to_numeric(q.partner_count)))
e=rd('Economic');ann=rd('Annual').set_index('Year').ValueNative.astype(float);d0=d.copy()
for c in ['GDP','HHI','Partners','Effective','Markets','Ratio','Native']:d0[c]=pd.to_numeric(d0[c])
for (yr,role),g in d0.groupby(['Year','Role']):
 for outcome,c in [('Aggregate HHI','HHI'),('Observed partners','Partners'),('Effective partners','Effective'),('Product markets','Markets'),('Effective / observed partners','Ratio')]:
  u=e[(e.Year==yr)&(e.Role==role)&(e.Outcome==outcome)].iloc[0];ck(f'{yr}/{role}/{outcome} count',len(g)==int(u.Entities));ck(f'{yr}/{role}/{outcome} monetary coverage',abs(g.Native.sum()/ann.loc[yr]-float(u.Coverage))<1e-10)
  # Ties in ratios can be sensitive to serialized division; independent exact correlation for direct measures.
  if c!='Ratio':ck(f'{yr}/{role}/{outcome} Spearman rank',abs(g.GDP.rank().corr(g[c].rank())-float(u.Rho))<1e-10)
# Four signed decomposition components reconcile from original accepted wide table.
d=rd('Decomposition');x=rd('DecompositionComponents');mp={'Within-outcome change':'Within','Monetary reweighting':'Reweight','Earlier bridge':'EarlierBridge','Later bridge':'LaterBridge'};ck('component row count',len(x)==len(d)*4==232);records+=len(x)
for label,c in mp.items():
 q=x[x.Component==label].merge(d,on=['YearFrom','YearTo','Role'],validate='one_to_one');ck(label+' exact component',len(q)==58 and same_numeric(q.Change,q[c]))
g=x.assign(Change=x.Change.astype(float)).groupby(['YearTo','Role'],as_index=False).Change.sum().merge(d,on=['YearTo','Role'],validate='one_to_one');ck('58 full changes reconcile to 4 components',same_numeric(g.Change,g.FullChange))
# Independent numerical references for local engine query acceptance.
ref={};ex=rd('ExposureMix');ex.Share=ex.Share.astype(float);ref['exposure']={}
for (yr,gr),g in ex.groupby(['Year','Grain']):
 ref['exposure'][yr+'|'+gr]={'either':g[g.Category.isin(['Importer only','Exporter only','Mutual majority'])].Share.sum(),'mutual':g[g.Category=='Mutual majority'].Share.sum()};ck('coverage partition '+yr+' '+gr,abs(g.Share.sum()-1)<1e-10)
ref['economic_2024_export']=e.query('Year=="2024" and Role=="export" and Outcome=="Aggregate HHI"').iloc[0].to_dict();ref['economic_scatter_points_2024_export']=len(d0.query('Year=="2024" and Role=="export"'));ref['decomposition_2024_export']=x.query('YearTo=="2024" and Role=="export"')[['Component','Change']].to_dict('records');ref['forecast_scenarios']={};f=rd('ForecastSensitivity');f.MAE=f.MAE.astype(float)
for (target,role,protocol,weight),g in f[f.Sensitivity.isin(['R01','R02','R03','R04','R05']) & f.Model.isin(['M2','M3'])].groupby(['Target','Role','Protocol','Weight']):
 p=g.pivot(index='Sensitivity',columns='Model',values='MAE');ck('all five primary sensitivity cases '+target+role+protocol+weight,len(p)==5 and p.notna().all().all());ref['forecast_scenarios']['|'.join([target,role,protocol,weight])]=(1-p.M3/p.M2).to_dict()
fa=rd('ForecastAggregate');fa.MAE=fa.MAE.astype(float);p=fa.query('Target=="Product HHI" and Role=="export" and Protocol=="test_fixed" and Weight=="Equal entity"').sort_values('MAE');ck('nine models and B4 lowest default',len(p)==9 and p.Model.iloc[0]=='B4');ref['forecast_default_models']=p[['Model','MAE']].to_dict('records');ref['qualifications']=56;ck('qualifications unchanged count and original full texts',len(rd('Qualifications'))==56)
# Verify exact R3 interaction preservation, original controls retained, and explicit V2 cross-filter contracts.
report=r/'TradeFragility.Report/definition/pages';pg=sorted(report.glob('*/page.json'),key=lambda p:json.loads(p.read_text())['displayName']);pages=[]
for i,p in enumerate(pg):
 d=json.loads(p.read_text());old=json.loads(z.read(prefix+str(p.relative_to(r)).replace('\\','/')));vis={v.parent.name:json.loads(v.read_text()) for v in p.parent.glob('visuals/*/visual.json')};pages.append(vis)
 if i==0:ck('Page 01 all original interactions exact',old['visualInteractions']==d['visualInteractions'])
 for n,v in vis.items():
  if v['visual']['visualType'] in ('actionButton','slicer'):
   key=prefix+str((p.parent/'visuals'/n/'visual.json').relative_to(r)).replace('\\','/');ck('original control '+n,json.loads(z.read(key))==v)
  if v['visual']['visualType']=='lineChart':ck('scalar timeline '+n,v['visual']['objects']['categoryAxis'][0]['properties']['axisType']['expr']['Literal']['Value']=="'Scalar'")
 if i==1:ck('partner click filters only permitted history',any(x=={'source':'f3a6f6b5ff0d570a589e','target':'4d3bbb25cdb99c7aa979','type':'DataFilter'} for x in d['visualInteractions']))
 if i==7:ck('qualification register permits reader interaction',any(x['source']=='1fdd2c5be44b0f0fc560' and x['type']=='DataFilter' for x in d['visualInteractions']))
ck('MAE label precision five',pages[6]['cae73c364033256e3c73']['visual']['objects']['labels'][0]['properties']['labelPrecision']['expr']['Literal']['Value']=='5D');ck('HHI label precision three',pages[2]['e25ed4b0e59d8dfc4c5f']['visual']['objects']['labels'][0]['properties']['labelPrecision']['expr']['Literal']['Value']=='3D')
ck('all eight pages implemented',len(pages)==8);ck('two native scatter definitions',sum(v['visual']['visualType']=='scatterChart' for x in pages for v in x.values())==2)
# no claim that the Power BI engine has actually been run.
report={'status':'V2_INDEPENDENT_READBACK_PASS_DESKTOP_PENDING','checks':checks,'passed':len(checks),'failed':0,'new_keyed_records_compared':records,'original_data_tables_preserved':orig_tables,'original_measures_preserved':orig_expr,'desktop_rendering':'NOT RUN','DAX_engine_execution':'NOT RUN','no_research_reexecution':True}
(r/'validation/v2_independent_audit.json').write_text(json.dumps(report,indent=2)+'\n');(r/'validation/v2_desktop_reference.json').write_text(json.dumps(ref,indent=2)+'\n');print(report['status'],len(checks),records)
