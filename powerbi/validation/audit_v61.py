from pathlib import Path
import argparse,hashlib,json,re,csv,math,collections
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);a=p.parse_args();b=a.base;r=a.candidate
L=lambda p:json.loads(p.read_text(encoding='utf-8-sig')); H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); checks=[]
def ck(name,test):
 checks.append({'check':name,'pass':bool(test)})
 if not test: print('FAIL:',name)
def rows(n):
 with (r/'dashboard_data'/f'{n}.csv').open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
old=L(b/'package_manifest.json'); reg=L(r/'validation/v61_change_register.json');
for k,v in old['files'].items():ck('Source manifest '+k,(b/k).is_file() and H(b/k)==v['sha256'] and (b/k).stat().st_size==v['bytes'])
for f in (b/'dashboard_data').glob('*'):ck('Frozen CSV '+f.name,H(r/'dashboard_data'/f.name)==H(f))
for f in (b/'TradeFragility.SemanticModel').rglob('*'):
 if not f.is_file():continue
 target=r/f.relative_to(b)
 if f.name=='expressions.tmdl':
  norm=lambda p:re.sub(r'(?m)^expression DataRoot = "[^"]*"','expression DataRoot = "ROOT"',p.read_text());ck('Only DataRoot changed',norm(f)==norm(target));ck('DataRoot matches candidate folder',r.name+'\\dashboard_data' in target.read_text())
 else:ck('Model preserved '+str(f.relative_to(b)),H(f)==H(target))
report=Path('TradeFragility.Report/definition'); P=report/'pages';ids=L(b/P/'pages.json')['pageOrder'];ck('Page order preserved',H(b/P/'pages.json')==H(r/P/'pages.json') and len(ids)==18);ck('Report registration unchanged',H(b/report/'report.json')==H(r/report/'report.json'))
fields={}
for f in (r/'TradeFragility.SemanticModel/definition/tables').glob('*.tmdl'):
 s=f.read_text();fields[f.stem]={k:{m[0] or m[1] for m in re.findall(r"(?m)^\t"+tag+r" (?:'([^']+)'|([^\s=]+))",s)} for k,tag in [('Column','column'),('Measure','measure')]}
guid=L(r/'optional_deneb/pilot_registry.json')['appsource_guid'];custom=[];changed=[]
for i,id in enumerate(ids):
 bp=b/P/id;rp=r/P/id;bpj=L(bp/'page.json');rpj=L(rp/'page.json');bv={f.parent.name:L(f) for f in (bp/'visuals').glob('*/visual.json')};rv={f.parent.name:L(f) for f in (rp/'visuals').glob('*/visual.json')};ck('Same visual IDs '+str(i+1),set(bv)==set(rv));
 if i>=8:ck('Secondary page byte-identical '+str(i+1),all(H(f)==H(r/f.relative_to(b)) for f in bp.rglob('*') if f.is_file()))
 if i<8:
  path=Path('TradeFragility.Report/StaticResources/RegisteredResources')/f'Canvas_{i+1:02}.png';ck('Artwork preserved '+str(i+1),H(b/path)==H(r/path));
  with Image.open(r/path) as im:ck('Canvas dimensions '+str(i+1),im.size==(rpj['width'],rpj['height']))
  oldints={(z['source'],z['target']):z['type'] for z in bpj['visualInteractions']};newints={(z['source'],z['target']):z['type'] for z in rpj['visualInteractions']};ck('Interaction endpoints and uniqueness '+str(i+1),len(newints)==len(rpj['visualInteractions']) and set(newints)==set(oldints));
  for pair,val in oldints.items():ck('Preserved interaction '+str(i+1)+':'+':'.join(pair),newints[pair]==('NoFilter' if i==2 and pair[0].startswith('407b66cd') and pair[1].startswith('22f177cf') else val))
  ck('Page properties unchanged '+str(i+1),{k:v for k,v in bpj.items() if k!='visualInteractions'}=={k:v for k,v in rpj.items() if k!='visualInteractions'})
 for vid,v in rv.items():
  ck('Geometry unchanged '+vid,v['position']==bv[vid]['position']);
  if v!=bv[vid]:changed.append(vid)
  q=v['visual'];
  if q['visualType']!=guid:continue
  custom.append(vid);ps=q['query']['queryState']['dataset']['projections'];aliases={z['nativeQueryRef'] for z in ps};ck('Alias uniqueness '+vid,len(aliases)==len(ps));
  for x in ps:
   k,f=next(iter(x['field'].items()));tb=f['Expression']['SourceRef']['Entity'];n=f['Property'];ck('Bound model field '+vid+' '+tb+'.'+n,tb in fields and n in fields[tb][k])
  cfg=q['objects']['vega'][0]['properties'];s=json.loads(cfg['jsonSpec']['expr']['Literal']['Value'][1:-1].replace("''","'"));ck('Embedded spec equality '+vid,s==L(r/'v6_specs'/f'{i+1:02}_{vid}.json'));ck('Read-only visual with context menu '+vid,cfg['enableSelection']['expr']['Literal']['Value']=='false' and cfg['enableContextMenu']['expr']['Literal']['Value']=='true')
  refs=set();derived=set();datum=set()
  def walk(o):
   if isinstance(o,dict):
    for k,w in o.items():
     if k=='as':derived.update(w if isinstance(w,list) else [w])
     if k=='values' and isinstance(w,list):
      for x in w:
       if isinstance(x,dict):derived.update(x)
     if k=='field' and isinstance(w,str):refs.add(w)
     if k=='fold' and isinstance(w,list):refs.update(w)
     if k in ('calculate','filter','expr','signal','test') and isinstance(w,str):datum.update(re.findall(r'datum\.([A-Za-z_][A-Za-z_0-9]*)',w));datum.update(re.findall(r'datum\["([^"]+)"\]',w))
     walk(w)
   elif isinstance(o,list):
    for x in o:walk(x)
  walk(s);ck('Spec field references resolve '+vid,not ((refs|datum)-aliases-derived))
ck('18 custom visual definitions',len(custom)==18)
# Restore actual pilot configuration and native history exactly except geometry and native title formatting.
sc='22f177cf70f2ab5ce386';v=L(r/P/ids[2]/'visuals'/sc/'visual.json');pilot=L(r/'optional_deneb/pilot_visuals'/f'{sc}.json');ck('Exact pilot visual configuration',v['visual']==pilot['visual']);hist='785422a5d2e27fdee706';v=L(r/P/ids[2]/'visuals'/hist/'visual.json');native=L(r/'v6_native_fallback'/ids[2]/hist/'visual.json');ck('History native query and type restored',v['visual']['visualType']=='lineChart' and v['visual']['query']==native['visual']['query'])
# Independently compute actual archived reference values.
c=rows('Concentration');pop=[x for x in c if x['Year']=='2024' and x['Role']=='export' and x['Scope']=='full'];ref=next(x for x in pop if x['Code']=='156');ck('Default China concentration reference',round(float(ref['Aggregate']),3)==.039 and round(float(ref['Product']),3)==.102 and round(float(ref['Gap']),3)==.063 and int(ref['Partners'])==208 and round(float(ref['Effective']),1)==25.7)
bins=collections.Counter(min(9,max(0,math.floor(float(x['Gap'])*10))) for x in pop);ck('Histogram population 226 distinct labels',len({x['Label'] for x in pop})==sum(bins.values())==226);ck('Histogram values all within unit interval tolerance',all(-1e-9<=float(x['Gap'])<=1+1e-9 for x in pop));ck('Histogram counts exact',dict(sorted(bins.items()))=={0:21,1:57,2:52,3:31,4:27,5:24,6:7,7:3,8:4});
g=rows('Geo');tops={role:[x for x in g if x['Year']=='2024' and x['Role']==role and int(x['Rank'])<=5] for role in ['exporter','importer']};ck('Both top-five ranking populations',all(sorted(int(x['Rank']) for x in v)==[1,2,3,4,5] for v in tops.values()));
cohort={x['Code'] for x in g if x['Year']=='2024' and x['Role']=='exporter' and int(x['Rank'])<=10};ck('Fixed rank cohort 300 rows',len(cohort)==10 and sum(x['Code'] in cohort and x['Role']=='exporter' for x in g)==300)
m=rows('ExposureMix');support=[x for x in m if int(x['Year'])>=2020];ck('Heatmap support has 25 product and 20 aggregate cells',sum(x['Grain']=='product' for x in support)==25 and sum(x['Grain']=='aggregate' for x in support)==20);ck('Heatmap shares preserve zeros and full bounds',all(0<=float(x['Share'])<=1 for x in support) and any(float(x['Share'])==0 for x in support));
d=rows('Decomposition');lookup={(x['YearFrom'],x['YearTo'],x['Role']):float(x['FullChange']) for x in d};groups=collections.defaultdict(list)
for x in rows('DecompositionComponents'):groups[(x['YearFrom'],x['YearTo'],x['Role'])].append(float(x['Change']))
ck('All 58 accounting transitions reconcile',len(groups)==58 and all(len(v)==4 and abs(sum(v)-lookup[k])<1e-9 for k,v in groups.items()));net=lookup['2023','2024','export'];ck('2024 export net +0.00144',round(net,5)==.00144)
f=rows('ForecastSensitivity');s=collections.defaultdict(dict)
for x in f:
 if x['Target']=='Product HHI' and x['Role']=='export' and x['Protocol']=='test_fixed' and x['Weight']=='Equal entity' and x['Model'] in ('M2','M3') and x['Sensitivity'] in ('R01','R02','R03','R04','R05'):s[x['Scenario']][x['Model']]=float(x['MAE'])
skill={k:1-v['M3']/v['M2'] for k,v in s.items()};ck('Default robustness five signed percentages',len(skill)==5 and len({f'{v:+.2%}' for v in skill.values()})>=4 and all(0<v<.01 for v in skill.values()));
fa=rows('ForecastAggregate');models=[x for x in fa if x['Target']=='Product HHI' and x['Role']=='export' and x['Protocol']=='test_fixed' and x['Weight']=='Equal entity'];ck('Nine models B4 minimum',len(models)==9 and min(models,key=lambda x:float(x['MAE']))['Model']=='B4');
q=rows('Qualifications');fd=rows('ForecastDecisions');cl=rows('ClaimControls');ed=rows('ExposureDecisions');ck('Original qualification count',len(q)==56);ck('Original 192 predictive decisions',len(fd)==192 and collections.Counter(x['Disposition'] for x in fd)=={'NOT_SUPPORTED':109,'TEMPORALLY_SENSITIVE':29,'LIMITED_IMPROVEMENT':27,'INCONCLUSIVE':27});ck('Original 130 claim controls',len(cl)==130);ck('Six N03 question decisions unchanged',len(ed)==6 and len({x['Question'] for x in ed})==6)
fail=sum(not x['pass'] for x in checks);summary={'status':'STATIC_VALIDATION_PASS_DESKTOP_PENDING' if not fail else 'STATIC_VALIDATION_FAIL','checks_passed':len(checks)-fail,'checks_failed':fail,'source_manifest_files':len(old['files']),'custom_visuals':len(custom),'modified_visual_definitions':len(changed),'csvs_preserved':len(list((r/'dashboard_data').glob('*.csv'))),'pages_preserved':len(ids),'reference_histogram_counts':[bins[i] for i in range(10)],'reference_robustness':{k:f'{v:+.2%}' for k,v in skill.items()},'net_2024_export':net,'max_full_shared_difference':max(abs(float(x['FullChange'])-float(x['SharedChange'])) for x in d),'top5':{k:[(x['Label'],float(x['Share'])) for x in v] for k,v in tops.items()},'limitations':['No Desktop runtime or Vega compiler available; visual output, cross-filter and drillthrough untested.','Static checks are not a substitute for local DAX evaluation.'],'checks':checks};(r/'validation/v61_static_validation.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='checks'},indent=2));assert not fail
