from pathlib import Path
import argparse, copy, json, hashlib, shutil, re, uuid, csv, zipfile
from PIL import Image, ImageDraw, ImageFont
P=argparse.ArgumentParser(); P.add_argument('--source',type=Path,required=True); P.add_argument('--output',type=Path,required=True); a=P.parse_args()
src=a.source.resolve(); root=a.output.resolve(); assert not root.exists() and root not in src.parents and src not in root.parents
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,obj): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=read(src/'package_manifest.json'); assert all((src/n).is_file() and (src/n).stat().st_size==h['bytes'] and sha(src/n)==h['sha256'] for n,h in manifest['files'].items()),'V5 manifest mismatch'
shutil.copytree(src,root,ignore=shutil.ignore_patterns('.pbi','__pycache__','*.pbix'))
report=root/'TradeFragility.Report/definition'; pages=report/'pages'; ids=read(pages/'pages.json')['pageOrder']; md=root/'TradeFragility.SemanticModel/definition'; assets=root/'TradeFragility.Report/StaticResources/RegisteredResources'; guid=read(root/'optional_deneb/pilot_registry.json')['appsource_guid']; template=read(root/'optional_deneb/pilot_visuals/22f177cf70f2ab5ce386.json')
C={'bg':'#0B1728','panel':'#14283D','teal':'#39C6B2','blue':'#91B5D1','gold':'#E7BB73','muted':'#AEC2D2','white':'#F2F5F8','grid':'#30485D','red':'#C97B79'}
V=[{f.parent.name:read(f) for f in (pages/p/'visuals').glob('*/visual.json')} for p in ids]; Pg=[read(pages/p/'page.json') for p in ids]; changes=[]; additions=[]; measures=[]; backup=root/'v6_native_fallback'; specs=root/'v6_specs'
def vi(i,prefix): return next(v for k,v in V[i-1].items() if k.startswith(prefix))
def lit(s): return {'expr':{'Literal':{'Value':s}}}
def quoted(s):return lit("'"+s.replace("'","''")+"'")
def prop(v,key):return v['visual']['visualContainerObjects'].setdefault(key,[{'properties':{}}])[0]['properties']
def settitle(v,title,subtitle):
 prop(v,'title').update(show=lit('true'),text=quoted(title),fontSize=lit('17D'))
 prop(v,'subTitle').update(show=lit('true'),text=quoted(subtitle),fontSize=lit('11D'))
def uid(s):return hashlib.sha256(('TradeFragility-V6-'+s).encode()).hexdigest()[:20]
def proj(table,name,kind,alias=None):return {'field':{kind:{'Expression':{'SourceRef':{'Entity':table}},'Property':name}},'queryRef':table+'.'+name,'nativeQueryRef':alias or name,'displayName':alias or name}
def projections(v):
 pp=[]
 for role,rs in v['visual']['query']['queryState'].items():
  for p in rs.get('projections',[]):
   p=copy.deepcopy(p); p.pop('active',None); alias=p['nativeQueryRef'];p['displayName']=alias;pp.append(p)
 return pp
def pos(v,x,y,w,h):v['position'].update(x=x,y=y,width=w,height=h)
def base():return {'$schema':'https://vega.github.io/schema/vega-lite/v5.json','data':{'name':'dataset'},'background':C['panel'],'width':'container','height':'container','autosize':{'type':'fit','contains':'padding'},'padding':{'left':8,'right':14,'top':7,'bottom':6},'config':{'font':'Segoe UI','view':{'stroke':None},'axis':{'labelColor':C['muted'],'titleColor':C['white'],'gridColor':C['grid'],'gridOpacity':.48,'domainColor':C['grid'],'tickColor':C['grid'],'labelFontSize':11,'titleFontSize':12,'labelLimit':210,'titlePadding':8,'labelPadding':4},'legend':{'labelColor':C['muted'],'titleColor':C['white'],'labelFontSize':11,'titleFontSize':11,'orient':'bottom','labelLimit':220},'text':{'font':'Segoe UI','color':C['white']}}}
def enc(field,t='quantitative',**kw):return {'field':field,'type':t,**kw}
def tip(field,t='quantitative',fmt=None,title=None):return enc(field,t,**({'format':fmt} if fmt else {}),**({'title':title} if title else {}))
def valid(*fields):return {'filter':' && '.join('isValid(datum['+json.dumps(f)+'])' for f in fields)}
def replace(i,prefix,spec,title,subtitle,extra=(),provider='vegaLite',new=False,position=None,pp=None,incoming=None):
 old=vi(i,prefix); v=copy.deepcopy(old); id=uid(f'{i}:{title}') if new else old['name']; v['name']=id
 if not new:write(backup/ids[i-1]/id/'visual.json',old)
 if position:pos(v,*position)
 if new:
  z=max(o['position']['z'] for o in V[i-1].values())+1000;v['position'].update(z=z,tabOrder=z)
  # no copied visual-level native filters on new companions
  v.pop('filterConfig',None)
 q=copy.deepcopy(template['visual']); q['visualContainerObjects']=copy.deepcopy(old['visual']['visualContainerObjects']); q['visualContainerObjects'].pop('visualTooltip',None)
 # Deneb tooltip is driven by the mark definition. Context menu stays enabled as in accepted pilot.
 fields=copy.deepcopy(pp if pp is not None else projections(old))+list(extra)
 assert len({p['nativeQueryRef'] for p in fields})==len(fields)
 q['query']={'queryState':{'dataset':{'projections':fields}}}; cfg=q['objects']['vega'][0]['properties']; cfg['jsonSpec']=quoted(json.dumps(spec,ensure_ascii=False,separators=(',',':')));cfg['provider']=quoted(provider)
 q['drillFilterOtherVisuals']=False; v['visual']=q;settitle(v,title,subtitle)
 V[i-1][id]=v;write(specs/f'{i:02}_{id}.json',spec)
 changes.append({'page':i,'id':id,'source':old['name'],'title':title,'kind':'new companion' if new else 'replacement','fields':[x['queryRef'] for x in fields],'provider':provider,'runtime':'DESKTOP_PENDING'})
 if new:
  additions.append(id); j=Pg[i-1]; interactions=j.setdefault('visualInteractions',[])
  # new companion read-only. Explicitly prevent all outbound filtering. Incoming inherits old source or supplied rules.
  source_types={x['source']:x['type'] for x in interactions if x['target']==old['name']}
  for other in list(V[i-1]):
   if other==id:continue
   if V[i-1][other]['visual']['visualType'] in ('textbox','actionButton'):continue
   interactions.append({'source':other,'target':id,'type':incoming.get(other,'NoFilter') if incoming is not None else source_types.get(other,'NoFilter')})
   interactions.append({'source':id,'target':other,'type':'NoFilter'})
 return v

def add_measure(table,name,dax,fmt='0'):
 p=md/'tables'/f'{table}.tmdl'; s=p.read_text(encoding='utf-8'); assert "measure '"+name+"'" not in s
 j=s.index('\n\tcolumn '); block=f"\n\t/// V6 presentation only; derived from accepted curated data.\n\tmeasure '{name}' = {dax}\n\t\tdisplayFolder: V6 Presentation\n\t\tformatString: {fmt}\n\t\tlineageTag: {uuid.uuid5(uuid.NAMESPACE_URL,'tradefragility-v6:'+name)}\n"
 p.write_text(s[:j]+block+s[j:],encoding='utf-8');measures.append({'table':table,'name':name,'expression':dax})
# two non-empirical presentation helpers; no changes to existing DAX.
add_measure('Geo','V6 Export rank history','VAR c = SELECTEDVALUE(Geo[Code]) VAR anchor = CALCULATE(SELECTEDVALUE(Geo[Rank]), REMOVEFILTERS(Geo), REMOVEFILTERS(DimYear), Geo[Code] = c, Geo[Role] = "exporter", Geo[Year] = 2024) RETURN IF(HASONEVALUE(Geo[Year]) && NOT ISBLANK(c) && NOT ISBLANK(anchor) && anchor <= 10, CALCULATE(SELECTEDVALUE(Geo[Rank]), Geo[Role] = "exporter"))')
add_measure('Concentration','V6 Focal highlight','VAR c = IF(ISFILTERED(Focal[Label]), SELECTEDVALUE(Focal[Code]), "156") RETURN IF(NOT ISBLANK(c) && NOT ISBLANK([Scatter aggregate HHI]) && NOT ISBLANK([Scatter product HHI]), IF(SELECTEDVALUE(Concentration[Code]) = c, 1, 0))')
# 01: full-history area chart and historical rank paths, based on actual 2024 top ten cohort.
s=base(); x=enc('Year','quantitative',scale={'domain':[1995,2024],'nice':False},axis={'values':[1995,2000,2005,2010,2015,2020,2024],'format':'d'},title=None);y=enc('Global Trend Tn',title='Recorded trade (USD T)',scale={'zero':True});t=[tip('Year','quantitative','d'),tip('Global Trend Tn',fmt=',.2f',title='Recorded trade (USD T)'),tip('Trend YoY',fmt='+.2%',title='Nominal annual change')]
s.update(transform=[valid('Global Trend Tn')],encoding={'x':x,'y':y,'tooltip':t},layer=[{'mark':{'type':'area','color':C['teal'],'opacity':.13}},{'mark':{'type':'line','color':C['teal'],'strokeWidth':2.6}},{'mark':{'type':'point','filled':True,'size':32,'color':C['teal'],'opacity':.85}},{'transform':[{'filter':'datum.Year == 2024'}],'mark':{'type':'point','filled':True,'size':90,'color':C['gold'],'stroke':C['panel'],'strokeWidth':1.5}}]);replace(1,'519af092',s,'Thirty years of recorded trade','Nominal USD · annual history independent of selected reference year')
s=base();s['padding']['right']=10;s.update(transform=[valid('V6 Export rank history')],encoding={'x':enc('Year',scale={'domain':[1995,2024],'nice':False},axis={'values':[1995,2000,2005,2010,2015,2020,2024],'format':'d'},title=None),'y':enc('V6 Export rank history',scale={'reverse':True,'zero':False},axis={'tickMinStep':1},title='Exporter rank (1 = largest)'),'color':enc('Label','nominal',title=None,scale={'range':['#39C6B2','#E7BB73','#91B5D1','#BC9DE0','#E19A9A','#82C9A3','#B2B5E7','#D2D6A2','#60A9B5','#C3C8D2']},legend={'columns':3,'symbolType':'stroke','labelLimit':160}),'tooltip':[tip('Label','nominal',title='Reporting entity'),tip('Year',fmt='d'),tip('V6 Export rank history',fmt='d',title='Rank')]},layer=[{'mark':{'type':'line','strokeWidth':2.0}},{'mark':{'type':'point','filled':True,'size':25}},{'transform':[{'filter':'datum.Year == 2024'}],'mark':{'type':'point','filled':True,'size':65,'stroke':C['panel'],'strokeWidth':1.2}}]);r=replace(1,'519af092',s,'Exporter rank trajectories','Fixed cohort: ten largest recorded exporters in 2024 · rank in each year',new=True,position=(212,600,790,355),pp=[proj('Geo','Year','Column'),proj('Geo','Label','Column'),proj('Geo','V6 Export rank history','Measure')],incoming={})
pos(vi(1,'808576fb'),1020,600,552,174);pos(vi(1,'5b5703cd'),1020,785,552,174);pos(vi(1,'a9093ff7'),212,972,1360,45);pos(vi(1,'01f271bc'),203,1028,1380,50);Pg[0]['height']=1084
# 02: retain native counterpart selection and add responsive, schematic radial network.
rad=read(src/'optional_deneb/bilateral_radial.vega.json');rad.update(width=640,height=278,padding=8,autosize={'type':'fit','contains':'padding','resize':True});rad['signals']=[{'name':'rx','update':'max(35, width/2-122)'},{'name':'ry','update':'max(25, height/2-34)'}]
tr=rad['data'][1]['transform'];tr[-2]['expr']='width/2 + rx*cos(datum.angle)';tr[-1]['expr']='height/2 + ry*sin(datum.angle)';rad['scales'][0]['range']=[1,9]
# Native queryRef alias already provides share and value; preserve original measure fields.
for m in rad['marks']:
 e=m['encode']['enter'];m['encode']['update']=m['encode'].pop('enter')
 if m['type']=='text' and 'from' in m:
  e.update(fontSize={'value':11},limit={'value':145},dy={'signal':'sin(datum.angle)>0.15 ? 14 : -12'},text={'signal':'datum.Label + " · " + format(datum["Share of full focal portfolio"],".1%")'})
 if m['type']=='symbol' and 'from' in m:e.update(tooltip={'signal':'{Partner:datum.Label, Share:format(datum["Share of full focal portfolio"],".2%"), "Value (USD B)":format(datum["Recorded value (USD billions)"],",.2f")}'})
rad['marks'][0]['encode']['update']['tooltip']={'signal':'{Partner:datum.Label, Share:format(datum["Share of full focal portfolio"],".2%"), "Value (USD B)":format(datum["Recorded value (USD billions)"],",.2f")}'}
pos(vi(2,'f3a6f6b5'),212,321,680,310);replace(2,'f3a6f6b5',rad,'Counterpart relationship network','Schematic positions · line width = share of full focal portfolio',new=True,position=(212,644,680,309),provider='vega')
# 03: actual scatter with gold focal ring and exact equality. Preserve all original tooltip fields.
s=base();xx=enc('Aggregate partner HHI',scale={'domain':[0,1],'nice':False},axis={'values':[0,.2,.4,.6,.8,1],'format':'.1f'},title='Aggregate partner HHI');yy=enc('Weighted product-market HHI',scale={'domain':[0,1],'nice':False},axis={'values':[0,.2,.4,.6,.8,1],'format':'.1f'},title='Weighted product-market HHI');tooltip=[tip('Label','nominal',title='Reporting entity'),tip('Aggregate partner HHI',fmt='.4f'),tip('Weighted product-market HHI',fmt='.4f'),tip('Scatter gap',fmt='.4f',title='Aggregation gap'),tip('Scatter observed partners',fmt='d',title='Observed partners'),tip('Scatter effective partners',fmt='.1f',title='Effective partners'),tip('Scatter portfolio USD B',fmt=',.2f',title='Recorded portfolio (USD B)')]
ss=enc('Scatter portfolio USD B',scale={'range':[18,370],'zero':True},legend=None); point={'x':xx,'y':yy,'size':ss,'tooltip':tooltip};xy={'x':xx,'y':yy,'tooltip':tooltip}
s.update(layer=[{'data':{'values':[{'x':0,'y':0},{'x':1,'y':1}]},'mark':{'type':'line','strokeDash':[5,5],'color':C['gold'],'strokeWidth':1.6},'encoding':{'x':enc('x',scale={'domain':[0,1],'nice':False},title='Aggregate partner HHI',axis=xx['axis']),'y':enc('y',scale={'domain':[0,1],'nice':False},title='Weighted product-market HHI',axis=yy['axis'])}},{'data':{'values':[{'x':.77,'y':.82,'text':'Equality: y = x'}]},'mark':{'type':'text','align':'right','color':C['gold'],'fontSize':11},'encoding':{'x':enc('x',scale={'domain':[0,1]},axis=xx['axis'],title='Aggregate partner HHI'),'y':enc('y',scale={'domain':[0,1]},axis=yy['axis'],title='Weighted product-market HHI'),'text':enc('text','nominal')}},{'transform':[valid('Aggregate partner HHI','Weighted product-market HHI')],'mark':{'type':'circle','color':C['teal'],'opacity':.63},'encoding':point},{'transform':[valid('Aggregate partner HHI','Weighted product-market HHI'),{'filter':'datum["V6 Focal highlight"] == 1'}],'mark':{'type':'circle','filled':True,'color':C['gold'],'stroke':C['white'],'strokeWidth':1.8,'opacity':1,'size':160},'encoding':xy},{'transform':[valid('Aggregate partner HHI','Weighted product-market HHI'),{'filter':'datum["V6 Focal highlight"] == 1'}],'mark':{'type':'text','align':'left','dx':10,'dy':-10,'color':C['gold'],'fontSize':11,'fontWeight':'bold','limit':155},'encoding':{**xy,'text':enc('Label','nominal')}}]);replace(3,'22f177cf',s,'Portfolio concentration landscape','Gold = selected focal · bubble area = recorded value · right-click for dossier',extra=[proj('Concentration','V6 Focal highlight','Measure')],position=(212,320,880,340))
# Focal is disconnected from Concentration: pass its selection to the highlight helper, without filtering the population.
for inter in Pg[2]['visualInteractions']:
 if inter['source']==vi(3,'407b66cd')['name'] and inter['target']==vi(3,'22f177cf')['name']:inter['type']='DataFilter'
pos(vi(3,'e25ed4b0'),1108,320,464,340)
# history band helper, band is difference between two observed estimates, never a confidence interval.
def paired(year,a,b,yt,labels,fmt='.2f',domain=None,band=True):
 s=base(); X=enc(year,scale={'nice':False,'zero':False},axis={'format':'d','tickMinStep':1,'tickCount':6},title=None);Y=enc('Metric value',title=yt,axis={'format':fmt},scale={'domain':domain,'nice':False} if domain else {'zero':True});Yraw=lambda f:enc(f,title=yt,axis={'format':fmt},scale=Y['scale']);ts=[tip(year,fmt='d'),tip(a,fmt=fmt,title=labels[0]),tip(b,fmt=fmt,title=labels[1])];layers=[]
 if band: layers.append({'transform':[valid(a,b)],'mark':{'type':'area','color':C['gold'],'opacity':.11},'encoding':{'x':X,'y':Yraw(a),'y2':{'field':b},'tooltip':ts}})
 if domain and domain[0]<0:layers.append({'data':{'values':[{'zero':0}]},'mark':{'type':'rule','color':C['muted'],'strokeDash':[4,4],'opacity':.6},'encoding':{'y':enc('zero',title=yt,axis={'format':fmt},scale=Y['scale'])}})
 fold=[{'fold':[a,b],'as':['Metric','Metric value']},{'calculate':'datum.Metric == '+json.dumps(a)+' ? '+json.dumps(labels[0])+' : '+json.dumps(labels[1]),'as':'Lens'}];color=enc('Lens','nominal',title=None,scale={'domain':labels,'range':[C['teal'],C['blue']]});layers.append({'transform':fold,'mark':{'type':'line','point':{'filled':True,'size':22},'strokeWidth':2.1},'encoding':{'x':X,'y':Y,'color':color,'tooltip':[tip(year,fmt='d'),tip('Lens','nominal'),tip('Metric value',fmt=fmt,title=yt)]}});s['layer']=layers;return s
s=paired('Year','Aggregate HHI history','Product HHI history','HHI (0–1)',['Aggregate HHI','Product-market HHI'],fmt='.2f');replace(3,'785422a5',s,'Two concentration lenses','Selected portfolio · shaded area = difference, not uncertainty',position=(212,675,750,254))
s=base();s.update(transform=[valid('Scatter gap')],mark={'type':'bar','color':C['teal'],'cornerRadiusTopLeft':2,'cornerRadiusTopRight':2},encoding={'x':enc('Scatter gap',bin={'step':.05,'extent':[0,1]},scale={'domain':[0,1]},title='Aggregation gap (HHI units)',axis={'format':'.2f','tickCount':5}),'y':{'aggregate':'count','type':'quantitative','title':'Reporting portfolios','axis':{'tickMinStep':1}},'tooltip':[{'field':'Scatter gap','bin':{'step':.05,'extent':[0,1]},'type':'quantitative','title':'Gap interval'},{'aggregate':'count','type':'quantitative','title':'Portfolio count'}]});replace(3,'22f177cf',s,'Distribution of aggregation gaps','Reporting portfolio counts · descriptive bins, not risk thresholds',new=True,position=(978,675,594,254),pp=[proj('Concentration','Label','Column'),proj('Concentration','Scatter gap','Measure')],incoming={vi(3,'e2afb0f9')['name']:'DataFilter',vi(3,'4ffe686c')['name']:'DataFilter',vi(3,'001b2bfa')['name']:'DataFilter',vi(3,'407b66cd')['name']:'NoFilter'})
pos(vi(3,'1226ad24'),212,946,1000,104);pos(vi(3,'1a68762c'),1230,977,340,47);pos(vi(3,'e01693bd'),204,1061,1370,52);Pg[2]['height']=1119
# 04: native product bar and dossier kept. Annual exposure heatmap uses accepted grain-specific measure.
s=base();s.update(transform=[valid('Exposure annual heat')],mark={'type':'rect','stroke':C['panel'],'strokeWidth':.7},encoding={'x':enc('Year','ordinal',title=None,axis={'labelAngle':-45,'labelOverlap':True,'labelFontSize':10}),'y':enc('Exposure / coverage category','nominal',title=None,axis={'labelLimit':205}),'color':enc('Exposure annual heat',title='Monetary share',scale={'domain':[0,1],'range':['#1C344B','#39C6B2']},legend={'format':'.0%','gradientLength':145}),'tooltip':[tip('Year','ordinal'),tip('Exposure / coverage category','nominal',title='Category'),tip('Exposure annual heat',fmt='.2%',title='Monetary share')]});replace(4,'2d5e4f44',s,'Endpoint exposure history matrix','Each cell: archived monetary share · blank = unavailable, not zero')
# 05: association band and economic scatter; never substitute macro estimates.
s=paired('Year','Equal entity rank association','Monetary rank association','Rank association (ρ)',['Equal entity','Monetary weighted'],fmt='.2f',domain=[-1,1]);replace(5,'7d89c1da',s,'Two weighting perspectives','Shaded area = difference in recorded association, not confidence interval')
s=base();s.update(transform=[valid('Log10 nominal GDP (USD)','Selected structural outcome')],mark={'type':'circle','opacity':.65,'color':C['teal'],'stroke':C['blue'],'strokeWidth':.25},encoding={'x':enc('Log10 nominal GDP (USD)',title='Log10 nominal GDP (USD)',scale={'zero':False}),'y':enc('Selected structural outcome',title='Selected structural outcome',scale={'zero':True}),'size':enc('Profile portfolio B',title='Portfolio value (USD B)',scale={'range':[20,400]},legend=None),'tooltip':[tip('Label','nominal',title='Reporting entity'),tip('Nominal GDP (USD billions)',fmt=',.2f'),tip('Selected structural outcome',fmt=',.4f'),tip('Profile portfolio B',fmt=',.2f',title='Portfolio (USD B)'),tip('Mapping qualification','nominal',title='Mapping qualification')]});replace(5,'9aed4a5e',s,'Economic scale and portfolio structure','Bubble area = recorded portfolio value · descriptive, not causal')
# 06: source dumbbell and cumulative accounting, exact accepted labels.
s=read(src/'optional_deneb/structural_dumbbell.vl.json');s.update({k:v for k,v in base().items() if k not in ('layer',)});s['transform']=[valid('Profile entity share','Profile value share')];s['layer'][1]['encoding']['tooltip'].append(tip('Profile support share',fmt='.2%',title='Archived support share'));replace(6,'fae38b65',s,'Structural profile: entities versus money','Each line connects two shares of the same archived profile')
s=read(src/'optional_deneb/accounting_waterfall.vl.json');s.update({k:v for k,v in base().items() if k not in ('layer','transform')});
# align spec to native names, shorten axis labels without changing source categories
for tr in s['transform']:
 if tr.get('filter'):tr['filter']=tr['filter'].replace('datum.Change','datum["Selected accounting component"]')
 if 'window' in tr:tr['window'][0]['field']='Selected accounting component'
 if tr.get('as')=='Start':tr['calculate']='datum.End - datum["Selected accounting component"]'
for layer in s['layer']:
 e=layer['encoding'];
 if 'color' in e:e['color']['condition']['test']='datum["Selected accounting component"] < 0'
 for t in e.get('tooltip',[]):
  if t.get('field')=='Change':t['field']='Selected accounting component'
 if 'x' in e:e['x']['axis'].update(labelAngle=-15,labelLimit=120)
replace(6,'e725f8ad',s,'Accounting bridge: four components','Running sum of signed accepted contributions · full net change above')
# 07: dynamic best observed model, all nine, full original model description.
s=read(src/'optional_deneb/benchmark_highlight.vl.json');s.update({k:v for k,v in base().items() if k not in ('layer','transform')});s['padding']['right']=70
# Native measure is Archived MAE; explicitly use full precision.
def rename_fields(obj,old,new):
 if isinstance(obj,dict):
  for k,v in list(obj.items()):
   if isinstance(v,str):obj[k]=v.replace('datum.'+old,'datum['+json.dumps(new)+']') if 'datum.'+old in v else (new if v==old and k=='field' else v)
   else:rename_fields(v,old,new)
 elif isinstance(obj,list):
  for x in obj:rename_fields(x,old,new)
rename_fields(s,'MAE','Archived MAE');s['layer'][0]['encoding']['tooltip'].append(tip('V5 model description','nominal',title='Model definition'));s['layer'][0]['encoding']['tooltip'][1]['format']='.6f';s['layer'][0]['encoding']['x']['axis']={'format':'.3f'};replace(7,'cae73c36',s,'Archived model error leaderboard','Gold = minimum observed MAE · lower is better · exact model descriptions on hover')
s=paired('Year','B0 annual MAE','M3 annual MAE','Mean absolute error',['B0 persistence','M3 integrated'],fmt='.4f');replace(7,'372e3703',s,'Persistence versus integrated model','Archived evaluation years · shaded gap = MAE difference')
s=base();k='Sensitivity M3 skill vs M2';X=enc(k,title='Skill relative to M2',axis={'format':'+.0%'},scale={'zero':True});Y=enc('Scenario','nominal',title=None,sort='ascending',axis={'labelLimit':235});s.update(transform=[valid(k)],layer=[{'mark':{'type':'bar','cornerRadiusEnd':3},'encoding':{'x':X,'y':Y,'color':{'condition':{'test':'datum['+json.dumps(k)+'] < 0','value':C['red']},'value':C['teal']},'tooltip':[tip('Scenario','nominal'),tip(k,fmt='+.2%'),tip('Sensitivity retained value share',fmt='.2%',title='Retained monetary share')]}},{'data':{'values':[{'zero':0}]},'mark':{'type':'rule','color':C['white'],'strokeWidth':1},'encoding':{'x':enc('zero',title='Skill relative to M2',axis={'format':'+.0%'})}}]);replace(7,'0a02980c',s,'Robustness: signed skill vs M2','Zero = no improvement · red = worse error · hover for retained value')
# 08: counts and publication-control matrix, no unsupported coverage or audit scores.
s=base();X=enc('Disposition count',title='Archived comparisons',scale={'zero':True},axis={'tickMinStep':1});Y=enc('Readable disposition','nominal',title=None,sort={'field':'Disposition count','order':'descending'},axis={'labelLimit':210});s['padding']['right']=48;s.update(transform=[valid('Disposition count'),{'calculate':'replace(datum.Disposition, /_/g, " ")','as':'Readable disposition'}],layer=[{'mark':{'type':'rule','color':C['blue'],'strokeWidth':2},'encoding':{'x':X,'x2':{'datum':0},'y':Y}},{'mark':{'type':'point','filled':True,'size':105,'color':C['teal']},'encoding':{'x':X,'y':Y,'tooltip':[tip('Disposition','nominal'),tip('Disposition count',fmt='d')]}},{'mark':{'type':'text','align':'left','dx':9,'fontSize':12,'color':C['white']},'encoding':{'x':X,'y':Y,'text':enc('Disposition count',format='d')}}]);replace(8,'8df50d34',s,'Archived predictive decision inventory','Counts, not scores · all 192 archived comparisons')
s=base();s.update(transform=[valid('Control count'),{'calculate':'replace(datum.Publication, /_/g, " ")','as':'Publication label'}],encoding={'y':enc('Publication label','nominal',title=None,axis={'labelLimit':250}),'x':enc('Registry','nominal',title=None,axis={'labelAngle':0,'orient':'top'})},layer=[{'mark':{'type':'rect','cornerRadius':3,'stroke':C['panel'],'strokeWidth':3},'encoding':{'color':enc('Control count',title='Count',scale={'range':['#20394F','#247F85']},legend=None),'tooltip':[tip('Registry','nominal'),tip('Publication','nominal'),tip('Control count',fmt='d')]}},{'mark':{'type':'text','fontSize':15,'fontWeight':'bold','color':C['white']},'encoding':{'text':enc('Control count',format='d')}}]);replace(8,'419d36db',s,'Original N04 / N05 publication controls','Counts by original status · does not release withheld findings')
# 11 existing comparison lab: retain native as fallback, upgrade signed benchmark.
# Already generated V5 optional spec targets this page, but avoid changing hidden lab; preserve every secondary page exactly.
# Panel layout and institutional branding. Preserve top cards/sidebar and rebuild only lower canvas panel artwork on 8 main pages.
# Panel grouping includes multi-object narrative cards, footer remains a live text object.
G={1:[['519af092','48313e19'],['c9d0c9da'],[r['name']],['808576fb'],['5b5703cd'],['a9093ff7']],2:[['f3a6f6b5'],[next(x['id'] for x in changes if x['page']==2)],['4d3bbb25'],['8186d09f','7d677d0c','a2a45d6a','64d0660f']],3:[['22f177cf'],['e25ed4b0'],['785422a5'],[next(x['id'] for x in changes if x['page']==3 and x['kind']=='new companion')],['1226ad24','1a68762c']],4:[['1f570eca'],['94421306'],['ebf271b9'],['2d5e4f44']],5:[['7d89c1da'],['1163113e'],['9aed4a5e'],['09d0a03b']],6:[['fae38b65'],['1a30c701'],['9853bc5a'],['e725f8ad'],['ffaa5d03']],7:[['cae73c36'],['372e3703'],['0a02980c'],['8c712e16'],['c2706def','4aa68ff4']],8:[['1fdd2c5b'],['b4180187'],['8df50d34'],['39a2d08f'],['419d36db']]}
# fix V7 label/title overlap only where original layout allows, leave geometry of all other original objects intact.
for i in range(1,9):
 p=assets/f'Canvas_{i:02}.png';old=Image.open(p).convert('RGB'); W,H=Pg[i-1]['width'],Pg[i-1]['height']; im=Image.new('RGB',(W,H),C['bg']); im.paste(old.crop((0,0,W,min(old.height,H))),(0,0));
 if H>old.height:
  # extend sidebar by moving its bottom block, filling vacated region with sampled sidebar tone.
  foot=old.crop((0,old.height-165,184,old.height)); d=ImageDraw.Draw(im); d.rectangle((0,old.height-165,183,H),fill=old.getpixel((10,old.height-190)));im.paste(foot,(0,H-165))
 d=ImageDraw.Draw(im); start={1:305,2:312,3:308,4:305,5:308,6:313,7:441,8:325}[i]; d.rectangle((194,start,W-1,H-1),fill=C['bg'])
 for group in G[i]:
  boxes=[vi(i,x)['position'] for x in group];x=min(b['x'] for b in boxes)-5;y=min(b['y'] for b in boxes)-4;ex=max(b['x']+b['width'] for b in boxes)+5;ey=max(b['y']+b['height'] for b in boxes)+4
  d.rounded_rectangle((x,y,ex,ey),radius=10,fill=C['panel'],outline='#27465B',width=1)
 # add restrained V6 version mark beside original sidebar brand, safely away from nav.
 try:font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',15)
 except OSError:font=ImageFont.load_default()
 d.text((145,19),'V6',font=font,fill=C['gold']);im.save(p,optimize=True)
# register visual. Preserve all page IDs/navigation. Update only machine-specific path.
rp=report/'report.json';rr=read(rp);rr['publicCustomVisuals']=list(dict.fromkeys(rr.get('publicCustomVisuals',[])+[guid]));write(rp,rr)
mp=md/'expressions.tmdl';old=mp.read_text();data_path=r'E:\DataAnalytics\Projects\_downloads\TradeFragility_PBI_V6_Visual_Intelligence\dashboard_data';mp.write_text(re.sub(r'(?m)^expression DataRoot = "[^"]*"',lambda _:f'expression DataRoot = "{data_path}"',old),encoding='utf-8')
for i in range(8):
 write(pages/ids[i]/'page.json',Pg[i]);
 for id,v in V[i].items():
  f=pages/ids[i]/'visuals'/id/'visual.json'
  if not f.exists() or read(f)!=v:write(f,v)
# Keep original manifest as historical baseline, not the delivered V6 manifest.
write(root/'validation/v6_v5_manifest.json',manifest);write(root/'validation/v6_change_register.json',{'status':'V6_STATIC_CANDIDATE_DESKTOP_REQUIRED','v5_manifest_verified':len(manifest['files']),'charts':changes,'new_visuals':additions,'presentation_measures':measures,'data_unchanged':True,'secondary_pages_unchanged':True,'desktop_runtime_tested':False})
print('Generated',len(changes),'Deneb definitions;',len(additions),'new companions;',len(measures),'new presentation measures')
