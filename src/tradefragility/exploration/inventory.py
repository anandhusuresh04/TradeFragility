"""Phase 02A: full structural scan, bounded memory, no network or raw writes."""
import csv
import json
import math
import logging
import re
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from tradefragility.acquisition.manifest import verify_folder, write_json, now, file_records

log = logging.getLogger(__name__)


def select_snapshot(root, source, name=None):
    base = root / 'data/raw' / source
    if name is not None and (Path(name).name != name or name.startswith('.')):
        raise ValueError('Snapshot must be a published directory basename')
    choices = sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith('.'))
    if name is not None:
        choices = [p for p in choices if p.name == name]
    if len(choices) != 1:
        raise ValueError(f'{source}: select exactly one snapshot explicitly; found {choices}')
    p = choices[0]
    m = verify_folder(p)
    if m['source'] != source or m['snapshot'] != p.relative_to(root).as_posix():
        raise ValueError(f'Snapshot identity mismatch: {p}')
    return p, m


def lexical_type(value):
    if not value.strip():
        return 'blank'
    if re.fullmatch(r'[+-]?\d+', value):
        return 'integer_text'
    try:
        return 'numeric_text' if math.isfinite(float(value)) else 'nonfinite_text'
    except ValueError:
        return 'text'


def scan_csv(path, required, visit=None, sample_size=5):
    """Scan every CSV record; retain only counters and first few records."""
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, strict=True)
        header = next(reader)
        if len(set(header)) != len(header) or not set(required) <= set(header):
            raise ValueError(f'Unexpected header in {path.name}: {header}')
        types = {c: Counter() for c in header}
        samples = []
        rows = malformed = 0
        for values in reader:
            rows += 1
            if rows % 1_000_000 == 0:
                log.info("%s: %s records scanned", path.name, f"{rows:,}")
            if len(values) != len(header):
                malformed += 1
                continue
            row = dict(zip(header, values))
            if len(samples) < sample_size:
                samples.append(row)
            for c, v in row.items():
                types[c][lexical_type(v)] += 1
            if visit:
                visit(row)
    return {'file': path.name, 'rows': rows, 'columns': header, 'malformed_rows': malformed,
            'column_types': {c: dict(v) for c, v in types.items()}, 'samples': samples}


def inspect_baci(folder, manifest):
    cfg = manifest['configuration']
    members = cfg['members']
    country_file = next(n for n in members if n.startswith('country_codes_'))
    product_file = next(n for n in members if n.startswith('product_codes_'))
    trade_files = [n for n in members if n.startswith('BACI_') and n.endswith('.csv')]
    if not trade_files:
        raise ValueError('No extracted trade files configured')
    countries, products = {}, {}
    duplicate = Counter()
    def add(row, key, target, label):
        if row[key] in target:
            duplicate[label] += 1
        target[row[key]] = row
    c = scan_csv(folder / country_file, members[country_file], lambda r: add(r,'country_code',countries,'country'))
    p = scan_csv(folder / product_file, members[product_file], lambda r: add(r,'code',products,'product'))
    # Preserve original code strings; no numeric conversion or silent zero padding.
    trades = []
    for name in trade_files:
        log.info("Scanning %s", name)
        issues, years, exporters, importers, codes = Counter(), Counter(), set(), set(), set()
        bounds = {'v': [None,None], 'q': [None,None]}
        def visit(r):
            years[r['t']] += 1
            exporters.add(r['i']); importers.add(r['j']); codes.add(r['k'])
            for field, lookup in [('i',countries),('j',countries),('k',products)]:
                if r[field] not in lookup: issues[f'{field}_unmatched_exact'] += 1
            if not re.fullmatch(r'\d{6}',r['k']): issues['product_not_six_digits'] += 1
            if r['i'] == r['j']: issues['same_exporter_importer'] += 1
            expected = re.search(r'_Y(\d{4})_',name)
            if expected and r['t'] != expected[1]: issues['year_filename_mismatch'] += 1
            for field in ('v','q'):
                if not r[field].strip():
                    issues[f'{field}_blank'] += 1; continue
                try: v = float(r[field])
                except ValueError:
                    issues[f'{field}_nonnumeric'] += 1; continue
                if not math.isfinite(v):
                    issues[f'{field}_nonfinite'] += 1; continue
                if v < 0: issues[f'{field}_negative'] += 1
                if v == 0: issues[f'{field}_zero'] += 1
                lo,hi = bounds[field]; bounds[field] = [v if lo is None else min(lo,v),v if hi is None else max(hi,v)]
        result = scan_csv(folder / name, members[name], visit)
        result.update(issues=dict(issues), year_counts=dict(years), distinct_exporters=len(exporters),
                      distinct_importers=len(importers), distinct_products=len(codes), numeric_min_max=bounds)
        trades.append(result)
    with zipfile.ZipFile(folder / cfg['filename']) as z:
        archive = [{'name':i.filename,'bytes':i.file_size,'compressed_bytes':i.compress_size,'crc32':f'{i.CRC:08x}'} for i in z.infolist() if not i.is_dir()]
    annual = sorted({int(m[1]) for i in archive if (m:=re.search(r'BACI_.*_Y(\d{4})_',i['name']))})
    return {'archive_members':archive,'archive_years':annual,'reference_tables':[c,p],
            'reference_duplicate_keys':dict(duplicate),'trade_tables':trades}, countries


def read_wdi_group(folder, prefix):
    paths = sorted(folder.glob(prefix+'_page*.json'))
    if not paths: raise ValueError(f'Missing WDI group: {prefix}')
    rows, expected = [], None
    for index,path in enumerate(paths,1):
        meta, data = json.loads(path.read_text(encoding='utf-8'))
        signature = (int(meta['pages']),int(meta['total']))
        if int(meta['page']) != index or (expected is not None and expected != signature):
            raise ValueError(f'Inconsistent WDI pages: {prefix}')
        expected = signature
        if not isinstance(data,list) or any(not isinstance(r,dict) for r in data):
            raise ValueError(f'Invalid WDI rows: {prefix}')
        rows.extend(data)
    if expected != (len(paths),len(rows)):
        raise ValueError(f'WDI page/row count mismatch: {prefix}')
    return rows, len(paths)


def json_shape(rows):
    fields = defaultdict(Counter)
    for r in rows:
        for k,v in r.items(): fields[k][type(v).__name__] += 1
    return {k:{**dict(v),'absent':len(rows)-sum(v.values())} for k,v in sorted(fields.items())}


def inspect_wdi(folder, manifest):
    countries, pages = read_wdi_group(folder,'countries')
    by_id = {r['id']:r for r in countries}
    if len(by_id) != len(countries): raise ValueError('Duplicate WDI country metadata IDs')
    aggregate = {r['id'] for r in countries if r.get('region',{}).get('value') == 'Aggregates' or r.get('region',{}).get('id') == 'NA'}
    summaries = []
    for code in manifest['configuration']['indicators']:
        log.info('Inspecting WDI %s', code)
        metadata, mp = read_wdi_group(folder,code+'_metadata')
        rows, dp = read_wdi_group(folder,code)
        if len(metadata)!=1 or metadata[0].get('id') != code: raise ValueError(f'Wrong metadata: {code}')
        issues, coverage, seen = Counter(), defaultdict(Counter), set()
        for r in rows:
            iso = r.get('countryiso3code'); year = str(r.get('date')); value = r.get('value')
            key = (r['country']['id'],year)
            if key in seen: issues['duplicate_country_year'] += 1
            seen.add(key)
            if r['indicator']['id'] != code: issues['wrong_indicator'] += 1
            start,end = manifest['configuration']['years']
            if not year.isdigit() or not start <= int(year) <= end: issues['outside_requested_years'] += 1
            if not isinstance(iso,str) or not iso.strip():
                issues['missing_iso3'] += 1
                iso = None
            if 'value' not in r: issues['missing_value_field'] += 1
            category = 'aggregate' if iso in aggregate else 'nonaggregate_metadata_match' if iso in by_id else 'unmatched_metadata'
            coverage[year][category+'_rows'] += 1
            if value is None: coverage[year][category+'_null'] += 1
            elif isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value): issues['invalid_value_type_or_nonfinite'] += 1
            else: coverage[year][category+'_finite'] += 1
        summaries.append({'indicator':code,'metadata':metadata[0],'metadata_pages':mp,'data_pages':dp,
                          'rows':len(rows),'null_values':sum(r.get('value') is None for r in rows),
                          'schema':json_shape(rows),'metadata_schema':json_shape(metadata),'samples':rows[:5],
                          'coverage_by_year':dict(coverage),'issues':dict(issues)})
    return {'country_metadata':{'rows':len(countries),'pages':pages,'schema':json_shape(countries),'samples':countries[:5],
                                'aggregate_ids':sorted(aggregate)},'indicators':summaries}, by_id, aggregate


def integration_preview(baci, wdi, aggregates):
    fields = sorted({k for row in baci.values() for k in row})
    candidates = [k for k in fields if k.lower() in {'country_iso3','country_iso3_code','iso3','iso3_code','iso_alpha3','iso3code'}]
    if len(candidates)!=1:
        return {'status':'unresolved','candidate_fields':candidates,'available_fields':fields,'note':'No unambiguous ISO3 column; no guessed mapping.'}
    field = candidates[0]
    counts = Counter(r.get(field,'').strip() for r in baci.values())
    rows = []
    for code,r in sorted(baci.items()):
        iso = r.get(field,'').strip()
        status = 'blank' if not iso else 'ambiguous_baci_iso3' if counts[iso]>1 else 'aggregate' if iso in aggregates else 'exact_match' if iso in wdi else 'unmatched'
        rows.append({'baci_code':code,'baci_name':r.get('country_name'),'iso3':iso,'wdi_name':wdi.get(iso,{}).get('name'),'status':status})
    return {'status':'preliminary_exact_code_only','iso3_field':field,'counts':dict(Counter(r['status'] for r in rows)),'rows':rows}


def write_table(path, rows, columns):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore'); w.writeheader(); w.writerows(rows)


def run_inventory(root, baci_snapshot=None, wdi_snapshot=None):
    root=Path(root).resolve()
    log.info('Verifying BACI snapshot hashes')
    bp,bm=select_snapshot(root,'baci_hs92',baci_snapshot)
    log.info('Verifying World Bank snapshot hashes')
    wp,wm=select_snapshot(root,'world_bank',wdi_snapshot)
    b,bc=inspect_baci(bp,bm)
    w,wc,agg=inspect_wdi(wp,wm)
    integration=integration_preview(bc,wc,agg)
    blockers=[]
    for t in b['reference_tables']+b['trade_tables']:
        if not t['rows'] or t['malformed_rows']: blockers.append(f"Empty or malformed CSV: {t['file']}")
    if b['reference_duplicate_keys']: blockers.append('Duplicate reference keys')
    for t in b['trade_tables']:
        if t['issues'].get('year_filename_mismatch'): blockers.append('Trade year disagrees with filename')
    for i in w['indicators']:
        if set(i['issues']) - {'missing_iso3'}: blockers.append(f"WDI structural issues: {i['indicator']}")
    warnings=[]
    for t in b['trade_tables']:
        if t['issues']: warnings.append(f"{t['file']}: review observed issue counts; not all are invalid values")
    if integration['status']=='unresolved' or set(integration.get('counts',{})) - {'exact_match'}:
        warnings.append('Country mapping is incomplete or unresolved; do not use it as a validated crosswalk.')
    if any(i['null_values'] for i in w['indicators']): warnings.append('WDI null values observed; missingness analysis deferred to 02B.')
    if any(i['issues'].get('missing_iso3') for i in w['indicators']): warnings.append('WDI rows with missing ISO3 observed; inspect entity identifiers in 02B.')
    report={'phase':'02A','created_at':now(),'status':'REVIEW_REQUIRED' if blockers else 'READY_FOR_02B_STRUCTURAL_ONLY',
            'blockers':blockers,'warnings':warnings,'sources':{'baci':bm,'world_bank':wm},'baci':b,'world_bank':w,'integration':integration,
            'limitations':['Historical ZIP members inventoried from central directory only; historical CSV contents not scanned.',
            'CSV types are lexical observations; sample records are first rows, not representative.',
            'No full trade-key duplicate test, scientific quality assessment, unit verification or validated country crosswalk in 02A.',
            'Unmatched codes, missing quantities and nonpositive values require Phase 02B interpretation.']}
    base=root/'artifacts/exploration'; base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.inventory-',dir=base) as temp:
        stage=Path(temp)
        write_json(stage/'inventory.json',report)
        write_table(stage/'source_files.csv',[{'source':m['source'],**f} for m in (bm,wm) for f in m['files']],['source','path','bytes','sha256'])
        write_table(stage/'archive_members.csv',b['archive_members'],['name','bytes','compressed_bytes','crc32'])
        tables=b['reference_tables']+b['trade_tables']
        write_table(stage/'csv_columns.csv',[{'file':t['file'],'rows':t['rows'],'column':c,**v} for t in tables for c,v in t['column_types'].items()],['file','rows','column','blank','integer_text','numeric_text','nonfinite_text','text'])
        write_table(stage/'wdi_indicators.csv',[{'indicator':i['indicator'],'name':i['metadata'].get('name'),'unit':i['metadata'].get('unit'),'rows':i['rows'],'null_values':i['null_values'],'source_note':i['metadata'].get('sourceNote')} for i in w['indicators']],['indicator','name','unit','rows','null_values','source_note'])
        coverage=[{'indicator':i['indicator'],'year':y,'category_metric':k,'count':v} for i in w['indicators'] for y,c in sorted(i['coverage_by_year'].items()) for k,v in sorted(c.items())]
        write_table(stage/'wdi_coverage.csv',coverage,['indicator','year','category_metric','count'])
        write_table(stage/'wdi_country_metadata.csv',[{'id':code,'name':row.get('name'),'iso2Code':row.get('iso2Code'),'region':row.get('region',{}).get('value'),'incomeLevel':row.get('incomeLevel',{}).get('value'),'aggregate_flag':code in agg} for code,row in sorted(wc.items())],['id','name','iso2Code','region','incomeLevel','aggregate_flag'])
        write_table(stage/'country_match_preview.csv',integration.get('rows',[]),['baci_code','baci_name','iso3','wdi_name','status'])
        summary={'status':report['status'],'blockers':blockers,'warnings':warnings,'archive_years':b['archive_years'],
                 'trade_tables':[{k:v for k,v in t.items() if k not in {'samples','column_types'}} for t in b['trade_tables']],
                 'reference_tables':[{k:t[k] for k in ('file','rows','columns','malformed_rows')} for t in b['reference_tables']],
                 'reference_duplicate_keys':b['reference_duplicate_keys'],
                 'wdi_country_metadata_rows':w['country_metadata']['rows'],'wdi_aggregate_metadata_ids':len(agg),
                 'wdi_indicators':[{'indicator':i['indicator'],'rows':i['rows'],'null_values':i['null_values'],'issues':i['issues']} for i in w['indicators']],
                 'integration':{k:v for k,v in integration.items() if k!='rows'},'limitations':report['limitations']}
        write_json(stage/'summary.json',summary)
        write_json(stage/'manifest.json',{'status':'success','files':file_records(stage)})
        # Publish only a complete output set; never overwrite previous runs.
        import uuid
        final=base/('02a-'+uuid.uuid4().hex[:12]); stage.rename(final)
    return final,report
