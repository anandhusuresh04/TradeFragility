import math
import pandas as pd
import pytest
from tradefragility.exploration.exploratory import (VALUE, change_percent, persistent_sets, population_transitions, pair_transitions, chapter_totals, checked_sum, unique)


def test_change_positive_denominator():
    r=change_percent(pd.Series([0.,10.,15.,0.,2.]))
    assert math.isnan(r[0]) and math.isnan(r[1]) and r[2]==50 and r[3]==-100 and math.isnan(r[4])


def test_persistence_and_transitions():
    f=pd.DataFrame({'year':[2000,2000,2001,2001,2002,2002],'code':['01','02','01','03','01','02']})
    sets,p=persistent_sets(f,[2000,2001,2002]); assert p=={'01'}
    assert population_transitions(sets,'product')[['shared','entered','exited']].values.tolist()==[[1,1,1],[1,1,1]]
    with pytest.raises(ValueError): persistent_sets(f,[2000,2001])


def test_duplicate_keys_rejected():
    with pytest.raises(ValueError): unique(pd.DataFrame({'year':[1,1],'code':['01','01']}),['year','code'],'test')


def test_chapter_native_unit_leading_zero_and_full_denominator():
    p=pd.DataFrame({'year':[2000]*3,'code':['010111','010112','270900'],'rows':[1,2,3],VALUE:[1.,2.,7.]})
    a=pd.DataFrame({'rows':[6],VALUE:[10.]},index=[2000]); c,_=chapter_totals(p,a)
    assert c.chapter.tolist()==['01','27'] and c.value_share.tolist()==[.3,.7]
    p.loc[0,'code']='9999AA'
    with pytest.raises(ValueError): chapter_totals(p,a)


def test_pair_direction_and_monetary_decomposition():
    p=pd.DataFrame([(2010,'A','B',100),(2010,'B','A',20),(2011,'A','B',120),(2011,'A','C',10)],columns=['year','exporter','importer','value_native'])
    a=pd.DataFrame({VALUE:[120,130]},index=[2010,2011]); t=pair_transitions(p,a).iloc[0]
    assert (t.shared,t.entered,t.exited)==(1,1,1) and t.retention==.5
    assert (t.shared_change_native,t.entered_value_native,t.exited_value_native,t.net_change_native,t.residual_native)==(20,10,20,10,0)
    a.loc[2011,VALUE]=140
    with pytest.raises(ValueError): pair_transitions(p,a)


def test_reconciliation_counts_exact_and_values_tolerant():
    a=pd.DataFrame({'rows':[100],VALUE:[1e10]},index=[2000]); b=a.copy(); b.loc[2000,VALUE]+=.01
    assert checked_sum(b,a,'test',['rows',VALUE])[VALUE]>0
    b.loc[2000,'rows']+=1
    with pytest.raises(ValueError): checked_sum(b,a,'test',['rows',VALUE])
    b=a.copy(); b.loc[2000,VALUE]+=100
    with pytest.raises(ValueError): checked_sum(b,a,'test',['rows',VALUE])


def test_endpoint_union_and_direction_partition():
    from tradefragility.exploration.exploratory import endpoint_partition
    p=pd.DataFrame({'exporter':['784','A','784','A'],'importer':['B','784','784','B']})
    masks=endpoint_partition(p,'784')
    assert [m.tolist() for m in masks.values()]==[[True,False,False,False],[False,True,False,False],[False,False,True,False],[False,False,False,True]]
    assert pd.DataFrame(masks).sum(axis=1).eq(1).all()


def test_endpoint_review_reconciles_sensitivity_and_exits():
    from tradefragility.exploration.exploratory import endpoint_review
    p=pd.DataFrame([(2022,'784','B',2,100),(2022,'B','784',1,20),(2022,'A','B',1,50),(2023,'784','B',2,110),(2023,'B','784',1,20),(2023,'A','B',1,60),(2024,'A','B',1,80),(2024,'784','C',1,5)],columns=['year','exporter','importer','rows','value_native'])
    a=p.groupby('year')[['rows','value_native']].sum().rename(columns={'value_native':VALUE}); t=pair_transitions(p,a)
    ar,tr,ex=endpoint_review(p,a,t)
    v=tr[tr.to_year.eq(2024)].set_index('scope')
    assert v.loc['either_endpoint','exited']==2 and v.loc['either_endpoint','exited_value_native']==130
    assert v.loc['either_endpoint','net_change_native']==-125 and v.loc['neither','net_change_native']==20
    assert v.loc['all_pairs','net_change_native']==-105 and len(ex)==2
    assert ar.query("year==2024 and scope=='either_endpoint'").iloc[0].pairs==1
    with pytest.raises(ValueError): endpoint_review(pd.concat([p,p.iloc[:1]]),a,t)


def test_endpoint_review_rejects_prior_mismatch():
    from tradefragility.exploration.exploratory import endpoint_review
    p=pd.DataFrame([(y,'784','A',1,10) for y in [2022,2023,2024]],columns=['year','exporter','importer','rows','value_native'])
    a=p.groupby('year')[['rows','value_native']].sum().rename(columns={'value_native':VALUE}); t=pair_transitions(p,a)
    t.loc[t.to_year.eq(2024),'shared']=2
    with pytest.raises(ValueError): endpoint_review(p,a,t)
