"""Phase 02D: compact temporal joins and selection diagnostics, no expanded trade table."""
import csv
import io
import json
import logging
import math
import tempfile
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path

from .inventory import select_snapshot, read_wdi_group, write_table, integration_preview
from .quality import reference, is_aggregate, reconcile_entity, reviewed_country_match, number
from .coverage import (verify_coverage, read_table, annual_members, bundles, BASELINE,
                       require, close, close_share, reference_label_year, mapping_for_year)
from tradefragility.acquisition.manifest import verify_folder, file_records, write_json, now

log = logging.getLogger(__name__)
M49 = 'https://unstats.un.org/unsd/methodology/m49/'
CEPII = 'https://www.cepii.fr/DATA_DOWNLOAD/baci/doc/ReleaseNotes.pdf'
SDN = 'https://databank.worldbank.org/metadataglossary/jobs/country/SDN'
NAM = 'https://www.worldbank.org/ext/en/country/namibia'
# Bounds are for annual identity compatibility, NOT universal series comparability.
# Belgium/SACU separation: CEPII Feb 2021 notes, corroborated by current release activity.
RULES = {
    '276': ('DEU','DE','Germany',1991,'280',M49),
    '56': ('BEL','BE','Belgium',1999,'58',CEPII+' | '+M49),
    '729': ('SDN','SD','Sudan',2012,'736',M49+' | '+SDN),
    '516': ('NAM','NA','Namibia',2000,'711',CEPII+' | '+M49+' | '+NAM),
}
HISTORICAL = {'280','58','736','711','891','530'}
# Exact captured WDI names are used to detect semantic drift, not just indicator code drift.
SEMANTICS = {
 'NY.GDP.MKTP.CD':('GDP (current US$)','current USD','annual nominal GDP','scale; positive denominator only','not real growth or domestic absorption'),
 'NY.GDP.MKTP.KD':('GDP (constant 2015 US$)','constant 2015 USD','annual real GDP','real output context','do not divide nominal BACI by real GDP as a nominal share'),
 'NY.GDP.MKTP.KD.ZG':('GDP growth (annual %)','percent','previous-year real GDP','growth context','signed growth; no causal attribution'),
 'NY.GDP.PCAP.CD':('GDP per capita (current US$)','current USD/person','population','income context','not household income or purchasing power'),
 'SP.POP.TOTL':('Population, total','persons','midyear population','scale; positive denominator only','not consumption or labor supply'),
 'FP.CPI.TOTL.ZG':('Inflation, consumer prices (annual %)','percent','consumer price index change','inflation context','not a product trade deflator; negative allowed'),
 'PA.NUS.FCRF':('Official exchange rate (LCU per US$, period average)','LCU/USD','annual period average','currency context; positive rate only','not comparable levels across currencies; BACI already USD'),
 'FI.RES.TOTL.CD':('Total reserves (includes gold, current US$)','current USD','reserve stock','external liquidity context','stock vs annual flow; not available import financing'),
 'DT.DOD.DECT.CD':('External debt stocks, total (DOD, current US$)','current USD','debt outstanding stock','restricted reporting population','not debt service; not mandatory global baseline'),
 'NV.IND.MANF.CD':('Manufacturing, value added (current US$)','current USD','manufacturing value added','sector context','not gross output or product capacity'),
 'NV.AGR.TOTL.CD':('Agriculture, forestry, and fishing, value added (current US$)','current USD','sector value added','sector context','not crop production or substitutability'),
 'NE.EXP.GNFS.CD':('Exports of goods and services (current US$)','current USD','national accounts exports','macro context','not BACI merchandise exports; no equality assumption'),
 'NE.IMP.GNFS.CD':('Imports of goods and services (current US$)','current USD','national accounts imports','macro context','not BACI merchandise imports; no equality assumption'),
 'NE.GDI.TOTL.ZS':('Gross capital formation (% of GDP)','percent of GDP','GDP','investment context','not amount in USD; not spare capacity'),
 'BN.CAB.XOKA.GD.ZS':('Current account balance (% of GDP)','percent of GDP','GDP','external balance context','signed balance; not merchandise trade balance'),
}
POSITIVE = {'NY.GDP.MKTP.CD','NY.GDP.MKTP.KD','NY.GDP.PCAP.CD','SP.POP.TOTL','PA.NUS.FCRF'}
ROLES = ('exporter','importer','both')
FOCUS = ('mapping_only',BASELINE,'all_except_external_debt','all_indicators')


def panel_from_source(folder, manifest, metadata, prior_matrix):
    """One record per economy/year/indicator, preserving null vs absent; no aggregates."""
    start,end=manifest['configuration']['years']; codes=manifest['configuration']['indicators']
    ids={k for k,r in metadata.items() if not is_aggregate(r)}
    prior={(int(r['year']),r['wdi_id']):r for r in prior_matrix}
    require(len(prior)==len(prior_matrix) and set(prior)=={(y,e) for y in range(start,end+1) for e in ids},'Prior WDI panel keys differ')
    by_iso2=defaultdict(list)
    for ident,r in metadata.items():
        if r.get('iso2Code'): by_iso2[r['iso2Code']].append(ident)
    observed={}; semantics=[]
    for code in codes:
        require(code in SEMANTICS,f'Unreviewed indicator: {code}')
        meta,_=read_wdi_group(folder,code+'_metadata'); name,unit,den,use,limit=SEMANTICS[code]
        require(len(meta)==1 and meta[0].get('id')==code and meta[0].get('name')==name,f'Indicator definition changed: {code}')
        require(not meta[0].get('unit'),f'Unexpected indicator metadata unit: {code}')
        rows,_=read_wdi_group(folder,code)
        for r in rows:
            require(r.get('indicator',{}).get('id')==code and not r.get('unit'),'Indicator ID/unit mismatch')
            category,ident,_=reconcile_entity(r,metadata,by_iso2)
            if category in ('aggregate','candidate_aggregate'): continue
            require(category=='economy',f'Unsupported WDI entity: {category}')
            y=int(r['date']); key=(y,ident,code); v=r.get('value')
            require(start<=y<=end and key not in observed and 'value' in r,'Duplicate/out-of-period/invalid WDI record')
            require(v is None or (isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)),'Nonfinite WDI value')
            observed[key]=v
        semantics.append(dict(indicator=code,provider_name=name,unit=unit,denominator_or_basis=den,allowed_context=use,restriction=limit,
                              source_note=meta[0].get('sourceNote',''),metadata_unit=meta[0].get('unit',''),positive_required_for_scale=code in POSITIVE))
    panel=[]
    for y,e in sorted(prior):
        for code in codes:
            key=(y,e,code); v=observed.get(key); state='absent' if key not in observed else 'null' if v is None else 'finite'
            require(state==prior[y,e][code],f'WDI state differs from 02C: {key}')
            panel.append(dict(year=y,wdi_id=e,indicator=code,state=state,value=v,
                              scale_valid=(v>0 if code in POSITIVE and state=='finite' else None)))
    return panel,semantics


def temporal_mapping(year, active, countries, metadata, preview, prior_rows, wdi_years):
    """Extend only evidence-reviewed exceptions; retain standard matches as provisional."""
    _,old,decisions=mapping_for_year(year,active,countries,metadata,preview,prior_rows,wdi_years)
    result={}
    for c in sorted(active):
        ident=old.get(c); status='provisional_identifier_match' if ident else 'withheld'; reason=decisions[c]; evidence='accepted 02B/02C identifier evidence'
        if year not in wdi_years:
            ident=None; status='outside_wdi_period'
        elif c in HISTORICAL or reference_label_year(countries[c]) is not None:
            ident=None; status='historical_withheld'; reason='historical or composite reporting entity'
        elif c in RULES:
            target,iso2,name,first,predecessor,evidence=RULES[c]
            m=metadata.get(target,{}); source=countries[c]
            # Use the same 2024 corroboration predicate, plus actual year and predecessor checks.
            check,_,_,reviewed=reviewed_country_match(preview[c],source,metadata,2024,True)
            valid=(check=='reviewed_2024_match' and reviewed==target and not is_aggregate(m)
                   and source.get('country_iso3')==target and m.get('iso2Code')==iso2
                   and source.get('country_name')==m.get('name')==name
                   and prior_rows.get(c,{}).get('eligible_wdi_id')==target
                   and prior_rows.get(c,{}).get('status')=='reviewed_2024_match')
            if valid and year>=first and predecessor not in active:
                ident=target; status='reviewed_temporal_identity'; reason=f'explicit identity; annual year >= {first}; predecessor absent'
            else:
                ident=None; status='withheld'; reason='temporal bound, predecessor overlap or identity evidence failed'
        elif c in ('728','442') and (year<(2012 if c=='728' else 1999) or ('736' if c=='728' else '58') in active):
            ident=None; status='withheld'; reason='related historical predecessor active or transition-year restriction'
        if ident: require(ident in metadata and not is_aggregate(metadata[ident]),'Unsupported or aggregate mapping')
        result[c]=dict(year=year,baci_code=c,wdi_id=ident or '',status=status,reason=reason,evidence=evidence,prior_scenario_wdi_id=old.get(c,''))
    ids=[r['wdi_id'] for r in result.values() if r['wdi_id']]
    require(len(ids)==len(set(ids)),'Many-to-one temporal mapping collision')
    if year==2024: require({c:r['wdi_id'] for c,r in result.items() if r['wdi_id']}==old,'2024 accepted mappings changed; investigate before proceeding')
    return result


def index_panel(panel):
    idx={}
    for r in panel:
        key=(int(r['year']),r['wdi_id'],r['indicator']); state=r['state']; v=r['value']
        require(key not in idx,'Duplicate WDI panel key')
        require(state in ('finite','null','absent'),'Invalid panel state')
        if state=='finite':
            require(v is not None and v!='' and not isinstance(v,bool) and math.isfinite(float(v)),'Invalid finite panel value'); v=float(v)
        else:
            require(v is None or v=='','Missing state has value'); v=None
        expected=(v>0 if key[2] in POSITIVE and state=='finite' else None)
        require(r['scale_valid']==expected or str(r['scale_valid'])==('' if expected is None else str(expected)),'Scale validity mismatch')
        idx[key]=(state,v)
    return idx


def index_crosswalk(rows, economy_ids):
    """Enforce one row per original entity/year and no WDI target collision in a year."""
    result={}; targets=set()
    for r in rows:
        y=int(r['year']); key=(y,r['baci_code']); ident=r['wdi_id']
        require(key not in result,'Duplicate crosswalk key')
        if ident:
            require(ident in economy_ids and (y,ident) not in targets,'Unknown, aggregate or duplicate WDI target')
            require(r['status'] in ('reviewed_temporal_identity','provisional_identifier_match'),'Unsupported mapping status')
            targets.add((y,ident))
        result[key]=r
    return result


def endpoint_join(row, crosswalk, panel_index, indicators, *, allow_provisional=False):
    """Nonexpanding left lookup. Returns original row plus two independent endpoint dictionaries.
    Crosswalk keyed (year, BACI code); never falls back to ISO/name or another year.
    """
    year=int(row['t']); endpoints={}
    for role,key in [('exporter','i'),('importer','j')]:
        match=crosswalk.get((year,row[key]),{}); ident=match.get('wdi_id','')
        if match.get('status')!='reviewed_temporal_identity' and not allow_provisional: ident=''
        values={c:panel_index.get((year,ident,c),('absent',None)) for c in indicators} if ident else {c:('unmapped',None) for c in indicators}
        endpoints[role]={'wdi_id':ident,'mapping_status':match.get('status','unmapped'),'indicators':values}
    return {'trade':dict(row),**endpoints}


def definitions_for(codes):
    result=bundles(codes)
    if BASELINE in result: result['scale_positive_gdp_population']=result[BASELINE]
    return result


def eligible_masks(year, mappings, index, defs, prior=False):
    masks={}
    for c,r in mappings.items():
        ident=r['prior_scenario_wdi_id' if prior else 'wdi_id']; mask=0
        if ident:
            for n,(name,indicators) in enumerate(defs.items()):
                vals=[index.get((year,ident,k),('absent',None)) for k in indicators]
                if all(s=='finite' and (name!='scale_positive_gdp_population' or v>0) for s,v in vals): mask|=1<<n
        masks[c]=mask
    return masks


def focus_names(defs):
    return [n for n in FOCUS if n in defs]


def scan_trade(stream,year,masks,defs,known_products):
    """All raw rows streamed once; pair counts/values and per-product selection evidence.
    Product presence for every bundle/role; exact product monetary/count coverage for
    four focal both-endpoint bundles. No repeated WDI columns or expanded table.
    """
    names=list(defs); focal=focus_names(defs); bits=[1<<names.index(n) for n in focal]
    reader=csv.reader(stream,strict=True); require(next(reader,None)==list('tijkvq'),'Trade header differs')
    pairs={}; prod={}; cached={}; previous=None; rows=0
    for row in reader:
        require(len(row)==6,'Malformed trade row'); t,i,j,k,v,q=row
        require(t==str(year) and i in masks and j in masks and k in known_products,'Trade key outside accepted population')
        status,value=number(v); require(status=='positive','Nonpositive/invalid trade value')
        # Accepted exact uniqueness preserved by source hash; no transformations of keys.
        key=(i,j); p=pairs.get(key)
        if p is None:
            p=[0,0.0]; pairs[key]=p
            a,b=masks[i],masks[j]; cached[key]=(a,b,a&b,tuple(n for n,bit in enumerate(bits) if a&b&bit))
        p[0]+=1; p[1]+=value
        a,b,both,selected=cached[key]
        x=prod.get(k)
        if x is None: x=[0,0.0,0,0,0]+[0,0.0]*len(focal); prod[k]=x
        x[0]+=1; x[1]+=value; x[2]|=a; x[3]|=b; x[4]|=both
        for n in selected: x[5+2*n]+=1; x[6+2*n]+=value
        rows+=1
        if rows%1_000_000==0: log.info('%s: %s records integrated by lookup',year,f'{rows:,}')
    return pairs,prod


def diagnostics(year, pairs, products, masks, defs):
    output=[]; names=list(defs)
    total_rows=sum(x[0] for x in pairs.values()); total_value=math.fsum(x[1] for x in pairs.values())
    for n,name in enumerate(names):
        bit=1<<n; focal=focus_names(defs); out=dict(year=year,bundle=name,indicators='|'.join(defs[name]),total_rows=total_rows,total_value_native=total_value,total_pairs=len(pairs),total_products=len(products))
        for role in ROLES:
            chosen=[(i,j,x) for (i,j),x in pairs.items() if (masks[i]&bit if role=='exporter' else masks[j]&bit if role=='importer' else masks[i]&masks[j]&bit)]
            nr=sum(x[0] for i,j,x in chosen); val=math.fsum(x[1] for i,j,x in chosen)
            pc=sum(bool(x[2+ROLES.index(role)]&bit) for x in products.values())
            out.update({role+'_rows':nr,role+'_value_native':val,role+'_value_share':val/total_value,
                        role+'_pairs':len(chosen),role+'_exporter_codes':len({i for i,j,x in chosen}),role+'_importer_codes':len({j for i,j,x in chosen}),role+'_products':pc})
            if role=='both' and name in focal:
                k=focal.index(name); require(sum(x[5+2*k] for x in products.values())==nr and close(math.fsum(x[6+2*k] for x in products.values()),val),'Focal product/pair coverage mismatch')
        output.append(out)
    return output


def verify_annual(year,pairs,prod,annual,geo,old_products):
    require(sum(x[0] for x in pairs.values())==int(annual['rows']) and close(math.fsum(x[1] for x in pairs.values()),float(annual['positive_value_native'])),'Annual trade conservation failed')
    require(len(pairs)==int(annual['distinct_bilateral_pairs']) and len(prod)==int(annual['distinct_products']),'Annual pair/product count mismatch')
    byrole={r:defaultdict(lambda:[0,0.0]) for r in ('exporter','importer')}
    for (i,j),(n,v) in pairs.items():
        for role,c in [('exporter',i),('importer',j)]: byrole[role][c][0]+=n; byrole[role][c][1]+=v
    for role,table in byrole.items():
        require(set(table)==set(geo[role]),'Geographic population differs')
        for c,(n,v) in table.items():
            old=geo[role][c]; require(n==int(old['rows']) and close(v,float(old['positive_value_native'])),f'Geographic totals differ {year} {role} {c}')
    require(set(prod)==set(old_products),'Product population differs')
    for k,x in prod.items():
        old=old_products[k]; require(x[0]==int(old['rows']) and close(x[1],float(old['positive_value_native'])),f'Product totals differ {year} {k}')


def check_old_coverage(year,pairs,masks,defs,old):
    """Reconstruct all accepted 02C coverage rows from original masks and actual pair flows."""
    for n,name in enumerate(defs):
        if name=='scale_positive_gdp_population': continue
        r=old[name]; bit=1<<n
        for role in ROLES:
            selected=[x for (i,j),x in pairs.items() if (masks[i]&bit if role=='exporter' else masks[j]&bit if role=='importer' else masks[i]&masks[j]&bit)]
            require(sum(x[0] for x in selected)==int(r[role+'_rows']) and close(math.fsum(x[1] for x in selected),float(r[role+'_value_native'])),f'Prior coverage differs {year} {name} {role}')


def run_integration(root,coverage_run,audit_run,baci_snapshot=None,wdi_snapshot=None,years=None):
    root=Path(root).resolve(); cov=Path(coverage_run).resolve(); audit=Path(audit_run).resolve()
    prior=verify_coverage(cov); cm=verify_folder(cov); am=verify_folder(audit)
    require(prior['status']=='COVERAGE_COMPLETE_REVIEW_REQUIRED' and not prior['structural_review_years'],'Complete structurally accepted 02C required')
    require(prior['prior_audit']['manifest']==am and prior['prior_audit']['path']==audit.name,'Prior audit differs from 02C')
    old=json.loads((audit/'quality.json').read_text(encoding='utf-8'))
    bp,bm=select_snapshot(root,'baci_hs92',baci_snapshot); wp,wm=select_snapshot(root,'world_bank',wdi_snapshot)
    require(prior['source_snapshots']==old['source_snapshots']=={'baci':bm,'world_bank':wm},'Snapshot mismatch')
    require(old['measurement_review']['status']=='RELEASE_UNITS_CONFIRMED','BACI measurement not verified')
    cfg=bm['configuration']; countries=reference(bp/next(n for n in cfg['members'] if n.startswith('country_codes_')),'country_code'); products=reference(bp/next(n for n in cfg['members'] if n.startswith('product_codes_')),'code')
    records,_=read_wdi_group(wp,'countries'); metadata={r['id']:r for r in records}; require(len(metadata)==len(records),'Duplicate WDI country metadata')
    economies={k for k,r in metadata.items() if not is_aggregate(r)}; require(economies==set(prior['wdi_nonaggregate_ids']),'WDI nonaggregate population changed')
    panel,semantics=panel_from_source(wp,wm,metadata,read_table(cov/'wdi_availability.csv')); idx=index_panel(panel)
    prior_metadata={r['indicator']:r for r in old['wdi']['indicator_metadata']}
    for r in semantics:
        oldmeta=prior_metadata[r['indicator']]
        require(r['provider_name']==oldmeta['name'] and r['metadata_unit']==oldmeta['metadata_unit'] and r['source_note']==oldmeta['source_note'],'WDI semantic provenance differs from 02B')
    codes=wm['configuration']['indicators']; defs=definitions_for(codes); focal=focus_names(defs)
    prior_rows={r['baci_code']:r for r in read_table(audit/'country_match_preview.csv') if r['year']=='2024'}
    preview={r['baci_code']:r for r in integration_preview(countries,metadata,set(metadata)-economies)['rows']}
    annual={int(r['year']):r for r in read_table(cov/'annual_coverage.csv')}; geo=defaultdict(lambda:defaultdict(dict)); oldprod=defaultdict(dict); oldcoverage=defaultdict(dict)
    for r in read_table(cov/'geographic_coverage.csv'): geo[int(r['year'])][r['role']][r['code']]=r
    for r in read_table(cov/'product_coverage.csv'): oldprod[int(r['year'])][r['code']]=r
    for r in read_table(cov/'integration_coverage.csv'): oldcoverage[int(r['year'])][r['bundle']]=r
    start,end=wm['configuration']['years']; wdi_years=set(range(start,end+1)); available=sorted(wdi_years&set(annual)); selected=available if years is None else sorted(set(years))
    require(selected and set(selected)<=set(available),'Requested years outside common acquired scope')
    base=root/'artifacts/exploration'; cross=[]; reports=[]; checks=[]
    with tempfile.TemporaryDirectory(prefix='.integration-',dir=base) as tmp, zipfile.ZipFile(bp/cfg['filename']) as z:
        stage=Path(tmp); members=annual_members(z,cfg.get('version'))
        pairfields=['year','exporter','importer','rows','value_native']; productfields=['year','code','rows','value_native','exporter_mask','importer_mask','both_mask']+[f'{n}_both_{k}' for n in focal for k in ('rows','value_native')]
        with (stage/'pair_totals.csv').open('w',encoding='utf-8',newline='') as pf,(stage/'product_selection.csv').open('w',encoding='utf-8',newline='') as pr:
            pw=csv.DictWriter(pf,fieldnames=pairfields); pw.writeheader(); rw=csv.DictWriter(pr,fieldnames=productfields); rw.writeheader()
            for year in selected:
                log.info('Starting integration feasibility %s',year)
                active=set(geo[year]['exporter'])|set(geo[year]['importer']); mappings=temporal_mapping(year,active,countries,metadata,preview,prior_rows,wdi_years)
                masks=eligible_masks(year,mappings,idx,defs); oldm=eligible_masks(year,mappings,idx,defs,True)
                for c,r in mappings.items():
                    for role in ('exporter','importer'):
                        g=geo[year][role].get(c,{}); require(r['prior_scenario_wdi_id']==g.get('scenario_wdi_id',r['prior_scenario_wdi_id']),'Prior mapping differs from 02C')
                        r[role+'_rows']=int(g.get('rows',0)); r[role+'_value_native']=float(g.get('positive_value_native',0))
                    r['raw_baci_name']=countries[c]['country_name']; r['baci_name']=prior_rows[c]['baci_name']
                    r['source_iso3']=countries[c].get('country_iso3',''); r['source_iso2']=countries[c].get('country_iso2','')
                    w=metadata.get(r['wdi_id'],{}); r['wdi_name']=w.get('name',''); r['wdi_iso2']=w.get('iso2Code','')
                    r['reference_label_year']=reference_label_year(countries[c]); r['availability_mask']=masks[c]; cross.append(r)
                with z.open(members[year]) as raw, io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as stream:
                    pairs,prod=scan_trade(stream,year,masks,defs,products)
                verify_annual(year,pairs,prod,annual[year],geo[year],oldprod[year]); check_old_coverage(year,pairs,oldm,defs,oldcoverage[year])
                diag=diagnostics(year,pairs,prod,masks,defs)
                for r in diag:
                    prev=oldcoverage[year].get(r['bundle']); r['prior_both_value_share']=float(prev['both_value_share']) if prev else None
                    r['both_value_share_change_vs_02c']=r['both_value_share']-r['prior_both_value_share'] if prev else None
                    r['scope']='reviewed_2024_plus_provisional' if year==2024 else 'temporal_exceptions_reviewed_standard_candidates_provisional'
                    reports.append(r)
                pw.writerows(dict(zip(pairfields,(year,i,j,*x))) for (i,j),x in sorted(pairs.items()))
                rw.writerows(dict(zip(productfields,(year,k,*x))) for k,x in sorted(prod.items()))
                checks.append(dict(year=year,rows=int(annual[year]['rows']),value_native=float(annual[year]['positive_value_native']),pairs=len(pairs),products=len(prod),prior_coverage_rows=len(oldcoverage[year]),left_lookup_rows_preserved=True))
                log.info('Completed %s: %s records, %s pairs, %s products',year,annual[year]['rows'],len(pairs),len(prod))
        for name,data in [('temporal_crosswalk.csv',cross),('economy_indicator_year.csv',panel),('indicator_semantics.csv',semantics),('population_coverage.csv',reports)]: write_table(stage/name,data,list(data[0]))
        summary=dict(phase='02D',status='INTEGRATION_COMPLETE_REVIEW_REQUIRED' if selected==available else 'PILOT_COMPLETE_REVIEW_REQUIRED',scientific_readiness='NOT_ESTABLISHED',created_at=now(),selected_years=selected,available_years=available,source_snapshots=prior['source_snapshots'],prior_coverage={'path':cov.name,'manifest':cm},prior_audit={'path':audit.name,'manifest':am},indicators=codes,economies=sorted(economies),wdi_years=[start,end],bundles=defs,bundle_order=list(defs),focal_both_product_bundles=focal,checks=checks,temporal_rules=RULES,measurement={**old['measurement_review'],'rules':[r for r in old['measurement_review']['rules'] if not r.startswith('No historical comparability, joint coverage')]+['Observed joint coverage established under explicit scenarios; universal historical comparability and scientific release remain unestablished.']},limitations=['BACI-only 1995–2024 remains unchanged; WDI integration only 2010–2024.','Reviewed exceptions establish temporal identity, not comparability of all indicator series. Standard matches remain provisional and require explicit opt-in.','All coverage uses positive nominal recorded merchandise values in thousand USD; finite is not scientific suitability. Positive GDP/population diagnostic is separate.','Product masks establish presence, not representative coverage. Focal both-endpoint product sums independently reconcile to pair totals.','No raw observations copied or removed. No causal claims, predictions or indices.'])
        write_json(stage/'summary.json',summary); write_json(stage/'manifest.json',{'status':'success','files':file_records(stage)})
        verify_integration(stage,cov); final=base/('02d-'+uuid.uuid4().hex[:12]); stage.rename(final)
    return final,summary


def stream_table(path):
    with path.open(encoding='utf-8',newline='') as f:
        yield from csv.DictReader(f)


def verify_integration(folder,coverage_run=None):
    folder=Path(folder); verify_folder(folder); s=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    require(s['phase']=='02D' and s['scientific_readiness']=='NOT_ESTABLISHED','Unexpected summary')
    defs={n:s['bundles'][n] for n in s['bundle_order']}; focal=focus_names(defs); require(focal==s['focal_both_product_bundles'],'Focal bundle mismatch')
    semantic=read_table(folder/'indicator_semantics.csv')
    require([r['indicator'] for r in semantic]==s['indicators'],'Semantic indicator population differs')
    for r in semantic:
        k=r['indicator']; require(tuple(r[f] for f in ('provider_name','unit','denominator_or_basis','allowed_context','restriction'))==SEMANTICS[k] and not r['metadata_unit'],'Semantic definition mismatch')
    panel=read_table(folder/'economy_indicator_year.csv'); idx=index_panel(panel); lo,hi=s['wdi_years']
    require(set(idx)=={(y,e,c) for y in range(lo,hi+1) for e in s['economies'] for c in s['indicators']},'Panel population mismatch')
    cross=defaultdict(dict); pairs=defaultdict(dict); products=defaultdict(dict); reported={}
    cross_rows=read_table(folder/'temporal_crosswalk.csv'); index_crosswalk(cross_rows,set(s['economies']))
    for r in cross_rows:
        y=int(r['year']); c=r['baci_code']; require(c not in cross[y],'Duplicate crosswalk key'); cross[y][c]=r
        require(not r['wdi_id'] or r['wdi_id'] in s['economies'],'Unknown or aggregate ID')
        require(bool(r['wdi_id'])==(r['status'] in ('reviewed_temporal_identity','provisional_identifier_match')),'Mapping status mismatch')
        if r['status']=='reviewed_temporal_identity':
            require(c in RULES and r['wdi_id']==RULES[c][0] and y>=RULES[c][3],'Temporal rule mismatch')
        require((c not in HISTORICAL and not r['reference_label_year']) or not r['wdi_id'],'Historical mapping not allowed')
        if r['status']=='reviewed_temporal_identity':
            target,iso2,name,first,pred,evidence=RULES[c]
            require(r['source_iso3']==target and r['wdi_iso2']==iso2 and r['raw_baci_name']==r['wdi_name']==name
                    and r['source_iso2']==('' if c=='516' else iso2) and r['evidence']==evidence,'Reviewed identity evidence mismatch')
        if r['status']=='provisional_identifier_match':
            require(r['wdi_id']==r['prior_scenario_wdi_id']==r['source_iso3'] and r['source_iso2']==r['wdi_iso2'] and bool(r['source_iso2']),'Provisional identifier evidence mismatch')
    for y,group in cross.items():
        ids=[r['wdi_id'] for r in group.values() if r['wdi_id']]; require(len(ids)==len(set(ids)),'Duplicate eligible WDI ID')
        for c,r in group.items():
            if r['status']=='reviewed_temporal_identity': require(RULES[c][4] not in group,'Predecessor overlap')
    for r in stream_table(folder/'pair_totals.csv'):
        y=int(r['year']); key=(r['exporter'],r['importer']); require(key not in pairs[y],'Duplicate pair key'); pairs[y][key]=[int(r['rows']),float(r['value_native'])]; require(pairs[y][key][0]>0 and math.isfinite(pairs[y][key][1]) and pairs[y][key][1]>0,'Invalid pair totals')
    for r in read_table(folder/'product_selection.csv'):
        y=int(r['year']); k=r['code']; require(k not in products[y],'Duplicate product key'); x=[int(r['rows']),float(r['value_native'])]+[int(r[c+'_mask']) for c in ROLES]
        require(x[0]>0 and math.isfinite(x[1]) and x[1]>0 and all(0<=m<1<<len(defs) for m in x[2:]) and x[4]&x[2]&x[3]==x[4],'Invalid product metrics/masks')
        for n in focal:
            a=int(r[n+'_both_rows']); b=float(r[n+'_both_value_native']); require(0<=a<=x[0] and 0<=b<=x[1]+max(1e-6,x[1]*1e-9) and bool(a)==bool(x[4]&(1<<list(defs).index(n))) and (b>0)==bool(a),'Invalid focal product subset'); x.extend([a,b])
        products[y][k]=x
    for r in read_table(folder/'population_coverage.csv'):
        key=(int(r['year']),r['bundle']); require(key not in reported,'Duplicate population diagnostic'); reported[key]=r
    require(set(cross)==set(pairs)==set(products)==set(s['selected_years']) and set(reported)=={(y,n) for y in cross for n in defs},'Output population mismatch')
    prior=None
    if coverage_run is not None:
        cov=Path(coverage_run); require(verify_folder(cov)==s['prior_coverage']['manifest'],'Prior coverage manifest mismatch'); prior={int(r['year']):r for r in read_table(cov/'annual_coverage.csv')}
        oldgeo=defaultdict(lambda:defaultdict(dict)); oldprod=defaultdict(dict); olddiag=defaultdict(dict)
        for r in read_table(cov/'geographic_coverage.csv'): oldgeo[int(r['year'])][r['role']][r['code']]=r
        for r in read_table(cov/'product_coverage.csv'): oldprod[int(r['year'])][r['code']]=r
        for r in read_table(cov/'integration_coverage.csv'): olddiag[int(r['year'])][r['bundle']]=r
        for r in read_table(cov/'wdi_availability.csv'):
            for c in s['indicators']: require(idx[int(r['year']),r['wdi_id'],c][0]==r[c],'Panel differs from prior availability')
    checkrows={r['year']:r for r in s['checks']}; require(len(checkrows)==len(s['checks']) and set(checkrows)==set(cross),'Check year mismatch')
    for y in cross:
        masks=eligible_masks(y,cross[y],idx,defs); require(all(int(r['availability_mask'])==masks[c] for c,r in cross[y].items()),'Availability mask differs')
        require(set(cross[y])=={c for p in pairs[y] for c in p},'Crosswalk active population mismatch')
        require(sum(x[0] for x in products[y].values())==sum(x[0] for x in pairs[y].values()) and close(math.fsum(x[1] for x in products[y].values()),math.fsum(x[1] for x in pairs[y].values())),'Product and pair totals differ')
        byrole={r:defaultdict(lambda:[0,0.0]) for r in ROLES[:2]}
        for (i,j),(n,v) in pairs[y].items():
            for role,c in [('exporter',i),('importer',j)]: byrole[role][c][0]+=n; byrole[role][c][1]+=v
        for c,r in cross[y].items():
            for role in ROLES[:2]:
                n,v=byrole[role][c]; require(n==int(r[role+'_rows']) and close(v,float(r[role+'_value_native'])),'Crosswalk trade totals differ')
        for r in diagnostics(y,pairs[y],products[y],masks,defs):
            old=reported[y,r['bundle']]
            for k,v in r.items():
                ok=close_share(v,float(old[k])) if k.endswith('_share') else close(v,float(old[k])) if isinstance(v,float) else str(v)==old[k]
                require(ok,f'Diagnostic mismatch {y} {r["bundle"]} {k}')
            if prior and r['bundle'] in olddiag[y]:
                p=float(olddiag[y][r['bundle']]['both_value_share']); require(close_share(float(old['prior_both_value_share']),p) and close_share(float(old['both_value_share_change_vs_02c']),r['both_value_share']-p),'Prior share/delta mismatch')
        c=checkrows[y]; require(c['rows']==sum(x[0] for x in pairs[y].values()) and close(c['value_native'],math.fsum(x[1] for x in pairs[y].values())) and c['pairs']==len(pairs[y]) and c['products']==len(products[y]) and c['left_lookup_rows_preserved'] is True,'Summary conservation mismatch')
        if prior:
            for c,r in cross[y].items():
                g=oldgeo[y]['exporter'].get(c) or oldgeo[y]['importer'][c]
                require(r['prior_scenario_wdi_id']==g['scenario_wdi_id'] and r['source_iso3']==g['source_iso3'] and r['source_iso2']==g['source_iso2'] and r['baci_name']==g['name'],'Crosswalk differs from prior geographic evidence')
                if y==2024: require(r['wdi_id']==g['scenario_wdi_id'],'2024 mapping differs from accepted coverage')
            verify_annual(y,pairs[y],products[y],prior[y],oldgeo[y],oldprod[y]); check_old_coverage(y,pairs[y],eligible_masks(y,cross[y],idx,defs,True),defs,olddiag[y])
    return s
