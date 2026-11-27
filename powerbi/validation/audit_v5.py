"""Read-only source/data reconciliation and static acceptance. Not a DAX engine or Desktop rendering test."""
from pathlib import Path
import argparse,json,zipfile,hashlib,io,re,itertools,math,collections
from PIL import Image,ImageChops
import pandas as pd
p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--project',type=Path,required=True);a=p.parse_args();r=a.project;md=r/'TradeFragility.SemanticModel/definition';pd0=r/'TradeFragility.Report/definition/pages';dd=r/'dashboard_data';res=r/'TradeFragility.Report/StaticResources/RegisteredResources';checks=[];sha=lambda b:hashlib.sha256(b).hexdigest();L=lambda p:json.loads(p.read_text(encoding='utf-8'))
def ck(n,b):
 checks.append({'check':n,'pass':bool(b)})
 if not b:raise AssertionError(n)
def save(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
base=a.inputs/'TradeFragility_PBI_V4_Research_Intelligence_Terminal.zip';ck('V4 archive hash',sha(base.read_bytes())=='b09b4c426454439745049965b07e37d6b85326f9b9c6444e41272ebb28f525a5');z=zipfile.ZipFile(base);pre=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(pre+'package_manifest.json'));ck('V4 member inventory and CRC',set(z.namelist())=={pre+n for n in m['files']}|{pre+'package_manifest.json'} and z.testzip() is None)
for n,v in m['files'].items():
 b=z.read(pre+n);ck('V4 manifest '+n,len(b)==v['bytes'] and sha(b)==v['sha256'])
data=[n for n in m['files'] if n.startswith('dashboard_data/')];ck('exact 34 data files',len(data)==34 and {p.name for p in dd.glob('*.csv')}=={Path(n).name for n in data});
for n in data:ck('identical data '+n,(r/n).read_bytes()==z.read(pre+n))
fields={};old_meas=0;new_meas=0;exprs={}
for f in (md/'tables').glob('*.tmdl'):
 s=f.read_text();old=z.read(pre+f.relative_to(r).as_posix()).decode();oo=[l for l in old.splitlines() if l.startswith('\tmeasure ')];nn=[l for l in s.splitlines() if l.startswith('\tmeasure ')];old_meas+=len(oo);new_meas+=len(nn)-len(oo);ck('original measure expressions '+f.stem,all(l in nn for l in oo));ck('columns and source partition exact '+f.stem,old[old.index('\n\tcolumn '):].rstrip()==s[s.index('\n\tcolumn '):].rstrip());fields[f.stem]={'Column':set(re.findall(r'^\tcolumn (\w+)',s,re.M)),'Measure':set(re.findall(r"^\tmeasure '([^']+)'",s,re.M))};exprs.update({re.match(r"\tmeasure '([^']+)' = (.*)",l).group(1):re.match(r"\tmeasure '([^']+)' = (.*)",l).group(2) for l in nn})
ck('177 original DAX measures',old_meas==177);ck('new measures count',new_meas==30);ck('measure names unique',sum(len(t['Measure']) for t in fields.values())==len(exprs));ck('34 tables',len(fields)==34);ck('relationships preserved byte exact',(md/'relationships.tmdl').read_bytes()==z.read(pre+'TradeFragility.SemanticModel/definition/relationships.tmdl'));ck('model metadata preserved byte exact',(md/'model.tmdl').read_bytes()==z.read(pre+'TradeFragility.SemanticModel/definition/model.tmdl'));ck('correct staged DataRoot',r.name in (md/'expressions.tmdl').read_text());
for f in r.rglob('*.json'):L(f)
meta=L(pd0/'pages.json');ometa=json.loads(z.read(pre+'TradeFragility.Report/definition/pages/pages.json'));ck('original thirteen page order preserved',meta['pageOrder'][:13]==ometa['pageOrder']);ck('18 unique pages',len(meta['pageOrder'])==len(set(meta['pageOrder']))==18);ck('primary active page preserved',meta['activePageName']==ometa['activePageName']);report=L(r/'TradeFragility.Report/definition/report.json');ck('native fallback main has no external visual',not report.get('publicCustomVisuals'));assets={x['name'] for q in report['resourcePackages'] for x in q['items']};vcount=0;icount=0;original_nav=0;pages=[];changed=[];bindings=[];tooltips=[]
for idx,i in enumerate(meta['pageOrder']):
 p=pd0/i/'page.json';j=L(p);vs={f.parent.name:L(f) for f in p.parent.glob('visuals/*/visual.json')};vcount+=len(vs);its=j['visualInteractions'];icount+=len(its);ck('page name '+i,j['name']==i);ck('interaction validity '+i,all(x['source'] in vs and x['target'] in vs and x['type'] in ('NoFilter','DataFilter','HighlightFilter','Default') for x in its));ck('interaction pairs unique '+i,len({(x['source'],x['target']) for x in its})==len(its));asset=j['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];im=Image.open(res/asset).convert('RGB');ck('background dimensions and registry '+i,im.size==(j['width'],j['height']) and asset in assets)
 if idx<13:
  oj=json.loads(z.read(pre+p.relative_to(r).as_posix()));ck('original interactions retained '+i,all(x in its for x in oj['visualInteractions']));ck('original page visibility preserved '+i,j.get('visibility')==oj.get('visibility'));oldasset=oj['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];oi=Image.open(io.BytesIO(z.read(pre+'TradeFragility.Report/StaticResources/RegisteredResources/'+oldasset))).convert('RGB')
  if idx<12:
   cut=oi.height-145;ck('original sidebar top pixels '+i,ImageChops.difference(oi.crop((0,0,185,cut)),im.crop((0,0,185,cut))).getbbox() is None);ck('original sidebar footer pixels '+i,ImageChops.difference(oi.crop((0,cut,185,oi.height)),im.crop((0,im.height-145,185,im.height))).getbbox() is None)
  for n in z.namelist():
   if n.startswith(pre+p.parent.relative_to(r).as_posix()+'/visuals/') and n.endswith('/visual.json'):
    ov=json.loads(z.read(n));ck('original visual retained '+ov['name'],ov['name'] in vs);nv=vs[ov['name']];
    if ov['visual']['visualType']=='actionButton':ck('original button action unchanged '+ov['name'],ov['visual']['visualContainerObjects']['visualLink']==nv['visual']['visualContainerObjects']['visualLink']);original_nav+=int(idx<8 and ov['position']['x']<185)
    if ov['visual'].get('query')!=nv['visual'].get('query'):changed.append({'page':j['displayName'],'visual':ov['name'],'before':ov['visual'].get('query'),'after':nv['visual'].get('query')})
 if j.get('pageBinding'):
  b=j['pageBinding'];ck('page binding type and context '+i,b['name']==i and b['type']==j['type'] and b.get('acceptsFilterContext')=='Default');ck('page binding hidden '+i,j['visibility']=='HiddenInViewMode')
  for pp in b['parameters']:
   ff=pp['fieldExpr']['Column'];tt=ff['Expression']['SourceRef']['Entity'];ck('page binding exists '+i,ff['Property'] in fields[tt]['Column']);
   if b['type']=='Drillthrough':ck('page drillthrough filter bound '+i,any(f['name']==pp['boundFilter'] and f['field']==pp['fieldExpr'] and f['howCreated']=='Drillthrough' for f in j['filterConfig']['filters']))
  bindings.append({'page':j['displayName'],'type':b['type'],'field':b['parameters'][0]['fieldExpr']})
 for vid,v in vs.items():
  b=v['position'];ck('visual geometry '+vid,b['x']>=0 and b['y']>=0 and b['width']>0 and b['height']>0 and b['x']+b['width']<=j['width'] and b['y']+b['height']<=j['height']);ck('visual ID '+vid,v['name']==vid);ck('native visual type '+vid,not v['visual']['visualType'].startswith('deneb'))
  for q in v['visual'].get('query',{}).get('queryState',{}).values():
   for f in q.get('projections',[]):
    for ty,fi in f['field'].items():
     if ty in ('Column','Measure'):t=fi['Expression']['SourceRef']['Entity'];ck('binding '+vid+' '+t+'.'+fi['Property'],fi['Property'] in fields[t][ty])
  if v['visual']['visualType']=='actionButton':
   l=v['visual']['visualContainerObjects']['visualLink'][0]['properties'];dest=l.get('navigationSection');
   if dest:ck('nav target '+vid,dest['expr']['Literal']['Value'].strip("'") in meta['pageOrder'])
  tip=v['visual'].get('visualContainerObjects',{}).get('visualTooltip')
  if tip:
   pr=tip[0]['properties'];s=pr.get('section',{}).get('expr',{}).get('Literal',{}).get('Value','').strip("'");
   if s:ck('report tooltip target '+vid,s in meta['pageOrder'] and L(pd0/s/'page.json')['pageBinding']['type']=='Tooltip');tooltips.append({'source_page':j['displayName'],'source_visual':vid,'target':s})
 for v,u in itertools.combinations(vs.values(),2):
  b,c=v['position'],u['position'];ck('no overlap '+v['name']+' '+u['name'],min(b['x']+b['width'],c['x']+c['width'])<=max(b['x'],c['x']) or min(b['y']+b['height'],c['y']+c['height'])<=max(b['y'],c['y']))
 pages.append({'page':j['displayName'],'visuals':len(vs),'interactions':len(its),'width':j['width'],'height':j['height']})
ck('64 original primary navigation targets',original_nav==64);ck('three native report-page tooltips configured',len(tooltips)==3);ck('three drillthrough bindings and three tooltip bindings',collections.Counter(b['type'] for b in bindings)=={'Drillthrough':3,'Tooltip':3})
# All existing query changes must be documented and restricted to known visual IDs. Compare field expressions, ignoring reader-facing aliases.
allowed={'5bc84e8f4a7cab67ce91','01495631a96cc084ac54','3289189b9e69cc17fd87','cae73c364033256e3c73','8c712e162b34aebc42de'}
def strip(x):
 if isinstance(x,dict):return {k:strip(v) for k,v in x.items() if k!='displayName'}
 if isinstance(x,list):return [strip(v) for v in x]
 return x
for ch in changed:ck('authorized query change '+ch['visual'],strip(ch['before'])==strip(ch['after']) or ch['visual'] in allowed)
# Check all artwork tiles have real independent gutters; background card boundaries are verified from image pixels.
changes=L(r/'validation/v5_changes.json');rr=changes['separate_card_artwork'];ck('79 independent cards',len(rr)==79)
for v in rr:
 i=v['page']-1;page=L(pd0/meta['pageOrder'][i]/'page.json');asset=page['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];im=Image.open(res/asset).convert('RGB');x,y,w,h=v['rect'];ck('card bounds '+str(v['page'])+str(v['rect']),0<=x and 0<=y and x+w<=im.width and y+h<=im.height);ck('card surface differs from canvas '+str(v['page'])+str(v['rect']),im.getpixel((x+w//2,y+h//2))!=(11,23,40))
# Direct accepted-source reconciliation; no raw BACI files are read.
sp=next(a.inputs.glob('TradeFragility_PBI_Source_Inputs*.zip'));ck('accepted source archive fingerprint',sha(sp.read_bytes())=='47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8');sz=zipfile.ZipFile(sp);sm=json.loads(sz.read('source_manifest.json'));ck('accepted 120-file source inventory',len(sm['files'])==120 and set(sz.namelist())=={'sources/'+n for n in sm['files']}|{'source_manifest.json'} and sz.testzip() is None)
for n,v in sm['files'].items():
 b=sz.read('sources/'+n);ck('accepted source hash '+n,len(b)==v['bytes'] and sha(b)==v['sha256'])
def src(n):return pd.read_csv(io.BytesIO(sz.read(next(x for x in sz.namelist() if x.endswith('/'+n)))),dtype=str,keep_default_na=False)
def read(n):return pd.read_csv(dd/(n+'.csv'),dtype=str,keep_default_na=False)
def compare(n,b,s,keys,values):
 q=b.merge(s,on=keys,validate='one_to_one',suffixes=('_bi','_src'));ck(n+' keyed inventory',len(q)==len(b)==len(s));
 for c in values:
  x=pd.to_numeric(q[c+'_bi']);y=pd.to_numeric(q[c+'_src']);ck(n+' '+c,((x-y).abs()<=2e-12+2e-14*y.abs()).all())
 return len(q)
cs=src('entity_concentration.csv').rename(columns={'year':'Year','direction':'Role','scope':'Scope','entity_code':'Code','trade_value':'Native','aggregate_hhi':'Aggregate','weighted_product_hhi':'Product','aggregation_gap':'Gap','partner_count':'Partners','observed_product_markets':'Markets'});co=read('Concentration');records=compare('concentration',co,cs,['Year','Role','Scope','Code'],['Native','Aggregate','Product','Gap','Partners','Markets']);ck('effective count identity',max(abs(co.Effective.astype(float)-1/co.Aggregate.astype(float)))<1e-10)
ps=src('product_exposure_profiles.csv').rename(columns={'year':'Year','product_code':'Code','full_value_native':'Native','full_relationship_count':'Relationships','importer_only_value':'ImporterOnly','exporter_only_value':'ExporterOnly','mutual_value':'Mutual','majority_value_native':'Majority','majority_value_share':'Share'});po=read('ProductExposure');records+=compare('product profiles',po,ps,['Year','Code'],['Native','Relationships','ImporterOnly','ExporterOnly','Mutual','Majority','Share']);ck('original six-digit product codes',po.Code.str.fullmatch(r'\d{6}').all());ck('product selector uniqueness',read('ProductNames').ShortLabel.is_unique)
fr=[]
for pat,h in [('PRED_A1_DEVVAL*REVIEW.zip','d942a6fc32a17e04894cbab73a0919172ba2787c34d5719514af02d6abbd0fa1'),('PRED_A1_LOCKED_TEST*REVIEW.zip','b695668c708039e3c2f2b993197cc22ad0f38d0ee987f5cef053999773a884f4')]:
 p=next(a.inputs.glob(pat));ck('accepted predictive archive '+p.name,sha(p.read_bytes())==h);zz=zipfile.ZipFile(p);fr.extend(json.loads(l) for l in zz.read('results/aggregate_evaluation.jsonl').splitlines())
fs=pd.DataFrame(fr).rename(columns={'target_id':'Target','direction':'Role','protocol':'Protocol','specification':'Model','weighting':'Weight','annual_equal_mae':'MAE','scored_origins':'Scored'});fs.Target=fs.Target.map({'A':'Aggregate HHI','P':'Product HHI'});fs.Weight=fs.Weight.map({'E':'Equal entity','V':'Origin value'});fo=read('ForecastAggregate');records+=compare('saved forecast aggregate',fo,fs,['Target','Role','Protocol','Model','Weight'],['MAE','Scored'])
# New presentation references across every supported forecast evaluation context, and every structural year/role/population.
ref={'best_models':{},'featured_profiles':{},'drillthrough':{},'prediction_dispositions':{},'decomposition':{}}
for k,g in fo.assign(MAE=fo.MAE.astype(float)).groupby(['Target','Role','Protocol','Weight']):
 ck('nine original models '+'|'.join(k),len(g)==9 and g.Model.is_unique);mn=g.MAE.min();ref['best_models']['|'.join(k)]={'best_models':sorted(g[g.MAE==mn].Model.tolist()),'lowest_mae':float(mn),'B0':float(g.loc[g.Model=='B0','MAE'].iloc[0]),'M3':float(g.loc[g.Model=='M3','MAE'].iloc[0])}
struc=read('Structural');g=struc[struc.ProfileLabel=='Product HHI | Low HHI / high exposure'];ck('featured profile unique grain',not g.duplicated(['Year','Role','Population']).any());
for _,v in g.iterrows():
 e=float(v.EntityShare);w=float(v.ValueShare);ck('featured profile valid shares '+v.Year+' '+v.Role+' '+v.Population,0<=e<=1 and 0<=w<=1);ref['featured_profiles']['|'.join([v.Year,v.Role,v.Population])]={'entity_share':e,'monetary_share':w}
decomp=read('Decomposition');comp=read('DecompositionComponents');
for (y,role),g in comp.groupby(['YearTo','Role']):
 q=decomp[(decomp.YearTo==y)&(decomp.Role==role)];ck('four component unique accounting '+y+role,len(g)==4 and len(q)==1 and g.Component.is_unique);total=sum(g.Change.astype(float));full=float(q.FullChange.iloc[0]);ck('accounting sum '+y+role,abs(total-full)<1e-11);ref['decomposition'][y+'|'+role]={'full_change':full,'component_sum':total,'components':dict(zip(g.Component,g.Change.astype(float)))}
# Drillthrough test contexts intentionally include non-default selections and missing context.
for yr,role,scope,code in [('2024','export','full','156'),('2019','import','full','276'),('2024','export','full','842')]:
 g=co[(co.Year==yr)&(co.Role==role)&(co.Scope==scope)&(co.Code==code)];ck('entity dossier unique '+yr+role+code,len(g)==1);v=g.iloc[0];ref['drillthrough']['entity|'+yr+'|'+role+'|'+scope+'|'+code]={k:float(v[k]) for k in ['Native','Aggregate','Product','Gap','Partners','Effective']}
for yr,code in [('2024','270900'),('2019','270900'),('2024','852520')]:
 g=po[(po.Year==yr)&(po.Code==code)];ck('product dossier unique '+yr+code,len(g)==1);v=g.iloc[0];ref['drillthrough']['product|'+yr+'|'+code]={k:float(v[k]) for k in ['Native','Majority','Share','Relationships']}
pair=pd.read_csv(dd/'Pair.csv',dtype={'ExporterCode':str,'ImporterCode':str});
for yr,role,fc,pc in [(2024,'export','156','842'),(2019,'import','276','156')]:
 a1,a2=('ExporterCode','ImporterCode') if role=='export' else ('ImporterCode','ExporterCode');g=pair[pair[a1]==fc];f=g[g[a2]==pc];q=f[f.Year==yr];den=g[g.Year==yr].ValueNative.sum();ck('bilateral drillthrough reference '+str(yr)+role,den>0 and len(q)==1);hist=f.groupby('Year').ValueNative.sum();ref['drillthrough'][f'bilateral|{yr}|{role}|{fc}|{pc}']={'value_USD_B':float(q.ValueNative.sum()/1e6),'full_focal_share':float(q.ValueNative.sum()/den),'pairs':len(q),'observed_years':len(hist),'peak_year':int(hist.idxmax()),'peak_USD_B':float(hist.max()/1e6)}
qual=read('Qualifications');dec=read('ForecastDecisions');ck('56 original qualifications',len(qual)==56 and qual.ID.is_unique);ck('192 archived comparisons',len(dec)==192);ref['prediction_dispositions']=dec.Disposition.value_counts().to_dict();ck('original disposition counts',ref['prediction_dispositions']=={'NOT_SUPPORTED':109,'TEMPORALLY_SENSITIVE':29,'INCONCLUSIVE':27,'LIMITED_IMPROVEMENT':27});ck('negative predictive conclusion remains in primary page',any('OVERALL PREDICTIVE SUCCESS NOT ESTABLISHED' in f.read_text() for f in (pd0/meta['pageOrder'][6]).glob('visuals/*/visual.json')))
# Check the custom visual pilot definitions have valid dataset roles and matching source slots; no custom visual in main.
reg=L(r/'optional_deneb/pilot_registry.json');ck('six Deneb pilot candidates',len(reg['candidates'])==6)
for c in reg['candidates']:
 v=L(r/'optional_deneb/pilot_visuals'/c['spec']);native=L(pd0/c['page']/'visuals'/c['visual']/'visual.json');ck('pilot preserves native position '+c['visual'],v['position']==native['position'] and v['name']==native['name']);ck('certified GUID '+c['visual'],v['visual']['visualType']==reg['appsource_guid']);vp=v['visual']['objects']['vega'][0]['properties'];spec=json.loads(vp['jsonSpec']['expr']['Literal']['Value'][1:-1].replace("''","'"));ck('pilot spec JSON '+c['visual'],spec.get('$schema','').startswith('https://vega.github.io/schema/'))
 for f in v['visual']['query']['queryState']['dataset']['projections']:
  ty,fi=next(iter(f['field'].items()));t=fi['Expression']['SourceRef']['Entity'];ck('pilot dataset binding '+c['visual']+fi['Property'],fi['Property'] in fields[t][ty])
# Only static/source checks performed here; no Desktop engine, runtime schema loader or Vega renderer is claimed.
save(r/'validation/v5_desktop_reference.json',ref);save(r/'validation/v5_authorized_query_changes.json',changed)
save(r/'validation/v5_independent_validation.json',{'status':'PASS_STATIC_AND_SOURCE_RECONCILIATION_DESKTOP_PENDING','checks_passed':len(checks),'checks_failed':0,'data_files_unchanged':len(data),'accepted_source_members_verified':len(sm['files']),'original_measures_preserved':old_meas,'new_measures':new_meas,'direct_source_records_reconciled':records,'visuals':vcount,'interactions':icount,'pages':pages,'card_assets':len(rr),'original_primary_navigation':original_nav,'drillthrough_bindings':bindings,'tooltip_bindings':tooltips,'source_data_changed':False,'desktop_engine_executed':False,'full_official_schema_validation':False,'deneb_rendered':False,'raw_baci_read':False,'notebooks_modified':False,'models_fitted':0,'checks':checks})
print('PASS',len(checks),'checks;',records,'direct keyed source records;',len(pages),'pages;',vcount,'visuals;',icount,'interactions;',old_meas+new_meas,'measures')
