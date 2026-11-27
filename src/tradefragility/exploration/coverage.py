"""Phase 02C: annual ZIP streaming, observed coverage, conditional integration only."""
import csv
import hashlib
import io
import json
import logging
import math
import re
import tempfile
import uuid
import zipfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path

from .inventory import select_snapshot, read_wdi_group, integration_preview, write_table
from .quality import (reference, country_display_names, reviewed_country_match, is_aggregate,
                      reconcile_entity, wdi_audit, number, metrics, update, measure, ratio, HISTORICAL_CODES, CONTEMPORARY_2024)
from tradefragility.acquisition.manifest import verify_folder, file_records, write_json, now

log = logging.getLogger(__name__)
ANNUAL = re.compile(r'BACI_HS92_Y([0-9]{4})_V([0-9]+)\.csv\Z')
HS6 = re.compile(r'[0-9]{6}\Z')
# Explicitly motivated by the accepted 2024 missingness review, not a criticality ranking.
REVIEW_PRODUCTS = ('271600','854211','851790','841191','100110','860691','300339','293319')
BASELINE = 'scale_gdp_population'
TOP = 5  # presentation cap, never an analytical eligibility threshold
DATE_LABEL = re.compile(r'\(\.\.\.([0-9]{4})\)')
REVIEWED_2024_CODES = set(CONTEMPORARY_2024) | {'516'}


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def close_share(a,b):
    return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-12)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def add_metrics(dest, source):
    for i, value in enumerate(source):
        dest[i] += value


def reconcile_metrics(groups, total, label):
    for n in (0, 1, 2, 6):
        require(sum(m[n] for m in groups.values()) == total[n], f'{label}: count mismatch ({n})')
    for n in (3, 4, 5):
        require(close(sum(m[n] for m in groups.values()), total[n]), f'{label}: value mismatch ({n})')


def annual_members(z, version):
    result = {}
    for item in z.infolist():
        if item.is_dir():
            continue
        name = Path(item.filename).name
        m = ANNUAL.fullmatch(name)
        if not m:
            if name.startswith('BACI_HS92_Y') and name.endswith('.csv'):
                raise ValueError(f'Unexpected annual member: {item.filename}')
            continue
        year = int(m[1])
        require(not version or not str(version).isdigit() or m[2] == str(version), 'Mixed BACI release')
        require(year not in result, f'Duplicate archive year: {year}')
        result[year] = item
    require(bool(result), 'No annual trade members')
    if version == '202601':
        require(sorted(result) == list(range(1995, 2025)), 'Expected complete 1995–2024 archive')
    return result


def scan_annual(stream, year, countries, products, targets=REVIEW_PRODUCTS):
    """One pass. Aggregate all pairs/products, keep joint product-pairs only for review targets.

    Exact duplicate detection is possible without a key index only when the entire
    observed raw key sequence is monotone under the explicit total order below.
    Otherwise adjacent repetitions are a lower bound, never a proof of uniqueness.
    """
    reader = csv.reader(stream, strict=True)
    header = next(reader, None)
    require(header is not None and len(header) == len(set(header)) and set('tijkvq') <= set(header),
            f'{year}: unexpected trade header {header}')
    indices = [header.index(c) for c in 'tijkvq']; normal_order=header==list('tijkvq')
    total = metrics(); pairs = defaultdict(metrics); prod = defaultdict(metrics)
    targeted = defaultdict(metrics); targets = set(targets); issues = Counter()
    if set(header) != set('tijkvq'): issues['extra_columns'] = len(set(header)-set('tijkvq'))
    rows = adjacent = descending = 0; prev = None; expected = str(year)
    # Length-then-text order for numeric identifiers (raw text tie-breaks retained).
    # Does not normalize the identifiers used for grouping or equality.
    order = {c: (len(c), c) for c in countries}
    valid_product = {c for c in products if HS6.fullmatch(c)}
    for row in reader:
        rows += 1
        if rows % 1_000_000 == 0:
            log.info('%s: %s records scanned', year, f'{rows:,}')
        if len(row) != len(header):
            issues['malformed_rows'] += 1
            continue
        t,i,j,k,v,q = row if normal_order else (row[x] for x in indices)
        key = (t, order.get(i) or (len(i),i), order.get(j) or (len(j),j), k)
        if prev is not None:
            adjacent += key == prev
            descending += key < prev
        prev = key
        if t != expected: issues['year_mismatch'] += 1
        if i not in countries: issues['unknown_exporter'] += 1
        if j not in countries: issues['unknown_importer'] += 1
        if k not in products: issues['unknown_product'] += 1
        if k not in valid_product and not HS6.fullmatch(k): issues['invalid_hs6'] += 1
        if i == j: issues['self_trade'] += 1
        if not all((t,i,j,k)): issues['blank_key_component'] += 1
        vs,vn = number(v); qs,_ = number(q)
        if vs != 'positive': issues['v_'+vs] += 1
        if qs != 'positive': issues['q_'+qs] += 1
        val = vn if vs == 'positive' else None
        update(total,qs,val); update(pairs[i,j],qs,val); update(prod[k],qs,val)
        if k in targets: update(targeted[k,i,j],qs,val)
    require(rows == total[0] + issues.get('malformed_rows',0), f'{year}: width reconciliation failed')
    require(total[0] > 0, f'{year}: no width-valid records')
    reconcile_metrics(pairs,total,'bilateral'); reconcile_metrics(prod,total,'product')
    geo = {'exporter':defaultdict(metrics), 'importer':defaultdict(metrics)}
    for (i,j),m in pairs.items():
        add_metrics(geo['exporter'][i],m); add_metrics(geo['importer'][j],m)
    for role,groups in geo.items(): reconcile_metrics(groups,total,role)
    for k in targets & set(prod):
        reconcile_metrics({(i,j):m for (p,i,j),m in targeted.items() if p==k},prod[k],f'target {k}')
    annual = dict(year=year, rows=rows, width_valid_rows=total[0], malformed_rows=rows-total[0],
                  header='|'.join(header), issues=dict(issues),
                  distinct_exporters=len(geo['exporter']), distinct_importers=len(geo['importer']),
                  distinct_entities=len(set(geo['exporter']) | set(geo['importer'])),
                  distinct_products=len(prod), distinct_bilateral_pairs=len(pairs),
                  descending_key_transitions=descending, adjacent_duplicate_excess=adjacent,
                  exact_duplicate_excess=adjacent if descending==0 else None,
                  duplicate_evidence='exact_by_verified_order' if descending==0 else 'adjacent_lower_bound_only',
                  **{k:v for k,v in measure(total).items() if k!='rows'})
    return annual, total, geo, prod, pairs, targeted


def wdi_states(folder, manifest):
    """Reuse audited classification and retain the economy-indicator-year matrix.

    Finite means observed and numeric, not scientifically admissible for every use.
    """
    report, metadata, finite, direct = wdi_audit(folder,manifest)
    require(not report['problems'], f'WDI audit problems: {report["problems"]}')
    economies = {k for k,r in metadata.items() if not is_aggregate(r)}
    by_iso2 = defaultdict(list)
    for k,r in metadata.items():
        if r.get('iso2Code'): by_iso2[r['iso2Code']].append(k)
    start,end = manifest['configuration']['years']; indicators = manifest['configuration']['indicators']
    states = {}
    for code in indicators:
        records,_ = read_wdi_group(folder,code)
        for r in records:
            category, ident, _ = reconcile_entity(r,metadata,by_iso2)
            if category != 'economy': continue
            year = int(r['date']); key=(year,ident,code)
            require(key not in states, f'Duplicate WDI economy observation: {key}')
            # wdi_audit already blocks invalid/missing value fields.
            states[key] = 'finite' if ident in finite[code,str(year)] else 'null'
    for r in report['coverage']:
        if r['category'] != 'economy': continue
        y=int(r['year']); code=r['indicator']
        observed=Counter(states.get((y,e,code),'absent') for e in economies)
        require(observed['finite']==r['finite'] and observed['null']==r['null'] and
                observed['finite']+observed['null']==r['rows'], 'WDI matrix reconciliation failed')
    matrix = [dict(year=y,wdi_id=e,**{code:states.get((y,e,code),'absent') for code in indicators})
              for y in range(start,end+1) for e in sorted(economies)]
    return report,metadata,finite,direct,matrix


def bundles(indicators):
    result = {'mapping_only': []}
    result.update({code:[code] for code in indicators})
    proposals = {BASELINE:['NY.GDP.MKTP.CD','SP.POP.TOTL'],
                 'real_growth_inflation':['NY.GDP.MKTP.KD','NY.GDP.MKTP.KD.ZG','FP.CPI.TOTL.ZG'],
                 'external_liquidity':['FI.RES.TOTL.CD','BN.CAB.XOKA.GD.ZS']}
    for name,codes in proposals.items():
        if set(codes)<=set(indicators): result[name]=codes
    if 'DT.DOD.DECT.CD' in indicators and len(indicators)>1:
        result['all_except_external_debt']=[c for c in indicators if c!='DT.DOD.DECT.CD']
    result['all_indicators']=list(indicators)
    return result


def reference_label_year(country):
    match=DATE_LABEL.search(country.get('country_name',''))
    return int(match[1]) if match else None


def mapping_for_year(year, active, countries, metadata, preview, prior_rows, wdi_years):
    """2024 reviewed/provisional mappings; historical identifier scenario, never approval.

    The historical scenario intentionally reuses ONLY standard exact ISO2/ISO3 matches.
    It does not transfer the four 2024 exceptions, and does not assert territorial continuity.
    """
    mapping = {}; decisions = {}
    scope = ('reviewed_2024_scope' if year==2024 else 'historical_identifier_only_scenario') if year in wdi_years else 'outside_acquired_wdi_period'
    for code in active:
        if scope=='outside_acquired_wdi_period':
            decisions[code]='outside_acquired_wdi_period'; continue
        r=preview.get(code)
        if r is None:
            decisions[code]='unknown_reference_code'; continue
        if year==2024:
            status,_,_,ident=reviewed_country_match(r,countries[code],metadata,year,True)
            old=prior_rows.get(code,{})
            require(status==old.get('status') and (ident or '')==old.get('eligible_wdi_id',''),
                    f'2024 mapping differs from accepted 02B: {code}')
        else:
            old=prior_rows.get(code,{})
            # Use the observed source metadata and prior standard exact match as a
            # conservative scenario, never a historical crosswalk. No exception transfer.
            historical_label=code in HISTORICAL_CODES or reference_label_year(countries[code]) is not None
            ident=old.get('eligible_wdi_id') if old.get('status')=='exact_match' and not historical_label and code not in REVIEWED_2024_CODES else None
            if ident:
                m=metadata.get(ident,{})
                require(r['status']=='exact_match' and r['iso3']==ident and m and not is_aggregate(m)
                        and countries[code].get('country_iso2')==m.get('iso2Code')
                        and bool(m.get('iso2Code')), f'Historical scenario metadata conflict: {code}')
                status='historical_identifier_candidate'
            else: status='historical_reference_entity_withheld' if historical_label else 'reviewed_2024_exception_withheld' if code in REVIEWED_2024_CODES else 'historical_mapping_withheld'
        decisions[code]=status
        if ident:
            require(ident in metadata and not is_aggregate(metadata[ident]), 'Aggregate or unknown mapping')
            mapping[code]=ident
    require(len(mapping)==len(set(mapping.values())), 'Nonunique integration IDs')
    return scope,mapping,decisions


def coverage_rows(year, scope, mapping, finite, direct, definitions, pairs, total, geo, economies):
    """Exact directional and joint endpoint coverage, calculated from actual pair flows."""
    output=[]; usable_by_bundle={}
    for name,codes in definitions.items():
        eligible=set(economies)
        if codes:
            for c in codes: eligible &= finite[c,str(year)]
        usable={k for k,v in mapping.items() if v in eligible}
        usable_by_bundle[name]=usable
        ex=im=both=0.0; er=ir=br=0; ep=ip=bp=0
        for (i,j),m in pairs.items():
            a=i in usable; b=j in usable
            if a: ex+=m[3]; er+=m[0]; ep+=m[6]
            if b: im+=m[3]; ir+=m[0]; ip+=m[6]
            if a and b: both+=m[3]; br+=m[0]; bp+=m[6]
        require(br<=min(er,ir) and bp<=min(ep,ip) and br>=er+ir-total[0] and bp>=ep+ip-total[6], 'Joint row bounds failed')
        require(both<=min(ex,im)+max(total[3]*1e-9,1e-6) and both>=ex+im-total[3]-max(total[3]*1e-9,1e-6), 'Joint value bounds failed')
        output.append(dict(year=year,scope=scope,bundle=name,indicators='|'.join(codes),
                           wdi_economies=len(economies),wdi_economies_joint_finite=len(eligible) if codes else None,
                           mapped_entities=len(mapping),mapped_entities_with_direct_record=sum(x in direct[str(year)] for x in mapping.values()),
                           eligible_active_entities=len(usable),eligible_exporters=len(usable & set(geo['exporter'])),
                           eligible_importers=len(usable & set(geo['importer'])),
                           width_valid_rows=total[0],positive_value_rows=total[6],positive_value_native=total[3],
                           exporter_rows=er,importer_rows=ir,both_rows=br,
                           exporter_positive_value_rows=ep,importer_positive_value_rows=ip,both_positive_value_rows=bp,
                           exporter_value_native=ex,importer_value_native=im,both_value_native=both,
                           exporter_value_share=ratio(ex,total[3]),importer_value_share=ratio(im,total[3]),both_value_share=ratio(both,total[3]),
                           exporter_row_share=ratio(er,total[0]),importer_row_share=ratio(ir,total[0]),both_row_share=ratio(br,total[0])))
    return output,usable_by_bundle



def availability_mask(ident, year, finite, indicators):
    if not ident: return 0
    # bit 0: eligible mapping in the explicitly stated scenario. Other bits: direct finite WDI.
    return 1 | sum(1 << n for n,c in enumerate(indicators,1) if ident in finite[c,str(year)])


def endpoint_patterns(year, scope, mapping, finite, indicators, pairs, total):
    """Compact sufficient statistics for exact independent joint-coverage recomputation.

    Collapse pairs with identical availability signatures; no full bilateral cube exported.
    """
    masks={code:availability_mask(ident,year,finite,indicators) for code,ident in mapping.items()}
    groups=defaultdict(metrics)
    for (i,j),m in pairs.items(): add_metrics(groups[masks.get(i,0),masks.get(j,0)],m)
    reconcile_metrics(groups,total,'endpoint availability patterns')
    return [dict(year=year,scope=scope,exporter_mask=x,importer_mask=y,rows=m[0],
                 positive_value_rows=m[6],positive_value_native=m[3]) for (x,y),m in sorted(groups.items())]


def required_mask(codes, indicators):
    return 1 | sum(1 << (indicators.index(c)+1) for c in codes)


def same_csv(path, records):
    """Check against the previous verified audit, without rewriting its files."""
    actual=read_table(path)
    expected=[{k:'' if v is None else str(v) for k,v in r.items()} for r in records]
    require(actual==expected,f'CSV evidence differs: {path.name}')
    return len(actual)

def strategic_rows(year, scope, pairs, targeted, products, baseline, targets=REVIEW_PRODUCTS):
    """Rank within selected product/role groups by value, unusable-q value and
    baseline-uncovered value. Ranking caps are output limits, not quality thresholds.
    All observations in a selected group's ranking population enter the calculation.
    """
    rows=[]
    product_pairs=defaultdict(dict)
    for (k,i,j),m in targeted.items(): product_pairs[k][i,j]=m
    selections=[('ALL','bilateral',pairs)]
    for k in targets:
        group=product_pairs.get(k,{})
        if not group: continue
        selections.append((k,'bilateral',group))
    for k,role,group in selections:
        dimensions={'bilateral':group}
        if k!='ALL': dimensions.update({'exporter':defaultdict(metrics),'importer':defaultdict(metrics)})
        joint={d:defaultdict(float) for d in dimensions}
        for (i,j),m in group.items():
            if k!='ALL':
                add_metrics(dimensions['exporter'][i],m); add_metrics(dimensions['importer'][j],m)
            if baseline is not None and i in baseline and j in baseline:
                joint['bilateral'][i,j]+=m[3]
                if k!='ALL': joint['exporter'][i]+=m[3]; joint['importer'][j]+=m[3]
        for dim,groups in dimensions.items():
            def ranks(value):
                return {key:n for n,key in enumerate(sorted((x for x in groups if value(x)>0),key=lambda x:(-value(x),x))[:TOP],1)}
            rank_v=ranks(lambda x:groups[x][3]); rank_q=ranks(lambda x:groups[x][5]); rank_b={} if baseline is None else ranks(lambda x:max(0.0,groups[x][3]-joint[dim][x]))
            for key in sorted(set(rank_v)|set(rank_q)|set(rank_b)):
                m=groups[key]; i,j=key if dim=='bilateral' else (key,'') if dim=='exporter' else ('',key)
                covered=None if baseline is None else joint[dim][key]
                rows.append(dict(year=year,scope=scope,product=k,description=products.get(k,{}).get('description',''),dimension=dim,
                                 exporter=i,importer=j,ranking_population_groups=len(groups),rank_value=rank_v.get(key),
                                 rank_unusable_q_value=rank_q.get(key),rank_baseline_uncovered=rank_b.get(key),
                                 baseline_both_value_native=covered,baseline_both_value_share=ratio(covered,m[3]) if covered is not None else None,
                                 **measure(m)))
    return rows


def read_table(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))


def compare_2024(annual,total,geo,prod,mapping,coverage,old,audit):
    prev=next(t for t in old['trade'] if t['year']==2024)
    require(prev['keys']['distinct']==prev['width_valid_rows'] and prev['keys']['excess_rows']==0 and prev['keys']['duplicate_groups']==0,'Prior exact 2024 key audit not clean')
    require(annual['rows']==prev['rows'] and annual['width_valid_rows']==prev['width_valid_rows'] and annual['issues']==prev['issues'], '2024 structural counts differ from 02B')
    for k,v in measure(total).items():
        p=prev['quantity'][k]
        require(v==p if isinstance(p,int) or p is None else v is not None and (close_share(v,p) if k.endswith('_share') else close(v,p)), f'2024 quantity mismatch: {k}')
    require(annual['adjacent_duplicate_excess']==0, '2024 adjacent duplicate contradicts accepted exact audit')
    # Reproduce every geographic and product group from the accepted missingness report.
    groups={**geo,'product':prod,'hs2':defaultdict(metrics)}
    for k,m in prod.items(): add_metrics(groups['hs2'][k[:2]],m)
    seen=set()
    for r in read_table(audit/'quantity_missingness.csv'):
        if r['year']!='2024': continue
        d,k=r['dimension'],r['code']; key=(d,k)
        require(key not in seen and k in groups[d], f'Unexpected 02B group: {key}'); seen.add(key)
        for name,val in measure(groups[d][k]).items():
            raw=r[name]
            require((not raw if val is None else (close_share(float(raw),val) if name.endswith('_share') else close(float(raw),val)) if isinstance(val,float) else int(raw)==val), f'2024 grouped measure mismatch: {key}/{name}')
    require(seen=={(d,k) for d,g in groups.items() for k in g}, '2024 grouped coverage keys differ')
    old_coverage=read_table(audit/'matched_trade_wdi_coverage.csv'); by={r['bundle']:r for r in coverage}
    old_keys=set()
    for r in old_coverage:
        if r['year']!='2024': continue
        role=r['role']; result=by[r['indicator']]; key=(r['indicator'],role)
        require(role in ('exporter','importer') and key not in old_keys,'Unexpected prior coverage row'); old_keys.add(key)
        require(int(r['active_entities'])==len(geo[role]) and int(r['entities_with_direct_finite_wdi'])==result['eligible_exporters' if role=='exporter' else 'eligible_importers'], '2024 indicator entity count mismatch')
        require(close(float(r['positive_value_native']),total[3]) and close(float(r['covered_positive_value_native']),result[role+'_value_native']), f'2024 indicator value mismatch: {key}')
        share=result[role+'_value_share']; require((not r['covered_value_share'] if share is None else close_share(float(r['covered_value_share']),share)), f'2024 indicator share mismatch: {key}')
    require(old_keys=={(c,role) for c in old['source_snapshots']['world_bank']['configuration']['indicators'] for role in ('exporter','importer')}, 'Missing prior 2024 indicator coverage')
    previous={r['baci_code']:r for r in read_table(audit/'country_match_preview.csv') if r['year']=='2024'}
    require(mapping=={k:r['eligible_wdi_id'] for k,r in previous.items() if r['eligible_wdi_id'] and r['active']=='True'}, '2024 eligible active mapping set differs')
    return {'status':'PASS','grouped_rows_reconciled':len(seen),'indicator_direction_rows_reconciled':len(old_keys),'exact_key_uniqueness':'reused_02B_exact_audit'}


def open_writer(stack, path, columns):
    f=stack.enter_context(path.open('w',encoding='utf-8',newline=''))
    w=csv.DictWriter(f,fieldnames=columns,extrasaction='raise'); w.writeheader(); return w


def run_coverage(root, audit_run, years=None, baci_snapshot=None, wdi_snapshot=None):
    root=Path(root).resolve(); audit=Path(audit_run).resolve(); audit_manifest=verify_folder(audit)
    old=json.loads((audit/'quality.json').read_text(encoding='utf-8'))
    require(old.get('phase')=='02B' and old.get('revision')=='2024-country-review-v1' and not old.get('blockers') and old.get('status')=='AUDIT_COMPLETE_REVIEW_REQUIRED', 'Final corrected Phase 02B audit required')
    require(old['measurement_review']['status']=='RELEASE_UNITS_CONFIRMED','BACI units must be confirmed')
    bp,bm=select_snapshot(root,'baci_hs92',baci_snapshot); wp,wm=select_snapshot(root,'world_bank',wdi_snapshot)
    require(old['source_snapshots']=={'baci':bm,'world_bank':wm},'Raw snapshots differ from final 02B')
    prior_name=old['prior_inventory']['path']; require(Path(prior_name).name==prior_name and not prior_name.startswith('.'),'Invalid prior inventory path')
    prior=root/'artifacts/exploration'/prior_name
    require(verify_folder(prior)==old['prior_inventory']['manifest'],'Prior inventory manifest differs from 02B')
    inv=json.loads((prior/'inventory.json').read_text(encoding='utf-8'))
    require(inv['sources']==old['source_snapshots'] and not inv['blockers'],'Prior inventory mismatch')
    cfg=bm['configuration']; country_file=next(n for n in cfg['members'] if n.startswith('country_codes_')); product_file=next(n for n in cfg['members'] if n.startswith('product_codes_'))
    countries=reference(bp/country_file,'country_code'); products=reference(bp/product_file,'code')
    names,encoding=country_display_names(bp,bm,country_file,countries)
    require(encoding==old['encoding_review'],'Country source encoding review differs')
    w,metadata,finite,direct,matrix=wdi_states(wp,wm)
    require({k:v for k,v in w.items() if k not in ('coverage','reconciliation','entities','identifier_exceptions','economy_coverage')}==old['wdi'],'WDI audit metadata differs from 02B')
    economies={k for k,r in metadata.items() if not is_aggregate(r)}
    wdi_checks={name:same_csv(audit/name,w[key]) for name,key in [('wdi_coverage.csv','coverage'),('wdi_economy_coverage.csv','economy_coverage'),('wdi_entity_reconciliation.csv','reconciliation'),('wdi_identifier_exceptions.csv','identifier_exceptions'),('wdi_metadata_presence.csv','entities')]}
    preview=integration_preview(countries,metadata,set(metadata)-economies)
    require({k:v for k,v in preview.items() if k!='rows'}==old['integration'],'Preliminary integration differs')
    preview={r['baci_code']:r for r in preview['rows']}
    prior_rows={r['baci_code']:r for r in read_table(audit/'country_match_preview.csv') if r['year']=='2024'}
    require(set(prior_rows)==set(countries),'Final 02B country reference keys differ')
    start,end=wm['configuration']['years']; wdi_years=set(range(start,end+1)); indicators=wm['configuration']['indicators']; definitions=bundles(indicators)
    base=root/'artifacts/exploration'; base.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(bp/cfg['filename']) as z, tempfile.TemporaryDirectory(prefix='.coverage-',dir=base) as temp:
        stage=Path(temp); members=annual_members(z,cfg.get('version')); available=sorted(members)
        actual=[{'name':i.filename,'bytes':i.file_size,'compressed_bytes':i.compress_size,'crc32':f'{i.CRC:08x}'} for i in z.infolist() if not i.is_dir()]
        require(actual==inv['baci']['archive_members'] and available==inv['baci']['archive_years'],'Archive inventory differs from 02A')
        selected=available if years is None else sorted(set(years))
        require(bool(selected) and set(selected)<=set(available),'Requested years unavailable')
        # The 2024 archive member must be identical to the audited extracted CSV.
        if 2024 in selected:
            name=Path(members[2024].filename).name
            file=next(r for r in bm['files'] if r['path']==name)
            h=hashlib.sha256()
            with z.open(members[2024]) as raw:
                for chunk in iter(lambda:raw.read(1024*1024),b''): h.update(chunk)
            require(h.hexdigest()==file['sha256'] and members[2024].file_size==file['bytes'],'2024 archived CSV differs from extracted audited file')
        write_table(stage/'wdi_availability.csv',matrix,['year','wdi_id',*indicators])
        annuals=[]; checks={'wdi_prior_rows_reconciled':wdi_checks}; history=defaultdict(list); prior_sets=None; transitions=[]; review_years=[]; headlines=[]; top_products=[]
        measure_fields=list(measure(metrics()))
        geographic_fields=['year','role','code','name','reference_present','source_iso3','source_iso2','reference_label_year','observed_after_label_year','prior_2024_mapping_status','integration_scope','mapping_status','scenario_wdi_id','same_year_direct_wdi',*measure_fields]
        product_fields=['year','code','reference_present','hs6_valid','legacy_non_wco','quantity_semantics','description',*measure_fields]
        strategic_fields=['year','scope','product','description','dimension','exporter','importer','ranking_population_groups','rank_value','rank_unusable_q_value','rank_baseline_uncovered','baseline_both_value_native','baseline_both_value_share',*measure_fields]
        integration_fields=['year','scope','bundle','indicators','wdi_economies','wdi_economies_joint_finite','mapped_entities','mapped_entities_with_direct_record','eligible_active_entities','eligible_exporters','eligible_importers','width_valid_rows','positive_value_rows','positive_value_native','exporter_rows','importer_rows','both_rows','exporter_positive_value_rows','importer_positive_value_rows','both_positive_value_rows','exporter_value_native','importer_value_native','both_value_native','exporter_value_share','importer_value_share','both_value_share','exporter_row_share','importer_row_share','both_row_share']
        with ExitStack() as stack:
            gw=open_writer(stack,stage/'geographic_coverage.csv',geographic_fields); pw=open_writer(stack,stage/'product_coverage.csv',product_fields)
            iw=open_writer(stack,stage/'integration_coverage.csv',integration_fields); sw=open_writer(stack,stage/'strategic_flow_coverage.csv',strategic_fields)
            ew=open_writer(stack,stage/'endpoint_patterns.csv',['year','scope','exporter_mask','importer_mask','rows','positive_value_rows','positive_value_native'])
            for year in selected:
                log.info('Starting %s (%s/%s)',year,len(annuals)+1,len(selected))
                with z.open(members[year]) as raw, io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as text:
                    a,total,geo,prod,pairs,targeted=scan_annual(text,year,countries,products)
                active=set(geo['exporter'])|set(geo['importer'])
                scope,mapping,decisions=mapping_for_year(year,active,countries,metadata,preview,prior_rows,wdi_years)
                # Wrong-year observations cannot support a same-year integration calculation.
                if a['issues'].get('year_mismatch'):
                    scope='withheld_year_mismatch'; mapping={}; decisions={k:scope for k in active}
                cov=[]; usable={}
                if scope not in ('outside_acquired_wdi_period','withheld_year_mismatch'):
                    cov,usable=coverage_rows(year,scope,mapping,finite,direct,definitions,pairs,total,geo,economies)
                    iw.writerows(cov)
                    ew.writerows(endpoint_patterns(year,scope,mapping,finite,indicators,pairs,total))
                    headlines.extend({k:r[k] for k in ('year','scope','bundle','eligible_active_entities','exporter_value_share','importer_value_share','both_value_share')} for r in cov if r['bundle'] in ('mapping_only',BASELINE,'all_except_external_debt','all_indicators'))
                if year==2024:
                    checks['2024']=compare_2024(a,total,geo,prod,mapping,cov,old,audit)
                    a['duplicate_evidence']='exact_02B_reconciled_same_archive_bytes'; a['exact_duplicate_excess']=0
                a['integration_scope']=scope; a['mapped_active_entities']=len(mapping) if cov else None
                a['archive_member']=members[year].filename; a['archive_uncompressed_bytes']=members[year].file_size
                a['active_dated_reference_codes']=[c for c in sorted(active) if reference_label_year(countries.get(c,{})) is not None]
                a['active_codes_after_reference_label_year']=[c for c in a['active_dated_reference_codes'] if year>reference_label_year(countries[c])]
                top_products.append(dict(year=year,products=[dict(code=k,description=products.get(k,{}).get('description',''),**measure(prod[k])) for k in sorted((k for k in prod if prod[k][5]>0),key=lambda k:(-prod[k][5],k))[:TOP]]))
                a['structural_review_required']=bool(set(a['issues'])-{'q_blank'} or a['exact_duplicate_excess'] not in (0,None) or a['exact_duplicate_excess'] is None or a['active_codes_after_reference_label_year'])
                if a['structural_review_required']: review_years.append(year)
                annuals.append(a)
                for role,groups in geo.items():
                    for code,m in sorted(groups.items()):
                        ident=mapping.get(code,''); history[role,code].append(year)
                        ref=countries.get(code,{}); label_year=reference_label_year(ref)
                        gw.writerow(dict(year=year,role=role,code=code,name=names.get(code,''),reference_present=code in countries,source_iso3=ref.get('country_iso3',ref.get('country_iso3_code','')),source_iso2=ref.get('country_iso2',''),reference_label_year=label_year,observed_after_label_year=year>label_year if label_year is not None else None,prior_2024_mapping_status=prior_rows.get(code,{}).get('status','unknown_reference_code'),integration_scope=scope,mapping_status=decisions[code],scenario_wdi_id=ident,same_year_direct_wdi=(ident in direct[str(year)]) if ident else None,**measure(m)))
                for code,m in sorted(prod.items()):
                    history['product',code].append(year)
                    pw.writerow(dict(year=year,code=code,reference_present=code in products,hs6_valid=bool(HS6.fullmatch(code)),legacy_non_wco=code=='9999AA',quantity_semantics='metric_tons_not_applicable' if code=='271600' else 'requires_product_coverage_review',description=products.get(code,{}).get('description',''),**measure(m)))
                sw.writerows(strategic_rows(year,scope,pairs,targeted,products,usable.get(BASELINE)))
                sets={'exporter':set(geo['exporter']),'importer':set(geo['importer']),'product':set(prod)}
                if prior_sets:
                    py,ps=prior_sets
                    for dim,s in sets.items(): transitions.append(dict(from_year=py,to_year=year,adjacent_calendar_years=year==py+1,dimension=dim,shared=len(s&ps[dim]),entered=len(s-ps[dim]),exited=len(ps[dim]-s)))
                prior_sets=(year,sets)
                log.info('Completed %s: %s rows, %s products, scope=%s',year,f"{a['rows']:,}",len(prod),scope)
                # Explicitly release the per-year groups before reading the next member.
                del geo,prod,pairs,targeted,sets,cov,usable,total
        annual_table=[{k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in a.items()} for a in annuals]
        write_table(stage/'annual_coverage.csv',annual_table,list(annual_table[0]))
        histories=[dict(dimension=d,code=c,first_observed=min(ys),last_observed=max(ys),observed_year_count=len(ys),observed_years='|'.join(map(str,ys)),present_all_selected_years=len(ys)==len(selected)) for (d,c),ys in sorted(history.items())]
        write_table(stage/'code_history.csv',histories,['dimension','code','first_observed','last_observed','observed_year_count','observed_years','present_all_selected_years'])
        write_table(stage/'annual_transitions.csv',transitions,['from_year','to_year','adjacent_calendar_years','dimension','shared','entered','exited'])
        summary=dict(phase='02C',status='COVERAGE_COMPLETE_REVIEW_REQUIRED' if selected==available else 'PILOT_COMPLETE_REVIEW_REQUIRED',scientific_readiness='NOT_ESTABLISHED',created_at=now(),
                     source_snapshots={'baci':bm,'world_bank':wm},prior_audit={'path':audit.name,'manifest':audit_manifest,'review_scope':'Phase 02B accepted with qualifications by user; immutable software status preserved'},
                     prior_inventory=old['prior_inventory'],available_years=available,selected_years=selected,annual=annuals,
                     wdi_years=[start,end],wdi_economies=len(economies),wdi_nonaggregate_ids=sorted(economies),wdi_indicators=indicators,bundles=definitions,
                     endpoint_mask_bits={'0':'eligible_mapping',**{str(n):c for n,c in enumerate(indicators,1)}},integration_headlines=headlines,top_quantity_exposure_products=top_products,
                     strategic_review_products=list(REVIEW_PRODUCTS),strategic_ranking_cap=TOP,checks=checks,structural_review_years=review_years,
                     persistent_codes={d:sum(r['dimension']==d and r['present_all_selected_years'] for r in histories) for d in ('exporter','importer','product')},
                     measurement=old['measurement_review'],limitations=[
                         'Only 2024 has the accepted Phase 02B exact disk-backed audit. Historical exact duplicate counts are only available where the full key sequence is monotone; otherwise adjacent repeats are a lower bound.',
                         'Historical identifier-only scenario (2010–2023) uses 2024 standard exact ISO2/ISO3 candidates only; no reviewed exceptions transferred. Coverage is conditional on this conservative candidate set, not maximum attainable coverage. Neither stable territorial boundaries nor historical mappings are established. 1995–2009 are outside acquired WDI scope.',
                         '2024 reviewed exceptions and standard provisional mappings apply only to 2024. Direct finite indicator availability is not scientific suitability. Joint bundles are diagnostics, not proposed indices.',
                         'All group/value denominators are width-valid recorded rows and positive finite nominal trade value before exclusions or deduplication. Malformed rows counted separately. Wrong-year rows withhold same-year integration. Other structural issues require review.',
                         'Code persistence means presence, not territorial or product-definition equivalence. Date suffixes in reference labels are source clues, not independently validated validity dates. HS92 release consistency does not establish stable economic meaning. Annual nominal USD totals are not real growth.',
                         'Quantity coverage is availability, not physical comparability; electrical energy is excluded from metric-ton analysis. No imputation or arbitrary coverage cutoffs.',
                         'Strategic outputs rank actual flows for eight 2024-review products and all-product bilateral totals; not exhaustive strategic importance or criticality. Top-five per ranking is a reporting cap. Baseline is GDP plus population, both endpoints.',
                         'Endpoint patterns retain joint availability signatures (mapping and direct finite indicator bits), not an exhaustive bilateral panel; independently reconcile every joint coverage ratio.',
                         'No causal vulnerability, production, domestic consumption, hidden dependency or supply replacement capacity established. No Phase 02D implementation.'])
        write_json(stage/'summary.json',summary)
        write_json(stage/'manifest.json',{'status':'success','files':file_records(stage)})
        verify_coverage(stage)
        final=base/('02c-'+uuid.uuid4().hex[:12]); stage.rename(final)
    return final,summary


def verify_coverage(folder):
    """Verify hashes and independently reconcile output populations and joint coverage."""
    folder=Path(folder); verify_folder(folder)
    s=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    require(s.get('phase')=='02C' and s.get('scientific_readiness')=='NOT_ESTABLISHED','Not a coverage report')
    selected=s['selected_years']; available=s['available_years']
    require(bool(selected) and selected==sorted(set(selected)) and set(selected)<=set(available),'Invalid selected scope')
    require(s['status']==('COVERAGE_COMPLETE_REVIEW_REQUIRED' if selected==available else 'PILOT_COMPLETE_REVIEW_REQUIRED'),'Scope/status mismatch')
    annual={str(a['year']):a for a in s['annual']}; require(len(annual)==len(s['annual']) and sorted(map(int,annual))==selected,'Annual scope mismatch')
    same_csv(folder/'annual_coverage.csv',[{k:json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in a.items()} for a in s['annual']])
    indicators=s['wdi_indicators']; definitions=s['bundles']; economies=set(s['wdi_nonaggregate_ids']); start,end=s['wdi_years']
    require(len(economies)==s['wdi_economies'] and len(economies)==len(s['wdi_nonaggregate_ids']),'WDI population mismatch')
    require(definitions==bundles(indicators) and s['endpoint_mask_bits']=={'0':'eligible_mapping',**{str(n):c for n,c in enumerate(indicators,1)}},'Bundle or mask definition mismatch')
    matrix={}; masks={}
    for r in read_table(folder/'wdi_availability.csv'):
        y,e=r['year'],r['wdi_id']; key=(y,e)
        require(key not in matrix and start<=int(y)<=end and e in economies and all(r[c] in ('finite','null','absent') for c in indicators),'WDI matrix identity/state mismatch')
        matrix[key]=r
        masks[key]=1|sum(1<<n for n,c in enumerate(indicators,1) if r[c]=='finite')
    require(set(matrix)=={(str(y),e) for y in range(start,end+1) for e in economies},'Incomplete WDI availability matrix')
    observed=defaultdict(list); active_by_year=defaultdict(set); geo_ids={}; geo_masks=defaultdict(lambda:[0,0,0.0]); product_keys=set(); top_product_candidates=defaultdict(list)
    integration_years={y for y,a in annual.items() if a['integration_scope'] not in ('outside_acquired_wdi_period','withheld_year_mismatch')}
    for y,a in annual.items():
        expected_scope='withheld_year_mismatch' if a['issues'].get('year_mismatch') else 'outside_acquired_wdi_period' if not start<=int(y)<=end else 'reviewed_2024_scope' if y=='2024' else 'historical_identifier_only_scenario'
        require(a['integration_scope']==expected_scope,'Invalid annual integration scope')
    require(('2024' in annual)==('2024' in s['checks']) and ('2024' not in annual or s['checks']['2024']['status']=='PASS'),'Missing 2024 reconciliation')
    for filename,dimensions in [('geographic_coverage.csv',('exporter','importer')),('product_coverage.csv',('product',))]:
        groups=defaultdict(metrics); counts=Counter(); seen=set()
        with (folder/filename).open(encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                dim=r.get('role','product'); y=r['year']; code=r['code']; key=(y,dim,code)
                require(y in annual and dim in dimensions and key not in seen,'Duplicate/unknown coverage group'); seen.add(key); counts[y,dim]+=1
                observed[dim,code].append(int(y))
                m=[int(r['rows']),int(r['q_blank_rows']),int(r['q_other_unusable_rows']),float(r['positive_value_native']),float(r['blank_q_value_native']),float(r['unusable_q_value_native']),int(r['positive_value_rows'])]
                require(m[0]>0 and 0<=m[1]+m[2]<=m[0] and 0<=m[6]<=m[0] and all(math.isfinite(x) and x>=0 for x in m) and m[4]<=m[5]+1e-6 and m[5]<=m[3]+max(m[3]*1e-9,1e-6),'Invalid group metrics')
                for field,value in measure(m).items():
                    require((not r[field] if value is None else (close_share(float(r[field]),value) if field.endswith('_share') else close(float(r[field]),value)) if isinstance(value,float) else int(r[field])==value),'Group measure mismatch')
                add_metrics(groups[y,dim],m)
                if dim=='product':
                    product_keys.add((y,code))
                    if m[5]>0:
                        top=top_product_candidates[y]; top.append(dict(code=code,description=r['description'],**measure(m)))
                        top.sort(key=lambda r:(-r['unusable_q_value_native'],r['code'])); del top[TOP:]
                else:
                    active_by_year[y].add(code); ident=r['scenario_wdi_id']; scope=r['integration_scope']
                    require(scope==annual[y]['integration_scope'],'Geographic scope mismatch')
                    if ident:
                        require(y in integration_years and (y,ident) in matrix and ident==r['source_iso3'].strip(),'Unsupported WDI mapping identifier')
                        require(r['mapping_status'] in (('exact_match','reviewed_2024_match') if y=='2024' else ('historical_identifier_candidate',)),'Unsupported mapping status')
                        if y!='2024': require(code not in HISTORICAL_CODES and code not in REVIEWED_2024_CODES and not r['reference_label_year'] and r['prior_2024_mapping_status']=='exact_match','Historical exception transferred')
                        else: require(r['mapping_status']==r['prior_2024_mapping_status'],'2024 mapping status changed')
                        direct=any(matrix[y,ident][c]!='absent' for c in indicators)
                        require(r['same_year_direct_wdi']==str(direct),'Direct WDI presence mismatch')
                    else: require(not r['same_year_direct_wdi'],'Unmapped entity claims direct WDI record')
                    require((y,code) not in geo_ids or geo_ids[y,code]==ident,'Inconsistent exporter/importer mapping'); geo_ids[y,code]=ident
                    mask=masks[y,ident] if ident else 0
                    g=geo_masks[y,dim,mask]; g[0]+=m[0]; g[1]+=m[6]; g[2]+=m[3]
        for y,a in annual.items():
            for dim in dimensions:
                m=groups[y,dim]; expected=[a['width_valid_rows'],a['q_blank_rows'],a['q_other_unusable_rows'],a['positive_value_native'],a['blank_q_value_native'],a['unusable_q_value_native'],a['positive_value_rows']]
                require(all(close(x,v) if isinstance(v,float) else x==v for x,v in zip(m,expected)),f'Output aggregation mismatch: {y}/{dim}')
                field={'exporter':'distinct_exporters','importer':'distinct_importers','product':'distinct_products'}[dim]
                require(counts[y,dim]==a[field],f'Distinct code count mismatch: {y}/{dim}')
    histories=[dict(dimension=d,code=c,first_observed=min(ys),last_observed=max(ys),observed_year_count=len(ys),observed_years='|'.join(map(str,sorted(ys))),present_all_selected_years=len(ys)==len(selected)) for (d,c),ys in sorted(observed.items())]
    same_csv(folder/'code_history.csv',histories)
    require(s['persistent_codes']=={d:sum(r['dimension']==d and r['present_all_selected_years'] for r in histories) for d in ('exporter','importer','product')},'Persistent population mismatch')
    sets=defaultdict(set)
    for (d,c),ys in observed.items():
        for y in ys: sets[y,d].add(c)
    transitions=[]
    for a,b in zip(selected,selected[1:]):
        for d in ('exporter','importer','product'):
            p,q=sets[a,d],sets[b,d]
            transitions.append(dict(from_year=a,to_year=b,adjacent_calendar_years=b==a+1,dimension=d,shared=len(p&q),entered=len(q-p),exited=len(p-q)))
    same_csv(folder/'annual_transitions.csv',transitions)
    for y,a in annual.items():
        require(len(active_by_year[y])==a['distinct_entities'],'Active entity count mismatch')
        ids=[geo_ids[y,c] for c in active_by_year[y] if geo_ids[y,c]]
        require(len(ids)==len(set(ids)) and (len(ids)==a['mapped_active_entities'] if y in integration_years else not ids and a['mapped_active_entities'] is None),'Active mapping count mismatch')
    require(s['top_quantity_exposure_products']==[dict(year=y,products=top_product_candidates[str(y)]) for y in selected],'Top quantity exposure mismatch')
    # Verify endpoint-pattern margins against geographic groups and WDI state matrix.
    pattern_rows=defaultdict(list); pattern_margins=defaultdict(lambda:[0,0,0.0]); seen=set(); max_mask=1<<(len(indicators)+1)
    for r in read_table(folder/'endpoint_patterns.csv'):
        y=r['year']; x,z=int(r['exporter_mask']),int(r['importer_mask']); key=(y,x,z)
        require(y in integration_years and r['scope']==annual[y]['integration_scope'] and key not in seen and all(0<=m<max_mask and (m==0 or m&1) for m in (x,z)),'Endpoint pattern identity/mask mismatch'); seen.add(key)
        n,p,v=int(r['rows']),int(r['positive_value_rows']),float(r['positive_value_native'])
        require(n>0 and 0<=p<=n and math.isfinite(v) and v>=0,'Invalid endpoint pattern totals')
        pattern_rows[y].append((x,z,n,p,v))
        for dim,mask in [('exporter',x),('importer',z)]:
            g=pattern_margins[y,dim,mask]; g[0]+=n; g[1]+=p; g[2]+=v
    expected_margins={k:v for k,v in geo_masks.items() if k[0] in integration_years}
    require(set(pattern_margins)==set(expected_margins),'Endpoint pattern marginal population mismatch')
    for k,m in pattern_margins.items():
        expected=expected_margins[k]; require(m[:2]==expected[:2] and close(m[2],expected[2]),f'Endpoint pattern margin mismatch: {k}')
    # Independently reconstruct every directional AND joint ratio from the pattern matrix.
    seen=set(); headlines=[]
    for r in read_table(folder/'integration_coverage.csv'):
        y=r['year']; a=annual[y]; b=r['bundle']; key=(y,b)
        require(key not in seen and y in integration_years and b in definitions and r['scope']==a['integration_scope'] and r['indicators']=='|'.join(definitions[b]),'Integration scope/key mismatch'); seen.add(key)
        denom=float(r['positive_value_native']); n_all=int(r['width_valid_rows']); p_all=int(r['positive_value_rows'])
        require(close(denom,a['positive_value_native']) and n_all==a['width_valid_rows'] and p_all==a['positive_value_rows'],'Integration denominator mismatch')
        need=required_mask(definitions[b],indicators); totals={d:[0,0,0.0] for d in ('exporter','importer','both')}
        for x,z,n,p,v in pattern_rows[y]:
            ex=x&need==need; im=z&need==need
            for role,ok in [('exporter',ex),('importer',im),('both',ex and im)]:
                if ok:
                    g=totals[role]; g[0]+=n; g[1]+=p; g[2]+=v
        usable={c for c in active_by_year[y] if (ident:=geo_ids[y,c]) and masks[y,ident]&need==need}
        ids={geo_ids[y,c] for c in active_by_year[y] if geo_ids[y,c]}
        require(int(r['wdi_economies'])==len(economies) and int(r['mapped_entities'])==len(ids) and int(r['mapped_entities_with_direct_record'])==sum(any(matrix[y,e][c]!='absent' for c in indicators) for e in ids),'WDI mapped population mismatch')
        require((int(r['wdi_economies_joint_finite'])==sum(masks[y,e]&need==need for e in economies)) if definitions[b] else not r['wdi_economies_joint_finite'],'WDI joint economy count mismatch')
        require(int(r['eligible_active_entities'])==len(usable) and int(r['eligible_exporters'])==len(usable&sets[int(y),'exporter']) and int(r['eligible_importers'])==len(usable&sets[int(y),'importer']),'Eligible entity count mismatch')
        for role,(n,p,v) in totals.items():
            require(int(r[role+'_rows'])==n and int(r[role+'_positive_value_rows'])==p and close(float(r[role+'_value_native']),v),'Joint/directional pattern recomputation mismatch')
            require((not r[role+'_value_share'] if not denom else close_share(float(r[role+'_value_share']),v/denom)) and close_share(float(r[role+'_row_share']),n/n_all),'Integration ratio mismatch')
        if b in ('mapping_only',BASELINE,'all_except_external_debt','all_indicators'):
            headlines.append(dict(year=int(y),scope=r['scope'],bundle=b,eligible_active_entities=int(r['eligible_active_entities']),**{role+'_value_share':float(r[role+'_value_share']) if r[role+'_value_share'] else None for role in ('exporter','importer','both')}))
    require(seen=={(y,b) for y in integration_years for b in definitions},'Missing integration rows')
    require(headlines==s['integration_headlines'],'Integration headline mismatch')
    # Strategic report is intentionally a ranked subset, not a full joint cube.
    seen=set()
    for r in read_table(folder/'strategic_flow_coverage.csv'):
        y,k,dim,i,j=r['year'],r['product'],r['dimension'],r['exporter'],r['importer']; key=(y,k,dim,i,j)
        require(y in annual and key not in seen and dim in ('bilateral','exporter','importer') and (k=='ALL' and dim=='bilateral' or k in s['strategic_review_products'] and (y,k) in product_keys),'Strategic scope mismatch'); seen.add(key)
        require((dim!='importer' or not i) and (dim!='exporter' or not j),'Strategic role mismatch')
        ranks=[int(r[c]) for c in ('rank_value','rank_unusable_q_value','rank_baseline_uncovered') if r[c]]
        require(ranks and all(1<=n<=min(TOP,int(r['ranking_population_groups'])) for n in ranks),'Invalid strategic rank')
        total=float(r['positive_value_native']); covered=r['baseline_both_value_native']
        require((covered!='')==(y in integration_years and BASELINE in definitions),'Strategic baseline scope mismatch')
        if covered!='':
            v=float(covered); require(0<=v<=total+max(total*1e-9,1e-6) and (not r['baseline_both_value_share'] if not total else close_share(float(r['baseline_both_value_share']),v/total)),'Strategic baseline ratio mismatch')
    return s
