"""Historical extension tests. No real BACI generation."""

import io
import json
import math
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tradefragility.exploration import concentration as c
from tradefragility.exploration.market_npz import MarketNPZ


E = ['01','02','03','04','784']
K = ['010111','010112','9999AA']

ROWS = [
    ('01','02','010111',30.),
    ('03','02','010111',50.),
    ('01','02','010112',20.),
    ('784','02','010111',50.),
    ('04','02','010111',50.),
    ('02','01','9999AA',7.),
    ('03','04','010111',1e-8),
]


def schema():
    return MarketNPZ(E,K,set(E)-{'784'})


def data(year,rows):
    return (
        't,i,j,k,v,q\n'
        + ''.join(
            f'{year},{i},{j},{k},{v},\n'
            for i,j,k,v in rows
        )
    )


def market(year=1999):
    a,v=c.parse_annual(
        io.StringIO(data(year,ROWS)),
        year,E,K,len(ROWS),2,
    )
    return c.market_table(a,v,E,K,'import')


def test_historical_scope():
    assert c.HISTORICAL==tuple(range(1995,2025))
    assert len(c.history_periods(c.HISTORICAL,True))==29

    assert c.scopes_for(2022)==(
        'full','persistent_both_endpoints'
    )

    assert c.scopes_for(2022,True)==c.SCOPES
    assert c.scopes_for(2021,True)==c.SCOPES[:2]

    assert c.history_periods(c.PILOT)==(
        (1999,2000),(2023,2024)
    )


def test_historical_inventory_counts(tmp_path):
    expected=c.historical_inventory(tmp_path,schema())

    assert len([
        x for x in expected if x.startswith('markets/')
    ])==126

    assert len([
        x for x in expected if x.startswith('pair_totals/')
    ])==60

    assert len([
        x for x in expected if x.startswith('references/')
    ])==60


def test_authorization_rejected_before_processing(tmp_path):
    with pytest.raises(ValueError,match='authorization'):
        c.run_historical(
            tmp_path,None,None,None,
            authorization='incorrect',
        )

    assert not (tmp_path/'artifacts').exists()


def test_pilot_still_rejects_historical_years(tmp_path):
    with pytest.raises(ValueError,match='four-year'):
        c.run_pilot(
            tmp_path,None,None,None,
            years=c.HISTORICAL,
        )


def test_npz_exact_roundtrip(tmp_path):
    store=schema()
    frame=market()
    path=tmp_path/'1999_import_full.npz'

    result=store.write(path,frame)
    back=store.read(path)

    assert result['exact_readback']
    assert list(back.columns)==c.MARKET_COLS

    assert store.exact_agreement(
        store.encode(frame),store.encode(back)
    )

    assert '9999AA' in set(back.product_code)
    assert '010111' in set(back.product_code)
    assert back.partner_count.dtype==np.dtype('int64')


def test_npz_projection(tmp_path):
    store=schema()
    frame=market()
    path=tmp_path/'1999_import_full.npz'
    store.write(path,frame)

    cols=['entity_code','product_code','market_value','hhi']

    back=store.read(path,cols)

    pd.testing.assert_frame_equal(
        frame[cols].reset_index(drop=True),
        back.reset_index(drop=True),
        check_exact=True,
        check_dtype=False,
    )


def test_reference_width_not_hardcoded():
    s=MarketNPZ(
        ['00001','X-02'],
        ['0000001','9999AA'],
        {'00001'},
    )

    assert s.max_rows==4
    assert s.max_partners==1
    assert s.dtypes['entity_code']==np.dtype('<U5')
    assert s.dtypes['product_code']==np.dtype('<U7')


def test_unknown_identifier_rejected(tmp_path):
    frame=market()
    frame.loc[0,'product_code']='10111'

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'1999_import_full.npz',frame
        )


def test_duplicate_market_rejected(tmp_path):
    frame=market()
    frame=pd.concat([frame,frame.iloc[[0]]],ignore_index=True)

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'1999_import_full.npz',frame
        )


def test_invalid_count_rejected(tmp_path):
    frame=market()
    frame['partner_count']=frame.partner_count.astype(float)

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'1999_import_full.npz',frame
        )


def test_invalid_float32_rejected(tmp_path):
    frame=market()
    frame['market_value']=frame.market_value.astype(np.float32)

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'1999_import_full.npz',frame
        )


def test_corrupted_hhi_rejected(tmp_path):
    frame=market()
    frame.loc[0,'hhi']=0

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'1999_import_full.npz',frame
        )


def test_wrong_partition_identity(tmp_path):
    store=schema()
    path=tmp_path/'1999_import_full.npz'
    store.write(path,market())

    other=tmp_path/'2000_import_full.npz'
    path.rename(other)

    with pytest.raises(ValueError,match='metadata'):
        store.read(other)


def test_existing_partition_preserved(tmp_path):
    store=schema()
    path=tmp_path/'1999_import_full.npz'
    frame=market()

    store.write(path,frame)
    original=path.read_bytes()

    with pytest.raises(FileExistsError):
        store.write(path,frame)

    assert path.read_bytes()==original


def test_pickle_array_rejected(tmp_path):
    store=schema()
    path=tmp_path/'1999_import_full.npz'

    arrays=store.encode(market())
    arrays['entity_code']=np.asarray(
        ['x']*len(arrays['entity_code']),dtype=object
    )

    np.savez_compressed(
        path,__meta__=np.asarray('{}'),**arrays
    )

    with pytest.raises(ValueError):
        store.read(path)


def test_extra_archive_member_rejected(tmp_path):
    store=schema()
    path=tmp_path/'1999_import_full.npz'
    store.write(path,market())

    with zipfile.ZipFile(path,'a') as archive:
        archive.writestr('unexpected.npy',b'invalid')

    with pytest.raises(ValueError,match='members'):
        store.read(path)


def test_empty_restricted_partition(tmp_path):
    frame=market().iloc[:0]
    path=tmp_path/'1999_import_persistent_both_endpoints.npz'

    schema().write(path,frame)

    assert schema().read(path).empty


def test_2022_neither_endpoint_storage(tmp_path):
    rows=[x for x in ROWS if '784' not in x[:2]]
    a,v=c.parse_annual(
        io.StringIO(data(2022,rows)),
        2022,E,K,len(rows),2,
    )

    frame=c.market_table(a,v,E,K,'import')
    path=tmp_path/'2022_import_neither_endpoint_uae.npz'

    schema().write(path,frame)

    assert len(schema().read(path))==len(frame)


def test_uae_restriction_rejects_visible_uae(tmp_path):
    frame=market(2022)

    frame.loc[0,'dominant_partner_code']='784'

    with pytest.raises(ValueError):
        schema().write(
            tmp_path/'2022_import_neither_endpoint_uae.npz',
            frame,
        )


def test_interrupted_write_cleanup(tmp_path,monkeypatch):
    store=schema()
    path=tmp_path/'1999_import_full.npz'

    def fail(*args,**kwargs):
        raise OSError('Synthetic write failure')

    monkeypatch.setattr(np,'savez_compressed',fail)

    with pytest.raises(OSError):
        store.write(path,market())

    assert not path.exists()


def test_synthetic_full_historical_path(tmp_path,monkeypatch):
    """Thirty tiny fixture years; not real historical processing."""

    from tradefragility.exploration.exploratory import (
        endpoint_review,pair_transitions
    )

    root=tmp_path
    base=root/'artifacts/exploration'
    base.mkdir(parents=True)

    cov=base/c.C_RUN
    cov.mkdir()

    audit=base/'02b-a7d74ccbd56b'
    audit.mkdir()
    (audit/'fixture.txt').write_text('fixture')

    am={
        'status':'success',
        'files':c.file_records(audit),
    }

    c.write_json(audit/'manifest.json',am)

    prior={'path':audit.name,'manifest':am}
    c.write_json(cov/'summary.json',{'prior_audit':prior})

    snap=root/'data/raw/baci_hs92/fixture'
    snap.mkdir(parents=True)

    (snap/'country_codes_fixture.csv').write_text(
        'country_code\n'+'\n'.join(E)+'\n'
    )
    (snap/'product_codes_fixture.csv').write_text(
        'code\n'+'\n'.join(K)+'\n'
    )

    annual=[]
    geo=[]
    prod=[]
    pair=[]

    with zipfile.ZipFile(snap/'baci.zip','w') as z:
        for y in c.HISTORICAL:
            # Include an actual fixture entry/exit change.
            rows=(
                ROWS if y!=2024
                else [r for r in ROWS if r[0]!='784']
            )

            text=data(y,rows)
            name=f'BACI_HS92_Y{y}_V202601.csv'
            z.writestr(name,text)

            a,v=c.parse_annual(
                io.StringIO(text),y,E,K,len(rows),2
            )

            p=c.pair_table(a,v,E)
            i=c.market_table(a,v,E,K,'import')
            e=c.market_table(a,v,E,K,'export')

            annual.append(dict(
                year=y,
                rows=len(rows),
                positive_value_native=math.fsum(v),
                distinct_importers=i.entity_code.nunique(),
                distinct_exporters=e.entity_code.nunique(),
                distinct_products=i.product_code.nunique(),
                distinct_bilateral_pairs=len(p),
                archive_member=name,
                archive_uncompressed_bytes=len(text.encode()),
            ))

            for role,m in [('importer',i),('exporter',e)]:
                for code,g in m.groupby('entity_code'):
                    geo.append(dict(
                        year=y,role=role,code=code,
                        rows=int(g.partner_count.sum()),
                        positive_value_native=math.fsum(
                            g.market_value
                        ),
                    ))

            for code,g in i.groupby('product_code'):
                prod.append(dict(
                    year=y,code=code,
                    rows=int(g.partner_count.sum()),
                    positive_value_native=math.fsum(
                        g.market_value
                    ),
                ))

            pair.append(p.rename(columns={
                'exporter_code':'exporter',
                'importer_code':'importer',
                'record_count':'rows',
                'trade_value':'value_native',
            }).assign(year=y))

    annual=pd.DataFrame(annual).set_index('year')
    pairs=pd.concat(pair,ignore_index=True)

    latest=pairs[pairs.year>=2022]
    endpoint_annual=annual.loc[[2022,2023,2024]]

    ep,et,_=endpoint_review(
        latest,endpoint_annual,
        pair_transitions(latest,endpoint_annual),
    )

    et['retention']=et.retention.map(
        lambda x:'' if pd.isna(x) else x
    )

    manifest={
        'snapshot':'data/raw/baci_hs92/fixture',
        'configuration':{
            'version':'202601',
            'filename':'baci.zip',
            'members':{
                'country_codes_fixture.csv':[],
                'product_codes_fixture.csv':[],
            },
        },
        'files':c.file_records(snap),
    }

    up=dict(
        source=manifest,
        manifests={},
        prior_audit=prior,
        annual=annual,
        geo=pd.DataFrame(geo),
        products=pd.DataFrame(prod),
        pairs=pairs,
        ep=ep,
        et=et,
        persistent_entities=set(E)-{'784'},
        persistent_products={'010111','010112'},
    )

    monkeypatch.setattr(c,'upstream',lambda *a:up)
    monkeypatch.setattr(
        c,'select_snapshot',lambda *a:(snap,manifest)
    )
    monkeypatch.setattr(c,'guard',lambda *a:None)

    # The fixture is not evidence of actual pilot provenance.
    monkeypatch.setattr(
        c,'accepted_pilot_identity',
        lambda *a:{'synthetic_pilot_fixture':True},
    )

    out,s=c.run_historical(
        root,cov,None,None,
        authorization=c.HISTORICAL_AUTHORIZATION,
        chunk_size=2,
    )

    assert s['selected_years']==list(c.HISTORICAL)
    assert s['status']==c.HISTORICAL_STATUS
    assert s['scientific_readiness']=='NOT_ESTABLISHED'

    assert len(list((out/'markets').glob('*.npz')))==126
    assert len(list((out/'pair_totals').glob('*.csv.gz')))==60

    assert len(c.read(out/'population_coverage.csv'))==366
    assert len(c.read(out/'historical_comparisons.csv'))==352

    c.verify_historical(
        out,cov,None,None,root=root
    )

    # Rehash deliberately corrupted scientific evidence.
    # Hash verification alone must not accept it.
    store=c.historical_schema(root,up)

    path=c.market_path(
        out,1995,'import','full',schema=store
    )

    with np.load(path,allow_pickle=False) as archive:
        arrays={k:archive[k] for k in archive.files}

    arrays['hhi'][0]=0.0

    with path.open('wb') as f:
        np.savez_compressed(f,**arrays)

    c.write_json(out/'manifest.json',{
        'status':'success',
        'files':c.file_records(out),
    })

    with pytest.raises(ValueError):
        c.verify_historical(
            out,cov,None,None,root=root
        )


@pytest.mark.skipif(
    not os.environ.get('TRADEFRAGILITY_REAL_PILOT'),
    reason='Optional saved-pilot NPZ compatibility test',
)
def test_actual_pilot_storage_compatibility(tmp_path):
    """Convert existing saved partitions; never scan raw BACI."""

    pilot=Path(
        os.environ['TRADEFRAGILITY_REAL_PILOT']
    ).resolve()

    assert pilot.name==c.ACCEPTED_PILOT
    c.verify_folder(pilot)

    root=pilot.parents[2]

    s=json.loads(
        (pilot/'summary.json').read_text(encoding='utf-8')
    )

    up={
        'source':s['source_manifest'],
        'persistent_entities':set(s['persistent_entities']),
        'persistent_products':set(s['persistent_products']),
    }

    store=c.historical_schema(root,up)

    count=0
    rows=0

    for year in c.PILOT:
        for direction in ('import','export'):
            for scope in c.scopes_for(year):
                old=c.market_path(
                    pilot,year,direction,scope
                )

                original=c.read(old)

                target=tmp_path/f'{year}_{direction}_{scope}.npz'

                result=store.write(target,original)
                assert result['exact_readback']

                reconstructed=store.read(target)

                assert store.exact_agreement(
                    store.encode(original),
                    store.encode(reconstructed),
                )

                count+=1
                rows+=len(original)

                print(
                    'Saved pilot NPZ compatibility:',
                    target.name,len(original),'PASS',
                )

                # Do not accumulate duplicate pilot storage.
                target.unlink()
                del original,reconstructed

    assert count==20
    assert rows==12187282

    print(
        'Actual pilot NPZ compatibility:',
        count,'partitions;',rows,'records; PASS'
    )

    # Original accepted artifact bytes must remain unchanged.
    c.verify_folder(pilot)
