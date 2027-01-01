"""平台失败合同：离线复现，不访问账号或正式任务。"""
import hashlib
import json

import pytest


def test_bilibili_metadata_does_not_spend_comment_page(monkeypatch):
    from collectors.platform import bilibili
    calls = []
    def get(url, **kwargs):
        calls.append(url)
        data = {'aid': 123} if url.endswith('/view') else {
            'replies': [{'rpid': 1, 'content': {'message': 'root'}}],
            'cursor': {'is_end': True}}
        return type('Response', (), {'status_code': 200, 'raise_for_status': lambda self: None,
            'json': lambda self: {'code': 0, 'data': data}})()
    monkeypatch.setattr(bilibili.httpx, 'get', get)
    result = bilibili.collect_comments('BVfixture', options={
        'root_limit': 1, 'reply_limit': 0, 'total_limit': 10, 'max_pages': 1})
    assert len(result['comments']) == 1
    assert result['comments_complete'] is True
    assert result['comments_metadata']['pages'] == 1
    assert result['comments_metadata']['metadata_requests'] == 1
    assert len(calls) == 2


def test_bilibili_comment_page_budget_still_bounds_requests(monkeypatch):
    from collectors.platform import bilibili
    calls = []
    def get(url, **kwargs):
        calls.append(url)
        data = {'aid': 123} if url.endswith('/view') else {
            'replies': [{'rpid': 1, 'content': {'message': 'root'}}],
            'cursor': {'is_end': False, 'next': 2}}
        return type('Response', (), {'status_code': 200, 'raise_for_status': lambda self: None,
            'json': lambda self: {'code': 0, 'data': data}})()
    monkeypatch.setattr(bilibili.httpx, 'get', get)
    result = bilibili.collect_comments('BVfixture', options={
        'root_limit': 2, 'reply_limit': 0, 'total_limit': 10, 'max_pages': 1})
    assert len(result['comments']) == 1 and len(calls) == 2
    assert result['comments_complete'] is False
    assert result['comments_metadata']['stop_reason'] == 'comment_page_budget'


@pytest.mark.parametrize('platform,expected', [('V2EX', 'platform_default'), ('unknown', 'unknown')])
def test_requested_sort_is_not_reported_as_observed_sort(platform, expected):
    from runtime.comments_contract import normalize_comments
    result = normalize_comments({'comments': [], 'comments_complete': True},
        platform=platform, source_url='https://example.org/t/1', options={'order': 'relevance'})
    assert result['comments_metadata']['actual_order'] == expected


@pytest.mark.parametrize('state_key', ['status','state'])
def test_failed_task_exposes_surviving_fixed_assets_before_retry(tmp_path, state_key):
    from runtime.tasks import TaskStore
    from runtime.task_service import TaskService
    store = TaskStore(str(tmp_path / 'tasks.sqlite3'))
    service = TaskService(store)
    value = {'content': 'description', 'evidence_assets': [{'version': 'fixed-transcript'}],
        'content_coverage': {'parts': {'transcript': {'status': 'complete'},
                                    'comments': {state_key: 'queued'}}}}
    artifact = {'schema': 'knowledgeradar-task-artifact/v1', 'task_id': 'partial',
        'attempt_id': 'one', 'identity': {'source': 'fixture'}, 'result': value}
    path = service.root / 'partial.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(artifact).encode()
    path.write_bytes(raw)
    store.upsert_task('partial', 'durable_content_detail', 'B站', status='failed', result_path=str(path),
        metadata={'attempt_id': 'one', 'source_identity': 'fixture',
                  'artifact_sha256': hashlib.sha256(raw).hexdigest()})
    result = service.result('partial')
    assert result['result']['content_coverage']['parts']['transcript']['status'] == 'complete'
    assert result['result']['content_coverage']['parts']['comments'][state_key] == 'failed'
    assert result['available_evidence'] == [{'version': 'fixed-transcript'}]
    assert result['next_action'].startswith('Read the available fixed evidence')
    assert path.read_bytes() == raw


def test_short_primary_job_is_not_a_login_shell():
    from collectors.platform.job_domain import job_detail_quality
    def quality(text, source='job_intro_primary'):
        return job_detail_quality(text, extraction_source=source, title='视频制作')
    body = ('岗位职责：参与短片分镜绘制、镜头设计和打光。' * 3 + '任职要求：有完整作品，能够独立交付并配合修改。' * 4)[:149]
    assert len(body)==149
    assert quality(body)['ok'] and quality(body)['quality_reason']=='short_primary_jd'
    assert not quality(body,'sidebar')['ok']
    assert not quality('登录/注册'+body)['ok']
    assert not quality('岗位职责任职要求' * 17)['ok']


def test_bili_reserves_reply_budget_and_continues(monkeypatch):
    from collectors.platform import bilibili
    calls=[]
    def get(url, params, **kw):
        calls.append(params)
        if url.endswith('/view'):
            data={'aid':123,'stat':{'reply':9}}
        elif 'root' in params:
            data={'replies':[{'rpid':3,'content':{'message':'reply'}}]}
        else:
            second = bool(params['next'])
            data={'replies':[{'rpid':2 if second else 1,'rcount':0 if second else 1}],
                  'cursor':{'is_end':second,'next':42}}
        return type('Response',(),{'status_code':200,'raise_for_status':lambda self:None,
            'json':lambda self:{'code':0,'data':data}})()
    monkeypatch.setattr(bilibili,'_routed_get',get)
    result=bilibili.collect_comments('BVfixture', options={'max_pages':2})
    meta=result['comments_metadata']
    assert [r['comment_id'] for r in result['comments']]==['1','3'] and len(calls)==3
    assert meta['platform_reported_count']==9 and not result['comments_complete']
    more=bilibili.collect_comments('BVfixture',options={'bilibili_continue':meta['continuation']})
    assert [r['comment_id'] for r in more['comments']]==['2'] and calls[-1]['next']==42
    assert more['comments_metadata']['count_discrepancy'] is True


def test_reply_resume_preserves_offset_and_does_not_mix_videos(monkeypatch):
    from collectors.platform import bilibili
    requests=[]
    def get(url,params,**kw):
        requests.append(params)
        if url.endswith('/view'):
            data={'aid':1,'stat':{'reply':4}}
        elif 'root' in params:
            data={'replies':[{'rpid':i} for i in (2,3,4)]}
        else:
            data={'replies':[{'rpid':1,'rcount':3}],'cursor':{'is_end':True}}
        return type('Response',(),{'status_code':200,'raise_for_status':lambda self:None,
            'json':lambda self:{'code':0,'data':data}})()
    monkeypatch.setattr(bilibili,'_routed_get',get)
    result=bilibili.collect_comments('BVfixture', options={'total_limit':2})
    next_window={'bilibili_continue':result['comments_metadata']['continuation']}
    assert [r['comment_id'] for r in result['comments']]==['1','2']
    with pytest.raises(ValueError,match='cursor_target_mismatch'):
        bilibili.collect_comments('BVother',options=next_window)
    assert len(requests)==3
    more=bilibili.collect_comments('BVfixture',options=next_window)
    assert [r['comment_id'] for r in more['comments']]==['3','4']
    assert not more['comments_metadata']['count_discrepancy'] and not more['comments_exhausted']


# Minimal, de-identified response shapes from the 2026-12-30 comparisons.
@pytest.mark.parametrize('order',['time','relevance'])
def test_pinned_thread_duplicate_across_pages_and_bounded_resume(monkeypatch,order):
    from collectors.platform import bilibili
    pin={'rpid':9,'rcount':1,'content':{'message':'pinned'}}
    def get(url,params,**kw):
        if url.endswith('/view'):
            data={'aid':1,'stat':{'reply':4}}
        elif 'root' in params:
            assert str(params['root'])=='9'
            data={'replies':[{'rpid':10,'parent':9}]}
        else:
            second=bool(params['next'])
            data={'top_replies':[pin], 'replies':([pin,{'rpid':2}] if second else [{'rpid':1}]),
                  'cursor':{'is_end':second,'next':42}}
        return type('Response',(),{'status_code':200,'raise_for_status':lambda self:None,
                                    'json':lambda self:{'code':0,'data':data}})()
    monkeypatch.setattr(bilibili,'_routed_get',get)
    whole=bilibili.collect_comments('BVfixture',options={'order':order})
    assert [r['comment_id'] for r in whole['comments']]==['9','1','2','10']
    assert whole['comments'][0]['is_pinned'] and whole['comments'][-1]['root_comment_id']=='9'
    assert whole['comments_exhausted']
    opts={'order':order,'total_limit':1,'root_limit':1}
    ids=[]
    for _ in range(5):
        part=bilibili.collect_comments('BVfixture',options=opts)
        assert len(part['comments'])<=1
        ids.extend(r['comment_id'] for r in part['comments'])
        opts['bilibili_continue']=part['comments_metadata']['continuation']
        if not opts['bilibili_continue']:break
    assert sorted(ids)==['1','10','2','9'] and not opts['bilibili_continue']


def test_boss_distinguishes_short_body_from_empty_and_login():
    from collectors.platform.boss import _map_response
    from detail_strategies.recruitment import _normalize_recruitment_detail
    for body,ok in [('负责订单、仓储与采购协同，使用 Excel 制作供应链报表。',True),
                    ('扫码登录后查看完整职位',False),('加载中...',False),('',False)]:
        data=dict(title='供应链实习生',company='示例',salary='180-230元/天',content=body,content_source='job_intro_primary')
        result=_normalize_recruitment_detail('BOSS直聘','fixture',_map_response({'ok':True,'data':data},operation='detail'))
        assert (result['status']=='ok') is ok
        if ok:
            assert result['content']==body and result['detail_quality']['coverage']=='limited'
            assert not result['requirements_complete'] and result['salary_claim_allowed']


def test_hangzhou_does_not_include_shanghai_jobs_at_hangzhou_companies(monkeypatch):
    from collectors.platform import boss
    data={'query':'AI','items':[dict(id=key,city=city,company=co,title='AI',url=f'https://www.zhipin.com/job_detail/{key}.html?ka={i}')
        for i,(key,city,co) in enumerate([('A','杭州','甲'),('A','杭州','甲'),('B','上海','杭州某科技'),('C','杭州','上海某科技'),('D','上海','乙')])]}
    class Site:
        def invoke(self,*a,**kw):return {'ok':True,'data':data}
    monkeypatch.setattr(boss,'_site',Site)
    result=boss._search('AI','杭州')
    assert [r['id'] for r in result['items']]==['A','C']
    assert result['total']==2


from runtime.platform_diagnostics import operation_observation, operation_routes


def test_search_partial_result_is_local_to_its_operation():
    obs=operation_observation("search_bilibili", {}, {"status":"partial", "items":[{"id":"BV1"}], "metadata":{"complete":False}})
    assert obs == {"platform":"bilibili", "scope":"this_result_only", "states":{"search":"partial", "detail":"unobserved", "comments":"unobserved", "transcript":"unobserved"}}


def test_detail_partial_body_and_empty_comments_do_not_poison_transcript():
    result={"platform":"B站", "content":"body", "body_complete":False, "comments_empty_confirmed":True,
            "content_coverage":{"parts":{"content":{"state":"complete", "coverage":"partial"}}}}
    obs=operation_observation("get_content_detail", {}, result)
    assert obs["states"]["detail"] == "partial"
    assert obs["states"]["comments"] == "empty"
    assert obs["states"]["transcript"] == "unobserved"


def test_interaction_and_unknown_outcome_are_not_retryable_success():
    wait=operation_observation("search_xiaohongshu", {}, {"status":"waiting_for_user", "manual_action_required":True})
    unknown=operation_observation("search_youtube", {}, {"status":"failed", "failure_type":"COMMAND_RESULT_UNKNOWN"})
    assert wait["states"]["search"] == "needs_interaction"
    assert unknown["states"]["search"] == "unknown_outcome"


def test_declared_routes_are_read_only_capabilities_and_scoped_to_search():
    assert operation_routes("search_xiaohongshu") == {"xiaohongshu":{"search":["opencli_visible_cards", "public_index_candidates"]}}
    assert operation_routes()["xiaohongshu"]["detail"] == ["opencli_note"]
    assert operation_routes()["xiaohongshu"]["comments"] == ["opencli_thread"]
    assert operation_routes()["wechat"]["detail"] == ["article_http", "explicit_opencli"]


def test_empty_and_sibling_results_keep_independent_scopes():
    empty=operation_observation("search_wechat_articles", {}, {"status":"empty"})
    partial=operation_observation("search_bilibili", {}, {"status":"partial", "items":[{}]})
    assert empty["states"]["search"] == "empty"
    assert empty["platform"] == "wechat"
    assert partial["platform"] == "bilibili"
    assert partial["states"]["transcript"] == "unobserved"


def test_application_result_and_capability_catalog_expose_scoped_contracts():
    from pydantic import BaseModel, TypeAdapter
    from runtime import application, composition

    class Args(BaseModel):
        pass

    op=application.Operation("search_bilibili", lambda: {"status":"partial", "items":[{"id":"BV1"}]},
        Args, TypeAdapter(dict), "search", True, "test")
    result=application.invoke("search_bilibili", {}, operation=op)
    assert result["platform_operations"]["states"]["search"] == "partial"
    capabilities=composition.get_capabilities(summary=True, tool_name="search_xiaohongshu")
    assert capabilities["platform_routes"] == {"xiaohongshu":{"search":["opencli_visible_cards", "public_index_candidates"]}}
    assert capabilities["platform_routes_scope"] == "declared_routes_not_live_probes"


def test_catalog_diagnostics_distinguish_unconfirmed_from_empty():
    args={'request':{'platform':'reddit','action':'replies'}}
    obs=operation_observation('search_public_catalog',args,dict(status='ok',items=[]))
    assert obs['states']=={'replies':'unconfirmed'}
    assert operation_observation('search_public_catalog',args,dict(status='partial'))['states']=={'replies':'partial'}
    assert {'liepin','v2ex'}<=operation_routes('search_recruitment').keys()
