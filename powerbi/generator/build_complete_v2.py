from pathlib import Path
import json,zipfile,hashlib,copy,re,uuid,io,math,shutil,argparse
import pandas as pd
from PIL import Image,ImageDraw
ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();base=a.inputs;root=a.output
sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda p:json.loads(p.read_text(encoding='utf-8'))
def js(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
checks=[]
def ck(k,x):checks.append({'check':k,'pass':bool(x)});assert x,k
zpath=base/'TradeFragility_PBI_Complete_Candidate.zip';ck('V1 archive pinned',sha(zpath.read_bytes())=='5a05ab6b182bb7f9354cd87fc2a90c42d679725fdd37d8c6843c9c551699c910');z=zipfile.ZipFile(zpath);pre=z.namelist()[0].split('/')[0]+'/';manifest=json.loads(z.read(pre+'package_manifest.json'));ck('V1 membership',set(z.namelist())=={pre+n for n in manifest['files']}|{pre+'package_manifest.json'});root.mkdir(parents=True,exist_ok=False)
for n,m in manifest['files'].items():
 raw=z.read(pre+n);ck('base '+n,len(raw)==m['bytes'] and sha(raw)==m['sha256']);p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
md=root/'TradeFragility.SemanticModel/definition';dd=root/'dashboard_data';report=root/'TradeFragility.Report';pages=report/'definition/pages';res=report/'StaticResources/RegisteredResources';pfiles=sorted(pages.glob('*/page.json'),key=lambda p:load(p)['displayName']);P=[load(p) for p in pfiles];V=[{f.parent.name:load(f) for f in p.parent.glob('visuals/*/visual.json')} for p in pfiles];orig=copy.deepcopy(V);origp=copy.deepcopy(P)
def read(t):return pd.read_csv(dd/(t+'.csv'),dtype={'Code':str,'Label':str},keep_default_na=False)
def tag(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,'tf-v2:'+s))
def write(p,s):p.write_text(s,encoding='utf-8')
def measure(t,name,expr,fmt=None):
 p=md/'tables'/f'{t}.tmdl';st=p.read_text();idx=st.index('\n\tcolumn ');assert f"measure '{name}'" not in st;write(p,st[:idx]+f"\n\tmeasure '{name}' = {expr}\n"+(f'\t\tformatString: {fmt}\n' if fmt else '')+f'\t\tlineageTag: {tag(t+name)}\n'+st[idx:]);newmeasures.append({'table':t,'name':name,'dax':expr,'format':fmt})
newmeasures=[];newsources={};newtables={}
def src(pattern,pin,suffix):
 p=next(base.glob(pattern));ck(p.name+' accepted fingerprint',sha(p.read_bytes())==pin);zz=zipfile.ZipFile(p);ns=[n for n in zz.namelist() if n==suffix or n.endswith('/'+suffix)];ck(suffix+' unique member',len(ns)==1);raw=zz.read(ns[0]);newsources[suffix]={'archive':p.name,'archive_sha256':pin,'member':ns[0],'sha256':sha(raw)};return pd.read_csv(io.BytesIO(raw),dtype=str,keep_default_na=False)
def table(t,df,types,keys,desc):
 ck(t+' unique keys',not df.duplicated(keys).any());df=df[list(types)];df.to_csv(dd/(t+'.csv'),index=False,lineterminator='\n');lines=[f'table {t}',f'\tlineageTag: {tag(t)}',''];
 for c,typ in types.items():lines += [f'\tcolumn {c}',f'\t\tdataType: {typ}',f'\t\tlineageTag: {tag(t+c)}','\t\tsummarizeBy: none',f'\t\tsourceColumn: {c}','']
 cols=', '.join('{"'+c+'", '+{'int64':'Int64.Type','double':'type number','string':'type text'}[typ]+'}' for c,typ in types.items());lines += [f'\tpartition {t} = m','\t\tmode: import','\t\tsource =','\t\t\t\tlet',f'\t\t\t\t\tSource = Csv.Document(File.Contents(DataRoot & "\\{t}.csv"), [Delimiter=",", Columns={len(types)}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),','\t\t\t\t\tHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),',f'\t\t\t\t\tTyped = Table.TransformColumnTypes(Headers, {{{cols}}}, "en-US")','\t\t\t\tin','\t\t\t\t\tTyped','','\tannotation PBI_ResultType = Table',''];write(md/'tables'/f'{t}.tmdl','\n'.join(lines));newtables[t]={'rows':len(df),'grain':keys,'scope':desc,'sha256':sha((dd/(t+'.csv')).read_bytes())}
# Additional source data only from accepted archives. Retain all 30 original tables byte-identically.
source=src('TradeFragility_PBI_Source_Inputs*.zip','47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8','product_exposure_profiles.csv')
pn=source[['product_code','product_description']].drop_duplicates().rename(columns={'product_code':'Code','product_description':'Description'});ck('one description per code',pn.Code.is_unique);pn['Label']=pn.Code+' | '+pn.Description.str.slice(0,50)
# Exact editorial display excerpts, no invented classification. Top products with concise verified source-derived aliases.
alias={'270900':'Crude petroleum oils','852520':'Radio transmission apparatus','271000':'Non-crude petroleum oils','847193':'Data-processing storage units','260111':'Non-agglomerated iron ores'}
pn['ShortLabel']=pn.Code+' | '+pn.apply(lambda r:alias.get(r.Code,r.Description[:34]+('…' if len(r.Description)>34 else '')),axis=1)
ck('product display matches original label inventory',set(pn.Label)==set(read('ProductExposure').Label));table('ProductNames',pn,{'Code':'string','Label':'string','ShortLabel':'string','Description':'string'},['Label'],'Full accepted HS92 descriptions; display excerpts or editorial aliases; original labels retained')
# Accepted common GDP-population support: verify counts and nominal trade coverage vs archived annual association.
e=src('TradeFragility_N04_C1_Evidence*.zip','f38639cb14d5b9ea9ffde9b15616f8944300e1a2bbb2d38ae54faa24713b20c9','directional_trade_context.csv');e=e[e.eligible_EQ01_joint.str.lower()=='true'].copy();lab=dict(pd.read_csv(dd/'Focal.csv',dtype=str).values);e=e.rename(columns={'year':'Year','direction':'Role','entity_code':'Code','NY.GDP.MKTP.CD':'GDP','aggregate_hhi':'HHI','partner_count':'Partners','effective_partner_count':'Effective','observed_product_markets':'Markets','trade_value':'Native','audit_mapping_class':'Mapping'});e['Label']=e.Code.map(lab);e['GDP']=pd.to_numeric(e.GDP);e['GDPLog']=e.GDP.map(math.log10);e['Ratio']=pd.to_numeric(e.Effective)/pd.to_numeric(e.Partners);e['Year']=pd.to_numeric(e.Year);e['Native']=pd.to_numeric(e.Native);e['HHI']=pd.to_numeric(e.HHI);ck('economic accepted labels',e.Label.notna().all());ec=read('Economic').query('Outcome=="Aggregate HHI"');annual=read('Annual').set_index('Year').ValueNative
for (yr,role),g in e.groupby(['Year','Role']):
 rr=ec[(ec.Year==yr)&(ec.Role==role)].iloc[0];ck(f'GDP support {yr} {role}',len(g)==rr.Entities and abs(g.Native.sum()/annual.loc[yr]-rr.Coverage)<1e-10);ck(f'GDP HHI rank {yr} {role}',abs(g.GDP.rank().corr(g.HHI.rank())-rr.Rho)<1e-10)
table('EconProfiles',e,{'Year':'int64','Role':'string','Code':'string','Label':'string','GDP':'double','GDPLog':'double','HHI':'double','Partners':'int64','Effective':'double','Markets':'int64','Ratio':'double','Native':'double','Mapping':'string'},['Year','Role','Code'],'N04 EQ01 joint GDP-population accepted membership; descriptive entity profiles; mappings qualified')
# Long-form presentation of the four already accepted accounting components; no new decomposition.
dec=read('Decomposition');parts=dec.melt(id_vars=['YearFrom','YearTo','Role'],value_vars=['Within','Reweight','EarlierBridge','LaterBridge'],var_name='Component',value_name='Change');parts['Component']=parts.Component.map({'Within':'Within-outcome change','Reweight':'Monetary reweighting','EarlierBridge':'Earlier bridge','LaterBridge':'Later bridge'});table('DecompositionComponents',parts,{'YearFrom':'int64','YearTo':'int64','Role':'string','Component':'string','Change':'double'},['YearTo','Role','Component'],'Exact accepted EQ03 component rows, reshaped only; full change is the sum of four signed components')
# Physical relationship only for exact product display dictionary (one-way). No new cross-grain joins.
p=md/'relationships.tmdl';write(p,p.read_text()+f'\nrelationship {tag("product display relationship")}\n\tfromColumn: ProductExposure.Label\n\ttoColumn: ProductNames.Label\n');p=md/'model.tmdl';st=p.read_text();st=re.sub(r'(annotation PBI_QueryOrder = )(\[[^\n]+\])',lambda m:m[1]+json.dumps(json.loads(m[2])+list(newtables)),st);write(p,st+'\n'+'\n'.join('ref table '+t for t in newtables)+'\n');p=md/'expressions.tmdl';write(p,p.read_text().replace('TradeFragility_PBI_Complete_Candidate',root.name))
# New DAX is guarded by exact single grain, never changes archived expressions.
role='LOWER([Selected Direction])';year='[Selected Year]';scope='IF(ISFILTERED(ScopeChoice[Scope]),SELECTEDVALUE(ScopeChoice[Scope]),"full")';grain='IF(ISFILTERED(GrainChoice[Grain]),SELECTEDVALUE(GrainChoice[Grain]),"product")';outcome='IF(ISFILTERED(EconOutcome[Outcome]),SELECTEDVALUE(EconOutcome[Outcome]),"Aggregate HHI")';pop='IF(ISFILTERED(ProfileChoice[Population]),SELECTEDVALUE(ProfileChoice[Population]),"full")'
def conc(n,c,fmt,scale=''):
 measure('Concentration',n,f'VAR yr={year} VAR dr={role} VAR sc={scope} RETURN IF(NOT ISBLANK(yr) && NOT ISBLANK(dr) && NOT ISBLANK(sc) && HASONEVALUE(Concentration[Code]),CALCULATE(SELECTEDVALUE(Concentration[{c}]),Concentration[Year]=yr,Concentration[Role]=dr,Concentration[Scope]=sc){scale})',fmt)
for n,c,f,s in [('Scatter aggregate HHI','Aggregate','0.000',''),('Scatter product HHI','Product','0.000',''),('Scatter portfolio USD B','Native','$#,##0.00"B"','/1000000'),('Scatter gap','Gap','0.000',''),('Scatter observed partners','Partners','0',''),('Scatter effective partners','Effective','0.0','')]:conc(n,c,f,s)
measure('Concentration','Concentration context',f'VAR yr={year} VAR dr={role} VAR sc={scope} VAR focalLabel=IF(ISFILTERED(Focal[Label]),SELECTEDVALUE(Focal[Label]),"China [156]") RETURN IF(ISBLANK(yr)||ISBLANK(dr)||ISBLANK(sc)||ISBLANK(focalLabel),"Select a single year, role, scope and focal entity",focalLabel & " | " & dr & " | " & FORMAT(yr,"0") & " | " & sc)')
measure('Pair','Explorer selected insight','VAR v=[Explorer value] VAR sh=[Explorer share] VAR partnerName=IF(ISFILTERED(Partner[Label]),SELECTEDVALUE(Partner[Label],"Selected counterparts"),"All counterparts") RETURN IF(ISBLANK(v),"No recorded flow or select one focal, year and role",partnerName & ": $" & FORMAT(v,"#,##0.00") & "B | " & FORMAT(sh,"0.00%") & " of complete focal portfolio")')
for n,cat in [('Majority headline','IN {"Importer only","Exporter only","Mutual majority"}'),('Mutual headline','= "Mutual majority"')]:measure('ExposureMix',n,f'VAR yr={year} VAR gr={grain} RETURN IF(NOT ISBLANK(yr) && NOT ISBLANK(gr),CALCULATE(SUM(ExposureMix[Share]),ExposureMix[Year]=yr,ExposureMix[Grain]=gr,ExposureMix[Category] {cat}))','0.00%')
measure('ExposureMix','Exposure context',f'VAR yr={year} VAR gr={grain} RETURN IF(ISBLANK(yr)||ISBLANK(gr),"Select one year and grain",FORMAT(yr,"0") & " | " & gr & " endpoint grain")')
measure('ProductNames','Full product description','IF(NOT ISBLANK([Product majority value]),SELECTEDVALUE(ProductNames[Description]))')
for n,c,fmt in [('Reference matched entities','Entities','0'),('Reference entity coverage','EntityCoverage','0.0%')]:measure('Economic',n,f'VAR yr={year} VAR dr={role} VAR oc={outcome} RETURN IF(NOT ISBLANK(yr)&&NOT ISBLANK(dr)&&NOT ISBLANK(oc),CALCULATE(SELECTEDVALUE(Economic[{c}]),Economic[Year]=yr,Economic[Role]=dr,Economic[Outcome]=oc))',fmt)
for n,expr,fmt in [('Profile log GDP','SELECTEDVALUE(EconProfiles[GDPLog])','0.00'),('Profile nominal GDP B','SELECTEDVALUE(EconProfiles[GDP])/1000000000','$#,##0.00"B"'),('Profile portfolio B','SELECTEDVALUE(EconProfiles[Native])/1000000','$#,##0.00"B"'),('Profile selected outcome', 'SWITCH(oc,"Aggregate HHI",SELECTEDVALUE(EconProfiles[HHI]),"Observed partners",SELECTEDVALUE(EconProfiles[Partners]),"Effective partners",SELECTEDVALUE(EconProfiles[Effective]),"Product markets",SELECTEDVALUE(EconProfiles[Markets]),"Effective / observed partners",SELECTEDVALUE(EconProfiles[Ratio]))','0.000'),('Profile mapping','SELECTEDVALUE(EconProfiles[Mapping])',None)]:measure('EconProfiles',n,f'VAR yr={year} VAR dr={role} VAR oc={outcome} RETURN IF(NOT ISBLANK(yr)&&NOT ISBLANK(dr)&&NOT ISBLANK(oc)&&HASONEVALUE(EconProfiles[Code]),CALCULATE({expr},EconProfiles[Year]=yr,EconProfiles[Role]=dr))',fmt)
measure('Economic','Economic context',f'VAR yr={year} VAR dr={role} VAR oc={outcome} RETURN IF(ISBLANK(yr)||ISBLANK(dr)||ISBLANK(oc),"Select one year, role and measure",FORMAT(yr,"0") & " | " & dr & " | " & oc)')
measure('Structural','Structural context',f'VAR yr={year} VAR dr={role} VAR po={pop} RETURN IF(ISBLANK(yr)||ISBLANK(dr)||ISBLANK(po),"Select one year, role and population",FORMAT(yr,"0") & " | " & dr & " | " & po)')
for n,c in [('Earlier bridge change','EarlierBridge'),('Later bridge change','LaterBridge')]:measure('Decomposition',n,f'VAR dr={role} RETURN IF(HASONEVALUE(Decomposition[YearTo])&&NOT ISBLANK(dr),CALCULATE(SELECTEDVALUE(Decomposition[{c}]),Decomposition[Role]=dr))','0.0000')
measure('DecompositionComponents','Selected accounting component',f'VAR yr={year} VAR dr={role} RETURN IF(NOT ISBLANK(yr)&&NOT ISBLANK(dr)&&HASONEVALUE(DecompositionComponents[Component]),CALCULATE(SELECTEDVALUE(DecompositionComponents[Change]),DecompositionComponents[YearTo]=yr,DecompositionComponents[Role]=dr))','0.00000')
measure('ForecastSensitivity','Sensitivity skill color','IF(NOT ISBLANK([Sensitivity M3 skill vs M2]),IF([Sensitivity M3 skill vs M2]<0,"#C97B79","#39C6B2"))')
measure('ForecastAggregate','Forecast context',f'VAR dr={role} VAR tg=IF(ISFILTERED(ForecastTarget[Target]),SELECTEDVALUE(ForecastTarget[Target]),"Product HHI") VAR pr=IF(ISFILTERED(ForecastProtocol[Protocol]),SELECTEDVALUE(ForecastProtocol[Protocol]),"test_fixed") VAR wt=IF(ISFILTERED(ForecastWeight[Weight]),SELECTEDVALUE(ForecastWeight[Weight]),"Equal entity") RETURN IF(ISBLANK(dr)||ISBLANK(tg)||ISBLANK(pr)||ISBLANK(wt),"Select one target, role, protocol and weight",tg & " | " & dr & " | " & pr & " | " & wt)')
# A fixed detail measure only returns full text when exactly one restriction selected.
measure('Qualifications','Selected restriction full','IF(HASONEVALUE(Qualifications[ID]),SELECTEDVALUE(Qualifications[Restriction]),"Select a qualification ID above to read its complete text.")')
# Native visual definition transformations. All originals remain unless deliberately replaced by functionally equivalent chart.
def lit(v):return {'expr':{'Literal':{'Value':('true' if v else 'false') if isinstance(v,bool) else str(v)+'D' if isinstance(v,(int,float)) else "'"+v.replace("'","''")+"'"}}}
def color(v):return {'solid':{'color':lit(v)}}
def prop(v,k):return v['visual'].setdefault('objects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def vc(v,k):return v['visual']['visualContainerObjects'][k][0]['properties']
def title(v,t,sub=None):vc(v,'title')['text']=lit(t);vc(v,'title')['fontSize']=lit(17);vc(v,'title')['show']=lit(True);vc(v,'subTitle')['show']=lit(sub is not None);vc(v,'subTitle')['text']=lit(sub or '');vc(v,'subTitle')['fontSize']=lit(11)
def pos(v,rect):v['position'].update(dict(zip(['x','y','width','height'],rect)));return v
def proj(t,f,kind='Measure',active=False,label=None):
 d={'field':{kind:{'Expression':{'SourceRef':{'Entity':t}},'Property':f}},'queryRef':t+'.'+f,'nativeQueryRef':label or f};
 if active:d['active']=True
 return d
def qs(v):return v['visual']['query']['queryState']
def qset(v,role,fields):qs(v)[role]={'projections':fields}
def set_sort(v,field,desc=False):v['visual']['query']['sortDefinition']={'sort':[{'field':field['field'],'direction':'Descending' if desc else 'Ascending'}],'isDefaultSort':True}
def clone(i,template,name,rect):
 v=copy.deepcopy(template);v['name']=hashlib.sha256(('tf-v2:'+name).encode()).hexdigest()[:20];assert v['name'] not in V[i];v['position']['z']=v['position']['tabOrder']=max(x['position']['z'] for x in V[i].values())+1000;pos(v,rect);V[i][v['name']]=v;return v
def get(i,id):return V[i][id]
def textset(v,lines):
 paras=v['visual']['objects']['general'][0]['properties']['paragraphs'];para=copy.deepcopy(paras[0]);out=[]
 for text,size,clr,bold in lines:
  q=copy.deepcopy(para);q['textRuns']=[{'value':text,'textStyle':{'fontFamily':'Segoe UI','fontSize':f'{size}pt','fontWeight':'bold' if bold else 'normal','color':clr}}];out.append(q)
 v['visual']['objects']['general'][0]['properties']['paragraphs']=out;return v
WHITE='#F2F5F8';MUTED='#AEC2D2';TEAL='#39C6B2';AMBER='#E7BB73';SLATE='#7197B5';PANEL='#14283D';CANVAS='#0B1728';NAV='#102335'
cardtemplate=get(0,'093f7560f7d88a731a25');texttemplate=get(1,'8186d09ff8fbfc296b9a');bartemplate=get(0,'808576fbf26e10c4a999');matrixtemplate=get(7,'1fdd2c5be44b0f0fc560')
def card(i,name,rect,t,f,size=16,clr=WHITE):
 v=clone(i,cardtemplate,name,rect);qset(v,'Values',[proj(t,f)]);prop(v,'labels').update({'fontSize':lit(size),'color':color(clr),'labelDisplayUnits':lit(1)});return v
def text(i,name,rect,lines):return textset(clone(i,texttemplate,name,rect),lines)
def bar(i,name,rect,t,sub,cat,measures,tips=(),fmt=1,clr=TEAL):
 v=clone(i,bartemplate,name,rect);v['visual']['query']={'queryState':{}};qset(v,'Category',[proj(*cat,'Column',True)]);qset(v,'Y',[proj(*x) for x in measures]);
 if tips:qset(v,'Tooltips',[proj(*x) for x in tips]);
 set_sort(v,proj(*measures[0]),True);title(v,t,sub);prop(v,'labels').update({'labelPrecision':lit(fmt),'fontSize':lit(13)});prop(v,'dataPoint')['fill']=color(clr);prop(v,'valueAxis').pop('end',None);prop(v,'valueAxis').pop('start',None);prop(v,'categoryAxis')['fontSize']=lit(13);return v
def scatter(i,name,rect,t,sub,cat,x,y,size,tips):
 v=clone(i,bartemplate,name,rect);v['visual']['visualType']='scatterChart';v['visual']['query']={'queryState':{}};qset(v,'Category',[proj(*cat,'Column',True)]);qset(v,'X',[proj(*x)]);qset(v,'Y',[proj(*y)]);qset(v,'Size',[proj(*size)]);qset(v,'Tooltips',[proj(*j) for j in tips]);v['visual']['objects']={};title(v,t,sub);prop(v,'categoryAxis').update({'showAxisTitle':lit(True),'fontSize':lit(12),'labelColor':color(MUTED),'titleColor':color(WHITE)});prop(v,'valueAxis').update({'showAxisTitle':lit(True),'fontSize':lit(12),'labelColor':color(MUTED),'titleColor':color(WHITE)});prop(v,'dataPoint')['fill']=color(TEAL);return v
def interaction(i,sources,targets,allow):
 for s in sources:
  for t in targets:
   if s==t:continue
   p=P[i].setdefault('visualInteractions',[]);p[:]=[d for d in p if (d['source'],d['target'])!=(s,t)];p.append({'source':s,'target':t,'type':'DataFilter' if allow(s,t) else 'NoFilter'})
def added(i,v,slicers_allowed,other_allowed=()):
 id=v['name'];old=[x for x,o in V[i].items() if x!=id and o['visual']['visualType'] not in ('textbox','actionButton')];allow=set(slicers_allowed)|set(other_allowed);interaction(i,old,[id],lambda s,t:s in allow);interaction(i,[id],old,lambda s,t:False)
def slicers(i):return [x for x,v in V[i].items() if v['visual']['visualType']=='slicer']
def matrixfmt(v):
 for k in ['rowHeaders','columnHeaders','values']:prop(v,k)['wordWrap']=lit(True)
 prop(v,'subTotals').update({'rowSubtotals':lit(False),'columnSubtotals':lit(False)});prop(v,'grid')['rowPadding']=lit(3)
# Universal timeline scalar enum, dense labels improved, preserve all observations.
for i,p in enumerate(P):
 for v in V[i].values():
  typ=v['visual']['visualType']
  if typ=='lineChart':
   prop(v,'categoryAxis').update({'axisType':lit('Scalar'),'fontSize':lit(12),'labelColor':color(MUTED)})
   prop(v,'valueAxis').update({'fontSize':lit(12),'labelColor':color(MUTED),'gridlineColor':color('#30485D')})
   prop(v,'lineStyles')['strokeWidth']=lit(2.5)
  if typ=='clusteredBarChart':
   prop(v,'categoryAxis')['fontSize']=lit(13);prop(v,'labels')['fontSize']=lit(13);prop(v,'valueAxis')['fontSize']=lit(12);prop(v,'valueAxis')['gridlineColor']=color('#30485D')
  if typ=='pivotTable':matrixfmt(v)
# Page 01: preserve architecture. Footer and insight readability only.
prop(get(0,'a9093ff70e4154bb05b6'),'labels')['fontSize']=lit(15)
# Page 02: partner share primary, actual monetary value tooltip; partner selection can filter trajectory AND the contextual detail (not original KPIs).
i=1;r=get(i,'f3a6f6b5ff0d570a589e');h=get(i,'4d3bbb25cdb99c7aa979');qset(r,'Y',[proj('Pair','Explorer top share',label='Share of full focal portfolio')]);qset(r,'Tooltips',[proj('Pair','Explorer top partner',label='Recorded value (USD billions)')]);set_sort(r,proj('Pair','Explorer top share'),True);title(r,'Trading counterparts','Top eight · share of full focal portfolio');prop(r,'labels')['labelPrecision']=lit(2);pos(r,(212,286,680,533));pos(h,(908,286,663,349));t=get(i,'8186d09ff8fbfc296b9a');pos(t,(920,650,640,66));textset(t,[('RELATIONSHIP INTELLIGENCE',15,AMBER,True),('Select a bar or counterpart to explore its recorded history.',12,MUTED,False)]);ins=card(i,'bilateral insight',(920,717,640,104),'Pair','Explorer selected insight',14,TEAL);added(i,ins,slicers(i),[r['name']]);interaction(i,[r['name']],[h['name']],lambda s,t:True)
# Page 03: focal trend and precision preserved; replace large static panel with actual portfolio scatter and concise context.
i=2;h=get(i,'785422a5d2e27fdee706');r=get(i,'e25ed4b0e59d8dfc4c5f');prop(r,'labels')['labelPrecision']=lit(3);pos(h,(212,290,700,267));pos(r,(922,290,650,267));title(r,'Largest aggregation gaps','Top five · HHI difference on 0–1 scale');t=get(i,'1226ad2423dfedbaa053');pos(t,(1105,582,460,235));textset(t,[('TWO DISTINCT LENSES',16,AMBER,True),('Aggregate HHI pools all partners; product HHI preserves individual product-market concentration before monetary weighting.',13,WHITE,False),('Bubble area encodes nominal recorded trade value. Select a focal portfolio using the slicer; the scatter retains the full selected research scope.',12,MUTED,False),('Neither HHI nor the gap establishes vulnerability.',12,MUTED,False)]);sc=scatter(i,'concentration scatter',(212,570,880,260),'Portfolio concentration landscape','X: aggregate HHI · Y: product HHI · bubble: recorded value',('Concentration','Label'),('Concentration','Scatter aggregate HHI'),('Concentration','Scatter product HHI'),('Concentration','Scatter portfolio USD B'),[('Concentration','Scatter gap'),('Concentration','Scatter observed partners'),('Concentration','Scatter effective partners')]);added(i,sc,[x for x in slicers(i) if x!='407b66cd16291e92dbea']);ctx=card(i,'concentration context',(1130,13,440,60),'Concentration','Concentration context',13,TEAL);pos(get(i,'0f6cea1b09f285a0a183'),(204,12,915,65));added(i,ctx,slicers(i))
# Page 04: prominent disjoint majority indicators, readable product names and full description, expanded heatmap.
i=3;b0=get(i,'1f570eca250690c595b7');h=get(i,'ebf271b9501b17fdaf7f');r=get(i,'94421306aea945ef0910');hm=get(i,'2d5e4f445608a8d82b06');pos(b0,(212,275,640,286));pos(h,(212,575,640,255));pos(r,(865,275,700,286));pos(hm,(865,575,700,255));qset(r,'Category',[proj('ProductNames','ShortLabel','Column',True,label='HS product')]);qset(r,'Tooltips',[proj('ProductExposure','Product majority share',label='Product majority share'),proj('ProductNames','Full product description',label='Full HS92 description')]);title(r,'Leading products by majority value','Global year × HS product · independent of endpoint grain');title(b0,'Exposure classes and coverage','Full annual denominator · remainder is not a classified exposure');title(h,'Either-endpoint majority share','All years · three mutually exclusive majority classes');title(hm,'Exposure and coverage heatmap','2020–2024 · share of full annual value');prop(hm,'values')['fontSize']=lit(12);prop(hm,'rowHeaders')['fontSize']=lit(11);prop(hm,'columnHeaders')['fontSize']=lit(11);prop(hm,'grid')['rowPadding']=lit(1)
# Per-category static identity colors via series selectors are not guaranteed by Desktop. Use explicit separate coverage bars and transparent legend labels instead of inventing classification.
# Color binding using conditional measure on dataPoint: correct fixed scientific semantics, Desktop verification pending.
measure('ExposureMix','Exposure class color','IF(NOT ISBLANK([Endpoint monetary share]),SWITCH(SELECTEDVALUE(ExposureMix[Category]),"Unobserved in selected leaders","#8995A4","Neither (observed subset)","#526579","Mutual majority","#E7BB73","Importer only","#39C6B2","Exporter only","#7197B5","#7197B5"))');prop(b0,'dataPoint')['fill']={'solid':{'color':{'expr':{'Measure':{'Expression':{'SourceRef':{'Entity':'ExposureMix'}},'Property':'Exposure class color'}}}}}
for j,(f,l) in enumerate([('Majority headline','EITHER-ENDPOINT MAJORITY'),('Mutual headline','MUTUAL MAJORITY')]):
 x=218+j*445;text(i,'exposure label '+str(j),(x,166,430,25),[(l,11,MUTED,True)]);v=card(i,'exposure card '+str(j),(x,193,430,65),'ExposureMix',f,28,AMBER if j==0 else WHITE);added(i,v,['8e4e5ad2ebcb188df16c','c0c161298601f5cce9e5'])
ctx=card(i,'exposure context',(1115,13,455,60),'ExposureMix','Exposure context',15,TEAL);pos(get(i,'a6b94b6efa0a85c99754'),(204,12,905,65));added(i,ctx,['8e4e5ad2ebcb188df16c','c0c161298601f5cce9e5']);text(i,'coverage note',(1110,169,450,87),[('COVERAGE MATTERS',13,AMBER,True),('Neither is observed for selected leaders at product grain. The remainder is shown separately.',11,MUTED,False)])
# Page 05: five headline values and entity-level bubble scatter on verified joint support.
i=4
for j,(c,l) in enumerate([('59d09199b04b1e15e82c','cf76162907340325deb4'),('f6396c67b3d5862a2f04','fe85a6b6d93489158a83'),('1082fa04d2bea8586c0e','8e683f0a63466b6f43c7')]):
 x=212+j*273;pos(get(i,c),(x,193,260,75));pos(get(i,l),(x,165,260,25));prop(get(i,c),'labels')['fontSize']=lit(26);textset(get(i,l),[([ 'EQUAL-ENTITY RANK','MONETARY RANK','MONETARY COVERAGE'][j],11,MUTED,True)])
for j,(f,l) in enumerate([('Reference matched entities','MATCHED ENTITIES'),('Reference entity coverage','ENTITY COVERAGE')]):
 x=1031+j*273;text(i,'economic label '+str(j),(x,165,260,25),[(l,11,MUTED,True)]);v=card(i,'economic card '+str(j),(x,193,260,75),'Economic',f,26);added(i,v,slicers(i))
h=get(i,'7d89c1dab2c91b007b77');cov=get(i,'1163113e10c18e9e931b');pos(h,(212,286,850,245));pos(cov,(1072,286,500,245));t=get(i,'09d0a03b548426f50c6a');pos(t,(1120,550,447,274));textset(t,[('INTERPRETATION',16,AMBER,True),('Each point is an accepted reporting-code portfolio with GDP and population support. X is log10 nominal GDP (USD); Y follows the structural measure selector.',13,WHITE,False),('Bubble size = recorded nominal directional trade. Annual archived rank statistics are not recalculated by selecting an entity.',12,MUTED,False),('Mapping and coverage are qualified; association is not causality.',12,MUTED,False)]);sc=scatter(i,'economic scatter',(212,542,895,288),'Economic scale and portfolio structure','X: log10 GDP (USD) · Y: selected outcome · bubble: trade value',('EconProfiles','Label'),('EconProfiles','Profile log GDP'),('EconProfiles','Profile selected outcome'),('EconProfiles','Profile portfolio B'),[('EconProfiles','Profile nominal GDP B'),('EconProfiles','Profile mapping')]);added(i,sc,slicers(i));ctx=card(i,'economic context',(1120,13,450,60),'Economic','Economic context',13,TEAL);pos(get(i,'12a75f5b4add6b1dc8b5'),(204,12,905,65));added(i,ctx,slicers(i))
# Page 06: grouped bars for entity vs monetary share; original archived profile measures, distinct decomposition components.
i=5;mx=get(i,'fae38b654c33bbcf5675');origid=mx['name'];v=bar(i,'opposing profiles bars',(212,170,760,330),'Opposing structural profiles','Archived quartile groups · entity vs monetary shares',('Structural','ProfileLabel'),[('Structural','Profile entity share'),('Structural','Profile value share')],[('Structural','Profile support share')],1,TEAL);# preserve original interactions by keeping original visual ID
newid=v['name'];del V[i][newid];v['name']=origid;v['position']['z']=mx['position']['z'];v['position']['tabOrder']=mx['position']['tabOrder'];V[i][origid]=v;prop(v,'legend').update({'show':lit(True),'fontSize':lit(11),'labelColor':color(WHITE)});prop(v,'dataPoint').pop('fill',None)
h=get(i,'1a30c7011b92f4bab20b');pos(h,(984,170,588,330));d=get(i,'9853bc5a70bba4ac2ac0');pos(d,(212,513,760,278));title(d,'Matched-portfolio HHI change','Adjacent years · full versus shared codes · monetary weighting');prop(d,'legend')['show']=lit(True);prop(d,'legend')['fontSize']=lit(11);qset(d,'Tooltips',[proj('Decomposition',m) for m in ['Within outcome change','Monetary reweighting','Earlier bridge change','Later bridge change']]);cmp=bar(i,'selected decomposition components',(984,513,588,278),'Accounting components','Selected end year · signed HHI change · shared-code design',('DecompositionComponents','Component'),[('DecompositionComponents','Selected accounting component')],fmt=5,clr=SLATE);added(i,cmp,['d73e311a500ca56c18b9','e373c81b62d93930d396']);t=get(i,'9dc0d519a286cc3427a3');pos(t,(215,798,1350,39));textset(t,[('Full change = within + reweighting + both bridges. Profile population does not redefine the matched-code decomposition.',12,AMBER,True)]);ctx=card(i,'structural context',(1120,13,450,60),'Structural','Structural context',14,TEAL);pos(get(i,'9c841aaecec64810daf5'),(204,12,905,65));added(i,ctx,slicers(i))
# Page 07: all 9 models and five sensitivities, precision, lowest-first, permanent conclusion.
i=6;b=get(i,'cae73c364033256e3c73');h=get(i,'372e370311f68c5669ca');mx=get(i,'8c712e162b34aebc42de');s=get(i,'0a02980ccd3a2170d6e4');pos(b,(212,280,640,400));prop(b,'labels')['labelPrecision']=lit(5);set_sort(b,proj('ForecastAggregate','Archived MAE'),False);title(b,'Forecast error — all nine models','Annual-equal MAE · lower is better');pos(h,(865,280,705,245));pos(s,(865,535,705,300));prop(s,'labels')['labelPrecision']=lit(2);set_sort(s,proj('ForecastSensitivity','Scenario','Column',True),False);title(s,'M3 vs M2 — robustness','R01–05 · signed relative skill, not scientific success');prop(s,'dataPoint')['fill']={'solid':{'color':{'expr':{'Measure':{'Expression':{'SourceRef':{'Entity':'ForecastSensitivity'}},'Property':'Sensitivity skill color'}}}}};pos(mx,(212,688,640,146));title(mx,'Archived comparison decisions','Original dispositions · scroll for all archived comparisons');prop(mx,'rowHeaders')['fontSize']=lit(11);prop(mx,'values')['fontSize']=lit(11)
# Fixed conclusion in header: never recalculated. Existing three numeric cards remain.
text(i,'prediction conclusion',(205,76,1365,24),[('OVERALL PREDICTIVE SUCCESS NOT ESTABLISHED  •  Strong historical benchmarks remain essential.',12,AMBER,True)])
# Existing filter labels currently y81, avoid overlap: instead put conclusion in top-right header, title narrower.
conclusion=next(v for v in V[i].values() if v['name']==hashlib.sha256(b'tf-v2:prediction conclusion').hexdigest()[:20]);pos(conclusion,(970,12,600,35));pos(get(i,'aadf74a99e9f1c33cfe5'),(204,12,750,65));textset(conclusion,[('OVERALL PREDICTIVE SUCCESS NOT ESTABLISHED',14,AMBER,True)])
ctx=card(i,'forecast context',(970,47,600,32),'ForecastAggregate','Forecast context',11,TEAL);added(i,ctx,slicers(i));
# Page 08: reader panel with wrap and selected full text; original decision registers retained.
i=7;q=get(i,'1fdd2c5be44b0f0fc560');b=get(i,'8df50d3436273f328fea');mx=get(i,'39a2d08fd804c57a8c1b');cm=get(i,'419d36db95c6786bc8f5');pos(q,(212,435,790,160));title(q,'Qualification register','Select an ID or click a row to inspect · 56 original restrictions');prop(q,'values')['fontSize']=lit(11);prop(q,'rowHeaders')['fontSize']=lit(11);pos(b,(1016,279,556,316));prop(b,'labels')['labelPrecision']=lit(0);title(b,'Original predictive dispositions','192 archived comparisons · integer counts');pos(mx,(212,606,790,230));pos(cm,(1016,606,556,230));
# Dedicated reader with full string as a wrapped row, using native matrix. No selection shows prompt via static heading.
reader=clone(i,matrixtemplate,'restriction reader',(212,280,790,150));reader['visual']['query']={'queryState':{}};qset(reader,'Rows',[proj('Qualifications','ID','Column',True,label='Qualification')]);qset(reader,'Values',[proj('Qualifications','Selected restriction full',label='Complete original restriction')]);title(reader,'Selected qualification — complete text','Use the ID slicer or click a register row');matrixfmt(reader);prop(reader,'values')['fontSize']=lit(13);prop(reader,'rowHeaders')['fontSize']=lit(11)
# Reader would enumerate every ID when unfiltered; use measure that returns text only when outer selection has one ID.
measure('Qualifications','Reader selected only','IF(COUNTROWS(ALLSELECTED(Qualifications[ID]))=1,[Selected restriction full])');qset(reader,'Values',[proj('Qualifications','Reader selected only',label='Complete original restriction')]);added(i,reader,slicers(i),[q['name']]);interaction(i,[q['name']],[reader['name']],lambda s,t:True)
# provenance exact reference, displayed abbreviated hash plus full source register in package.
t=get(i,'8ce226277e29b8ba8779');pos(t,(620,169,940,99));textset(t,[('FROZEN RESEARCH FOUNDATION',17,TEAL,True),('BACI HS92 202601 · 1995–2024 · 6 accepted notebooks',14,WHITE,False),('N06 test archive SHA-256: b695668c708039e3c2f2b993197cc22ad0f38d0ee987f5cef053999773a884f4',11,MUTED,False)])
# Remove non-semantic totals from selected reader and all matrices; exact decisions unchanged.
# New page backgrounds reflect layouts; preserve R3 canvas image for overview.
panels={1:[(201,155,1583,270),(201,279,898,830),(902,279,1583,640),(902,644,1583,830)],2:[(201,155,1583,270),(201,279,916,562),(920,279,1583,562),(201,565,1097,830),(1100,565,1583,830)],3:[(201,155,1583,267),(201,270,857,566),(861,270,1583,566),(201,570,857,830),(861,570,1583,830)],4:[(201,155,1583,270),(201,279,1067,535),(1070,279,1583,535),(201,538,1112,830),(1115,538,1583,830)],5:[(201,163,977,504),(980,163,1583,504),(201,508,977,795),(980,508,1583,795),(201,797,1583,838)],6:[(201,155,1583,270),(201,275,856,684),(860,275,1583,530),(860,532,1583,838),(201,686,856,838)],7:[(201,155,1583,270),(201,275,1010,432),(201,433,1010,600),(1013,275,1583,600),(201,604,1010,838),(1013,604,1583,838)]}
for i in range(1,8):
 im=Image.new('RGB',(1600,900),CANVAS);d=ImageDraw.Draw(im);d.rectangle((0,0,184,900),fill=NAV);d.line((184,0,184,900),fill='#30485D');
 for rect in [(15,20,65,70),(29,20,51,70),(15,36,65,54)]:d.ellipse(rect,outline='#2C6271',width=1)
 d.line((15,45,65,45),fill='#2C6271');d.line((40,20,40,70),fill='#2C6271');d.rectangle((0,104+i*51,4,147+i*51),fill=TEAL)
 for rect in panels[i]:d.rounded_rectangle(rect,radius=8,fill=PANEL)
 im.save(res/f'Canvas_{i+1:02}.png',optimize=True)
# Check and write definitions. Keep original navigation/slicer/reset visual IDs. Do not allow unknown interaction enum.
for i,vs in enumerate(V):
 p=P[i];ids=set(vs);p['visualInteractions']=[x for x in p.get('visualInteractions',[]) if x['source'] in ids and x['target'] in ids];js(pfiles[i],p)
 for vid,v in vs.items():js(pfiles[i].parent/'visuals'/vid/'visual.json',v)
 for f in pfiles[i].parent.glob('visuals/*/visual.json'):
  if f.parent.name not in ids:shutil.rmtree(f.parent)
 ck(f'page {i+1} interactions unique',len({(x['source'],x['target']) for x in p['visualInteractions']})==len(p['visualInteractions']));ck(f'page {i+1} allowed enums',all(x['type'] in {'DataFilter','HighlightFilter','NoFilter','Default'} for x in p['visualInteractions']))
# Preserve source-data and all original expressions; no changes to research inputs.
for n,m in manifest['files'].items():
 if n.startswith('dashboard_data/'):ck('unchanged '+n,sha((root/n).read_bytes())==m['sha256'])
 if n.startswith('TradeFragility.SemanticModel/definition/tables/'):
  old=z.read(pre+n).decode();new=(root/n).read_text();ck('original measures '+n,all(line in new.splitlines() for line in old.splitlines() if line.startswith('\tmeasure ')))
# Store new source register, full new measure definitions and explicit change log.
js(root/'validation/v2_source_register.json',{'base_archive_sha256':sha(zpath.read_bytes()),'new_sources':newsources,'new_tables':newtables,'all_30_existing_tables_unchanged':True});js(root/'validation/v2_metric_dictionary.json',{'new_measures':newmeasures,'new_tables':newtables,'filter_contract':{'P02':'Click partner bar filters relationship history and selected detail; focal and denominator measures unchanged.','P03':'Scatter only uses year, role, scope; focal does not filter scatter.','P04':'Exposure headline uses year and grain, not product; product names exact keyed dictionary.','P05':'Scatter only accepted EQ01 joint support; no chart selections change archived correlations.','P06':'EQ01 population only applies to EQ01 visuals; role affects EQ03; selected year affects only the component chart and selected EQ01 profiles.','P07':'Archived evaluations and decisions unchanged; selection is presentation only.','P08':'Selected qualification reader uses a single ID; no filtering of scientific decision registries.'}})
# Static geometry and binding checks, with exact data source comparison in separate script.
fields={p.stem:set(re.findall(r'^\tcolumn (\w+)',p.read_text(),re.M))|set(re.findall(r"^\tmeasure '([^']+)'",p.read_text(),re.M)) for p in (md/'tables').glob('*.tmdl')}
for i,vs in enumerate(V):
 for v in vs.values():
  pp=v['position'];ck('geometry '+v['name'],min(pp['x'],pp['y'])>=0 and pp['x']+pp['width']<=P[i]['width'] and pp['y']+pp['height']<=P[i]['height']);
  for bucket in v['visual'].get('query',{}).get('queryState',{}).values():
   for pr in bucket['projections']:
    f=next(iter(pr['field'].values()));t=f['Expression']['SourceRef']['Entity'];ck('field '+t+'.'+f['Property'],f['Property'] in fields[t])
 for j,v in enumerate(vs.values()):
  p=v['position']
  for w in list(vs.values())[j+1:]:
   q=w['position'];ck('overlap '+v['name']+' '+w['name'],min(p['x']+p['width'],q['x']+q['width'])<=max(p['x'],q['x']) or min(p['y']+p['height'],q['y']+q['height'])<=max(p['y'],q['y']))
for f in root.rglob('*.json'):json.loads(f.read_text())
js(root/'validation/v2_static_validation.json',{'status':'V2_STATIC_PASS_DESKTOP_PENDING','checks':checks,'passed':len(checks),'failed':0,'visuals_by_page':{p['displayName']:len(v) for p,v in zip(P,V)},'new_tables':newtables,'new_measures':len(newmeasures),'desktop_rendering':'NOT RUN','DAX_engine_execution':'NOT RUN','raw_baci_read':False,'models_fitted':0,'notebooks_modified_or_reexecuted':False})
print('V2 STATIC PASS',len(checks),len(newmeasures),newtables)
