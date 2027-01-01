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


def test_labeling_between_pages_never_skips_unknowns():
    from runtime.knowledge import Cohort,read
    args=dict(action='cohort',ids=list('abcde'),duplicates={'c':'a'},limit=2)
    first=read(Cohort(**args))
    second=read(Cohort(**args,labels={'a':'yes','b':'no'},roster_sha256=first['roster_sha256'],offset=first['next_offset']))
    assert [x['object_id'] for x in second['items']]==['d','e']
    assert second['yes_count_bounds']==[1,3]

def test_excerpt_misses_revision_exception_but_scoped_read_recovers_exact_body(tmp_path):
    assets=EvidenceAssets(tmp_path/'assets')
    lead='通勤补贴面向全员。\r\n'+('交通说明😀。\r\n'*700)
    tail=('示例。\r\n'*900)+'通勤补贴每月发放。'
    exception='但本期不含实习生。'
    body=lead+exception+tail
    old,new=[assets.put('https://example.org/benefits',t)['version_id'] for t in [lead+tail,body]]
    assets.reference_many([old,new],'policy',task_id='policy',project_id='work')
    hits=read(Search(action='search',query='通勤补贴',task_id='policy'),assets)['items']
    hit=next(x for x in hits if x['asset']['version_id']==new)
    assert '实习生' not in hit['excerpt'] and '实习生' not in str(hit['passages'])
    check=read(Inspect(action='inspect',task_id='policy',version_id=new,compare_to=old),assets)
    assert any(exception in item['text'] for item in check['items'])
    assert check['comparison']['current_range']==[len(lead),len(lead)+len(exception)]
    start=0;parts=[]
    while start is not None:
        page=read(Fetch(action='fetch',task_id='policy',version_id=new,start=start,max_chars=2000),assets)
        parts.append(page['text'])
        assert page['next_start'] is None or page['next_start']==start+len(page['text'])>start
        start=page['next_start']
    assert len(parts)>3 and ''.join(parts)==body
