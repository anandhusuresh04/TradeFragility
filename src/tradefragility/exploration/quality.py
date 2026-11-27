"""Phase 02B: read-only audit of extracted annual trade files and WDI snapshots."""
import csv
import json
import logging
import math
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from .inventory import select_snapshot, read_wdi_group, integration_preview, write_table
from tradefragility.acquisition.manifest import verify_folder, file_records, write_json, now

log = logging.getLogger(__name__)


def reference(path, key):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, strict=True)
        if key not in (reader.fieldnames or []) or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f'Invalid reference header: {path}')
        rows = {}
        for r in reader:
            if None in r or None in r.values() or not r[key] or r[key] in rows:
                raise ValueError(f'Invalid or duplicate reference key: {path}: {r}')
            rows[r[key]] = r
        return rows


# Reviewed against the actual 202601 audit evidence. No historical extrapolation.
CONTEMPORARY_2024 = {'276': ('DEU','DE','Germany'), '56': ('BEL','BE','Belgium'),
                     '729': ('SDN','SD','Sudan')}
HISTORICAL_CODES = {'280','58','736'}
NAME_REPAIRS = {'384': "Côte d'Ivoire", '531': 'Curaçao',
                '652': 'Saint Barthélemy', '792': 'Türkiye'}
AGGREGATE_CANDIDATES = {'XD': ('HIC','High income'), 'XM': ('LIC','Low income'),
                        'XN': ('LMC','Lower middle income'), 'XT': ('UMC','Upper middle income'),
                        'XY': ('INX','Not classified')}


def country_display_names(folder, manifest, filename, countries):
    """Trace observed mojibake to source bytes; only repair reviewed reversible labels."""
    raw = (folder/filename).read_bytes()
    with zipfile.ZipFile(folder/manifest['configuration']['filename']) as z:
        members = [i for i in z.infolist() if Path(i.filename).name == filename]
        if len(members)!=1 or members[0].file_size!=len(raw) or z.read(members[0])!=raw:
            raise ValueError('Country reference bytes differ from unique ZIP member')
    raw.decode('utf-8-sig', errors='strict')
    names = {}; repairs=[]; unexpected=[]
    for code,row in countries.items():
        name=row.get('country_name',''); names[code]=name
        target=NAME_REPAIRS.get(code)
        if target and name==target.encode('utf-8').decode('latin-1'):
            names[code]=target
            repairs.append({'baci_code':code,'raw_name':name,'display_name':target,
                            'method':'exact reviewed UTF-8/Latin-1 round-trip'})
        elif any(mark in name for mark in ('Ã','Â','â€','�')):
            unexpected.append({'baci_code':code,'raw_name':name})
    return names, {'archive_bytes_equal':True,'source_decoding':'strict utf-8-sig',
                   'origin':'mojibake_already_in_source_text' if repairs else 'no_reviewed_source_mojibake_found',
                   'repairs':repairs,'unresolved_suspect_labels':unexpected}


def reviewed_country_match(row, country, metadata, year, active):
    """Return status, ISO2 check, explicit reason, eligible WDI ID (or None)."""
    code=row['baci_code']; iso=row['iso3']; status=row['status']
    w=metadata.get(iso,{}); b2=country.get('country_iso2',''); w2=w.get('iso2Code','')
    check='not_available' if not b2 or not w2 else 'agree' if b2==w2 else 'conflict'
    if w and is_aggregate(w): return 'aggregate_excluded',check,'WDI aggregate',None
    if code in HISTORICAL_CODES: return 'historical_excluded',check,'historical entity; no contemporary WDI join',None
    if year!=2024: return 'review_required',check,'historical mapping outside 2024 review scope',None
    if code in CONTEMPORARY_2024:
        expected=CONTEMPORARY_2024[code]
        if (year==2024 and active and status in ('ambiguous_baci_iso3','exact_match')
                and (iso,b2,country.get('country_name'))==expected
                and (w2,w.get('name'))==expected[1:] and check=='agree'):
            return 'reviewed_2024_match',check,'explicit contemporary numeric code, year, ISO3, ISO2 and name',iso
        return 'review_required',check,'contemporary exception outside reviewed year or evidence mismatch',None
    if status!='exact_match': return status,'not_applicable','no supported direct match',None
    if code=='516':
        if (year==2024 and active and iso=='NAM' and not b2 and w2=='NA'
                and country.get('country_name')==w.get('name')=='Namibia'):
            return 'reviewed_2024_match',check,'Namibia: numeric code, ISO3 and exact name; BACI ISO2 blank',iso
        if check!='agree': return 'review_required',check,'Namibia exception not supported for this year/evidence',None
    if check=='conflict': return 'iso2_conflict',check,'contradictory ISO2 identifiers',None
    if check=='not_available': return 'review_required',check,'secondary identifier unavailable',None
    return 'exact_match',check,'direct ISO3 and agreeing ISO2; provisional 2024 mapping',iso


def measurement_review(notes):
    confirmed=(notes.get('status')=='captured_for_review' and
               'Values in thousand USD and quantities in metric tons.' in notes.get('text',''))
    return {'status':'RELEASE_UNITS_CONFIRMED' if confirmed else 'REVIEW_REQUIRED',
            'baci_value_unit':'thousand USD' if confirmed else None,
            'baci_quantity_unit':'metric tons' if confirmed else None,
            'rules': ['Retain valid value records with blank quantities; never impute zero.',
                      'Quantity analysis requires positive finite q and product-specific coverage.',
                      'Electrical energy (271600) is excluded from metric-ton analysis; retain value.',
                      'Keep legacy non-HS6 reference codes distinct; no fabricated replacement.',
                      'Retain unmatched BACI entities in BACI-only analysis; exclude unsupported WDI joins.',
                      'Exclude WDI aggregates and candidate entities from individual-economy joins.',
                      'BACI merchandise trade differs from WDI goods-and-services trade.',
                      'WDI missing values remain missing; external debt is not a mandatory global baseline.',
                      'No historical comparability, joint coverage or scientific release established.']}


def number(s):
    if not s.strip(): return 'blank', None
    try: v = float(s)
    except (ValueError, OverflowError): return 'nonnumeric', None
    if not math.isfinite(v): return 'nonfinite', None
    if v < 0: return 'negative', v
    if v == 0: return 'zero', v
    return 'positive', v


def metrics():
    # rows, blank q, invalid/nonpositive q, positive-v sum, positive-v on blank q,
    # positive-v on any unusable q, positive-v row count
    return [0,0,0,0.0,0.0,0.0,0]


def update(m, qstatus, v):
    m[0] += 1
    m[1] += qstatus == 'blank'
    m[2] += qstatus not in ('positive','blank')
    if v is not None:
        m[3] += v; m[6] += 1
        if qstatus == 'blank': m[4] += v
        if qstatus != 'positive': m[5] += v


def ratio(n,d): return n/d if d else None


def measure(m):
    return dict(rows=m[0], q_blank_rows=m[1], q_other_unusable_rows=m[2],
                positive_value_rows=m[6], positive_value_native=m[3],
                blank_q_value_native=m[4], unusable_q_value_native=m[5],
                blank_q_row_share=ratio(m[1],m[0]), blank_q_value_share=ratio(m[4],m[3]),
                unusable_q_value_share=ratio(m[5],m[3]))


def trade_audit(path, countries, products, dbpath):
    """Exact composite-key counts via disposable SQLite; no in-memory key set."""
    issues, total = Counter(), metrics()
    dimensions = {k: defaultdict(metrics) for k in ('exporter','importer','product','hs2')}
    rows = valid_width = 0
    expected = re.search(r'_Y(\d{4})_', path.name)
    if not expected: raise ValueError(f'Year not encoded in {path.name}')
    year = expected[1]
    # 32 MiB SQLite page cache; database is disposable, never a source of record.
    with closing(sqlite3.connect(dbpath)) as db:
        db.execute('PRAGMA cache_size=-32768')
        db.execute('PRAGMA temp_store=FILE')
        db.execute('PRAGMA journal_mode=OFF')
        db.execute('PRAGMA synchronous=OFF')
        db.execute('CREATE TABLE keys(t TEXT,i TEXT,j TEXT,k TEXT,v TEXT,q TEXT,n INTEGER NOT NULL, different INTEGER NOT NULL, PRIMARY KEY(t,i,j,k)) WITHOUT ROWID')
        sql = '''INSERT INTO keys VALUES(?,?,?,?,?,?,1,0) ON CONFLICT(t,i,j,k) DO UPDATE SET
                 n=n+1,different=different+(keys.v<>excluded.v OR keys.q<>excluded.q)'''
        batch = []
        with path.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f,strict=True); header=next(reader)
            if len(set(header))!=len(header) or not set('tijkvq')<=set(header): raise ValueError(f'Bad trade header: {header}')
            indices=[header.index(k) for k in 'tijkvq']
            for row in reader:
                rows+=1
                if rows%1_000_000==0: log.info('%s: %s rows audited',path.name,f'{rows:,}')
                if len(row)!=len(header): issues['malformed_rows']+=1; continue
                valid_width+=1
                t,i,j,k,v,q=(row[x] for x in indices)
                # Exact raw key uniqueness for all width-valid rows; invalid identifiers separately counted.
                batch.append((t,i,j,k,v,q))
                if len(batch)>=20000: db.executemany(sql,batch); db.commit(); batch.clear()
                if t!=year: issues['year_mismatch']+=1
                if i not in countries: issues['unknown_exporter']+=1
                if j not in countries: issues['unknown_importer']+=1
                if k not in products: issues['unknown_product']+=1
                if not re.fullmatch(r'[0-9]{6}',k): issues['invalid_hs6']+=1
                if i==j: issues['self_trade']+=1
                if any(not x for x in (t,i,j,k)): issues['blank_key_component']+=1
                vs,vn=number(v); qs,qn=number(q)
                if vs!='positive': issues['v_'+vs]+=1
                if qs!='positive': issues['q_'+qs]+=1
                positive_v=vn if vs=='positive' else None
                update(total,qs,positive_v)
                for dim,key in [('exporter',i),('importer',j),('product',k),('hs2',k[:2])]: update(dimensions[dim][key],qs,positive_v)
        if batch: db.executemany(sql,batch); db.commit()
        distinct,groups,excess,conflicting,different=db.execute('SELECT COUNT(*), COALESCE(SUM(n>1),0),COALESCE(SUM(n-1),0),COALESCE(SUM(different>0),0),COALESCE(SUM(different),0) FROM keys').fetchone()
        examples=[dict(zip(('t','i','j','k','rows','different_payload_rows'),r)) for r in db.execute('SELECT t,i,j,k,n,different FROM keys WHERE n>1 ORDER BY t,i,j,k LIMIT 20')]
    if distinct+excess!=valid_width or total[0]!=valid_width: raise RuntimeError('Trade row reconciliation failed')
    for dim,dimension_groups in dimensions.items():
        for index in (0,1,2,6):
            if sum(m[index] for m in dimension_groups.values())!=total[index]: raise RuntimeError(f'{dim} count reconciliation failed')
        for index in (3,4,5):
            if not math.isclose(sum(m[index] for m in dimension_groups.values()),total[index],rel_tol=1e-9,abs_tol=1e-6): raise RuntimeError(f'{dim} value reconciliation failed')
    return {'file':path.name,'year':int(year),'rows':rows,'width_valid_rows':valid_width,'issues':dict(issues),
            'keys':{'distinct':distinct,'duplicate_groups':groups,'excess_rows':excess,'groups_with_different_raw_payload':conflicting,'rows_different_from_first_raw_payload':different,'examples':examples},
            'quantity':measure(total)}, dimensions


def is_aggregate(r):
    return r.get('region',{}).get('value')=='Aggregates' or r.get('region',{}).get('id')=='NA'


def reconcile_entity(r, metadata, by_iso2):
    iso=r.get('countryiso3code'); c=r.get('country') or {}; nested=c.get('id'); name=c.get('value')
    iso=iso if isinstance(iso,str) else ''
    candidates=by_iso2.get(nested,[]) if nested else []
    if iso and iso in metadata:
        m=metadata[iso]
        if m.get('iso2Code') and nested!=m['iso2Code']:
            return 'conflict',iso,'nested_id_conflict'
        return ('aggregate' if is_aggregate(m) else 'economy'),iso,'direct_id'
    if iso: return 'unresolved',None,'unknown_nonblank_iso3'
    if len(candidates)==1:
        candidate=candidates[0]; m=metadata[candidate]
        if isinstance(name,str) and name.strip().casefold()==str(m.get('name','')).strip().casefold():
            return ('candidate_aggregate' if is_aggregate(m) else 'candidate_economy'),candidate,'missing_iso3_unique_iso2_name'
        return 'unresolved',candidate,'missing_iso3_name_mismatch'
    return 'unresolved',None,'missing_iso3_no_unique_iso2'


def wdi_audit(folder, manifest):
    data,_=read_wdi_group(folder,'countries'); metadata={r['id']:r for r in data}
    if len(metadata)!=len(data): raise ValueError('Duplicate WDI metadata ID')
    by_iso2=defaultdict(list)
    for code,r in metadata.items():
        if r.get('iso2Code'): by_iso2[r['iso2Code']].append(code)
    start,end=manifest['configuration']['years']; years=range(start,end+1); year_set={str(a) for a in years}
    coverage=[]; reconciliations=[]; entity_counts=defaultdict(Counter); exceptions=defaultdict(Counter); exception_years=defaultdict(Counter); indicator_meta=[]
    finite_by_indicator_year=defaultdict(set); direct_by_year=defaultdict(set); problems=Counter(); economy_coverage=[]
    for code in manifest['configuration']['indicators']:
        log.info('Auditing WDI %s',code)
        meta,_=read_wdi_group(folder,code+'_metadata'); rows,_=read_wdi_group(folder,code)
        if len(meta)!=1 or meta[0].get('id')!=code: raise ValueError(f'Invalid metadata: {code}')
        stats=defaultdict(Counter); economy_states=defaultdict(Counter); confirmed=defaultdict(set); candidates=defaultdict(set); seen=set(); seen_resolved=set(); unit=Counter(); status=Counter(); indicator_names=Counter(); missing_iso_by_year=Counter()
        for r in rows:
            y=str(r.get('date')); c=r.get('country') or {}; rawiso=r.get('countryiso3code'); nested=c.get('id'); name=c.get('value')
            if r.get('indicator',{}).get('id')!=code: problems['wrong_indicator']+=1
            indicator_names[str(r.get('indicator',{}).get('value',''))]+=1
            if not isinstance(rawiso,str) or not rawiso.strip(): missing_iso_by_year[y]+=1
            if y not in year_set: problems['outside_year']+=1
            key=(nested,y)
            if key in seen: problems['duplicate_nested_id_year']+=1
            seen.add(key)
            category,match,reason=reconcile_entity(r,metadata,by_iso2)
            value=r.get('value'); state='missing_field' if 'value' not in r else 'null' if value is None else 'finite' if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) else 'invalid'
            if state in ('missing_field','invalid'): problems['invalid_or_absent_value']+=1
            if category=='conflict': problems['identifier_conflict']+=1
            if category in ('aggregate','economy'):
                if (match,y) in seen_resolved: problems['duplicate_resolved_id_year']+=1
                seen_resolved.add((match,y)); confirmed[y].add(match)
                entity_counts[match]['direct_records']+=1
                if category=='economy':
                    direct_by_year[y].add(match)
                    economy_states[match][state]+=1
                    if state=='finite': finite_by_indicator_year[(code,y)].add(match)
            elif category.startswith('candidate_'):
                candidates[y].add(match); entity_counts[match]['candidate_records']+=1
            stats[(y,category)]['rows']+=1; stats[(y,category)][state]+=1
            if state=='finite' and value<0: stats[(y,category)]['negative_values']+=1
            if reason!='direct_id' or not rawiso or (match in metadata and str(name or '').strip().casefold()!=str(metadata[match].get('name','')).strip().casefold()):
                if reason=='direct_id': reason='direct_id_name_difference'
                exception_key=(str(nested or ''),str(name or ''),str(rawiso or ''),match or '',category,reason)
                exceptions[exception_key][code]+=1; exception_years[exception_key][y]+=1
            unit[str(r.get('unit',''))]+=1; status[str(r.get('obs_status',''))]+=1
        for (y,category),c in sorted(stats.items()):
            coverage.append(dict(indicator=code,year=y,category=category,rows=c['rows'],finite=c['finite'],null=c['null'],invalid=c['invalid']+c['missing_field'],negative_values=c['negative_values']))
        for y in map(str,years):
            direct=confirmed[y]; candidate=candidates[y]-direct; absent=set(metadata)-direct-candidate
            for m in absent: entity_counts[m]['not_represented_after_candidates']+=1
            reconciliations.append(dict(indicator=code,year=y,returned_rows=sum(c['rows'] for (yy,_),c in stats.items() if yy==y),metadata_entities=len(metadata),direct_metadata_ids=len(direct),candidate_only_metadata_ids=len(candidate),metadata_absent_after_candidates=len(absent),direct_economies=sum(not is_aggregate(metadata[m]) for m in direct),direct_aggregates=sum(is_aggregate(metadata[m]) for m in direct),missing_iso3_rows=missing_iso_by_year[y],candidate_rows=sum(c['rows'] for (yy,cat),c in stats.items() if yy==y and cat.startswith('candidate_')),unresolved_or_conflict_rows=sum(c['rows'] for (yy,cat),c in stats.items() if yy==y and cat in ('unresolved','conflict'))))
        for m in sorted(metadata):
            if is_aggregate(metadata[m]): continue
            c=economy_states[m]; n=sum(c.values())
            economy_coverage.append(dict(indicator=code,metadata_id=m,expected_years=len(years),direct_rows=n,finite_rows=c['finite'],null_rows=c['null'],invalid_rows=c['invalid']+c['missing_field'],missing_direct_years=len(years)-sum(m in confirmed[str(y)] for y in years)))
        indicator_meta.append(dict(indicator=code,name=meta[0].get('name'),metadata_unit=meta[0].get('unit'),source_note=meta[0].get('sourceNote'),row_unit_counts=dict(unit),observation_status_counts=dict(status),row_indicator_names=dict(indicator_names),unit_review='REVIEW_MULTIPLE_NONBLANK_UNITS' if len({u for u in unit if u.strip()})>1 else 'REVIEW_METADATA_AND_NAME'))
    entity_rows=[dict(metadata_id=k,name=r.get('name'),iso2=r.get('iso2Code'),category='aggregate' if is_aggregate(r) else 'economy',**{x:entity_counts[k][x] for x in ('direct_records','candidate_records','not_represented_after_candidates')}) for k,r in sorted(metadata.items())]
    exception_rows=[dict(zip(('nested_id','name','raw_iso3','candidate_metadata_id','category','reason'),k),total_records=sum(c.values()),indicator_counts=json.dumps(dict(c),sort_keys=True),year_counts=json.dumps(dict(exception_years[k]),sort_keys=True)) for k,c in sorted(exceptions.items())]
    return dict(metadata_entities=len(metadata),metadata_aggregates=sum(is_aggregate(r) for r in metadata.values()),problems=dict(problems),coverage=coverage,reconciliation=reconciliations,entities=entity_rows,identifier_exceptions=exception_rows,indicator_metadata=indicator_meta,economy_coverage=economy_coverage), metadata, finite_by_indicator_year, direct_by_year


def read_release_notes(folder, manifest):
    with zipfile.ZipFile(folder/manifest['configuration']['filename']) as z:
        names=[i for i in z.infolist() if Path(i.filename).name.lower()=='readme.txt']
        if len(names)!=1 or names[0].file_size>65536: return {'status':'review_required','note':'Unique small Readme.txt not found'}
        text=z.read(names[0]).decode('utf-8-sig',errors='replace')
        return {'status':'captured_for_review','member':names[0].filename,'text':text}


def run_quality(root, inventory_run, baci_snapshot=None, wdi_snapshot=None):
    root=Path(root).resolve(); prior=Path(inventory_run).resolve()
    verify_folder(prior); old=json.loads((prior/'inventory.json').read_text(encoding='utf-8'))
    if old.get('phase')!='02A' or old.get('blockers') or old.get('status')!='READY_FOR_02B_STRUCTURAL_ONLY': raise ValueError('Accepted Phase 02A required')
    bp,bm=select_snapshot(root,'baci_hs92',baci_snapshot); wp,wm=select_snapshot(root,'world_bank',wdi_snapshot)
    if old['sources']!={'baci':bm,'world_bank':wm}: raise ValueError('Raw snapshots differ from accepted 02A run')
    cfg=bm['configuration']; members=cfg['members']; country_file=next(n for n in members if n.startswith('country_codes_')); product_file=next(n for n in members if n.startswith('product_codes_'))
    countries=reference(bp/country_file,'country_code'); products=reference(bp/product_file,'code')
    display_names, encoding_review=country_display_names(bp,bm,country_file,countries)
    w,metadata,finite,direct=wdi_audit(wp,wm); agg={k for k,r in metadata.items() if is_aggregate(r)}
    preview=integration_preview(countries,metadata,agg)
    if preview['status']=='unresolved': raise ValueError('ISO3 field still unresolved')
    if old.get('integration')!=preview: raise ValueError('Regenerate Phase 02A with corrected ISO3 detection before auditing')
    base=root/'artifacts/exploration'; base.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(base).free<2*1024**3: raise ValueError('At least 2 GiB free disk required for temporary key index')
    with tempfile.TemporaryDirectory(prefix='.quality-',dir=base) as temp:
        stage=Path(temp); trades=[]; missing=[]; crosswalk=[]; matched_coverage=[]; blockers=[]
        for name in members:
            if not(name.startswith('BACI_') and name.endswith('.csv')): continue
            log.info('Auditing trade file %s',name)
            dbpath=stage/'keys.sqlite'; t,d=trade_audit(bp/name,countries,products,dbpath); dbpath.unlink(); trades.append(t)
            prev=next((x for x in old['baci']['trade_tables'] if x['file']==name),None)
            if not prev or prev['rows']!=t['rows'] or prev['issues'].get('q_blank',0)!=t['quantity']['q_blank_rows'] or any(prev['distinct_'+label]!=len(d[dim]) for label,dim in [('exporters','exporter'),('importers','importer'),('products','product')]): blockers.append(f'02A count mismatch: {name}')
            if t['keys']['excess_rows'] or set(t['issues'])-{'q_blank'}: blockers.append(f'Trade structural/numeric exceptions: {name}')
            for dim,groups in d.items():
                for key,m in sorted(groups.items()): missing.append(dict(year=t['year'],dimension=dim,code=key,**measure(m)))
            matched={}
            active=set(d['exporter'])|set(d['importer']); y=str(t['year'])
            for r in preview['rows']:
                code=r['baci_code']; iso=r['iso3']; status=r['status']; export=d['exporter'].get(code,metrics()); imp=d['importer'].get(code,metrics())
                b2=countries[code].get('country_iso2',''); w2=metadata.get(iso,{}).get('iso2Code','')
                final_status,iso2_check,reason,eligible=reviewed_country_match(r,countries[code],metadata,t['year'],code in active)
                if eligible is not None: matched[code]=eligible
                crosswalk.append(dict(year=y,**{**r,'baci_name':display_names[code],'status':final_status},
                    raw_baci_name=r['baci_name'],preliminary_status=status,match_reason=reason,eligible_wdi_id=eligible or '',
                    baci_iso2=b2,wdi_iso2=w2,iso2_check=iso2_check,active=code in active,export_rows=export[0],import_rows=imp[0],export_value_native=export[3],import_value_native=imp[3],wdi_direct_record_in_year=eligible is not None and eligible in direct[y]))
            if len(set(matched.values()))!=len(matched): raise ValueError('Duplicate eligible WDI mapping in trade year')

            for indicator in wm['configuration']['indicators']:
                usable={code for code,iso in matched.items() if iso in finite[(indicator,y)]}
                for role in ('exporter','importer'):
                    groups=d[role]; denom=sum(m[3] for m in groups.values()); num=sum(m[3] for k,m in groups.items() if k in usable)
                    matched_coverage.append(dict(year=y,indicator=indicator,role=role,active_entities=len(groups),entities_with_direct_finite_wdi=len(set(groups)&usable),positive_value_native=denom,covered_positive_value_native=num,covered_value_share=ratio(num,denom)))
        if not trades: raise ValueError('No extracted trade files')
        if w['problems']: blockers.append('WDI identifier or structural problems')
        # Reconcile counts against original inventory, independently of new classifications.
        for i in old['world_bank']['indicators']:
            subset=[r for r in w['coverage'] if r['indicator']==i['indicator']]
            if sum(r['rows'] for r in subset)!=i['rows'] or sum(r['null'] for r in subset)!=i['null_values']: blockers.append('WDI count mismatch: '+i['indicator'])
        notes=read_release_notes(bp,bm)
        measurement=measurement_review(notes)
        if encoding_review['unresolved_suspect_labels']: blockers.append('Unresolved country name encoding')
        if bm['configuration'].get('version')=='202601' and measurement['status']!='RELEASE_UNITS_CONFIRMED': blockers.append('BACI release units not confirmed')
        if bm['configuration'].get('version')=='202601':
            for r in crosswalk:
                if r['year']=='2024' and r['active'] and r['baci_code'] in {*CONTEMPORARY_2024,'516'} and not r['eligible_wdi_id']:
                    blockers.append('Reviewed 2024 country evidence mismatch: '+r['baci_code'])
        # Confirm the five reviewed mappings against current metadata without imputing raw IDs.
        aggregate_review=[]
        for row in w['identifier_exceptions']:
            expected=AGGREGATE_CANDIDATES.get(row['nested_id'])
            if expected and not row['raw_iso3']:
                ok=(row['candidate_metadata_id'],row['name'])==expected and row['category']=='candidate_aggregate'
                aggregate_review.append({**row,'review_status':'confirmed_aggregate_only' if ok else 'review_required'})
                if not ok: blockers.append('Reviewed WDI aggregate evidence mismatch: '+row['nested_id'])
        if bm['configuration'].get('version')=='202601' and wm['configuration'].get('years')==[2010,2024]:
            if {r['nested_id'] for r in aggregate_review if r['review_status']=='confirmed_aggregate_only'}!=set(AGGREGATE_CANDIDATES):
                blockers.append('Expected five aggregate mappings not reproduced')
        report=dict(phase='02B',revision='2024-country-review-v1',created_at=now(),status='REVIEW_REQUIRED' if blockers else 'AUDIT_COMPLETE_REVIEW_REQUIRED',blockers=blockers,scientific_readiness='NOT_ESTABLISHED',source_snapshots={'baci':bm,'world_bank':wm},prior_inventory={'path':prior.name,'manifest':verify_folder(prior)},trade=trades,
                    reference={'country_rows':len(countries),'product_rows':len(products),'non_hs6_reference_codes':[r for k,r in products.items() if not re.fullmatch(r'[0-9]{6}',k)],'blank_iso2':[r for r in countries.values() if not r.get('country_iso2')],'nonstandard_iso3':[r for r in countries.values() if not re.fullmatch(r'[A-Z]{3}',r.get('country_iso3',''))]},
                    integration={k:v for k,v in preview.items() if k!='rows'},wdi={k:v for k,v in w.items() if k not in ('coverage','reconciliation','entities','identifier_exceptions','economy_coverage')},release_notes=notes,encoding_review=encoding_review,measurement_review=measurement,aggregate_mapping_review=aggregate_review,
                    limitations=['Only extracted trade years audited; historical archive contents not fully scanned.','Duplicate keys are exact raw strings; conflicting payloads compare raw text, not numerical equality.','Exposure is positive recorded trade value, before any exclusion or deduplication; not economic loss. Floating-point aggregation is reconciled to tolerance, not exact currency accounting.','Year-specific reviewed exceptions only; other direct matches remain provisional. Aggregates, missing-ISO3 candidates and contradictory ISO2 pairs are excluded from coverage joins.','Measurement units are checked against captured release text; numeric values alone cannot establish semantics.','Economy means provider nonaggregate metadata entity, not necessarily a sovereign country. No missing-value imputation, outlier deletion, scientific release or validated crosswalk.'])
        outputs={'quantity_missingness.csv':missing,'country_match_preview.csv':crosswalk,'matched_trade_wdi_coverage.csv':matched_coverage,'wdi_coverage.csv':w['coverage'],'wdi_entity_reconciliation.csv':w['reconciliation'],'wdi_metadata_presence.csv':w['entities'],'wdi_identifier_exceptions.csv':w['identifier_exceptions'],'wdi_economy_coverage.csv':w['economy_coverage']}
        for name,rows in outputs.items():
            columns=list(rows[0]) if rows else ['nested_id','name','raw_iso3','candidate_metadata_id','category','reason','total_records','indicator_counts','year_counts']; write_table(stage/name,rows,columns)
        write_json(stage/'quality.json',report)
        summary={k:report[k] for k in ('phase','revision','status','blockers','scientific_readiness','trade','reference','integration','release_notes','limitations')}
        summary['wdi']={k:w[k] for k in ('metadata_entities','metadata_aggregates','problems','identifier_exceptions')}
        summary['encoding_review']=encoding_review
        summary['aggregate_mapping_review']=aggregate_review
        summary['reviewed_mapping_counts_by_year']={y:dict(Counter(r['status'] for r in crosswalk if r['year']==y)) for y in sorted({r['year'] for r in crosswalk})}
        summary['directional_mapping_coverage']=[]
        for t in trades:
            y=str(t['year']); denom=t['quantity']['positive_value_native']
            for role in ('export','import'):
                num=sum(r[role+'_value_native'] for r in crosswalk if r['year']==y and r['eligible_wdi_id'])
                summary['directional_mapping_coverage'].append(dict(year=y,role=role,total_value_native=denom,eligible_value_native=num,eligible_value_share=ratio(num,denom)))
        summary['active_mapping_counts'] = dict(Counter(r['status'] for r in crosswalk if r['active']))
        summary['active_nonexact_matches'] = [r for r in crosswalk if r['active'] and not r['eligible_wdi_id']]
        summary['wdi_direct_economy_coverage'] = []
        for code in wm['configuration']['indicators']:
            rows=[r for r in w['coverage'] if r['indicator']==code and r['category']=='economy']
            n=sum(r['rows'] for r in rows); f=sum(r['finite'] for r in rows); n24=sum(r['rows'] for r in rows if r['year']=='2024'); f24=sum(r['finite'] for r in rows if r['year']=='2024')
            summary['wdi_direct_economy_coverage'].append(dict(indicator=code,rows=n,finite=f,finite_share=ratio(f,n),rows_2024=n24,finite_2024=f24,finite_share_2024=ratio(f24,n24)))
        summary['measurement_review']=measurement
        summary['wdi_reconciliation_patterns']=[{'pattern':dict(zip(('returned_rows','metadata_entities','direct_metadata_ids','candidate_only_metadata_ids','metadata_absent_after_candidates','direct_economies','direct_aggregates','missing_iso3_rows','candidate_rows','unresolved_or_conflict_rows'),pattern)),'indicator_years':n} for pattern,n in Counter(tuple(r[k] for k in ('returned_rows','metadata_entities','direct_metadata_ids','candidate_only_metadata_ids','metadata_absent_after_candidates','direct_economies','direct_aggregates','missing_iso3_rows','candidate_rows','unresolved_or_conflict_rows')) for r in w['reconciliation']).items()]
        write_json(stage/'summary.json',summary); write_json(stage/'manifest.json',{'status':'success','files':file_records(stage)})
        final=base/('02b-'+uuid.uuid4().hex[:12]); stage.rename(final)
    return final,summary
