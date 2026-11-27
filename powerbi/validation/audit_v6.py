from pathlib import Path
import argparse,hashlib,json,re,collections,itertools,csv,math
from PIL import Image
P=argparse.ArgumentParser();P.add_argument('--base',type=Path,required=True);P.add_argument('--candidate',type=Path,required=True);a=P.parse_args();base=a.base;root=a.candidate
L=lambda p:json.loads(p.read_text(encoding='utf-8-sig')); H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
checks=[]
def check(name,ok): checks.append({'check':name,'pass':bool(ok)});assert ok,name
bman=L(base/'package_manifest.json');reg=L(root/'validation/v6_change_register.json');report=Path('TradeFragility.Report/definition');pagepath=report/'pages';model=Path('TradeFragility.SemanticModel/definition');bids=L(base/pagepath/'pages.json');ids=bids['pageOrder'];check('V5 input manifest',all(H(base/n)==v['sha256'] and (base/n).stat().st_size==v['bytes'] for n,v in bman['files'].items()));check('Page order, active page, and navigation identity unchanged',L(root/pagepath/'pages.json')==bids and len(ids)==18)
# Every curated CSV exact byte equality, every non-presentation model file unchanged.
for f in (base/'dashboard_data').glob('*'):check('CSV byte identity: '+f.name,H(root/'dashboard_data'/f.name)==H(f))
for f in (base/'TradeFragility.SemanticModel').rglob('*'):
 if not f.is_file():continue
 rel=f.relative_to(base); t=root/rel
 if f.name=='expressions.tmdl':check('Only DataRoot parameter changed',re.sub(r'(?m)^expression DataRoot = "[^"]*"','expression DataRoot = "ROOT"',t.read_text())==re.sub(r'(?m)^expression DataRoot = "[^"]*"','expression DataRoot = "ROOT"',f.read_text()));continue
 if f.name in ('Geo.tmdl','Concentration.tmdl'):
  s=t.read_text();orig=f.read_text();s=re.sub(r"\n\t/// V6 presentation only;[^\n]*\n\tmeasure 'V6 [^']+' = [^\n]*\n\t\tdisplayFolder: V6 Presentation\n\t\tformatString: [^\n]*\n\t\tlineageTag: [^\n]*\n",'',s);check('Existing DAX/TMDL byte-equivalent after removing helper: '+f.name,s==orig);continue
 check('Model identity: '+str(rel),H(t)==H(f))
R=L(base/report/'report.json');T=L(root/report/'report.json');guid='deneb7E15AEF80B9E4D4F8E12924291ECE89A'; check('Only Deneb registration added to report.json',T.pop('publicCustomVisuals')==list(dict.fromkeys(R.pop('publicCustomVisuals',[])+[guid])) and T==R)
# Field schema registry parsed from model, no field invented.
fields={}
for f in (root/model/'tables').glob('*.tmdl'):
 s=f.read_text();cols={m[0] or m[1] for m in re.findall(r"(?m)^\tcolumn (?:'([^']+)'|([^\s=]+))",s)};ms={m[0] or m[1] for m in re.findall(r"(?m)^\tmeasure (?:'([^']+)'|([^\s=]+))",s)};fields[f.stem]={'Column':cols,'Measure':ms}
changes={c['id']:c for c in reg['charts']};found=[];newset=set(reg['new_visuals']);geometry=[]
for i,id in enumerate(ids):
 bp=base/pagepath/id;rp=root/pagepath/id;b=L(bp/'page.json');p=L(rp/'page.json');bv={f.parent.name:L(f) for f in (bp/'visuals').glob('*/visual.json')};rv={f.parent.name:L(f) for f in (rp/'visuals').glob('*/visual.json')}
 check('No removed visual: '+str(i+1),set(bv)<=set(rv)); check('Only registered companion visuals added: '+str(i+1),set(rv)-set(bv)==newset.intersection(rv))
 if i>=8:
  check('Secondary page byte identity: '+p['displayName'],all(H(root/f.relative_to(base))==H(f) for f in bp.rglob('*') if f.is_file()))
 else:
  with Image.open(root/'TradeFragility.Report/StaticResources/RegisteredResources'/f'Canvas_{i+1:02}.png') as im:check('Page artwork matches canvas dimensions '+str(i+1),im.size==(p['width'],p['height']))
  # Every original interaction preserved except disconnected focal -> scatter, explicitly intentional.
  orig={(z['source'],z['target']):z['type'] for z in b.get('visualInteractions',[])};now={(z['source'],z['target']):z['type'] for z in p.get('visualInteractions',[])}
  check('Interaction pairs unique '+str(i+1),len(now)==len(p.get('visualInteractions',[])))
  for pair,val in orig.items():
   expected='DataFilter' if i==2 and pair[0].startswith('407b66cd') and pair[1].startswith('22f177cf') else val
   check('Preserved interaction '+str(i+1)+':'+':'.join(pair),now.get(pair)==expected)
  for pair,val in now.items():
   check('Valid interaction endpoints '+str(i+1)+':'+':'.join(pair),all(x in rv for x in pair))
   if pair[0] in newset:check('Read-only companion '+pair[0]+':'+pair[1],val=='NoFilter')
  # preserve all non-geometry page objects, including page bindings and filters.
  for key,val in b.items():
   if key not in ('height','visualInteractions'):check('Page property preserved '+str(i+1)+':'+key,p[key]==val)
 for vid,v in rv.items():
  z=v['position'];check('Within canvas '+p['displayName']+':'+vid, z['x']>=0 and z['y']>=0 and z['x']+z['width']<=p['width'] and z['y']+z['height']<=p['height'])
  q=v['visual'];
  if vid in bv and vid not in changes:
   check('Unchanged native visual semantics '+vid,{k:x for k,x in v.items() if k!='position'}=={k:x for k,x in bv[vid].items() if k!='position'})
  if vid in changes:
   c=changes[vid];found.append(vid);check('Registered Deneb type '+vid,q['visualType']==guid)
   ps=q['query']['queryState']['dataset']['projections'];aliases={x['nativeQueryRef'] for x in ps};check('Unique aliases '+vid,len(aliases)==len(ps));check('Exact recorded query bindings '+vid,[x['queryRef'] for x in ps]==c['fields'])
   if c['kind']=='replacement':
    orig=[x['field'] for role in bv[vid]['visual']['query']['queryState'].values() for x in role.get('projections',[])];check('All native source bindings retained '+vid,all(x in [y['field'] for y in ps] for x in orig))
   for x in ps:
    k,f=next(iter(x['field'].items()));tb=f['Expression']['SourceRef']['Entity'];name=f['Property'];check('Model field exists '+vid+':'+tb+'.'+name,tb in fields and name in fields[tb][k])
   cfg=q['objects']['vega'][0]['properties'];spec=json.loads(cfg['jsonSpec']['expr']['Literal']['Value'][1:-1].replace("''","'"));check('Embedded spec identical to source '+vid,spec==L(root/'v6_specs'/f'{i+1:02}_{vid}.json'));check('Custom visual uses context menu with no selection '+vid,cfg['enableSelection']['expr']['Literal']['Value']=='false' and cfg['enableContextMenu']['expr']['Literal']['Value']=='true')
   # Collect all calculated fields and explicit inline values, then check every encoding field/transform reference.
   derived=set(); refs=set(); datums=set()
   def walk(o):
    if isinstance(o,dict):
     for k,w in o.items():
      if k=='as':derived.update(w if isinstance(w,list) else [w])
      if k=='values' and isinstance(w,list):
       for x in w:
        if isinstance(x,dict):derived.update(x)
      if k=='field' and isinstance(w,str):refs.add(w)
      if k=='fold' and isinstance(w,list):refs.update(w)
      if k in ('calculate','filter','expr','signal','test') and isinstance(w,str):
       datums.update(re.findall(r'datum\.([A-Za-z_][A-Za-z_0-9]*)',w));datums.update(re.findall(r'datum\["([^"]+)"\]',w))
      walk(w)
    elif isinstance(o,list):
     for x in o:walk(x)
   walk(spec);check('Spec field references resolve '+vid,not ((refs|datums)-aliases-derived));
 # check changed visual geometry vs all objects, only new or moved objects (native V5 existing intentional overlays ignored).
 for x,y in itertools.combinations(rv.values(),2):
  if x['name'] in bv and y['name'] in bv and x['position']==bv[x['name']]['position'] and y['position']==bv[y['name']]['position']:continue
  a,b=x['position'],y['position'];over=max(0,min(a['x']+a['width'],b['x']+b['width'])-max(a['x'],b['x']))*max(0,min(a['y']+a['height'],b['y']+b['height'])-max(a['y'],b['y']));
  if over:geometry.append((p['displayName'],x['name'],y['name'],over))
check('All 16 custom definitions found',len(found)==len(changes)==16 and set(found)==set(changes));check('No new visual overlaps',not geometry)
# Independent saved-data checks for the new chart calculations.
def rows(n):
 with (root/'dashboard_data'/f'{n}.csv').open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
g=rows('Geo');cohort=[x for x in g if x['Year']=='2024' and x['Role']=='exporter' and int(x['Rank'])<=10];codes={x['Code'] for x in cohort};hist=[x for x in g if x['Code'] in codes and x['Role']=='exporter'];check('Rank cohort exactly ten unique codes, 300 historical rows',len(codes)==10 and len(hist)==300 and all(len({z['Year'] for z in hist if z['Code']==c})==30 for c in codes))
c=rows('Concentration');ref=next(x for x in c if x['Year']=='2024' and x['Role']=='export' and x['Scope']=='full' and x['Code']=='156');pop=[x for x in c if x['Year']=='2024' and x['Role']=='export' and x['Scope']=='full'];check('China accepted rounded HHI and count',round(float(ref['Aggregate']),3)==.039 and round(float(ref['Product']),3)==.102 and round(float(ref['Gap']),3)==.063 and int(ref['Partners'])==208 and round(float(ref['Effective']),1)==25.7);check('Scatter gap equals product minus aggregate for defined reference population',all(abs(float(x['Product'])-float(x['Aggregate'])-float(x['Gap']))<1e-10 for x in pop));check('Reference population unique entity labels',len({x['Label'] for x in pop})==len(pop));check('No negative aggregation gap beyond numerical tolerance',all(float(x['Gap'])>=-1e-10 for x in pop))
components=rows('DecompositionComponents');d=rows('Decomposition');dd={(x['YearFrom'],x['YearTo'],x['Role']):float(x['FullChange']) for x in d};agg=collections.defaultdict(list)
for x in components:agg[(x['YearFrom'],x['YearTo'],x['Role'])].append(float(x['Change']))
check('Waterfall components reconcile to archived full change for all transitions',all(len(v)==4 and abs(sum(v)-dd[k])<1e-9 for k,v in agg.items()))
f=rows('ForecastDecisions');counts=collections.Counter(x['Disposition'] for x in f);check('Archived predictive disposition totals exact',counts=={'NOT_SUPPORTED':109,'TEMPORALLY_SENSITIVE':29,'LIMITED_IMPROVEMENT':27,'INCONCLUSIVE':27});cl=rows('ClaimControls');check('Original N04/N05 control counts exact',len(cl)==130 and collections.Counter(x['Publication'] for x in cl)=={'INDEPENDENT_REVIEW_REQUIRED':78,'APPROVED':40,'WITHHELD':7,'CONTEXTUAL':4,'CONDITIONAL':1});fa=rows('ForecastAggregate');modelref=[x for x in fa if x['Target']=='Product HHI' and x['Role']=='export' and x['Protocol']=='test_fixed' and x['Weight']=='Equal entity'];check('Reference model leaderboard: nine models, B4 min',len(modelref)==9 and min(modelref,key=lambda x:float(x['MAE']))['Model']=='B4')
summary={'status':'STATIC_VALIDATION_PASS_DESKTOP_REQUIRED','checks_passed':len(checks),'checks_failed':0,'report_pages':len(ids),'primary_pages':8,'custom_visuals':len(found),'new_companions':len(newset),'source_csv_count':len(list((root/'dashboard_data').glob('*.csv'))),'source_csvs_identical':True,'v5_manifest_files_verified':len(bman['files']),'new_presentation_measures':len(reg['presentation_measures']),'reference_data':{'export_rank_cohort':[(x['Label'],int(x['Rank'])) for x in cohort],'rank_history_rows':len(hist),'china_reference':ref,'reference_concentration_population':len(pop),'waterfall_transition_groups':len(agg),'forecast_disposition_counts':dict(counts),'claim_controls':len(cl),'reference_best_model':min(modelref,key=lambda x:float(x['MAE']))['Model']},'limitations':['No Power BI Desktop engine available: PBIR loading, actual DAX evaluation, visual compilation/render, custom visual retrieval, drillthrough, tooltips, refresh, performance and save/reopen remain local acceptance gates.','No external geographic coordinates, new macro indices, fabricated forecasts, or risk thresholds added.'],'checks':checks};(root/'validation/v6_static_validation.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='checks'},indent=2,ensure_ascii=False))
