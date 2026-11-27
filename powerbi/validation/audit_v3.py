"""Independent V3 verification against pinned V2 archive and its already accepted source-derived data.
No Power BI engine, no raw BACI data, no empirical refitting. Desktop checks remain pending.
"""
from pathlib import Path
import argparse,json,zipfile,hashlib,re,itertools,math,collections,copy
import pandas as pd
from PIL import Image
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--project',type=Path,required=True);a=ap.parse_args();r=a.project;md=r/'TradeFragility.SemanticModel/definition';dd=r/'dashboard_data';checks=[]
def ck(n,x):
 checks.append({'check':n,'pass':bool(x)});assert x,n
sha=lambda b:hashlib.sha256(b).hexdigest()
ck('pinned V2 archive SHA-256',sha(a.base.read_bytes())=='e57638876ea18426095564ed7dbea015610834456a94c5df7d34ac8812d2c06c')
z=zipfile.ZipFile(a.base);prefix=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(prefix+'package_manifest.json'));ck('V2 exact membership',set(z.namelist())=={prefix+n for n in m['files']}|{prefix+'package_manifest.json'});ck('V2 ZIP CRC',z.testzip() is None)
for n,h in m['files'].items():
 b=z.read(prefix+n);ck('V2 registered '+n,len(b)==h['bytes'] and sha(b)==h['sha256'])
# Data and semantic preservation, exact line comparison of old measures and original relationship metadata.
origdata=[n for n in m['files'] if n.startswith('dashboard_data/')];ck('33 source-derived CSV files',len(origdata)==33);ck('exact CSV inventory',{x.name for x in dd.glob('*.csv')}=={Path(n).name for n in origdata})
for n in origdata:ck('unchanged '+n,(r/n).read_bytes()==z.read(prefix+n))
old_measures=0;new_measures=0;tablefiles=list((md/'tables').glob('*.tmdl'));fields={};measures=[]
for p in tablefiles:
 n=p.relative_to(r).as_posix();old=z.read(prefix+n).decode();new=p.read_text();os=[l for l in old.splitlines() if l.startswith('\tmeasure ')];ns=[l for l in new.splitlines() if l.startswith('\tmeasure ')];old_measures+=len(os);new_measures+=len(ns)-len(os);ck('original expressions '+p.stem,all(l in ns for l in os));ck('original column declarations '+p.stem,all(l in new.splitlines() for l in old.splitlines() if l.startswith('\tcolumn ')));fields[p.stem]=set(re.findall(r'^\tcolumn (\w+)',new,re.M))|set(re.findall(r"^\tmeasure '([^']+)'",new,re.M));measures+=re.findall(r"^\tmeasure '([^']+)'",new,re.M)
 if p.stem not in ('ExposureMix','Qualifications'):ck('original partition exact '+p.stem,old.split('\n\tpartition ',1)[1]==new.split('\n\tpartition ',1)[1])
ck('122 original DAX expressions',old_measures==122);ck('new measure inventory',new_measures==14);ck('unique model-wide measure names',len(measures)==len(set(measures)));ck('same tables',len(tablefiles)==33)
for n in ['TradeFragility.SemanticModel/definition/relationships.tmdl','TradeFragility.SemanticModel/definition/model.tmdl','TradeFragility.pbip','TradeFragility.Report/definition/report.json']:
 ck('preserved '+n,(r/n).read_bytes()==z.read(prefix+n))
ck('DataRoot isolated V3',r.name in (md/'expressions.tmdl').read_text() and 'Complete_V2_Refined' not in (md/'expressions.tmdl').read_text())
# Report geometry, binding, navigation, interactions and protected Page 01 analytical content.
pfiles=sorted(r.glob('TradeFragility.Report/definition/pages/*/page.json'),key=lambda p:json.loads(p.read_text())['displayName']);ck('eight pages',len(pfiles)==8);vcount=0;navcount=0;contexts=[]
for i,p in enumerate(pfiles):
 d=json.loads(p.read_text());oldp=json.loads(z.read(prefix+p.relative_to(r).as_posix()));vs={f.parent.name:json.loads(f.read_text()) for f in p.parent.glob('visuals/*/visual.json')};vcount+=len(vs);ids=set(vs)
 oldvs={Path(n).parent.name:json.loads(z.read(n)) for n in z.namelist() if n.startswith(prefix+p.parent.relative_to(r).as_posix()+'/visuals/') and n.endswith('/visual.json')}
 nav=[v for v in vs.values() if v['visual']['visualType']=='actionButton' and v['position']['x']<200];ck('8 navigation actions '+d['displayName'],len(nav)==8);navcount+=len(nav)
 for v in nav:
  old=oldvs[v['name']];ck('navigation link unchanged '+v['name'],old['visual']['visualContainerObjects']['visualLink']==v['visual']['visualContainerObjects']['visualLink']);ck('navigation original ID '+v['name'],v['name'] in oldvs)
 for n,v in vs.items():
  typ=v['visual']['visualType'];xy=v['position'];ck('in bounds '+n,min(xy['x'],xy['y'])>=0 and xy['x']+xy['width']<=d['width'] and xy['y']+xy['height']<=d['height']);
  if typ=='slicer' or (typ=='actionButton' and xy['x']>=200):ck('slicer or reset unchanged '+n,v==oldvs[n])
  if i==0 and xy['x']>=200:ck('P01 R3 analytical visual exact '+n,v==oldvs[n])
  for b in v['visual'].get('query',{}).get('queryState',{}).values():
   for pr in b['projections']:
    f=next(iter(pr['field'].values()));t=f['Expression']['SourceRef']['Entity'];ck('field binding '+t+'.'+f['Property'],f['Property'] in fields[t])
  if xy['x']<200 and typ=='textbox':ck('obsolete sidebar removed '+n,False)
 for x,y in itertools.combinations(vs.values(),2):
  a0,b0=x['position'],y['position'];ck('no overlap '+x['name']+' '+y['name'],min(a0['x']+a0['width'],b0['x']+b0['width'])<=max(a0['x'],b0['x']) or min(a0['y']+a0['height'],b0['y']+b0['height'])<=max(a0['y'],b0['y']))
 ints=d['visualInteractions'];ck('interaction enum & references '+d['displayName'],all(x['source'] in ids and x['target'] in ids and x['type'] in {'DataFilter','NoFilter','Default','HighlightFilter'} for x in ints));ck('unique pairs '+d['displayName'],len({(x['source'],x['target']) for x in ints})==len(ints));ck('prior retained interactions '+d['displayName'],all(x in ints for x in oldp['visualInteractions'] if x['source'] in ids and x['target'] in ids));
 if i==0:ck('P01 all original interactions exact',ints==oldp['visualInteractions'])
 if i==1:ck('partner click history preserved',{'source':'f3a6f6b5ff0d570a589e','target':'4d3bbb25cdb99c7aa979','type':'DataFilter'} in ints)
 if i==7:ck('index reader interaction preserved',{'source':'1fdd2c5be44b0f0fc560','target':'b41801878ce988572b02','type':'DataFilter'} in ints)
 im=Image.open(r/'TradeFragility.Report/StaticResources/RegisteredResources'/f'Canvas_{i+1:02}.png');ck('registered asset dimensions '+d['displayName'],im.size==(d['width'],d['height']));ck('new sidebar asset '+d['displayName'],sha((r/'TradeFragility.Report/StaticResources/RegisteredResources'/f'Canvas_{i+1:02}.png').read_bytes())!=m['files'][f'TradeFragility.Report/StaticResources/RegisteredResources/Canvas_{i+1:02}.png']['sha256']);contexts.append({'page':d['displayName'],'height':d['height'],'visuals':len(vs),'interaction_count':len(ints)})
for p in r.rglob('*.json'):json.loads(p.read_text())
ck('all 64 native navigation actions retained',navcount==64)
# Independent calculations from preserved full-precision data, not screenshots or expected rounded numbers.
ref={};ex=pd.read_csv(dd/'ExposureMix.csv');ref['exposure']={};major={'Importer only','Exporter only','Mutual majority'}
for (yr,gr),g in ex.groupby(['Year','Grain']):
 labels=[]
 for c in g.Category:
  labels.append(('Neither — all directed pairs' if gr=='aggregate' else 'Neither — selected leaders') if c=='Neither (observed subset)' else 'Outside selected leaders' if c=='Unobserved in selected leaders' else c)
 ck(f'coverage labels unique {yr}/{gr}',len(set(labels))==len(g));ck(f'complete share accounting {yr}/{gr}',abs(g.Share.sum()-1)<1e-10);ck(f'remainder only product {yr}/{gr}',('Outside selected leaders' in labels)==(gr=='product'));ck(f'majority vs complement disjoint {yr}/{gr}',len(g[g.Category.isin(major)])==3);ref['exposure'][f'{yr}|{gr}']={label:float(val) for label,val in zip(labels,g.Share)}
# Directed pair and focal portfolio denominators, explicit independent reciprocal comparison.
pair=pd.read_csv(dd/'Pair.csv',dtype={'ExporterCode':str,'ImporterCode':str});g=pair[pair.Year==2024];ref['china_usa_2024']={}
for direction,focal,partner in [('Export','ExporterCode','ImporterCode'),('Import','ImporterCode','ExporterCode')]:
 p=g[g[focal]=='156'];s=p[p[partner]=='842'];ck('unique directed relationship '+direction,len(s)==1);v=float(s.ValueNative.iloc[0]);den=float(p.ValueNative.sum());ref['china_usa_2024'][direction]={'value_usd_b':v/1e6,'complete_focal_value_usd_b':den/1e6,'share':v/den,'partner_count':len(p)}
ck('export expected display',round(ref['china_usa_2024']['Export']['value_usd_b'],2)==448.76 and round(ref['china_usa_2024']['Export']['share']*100,2)==12.50);ck('import expected display',round(ref['china_usa_2024']['Import']['value_usd_b'],2)==155.07 and round(ref['china_usa_2024']['Import']['share']*100,2)==7.18)
# All 58 saved decompositions and 180 profile contexts; no reclassification.
dec=pd.read_csv(dd/'Decomposition.csv');ck('all 58 signed components reconcile',len(dec)==58 and (dec[['Within','Reweight','EarlierBridge','LaterBridge']].sum(axis=1)-dec.FullChange).abs().max()<1e-12);st=pd.read_csv(dd/'Structural.csv');s=st[(st.Measure=='Product HHI')&(st.Profile=='Low HHI / high exposure')];ck('archived product profile unique grain',not s.duplicated(['Year','Role','Population']).any());ref['structural']={f'{int(x.Year)}|{x.Role}|{x.Population}':{'entity_share':float(x.EntityShare),'value_share':float(x.ValueShare)} for x in s.itertuples()};ref['net_hhi_change']={f'{int(x.YearTo)}|{x.Role}':float(x.FullChange) for x in dec.itertuples()};ck('2024 profile references',round(ref['structural']['2024|export|full']['entity_share']*100,1)==11.1 and round(ref['structural']['2024|export|full']['value_share']*100,1)==60.4)
# Archive results: no change to original decisions. Validate sign and matched support for all five test sensitivities.
fs=pd.read_csv(dd/'ForecastSensitivity.csv');s=fs.query('Target=="Product HHI" and Role=="import" and Protocol=="test_fixed" and Weight=="Origin value" and Sensitivity in ["R01","R02","R03","R04","R05"] and Model in ["M2","M3"]');p=s.pivot(index='Sensitivity',columns='Model',values='MAE');ck('five paired saved sensitivity cases',len(p)==5 and p.notna().all().all());ref['import_origin_value_sensitivity']=(1-p.M3/p.M2).to_dict();ck('R01 reversal retained',ref['import_origin_value_sensitivity']['R01']<0 and round(ref['import_origin_value_sensitivity']['R01']*100,2)==-1.50);q=pd.read_csv(dd/'Qualifications.csv');ck('all 56 qualification IDs',len(q)==56 and q.ID.is_unique and q.Restriction.notna().all());ref['qualification_reader_example']=q[q.ID=='inherited_historical-14'].iloc[0].to_dict();ref['max_qualification_chars']=int(q.Restriction.str.len().max());fc=pd.read_csv(dd/'ForecastDecisions.csv');ck('192 original decision rows',len(fc)==192);ref['archived_decision_counts']=fc.Disposition.value_counts().to_dict();ck('archived counts retained',ref['archived_decision_counts']=={'NOT_SUPPORTED':109,'TEMPORALLY_SENSITIVE':29,'INCONCLUSIVE':27,'LIMITED_IMPROVEMENT':27})
# All original V2 validation files remain exact; this is a new, distinct audit, not a Desktop test.
for n in m['files']:
 if n.startswith('validation/') and n.endswith(('.json','.dax')):ck('inherited evidence unchanged '+n,(r/n).read_bytes()==z.read(prefix+n))
report={'status':'V3_STATIC_AND_INDEPENDENT_PRESERVATION_PASS_DESKTOP_PENDING','passed':len(checks),'failed':0,'checks':checks,'source_data_files_preserved':len(origdata),'original_dax_measures_preserved':old_measures,'new_dax_measures':new_measures,'total_dax_measures':len(measures),'visuals':vcount,'navigation_actions_preserved':navcount,'pages':contexts,'source_basis':'Pinned V2 archive with previously reconciled accepted evidence; independent current calculations from unchanged data','desktop_DAX_engine':'NOT RUN','desktop_rendering':'NOT RUN','source_research_modified':False}
(r/'validation/v3_independent_validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');(r/'validation/v3_desktop_reference.json').write_text(json.dumps(ref,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');print(report['status'],len(checks),len(origdata),old_measures,new_measures,vcount,navcount)
