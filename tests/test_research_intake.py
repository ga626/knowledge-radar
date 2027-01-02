"""Regression coverage for research received from multiple producers."""

from pathlib import Path
import json
import pytest
from pydantic import TypeAdapter
from runtime import research_ledger as ledger
from runtime.knowledge_delivery import ArtifactRequest, DeliveryStore, execute
from runtime.research_intake import ResearchIntake


def dispatch(store, action, **fields):
    return execute(
        TypeAdapter(ArtifactRequest).validate_python({"action": action, **fields}),
        store,
    )


@pytest.fixture
def workspace(monkeypatch, tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    for key, value in {
        "KR_STATE_DIR": state,
        "KR_LOG_DIR": tmp_path / "log",
        "KR_EVIDENCE_ROOT": state / "evidence_assets",
        "KR_OWNER_ROOT": state / "execution_owner",
    }.items():
        monkeypatch.setenv(key, str(value))
    monkeypatch.delenv("KR_TASK_DB_PATH", raising=False)
    store = DeliveryStore(state)
    paths = [tmp_path / "local", tmp_path / "vault"]
    for p in paths:
        p.mkdir()
    grants = [
        dispatch(store, "authorize_destination", approved_root=str(p), project_id="p")[
            "grant_id"
        ]
        for p in paths
    ]
    settings = dict(
        project_id="p",
        project_name="P",
        local_grant_id=grants[0],
        vault_grant_id=grants[1],
        vault_project_dir="P",
        enable_inbox=True,
    )
    return store, *paths, settings


def fields(actor="external_plugin", **extra):
    return dict(
        project_id="p",
        producer="Researcher",
        source_task_id="one",
        source_class=actor,
        title="选型研究",
        occurred_at="2026-11-26T00:10:00+08:00",
        content="原始结论\r\n",
        **extra,
    )


@pytest.mark.parametrize("actor", ["kr_native", "codex_official", "external_plugin"])
def test_three_sources_and_mixed_tools(workspace, actor):
    store, local, vault, settings = workspace
    data = fields(actor, tools=["Codex", "Plugin"])
    result = dispatch(store, "receive_research", **data)
    assert result["durably_received"] and result["status"] == "waiting_project"
    preview=dispatch(store,"configure_research_archive",preview=True,**settings)
    assert preview['pending'][0]['receipt_id']==result['receipt_id']
    dispatch(store, "configure_research_archive", include_receipts=[result['receipt_id']], **settings)
    ResearchIntake(store).maintain()
    result = dispatch(store, "receive_research", **data)
    assert (
        result["status"] == "delivered"
        and result["archive"]["completion"] == "complete"
    )
    copies = list(vault.rglob("总报告.md"))
    assert len(copies) == 1 and "11月26日" in copies[0].parts
    assert copies[0].read_bytes() == data["content"].encode()
    assert any(
        "参与工具：Codex、Plugin" in p.read_text("utf-8") for p in vault.rglob("*.md")
    )
    with pytest.raises(ValueError, match="already_fixed"):
        dispatch(store, "receive_research", **{**data, "content": "edited"})


def test_offline_inbox_pins_target_across_restart(workspace, monkeypatch):
    store, local, vault, settings = workspace
    folder = Path(dispatch(store, "configure_research_archive", **settings)["inbox"])
    for name, project in [("a", "foreign"), ("b", "p")]:
        (folder / (name + ".ready.json")).write_text(
            json.dumps(
                {"action": "receive_research", **fields(), "project_id": project}
            ),
            "utf-8",
        )
    old = vault.with_name("offline")
    vault.rename(old)
    ResearchIntake(store).maintain()
    assert (folder / "a.ready.rejected").exists() and (
        folder / "b.ready.received"
    ).exists()
    other = vault.with_name("other")
    other.mkdir()
    grant = dispatch(
        store, "authorize_destination", approved_root=str(other), project_id="p"
    )["grant_id"]
    dispatch(
        store, "configure_research_archive", **{**settings, "vault_grant_id": grant}
    )
    old.rename(vault)
    from runtime import research_intake

    now = research_intake.time.time()
    monkeypatch.setattr(research_intake.time, "time", lambda: now + 60)
    ResearchIntake(DeliveryStore()).maintain()
    assert list(vault.rglob("总报告.md")) and not list(other.rglob("*.md"))


def test_native_closeout_local_only_and_scoped_input(workspace):
    from runtime.research_intake import native_closeout

    store, local, vault, settings = workspace
    dispatch(store, "configure_research_archive", **settings)
    item = ledger.open_task(
        objective="study",
        budget="default",
        considered=[],
        task_id="native",
        project_id="p",
        archive_local_only=True,
    )
    outside = local.parent / "elsewhere.md"
    outside.write_text("private", "utf-8")
    assert native_closeout(item, str(outside), store=store)["status"] == "needs_review"
    path = local / "result.md"
    path.write_bytes(b"private report\r\n")
    assert native_closeout(item, str(path), store=store)["status"] == "local_only"
    assert not list(vault.rglob("*.md"))


def test_async_result_is_distinct_from_durable_registration(workspace):
    store, local, vault, settings = workspace
    dispatch(store, "configure_research_archive", **settings)
    data = fields()
    received = dispatch(
        store,
        "receive_research",
        **{**data, "content": "", "result_state": "awaiting_summary"},
    )
    assert received["status"] == "awaiting_summary"
    assert not list(vault.rglob("*.md"))
    cancelled = dispatch(
        store,
        "receive_research",
        **{**data, "content": "作者已取消，无检索结果。", "result_state": "cancelled"},
    )
    assert cancelled["status"] == "delivered"
    assert (
        next(vault.rglob("总报告.md")).read_text("utf-8") == "作者已取消，无检索结果。"
    )


def test_native_task_uses_configured_default_through_finalization(workspace):
    from runtime.composition import kr_research, finalize_research_task

    store, local, vault, settings = workspace
    dispatch(store, "configure_research_archive", **settings)
    task = kr_research(
        task="研究离线交付", project_id="P", project_name="P", display_title="测试调研"
    )["research_task"]
    assert task["archive"]["status"] == "awaiting_summary"
    pending = task['archive']['archive']
    assert pending['target_pinned'] and pending['missing_fields'] == []
    assert pending['next_action'] == 'finalize_research_task'
    result = finalize_research_task(
        research_task_id=task["research_task_id"],
        ecology_outcomes=[],
        key_claims=[],
        stop_rationale="无结果，如实记录",
        summary_text="本次未获可读材料。",
    )
    assert result["archive_intake"]["status"] == "delivered"
    facts = result['closeout']['completion_facts']
    assert facts['delivery'] == facts['summary'] == 'delivered'
    assert not facts['delivery_gap']
    assert facts['summary_version_id'] == result['archive_intake']['archive']['report']['version_id']
    assert facts['source_delivery']['status'] == 'vault_committed'
    assert facts['delivery_receipt']['local']['sha256'] == result['archive_intake']['author_sha256']
    assert next(vault.rglob("总报告.md")).read_text("utf-8") == "本次未获可读材料。"


def test_foreign_task_reference_does_not_disclose_archive(workspace):
    store, local, vault, settings = workspace
    dispatch(store, "configure_research_archive", **settings)
    original = dispatch(store, "receive_research", **fields())
    attempted = dispatch(
        store,
        "receive_research",
        **{
            **fields(),
            "project_id": "different",
            "research_task_id": original["research_task_id"],
        },
    )
    assert attempted["status"] == "needs_review"
    assert attempted["archive"] == {"status": "project_mismatch"}
    assert len(list(vault.rglob("总报告.md"))) == 1
    with pytest.raises(ValueError, match="new_local_only_task"):
        ledger.open_task(
            task_id=original["research_task_id"],
            objective="private now",
            budget="",
            considered=[],
            project_id="p",
            archive_local_only=True,
        )


def test_link_only_and_uncited_observed_text_survive_delivery(workspace):
    store, _, vault, settings = workspace
    dispatch(store, "configure_research_archive", **settings)
    sources = [
        {"title": "出处", "reference": "ref1", "url": "https://example.com/only", "coverage": "link_only"},
        {"title": "反证", "reference": "ref2", "url": "https://example.com/other", "coverage": "excerpt",
         "text": "未引用的反证原文。"},
    ]
    request = fields(sources=sources)
    for _ in range(2):
        result = dispatch(store, "receive_research", **request)
        assert result["status"] == "delivered"
    files = [p.read_text("utf-8") for p in vault.rglob("*.md") if p.name != "资料导航.md"]
    assert len(files) == 3
    excerpt, = [p for p in vault.rglob("*.md") if "未引用的反证原文。" in p.read_text("utf-8")]
    assert "摘录" in excerpt.name and "摘录（非全文）" in excerpt.read_text("utf-8")
    assert sum("未引用的反证原文。" in body for body in files) == 1
    assert any("出处（仅链接）" in body and "https://example.com/only" in body for body in files)
    with pytest.raises(ValueError, match="source_text_required"):
        dispatch(store, "receive_research", **fields(sources=[{**sources[1], "text": ""}]))


@pytest.mark.parametrize('state',['cancelled','no_result','partial','completed'])
def test_one_owner_for_mixed_research_and_returned_decisions(workspace, state):
    import hashlib
    from runtime.composition import kr_research, finalize_research_task
    store,local,vault,settings=workspace
    dispatch(store,'configure_research_archive',**settings)
    t=kr_research(task='one mixed task', project_id='p')['research_task']
    tid=t['research_task_id']
    with pytest.raises(ValueError,match='original_delivery_identity'):
        dispatch(store,'receive_research',**fields(research_task_id=tid))
    options=dict(result_state=state,tools=['official','plugin'],findings=[
        dict(role='check',agent_id='a',phase='evidence',observation='missing baseline',reference='ref1'),
        dict(role='reviewer',agent_id='b',phase='draft',observation='scope',decision='narrow',
             rationale='denominator not given',reference='ref1',draft_sha256=hashlib.sha256(b'old').hexdigest())])
    args=dict(research_task_id=tid,ecology_outcomes=[],key_claims=[],stop_rationale='bounded',summary_text='actual conclusion',delivery=options)
    receipt=finalize_research_task(**args)
    assert receipt['archive_intake']['receipt_id']==t['archive']['receipt_id']
    assert receipt['archive_intake']['result_state']==state
    assert receipt['closeout']['completion_facts']['draft_review']=='stale_or_unbound'
    assert receipt['closeout']['completion_facts']['missing_review_phases']==['plan','evidence','draft']
    assert finalize_research_task(**args)['archive_intake']['status']=='delivered'
    assert not finalize_research_task(**{**args,'summary_text':'changed'})['archive_intake']['durably_received']
    assert next(vault.rglob('总报告.md')).read_text('utf8')=='actual conclusion'
    with store.connection() as c:
        assert c.execute('SELECT count(*) FROM intake_items WHERE task=?',(tid,)).fetchone()[0]==1


def test_external_first_reuses_original_time_and_identity(workspace):
    from runtime.research_intake import native_registration, native_closeout, DeliveryOptions
    store,local,vault,settings=workspace
    dispatch(store,'configure_research_archive',**settings)
    item=ledger.open_task(objective='check',budget='default',considered=[],task_id='existing',project_id='p')
    data={**fields(research_task_id='existing'),'content':'','result_state':'awaiting_summary'}
    before=dispatch(store,'receive_research',**data)
    assert native_registration(item)['receipt_id']==before['receipt_id']
    result=native_closeout(item,'',summary_text='done',delivery=DeliveryOptions(result_state='partial'))
    assert result['status']=='delivered' and result['receipt_id']==before['receipt_id']


def test_batch_101_missing_and_replayed(workspace):
    from runtime.composition import kr_research, finalize_research_task
    store,local,vault,settings=workspace
    dispatch(store,'configure_research_archive',**settings)
    tid=kr_research(task='batch test', project_id='p')['research_task']['research_task_id']
    def batch(n,ids):
        return dispatch(store,'stage_research_sources',project_id='p',research_task_id=tid,number=n,total=2,
                        sources=[dict(title='source',reference=f'entry-{i}',url=f'https://example.com/{i}',coverage='link_only') for i in ids])['batch_id']
    second=batch(2,[101]);assert batch(2,[101])==second
    def finish(ids):
        return finalize_research_task(research_task_id=tid,ecology_outcomes=[],key_claims=[],stop_rationale='done',
                        summary_text='report',delivery={'result_state':'partial','batch_ids':ids})['archive_intake']
    assert not finish([second])['durably_received'] and not list(vault.rglob('*.md'))
    first=batch(1,range(1,101))
    assert not finish([second,first])['durably_received']
    assert finish([first,second])['status']=='delivered'
    text=''.join(p.read_text('utf8') for p in vault.rglob('*.md'))
    assert 'entry-101' in text and 'entry-100' in text


def test_no_premature_delivery_if_ledger_write_fails(workspace,monkeypatch):
    from runtime.composition import kr_research,finalize_research_task
    store,_,vault,settings=workspace
    dispatch(store,'configure_research_archive',**settings)
    tid=kr_research(task='crash test',project_id='p')['research_task']['research_task_id']
    args=dict(research_task_id=tid,ecology_outcomes=[],key_claims=[],stop_rationale='done',summary_text='original')
    def fail(*args):
        raise OSError('disk full')
    with monkeypatch.context() as m:
        m.setattr(ledger,'_write',fail)
        with pytest.raises(OSError):
            finalize_research_task(**args)
    ResearchIntake(DeliveryStore()).maintain()
    assert not list(vault.rglob('*.md'))
    assert finalize_research_task(**args)['archive_intake']['status']=='delivered'
    assert len(list(vault.rglob('总报告.md')))==1


def test_competing_producers_claim_one_receipt(workspace):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    store,local,vault,settings=workspace
    ledger.open_task(objective='race',budget='',considered=[],task_id='race',project_id='p')
    barrier=Barrier(2)
    def submit(writer):
        data={**fields(research_task_id='race'),'producer':writer}
        barrier.wait(10)
        try:
            return dispatch(store,'receive_research',**data)['status']
        except ValueError as exc:
            return str(exc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit,['a','b']))==['use_original_delivery_identity','waiting_project']
    info=ResearchIntake(store).diagnostics('p','race')
    assert info['versions'][0]['count']==1 and info['target']=='not_configured'
    preview=dispatch(store,'configure_research_archive',preview=True,**settings)
    assert len(preview['pending'])==1
    dispatch(store,'configure_research_archive',include_receipts=[preview['pending'][0]['receipt_id']],**settings)
    ResearchIntake(store).maintain()
    assert len(list(vault.rglob('总报告.md')))==1


def test_revision_only_with_fresh_target_and_previous_version(workspace):
    from runtime.composition import kr_research,finalize_research_task
    store,local,vault,settings=workspace
    dispatch(store,'configure_research_archive',**settings)
    task=kr_research(task='rev',project_id='p')['research_task']
    tid=task['research_task_id']
    kwargs=dict(research_task_id=tid,ecology_outcomes=[],key_claims=[],stop_rationale='ok')
    assert finalize_research_task(**kwargs,summary_text='old')['archive_intake']['status']=='delivered'
    path=local/'v2.md';path.write_text('new','utf8')
    options=dict(version='v2',result_state='partial')
    assert not finalize_research_task(**kwargs,report_path=str(path),delivery=options)['archive_intake']['durably_received']
    options['previous_version']='final'
    revision = finalize_research_task(**kwargs,report_path=str(path),delivery=options)
    assert revision['archive_intake']['status'] == 'delivered'
    assert revision['closeout']['completion_facts']['summary_version_id'] == revision['archive_intake']['archive']['report']['version_id']
    assert {'old','new'} <= {x.read_text('utf8') for x in local.rglob('*.md')}


def test_byte_bounds_and_invalid_role_reuse():
    from runtime.research_intake import ReceiveResearch, DeliveryOptions
    limit=2*1024*1024
    data={'action':'receive_research',**fields(),'content':'汉'*(limit//3)+'ab'}
    request=ReceiveResearch.model_validate(data)
    assert len(request.content.encode())==limit
    assert ReceiveResearch.model_validate({**data,'content':request.content+'x'}).content.endswith('abx')
    with pytest.raises(ValueError,match='string_too_long'):
        ReceiveResearch.model_validate({**data,'content':'汉'*(limit+1)})
    with pytest.raises(ValueError,match='distinct_agents'):
        DeliveryOptions(result_state='partial',findings=[dict(role=r,agent_id='one',phase='plan',observation='test') for r in ['reviewer','check']])


def test_list_targets_scoped_without_side_effects(tmp_path):
    store = DeliveryStore(tmp_path)
    assert dispatch(store, 'list_targets')['status'] == 'project_required'
    assert dispatch(store, 'list_targets', project_id='other')['status'] == 'not_configured'
    assert not store.db.exists()


def test_list_targets_detects_revocation_and_never_replays(workspace):
    store, local, vault, settings = workspace
    waiting = dispatch(store, 'receive_research', **fields())
    assert waiting['status'] == 'waiting_project'
    assert waiting['next_action'] == 'configure_research_archive_with_authorized_targets'
    assert waiting['archive']['project_id'] == 'p'
    assert 'project_id' not in waiting['archive']['missing_fields']
    dispatch(store, 'configure_research_archive', **settings)
    result = dispatch(store, 'list_targets', project_id=' Ｐ ')
    assert result['status'] == 'configured' and result['project_id'] == 'p'
    assert settings['vault_grant_id'] not in str(result) and str(vault) not in str(result)
    assert dispatch(store, 'list_targets', project_id='different')['status'] == 'not_configured'
    assert dispatch(store, 'list_targets')['status'] == 'project_required'
    pending = ResearchIntake(store).status(waiting['receipt_id'])
    assert pending['status'] == 'waiting_project'
    assert pending['next_action']=='preview_and_select_pending_receipts'
    dispatch(store,'configure_research_archive',include_receipts=[waiting['receipt_id']],**settings)
    pending=ResearchIntake(store).status(waiting['receipt_id'])
    assert pending['next_action'] == 'await_original_delivery'
    assert pending['archive']['missing_fields'] == []
    assert not list(local.iterdir()) and not list(vault.iterdir())
    store.revoke(settings['vault_grant_id'])
    result = dispatch(store, 'list_targets', project_id='p')
    assert result['status'] == 'unavailable' and result['unavailable'] == ['vault']


def test_target_check_reads_config_without_creating_or_repairing_directories(workspace, monkeypatch):
    store, _, vault, settings = workspace
    leaf = vault / settings['vault_project_dir']
    leaf.write_text('unrelated file', encoding='utf-8')
    with pytest.raises(ValueError, match='vault_project_directory_occupied'):
        dispatch(store, 'configure_research_archive', **settings)
    leaf.unlink()
    dispatch(store, 'configure_research_archive', **settings)
    monkeypatch.setattr(store, 'connection', lambda: pytest.fail('opened writable connection'))
    assert dispatch(store, 'list_targets', project_id='p')['status'] == 'configured'
    assert not leaf.exists()
    leaf.write_text('user file', encoding='utf-8')
    assert dispatch(store, 'list_targets', project_id='p')['unavailable'] == ['vault']
    assert leaf.read_text('utf-8') == 'user file'


def test_native_automatic_batches_roundtrip_and_replay(workspace):
    from runtime.research_intake import DeliveryOptions, native_closeout
    store, local, vault, settings = workspace
    dispatch(store,'configure_research_archive',**settings)
    item=ledger.open_task(objective='study',budget='default',considered=[],task_id='batch_native',project_id='p')
    report=local/'result.md'
    report.write_text('证据'*360000+'END',encoding='utf-8')
    delivery=DeliveryOptions(result_state='completed',sources=[dict(title=str(i),reference=str(i),
        coverage='document_text',text='record'+str(i)) for i in range(101)])
    receipt=native_closeout(item,str(report),store=store,delivery=delivery)
    assert receipt['batch_count']==2, receipt
    intake=ResearchIntake(store)
    request=intake.owner('p','batch_native','final')
    assert [x.reference for x in intake._sources(request)]==[str(i) for i in range(101)]
    assert request.content.endswith('END')
    assert native_closeout(item,str(report),store=store,delivery=delivery)['receipt_id']==receipt['receipt_id']
    assert receipt['status']=='delivered', receipt
    assert any(p.read_text('utf-8').endswith('END') or 'END' in p.read_text('utf-8') for p in vault.rglob('*.md'))


def test_local_default_and_explicit_history(workspace):
    store,local,vault,settings=workspace
    old=dispatch(store,'receive_research',**fields())
    config={k:v for k,v in settings.items() if not k.startswith('vault')}
    dispatch(store,'configure_research_archive',**config)
    assert dispatch(store,'list_targets',project_id='p')['local_only']
    assert dispatch(store,'receive_research',**fields())['status']=='waiting_project'
    new=dispatch(store,'receive_research',**{**fields(),'source_task_id':'two'})
    assert new['status']=='local_only' and len(list(local.glob('*.md')))==1
    assert not list(vault.rglob('*.md'))
    dispatch(store,'configure_research_archive',include_receipts=[old['receipt_id']],**settings)
    ResearchIntake(store).maintain()
    assert len(list(vault.rglob('总报告.md')))==1
    assert dispatch(store,'receive_research',**{**fields(),'source_task_id':'two'})['status']=='local_only'


def test_no_target_report_is_readable_after_restart_without_duplicate(workspace):
    from runtime.knowledge import Search, Fetch, read
    store,local,vault,settings=workspace
    req=fields(sources=[dict(title='例外',reference='sample',coverage='document_text',text='不包括实习生')])
    receipt=dispatch(store,'receive_research',**req)
    assert receipt['status']=='waiting_project' and not receipt['local_index']['external_delivery']
    assert receipt['storage']==dict(receipt='durable',index='readable',delivery='not_delivered')
    from runtime.research_intake import native_closeout
    assert native_closeout({},'')['storage']['receipt']=='not_received'
    assert not list(local.iterdir()) and not list(vault.iterdir())
    assert ResearchIntake(store).maintain()==0
    assets=DeliveryStore(store.root).assets
    fixed=receipt['local_index']['version_id']
    task=receipt['research_task_id']
    assert task != fixed
    assert ResearchIntake(store).status(receipt['receipt_id'])['research_task_id']==task
    assert read(Fetch(action='fetch',version_id=fixed,project_id='p',task_id=task),assets)['text']==req['content']
    assert read(Search(action='search',project_id='p',query='不包括'),assets)['items']
    assert not read(Search(action='search',project_id='other',query='不包括'),assets)['items']
    dispatch(store,'configure_research_archive',include_receipts=[receipt['receipt_id']],**settings)
    ResearchIntake(store).maintain()
    assert dispatch(store,'receive_research',**req)['status']=='delivered'
    refs=read(Search(action='search',kind='report',project_id='p',history=True),assets)['items']
    assert [x['asset']['version_id'] for x in refs]==[fixed]


def test_observed_media_siblings_stay_searchable_and_export_their_position(workspace):
    from runtime.knowledge import Fetch, Search, read
    store, _, vault, settings = workspace
    video = 'https://www.douyin.com/video/123'
    album = 'https://www.douyin.com/note/456'
    parts = [
        (video, '无异响', dict(kind='speech', start_s=0, end_s=3)),
        (video, '异响演示', dict(kind='frame', start_s=17, end_s=17)),
        (video, '异响演示', dict(kind='subtitle', start_s=17, end_s=20)),
        (album, '批次说明', dict(kind='image', image_index=0, image_count=3)),
        (album, '批次说明', dict(kind='image', image_index=2, image_count=3)),
        (video, '所有型号？', dict(kind='comment', comment_id='91')),
        (video, '更正：仅旧批次。', dict(kind='comment', comment_id='92', parent_comment_id='91', by_creator=True, pinned=True)),
    ]
    sources = [dict(title='样本', reference=f'obs-{i}', url=url+'?from=test', coverage='excerpt', text=text, media=m)
               for i, (url, text, m) in enumerate(parts)]
    req = fields(sources=sources, result_state='partial')
    receipt = dispatch(store, 'receive_research', **req)
    task = receipt['research_task_id']
    assets = DeliveryStore(store.root).assets
    scope = dict(project_id='p', task_id=task)
    hits, cursor = [], ''
    while True:
        page = read(Search(action='search', limit=3, cursor=cursor, **scope), assets)
        hits.extend(page['items'])
        if not page['truncated']:
            break
        assert page['next_cursor'] and page['next_cursor'] != cursor and len(hits) <= 10
        cursor = page['next_cursor']
    found = [hit['asset'] for hit in hits if hit['asset']['source_url'] in (album, video)]
    assert len(found) == len(parts)
    for url, text, loc in parts:
        asset, = [a for a in found if a['provenance']['location'] == loc]
        assert asset['coverage'] == 'partial' and asset['source_url'] == url
        got = read(Fetch(action='fetch', version_id=asset['version_id'], **scope), assets)
        assert got['text'] == text
        pos, = got['locators']
        assert (pos['start'], pos['end']) == (0, len(text))
        assert all(pos[k] == v for k,v in loc.items() if k not in ('pinned','by_creator','image_count'))
    dispatch(store, 'configure_research_archive', include_receipts=[receipt['receipt_id']], **settings)
    ResearchIntake(store).maintain()
    assert dispatch(store, 'receive_research', **req)['status'] == 'delivered'
    docs = [p.read_text('utf8') for p in vault.rglob('*.md')]
    assert any('置顶作者评论 92，回复 91' in d and '更正：仅旧批次。' in d for d in docs)
    assert any('第 3 张图（共 3 张）' in d and '批次说明' in d for d in docs)
    assert any('原声转写 0.0–3.0 秒' in d and '无异响' in d for d in docs)


@pytest.mark.parametrize('media', [dict(kind='image',image_index=2,image_count=2),
    dict(kind='frame',start_s=1,end_s=0), dict(kind='speech',start_s=True,end_s=2),
    dict(kind='subtitle',start_s=1,end_s=1), dict(kind='comment',comment_id='a',parent_comment_id='a')])
def test_invalid_media_position_cannot_be_downgraded_to_plain_text(media):
    from runtime.research_intake import IntakeSource, ObservedSource
    src = dict(title='sample', reference='ref', url='https://www.douyin.com/video/123', coverage='excerpt', text='text')
    validate = TypeAdapter(ObservedSource).validate_python
    assert validate(src).model_dump() == IntakeSource(**src).model_dump()
    with pytest.raises(ValueError):
        validate(dict(src, media=media))


@pytest.mark.parametrize('side', ['local', 'vault'])
def test_defaults_reject_another_projects_bound_destination(workspace, side):
    store, local, vault, settings = workspace
    dispatch(store, 'configure_research_archive', **settings)
    assert dispatch(store, 'receive_research', **fields())['status'] == 'delivered'
    other = local.parent / 'independent'
    other.mkdir()
    def grant(path):
        return dispatch(store, 'authorize_destination', project_id='q', approved_root=str(path))['grant_id']
    replacement = dict(project_id='q', project_name='Q', local_grant_id=grant(other))
    dispatch(store, 'configure_research_archive', **replacement)
    if side == 'local':
        replacement.update(local_grant_id=grant(local))
        error = 'local_root_project_identity_conflict'
    else:
        replacement.update(vault_grant_id=grant(vault), vault_project_dir='P')
        error = 'archive_project_directory_already_bound'
    for preview in (True, False):
        with pytest.raises(ValueError, match=error):
            dispatch(store, 'configure_research_archive', preview=preview, **replacement)
    assert dispatch(store, 'list_targets', project_id='q')['local_only']
    assert dispatch(store, 'list_targets', project_id='p')['status'] == 'configured'
    assert not list(other.iterdir())


def test_default_status_preserves_replaced_vault_directory(workspace, monkeypatch):
    store, local, vault, settings = workspace
    dispatch(store, 'configure_research_archive', **settings)
    assert dispatch(store, 'receive_research', **fields())['status'] == 'delivered'
    folder = vault / 'P'
    folder.rename(vault / 'moved')
    folder.mkdir()
    monkeypatch.setattr(store, 'connection', lambda: pytest.fail('opened writable connection'))
    status = dispatch(store, 'list_targets', project_id='p')
    assert status['status'] == 'unavailable' and status['unavailable'] == ['vault']
    assert not list(folder.iterdir()) and next((vault / 'moved').rglob('总报告.md')).exists()
