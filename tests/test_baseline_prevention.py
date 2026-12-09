import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_guarded_fetch_expired_during_dns_reports_deadline_not_name_error(monkeypatch):
    from generic_web import url_policy
    from generic_web.acquisition import AcquisitionDeadlineExceeded
    clock = iter([10., 10., 12.])
    monkeypatch.setattr(url_policy, 'time', SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(url_policy, 'public_addresses', lambda _: (None, 'example.com', ['8.8.8.8']))
    with pytest.raises(AcquisitionDeadlineExceeded, match='during DNS'):
        url_policy.guarded_fetch('https://example.com', timeout=1)


def test_identical_version_different_bundle_is_rejected_at_source_and_install(tmp_path):
    from test_browser_components import _changed_bundle
    from runtime.browser_components import check_component_catalog_transition, prepare_component, _files
    import hashlib
    program = _changed_bundle(tmp_path, 1)
    path = program / 'config/browser-components.json'
    previous = json.loads(path.read_bytes())
    options = dict(program=program, install=tmp_path/'install', state=tmp_path/'state')
    old = prepare_component('browser_link', **options)
    clone = program/'browser_link/extension'
    (clone/'revision.txt').write_text('different bytes', encoding='utf-8')
    current = json.loads(path.read_bytes()); item = current['components']['browser_link']
    item['files'] = _files(clone)
    item['tree_sha256'] = hashlib.sha256(json.dumps(item['files'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    path.write_text(json.dumps(current), encoding='utf-8')
    with pytest.raises(ValueError, match='version_must_advance'):
        check_component_catalog_transition(previous, current)
    with pytest.raises(ValueError, match='same_version_different_bundle'):
        prepare_component('browser_link', **options)
    assert (Path(old['path'])/'revision.txt').read_text(encoding='utf-8') == '1'


def test_actual_handshake_distinguishes_host_capability_and_missing_extension_fields():
    from runtime.browser_link import capability_gaps
    contract = {'contract_version':1, 'build_id':'fixture', 'required_operations':['detail', 'comments']}
    assert capability_gaps({'extension_contract':0, 'extension_build':'', 'extension_operations':[],
                            'host_operations':['detail']}, contract) == {
        'extension_contract':'missing_hello_field','extension_build':'missing_hello_field',
        'extension_operations':['comments','detail'],'host_operations':['comments']}
    assert not capability_gaps({'extension_contract':1, 'extension_build':'fixture',
                               'extension_operations':['detail','comments'], 'host_operations':['detail','comments']}, contract)


def test_salary_changes_create_fixed_versions_and_header_does_not_change_raw_text(tmp_path):
    from kr_core.evidence_store import EvidenceStore
    from runtime.research_archive import asset_header
    store = EvidenceStore(str(tmp_path/'detail.jsonl'))
    url='https://www.zhipin.com/job_detail/a.html'
    fields={'title':'Backend Engineer','content':'Job requirements and responsibilities.',
            'content_type':'recruitment_job_detail','salary_claim_allowed':True,'salary_status':'readable_dom'}
    for value in ('45-75K·16薪', '40-60K·15薪'):
        store.append_detail(platform='BOSS',url=url,response={**fields,'salary':value})
    with store.assets.connection() as conn:
        rows=[dict(row) for row in conn.execute("SELECT * FROM assets WHERE kind='content'").fetchall()]
    assert len(rows)==2
    assert all(store.assets._verified_text(row)==fields['content'] for row in rows)
    headers='\n'.join(asset_header(row) for row in rows)
    assert '> 薪资：45-75K·16薪（原页可读文字）' in headers
    assert '> 薪资：40-60K·15薪（原页可读文字）' in headers


def test_diagnostic_assets_are_distinct_from_unknown_unconverted_text(tmp_path):
    from kr_core.evidence_assets import EvidenceAssets
    from runtime.research_archive import readable_asset
    assets=EvidenceAssets(tmp_path/'evidence')
    for kind, expected in [('comment_media_ledger','已保存的机器诊断'), ('new_text_kind','正文转换失败')]:
        version=assets.put('https://example.com/article','Some original text.',kind=kind)['version_id']
        with assets.connection() as conn:
            row=conn.execute('SELECT * FROM assets WHERE version_id=?',(version,)).fetchone()
        projected, reason = readable_asset(assets, row)
        assert projected is None and reason.startswith(expected)


def test_pmid_identity_overrides_false_text_match_and_oa_url_requires_fixed_declaration():
    from academic_providers.models import AcademicWork
    from academic_providers.relevance import score_metadata_relevance, has_query_evidence
    from use_cases.academic_fulltext import _selected_location
    url='https://www.ebi.ac.uk/europepmc/webservices/rest/PMC44/fullTextXML'
    work=AcademicWork(title='Study',url='https://europepmc.org/article/MED/12345678',source_database='europepmc',raw={'pmid':'12345678','source':'MED','full_text_urls':[
        {'url':url,'availabilityCode':'OA','documentStyle':'xml'}]})
    assert has_query_evidence('PMID: 12345678',work)
    assert score_metadata_relevance('PMID: 12345678',work)==1
    assert not has_query_evidence('PMID:12345679',work)
    assert score_metadata_relevance('EXT_ID:12345678',work)==1
    assert has_query_evidence('EXT_ID:12345678 AND SRC:MED',work)
    assert not has_query_evidence('EXT_ID:12345679',work)
    assert _selected_location(work,url)==url
    with pytest.raises(ValueError,match='reference_url_mismatch'):
        _selected_location(work,url.replace('PMC44','PMC45'))


def test_empty_table_is_not_reported_ready_after_deadline():
    from generic_web.dynamic import _observe_table_readiness
    async def count(): return 1
    page=SimpleNamespace(locator=lambda _: SimpleNamespace(count=count))
    assert asyncio.run(_observe_table_readiness(page,time.monotonic()-1,3000)) == 'empty_table_data_unconfirmed'


def test_description_is_extracted_but_not_substantive_body():
    from understanding.evidence import attach_detail_evidence
    result=attach_detail_evidence('https://example.com/video',
        {'title':'Video','content':'An introduction.', 'video_description':'An introduction.'},infer_platform=lambda _:'B站')
    assert result['evidence']['metadata']['content_completeness']=='description'


def test_boss_challenge_survives_same_response_blank_navigation(monkeypatch, tmp_path):
    from collectors.platform import boss
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    site=boss._site()
    monkeypatch.setattr(boss,'_site',lambda:site)
    monkeypatch.setattr(site,'invoke',lambda *args, **kwargs:{'ok':True,'data':{'risk':True,'url':'about:blank'}})
    result=boss._search('fixture')
    assert result['failure_type']=='SECURITY_BLOCK'
    assert result['metadata']['navigation_observation']=='blank_after_dispatch'
    assert not site.admission()['allowed']


def test_github_window_is_not_exhaustion_and_an_unfinished_stream_is_a_gap():
    from runtime.comments_contract import normalize_comments
    from kr_core.evidence_coverage import content_coverage
    url='https://github.com/example/repo/pull/1'
    data={'content':'PR context','comments':[{'id':7,'body':'review text'}], 'comments_complete':False,
          'comments_pagination':{'issue_comments':{'requested_window_complete':True,'all_comments_exhausted':False},
                                 'reviews':{'requested_window_complete':True,'all_comments_exhausted':True}}}
    def normalized(): return normalize_comments(data,platform='GitHub',source_url=url)
    first=normalized()
    assert first['comments_complete'] and not first['comments_exhausted']
    assert content_coverage(first,{'include_comments':True})['request_satisfied']
    data['comments_pagination']['reviews']['requested_window_complete']=False
    second=normalized()
    assert not second['comments_complete']
    assert 'comments' in content_coverage(second,{'include_comments':True})['required_gaps']


def test_selected_public_article_preserves_403_and_does_not_fetch_unrequested_link(monkeypatch):
    import httpx
    from academic_providers.fulltext import _extract_public_work
    selected='https://example.org/article.xml'
    seen=[]
    def fetch(url, **kwargs):
        seen.append(url)
        return httpx.Response(403,request=httpx.Request('GET',url))
    monkeypatch.setattr('generic_web.url_policy.guarded_fetch',fetch)
    result=_extract_public_work('europepmc',selected,SimpleNamespace(raw={
        'fulltext_text':'unrequested cached text','pdf_url':'https://example.org/other.pdf'}),
        timeout_s=1,exact_location=True)
    assert seen==[selected] and not result.text
    assert result.provenance['attempts'][0]['http_status']==403
    assert result.provenance['attempts'][0]['failure_type']=='access_denied'
