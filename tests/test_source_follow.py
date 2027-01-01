import pytest
from runtime.source_follow import follow, PublicRequest
from kr_core.evidence_assets import EvidenceAssets


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    monkeypatch.setenv('KR_EVIDENCE_ROOT',str(tmp_path/'assets'))


def test_pagination_replay_out_of_scope_and_stall():
    calls=[]
    def get(url):
        calls.append(url)
        return {'hits':[{'objectID':str(i)} for i in ([1,2,3] if 'page=0' in url else [3,4])], 'nbPages':8}
    req=PublicRequest(platform='hn',action='search',query='example',limit=2)
    result=follow(req,get=get)
    def next_request():return req.model_copy(update={'cursor':result['next_cursor']})
    with pytest.raises(ValueError,match='scope'):
        follow(next_request().model_copy(update={'query':'other'}),get=get)
    other=next_request();result=follow(other,get=get)
    assert follow(other,get=get)['reused'] and result['items'][0]['object_id']=='3' and len(calls)==1
    result=follow(next_request(),get=get)
    assert [x['object_id'] for x in result['items']]==['4']
    result=follow(next_request(),get=get)
    assert result['stop_reason']=='no_progress' and not result['end_proven'] and not result['next_cursor']


def test_matching_body_and_withdrawal():
    req=PublicRequest(platform='stackoverflow',action='answers',object_id='51',limit=1)
    def get(url):return dict(has_more=False,items=[dict(question_id=51,answer_id=i,body='<p>changes '+str(i)+'</p>',score=0,is_accepted=i==1) for i in [1,2]])
    first=follow(req,get=get)
    row=first['items'][0];assert row['accepted'] and row['score']==0
    assert EvidenceAssets().fetch(row['version_id'])['text']=='changes 1'
    req=req.model_copy(update={'cursor':first['next_cursor']})
    second=follow(req,get=get);assert not second['items'][0]['accepted']
    EvidenceAssets().withdraw(second['items'][0]['source_id'])
    assert follow(req,get=get)['stop_reason']=='unavailable_version'
    assert EvidenceAssets().fetch(row['version_id'])['text']=='changes 1'


def test_no_implicit_retry_on_interruption():
    calls=[]
    def get(url):
        calls.append(url)
        if len(calls)>1:raise KeyboardInterrupt
        return {'hits':[{'objectID':'42'}], 'nbPages':2}
    req=PublicRequest(platform='hn',action='search',query='test')
    first=follow(req,get=get);req=req.model_copy(update={'cursor':first['next_cursor']})
    with pytest.raises(KeyboardInterrupt):follow(req,get=get)
    assert follow(req,get=get)['failure_type']=='request_outcome_unknown' and len(calls)==2


def test_identity_and_login_are_not_empty_results():
    req=PublicRequest(platform='hn',action='detail',object_id='12')
    assert follow(req,get=lambda url:{'id':13})['failure_type']=='object_identity_mismatch'
    req=PublicRequest(platform='nowcoder',action='detail',object_id='13')
    assert follow(req,get=lambda *a,**kw:'<article>请先登录</article>')['failure_type']=='manual_action_required'
    assert follow(req,get=lambda *a,**kw:'<article>面经正文</article><aside>推荐</aside>')['items'][0]['total_chars']==4


def test_empty_detail_does_not_mean_read():
    result=follow(PublicRequest(platform='stackoverflow',action='detail',object_id='123'),get=lambda url:dict(items=[],has_more=False))
    assert result['status']=='partial' and not result['end_proven']
