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
    dispatch(store, "configure_research_archive", **settings)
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
    result = finalize_research_task(
        research_task_id=task["research_task_id"],
        ecology_outcomes=[],
        key_claims=[],
        stop_rationale="无结果，如实记录",
        summary_text="本次未获可读材料。",
    )
    assert result["archive_intake"]["status"] == "delivered"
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
    assert sum("未引用的反证原文。" in body for body in files) == 1
    assert any("出处（仅链接）" in body and "https://example.com/only" in body for body in files)
    with pytest.raises(ValueError, match="source_text_required"):
        dispatch(store, "receive_research", **fields(sources=[{**sources[1], "text": ""}]))
