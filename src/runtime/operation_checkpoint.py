"""可恢复阶段快照；身份变化时作废，不保存账号凭据。"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import os
import time
import uuid
from runtime.file_write_lock import file_write_lock


class OperationCheckpoint:
    def __init__(self, root, request, identity, *, max_age_s=86400):
        from generic_web.url_policy import public_evidence_payload
        self.key = hashlib.sha256(json.dumps(public_evidence_payload(request), sort_keys=True,
            ensure_ascii=False, default=str).encode()).hexdigest()
        self.identity = public_evidence_payload(identity)
        self.max_age_s = max_age_s
        self.path = Path(root) / (self.key + ".json")
        self._revision = self._load().get("revision", 0)

    def _load(self):
        if not self.path.is_file():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or type(data.get("revision", 0)) is not int or data.get("revision", 0) < 0:
                raise ValueError("invalid_checkpoint")
            return data
        except (ValueError, OSError):
            return {}

    def read(self):
        with file_write_lock(self.path):
            data = self._load()
            self._revision = data.get("revision", 0)
            if (data.get("identity") != self.identity or not isinstance(data.get("at"), (int, float))
                    or (self.max_age_s is not None and time.time() - data["at"] > self.max_age_s)
                    or not isinstance(data.get("data"), dict)):
                return {}
            return data.get("data") or {}

    def write(self, data):
        from runtime.execution_context import check_execution
        check_execution()
        from generic_web.url_policy import public_evidence_payload
        with file_write_lock(self.path):
            if self._load().get("revision", 0) != self._revision:
                raise ValueError("checkpoint_revision_conflict")
            revision = self._revision + 1
            temporary = self.path.with_suffix("." + uuid.uuid4().hex + ".pending")
            try:
                with temporary.open("x", encoding="utf-8") as stream:
                    json.dump({"identity": self.identity, "at": time.time(), "revision": revision,
                        "data": public_evidence_payload(data)}, stream, ensure_ascii=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                check_execution()
                temporary.replace(self.path)
                self._revision = revision
            finally:
                temporary.unlink(missing_ok=True)


def collect_windows(fetch, *, target, start, cursor_key, scope=None, refresh=False):
    """Fetch explicit provider windows only. A short page alone is not an end signal."""
    from runtime.execution_context import check_execution, ExecutionStopped
    from runtime.resource_concurrency import ResourceDeferred
    from runtime.paths import runtime_state_dir
    from contextlib import nullcontext
    checkpoint = None
    if scope and scope.get('task'):
        checkpoint = OperationCheckpoint(runtime_state_dir()/'search-windows',
            {**scope, 'target':target, 'start':start}, {'window_contract':1}, max_age_s=300)
    with (file_write_lock(checkpoint.path.with_suffix('.inflight')) if checkpoint else nullcontext()):
        saved = checkpoint.read() if checkpoint and not refresh else {}
        if saved.get('inflight'):
            return {**saved['result'], 'status':'partial' if saved['result']['items'] else 'failed',
                    'error':{'type':'request_outcome_unknown','retryable':False}}
        if saved.get('done'):
            return {**saved['result'], 'collection_reused':True}
        result = saved.get('result', {'items':[], 'metadata':{}})
        rows = list(result['items'])
        seen = {row.get('job_path') or row.get('url') for row in rows if row.get('url') or row.get('job_path')}
        visited = list(saved.get('visited', []))
        cursor = saved.get('cursor', start)
        empty_pages = 0
        deadline = time.monotonic() + 120
        while len(rows) < target:
            check_execution()
            if checkpoint:
                checkpoint.write(dict(result=result, cursor=cursor, visited=visited, inflight=True))
            try:
                page = fetch(cursor)
            except ResourceDeferred:
                if checkpoint:
                    checkpoint.write(dict(result=result, cursor=cursor, visited=visited, inflight=False))
                raise
            except ExecutionStopped:
                raise
            except Exception as exc:
                if not rows:
                    raise
                page = {'error':{'type':type(exc).__name__, 'retryable':False}}
            meta = dict(page.get('metadata') or {})
            continuation = meta.get('continuation') or {}
            if not isinstance(continuation, dict):
                continuation = {}
            following = page.get(cursor_key, meta.get(cursor_key, continuation.get(cursor_key)))
            visited.append(cursor)
            before = len(rows)
            for item in (meta.get('acquired_items') or page.get('acquired_items') or page.get('items') or []):
                key = item.get('job_path') or item.get('url')
                if key and key in seen:
                    continue
                if key:
                    seen.add(key)
                rows.append(item)
            empty_pages = empty_pages + 1 if len(rows)==before else 0
            failed = bool(page.get('failure_type') or page.get('error') or page.get('status') in {'failed','blocked','waiting_for_user'})
            stop = ('source_error' if failed else 'target_met' if len(rows)>=target else
                    'cursor_not_advanced' if following in visited and following else
                    'source_exhausted' if continuation.get('status')=='source_exhausted' else
                    'continuation_unavailable' if not following else
                    'no_new_ids' if empty_pages >= 3 or (len(rows)==before and page.get('items')) else
                    'time_window' if time.monotonic() >= deadline else '')
            if stop == 'cursor_not_advanced':
                following = None
            acquired = rows[:target]
            page[cursor_key] = following
            if not failed and rows and page.get('status') == 'empty':
                page['status'] = 'ok'
            if 'continuation' in meta and isinstance(meta['continuation'],dict):
                meta['continuation'] = {**meta['continuation'],cursor_key:following}
            info = {**result.get('metadata',{}), **meta, 'acquired_items':rows,
                    'additional_candidate_range':[target,len(rows)] if len(rows)>target else None, 'windows':len(visited), 'requested_count':target, 'returned_count':len(acquired),
                    'stop_reason':stop, 'requested_scope_complete':len(acquired)>=target and not failed,
                    'source_exhausted':not failed and continuation.get('status')=='source_exhausted'}
            result = {**result, **page, 'items':acquired, 'total':len(acquired), 'acquired_items':rows, 'metadata':info}
            if failed:
                if rows:
                    result['status'] = 'partial'
                else:
                    result.setdefault('status','failed')
            elif (stop and len(rows)<target) or result.get('incomplete_results'):
                result['status'] = 'partial' if rows else 'empty'
            if checkpoint:
                checkpoint.write(dict(result=result, visited=visited, cursor=following, done=bool(stop and stop!='time_window')))
            if stop:
                break
            cursor = following
        return result
