from pathlib import Path
import argparse, json, zipfile, hashlib, copy, shutil, uuid, re, math
from PIL import Image, ImageDraw, ImageFont

ap=argparse.ArgumentParser();ap.add_argument('--base',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args();root=args.output;source=args.base
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(source.read_bytes())=='e57638876ea18426095564ed7dbea015610834456a94c5df7d34ac8812d2c06c','V2 archive mismatch'
load=lambda p:json.loads(p.read_text(encoding='utf-8'))
def js(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
with zipfile.ZipFile(source) as z:
 pre=z.namelist()[0].split('/')[0]+'/';manifest=json.loads(z.read(pre+'package_manifest.json'));assert set(z.namelist())=={pre+n for n in manifest['files']}|{pre+'package_manifest.json'};root.mkdir(parents=True,exist_ok=False)
 for n,m in manifest['files'].items():
  b=z.read(pre+n);assert len(b)==m['bytes'] and sha(b)==m['sha256'],n;p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
md=root/'TradeFragility.SemanticModel/definition';res=root/'TradeFragility.Report/StaticResources/RegisteredResources';pfiles=sorted((root/'TradeFragility.Report/definition/pages').glob('*/page.json'),key=lambda p:load(p)['displayName']);P=[load(p) for p in pfiles];V=[{f.parent.name:load(f) for f in p.parent.glob('visuals/*/visual.json')} for p in pfiles];orig=copy.deepcopy(V);origp=copy.deepcopy(P)
WHITE='#F2F5F8';MUTED='#AEC2D2';TEAL='#39C6B2';AMBER='#E7BB73';SLATE='#7197B5';PANEL='#14283D';CANVAS='#0B1728';NAV='#102335'
newmeasures=[];newcols=[]
def lit(v):return {'expr':{'Literal':{'Value':('true' if v else 'false') if isinstance(v,bool) else str(v)+'D' if isinstance(v,(int,float)) else "'"+v.replace("'","''")+"'"}}}
def color(v):return {'solid':{'color':lit(v)}}
def prop(v,k):return v['visual'].setdefault('objects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def vc(v,k):return v['visual']['visualContainerObjects'][k][0]['properties']
def title(v,t,sub):vc(v,'title')['text']=lit(t);vc(v,'subTitle')['text']=lit(sub)
def pos(v,rect):v['position'].update(dict(zip(['x','y','width','height'],rect)));return v
def proj(t,f,kind='Measure',label=None):
 d={'field':{kind:{'Expression':{'SourceRef':{'Entity':t}},'Property':f}},'queryRef':t+'.'+f,'nativeQueryRef':label or f};
 if kind=='Column':d['active']=True
 return d
def qs(v):return v['visual']['query']['queryState']
def qset(v,role,fields):qs(v)[role]={'projections':fields}
def clone(i,template,name,rect):
 v=copy.deepcopy(template);v['name']=hashlib.sha256(('tf-v3:'+name).encode()).hexdigest()[:20];assert v['name'] not in V[i];v['position']['z']=v['position']['tabOrder']=max(x['position']['z'] for x in V[i].values())+1000;pos(v,rect);V[i][v['name']]=v;return v
def get(i,id):return V[i][id]
def textset(v,lines):
 paras=v['visual']['objects']['general'][0]['properties']['paragraphs'];para=copy.deepcopy(paras[0]);out=[]
 for text,size,clr,bold in lines:
  q=copy.deepcopy(para);q['textRuns']=[{'value':text,'textStyle':{'fontFamily':'Segoe UI','fontSize':f'{size}pt','fontWeight':'bold' if bold else 'normal','color':clr}}];out.append(q)
 v['visual']['objects']['general'][0]['properties']['paragraphs']=out;return v
cardtemplate=get(0,'093f7560f7d88a731a25');texttemplate=get(1,'8186d09ff8fbfc296b9a')
def card(i,name,rect,t,f,size=16,clr=WHITE):
 v=clone(i,cardtemplate,name,rect);qset(v,'Values',[proj(t,f)]);prop(v,'labels').update({'fontSize':lit(size),'color':color(clr),'labelDisplayUnits':lit(1)});return v
def text(i,name,rect,lines):return textset(clone(i,texttemplate,name,rect),lines)
def tag(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,'tf-v3:'+s))
def measure(t,name,expr,fmt=None):
 p=md/'tables'/f'{t}.tmdl';st=p.read_text();idx=st.index('\n\tcolumn ');assert f"measure '{name}'" not in st;p.write_text(st[:idx]+f"\n\tmeasure '{name}' = {expr}\n"+(f'\t\tformatString: {fmt}\n' if fmt else '')+f'\t\tlineageTag: {tag(t+name)}\n'+st[idx:],encoding='utf-8');newmeasures.append({'table':t,'name':name,'dax':expr,'format':fmt})
def mcolumn(t,name,expression):
 p=md/'tables'/f'{t}.tmdl';s=p.read_text();idx=s.index('\n\tpartition ');s=s[:idx]+f'\n\tcolumn {name}\n\t\tdataType: string\n\t\tlineageTag: {tag(t+name)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {name}\n'+s[idx:];old='\n\t\t\t\tin\n\t\t\t\t\tTyped';assert old in s;s=s.replace(old,f',\n\t\t\t\t\tDisplay = Table.AddColumn(Typed, "{name}", each {expression}, type text)'+old.replace('Typed','Display'));p.write_text(s,encoding='utf-8');newcols.append({'table':t,'column':name,'M':expression})
def interactions(i,new,allowed):
 ids=[k for k,v in V[i].items() if k!=new['name'] and v['visual']['visualType'] not in ('textbox','actionButton')];p=P[i]['visualInteractions'];
 for k in ids:p.extend([{'source':k,'target':new['name'],'type':'DataFilter' if k in allowed else 'NoFilter'},{'source':new['name'],'target':k,'type':'NoFilter'}])
def slicers(i):return [k for k,v in V[i].items() if v['visual']['visualType']=='slicer']
# F04/F05: keep all CSVs and original measures unchanged. Add a presentation label in Power Query, not a new estimand.
mcolumn('ExposureMix','DisplayCategory','if [Category] = "Neither (observed subset)" then (if [Grain] = "aggregate" then "Neither — all directed pairs" else "Neither — selected leaders") else if [Category] = "Unobserved in selected leaders" then "Outside selected leaders" else [Category]')
measure('ExposureMix','Majority class share','CALCULATE([Endpoint monetary share], KEEPFILTERS(ExposureMix[Category] IN {"Importer only","Exporter only","Mutual majority"}))','0.0%')
measure('ExposureMix','Coverage and neither share','CALCULATE([Endpoint monetary share], KEEPFILTERS(ExposureMix[Category] IN {"Neither (observed subset)","Unobserved in selected leaders"}))','0.0%')
b=get(3,'1f570eca250690c595b7');qset(b,'Category',[proj('ExposureMix','DisplayCategory','Column','Exposure / coverage category')]);qset(b,'Y',[proj('ExposureMix','Majority class share'),proj('ExposureMix','Coverage and neither share')]);b['visual']['query'].pop('sortDefinition',None);prop(b,'dataPoint').clear();prop(b,'legend').update({'show':lit(True),'fontSize':lit(10),'labelColor':color(MUTED)});title(b,'Exposure classes and coverage','Majority vs neither / coverage · full annual denominator');prop(b,'labels')['labelPrecision']=lit(1)
hm=get(3,'2d5e4f445608a8d82b06');qset(hm,'Rows',[proj('ExposureMix','DisplayCategory','Column','Exposure / coverage category')]);
# Expose the exact distinction regardless of visual coloring.
for v in V[3].values():
 if v['visual']['visualType']=='textbox' and v['position']['x']>1000 and 155<v['position']['y']<190:
  textset(v,[('COVERAGE MATTERS',13,AMBER,True),('Product: neither covers selected leaders. Aggregate: neither covers all directed pairs.',11,MUTED,False)])
# F06: explicit display aliases (original measures preserved, no unsupported diagonal line).
for t,new,old,fmt in [('Concentration','Aggregate partner HHI','Scatter aggregate HHI','0.000'),('Concentration','Weighted product-market HHI','Scatter product HHI','0.000'),('EconProfiles','Log10 nominal GDP (USD)','Profile log GDP','0.00'),('EconProfiles','Selected structural outcome','Profile selected outcome','0.000'),('EconProfiles','Nominal GDP (USD billions)','Profile nominal GDP B','$#,##0.00"B"')]:measure(t,new,f'[{old}]',fmt)
sc=get(2,'22f177cf70f2ab5ce386');qset(sc,'X',[proj('Concentration','Aggregate partner HHI')]);qset(sc,'Y',[proj('Concentration','Weighted product-market HHI')]);title(sc,'Portfolio concentration landscape','X aggregate · Y weighted product HHI · both on 0–1 scale');
for k in ['categoryAxis','valueAxis']:prop(sc,k).update({'start':lit(0),'end':lit(1)})
textset(get(2,'1226ad2423dfedbaa053'),[('TWO DISTINCT LENSES',16,AMBER,True),('Above equality (Y = X), product-market HHI exceeds aggregate HHI. Bubble size is recorded nominal value.',13,WHITE,False),('The scatter retains the full selected research scope; the focal slicer controls the portfolio history.',12,MUTED,False),('Neither HHI nor the gap establishes vulnerability.',12,MUTED,False)])
measure('Concentration','Ranked portfolio value (USD B)','IF(NOT ISBLANK([Largest HHI gaps]),[Scatter portfolio USD B])','$#,##0.00\"B\"');measure('Concentration','Ranked observed partners','IF(NOT ISBLANK([Largest HHI gaps]),[Scatter observed partners])','0');r=get(2,'e25ed4b0e59d8dfc4c5f');qset(r,'Tooltips',[proj('Concentration','Ranked portfolio value (USD B)'),proj('Concentration','Ranked observed partners')]);
sc=get(4,'9aed4a5ecfd5bb9cacdb');qset(sc,'X',[proj('EconProfiles','Log10 nominal GDP (USD)')]);qset(sc,'Y',[proj('EconProfiles','Selected structural outcome')]);qset(sc,'Tooltips',[proj('EconProfiles','Nominal GDP (USD billions)'),proj('EconProfiles','Profile mapping',label='Mapping qualification')]);textset(get(4,'09d0a03b548426f50c6a'),[('HOW TO READ THE SCALE',16,AMBER,True),('Log10 GDP: 9 = $1B, 12 = $1T. Hover for the actual nominal GDP and trade value.',13,WHITE,False),('Each point is an accepted common-support reporting portfolio. Y follows the structural measure selector.',12,MUTED,False),('Archived annual ranks do not change when selecting a point. Association is not causation.',12,MUTED,False)])
# F07: contextual two-way comparison, retaining complete focal denominator in each direction.
measure('Pair','Two way relationship insight','VAR ok=HASONEVALUE(Partner[Label]) && NOT ISBLANK([Selected Year]) && NOT ISBLANK([Selected Direction]) && (NOT ISFILTERED(Focal[Label]) || HASONEVALUE(Focal[Label])) VAR ev=CALCULATE([Explorer value],REMOVEFILTERS(Direction),Direction[Direction]="Export") VAR iv=CALCULATE([Explorer value],REMOVEFILTERS(Direction),Direction[Direction]="Import") VAR es=CALCULATE([Explorer share],REMOVEFILTERS(Direction),Direction[Direction]="Export") VAR ims=CALCULATE([Explorer share],REMOVEFILTERS(Direction),Direction[Direction]="Import") RETURN IF(NOT ok,"Select one counterpart to compare both directions.","Export " & IF(ISBLANK(ev),"not observed","$" & FORMAT(ev,"#,##0.00") & "B (" & FORMAT(es,"0.00%") & ")") & " | Import " & IF(ISBLANK(iv),"not observed","$" & FORMAT(iv,"#,##0.00") & "B (" & FORMAT(ims,"0.00%") & ")"))')
ins=next(v for v in V[1].values() if v['visual'].get('query',{}).get('queryState',{}).get('Values',{}).get('projections',[{}])[0].get('queryRef')=='Pair.Explorer selected insight');pos(ins,(920,699,640,60));prop(ins,'labels')['fontSize']=lit(13);pos(get(1,'8186d09ff8fbfc296b9a'),(920,650,640,47));textset(get(1,'8186d09ff8fbfc296b9a'),[('RELATIONSHIP INTELLIGENCE',15,AMBER,True),('Select a partner to compare recorded directions and full portfolio shares.',11,MUTED,False)]);v=card(1,'two way insight',(920,761,640,61),'Pair','Two way relationship insight',13,WHITE);interactions(1,v,slicers(1)+['f3a6f6b5ff0d570a589e'])
# F08/F09: dynamic archived group comparison and selected signed net change.
measure('Decomposition','Selected net HHI change','VAR yr=[Selected Year] RETURN IF(NOT ISBLANK(yr),CALCULATE([Full HHI change],Decomposition[YearTo]=yr))','+0.00000;-0.00000;0.00000')
measure('Structural','Structural research takeaway','VAR e=CALCULATE([Profile entity share],Structural[ProfileLabel]="Product HHI | Low HHI / high exposure") VAR v=CALCULATE([Profile value share],Structural[ProfileLabel]="Product HHI | Low HHI / high exposure") VAR n=[Selected net HHI change] RETURN IF(ISBLANK(e)||ISBLANK(v),"Select a supported year, role and population.","Low product HHI / high exposure: " & FORMAT(e,"0.0%") & " of entities · " & FORMAT(v,"0.0%") & " of value | Net HHI change: " & IF(ISBLANK(n),"not available",FORMAT(n,"+0.00000;-0.00000;0.00000")))')
# Replace static strip with dynamic strip; retain accounting identity in footer.
old=get(5,'9dc0d519a286cc3427a3');del V[5][old['name']];v=card(5,'structural takeaway',(215,798,1350,39),'Structural','Structural research takeaway',12,AMBER);interactions(5,v,slicers(5));title(get(5,'e725f8ad61d8f81c2fd8'),'Signed accounting components','Full change = within + reweighting + both bridges');
# F01/F02: full width context band and larger evidence table. Taller canvas only for this evidence-heavy page.
i=6;P[i]['height']=1060;pos(get(i,'c01f610198b7f22acb58'),(212,275,1350,55));prop(get(i,'c01f610198b7f22acb58'),'labels')['fontSize']=lit(14)
for id,rect in [('cae73c364033256e3c73',(212,338,640,400)),('372e370311f68c5669ca',(865,338,705,245)),('0a02980ccd3a2170d6e4',(865,593,705,300)),('8c712e162b34aebc42de',(212,746,640,244)),('3115ce6e40a2d1d836b3',(204,1001,1370,52))]:pos(get(i,id),rect)
mx=get(i,'8c712e162b34aebc42de');title(mx,'Archived comparison decisions','Original saved dispositions · scroll to all rows');prop(mx,'values')['fontSize']=lit(11);prop(mx,'rowHeaders')['fontSize']=lit(11);prop(mx,'grid')['rowPadding']=lit(3)
# Explain benchmark comparison and signed sensitivity, no claim of forecasting fragility.
text(i,'predictive interpretation',(880,905,680,82),[('READ THE SIGN',14,AMBER,True),('Positive skill means lower MAE; negative skill means higher MAE. R01–05 compare M3 with M2, not with persistence.',12,MUTED,False)])
# F03: large qualification index and selected full-text panel; default instruction is a real measure.
i=7;P[i]['height']=1030;mcolumn('Qualifications','ReaderKey','"Original restriction"');measure('Qualifications','Original qualification','[Selected restriction full]');measure('Qualifications','Restriction family','IF(HASONEVALUE(Qualifications[ID]),SUBSTITUTE(SELECTEDVALUE(Qualifications[Family]),"_"," "))')
q=get(i,'1fdd2c5be44b0f0fc560');pos(q,(212,280,708,430));qset(q,'Values',[proj('Qualifications','Restriction family')]);title(q,'Qualification index','Select an ID or a register row to read the original text');prop(q,'values')['fontSize']=lit(12);prop(q,'rowHeaders')['fontSize']=lit(12);prop(q,'grid')['rowPadding']=lit(3)
reader=get(i,'b41801878ce988572b02');pos(reader,(935,280,635,185));qset(reader,'Rows',[proj('Qualifications','ReaderKey','Column','Evidence')]);qset(reader,'Values',[proj('Qualifications','Original qualification')]);title(reader,'Selected qualification','Select one ID above or click the index');prop(reader,'values')['fontSize']=lit(12);prop(reader,'values')['wordWrap']=lit(True);prop(reader,'columnHeaders')['autoSizeColumnWidth']=lit(True);prop(reader,'rowHeaders')['wordWrap']=lit(True)
# Remove hidden old measure-based sort if any.
reader['visual']['query'].pop('sortDefinition',None);q['visual']['query'].pop('sortDefinition',None)
pos(get(i,'8df50d3436273f328fea'),(935,475,635,235));pos(get(i,'39a2d08fd804c57a8c1b'),(212,720,708,244));pos(get(i,'419d36db95c6786bc8f5'),(935,720,635,244));pos(get(i,'5582a7547c64a1492373'),(204,975,1370,52));
# Repaint the two taller analytical canvases without moving other pages' analytical backgrounds.
for i,panels in [(6,[(201,155,1583,270),(201,272,1583,333),(201,336,856,741),(860,336,1583,586),(860,591,1583,896),(201,744,856,995),(860,901,1583,995)]),(7,[(201,155,1583,270),(201,275,925,714),(930,275,1583,470),(930,473,1583,714),(201,716,925,970),(930,716,1583,970)])]:
 im=Image.new('RGB',(1600,P[i]['height']),CANVAS);d=ImageDraw.Draw(im)
 for rect in panels:d.rounded_rectangle(rect,radius=8,fill=PANEL)
 im.save(res/f'Canvas_{i+1:02}.png',optimize=True)
# F13: graphic identity only, never empirical data. Native navigation targets and button IDs preserved.
# Original nav area is 184px. Create an antialiased asset at 2x, then composite into the actual registered canvas.
fontroot=Path('/usr/share/fonts/truetype/lato');fallback=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
def font(size,bold=False):
 f=fontroot/('Lato-Bold.ttf' if bold else 'Lato-Regular.ttf');return ImageFont.truetype(str(f if f.exists() else fallback),size*2)
labels=['Observatory','Bilateral trade','Concentration','Product exposure','Economic context','Discoveries','Predictive evidence','Research reliability'];button_y=[147,194,241,288,388,435,482,529]
def sidebar(h,active):
 im=Image.new('RGB',(368,h*2));d=ImageDraw.Draw(im)
 for y in range(h*2):
  a=y/(h*2-1);d.line((0,y,367,y),fill=(int(17-5*a),int(37-10*a),int(54-12*a)))
 def line(points,fill,width=1):d.line([(int(x*2),int(y*2)) for x,y in points],fill=fill,width=width*2,joint='curve')
 def ellipse(b,outline=None,fill=None,width=1):d.ellipse(tuple(int(x*2) for x in b),outline=outline,fill=fill,width=width*2)
 def rect(b,fill,r=0):
  bb=tuple(int(x*2) for x in b);d.rounded_rectangle(bb,radius=r*2,fill=fill) if r else d.rectangle(bb,fill=fill)
 def txt(x,y,s,size,fill,bold=False):d.text((x*2,y*2),s,font=font(size,bold),fill=fill)
 line([(183,0),(183,h)],'#31485A')
 # Brand mark, bespoke small globe and gold orbital path.
 ellipse((15,19,60,64),outline='#56B7B1');ellipse((28,19,47,64),outline='#3D8188');ellipse((15,32,60,51),outline='#3D8188');line([(15,41.5),(60,41.5)],'#3D8188');line([(37.5,19),(37.5,64)],'#3D8188');line([(18,54),(25,48),(35,38),(49,30),(61,27)],'#E7BB73');ellipse((16,52,20,56),fill='#E7BB73');ellipse((59,25,63,29),fill='#E7BB73')
 txt(72,24,'TRADE',16,WHITE,True);txt(72,44,'FRAGILITY',15,TEAL,True);txt(16,81,'GLOBAL TRADE INTELLIGENCE',9,'#A4BAC9',True);line([(15,105),(168,105)],'#2D485A')
 txt(16,121,'MARKET EXPLORATION',10,'#85A5B7',True);txt(16,362,'RESEARCH INTELLIGENCE',10,'#85A5B7',True)
 for j,y in enumerate(button_y):
  if j==active:rect((7,y,176,y+42),'#205B60',5);rect((7,y+7,10,y+35),'#42D7C1',1)
  else:rect((11,y+1,174,y+41),'#132A3D',4)
  c='#E4F4F3' if j==active else '#7EA4BA';cx=26;cy=y+21
  if j==0:
   ellipse((cx-9,cy-9,cx+9,cy+9),outline=c);ellipse((cx-4,cy-9,cx+4,cy+9),outline=c);line([(cx-9,cy),(cx+9,cy)],c)
  elif j==1:
   line([(cx-9,cy-5),(cx+8,cy-5),(cx+4,cy-9)],c);line([(cx+9,cy+5),(cx-8,cy+5),(cx-4,cy+9)],c)
  elif j==2:
   line([(cx-9,cy+9),(cx-9,cy-9),(cx-9,cy+9),(cx+9,cy+9)],c);[ellipse((cx+x-1.5,cy+y-1.5,cx+x+1.5,cy+y+1.5),fill=c) for x,y in [(-5,4),(0,-1),(5,-6),(6,1)]]
  elif j==3:
   for yy in (-6,0,6):line([(cx-9,cy+yy),(cx,cy+yy-4),(cx+9,cy+yy),(cx,cy+yy+4),(cx-9,cy+yy)],c)
  elif j==4:
   line([(cx-9,cy+8),(cx+9,cy+8)],c);[rect((cx+x,cy+8-y,cx+x+3,cy+7),c,1) for x,y in [(-7,7),(-1,12),(5,18)]]
  elif j==5:
   for x,y in [(-7,-5),(7,-5),(0,7)]:ellipse((cx+x-3,cy+y-3,cx+x+3,cy+y+3),outline=c)
   line([(cx-4,cy-5),(cx+4,cy-5)],c);line([(cx-5,cy-2),(cx-1,cy+4),(cx+5,cy-2)],c)
  elif j==6:
   line([(cx-9,cy+9),(cx+9,cy+9)],c);line([(cx-8,cy+4),(cx-3,cy-1),(cx+1,cy+2),(cx+7,cy-7)],c);ellipse((cx+5,cy-9,cx+9,cy-5),fill=c)
  else:
   line([(cx,cy-10),(cx+8,cy-6),(cx+7,cy+4),(cx,cy+10),(cx-7,cy+4),(cx-8,cy-6),(cx,cy-10)],c);line([(cx-4,cy),(cx-1,cy+3),(cx+4,cy-3)],c)
 # Abstract graticule / orbital marks, deliberately decorative and not a map of observed relationships.
 bottom=h-117;top=615;line([(15,596),(168,596)],'#2D485A');txt(16,608,'RESEARCH ARCHIVE',10,'#85A5B7',True)
 cy=(top+bottom)/2;cy=max(cy,670);height=min(95,max(50,bottom-top-18));center=92
 for j in range(6):line([(14,top+32+j*14),(169,top+32+j*14)],'#1F3D50')
 for x in range(20,175,25):line([(x,top+28),(x,min(bottom-12,top+120))],'#1F3D50')
 ellipse((center-47,cy-height/2,center+47,cy+height/2),outline='#31576A');ellipse((center-22,cy-height/2,center+22,cy+height/2),outline='#31576A');line([(center-47,cy),(center+47,cy)],'#31576A');line([(center,cy-height/2),(center,cy+height/2)],'#31576A')
 for j,phase in enumerate([0.2,1.7,3.0]):
  pts=[(center+62*math.cos(k/35*math.pi*2+phase),cy+17*math.sin(k/35*math.pi*2+phase)+13*math.cos(k/35*math.pi*2+phase)) for k in range(36)];line(pts,['#3B777E','#31576A','#467987'][j]);x,y=pts[8+j*5];ellipse((x-2,y-2,x+2,y+2),fill=TEAL if j!=1 else AMBER)
 line([(15,bottom-5),(168,bottom-5)],'#2D485A');txt(15,bottom+10,'1995–2024',24,WHITE,True);txt(16,bottom+43,'30 years of recorded trade',11,'#A4BAC9');rect((15,bottom+66,169,bottom+94),'#1A3B48',5);ellipse((22,bottom+76,29,bottom+83),fill=TEAL);txt(36,bottom+73,'FROZEN EVIDENCE',10,AMBER,True)
 return im.resize((184,h),Image.Resampling.LANCZOS)
for i,vs in enumerate(V):
 nav=sorted([v for v in vs.values() if v['position']['x']<200 and v['visual']['visualType']=='actionButton'],key=lambda v:v['position']['y']);assert len(nav)==8
 for j,v in enumerate(nav):
  pos(v,(40,button_y[j],135,42));v['visual']['objects']['fill'][0]['properties']['show']=lit(False);v['visual']['objects']['text'][1]['properties']['text']=lit(labels[j]);v['visual']['objects']['text'][1]['properties']['fontSize']=lit(10);v['visual']['objects']['text'][1]['properties']['fontColor']=color(WHITE if i==j else '#C9DCE7')
 # Remove only the obsolete native sidebar text boxes: brand/index/footer replaced by registered artwork.
 for vid in list(vs):
  if vs[vid]['position']['x']<200 and vs[vid]['visual']['visualType']=='textbox':del vs[vid]
 asset=res/f'Canvas_{i+1:02}.png';im=Image.open(asset).convert('RGB');assert im.size==(1600,P[i]['height']);im.paste(sidebar(P[i]['height'],i),(0,0));im.save(asset,optimize=True)
# Preserve root path portability for documented extraction destination.
p=md/'expressions.tmdl';p.write_text(p.read_text().replace('TradeFragility_PBI_Complete_V2_Refined',root.name),encoding='utf-8')
# Write only revised definitions and remove retired visual files.
for i,vs in enumerate(V):
 ids=set(vs);P[i]['visualInteractions']=[x for x in P[i].get('visualInteractions',[]) if x['source'] in ids and x['target'] in ids];js(pfiles[i],P[i]);
 for vid,v in vs.items():js(pfiles[i].parent/'visuals'/vid/'visual.json',v)
 for f in pfiles[i].parent.glob('visuals/*/visual.json'):
  if f.parent.name not in ids:shutil.rmtree(f.parent)
js(root/'validation/v3_changes.json',{'base_archive_sha256':sha(source.read_bytes()),'new_measures':newmeasures,'presentation_columns':newcols,'changes':['F01 larger context band','F02 expanded comparison table','F03 enlarged index and selected reader with default instruction','F04 grain-specific display label','F05 two native measure series','F06 axis aliases and textual equality guide; native diagonal not claimed','F07 directed comparison','F08 dynamic profile takeaway','F09 signed net change','F10 unified typography and sidebar','F13 custom registered sidebar art; old index removed; eight native button targets unchanged'],'desktop_pending':['F11 interactive regression','F12 actual DAX execution','native colors, wrapping and all rendering','save/reopen and refresh'],'raw_baci_read':False,'notebooks_modified':False,'models_fitted':0,'geographic_map':'deferred; decorative orbital asset is not empirical geography'})
# Capture the raw sidebar design as a preview with representative native button text; not a Desktop screenshot.
preview=sidebar(940,2).resize((368,1880),Image.Resampling.LANCZOS);d=ImageDraw.Draw(preview)
for j,y in enumerate(button_y):
 f=font(12);w=d.textlength(labels[j],font=f);d.text((2*107-w/2,2*y+30),labels[j],font=f,fill=WHITE if j==2 else '#C9DCE7')
preview.save(root/'Sidebar_Design_Preview.png',optimize=True)
print('BUILD V3',len(newmeasures),'new measures',len(newcols),'presentation columns',sum(map(len,V)),'visuals')
