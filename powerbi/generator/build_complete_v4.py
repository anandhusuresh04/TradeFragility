from pathlib import Path
import json, hashlib, zipfile, copy, re, uuid, csv, shutil, itertools, math
from PIL import Image,ImageDraw
import argparse
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();root=a.output;source=a.base
sha=lambda b:hashlib.sha256(b).hexdigest();load=lambda p:json.loads(p.read_text(encoding='utf-8'))
def js(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
assert sha(source.read_bytes())=='a78d40ee7691c738356f3422f43d875b23763cc95456506c051830e3950fb052'
with zipfile.ZipFile(source) as z:
 pre=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(pre+'package_manifest.json'));assert set(z.namelist())=={pre+n for n in m['files']}|{pre+'package_manifest.json'};root.mkdir(parents=True,exist_ok=False)
 for n,v in m['files'].items():
  b=z.read(pre+n);assert len(b)==v['bytes'] and sha(b)==v['sha256'];p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
md=root/'TradeFragility.SemanticModel/definition';pd=root/'TradeFragility.Report/definition/pages';report=root/'TradeFragility.Report/definition/report.json';res=root/'TradeFragility.Report/StaticResources/RegisteredResources';meta=load(pd/'pages.json');ids=meta['pageOrder'][:];P={i:load(pd/i/'page.json') for i in ids};V={i:{f.parent.name:load(f) for f in (pd/i).glob('visuals/*/visual.json')} for i in ids};original=copy.deepcopy(V);originalP=copy.deepcopy(P);R=load(report)
WHITE='#F2F5F8';MUTED='#AEC2D2';TEAL='#39C6B2';AMBER='#E7BB73';SLATE='#7197B5';PANEL='#14283D';CANVAS='#0B1728';CORAL='#C97B79'
def lit(v):return {'expr':{'Literal':{'Value':('true' if v else 'false') if isinstance(v,bool) else str(v)+'D' if isinstance(v,(int,float)) else "'"+v.replace("'","''")+"'"}}}
def color(v):return {'solid':{'color':lit(v)}}
def obj(v,k):return v['visual'].setdefault('objects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def vc(v,k):return v['visual'].setdefault('visualContainerObjects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def pos(v,r):v['position'].update(dict(zip(['x','y','width','height'],r)));return v
def proj(t,f,kind='Measure',label=None):
 d={'field':{kind:{'Expression':{'SourceRef':{'Entity':t}},'Property':f}},'queryRef':t+'.'+f,'nativeQueryRef':label or f};
 if kind=='Column':d['active']=True
 return d
def qset(v,role,fields):v['visual']['query']['queryState'][role]={'projections':fields}
def qclear(v):v['visual']['query']={'queryState':{}};v.pop('filterConfig',None)
def title(v,t,s):vc(v,'title')['text']=lit(t);vc(v,'subTitle')['text']=lit(s)
def uid(s):return sha(('tf-v4:'+s).encode())[:20]
def get(i,id):return V[ids[i]][id]
def clone(i,t,n,r):
 v=copy.deepcopy(t);v['name']=uid(i+n);assert v['name'] not in V[i];v['position']['z']=v['position']['tabOrder']=max([0]+[x['position']['z'] for x in V[i].values()])+1000;pos(v,r);V[i][v['name']]=v;return v
def textset(v,lines):
 paras=v['visual']['objects']['general'][0]['properties']['paragraphs'];p=copy.deepcopy(paras[0]);out=[]
 for s,size,c,b in lines:
  q=copy.deepcopy(p);q['textRuns']=[{'value':s,'textStyle':{'fontFamily':'Segoe UI','fontSize':f'{size}pt','fontWeight':'bold' if b else 'normal','color':c}}];out.append(q)
 v['visual']['objects']['general'][0]['properties']['paragraphs']=out;return v
ct=copy.deepcopy(get(0,'093f7560f7d88a731a25'));tt=copy.deepcopy(get(1,'8186d09ff8fbfc296b9a'));st=copy.deepcopy(get(0,'81d846968dd2fdfdcf10'));lt=copy.deepcopy(get(2,'785422a5d2e27fdee706'));bt=copy.deepcopy(get(6,'cae73c364033256e3c73'));mt=copy.deepcopy(get(7,'39a2d08fd804c57a8c1b'));reset=copy.deepcopy(get(1,'50e6201db4e4cbae390b'));nav=copy.deepcopy(next(v for v in V[ids[0]].values() if v['position']['x']<200 and v['visual']['visualType']=='actionButton'))
new=[]
def measure(t,n,e,f=None,desc='Presentation measure; accepted evidence only.'):
 p=md/'tables'/f'{t}.tmdl';s=p.read_text();assert f"measure '{n}'" not in s;i=s.index('\n\tcolumn ');s=s[:i]+f"\n\t/// {desc}\n\tmeasure '{n}' = {e}\n"+(f'\t\tformatString: {f}\n' if f else '')+f'\t\tlineageTag: {uuid.uuid5(uuid.NAMESPACE_URL,"tf-v4:"+t+n)}\n'+s[i:];p.write_text(s,encoding='utf-8');new.append({'table':t,'measure':n,'expression':e,'format':f,'description':desc})
def text(i,n,r,lines):return textset(clone(i,tt,n,r),lines)
def label(i,n,r,s):return text(i,n,r,[(s,12,MUTED,True)])
def card(i,n,r,t,f,size=23,c=WHITE):
 v=clone(i,ct,n,r);qclear(v);qset(v,'Values',[proj(t,f)]);obj(v,'labels').update({'fontSize':lit(size),'color':color(c),'labelDisplayUnits':lit(1)});return v
def slicer(i,n,r,t,f):
 v=clone(i,st,n,r);qclear(v);qset(v,'Values',[proj(t,f,'Column')]);return v
def chart(i,n,r,t,cat,ms,heading,sub,kind='line',tooltip=[]):
 v=clone(i,lt if kind=='line' else bt,n,r);qclear(v);qset(v,'Category',[proj(t,cat,'Column')]);qset(v,'Y',[proj(x,y) for x,y in ms]);
 if tooltip:qset(v,'Tooltips',[proj(x,y) for x,y in tooltip]);
 title(v,heading,sub);obj(v,'legend')['show']=lit(len(ms)>1);return v
def button(i,n,r,target,caption):
 v=clone(i,nav,n,r);vc(v,'visualLink')['navigationSection']=lit(target);vc(v,'visualLink')['tooltip']=lit(caption);v['visual']['objects']['text'][1]['properties'].update({'text':lit(caption),'fontSize':lit(12),'fontColor':color(WHITE)});obj(v,'fill')['show']=lit(True);v['visual']['objects']['fill'][1]['properties']['fillColor']=color('#205B60');return v
def resetbtn(i,r):return clone(i,reset,'reset',r)
def addpage(n,sourceindex,panels,hidden=True,w=1600,h=900):
 i=uid(n);p=copy.deepcopy(P[ids[sourceindex]]);p.update({'name':i,'displayName':n,'width':w,'height':h,'visualInteractions':[]});p.pop('pageBinding',None);p.pop('type',None)
 if hidden:p['visibility']='HiddenInViewMode'
 V[i]={};P[i]=p;meta['pageOrder'].append(i);im=Image.new('RGB',(w,h),CANVAS);d=ImageDraw.Draw(im)
 if w==1600:im.paste(Image.open(res/f'Canvas_{sourceindex+1:02}.png').convert('RGB').crop((0,0,184,900)),(0,0))
 for r in panels:d.rounded_rectangle(r,radius=8,fill=PANEL)
 asset='Canvas_'+i+'.png';im.save(res/asset,optimize=True);R['resourcePackages'][1]['items'].append({'name':asset,'path':asset,'type':'Image'});bg=p['objects']['background'][0]['properties']['image']['image'];bg['name']=lit(asset);bg['url']['expr']['ResourcePackageItem']['ItemName']=asset
 if w==1600:
  for v in original[ids[sourceindex]].values():
   if v['position']['x']<200 and v['visual']['visualType']=='actionButton':clone(i,v,'nav'+v['name'],[v['position'][k] for k in ['x','y','width','height']])
 return i
def wire(i,sl,targets):
 for s in sl:
  for t in targets:P[i]['visualInteractions'].append({'source':s['name'],'target':t['name'],'type':'DataFilter'})
 # Explicitly block analytical visual selection from altering other metrics or selectors.
 a=[v for v in V[i].values() if v['visual']['visualType'] not in ('textbox','actionButton')];existing={(x['source'],x['target']) for x in P[i]['visualInteractions']}
 for s,t in itertools.permutations(a,2):
  if (s['name'],t['name']) not in existing:P[i]['visualInteractions'].append({'source':s['name'],'target':t['name'],'type':'NoFilter'})
# 01-08: hide hover chrome on static visual types, preserve original report data interactions.
for i in ids:
 for v in V[i].values():
  if v['visual']['visualType'] in ('textbox','card','actionButton'):vc(v,'visualHeader')['show']=lit(False)
  if v['position']['x']<200 and v['visual']['visualType']=='actionButton':
   q=v['visual']['objects']['text'][1]['properties'];
   if q['text']==lit('Predictive evidence'):q['text']=lit('Prediction')
# Avoid referring to a non-rendered diagonal on the native plot; optional Deneb spec below has a genuine equality guide.
textset(get(2,'1226ad2423dfedbaa053'),[('TWO DISTINCT LENSES',16,AMBER,True),('Aggregate HHI pools partners. Product-market HHI measures concentration within products before monetary weighting.',12,WHITE,False),('A larger gap means aggregation masks concentration; it does not establish vulnerability.',12,MUTED,False)])
pos(get(2,'1226ad2423dfedbaa053'),(1105,582,460,176))
# Comparison lab uses two existing disconnected role selectors. All calculations scoped to full recorded portfolio; no arbitrary aggregation.
for side,sel,default in [('A','Focal','156'),('B','Partner','842')]:
 c=f'IF(ISFILTERED({sel}[Label]),SELECTEDVALUE({sel}[Code]),"{default}")';lbl=f'IF(ISFILTERED({sel}[Label]),SELECTEDVALUE({sel}[Label]),"'+('China [156]' if side=='A' else 'USA [842]')+'")'
 measure('Concentration',f'Lab {side} label',f'COALESCE({lbl},"Select one reporting entity")')
 for nm,col,fmt in [('aggregate HHI','Aggregate','0.000'),('product HHI','Product','0.000'),('gap','Gap','0.000'),('trade USD B','Native','$#,##0.00"B"'),('partners','Partners','0'),('effective partners','Effective','0.0')]:
  e=f'VAR y=[Selected Year] VAR r=LOWER([Selected Direction]) VAR c={c} RETURN IF(NOT ISBLANK(y)&&NOT ISBLANK(r)&&NOT ISBLANK(c),CALCULATE(SELECTEDVALUE(Concentration[{col}]),Concentration[Year]=y,Concentration[Role]=r,Concentration[Scope]="full",Concentration[Code]=c)'+(' / 1000000' if col=='Native' else '')+')';measure('Concentration',f'Lab {side} {nm}',e,fmt)
 for nm,col in [('product history','Product'),('aggregate history','Aggregate')]:measure('Concentration',f'Lab {side} {nm}',f'VAR r=LOWER([Selected Direction]) VAR c={c} RETURN IF(HASONEVALUE(Concentration[Year])&&NOT ISBLANK(r)&&NOT ISBLANK(c),CALCULATE(SELECTEDVALUE(Concentration[{col}]),Concentration[Role]=r,Concentration[Scope]="full",Concentration[Code]=c))','0.000')
measure('Concentration','Lab gap difference','IF(NOT ISBLANK([Lab A gap])&&NOT ISBLANK([Lab B gap]),[Lab A gap]-[Lab B gap])','0.000;−0.000;0.000')
lab=addpage('09 Portfolio Comparison Lab',2,[(201,150,1583,440),(201,454,1583,793),(201,802,1583,862)])
text(lab,'title',(204,12,1000,62),[('PORTFOLIO COMPARISON LAB',28,WHITE,True),('TWO INDEPENDENT REPORTING CODES · FULL ACCEPTED SCOPE',13,TEAL,True)]);button(lab,'back',(1370,23,205,45),ids[2],'Back to concentration')
sl=[]
for n,r,t,f,cap in [('year',(204,100,175,42),'DimYear','Year','YEAR · ALL = 2024'),('role',(390,100,180,42),'Direction','Direction','ROLE · ALL = EXPORT'),('a',(581,100,398,42),'Focal','Label','A · ALL = CHINA'),('b',(990,100,390,42),'Partner','Label','B · ALL = USA')]:
 label(lab,n+'label',(r[0],75,r[2],24),cap);sl.append(slicer(lab,n,r,t,f))
resetbtn(lab,(1390,100,185,42));targets=[]
for side,xx,clr in [('A',220,TEAL),('B',905,SLATE)]:
 targets.append(card(lab,side+'name',(xx,162,640,48),'Concentration',f'Lab {side} label',22,clr))
 for j,(nm,caption) in enumerate([('trade USD B','RECORDED VALUE'),('aggregate HHI','AGGREGATE HHI'),('product HHI','PRODUCT HHI'),('gap','HHI GAP'),('partners','OBSERVED PARTNERS'),('effective partners','EFFECTIVE PARTNERS')]):
  x=xx+(j%3)*213;y=220+(j//3)*100;label(lab,side+nm+'lbl',(x,y,205,26),caption);targets.append(card(lab,side+nm,(x,y+30,205,60),'Concentration',f'Lab {side} {nm}',22,AMBER if nm=='gap' else WHITE))
for k,n in enumerate(['product','aggregate']):targets.append(chart(lab,n,(212+k*685,465,665,320),'Concentration','Year',[('Concentration',f'Lab A {n} history'),('Concentration',f'Lab B {n} history')],f'{n.title()} HHI across history','1995–2024 · full portfolio · 0–1 scale'))
label(lab,'diffLabel',(218,814,340,25),'AGGREGATION GAP DIFFERENCE (A − B)');targets.append(card(lab,'delta',(560,807,260,48),'Concentration','Lab gap difference',20,AMBER));text(lab,'scope',(840,809,720,48),[('Both portfolios use the same year, direction and full scope. Missing records remain blank.',11,MUTED,False)]);text(lab,'foot',(204,867,1370,29),[('N02 accepted evidence · BACI code comparability qualified · no vulnerability or causal inference.',11,MUTED,False)])
wire(lab,sl,targets);button(ids[2],'openlab',(1110,769,445,47),lab,'Open A/B comparison lab')
# Product dossier: exact year × HS product, not focal country-product.
for name,col,fmt in [('Dossier trade value','Native','$#,##0.00"B"'),('Dossier majority value','Majority','$#,##0.00"B"'),('Dossier majority share','Share','0.00%'),('Dossier relationships','Relationships','#,##0')]:
 e=f'VAR y=[Selected Year] VAR c=IF(ISFILTERED(ProductNames[ShortLabel]),SELECTEDVALUE(ProductNames[Code]),"270900") RETURN IF(NOT ISBLANK(y)&&NOT ISBLANK(c),CALCULATE(SELECTEDVALUE(ProductExposure[{col}]),ProductExposure[Year]=y,KEEPFILTERS(ProductNames[Code]=c))'+(' / 1000000' if col in ('Native','Majority') else '')+')';measure('ProductExposure',name,e,fmt)
measure('ProductExposure','Dossier description','IF(ISFILTERED(ProductNames[ShortLabel]),SELECTEDVALUE(ProductNames[Description],"Select one product"),CALCULATE(SELECTEDVALUE(ProductNames[Description]),ProductNames[Code]="270900"))')
for name,col,fmt in [('Dossier value history','Native','$#,##0.0"B"'),('Dossier majority history','Share','0.00%')]:measure('ProductExposure',name,f'VAR c=IF(ISFILTERED(ProductNames[ShortLabel]),SELECTEDVALUE(ProductNames[Code]),"270900") RETURN IF(HASONEVALUE(ProductExposure[Year])&&NOT ISBLANK(c),CALCULATE(SELECTEDVALUE(ProductExposure[{col}]),KEEPFILTERS(ProductNames[Code]=c))'+(' / 1000000' if col=='Native' else '')+')',fmt)
prod=addpage('10 Global Product Dossier',3,[(201,154,1583,283),(201,292,1583,360),(201,369,888,802),(898,369,1583,802)])
text(prod,'title',(204,12,1050,62),[('GLOBAL PRODUCT DOSSIER',28,WHITE,True),('GLOBAL YEAR × HS92 PRODUCT · RECORDED MAJORITY EXPOSURE',13,TEAL,True)]);button(prod,'back',(1370,23,205,45),ids[3],'Back to exposure')
label(prod,'yearlabel',(204,75,220,24),'YEAR · ALL = 2024');s1=slicer(prod,'year',(204,100,220,42),'DimYear','Year');label(prod,'prodlabel',(436,75,945,24),'HS PRODUCT · ALL = 270900 CRUDE PETROLEUM');s2=slicer(prod,'prod',(436,100,945,42),'ProductNames','ShortLabel');resetbtn(prod,(1390,100,185,42));targets=[]
for j,(nm,cap) in enumerate([('Dossier trade value','RECORDED PRODUCT VALUE'),('Dossier majority value','MAJORITY VALUE'),('Dossier majority share','MAJORITY SHARE'),('Dossier relationships','OBSERVED RELATIONSHIPS')]):
 x=218+j*339;label(prod,nm+'label',(x,163,324,27),cap);targets.append(card(prod,nm,(x,195,324,74),'ProductExposure',nm,26,AMBER if j==2 else WHITE))
targets.append(card(prod,'description',(213,299,1355,55),'ProductExposure','Dossier description',17,TEAL));targets.append(chart(prod,'valuehist',(212,380,665,411),'ProductExposure','Year',[('ProductExposure','Dossier value history')],'Global product trade value','Nominal USD billions · all observed years'));targets.append(chart(prod,'sharehist',(909,380,662,411),'ProductExposure','Year',[('ProductExposure','Dossier majority history')],'Either-endpoint majority share','Share of selected global product value · all observed years'));text(prod,'foot',(204,818,1370,65),[('N03 accepted global product profiles. This is not a country-product-partner dossier.',12,WHITE,False),('Missing product-years are blank. Historical HS codes and majority exposure remain qualified; no causal dependency claim.',11,MUTED,False)]);wire(prod,[s1,s2],targets)
pos(get(3,'1300191b099f7587d359'),(1110,163,450,50));textset(get(3,'1300191b099f7587d359'),[('COVERAGE: PRODUCT SELECTED LEADERS; AGGREGATE ALL PAIRS',11,AMBER,True)]);button(ids[3],'openproduct',(1120,221,430,39),prod,'Open global product dossier')
# Forecast benchmark comparison: all four weighting/role lenses simultaneously, no retesting.
for r in ['import','export']:
 for w in ['Equal entity','Origin value']:
  n=f'Lens {r} {w}';e=f'VAR a=CALCULATE([Integrated M3 MAE],REMOVEFILTERS(Direction),REMOVEFILTERS(ForecastWeight),Direction[Direction]="{r.title()}",ForecastWeight[Weight]="{w}") VAR b=CALCULATE([Persistence MAE],REMOVEFILTERS(Direction),REMOVEFILTERS(ForecastWeight),Direction[Direction]="{r.title()}",ForecastWeight[Weight]="{w}") RETURN IF(NOT ISBLANK(a)&&b>0,1-DIVIDE(a,b))';measure('ForecastAggregate',n,e,'0.00%;−0.00%;0.00%')
# Four-category disconnected calculated table (no change to accepted CSVs).
name='SkillLens';rows=[('Imports · equal entity',1),('Exports · equal entity',2),('Imports · origin value',3),('Exports · origin value',4)]
s='table SkillLens\n\tlineageTag: '+str(uuid.uuid5(uuid.NAMESPACE_URL,'tf-v4:SkillLens'))+'\n\n\tcolumn Lens\n\t\tdataType: string\n\t\tsummarizeBy: none\n\t\tsourceColumn: [Lens]\n\t\tsortByColumn: Ordinal\n\n\tcolumn Ordinal\n\t\tdataType: int64\n\t\tsummarizeBy: none\n\t\tsourceColumn: [Ordinal]\n\t\tisHidden\n\n\tpartition SkillLens = calculated\n\t\tmode: import\n\t\tsource = DATATABLE("Lens",STRING,"Ordinal",INTEGER,{'+','.join('{"'+x+'",'+str(y)+'}' for x,y in rows)+'})\n';(md/'tables/SkillLens.tmdl').write_text(s,encoding='utf-8');p=md/'model.tmdl';p.write_text(p.read_text()+'\nref table SkillLens\n',encoding='utf-8')
measure('ForecastAggregate','Lens signed skill','SWITCH(SELECTEDVALUE(SkillLens[Ordinal]),1,[Lens import Equal entity],2,[Lens export Equal entity],3,[Lens import Origin value],4,[Lens export Origin value])','0.00%;−0.00%;0.00%');measure('ForecastAggregate','Lens lower error','VAR s=[Lens signed skill] RETURN IF(s>=0&&!ISBLANK(s),s)','0.00%');measure('ForecastAggregate','Lens higher error','VAR s=[Lens signed skill] RETURN IF(s<0,s)','0.00%')
# DAX uses NOT rather than non-DAX ! operator.
p=md/'tables/ForecastAggregate.tmdl';p.write_text(p.read_text().replace('s>=0&&!ISBLANK(s)','s>=0 && NOT ISBLANK(s)'),encoding='utf-8');new[-2]['expression']=new[-2]['expression'].replace('s>=0&&!ISBLANK(s)','s>=0 && NOT ISBLANK(s)')
fc=addpage('11 Forecast Benchmark Lens',6,[(201,153,1583,239),(201,249,1583,549),(201,559,1583,810)])
text(fc,'title',(204,12,1050,62),[('FORECAST BENCHMARK LENS',28,WHITE,True),('SAME TARGET AND PROTOCOL · FOUR SEPARATE EVALUATION PERSPECTIVES',13,TEAL,True)]);button(fc,'back',(1370,23,205,45),ids[6],'Back to prediction');label(fc,'targetlabel',(204,75,515,24),'TARGET · ALL = PRODUCT HHI');s1=slicer(fc,'target',(204,100,515,42),'ForecastTarget','Target');label(fc,'protlabel',(731,75,650,24),'PROTOCOL · ALL = FIXED RETROSPECTIVE TEST');s2=slicer(fc,'protocol',(731,100,650,42),'ForecastProtocol','Protocol');resetbtn(fc,(1390,100,185,42))
text(fc,'conclusion',(218,164,1330,65),[('OVERALL PREDICTIVE SUCCESS WAS NOT ESTABLISHED',22,AMBER,True),('Signed skill = 1 − M3 MAE / persistence MAE. Positive is lower error; negative is higher error. This is not fragility prediction.',13,MUTED,False)])
v=chart(fc,'signed',(212,260,1358,278),'SkillLens','Lens',[('ForecastAggregate','Lens lower error'),('ForecastAggregate','Lens higher error')],'Skill versus persistence','Four separate lenses · zero is equal MAE · signed percentages',kind='bar');obj(v,'labels')['labelPrecision']=lit(2);obj(v,'dataPoint').clear();obj(v,'legend')['show']=lit(True);obj(v,'categoryAxis')['fontSize']=lit(13);obj(v,'valueAxis').pop('start',None);obj(v,'valueAxis').pop('end',None)
# use native table/matrix with exact archived comparisons in existing primary page; supplementary explanation here.
text(fc,'interpretation',(220,575,1330,202),[('WHY WEIGHTING MATTERS',18,AMBER,True),('Equal entity: each eligible reporting portfolio receives equal weight within a year.',15,WHITE,False),('Origin value: each portfolio is weighted by its origin-year recorded monetary trade value within a year. Each outcome year then receives equal weight.',15,WHITE,False),('The two perspectives are not interchangeable. A positive pairwise result is not overall predictive success. Archived dispositions remain on Page 07.',13,MUTED,False)])
text(fc,'foot',(204,830,1370,55),[('N06 accepted saved evaluations only · no refitting, no new tests · frozen retrospective vintage.',12,MUTED,False)]);wire(fc,[s1,s2],[v]);pos(get(6,'c2706defc5175d3132df'),(880,905,440,82));textset(get(6,'c2706defc5175d3132df'),[('READ THE SIGN',14,AMBER,True),('Positive = lower MAE. R01–05 compare M3 with M2, not persistence.',11,MUTED,False)]);button(ids[6],'openlens',(1330,923,225,50),fc,'Four-lens skill view')
# Dedicated evidence inspector: roomy full qualification, existing selectors and register, provenance details.
evi=addpage('12 Evidence Inspector',7,[(201,153,760,803),(770,153,1583,803)])
text(evi,'title',(204,12,1050,62),[('RESEARCH EVIDENCE INSPECTOR',28,WHITE,True),('READ THE ORIGINAL ACCEPTED RESTRICTIONS AND THEIR PROVENANCE',13,TEAL,True)]);button(evi,'back',(1370,23,205,45),ids[7],'Back to reliability');label(evi,'idlabel',(204,75,600,24),'QUALIFICATION ID');s1=slicer(evi,'id',(204,100,600,42),'Qualifications','ID');label(evi,'familylabel',(816,75,565,24),'RESTRICTION FAMILY');s2=slicer(evi,'family',(816,100,565,42),'Qualifications','Family');resetbtn(evi,(1390,100,185,42))
ix=clone(evi,get(7,'1fdd2c5be44b0f0fc560'),'index',(212,165,535,625));title(ix,'Qualification index','Select one original ID');rd=clone(evi,get(7,'b41801878ce988572b02'),'read',(780,165,790,335));title(rd,'Original accepted restriction','Full text; select a single ID or click a register row');obj(rd,'values')['fontSize']=lit(15);obj(rd,'values')['wordWrap']=lit(True);obj(rd,'columnHeaders')['autoSizeColumnWidth']=lit(False)
text(evi,'provenance',(790,520,770,265),[('FROZEN RESEARCH PROVENANCE',18,AMBER,True),('BACI HS92 202601 · recorded nominal trade · 1995–2024',15,WHITE,False),('Six accepted notebooks · 48 inherited and 8 predictive restrictions',14,WHITE,False),('Final-test review archive SHA-256:',12,MUTED,False),('b695668c708039e3c2f2b993197cc22ad0f38d0ee987f5cef053999773a884f4',10,MUTED,False),('Scientific decisions are archived, not recomputed by report filters.',13,TEAL,False)]);text(evi,'foot',(204,820,1370,64),[('See the packaged metric dictionaries, source registers and validation reports for full evidence traceability.',12,MUTED,False)]);wire(evi,[s1,s2],[ix,rd]);next(x for x in P[evi]['visualInteractions'] if x['source']==ix['name'] and x['target']==rd['name'])['type']='DataFilter';pos(get(7,'8ce226277e29b8ba8779'),(620,169,700,99));button(ids[7],'openevidence',(1330,192,230,52),evi,'Open evidence inspector')
# Report-page hover card: explicit page binding and context guard; no forced fallback to China on missing hover.
measure('Concentration','Hover entity title','IF(HASONEVALUE(Concentration[Label]),SELECTEDVALUE(Concentration[Label]),"Hover one reporting entity")');measure('Concentration','Hover context','IF(HASONEVALUE(Concentration[Label]),FORMAT([Selected Year],"0") & " | " & [Selected Direction] & " | selected scope")')
for n,old,fmt in [('Hover aggregate HHI','Scatter aggregate HHI','0.000'),('Hover product HHI','Scatter product HHI','0.000'),('Hover trade value','Scatter portfolio USD B','$#,##0.00"B"'),('Hover observed partners','Scatter observed partners','0'),('Hover effective partners','Scatter effective partners','0.0')]:measure('Concentration',n,f'IF(HASONEVALUE(Concentration[Label]),[{old}])',fmt)
tip=addpage('TT Concentration Profile',2,[(8,8,512,342)],w=520,h=350);P[tip]['type']='Tooltip';P[tip]['pageBinding']={'name':tip,'type':'Tooltip','parameters':[{'name':uid('tooltip-label'),'fieldExpr':proj('Concentration','Label','Column')['field']}],'acceptsFilterContext':'Default'}
card(tip,'entity',(15,12,490,43),'Concentration','Hover entity title',20,TEAL);card(tip,'context',(15,58,490,34),'Concentration','Hover context',12,MUTED)
for j,(n,cap) in enumerate([('Hover trade value','RECORDED VALUE'),('Hover aggregate HHI','AGGREGATE HHI'),('Hover product HHI','PRODUCT HHI'),('Hover observed partners','OBSERVED PARTNERS'),('Hover effective partners','EFFECTIVE PARTNERS')]):
 x=15+(j%2)*245;y=96+(j//2)*65;label(tip,n+'lbl',(x,y,235,23),cap);card(tip,n,(x,y+24,235,38),'Concentration',n,17,AMBER if j==0 else WHITE)
text(tip,'note',(15,298,490,43),[('N02 · HHI is descriptive concentration, not economic vulnerability.',10,MUTED,False)])
vc(get(2,'22f177cf70f2ab5ce386'),'visualTooltip').update({'show':lit(True),'type':lit('ReportPage'),'section':lit(tip)})
# Every primary page gets calmer decorative chrome; native fallback tooltip fields retained.
for vs in V.values():
 for v in vs.values():
  if v['visual']['visualType'] in ('textbox','card','actionButton'):vc(v,'visualHeader')['show']=lit(False)
# Add optional Deneb Vega-Lite sources, not registered as visuals. The native charts remain the supported first-open baseline.
opt=root/'optional_deneb';opt.mkdir();base={'$schema':'https://vega.github.io/schema/vega-lite/v5.json','data':{'name':'dataset'},'background':'#14283D','config':{'view':{'stroke':None},'axis':{'labelColor':MUTED,'titleColor':WHITE,'gridColor':'#30485D'},'legend':{'labelColor':MUTED,'titleColor':WHITE}},'width':'container','height':'container'}
# use dataset field names matching supplied measures, preserve numeric values; no invented data.
s=copy.deepcopy(base);s['layer']=[{'data':{'values':[{'x':0,'y':0},{'x':1,'y':1}]},'mark':{'type':'line','strokeDash':[5,5],'color':AMBER},'encoding':{'x':{'field':'x','type':'quantitative','scale':{'domain':[0,1]},'title':'Aggregate partner HHI'},'y':{'field':'y','type':'quantitative','scale':{'domain':[0,1]},'title':'Weighted product-market HHI'}}},{'mark':{'type':'circle','color':TEAL,'opacity':0.65},'encoding':{'x':{'field':'Aggregate partner HHI','type':'quantitative','scale':{'domain':[0,1]},'title':'Aggregate partner HHI'},'y':{'field':'Weighted product-market HHI','type':'quantitative','scale':{'domain':[0,1]},'title':'Weighted product-market HHI'},'size':{'field':'Scatter portfolio USD B','type':'quantitative','legend':None},'tooltip':[{'field':'Label','type':'nominal'},{'field':'Aggregate partner HHI','type':'quantitative','format':'.4f'},{'field':'Weighted product-market HHI','type':'quantitative','format':'.4f'},{'field':'Scatter portfolio USD B','type':'quantitative','format':',.2f'}]}}];js(opt/'concentration_equality.vl.json',s)
s=copy.deepcopy(base);s['layer']=[{'mark':{'type':'rule','color':SLATE,'strokeWidth':2},'encoding':{'y':{'field':'ProfileLabel','type':'nominal','title':None},'x':{'field':'Profile entity share','type':'quantitative','axis':{'format':'%'},'scale':{'domain':[0,1]},'title':'Share'},'x2':{'field':'Profile value share'}}},{'transform':[{'fold':['Profile entity share','Profile value share'],'as':['Perspective','Share']}],'mark':{'type':'point','filled':True,'size':110},'encoding':{'y':{'field':'ProfileLabel','type':'nominal','title':None},'x':{'field':'Share','type':'quantitative','axis':{'format':'%'},'scale':{'domain':[0,1]},'title':'Share'},'color':{'field':'Perspective','scale':{'domain':['Profile entity share','Profile value share'],'range':[SLATE,TEAL]}},'tooltip':[{'field':'ProfileLabel'},{'field':'Perspective'},{'field':'Share','format':'.2%'}]}}];js(opt/'structural_dumbbell.vl.json',s)
s=copy.deepcopy(base);s['layer']=[{'mark':{'type':'rule','color':MUTED},'encoding':{'x':{'datum':0}}},{'mark':{'type':'bar','cornerRadiusEnd':3},'encoding':{'y':{'field':'Lens','type':'nominal','sort':None,'title':None},'x':{'field':'Lens signed skill','type':'quantitative','axis':{'format':'%'},'title':'Skill vs persistence'},'color':{'condition':{'test':'datum["Lens signed skill"] < 0','value':CORAL},'value':TEAL},'tooltip':[{'field':'Lens'},{'field':'Lens signed skill','format':'.2%'}]}}];js(opt/'forecast_diverging.vl.json',s)
# Radial representation uses only accepted top partner shares, no geography. rank-based fixed radial nodes in Vega (not physical routes).
s={'$schema':'https://vega.github.io/schema/vega/v5.json','width':600,'height':440,'padding':10,'background':'#14283D','data':[{'name':'dataset'},{'name':'partners','source':'dataset','transform':[{'type':'filter','expr':'isValid(datum["Share of full focal portfolio"]) && datum["Share of full focal portfolio"] > 0'},{'type':'window','sort':{'field':['Share of full focal portfolio','Label'],'order':['descending','ascending']},'ops':['row_number'],'as':['rank']},{'type':'filter','expr':'datum.rank <= 8'},{'type':'formula','as':'angle','expr':'(datum.rank-1)*2*PI/8 - PI/2'},{'type':'formula','as':'x','expr':'width/2 + 145*cos(datum.angle)'},{'type':'formula','as':'y','expr':'height/2 + 145*sin(datum.angle)'}]}],'scales':[{'name':'lineWidth','type':'sqrt','domain':{'data':'partners','field':'Share of full focal portfolio'},'range':[1,12],'zero':True}],'marks':[{'type':'rule','from':{'data':'partners'},'encode':{'enter':{'x':{'signal':'width/2'},'y':{'signal':'height/2'},'x2':{'field':'x'},'y2':{'field':'y'},'stroke':{'value':TEAL},'strokeOpacity':{'value':0.65},'strokeWidth':{'scale':'lineWidth','field':'Share of full focal portfolio'},'tooltip':{'signal':'{partner:datum.Label, share:format(datum["Share of full focal portfolio"],".2%")}'}}}},{'type':'symbol','from':{'data':'partners'},'encode':{'enter':{'x':{'field':'x'},'y':{'field':'y'},'size':{'value':180},'fill':{'value':SLATE}}}},{'type':'text','from':{'data':'partners'},'encode':{'enter':{'x':{'field':'x'},'y':{'field':'y'},'dy':{'value':-13},'align':{'value':'center'},'fill':{'value':WHITE},'fontSize':{'value':11},'text':{'signal':'datum.Label + " · " + format(datum["Share of full focal portfolio"],".2%")'}}}},{'type':'symbol','encode':{'enter':{'x':{'signal':'width/2'},'y':{'signal':'height/2'},'size':{'value':1700},'fill':{'value':AMBER}}}},{'type':'text','encode':{'enter':{'x':{'signal':'width/2'},'y':{'signal':'height/2'},'align':{'value':'center'},'baseline':{'value':'middle'},'text':{'value':'FOCAL'},'fill':{'value':CANVAS},'fontWeight':{'value':'bold'}}}}]};js(opt/'bilateral_radial.vega.json',s)
(opt/'README.md').write_text('''# Optional Deneb prototypes (not installed or Desktop-tested)\nUse Deneb from the approved AppSource catalog if your Desktop settings permit it. Keep the native visuals in this package. Create a separate test copy and bind exactly the following fields before pasting each spec.\n\n- Concentration equality: Concentration[Label], [Aggregate partner HHI], [Weighted product-market HHI], [Scatter portfolio USD B]. Use Page 03 filters, no arbitrary HHI aggregation.\n- Structural dumbbell: Structural[ProfileLabel], [Profile entity share], [Profile value share]. Keep archived scope controls.\n- Forecast diverging: SkillLens[Lens], [Lens signed skill] from the benchmark lens.\n- Bilateral radial (Vega, not Vega-Lite): Partner[Label], [Explorer top share] renamed for this visual to Share of full focal portfolio. It shows selected leading relationships; radial positions are schematic, not geographical or shipping routes.\n\nThese authored specs are optional prototypes, not installed PBIR custom visual packages. Cross-filtering, external visual policy, hover and exact field labels require local verification. Do not publish a custom visual without acceptance.\n''',encoding='utf-8')
# Package source and outputs.
p=md/'expressions.tmdl';p.write_text(p.read_text().replace('TradeFragility_PBI_Complete_V3_Final',root.name),encoding='utf-8');js(report,R);js(pd/'pages.json',meta)
for i,vs in V.items():
 js(pd/i/'page.json',P[i]);
 for vid,v in vs.items():js(pd/i/'visuals'/vid/'visual.json',v)
js(root/'validation/v4_changes.json',{'base_sha256':sha(source.read_bytes()),'new_measures':new,'new_pages':[P[i]['displayName'] for i in meta['pageOrder'][8:]],'native_tooltip':'one concentration hover page; local test required','optional_deneb':'four specs not installed','maps':'deferred; no verified historical geocodes','primary_interaction_preservation':True,'desktop_pending':True})
print('built',len(V),'pages',sum(map(len,V.values())),'visuals',len(new),'new measures')
# Final refinements after initial static readback: keep the same proven M Import template for the four-row presentation selector.
with (root/'dashboard_data/SkillLens.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.writer(f);w.writerow(['Lens','Ordinal']);w.writerows(rows)
p=md/'tables/SkillLens.tmdl';s=p.read_text();s=s.replace('sourceColumn: [Lens]','sourceColumn: Lens').replace('sourceColumn: [Ordinal]','sourceColumn: Ordinal');s=s[:s.index('\n\tpartition ')] + '''
	partition SkillLens = m
		mode: import
		source =
				let
					Source = Csv.Document(File.Contents(DataRoot & "\\SkillLens.csv"), [Delimiter=",", Columns=2, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
					Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
					Typed = Table.TransformColumnTypes(Headers, {{"Lens", type text}, {"Ordinal", Int64.Type}}, "en-US")
				in
					Typed

	annotation PBI_ResultType = Table
''';p.write_text(s,encoding='utf-8');p=md/'model.tmdl';s=p.read_text();s=re.sub(r'annotation PBI_QueryOrder = (\[.*?\])',lambda m:'annotation PBI_QueryOrder = '+json.dumps(json.loads(m.group(1))+['SkillLens']),s);p.write_text(s,encoding='utf-8')
# Fixed shared axes for comparable HHI trajectories; explicit labels for signed benchmark bars.
for vv in V[lab].values():
 if vv['visual']['visualType']=='lineChart':obj(vv,'valueAxis').update({'start':lit(0),'end':lit(1)})
for vv in V[fc].values():
 if vv['visual']['visualType']=='clusteredBarChart':
  # Both series named by sign; native palette may differ from intended colors, but sign/zero are unambiguous.
  for pp in vv['visual']['query']['queryState']['Y']['projections']:pp['nativeQueryRef']='Lower MAE (+)' if pp['field']['Measure']['Property']=='Lens lower error' else 'Higher MAE (−)'
# More useful bilateral insight. Only observed years are included; absent records are never silently zero-filled.
measure('Pair','Relationship history summary','VAR h=FILTER(ADDCOLUMNS(ALL(DimYear[Year]),"ObservedValue",VAR yr=DimYear[Year] RETURN CALCULATE([Explorer history],REMOVEFILTERS(DimYear),DimYear[Year]=yr)),NOT ISBLANK([ObservedValue])) VAR peak=MAXX(h,[ObservedValue]) VAR peakyr=MINX(FILTER(h,[ObservedValue]=peak),DimYear[Year]) RETURN IF(COUNTROWS(h)=0,"No observed annual values on this selection",FORMAT(COUNTROWS(h),"0") & " observed years | Peak " & FORMAT(peakyr,"0") & ": $" & FORMAT(peak,"#,##0.00") & "B")',desc='Descriptive peak and count from saved bilateral summaries. Full history, selected focal/counterpart/role; first year wins exact peak ties.')
textset(get(1,'8186d09ff8fbfc296b9a'),[('RELATIONSHIP INTELLIGENCE',16,AMBER,True)]);pos(get(1,'8186d09ff8fbfc296b9a'),(920,650,640,32));pos(get(1,'7d677d0cee76e0f6a953'),(920,685,640,40));obj(get(1,'7d677d0cee76e0f6a953'),'labels')['fontSize']=lit(13);pos(get(1,'a2a45d6a87fef710fe82'),(920,730,640,42));obj(get(1,'a2a45d6a87fef710fe82'),'labels')['fontSize']=lit(12);hist=card(ids[1],'history-summary',(920,775,640,47),'Pair','Relationship history summary',13,WHITE);vc(hist,'visualHeader')['show']=lit(False)
for v in V[ids[1]].values():
 if v['name']==hist['name'] or v['visual']['visualType'] in ('actionButton','textbox'):continue
 P[ids[1]]['visualInteractions'] += [{'source':v['name'],'target':hist['name'],'type':'DataFilter' if v['visual']['visualType']=='slicer' or v['name']=='f3a6f6b5ff0d570a589e' else 'NoFilter'},{'source':hist['name'],'target':v['name'],'type':'NoFilter'}]
# Provenance card no longer squeezes the entire fingerprint; full text is in evidence inspector and packaged register.
textset(get(7,'8ce226277e29b8ba8779'),[('FROZEN RESEARCH FOUNDATION',17,TEAL,True),('BACI HS92 202601 · 1995–2024 · 6 accepted notebooks',13,WHITE,False),('Test archive: b695668c…884f4 · full SHA-256 in inspector',11,MUTED,False)])
# Detail pages cloned from taller primary canvases keep full footer art and correctly aligned nav icons.
for i,src in [(fc,6),(evi,7)]:
 p=res/('Canvas_'+i+'.png');im=Image.open(p).convert('RGB');old=Image.open(res/f'Canvas_{src+1:02}.png').convert('RGB');im.paste(old.crop((0,old.height-295,184,old.height)),(0,605));im.save(p,optimize=True)
# Explicit context on tooltip; do not pretend this is a causal or invariant-territory profile.
p=md/'tables/Concentration.tmdl';s=p.read_text().replace('FORMAT([Selected Year],"0") & " | " & [Selected Direction] & " | selected scope"','FORMAT([Selected Year],"0") & " | " & [Selected Direction] & " | " & IF(ISFILTERED(ScopeChoice[Scope]),SELECTEDVALUE(ScopeChoice[Scope]),"full")');p.write_text(s,encoding='utf-8')
for m in new:
 if m['measure']=='Hover context':m['expression']=m['expression'].replace('FORMAT([Selected Year],"0") & " | " & [Selected Direction] & " | selected scope"','FORMAT([Selected Year],"0") & " | " & [Selected Direction] & " | " & IF(ISFILTERED(ScopeChoice[Scope]),SELECTEDVALUE(ScopeChoice[Scope]),"full")')
# Fix U+2212 in custom format strings to the standard ASCII format pattern.
for t in ['Concentration','ForecastAggregate']:
 p=md/'tables'/f'{t}.tmdl';s=p.read_text().replace('formatString: 0.000;−0.000;0.000','formatString: 0.000;-0.000;0.000').replace('formatString: 0.00%;−0.00%;0.00%','formatString: 0.00%;-0.00%;0.00%');p.write_text(s,encoding='utf-8')
for m in new:
 if m['format']:m['format']=m['format'].replace('−','-')
# Save original tooltip-only native definition for troubleshooting without touching accepted data.
js(root/'validation/Native_Concentration_Tooltip_Fallback.json',original[ids[2]]['22f177cf70f2ab5ce386'])
for i,vs in V.items():
 js(pd/i/'page.json',P[i])
 for vid,v in vs.items():js(pd/i/'visuals'/vid/'visual.json',v)
changes=load(root/'validation/v4_changes.json');changes['new_measures']=new;changes['new_presentation_table']='SkillLens, 4 categorical rows, no empirical source changes';changes['bilateral_history_summary']='Observed years and peak from existing historical pair summaries';js(root/'validation/v4_changes.json',changes)
print('final V4',len(V),'pages',sum(map(len,V.values())),'visuals',len(new),'new measures')
