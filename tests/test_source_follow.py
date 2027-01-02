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
    assert follow(req,get=lambda *a,**kw:'<link rel="canonical" href="/discuss/13"><article>面经正文</article><aside>推荐</aside>')['items'][0]['total_chars']==4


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


def test_receipt_only_exposes_returned_readable_versions():
    req=PublicRequest(platform='stackoverflow',action='answers',object_id='51',limit=1)
    def get(url):return dict(has_more=False,items=[dict(question_id=51,answer_id=i,body=f'<p>answer {i}</p>') for i in [1,2]])
    a=follow(req,get=get)
    assert [x['version_id'] for x in a['evidence_assets']]==[a['items'][0]['version_id']]
    page=req.model_copy(update={'cursor':a['next_cursor']}); b=follow(page,get=get)
    EvidenceAssets().withdraw(b['items'][0]['source_id'])
    assert follow(page,get=get)['evidence_assets']==[]


def test_removed_post_and_external_link_are_not_body():
    req=PublicRequest(platform='hn',action='detail',object_id='53')
    for data,reason in [({'deleted':True},'deleted'),({'url':'https://example.com'},'external_link_only')]:
        r=follow(req,get=lambda url:{'id':53,**data})
        assert r['status']=='partial' and r['stop_reason']==reason and not r['evidence_assets']


def test_recovery_keeps_filter_and_author_scope(monkeypatch):
    from runtime import composition as api
    captured=[]; original=[]; calls=[]
    monkeypatch.setattr(api,'_persist_discovery_cooldown',lambda result,**kw:captured.append(kw) or result)
    monkeypatch.setattr(api,'_promote_manual_interaction_result',lambda result,**kw:original.append(kw['original_args']) or result)
    monkeypatch.setattr(api,'_with_recruitment_runtime_guards',lambda *args:args[-1]())
    monkeypatch.setattr(api,'_recruitment_open_web_fallback_after_route_failure',lambda **kw:pytest.fail('unfiltered fallback'))
    monkeypatch.setitem(api._RECRUITMENT_ADAPTERS,'boss',lambda r:calls.append(r.options) or dict(status='ok',items=[{}]*21))
    args=dict(keyword='test',platform='boss',boss_filters={'degree':'203'},limit=21)
    result=api.search_recruitment.__wrapped__(**args)
    assert not result['metadata']['requested_scope_complete'] and result['status']=='partial'
    assert original[0]['boss_filters']==args['boss_filters']
    api.execute_platform_discovery(captured[0]); assert calls[1]==calls[0]
    monkeypatch.setattr(api,'_cached_search',lambda *args,**kw:{'items':[],'status':'ok'})
    monkeypatch.setattr(api,'_attach_xiaohongshu_error_context',lambda x:x)
    monkeypatch.setattr(api,'_xhs_budget_state',lambda:{})
    monkeypatch.setattr(api,'_xhs_route_receipt',lambda x,**kw:x)
    monkeypatch.setattr(api,'_record_search_evidence',lambda *a:None)
    monkeypatch.setattr(api.registry,'runtime_identity',lambda *a:{})
    api.search_xiaohongshu.__wrapped__(keyword='',listing='author',author_id='a'*24)
    api.execute_platform_discovery(captured[-1])
    assert captured[-1]['arguments']['author_id']=='a'*24 and captured[-1]['arguments']['listing']=='author'


def test_wrong_next_page_and_unrelated_article_are_rejected():
    req=PublicRequest(platform='nowcoder',action='browse')
    page='<a href="/discuss/123">A</a><a rel="next" href="/?type=recommend&page=20">next</a>'
    assert follow(req,get=lambda *a,**kw:page)['next_cursor'] is None
    req=PublicRequest(platform='nowcoder',action='detail',object_id='123')
    wrong='<aside><article>Another recommendation</article></aside>'
    assert follow(req,get=lambda *a,**kw:wrong)['status']=='failed'


def test_school_jobs_only_keep_vacancy_fields_and_do_not_claim_search():
    req=PublicRequest(platform='nowcoder_jobs',action='search',query='python')
    page='<script>window.__INITIAL_STATE__={"app":{"123":{"jobListData":[{"id":51,"jobName":"Python Dev","user":{"email":"private"}},{"id":52,"jobName":"other"}]}}};run()</script>'
    result=follow(req,get=lambda *a,**kw:page)
    assert result['scope']=='local_filter_recommendations_only' and result['returned_count']==1 and not result['end_proven']
    assert 'private' not in str(result) and result['items'][0]['object_id']=='51'
    detail=PublicRequest(**result['items'][0]['follow'][0])
    body='<link rel="canonical" href="/jobs/detail/51"><div class="job-detail-infos">job responsibilities</div><aside>Other jobs</aside>'
    row=follow(detail,get=lambda *a,**kw:body)['items'][0]
    assert EvidenceAssets().fetch(row['version_id'])['text']=='job responsibilities'


def test_catalog_receipt_upgrades_only_one_same_source_detail():
    from runtime import research_ledger as ledger
    tid=ledger.open_task(objective='inspect the indexed post',budget='fast',considered=[])['research_task_id']
    def run(action,get,**kw):
        result=follow(PublicRequest(platform='hn',action=action,**kw),tid,get=get)
        return ledger.submit_tool_result(task_id=tid,trace_id='catalog-'+action,tool='search_public_catalog',status=result['status'],result=result)
    run('latest',lambda url:[101,102])
    receipt=run('detail',lambda url:{'id':101,'text':'Not supported for expired subscriptions.'},object_id='101')
    assert receipt['status']=='recorded' and len(receipt['receipt']['evidence_versions'])==1
    data=ledger.read_task(task_id=tid)
    upgraded=[c for c in data['candidate_pool'] if c['stage']=='detail_extracted' and c['verification']=='receipt_verified']
    assert len(upgraded)==1 and len(data['candidate_pool'])==2
    assert upgraded[0]['receipt_ids']==[receipt['receipt']['receipt_id']]

def test_school_directory_cannot_fall_back_to_unfiltered_links():
    req=PublicRequest(platform='nowcoder_jobs',action='search',query='python')
    broken='<a href="/jobs/detail/52">Other job</a>'
    assert follow(req,get=lambda *a,**kw:broken)['status']=='failed'


def test_episode_directory_rejects_foreign_parent_and_detail_is_notes_only():
    import json
    show='a'*24;eid='b'*24
    def page(data):
        content=json.dumps({'props':{'pageProps':data}})
        canonical=f'<link rel="canonical" href="/episode/{eid}">' if 'episode' in data else ''
        return canonical+f'<script id="__NEXT_DATA__">{content}</script>'
    req=PublicRequest(platform='xiaoyuzhou',action='author',object_id=show)
    episode=dict(eid=eid,pid='c'*24,title='Episode',shownotes='<p>Episode notes</p>',media='private')
    def directory(*a,**kw):return page({'podcast':{'pid':show,'episodes':[episode]}})
    assert follow(req,get=directory)['status']=='failed'
    episode['pid']=show
    row=follow(req,get=directory)['items'][0]
    request=PublicRequest(**row['follow'][0])
    result=follow(request,get=lambda *a,**kw:page({'episode':episode}))
    assert result['scope']=='description_not_media' and 'private' not in str(result)
    assert result['status']=='partial' and 'transcript' in result['content_coverage']['unobserved']
    assert EvidenceAssets().fetch(result['items'][0]['version_id'])['text']=='Episode notes'


def test_topic_can_follow_video_but_site_header_is_not_description():
    topic=PublicRequest(platform='douyin',action='topic',object_id='143')
    row=follow(topic,get=lambda *a,**kw:'<a href="/video/482">title</a>')['items'][0]
    detail=PublicRequest(**row['follow'][0])
    assert detail.action=='detail' and detail.object_id=='482'
    chrome='<link rel="canonical" href="/video/482"><header><h1>抖音首页</h1></header>'
    result=follow(detail,get=lambda *a,**kw:chrome)
    assert result['status']=='failed' and not result.get('evidence_assets')
    result=follow(detail,get=lambda *a,**kw:chrome+'<div class="video-info-detail">作品文案</div>')
    assert result['scope']=='description_not_media'
    assert EvidenceAssets().fetch(result['items'][0]['version_id'])['text']=='作品文案'


def test_xhs_route_receipt_preserves_incomplete_filter_scope(monkeypatch):
    from runtime import composition as api
    monkeypatch.setattr(api,'_cached_search',lambda *a,**kw:dict(items=[{}],metadata={'requested_scope_complete':False}))
    monkeypatch.setattr(api,'_xhs_budget_state',lambda:{})
    monkeypatch.setattr(api,'_record_search_evidence',lambda *a:None)
    monkeypatch.setattr(api.registry,'runtime_identity',lambda *a:{})
    result=api.search_xiaohongshu.__wrapped__(keyword='test',search_type='image',limit=1)
    assert result['status']==result['metadata']['xhs_route_receipt']['terminal_status']=='partial'


@pytest.mark.parametrize('site,key,selector,scope',[
    ('douyin','726','video-info-detail','description_not_media'),
    ('douyin_note','727','note-detail','description_not_media'),
])
def test_public_shell_uses_single_document_and_checks_rendered_identity(site,key,selector,scope):
    class Getter:
        count=0
        mismatch=False
        def __call__(self,url,**kw):
            self.count+=1
            return '<script>document.body.innerText="..."</script>'
        def render(self,url,html,**kw):
            assert 'document.body' in html
            canonical=url+'0' if self.mismatch else url
            return f'<link rel="canonical" href="{canonical}"><div class="{selector}">正文样本</div>'
    req=PublicRequest(platform=site,action='detail',object_id=key)
    getter=Getter()
    r=follow(req,get=getter)
    assert r['status']=='partial' and r['scope']==scope and getter.count==1
    missing = r['content_coverage']['unobserved']
    assert not r['content_coverage']['request_satisfied'] and {'comments','replies'} <= set(missing)
    assert ('images' if site=='douyin_note' else 'speech') in missing
    assert r['evidence_assets'][0]['kind']=='description' and not r['end_proven']
    assert EvidenceAssets().fetch(r['items'][0]['version_id'])['text']=='正文样本'
    getter.mismatch=True
    assert follow(req,get=getter)['failure_type']=='object_identity_mismatch'


def test_challenge_after_render_is_not_a_search_hit_or_auto_retry():
    from runtime.source_follow import PublicGet
    class Getter(PublicGet):
        renders=0
        def __call__(self,url,**kw):
            self.page_url=url
            return '<div id="app"></div><noscript>JS required</noscript>'
        def render(self,url,html,**kw):
            self.renders+=1
            return '<title>验证码中间页</title><a href="/video/123">irrelevant</a>'
    g=Getter()
    req=PublicRequest(platform='douyin',action='search',query='中文/abc')
    result=follow(req,get=g)
    assert g.renders==1 and result['failure_type']=='manual_action_required'
    assert result['manual_action_required'] and not result['retryable'] and not result['items']
    assert result['page_url']=='https://www.douyin.com/search/%E4%B8%AD%E6%96%87%2Fabc'
    shell=follow(req,get=lambda *a,**kw:'<script src="app.js"></script>')
    assert shell['failure_type']=='dynamic_content_unavailable' and not shell['items']


def test_feed_only_projects_matching_objects_from_mixed_search():
    def mixed(url, **kw):
        assert '/search/all?' in url and 'type=all' in url
        return ('<a href="/discuss/123">讨论</a><a href="/feed/main/detail/abcd">杭州</a>'
                '<a href="https://other.example/feed/main/detail/xyz">杭州</a>')
    result=follow(PublicRequest(platform='nowcoder_feed',action='search',query='杭州'),get=mixed)
    assert result['scope']=='feed_links_in_general_search' and not result['end_proven']
    assert [r['object_id'] for r in result['items']]==['abcd']


def test_public_http_failure_is_not_login_or_zero_results():
    def limited(*args, **kwargs):
        raise ValueError('http_429')
    denied=follow(PublicRequest(platform='linkedin',action='search',query='work'),get=limited)
    assert denied['action']=='search' and denied['next_action']=='wait_for_platform_cooldown'
    assert not denied['end_proven'] and not denied['retryable'] and not denied['manual_action_required']


def test_douyin_search_window_does_not_prove_relevance():
    req=PublicRequest(platform='douyin',action='search',query='python')
    r=follow(req,get=lambda *a,**kw:'<a href="/video/123">unrelated</a>')
    assert r['status']=='partial' and r['scope']=='search_page_links_unverified'
    assert not r['end_proven'] and r['items'][0]['follow'][0]['object_id']=='123'


def test_natural_directory_options_keep_subtypes_and_avoid_ascii_collisions():
    from runtime.source_follow import suggested_routes
    assert set(suggested_routes('牛客校招、领英帖子、B 站'))=={
        'nowcoder_jobs','nowcoder_feed','nowcoder','linkedin','linkedin_posts','bilibili'}
    assert not suggested_routes('secondary technical')
    assert set(suggested_routes('douyin_note'))=={'douyin_note'}


def test_unexpanded_replies_and_true_zero_are_not_equivalent():
    def get(url):
        return [{'data':{'children':[{'data':{'id':'abc'}}]}},
                {'data':{'children':[{'kind':'more','data':{}}]}}]
    r=follow(PublicRequest(platform='reddit',action='replies',object_id='abc'),get=get)
    assert r['status']=='partial' and r['window']['unread_replies'] and not r['window']['zero_confirmed']
    r=follow(PublicRequest(platform='stackoverflow',action='answers',object_id='9'),get=lambda u:dict(items=[],has_more=False))
    assert r['window']['zero_confirmed']


def test_remote_vs_buffered_and_answer_followups():
    req=PublicRequest(platform='stackoverflow',action='answers',object_id='9',limit=1)
    first=follow(req,get=lambda u:dict(items=[dict(question_id=9,answer_id=i,body='ok') for i in (11,12)],has_more=True))
    assert first['window']['next']=='buffered_items'
    assert {x['action'] for x in first['items'][0]['follow']}=={'history','replies'}
    r=follow(req.model_copy(update={'cursor':first['next_cursor']}),get=lambda u:pytest.fail('buffer should not fetch'))
    assert r['window']['next']=='remote_page'


def test_bilibili_wrong_thread_is_not_evidence():
    req=PublicRequest(platform='bilibili',action='replies',object_id='123',query='456')
    r=follow(req,get=lambda u:dict(code=0,data=dict(page={},replies=[dict(root=457,oid=123)])))
    assert r['failure_type']=='reply_parent_mismatch'


@pytest.mark.parametrize('mode',['changed','service_failure','wall'])
def test_school_search_separates_new_matches_from_recommendations(mode):
    class Page:
        def __call__(self,*a,**kw):
            return ('<div class="school-job-tab-left"><div class="input-search-filter"><input></div></div>'
                    '<script>window.__INITIAL_STATE__={"app":{"a":{"jobListData":[{"id":11,"jobName":"Python"}]}}}</script>')
        def render(self,url,html,**kw):
            if mode=='wall':raise ValueError('manual_action_required')
            if mode=='service_failure':raise ValueError('school_search_service_unavailable')
            return [('https://www.nowcoder.com/jobs/detail/12','Python'),('https://other.example/jobs/detail/13','Python')]
    r=follow(PublicRequest(platform='nowcoder_jobs',action='search',query='python'),get=Page())
    if mode=='wall':
        assert r['failure_type']=='manual_action_required' and not r['items']
        return
    assert r['status']=='partial' and not r['end_proven']
    assert r['site_search']['visible_matches']==(mode=='changed')
    assert [x['object_id'] for x in r['items']]==(['12'] if mode=='changed' else ['11'])
    if mode=='service_failure':assert r['site_search']['gap']=='school_search_service_unavailable'
