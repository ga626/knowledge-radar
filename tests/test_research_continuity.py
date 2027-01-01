import pytest
from kr_core.evidence_assets import EvidenceAssets
from runtime.knowledge import read, Inspect, Search, Fetch
from routing.router import _heat_score


def test_omissions_and_scoped_fixed_revision(tmp_path):
    assets=EvidenceAssets(tmp_path/'assets')
    body='# 范围\r\n'+'\n'.join(['松针😀'+'a'*900]*8)+'\n## 更正\n但不含实习生'
    old,new=[assets.put('https://example.org/x',t)['version_id'] for t in [body,body+'。']]
    assets.reference_many([old,new],'q',task_id='q',project_id='p')
    result=read(Search(action='search',query='松针',project_id='p'),assets)
    assert not result['truncated'] and result['items'][0]['reading']['omitted_occurrences']>=5
    args=dict(action='inspect',task_id='q',version_id=new,limit=3)
    first=read(Inspect(**args,query='松针',compare_to=old),assets)
    assert first['count']==8 and first['next_offset']==3
    assert first['comparison']['current_range']==[len(body),len(body)+1]
    page=read(Inspect(**args,query='松针',offset=first['next_offset']),assets)
    assert page['items'][0]['match'][0]>first['items'][-1]['match'][0]
    assert '不含实习生' in read(Inspect(**args),assets)['items'][-1]['text']
    with pytest.raises(ValueError,match='not_in_scope'):
        read(Fetch(action='fetch',version_id=new,project_id='b'),assets)
    with pytest.raises(ValueError,match='not_in_scope'):
        read(Inspect(**args,project_id='b'),assets)


def test_zero_is_not_missing_or_secondary():
    score,stats=_heat_score({'play':0,'stats':{'view':1000000},'like':0})
    assert score==0 and stats['view']==0 and stats['like']==0 and stats['reply'] is None


def test_frozen_finite_roster_keeps_ambiguous_and_unavailable_in_denominator():
    from runtime.knowledge import Cohort
    args=dict(action='cohort',ids=['a','b','c','d','e','f'],duplicates={'f':'e'},
              labels={'a':'yes','b':'no','c':'ambiguous','d':'unreadable'},limit=2)
    result=read(Cohort(**args))
    assert result['denominator']==5 and result['yes_count_bounds']==[1,4] and result['unknown']==3
    page=read(Cohort(**args,offset=result['next_offset'],roster_sha256=result['roster_sha256']))
    assert page['items']==[dict(object_id='e',state='unreviewed')]
    with pytest.raises(ValueError,match='roster_changed'):
        read(Cohort(**{**args,'ids':[*args['ids'],'g']},roster_sha256=result['roster_sha256']))
    with pytest.raises(ValueError,match='invalid_duplicate'):
        read(Cohort(**{**args,'duplicates':{'e':'f','f':'e'}}))
