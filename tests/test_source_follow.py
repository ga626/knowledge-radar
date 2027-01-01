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


def test_catalog_actions_and_typed_followup():
    from runtime.source_follow import ACTIONS,action_catalog
    schema=PublicRequest.model_json_schema()['properties']
    assert set(ACTIONS)==set(schema['platform']['enum'])
    assert all(set(ops.split())<=set(schema['action']['enum']) for ops in ACTIONS.values())
    first=follow(PublicRequest(platform='hn',action='popular'),get=lambda url:[42])
    detail=PublicRequest(**next(x for x in first['items'][0]['follow'] if x['action']=='detail'))
    record=follow(detail,get=lambda url:{'id':42,'text':'<p>Corrected</p>','by':'user'})['items'][0]
    assert EvidenceAssets().fetch(record['read']['version_id'])['text']=='Corrected'
    assert 'hn' in action_catalog(action='replies')['routes']


def test_youtube_directory_is_not_a_transcript(monkeypatch):
    from collectors.platform import youtube
    monkeypatch.setattr(youtube,'youtube_api_key',lambda:'fixture')
    def once(url,params,**kwargs):
        if url.endswith('channels'):
            return {'items':[dict(id='UC123456789',snippet={'title':'A'},contentDetails={'relatedPlaylists':{'uploads':'UU123456789'}})]}
        return {'items':[dict(snippet=dict(playlistId='UU123456789',title='Episode',resourceId={'videoId':'abcdefghijk'}))]}
    monkeypatch.setattr(youtube,'_youtube_get_once',once)
    channel=follow(PublicRequest(platform='youtube',action='author',object_id='UC123456789'))
    page=follow(PublicRequest(**channel['items'][0]['follow'][0]))
    assert page['items'][0]['object_id']=='abcdefghijk' and page['scope']=='video_directory_not_transcript'


def test_boss_filter_parameters_are_restricted():
    from collectors.platform.boss import search_url
    from urllib.parse import parse_qs,urlsplit
    q=parse_qs(urlsplit(search_url('设计师',filters={'experience':'103','degree':'203'})).query)
    assert q['experience']==['103'] and q['degree']==['203']
    with pytest.raises(ValueError):search_url('设计师',filters={'city':'101'})


@pytest.mark.parametrize('public_only',[False,True])
def test_community_continuation_reaches_collector_through_tool(monkeypatch, public_only):
    from runtime import composition as api
    from collectors.platform import v2ex
    from contextlib import nullcontext
    from types import SimpleNamespace
    def page(client,path):
        assert path in ('/go/python','/go/python?p=2')
        ids=[3] if '?' in path else [1,2]
        cards=''.join(f'<div class="cell"><span class="item_title"><a href="/t/{i}">topic {i}</a></span></div>' for i in ids)
        link='20' if '?' in path else '2'
        return SimpleNamespace(text=cards+f'<a class="page_normal" href="?p={link}">more</a>')
    monkeypatch.setattr(v2ex,'_client',nullcontext)
    monkeypatch.setattr(v2ex,'_get',page)
    monkeypatch.setattr(api,'_record_search_evidence',lambda *args:None)
    monkeypatch.setattr(api,'_with_recruitment_runtime_guards',lambda *args:args[-1]())
    position={}
    for expected in [1,2,3]:
        result=api.search_recruitment(platform='v2ex',keyword='',limit=1,v2ex_node='python',public_only=public_only,**position)
        assert result['items'][0]['title']==f'topic {expected}'
        assert result['items'][0]['replies'] is None
        position=result['metadata']['continuation']
    assert position is None


def test_packaged_catalog_exposes_legal_pairs_without_loading_runtime():
    from runtime.runtime_control import static_catalog
    from runtime.source_follow import action_catalog
    result=static_catalog('search_public_catalog')
    assert result['catalog_operations']==action_catalog()
    assert 'replies' not in result['catalog_operations']['routes']['npm']
    assert 'replies' in result['catalog_operations']['routes']['hn']
