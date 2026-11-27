from pathlib import Path
import argparse, json, hashlib, zipfile, re, itertools, io, math, collections
import pandas as pd
from PIL import Image
ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path,required=True);ap.add_argument('--project',type=Path,required=True);a=ap.parse_args();r=a.project;dd=r/'dashboard_data';md=r/'TradeFragility.SemanticModel/definition';pd0=r/'TradeFragility.Report/definition/pages';sha=lambda b:hashlib.sha256(b).hexdigest();checks=[]
def ck(n,x):
 checks.append({'check':n,'pass':bool(x)});assert x,n
def read(t):return pd.read_csv(dd/(t+'.csv'),dtype=str,keep_default_na=False)
def js(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
base=a.inputs/'TradeFragility_PBI_Complete_V3_Final.zip';ck('V3 archive pinned',sha(base.read_bytes())=='a78d40ee7691c738356f3422f43d875b23763cc95456506c051830e3950fb052');z=zipfile.ZipFile(base);prefix=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(prefix+'package_manifest.json'));ck('original archive CRC',z.testzip() is None);ck('original manifest member inventory',set(z.namelist())=={prefix+n for n in m['files']}|{prefix+'package_manifest.json'})
for n,h in m['files'].items():
 b=z.read(prefix+n);ck('V3 exact member '+n,len(b)==h['bytes'] and sha(b)==h['sha256'])
origdata=[n for n in m['files'] if n.startswith('dashboard_data/')];ck('original data count',len(origdata)==33)
for n in origdata:ck('unchanged original CSV '+n,(r/n).read_bytes()==z.read(prefix+n))
ck('only new data is categorical selector',{p.name for p in dd.glob('*.csv')}=={Path(n).name for n in origdata}|{'SkillLens.csv'});ck('selector ordinals',list(read('SkillLens').Ordinal)==['1','2','3','4']);fields={};allmeasures=[];oldnum=0;newnum=0
for p in (md/'tables').glob('*.tmdl'):
 s=p.read_text();cols=re.findall(r'^\tcolumn (\w+)',s,re.M);measures=re.findall(r"^\tmeasure '([^']+)'",s,re.M);fields[p.stem]={'Column':set(cols),'Measure':set(measures)};allmeasures+=measures;newnum+=len(measures)
 n=p.relative_to(r).as_posix()
 if n in m['files']:
  old=z.read(prefix+n).decode();ol=[l for l in old.splitlines() if l.startswith('\tmeasure ')];oldnum+=len(ol);ck('old DAX exact '+p.stem,all(l in s.splitlines() for l in ol));ck('all original columns and partitions exact '+p.stem,old[old.index('\n\tcolumn '):]==s[s.index('\n\tcolumn '):])
ck('original 136 measures',oldnum==136);ck('new 41 measures',newnum-oldnum==41);ck('unique measure names',len(allmeasures)==len(set(allmeasures)));ck('34 tables',len(fields)==34);ck('relationships byte identical',(md/'relationships.tmdl').read_bytes()==z.read(prefix+'TradeFragility.SemanticModel/definition/relationships.tmdl'));ck('original primary sidebar assets byte identical',all((r/n).read_bytes()==z.read(prefix+n) for n in m['files'] if re.search(r'/Canvas_0[1-8]\.png$',n)));ck('V4 data root',r.name in (md/'expressions.tmdl').read_text() and 'Complete_V3_Final' not in (md/'expressions.tmdl').read_text())
for p in r.rglob('*.json'):json.loads(p.read_text())
meta=json.loads((pd0/'pages.json').read_text());origmeta=json.loads(z.read(prefix+'TradeFragility.Report/definition/pages/pages.json'));ck('eight primary order preserved',meta['pageOrder'][:8]==origmeta['pageOrder']);ck('13 pages listed',len(meta['pageOrder'])==len(set(meta['pageOrder']))==13);ck('active page preserved',meta['activePageName']==origmeta['activePageName']);vcount=0;navcount=0;interactions=0;pages=[]
for pi in meta['pageOrder']:
 p=pd0/pi/'page.json';d=json.loads(p.read_text());vs={f.parent.name:json.loads(f.read_text()) for f in p.parent.glob('visuals/*/visual.json')};vcount+=len(vs);ck('page folder name '+pi,d['name']==pi);its=d['visualInteractions'];interactions+=len(its);ck('interaction targets valid '+pi,all(x['source'] in vs and x['target'] in vs and x['type'] in ('DataFilter','NoFilter','Default','HighlightFilter') for x in its));ck('no duplicate interaction pairs '+pi,len({(x['source'],x['target']) for x in its})==len(its));asset=d['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];ck('asset dimensions '+pi,Image.open(r/'TradeFragility.Report/StaticResources/RegisteredResources'/asset).size==(d['width'],d['height']))
 if pi in origmeta['pageOrder']:
  oldp=json.loads(z.read(prefix+p.relative_to(r).as_posix()));ck('original interactions preserved '+pi,all(x in its for x in oldp['visualInteractions']))
  for n in z.namelist():
   if n.startswith(prefix+p.parent.relative_to(r).as_posix()+'/visuals/') and n.endswith('/visual.json'):
    ov=json.loads(z.read(n));v=vs[ov['name']];ck('original query preserved '+ov['name'],v['visual'].get('query')==ov['visual'].get('query'))
    if ov['visual']['visualType']=='actionButton':ck('original action preserved '+ov['name'],v['visual']['visualContainerObjects']['visualLink']==ov['visual']['visualContainerObjects']['visualLink']);navcount+=int(ov['position']['x']<200)
 else:ck('secondary page hidden in view mode '+pi,d['visibility']=='HiddenInViewMode')
 for vid,v in vs.items():
  xy=v['position'];ck('geometry '+vid,xy['x']>=0 and xy['y']>=0 and xy['x']+xy['width']<=d['width'] and xy['y']+xy['height']<=d['height']);ck('visual folder name '+vid,v['name']==vid)
  for q in v['visual'].get('query',{}).get('queryState',{}).values():
   for pr in q.get('projections',[]):
    for typ,f in pr['field'].items():
     if typ in ('Column','Measure'):t=f['Expression']['SourceRef']['Entity'];ck('field '+vid+' '+t+'.'+f['Property'],f['Property'] in fields[t][typ])
  if v['visual']['visualType']=='actionButton':
   l=v['visual']['visualContainerObjects']['visualLink'][0]['properties'];t=l.get('navigationSection');
   if t:ck('navigation destination '+vid,t['expr']['Literal']['Value'].strip("'") in meta['pageOrder'])
 for x,y in itertools.combinations(vs.values(),2):
  aa,bb=x['position'],y['position'];ck('no visual overlap '+x['name']+' '+y['name'],min(aa['x']+aa['width'],bb['x']+bb['width'])<=max(aa['x'],bb['x']) or min(aa['y']+aa['height'],bb['y']+bb['height'])<=max(aa['y'],bb['y']))
 pages.append({'name':d['displayName'],'visuals':len(vs),'interactions':len(its)})
ck('64 original native navigation targets',navcount==64);ck('13-page visual count',vcount==369)
# Independent accepted-source reconciliation of all records supporting new lenses.
sp=next(a.inputs.glob('TradeFragility_PBI_Source_Inputs*.zip'));ck('accepted source archive hash',sha(sp.read_bytes())=='47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8');sz=zipfile.ZipFile(sp)
def src(n):return pd.read_csv(io.BytesIO(sz.read(next(x for x in sz.namelist() if x.endswith('/'+n)))),dtype=str,keep_default_na=False)
def compare(n,b,s,keys,values):
 q=b.merge(s,on=keys,validate='one_to_one',suffixes=('_bi','_src'));ck(n+' keys',len(q)==len(b)==len(s));
 for col in values:
  x=pd.to_numeric(q[col+'_bi']);y=pd.to_numeric(q[col+'_src']);ck(n+' '+col,((x-y).abs()<=2e-12+2e-14*y.abs()).all())
 return len(q)
cs=src('entity_concentration.csv').rename(columns={'year':'Year','direction':'Role','scope':'Scope','entity_code':'Code','trade_value':'Native','aggregate_hhi':'Aggregate','weighted_product_hhi':'Product','aggregation_gap':'Gap','partner_count':'Partners','observed_product_markets':'Markets'});co=read('Concentration');records=compare('concentration',co,cs,['Year','Role','Scope','Code'],['Native','Aggregate','Product','Gap','Partners','Markets']);ck('effective partners independent identity',max(abs(co.Effective.astype(float)-1/co.Aggregate.astype(float)))<1e-10)
ps=src('product_exposure_profiles.csv').rename(columns={'year':'Year','product_code':'Code','full_value_native':'Native','full_relationship_count':'Relationships','importer_only_value':'ImporterOnly','exporter_only_value':'ExporterOnly','mutual_value':'Mutual','majority_value_native':'Majority','majority_value_share':'Share'});po=read('ProductExposure');records+=compare('product profiles',po,ps,['Year','Code'],['Native','Relationships','ImporterOnly','ExporterOnly','Mutual','Majority','Share']);names=read('ProductNames');ck('lexical codes six digits',po.Code.str.fullmatch(r'\d{6}').all());ck('unique product selectors',names.ShortLabel.is_unique)
fr=[]
for pat,h in [('PRED_A1_DEVVAL*REVIEW.zip','d942a6fc32a17e04894cbab73a0919172ba2787c34d5719514af02d6abbd0fa1'),('PRED_A1_LOCKED_TEST*REVIEW.zip','b695668c708039e3c2f2b993197cc22ad0f38d0ee987f5cef053999773a884f4')]:
 p=next(a.inputs.glob(pat));ck('accepted predictive archive '+p.name,sha(p.read_bytes())==h);zz=zipfile.ZipFile(p);fr.extend(json.loads(l) for l in zz.read('results/aggregate_evaluation.jsonl').splitlines())
fs=pd.DataFrame(fr).rename(columns={'target_id':'Target','direction':'Role','protocol':'Protocol','specification':'Model','weighting':'Weight','annual_equal_mae':'MAE','scored_origins':'Scored'});fs.Target=fs.Target.map({'A':'Aggregate HHI','P':'Product HHI'});fs.Weight=fs.Weight.map({'E':'Equal entity','V':'Origin value'});fo=read('ForecastAggregate');records+=compare('saved forecast aggregates',fo,fs,['Target','Role','Protocol','Model','Weight'],['MAE','Scored'])
# Numerical acceptance reference table, for all allowed protocol/target/direction/weight combinations.
lenses={};ff=fo.assign(MAE=fo.MAE.astype(float));
for k,g in ff.groupby(['Target','Role','Protocol','Weight']):
 vals=g.set_index('Model').MAE;ck('nine archived models '+'|'.join(k),len(vals)==9 and vals.index.is_unique);lenses['|'.join(k)]={'persistence_mae':float(vals.B0),'integrated_mae':float(vals.M3),'signed_skill':float(1-vals.M3/vals.B0)}
ref={'fixed_test_lenses':{k:v for k,v in lenses.items() if '|test_fixed|' in k},'all_lenses':lenses,'comparison_lab_2024_export':{},'product_dossier_2024_270900':{},'bilateral_2024':{}}
for code in ['156','842']:
 q=co[(co.Year=='2024')&(co.Role=='export')&(co.Scope=='full')&(co.Code==code)];ck('single lab default row '+code,len(q)==1);t=q.iloc[0];ref['comparison_lab_2024_export'][code]={k:float(t[k]) for k in ['Native','Aggregate','Product','Gap','Partners','Effective']};ref['comparison_lab_2024_export'][code]['trade_USD_B']=float(t.Native)/1e6
ref['lab_default_gap_difference']=ref['comparison_lab_2024_export']['156']['Gap']-ref['comparison_lab_2024_export']['842']['Gap']
q=po[(po.Year=='2024')&(po.Code=='270900')];ck('single product dossier default',len(q)==1);t=q.iloc[0];ref['product_dossier_2024_270900']={k:float(t[k]) for k in ['Native','Majority','Relationships','Share']};ref['product_dossier_2024_270900']['trade_USD_B']=float(t.Native)/1e6;ref['product_dossier_2024_270900']['majority_USD_B']=float(t.Majority)/1e6
pair=pd.read_csv(dd/'Pair.csv',dtype={'ExporterCode':str,'ImporterCode':str});
for role,fc,pc in [('export','ExporterCode','ImporterCode'),('import','ImporterCode','ExporterCode')]:
 for counter in [None,'842']:
  g=pair[pair[fc]=='156'];f=g if counter is None else g[g[pc]==counter];h=f.groupby('Year').ValueNative.sum()/1e6;ref['bilateral_2024'][role+'|'+str(counter)]={'observed_years':len(h),'peak_year':int(h.idxmax()),'peak_USD_B':float(h.max()),'reference_value_USD_B':float(h.loc[2024]),'reference_portfolio_share':float(f[f.Year==2024].ValueNative.sum()/g[g.Year==2024].ValueNative.sum())}
ck('default China focal history observed years',ref['bilateral_2024']['export|None']['observed_years']==30)
ck('fixed product export equal-entity skill approximately 1.25%',abs(lenses['Product HHI|export|test_fixed|Equal entity']['signed_skill']-.01247)<.00002);ck('fixed monetary export deterioration >27%',lenses['Product HHI|export|test_fixed|Origin value']['signed_skill']<-.27)
js(r/'validation/v4_desktop_reference.json',ref);js(r/'validation/v4_independent_validation.json',{'status':'PASS_STATIC_AND_SAVED_SOURCE_RECONCILIATION_DESKTOP_PENDING','checks_passed':len(checks),'checks_failed':0,'original_data_files':len(origdata),'original_dax':oldnum,'new_dax':newnum-oldnum,'new_source_records_reconciled':records,'pages':pages,'visuals':vcount,'interactions':interactions,'checks':checks,'desktop_engine_executed':False,'full_official_schema_validation':False,'deneb_specs_installed':False,'raw_baci_read':False,'notebooks_modified':False,'models_fitted':0});print('PASS',len(checks),'checks',records,'keyed records',vcount,'visuals',interactions,'interactions');print(json.dumps({k:ref[k] for k in ['comparison_lab_2024_export','product_dossier_2024_270900','bilateral_2024','lab_default_gap_difference']},indent=2))
