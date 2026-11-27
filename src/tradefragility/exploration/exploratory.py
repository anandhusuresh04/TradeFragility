"""Notebook 01: derived evidence only; never reads or mutates raw trade files."""
import json
import math
from pathlib import Path
from uuid import uuid4

import pandas as pd
from tradefragility.acquisition.manifest import verify_folder, file_records, write_json
from .coverage import close, close_share, require

C_RUN = '02c-b3966815882a'
D_RUN = '02d-a766aec8645c'
YEARS = list(range(1995, 2025))
PAIR_YEARS = list(range(2010, 2025))
VALUE = 'positive_value_native'
COUNTS = ['rows', 'positive_value_rows', 'q_blank_rows', 'q_other_unusable_rows']
VALUES = [VALUE, 'blank_q_value_native', 'unusable_q_value_native']
METRICS = COUNTS + VALUES


def project_root(start):
    for p in (Path(start).resolve(), *Path(start).resolve().parents):
        if (p/'pyproject.toml').is_file() and (p/'src/tradefragility').is_dir():
            return p
    raise ValueError('Start notebook inside the TradeFragility project.')


def unique(frame, keys, label):
    require(not frame[keys].isna().any().any() and not frame.duplicated(keys).any(), f'{label}: invalid/duplicate key')


def checked_sum(groups, annual, label, fields=METRICS):
    """Require exact counts; reuse Phase 02C monetary tolerances, record native residuals."""
    require(groups.index.tolist() == annual.index.tolist(), f'{label}: years differ')
    residuals = {}
    for col in fields:
        x, y = groups[col], annual[col]
        if col in COUNTS:
            require(x.eq(y).all(), f'{label}: {col} count mismatch')
        else:
            require(all(close(a,b) for a,b in zip(x,y)), f'{label}: {col} monetary mismatch')
            residuals[col] = float((x-y).abs().max())
    return residuals


def change_percent(series):
    previous = series.shift()
    return 100 * (series-previous)/previous.where(previous > 0)


def persistent_sets(frame, years, code='code'):
    sets = {int(y): set(g[code]) for y,g in frame.groupby('year')}
    require(set(sets)==set(years), 'Incomplete population history')
    return sets, set.intersection(*(sets[y] for y in years))


def population_transitions(sets, dimension):
    result=[]
    for y in sorted(sets)[1:]:
        require(y-1 in sets, 'Nonadjacent transition')
        prev, curr = sets[y-1], sets[y]
        result.append(dict(from_year=y-1,to_year=y,dimension=dimension,shared=len(prev&curr),entered=len(curr-prev),exited=len(prev-curr)))
    return pd.DataFrame(result)


def pair_transitions(pairs, annual):
    unique(pairs,['year','exporter','importer'],'Pairs')
    groups={int(y): g.set_index(['exporter','importer'])['value_native'] for y,g in pairs.groupby('year')}
    years=sorted(groups)
    records=[]
    for y in years[1:]:
        require(y-1 in groups,'Nonadjacent pair years')
        prev,curr=groups[y-1],groups[y]
        shared=prev.index.intersection(curr.index); entered=curr.index.difference(prev.index); exited=prev.index.difference(curr.index)
        sv=math.fsum((curr.loc[shared]-prev.loc[shared]).tolist()); ev=math.fsum(curr.loc[entered]); lv=math.fsum(prev.loc[exited]); net=math.fsum([sv,ev,-lv])
        expected=float(annual.loc[y,VALUE]-annual.loc[y-1,VALUE]); residual=net-expected
        require(len(shared)+len(entered)==len(curr) and len(shared)+len(exited)==len(prev),'Pair count identity failed')
        # Delta may be near zero: scale tolerance to the two annual monetary totals, not the delta.
        tol=max(1e-6,1e-9*max(abs(annual.loc[y,VALUE]),abs(annual.loc[y-1,VALUE])))
        require(abs(residual)<=tol, 'Pair monetary decomposition failed')
        records.append(dict(from_year=y-1,to_year=y,shared=len(shared),entered=len(entered),exited=len(exited),retention=len(shared)/len(prev),shared_change_native=sv,entered_value_native=ev,exited_value_native=lv,net_change_native=net,annual_change_native=expected,residual_native=residual,entered_value_share=ev/annual.loc[y,VALUE],exited_value_share=lv/annual.loc[y-1,VALUE]))
    return pd.DataFrame(records)


UAE_CODE = '784'
REFINEMENT = 'N01-R1'


def endpoint_partition(frame, code):
    """Mutually exclusive masks; the union includes a self-pair only once."""
    e = frame.exporter.eq(code)
    i = frame.importer.eq(code)
    return {'exporter_only': e & ~i, 'importer_only': i & ~e,
            'both_endpoints': e & i, 'neither': ~e & ~i}


def endpoint_review(pairs, annual, transitions, code=UAE_CODE):
    """Audit latest transition and compare the previous transition, using directed keys."""
    unique(pairs, ['year', 'exporter', 'importer'], 'Endpoint review')
    years = [2022, 2023, 2024]
    f = pairs[pairs.year.isin(years)].copy()
    require(set(f.year)==set(years), 'Endpoint review requires 2022–2024')
    masks = endpoint_partition(f, code)
    f['endpoint_group'] = 'neither'
    for k, mask in masks.items():
        f.loc[mask, 'endpoint_group'] = k
    groups = ['exporter_only','importer_only','both_endpoints','either_endpoint','neither','all_pairs']
    annual_rows, transition_rows = [], []
    for scope in groups:
        g = f if scope=='all_pairs' else f[f.endpoint_group.ne('neither')] if scope=='either_endpoint' else f[f.endpoint_group.eq(scope)]
        series = {y: g[g.year.eq(y)].set_index(['exporter','importer']) for y in years}
        for y, t in series.items():
            annual_rows.append(dict(year=y, scope=scope, pairs=len(t), rows=int(t.rows.sum()), value_native=math.fsum(t.value_native)))
        for y in years[1:]:
            prev,curr=series[y-1],series[y]
            shared=prev.index.intersection(curr.index); entered=curr.index.difference(prev.index); exited=prev.index.difference(curr.index)
            sv=math.fsum((curr.loc[shared,'value_native']-prev.loc[shared,'value_native']).tolist())
            ev=math.fsum(curr.loc[entered,'value_native']); xv=math.fsum(prev.loc[exited,'value_native'])
            pv=math.fsum(prev.value_native); cv=math.fsum(curr.value_native)
            net=math.fsum([sv,ev,-xv]); tol=max(1e-6,1e-9*max(pv,cv))
            require(abs(net-(cv-pv))<=tol and len(shared)+len(exited)==len(prev) and len(shared)+len(entered)==len(curr),'Endpoint decomposition mismatch')
            transition_rows.append(dict(from_year=y-1,to_year=y,scope=scope,previous_pairs=len(prev),current_pairs=len(curr),shared=len(shared),entered=len(entered),exited=len(exited),previous_rows=int(prev.rows.sum()),current_rows=int(curr.rows.sum()),exited_rows=int(prev.loc[exited,'rows'].sum()),previous_value_native=pv,current_value_native=cv,shared_change_native=sv,entered_value_native=ev,exited_value_native=xv,net_change_native=net,retention=len(shared)/len(prev) if len(prev) else None))
    ar=pd.DataFrame(annual_rows); tr=pd.DataFrame(transition_rows)
    for y in years[1:]:
        t=tr[tr.to_year.eq(y)].set_index('scope'); old=transitions[transitions.to_year.eq(y)].iloc[0]
        for k in ['shared','entered','exited','exited_rows','previous_rows','current_rows','previous_pairs','current_pairs','previous_value_native','current_value_native','shared_change_native','entered_value_native','exited_value_native','net_change_native']:
            total=t.loc['all_pairs',k]; parts=t.loc[['exporter_only','importer_only','both_endpoints','neither'],k].sum(); union=t.loc[['exporter_only','importer_only','both_endpoints'],k].sum()
            if k.endswith('native'):
                tol=max(1e-6,1e-9*max(annual.loc[y,VALUE],annual.loc[y-1,VALUE]))
                require(abs(total-parts)<=tol and abs(t.loc['either_endpoint',k]-union)<=tol, 'Endpoint monetary partition mismatch')
                if k in old: require(abs(total-old[k])<=tol, 'Endpoint prior transition mismatch')
            else:
                require(total==parts and t.loc['either_endpoint',k]==union, 'Endpoint count partition mismatch')
                if k in old: require(total==old[k], 'Endpoint prior count mismatch')
        require(t.loc['all_pairs','previous_rows']==annual.loc[y-1,'rows'] and t.loc['all_pairs','current_rows']==annual.loc[y,'rows'],'Endpoint annual records mismatch')
    prev=f[f.year.eq(2023)].set_index(['exporter','importer']); curr=f[f.year.eq(2024)].set_index(['exporter','importer'])
    exits=prev.loc[prev.index.difference(curr.index)].reset_index().sort_values(['value_native','exporter','importer'],ascending=[False,True,True])
    require(len(exits)==int(transitions.iloc[-1].exited) and close(math.fsum(exits.value_native),transitions.iloc[-1].exited_value_native),'Exited detail mismatch')
    return ar, tr, exits


def chapter_totals(products, annual):
    require(products.code.str.fullmatch(r'[0-9]{6}').all(),'Nonstandard HS6: explicit accounting required')
    c=products.assign(chapter=products.code.str[:2]).groupby(['year','chapter'],as_index=False)[['rows',VALUE]].sum()
    residual=checked_sum(c.groupby('year')[['rows',VALUE]].sum(),annual,'HS2',['rows',VALUE])
    c['value_share']=c[VALUE]/c.year.map(annual[VALUE])
    require(all(close_share(x,1) for x in c.groupby('year').value_share.sum()), 'Chapter shares do not sum to one')
    return c,residual


def load_structure(root):
    base=Path(root)/'artifacts/exploration'; c=base/C_RUN; d=base/D_RUN
    manifests={C_RUN:verify_folder(c),D_RUN:verify_folder(d)}
    cs=json.loads((c/'summary.json').read_text(encoding='utf-8')); ds=json.loads((d/'summary.json').read_text(encoding='utf-8'))
    require(cs['phase']=='02C' and ds['phase']=='02D' and cs['selected_years']==YEARS and ds['selected_years']==PAIR_YEARS,'Unexpected source scope')
    require(cs['status']=='COVERAGE_COMPLETE_REVIEW_REQUIRED' and ds['status']=='INTEGRATION_COMPLETE_REVIEW_REQUIRED' and not cs['structural_review_years'],'Unexpected upstream status')
    require(ds['prior_coverage']['path']==C_RUN and ds['prior_coverage']['manifest']==manifests[C_RUN] and all(ds['prior_audit'][k]==cs['prior_audit'][k] for k in ('path','manifest')) and ds['source_snapshots']==cs['source_snapshots'],'Source lineage mismatch')
    require(cs['measurement']['baci_value_unit']=='thousand USD','Unexpected native value unit')
    a=pd.read_csv(c/'annual_coverage.csv').set_index('year').sort_index(); require(a.index.tolist()==YEARS and a.index.is_unique,'Annual population mismatch')
    require(a.rows.sum()==269894500 and a.rows.eq(a.positive_value_rows).all() and a.exact_duplicate_excess.eq(0).all() and a.malformed_rows.eq(0).all() and a[VALUE].gt(0).all(),'Accepted structural benchmark mismatch')
    g=pd.read_csv(c/'geographic_coverage.csv',dtype={'code':str}); p=pd.read_csv(c/'product_coverage.csv',dtype={'code':str}); b=pd.read_csv(d/'pair_totals.csv',dtype={'exporter':str,'importer':str})
    h=pd.read_csv(c/'code_history.csv',dtype={'code':str}); tr=pd.read_csv(c/'annual_transitions.csv'); unique(h,['dimension','code'],'History'); unique(g,['year','role','code'],'Geography'); unique(p,['year','code'],'Products')
    require(set(g.role)=={'exporter','importer'} and p.hs6_valid.all() and p.reference_present.all() and g.reference_present.all(),'Reference population mismatch')
    residuals={}; transitions=[]; persistent={}; sets_by_dim={}
    for dim,frame in [('exporter',g[g.role=='exporter']),('importer',g[g.role=='importer']),('product',p)]:
        require(frame.rows.gt(0).all() and frame[VALUE].gt(0).all() and (frame.q_blank_rows+frame.q_other_unusable_rows<=frame.rows).all() and frame[COUNTS+VALUES].ge(0).all().all(),'Invalid coverage metrics')
        residuals[dim]=checked_sum(frame.groupby('year')[METRICS].sum(),a,dim)
        sets,stable=persistent_sets(frame,YEARS); persistent[dim]=stable; sets_by_dim[dim]=sets
        col={'exporter':'distinct_exporters','importer':'distinct_importers','product':'distinct_products'}[dim]
        require([len(sets[y]) for y in YEARS]==a[col].tolist(),f'{dim} distinct counts mismatch')
        old=h[h.dimension==dim].set_index('code'); require(set(old.index)==set.union(*sets.values()),f'{dim} history keys mismatch')
        for code,r in old.iterrows():
            yy=[y for y in YEARS if code in sets[y]]
            require(r.observed_years=='|'.join(map(str,yy)) and r.observed_year_count==len(yy) and r.first_observed==yy[0] and r.last_observed==yy[-1] and bool(r.present_all_selected_years)==(code in stable),'History mismatch')
        transitions.append(population_transitions(sets,dim))
    trans=pd.concat(transitions,ignore_index=True).sort_values(['dimension','to_year']).reset_index(drop=True)
    pd.testing.assert_frame_equal(trans,tr[trans.columns].sort_values(['dimension','to_year']).reset_index(drop=True),check_dtype=False)
    require(len(persistent['product'])==4615 and len(persistent['exporter']&persistent['importer'])==207,'Persistent benchmarks mismatch')
    require([len(sets_by_dim['exporter'][y]|sets_by_dim['importer'][y]) for y in YEARS]==a.distinct_entities.tolist(),'Entity union mismatch')
    unique(b,['year','exporter','importer'],'Pairs'); require(b.rows.gt(0).all() and b.value_native.gt(0).all(),'Invalid pair metrics')
    residuals['pairs']=checked_sum(b.groupby('year')[['rows','value_native']].sum().rename(columns={'value_native':VALUE}),a.loc[PAIR_YEARS],'Pairs',['rows',VALUE]); require(b.groupby('year').size().tolist()==a.loc[PAIR_YEARS,'distinct_bilateral_pairs'].tolist() and b.rows.sum()==157840068,'Pair benchmark mismatch')
    for role in ['exporter','importer']:
        agg=b.groupby(['year',role])[['rows','value_native']].sum(); old=g[(g.role==role)&g.year.isin(PAIR_YEARS)].set_index(['year','code']).sort_index(); require(agg.index.tolist()==old.index.tolist() and agg.rows.tolist()==old.rows.tolist() and all(close(x,y) for x,y in zip(agg.value_native,old[VALUE])),f'Pair {role} marginal mismatch')
    chapters,residuals['chapters']=chapter_totals(p,a)
    g['value_share']=g[VALUE]/g.year.map(a[VALUE]); g['persistent_both_roles']=g.code.isin(persistent['exporter']&persistent['importer']); require(all(close_share(x,1) for x in g.groupby(['year','role']).value_share.sum()),'Geographic shares mismatch')
    a['value_yoy_pct']=change_percent(a[VALUE]); a['rows_yoy_pct']=change_percent(a.rows); a['observations_per_pair']=a.rows/a.distinct_bilateral_pairs
    a['unusable_q_row_share']=(a.q_blank_rows+a.q_other_unusable_rows)/a.rows; a['unusable_q_value_share_calculated']=a.unusable_q_value_native/a[VALUE]
    require(all(close_share(x,y) for x,y in zip(a.unusable_q_value_share_calculated,a.unusable_q_value_share)) and all(close_share(x,y) for x,y in zip(a.q_blank_rows/a.rows,a.blank_q_row_share)) and all(close_share(x,y) for x,y in zip(a.blank_q_value_native/a[VALUE],a.blank_q_value_share)),'Quantity share mismatch')
    for role in ['exporter','importer']:
        a[f'persistent_{role}_share']=g[(g.role==role)&g.persistent_both_roles].groupby('year').value_share.sum()
    a['persistent_product_share']=p[p.code.isin(persistent['product'])].groupby('year')[VALUE].sum()/a[VALUE]
    latest=chapters[chapters.year==2024].sort_values([VALUE,'chapter'],ascending=[False,True]); top=latest.chapter.head(6).tolist()
    # Evaluate the fixed latest-year display choice against all annual leaders and coverage.
    a['displayed_chapter_share']=chapters[chapters.chapter.isin(top)].groupby('year').value_share.sum().reindex(a.index,fill_value=0)
    a['annual_leader_outside_display']=chapters.sort_values(['year',VALUE,'chapter'],ascending=[True,False,True]).drop_duplicates('year').set_index('year').chapter.map(lambda k:k not in top)
    bt=pair_transitions(b,a)
    pair_sets,persistent_pairs=persistent_sets(b.assign(pair=list(zip(b.exporter,b.importer))),PAIR_YEARS,code='pair')
    a['persistent_pair_share_2010_2024']=b[b.set_index(['exporter','importer']).index.isin(persistent_pairs)].groupby('year').value_native.sum()/a[VALUE]
    endpoint_annual, endpoint_transitions, exited_pairs = endpoint_review(b,a,bt)
    return dict(endpoint_annual=endpoint_annual,endpoint_transitions=endpoint_transitions,exited_pairs=exited_pairs,annual=a,geo=g,products=p,chapters=chapters,pair_transitions=bt,transitions=trans,sets=sets_by_dim,persistent=persistent,top_chapters=top,persistent_pair_count=len(persistent_pairs),residuals=residuals,manifests=manifests,coverage_summary=cs,integration_summary=ds)


def export_structure(root, result):
    """New run, no overwrite of earlier accepted or exploratory artifacts."""
    target=Path(root)/'artifacts/exploration'/f'02e-n01-{uuid4().hex[:12]}'
    target.mkdir(parents=True,exist_ok=False)
    a=result['annual']; geo=result['geo']; chapters=result['chapters']; bt=result['pair_transitions']
    cols=[VALUE,'rows','distinct_exporters','distinct_importers','distinct_entities','distinct_products','distinct_bilateral_pairs','value_yoy_pct','rows_yoy_pct','observations_per_pair','q_blank_rows','q_other_unusable_rows','unusable_q_value_native','unusable_q_row_share','unusable_q_value_share_calculated','persistent_exporter_share','persistent_importer_share','persistent_product_share','displayed_chapter_share','annual_leader_outside_display','persistent_pair_share_2010_2024']
    a[cols].to_csv(target/'annual_structure.csv'); geo[['year','role','code','value_share','persistent_both_roles']].to_csv(target/'geographic_structure.csv',index=False); chapters.to_csv(target/'chapter_composition.csv',index=False); bt.to_csv(target/'bilateral_transitions.csv',index=False)
    result['transitions'].to_csv(target/'population_transitions.csv',index=False)
    for key in ['endpoint_annual','endpoint_transitions','exited_pairs']:
        result[key].to_csv(target/f'{key}.csv',index=False)
    write_json(target/'notebook_summary.json',dict(status='EXECUTED_REVIEW_REQUIRED',revision=REFINEMENT,endpoint_code=UAE_CODE,endpoint_scopes='Exporter-only, importer-only, both, neither partition directed pairs; either and all are derived overlapping totals.',endpoint_cause='UNRESOLVED',source_manifests=result['manifests'],source_snapshots=result['coverage_summary']['source_snapshots'],historical_years=YEARS,pair_years=PAIR_YEARS,monetary_unit='thousand nominal USD',monetary_tolerance={'relative':1e-9,'absolute_native':1e-6,'delta_scale':'larger annual total'},max_residuals_native=result['residuals'],max_pair_decomposition_residual_native=float(bt.residual_native.abs().max()),persistent_counts={k:len(v) for k,v in result['persistent'].items()},persistent_both_roles=len(result['persistent']['exporter']&result['persistent']['importer']),displayed_chapters=result['top_chapters'],persistent_pair_count=result['persistent_pair_count'],limitations=result['coverage_summary']['limitations']+result['integration_summary']['limitations']+['Pair identities only 2010–2024; observed absence is not confirmed zero trade.','Persistent codes do not prove territorial or product semantic continuity.','Nominal trade changes are not real growth.']))
    write_json(target/'manifest.json',{'status':'success','files':file_records(target)}); verify_folder(target)
    return target
