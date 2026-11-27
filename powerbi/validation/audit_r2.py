"""Independent readback. Does not launch Power BI, fit models, or read raw BACI.
Usage: python validation/audit_r2.py --sources <accepted ZIP> --r1 <original candidate ZIP>
"""
import argparse,csv,hashlib,io,json,math,zipfile,collections
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--sources',type=Path,required=True);p.add_argument('--r1',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parent.parent
sha=lambda b:hashlib.sha256(b).hexdigest();n=0

def eq(a,b):
 global n;n+=1;assert a==b,(a,b)
def near(a,b):
 global n;n+=1;assert math.isclose(a,b,rel_tol=2e-11,abs_tol=1e-14),(a,b)
def csvrows(b):return csv.DictReader(io.StringIO(b.decode('utf-8-sig')))
def read(t):return csvrows((r/'dashboard_data'/(t+'.csv')).read_bytes())
s=zipfile.ZipFile(a.sources);z=zipfile.ZipFile(a.r1)
eq(sha(a.sources.read_bytes()),'47d411c01184e6e60610244f5d87b79a7c2f8f48b7611ea542597d78adc8a3a8');eq(sha(a.r1.read_bytes()),'9db390191fc88efbed3c154832227a69192858e961f8c023cbaccb62a6dc5102')
reg=json.loads((r/'validation/source_register.json').read_text());ref=json.loads((r/'validation/expected_values.json').read_text())
for t,v in reg['curated_tables'].items():
 b=(r/'dashboard_data'/(t+'.csv')).read_bytes();eq(sha(b),v['sha256']);eq(sum(1 for _ in csvrows(b)),v['rows'])
unchanged=['Annual','Chapter','Pair','DimYear','Focal','Partner','Direction']
for t in unchanged:
 original=next(x for x in z.namelist() if x.endswith('/dashboard_data/'+t+'.csv'));eq(sha(z.read(original)),sha((r/'dashboard_data'/(t+'.csv')).read_bytes()))
old=next(x for x in z.namelist() if x.endswith('/dashboard_data/DimChapter.csv'));eq([x['Code'] for x in csvrows(z.read(old))],[x['Code'] for x in read('DimChapter')]);eq(len({x['Label'] for x in read('DimChapter')}),96)
ann={x['Year']:x for x in read('Annual')};pair=collections.defaultdict(lambda:[0.,0,0]);exp=collections.defaultdict(float);imp=collections.defaultdict(float);keys=set()
for x in read('Pair'):
 y,e,i=x['Year'],x['ExporterCode'],x['ImporterCode'];v=float(x['ValueNative']);eq((y,e,i) in keys,False);keys.add((y,e,i));pair[y][0]+=v;pair[y][1]+=int(x['Records']);pair[y][2]+=1;exp[y,e]+=v;imp[y,i]+=v
for y,x in ann.items():
 near(pair[y][0],float(x['ValueNative']));eq(pair[y][1],int(x['Records']));eq(pair[y][2],int(x['Pairs']))
 yr=int(y);x0=ref['annual'][y];near(float(x['ValueNative']),x0['value_native']);eq(int(x['Entities']),x0['entities']);eq(int(x['Products']),x0['products'])
 if yr>1995:near((float(x['ValueNative'])/float(ann[str(yr-1)]['ValueNative'])-1)*100,float(x['YoYPct']))
chap=collections.defaultdict(list)
for x in read('Chapter'):
 y=x['Year'];near(float(x['ValueNative'])/float(ann[y]['ValueNative']),float(x['AcceptedShare']));chap[y].append(x)
for y,rr in chap.items():
 near(math.fsum(float(x['AcceptedShare']) for x in rr),1.0);top=sorted(rr,key=lambda x:-float(x['ValueNative']))[:5];eq([x['Code'] for x in top],[x['code'] for x in ref['chapter'][y][:5]])
source_geo={ (x['year'],x['role'],x['code']):x for x in csvrows(s.read(next(x for x in s.namelist() if x.endswith('/geographic_structure.csv'))))};geo=collections.defaultdict(list);gkeys=set()
for x in read('Geo'):
 y,role,code=x['Year'],x['Role'],x['Code'];k=(y,role,code);eq(k in gkeys,False);gkeys.add(k);orig=source_geo[k];eq(x['Share'],orig['value_share']);v=(exp if role=='exporter' else imp)[y,code];near(float(x['ValueNative']),v);near(float(x['Share']),v/float(ann[y]['ValueNative']));geo[y,role].append(x)
eq(gkeys,set(source_geo))
for (y,role),rr in geo.items():
 near(math.fsum(float(x['Share']) for x in rr),1.0);ranked=sorted(rr,key=lambda x:(-float(x['Share']),x['Code']));eq([int(x['Rank']) for x in ranked],list(range(1,len(rr)+1)));eq([x['Code'] for x in ranked[:5]],[x['code'] for x in ref['geography'][y][role]])
peak=max(ann,key=lambda y:float(ann[y]['ValueNative']));peakv=float(ann[peak]['ValueNative']);out={y:{'change_from_peak':float(x['ValueNative'])/peakv-1,'yoy_fraction':float(x['YoYPct'])/100 if x['YoYPct'] else None} for y,x in ann.items()}
print(json.dumps({'status':'R2_INDEPENDENT_DATA_READBACK_PASS','checks':n,'unchanged_r1_csvs':unchanged,'chapter_codes_unchanged':True,'geographic_rows':len(gkeys),'pair_rows':len(keys),'peak_year':int(peak),'peak_usd_trillion':peakv/1e9,'annual_insight_reference':out,'dax_engine_executed':False,'desktop_rendered':False},indent=2))
