"""单项修正须保留历史任务、原授权与既有知识库文件。"""
import hashlib
from pathlib import Path

import pytest

from runtime import research_ledger as ledger
from runtime.knowledge_delivery import Authorize, DeliveryStore, execute
from runtime.research_archive import BindContext, SubmitReport
from runtime.archive_project_recovery import ProjectRecovery

OLD = "local-" + "1" * 32
TASK = "recovery-task"
STAMP = "2026-11-26T21:59:54+08:00"


@pytest.fixture
def history(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setenv("KR_STATE_DIR", str(state))
    monkeypatch.setenv("KR_EVIDENCE_ROOT", str(state / "evidence_assets"))
    monkeypatch.setenv("KR_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setattr(ledger, "_now", lambda: STAMP)
    store = DeliveryStore()
    local = tmp_path / "reports"
    vault = tmp_path / "vault"
    local.mkdir()
    vault.mkdir()

    def grant(root, project):
        return execute(Authorize(action="authorize_destination", approved_root=str(root), project_id=project), store)["grant_id"]

    previous = grant(local, OLD)
    current = grant(local, "project-a")
    destination = grant(vault, "project-a")
    ledger.open_task(objective="早先交付", budget="fast", considered=[], task_id="prior", project_id="project-a", project_name="项目甲")
    execute(BindContext(action="bind_context", task_id="prior", project_id="project-a", project_name="项目甲",
                        task_title="早先交付", local_grant_id=current, local_report_path=str(local / "prior.md"),
                        vault_grant_id=destination), store)
    report = local / "historical.md"
    report.write_bytes("原始报告\r\n".encode())
    record = ledger.open_task(objective="旧任务", display_title="旧任务", budget="fast", considered=[], task_id=TASK, project_id=OLD, project_name="项目甲")
    record.update(closeout={"at": STAMP, "report_path": str(report)}, status="recorded_with_gaps")
    ledger._write(record)
    ref = store.assets.put("https://example.org/item", "已固定的正文", title="参考资料")
    store.assets.reference_many([ref["version_id"]], TASK, project_id=OLD, task_id=TASK)
    request = ProjectRecovery(action="plan_project_recovery", task_id=TASK, project_id="project-a",
                              source_project_id=OLD, source_local_grant_id=previous, local_grant_id=current,
                              vault_grant_id=destination, report_sha256=hashlib.sha256(report.read_bytes()).hexdigest())
    return store, request, report, vault, ref["version_id"]


def test_correct_one_task_then_deliver_original(history):
    store, request, report, vault, version = history
    plan = execute(request, store)
    assert plan["version_ids"] == [version] and ledger._read(TASK)["project_id"] == OLD
    apply = request.model_copy(update={"action": "apply_project_recovery", "plan_id": plan["plan_id"]})
    result = execute(apply, store)
    assert result["status"] == "project_corrected"
    assert execute(apply, store) == result
    assert ledger._read(TASK)["created_at"] == STAMP
    execute(BindContext.model_validate(result["bind_request"]), store)
    delivered = execute(SubmitReport.model_validate(result["submit_request"]), store)
    assert delivered["completion"] == "complete"
    assert delivered["rounds"][0]["count"] == 1
    assert Path(delivered["vault"]["path"]).read_bytes() == report.read_bytes()
    assert "11月26日" in Path(delivered["vault"]["path"]).parts
    assert execute(apply, store) == result


@pytest.mark.parametrize("change", ["local_only", "content", "revocation", "closed_path", "wrong_root", "new_source", "foreign_project", "stale_revision"])
def test_stale_or_unauthorized_plan_never_claims_a_task(history, tmp_path, change):
    store, request, report, vault, version = history
    plan = execute(request, store)
    apply = request.model_copy(update={"action":"apply_project_recovery", "plan_id":plan["plan_id"]})
    if change == "revocation":
        store.revoke(request.vault_grant_id)
    elif change == "content":
        report.write_text("更改", encoding="utf8")
    elif change == "wrong_root":
        wrong = tmp_path / "separate"
        wrong.mkdir()
        grant = store.authorize(Authorize(action="authorize_destination", approved_root=str(wrong), project_id=OLD))
        apply = apply.model_copy(update={"source_local_grant_id":grant["grant_id"]})
    elif change in {"foreign_project", "new_source"}:
        ref = store.assets.put("https://example.org/different", "别的内容")
        store.assets.reference_many([ref["version_id"]], TASK, task_id=TASK, project_id=OLD if change=="new_source" else "third")
    else:
        record = ledger._read(TASK)
        if change == "closed_path":
            record["closeout"]["report_path"] = str(tmp_path / "outside.md")
        if change == "local_only":
            record["archive_local_only"] = True
        ledger._write(record)
    with pytest.raises((ValueError, OSError)):
        execute(apply, store)
    assert ledger._read(TASK)["project_id"] == OLD
    assert not list(vault.rglob("总报告.md"))


def test_resume_after_sources_commit(history, monkeypatch):
    store, request, _, _, _ = history
    plan = execute(request, store)
    apply = request.model_copy(update={"action":"apply_project_recovery", "plan_id":plan["plan_id"]})
    write = ledger._write

    def fail_final(record):
        if record["project_id"] == "project-a":
            raise OSError("simulated interruption")
        return write(record)

    monkeypatch.setattr(ledger, "_write", fail_final)
    with pytest.raises(OSError):
        execute(apply, store)
    assert ledger._read(TASK)["project_id"] == OLD
    monkeypatch.setattr(ledger, "_write", write)
    assert execute(apply, store)["status"] == "project_corrected"
    assert ledger._read(TASK)["project_id"] == "project-a"


def existing_manifest(history):
    from runtime.archive_project_recovery import ExistingNote
    store, request, report, _, version = history
    folder = Path(execute(request, store)["task_folder"])
    folder.mkdir()
    body = store.assets.fetch(version)["text"].encode("utf-8")
    files = {"总报告.md":report.read_bytes(), "原文.md":b"# Source\n"+body, "资料导航.md":b"[Source](source.md)"}
    notes = []
    for name, raw in files.items():
        (folder / name).write_bytes(raw)
        notes.append(ExistingNote(name=name, sha256=hashlib.sha256(raw).hexdigest(),
                                  source_version_id=version if name == "原文.md" else ""))
    return folder, request.model_copy(update={"existing_notes":notes})


def test_claim_existing_and_submit_without_republishing(history):
    store, _, _, _, _ = history
    folder, request = existing_manifest(history)
    def snapshot():
        return {p.name:(p.stat().st_ino,p.read_bytes()) for p in folder.iterdir()}
    original = snapshot()
    plan = execute(request, store)
    apply = request.model_copy(update={"action":"apply_project_recovery", "plan_id":plan["plan_id"]})
    result = execute(apply, store)
    assert result["existing_folder_adopted"] == str(folder)
    delivered = execute(SubmitReport.model_validate(result["submit_request"]), store)
    assert delivered["completion"] == "complete" and delivered["source_delivery"]["status"] == "vault_committed"
    assert len(delivered["rounds"]) == 1 and delivered["rounds"][0]["count"] == 1
    assert Path(delivered["vault"]["path"]).parent == folder
    assert execute(apply, store) == result and snapshot() == original


@pytest.mark.parametrize("change", ["missing_manifest","changed","replaced","deleted","extra","source_mismatch","foreign_owner"])
def test_refuse_changed_existing_notes(history, change):
    store, _, _, _, _ = history
    folder, request = existing_manifest(history)
    plan = execute(request, store)
    source = folder / "原文.md"
    if change == "missing_manifest":
        request = request.model_copy(update={"existing_notes":[]})
    elif change == "changed":
        source.write_bytes(b"user edit")
    elif change == "replaced":
        replacement = folder.parent / "replaced.md"
        replacement.write_bytes(source.read_bytes())
        replacement.replace(source)
    elif change == "deleted":
        source.unlink()
    elif change == "extra":
        (folder / "private.md").write_bytes(b"private note")
    elif change == "source_mismatch":
        source.write_bytes(b"different body")
        next(n for n in request.existing_notes if n.source_version_id).sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    elif change == "foreign_owner":
        with store.connection() as conn:
            conn.execute("insert into archive_display_names values(?,?,?,?)",
                         ("other-owner",str(folder.parent).casefold(),folder.name.casefold(),"{}"))
    before = {p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError):
        execute(request.model_copy(update={"action":"apply_project_recovery","plan_id":plan["plan_id"]}), store)
    assert ledger._read(TASK)["project_id"] == OLD
    assert before == {p.name:p.read_bytes() for p in folder.iterdir()}


def test_deleted_existing_report_is_not_recreated_after_claim(history):
    store, _, _, _, _ = history
    folder, request = existing_manifest(history)
    plan = execute(request, store)
    result = execute(request.model_copy(update={"action":"apply_project_recovery","plan_id":plan["plan_id"]}), store)
    (folder / "总报告.md").unlink()
    delivered = execute(SubmitReport.model_validate(result["submit_request"]), store)
    assert delivered["completion"] == "incomplete" and delivered["error_code"] == "destination_missing_preserved_no_recreation"
    assert not (folder / "总报告.md").exists()


def test_resume_existing_after_destination_commit(history, monkeypatch):
    store, _, _, _, _ = history
    _, request = existing_manifest(history)
    plan = execute(request, store)
    apply = request.model_copy(update={"action":"apply_project_recovery","plan_id":plan["plan_id"]})
    write = ledger._write
    def fail_final(record):
        if record["project_id"] != OLD:
            raise OSError("interrupted")
        return write(record)
    monkeypatch.setattr(ledger, "_write", fail_final)
    with pytest.raises(OSError):
        execute(apply, store)
    monkeypatch.setattr(ledger, "_write", write)
    result = execute(apply, store)
    delivered = execute(SubmitReport.model_validate(result["submit_request"]), store)
    assert delivered["completion"] == "complete" and len(delivered["rounds"]) == 1
