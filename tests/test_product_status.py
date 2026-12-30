import json
import os
from pathlib import Path
import time

from onboarding import product_status
from runtime.media_cache import media_cache_subdir, record_media_cache_entry


def test_connection_and_distribution_states_never_claim_component_uninstalled():
    rows = product_status._control_plane_capabilities([], [
        {'id': 'opencli', 'label': 'OpenCLI', 'status': 'needs_connection'},
        {'id': 'browser_link', 'label': 'Browser Link', 'status': 'distribution_pending'}])
    assert rows[0]['state'] == 'needs_connection' and '连接' in rows[0]['detail']
    assert rows[1]['state'] == 'distribution_pending' and '分发' in rows[1]['detail']


def test_capability_packs_report_configuration_without_values() -> None:
    snapshot = {
        "fields": [
            {"key": "TAVILY_API_KEY", "configured": True},
            {"key": "DASHSCOPE_API_KEY", "configured": False},
        ]
    }

    rows = {row["id"]: row for row in product_status.capability_packs(snapshot)}

    assert rows["core_web"]["status"] == "ready"
    assert rows["content_intelligence"]["status"] == "optional"
    assert rows["accounts_browser"]["status"] == "on_call_check"
    assert "diagnostics_privacy" not in rows
    assert rows["core_web"]["tool_count"] == 4
    assert "TAVILY_API_KEY" not in str(rows)


def test_console_guides_and_dashboard_never_expose_configuration_or_task_content(tmp_path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("TAVILY_API_KEY=private-value\n", encoding="utf-8")
    monkeypatch.setattr(product_status, "public_snapshot", lambda: {"fields": [{"key": "TAVILY_API_KEY", "configured": True}]})
    monkeypatch.setattr(product_status, "public_provider_guides", lambda: [{"id": "tavily", "configured": True, "official_url": "https://example.test", "steps": ["step"]}])
    monkeypatch.setattr(
        product_status,
        "_dashboard_task_activity",
        lambda since: {
            "available": True,
            "completed": 2,
            "active": 1,
            "active_tasks": [{"label": "视频转写", "platform": "B 站", "status": "running", "status_label": "处理中", "updated_label": "刚刚更新", "duration_seconds": 3}],
            "recent_tasks": [{"label": "视频转写", "platform": "B 站", "status": "completed", "status_label": "已完成", "updated_label": "1 分钟前更新", "duration_seconds": 12}],
        },
    )
    monkeypatch.setattr(product_status, "_dashboard_trace_activity", lambda since: {"available": True, "successful": 3, "top_tools": [{"label": "kr_research", "count": 3}]})
    monkeypatch.setattr(product_status, "_dashboard_usage_activity", lambda since: {"available": True, "top_capabilities": [{"label": "vision", "count": 1}]})

    guide_snapshot = product_status.console_configuration_snapshot()
    dashboard = product_status.dashboard_snapshot()
    rendered = json.dumps({"guide_snapshot": guide_snapshot, "dashboard": dashboard}, ensure_ascii=False)

    assert guide_snapshot["providers"][0]["id"] == "tavily"
    assert dashboard["activity"]["tasks"]["active"] == 1
    assert dashboard["activity"]["tasks"]["recent_tasks"][0]["label"] == "视频转写"
    assert dashboard["next_action"]["view"] == "services"
    states = {row["id"]: row for row in dashboard["control_plane"]["capabilities"]}
    assert states["core_web"]["detail"] == "已接入"
    assert states["accounts_browser"]["detail"] == "调用时核验"
    assert "private-value" not in rendered
    assert "target" not in rendered


def test_partial_body_progress_is_readable_without_internal_metadata():
    row = {"task_type": "durable_content_detail", "platform": "小红书", "status": "running",
           "updated_at": 20, "created_at": 1, "started_at": 2, "finished_at": None,
           "metadata_json": json.dumps({"collection_available": True, "private": "secret"}), "error_code": ""}
    result = product_status._public_task_row(row, now=30)
    assert result["status_label"] == "正文已保存，正在补充识别"
    assert "secret" not in json.dumps(result)
    row.update(status="failed", error_code="paid_budget_not_configured")
    assert product_status._public_task_row(row, now=30)["status_label"] == "费用额度未授权或已用完"


def test_dashboard_task_activity_exposes_only_sanitized_task_progress(tmp_path, monkeypatch) -> None:
    database = tmp_path / "tasks.sqlite3"
    monkeypatch.setenv("KR_TASK_DB_PATH", str(database))
    connection = __import__("sqlite3").connect(database)
    connection.execute(
        """CREATE TABLE runtime_tasks (
        task_id TEXT PRIMARY KEY, task_type TEXT, platform TEXT, status TEXT,
        target TEXT, content_id TEXT, created_at REAL, updated_at REAL,
        started_at REAL, finished_at REAL, attempts INTEGER, max_attempts INTEGER,
        result_path TEXT, error TEXT, error_code TEXT, metadata_json TEXT)"""
    )
    now = time.time()
    connection.execute(
        "INSERT INTO runtime_tasks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("private-task-id", "bilibili_transcribe", "private-platform", "running", "https://private.example", "private-content", now - 12, now, now - 10, None, 1, 2, "C:/private", "private-error", "RuntimeError", "{}"),
    )
    connection.commit()
    connection.close()

    activity = product_status._dashboard_task_activity(now - 86400)
    rendered = json.dumps(activity, ensure_ascii=False)

    assert activity["active"] == 1
    assert activity["active_tasks"] == [{"label": "视频转写", "platform": "B 站", "status": "running", "status_label": "处理中", "updated_label": "刚刚更新", "duration_seconds": 10}]
    assert "private" not in rendered
    assert "target" not in rendered


def test_control_plane_never_claims_remote_provider_health() -> None:
    rows = product_status._control_plane_capabilities(
        [
            {"id": "core_web", "label": "核心网页研究", "status": "ready"},
            {"id": "accounts_browser", "label": "平台账号与浏览器", "status": "needs_interaction"},
        ],
        [{"id": "browser", "label": "Playwright Chromium", "status": "not_installed"}],
    )

    by_id = {row["id"]: row for row in rows}
    assert by_id["core_web"] == {"id": "core_web", "label": "核心网页研究", "state": "connected", "detail": "已接入"}
    assert by_id["accounts_browser"]["state"] == "manual"
    assert by_id["browser"]["detail"] == "尚未安装"


def test_storage_summary_does_not_scan_source_checkout_without_product_data_root(monkeypatch) -> None:
    monkeypatch.delenv("KR_DATA_ROOT", raising=False)

    summary = product_status.storage_summary()

    assert summary["available"] is False
    assert summary["categories"] == []
    assert product_status.expired_media_cleanup(apply=True)["status"] == "SKIPPED"


def test_installation_summary_is_sanitized_and_only_uses_the_install_root(tmp_path, monkeypatch) -> None:
    install_root = tmp_path / "install"
    data_root = tmp_path / "private-data"
    data_root.mkdir(parents=True)
    (install_root / "backup").mkdir(parents=True)
    (install_root / "backup" / "active.previous.json").write_text("{}", encoding="utf-8")
    (install_root / "active.json").write_text(
        '{"schema":"knowledgeradar-active-install/v1","version":"0.1.0a8","channel":"stable","data_root":"'
        + str(data_root).replace("\\", "\\\\")
        + '","data_root_hash":"private-hash"}',
        encoding="utf-8",
    )
    monkeypatch.setenv("KR_INSTALL_ROOT", str(install_root))

    summary = product_status.installation_summary()

    assert summary["available"] is True
    assert summary["version"] == "0.1.0a8"
    assert summary["data_root_present"] is True
    assert str(data_root) not in str(summary)


def test_storage_summary_uses_manifest_and_does_not_double_count_media_cache(tmp_path, monkeypatch) -> None:
    data_root = tmp_path / "data"
    cache_root = data_root / "state" / "media_cache"
    (data_root / "state").mkdir(parents=True)
    (data_root / "state" / "task.json").write_bytes(b"task")
    cache_root.mkdir()
    (cache_root / "cached.mp4").write_bytes(b"media")
    monkeypatch.setenv("KR_DATA_ROOT", str(data_root))
    monkeypatch.setenv("KR_MEDIA_CACHE_DIR", str(cache_root))
    monkeypatch.setenv("KR_PROJECT_ROOT", str(Path(__file__).resolve().parents[1]))

    summary = product_status.storage_summary()
    rows = {row["id"]: row for row in summary["categories"]}

    assert rows["state"]["bytes"] == len(b"task")
    assert rows["media_cache"]["bytes"] == len(b"media")
    assert summary["total_bytes"] == len(b"task") + len(b"media")


def test_per_profile_counts_registered_browser_subset_without_exporting_paths(tmp_path, monkeypatch):
    from runtime import profile_registry
    data = tmp_path / "data"
    one = data / "browser_data" / "A"
    two = data / "browser_data" / "B"
    one.mkdir(parents=True)
    two.mkdir()
    (one / "state").write_bytes(b"aaaa")
    (two / "state").write_bytes(b"bb")
    monkeypatch.setenv("KR_DATA_ROOT", str(data))
    monkeypatch.setenv("KR_MEDIA_CACHE_DIR", str(data / "state" / "media_cache"))
    monkeypatch.setattr(profile_registry, "profile_registry_internal", lambda: {"raw": {"profiles": [
        {"profile_id": "A", "profile_dir": str(one)}, {"profile_id": "B", "profile_dir": str(two)},
        {"profile_id": "external", "profile_dir": str(tmp_path / "private")},
    ]}})
    summary = product_status.storage_summary()
    assert {p["profile_id"]: p["bytes"] for p in summary["per_profile"]} == {"A": 4, "B": 2, "external": 0}
    assert summary["per_profile_bytes"] == 6
    assert summary["total_bytes"] == 6
    assert str(tmp_path) not in str(summary)


def test_shared_profile_alias_is_counted_once_and_attributed_to_active_account(tmp_path, monkeypatch):
    from runtime import profile_registry
    browser = tmp_path / "browser_data" / "A"
    child = browser / "nested"
    child.mkdir(parents=True)
    (child / "file").write_bytes(b"aaaa")
    monkeypatch.setenv("KR_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("KR_MEDIA_CACHE_DIR", str(tmp_path / "state" / "media_cache"))
    monkeypatch.setattr(profile_registry, "profile_registry_internal", lambda: {"raw": {"profiles": [
        {"profile_id": "old_alias", "profile_dir": str(browser), "account_pool_member": False},
        {"profile_id": "current", "profile_dir": str(browser), "account_pool_member": True},
        {"profile_id": "nested", "profile_dir": str(child)},
    ]}})
    summary = product_status.storage_summary()
    rows = {row["profile_id"]: row for row in summary["per_profile"]}
    assert rows["current"]["bytes"] == 4
    assert rows["old_alias"]["status"] == rows["nested"]["status"] == "shared_directory"
    assert rows["old_alias"]["shared_with_profile_id"] == rows["nested"]["shared_with_profile_id"] == "current"
    assert summary["per_profile_bytes"] == summary["total_bytes"] == 4


def test_product_media_cleanup_quarantines_only_manifest_known_expired_files(tmp_path, monkeypatch) -> None:
    data_root = tmp_path / "data"
    cache_root = data_root / "state" / "media_cache"
    monkeypatch.setenv("KR_DATA_ROOT", str(data_root))
    monkeypatch.setenv("KR_MEDIA_CACHE_DIR", str(cache_root))
    known = media_cache_subdir("video", content_id="known") / "old.mp4"
    unknown = media_cache_subdir("video", content_id="unknown") / "old.mp4"
    known.write_bytes(b"known")
    unknown.write_bytes(b"unknown")
    old = time.time() - 3600
    os.utime(known, (old, old))
    os.utime(unknown, (old, old))
    record_media_cache_entry(known, kind="video", ttl_seconds=10)
    from runtime.storage_lifecycle import StorageLeases
    StorageLeases().release(known.parent)
    StorageLeases().release(unknown.parent)

    plan = product_status.expired_media_cleanup(apply=False)
    applied = product_status.expired_media_cleanup(apply=True)

    assert plan["status"] == "PLAN"
    assert plan["expired_file_count"] == 1
    assert applied["status"] == "QUARANTINED"
    assert not known.exists()
    assert unknown.exists()
    assert any((data_root / "quarantine").rglob("old.mp4"))


def test_optional_capability_and_diagnostic_status_never_expose_paths_or_values(tmp_path, monkeypatch) -> None:
    data_root = tmp_path / "private-data"
    bridge = data_root / "capabilities" / "xhs-bridge"
    bridge.mkdir(parents=True)
    (bridge / "xhs_mcp_bridge.cjs").write_text("private bridge", encoding="utf-8")
    (data_root / "playwright").mkdir()
    (data_root / "state").mkdir(exist_ok=True)
    (data_root / "state" / "capabilities.json").write_text(
        '{"schema":"knowledgeradar-capability-state/v1","capabilities":{"browser":{"status":"APPLIED"},"xhs_bridge":{"status":"APPLIED"}}}',
        encoding="utf-8",
    )
    monkeypatch.setenv("KR_DATA_ROOT", str(data_root))
    monkeypatch.setattr(product_status, "installation_summary", lambda: {"available": True, "message": "ok"})
    monkeypatch.setattr(product_status, "public_snapshot", lambda: {"fields": [{"key": "TAVILY_API_KEY", "configured": True}]})

    monkeypatch.setattr("runtime.xhs_opencli.connection_status", lambda: {"connected": False})
    optional = product_status.optional_capabilities()
    diagnostic = product_status.diagnostic_snapshot()

    states = {row["id"]: row["status"] for row in optional}
    assert states["browser"] == "not_installed"  # Empty directory and APPLIED history do not prove a browser binary.
    assert states["xhs_bridge"] == "needs_connection"  # Legacy bridge files do not prove an OpenCLI connection.
    assert {"media_downloader", "transcription_model", "docling"}.issubset(states)
    assert str(data_root) not in json.dumps(diagnostic)
    assert "private bridge" not in json.dumps(diagnostic)


def test_local_component_catalog_groups_everything_by_user_goal(tmp_path, monkeypatch) -> None:
    data_root = tmp_path / "private-data"
    model_cache = data_root / "models" / "whisper"
    model_cache.mkdir(parents=True)
    snapshot = model_cache / "models--Systran--faster-whisper-base" / "snapshots" / "fixture"
    snapshot.mkdir(parents=True)
    for filename in ("model.bin", "config.json", "tokenizer.json"):
        (snapshot / filename).write_bytes(b"cached")
    monkeypatch.setenv("KR_DATA_ROOT", str(data_root))
    monkeypatch.setenv("KR_STATE_DIR", str(data_root))
    monkeypatch.setattr(product_status, "resolve_managed_chrome", lambda: None)
    monkeypatch.setattr(product_status.shutil, "which", lambda name: "node.exe" if name == "node" else None)

    catalog = product_status.local_component_catalog()
    rendered = json.dumps(catalog, ensure_ascii=False)

    groups = {group["id"]: group for group in catalog["groups"]}
    all_items = {item["id"]: item for group in groups.values() for item in group["items"]}

    assert set(groups) == {"web_automation", "platform_sessions", "media_understanding", "knowledge_archive"}
    assert {item['id'] for item in groups['knowledge_archive']['items']}=={'obsidian'}
    assert {"browser"} == {item["id"] for item in groups["web_automation"]["items"]}
    assert {"chrome", "node", "xhs_bridge", "browser_link"} == {item["id"] for item in groups["platform_sessions"]["items"]}
    assert {"media_downloader", "transcription_model", "docling", "ffmpeg"} == {item["id"] for item in groups["media_understanding"]["items"]}
    assert "experimental" not in groups
    assert all_items["transcription_model"]["status"] == "not_installed"
    assert all_items["node"]["install_mode"] == "guided"
    assert all_items["transcription_model"]["install_mode"] == "managed"
    assert str(data_root) not in rendered


def test_optional_media_components_are_not_downloaded_with_the_plugin_body() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    dependencies = pyproject.read_text(encoding="utf-8")
    installer = Path(__file__).resolve().parents[1] / "scripts" / "product_install.py"
    installer_source = installer.read_text(encoding="utf-8")

    assert '"faster-whisper>=1.1,<2.0"' not in dependencies
    assert '"yt-dlp>=2024.8.6"' not in dependencies
    assert '"transcription_runtime"' not in installer_source
    assert '"transcription_model"' in installer_source


def test_development_console_reports_source_instead_of_active_install(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("KR_CONSOLE_ROLE", "dev")
    monkeypatch.setenv("KR_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("KR_INSTALL_ROOT", str(tmp_path / "not-an-install"))
    monkeypatch.setattr("runtime.task_service.source_identity", lambda: "a" * 64)
    summary = product_status.installation_summary()
    assert summary["role"] == "dev" and summary["version"] == "源码 " + "a" * 12
    assert "尚未安装" in summary["channel"]
    assert str(tmp_path) not in json.dumps(summary)


def test_data_move_console_plan_is_sanitized(monkeypatch) -> None:
    monkeypatch.setattr(
        product_status,
        "_run_product_installer",
        lambda arguments, *, timeout: {
            "status": "PLAN",
            "source": {"files": 4, "bytes": 9, "path_hash": "private"},
            "target": {"exists": False, "free_bytes": 20},
            "required_free_bytes": 18,
            "browser_lock_relative_paths": ["browser_data/SingletonLock"],
            "confirmation_token": "plan-token",
        },
    )

    plan = product_status.data_root_move_console_plan("D:\\new-data")

    assert plan["source"] == {"files": 4, "bytes": 9}
    assert plan["browser_lock_count"] == 1
    assert "path_hash" not in json.dumps(plan)


def test_component_labels_show_live_mismatch_and_separate_preview(monkeypatch):
    from runtime import browser_link, xhs_opencli
    monkeypatch.setattr(browser_link.BrowserLink, 'health', lambda self: {
        'ok':False, 'connected':True, 'code':'browser_link_capability_mismatch'})
    monkeypatch.setattr(xhs_opencli, 'connection_status', lambda: {
        'connected':False, 'connection_reason':'extension_identity_mismatch', 'observed_version':'9.9.9'})
    monkeypatch.setenv('KR_CONSOLE_ROLE','stable')
    items = {c['id']:c for c in product_status.optional_capabilities()}
    assert '重新加载' in items['browser_link']['status_label']
    assert '版本不兼容' in items['xhs_bridge']['status_label']
    assert 'BOSS' in items['xhs_bridge']['description'] and 'BOSS' not in items['browser_link']['description']
    monkeypatch.setenv('KR_CONSOLE_ROLE','dev')
    monkeypatch.setattr(browser_link.BrowserLink,'health',lambda self:{'ok':False,'code':'native_host_unavailable'})
    monkeypatch.setattr(xhs_opencli,'connection_status',lambda:{'connected':False,'connection_reason':'binding_missing'})
    for item in product_status.optional_capabilities():
        if item['id'] in ('xhs_bridge','browser_link'):
            assert '预览' in item['status_label'] and '正式' in item['status_label']


def test_provider_history_keeps_success_and_failure_without_private_payload(tmp_path):
    import json, time
    from datetime import datetime, timezone
    from runtime.activity_index import trace_activity
    trace = tmp_path / 'events.jsonl'
    db = tmp_path / 'activity.db'
    now = int(time.time())
    for at, outcome in [(now-10, 'usable_results'), (now, 'rate_limited')]:
        with trace.open('a',encoding='utf8') as stream:
            stream.write(json.dumps({'timestamp':datetime.fromtimestamp(at,timezone.utc).isoformat(),
                'event_type':'provider_attempt','parent_trace_id':'child','metadata':{
                'provider_id':'ddgs','outcome':outcome,'query':'private-sentinel'}})+'\n')
        summary=trace_activity(trace,now-60,database=db)
    assert summary['observations']==[{'label':'DDGS · 候选','at':now,'outcome':'rate_limited','success':now-10}]
    assert not summary['successful'] and b'private-sentinel' not in db.read_bytes()
    assert not trace_activity(trace,now-5,database=db)['observations'][0]['success']


def test_archive_attention_never_confuses_optional_vault_with_missing(tmp_path,monkeypatch):
    import sqlite3
    from onboarding.product_status import _archive_attention
    monkeypatch.setenv('KR_STATE_DIR',str(tmp_path))
    assert _archive_attention() is None
    folder=tmp_path/'knowledge_delivery'
    folder.mkdir()
    with sqlite3.connect(folder/'delivery.sqlite3') as db:
        db.executescript('''CREATE TABLE intake_items(state TEXT); INSERT INTO intake_items VALUES ('waiting_project');
            CREATE TABLE research_context(payload TEXT);
            INSERT INTO research_context VALUES ('{"vault":{"status":"not_configured"},"vault_required":false}'),
            ('{"vault":{"status":"not_configured"},"vault_required":true}'),
            ('{"error_code":"destination_missing_preserved_no_recreation"}');''')
    assert _archive_attention()==dict(waiting_project=1,required_vault_missing=1,missing_destination=1)
