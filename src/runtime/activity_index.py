"""控制台只索引日志增量；数据库不保存查询、URL或正文。"""
from datetime import datetime
import json
import hashlib
import os
from pathlib import Path
import sqlite3
import uuid

from .paths import runtime_state_dir


_OUTCOMES = set("""usable_results acquired empty_results no_match transport_error rate_limited
    challenge_cooldown upstream_challenge upstream_no_usable_results timeout_unknown_outcome
    timeout auth_required request_failed login_required anti_bot_verification deadline_exceeded
    disabled_or_unauthorized quota_exhausted rate_limited_or_ip_blocked search_response_unparsed
    partial pending relevance_filtered invalid_backend content comments transcript images media fulltext_unavailable
    browser_channel_not_connected request_outcome_unknown empty_detail required_evidence_incomplete
    pending_manual_interaction partial_provider_errors_no_results all_providers_failed""".split())


def _observation(row):
    event = row.get('event_type')
    meta = row.get('metadata') or {}
    if not isinstance(meta, dict):
        return None
    if event == 'provider_attempt':
        from search_providers.catalog import SEARCH_CATALOG
        name = meta.get('provider_id')
        if not isinstance(name, str) or name not in SEARCH_CATALOG:
            return None
        label = SEARCH_CATALOG[name]['label'] + ' · 候选'
    elif event == 'academic_outcome':
        from academic_providers.registry import academic_provider_profiles
        name = meta.get('provider_id')
        if not isinstance(name, str) or name not in academic_provider_profiles():
            return None
        label = name + ' · 题录'
    elif event == 'read_outcome':
        name = meta.get('platform')
        if name not in ('B站','YouTube','微信','小红书','脉脉','猎聘','BOSS直聘','GitHub','V2EX','学术','web','dynamic_web','local_document','local_asr'):
            return None
        label = name + ' · 详情'
    else:
        return None
    outcome = str(meta.get('outcome') or '')
    return label, outcome if outcome in _OUTCOMES else 'other'


def trace_activity(path, since, *, database=None):
    path=Path(path)
    if not path.is_file():
        return {"available":False,"successful":0,"top_tools":[]}
    cache=Path(os.environ.get("KR_CONSOLE_CACHE_DIR") or runtime_state_dir()/"console_cache")
    db=Path(database) if database else cache/"activity-index.sqlite3"
    db.parent.mkdir(parents=True,exist_ok=True)
    stat=path.stat();identity=f"{stat.st_dev}:{stat.st_ino}"
    key=str(path.resolve())
    with sqlite3.connect(db,timeout=5) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS cursor(path TEXT PRIMARY KEY,identity TEXT,offset INTEGER,generation TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS events(generation TEXT,offset INTEGER,at REAL,tool TEXT,PRIMARY KEY(generation,offset))")
        conn.execute("CREATE INDEX IF NOT EXISTS event_time ON events(at)")
        # Re-index once on upgrade. Keep only a tool name and timestamp, never messages or inputs.
        first_failure_index = not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='last_failure'").fetchone()
        conn.execute("CREATE TABLE IF NOT EXISTS last_failure(path TEXT PRIMARY KEY,at REAL,tool TEXT)")
        # Replay a trace once when upgrading an existing index. No payloads are stored.
        conn.execute('CREATE TABLE IF NOT EXISTS observations(path TEXT,label TEXT,at REAL,outcome TEXT,success REAL,PRIMARY KEY(path,label))')
        if 'observed' not in {r[1] for r in conn.execute('PRAGMA table_info(cursor)')}:
            conn.execute('ALTER TABLE cursor ADD COLUMN observed INTEGER DEFAULT 0')
        if 'checkpoint' not in {r[1] for r in conn.execute('PRAGMA table_info(cursor)')}:
            conn.execute("ALTER TABLE cursor ADD COLUMN checkpoint TEXT DEFAULT ''")
        if 'event_key' not in {r[1] for r in conn.execute('PRAGMA table_info(events)')}:
            conn.execute("ALTER TABLE events ADD COLUMN event_key TEXT")
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS event_identity ON events(event_key) WHERE event_key IS NOT NULL')
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        cursor=conn.execute("SELECT identity,offset,generation,checkpoint,observed FROM cursor WHERE path=?",(key,)).fetchone()
        offset=cursor[1] if not first_failure_index and cursor and cursor[4] and cursor[0]==identity and cursor[1]<=stat.st_size else 0
        with path.open('rb') as check:
            check.seek(max(0,offset-128))
            checkpoint=hashlib.sha256(check.read(min(offset,128))).hexdigest()
        if offset and (not cursor[3] or checkpoint!=cursor[3]):
            offset=0
        generation=cursor[2] if cursor and offset else uuid.uuid4().hex
        consumed=0
        with path.open("rb") as stream:
            stream.seek(offset)
            while raw:=stream.readline():
                if not raw.endswith(b"\n"):
                    break
                current=stream.tell();consumed+=len(raw)
                try:
                    row=json.loads(raw)
                    if not isinstance(row,dict):
                        raise ValueError('invalid trace')
                    at=datetime.fromisoformat(str(row.get("timestamp") or "").replace("Z","+00:00")).timestamp()
                    observation = _observation(row)
                    if observation:
                        label, outcome = observation
                        success = at if outcome in ('usable_results','acquired') else 0
                        conn.execute("INSERT INTO observations VALUES(?,?,?,?,?) ON CONFLICT(path,label) DO UPDATE SET "
                            "outcome=CASE WHEN excluded.at>=at THEN excluded.outcome ELSE outcome END, "
                            "at=max(at,excluded.at),success=max(success,excluded.success)", (key,label,at,outcome,success))
                    if row.get('status') in ('failed', 'error') and not row.get('parent_trace_id'):
                        tool = str(row.get('tool_name') or 'unknown')[:80]
                        conn.execute("INSERT INTO last_failure(path,at,tool) VALUES(?,?,?) "
                                     "ON CONFLICT(path) DO UPDATE SET at=excluded.at,tool=excluded.tool "
                                     "WHERE excluded.at >= last_failure.at", (key, at, tool))
                    if row.get("status")=="ok" and not row.get("parent_trace_id"):
                        event_key=str(row.get('trace_id') or hashlib.sha256(key.encode()+str(offset).encode()+raw).hexdigest())
                        conn.execute("INSERT OR IGNORE INTO events(generation,offset,at,tool,event_key) VALUES(?,?,?,?,?)",(generation,offset,at,str(row.get("tool_name") or "unknown")[:80],event_key))
                except (ValueError,TypeError,UnicodeDecodeError):
                    pass
                offset=current
            stream.seek(max(0,offset-128))
            checkpoint=hashlib.sha256(stream.read(min(offset,128))).hexdigest()
        conn.execute("INSERT OR REPLACE INTO cursor(path,identity,offset,generation,checkpoint,observed) VALUES(?,?,?,?,?,1)",(key,identity,offset,generation,checkpoint))
        # 留31天计数，固定保留窗口，避免统计库无限增长。
        conn.execute("DELETE FROM events WHERE at < ?",(__import__("time").time()-31*86400,))
        conn.execute("DELETE FROM last_failure WHERE at < ?", (__import__('time').time()-31*86400,))
        conn.execute('DELETE FROM observations WHERE at < ?', (__import__('time').time()-31*86400,))
        observations = [{'label':label,'at':at,'outcome':outcome,'success':success if success>=since else None}
                        for label,at,outcome,success in conn.execute(
                            'SELECT label,at,outcome,success FROM observations WHERE path=? AND at>=? ORDER BY at DESC', (key,since))]
        failure = conn.execute('SELECT at,tool FROM last_failure WHERE path=? AND at>=?', (key, since)).fetchone()
        total=conn.execute("SELECT COUNT(*) FROM events WHERE at>=?",(since,)).fetchone()[0]
        top=conn.execute("SELECT tool,COUNT(*) AS n FROM events WHERE at>=? GROUP BY tool ORDER BY n DESC,tool LIMIT 3",(since,)).fetchall()
    return {"available":True,"successful":total,"observations":observations,
            "last_failure": {"at":failure[0], "tool":failure[1]} if failure else None,
            "top_tools":[{"label":name,"count":n} for name,n in top],"index_read_bytes":consumed}
