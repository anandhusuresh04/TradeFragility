"""Independent saved-output audit. No Power BI engine, raw BACI processing, or model fitting."""
from pathlib import Path
import argparse, json, hashlib, zipfile, io, math, collections, re
import pandas as pd
P=argparse.ArgumentParser();P.add_argument('--inputs',type=Path,required=True);P.add_argument('--project',type=Path,required=True);a=P.parse_args();r=a.project; inp=a.inputs
sha=lambda b:hashlib.sha256(b).hexdigest(); reg=json.loads((r/'validation/full_source_register.json').read_text()); checks=[]; rows_checked=0
def ck(name,cond):
 checks.append({'name':name,'pass':bool(cond)});assert cond,name
Z={}
for k,info in reg['archives'].items():
 p=inp/info['file']
 if not p.exists() and k=='n05registry':p=inp/'N05_E0_review'/info['file']
 ck('source archive '+k,sha(p.read_bytes())==info['sha256']);
 if p.suffix=='.zip':Z[k]=zipfile.ZipFile(p)
for key,v in reg['members'].items():
 k,n=key.split('/',1); b=Z[k].read(n);ck('exact used member '+key,sha(b)==v['sha256'] and len(b)==v['bytes'])
def source(k,s):
 n=next(n for n in Z[k].namelist() if n.replace('\\','/').endswith('/'+s) or n==s);return Z[k].read(n)
def csvsrc(k,s):return pd.read_csv(io.BytesIO(source(k,s)),dtype=str,keep_default_na=False)
def c(t):return pd.read_csv(r/'dashboard_data'/f'{t}.csv',dtype=str,keep_default_na=False)
def compare(name,left,right,keys,cols):
 global rows_checked
 q=left.merge(right,on=keys,validate='one_to_one',suffixes=('_bi','_source'));ck(name+' exact key inventory',len(q)==len(left)==len(right));rows_checked+=len(q)
 for col in cols:
  x=pd.to_numeric(q[col+'_bi'],errors='coerce');y=pd.to_numeric(q[col+'_source'],errors='coerce');ck(name+' '+col,((x.isna()&y.isna())|((x-y).abs()<=1e-12+2e-14*y.abs())).all())
# Verify R3 bytes and exact page1 interactions. Only sidebar explanatory text may differ.
z=Z['r3'];pr=z.namelist()[0].split('/')[0]+'/';m=json.loads(z.read(pr+'package_manifest.json'))
for n,v in m['files'].items():
 if n.startswith('dashboard_data/'):ck('R3 table bytes '+n,sha((r/n).read_bytes())==v['sha256'])
 if '/85191ff5767e030e5697/' in n and n.endswith('.json'):
  old=z.read(pr+n).decode();new=(r/n).read_text();ck('R3 overview definition '+n,old.replace('Pages 02–08 are planned.','Explore all eight report pages.')==new)
# Exact data readback for concentration and product metrics independent from generator.
ss=csvsrc('src','entity_concentration.csv').rename(columns={'year':'Year','direction':'Role','scope':'Scope','entity_code':'Code','trade_value':'Native','aggregate_hhi':'Aggregate','weighted_product_hhi':'Product','aggregation_gap':'Gap','partner_count':'Partners','observed_product_markets':'Markets'});cc=c('Concentration');compare('Concentration',cc,ss,['Year','Role','Scope','Code'],['Native','Aggregate','Product','Gap','Partners','Markets']);ck('effective partner formula',(pd.to_numeric(cc.Effective)-1/pd.to_numeric(cc.Aggregate)).abs().max()<1e-10)
ss=csvsrc('src','product_exposure_profiles.csv').rename(columns={'year':'Year','product_code':'Code','full_value_native':'Native','full_relationship_count':'Relationships','importer_only_value':'ImporterOnly','exporter_only_value':'ExporterOnly','mutual_value':'Mutual','majority_value_native':'Majority','majority_value_share':'Share'});cc=c('ProductExposure');compare('Product exposure',cc,ss,['Year','Code'],['Native','Relationships','ImporterOnly','ExporterOnly','Mutual','Majority','Share']);ck('lexical product codes',cc.Code.str.fullmatch(r'\d{6}').all());
# Compare each displayed observed category to source and explicit unobserved remainder to full minus observed.
bi=c('ExposureMix');cats={'importer_only':'Importer only','exporter_only':'Exporter only','mutual':'Mutual majority','neither':'Neither (observed subset)'}
for suffix in ['annual_product_exposure.csv','annual_bilateral_exposure.csv']:
 s=csvsrc('src',suffix);s=s[(s.scope=='full')&(s.threshold=='0.5')&(s.boundary_mode=='strict')];
 for yr,g in s.groupby('year'):
  grain=g.grain.iloc[0];q=bi[(bi.Year==yr)&(bi.Grain==grain)];d=dict(zip(q.Category,pd.to_numeric(q.Share)));ck('exposure scope '+grain+yr,abs(sum(d.values())-1)<1e-10)
  for cat,label in cats.items():ck('exposure saved share '+grain+yr+cat,math.isclose(d[label],float(g[g.category==cat].share_of_full_value.iloc[0]),abs_tol=1e-14))
  if grain=='product':ck('explicit product unobserved '+yr,math.isclose(d['Unobserved in selected leaders'],1-float(g[g.category=='all_observable'].share_of_full_value.iloc[0]),abs_tol=1e-12))
  ck('majority share '+grain+yr,math.isclose(sum(d[x] for x in ['Importer only','Exporter only','Mutual majority']),float(g[g.category=='all_majority'].share_of_full_value.iloc[0]),abs_tol=1e-12))
# Economic rows and exact selected association populations.
s=csvsrc('n04','annual_cross_sectional_results.csv');s=s[(s.economic_measure=='NY.GDP.MKTP.CD')&(s.specification=='GDP_population_common')];s=s.rename(columns={'year':'Year','direction':'Role','outcome':'Outcome','entities':'Entities','value_coverage':'Coverage','spearman':'Rho','monetary_weighted_rank':'MonetaryRho','entity_coverage':'EntityCoverage'});s.Outcome=s.Outcome.map({'aggregate_hhi':'Aggregate HHI','partner_count':'Observed partners','effective_partner_count':'Effective partners','observed_product_markets':'Product markets','effective_to_observed_partner_ratio':'Effective / observed partners'});s=s[s.Outcome.notna()];compare('Economic',c('Economic'),s,['Year','Role','Outcome'],['Entities','Coverage','Rho','MonetaryRho','EntityCoverage'])
s=csvsrc('n05','eq01_profile_summary.csv');s=s[(s.boundary=='quartile')&s.pair.isin(['P01A','P01B'])&s.profile.isin(['low_high','high_low'])];s=s.rename(columns={'year':'Year','direction':'Role','pair':'Measure','population':'Population','profile':'Profile','profile_entities':'Entities','profile_entity_share':'EntityShare','profile_value_share':'ValueShare','value_coverage':'Coverage'});s.Measure=s.Measure.map({'P01A':'Aggregate HHI','P01B':'Product HHI'});s.Profile=s.Profile.map({'low_high':'Low HHI / high exposure','high_low':'High HHI / low exposure'});compare('Structural',c('Structural'),s,['Year','Role','Measure','Population','Profile'],['Entities','EntityShare','ValueShare','Coverage'])
s=csvsrc('n05','eq03_decomposition.csv');s=s[(s.population=='shared_code')&(s.weighting=='monetary')&(s.outcome=='weighted_product_hhi')];s=s[pd.to_numeric(s.year_to)-pd.to_numeric(s.year_from)==1].rename(columns={'year_from':'YearFrom','year_to':'YearTo','direction':'Role','full_change':'FullChange','shared_change':'SharedChange','outcome_component':'Within','reweight_component':'Reweight','earlier_bridge':'EarlierBridge','later_bridge':'LaterBridge','earlier_value_coverage':'EarlierCoverage','later_value_coverage':'LaterCoverage'});compare('Decomposition',c('Decomposition'),s,['YearFrom','YearTo','Role'],['FullChange','SharedChange','Within','Reweight','EarlierBridge','LaterBridge','EarlierCoverage','LaterCoverage'])
# Forecast evidence: exact original saved MAE and scientific dispositions.
keys=['Target','Role','Protocol','Model','Weight'];
for name,fil,metric in [('ForecastAggregate','aggregate_evaluation.jsonl','annual_equal_mae'),('ForecastAnnual','annual_evaluation.jsonl','mae'),('ForecastSensitivity','sensitivity_aggregates.jsonl','annual_equal_mae')]:
 s=pd.DataFrame([json.loads(l) for stage in ['devval','test'] for l in source('n06',stage+'/results/'+fil).splitlines()]);s=s.rename(columns={'target_id':'Target','direction':'Role','protocol':'Protocol','specification':'Model','weighting':'Weight',metric:'MAE','outcome_year':'Year','sensitivity':'Sensitivity','subgroup':'Subgroup','retained_scored_n':'Retained','retained_scored_value':'RetainedValue','original_scored_value':'OriginalValue','scored_origins':'Scored'});s.Target=s.Target.map({'A':'Aggregate HHI','P':'Product HHI'});s.Weight=s.Weight.map({'E':'Equal entity','V':'Origin value'});kk=keys.copy();cols=['MAE'];
 if name=='ForecastAnnual':s.Year=s.Year.astype(str);kk+=['Year'];cols+=['Scored']
 elif name=='ForecastAggregate':cols+=['Scored']
 else:kk+=['Sensitivity','Subgroup'];cols+=['Retained','RetainedValue','OriginalValue']
 compare(name,c(name),s,kk,cols)
s=pd.DataFrame([json.loads(l) for stage in ['devval','test'] for l in source('n06',stage+'/results/comparison_decision.jsonl').splitlines()]);s=s.rename(columns={'target_id':'Target','direction':'Role','protocol':'Protocol','weighting':'Weight','candidate':'Candidate','comparator':'Comparator','relative_skill':'Skill','annual_wins':'Wins','disposition':'Disposition'});s.Target=s.Target.map({'A':'Aggregate HHI','P':'Product HHI'});s.Weight=s.Weight.map({'E':'Equal entity','V':'Origin value'});kk=['Target','Role','Protocol','Weight','Candidate','Comparator'];d=c('ForecastDecisions');compare('Forecast decisions',d,s,kk,['Skill','Wins']);j=d.merge(s,on=kk,suffixes=('_bi','_src'));ck('all archived dispositions exact',(j.Disposition_bi==j.Disposition_src).all());
# Every sensitivity model comparison uses identical recorded support before computing relative skill.
s=c('ForecastSensitivity');s=s[s.Sensitivity.isin(['R01','R02','R03','R04','R05'])];kk=['Target','Role','Protocol','Weight','Sensitivity','Subgroup'];j=s[s.Model=='M3'].merge(s[s.Model=='M2'],on=kk,validate='one_to_one',suffixes=('_m3','_m2'));ck('paired sensitivity support',len(j)==len(s[s.Model=='M3'])==len(s[s.Model=='M2']) and (j.Retained_m3==j.Retained_m2).all() and (j.RetainedValue_m3==j.RetainedValue_m2).all() and (j.OriginalValue_m3==j.OriginalValue_m2).all());
# Full qualification text and original decision labels.
q=json.loads(source('n06','C1/scientific_qualifications.json'));expected=dict(q['inherited_exact']);expected.update({f'PRED-{i+1:02}':t for i,t in enumerate(q['additional_phase02f'])});actual=dict(zip(c('Qualifications').ID,c('Qualifications').Restriction));ck('56 qualifications exact',actual==expected)
# No old report visuals or placeholder pages; no unknown PBIR interaction enums.
pg=r/'TradeFragility.Report/definition/pages';meta=json.loads((pg/'pages.json').read_text());ck('8 unique page IDs',len(meta['pageOrder'])==len(set(meta['pageOrder']))==8)
for pid in meta['pageOrder']:
 page=json.loads((pg/pid/'page.json').read_text());ck('implemented page '+pid,'planned' not in page['displayName'].lower());
 for v in page['visualInteractions']:ck('interaction enum',v['type'] in {'DataFilter','NoFilter','Default','HighlightFilter'})
# Separate static audit and explicit engine gate.
out={'status':'INDEPENDENT_SAVED_OUTPUT_RECONCILIATION_PASS_DESKTOP_PENDING','checks_passed':len(checks),'checks_failed':0,'source_keyed_rows_compared':rows_checked,'checks':checks,'desktop_DAX_engine':'NOT RUN','desktop_rendering':'NOT RUN'};(r/'validation/full_independent_audit.json').write_text(json.dumps(out,indent=2)+'\n');print(out['status'],len(checks),rows_checked)
