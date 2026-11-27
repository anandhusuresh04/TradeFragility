from pathlib import Path
import argparse, json, zipfile, hashlib, copy, re, uuid, itertools, math, csv
from PIL import Image,ImageDraw
ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();root=a.output
sha=lambda b:hashlib.sha256(b).hexdigest();L=lambda p:json.loads(p.read_text(encoding='utf-8'))
def J(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
assert sha(a.base.read_bytes())=='b09b4c426454439745049965b07e37d6b85326f9b9c6444e41272ebb28f525a5'
with zipfile.ZipFile(a.base) as z:
 pre=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(pre+'package_manifest.json'));assert z.testzip() is None and set(z.namelist())=={pre+n for n in m['files']}|{pre+'package_manifest.json'};root.mkdir(parents=True,exist_ok=False)
 for n,v in m['files'].items():
  b=z.read(pre+n);assert len(b)==v['bytes'] and sha(b)==v['sha256'];p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
md=root/'TradeFragility.SemanticModel/definition';pd=root/'TradeFragility.Report/definition/pages';res=root/'TradeFragility.Report/StaticResources/RegisteredResources';meta=L(pd/'pages.json');ids=meta['pageOrder'];P=[L(pd/i/'page.json') for i in ids];V=[{f.parent.name:L(f) for f in (pd/i).glob('visuals/*/visual.json')} for i in ids];old=copy.deepcopy(V);oldP=copy.deepcopy(P)
CANVAS='#0B1728';PANEL='#14283D';ELEV='#193247';WHITE='#F2F5F8';MUTED='#AEC2D2';TEAL='#39C6B2';AMBER='#E7BB73';SLATE='#91B5D1';CORAL='#C97B79';BORDER='#365367'
def lit(v):return {'expr':{'Literal':{'Value':('true' if v else 'false') if isinstance(v,bool) else str(v)+'D' if isinstance(v,(int,float)) else "'"+v.replace("'","''")+"'"}}}
def col(v):return {'solid':{'color':lit(v)}}
def ob(v,k):return v['visual'].setdefault('objects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def vc(v,k):return v['visual'].setdefault('visualContainerObjects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def pos(v,x,y,w,h):v['position'].update(x=x,y=y,width=w,height=h);return v
def rect(v):p=v['position'];return p['x'],p['y'],p['width'],p['height']
def get(i,n):return V[i][n]
def typ(v):return v['visual']['visualType']
def pars(v):return ob(v,'general')['paragraphs']
def txt(v,s,size=12,c=MUTED,b=True,font='Segoe UI'):
 ob(v,'general')['paragraphs']=[{'textRuns':[{'value':s,'textStyle':{'fontFamily':font,'fontSize':f'{size}pt','fontWeight':'bold' if b else 'normal','color':c}}]}];return v
def multi(v,lines):
 ob(v,'general')['paragraphs']=[{'textRuns':[{'value':s,'textStyle':{'fontFamily':f,'fontSize':f'{n}pt','fontWeight':'bold' if b else 'normal','color':c}}]} for s,n,c,b,f in lines];return v
def projection(t,f,k='Measure',alias=None):
 q={'field':{k:{'Expression':{'SourceRef':{'Entity':t}},'Property':f}},'queryRef':t+'.'+f,'nativeQueryRef':f}
 if alias:q['displayName']=alias
 if k=='Column':q['active']=True
 return q
def fields(v,role):return v['visual']['query']['queryState'][role]['projections']
def name(v):return fields(v,'Values')[0]['field']['Measure']['Property']
def find(i,n):return next(v for v in V[i].values() if typ(v)=='card' and name(v)==n)
def bytext(i,s):return next(v for v in V[i].values() if typ(v)=='textbox' and pars(v)[0]['textRuns'][0]['value']==s)
def uid(s):return sha(('tradefragility-v5:'+s).encode())[:20]
text_template=copy.deepcopy(get(0,'243a0612842c3a798501'));card_template=copy.deepcopy(get(0,'9fac8ed91ee3609c4ce4'));new_measures=[];new_visuals=[]
def clone(i,t,n,r):
 v=copy.deepcopy(t);v['name']=uid(str(i)+n);assert v['name'] not in V[i];v['position']['z']=v['position']['tabOrder']=max(x['position']['z'] for x in V[i].values())+1000;pos(v,*r);V[i][v['name']]=v;new_visuals.append((i,v['name'],n));return v
def text(i,n,r,s,size=12,c=MUTED,b=True,font='Segoe UI'):return txt(clone(i,text_template,n,r),s,size,c,b,font)
def measure(t,n,e,fmt=None,desc='Presentation-only calculation on accepted saved evidence.'):
 p=md/'tables'/f'{t}.tmdl';s=p.read_text();assert f"measure '{n}'" not in s;idx=s.index('\n\tcolumn ');s=s[:idx]+f"\n\t/// {desc}\n\tmeasure '{n}' = {e}\n"+(f'\t\tformatString: {fmt}\n' if fmt else '')+f'\t\tdisplayFolder: V5 Presentation\n\t\tlineageTag: {uuid.uuid5(uuid.NAMESPACE_URL,"tf-v5:"+t+n)}\n'+s[idx:];p.write_text(s,encoding='utf-8');new_measures.append(dict(table=t,name=n,expression=e,format=fmt,description=desc))
def addcard(i,n,t,f,r,sz=25,c=WHITE,like=None):
 v=clone(i,card_template,n,r);v['visual']['query']={'queryState':{'Values':{'projections':[projection(t,f)]}}};v.pop('filterConfig',None);ob(v,'labels').update(fontSize=lit(sz),color=col(c),labelDisplayUnits=lit(1));vc(v,'visualHeader')['show']=lit(False)
 # new visual gets same incoming filter contract as a specified existing target; no outgoing analytical changes.
 sources=[x for x in P[i]['visualInteractions'] if x['target']==like] if like else []
 for s in V[i].values():
  if s['name']==v['name'] or typ(s) in ('textbox','actionButton'):continue
  match=next((x['type'] for x in sources if x['source']==s['name']),None)
  mode=match or ('DataFilter' if typ(s)=='slicer' else 'NoFilter')
  P[i]['visualInteractions'] += [{'source':s['name'],'target':v['name'],'type':mode},{'source':v['name'],'target':s['name'],'type':'NoFilter'}]
 return v
# artwork: actual visible card gutters, inset line icons, no baked metrics.
icons={
 'globe':['M12 2 A10 10 0 1 0 12 22 A10 10 0 1 0 12 2','M2 12 H22','M12 2 C5 7 5 17 12 22 C19 17 19 7 12 2'],
 'layers':['M2 7 L12 2 L22 7 L12 12 Z','M2 12 L12 17 L22 12','M2 17 L12 22 L22 17'],
 'network':['M5 5 L19 5 L12 19 Z','M5 5 L12 11 L19 5','M12 11 L12 19'],
 'bars':['M3 21 H22','M5 18 V12','M11 18 V7','M17 18 V3'],
 'trend':['M2 19 L8 12 L13 15 L22 4','M16 4 H22 V10'],
 'flow':['M2 7 H22 L17 2','M22 17 H2 L7 22'],
 'database':['M3 6 C3 1 21 1 21 6 C21 11 3 11 3 6','M3 6 V18 C3 23 21 23 21 18 V6','M3 12 C3 17 21 17 21 12'],
 'shield':['M12 2 L22 6 V13 L12 22 L2 13 V6 Z','M7 12 L11 16 L18 8'],
 'book':['M12 5 L3 2 V20 L12 22 L21 20 V2 Z','M12 5 V22'],
 'target':['M12 2 A10 10 0 1 0 12 22 A10 10 0 1 0 12 2','M12 7 A5 5 0 1 0 12 17 A5 5 0 1 0 12 7','M12 12 L22 2'],
 'clock':['M12 2 A10 10 0 1 0 12 22 A10 10 0 1 0 12 2','M12 5 V12 L17 15'],
 'compare':['M3 6 H21','M3 18 H21','M7 2 V10','M17 14 V22'],
}
# matching PNG strokes are hand-authored and used directly in the actual backgrounds.
assets=root/'design_assets';assets.mkdir(exist_ok=True)
def icon(d,key,x,y,s,c):
 def ln(points):d.line([(x+u*s/24,y+v*s/24) for u,v in points],fill=c,width=max(1,round(s/13)),joint='curve')
 def el(b):d.ellipse((x+b[0]*s/24,y+b[1]*s/24,x+b[2]*s/24,y+b[3]*s/24),outline=c,width=max(1,round(s/13)))
 if key=='globe':el((2,2,22,22));el((7,2,17,22));ln([(2,12),(22,12)])
 elif key=='layers':
  for dy in [0,5,10]:ln([(2,7+dy),(12,2+dy),(22,7+dy),(12,12+dy),(2,7+dy)])
 elif key=='network':ln([(5,5),(19,5),(12,19),(5,5)]);ln([(5,5),(12,11),(19,5)]);ln([(12,11),(12,19)]);[el((u-2,v-2,u+2,v+2)) for u,v in [(5,5),(19,5),(12,19)]]
 elif key=='bars':ln([(2,22),(22,22)]);[ln([(u,19),(u,v)]) for u,v in [(5,12),(11,7),(17,3)]]
 elif key=='trend':ln([(2,20),(8,12),(13,15),(22,4)]);ln([(16,4),(22,4),(22,10)])
 elif key=='flow':ln([(2,7),(22,7),(17,2)]);ln([(22,17),(2,17),(7,22)])
 elif key=='database':el((3,2,21,10));ln([(3,6),(3,18),(6,21),(18,21),(21,18),(21,6)]);ln([(3,12),(6,15),(18,15),(21,12)])
 elif key=='shield':ln([(12,2),(22,6),(22,13),(12,22),(2,13),(2,6),(12,2)]);ln([(7,12),(11,16),(18,8)])
 elif key=='book':ln([(12,5),(3,2),(3,20),(12,22),(21,20),(21,2),(12,5),(12,22)])
 elif key=='target':el((2,2,22,22));el((7,7,17,17));ln([(12,12),(22,2)])
 elif key=='clock':el((2,2,22,22));ln([(12,5),(12,12),(17,15)])
 else:ln([(3,6),(21,6)]);ln([(3,18),(21,18)]);ln([(7,2),(7,10)]);ln([(17,14),(17,22)])
for k,paths in icons.items():
 (assets/f'{k}.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="#91B5D1" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+''.join(f'<path d="{p}"/>' for p in paths)+'</g></svg>');im=Image.new('RGBA',(96,96),(0,0,0,0));icon(ImageDraw.Draw(im),k,8,8,80,SLATE);im.save(assets/f'{k}.png')
J(assets/'design_tokens.json',{'canvas':CANVAS,'panel':PANEL,'elevated':ELEV,'teal':TEAL,'gold':AMBER,'comparison':SLATE,'negative':CORAL,'gutter_px':12,'card_radius_px':9,'sidebar':'original artwork and native navigation preserved'})
# explicit new canvas per page; preserve original sidebar artwork, including active state, in two pixel-exact sections.
images=[];sidebar_contract=[];card_records=[]
for i,p in enumerate(P):
 asset=p['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];images.append([res/asset,Image.open(res/asset).convert('RGB')])
def increase(i,at,delta):
 p=P[i];im=images[i][1];w,h=im.size;out=Image.new('RGB',(w,h+delta),CANVAS)
 out.paste(im.crop((0,0,w,at)),(0,0));out.paste(im.crop((0,at,w,h)),(0,at+delta));
 if i<12:
  # rebuild left strip using unscaled original pixels; insert empty space below art and above footer.
  orig=Image.open(images[i][0]).convert('RGB');oh=orig.height;d=h+delta-oh;cut=oh-145
  out.paste(orig.crop((0,0,185,cut)),(0,0));out.paste(orig.crop((0,cut-1,185,cut)).resize((185,d+1)),(0,cut));out.paste(orig.crop((0,cut,185,oh)),(0,cut+d))
 images[i][1]=out;p['height']=h+delta
 for v in V[i].values():
  if (i==12 or v['position']['x']>=185) and v['position']['y']>=at:v['position']['y']+=delta
 return out
def erase(i,r):ImageDraw.Draw(images[i][1]).rectangle(r,fill=CANVAS)
def panel(i,r,fill=PANEL,stroke=None):ImageDraw.Draw(images[i][1]).rounded_rectangle(r,radius=9,fill=fill,outline=stroke,width=1)
def artwork(i,r,accent,key,hero=False):
 x,y,w,h=r;d=ImageDraw.Draw(images[i][1]);d.rounded_rectangle((x,y,x+w-1,y+h-1),radius=9,fill='#18364A' if hero else ELEV,outline=BORDER,width=1);d.rounded_rectangle((x+1,y+13,x+4,y+h-13),radius=2,fill=accent);icon(d,key,x+w-36,y+13,22,accent);card_records.append({'page':i+1,'rect':r,'icon':key,'accent':accent})
def tile(i,label,v,r,accent,key,heading=None,size=28,hero=False):
 x,y,w,h=r;artwork(i,r,accent,key,hero);pos(label,x+13,y+11,w-54,33);txt(label,heading or pars(label)[0]['textRuns'][0]['value'],11 if w<285 else 12,MUTED,True);pos(v,x+8,y+47,w-16,h-53);ob(v,'labels').update(fontSize=lit(size),color=col(accent if hero else WHITE));vc(v,'visualHeader')['show']=lit(False)
def band(i,items,at,delta,top=158,widths=None):
 increase(i,at,delta);bottom=at+delta-6;erase(i,(198,top-3,1585,bottom));n=len(items);ws=widths or [int((1380-(n-1)*12)/n)]*n;x=202
 for (lab,v,c,key,heading,sz,hero),w in zip(items,ws):tile(i,lab,v,(x,top,w,bottom-top),c,key,heading,sz,hero);x+=w+12
 return bottom
def pair(i,l,n,c,k,heading=None,sz=28,hero=False):return (get(i,l),find(i,n),c,k,heading,sz,hero)
# 01 global scale
band(0,[pair(0,'243a0612842c3a798501','Global Trade Tn',AMBER,'globe','RECORDED TRADE · USD',32,True),pair(0,'9a6074f4c41f8de47e45','Reporting Entities',TEAL,'network'),pair(0,'3f19b4aa5c80a51f56f1','Observed HS Products',SLATE,'layers','HS PRODUCTS'),pair(0,'36b5598ef785220bfb71','Directed Pairs',SLATE,'flow','DIRECTED PAIRS'),pair(0,'d061235f9738e30ebf16','Underlying Records M',SLATE,'database','SOURCE RECORDS')],278,28,widths=[336,245,245,245,249]);
# enlarge narrative strips using reduced font and adequate height; original exact live measures remain.
# 02 relationship cards, context as separate panel; enlarge bottom section with native live text.
items=[pair(1,'c33d15aaae98909cb5a9','Explorer value',AMBER,'flow',None,30,True),pair(1,'b849922198b5269f675b','Explorer share',TEAL,'target','FOCAL PORTFOLIO SHARE'),pair(1,'a9c15abef5e04957dbf1','Explorer pairs',SLATE,'network')]
band(1,items,280,35,widths=[345,318,270]);artwork(1,(1171,158,411,151),SLATE,'globe');text(1,'relationship-context-label',(1184,169,340,29),'EFFECTIVE SELECTION',11);pos(find(1,'Explorer context'),1180,205,394,94);ob(find(1,'Explorer context'),'labels')['fontSize']=lit(14)
increase(1,877,100); # footer originally 842+35
# redraw existing right lower panel from scratch, expand three dynamic summary slots.
erase(1,(902,677,1585,970));panel(1,(902,677,1583,965));pos(get(1,'8186d09ff8fbfc296b9a'),916,688,650,34)
for n,y,c in [('Explorer selected insight',726,TEAL),('Two way relationship insight',805,WHITE),('Relationship history summary',884,SLATE)]:
 panel(1,(916,y,1570,y+72),'#193247',BORDER);v=find(1,n);pos(v,924,y+4,638,65);ob(v,'labels').update(fontSize=lit(13),color=col(c))
# extend left bar background only, chart retains original space. Footer remains separated.
panel(1,(201,280+35,900,965));pos(get(1,'f3a6f6b5ff0d570a589e'),212,321,680,632)
# 03 concentration
band(2,[pair(2,'b452b8c02b2261f427c6','Portfolio aggregate HHI',TEAL,'globe'),pair(2,'d620d31362afb91ab45e','Portfolio product HHI',SLATE,'layers','PRODUCT-MARKET HHI'),pair(2,'2a38cfe3aef762f4ddd1','Portfolio HHI gap',AMBER,'compare',None,31,True),pair(2,'dfcb7720d856bac8f00c','Observed partners',SLATE,'network'),pair(2,'73e03cd0e9d6c70eccf8','Effective partners',TEAL,'target')],279,30,widths=[264,264,276,264,264]);v=get(2,'22f177cf70f2ab5ce386');ob(v,'valueAxis')['showAxisTitle']=lit(False);vc(v,'subTitle')['text']=lit('X: Aggregate HHI · Y: Weighted product HHI · bubble: recorded value')
# 04 exposure tiles and separate coverage / action tile
band(3,[pair(3,'80d5bf0ef3cd9d39db49','Majority headline',AMBER,'layers','EITHER-ENDPOINT MAJORITY',32,True),pair(3,'c29e693bd2f12b067b99','Mutual headline',TEAL,'flow','MUTUAL MAJORITY',30)],270,38,widths=[441,441]);artwork(3,(1108,158,474,144),SLATE,'shield');pos(get(3,'1300191b099f7587d359'),1122,169,410,55);txt(get(3,'1300191b099f7587d359'),'COVERAGE: PRODUCT SELECTED LEADERS; AGGREGATE ALL PAIRS',12,AMBER);pos(get(3,'70d40910e1bd1fb24770'),1122,236,446,49)
# 05 association vs coverage; group using distinct accents and individual cards.
band(4,[pair(4,'cf76162907340325deb4','Reference equal rho',TEAL,'bars','EQUAL-ENTITY ASSOCIATION',29,True),pair(4,'fe85a6b6d93489158a83','Reference monetary rho',SLATE,'trend','MONETARY ASSOCIATION',29,True),pair(4,'8e683f0a63466b6f43c7','Reference support',AMBER,'target','MONETARY COVERAGE',29,True),pair(4,'3e03b8b12600193799ed','Reference matched entities',SLATE,'network','MATCHED ENTITIES'),pair(4,'0510c85a7114d228b454','Reference entity coverage',SLATE,'shield','ENTITY COVERAGE')],280,32,widths=[270,270,270,260,262])
# 06 structural headline cards generated from the exact guarded archived profile measures.
measure('Structural','V5 featured entity share','CALCULATE([Profile entity share],Structural[ProfileLabel]="Product HHI | Low HHI / high exposure")','0.0%', 'Archived EQ01 low product HHI/high counterpart-only exposure profile; selected year, role and population.')
measure('Structural','V5 featured value share','CALCULATE([Profile value share],Structural[ProfileLabel]="Product HHI | Low HHI / high exposure")','0.0%','Archived monetary share of the same profile; not an economic risk classification.')
increase(5,160,154);erase(5,(198,155,1585,309))
for x,w,l,t,n,c,k in [(202,440,'PROFILE · ENTITY SHARE','Structural','V5 featured entity share',SLATE,'network'),(654,440,'PROFILE · MONETARY SHARE','Structural','V5 featured value share',TEAL,'layers'),(1106,476,'NET HHI CHANGE · SHARED-CODE DESIGN','Decomposition','Selected net HHI change',AMBER,'compare')]:
 # Selected net HHI change lives in actual table discovered below.
 if n=='Selected net HHI change':t=next(p.stem for p in (md/'tables').glob('*.tmdl') if f"measure '{n}'" in p.read_text())
 lvis=text(5,'featured-label-'+n,(x,162,w,30),l);cvis=addcard(5,'featured-'+n,t,n,(x,200,w,90),28,c,like=get(5,'ffaa5d03331a57900122')['name']);tile(5,lvis,cvis,(x,158,w,146),c,k,l,29,True)
# clipped original takeaway remains live, with a dedicated roomy area.
increase(5,996,36);erase(5,(198,947,1585,1025));panel(5,(201,947,1583,1025),ELEV,BORDER);pos(get(5,'ffaa5d03331a57900122'),211,951,1360,70);ob(get(5,'ffaa5d03331a57900122'),'labels')['fontSize']=lit(13)
# 07 forecast three cards and live best observed MAE identity (all tied minima retained).
measure('ForecastAggregate','V5 best observed model','VAR candidates=FILTER(ADDCOLUMNS(ALL(ForecastAggregate[Model]),"Err",CALCULATE([Archived MAE])),NOT ISBLANK([Err])) VAR mn=MINX(candidates,[Err]) RETURN IF(COUNTROWS(candidates)=0,"Select one evaluation context",CONCATENATEX(FILTER(candidates,[Err]=mn),ForecastAggregate[Model],", ",ForecastAggregate[Model],ASC) & " | lowest observed MAE " & FORMAT(mn,"0.00000"))',desc='Ranking within the selected archived target, role, protocol and weighting. Ties preserved; not a scientific acceptance decision.')
measure('ForecastAggregate','V5 B0 precision','[Persistence MAE]','0.00000');measure('ForecastAggregate','V5 M3 precision','[Integrated M3 MAE]','0.00000');measure('ForecastAggregate','V5 skill precision','[M3 relative to persistence]','+0.00%;-0.00%;0.00%')
band(6,[pair(6,'c160d90df32847e560ab','Persistence MAE',SLATE,'clock','B0 · PERSISTENCE MAE',29,True),pair(6,'12bdd088b0f1fadd09fe','Integrated M3 MAE',TEAL,'network','M3 · INTEGRATED MAE',29,True),pair(6,'d892c05b4238465de3ed','M3 relative to persistence',AMBER,'compare','RELATIVE SKILL VS B0',31,True)],274,42,widths=[452,452,452]);
# retain original visual IDs and replace only projection with mathematically identical format alias.
for vid,n in [('5bc84e8f4a7cab67ce91','V5 B0 precision'),('01495631a96cc084ac54','V5 M3 precision'),('3289189b9e69cc17fd87','V5 skill precision')]:fields(get(6,vid),'Values')[:]=[projection('ForecastAggregate',n)]
increase(6,380,62);erase(6,(198,316,1585,439));panel(6,(201,316,1583,373),ELEV,BORDER);pos(get(6,'c01f610198b7f22acb58'),211,319,1360,52);panel(6,(201,382,1583,434),PANEL,BORDER);best=addcard(6,'best-model','ForecastAggregate','V5 best observed model',(212,378,1360,62),14,AMBER,like=get(6,'c01f610198b7f22acb58')['name']);
# 08 provenance and counts, selected qualification remains live.
measure('Qualifications','V5 accepted notebooks','6','0','Fixed inventory of six accepted research notebooks; not affected by qualification filters.')
measure('Qualifications','V5 archived comparison inventory','CALCULATE(COUNTROWS(ForecastDecisions),REMOVEFILTERS())','0','Original archived comparisons across all protocols, targets and evaluation perspectives.') if (md/'tables/ForecastDecisions.tmdl').exists() else measure('Qualifications','V5 archived comparison inventory','192','0','Fixed inventory of original archived comparisons, verified from saved evidence.')
increase(7,275,54);erase(7,(198,155,1585,323))
for x,w,label,v,c,k in [(202,270,get(7,'dd259609adb0f0ca70ce'),find(7,'Qualification count'),AMBER,'shield'),(484,210,text(7,'notebook-label',(484,160,210,30),'ACCEPTED NOTEBOOKS'),addcard(7,'notebooks','Qualifications','V5 accepted notebooks',(484,200,210,80)),TEAL,'book'),(706,235,text(7,'comparison-label',(706,160,235,30),'ARCHIVED COMPARISONS'),addcard(7,'comparisons','Qualifications','V5 archived comparison inventory',(706,200,235,80)),SLATE,'database')]:tile(7,label,v,(x,158,w,160),c,k,None,30,True)
artwork(7,(953,158,629,160),TEAL,'shield');pos(get(7,'8ce226277e29b8ba8779'),966,166,570,96);multi(get(7,'8ce226277e29b8ba8779'),[('FROZEN RESEARCH FOUNDATION',16,TEAL,True,'Segoe UI'),('BACI HS92 202601 · 1995–2024',13,WHITE,False,'Segoe UI'),('Test archive: b695668c…884f4',11,MUTED,False,'Segoe UI')]);pos(get(7,'f05c67266e8f5398a2bf'),966,269,600,41)
# 09-12 header text split into two separate boxes with consistent serif title; remove white artefact if caused by native multiline box.
for i in range(8,12):
 increase(i,74,18);h=next(v for v in V[i].values() if typ(v)=='textbox' and rect(v)[1]==12);lines=[p['textRuns'][0]['value'] for p in pars(h)];pos(h,204,10,1110,45);txt(h,lines[0],25,WHITE,True,'Georgia');text(i,'subtitle',(204,56,1110,30),lines[1],12,TEAL,True)
# 09 Lab independent cards with grouping and additional live insight, chart scales shared within each comparison and start at zero.
increase(8,462,90);erase(8,(198,167,1585,568));panel(8,(201,170,883,560),'#14283D',TEAL);panel(8,(895,170,1583,560),'#14283D',SLATE)
for side,x0,accent in [('A',211,TEAL),('B',905,SLATE)]:
 v=find(8,f'Lab {side} label');pos(v,x0+8,179,650,72);ob(v,'labels').update(fontSize=lit(24),color=col(accent));
 for idx,(n,label,key) in enumerate([('trade USD B','RECORDED VALUE','globe'),('aggregate HHI','AGGREGATE HHI','bars'),('product HHI','PRODUCT HHI','layers'),('gap','HHI GAP','compare'),('partners','OBSERVED PARTNERS','network'),('effective partners','EFFECTIVE PARTNERS','target')]):
  v=find(8,f'Lab {side} {n}');ox,oy,ow,oh=rect(v);l=next(t for t in V[8].values() if typ(t)=='textbox' and rect(t)[0]==ox and rect(t)[1]==oy-30)
  tile(8,l,v,(x0+(idx%3)*219,259+(idx//3)*145,208,133),AMBER if n=='gap' else accent,key,label,22 if n=='trade USD B' else 26,n=='gap')
for v in V[8].values():
 if typ(v)=='lineChart':ob(v,'valueAxis').pop('end',None);ob(v,'valueAxis')['start']=lit(0);vc(v,'subTitle')['text']=lit('1995–2024 · full portfolio · common axis for A and B');
 if typ(v)=='lineChart':
  for j,q in enumerate(fields(v,'Y')):q['displayName']='Portfolio '+('A' if j==0 else 'B')
measure('Concentration','V5 lab interpretation','VAR ap=[Lab A partners] VAR bp=[Lab B partners] VAR ae=[Lab A effective partners] VAR be=[Lab B effective partners] RETURN IF(ISBLANK(ap)||ISBLANK(bp)||ISBLANK(ae)||ISBLANK(be),"Choose two supported portfolios.","Observed partners: " & FORMAT(ap,"0") & " vs " & FORMAT(bp,"0") & " | Effective partners: " & FORMAT(ae,"0.0") & " vs " & FORMAT(be,"0.0") & ". Counts and monetary diversification differ.")',desc='Dynamic comparison of two accepted full-scope portfolios; no risk inference.')
increase(8,975,68); # footer originally 867+108
# previous gap strip now y=910 etc. New insight occupies inserted space.
panel(8,(201,975,1583,1038),ELEV,BORDER);addcard(8,'lab-insight','Concentration','V5 lab interpretation',(212,974,1360,65),13,WHITE,like=find(8,'Lab gap difference')['name']);
# 10 product dossier. Dedicated separate metric cards and expanded full text row.
band(9,[pair(9,'5cdac0229314f606244d','Dossier trade value',AMBER,'globe','RECORDED PRODUCT VALUE',26,True),pair(9,'3f1920fe1e05f9e9d068','Dossier majority value',TEAL,'layers','MAJORITY VALUE',26,True),pair(9,'8faf899cb1744fc2fc33','Dossier majority share',TEAL,'target','MAJORITY SHARE',29,True),pair(9,'78506012eb4f9d5eb3b6','Dossier relationships',SLATE,'network','OBSERVED RELATIONSHIPS',27)],298,42,top=172,widths=[336,336,336,336]);
# replace description card visual with a native matrix reader using existing description measure, avoiding short legacy card clipping.
# Retain original card, enlarge container for long descriptions; full descriptions also remain in native tooltip and source table.
increase(9,440,52);erase(9,(198,334,1585,489));panel(9,(201,345,1583,487),PANEL,BORDER);text(9,'product-description-label',(215,350,1300,28),'FULL ORIGINAL HS92 PRODUCT DESCRIPTION',11,TEAL);pos(find(9,'Dossier description'),213,380,1355,100);ob(find(9,'Dossier description'),'labels')['fontSize']=lit(14)
# 11 four separate signed KPI lens cards. Existing native diverging chart stays.
increase(10,255,149);erase(10,(198,253,1585,400));
for j,(n,l,c) in enumerate([('Lens import Equal entity','IMPORT · EQUAL ENTITY',SLATE),('Lens export Equal entity','EXPORT · EQUAL ENTITY',SLATE),('Lens import Origin value','IMPORT · ORIGIN VALUE',AMBER),('Lens export Origin value','EXPORT · ORIGIN VALUE',AMBER)]):
 x=202+j*348;lab=text(10,'lens-label-'+n,(x,255,320,30),l);v=addcard(10,'lens-'+n,'ForecastAggregate',n,(x,300,320,70),28,c);tile(10,lab,v,(x,259,336,139),c,'compare',l,29,True)
# 12 evidence inspector: independent provenance inventory, index and full reader remain.
increase(11,180,145);erase(11,(198,165,1585,324));
for x,w,n,l,c,k in [(202,446,'Qualification count','QUALIFICATIONS IN SELECTION',AMBER,'shield'),(660,446,'V5 accepted notebooks','ACCEPTED NOTEBOOKS',TEAL,'book'),(1118,464,'V5 archived comparison inventory','ARCHIVED COMPARISONS',SLATE,'database')]:
 lab=text(11,'evidence-label-'+n,(x,175,w,30),l);v=addcard(11,'evidence-'+n,'Qualifications',n,(x,215,w,70));tile(11,lab,v,(x,172,w,147),c,k,l,29,True)
# 13 tooltip: room for text and individual compact tiles; retain report binding and guarded measures.
P[12]['height']=440;images[12][1]=Image.new('RGB',(520,440),CANVAS);pos(find(12,'Hover entity title'),12,7,496,60);pos(find(12,'Hover context'),12,67,496,52);ob(find(12,'Hover context'),'labels')['fontSize']=lit(12)
for j,(n,l,k,c) in enumerate([('Hover trade value','RECORDED VALUE','globe',AMBER),('Hover aggregate HHI','AGGREGATE HHI','bars',TEAL),('Hover product HHI','PRODUCT HHI','layers',SLATE),('Hover observed partners','OBSERVED PARTNERS','network',SLATE),('Hover effective partners','EFFECTIVE PARTNERS','target',TEAL)]):
 v=find(12,n);ox,oy,ow,oh=rect(v);lab=next(t for t in V[12].values() if typ(t)=='textbox' and rect(t)[0]==ox and rect(t)[1]==oy-24);x=12+(j%2)*250;y=123+(j//2)*94;artwork(12,(x,y,242,88),c,k);pos(lab,x+10,y+6,191,25);txt(lab,l,10,MUTED);pos(v,x+6,y+31,230,54);ob(v,'labels').update(fontSize=lit(17),color=col(c))
pos(get(12,'3d9aa50a6f22b0d9e208'),13,407,494,32);txt(get(12,'3d9aa50a6f22b0d9e208'),'N02 · Descriptive HHI; not economic vulnerability.',10,MUTED,False)
# Human-friendly visual aliases, without changing raw column names or archived values.
for i in range(len(V)):
 for v in V[i].values():
  if typ(v) in ('textbox','card','actionButton'):vc(v,'visualHeader')['show']=lit(False)
  for role,q in v['visual'].get('query',{}).get('queryState',{}).items():
   for p in q.get('projections',[]):
    if p.get('nativeQueryRef') in ('ReaderKey','Evidence'):p['displayName']='Evidence'
    if p.get('nativeQueryRef')=='DisplayCategory':p['displayName']='Exposure classification'
# Measure documentation without editing existing measure expressions; use display folders and descriptions for original measures.
for p in (md/'tables').glob('*.tmdl'):
 s=p.read_text();lines=s.splitlines();out=[]
 for j,line in enumerate(lines):
  if line.startswith('\tmeasure '):
   # Keep existing lineage/format; only annotate where no pre-existing annotation/description.
   if not out or not out[-1].startswith('\t///'):out.append('\t/// Accepted research or governed presentation measure. See packaged metric and source registers for scope and denominator.')
  out.append(line)
 p.write_text('\n'.join(out)+'\n',encoding='utf-8')
# DataRoot is the only machine-specific source parameter changed.
p=md/'expressions.tmdl';p.write_text(p.read_text().replace('TradeFragility_PBI_V4_Research_Intelligence_Terminal',root.name),encoding='utf-8')
# write exact page resources / definitions
for i,(p,vs) in enumerate(zip(P,V)):
 images[i][1].save(images[i][0],optimize=True);J(pd/ids[i]/'page.json',p)
 for vid,v in vs.items():J(pd/ids[i]/'visuals'/vid/'visual.json',v)
J(root/'validation/v5_changes.json',{'baseline_sha256':sha(a.base.read_bytes()),'new_measures':new_measures,'new_visuals':new_visuals,'separate_card_artwork':card_records,'data_preservation':'all V4 CSVs unchanged','native_only_main':True,'desktop_pending':True})
print('built',len(V),'pages',sum(map(len,V)),'visuals',len(new_measures),'new measures',len(card_records),'separate card assets')
# Extension: native context-transferring drillthrough and rich tooltips. Page binding follows the documented PBIR categorical filter contract.
# No new empirical data; every metric references the original guarded measures.
import io
R=L(root/'TradeFragility.Report/definition/report.json')
def newpage(title,src,w,h,mode,table,field):
 i=len(P);pid=uid(title);ids.append(pid);p=copy.deepcopy(oldP[src]);p.update(name=pid,displayName=title,width=w,height=h,type=mode,visibility='HiddenInViewMode',visualInteractions=[]);p.pop('filterConfig',None);f=projection(table,field,'Column')['field'];bind={'name':pid,'type':mode,'parameters':[{'name':uid(title+'param'),'fieldExpr':f}],'acceptsFilterContext':'Default'}
 if mode=='Drillthrough':
  fn='Filter'+uid(title+'filter');p['filterConfig']={'filters':[{'name':fn,'field':f,'type':'Categorical','howCreated':'Drillthrough'}]};bind['parameters'][0]['boundFilter']=fn
 p['pageBinding']=bind;asset='Canvas_'+pid+'.png';bg=p['objects']['background'][0]['properties']['image']['image'];bg['name']=lit(asset);bg['url']['expr']['ResourcePackageItem']['ItemName']=asset
 R['resourcePackages'][1]['items'].append({'name':asset,'path':asset,'type':'Image'});P.append(p);V.append({});im=Image.new('RGB',(w,h),CANVAS);images.append([res/asset,im]);
 if w==1600:
  with zipfile.ZipFile(a.base) as z:
   oldasset=oldP[src]['objects']['background'][0]['properties']['image']['image']['url']['expr']['ResourcePackageItem']['ItemName'];oldim=Image.open(io.BytesIO(z.read(pre+'TradeFragility.Report/StaticResources/RegisteredResources/'+oldasset))).convert('RGB');assert oldim.height==h;im.paste(oldim.crop((0,0,185,h)),(0,0))
  for v in old[src].values():
   if typ(v)=='actionButton' and rect(v)[0]<185:clone(i,v,'nav-'+v['name'],rect(v))
 return i
# clone() on empty pages needs a first z value; redefine with default.
def clone(i,t,n,r):
 v=copy.deepcopy(t);v['name']=uid(str(i)+n);assert v['name'] not in V[i];v['position']['z']=v['position']['tabOrder']=max([0]+[x['position']['z'] for x in V[i].values()])+1000;pos(v,*r);V[i][v['name']]=v;new_visuals.append((i,v['name'],n));return v
def button(i,src,cap,r):
 v=clone(i,get(8,'bb4508f021ee543b9236'),'back',r);vc(v,'visualLink')['navigationSection']=lit(ids[src]);vc(v,'visualLink')['tooltip']=lit(cap);v['visual']['objects']['text'][1]['properties']['text']=lit(cap);vc(v,'visualHeader')['show']=lit(False);return v
def wire_new(i):
 vv=[v for v in V[i].values() if typ(v) not in ('textbox','actionButton')];P[i]['visualInteractions']=[{'source':a['name'],'target':b['name'],'type':'NoFilter'} for a,b in itertools.permutations(vv,2)]
def makechart(i,n,r,table,axis,measures,heading,subtitle):
 v=clone(i,get(2,'785422a5d2e27fdee706'),n,r);v['visual']['query']={'queryState':{'Category':{'projections':[projection(table,axis,'Column')]},'Y':{'projections':[projection(t,m,alias=alias) for t,m,alias in measures]}},'sortDefinition':{'sort':[{'field':projection(table,axis,'Column')['field'],'direction':'Ascending'}],'isDefaultSort':True}};vc(v,'title')['text']=lit(heading);vc(v,'subTitle')['text']=lit(subtitle);ob(v,'legend')['show']=lit(len(measures)>1);ob(v,'valueAxis').pop('end',None);ob(v,'valueAxis').pop('start',None);return v
def header(i,title,sub,src):
 text(i,'title',(204,10,1140,51),title,26,WHITE,True,'Georgia');text(i,'subtitle',(204,64,1140,30),sub,12,TEAL);button(i,src,'Return to main page',(1370,22,205,47))
def rowtiles(i,entries,y=163,h=148):
 n=len(entries);w=int((1380-(n-1)*12)/n)
 for j,(t,m,label,c,k) in enumerate(entries):
  x=202+j*(w+12);l=text(i,'tile-label-'+m,(x,y,w,30),label);v=addcard(i,'tile-value-'+m,t,m,(x,y+40,w,h-50),27,c);tile(i,l,v,(x,y,w,h),c,k,label,28,True)
def detail_reader(i,title,table,measure_name,r):
 # standard matrix format with a one-row disconnected key. Preserves original long text rather than a truncated label.
 v=clone(i,get(7,'b41801878ce988572b02'),'reader-'+measure_name,r);v['visual']['query']={'queryState':{'Rows':{'projections':[projection('Qualifications','ReaderKey','Column','Detail')]},'Values':{'projections':[projection(table,measure_name,alias='Original text')]}}};vc(v,'title')['text']=lit(title);vc(v,'subTitle')['text']=lit('Complete stored text; scroll within reader if required.');ob(v,'columnHeaders')['wordWrap']=lit(True);ob(v,'values')['wordWrap']=lit(True);return v
# Existing product dossier uses the identical field bound on the source bar chart. Guard drillthrough-only measures from silent defaults.
for n,m,fmt in [('product value','Dossier trade value','$#,##0.00"B"'),('majority value','Dossier majority value','$#,##0.00"B"'),('majority share','Dossier majority share','0.00%'),('product relationships','Dossier relationships','#,##0')]:measure('ProductExposure','V5 drill '+n,f'IF(HASONEVALUE(ProductNames[ShortLabel]),[{m}])',fmt,'Drillthrough or tooltip requires exactly one source product; no silent default.')
measure('ProductNames','V5 drill product title','IF(HASONEVALUE(ProductNames[ShortLabel]),SELECTEDVALUE(ProductNames[ShortLabel]),"Select one product at source")')
measure('ProductNames','V5 drill product context','IF(HASONEVALUE(ProductNames[ShortLabel])&&NOT ISBLANK([Selected Year]),"Global HS92 product | " & FORMAT([Selected Year],"0"),"No unique product/year context")')
measure('ProductNames','V5 drill product description','IF(HASONEVALUE(ProductNames[ShortLabel]),SELECTEDVALUE(ProductNames[Description]),"Right-click a product bar and drill through from the source page.")')
for n,c in [('aggregate','Aggregate'),('product','Product')]:measure('Concentration','V5 drill '+n+' history',f'VAR r=LOWER([Selected Direction]) VAR sc=IF(ISFILTERED(ScopeChoice[Scope]),SELECTEDVALUE(ScopeChoice[Scope]),"full") RETURN IF(HASONEVALUE(Concentration[Label])&&HASONEVALUE(Concentration[Year])&&NOT ISBLANK(r)&&NOT ISBLANK(sc),CALCULATE(SELECTEDVALUE(Concentration[{c}]),Concentration[Role]=r,Concentration[Scope]=sc))','0.000','History of the single drillthrough reporting code, selected role and archived scope.')
measure('Pair','V5 drill relationship title','IF(HASONEVALUE(Partner[Label]),COALESCE(IF(ISFILTERED(Focal[Label]),SELECTEDVALUE(Focal[Label]),"China [156]"),"Select one focal") & " | " & SELECTEDVALUE(Partner[Label]),"Select one counterpart at source")')
for n,oldn,fmt in [('value','Explorer value','$#,##0.00"B"'),('share','Explorer share','0.00%'),('pairs','Explorer pairs','0')]:measure('Pair','V5 drill relationship '+n,f'IF(HASONEVALUE(Partner[Label]),[{oldn}])',fmt,'Source counterpart required; full focal denominator retained.')
measure('Pair','V5 drill relationship history','VAR yr=SELECTEDVALUE(Concentration[Year]) RETURN IF(HASONEVALUE(Partner[Label])&&NOT ISBLANK(yr),CALCULATE([Explorer history],REMOVEFILTERS(DimYear),DimYear[Year]=yr))','$#,##0.00"B"','Disconnected year axis keeps the historical series complete despite a transferred reference-year filter.')
measure('ForecastAggregate','V5 model description','SWITCH(SELECTEDVALUE(ForecastAggregate[Model]),"B0","Persistence: next HHI equals current HHI","B1","Recent trend extrapolation","B2","Historical mean","B3","Fitted intercept and current HHI","B4","Fitted current HHI and recent change","B5","Partial mean reversion","M1","B4 plus portfolio structure","M2","M1 plus companion concentration","M3","M2 plus endpoint exposure","Select one archived model")',desc='Reader-facing labels for the nine frozen specifications; no change to training or decisions.')
q=get(6,'cae73c364033256e3c73')['visual']['query']['queryState'];q['Tooltips']={'projections':[projection('ForecastAggregate','V5 model description',alias='Model definition')]}
# Better qualification display label while preserving original classifications.
measure('ForecastDecisions','V5 disposition label','VAR s=[Archived disposition] RETURN IF(NOT ISBLANK(s),SWITCH(s,"NOT_SUPPORTED","Not supported","TEMPORALLY_SENSITIVE","Temporally sensitive","LIMITED_IMPROVEMENT","Limited improvement","INCONCLUSIVE","Inconclusive",s))',desc='Display alias only; original archived disposition unchanged.')
for p in fields(get(6,'8c712e162b34aebc42de'),'Values'):
 if p['field'].get('Measure',{}).get('Property')=='Archived disposition':p.update(projection('ForecastDecisions','V5 disposition label',alias='Archived disposition'))
# Three actual drillthrough pages. Effective transferred context clearly displayed, native back-to-source navigation remains available.
entity=newpage('13 Reporting Portfolio Dossier',2,1600,900,'Drillthrough','Concentration','Label');header(entity,'REPORTING PORTFOLIO DOSSIER','CONTEXT-TRANSFERRED ENTITY PROFILE · ACCEPTED N02 EVIDENCE',2)
panel(entity,(202,104,1582,157),PANEL,BORDER);addcard(entity,'context','Concentration','Hover entity title',(212,105,650,51),18,TEAL);addcard(entity,'context2','Concentration','Hover context',(875,105,692,51),14,WHITE)
rowtiles(entity,[('Concentration','Hover trade value','RECORDED TRADE',AMBER,'globe'),('Concentration','Hover aggregate HHI','AGGREGATE HHI',TEAL,'bars'),('Concentration','Hover product HHI','PRODUCT HHI',SLATE,'layers'),('Concentration','Hover observed partners','OBSERVED PARTNERS',SLATE,'network'),('Concentration','Hover effective partners','EFFECTIVE PARTNERS',TEAL,'target')],164,146)
panel(entity,(202,324,1582,755));makechart(entity,'entity-history',(214,335,1354,405),'Concentration','Year',[('Concentration','V5 drill aggregate history','Aggregate HHI'),('Concentration','V5 drill product history','Weighted product HHI')],'Historical concentration profile','All observed annual records for the reporting code, direction and selected scope');panel(entity,(202,767,1582,840),ELEV,BORDER);text(entity,'method',(215,778,1345,57),'A selected reporting code is not an invariant territory. HHI and partner counts describe recorded monetary concentration, not economic vulnerability.',14,MUTED,False);text(entity,'foot',(204,852,1370,35),'Source: Notebook 02 · Frozen BACI HS92 202601 · Missing observations remain blank.',11,MUTED,False);wire_new(entity)
product=newpage('14 Product Context Dossier',3,1600,900,'Drillthrough','ProductNames','ShortLabel');header(product,'PRODUCT CONTEXT DOSSIER','CONTEXT-TRANSFERRED HS92 PRODUCT · GLOBAL YEAR × PRODUCT',3)
panel(product,(202,104,1582,157),PANEL,BORDER);addcard(product,'title-context','ProductNames','V5 drill product title',(212,105,920,51),17,TEAL);addcard(product,'year-context','ProductNames','V5 drill product context',(1140,105,430,51),13,WHITE)
rowtiles(product,[('ProductExposure','V5 drill product value','RECORDED PRODUCT VALUE',AMBER,'globe'),('ProductExposure','V5 drill majority value','MAJORITY VALUE',TEAL,'layers'),('ProductExposure','V5 drill majority share','MAJORITY SHARE',TEAL,'target'),('ProductExposure','V5 drill product relationships','OBSERVED RELATIONSHIPS',SLATE,'network')],164,140)
panel(product,(202,317,1582,505),PANEL,BORDER);detail_reader(product,'Original HS92 description','ProductNames','V5 drill product description',(214,326,1354,169));panel(product,(202,517,886,835));panel(product,(898,517,1582,835));makechart(product,'prod-history',(214,527,660,297),'ProductExposure','Year',[('ProductExposure','Dossier value history','Recorded product value')],'Historical product value','Nominal USD billions · global product');makechart(product,'exposure-history',(910,527,660,297),'ProductExposure','Year',[('ProductExposure','Dossier majority history','Majority exposure share')],'Historical majority exposure','Share of complete global product value');text(product,'foot',(204,850,1370,35),'Source: Notebook 03 · Global product, not a country-product-partner estimate.',11,MUTED,False);wire_new(product)
bilateral=newpage('15 Bilateral Context Dossier',1,1600,900,'Drillthrough','Partner','Label');header(bilateral,'BILATERAL CONTEXT DOSSIER','CONTEXT-TRANSFERRED COUNTERPART · FULL FOCAL DENOMINATOR',1)
panel(bilateral,(202,104,1582,157),PANEL,BORDER);addcard(bilateral,'relationship-title','Pair','V5 drill relationship title',(212,105,800,51),18,TEAL);addcard(bilateral,'relationship-context','Pair','Explorer context',(1020,105,550,51),14,WHITE)
rowtiles(bilateral,[('Pair','V5 drill relationship value','RECORDED RELATIONSHIP VALUE',AMBER,'flow'),('Pair','V5 drill relationship share','SHARE OF FULL FOCAL PORTFOLIO',TEAL,'target'),('Pair','V5 drill relationship pairs','DIRECTED PAIRS',SLATE,'network')],164,146)
panel(bilateral,(202,324,1582,700));makechart(bilateral,'bilateral-history',(214,335,1354,353),'Concentration','Year',[('Pair','V5 drill relationship history','Recorded relationship value')],'Historical relationship trajectory','Nominal USD billions · independent historical year axis');panel(bilateral,(202,712,1582,842),ELEV,BORDER);addcard(bilateral,'reverse-flow','Pair','Two way relationship insight',(214,720,1354,57),14,WHITE);addcard(bilateral,'peak','Pair','Relationship history summary',(214,781,1354,57),14,TEAL);text(bilateral,'foot',(204,852,1370,35),'Source: Notebook 01 bilateral summaries · No physical shipping routes or causal dependency claims.',11,MUTED,False);wire_new(bilateral)
# Two compact report-page tooltips, using guarded source-row context and a native fallback for each chart.
def tooltip(title,src,table,field,tt,tm,ct,cm,entries,foot):
 i=newpage(title,src,520,440,'Tooltip',table,field);addcard(i,'tooltip-title',tt,tm,(12,7,496,62),19,TEAL);addcard(i,'tooltip-context',ct,cm,(12,72,496,48),12,WHITE)
 for j,(t,m,l,c,k) in enumerate(entries):
  x=12+(j%2)*250;y=126+(j//2)*101;lab=text(i,'tip-label-'+m,(x+10,y+8,192,28),l,10);v=addcard(i,'tip-'+m,t,m,(x+6,y+36,230,58),18,c);artwork(i,(x,y,242,95),c,k)
 panel(i,(12,335,508,429),PANEL,BORDER);text(i,'tip-foot',(23,347,474,76),foot,11,MUTED,False);wire_new(i);return i
pt=tooltip('TT Global Product Profile',3,'ProductNames','ShortLabel','ProductNames','V5 drill product title','ProductNames','V5 drill product context',[('ProductExposure','V5 drill product value','RECORDED VALUE',AMBER,'globe'),('ProductExposure','V5 drill majority value','MAJORITY VALUE',TEAL,'layers'),('ProductExposure','V5 drill majority share','MAJORITY SHARE',TEAL,'target'),('ProductExposure','V5 drill product relationships','OBSERVED RELATIONSHIPS',SLATE,'network')],'Global year × product. Right-click the source bar to open its context dossier. Majority exposure is not vulnerability.')
bt=tooltip('TT Bilateral Relationship',1,'Partner','Label','Pair','V5 drill relationship title','Pair','Explorer context',[('Pair','V5 drill relationship value','RELATIONSHIP VALUE',AMBER,'flow'),('Pair','V5 drill relationship share','FULL FOCAL SHARE',TEAL,'target'),('Pair','V5 drill relationship pairs','DIRECTED PAIRS',SLATE,'network')],'Recorded trade, not a physical route. Right-click the source bar to inspect the selected relationship.')
for pi,vid,ti in [(1,'f3a6f6b5ff0d570a589e',bt),(3,'94421306aea945ef0910',pt)]:
 v=get(pi,vid);fallback=copy.deepcopy(v);J(root/'validation'/('Native_'+('Bilateral' if pi==1 else 'Product')+'_Tooltip_Fallback.json'),fallback);vc(v,'visualTooltip').update(show=lit(True),type=lit('ReportPage'),section=lit(ids[ti]));
# concise native source instructions; preserve no-false-claim context.
vc(get(2,'22f177cf70f2ab5ce386'),'subTitle')['text']=lit('X aggregate HHI · Y product HHI · right-click a reporting code for dossier')
vc(get(1,'f3a6f6b5ff0d570a589e'),'subTitle')['text']=lit('Full focal share · right-click a counterpart for dossier')
vc(get(3,'94421306aea945ef0910'),'subTitle')['text']=lit('Global HS product · right-click for context dossier')
# Improve fixed baseline claim: net change is full accepted change; population selector does not alter accounting.
for v in V[5].values():
 if typ(v)=='textbox' and pars(v)[0]['textRuns'][0]['value']=='NET HHI CHANGE · SHARED-CODE DESIGN':txt(v,'FULL NET HHI CHANGE',12,MUTED)
# Fix original N03 reader label and add model measure organization, preserving expressions.
for p in (md/'tables').glob('*.tmdl'):
 s=p.read_text();lines=s.splitlines();out=[]
 for j,l in enumerate(lines):
  out.append(l)
  if l.startswith('\tmeasure '):
   block=[]
   for q in lines[j+1:]:
    if not q.startswith('\t\t'):break
    block.append(q)
   if not any(x.startswith('\t\tdisplayFolder:') for x in block):out.append('\t\tdisplayFolder: '+p.stem+' research')
 p.write_text('\n'.join(out)+'\n',encoding='utf-8')
# The main remains native. Create Deneb-ready configurations for a separate automatically cloned pilot.
opt=root/'optional_deneb';pilot=opt/'pilot_visuals';pilot.mkdir(exist_ok=True)
guid='deneb7E15AEF80B9E4D4F8E12924291ECE89A'
def deneb_def(i,vid,roles,spec,provider='vegaLite'):
 v=copy.deepcopy(get(i,vid));oldv=v['visual'];projs=[]
 for t,f,k,alias in roles:
  q=projection(t,f,k,alias);q.pop('active',None);projs.append(q)
 # Deneb docs: data role dataset, Vega literal spec/config, AppSource certified GUID. No external resource or selection enabled by default.
 new={'visualType':guid,'query':{'queryState':{'dataset':{'projections':projs}}},'objects':{'vega':[{'properties':{'jsonSpec':lit(json.dumps(spec,ensure_ascii=False,separators=(',',':'))),'jsonConfig':lit('{}'),'provider':lit(provider),'enableSelection':lit(False),'enableContextMenu':lit(True),'enableTooltips':lit(False)}}]},'visualContainerObjects':copy.deepcopy(oldv['visualContainerObjects']),'drillFilterOtherVisuals':False};new['visualContainerObjects'].pop('visualTooltip',None);v['visual']=new;J(pilot/(vid+'.json'),v);return {'page':ids[i],'visual':vid,'spec':vid+'.json','title':P[i]['displayName']}
pilots=[]
spec=L(opt/'concentration_equality.vl.json');pilots.append(deneb_def(2,'22f177cf70f2ab5ce386',[('Concentration','Label','Column','Label'),('Concentration','Aggregate partner HHI','Measure','Aggregate partner HHI'),('Concentration','Weighted product-market HHI','Measure','Weighted product-market HHI'),('Concentration','Scatter portfolio USD B','Measure','Scatter portfolio USD B')],spec))
spec=L(opt/'structural_dumbbell.vl.json');pilots.append(deneb_def(5,'fae38b654c33bbcf5675',[('Structural','ProfileLabel','Column','ProfileLabel'),('Structural','Profile entity share','Measure','Profile entity share'),('Structural','Profile value share','Measure','Profile value share')],spec))
spec=L(opt/'bilateral_radial.vega.json');pilots.append(deneb_def(1,'f3a6f6b5ff0d570a589e',[('Partner','Label','Column','Label'),('Pair','Explorer top share','Measure','Share of full focal portfolio')],spec,'vega'))
spec=L(opt/'forecast_diverging.vl.json');pilots.append(deneb_def(10,'7998cd190380aefb963e',[('SkillLens','Lens','Column','Lens'),('ForecastAggregate','Lens signed skill','Measure','Lens signed skill')],spec))
# Dynamic best benchmark coloring based on actual MAE, not a fixed B4 highlight.
spec={'$schema':'https://vega.github.io/schema/vega-lite/v5.json','data':{'name':'dataset'},'width':'container','height':'container','background':PANEL,'config':{'view':{'stroke':None},'axis':{'labelColor':MUTED,'titleColor':WHITE,'gridColor':BORDER}},'transform':[{'filter':'isValid(datum.MAE)'},{'joinaggregate':[{'op':'min','field':'MAE','as':'best'}]},{'calculate':'datum.MAE === datum.best ? "Lowest observed MAE" : datum.Model === "B0" ? "Persistence" : datum.Model === "M3" ? "Integrated candidate" : "Other model"','as':'ModelRole'}], 'layer':[{'mark':{'type':'bar','cornerRadiusEnd':3},'encoding':{'y':{'field':'Model','type':'nominal','sort':{'field':'MAE','order':'ascending'}},'x':{'field':'MAE','type':'quantitative','title':'Mean absolute error','scale':{'zero':True}},'color':{'field':'ModelRole','type':'nominal','scale':{'domain':['Lowest observed MAE','Persistence','Integrated candidate','Other model'],'range':[AMBER,SLATE,TEAL,'#536C82']},'legend':None},'tooltip':[{'field':'Model'},{'field':'MAE','type':'quantitative','format':'.6f'},{'field':'ModelRole'}]}},{'mark':{'type':'text','align':'left','dx':5,'color':WHITE},'encoding':{'y':{'field':'Model','type':'nominal','sort':{'field':'MAE','order':'ascending'}},'x':{'field':'MAE','type':'quantitative'},'text':{'field':'MAE','type':'quantitative','format':'.5f'}}}]};J(opt/'benchmark_highlight.vl.json',spec);pilots.append(deneb_def(6,'cae73c364033256e3c73',[('ForecastAggregate','Model','Column','Model'),('ForecastAggregate','Archived MAE','Measure','MAE')],spec))
# Accounting waterfall uses only the four signed archived components; stable order and explicit total label via tooltip.
spec={'$schema':'https://vega.github.io/schema/vega-lite/v5.json','data':{'name':'dataset'},'width':'container','height':'container','background':PANEL,'config':{'view':{'stroke':None},'axis':{'labelColor':MUTED,'titleColor':WHITE,'gridColor':BORDER}},'transform':[{'filter':'isValid(datum.Change)'},{'calculate':'datum.Component === "Within-outcome change" ? 1 : datum.Component === "Monetary reweighting" ? 2 : datum.Component === "Earlier bridge" ? 3 : 4','as':'Order'},{'window':[{'op':'sum','field':'Change','as':'End'}],'sort':[{'field':'Order','order':'ascending'}],'frame':[None,0]},{'calculate':'datum.End - datum.Change','as':'Start'}],'layer':[{'mark':{'type':'bar','size':35},'encoding':{'x':{'field':'Component','type':'nominal','sort':{'field':'Order','order':'ascending'},'axis':{'labelAngle':-20,'labelLimit':120}},'y':{'field':'End','type':'quantitative','title':'Cumulative HHI change'},'y2':{'field':'Start'},'color':{'condition':{'test':'datum.Change < 0','value':CORAL},'value':TEAL},'tooltip':[{'field':'Component'},{'field':'Change','format':'+.5f'},{'field':'End','format':'+.5f'}]}},{'mark':{'type':'rule','strokeDash':[4,4],'color':MUTED},'encoding':{'y':{'datum':0,'type':'quantitative'}}}]};J(opt/'accounting_waterfall.vl.json',spec);pilots.append(deneb_def(5,'e725f8ad61d8f81c2fd8',[('DecompositionComponents','Component','Column','Component'),('DecompositionComponents','Selected accounting component','Measure','Change')],spec))
J(opt/'pilot_registry.json',{'appsource_guid':guid,'candidates':pilots,'status':'authored native replacement definitions; local custom visual retrieval/rendering pending','native_fallback':'main PBIP unchanged; create isolated pilot copy only'})
# Preserve original data and report geometry in main; write all new pages and resources.
J(root/'TradeFragility.Report/definition/report.json',R);J(pd/'pages.json',meta)
for i,(p,vs) in enumerate(zip(P,V)):
 images[i][1].save(images[i][0],optimize=True);J(pd/ids[i]/'page.json',p)
 for vid,v in vs.items():J(pd/ids[i]/'visuals'/vid/'visual.json',v)
J(root/'validation/v5_changes.json',{'baseline_sha256':sha(a.base.read_bytes()),'new_measures':new_measures,'new_visuals':new_visuals,'separate_card_artwork':card_records,'data_preservation':'all V4 CSVs unchanged','native_only_main':True,'drillthrough_pages':[P[i]['displayName'] for i in [entity,product,bilateral]],'report_tooltips':3,'deneb_pilot_candidates':len(pilots),'desktop_pending':True})
print('extended',len(P),'pages',sum(map(len,V)),'visuals',len(new_measures),'new measures',len(card_records),'separate card assets',len(pilots),'Deneb candidates')
# Final defensive guards and full-net precision for newly added cards. No original measure expression edited.
measure('ProductExposure','V5 drill product value history','IF(HASONEVALUE(ProductNames[ShortLabel]),[Dossier value history])','$#,##0.00"B"')
measure('ProductExposure','V5 drill majority history','IF(HASONEVALUE(ProductNames[ShortLabel]),[Dossier majority history])','0.00%')
measure('Pair','V5 drill both directions','IF(HASONEVALUE(Partner[Label]),[Two way relationship insight],"Select a single counterpart at source.")')
measure('Pair','V5 drill history summary','IF(HASONEVALUE(Partner[Label]),[Relationship history summary],"Select a single counterpart at source.")')
measure('Decomposition','V5 full net precision','[Selected net HHI change]','+0.00000;-0.00000;0.00000')
for i in [product,bilateral,5]:
 for v in V[i].values():
  for q in v['visual'].get('query',{}).get('queryState',{}).values():
   for p in q.get('projections',[]):
    oldm=p['field'].get('Measure',{}).get('Property')
    replacements=({'Dossier value history':('ProductExposure','V5 drill product value history'),'Dossier majority history':('ProductExposure','V5 drill majority history')} if i==product else {'Two way relationship insight':('Pair','V5 drill both directions'),'Relationship history summary':('Pair','V5 drill history summary')} if i==bilateral else {'Selected net HHI change':('Decomposition','V5 full net precision')})
    if oldm in replacements:p.update(projection(*replacements[oldm],alias=p.get('displayName')))
  if i==5 and typ(v)=='textbox':
   s=pars(v)[0]['textRuns'][0]['value'];
   if s=='PROFILE · ENTITY SHARE':txt(v,'LOW PRODUCT HHI / HIGH EXPOSURE · ENTITIES',12,MUTED)
   if s=='PROFILE · MONETARY SHARE':txt(v,'LOW PRODUCT HHI / HIGH EXPOSURE · VALUE',12,MUTED)
# Add static per-metric description aliases to the existing readers; keep original underlying decision text.
for i in [product,bilateral,5]:
 for vid,v in V[i].items():J(pd/ids[i]/'visuals'/vid/'visual.json',v)
changes=L(root/'validation/v5_changes.json');changes['new_measures']=new_measures;J(root/'validation/v5_changes.json',changes)
