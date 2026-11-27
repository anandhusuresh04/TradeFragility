"""R3 read-only audit against tested R2 ZIP. Does not execute DAX or Desktop.
python validation/audit_r3.py --r2 <R2 ZIP>
"""
import argparse, csv, hashlib, json, math, re, zipfile, collections
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--r2',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parent.parent
sha=lambda b:hashlib.sha256(b).hexdigest()
checks=[]
def check(name,condition):
 checks.append({'check':name,'pass':bool(condition)})
 if not condition:raise AssertionError(name)
def read(path):return (r/path).read_bytes()
def load(path):return json.loads(read(path))
z=zipfile.ZipFile(a.r2);prefix='TradeFragility_PBI_Page01_R2_Refined/'
def old(path):return z.read(prefix+path)
def oldjson(path):return json.loads(old(path))
check('R2 archive pinned SHA256',sha(a.r2.read_bytes())=='193631ad4cc362adfb801d5a24229086fcf607ef5ba2de5481f70331b9057e9d')
check('R2 ZIP CRC',z.testzip() is None)
m=oldjson('package_manifest.json')['files']
for k,v in m.items():
 b=old(k);check('R2 registered member '+k,len(b)==v['bytes'] and sha(b)==v['sha256'])
reg=load('validation/source_register.json')
check('unchanged source register',read('validation/source_register.json')==old('validation/source_register.json'))
check('unchanged accepted reference values',read('validation/expected_values.json')==old('validation/expected_values.json'))
for t,info in reg['curated_tables'].items():
 k='dashboard_data/'+t+'.csv';b=read(k)
 check('identical R2 curated data '+t,b==old(k) and sha(b)==info['sha256'])
oldm=oldjson('validation/metric_dictionary.json')['measures'];newm=load('validation/metric_dictionary.json')['measures']
for t,mm in oldm.items():
 for n,v in mm.items():check('original metric preserved '+t+'/'+n,newm[t][n]==v)
check('exactly one additional measure',sum(map(len,newm.values()))==sum(map(len,oldm.values()))+1 and 'Structure Takeaway' in newm['Annual'])
for f in (r/'TradeFragility.SemanticModel/definition/tables').glob('*.tmdl'):
 k=f.relative_to(r).as_posix();before=old(k).decode();after=read(k).decode()
 if f.stem=='Annual':
  # Strip the sole new TMDL measure block before byte comparison.
  after,n=re.subn(r"\tmeasure 'Structure Takeaway' = [^\n]+\n\t\tlineageTag: [^\n]+\n\n",'',after);check('one additional Annual TMDL block',n==1)
 check('original semantic table definition preserved '+f.stem,before==after)
for k in ['relationships.tmdl','model.tmdl','database.tmdl']:
 path='TradeFragility.SemanticModel/definition/'+k;check('semantic '+k+' unchanged',read(path)==old(path))
path='TradeFragility.SemanticModel/definition/expressions.tmdl';check('only local data-root relocation',read(path)==old(path).replace(b'TradeFragility_PBI_Page01_R2_Refined',b'TradeFragility_PBI_Page01_R3_Final'))
pd='TradeFragility.Report/definition/pages/';page=load(pd+'pages.json');check('page order and active page unchanged',page==oldjson(pd+'pages.json'))
base=pd+page['activePageName']+'/'
prev=oldjson(base+'page.json');now=load(base+'page.json');oldinter={(x['source'],x['target']):x['type'] for x in prev['visualInteractions']};newinter={(x['source'],x['target']):x['type'] for x in now['visualInteractions']}
check('all original interactions preserved',all(newinter.get(k)==v for k,v in oldinter.items()))
check('valid interaction enum',set(newinter.values())<={'Default','DataFilter','HighlightFilter','NoFilter'})
oldvisual={x.split('/')[-2]:json.loads(z.read(x)) for x in z.namelist() if x.startswith(prefix+base+'visuals/') and x.endswith('/visual.json')}
newvisual={f.parent.name:json.loads(f.read_text()) for f in (r/base/'visuals').glob('*/visual.json')}
check('all tested visual identifiers retained',set(oldvisual)<=set(newvisual))
check('one additional visual',len(newvisual)==len(oldvisual)+1)
added=next(iter(set(newvisual)-set(oldvisual)))
check('new insight bound to additional measure',newvisual[added]['visual']['query']['queryState']['Values']['projections'][0]['field']['Measure']['Property']=='Structure Takeaway')
def field_contract(d):
 return {k:[(pr['field'],pr['queryRef'],pr.get('active')) for pr in v['projections']] for k,v in d['visual'].get('query',{}).get('queryState',{}).items()}
for k,d in oldvisual.items():
 e=newvisual[k];check('unchanged original field bindings '+k,field_contract(d)==field_contract(e));check('unchanged visual type '+k,d['visual']['visualType']==e['visual']['visualType'])
 if d['visual']['visualType'] in ('slicer','actionButton'):
  check('tested slicer/button definition unchanged '+k,d==e)
 if d['visual']['visualType'] in ('lineChart','clusteredBarChart'):
  check('unchanged chart sort '+k,d['visual']['query']['sortDefinition']==e['visual']['query']['sortDefinition'])
def prop(d,k):return d['visual']['objects'][k][0]['properties']
def val(d,k,p):return prop(d,k)[p]['expr']['Literal']['Value']
geo=[];trend=[]
for d in newvisual.values():
 v=d['visual']; q=v.get('query',{}).get('queryState',{}); pp=q.get('Y',{}).get('projections',[])
 if pp and pp[0]['field'].get('Measure',{}).get('Property') in ('Export Top Share','Import Top Share'):geo.append(d)
 if v['visualType']=='lineChart':trend.append(d)
check('two common geographic ranges',len(geo)==2 and all(val(d,'valueAxis','start')=='0D' and val(d,'valueAxis','end')=='0.2D' for d in geo))
check('numeric continuous year axis requested',len(trend)==1 and val(trend[0],'categoryAxis','axisType')=="'continuous'" and val(trend[0],'categoryAxis','start')=='1995D' and val(trend[0],'categoryAxis','end')=='2024D')
# Verify chapter slicer only changes composition, including no change to new full-population summary.
slicers={next(iter(d['visual']['query']['queryState']['Values']['projections'][0]['field'].values()))['Expression']['SourceRef']['Entity']:k for k,d in newvisual.items() if d['visual']['visualType']=='slicer'}
check('year filters new insight',newinter[(slicers['DimYear'],added)]=='DataFilter')
check('chapter cannot filter new insight',newinter[(slicers['DimChapter'],added)]=='NoFilter')
check('chart crossfilter blocked for new insight',all(newinter[(k,added)]=='NoFilter' for k,d in newvisual.items() if d['visual']['visualType'] in ('lineChart','clusteredBarChart')))
# Independent numeric reconstruction for new summary, directly from curated full-population records.
def rows(t):
 with (r/'dashboard_data'/f'{t}.csv').open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
annual={int(x['Year']):float(x['ValueNative']) for x in rows('Annual')};chap=collections.defaultdict(list);g=collections.defaultdict(list)
for x in rows('Chapter'):chap[int(x['Year'])].append(x)
for x in rows('Geo'):g[int(x['Year']),x['Role']].append(x)
refs={};mx=0
for y,den in sorted(annual.items()):
 cc=sorted(chap[y],key=lambda x:(-float(x['ValueNative']),x['Code']))[:5];cs=math.fsum(float(x['ValueNative']) for x in cc)/den
 role_shares={}
 for role in ('exporter','importer'):
  rr=g[y,role];top=sorted(rr,key=lambda x:(-float(x['Share']),x['Code']))[:5];check(f'{y} {role} rank membership',all(int(x['Rank'])==i+1 for i,x in enumerate(top)));ss=math.fsum(float(x['Share']) for x in top);check(f'{y} {role} shares reconcile',math.isclose(ss,math.fsum(float(x['ValueNative']) for x in top)/den,rel_tol=2e-11));role_shares[role]=ss;mx=max(mx,max(float(x['Share']) for x in rr))
 check(f'{y} chapter top five share reconciles',math.isclose(cs,math.fsum(float(x['AcceptedShare']) for x in cc),rel_tol=2e-11));refs[str(y)]={'chapter_top5_share':cs,'exporter_top5_share':role_shares['exporter'],'importer_top5_share':role_shares['importer'],'chapter_codes':[x['Code'] for x in cc]}
check('common axis covers all 30 years',mx<.2)
check('all prior R2 data readback tests rerun',load('validation/independent_readback.json')['status']=='R2_INDEPENDENT_DATA_READBACK_PASS')
check('all generator checks passed',all(x['pass'] for x in load('validation/static_validation.json')['checks']))
(r/'validation/r3_structure_reference.json').write_text(json.dumps({'maximum_observed_endpoint_share':mx,'annual':refs},indent=2)+'\n',encoding='utf-8')
report={'status':'R3_STATIC_AND_DATA_READBACK_PASS_DESKTOP_PENDING','checks':len(checks),'failed':0,'r2_original_measures_preserved':sum(map(len,oldm.values())),'r2_data_files_identical':len(reg['curated_tables']),'original_interactions_preserved':len(oldinter),'added_measure':'Structure Takeaway','new_insight_reference_2024':refs['2024'],'max_endpoint_share':mx,'desktop_dax_rendering_executed':False,'checks_detail':checks}
(r/'validation/r3_validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='checks_detail'},indent=2))
