"""Persist completed research from independent producers before attempting file delivery."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime
import hashlib
import json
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


class ListTargets(Contract):
    action: Literal["list_targets"]
    project_id: str = Field(default="", max_length=200, description="宿主明确提供的稳定项目 ID。省略只返回提示，不列出其他项目。")


class ConfigureArchive(Contract):
    action: Literal["configure_research_archive"]
    project_id: str = Field(min_length=1, max_length=200)
    project_name: str = Field(min_length=1, max_length=80)
    local_grant_id: str = Field(pattern="^[a-f0-9]{32}$")
    vault_grant_id: str = Field(default="",pattern="^([a-f0-9]{32})?$")
    vault_project_dir: str = Field(default="",max_length=120)
    preview: bool = False
    include_receipts: list[str] = Field(default_factory=list,max_length=100,description='仅补投预览中明确选定、未绑定的旧回执。默认只对新任务生效。')

    @model_validator(mode='after')
    def paired_grant(self):
        if bool(self.vault_grant_id) != bool(self.vault_project_dir):
            raise ValueError('vault_grant_and_directory_required_together')
        return self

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


class TimedExcerpt(Contract):
    kind: Literal["speech", "subtitle", "frame"]
    start_s: float = Field(ge=0, strict=True, allow_inf_nan=False)
    end_s: float = Field(ge=0, strict=True, allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered(self):
        if self.end_s < self.start_s or (self.kind != "frame" and self.end_s == self.start_s):
            raise ValueError("invalid_observed_interval")
        return self

    def position(self):
        label = {"speech": "原声转写", "subtitle": "字幕", "frame": "画面"}[self.kind]
        return [self.kind, self.start_s, self.end_s], f"{label} {self.start_s}–{self.end_s} 秒"


class ImageExcerpt(Contract):
    kind: Literal["image"]
    image_index: int = Field(ge=0, strict=True, description="原图顺序，从 0 开始。")
    image_count: int | None = Field(default=None, gt=0, strict=True)

    @model_validator(mode="after")
    def within_album(self):
        if self.image_count is not None and self.image_index >= self.image_count:
            raise ValueError("image_outside_album")
        return self

    def position(self):
        total = f"共 {self.image_count} 张" if self.image_count else "总数未知"
        return [self.kind, self.image_index], f"第 {self.image_index + 1} 张图（{total}）"


class CommentExcerpt(Contract):
    kind: Literal["comment"]
    comment_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    parent_comment_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,100}$")
    by_creator: bool | None = Field(default=None, strict=True)
    pinned: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def distinct_parent(self):
        if self.comment_id == self.parent_comment_id:
            raise ValueError("self_reply")
        return self

    def position(self):
        label = ("置顶" if self.pinned else "") + ("作者" if self.by_creator else "")
        parent = f"，回复 {self.parent_comment_id}" if self.parent_comment_id else ""
        return [self.kind, self.comment_id], f"{label}评论 {self.comment_id}{parent}"


class MediaExcerpt(IntakeSource):
    """One observed fragment, not a claim that the entire work was read."""
    coverage: Literal["excerpt"]
    media: TimedExcerpt | ImageExcerpt | CommentExcerpt
    url: str = Field(min_length=1, max_length=2000, description="作品原页，不传临时播放地址。")

    @model_validator(mode="after")
    def work_link(self):
        from urllib.parse import urlsplit
        parts = urlsplit(self.url)
        if parts.hostname in {"douyin.com", "www.douyin.com", "v.douyin.com"}:
            match = re.fullmatch(r"/(video|note)/([0-9]+)/?", parts.path)
            if not match or parts.hostname == "v.douyin.com":
                raise ValueError("confirmed_work_url_required")
            self.url = f"https://www.douyin.com/{match[1]}/{match[2]}"
        return self

    def evidence_metadata(self):
        key, label = self.media.position()
        location = self.media.model_dump(exclude_none=True)
        locator = {k: v for k, v in location.items() if k not in {"by_creator", "pinned", "image_count"}}
        locator.update(start=0, end=len(self.text))
        # Default search shows the latest revision per source/kind. Keep siblings
        # searchable without making changes to a comment look like new comments.
        return {
            "catalog_object_key": "media:" + digest(key),
            "evidence_identity": digest(location),
            "provenance": {"location": location, "mode": "producer_observed_excerpt"},
            "locators": [locator], "processing_method": f"交回的摘录：{label}（位置由提交方标注）",
        }


# Keep the serialization of old source batches identical for fixed receipts.
ObservedSource = IntakeSource | MediaExcerpt


class SourceBatch(Contract):
    action: Literal['stage_research_sources']
    project_id: str = Field(min_length=1, max_length=200)
    research_task_id: str = Field(pattern='^[A-Za-z0-9_-]{1,96}$')
    version: str = Field(default='final', min_length=1, max_length=48)
    number: int = Field(ge=1, le=1000)
    total: int = Field(ge=1, le=1000)
    sources: list[ObservedSource] = Field(min_length=1, max_length=100)

    @model_validator(mode='after')
    def bounds(self):
        if self.number > self.total or sum(len(x.text.encode()) for x in self.sources) > 2 * 1024 * 1024:
            raise ValueError('invalid_source_batch_size_or_number')
        return self


class ResearchFinding(Contract):
    role: Literal['check', 'reviewer']
    agent_id: str = Field(min_length=1, max_length=128)
    phase: Literal['plan', 'evidence', 'draft', 'unavailable']
    observation: str = Field(min_length=1, max_length=2000)
    reference: str = Field(default='', max_length=500)
    decision: Literal['adopt', 'reject', 'narrow', 'withdrawn', 'unresolved', 'not_applicable'] = 'unresolved'
    rationale: str = Field(default='', max_length=1000)
    draft_sha256: str = Field(default='', pattern='^(?:[a-f0-9]{64})?$')

    @model_validator(mode='after')
    def resolution(self):
        if self.decision in ('adopt', 'reject', 'narrow') and not (self.reference.strip() and self.rationale.strip()):
            raise ValueError('decision_requires_reference_and_reason')
        return self


class DeliveryOptions(Contract):
    result_state: Literal['completed', 'partial', 'cancelled', 'no_result']
    tools: list[str] = Field(default_factory=list)
    sources: list[ObservedSource] = Field(default_factory=list)
    batch_ids: list[str] = Field(default_factory=list, max_length=1000)
    version: str = Field(default='final', min_length=1, max_length=48)
    previous_version: str = Field(default='', max_length=48)
    expected_revision: int | None = Field(default=None, ge=0)
    findings: list[ResearchFinding] = Field(default_factory=list)

    @model_validator(mode='after')
    def roles(self):
        agents = {}
        for finding in self.findings:
            if agents.setdefault(finding.agent_id, finding.role) != finding.role:
                raise ValueError('independent_roles_require_distinct_agents')
        return self


class ReceiveResearch(IntakeStatus):
    batch_ids: list[str] = Field(default_factory=list, max_length=1000)
    previous_version: str = Field(default='', max_length=48)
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
    tools: list[str] = Field(default_factory=list)

    sources: list[ObservedSource] = Field(default_factory=list,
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
        if len(value.encode("utf-8")) > 8 * 1024 * 1024:
            raise ValueError("report_too_large")
        return value

    @model_validator(mode="after")
    def require_actual_summary(self):
        if (self.result_state == "awaiting_summary") != (not self.content.strip()):
            raise ValueError(
                "pending_record_must_be_empty_and_final_record_requires_summary"
            )
        if (self.sources or self.batch_ids) and self.result_state == "awaiting_summary":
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
                CREATE INDEX IF NOT EXISTS intake_identity ON intake_items(project,task);
                CREATE TABLE IF NOT EXISTS intake_batches(
                  project TEXT, task TEXT, version TEXT, number INTEGER, total INTEGER,
                  id TEXT UNIQUE, body TEXT, PRIMARY KEY(project,task,version,number));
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

    def diagnostics(self, project, task):
        if not project:
            return {'target':'project_required'}
        bound = self.archive._context(task)
        target = ('task_binding' if bound and canonical_project_id(bound['project_id']) == project
                  else 'project_default' if self.config(project) else 'not_configured')
        if not self.enabled():
            return {'target':target, 'versions':[]}
        with closing(sqlite3.connect(self.store.db.resolve().as_uri() + '?mode=ro',uri=True)) as conn:
            rows = conn.execute("""SELECT coalesce(json_extract(envelope,'$.version'),'final'),count(*),min(id),min(state)
                FROM intake_items WHERE project=? AND task=? GROUP BY 1 ORDER BY max(rowid) DESC LIMIT 20""",(project,task)).fetchall()
        return {'target':target,'versions':[{'version':v,'count':n,'state':state if n==1 else 'needs_review',
                'receipt_id':rid if n==1 else None} for v,n,rid,state in rows]}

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

    def _check_target(self, settings, side):
        grant = getattr(settings, side + '_grant_id')
        root = self.store._grant(SimpleNamespace(grant_id=grant, project_id=settings.project_id), read_only=True)
        if side == 'vault':
            self.archive.check_project_folder(root, settings.vault_project_dir, settings.project_id)
        elif self.archive.local_root_conflict(root, settings.project_id):
            raise ValueError('local_root_project_identity_conflict')
        return root

    def list_targets(self, project):
        """Check only the selected project's defaults; never issue grants or drain the queue."""
        if not project:
            return {"status": "project_required", "next_action": "use_host_project_id_not_display_name"}
        result = {"project_id": project, "scope": "project_default"}
        settings = self.config(project)
        if not settings:
            return {**result, "status": "not_configured",
                    "next_action": "configure_research_archive_with_authorized_targets"}
        unavailable = []
        result['local_only'] = not settings.vault_grant_id
        for side in (("local", "vault") if settings.vault_grant_id else ("local",)):
            try:
                self._check_target(settings, side)
            except (ValueError, OSError):
                unavailable.append(side)
        if unavailable:
            return {**result, "status": "unavailable", "unavailable": unavailable,
                    "next_action": "verify_original_roots_and_grants"}
        return {**result, "status": "configured", "next_action": "check_delivery_receipt_after_submission"}

    def configure(self, request):
        leaf = request.vault_project_dir
        if (
            Path(leaf).name != leaf
            or leaf in {".", ".."}
            or "/" in leaf
            or "\\" in leaf
        ):
            raise ValueError("vault_project_directory_must_be_a_single_name")
        local = self._check_target(request, 'local')
        if request.vault_grant_id and self._check_target(request, 'vault') == local:
            raise ValueError('distinct_local_and_vault_roots_required')
        if request.preview:
            pending=[]
            if self.enabled():
                with closing(sqlite3.connect(self.store.db.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
                    pending=[dict(receipt_id=key,title=title,state=state,local_only=bool(local))
                        for key,title,state,local in conn.execute("""SELECT id,json_extract(envelope,'$.title'),state,json_extract(envelope,'$.local_only')
                        FROM intake_items WHERE project=? AND state IN ('queued','waiting_project','awaiting_summary')
                        AND NOT EXISTS (SELECT 1 FROM intake_targets t WHERE t.id=intake_items.id) ORDER BY rowid LIMIT 101""",(request.project_id,))]
            return dict(status='preview',local_only=not request.vault_grant_id,pending=pending[:100],truncated=len(pending)>100)
        selected=set(request.include_receipts)
        request=request.model_copy(update={'include_receipts':[]})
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
            for key in selected:
                cur=conn.execute("""INSERT OR IGNORE INTO intake_targets SELECT id, ? FROM intake_items
                    WHERE project=? AND id=? AND state IN ('queued','waiting_project','awaiting_summary')""",
                    (request.model_dump_json(),request.project_id,key))
                if not cur.rowcount:
                    raise ValueError('receipt_not_pending_or_already_bound')
                conn.execute("UPDATE intake_items SET due=0 WHERE id=? AND state='waiting_project'",(key,))
        return {
            "status": "configured", "local_only":not request.vault_grant_id, "history_selected":len(selected),
            "project_id": request.project_id,
            "inbox": str(folder) if request.enable_inbox else None,
        }

    @staticmethod
    def _owners(conn, project, task, version):
        return conn.execute("""SELECT id,envelope FROM intake_items WHERE project=? AND task=?
            AND coalesce(json_extract(envelope,'$.version'),'final')=?""", (project, task, version)).fetchall()

    def owner(self, project, task, version):
        if not self.enabled():
            return None
        with closing(sqlite3.connect(self.store.db.resolve().as_uri() + '?mode=ro', uri=True)) as conn:
            rows = self._owners(conn, project, task, version)
        if len(rows) > 1:
            raise ValueError('multiple_historical_intakes_review_required')
        return ReceiveResearch.model_validate_json(rows[0][1]) if rows else None

    def stage(self, batch):
        item = ledger._read(batch.research_task_id)
        if not item or canonical_project_id(item.get('project_id')) != batch.project_id:
            raise ValueError('batch_task_or_project_mismatch')
        self._ensure()
        scope = (batch.project_id, batch.research_task_id, batch.version)
        key = digest(batch.model_dump())
        with self.store.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            rows = conn.execute('SELECT number,total,id FROM intake_batches WHERE project=? AND task=? AND version=?', scope).fetchall()
            if any(total != batch.total or (num == batch.number and old != key) for num,total,old in rows):
                raise ValueError('source_batch_already_fixed')
            if not any(old == key for _,_,old in rows):
                if any(json.loads(raw)['result_state'] != 'awaiting_summary' for _,raw in self._owners(conn,*scope)):
                    raise ValueError('version_already_closed_use_new_version')
                conn.execute('INSERT INTO intake_batches VALUES(?,?,?,?,?,?,?)', (*scope,batch.number,batch.total,key,batch.model_dump_json()))
        return {'status':'staged', 'batch_id':key, 'number':batch.number, 'total':batch.total}

    def _sources(self, request):
        yield from request.sources
        for key in request.batch_ids:
            with self.store.connection() as conn:
                row = conn.execute('SELECT body FROM intake_batches WHERE id=? AND project=? AND task=? AND version=?',
                                   (key,request.project_id,request.research_task_id,request.version)).fetchone()
            if not row:
                raise ValueError('source_batch_missing')
            batch = SourceBatch.model_validate_json(row[0])
            if digest(batch.model_dump()) != key:
                raise ValueError('source_batch_mismatch')
            yield from batch.sources

    def status(self, key):
        if not self.enabled():
            return {"status": "not_found", "receipt_id": key}
        with closing(
            sqlite3.connect(self.store.db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            row = conn.execute(
                """SELECT task,state,reason,project,envelope,
                          EXISTS(SELECT 1 FROM intake_targets WHERE id=intake_items.id)
                   FROM intake_items WHERE id=?""", (key,)
            ).fetchone()
        if not row:
            return {"status": "not_found", "receipt_id": key}
        task, state, reason, project, raw, target_pinned = row
        envelope = json.loads(raw)
        bound = self.archive._context(task)
        if bound and canonical_project_id(bound["project_id"]) != project:
            details = {"status": "project_mismatch"}
        else:
            details = self.archive.status(task)
        action = {}
        if state=='waiting_project' and envelope.get('content') and (self.store.assets.root/'index.sqlite3').exists():
            from runtime.research_archive import report_source
            sid=hashlib.sha256(report_source(project,task,envelope.get('version','final')).encode()).hexdigest()[:24]
            from kr_core.evidence_assets import EvidenceAssets
            repository=EvidenceAssets(self.store.assets.root,read_only=True)
            with repository.connection() as db:
                asset_row=db.execute("""SELECT a.* FROM assets a JOIN asset_scopes sc USING(version_id)
                    WHERE a.source_id=? AND a.kind='report' AND sc.task_id=? AND sc.project_id=?
                    ORDER BY a.captured_at DESC LIMIT 1""",(sid,task,project)).fetchone()
                if asset_row:
                    try:
                        self.store.assets.assert_available(db,asset_row)
                        self.store.assets._verified_text(dict(asset_row))
                        action['local_index']=dict(status='readable',version_id=asset_row['version_id'],external_delivery=False)
                    except (OSError,ValueError):action['local_index']=dict(status='unavailable')
                else:
                    action['local_index']=dict(status='unavailable')
        if state == 'awaiting_summary' and target_pinned and details.get('status') == 'context_pending':
            # The exact destinations were already pinned at registration. Waiting
            # for the author is not a missing configuration or a reason to rebind.
            action['next_action'] = 'finalize_research_task' if envelope.get('source_class') == 'kr_native' else 'complete_original_submission'
            details = {**details, **action, 'project_id': project, 'missing_fields': [],
                       'delivery_gap': 'author_summary_pending', 'target_pinned': True}
        if state == "pending_ledger":
            action["next_action"] = "reconcile_original_submission_with_ledger_do_not_replay_sources"
        if state == "waiting_project" and not bound:
            # A project can be configured while its original receipt is still queued.
            if target_pinned:
                reason = "project_configured_delivery_pending"
                action["next_action"] = "await_original_delivery"
            elif self.config(project):
                reason = 'history_not_selected'
                action['next_action'] = 'preview_and_select_pending_receipts'
            else:
                action["next_action"] = "configure_research_archive_with_authorized_targets"
            details = {**details, **action, "project_id": project,
                       "missing_fields": [] if target_pinned else (["include_receipts"] if reason=="history_not_selected" else ["local_grant_id"])}
        if (
            state in {"delivered", "local_only"}
            and details.get("completion") != "complete"
        ):
            state = "waiting_delivery" if details.get("retryable") else "needs_review"
            reason = details.get("error_code") or "check_archive_receipt"
        # Keep the legacy queue state for polling, but report the three outcomes separately.
        local = action.get('local_index', {}).get('status', 'not_checked')
        delivery = {'delivered':'delivered', 'local_only':'local_only', 'needs_review':'review_required',
                    'waiting_project': 'target_pending' if target_pinned else 'not_delivered'}.get(state, 'pending')
        return {
            "status": state,
            "reason": reason,
            "storage": {"receipt":"durable", "index":local, "delivery":delivery},
            **action,
            "durably_received": True,
            "receipt_id": key,
            "research_task_id": task,
            "result_state": envelope["result_state"],
            "version": envelope.get("version", "final"),
            "previous_version": envelope.get("previous_version", ""),
            "batch_count": len(envelope.get("batch_ids", [])),
            "author_sha256": hashlib.sha256(envelope["content"].encode()).hexdigest(),
            "archive": details,
        }

    def receive(self, request, *, defer=False, native_batches=()):
        key = receipt_id(request)
        body = request.model_dump_json()
        # Keep the pre-batch receipt fingerprint byte-compatible.
        fingerprint = digest(request.model_dump(exclude={name for name in ('sources','batch_ids','previous_version') if not getattr(request,name)}))
        task = (
            request.research_task_id
            or "kr-research-"
            + digest([request.project_id, request.producer, request.source_task_id])[
                :32
            ]
        )
        self._ensure()
        with self.store.connection() as conn:
            conn.execute('BEGIN IMMEDIATE')
            scope = (request.project_id, task, request.version)
            owners = self._owners(conn, *scope)
            if len(owners) > 1:
                raise ValueError('multiple_historical_intakes_review_required')
            if owners and owners[0][0] != key:
                raise ValueError('use_original_delivery_identity')
            # Insert auto-split native sources in the same transaction as their manifest.
            # A conflict or failure must not leave a half-staged version blocking a retry.
            for batch in native_batches:
                if (batch.project_id, batch.research_task_id, batch.version) != scope:
                    raise ValueError('source_batch_mismatch')
                batch_id = digest(batch.model_dump())
                conn.execute('INSERT OR IGNORE INTO intake_batches VALUES(?,?,?,?,?,?,?)',
                             (*scope, batch.number, batch.total, batch_id, batch.model_dump_json()))
            if request.result_state != 'awaiting_summary':
                batches = conn.execute('SELECT id,total FROM intake_batches WHERE project=? AND task=? AND version=? ORDER BY number', scope).fetchall()
                if [row[0] for row in batches] != request.batch_ids or any(row[1] != len(batches) for row in batches):
                    raise ValueError('source_batches_incomplete_or_out_of_order')
            if not owners and request.result_state != 'awaiting_summary':
                pending = conn.execute("""SELECT id FROM intake_items WHERE project=? AND task=?
                    AND state IN ('pending_ledger','awaiting_summary','waiting_delivery','waiting_project','queued') LIMIT 1""", scope[:2]).fetchone()
                if pending:
                    raise ValueError('original_version_still_pending')
            if request.previous_version:
                previous = self._owners(conn, request.project_id, task, request.previous_version)
                if request.version == request.previous_version or len(previous) != 1 or json.loads(previous[0][1])['result_state'] == 'awaiting_summary':
                    raise ValueError('previous_version_not_found_or_ambiguous')
            inserted=conn.execute(
                "INSERT OR IGNORE INTO intake_items VALUES (?,?,?,?,?,'queued','',0)",
                (key, request.project_id, task, fingerprint, body),
            )
            if inserted.rowcount:
                conn.execute("INSERT OR IGNORE INTO intake_targets SELECT ?, settings FROM intake_projects WHERE project=?",
                             (key,request.project_id))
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
                    or (original.local_report_path and original.local_report_path != request.local_report_path)
                    or request.result_state == "awaiting_summary"
                    or any(
                        getattr(original, k) != getattr(request, k) for k in identity
                    )
                ):
                    raise ValueError("intake_version_already_fixed")
                conn.execute(
                    "UPDATE intake_items SET fingerprint=?,envelope=?,state='queued',reason='',due=0 WHERE id=?",
                    (fingerprint, body, key),
                )
            if defer:
                conn.execute("UPDATE intake_items SET state='pending_ledger' WHERE id=? AND state='queued'", (key,))
                return {'receipt_id':key,'durably_received':True,'status':'pending_ledger', 'fingerprint':fingerprint,
                        'author_sha256':hashlib.sha256(request.content.encode()).hexdigest(), 'result_state':request.result_state,
                        'version':request.version}
            if request.result_state == "awaiting_summary":
                conn.execute(
                    "UPDATE intake_items SET state='awaiting_summary',reason='author_summary_pending' WHERE id=? AND fingerprint=?",
                    (key, fingerprint),
                )
        if request.result_state != "awaiting_summary":
            self.advance(key)
        return self.status(key)

    def advance(self, key):
        with file_write_lock(self.store.root / ("intake-" + key)):
            with self.store.connection() as conn:
                task, body, state, fixed = conn.execute(
                    "SELECT task,envelope,state,fingerprint FROM intake_items WHERE id=?", (key,)
                ).fetchone()
            if state in {"delivered", "local_only"}:
                return
            if state == 'pending_ledger':
                recorded = ledger._read(task) or {}
                receipt = recorded.get('intake_intents',{}).get(key) or (recorded.get('closeout') or {}).get('intake_intent', {})
                if receipt.get('receipt_id') != key or receipt.get('fingerprint') != fixed:
                    with self.store.connection() as conn:
                        conn.execute("UPDATE intake_items SET due=? WHERE id=? AND state='pending_ledger'",(time.time()+60,key))
                    return
            request = ReceiveResearch.model_validate_json(body)
            try:
                self.owner(request.project_id, task, request.version)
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

    def _index_sources(self,request,task):
        source_versions = []
        source_lines = []
        for source in self._sources(request):
            label = {"link_only": "仅链接", "excerpt": "摘录", "document_text": "交回的文档文字"}[source.coverage]
            media = source.evidence_metadata() if isinstance(source, MediaExcerpt) else {}
            if media:
                label = media["processing_method"]
            source_lines.append(f"- {source.title}（{label}） · {source.reference}" + (f" · {source.url}" if source.url else ""))
            if source.text:
                source_url = source.url or "kr-source:" + digest([request.project_id, request.producer, source.reference])
                asset = self.store.assets.put(
                    source_url, source.text, title=source.title,
                    metadata={"extractor": "research-intake/v1:" + source.coverage,
                              "coverage": "partial" if source.coverage == "excerpt" else "unknown",
                              "processing_method": f"{request.producer}交回的{label}", **media},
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

    def _index_unbound(self,request,task):
        # The exact same immutable report identity is reused on later delivery.
        # Only the envelope may supply text here; no paths or external URLs are read.
        from runtime.research_index import ResearchIndex
        from runtime.research_reviews import report_appendix
        from runtime.research_archive import report_metadata,report_source
        self._index_sources(request,task)
        body,review=report_appendix(ResearchIndex(),task,request.content,self.store.assets,requested=False)
        if len(body.encode())>8*1024*1024:raise ValueError('report_too_large')
        ref=self.store.assets.put(report_source(request.project_id,task,request.version),body,kind='report',
            title=request.title,metadata=report_metadata(request.project_id,task,request.version,[],'',review))
        self.store.assets.reference_many([ref['version_id']],task,project_id=request.project_id,task_id=task)

    def _deliver(self, request, task, settings):
        if request.result_state == "awaiting_summary":
            return "awaiting_summary", "author_summary_pending"
        bound = self.archive._context(task)
        if settings and not settings.vault_grant_id and not bound:
            request = request.model_copy(update={'local_only':True})
        existing = ledger._read(task)
        if request.research_task_id and not existing:
            raise ValueError("specified_research_task_does_not_exist")
        if existing and canonical_project_id(existing.get("project_id")) != request.project_id:
            raise ValueError("research_project_mismatch_use_explicit_adoption")
        if existing and existing.get("archive_local_only") and not request.local_only:
            return "needs_review", "research_task_is_local_only"
        if not settings and not bound:
            self._index_unbound(request,task)
            return "waiting_project", "local_index_ready"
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
        self._index_sources(request,task)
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
            has_binding_table=conn.execute("SELECT 1 FROM sqlite_master WHERE name='research_context'").fetchone()
            bound_clause=' OR EXISTS(SELECT 1 FROM research_context c WHERE c.task_id=intake_items.task)' if has_binding_table else ''
            due = conn.execute(
                """SELECT id FROM intake_items WHERE state IN ('queued','waiting_project','waiting_delivery','pending_ledger')
                   AND (state!='waiting_project' OR reason!='local_index_ready'
                        OR EXISTS(SELECT 1 FROM intake_targets t WHERE t.id=intake_items.id)
                        """+bound_clause+""")
                   AND due<=? ORDER BY due,rowid LIMIT ?""",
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
    target=intake.config(project) if project else None
    if not target:
        return {
            "status": "context_pending",
            "missing_fields": (["project_id"] if not project else []) + ["local_grant_id", "local_report_path"],
            "vault_grant_required": not item.get('archive_local_only', False),
            "blocks_research": False, "automatic_replay": False,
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
        local_only=bool(item.get("archive_local_only") or not target.vault_grant_id),
        result_state="awaiting_summary",
    )
    try:
        owner = intake.owner(project, task, request.version)
    except ValueError as exc:
        return {'status':'needs_review', 'reason':str(exc)}
    existing = intake.status(receipt_id(owner or request))
    if existing["status"] != "not_found":
        return existing
    return intake.receive(request)


def _native_batches(sources, project, task, version):
    groups, current, size = [], [], 0
    for source in sources:
        length = len(source.text.encode('utf-8'))
        if current and (len(current) >= 100 or size + length > 2 * 1024 * 1024):
            groups.append(current)
            current, size = [], 0
        current.append(source)
        size += length
    if current:
        groups.append(current)
    if len(groups) <= 1:
        return []
    return [SourceBatch(action='stage_research_sources', project_id=project, research_task_id=task,
                        version=version, number=i, total=len(groups), sources=group)
            for i, group in enumerate(groups, 1)]


def native_closeout(item, report_path, *, store=None, summary_text="", delivery=None, defer=False):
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
            "storage": {"receipt":"not_received", "index":"not_checked", "delivery":"not_submitted"},
            "next_action": "provide_explicit_project_and_task",
            "durably_received": False,
        }
    intake = ResearchIntake(store or DeliveryStore())
    try:
        version = delivery.version if delivery else 'final'
        owner = intake.owner(project, task, version)
        bound = intake.archive._context(task)
        if bound and canonical_project_id(bound['project_id']) != project:
            raise ValueError('research_project_mismatch_use_explicit_adoption')
        if delivery and not owner and bound and bound.get('report'):
            if (delivery.previous_version != bound['report'].get('report_id') or not report_path
                    or Path(report_path) == Path(bound['local_report_path'])):
                raise ValueError('revision_requires_previous_version_and_new_path')
        if owner and owner.local_report_path and Path(owner.local_report_path) != Path(report_path):
            raise ValueError('intake_target_already_fixed')
        if report_path:
            settings = intake.config(project)
            if settings:
                key = receipt_id(owner) if owner else digest([project, "KnowledgeRadar", task, version])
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
                    "storage": {"receipt":"not_received", "index":"not_checked", "delivery":"not_submitted"},
                    "next_action": "authorize_report_root_before_submission",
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
                raw = read_observed(path, max_bytes=8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError("report_too_large")
            summary_text = raw.decode("utf-8")
            report_path = str(path)
        batches = (_native_batches(delivery.sources, project, task, version)
                   if delivery and not delivery.batch_ids else [])
        request = ReceiveResearch(
            action="receive_research",
            project_id=project,
            producer=owner.producer if owner else "KnowledgeRadar",
            source_task_id=owner.source_task_id if owner else task,
            research_task_id=owner.research_task_id if owner else task,
            version=version,
            previous_version=delivery.previous_version if delivery else '',
            source_class=owner.source_class if owner else "kr_native",
            tools=delivery.tools if delivery else [],
            sources=delivery.sources if delivery and not batches else [],
            batch_ids=[digest(batch.model_dump()) for batch in batches] if batches else (delivery.batch_ids if delivery else []),
            title=item.get("display_title") or str(item.get("objective") or task)[:80],
            occurred_at=owner.occurred_at if owner else item["created_at"],
            content=summary_text,
            local_report_path=report_path,
            local_only=bool(
                (owner and owner.local_only) or item.get("archive_local_only")
                or (bound and not bound.get("vault_grant_id"))
            ),
            result_state=delivery.result_state if delivery else (
                "partial" if item.get("status") == "recorded_with_gaps" else (
                    "completed" if summary_text.strip() else "awaiting_summary")
            ),
        )
        return intake.receive(request, defer=defer, native_batches=batches)
    except (ValueError, OSError, sqlite3.Error) as exc:
        return {"status": "needs_review", "reason": str(exc), "durably_received": False}
