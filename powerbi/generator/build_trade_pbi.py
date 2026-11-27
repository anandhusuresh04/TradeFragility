from pathlib import Path
import argparse, json, zipfile, hashlib, csv, gzip, io, math, uuid, shutil, copy, collections, textwrap
from PIL import Image, ImageDraw, ImageFont

P=argparse.ArgumentParser();P.add_argument('--sources',type=Path,required=True);P.add_argument('--receipt',type=Path,required=True);P.add_argument('--coffee',type=Path,required=True);P.add_argument('--output',type=Path,required=True);a=P.parse_args();root=a.output;root.mkdir(parents=True,exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
def write(p,b):p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def js(p,o):write(p,(json.dumps(o,indent=2,ensure_ascii=False)+'\n').encode())
def txt(p,s):write(p,s.encode())
checks=[]
def ck(name,cond,detail=None):
 checks.append({'check':name,'pass':bool(cond),'detail':detail}); assert cond,name
S='47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8';R='392ab5f551d7bbd40cb8ffb270790115cc850fcb12fb91f12e16510f7e4fe31b'
ck('source archive hash',sha(a.sources.read_bytes())==S);ck('receipt hash',sha(a.receipt.read_bytes())==R)
r=json.loads(a.receipt.read_text()); ck('receipt preservation',r['before']==r['after']);z=zipfile.ZipFile(a.sources);sm=json.loads(z.read('source_manifest.json'));ck('source inventory count',len(sm['files'])==120);ck('manifest receipt binding',sm['source_receipt_sha256']==R)
repo='E:\\DataAnalytics\\Projects\\TradeFragility\\'; source={}
for n,v in sm['files'].items():
 b=z.read('sources/'+n); ck('source member '+n,sha(b)==v['sha256'] and len(b)==v['bytes'] and r['after']['files'][repo+n.replace('/','\\')]==v);source[n]=b
c=zipfile.ZipFile(a.coffee);pref=c.namelist()[0].split('/')[0]+'/'; C=lambda path:c.read(pref+path); CJ=lambda path:json.loads(C(path))
ck('Coffee CRC',c.testzip() is None)
# compact curated inputs; preserve lexical identifiers; no raw transaction access
used={}
def get(suffix):
 ns=[n for n in source if n.endswith(suffix)];assert len(ns)==1,(suffix,ns);n=ns[0];used[n]=sm['files'][n];return source[n]
def rows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
annual=rows(get('/annual_structure.csv'));chap=rows(get('/chapter_composition.csv'));geo=rows(get('/geographic_structure.csv'));entities=rows(get('/entity_exposure_profiles.csv'))
byyear={int(x['year']):x for x in annual};ck('annual years',set(byyear)==set(range(1995,2025)) and len(annual)==30)
names={};
for x in entities:
 code=x['entity_code'];name=x['country_name'];assert name and (code not in names or names[code]==name);names[code]=name
labels={k:f'{v} [{k}]' for k,v in names.items()};ck('entity labels unique',len(set(labels.values()))==len(names))
# Build source data and reference audit independently of DAX. Values remain native thousands USD.
data=root/'dashboard_data';data.mkdir(); schemas={};counts={}
def csvout(name,cols,rr):
 schemas[name]=cols;f=data/(name+'.csv');count=0
 with f.open('w',encoding='utf-8',newline='') as out:
  w=csv.writer(out,lineterminator='\n');w.writerow([x[0] for x in cols]);
  for row in rr:w.writerow(row);count+=1
 counts[name]=count
I='int64';D='double';T='string'
csvout('DimYear',[('Year',I)],[(y,) for y in sorted(byyear)])
chapter_labels={'01': 'Live animals', '02': 'Meat and offal', '03': 'Fish and seafood', '04': 'Dairy, eggs and honey', '05': 'Other animal products', '06': 'Live plants and flowers', '07': 'Vegetables and roots', '08': 'Fruit and nuts', '09': 'Coffee, tea and spices', '10': 'Cereals', '11': 'Milling products', '12': 'Oil seeds and plants', '13': 'Gums and extracts', '14': 'Vegetable plaiting materials', '15': 'Animal and vegetable fats', '16': 'Prepared meat and fish', '17': 'Sugars and confectionery', '18': 'Cocoa and preparations', '19': 'Cereal and milk preparations', '20': 'Prepared fruit and vegetables', '21': 'Other food preparations', '22': 'Beverages and vinegar', '23': 'Food residues and animal feed', '24': 'Tobacco', '25': 'Salt, sulphur, stone and cement', '26': 'Ores, slag and ash', '27': 'Mineral fuels and oils', '28': 'Inorganic chemicals', '29': 'Organic chemicals', '30': 'Pharmaceuticals', '31': 'Fertilizers', '32': 'Dyes, pigments and paints', '33': 'Essential oils and cosmetics', '34': 'Soap and waxes', '35': 'Albuminoids, starches and glues', '36': 'Explosives and matches', '37': 'Photographic goods', '38': 'Miscellaneous chemical goods', '39': 'Plastics and articles', '40': 'Rubber and articles', '41': 'Hides, skins and leather', '42': 'Leather articles and bags', '43': 'Furskins and artificial fur', '44': 'Wood and wood articles', '45': 'Cork and articles', '46': 'Basketware and plaiting', '47': 'Pulp and recovered paper', '48': 'Paper and paperboard', '49': 'Printed materials', '50': 'Silk', '51': 'Wool and animal hair', '52': 'Cotton', '53': 'Other vegetable textile fibres', '54': 'Man-made filaments', '55': 'Man-made staple fibres', '56': 'Wadding, felt and cordage', '57': 'Carpets and floor coverings', '58': 'Special woven fabrics', '59': 'Coated technical textiles', '60': 'Knitted fabrics', '61': 'Knitted apparel', '62': 'Non-knitted apparel', '63': 'Other made-up textiles', '64': 'Footwear', '65': 'Headgear', '66': 'Umbrellas and walking sticks', '67': 'Feathers and artificial flowers', '68': 'Stone, plaster and cement articles', '69': 'Ceramics', '70': 'Glass and glassware', '71': 'Precious stones and metals', '72': 'Iron and steel', '73': 'Iron and steel articles', '74': 'Copper and articles', '75': 'Nickel and articles', '76': 'Aluminium and articles', '78': 'Lead and articles', '79': 'Zinc and articles', '80': 'Tin and articles', '81': 'Other base metals', '82': 'Metal tools and cutlery', '83': 'Miscellaneous metal articles', '84': 'Mechanical machinery', '85': 'Electrical machinery', '86': 'Railway equipment', '87': 'Road vehicles and parts', '88': 'Aircraft and spacecraft', '89': 'Ships and boats', '90': 'Optical and medical instruments', '91': 'Clocks and watches', '92': 'Musical instruments', '93': 'Arms and ammunition', '94': 'Furniture and lighting', '95': 'Toys, games and sports goods', '96': 'Miscellaneous manufactured goods', '97': 'Art and antiques'}
chapter_codes=sorted({x['chapter'] for x in chap}); ck('chapter labels cover observed codes',set(chapter_codes)<=set(chapter_labels))
csvout('DimChapter',[('Code',T),('Label',T)],[(k,k+' | '+chapter_labels[k]) for k in chapter_codes])
for table in ['Focal','Partner']:csvout(table,[('Code',T),('Label',T)],[(k,labels[k]) for k in sorted(labels,key=lambda k:labels[k])])
csvout('Direction',[('Direction',T)],[('Export',),('Import',)])
csvout('Annual',[('Year',I),('ValueNative',D),('Entities',I),('Products',I),('Pairs',I),('Records',I),('YoYPct',D)],[(x['year'],x['positive_value_native'],x['distinct_entities'],x['distinct_products'],x['distinct_bilateral_pairs'],x['rows'],x['value_yoy_pct']) for x in annual])
csvout('Chapter',[('Year',I),('Code',T),('ValueNative',D),('Records',I),('AcceptedShare',D)],[(x['year'],x['chapter'],x['positive_value_native'],x['rows'],x['value_share']) for x in chap])
refs={'annual':{},'chapter':{},'bilateral_cases':[]}; totals={}; all_pairs=[];geo_expected={(int(x['year']),x['role'],x['code']):float(x['value_share']) for x in geo}
for y in range(1995,2025):
 pair=rows(gzip.decompress(get(f'/pair_totals/{y}_full.csv.gz')));keys=set();exp=collections.defaultdict(float);imp=collections.defaultdict(float);values=[];nr=0
 for x in pair:
  e,i=x['exporter_code'],x['importer_code'];v=float(x['trade_value']);n=int(x['record_count']);assert e in labels and i in labels and (e,i) not in keys and v>0 and n>0;keys.add((e,i));exp[e]+=v;imp[i]+=v;values.append(v);nr+=n;all_pairs.append((y,e,i,x['trade_value'],n))
  if y in (1995,2019,2024) and ((e=='156' and i=='842') or (e=='784' and i=='699') or (e=='842' and i=='156')):refs['bilateral_cases'].append({'year':y,'exporter':labels[e],'importer':labels[i],'value_native':v,'records':n})
 av=float(byyear[y]['positive_value_native']); pv=math.fsum(values);cc=[x for x in chap if int(x['year'])==y];cv=math.fsum(float(x['positive_value_native']) for x in cc)
 ck(f'{y} pair annual values/counts',math.isclose(pv,av,rel_tol=2e-12) and nr==int(byyear[y]['rows']) and len(pair)==int(byyear[y]['distinct_bilateral_pairs']) and len(set(exp)|set(imp))==int(byyear[y]['distinct_entities']))
 ck(f'{y} chapter annual totals and share',len({x['chapter'] for x in cc})==len(cc) and math.isclose(cv,av,rel_tol=2e-12) and sum(int(x['rows']) for x in cc)==nr and all(math.isclose(float(x['value_share']),float(x['positive_value_native'])/av,rel_tol=2e-12,abs_tol=1e-15) for x in cc))
 for role,d in [('exporter',exp),('importer',imp)]:ck(f'{y} {role} geography shares',all(math.isclose(v/av,geo_expected[(y,role,k)],rel_tol=2e-11,abs_tol=1e-15) for k,v in d.items()) and set(d)=={k for yy,rr,k in geo_expected if yy==y and rr==role})
 refs['annual'][str(y)]={'value_native':av,'usd_trillion':av/1e9,'entities':int(byyear[y]['distinct_entities']),'products':int(byyear[y]['distinct_products']),'pairs':len(pair),'records':nr,'yoy_pct':byyear[y]['value_yoy_pct']}
 refs['chapter'][str(y)]=[{'code':x['chapter'],'value_native':float(x['positive_value_native']),'share':float(x['value_share'])} for x in sorted(cc,key=lambda x:-float(x['positive_value_native']))[:8]]
 totals[y]={'exporter':exp,'importer':imp}
 ck('finite values '+str(y),all(math.isfinite(v) for v in values))
csvout('Pair',[('Year',I),('ExporterCode',T),('ImporterCode',T),('ValueNative',D),('Records',I)],all_pairs)
# Use original accepted geographic shares, keep roles separate and rank at their own grain.
georows=[]; refs['geography']={}
for y in sorted(byyear):
 refs['geography'][str(y)]={}
 for role in ('exporter','importer'):
  rr=sorted([x for x in geo if int(x['year'])==y and x['role']==role],key=lambda x:(-float(x['value_share']),x['code']))
  ck(f'{y} {role} shares sum to one',math.isclose(math.fsum(float(x['value_share']) for x in rr),1,rel_tol=2e-11))
  refs['geography'][str(y)][role]=[]
  for rank,x in enumerate(rr,1):
   code=x['code']; val=totals[y][role][code]; share=x['value_share']; georows.append((y,role,code,labels[code],share,val,rank))
   if rank<=5:refs['geography'][str(y)][role].append({'code':code,'label':labels[code],'share':float(share),'value_native':val,'rank':rank})
 ck(f'{y} chapter top five unique boundary',len({x['share'] for x in refs['chapter'][str(y)][:6]})==6)
csvout('Geo',[('Year',I),('Role',T),('Code',T),('Label',T),('Share',D),('ValueNative',D),('Rank',I)],georows)
ck('geo rows',counts['Geo']==len(geo))
ck('all pair rows',counts['Pair']==870755)
# Reference cases including selection direction and full focal denominator, independently from generated DAX
for y,di,focal,partner in [(2024,'Export','156','842'),(2024,'Import','156','842'),(2019,'Export','784','699'),(1995,'Import','842','156'),(2024,'Export',None,None),(2024,'Import',None,None),(2024,'Export','156',None),(2024,'Import','156',None)]:
 def matches(x,restrict=True):
  yy,e,i,v,n=x; f,p=(e,i) if di=='Export' else (i,e);return yy==y and (focal is None or f==focal) and (not restrict or partner is None or p==partner)
 assert focal is None or focal in labels;assert partner is None or partner in labels;rr=[x for x in all_pairs if matches(x)];base=[x for x in all_pairs if matches(x,False)];v=math.fsum(float(x[3]) for x in rr);den=math.fsum(float(x[3]) for x in base)
 refs['bilateral_cases'].append({'year':y,'direction':di,'focal':labels.get(focal,'All'),'partner':labels.get(partner,'All'),'value_native':v,'usd_billion':v/1e6,'pairs':len(rr),'records':sum(x[4] for x in rr),'portfolio_denominator_native':den,'share':v/den if den else None})
refs['default_partner_top']=[{'name':labels[k],'usd_billion':v/1e6} for k,v in sorted(totals[2024]['importer'].items(),key=lambda p:-p[1])[:8]]
js(root/'validation'/'expected_values.json',refs);js(root/'validation'/'source_register.json',{'source_archive_sha256':S,'receipt_sha256':R,'coffee_reference_sha256':sha(a.coffee.read_bytes()),'all_120_source_members_verified':True,'used_sources':used,'curated_tables':{t:{'rows':counts[t],'columns':schemas[t],'sha256':sha((data/(t+'.csv')).read_bytes())} for t in schemas}})
# TMDL model, external CSV parameter. Physical year/chapter dimensions; disconnected role selectors enable safe directional semantics.
report=root/'TradeFragility.Report';model=root/'TradeFragility.SemanticModel';md=model/'definition';pd=report/'definition';res=report/'StaticResources/RegisteredResources'
for src,dst in [('CoffeeIntelligence.pbip',root/'TradeFragility.pbip'),('CoffeeIntelligence.Report/definition.pbir',report/'definition.pbir'),('CoffeeIntelligence.Report/definition/version.json',pd/'version.json'),('CoffeeIntelligence.SemanticModel/definition.pbism',model/'definition.pbism'),('CoffeeIntelligence.SemanticModel/definition/database.tmdl',md/'database.tmdl')]:write(dst,C(src).replace(b'CoffeeIntelligence',b'TradeFragility'))
for role,dst in [('Report',report),('SemanticModel',model)]:
 plat=CJ(f'CoffeeIntelligence.{role}/.platform');plat['metadata']['displayName']='TradeFragility';plat['config']['logicalId']=str(uuid.uuid5(uuid.NAMESPACE_URL,'TradeFragility-PBI-Page01-'+role));js(dst/'.platform',plat)
# model culture reference from compatible source (avoid retail linguistic metadata)
txt(md/'model.tmdl','model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\tvalueFilterBehavior: independent\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\nannotation PBI_QueryOrder = '+json.dumps(['DataRoot']+list(schemas))+'\n\nannotation PBI_ProTooling = ["DevMode"]\n\n'+'\n'.join('ref table '+x for x in schemas)+'\n')
rootwin=r'E:\DataAnalytics\Projects\_downloads\TradeFragility_PBI_Page01_R3_Final\dashboard_data'
txt(md/'expressions.tmdl',f'expression DataRoot = "{rootwin}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {uuid.uuid5(uuid.NAMESPACE_URL,"tf-data-root")}\n')
rel=[('Annual','Year','DimYear','Year'),('Chapter','Year','DimYear','Year'),('Pair','Year','DimYear','Year'),('Chapter','Code','DimChapter','Code'),('Geo','Year','DimYear','Year')]
txt(md/'relationships.tmdl','\n\n'.join(f'relationship {uuid.uuid5(uuid.NAMESPACE_URL,"tf-rel-"+"-".join(x))}\n\tfromColumn: {x[0]}.{x[1]}\n\ttoColumn: {x[2]}.{x[3]}' for x in rel)+'\n')
measures=collections.defaultdict(dict)
def m(table,name,expr,fmt=None,description=''):measures[table][name]=(expr,fmt,description)
m('Annual','Selected Year','IF(ISFILTERED(DimYear[Year]), SELECTEDVALUE(DimYear[Year]), 2024)','0','Default 2024 if year cleared; ambiguous multiple-year selection is blank.')
for name,col,div,fmt in [('Global Trade Tn','ValueNative',' / 1000000000','$0.00"T"'),('Reporting Entities','Entities','','#,##0'),('Observed HS Products','Products','','#,##0'),('Directed Pairs','Pairs','','#,##0'),('Underlying Records M','Records',' / 1000000','0.00"M"'),('Global YoY Pct','YoYPct',' / 100','0.0%')]:
 m('Annual',name,f'VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE(SELECTEDVALUE(Annual[{col}]), DimYear[Year] = Y){div})',fmt,'Full annual population only; year selector only.')
m('Annual','Global Trend Tn','IF(HASONEVALUE(Annual[Year]), SUM(Annual[ValueNative]) / 1000000000)','$0.00"T"','Global annual history, independent of selection year.')
m('Annual','Trend YoY','IF(HASONEVALUE(Annual[Year]), SELECTEDVALUE(Annual[YoYPct]) / 100)','0.00%','Year-on-year nominal value change from accepted annual record.')
m('Annual','Global Context','VAR Y = [Selected Year] RETURN IF(ISBLANK(Y), "Select one year", "GLOBAL | " & FORMAT(Y,"0") & " | NOMINAL USD")',None,'Current headline context.')
m('Chapter','Chapter Value Bn','VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE(SUM(Chapter[ValueNative]), DimYear[Year] = Y) / 1000000)','$0.00','Global chapter values; no entity or partner slicing.')
m('Chapter','Chapter Global Share','VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), DIVIDE(CALCULATE(SUM(Chapter[ValueNative]), DimYear[Year] = Y), CALCULATE(SELECTEDVALUE(Annual[ValueNative]), DimYear[Year] = Y)))','0.00%','Denominator is entire accepted annual recorded trade, not selected chapters.')
m('Chapter','Leading Chapter Share','VAR V = [Chapter Global Share] VAR R = RANKX(FILTER(ALLSELECTED(DimChapter[Label]), NOT ISBLANK([Chapter Global Share])), [Chapter Global Share], V, DESC, DENSE) RETURN IF(NOT ISBLANK(V) && R <= 5, V)','0.0%','Top five dense ranks among selected chapters; shares use entire annual denominator.')
m('Pair','Selected Direction','IF(ISFILTERED(Direction[Direction]), SELECTEDVALUE(Direction[Direction]), "Export")',None,'Default export viewpoint; no double counting.')
for name,agg,fmt in [('Flow Native','SUM(Pair[ValueNative])','0.000'),('Flow Records','SUM(Pair[Records])','#,##0'),('Flow Pairs','COUNTROWS(Pair)','#,##0')]:
 expr=f'VAR D = [Selected Direction] RETURN SWITCH(D, "Export", CALCULATE({agg}, TREATAS(VALUES(Focal[Code]),Pair[ExporterCode]), TREATAS(VALUES(Partner[Code]),Pair[ImporterCode])), "Import", CALCULATE({agg}, TREATAS(VALUES(Focal[Code]),Pair[ImporterCode]), TREATAS(VALUES(Partner[Code]),Pair[ExporterCode])))'
 m('Pair',name,expr,fmt,'Role-switching filters applied to the single directed pair fact; no import/export union.')
m('Pair','Selected Flow Bn','VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE([Flow Native], DimYear[Year] = Y) / 1000000)','$0.00','Selected year and role filters; nominal USD billions.')
m('Pair','Selected Flow Pairs','VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE([Flow Pairs], DimYear[Year] = Y))','#,##0','Directed pair count for selected support.')
m('Pair','Portfolio Share','DIVIDE([Selected Flow Bn], CALCULATE([Selected Flow Bn], REMOVEFILTERS(Partner)))','0.00%','Selected partner share of complete selected focal portfolio; no renormalization.')
m('Pair','Leading Partner Bn','VAR V = [Selected Flow Bn] VAR R = RANKX(FILTER(ALLSELECTED(Partner[Label]), NOT ISBLANK([Selected Flow Bn])), [Selected Flow Bn], V, DESC, DENSE) RETURN IF(NOT ISBLANK(V) && R <= 8, V)','$0.0','Top eight dense ranks within selected role/partner support; ties retained.')
m('Pair','Flow History Bn','IF(HASONEVALUE(DimYear[Year]), [Flow Native] / 1000000)','$0.0','All years, actual directed flows; missing records stay blank.')
m('Pair','Bilateral Context','VAR Y = [Selected Year] VAR D = [Selected Direction] VAR V = [Selected Flow Bn] RETURN IF(ISBLANK(Y) || ISBLANK(D), "Select one year and direction", IF(ISBLANK(V), "No recorded flow on selected support", D & " | " & FORMAT(Y,"0") & " | $" & FORMAT(V,"#,##0.0") & "B | " & FORMAT([Portfolio Share],"0.0%") & " of focal selection"))',None,'Descriptive evidence only; no causal inference.')
# Accepted annual context and independently reconciled geographic views.
m('Annual','Reference Context','VAR Y = [Selected Year] RETURN IF(ISBLANK(Y), "Select exactly one reference year", IF(ISFILTERED(DimYear[Year]), "Selected year: ", "Latest available: ") & FORMAT(Y,"0"))',None,'Explicit selected vs cleared reference year.')
m('Annual','Peak Trade Tn','CALCULATE(MAX(Annual[ValueNative]), REMOVEFILTERS(DimYear), REMOVEFILTERS(Annual)) / 1000000000','$0.00"T"','Peak in frozen 1995–2024 annual series, not real trade volume.')
m('Annual','Peak Year','VAR P = [Peak Trade Tn] RETURN CALCULATE(MIN(Annual[Year]), REMOVEFILTERS(DimYear), FILTER(ALL(Annual), ABS(Annual[ValueNative] / 1000000000 - P) < 0.000000001))','0','Earliest year at frozen nominal value peak.')
m('Annual','Change from Peak','IF(NOT ISBLANK([Selected Year]), DIVIDE([Global Trade Tn], [Peak Trade Tn]) - 1)','0.00%','Selected year nominal value relative to full-period nominal peak; blank when selection unsupported.')
m('Annual','Research Takeaway','VAR Y = [Selected Year] VAR G = [Global YoY Pct] VAR P = [Change from Peak] RETURN IF(ISBLANK(Y), "Select one year", IF(ISBLANK(G), "First observed year; no prior-year comparison", FORMAT(G,"+0.00%;-0.00%;0.00%") & " vs prior year") & " | " & IF(ABS(P)<0.000000001,"Period peak",FORMAT(ABS(P),"0.00%") & " below " & FORMAT([Peak Year],"0") & " peak"))',None,'Nominal change only, full annual population.')
m('Chapter','Visible Chapter Value Bn','IF(NOT ISBLANK([Leading Chapter Share]), [Chapter Value Bn])','$#,##0.00"B"','Tooltip gated by visible chapter rank.')
for role,label in [('exporter','Export'),('importer','Import')]:
 m('Geo',label+' Top Share',f'VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE(SELECTEDVALUE(Geo[Share]), DimYear[Year] = Y, Geo[Role] = "{role}", Geo[Rank] <= 5))','0.0%','Top five accepted reporting entities, same-role full global annual denominator.')
 m('Geo',label+' Value Bn',f'VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE(SELECTEDVALUE(Geo[ValueNative]), DimYear[Year] = Y, Geo[Role] = "{role}", Geo[Rank] <= 5) / 1000000)','$#,##0.00"B"','Nominal USD billion; one reporting entity/year/role.')
 m('Geo',label+' Rank',f'VAR Y = [Selected Year] RETURN IF(NOT ISBLANK(Y), CALCULATE(SELECTEDVALUE(Geo[Rank]), DimYear[Year] = Y, Geo[Role] = "{role}", Geo[Rank] <= 5))','0','Deterministic rank by accepted share, lexical code tie-break.')
# R3: full annual population summary; ignores chapter focus, roles remain separate.
m('Annual','Structure Takeaway','VAR Y = [Selected Year] VAR A = CALCULATE(SELECTEDVALUE(Annual[ValueNative]), DimYear[Year] = Y) VAR C = TOPN(5, CALCULATETABLE(Chapter, REMOVEFILTERS(DimChapter), DimYear[Year] = Y), Chapter[ValueNative], DESC, Chapter[Code], ASC) VAR E = SUMX(FILTER(ALL(Geo), Geo[Year] = Y && Geo[Role] = "exporter" && Geo[Rank] <= 5), Geo[Share]) VAR I = SUMX(FILTER(ALL(Geo), Geo[Year] = Y && Geo[Role] = "importer" && Geo[Rank] <= 5), Geo[Share]) RETURN IF(ISBLANK(Y) || ISBLANK(A) || A <= 0, "Select one reference year", "Top five shares of annual trade | HS chapters " & FORMAT(DIVIDE(SUMX(C, Chapter[ValueNative]), A), "0.0%") & "  ·  Exporters " & FORMAT(E, "0.0%") & "  ·  Importers " & FORMAT(I, "0.0%"))',None,'Top five full annual chapters by nominal value, deterministic code tie-break; top five shares separately by endpoint role; never add these percentages. Not affected by chapter focus.')
for t,cols in schemas.items():
 tag=lambda n:str(uuid.uuid5(uuid.NAMESPACE_URL,'tf-'+t+'-'+n))
 lines=['table '+t,'\tlineageTag: '+tag('table'),'']
 for name,(expr,fmt,desc) in measures[t].items():
  lines+=['\tmeasure \''+name+'\' = '+expr]+(['\t\tformatString: '+fmt] if fmt else [])+['\t\tlineageTag: '+tag(name),'']
 for col,typ in cols:
  lines+=['\tcolumn '+col,'\t\tdataType: '+typ,'\t\tlineageTag: '+tag(col),'\t\tsummarizeBy: none','\t\tsourceColumn: '+col]+(['\t\tisHidden'] if col in ('ValueNative','AcceptedShare','YoYPct','Records','Entities','Products','Pairs','ExporterCode','ImporterCode','Code') else [])+['']
 mt={'int64':'Int64.Type','double':'type number','string':'type text'};types=', '.join('{"'+col+'", '+mt[typ]+'}' for col,typ in cols)
 lines+=['\tpartition '+t+' = m','\t\tmode: import','\t\tsource =','\t\t\t\tlet',f'\t\t\t\t\tSource = Csv.Document(File.Contents(DataRoot & "\\{t}.csv"), [Delimiter=",", Columns={len(cols)}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),','\t\t\t\t\tHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),','\t\t\t\t\tTyped = Table.TransformColumnTypes('+('Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, {"YoYPct"})' if t=='Annual' else 'Headers')+', {'+types+'}, "en-US")','\t\t\t\tin','\t\t\t\t\tTyped','','\tannotation PBI_ResultType = Table','']
 txt(md/'tables'/f'{t}.tmdl','\n'.join(lines))
# known-good PBIR native templates
C0={'canvas':'#0B1728','nav':'#10243A','panel':'#14283D','raised':'#193449','white':'#F2F5F8','muted':'#AEC2D2','teal':'#39C6B2','amber':'#E7BB73','line':'#2B455D'}
refpage='fed0dd51e9a23d6f3402'; pbase=CJ('CoffeeIntelligence.Report/definition/pages/'+refpage+'/page.json'); templates={}
for n in c.namelist():
 if n.endswith('/visual.json'):
  v=json.loads(c.read(n));templates.setdefault(v['visual']['visualType'],v)
def lit(x):return {'expr':{'Literal':{'Value':x}}}
def s(x):return lit("'"+x.replace("'","''")+"'")
def n(x):return lit(str(x)+'D')
def b(x):return lit('true' if x else 'false')
def fill(x):return {'solid':{'color':s(x)}}
def vc(d,k):return d['visual'].setdefault('visualContainerObjects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def obj(d,k):return d['visual'].setdefault('objects',{}).setdefault(k,[{'properties':{}}])[0]['properties']
def proj(table,f,kind='Column',active=False):
 d={'field':{kind:{'Expression':{'SourceRef':{'Entity':table}},'Property':f}},'queryRef':table+'.'+f,'nativeQueryRef':f}
 if active:d['active']=True
 return d
pages=['01 Global Trade Observatory','02 Bilateral Trade Explorer','03 Concentration Intelligence','04 Product & Endpoint Exposure','05 Economic Intelligence','06 Structural Discoveries','07 Predictive Intelligence','08 Research Reliability']; pageids=[hashlib.sha1(('tf-page-'+str(i)).encode()).hexdigest()[:20] for i in range(8)];out=[]; allvis={}; current=0

def add(kind,rect,title='',sub='',bg=None):
 d=copy.deepcopy(templates[kind]);d.pop('filterConfig',None);d['name']=hashlib.sha1(f'tf-{current}-{len(out)}'.encode()).hexdigest()[:20];x,y,w,h=rect;d['position']={'x':x,'y':y,'width':w,'height':h,'z':(len(out)+1)*1000,'tabOrder':(len(out)+1)*1000};v=d['visual'];v['drillFilterOtherVisuals']=False
 vc(d,'title').update({'show':b(bool(title)),'text':s(title),'fontSize':n(17),'fontColor':fill(C0['white']),'bold':b(False),'fontFamily':s('Georgia')});vc(d,'subTitle').update({'show':b(bool(sub)),'text':s(sub),'fontSize':n(11),'fontColor':fill(C0['muted'])});vc(d,'background').update({'show':b(bool(bg)),'color':fill(bg or C0['panel']),'transparency':n(0 if bg else 100)});vc(d,'border')['show']=b(False);out.append(d);return d

def text(rect,lines):
 d=add('textbox',rect);d['visual']['objects']['general'][0]['properties']['paragraphs']=[{'textRuns':[{'value':v,'textStyle':{'fontFamily':f,'fontSize':str(sz)+'pt','fontWeight':w,'color':col}}]} for v,sz,col,w,f in lines];return d

def card(rect,t,m,title,size=26,accent=None):
 d=add('card',rect,title);d['visual']['query']={'queryState':{'Values':{'projections':[proj(t,m,'Measure')]}}};vc(d,'title').update({'fontSize':n(11),'fontColor':fill(C0['muted']),'fontFamily':s('Segoe UI')});obj(d,'labels').update({'fontSize':n(size),'color':fill(accent or C0['white']),'labelDisplayUnits':n(1)});return d

def slicer(rect,t,f,title,single=False):
 d=add('slicer',rect,title,bg=C0['raised']);d['visual']['query']={'queryState':{'Values':{'projections':[proj(t,f,active=True)]}}};vc(d,'title').update({'fontSize':n(10),'fontFamily':s('Segoe UI'),'fontColor':fill(C0['muted'])});obj(d,'selection').update({'singleSelect':b(single),'multiSelect':b(False),'selectAllCheckboxEnabled':b(not single)});obj(d,'items').update({'fontColor':fill(C0['white']),'background':fill(C0['raised']),'textSize':n(12)});return d

def chart(kind,rect,title,sub,cat,metric,tip=[],asc=False):
 d=add(kind,rect,title,sub);v=d['visual'];v['query']={'queryState':{'Category':{'projections':[proj(*cat,active=True)]},'Y':{'projections':[proj(*metric,'Measure')]}},'sortDefinition':{'sort':[{'field':proj(*cat)['field'] if asc else proj(*metric,'Measure')['field'],'direction':'Ascending' if asc else 'Descending'}],'isDefaultSort':True}}
 if tip:v['query']['queryState']['Tooltips']={'projections':[proj(*p,'Measure') for p in tip]}
 obj(d,'labels').update({'show':b(kind!='lineChart'),'labelDisplayUnits':n(1),'labelPrecision':n(1),'fontSize':n(12),'color':fill(C0['white'])})
 for k in ['categoryAxis','valueAxis']:obj(d,k).update({'showAxisTitle':b(False),'fontSize':n(12),'labelColor':fill(C0['muted'])})
 obj(d,'valueAxis')['labelDisplayUnits']=n(1)
 if kind=='lineChart':obj(d,'markers')['show']=b(False);obj(d,'legend')['show']=b(False)
 return d

def background(page):
 height=940 if page==0 else 900; im=Image.new('RGB',(1600,height),C0['canvas']);d=ImageDraw.Draw(im);d.rectangle((0,0,184,height),fill=C0['nav']);d.line((184,0,184,height),fill=C0['line'],width=1)
 for box in [(15,20,65,70),(29,20,51,70),(15,36,65,54)]:d.ellipse(box,outline='#2C6271',width=1)
 d.line((15,45,65,45),fill='#2C6271');d.line((40,20,40,70),fill='#2C6271');d.rectangle((0,104+page*51,4,147+page*51),fill=C0['teal'])
 if page==0:
  for box in [(201,150,1583,267),(201,279,1001,553),(1013,279,1583,553),(201,565,858,840),(870,565,1583,840),(201,844,1583,889)]:d.rounded_rectangle(box,radius=8,fill=C0['panel'])
  for x in [560,810,1060,1320]:d.line((x,166,x,250),fill=C0['line'])
 else:d.rounded_rectangle((201,155,1583,650),radius=9,fill=C0['panel'])
 f=res/f'Canvas_{page+1:02}.png';f.parent.mkdir(parents=True,exist_ok=True);im.save(f,optimize=True)

def button(rect,label,action,target=None,active=False):
 d=add('actionButton',rect);v=d['visual'];pr=vc(d,'visualLink');pr.update({'show':b(True),'type':s(action),'tooltip':s(label)})
 if target is not None:pr['navigationSection']=s(target)
 v['objects']['text'][1]['properties'].update({'text':s(label),'fontSize':n(11),'fontColor':fill(C0['white'] if active else C0['muted'])})
 v['objects']['fill'][1]['properties']['fillColor']=fill('#23645F' if active else C0['nav']);return d

def rail(page):
 text((70,20,110,65),[('TRADE',12,C0['white'],'bold','Segoe UI'),('FRAGILITY',11,C0['teal'],'bold','Segoe UI')]);short=['Observatory','Bilateral','Concentration','Product exposure','Economy','Discoveries','Prediction','Reliability']
 for i,x in enumerate(short):button((10,104+i*51,164,43),f'{i+1:02}  {x}','PageNavigation',pageids[i],i==page)
 text((14,534,158,110),[('REPORT INDEX',10,C0['teal'],'bold','Segoe UI'),('Ctrl + click to navigate in Desktop edit mode. Pages 02–08 are planned.',11,C0['muted'],'normal','Segoe UI')]);text((14,754,158,110),[('1995–2024',16,C0['white'],'bold','Georgia'),('Frozen BACI evidence',10,C0['muted'],'normal','Segoe UI'),('PAGE 01  /  R3',10,C0['amber'],'bold','Segoe UI')])

def save_page(i,interactions):
 pg=copy.deepcopy(pbase);pg['name']=pageids[i];pg['height']=940 if i==0 else 900;pg['displayName']=pages[i]+('' if i==0 else ' (planned)');prop=pg['objects']['background'][0]['properties'];name=f'Canvas_{i+1:02}.png';prop['color']=fill(C0['canvas']);prop['image']['image']['name']=s(name);prop['image']['image']['url']['expr']['ResourcePackageItem']['ItemName']=name;pg['objects']['outspace'][0]['properties']['color']=fill(C0['canvas']);pg['visualInteractions']=interactions
 dest=pd/'pages'/pageids[i];js(dest/'page.json',pg)
 for d in out:js(dest/'visuals'/d['name']/'visual.json',d)
 allvis[i]=copy.deepcopy(out);background(i)

rail(0);text((204,12,860,64),[('GLOBAL TRADE OBSERVATORY',24,C0['white'],'normal','Georgia'),('RECORDED MERCHANDISE  /  FROZEN HS92  /  GLOBAL POPULATION',11,C0['teal'],'bold','Segoe UI')])
# Large unclipped native cards; title separate, so the numerical callout has the full height.
gctx=card((1110,13,468,57),'Annual','Reference Context','',16,C0['teal'])
text((204,77,295,23),[('REFERENCE YEAR  •  ALL = LATEST',10,C0['muted'],'bold','Segoe UI')]);text((511,77,427,23),[('CHAPTER FOCUS  •  COMPOSITION ONLY',10,C0['muted'],'bold','Segoe UI')]);sy=slicer((204,101,295,45),'DimYear','Year','',True);sc=slicer((511,101,427,45),'DimChapter','Label','');vc(sy,'title')['show']=b(False);vc(sc,'title')['show']=b(False)
text((950,82,433,58),[('Global scope • select one reference year',11,C0['white'],'bold','Segoe UI'),('Year does not shorten the historical trend.',10,C0['muted'],'normal','Segoe UI')])
reset=button((1400,90,178,46),'CLEAR FILTERS','ClearAllSlicers',active=True);vc(reset,'visualLink')['tooltip']=s('Clear slicers. Latest available reference year (2024); all chapters.')
kp=[]
for x,w,name,title,sz,ac in [(211,340,'Global Trade Tn','RECORDED TRADE · NOMINAL USD',33,C0['amber']),(571,230,'Reporting Entities','REPORTING ENTITIES',26,None),(821,230,'Observed HS Products','OBSERVED HS PRODUCTS',26,None),(1071,240,'Directed Pairs','DIRECTED BILATERAL PAIRS',26,None),(1331,240,'Underlying Records M','UNDERLYING RECORDS',26,None)]:
 text((x,157,w,29),[(title,11,C0['muted'],'bold','Segoe UI')]);kp.append(card((x,187,w,74),'Annual',name,'',sz,ac))
trend=chart('lineChart',(212,285,779,214),'Thirty years of recorded trade','1995–2024 · nominal USD trillions · peak comparison uses full period',('Annual','Year'),('Annual','Global Trend Tn'),[('Annual','Trend YoY')],asc=True)
# Categorical annual axis + straight lines. Keep only supported existing format structures.
obj(trend,'categoryAxis').update({'axisType':s('continuous'),'start':n(1995),'end':n(2024)});obj(trend,'lineStyles').update({'lineChartType':s('straight'),'strokeWidth':n(2.5)})
insight=card((212,502,779,46),'Annual','Research Takeaway','',15,C0['amber'])
chapter=chart('clusteredBarChart',(1024,285,548,262),'Leading HS chapters','Top 5 in selection · share of complete annual value',('DimChapter','Label'),('Chapter','Leading Chapter Share'),[('Chapter','Visible Chapter Value Bn')])
ex=chart('clusteredBarChart',(212,572,636,260),'Leading exporter entities','Top 5 reporting codes · annual share · common 0–20% scale',('Geo','Label'),('Geo','Export Top Share'),[('Geo','Export Value Bn'),('Geo','Export Rank')])
im=chart('clusteredBarChart',(881,572,691,260),'Leading importer entities','Top 5 reporting codes · annual share · common 0–20% scale',('Geo','Label'),('Geo','Import Top Share'),[('Geo','Import Value Bn'),('Geo','Import Rank')])
# Distinct role colors. Native dataPoint defaultColor, not a static image.
for chart_obj,col in [(chapter,'#7BB5C7'),(ex,C0['teal']),(im,'#7197B5')]:
 obj(chart_obj,'dataPoint')['fill']=fill(col)
# Shared 0–20% scale covers all accepted exporter/importer annual shares; Desktop selects tick intervals.
ck('common geographic axis covers every observed share',max(float(x['value_share']) for x in geo) < .20)
for chart_obj in (ex,im):obj(chart_obj,'valueAxis').update({'start':n(0),'end':n(.20)})
for chart_obj in (trend,chapter,ex,im):
 vc(chart_obj,'title')['fontSize']=n(16);vc(chart_obj,'subTitle')['fontSize']=n(11)
 for axis in ('categoryAxis','valueAxis'):obj(chart_obj,axis).update({'fontSize':n(13),'labelColor':fill('#C4D5E1')})
 obj(chart_obj,'valueAxis').update({'gridlineColor':fill('#3D566B')})
 if chart_obj is not trend:obj(chart_obj,'labels')['fontSize']=n(13)
# Display aliases only: keep semantic references, sorting and expressions exactly unchanged.
aliases={'Label':'Reporting entity','Global Trend Tn':'Recorded trade (USD T)','Trend YoY':'Nominal annual change','Leading Chapter Share':'Share of annual trade','Visible Chapter Value Bn':'Chapter value (USD B)','Export Top Share':'Global export share','Export Value Bn':'Recorded exports (USD B)','Export Rank':'Exporter rank','Import Top Share':'Global import share','Import Value Bn':'Recorded imports (USD B)','Import Rank':'Importer rank'}
for chart_obj in (trend,chapter,ex,im):
 for bucket in chart_obj['visual']['query']['queryState'].values():
  for pr in bucket['projections']:
   prop=next(iter(pr['field'].values()))['Property'];alias='HS chapter' if chart_obj is chapter and prop=='Label' else aliases.get(prop)
   if alias:pr['displayName']=alias

# Scientific footer: no aggregation of directions, no inferred routes.
text((203,890,1380,50),[('SOURCE  BACI HS92 202601  •  Values in nominal USD; not real trade volumes.  •  Export and import are separate views of the same recorded flows.',11,C0['muted'],'normal','Segoe UI'),('Reporting codes are not invariant territories. Geographic rankings preserve every entity in the denominator; no unverified coordinates or physical shipping routes.',10,C0['muted'],'normal','Segoe UI')])
structure=card((212,844,1360,45),'Annual','Structure Takeaway','',14,C0['white'])
analytical=[gctx,*kp,trend,insight,chapter,ex,im,structure]; slicers=[sy,sc]; allow={sy['name']:{x['name'] for x in kp+[gctx,insight,chapter,ex,im,structure]},sc['name']:{chapter['name']}}
inter=[]
for sv in slicers+[trend,chapter,ex,im]:
 for tv in slicers+analytical:
  if sv['name']==tv['name']:continue
  enabled=tv['name'] in allow.get(sv['name'],set());inter.append({'source':sv['name'],'target':tv['name'],'type':'DataFilter' if enabled else 'NoFilter'})
save_page(0,inter)
for i in range(1,8):
 current=i;out=[];rail(i);text((204,14,1280,75),[(pages[i][3:].upper(),26,C0['white'],'normal','Georgia'),('PLANNED PAGE  /  NOT IMPLEMENTED IN PAGE 01 R3',12,C0['amber'],'bold','Segoe UI')]);text((240,190,1250,210),[('Awaiting the Page 01 compatibility checkpoint',25,C0['white'],'normal','Georgia'),('This is a reserved report tab, not a completed analytical page. The next seven pages will use the accepted research evidence after local testing.',16,C0['muted'],'normal','Segoe UI'),('Return using the Observatory navigation button or report tab.',15,C0['teal'],'normal','Segoe UI')]);save_page(i,[])
pgs=CJ('CoffeeIntelligence.Report/definition/pages/pages.json');pgs['pageOrder']=pageids;pgs['activePageName']=pageids[0];js(pd/'pages/pages.json',pgs)
rr=CJ('CoffeeIntelligence.Report/definition/report.json');rr['themeCollection']['customTheme']['name']='TradeFragilityTheme.json';rr['resourcePackages'][1]['items']=[{'name':'TradeFragilityTheme.json','path':'TradeFragilityTheme.json','type':'CustomTheme'}]+[{'name':f'Canvas_{i+1:02}.png','path':f'Canvas_{i+1:02}.png','type':'Image'} for i in range(8)];rr['settings']['defaultDrillFilterOtherVisuals']=False;js(pd/'report.json',rr)
write(report/'StaticResources/SharedResources/BaseThemes/Fluent2-CY26SU11.json',C('CoffeeIntelligence.Report/StaticResources/SharedResources/BaseThemes/Fluent2-CY26SU11.json'))
js(res/'TradeFragilityTheme.json',{'name':'TradeFragility | Institutional Navy and Teal','dataColors':[C0['teal'],'#7197B5',C0['amber'],'#8BB6AD','#B4C7D7','#597D99'],'foreground':C0['white'],'background':C0['panel'],'tableAccent':C0['teal'],'good':C0['teal'],'neutral':C0['amber'],'bad':'#C87570'})
# dictionary and exact scope contract
js(root/'validation'/'metric_dictionary.json',{'unit':'Source value is thousand nominal USD; divide by 1e9 for USD trillions, 1e6 for USD billions.','measures':{t:{nm:{'dax':v[0],'format':v[1],'scope':v[2]} for nm,v in mm.items()} for t,mm in measures.items()},'table_grains':{'Annual':'year; full population','Chapter':'year × HS chapter; full population','Pair':'year × exporter code × importer code; full recorded population; retained for Page 02','Geo':'year × endpoint role × BACI reporting code; accepted share; amount independently reconciled from Pair','DimYear':'year','DimChapter':'chapter code','Focal':'reporting entity code, disconnected role selector','Partner':'counterpart entity code, disconnected role selector','Direction':'import/export, disconnected role selector'},'filter_contract':{'year':'one year; cleared explicitly means latest 2024; historical trend unaffected','chapter':'composition visual only; full global denominator; rank within selected support','geography':'top 5 separately per endpoint role, no spatial coordinates; all entity values remain in denominator','bilateral':'retained in model for planned Page 02, not presented on Page 01','all_chart_interactions':'disabled to protect independent analytical panels','reset':'ClearAllSlicers restores clear state, labelled latest 2024 and all chapters'},'chapter_label_note':'Editorial abbreviated HS chapter labels, not full legal headings. Codes and values unchanged. Source reference: https://comtradeplus.un.org/en/reference-tables?table=cmd%3AH0 ; full official HS92 title table could not be fetched; verify labels before public release.'})
ck('all interaction enums valid',all(x['type'] in {'Default','DataFilter','HighlightFilter','NoFilter'} for x in inter)); ck('interaction whitelist exact', {(x['source'],x['target']) for x in inter if x['type']=='DataFilter'} == {(src,tgt) for src,targets in allow.items() for tgt in targets}); ck('chart cross-filter all disabled',all(x['type']=='NoFilter' for x in inter if x['source'] in {trend['name'],chapter['name'],ex['name'],im['name']})); ck('headline titles separated from values',all(vc(x,'title')['show']==b(False) and x['position']['height']>=74 for x in kp)); ck('no duplicate historical visual',sum(x['visual']['visualType']=='lineChart' for x in allvis[0])==1)
for i,vv in allvis.items():
 for d in vv:
  if d['visual']['visualType']=='actionButton':
   pp=vc(d,'visualLink');action=pp['type']['expr']['Literal']['Value'];
   if action=="'PageNavigation'":ck('navigation destination '+d['name'],pp['navigationSection']['expr']['Literal']['Value'].strip("'") in pageids)

for i,vv in allvis.items():
 for j,d in enumerate(vv):
  p=d['position'];ck(f'visual {i} {j} bounds',p['x']>=0 and p['y']>=0 and p['x']+p['width']<=1600 and p['y']+p['height']<=(940 if i==0 else 900))
  for other in vv[j+1:]:
   q=other['position'];assert not(p['x']<q['x']+q['width'] and q['x']<p['x']+p['width'] and p['y']<q['y']+q['height'] and q['y']<p['y']+p['height']), (i,j,p,q)
  for role in d['visual'].get('query',{}).get('queryState',{}).values():
   for pr in role['projections']:
    k,f=next(iter(pr['field'].items()));t=f['Expression']['SourceRef']['Entity'];prop=f['Property'];ck(f'field binding {i}/{j}/{t}/{prop}',prop in (dict(schemas[t]) if k=='Column' else measures[t]))
ck('unique visual ids',len({d['name'] for vv in allvis.values() for d in vv})==sum(map(len,allvis.values())))
ck('interactions refer to Page01 visuals',all(x['source'] in {v['name'] for v in allvis[0]} and x['target'] in {v['name'] for v in allvis[0]} for x in inter))
for pkg in rr['resourcePackages']:
 for it in pkg['items']:ck('resource '+it['name'],(report/'StaticResources'/pkg['name']/it['path']).is_file())
for f in root.rglob('*.json'):json.loads(f.read_text())
ck('JSON parse',True);ck('all layouts non-overlapping',True);ck('source archives unchanged',sha(a.sources.read_bytes())==S and sha(a.receipt.read_bytes())==R)
# Actual DAX query view acceptance script. TREATAS avoids depending on visual interaction for numerical check.
txt(root/'validation'/'Desktop_Acceptance.dax','''EVALUATE\nCALCULATETABLE(ROW("Year", [Selected Year], "Global Trade Tn", [Global Trade Tn], "Entities", [Reporting Entities], "HS Products", [Observed HS Products], "Pairs", [Directed Pairs], "Records M", [Underlying Records M]), TREATAS({2024}, DimYear[Year]))\n\nEVALUATE\nSUMMARIZECOLUMNS(Annual[Year], "Global Trade Tn", [Global Trend Tn])\nORDER BY Annual[Year]\n\nEVALUATE\nCALCULATETABLE(SUMMARIZECOLUMNS(DimChapter[Label], "Share", [Chapter Global Share], "USD Bn", [Chapter Value Bn]), TREATAS({2024}, DimYear[Year]))\n\nEVALUATE\nCALCULATETABLE(ROW("Flow USD Bn", [Selected Flow Bn], "Full focal share", [Portfolio Share], "Pairs", [Selected Flow Pairs], "Global unchanged", [Global Trade Tn]), TREATAS({2024},DimYear[Year]), TREATAS({"Export"},Direction[Direction]), TREATAS({"156"},Focal[Code]), TREATAS({"842"},Partner[Code]))\n\nEVALUATE\nCALCULATETABLE(ROW("Flow USD Bn", [Selected Flow Bn], "Full focal share", [Portfolio Share], "Pairs", [Selected Flow Pairs], "Global unchanged", [Global Trade Tn]), TREATAS({2024},DimYear[Year]), TREATAS({"Import"},Direction[Direction]), TREATAS({"156"},Focal[Code]), TREATAS({"842"},Partner[Code]))\n''')
# Additional R2 acceptance queries. Run each EVALUATE block separately in Desktop.
qa=root/'validation'/'Desktop_Acceptance.dax'
with qa.open('a',encoding='utf-8') as f:f.write('''
// R2: default cleared state and exact annual insight
EVALUATE
ROW("Reference",[Reference Context],"Trade Tn",[Global Trade Tn],"YoY",[Global YoY Pct],"Peak year",[Peak Year],"Peak Tn",[Peak Trade Tn],"Change from peak",[Change from Peak],"Takeaway",[Research Takeaway])

EVALUATE
CALCULATETABLE(ROW("Reference",[Reference Context],"Trade Tn",[Global Trade Tn],"YoY",[Global YoY Pct],"Peak year",[Peak Year],"Change from peak",[Change from Peak]),TREATAS({1995},DimYear[Year]))

EVALUATE
CALCULATETABLE(SUMMARIZECOLUMNS(Geo[Label],"Share",[Export Top Share],"USD Bn",[Export Value Bn],"Rank",[Export Rank]),TREATAS({2024},DimYear[Year]))
ORDER BY [Rank]

EVALUATE
CALCULATETABLE(SUMMARIZECOLUMNS(Geo[Label],"Share",[Import Top Share],"USD Bn",[Import Value Bn],"Rank",[Import Rank]),TREATAS({2024},DimYear[Year]))
ORDER BY [Rank]

EVALUATE
CALCULATETABLE(SUMMARIZECOLUMNS(DimChapter[Label],"Share",[Leading Chapter Share],"USD Bn",[Visible Chapter Value Bn]),TREATAS({2024},DimYear[Year]))
ORDER BY [Share] DESC

EVALUATE
CALCULATETABLE(ROW("Full global trade Tn",[Global Trade Tn],"Selected chapter share",[Chapter Global Share],"Visible chapter share",[Leading Chapter Share]),TREATAS({2024},DimYear[Year]),TREATAS({"01"},DimChapter[Code]))

EVALUATE
CALCULATETABLE(ROW("Reference",[Reference Context],"Trade Tn",[Global Trade Tn],"Change from peak",[Change from Peak]),TREATAS({2023,2024},DimYear[Year]))
''')
with qa.open('a',encoding='utf-8') as f:f.write('''
// R3: annual structure takeaway, invariant to chapter focus; compare expected_values and r3_structure_reference.json.
EVALUATE
CALCULATETABLE(ROW("Summary", [Structure Takeaway]), TREATAS({2024}, DimYear[Year]))

EVALUATE
CALCULATETABLE(ROW("Summary", [Structure Takeaway]), TREATAS({2024}, DimYear[Year]), TREATAS({"85"}, DimChapter[Code]))

EVALUATE
CALCULATETABLE(ROW("Summary", [Structure Takeaway]), TREATAS({2019}, DimYear[Year]))
''')
# docs and verification utility
js(root/'validation'/'static_validation.json',{'status':'PAGE01_R3_STATIC_ACCEPTANCE_PASS_DESKTOP_PENDING','check_count':len(checks),'checks':checks,'tables':counts,'measures':sum(map(len,measures.values())),'page01_visuals':len(allvis[0]),'implemented_pages':1,'planned_tabs':7,'desktop_open_refresh_dax_render_interactions':'NOT RUN','official_json_schema_validation':'NOT RUN (schema network unavailable; Coffee schema versions reused)','tmdl_engine_parse':'NOT RUN','raw_baci_read':False,'models_fitted':0,'notebooks_executed':0})
txt(root/'READ_ME_FIRST.md',fr'''# TradeFragility — Page 01 R3

**R3 candidate. R2 passed five user-facing tests; R3 Desktop acceptance pending.** Target: Power BI Desktop 2.160.1151.0. New isolated workspace, do not overwrite R1 or R2. No research reruns, raw transaction access or model fits.

## Open
1. Extract the ZIP into `E:\DataAnalytics\Projects\_downloads`. The contained folder is `TradeFragility_PBI_Page01_R3_Final`.
2. From the extracted folder run `python verify_package.py` before opening/saving. Open `TradeFragility.pbip`, Home > Refresh. The M parameter DataRoot points to `{rootwin}`; change only that parameter if extracted elsewhere.
3. Sidebar uses native PageNavigation actions. Ctrl+click in Desktop edit mode. Pages 02–08 remain planned; no invented content. Clear Filters uses native ClearAllSlicers.

## Default and filter semantics
Cleared year slicer visibly says All; the adjacent caption states All = latest, and a dynamic reference card states Latest available: 2024. This deliberately avoids fragile bookmark serialization. Selecting a year updates headline, insight, composition and both entity rankings; trend stays 1995–2024. Clear Filters returns to the exact initial cleared state. Chapter focus affects ONLY the composition chart, top five among selected chapters; share denominator is full global annual value. No direction/focal/counterpart slicer on Page 01; bilateral details reserved for Page 02. Export and import rankings are separate endpoint views, never summed. All chart cross-filtering explicitly disabled on this executive page. Chart tooltips supply exact amount/share or rank.

## R3 changes
Preserve the R2 layout, data, existing measure formulas, native controls and filter contract. Page 01 adds a 40 px band for the full-population top-five composition and endpoint summary. The summary is independent of the chapter focus and reports separate denominators. Both endpoint charts request a fixed 0–20% range, covering all observed historical shares; the numeric year axis requests continuous mode with 1995–2024 bounds (Desktop determines tick spacing). Labels and tooltips have reader-facing aliases and slightly larger font sizes. These formatting settings must be verified in Desktop; no exact five-year tick spacing is guaranteed. No map is included because historical location mappings are not verified. Pages 02–08 remain planned.

## Desktop acceptance
- Verify opening, refresh, no errors; five headline values at Fit to Page and actual size, all unclipped; no scrollbars in top-five charts; readable filter text and chart units.
- Default 2024: $22.83T, 226 entities, 4,637 products, 29,875 directed pairs, 10.58M records. Nominal YoY -0.55%; compare to 2022 peak. Verify year 1995 and 2019 using expected_values.json. Year selection must not shorten full trend.
- Choose HS 85, then a lower-ranked chapter; check share vs complete annual total and no change to global cards or geographic rankings. Ctrl+click Clear Filters, verify both slicers clear and Latest available: 2024 appears.
- Verify top five exporter/importer values and ranks with validation/expected_values.json; share denominators are global annual totals. Use validation/Desktop_Acceptance.dax blocks in DAX query view (actual DAX engine not run here). Inspect tooltip amounts, axis units and navigation destinations; save/reopen and refresh.
- Send full default screenshot after refresh and one alternate-year screenshot. If report load fails, send details and stop. Do not manually modify JSON.

## Scope and decisions
All accepted sources are read-only; annual, chapter, pair data are unchanged from R1. New Geo table derives shares from accepted N01 geographic evidence, values from reconciled directed pair summaries. No unverified geographic coordinates, cartography or shipping routes. Native ranked exporter/importer views are a geographic alternative, not maps. Editorial abbreviated chapter labels retain lexical codes; full official HS92 label dictionary retrieval was unavailable, so labels require final reference confirmation before public release. Page 01 is not the final eight-page report. Static JSON parsing and layout checks are not Desktop rendering or DAX engine execution. Navigation and visual formatting require actual Desktop testing.

## Rebuild
`python generator/build_trade_pbi.py --sources <accepted source ZIP> --receipt <N06 receipt> --coffee <Coffee ZIP> --output <new directory>` (Pillow required). Output must not exist. Keep accepted sources immutable.
''')
txt(root/'verify_package.py','''import json, hashlib\nfrom pathlib import Path\nr=Path(__file__).resolve().parent\nm=json.loads((r/'package_manifest.json').read_text(encoding='utf-8'))\nfor k,v in m['files'].items():\n p=r/k\n if not p.is_file() or p.stat().st_size != v['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=v['sha256']: raise SystemExit('FAIL: '+k)\nprint('PACKAGE INTEGRITY PASS:',len(m['files']),'registered files')\n''')
# generator source and final manifest
write(root/'generator'/'build_trade_pbi.py',Path(__file__).read_bytes());txt(root/'.gitignore','.pbi/\n**/.pbi/\n')
js(root/'package_manifest.json',{'status':'PAGE01_R3_CANDIDATE_DESKTOP_PENDING','files':{str(f.relative_to(root)).replace('\\','/'):{'bytes':f.stat().st_size,'sha256':sha(f.read_bytes())} for f in sorted(root.rglob('*')) if f.is_file()}})
print(json.dumps({'checks':len(checks),'tables':counts,'measures':sum(map(len,measures.values())),'page01_visuals':len(allvis[0]),'files':len(list(root.rglob('*'))),'default':refs['annual']['2024']},indent=2))
