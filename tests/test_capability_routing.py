import json

import httpx
import pytest

from kr_core.models import PlatformCapability
from runtime.capability_routing import normalize_depth, route_for_capability


def test_unknown_depth_cannot_become_successful_discovery():
    cap = PlatformCapability('demo', depths=['discovery', 'invented'])
    assert normalize_depth('image_text') == 'ocr'
    for key in ('', 'invented', 'comments'):
        assert route_for_capability('demo', cap, key).status == 'unsupported'


def test_web_document_ocr_keeps_unsupported_comments_separate():
    from runtime.capability_routing import detail_plan
    plan = detail_plan('web', {'document': {'include_ocr': True}, 'include_comments': True})
    assert plan['routes'] == {'body': 'public_http', 'ocr': 'requested_page_ocr', 'comments': 'none'}
    assert plan['unsupported'] == ['comments']


def test_summary_and_detail_dispatch_keep_independent_channels(monkeypatch):
    from runtime import composition
    from use_cases import content_detail
    routes = composition.get_capabilities()['read_routes']['platforms']
    assert routes['BOSS直聘']['discovery'] == 'opencli'
    assert routes['猎聘']['body'] == 'public_http_then_browser_link'
    assert routes['微信']['body'] == 'public_http_then_bound_opencli'
    assert 'body' not in routes['B站'] and routes['B站']['ocr']
    requests = []
    def submit(request, **kwargs):
        requests.append(request)
        return {'task_id': 'test'}, {'status': 'running'}
    monkeypatch.setattr(content_detail, 'submit_detail_task', submit)
    result = content_detail.request_content_detail('https://www.youtube.com/watch?v=abcdefghijk',
        infer_platform=lambda _: 'YouTube', execute_sync=lambda _: pytest.fail('needs durable task'),
        include_comments=True, include_transcript=True, include_ocr=True, youtube_browser_fallback=False)
    plan = result['capability_route']
    assert set(plan['routes']) == {'detail', 'comments', 'transcript', 'ocr'}
    assert 'browser' not in plan['routes']['transcript']
    assert plan['status'] == 'planned' and requests[0].options['capability_route'] == plan


@pytest.mark.parametrize('ecology,domain', [('xiaohongshu_experience_ecology', 'xiaohongshu.com'),
                                          ('career_recruitment_ecology', 'zhipin.com')])
def test_worker_discovery_is_domain_scoped_without_browser(monkeypatch, ecology, domain):
    from runtime import composition, research_index
    from types import SimpleNamespace
    rows, sent = [], []
    monkeypatch.setattr(research_index, 'ResearchIndex', lambda: SimpleNamespace(query=lambda *a, **k: rows.append(k)))
    monkeypatch.setattr(composition, 'kr_web_search', lambda **kw: sent.append(kw) or {'items': []})
    result = composition.execute_research_query({'research_task_id': 'test', 'limit': 2, 'family': {
        'source_ecology': ecology, 'family_id': 'id', 'query': '杭州游戏', 'language': 'zh'}})
    assert len(sent) == 1 and domain in sent[0]['include_domains'] and domain in sent[0]['query']
    assert not result['platform_read'] and not sent[0]['include_raw_content']
    assert rows[-1]['result']['discovery_scope'] == 'public_index_candidates_only'


def test_public_job_uses_primary_entity_and_drops_tokens(monkeypatch):
    from collectors.platform import boss
    from kr_core.evidence_coverage import salary_observation
    from runtime import recruitment_governance as gate
    url = 'https://www.zhipin.com/job_detail/one.html'
    job = {'@type': 'JobPosting', 'url': url, 'title': '产品经理', 'hiringOrganization': {'name': '示例'},
           'description': '岗位职责：负责产品设计，熟悉开发流程。' * 12,
           'baseSalary': {'currency': 'CNY', 'value': {'value': 10000, 'unitText': 'MONTH'}}}
    def fetch(target, **kwargs):
        assert target == url and not kwargs['follow_redirects']
        return httpx.Response(200, request=httpx.Request('GET', target),
                              text='<script type="application/ld+json">' + json.dumps(job) + '</script>')
    monkeypatch.setattr('generic_web.url_policy.guarded_fetch', fetch)
    monkeypatch.setattr(gate, 'execute_operation', lambda p, op, fn, **kw: fn())
    monkeypatch.setattr(gate, 'execute_browser_operation', lambda *a: pytest.fail('unexpected browser'))
    assert boss._public_job(url + '?securityId=private') is None
    result = boss.detail(url + '?utm_source=private')
    assert salary_observation(result)['source'] == 'primary_jsonld'
    assert result['metadata']['transport'] == 'http' and 'private' not in str(result)
    job['url'] += 'different'
    assert boss._public_job(url) is None
    monkeypatch.setattr('generic_web.url_policy.guarded_fetch', lambda *a, **kw: httpx.Response(403))
    assert boss.detail(url)['failure_type'] == 'access_forbidden'
    monkeypatch.setattr('generic_web.url_policy.guarded_fetch', lambda *a, **kw: httpx.Response(403, text='请完成安全验证'))
    assert boss.detail(url)['failure_type'] == 'anti_bot_verification'


@pytest.mark.parametrize('gap,expected', [('empty_detail', 1), ('authentication_required', 0),
                                            ('anti_bot_verification', 0), ('rate_limited', 0)])
def test_wechat_only_bound_structure_supplement(monkeypatch, gap, expected):
    from types import SimpleNamespace
    from collectors.platform import wechat
    calls = []
    monkeypatch.setattr('generic_web.collect_url', lambda request: SimpleNamespace(error={'type': gap}))
    monkeypatch.setattr('runtime.opencli_bridge.connection_config', lambda: {'context_id': 'test', 'root': 'fixture'})
    monkeypatch.setattr(wechat, 'collect_opencli', lambda url: calls.append(url) or {'content': '正文'})
    url = 'https://mp.weixin.qq.com/s/test-article'
    assert wechat.collect_article(url, transport='http')['failure_type'] == gap and not calls
    result = wechat.collect_article(url, transport='auto')
    assert len(calls) == expected
    assert (result['public_attempt'] if expected else result)['failure_type'] == gap


def test_wechat_retains_public_failure_if_binding_cannot_be_read(monkeypatch):
    from types import SimpleNamespace
    from collectors.platform import wechat
    def unreadable():
        raise ValueError('invalid binding')
    monkeypatch.setattr('generic_web.collect_url', lambda request: SimpleNamespace(error={'type': 'empty_detail'}))
    monkeypatch.setattr('runtime.opencli_bridge.connection_config', unreadable)
    monkeypatch.setattr(wechat, 'collect_opencli', lambda url: pytest.fail('no binding'))
    response = wechat.collect_article('https://mp.weixin.qq.com/s/fixture', transport='auto')
    assert response['browser_supplement'] == 'binding_unreadable'
    assert response['failure_type'] == 'empty_detail'


def test_local_preference_is_not_a_credential_or_authorization(tmp_path):
    from onboarding.configuration import public_snapshot, apply_updates, public_provider_guides
    path = tmp_path / 'settings.env'
    with pytest.raises(ValueError):
        apply_updates({'KR_WEB_SEARCH_MODE':'secret-value'}, path)
    apply_updates({'KR_WEB_SEARCH_MODE':'keyless_first'}, path, provider_updates={'ddgs':{'enabled':False}})
    snap = public_snapshot(path)
    assert snap['web_search_mode'] == 'keyless_first' and 'ddgs' not in snap['search_ready_sources']
    assert all(g['key'] != 'KR_WEB_SEARCH_MODE' for g in public_provider_guides(path))
