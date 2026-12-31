from bs4 import BeautifulSoup
import pytest


def test_paper_id_selects_same_version_only():
    from academic_providers.models import AcademicWork
    from academic_providers.relevance import select_fulltext_candidates as pick
    paper = AcademicWork('Attention Is All You Need', 'https://arxiv.org/abs/1706.03762v7', doi='10.1234/Foo')
    assert pick('1706.03762', [paper]) == [paper]
    assert pick('https://doi.org/10.1234/foo', [paper]) == [paper]
    assert not pick('1706.03762v6', [paper], min_score=0)


def test_xhs_budget_preserves_explicit_limits():
    from runtime.xhs_opencli import _read_options, _normalize_comments
    options = _read_options({'xhs': {'comment_limit':3, 'comment_budget':5},
                             'comments': {'root_limit':20, 'total_limit':100, 'reply_limit':0}})
    assert (options['comment_limit'], options['comment_budget']) == (3, 5)
    data = {'comments': [{'native_comment_id': i} for i in (1,1,2,3,4)] + [{'is_reply':True,'root_index':0}]}
    _normalize_comments(data, options)
    assert [row['comment_id'] for row in data['comments']] == ['1', '2', '3']
    assert _read_options({'comments': {'root_limit':51, 'total_limit':301}})['comment_budget'] == 301


@pytest.mark.parametrize('html,expected', [
    ('<div id="js_content">public</div><div id="verify" hidden></div>', 'article'),
    ('<div style="visibility:hidden"><div id="js_content">hidden</div></div>', 'article_structure_unrecognized'),
    ('<div class="weui-msg">访问过于频繁</div>', 'rate_limited'),
    ('<div id="js_content">请输入验证码</div>', 'article'),
])
def test_article_state(html, expected):
    from collectors.platform.wechat import page_state
    assert page_state(BeautifulSoup(html, 'lxml'), 'https://mp.weixin.qq.com/s/fixture') == expected


def test_youtube_resume_pending_child_before_next_root(monkeypatch):
    from collectors.platform import youtube
    monkeypatch.setattr(youtube, 'youtube_api_key', lambda: 'fixture')
    calls = []
    def fetch(endpoint, params):
        token = params.get('pageToken')
        calls.append((endpoint,token))
        if endpoint == 'commentThreads':
            return {'items':[{'snippet':{'topLevelComment':{'id':'r'}, 'totalReplyCount':2}}]}
        return {'items':[{'id':'c1'}], 'nextPageToken':'more'} if token is None else {'items':[{'id':'c2'}]}
    monkeypatch.setattr(youtube, '_youtube_get', fetch)
    first = youtube.collect_comments('video', options={'reply_limit':1})
    cursor = first['comments_metadata']['continuation']
    assert [r['comment_id'] for r in first['comments']] == ['r','c1']
    with pytest.raises(ValueError, match='target_mismatch'):
        youtube.collect_comments('other',options={'youtube_continue':cursor})
    second = youtube.collect_comments('video',options={'youtube_continue':cursor})
    assert [r['comment_id'] for r in second['comments']] == ['c2']
    assert calls == [('commentThreads',None),('comments',None),('comments','more')]
    assert not second['comments_metadata']['continuation']


def test_window_progress_deduplicates_and_stops_at_repeated_cursor(tmp_path, monkeypatch):
    from runtime.operation_checkpoint import collect_windows
    monkeypatch.setattr('runtime.paths.runtime_state_dir', lambda: tmp_path)
    calls = []
    def fetch(page):
        calls.append(page)
        urls = {1:['a','b'],2:[],3:['b','c']}[page]
        return {'items':[{'url':x} for x in urls],'next_page':min(3,page+1)}
    args = dict(target=4,start=1,cursor_key='next_page',scope={'task':'fixture','query':'one'})
    result = collect_windows(fetch, **args)
    assert result['metadata']['stop_reason'] == 'cursor_not_advanced'
    assert result['status'] == 'partial' and result['total'] == 3
    assert collect_windows(fetch, **args)['collection_reused']
    assert calls == [1,2,3]


def test_late_candidates_obey_detail_selection(monkeypatch, tmp_path):
    from concurrent.futures import Future
    from runtime.research_index import ResearchIndex
    from search_providers.models import WebSearchRequest, SearchProviderResult
    from search_providers.service import _retain_late_future
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    collected = []
    monkeypatch.setattr(ResearchIndex, 'candidates', lambda self, task, rows,*a,**kw: collected.extend(rows))
    monkeypatch.setattr('runtime.tool_trace.current_tool_trace',lambda:{'research_task_id':'task'})
    future = Future()
    _retain_late_future(future,WebSearchRequest('jobs',options={'include_domains':['zhipin.com'],'candidates_only':True}))
    future.set_result(('sample',[SearchProviderResult('list','https://www.zhipin.com/zhaopin/abc/'),
                                 SearchProviderResult('job','https://www.zhipin.com/job_detail/abc.html')],None))
    assert [r['title'] for r in collected] == ['job']


def test_liepin_uses_only_job_body(monkeypatch):
    from types import SimpleNamespace
    from collectors.platform import liepin
    url = 'https://www.liepin.com/job/123456789.shtml'
    body = '岗位职责 设计模型效果评估流程，追踪数据和迭代产品。任职要求 熟悉原型设计，有用户研究经验。' * 6
    raw = SimpleNamespace(url=url,status_code=200,text=f'<h1>产品经理</h1><div class="job-description">{body}</div><aside>猜你喜欢 80-100k</aside>')
    monkeypatch.setattr('generic_web.url_policy.guarded_fetch',lambda *args,**kw:raw)
    assert liepin._static_liepin_detail(url)['jd'] == body
    raw.text = f'<div>{body} 猜你喜欢 80-100k</div>'
    assert liepin._static_liepin_detail(url) is None


def test_wechat_resume_never_reopens_navigation(monkeypatch,tmp_path):
    from types import SimpleNamespace
    from detail_strategies import wechat as strategy
    from collectors.platform import wechat
    monkeypatch.setattr('runtime.paths.runtime_state_dir', lambda:tmp_path)
    request = SimpleNamespace(url='https://mp.weixin.qq.com/s/ABC', options={}, task_scope_id='task')
    calls = []
    def initial(*a,**kw):
        calls.append('initial')
        return wechat.failure('anti_bot_verification',transport_metadata={'work_session':'same', 'retained_for_interaction':True})
    def resume(url,resume_work):
        calls.append(resume_work)
        return {'body_verified':True,'body_complete':True,'content':'body'}
    monkeypatch.setattr(wechat,'collect_article',initial)
    monkeypatch.setattr(wechat,'collect_opencli',resume)
    assert strategy._read_article(request,{})['manual_action_required']
    assert strategy._read_article(request,{})['body_verified']
    assert strategy._read_article(request,{})['collection_reused']
    assert calls==['initial','same']


def test_academic_follows_only_confirmed_positions_and_preserves_overflow(monkeypatch):
    import time
    from academic_providers.service import _search_provider
    from academic_providers.models import AcademicSearchRequest, AcademicWork
    from academic_providers.chinese_open_access import OpenAccessResults
    from search_providers.constraints import prepare_request
    from search_providers.models import WebSearchRequest
    assert prepare_request(WebSearchRequest('birds',limit=60)).limit==60
    calls=[]
    class Provider:
        def search(self, request):
            start=request.options.get('source_offset',0)
            calls.append((start,request.limit))
            batch=OpenAccessResults([AcademicWork(str(i),'https://example.com/'+str(i))
                                     for i in range(start,start+request.limit)],[])
            batch.continuation={'source_offset':start+request.limit}
            return batch
    monkeypatch.setattr('academic_providers.service._rate_limit',lambda name:None)
    result=_search_provider(Provider(),'arxiv',AcademicSearchRequest('birds',limit=21,provider='arxiv'),time.monotonic(),10)
    assert calls==[(0,20),(20,20)] and result[20].title=='20'
    assert result.continuation=={'source_offset':40}


def test_wechat_hidden_article_and_hidden_fragment_never_enter_body():
    from collectors.platform.wechat import parse_html
    raw='<div id="js_content" hidden>wrong</div><h1 id="activity-name">name</h1>'
    raw+='<div id="js_content"><p>'+('visible words ' * 20)+'</p><div style="display:none">wrong</div></div>'
    result=parse_html(raw,'https://mp.weixin.qq.com/s/ABC')
    assert 'visible words' in result['content'] and 'wrong' not in result['content']


def test_youtube_replay_overflow_page_without_skips(monkeypatch):
    from collectors.platform import youtube
    monkeypatch.setattr(youtube,'youtube_api_key',lambda:'fixture')
    monkeypatch.setattr(youtube,'_youtube_get',lambda *a:{'items':[
        {'snippet':{'topLevelComment':{'id':str(i)}}} for i in [1,1,2]]})
    result=youtube.collect_comments('video',options={'root_limit':1})
    cursor=result['comments_metadata']['continuation']
    result=youtube.collect_comments('video',options={'root_limit':1,'youtube_continue':cursor})
    assert [r['comment_id'] for r in result['comments']]==['2']
    assert result['comments_metadata']['continuation'] is None


@pytest.mark.parametrize('incomplete',[False,True])
def test_streamed_video_requires_declared_length_and_atomic_publication(tmp_path,monkeypatch,incomplete):
    import httpx
    from urllib.parse import urlsplit
    from generic_web import url_policy
    from runtime.media_acquisition import acquire_http_asset
    from runtime.storage_lifecycle import StorageLeases
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    monkeypatch.setattr(StorageLeases,'acquire',lambda *args:None)
    from contextlib import nullcontext
    monkeypatch.setattr('runtime.resource_concurrency.acquire_resource',lambda *a,**kw:nullcontext({}))
    monkeypatch.setattr('runtime.proxy_config.httpx_options',lambda *a,**kw:{})
    monkeypatch.setattr(url_policy,'public_addresses',lambda url:(urlsplit(url),'example.org',['93.184.216.34']))
    data=b'1234ftyp'+b'0'*70000
    transport=httpx.MockTransport(lambda req:httpx.Response(200,content=data,
        headers={'Content-Length':str(len(data)+int(incomplete))}))
    client=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kwargs:client(transport=transport))
    folder=tmp_path/'video'
    if incomplete:
        with pytest.raises(url_policy.URLPolicyError,match='incomplete_media_transfer'):
            acquire_http_asset('video','https://example.org/movie',folder)
        assert not list(folder.glob('*.mp4'))
    else:
        result=acquire_http_asset('video','https://example.org/movie',folder)
        assert result['streamed'] and result['bytes']==len(data)
    assert not list(folder.glob('*.pending'))
