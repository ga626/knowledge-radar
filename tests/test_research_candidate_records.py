from __future__ import annotations

import json

from runtime.research_ledger import open_task, record_candidates, record_tool_receipt, update_candidate_stage


def test_github_discovery_records_structured_provenance_and_upgrades_repository_candidate(monkeypatch, tmp_path):
    from runtime.research_ledger import submit_tool_result
    monkeypatch.setenv('KR_STATE_DIR', str(tmp_path))
    task = open_task(objective='GitHub repository', budget='balanced', considered=[])
    tid = task['research_task_id']
    repository = 'https://github.com/py-pdf/pypdf'
    result = {'items': [{'url': repository, 'provider_provenance': {'provider_id': 'github', 'public_only': True}}]}
    first = submit_tool_result(task_id=tid, trace_id='discovery', tool='search_github_repositories', status='ok', result=result)
    assert first['status'] == 'recorded'
    from kr_core.evidence_assets import EvidenceAssets
    ref = EvidenceAssets().put(repository, 'public README body', title='README')
    detail = submit_tool_result(task_id=tid, trace_id='detail', tool='get_content_detail', status='ok', result={
        'platform': 'GitHub', 'url': repository + '/blob/' + 'a' * 40 + '/README.md',
        'source_url': repository, 'evidence_assets': [ref],
        'provenance': {'github': {'repository': 'py-pdf/pypdf', 'public_only': True, 'object_kind': 'readme'}}})
    assert detail['candidate_association']['association'] == 'unique_source_identity'
    assert detail['candidate_association']['status'] == 'recorded'
    other = submit_tool_result(task_id=tid, trace_id='other-repo', tool='get_content_detail', status='ok', result={
        'platform':'GitHub', 'url':'https://github.com/other/repo/blob/'+'a'*40+'/README.md',
        'evidence_assets':[ref], 'provenance':{'github':{'repository':'other/repo','public_only':True}}})
    assert other['candidate_association']['association'] == 'unmatched'
    issue_url = repository + '/issues/1'
    submit_tool_result(task_id=tid, trace_id='issue-discovery', tool='search_github_repositories', status='ok', result={'items':[{'url':issue_url}]})
    issue = submit_tool_result(task_id=tid, trace_id='issue-detail', tool='get_content_detail', status='ok', result={
        'platform':'GitHub', 'url':issue_url, 'evidence_assets':[ref],
        'provenance':{'github':{'repository':'py-pdf/pypdf','public_only':True,'object_kind':'issue'}}})
    assert issue['candidate_association']['association'] == 'unique_source_identity'
    assert issue['candidate_association']['candidate_id'] != detail['candidate_association']['candidate_id']


def test_fixed_github_readme_can_upgrade_repository_and_finish_recording(monkeypatch,tmp_path):
    from kr_core.evidence_assets import EvidenceAssets
    from runtime.research_ledger import submit_tool_result
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    tid=open_task(objective='fixed object',budget='balanced',considered=[])['research_task_id']
    repo='https://github.com/org/project';commit='a'*40;url=repo+'/blob/'+commit+'/README.md'
    submit_tool_result(task_id=tid,trace_id='search',tool='search_github_repositories',status='ok',result={'items':[{'url':repo}]})
    provenance={'github':{'repository':'org/project','public_only':True,'object_kind':'readme','commit':commit,'path':'README.md'}}
    ref=EvidenceAssets().put(url,'Real fixed README',metadata={'provenance':provenance})
    result={'platform':'GitHub','url':url,'source_url':url,'provenance':provenance,'evidence_assets':[ref]}
    receipt=submit_tool_result(task_id=tid,trace_id='background:result',tool='get_content_detail',status='ok',result=result)
    assert receipt['status']=='recorded' and receipt['candidate_association']['status']=='recorded'
    again=submit_tool_result(task_id=tid,trace_id='background:result',tool='get_content_detail',status='ok',result=result)
    assert again['receipt']['receipt_id']==receipt['receipt']['receipt_id'] and again['status']=='recorded'


def test_candidate_ledger_deduplicates_and_never_persists_raw_query_or_url(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("KR_STATE_DIR", str(tmp_path))
    task = open_task(objective="真实调研", budget="deep", task_id="candidate-ledger", considered=[])
    discovery = record_tool_receipt(task_id=task["research_task_id"], trace_id="trace-discovery", tool="search_zhihu", status="ok")["receipt"]
    detail = record_tool_receipt(task_id=task["research_task_id"], trace_id="trace-detail", tool="get_content_detail", status="ok")["receipt"]

    receipt = record_candidates(
        task_id=task["research_task_id"],
        source_ecology="zhihu_discussion_ecology",
        tool="search_zhihu",
        query="不应写入账本的原始查询",
        language="zh-CN",
        intent_label="user_experience",
        items=[
            {"url": "https://www.zhihu.com/question/123", "title": "不应写入账本的标题"},
            {"url": "https://www.zhihu.com/question/123", "title": "重复候选"},
        ],
        receipt_id=discovery["receipt_id"],
    )

    assert len(receipt["candidates"]) == 2
    assert receipt["candidates"][0]["candidate_id"] == receipt["candidates"][1]["candidate_id"]
    updated = update_candidate_stage(
        task_id=task["research_task_id"],
        candidate_id=receipt["candidates"][0]["candidate_id"],
        stage="detail_extracted",
        tool="get_content_detail",
        evidence_receipt_ids=[detail["receipt_id"]],
    )
    assert updated["status"] == "declared_only", 'an empty detail receipt cannot prove extraction'

    persisted = json.loads((tmp_path / "research_tasks" / "candidate-ledger.json").read_text(encoding="utf-8"))
    serialized = json.dumps(persisted, ensure_ascii=False)
    assert "不应写入账本的原始查询" not in serialized
    assert "https://www.zhihu.com/question/123" not in serialized
    assert "detail_extracted" in serialized
    assert "candidate_page_received" in serialized
    assert "hmac-sha256:" in serialized



def test_search_receipts_cannot_verify_a_cross_checked_claim(monkeypatch, tmp_path):
    monkeypatch.setenv("KR_STATE_DIR", str(tmp_path))
    tid = open_task(objective="check claim", budget="balanced", considered=[])["research_task_id"]
    refs = [record_tool_receipt(task_id=tid, trace_id=str(i), tool="kr_web_search", status="ok")["receipt"]["receipt_id"] for i in range(2)]
    candidate = record_candidates(task_id=tid, source_ecology="generic_web_ecology", tool="kr_web_search", query="claim", items=[{"url": "https://example.org/claim"}], receipt_id=refs[0])["candidates"][0]
    result = update_candidate_stage(task_id=tid, candidate_id=candidate["candidate_id"], stage="cross_checked", evidence_receipt_ids=refs)
    assert result["status"] == "declared_only"
    assert result["candidate"]["verification"] != "receipt_verified"


def test_host_only_candidate_can_advance_without_upgrading_a_claim(tmp_path, monkeypatch):
    from runtime import research_ledger as ledger
    from runtime.host_search_handoff import submit
    from runtime.research_index import ResearchIndex
    from kr_core.evidence_assets import EvidenceAssets
    monkeypatch.setenv('KR_STATE_DIR', str(tmp_path/'state'))
    monkeypatch.setenv('KR_EVIDENCE_ROOT', str(tmp_path/'assets'))
    tid = open_task(objective='check', budget='balanced', considered=[])['research_task_id']
    row = dict(title='source', url='https://example.org/article', host_reference='observed-reference')
    def discover():
        return submit(tid, '', [row], host_tool='web.run', query='source')
    result = discover()
    cid, = result['candidate_ids']
    assert result['candidates']==[{'candidate_id':cid}]
    assert ResearchIndex().read(tid)['items'][0]['candidate_id'] == cid
    selected = update_candidate_stage(task_id=tid, candidate_id=cid, stage='selected')
    assert selected['status'] == 'recorded' and selected['candidate']['verification'] == 'declared'
    assert discover() == result
    def gaps():
        payload = ledger.read_task(task_id=tid)
        assert len(payload['candidate_pool']) == payload['candidate_pool'][0]['seen_count'] == 1
        return {x['code'] for x in ledger.assess_task_gaps(payload, phase='before_delivery')['gaps']}
    update_candidate_stage(task_id=tid, candidate_id=cid, stage='counterevidence')
    assert {'candidate_only', 'counterevidence_not_recorded'} <= gaps()
    ref = EvidenceAssets().put(row['url'], 'verified body')
    item = ledger.submit_tool_result(task_id=tid, trace_id='detail', tool='extract_web_page', status='ok',
                                     result={'url':row['url'], 'evidence_assets':[ref]})
    assert item['candidate_association']['candidate_id'] == cid
    assert 'candidate_only' not in gaps()
    update_candidate_stage(task_id=tid, candidate_id=cid, stage='counterevidence',
                           evidence_receipt_ids=[item['receipt']['receipt_id']])
    assert 'counterevidence_not_recorded' not in gaps()
