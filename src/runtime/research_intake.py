"""Persist completed research from independent producers before attempting file delivery."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime
import hashlib
import logging
from pathlib import Path
import re
import sqlite3
import time
from types import SimpleNamespace
from typing import Literal

from pydantic import Field, field_validator, model_validator
from runtime.file_write_lock import file_write_lock
from runtime.knowledge import Contract, encoded, guarded_path
from runtime.research_archive import BindContext, ResearchArchive, SubmitReport
from runtime import research_ledger as ledger
from runtime.project_identity import canonical_project_id


class ConfigureArchive(Contract):
    action: Literal["configure_research_archive"]
    project_id: str = Field(min_length=1, max_length=200)
    project_name: str = Field(min_length=1, max_length=80)
    local_grant_id: str = Field(pattern="^[a-f0-9]{32}$")
    vault_grant_id: str = Field(pattern="^[a-f0-9]{32}$")
    vault_project_dir: str = Field(min_length=1, max_length=120)
    enable_inbox: bool = False


class IntakeStatus(Contract):
    action: Literal["research_intake_status"]
    project_id: str = Field(min_length=1, max_length=200)
    producer: str = Field(min_length=1, max_length=96)
    source_task_id: str = Field(min_length=1, max_length=240)
    version: str = Field(default="final", min_length=1, max_length=48)


class IntakeSource(Contract):
    """One exportable source as observed by the producer; intake never refetches it."""
    title: str = Field(min_length=1, max_length=200)
    reference: str = Field(min_length=1, max_length=500)
    url: str = Field(default="", max_length=2000)
    coverage: Literal["link_only", "excerpt", "document_text"]
    text: str = Field(default="", max_length=2 * 1024 * 1024)

    @field_validator("url")
    @classmethod
    def safe_url(cls, value):
        if not value:
            return ""
        from generic_web.url_policy import public_addresses
        from kr_core.source_urls import canonical_url
        public_addresses(value, resolve=False)
        return canonical_url(value)

    @model_validator(mode="after")
    def require_observed_content(self):
        if self.coverage == "link_only":
            if self.text or not self.url:
                raise ValueError("link_only_requires_url_without_text")
        elif not self.text.strip():
            raise ValueError("source_text_required")
        return self


class ReceiveResearch(IntakeStatus):
    action: Literal["receive_research"]
    source_class: Literal["kr_native", "codex_official", "external_plugin"]
    title: str = Field(min_length=1, max_length=80)
    occurred_at: str = Field(
        description="Original task time, ISO 8601 with timezone; never use import time."
    )
    result_state: Literal[
        "awaiting_summary", "completed", "partial", "cancelled", "no_result"
    ] = "completed"
    content: str = Field(default="", max_length=2 * 1024 * 1024)
    research_task_id: str = Field(default="", pattern="^(?:[A-Za-z0-9_-]{1,96})?$")
    local_report_path: str = Field(default="", max_length=1024)
    local_only: bool = False
    tools: list[str] = Field(default_factory=list, max_length=40)

    sources: list[IntakeSource] = Field(default_factory=list, max_length=100,
        description="Producer-observed sources, including uncited material. Link-only entries carry no document text.")

    @field_validator("occurred_at")
    @classmethod
    def with_offset(cls, value):
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError("original_timezone_required")
        return stamp.isoformat()

    @field_validator("content")
    @classmethod
    def bounded_body(cls, value):
        if len(value.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("report_too_large")
        return value

    @model_validator(mode="after")
    def require_actual_summary(self):
        if (self.result_state == "awaiting_summary") != (not self.content.strip()):
            raise ValueError(
                "pending_record_must_be_empty_and_final_record_requires_summary"
            )
        if self.sources and self.result_state == "awaiting_summary":
            raise ValueError("submit_sources_with_completed_result")
        if sum(len(item.text.encode("utf-8")) for item in self.sources) > 2 * 1024 * 1024:
            raise ValueError("combined_source_text_too_large")
        return self

    @field_validator("tools")
    @classmethod
    def bounded_tools(cls, value):
        if any(not tool.strip() or len(tool) > 120 for tool in value):
            raise ValueError("invalid_producer_name")
        return list(dict.fromkeys(value))


def digest(parts):
    return hashlib.sha256(encoded(parts).encode()).hexdigest()


def receipt_id(request):
    return digest(
        [request.project_id, request.producer, request.source_task_id, request.version]
    )


def inbox_leaf(project):
    if (
        re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", project)
        and not Path(project).is_reserved()
    ):
        return project
    return "project-" + digest([project])


class ResearchIntake:
    def __init__(self, store):
        self.store = store
        self.archive = ResearchArchive(store)
        self.inbox_root = store.root.parent / "research_inbox"

    def _ensure(self):
        with self.store.connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS intake_projects(project TEXT PRIMARY KEY, settings TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS intake_items(
                  id TEXT PRIMARY KEY, project TEXT NOT NULL, task TEXT NOT NULL, fingerprint TEXT NOT NULL,
                  envelope TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL, due REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS intake_due ON intake_items(due, state);
                CREATE TABLE IF NOT EXISTS intake_targets(id TEXT PRIMARY KEY, settings TEXT NOT NULL);
            """)

    def enabled(self):
        if not self.store.db.is_file():
            return False
        with closing(
            sqlite3.connect(self.store.db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            return bool(
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='intake_items' AND type='table'"
                ).fetchone()
            )

    def config(self, project):
        if not self.enabled():
            return None
        with closing(
            sqlite3.connect(self.store.db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            row = conn.execute(
                "SELECT settings FROM intake_projects WHERE project=?", (project,)
            ).fetchone()
        return ConfigureArchive.model_validate_json(row[0]) if row else None

    def configure(self, request):
        roots = [
            self.store._grant(
                SimpleNamespace(grant_id=g, project_id=request.project_id)
            )
            for g in [request.local_grant_id, request.vault_grant_id]
        ]
        if roots[0] == roots[1]:
            raise ValueError("distinct_local_and_vault_roots_required")
        leaf = request.vault_project_dir
        if (
            Path(leaf).name != leaf
            or leaf in {".", ".."}
            or "/" in leaf
            or "\\" in leaf
        ):
            raise ValueError("vault_project_directory_must_be_a_single_name")
        guarded_path(roots[1], roots[1] / leaf)
        self._ensure()
        folder = self.inbox_root / inbox_leaf(request.project_id)
        if request.enable_inbox:
            self.inbox_root.mkdir(exist_ok=True)
            guarded_path(self.inbox_root, folder)
            folder.mkdir(exist_ok=True)
        with self.store.connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO intake_projects VALUES (?,?)",
                (request.project_id, request.model_dump_json()),
            )
            conn.execute(
                """INSERT OR IGNORE INTO intake_targets
                            SELECT id, ? FROM intake_items WHERE project=? AND state IN ('queued','waiting_project','awaiting_summary')""",
                (request.model_dump_json(), request.project_id),
            )
            conn.execute(
                "UPDATE intake_items SET due=0 WHERE project=? AND state='waiting_project'",
                (request.project_id,),
            )
        return {
            "status": "configured",
            "project_id": request.project_id,
            "inbox": str(folder) if request.enable_inbox else None,
        }

    def status(self, key):
        if not self.enabled():
            return {"status": "not_found", "receipt_id": key}
        with closing(
            sqlite3.connect(self.store.db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            row = conn.execute(
                "SELECT task,state,reason,project FROM intake_items WHERE id=?", (key,)
            ).fetchone()
        if not row:
            return {"status": "not_found", "receipt_id": key}
        task, state, reason, project = row
        bound = self.archive._context(task)
        if bound and canonical_project_id(bound["project_id"]) != project:
            details = {"status": "project_mismatch"}
        else:
            details = self.archive.status(task)
        if (
            state in {"delivered", "local_only"}
            and details.get("completion") != "complete"
        ):
            state = "waiting_delivery" if details.get("retryable") else "needs_review"
            reason = details.get("error_code") or "check_archive_receipt"
        return {
            "status": state,
            "reason": reason,
            "durably_received": True,
            "receipt_id": key,
            "research_task_id": row[0],
            "archive": details,
        }

    def receive(self, request):
        key = receipt_id(request)
        body = request.model_dump_json()
        fingerprint = digest(request.model_dump(exclude={"sources"} if not request.sources else set()))
        task = (
            request.research_task_id
            or "kr-research-"
            + digest([request.project_id, request.producer, request.source_task_id])[
                :32
            ]
        )
        self._ensure()
        with self.store.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO intake_items VALUES (?,?,?,?,?,'queued','',0)",
                (key, request.project_id, task, fingerprint, body),
            )
            conn.execute(
                "INSERT OR IGNORE INTO intake_targets SELECT ?, settings FROM intake_projects WHERE project=?",
                (key, request.project_id),
            )
            fixed, previous = conn.execute(
                "SELECT fingerprint,envelope FROM intake_items WHERE id=?", (key,)
            ).fetchone()
            if fixed != fingerprint:
                original = ReceiveResearch.model_validate_json(previous)
                identity = (
                    "research_task_id",
                    "source_class",
                    "occurred_at",
                    "local_only",
                )
                if (
                    original.result_state != "awaiting_summary"
                    or request.result_state == "awaiting_summary"
                    or any(
                        getattr(original, k) != getattr(request, k) for k in identity
                    )
                ):
                    raise ValueError("intake_version_already_fixed")
                conn.execute(
                    "UPDATE intake_items SET fingerprint=?,envelope=?,state='queued',due=0 WHERE id=?",
                    (fingerprint, body, key),
                )
        if request.result_state == "awaiting_summary":
            with self.store.connection() as conn:
                conn.execute(
                    "UPDATE intake_items SET state='awaiting_summary',reason='author_summary_pending' WHERE id=? AND fingerprint=?",
                    (key, fingerprint),
                )
        else:
            self.advance(key)
        return self.status(key)

    def advance(self, key):
        with file_write_lock(self.store.root / ("intake-" + key)):
            with self.store.connection() as conn:
                task, body, state = conn.execute(
                    "SELECT task,envelope,state FROM intake_items WHERE id=?", (key,)
                ).fetchone()
            if state in {"delivered", "local_only"}:
                return
            request = ReceiveResearch.model_validate_json(body)
            try:
                with self.store.connection() as conn:
                    target = conn.execute(
                        "SELECT settings FROM intake_targets WHERE id=?", (key,)
                    ).fetchone()
                settings = (
                    ConfigureArchive.model_validate_json(target[0]) if target else None
                )
                state, reason = self._deliver(request, task, settings)
            except (OSError, sqlite3.OperationalError) as exc:
                state, reason = "waiting_delivery", type(exc).__name__
            except ValueError as exc:
                reason = str(exc)
                state = (
                    "waiting_delivery"
                    if reason
                    in {
                        "existing_absolute_authorized_root_required",
                        "archive_root_temporarily_unavailable",
                    }
                    else "needs_review"
                )
            with self.store.connection() as conn:
                conn.execute(
                    "UPDATE intake_items SET state=?,reason=?,due=? WHERE id=? AND envelope=?",
                    (state, reason[:240], time.time() + 30, key, body),
                )

    def _deliver(self, request, task, settings):
        if request.result_state == "awaiting_summary":
            return "awaiting_summary", "author_summary_pending"
        bound = self.archive._context(task)
        if not settings and not bound:
            return "waiting_project", "configure_project_destinations"
        existing = ledger._read(task)
        if request.research_task_id and not existing:
            raise ValueError("specified_research_task_does_not_exist")
        if existing and canonical_project_id(existing.get("project_id")) != request.project_id:
            raise ValueError("research_project_mismatch_use_explicit_adoption")
        if existing and existing.get("archive_local_only") and not request.local_only:
            return "needs_review", "research_task_is_local_only"
        if not existing:
            ledger.open_task(
                objective=request.title,
                budget="external",
                considered=[],
                task_id=task,
                display_title=request.title,
                project_name=settings.project_name,
                project_id=request.project_id,
                original_created_at=request.occurred_at,
                archive_local_only=request.local_only,
            )
        if bound and request.local_only and bound.get("vault_grant_id"):
            raise ValueError("local_only_task_has_vault_binding")
        if not bound:
            local = self.store._grant(
                SimpleNamespace(
                    grant_id=settings.local_grant_id, project_id=request.project_id
                )
            )
            report = request.local_report_path or str(local / (task + ".md"))
            self.archive.bind(
                BindContext(
                    action="bind_context",
                    task_id=task,
                    project_id=request.project_id,
                    project_name=settings.project_name,
                    task_title=request.title,
                    local_grant_id=settings.local_grant_id,
                    local_report_path=report,
                    vault_grant_id=(
                        "" if request.local_only else settings.vault_grant_id
                    ),
                    vault_project_dir=(
                        "" if request.local_only else settings.vault_project_dir
                    ),
                    vault_required=not request.local_only,
                )
            )
            bound = self.archive._context(task)
        if not bound.get("vault_grant_id") and not request.local_only:
            return (
                "needs_review",
                "existing_local_only_binding_requires_explicit_change",
            )
        source_versions = []
        source_lines = []
        for source in request.sources:
            label = {"link_only": "仅链接", "excerpt": "摘录", "document_text": "交回的文档文字"}[source.coverage]
            source_lines.append(f"- {source.title}（{label}） · {source.reference}" + (f" · {source.url}" if source.url else ""))
            if source.text:
                source_url = source.url or "kr-source:" + digest([request.project_id, request.producer, source.reference])
                asset = self.store.assets.put(
                    source_url, source.text, title=source.title,
                    metadata={"extractor": "research-intake/v1:" + source.coverage,
                              "coverage": "partial" if source.coverage == "excerpt" else "unknown",
                              "processing_method": f"{request.producer}交回的{label}"},
                )
                source_versions.append(asset["version_id"])
        source_body = "\n".join(
            [
                "# 调研来源",
                "",
                "主来源渠道："
                + {
                    "kr_native": "KnowledgeRadar 原生",
                    "codex_official": "Codex 官方调研",
                    "external_plugin": "其他插件或工具",
                }[request.source_class],
                "交付工具：" + request.producer,
                "来源任务：" + request.source_task_id,
                "研究时间：" + request.occurred_at,
                "结果：" + request.result_state,
                "参与工具：" + "、".join(request.tools or [request.producer]),
                *(["", "交回的来源"] + source_lines if source_lines else []),
            ]
        )
        ref = self.store.assets.put(
            "kr-intake:" + receipt_id(request),
            source_body,
            title="调研来源与交付记录",
            metadata={
                "coverage": "complete",
                "extractor": "research-intake/v1",
                "source_kind": "research_delivery_record",
            },
        )
        self.store.assets.reference_many(
            [ref["version_id"], *source_versions], task, project_id=request.project_id, task_id=task
        )
        if (
            request.local_report_path
            and not bound.get("report")
            and Path(request.local_report_path) != Path(bound["local_report_path"])
        ):
            raise ValueError("archive_context_immutable_use_explicit_relocation")
        report_id = request.version
        archived = self.archive.submit(
            SubmitReport(
                action="submit_report",
                task_id=task,
                project_id=request.project_id,
                title=request.title,
                content=request.content,
                report_id=report_id,
                local_report_path=request.local_report_path,
            )
        )
        if archived.get("error_code") and not archived.get("retryable"):
            return "needs_review", archived.get("error_code") or "archive_conflict"
        if archived.get("completion") == "complete" and archived.get("summary") in {
            "local_only",
            "delivered",
        }:
            return archived["summary"], ""
        return (
            "waiting_delivery",
            archived.get("error_code")
            or archived.get("delivery_gap")
            or "archive_pending",
        )

    def maintain(self, limit=8):
        if not self.enabled():
            return 0
        with self.store.connection() as conn:
            due = conn.execute(
                "SELECT id FROM intake_items WHERE state IN ('queued','waiting_project','waiting_delivery') AND due<=? ORDER BY due,rowid LIMIT ?",
                (time.time(), limit),
            ).fetchall()
            configured = conn.execute(
                "SELECT settings FROM intake_projects WHERE json_extract(settings,'$.enable_inbox')=1 ORDER BY project"
            ).fetchall()
        for (key,) in due:
            self.advance(key)
        for (raw,) in configured:
            self._read_inbox(ConfigureArchive.model_validate_json(raw), limit)
        return len(due)

    def _read_inbox(self, settings, limit):
        folder = self.inbox_root / inbox_leaf(settings.project_id)
        if (
            not folder.is_dir()
            or folder.is_symlink()
            or folder.is_junction()
            or self.inbox_root.is_symlink()
            or self.inbox_root.is_junction()
        ):
            return

        from itertools import islice

        candidates = (
            p
            for p in folder.glob("*.ready.json")
            if p.is_file() and not p.is_symlink() and not p.is_junction()
        )
        for path in islice(candidates, limit):
            try:
                with path.open("rb") as handle:
                    raw = handle.read(26 * 1024 * 1024 + 1)
                if len(raw) > 26 * 1024 * 1024:
                    raise ValueError("envelope_too_large")
                request = ReceiveResearch.model_validate_json(raw)
                if request.project_id != settings.project_id:
                    raise ValueError("inbox_project_mismatch")
                self.receive(request)
                # Names are single-use; producers publish complete JSON atomically.
                path.replace(path.with_suffix(".received"))
            except (ValueError, OSError, sqlite3.Error) as exc:
                logging.getLogger(__name__).warning(
                    "research inbox item rejected: %s", type(exc).__name__
                )
                if isinstance(exc, ValueError):
                    path.replace(path.with_suffix(".rejected"))


def native_registration(item):
    """Remember the intended project and original task date before the author has a summary."""
    from runtime.knowledge_delivery import DeliveryStore

    intake = ResearchIntake(DeliveryStore())
    project = item.get("project_id")
    if not project or not intake.config(project):
        return {
            "status": "context_pending",
            "next_action": "bind_context or configure explicit project destinations",
        }
    task = item["research_task_id"]
    request = ReceiveResearch(
        action="receive_research",
        project_id=project,
        producer="KnowledgeRadar",
        source_task_id=task,
        research_task_id=task,
        source_class="kr_native",
        title=item.get("display_title") or item["objective"][:80],
        occurred_at=item["created_at"],
        local_only=bool(item.get("archive_local_only")),
        result_state="awaiting_summary",
    )
    existing = intake.status(receipt_id(request))
    if existing["status"] != "not_found":
        return existing
    return intake.receive(request)


def native_closeout(item, report_path, *, store=None, summary_text=""):
    """Read the completed report only within its pre-authorized local destination."""
    from contextlib import ExitStack
    from runtime.knowledge_delivery import DeliveryStore, pin_directory
    from runtime.file_write_lock import read_observed

    project = item.get("project_id")
    task = item.get("research_task_id")
    if not project or not task:
        return {
            "status": "waiting_project",
            "reason": "explicit_project_and_task_required",
            "durably_received": False,
        }
    intake = ResearchIntake(store or DeliveryStore())
    try:
        bound = intake.archive._context(task)
        if report_path:
            settings = intake.config(project)
            if settings:
                key = digest([project, "KnowledgeRadar", task, "final"])
                with intake.store.connection() as conn:
                    fixed = conn.execute(
                        "SELECT settings FROM intake_targets WHERE id=?", (key,)
                    ).fetchone()
                if fixed:
                    settings = ConfigureArchive.model_validate_json(fixed[0])
            if not (bound or settings):
                return {
                    "status": "waiting_project",
                    "reason": "local_report_root_not_authorized",
                    "durably_received": False,
                }
            grant = bound["local_grant_id"] if bound else settings.local_grant_id
            root = intake.store._grant(
                SimpleNamespace(project_id=project, grant_id=grant)
            )
            path = guarded_path(root, report_path, require_file=True)
            if path.suffix.lower() != ".md":
                raise ValueError("local_report_must_be_markdown")
            with ExitStack() as held:
                for directory in reversed(path.parents):
                    if directory == root or directory.is_relative_to(root):
                        held.enter_context(pin_directory(directory))
                guarded_path(root, path, require_file=True)
                raw = read_observed(path, max_bytes=2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError("report_too_large")
            summary_text = raw.decode("utf-8")
            report_path = str(path)
        request = ReceiveResearch(
            action="receive_research",
            project_id=project,
            producer="KnowledgeRadar",
            source_task_id=task,
            research_task_id=task,
            source_class="kr_native",
            title=item.get("display_title") or str(item.get("objective") or task)[:80],
            occurred_at=item["created_at"],
            content=summary_text,
            local_report_path=report_path,
            local_only=bool(
                item.get("archive_local_only")
                or (bound and not bound.get("vault_grant_id"))
            ),
            result_state=(
                "partial" if item.get("status") == "recorded_with_gaps" else "completed"
            ),
        )
        return intake.receive(request)
    except (ValueError, OSError, sqlite3.Error) as exc:
        return {"status": "needs_review", "reason": str(exc), "durably_received": False}
