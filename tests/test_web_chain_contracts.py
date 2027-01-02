"""网页重构关键合同：真实算法、隔离配置与有界网络替身，不调用账号。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import threading
import time

import httpx
import pytest

from runtime.search_configuration import current_configuration, configuration_scope, sending_provider, check_search_send
from onboarding.configuration import apply_updates, public_provider_guides
from search_providers.models import WebSearchRequest, SearchProviderResult


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch, tmp_path):
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH',str(tmp_path/'runtime.env'))
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path/'state'))
    monkeypatch.setenv('KR_LOG_DIR',str(tmp_path/'logs'))
    monkeypatch.setenv('KR_HOST_SEARCH_CARD_DIR',str(tmp_path/'host'))
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS','')
    monkeypatch.setenv('KR_SEARCH_POLICY','{}')
    for name in ('ANYSEARCH_API_KEY','ANYSEARCH_SEARCH_ENDPOINT','TAVILY_API_KEY','BRAVE_SEARCH_API_KEY','EXA_API_KEY','SEARXNG_BASE_URL'):
        monkeypatch.delenv(name,raising=False)
    from generic_web.acquisition import _RESPONSES, _PARSED
    _RESPONSES.clear(); _PARSED.clear()
    monkeypatch.setenv('KR_EVIDENCE_ROOT',str(tmp_path/'assets'))
    monkeypatch.delenv('DDGS_BACKENDS', raising=False)


@pytest.fixture(autouse=True)
def isolated_breaker(monkeypatch, tmp_path):
    from runtime import degradation
    monkeypatch.setattr(degradation, '_DEFAULT_POLICY', degradation.DegradationPolicy(
        str(tmp_path/'breaker.sqlite3'), str(tmp_path/'events.jsonl')))


def test_pinned_ddgs_default_is_supported_and_preserves_real_upstream(monkeypatch):
    from ddgs.engines import ENGINES
    from search_providers.providers import DdgsSearchProvider
    calls=[]
    def search(self, query, **kw):
        calls.append((self.name, query, kw))
        return [{'title':'说明','href':'https://example.org/a','body':'正文线索'}]
    monkeypatch.setattr(ENGINES['text']['duckduckgo'],'search',search)
    rows=DdgsSearchProvider().search(WebSearchRequest('说明',language='zh'))
    assert calls[0][0]=='duckduckgo' and calls[0][2]['region']=='cn-zh'
    assert rows[0].raw['discovery_backend']=='duckduckgo' and rows[0].raw['upstream_engine']=='bing'
    from search_providers.providers import SearchProviderError
    with pytest.raises(SearchProviderError):
        DdgsSearchProvider().search(WebSearchRequest('q',options={'ddgs_backend':'auto'}))
    assert len(calls)==1


def test_http_pool_never_retains_cookie_or_authentication(monkeypatch):
    from search_providers import http_client as module
    module.close_shared_clients()
    monkeypatch.setattr('runtime.proxy_config.httpx_options',lambda *a,**k:{'proxy':None,'trust_env':False})
    received=[]
    def respond(req):
        received.append(dict(req.headers))
        return httpx.Response(200,json={'ok':True},headers={'set-cookie':'identity=secret; Path=/'})
    original=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(respond),**kw))
    module.request_json('GET','https://example.org/a',timeout=1,headers={'Authorization':'first'})
    module.request_json('GET','https://example.org/b',timeout=2,headers={'Authorization':'second'})
    assert received[0]['authorization']=='first' and received[1]['authorization']=='second'
    assert all('cookie' not in row for row in received)
    assert module.shared_client_summary()['client_count']==1
    module.close_shared_clients()


def test_http_revalidation_cannot_bypass_smaller_document_budget():
    from generic_web.acquisition import fetch
    from generic_web.models import GenericWebRequest
    from generic_web.url_policy import URLPolicyError
    req=GenericWebRequest('https://example.org/file',max_bytes=100,deadline_at=time.monotonic()+20)
    def initial(url,**kw):
        return httpx.Response(200,headers={'etag':'one','cache-control':'no-cache'},content=b'12345',request=httpx.Request('GET',url))
    fetch(req,{},initial)
    def revalidate(url,**kw):
        return httpx.Response(304,request=httpx.Request('GET',url))
    with pytest.raises(URLPolicyError):
        fetch(replace(req,max_bytes=2),{},revalidate)


def test_anonymous_get_retries_connection_setup_once_but_never_http_refusal():
    from generic_web.acquisition import fetch
    from generic_web.models import GenericWebRequest
    request=GenericWebRequest('https://example.org/plain',deadline_at=time.monotonic()+10)
    seen=[]
    def temporary(url,**kw):
        seen.append(1)
        if len(seen)==1:raise httpx.ConnectError('TLS connection setup')
        return httpx.Response(200,content=b'data',request=httpx.Request('GET',url))
    result=fetch(request,{},temporary)
    assert seen==[1,1] and result.extensions['acquisition_fetch_count']==2
    seen.clear()
    def refused(url,**kw):
        seen.append(1)
        return httpx.Response(403,request=httpx.Request('GET',url))
    assert fetch(request,{},refused).status_code==403 and len(seen)==1


def test_web_pdf_uses_common_processor_and_keeps_actual_ocr_method(monkeypatch):
    from generic_web.collector import collect_url
    from generic_web.models import GenericWebRequest
    from generic_web import collector
    monkeypatch.setattr(collector,'public_addresses',lambda *a,**kw:None)
    monkeypatch.setattr(collector,'guarded_fetch',lambda url,**kw:httpx.Response(200,
        content=b'%PDF-fixture',headers={'content-type':'application/octet-stream'},request=httpx.Request('GET',url)))
    calls=[]
    def process(data,**kw):
        calls.append(data)
        return {'text':'Selected\nScanned','document_blocks':[{'page':1,'text':'Selected'},{'page':2,'text':'Scanned'}],
                'coverage':'complete_text_and_ocr','processing_method':'pypdf+page_ocr','ocr_status':'complete'}
    monkeypatch.setattr('runtime.pdf_text.process_pdf',process)
    result=collect_url(GenericWebRequest('https://example.org/file',use_jina=False))
    assert not result.error and calls==[b'%PDF-fixture']
    assert result.metadata['processing_method']=='pypdf+page_ocr'


def test_web_search_mode_is_public_and_configurable():
    from onboarding.configuration import public_snapshot
    assert public_snapshot()["web_search_mode"] == "auto"
    apply_updates({"KR_WEB_SEARCH_MODE": "keyless_first"})
    assert public_snapshot()["web_search_mode"] == "keyless_first"

def test_public_configuration_matches_effective_process_and_file_tombstone(monkeypatch):
    from onboarding.configuration import public_snapshot
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','process-secret')
    assert next(x for x in public_snapshot()['fields'] if x['provider_id']=='brave')['configured']
    apply_updates({},delete_keys=['BRAVE_SEARCH_API_KEY'])
    snapshot=public_snapshot()
    assert not next(x for x in snapshot['fields'] if x['provider_id']=='brave')['configured']
    assert 'process-secret' not in json.dumps(snapshot)


def test_readiness_requires_enabled_route_and_supports_keyless_library():
    from onboarding.configuration import public_snapshot
    from onboarding.product_status import capability_packs
    apply_updates({'BRAVE_SEARCH_API_KEY':'test-key'})
    assert next(x for x in capability_packs(public_snapshot()) if x['id']=='core_web')['status']=='ready'
    apply_updates({},provider_updates={'ddgs':{'enabled':False,'authorized':False}})
    assert next(x for x in capability_packs(public_snapshot()) if x['id']=='core_web')['status']=='needs_setup'
    assert public_snapshot()['search_health']=='not_probed'


def test_pdf_expansion_budget_and_mixed_text_coverage(monkeypatch):
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    from runtime import pdf_text
    writer=PdfWriter()
    page=writer.add_blank_page(100,100)
    stream=DecodedStreamObject();stream.set_data(b' '*100)
    page[NameObject('/Contents')]=stream
    out=BytesIO();writer.write(out)
    monkeypatch.setattr(pdf_text,'MAX_EXPANDED_CONTENT_BYTES',64)
    with pytest.raises(ValueError,match='document_expansion_budget_exceeded'):
        pdf_text.extract_pdf_text(out.getvalue())
    monkeypatch.setattr(pdf_text,'MAX_EXPANDED_CONTENT_BYTES',200)
    result=pdf_text.extract_pdf_text(out.getvalue())
    assert result['coverage']=='partial' and result['empty_pages']==[1]


def test_evidence_asset_receipt_keeps_pdf_coverage():
    from kr_core.evidence_store import EvidenceStore
    from kr_core.evidence_assets import EvidenceAssets
    detail={'content':'已抽取原文','metadata':{'coverage':'complete_selectable_text'}}
    EvidenceStore().record_detail(platform='web',url='https://example.org/a.pdf',response=detail)
    ref=detail['evidence_assets'][0]
    assert ref['coverage']==detail['content_coverage']['parts']['content']['coverage']=='complete_selectable_text'
    assert EvidenceAssets().fetch(ref['version_id'])['text']=='已抽取原文'


def test_academic_reader_never_converts_cancellation_to_fulltext_unavailable(monkeypatch):
    from academic_providers import fulltext
    from runtime.execution_context import ExecutionStopped
    class Reader:
        def verify_article_fulltext(self,url):raise ExecutionStopped('execution_superseded_or_cancelled')
    monkeypatch.setattr(fulltext,'provider_supports_direct_read',lambda *a,**kw:True)
    monkeypatch.setattr(fulltext,'instantiate_academic_providers',lambda *a,**kw:{'fixture':Reader()})
    with pytest.raises(ExecutionStopped):
        fulltext.extract_academic_fulltext('fixture','https://example.org',profiles={'fixture':None})


def test_one_dynamic_request_timeout_keeps_shared_browser_usable(monkeypatch):
    import asyncio
    from contextlib import nullcontext
    from generic_web import browser_runtime as module
    module.close()
    # 本例验证取消/复用，不把跨进程租约的磁盘耗时当成1秒浏览器SLA。
    # 真实租约的互斥、释放与进程身份由test_resource_concurrency_leases覆盖。
    monkeypatch.setattr('runtime.resource_concurrency.acquire_resource', lambda *a, **kw: nullcontext())
    opened,closed,launches=[],[],[]
    entered = threading.Event()
    cancelled = threading.Event()
    class PageContext:
        def __init__(self): self.id=len(opened);opened.append(self.id)
        async def close(self): closed.append(self.id)
    class Browser:
        def is_connected(self):return True
        async def new_context(self,**kw):return PageContext()
        async def close(self):pass
    async def launch():launches.append(1);module._BROWSER=Browser()
    monkeypatch.setattr(module,'_launch_browser',launch)
    async def work(block):
        async with module.context() as (ctx,reused):
            entered.set()
            try:
                if block:
                    await asyncio.Event().wait()
                return reused
            finally:
                if block:
                    cancelled.set()
    try:
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(module.run, work(True), timeout=1)
            assert entered.wait(5), 'request did not enter its browser context'
            with pytest.raises(TimeoutError):
                pending.result(timeout=5)
        assert cancelled.wait(5), 'timed-out request did not receive cancellation'
        assert module.run(work(False),timeout=5) is True
    finally:
        module.close()
    assert len(launches)==1 and sorted(opened)==sorted(closed)


def test_save_delete_generation_and_revoke(monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','process-old-secret')
    initial = current_configuration(fresh=True)
    assert not initial.allowed('brave')
    apply_updates({'BRAVE_SEARCH_API_KEY':'new-secret'},provider_updates={'brave':{'enabled':True,'authorized':True}},expected_generation=initial.generation)
    active = current_configuration(fresh=True)
    assert active.allowed('brave') and active.values['BRAVE_SEARCH_API_KEY']=='new-secret'
    assert active.generation!=initial.generation
    with pytest.raises(ValueError,match='其他窗口'):
        apply_updates({},expected_generation=initial.generation)
    with configuration_scope(active), sending_provider('brave'):
        apply_updates({},delete_keys=['BRAVE_SEARCH_API_KEY'],provider_updates={'brave':{'enabled':False,'authorized':False}})
        with pytest.raises(PermissionError,match='revoked'):
            check_search_send()
    assert current_configuration(fresh=True).values['BRAVE_SEARCH_API_KEY']==''
    assert 'new-secret' not in json.dumps(public_provider_guides())


def test_parallel_config_saves_do_not_lose_fields():
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(apply_updates,{'BRAVE_SEARCH_API_KEY':'a'}),pool.submit(apply_updates,{'EXA_API_KEY':'b'})]
        for f in futures: f.result()
    values=current_configuration(fresh=True).values
    assert values['BRAVE_SEARCH_API_KEY']=='a' and values['EXA_API_KEY']=='b'


@pytest.mark.parametrize('policy',[{'providers':[]},{'providers':{'brave':{'enabled':'true'}}},{'connections':[{'id':'bad'}]},[]])
def test_bad_nested_policy_fails_closed(monkeypatch, policy):
    monkeypatch.setenv('KR_SEARCH_POLICY',json.dumps(policy))
    config=current_configuration(fresh=True)
    assert not any(config.allowed(x) for x in ('anysearch','brave','tavily','searxng:bad'))


def test_retired_instance_config_cannot_send_or_disable_other_sources(monkeypatch):
    connection={'id':'public-one','url':'https://search.example.com','mode':'public','enabled':True,'authorized':True}
    monkeypatch.setenv('KR_SEARCH_POLICY',json.dumps({'providers':{'searxng':{'enabled':True,'authorized':True}},'connections':[connection]}))
    active=current_configuration(fresh=True)
    assert not active.allowed('searxng:public-one') and not active.allowed('searxng')
    assert active.allowed('anysearch') and not active.policy.get('configuration_error')
    with configuration_scope(active),sending_provider('searxng:public-one'):
        with pytest.raises(PermissionError,match='revoked'):
            check_search_send()
    with pytest.raises(ValueError,match='退役'):
        apply_updates({},connections=[connection])
    from search_providers.service import _providers
    assert not any(n.startswith('searxng') for n in _providers())
    assert not any(g['id']=='searxng' for g in public_provider_guides())


@pytest.mark.parametrize('url',['http://search.example.com','https://127.0.0.1','https://u:p@example.com','https://example.com?token=x'])
def test_public_instance_rejects_private_or_sensitive_urls(url):
    from runtime.search_configuration import validate_connection_url
    with pytest.raises(ValueError): validate_connection_url(url)


def test_optional_keys_do_not_join_default_plan():
    from search_providers.planner import auto_search_plan
    apply_updates({'BRAVE_SEARCH_API_KEY':'a','EXA_API_KEY':'b'},provider_updates={
        'brave':{'enabled':True,'authorized':True},'exa':{'enabled':True,'authorized':True}})
    plan=auto_search_plan({name:{'available':True} for name in ('anysearch','brave','exa')})
    assert plan.waves==[['anysearch']]


def test_strict_unsupported_constraint_does_not_send(monkeypatch):
    from search_providers.service import _search_provider
    class Provider:
        name='anysearch'
        def search(self,request): raise AssertionError('must not send')
    _,items,error=_search_provider(WebSearchRequest('q',freshness='week',options={'require_constraints':True}),Provider())
    assert not items and error['type']=='unsupported_constraint'


def test_native_capability_does_not_verify_a_language_constraint():
    from search_providers.constraints import constraint_report
    from search_providers.models import WebSearchRequest
    request = WebSearchRequest('技术实践', language='zh')
    planned = constraint_report(request, 'anysearch')['language']
    observed = constraint_report(request, 'anysearch', sent=True)['language']
    assert planned['sent'] is None and not planned['verified']
    assert observed['sent'] == 'zh' and not observed['hard_constraint_satisfied']


def test_domain_filter_is_enforced_and_reported():
    from search_providers.constraints import filter_results, constraint_report
    request=WebSearchRequest('q',options={'include_domains':['example.com']})
    good=SearchProviderResult('good','https://sub.example.com/a')
    bad=SearchProviderResult('bad','https://example.com.evil.test/a')
    assert filter_results(request,[good,bad])==[good]
    assert constraint_report(request,'anysearch')['domains']['method']=='post_filter'
    assert constraint_report(request,'anysearch')['domains']['locally_enforceable'] is True
    checked=constraint_report(request,'anysearch',sent=True,filtered=True)['domains']
    assert checked['verified'] and checked['hard_constraint_satisfied']
    assert checked['verification_scope']=='returned_urls_only' and not checked['recall_guaranteed']


def test_strict_domains_allow_search_and_filter_without_claiming_recall(monkeypatch):
    from search_providers.service import _search_provider
    class Provider:
        name='anysearch'
        def status(self): return {}
        def available(self): return True
        def search(self,request):
            return [SearchProviderResult('ok','https://example.com/a'),SearchProviderResult('wrong','https://other.test/a')]
    request=WebSearchRequest('q',options={'include_domains':['example.com'],'require_constraints':True})
    _,items,error=_search_provider(request,Provider())
    assert not error and [x.url for x in items]==['https://example.com/a']


def test_duplicate_upstreams_do_not_multiply_ranking_votes():
    from search_providers.aggregation import aggregate_results
    a=SearchProviderResult('a','https://example.com/a',raw={'upstream_engine':'bing'})
    b=replace(a,raw={'engines':['bing']})
    one=aggregate_results({'ddgs':[a]},1)[0]
    two=aggregate_results({'ddgs':[a],'searxng:one':[b],'searxng:two':[b]},1)[0]
    assert one.raw['rank_score']==two.raw['rank_score']
    assert len(two.raw['provider_provenance'])==3


def test_one_download_even_when_local_parsers_fallback(monkeypatch):
    import generic_web.collector as collector
    calls=[]
    monkeypatch.setattr(collector,'public_addresses',lambda *a,**kw:None)
    monkeypatch.setattr(collector,'guarded_fetch',lambda url,**kw: calls.append(url) or httpx.Response(200,
        headers={'content-type':'text/html'},text='<html><title>公告</title><article><p>今晚维护。</p></article></html>',request=httpx.Request('GET',url)))
    def failed(*args,**kw): raise collector.GenericWebError('parse_failed','fixture',collector='first')
    monkeypatch.setattr(collector,'_collect_via_trafilatura',failed)
    monkeypatch.setattr(collector,'_collect_via_readability',failed)
    result=collector.collect_url(collector.GenericWebRequest(url='https://example.com/a',use_jina=False))
    assert not result.error and '今晚维护' in result.content
    assert len(calls)==1 and result.metadata['acquisition']['fetch_count']==1


def test_primary_extractor_keeps_substantive_limitations_in_lists():
    from generic_web.collector import _collect_via_trafilatura
    from generic_web.models import GenericWebRequest
    html='<html><title>WAL notes</title><body><p>'+('Transaction model explanation. '*60)+'</p><ol><li>WAL permits only one writer at a time.</li><li>Readers and a writer may run concurrently.</li></ol><p>'+('Read the limitations before deployment. '*60)+'</p></body></html>'
    request=GenericWebRequest(url='https://example.org/wal')
    artifact=(httpx.Response(200,text=html,request=httpx.Request('GET',request.url)),'text/html')
    result=_collect_via_trafilatura(request,artifact=artifact)
    assert 'WAL permits only one writer at a time.' in result.content
    assert 'Readers and a writer may run concurrently.' in result.content


@pytest.mark.parametrize('status,kind',[(401,'authentication_required'),(403,'access_forbidden'),(404,'not_found'),(429,'rate_limited'),(451,'legal_restriction')])
def test_http_terminal_errors_never_trigger_extra_readers(monkeypatch,status,kind):
    import generic_web.collector as collector
    calls=[]
    monkeypatch.setattr(collector,'public_addresses',lambda *a,**kw:None)
    monkeypatch.setattr(collector,'guarded_fetch',lambda url,**kw:calls.append(url) or httpx.Response(status,
        headers={'content-type':'text/html','retry-after':'30'},text='failure'*300,request=httpx.Request('GET',url)))
    result=collector.collect_url(collector.GenericWebRequest('https://example.com/'+str(status)))
    assert len(calls)==1 and result.error['type']==kind
    if status==429: assert result.error['retry_after']=='30'


def test_loading_shell_and_cloudflare_article_are_different(monkeypatch):
    import generic_web.collector as collector
    monkeypatch.setattr(collector,'public_addresses',lambda *a,**kw:None)
    monkeypatch.setattr(collector,'guarded_fetch',lambda url,**kw:httpx.Response(200,headers={'content-type':'text/html'},
        text='<div id="app">Loading...</div><script src="app.js"></script>',request=httpx.Request('GET',url)))
    result=collector.collect_url(collector.GenericWebRequest('https://example.com/shell',use_jina=False))
    assert result.error['type']=='requires_dynamic_render'
    assert not collector._looks_blocked('Cloudflare challenge pages can be diagnosed using these steps.')
    rendered=collector.collect_rendered_html(collector.GenericWebRequest('https://example.com'),html='<article>long failure</article>',status_code=403)
    assert rendered.error['type']=='access_forbidden'


def test_http_cache_revalidates_and_no_store_does_not_persist():
    from generic_web.acquisition import fetch, _RESPONSES
    from generic_web.models import GenericWebRequest
    request=GenericWebRequest('https://example.com/cache',deadline_at=time.monotonic()+10)
    calls=[]
    def transport(url,**kw):
        calls.append(kw['headers'])
        return httpx.Response(200 if len(calls)==1 else 304,headers={'etag':'"one"','cache-control':'no-cache'},
            content=b'body' if len(calls)==1 else b'',request=httpx.Request('GET',url))
    assert fetch(request,{},transport).content==b'body'
    assert fetch(request,{},transport).content==b'body'
    assert calls[1]['If-None-Match']=='"one"'
    def private(url,**kw): return httpx.Response(200,headers={'cache-control':'no-store'},content=b'private',request=httpx.Request('GET',url))
    fetch(request,{},private)
    assert not _RESPONSES


def test_search_cache_bounds_copy_and_one_execution_coalescing():
    from kr_core.search_cache import SearchCache
    cache=SearchCache(max_entries=2,max_bytes=10000)
    gate=threading.Event(); started=threading.Event(); calls=[]
    def work():
        calls.append(1); started.set(); assert gate.wait(3)
        return {'items':[{'title':'original'}]}
    with ThreadPoolExecutor(2) as pool:
        one=pool.submit(cache.run,'same',work)
        assert started.wait(1)
        two=pool.submit(cache.run,'same',work)
        gate.set(); a=one.result(); b=two.result()
    assert len(calls)==1
    a['items'][0]['title']='changed'
    assert b['items'][0]['title']=='original'
    cache.set('two',{'items':[]}); cache.set('three',{'items':[]})
    assert cache.summary()['entries']==2 and cache.get('same') is None


def test_host_handoff_is_fixed_idempotent_and_declared(monkeypatch,tmp_path):
    from runtime.host_search_handoff import register, submit
    from runtime.research_index import ResearchIndex
    from runtime.research_ledger import open_task
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path/'state'))
    open_task(objective='handoff',task_id='task-a',budget='balanced',considered=[])
    index=ResearchIndex(tmp_path/'index')
    batch=register('task-a','official docs',index=index)
    rows=[{'title':'Official','url':'https://example.com/docs','host_reference':'actual-host-reference'}]
    first=submit('task-a',batch['batch_id'],rows,host_tool='web.run',index=index)
    again=submit('task-a',batch['batch_id'],rows,host_tool='web.run',index=index)
    assert first==again and first['verification']=='host_declared_not_native_verified'
    assert len(index.read('task-a')['items'])==1
    assert index.read('task-a',view='host_batches')['items'][0]['status']=='projected'
    with pytest.raises(ValueError,match='conflict'):
        submit('task-a',batch['batch_id'],[{'title':'changed','url':'https://example.com/other', 'host_reference':'other-reference'}],host_tool='web.run',index=index)


def test_official_search_connector_preserves_real_tool_identity(monkeypatch,tmp_path):
    from runtime.host_search_handoff import register, submit
    from runtime.research_index import ResearchIndex
    monkeypatch.setattr('runtime.research_ledger.read_task',lambda **kw:{'status':'open'})
    index=ResearchIndex(tmp_path/'index')
    batch=register('task-official','official search',index=index)
    tool='mcp__codex_apps__search_service_web_run'
    rows=[{'title':'Official','url':'https://example.com/docs','host_reference':'actual-search-reference'}]
    first=submit('task-official',batch['batch_id'],rows,host_tool=tool,index=index)
    assert first==submit('task-official',batch['batch_id'],rows,host_tool=tool,index=index)
    saved=index.read('task-official',view='host_batches')['items'][0]
    assert saved['host_tool']==tool
    assert saved['verification']=='host_declared_not_native_verified'
    assert saved['candidates'][0]['host_reference']=='actual-search-reference'
    assert len(index.read('task-official')['items'])==1
    with pytest.raises(ValueError,match='known_host_tool'):
        submit('task-official',batch['batch_id'],rows,host_tool='arbitrary_web_run',index=index)


def test_host_empty_payload_is_not_zero_matches(monkeypatch,tmp_path):
    from runtime.host_search_handoff import register, submit
    from runtime.research_index import ResearchIndex
    monkeypatch.setattr('runtime.research_ledger.read_task',lambda **kw:{'status':'open'})
    index=ResearchIndex(tmp_path/'index')
    batch=register('task-a','official docs',index=index)
    with pytest.raises(ValueError,match='requires_explicit'):
        submit('task-a',batch['batch_id'],[],host_tool='web.run',index=index)
    result=submit('task-a',batch['batch_id'],[],host_tool='web.run',host_outcome='unavailable',index=index)
    assert result['status']=='blocked' and result['host_outcome']=='unavailable'
    assert index.read('task-a',view='host_batches')['items'][0]['status']=='blocked'
    assert not index.read('task-a')['items']
    batch=register('task-a','confirmed zero',index=index)
    assert submit('task-a',batch['batch_id'],[],host_tool='web.run',host_outcome='no_results',index=index)['status']=='recorded'


@pytest.mark.parametrize('status,kind', [(202,'upstream_pending'),(403,'access_forbidden'),(429,'rate_limited')])
def test_ddgs_keeps_suppressed_upstream_status(monkeypatch,status,kind):
    from ddgs.http_client import HttpClient
    from types import SimpleNamespace
    from search_providers.providers import DdgsSearchProvider, SearchProviderError
    calls=[]
    def respond(self,*args,**kwargs):
        calls.append(args)
        return SimpleNamespace(status_code=status, text='blocked')
    monkeypatch.setattr(HttpClient,'request',respond)
    with pytest.raises(SearchProviderError) as caught:
        DdgsSearchProvider().search(WebSearchRequest('query',language='en'))
    assert caught.value.error_type==kind and caught.value.status_code==status
    assert len(calls)==1


@pytest.mark.parametrize('status', [200, 202])
def test_ddgs_challenge_blocks_other_queries_until_expiry(monkeypatch, status):
    from ddgs.http_client import HttpClient
    from runtime import degradation
    from search_providers.service import search_web, provider_status
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS', 'ddgs')
    calls = []
    def respond(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(status, text='<form id="challenge-form"><img class="anomaly-modal__image"></form>')
        return httpx.Response(200, text='<div class="result__body"><h2>challenge-form</h2><a href="https://docs.python.org/">Docs</a></div>')
    monkeypatch.setattr(HttpClient, 'request', respond)
    req = WebSearchRequest('first', provider='ddgs', language='en')
    provider_status(force_refresh=True)
    first = search_web(req).error['details'][0]
    assert (first['type'], first['status_code']) == ('upstream_challenge', status)
    assert int(first['retry_after']) > 0
    policy = degradation.get_degradation_policy()
    monkeypatch.setattr(degradation, '_DEFAULT_POLICY', degradation.DegradationPolicy(policy.db_path, policy.event_path))
    assert not provider_status()['ddgs']['usable_for_routing']
    second = search_web(replace(req, query='second'))
    assert second.error['details'][0]['type'] == 'challenge_cooldown'
    assert second.metadata['constraint_application']['ddgs']['language']['sent'] is None
    assert len(calls) == 1
    later = degradation._now_ts() + int(first['retry_after']) + 1
    monkeypatch.setattr(degradation, '_now_ts', lambda: later)
    assert provider_status()['ddgs']['usable_for_routing']
    assert search_web(req).items[0].url == 'https://docs.python.org/'
    assert len(calls) == 2


@pytest.mark.parametrize('fault,kind', [('tls','transport_error'), ('timeout','timeout_unknown_outcome'),
    ('unknown','upstream_no_usable_results'), ('invalid_row','upstream_no_usable_results'), ('empty','empty_results')])
def test_ddgs_distinguishes_no_matches_from_unusable_response(monkeypatch, fault, kind):
    from ddgs.exceptions import DDGSException, TimeoutException
    from ddgs.http_client import HttpClient
    from search_providers.service import search_web
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS', 'ddgs')
    def respond(*args, **kwargs):
        if fault == 'tls':
            raise DDGSException('TLS handshake EOF https://private.invalid/?token=secret')
        if fault == 'timeout':
            raise TimeoutException('private')
        return httpx.Response(200, text={
            'empty':'<div class="no-results__message">No results found</div>',
            'invalid_row':'<div class="result__body"><h2>No link</h2></div>',
            'unknown':'<p>challenge-form or no-results__message</p>'}[fault])
    monkeypatch.setattr(HttpClient, 'request', respond)
    from runtime.research_index import query_outcome
    result = search_web(WebSearchRequest('q', provider='ddgs'))
    assert query_outcome(result.to_mcp_dict()) == ('ok' if fault == 'empty' else 'failed')
    err = result.error['details'][0]
    assert err['type'] == kind and 'private' not in str(err)
    if fault == 'tls':
        assert 'TLS' in err['message'] and err['status_code'] is None


def test_ddgs_concurrent_queries_share_the_challenge_pause(monkeypatch):
    from ddgs.http_client import HttpClient
    from search_providers.providers import DdgsSearchProvider, SearchProviderError
    started, release = threading.Event(), threading.Event()
    calls = []
    def respond(*args, **kwargs):
        calls.append(1)
        started.set()
        assert release.wait(3)
        return httpx.Response(202, text='<form id="challenge-form" class="anomaly-modal"></form>')
    monkeypatch.setattr(HttpClient, 'request', respond)
    def run(query):
        with pytest.raises(SearchProviderError) as caught:
            DdgsSearchProvider().search(WebSearchRequest(query))
        return caught.value.error_type
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(run, 'one')
        assert started.wait(3)
        second = pool.submit(run, 'two')
        release.set()
        assert (first.result(), second.result()) == ('upstream_challenge', 'challenge_cooldown')
    assert len(calls) == 1


@pytest.mark.parametrize('mode', ['host', 'eligible', 'denied', 'exhausted'])
def test_ddgs_auto_continues_only_with_authorized_supplements(monkeypatch, mode):
    from ddgs.http_client import HttpClient
    from search_providers import service
    from search_providers.providers import DdgsSearchProvider
    from search_providers.quota import QuotaStatus, SearchQuotaLedger
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS', 'ddgs' if mode == 'denied' else 'ddgs,tavily')
    calls = []
    def respond(*a, **kw):
        calls.append('ddgs')
        return httpx.Response(202, text='<form class="anomaly-modal" id="challenge-form"></form>')
    monkeypatch.setattr(HttpClient, 'request', respond)
    class Supplement:
        def __init__(self, name): self.name = name
        def available(self): return True
        def status(self): return {'available': True}
        def search(self, request):
            calls.append(self.name)
            return [SearchProviderResult('Docs', 'https://docs.python.org/', source_provider=self.name)]
    providers = {'ddgs': DdgsSearchProvider(), 'tavily': Supplement('tavily')}
    if mode == 'host':
        providers['host_search'] = Supplement('host_search')
    monkeypatch.setattr(service, '_providers', lambda: providers)
    service.provider_status(force_refresh=True)
    monkeypatch.setattr(SearchQuotaLedger, 'status', lambda self, name: QuotaStatus({
        'status': 'quota_exhausted' if mode == 'exhausted' else 'available'}))
    explicit = service.search_web(WebSearchRequest('first', provider='ddgs'))
    assert explicit.error['details'][0]['type'] == 'upstream_challenge' and calls == ['ddgs']
    assert explicit.error['blocked_source']['sent'] and explicit.error['blocked_source']['retry_after']
    assert '人工验证' in explicit.error['message']
    result = service.search_web(WebSearchRequest('second', limit=1))
    assert result.metadata['errors'][0]['type'] == 'challenge_cooldown'
    assert result.metadata['errors'][0]['execution_state'] == 'not_sent'
    from runtime.research_index import query_outcome
    assert 'ddgs' not in result.attempted_providers
    if mode in ('host', 'eligible'):
        assert query_outcome(result.to_mcp_dict()) == 'partial'
        assert calls == ['ddgs', 'host_search' if mode == 'host' else 'tavily']
        assert result.items and result.fallback_used
    else:
        assert calls == ['ddgs'] and not result.items
        assert not result.error['blocked_source']['sent'] and result.error['next_action']
        assert query_outcome(result.to_mcp_dict()) == 'failed'


def test_ddgs_worker_respects_permission_revoked_before_send(monkeypatch):
    from contextvars import ContextVar
    from ddgs.http_client import HttpClient
    from runtime import search_configuration
    from search_providers.providers import DdgsSearchProvider, SearchProviderError
    marker = ContextVar('worker_send_marker', default=False)
    marker.set(True)
    seen = []
    def check():
        seen.append(marker.get())
        if len(seen) > 1:
            raise PermissionError('search_provider_revoked')
    monkeypatch.setattr(search_configuration, 'check_search_send', check)
    monkeypatch.setattr(HttpClient, 'request', lambda *a, **kw: pytest.fail('revoked send'))
    with pytest.raises(SearchProviderError) as caught:
        DdgsSearchProvider().search(WebSearchRequest('query', language='en'))
    assert caught.value.error_type == 'permission_revoked'
    assert len(seen) >= 2 and all(seen)


def test_readonly_post_declaration_and_redirect_never_replay_body(monkeypatch):
    from generic_web import url_policy as policy
    endpoint='https://example.org/search'
    monkeypatch.setattr(policy,'public_addresses',lambda url,**kw:(__import__('urllib.parse',fromlist=['urlsplit']).urlsplit(url),'example.org',['93.184.216.34']))
    monkeypatch.setattr('runtime.proxy_config.httpx_options',lambda *a,**k:{'proxy':None,'trust_env':False})
    actual=httpx.Client
    sent=[]
    status=[307]
    def respond(request):
        sent.append((request.method,request.content))
        return httpx.Response(status[0],headers={'location':'/result'}) if len(sent)==1 else httpx.Response(200,text='result')
    monkeypatch.setattr(policy.httpx,'Client',lambda **kw:actual(transport=httpx.MockTransport(respond),**kw))
    declaration=policy.ReadOnlyPost(endpoint,frozenset({'q'}),redirect_to_get=True)
    with pytest.raises(policy.URLPolicyError,match='declaration_required'):
        policy.guarded_fetch(endpoint,form={'q':'test'})
    with pytest.raises(policy.URLPolicyError,match='mismatch'):
        policy.guarded_fetch(endpoint,readonly_post=declaration,form={'delete':'1'})
    with pytest.raises(policy.URLPolicyError,match='redirect_forbidden'):
        policy.guarded_fetch(endpoint,readonly_post=declaration,form={'q':'test'})
    assert len(sent)==1
    sent.clear();status[0]=303
    response=policy.guarded_fetch(endpoint,readonly_post=declaration,form={'q':'test'})
    assert response.status_code==200 and sent==[('POST',b'q=test'),('GET',b'')]


def test_expired_wave_does_not_send_and_running_work_is_reported_draining(monkeypatch):
    from search_providers.service import _run_wave
    calls=[]
    class Provider:
        name='anysearch'
        def available(self): return True
        def status(self): return {'available':True}
        def search(self,request): calls.append(1); time.sleep(.2); return []
    expired=WebSearchRequest('q',options={'_deadline':time.monotonic()-1})
    result=_run_wave(expired,{'anysearch':Provider()},['anysearch'])
    assert not calls and result[1][0]['type']=='deadline_exceeded'
    def slow(request,provider):
        time.sleep(.25)
        return provider.name, [], None
    monkeypatch.setattr('search_providers.service._search_provider',slow)
    running=replace(expired,options={'_deadline':time.monotonic()+.03})
    result=_run_wave(running,{'anysearch':Provider()},['anysearch'])
    assert result[1][0]['execution_state']=='draining'
    time.sleep(.25)


@pytest.mark.parametrize('fault,expected', [('connect','network_error'), ('deadline','network_timeout'),
                                             ('policy','restricted_url')])
def test_navigation_error_preserves_guarded_cause_without_url_or_exception(monkeypatch, fault, expected):
    from types import SimpleNamespace
    from contextlib import asynccontextmanager
    from generic_web import dynamic, browser_runtime
    from generic_web.models import GenericWebRequest
    import httpx
    target = 'https://example.org/test'
    monkeypatch.setattr(dynamic, 'public_addresses', lambda u: None)
    def fetch(*a, **kw):
        raise {'connect':httpx.ConnectError,'deadline':httpx.ReadTimeout,
               'policy':dynamic.URLPolicyError}[fault]('private failure detail')
    monkeypatch.setattr(dynamic, 'guarded_fetch', fetch)
    class Page:
        main_frame = object()
        async def route(self, pattern, callback): self.callback=callback
        async def add_init_script(self, script): pass
        async def new_page(self): return self
        async def abort(self, reason): pass
        async def goto(self, url, **kw):
            self.request = SimpleNamespace(url=url, method='GET', resource_type='document',
                is_navigation_request=lambda:True, frame=self.main_frame)
            await self.callback(self)
            raise RuntimeError('outer browser error')
    @asynccontextmanager
    async def context(): yield Page(), False
    monkeypatch.setattr(browser_runtime, 'context', context)
    result = dynamic.collect_dynamic_url(GenericWebRequest(url=target,timeout=5,use_jina=False))
    assert result.error['type']==expected and result.error['phase']=='navigation'
    assert 'private failure detail' not in str(result.error)
    assert not result.content


@pytest.mark.parametrize('source', ['anysearch', 'tavily', 'brave', 'exa'])
@pytest.mark.parametrize('case,expected', [
    ('missing','upstream_parse_error'), ('null','upstream_parse_error'),
    ('wrong','upstream_parse_error'), ('error','upstream_error'),
    ('invalid','upstream_no_usable_results'), ('empty','empty_results'), ('mixed','ok'),
    ('json','upstream_parse_error'), ('pending','upstream_pending'), ('limit','rate_limited'),
    ('budget','budget_blocked'), ('route','proxy_configuration_error'),
])
def test_search_discovery_response_contract(monkeypatch, source, case, expected):
    from contextlib import nullcontext
    from runtime import paid_execution
    from runtime.research_index import query_outcome
    from search_providers import service
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS',source)
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY' if source=='brave' else source.upper()+'_API_KEY','fixture')
    monkeypatch.setattr(service.SearchQuotaLedger,'allow',lambda *a: True)
    def admit(*args, **kwargs):
        if case=='budget':
            raise paid_execution.PaidAdmissionError('paid_quota_exhausted')
        return nullcontext()
    monkeypatch.setattr(paid_execution, 'paid_send', admit)
    calls = []
    def send(self, request, **kwargs):
        calls.append(1)
        if case=='json':
            return httpx.Response(200,text='<html>unrecognized</html>',request=request)
        good = {'title':'Docs','url':'https://docs.python.org/'}
        rows = {'null':None, 'wrong':{'unexpected':1}, 'invalid':[{'title':'no url'}],
                'mixed':[None,good], 'empty':[]}.get(case, [])
        body = {} if case=='missing' else {'results':rows}
        if source=='brave': body={'web':body}
        if case=='error': body.update(error={'message':'secret detail'})
        status = {'pending':202, 'limit':429}.get(case, 200)
        return httpx.Response(status,json=body,request=request)
    if case=='route':
        monkeypatch.setenv('KR_PROXY_MODE','off')
        monkeypatch.setenv('KR_PROXY_REQUIRED_HOSTS','anysearch.com,brave.com,exa.ai,tavily.com')
    monkeypatch.setattr(httpx.Client,'send',send)
    response = service.search_web(WebSearchRequest('docs',provider=source,language='en'))
    if expected=='ok':
        assert len(response.items)==1 and response.items[0].url=='https://docs.python.org/'
    else:
        error = response.error['details'][0]
        assert error['type']==expected and 'secret detail' not in str(error)
        assert query_outcome(response.to_mcp_dict())==('ok' if case=='empty' else 'failed')
    if case in {'budget','route'}:
        assert not calls and response.metadata['constraint_application'][source]['language']['sent'] is None
        assert error['execution_state']=='not_sent'
    else:
        assert calls==[1]


def test_host_missing_payload_not_counted_as_empty(monkeypatch):
    from search_providers.host import HostSearchProvider
    from search_providers.providers import SearchProviderError
    provider = HostSearchProvider({'id':'host_search','enabled':True,'state':'available',
        'call_contract':{'endpoint':'http://localhost/fixture'}})
    monkeypatch.setattr(httpx.Client, 'post', lambda *a,**kw: httpx.Response(200, json={},
        request=httpx.Request('POST','http://localhost/fixture')))
    with pytest.raises(SearchProviderError) as caught:
        provider.search(WebSearchRequest('docs'))
    assert caught.value.error_type=='upstream_parse_error'


def test_search_repr_and_legacy_permissions_are_safe(monkeypatch):
    from onboarding.configuration import public_snapshot
    from search_providers.service import search_web
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS','anysearch,tavily,searxng')
    monkeypatch.setenv('ANYSEARCH_API_KEY','sentinel-private-key')
    assert 'sentinel-private-key' not in repr(current_configuration().allowed)
    snap = public_snapshot()
    assert snap['retired_sources'] and snap['ddgs_state']=='legacy_excluded'
    r = search_web(WebSearchRequest('example',provider='ddgs'))
    assert not r.attempted_providers and r.error['blocked_source']['sent'] is False
    apply_updates({'DDGS_BACKENDS':'yahoo'})
    assert not current_configuration().allowed('ddgs')
    assert public_snapshot()['ddgs_backend']=='yahoo'
    with pytest.raises(ValueError):
        apply_updates({'DDGS_BACKENDS':'auto'})


def test_automatic_route_not_implied_by_manual_or_paused_library(monkeypatch):
    from onboarding.configuration import public_snapshot
    from search_providers.providers import DdgsSearchProvider
    apply_updates({'BRAVE_SEARCH_API_KEY':'fixture'},provider_updates={'brave':{'enabled':True,'authorized':True}})
    monkeypatch.setattr(DdgsSearchProvider,'cooldown_status',lambda: {'status':'challenge_cooldown','retry_after':'23'})
    assert public_snapshot()['search_ready_sources']==[]
    monkeypatch.setenv('ANYSEARCH_SEARCH_ENDPOINT','https://example.org/search')
    assert public_snapshot()['search_ready_sources']==['anysearch']


def test_auto_provider_budget_reserves_time_and_keeps_partial(monkeypatch):
    from search_providers import service
    seen=[]
    def sample(self, request):
        seen.append((self.timeout,request.options['_deadline']-time.monotonic()))
        return [SearchProviderResult(title='kept',url='https://example.org/a',source_provider='anysearch',snippet='ok')]
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS','anysearch')
    monkeypatch.setenv('ANYSEARCH_API_KEY','fixture')
    monkeypatch.setattr(service.AnySearchProvider,'search',sample)
    r=service.search_web(WebSearchRequest('example'))
    assert r.items and 0 < seen[0][0] <= 5 and seen[0][1] <= 5


@pytest.mark.parametrize('same', [True, False])
def test_shared_transport_diagnosis_requires_two_providers_on_same_route(same):
    from search_providers.service import _empty_response
    req = WebSearchRequest('example',options={'_proxy_routes':{'anysearch':'one','tavily':'one' if same else 'two'}})
    errors = [{'provider':n,'type':'transport_error'} for n in ['anysearch','tavily']]
    r = _empty_response(req,['anysearch','tavily'],errors,{})
    assert bool(r.error.get('shared_route_failure')) == same
    assert '_proxy_routes' not in json.dumps(r.to_mcp_dict())


def test_partial_results_survive_one_slow_provider(monkeypatch):
    from search_providers import service
    monkeypatch.setenv('KR_WEB_SEARCH_PROVIDERS','anysearch,ddgs')
    monkeypatch.setenv('ANYSEARCH_API_KEY','fixture')
    gate=threading.Event()
    def late(self,request):
        gate.wait(4)
        return []
    monkeypatch.setattr(service.DdgsSearchProvider,'search',late)
    monkeypatch.setattr(service.AnySearchProvider,'search',lambda self,req:[SearchProviderResult(
        title='kept',url='https://example.org/a',source_provider='anysearch',snippet='ok')])
    monkeypatch.setattr(service, 'compute_wave_concurrency',lambda *a,**kw:{'selected_workers':2})
    try:
        start=time.monotonic()
        r=service.search_web(WebSearchRequest('example',options={'timeout_s':1,'complementary_providers':['ddgs','anysearch']}))
        assert time.monotonic()-start < 2.5 and [i.title for i in r.items]==['kept']
        assert r.metadata['errors'][0]['type']=='deadline_exceeded'
    finally:
        gate.set()


@pytest.mark.parametrize('broken_resource', [False, True])
@pytest.mark.parametrize('navigate', [False,True])
def test_catalog_document_reuses_html_and_rejects_other_origins_writes_and_renavigation(monkeypatch,navigate,broken_resource):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    import httpx
    from generic_web import browser_runtime,dynamic
    target='https://example.org/search'
    accepted=[]
    rejected=[]
    fetched=[]
    def fetch(url,**options):
        fetched.append((url,options['follow_redirects']))
        if broken_resource:raise httpx.ReadError('asset failed')
        return httpx.Response(302,headers={'location':'https://off.example/'})
    monkeypatch.setattr(dynamic,'guarded_fetch',fetch)
    class Page:
        main_frame=object()
        url=target
        async def route(self,pattern,callback):self.send=callback
        async def new_page(self):return self
        async def add_init_script(self,script):pass
        async def request_url(self,url,kind,method='GET'):
            self.request=SimpleNamespace(url=url,resource_type=kind,method=method,
                is_navigation_request=lambda:kind=='document',frame=self.main_frame)
            await self.send(self)
        async def fulfill(self,**kw):accepted.append(kw['body'])
        async def abort(self,reason):rejected.append(self.request.url)
        async def goto(self,url,**kwargs):
            await self.request_url(url,'document')
            await self.request_url('https://off.example/','script')
            await self.request_url(url,'fetch')
            await self.request_url(url+'/write','xhr','POST')
            await self.request_url(url+'/redirect','script')
            if navigate:await self.request_url(url,'document')
    @asynccontextmanager
    async def context():yield Page(),False
    async def capture(page,deadline,blocked):return 'result'
    monkeypatch.setattr(browser_runtime,'context',context)
    def attempt():
        return dynamic.render_public_document(target,'original',headers={},allowed_hosts={'example.org'},capture=capture)
    if navigate:
        with pytest.raises(ValueError,match='render_navigation_blocked'):attempt()
    else:assert attempt()=='result'
    assert accepted==['original'] and fetched==[(target+'/redirect',False)]
    assert rejected==['https://off.example/',target,target+'/write',target+'/redirect']+([target] if navigate else [])
