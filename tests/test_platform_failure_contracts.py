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
