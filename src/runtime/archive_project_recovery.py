"""Correct one closed, unbound task whose host project ID names its existing archive project."""
from contextlib import closing
import sqlite3
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from runtime import research_ledger as ledger
from runtime.file_write_lock import file_write_lock, read_observed
from runtime.knowledge import Contract, encoded, guarded_path
from runtime.project_identity import canonical_project_id
from runtime.research_archive import BindContext, DISPLAY_LAYOUT, calendar_layout, calendar_parents, sha, source_label


class ExistingNote(Contract):
    name: str = Field(min_length=4, max_length=255)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_version_id: str = Field(default="", pattern=r"^(?:[a-f0-9]{64})?$")

    @model_validator(mode="after")
    def flat_markdown(self):
        if Path(self.name).name != self.name or "/" in self.name or chr(92) in self.name or not self.name.endswith(".md"):
            raise ValueError("existing_markdown_filename_required")
        return self


class ProjectRecovery(Contract):
    action: Literal["plan_project_recovery", "apply_project_recovery"]
    task_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,96}$")
    source_project_id: str = Field(pattern=r"^local-[a-f0-9]{32}$")
    project_id: str = Field(min_length=1, max_length=200)
    source_local_grant_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    local_grant_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    vault_grant_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    report_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    plan_id: str = Field(default="", pattern=r"^(?:[a-f0-9]{64})?$")
    existing_notes: list[ExistingNote] = Field(default_factory=list, max_length=102)


def _inputs(request):
    return request.model_dump(exclude={"action", "plan_id"})


def _existing_notes(engine, request, vault, folder, scoped, layout, project_dir):
    from runtime.archive_layout import _binding
    from runtime.knowledge_delivery import identity

    guarded_path(vault, folder)
    if not request.existing_notes:
        if folder.exists():
            raise ValueError("existing_task_folder_requires_adoption")
        return {}
    if not folder.is_dir():
        raise ValueError("existing_task_folder_missing")
    # The normal publisher must resolve the same calendar parents even if
    # another project or an owner with the same display title already exists.
    calendar = project_dir
    owner = [request.project_id]
    for level, name in calendar_parents(layout):
        calendar = calendar / name
        owner.append(name)
        _, bound = _binding(engine, vault, [level, *owner])
        if bound != calendar:
            raise ValueError("archive_calendar_directory_changed")
    notes = {n.name: n for n in request.existing_notes}
    if (len({n.casefold() for n in notes}) != len(request.existing_notes)
            or set(notes) != {p.name for p in folder.iterdir()}):
        raise ValueError("existing_archive_manifest_mismatch")
    versions = {r["version_id"]: dict(r) for r in scoped}
    sources = [n.source_version_id for n in notes.values() if n.source_version_id]
    if (sorted(sources) != sorted(versions)
            or {n.name for n in notes.values() if not n.source_version_id} != {"总报告.md", "资料导航.md"}
            or notes["总报告.md"].sha256 != request.report_sha256):
        raise ValueError("existing_archive_manifest_mismatch")
    parts = []
    files = {}
    reservations = []
    def reserve(logical, path):
        reservations.append({"owner":engine._owner_key(vault, logical), "path":str(path), "identity":identity(path)})
    common = [request.project_id, request.task_id]
    reserve(["task", *common], folder)
    for name, note in sorted(notes.items()):
        path = guarded_path(vault, folder / name, require_file=True)
        raw = read_observed(path, max_bytes=2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024 or sha(raw) != note.sha256:
            raise ValueError("destination_modified_preserved")
        files[name] = {"path":str(path), "identity":identity(path), "sha256":note.sha256}
        if note.source_version_id:
            row = versions[note.source_version_id]
            body = engine.assets._verified_text(row).encode("utf-8")
            offset = raw.find(body)
            if not body or offset < 0 or raw.find(body, offset + 1) >= 0:
                raise ValueError("existing_source_body_mismatch")
            parts.append({"version_id":row["version_id"], "text_version_id":row["version_id"],
                          "source_id":row["source_id"], "source_url":row["source_url"], "captured_at":row["captured_at"],
                          "raw_sha256":row["raw_sha256"], "original_sha256":row["raw_sha256"],
                          "raw_bytes":len(body), "raw_start":0, "raw_end":len(body),
                          "file":name, "export_start":offset, "export_end":offset+len(body),
                          "part_sha256":row["raw_sha256"], "source_label":source_label(row), "title":row["title"]})
            reserve(["source-text", *common, row["version_id"], 0], path)
        elif name == "总报告.md":
            reserve(["report", *common, "final"], path)
        else:
            reserve(["current-navigation", *common], path)
    with engine._connection() as db:
        for claim in reservations:
            path = Path(claim["path"])
            if db.execute("SELECT 1 FROM archive_display_names WHERE owner=? OR (parent=? AND name_key=?)",
                          (claim["owner"], str(path.parent).casefold(), path.name.casefold())).fetchone():
                raise ValueError("existing_archive_already_owned")
    return {"files": files, "parts": parts, "reservations": reservations, "layout": layout,
            "watermark": max(r["scope_watermark"] for r in scoped)}


def _facts(engine, request, record, conn, started):
    from runtime.archive_layout import _binding
    from runtime.knowledge_delivery import identity

    if not record or record.get("research_task_id") != request.task_id:
        raise ValueError("research_task_required")
    if record.get("archive_local_only"):
        raise ValueError("research_task_local_only")
    if request.source_project_id == request.project_id or record.get("project_id") != request.source_project_id:
        raise ValueError("historical_source_project_mismatch")
    if engine._context(request.task_id) or engine.store.for_task(request.task_id):
        raise ValueError("unbound_undelivered_task_required")

    original_root = engine._grant(request.source_local_grant_id, request.source_project_id)
    local = engine._grant(request.local_grant_id, request.project_id)
    vault = engine._grant(request.vault_grant_id, request.project_id)
    if original_root != local or identity(original_root) != identity(local) or local == vault:
        raise ValueError("same_original_local_root_required")
    _, project_dir = _binding(engine, vault, ["project", request.project_id])
    # Require an established project binding to these very roots. Shared
    # local paths or coincidentally matching project display names alone
    # cannot establish ownership of an unbound host task.
    with closing(sqlite3.connect(engine.store.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        owners = db.execute("""
            SELECT DISTINCT json_extract(c.payload,'$.project_id'),json_extract(c.payload,'$.project_name'),
                            v.root,v.identity
            FROM research_context c JOIN grants l ON l.id=json_extract(c.payload,'$.local_grant_id')
            LEFT JOIN grants v ON v.id=json_extract(c.payload,'$.vault_grant_id')
            WHERE l.root=? AND l.identity=?
        """, (str(local), encoded(identity(local)))).fetchall()
    if {canonical_project_id(row[0]) for row in owners} != {request.project_id}:
        raise ValueError("unambiguous_existing_project_binding_required")
    name = record.get("project_name")
    if not name or not any(r[1:] == (name, str(vault), encoded(identity(vault))) for r in owners):
        raise ValueError("existing_project_targets_required")

    closeout = record.get("closeout") or {}
    if record.get("status") not in {"recorded","recorded_with_gaps","accepted_for_decision"}:
        raise ValueError("closed_task_with_original_report_required")
    if not closeout.get("report_path") or not closeout.get("at") or not record.get("created_at"):
        raise ValueError("closed_task_with_original_report_required")
    report = guarded_path(local, closeout["report_path"], require_file=True)
    if report.suffix.lower() != ".md":
        raise ValueError("local_report_must_be_markdown")
    raw = read_observed(report, max_bytes=2 * 1024 * 1024 + 1)
    if not raw or len(raw) > 2 * 1024 * 1024 or sha(raw) != request.report_sha256:
        raise ValueError("historical_report_changed")
    raw.decode("utf-8")

    title = record.get("display_title")
    if not title:
        raise ValueError("original_task_title_required")
    layout = calendar_layout(record, title)
    target = project_dir.joinpath(*(name for _, name in calendar_parents(layout)), layout["directory_title"])

    scoped = conn.execute("""
        SELECT s.rowid AS scope_watermark,s.project_id,a.* FROM asset_scopes s JOIN assets a USING(version_id)
        WHERE s.task_id=? ORDER BY s.version_id,s.project_id
    """, (request.task_id,)).fetchall()
    allowed = {request.source_project_id, request.project_id} if started else {request.source_project_id}
    if not scoped or any(r["project_id"] not in allowed or r["kind"] == "report" for r in scoped):
        raise ValueError("unexpected_historical_source_scope")
    versions = []
    for row in scoped:
        engine.assets.assert_available(conn, dict(row))
        engine.assets._verified_text(dict(row))
        versions.append(row["version_id"])
    if len(versions) != len(set(versions)):
        raise ValueError("ambiguous_historical_source_scope")
    adoption = _existing_notes(engine, request, vault, target, scoped, layout, project_dir)
    return {
        "adoption": adoption, "request": _inputs(request), "project_name": name, "task_title": record["display_title"],
        "created_at": record["created_at"], "closed_at": closeout["at"],
        "revision": int(record["revision"]) - int(started),
        "report_path": str(report), "report_identity": identity(report),
        "local_root": str(local), "local_identity": identity(local),
        "vault_root": str(vault), "vault_identity": identity(vault),
        "vault_project_dir": str(project_dir.relative_to(vault)), "project_directory_identity": identity(project_dir),
        "version_ids": versions, "task_folder": str(target),
    }


def _result(plan, facts):
    req = facts["request"]
    common = {"task_id": req["task_id"], "project_id": req["project_id"]}
    return {"status": "project_corrected", "plan_id": plan, **common, "source_project_id":req["source_project_id"],
            "created_at": facts["created_at"], "version_ids": facts["version_ids"],
            "bind_request": {"action":"bind_context", **common, "project_name":facts["project_name"],
                             "task_title":facts["task_title"], "vault_required":True, "local_grant_id":req["local_grant_id"],
                             "local_report_path":facts["report_path"], "vault_grant_id":req["vault_grant_id"],
                             "vault_project_dir":facts["vault_project_dir"]},
            "submit_request": {"action":"submit_report", **common, "title":facts["task_title"],
                               "input_path":facts["report_path"], "input_sha256":req["report_sha256"]}}


def _claim_existing(engine, result, facts):
    """Commit all existing file references and name owners before exposing a context."""
    adoption = facts["adoption"]
    context = BindContext.model_validate(result["bind_request"]).model_dump(exclude={"action", "adopt_legacy_scopes"})
    task = context["task_id"]
    folder = Path(facts["task_folder"])
    files = adoption["files"]
    local = {"path":facts["report_path"], "identity":facts["report_identity"]}
    context.update(adoption["layout"], display_layout=DISPLAY_LAYOUT, context_revision=1, summary="summary_pending",
                   research="stopped", report=None, local={**local, "status":"pending"},
                   vault={**files["总报告.md"], "status":"pending"}, vault_relative=str(folder.relative_to(facts["vault_root"])),
                   attempts=0, retry_at=0, error_code="", observed_revision=0, remote_synced="not_applicable",
                   last_watermark=adoption["watermark"], project_recovery_plan=result["plan_id"],
                   project_identity={"source":"historical_project_recovery", "project_id":context["project_id"],
                                     "host_verified":False, "local_root":facts["local_root"]})
    key = sha(("project-recovery:" + result["plan_id"]).encode())
    members = adoption["parts"]
    names = ["资料导航.md", *(part["file"] for part in members)]
    record = {"status":"local_committed", "task_id":task, "count":len(members),
              "watermark":context["last_watermark"], "path":str(folder), "identity":adoption["reservations"][0]["identity"],
              "display_layout":DISPLAY_LAYOUT, "role":"existing_source_adoption", "navigation":"资料导航.md",
              "navigation_text":read_observed(folder / "资料导航.md").decode("utf-8"),
              "file_hashes":{n:files[n]["sha256"] for n in names}, "file_records":{n:files[n] for n in names}}
    from runtime.knowledge_delivery import identity
    with engine._connection() as db:
        for claim in adoption["reservations"]:
            path = Path(claim["path"])
            if identity(path) != claim["identity"]:
                raise ValueError("destination_replaced_preserved")
            if path != folder and sha(read_observed(path, max_bytes=2*1024*1024+1)) != files[path.name]["sha256"]:
                raise ValueError("destination_modified_preserved")
            db.execute("INSERT INTO archive_display_names VALUES(?,?,?,?)",
                       (claim["owner"], str(path.parent).casefold(), path.name.casefold(),
                        encoded({"path":str(path), "identity":claim["identity"]})))
        db.execute("INSERT INTO archive_rounds VALUES(?,?,?,?)", (key, task, context["last_watermark"], encoded(record)))
        for i, part in enumerate(members):
            db.execute("INSERT INTO archive_members VALUES(?,?,?)", (key, i, part["version_id"]))
            db.execute("INSERT INTO archive_parts VALUES(?,?,?)", (key, i, encoded(part)))
        db.execute("INSERT INTO research_context VALUES(?,?)", (task, encoded(context)))


def recover_project(engine, request):
    applying = request.action == "apply_project_recovery"
    if applying and not request.plan_id:
        raise ValueError("project_recovery_plan_required")
    # Match the archive bind lock order. An interrupted apply retains its
    # approved fingerprint in the ledger so a replay can finish either side.
    with file_write_lock(engine.root / ("archive-" + sha(request.task_id.encode()))), ledger._ledger_guard(request.task_id):
        record = ledger._read(request.task_id)
        journal = record.get("archive_project_recovery", {})
        if journal and journal.get("inputs") != _inputs(request):
            raise ValueError("different_recovery_already_recorded")
        if journal and applying and journal["plan_id"] != request.plan_id:
            raise ValueError("project_recovery_plan_changed")
        if journal.get("state") == "complete":
            return journal["result"]
        context = engine._context(request.task_id)
        if applying and journal and context and context.get("project_recovery_plan") == journal["plan_id"]:
            # Destination transaction committed. Only the final ledger write was interrupted.
            result = journal["result"]
            journal.update(state="complete")
            record.update(project_id=request.project_id, report_obligation="required")
            ledger._write(record)
            return result
        with engine.assets.connection() as conn:
            facts = _facts(engine, request, record, conn, bool(journal))
            plan = sha(encoded(facts).encode())
            if journal and plan != journal["plan_id"]:
                raise ValueError("project_recovery_plan_changed")
            if not applying:
                return {"status":"planned", "plan_id":plan, **facts}
            if request.plan_id != plan:
                raise ValueError("project_recovery_plan_changed")
            if not journal:
                journal = {"state":"in_progress", "inputs":_inputs(request), "plan_id":plan}
                journal["result"] = _result(plan, facts)
                if facts["adoption"]:
                    journal["result"]["existing_folder_adopted"] = facts["task_folder"]
                    journal["result"]["next_action"] = "submit_report"
                record["archive_project_recovery"] = journal
                ledger._write(record)
            changed = conn.execute("UPDATE asset_scopes SET project_id=? WHERE project_id=? AND task_id=?",
                                   (request.project_id, request.source_project_id, request.task_id)).rowcount
            if changed:
                conn.execute("UPDATE knowledge_meta SET value=value+1 WHERE key='generation'")
                conn.execute("INSERT INTO archive_dirty VALUES(?,1) ON CONFLICT(task_id) DO UPDATE SET revision=revision+1",
                             (request.task_id,))
        result = journal["result"]
        if facts["adoption"]:
            _claim_existing(engine, result, facts)
        journal.update(state="complete", result=result)
        record.update(project_id=request.project_id, report_obligation="required")
        ledger._write(record)
        return result
