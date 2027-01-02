"""固定版本知识读取与报告登记；索引复用证据库，不依赖任何外部知识产品。"""
from __future__ import annotations
import base64
import binascii
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from kr_core.evidence_assets import EvidenceAssets
from runtime.project_identity import canonical_project_id
from .evaluation_maintenance import EvaluationRead


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("project_id", mode="before", check_fields=False)
    @classmethod
    def normalize_project_id(cls, value: str) -> str:
        return canonical_project_id(value) if isinstance(value, str) else value


READ_BUDGET = 'max_chars 可省略，默认 8000，范围 2000–24000。'


class Search(Contract):
    action: Literal["search"]
    query: str = Field(default="", max_length=500)
    match: Literal["terms", "phrase", "any"] = "terms"
    project_id: str = ""
    task_id: str = ""
    kind: str = ""
    history: bool = False
    captured_after: float | None = None
    captured_before: float | None = None
    limit: int = Field(default=8, ge=1, le=50)
    max_chars: int = Field(default=8000, ge=2000, le=24000, description=READ_BUDGET+'搜索按整页计；只要少量候选请减小 limit。')
    cursor: str = Field(default="", max_length=2000)


class ScopedVersion(Contract):
    project_id: str = ''
    task_id: str = ''
    version_id: str = Field(pattern=r'^[a-f0-9]{64}$', description='使用 asset.version_id；kr: 引用仅作定位，不是资源地址。')


class Inspect(ScopedVersion):
    action: Literal['inspect']
    query: str = Field(default='', max_length=500, description='逐字查找，可连续翻页；空值返回标题和可能的例外条款。')
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=50)
    context: int = Field(default=80, ge=0, le=160)
    compare_to: str = Field(default='', pattern=r'^([a-f0-9]{64})?$')


class Fetch(ScopedVersion):
    action: Literal["fetch"]
    start: int = Field(default=0, ge=0)
    max_chars: int = Field(default=8000, ge=2000, le=24000, description=READ_BUDGET+'正文 Unicode 字符预算；不含信封和定位信息。locators最多100项，截断明确标记；next_start连续续读正文。')
    line_start: int | None = Field(default=None, ge=1, description='可选原文起始行；与非零start互斥。GitHub固定源码可直接按行读取。')
    line_end: int | None = Field(default=None, ge=1, description='可选原文结束行，包含该行；须同时提供line_start。')


class Cohort(Contract):
    """Reconcile a bounded, explicitly frozen roster. Do not infer semantics from search rank."""
    action: Literal['cohort']
    ids: list[str] = Field(min_length=1,max_length=20000)
    labels: dict[str,Literal['yes','no','unreadable','unreviewed','ambiguous']] = Field(default_factory=dict)
    duplicates: dict[str,str] = Field(default_factory=dict,description='重复 ID 到保留 ID 的对应；不能成链或循环。')
    roster_sha256: str = Field(default='',pattern=r'^([a-f0-9]{64})?$')
    offset: int = Field(default=0,ge=0)
    limit: int = Field(default=50,ge=1,le=100)


def reconcile_cohort(request):
    from collections import Counter
    ids=set(request.ids);duplicates=request.duplicates;labels=request.labels
    if len(ids)!=len(request.ids) or any(not k.strip() or len(k)>256 for k in ids):
        raise ValueError('invalid_roster')
    if not (set(duplicates)|set(duplicates.values())|set(labels))<=ids or set(duplicates)&(set(duplicates.values())|set(labels)):
        raise ValueError('invalid_duplicate_or_label')
    frozen=hashlib.sha256(encoded([request.ids,sorted(duplicates.items())]).encode()).hexdigest()
    if request.roster_sha256 and request.roster_sha256!=frozen:raise ValueError('roster_changed')
    roster=[k for k in request.ids if k not in duplicates]
    counts=Counter(labels.get(k,'unreviewed') for k in roster)
    unknown=[k for k in roster if labels.get(k) not in ('yes','no')]
    # Offset is a position in the frozen, deduplicated roster. Labeling earlier
    # rows must not shift later entries under an already issued cursor.
    positions=[i for i in range(request.offset,len(roster)) if labels.get(roster[i]) not in ('yes','no')]
    page=positions[:request.limit]
    next_offset=positions[request.limit] if len(positions)>request.limit else None
    return ResearchResult(status='ok',view='cohort',roster_sha256=frozen,roster_size=len(ids),
        duplicates=len(duplicates),denominator=len(roster),counts=dict(counts),unknown=len(unknown),
        yes_count_bounds=[counts['yes'],counts['yes']+len(unknown)],
        coverage_scope='declared_roster_only_not_population_or_semantic_verdict',
        items=[dict(object_id=roster[i],state=labels.get(roster[i],'unreviewed')) for i in page],
        offset_unit='deduplicated_roster_position',next_offset=next_offset).model_dump()


class ResearchRead(Contract):
    action: Literal["research"]
    task_id: str = Field(min_length=1,max_length=96,pattern=r"^[A-Za-z0-9_-]+$")
    view: Literal["candidates","changes","queries","questions","notebook","links","relations","feedback","duplicates","host_batches","scopes","assessments","decisions","actions","requirements","attempts","coverages","explorations","exploration_dispositions","review","withdrawal_scenarios","claims","purposes","alternatives_reviews","withdrawal_reviews","report_reviews","local_observations","investigations"] = "candidates"
    after_seq: int = Field(default=0,ge=0)
    before_seq: int = Field(default=0,ge=0)
    limit: int = Field(default=20,ge=1,le=100)
    max_chars: int = Field(default=8000,ge=2000,le=24000,description=READ_BUDGET)
    include_folded: bool = True
    query: str = Field(default="",max_length=500)


ReadRequest = Annotated[Search | Fetch | Inspect | Cohort | ResearchRead | EvaluationRead, Field(discriminator="action")]


class AssetRef(BaseModel):
    model_config = ConfigDict(extra="allow")
    version_id: str
    source_id: str
    title: str
    raw_sha256: str
    captured_at: float
    kind: str


class Hit(Contract):
    asset: AssetRef
    excerpt: str
    start: int
    end: int
    citation: str
    match_reason: str
    reading: dict = Field(default_factory=dict)
    passages: list[dict] = Field(default_factory=list)


class SearchResult(Contract):
    kind: Literal["search"] = "search"
    status: Literal["ok", "not_initialized", "upgrade_required"] = "ok"
    items: list[Hit] = Field(default_factory=list)
    unavailable_count: int = 0
    generation: int = 0
    next_cursor: str | None = None
    truncated: bool = False
    read_only: bool = True
    ranking: str = "title_phrase_then_term_hits_then_recency"
    budget_unit: str = "unicode_code_points_entire_response"


class FetchResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    kind: Literal["fetch"] = "fetch"
    status: Literal["ok"] = "ok"
    asset: AssetRef
    text: str
    next_start: int | None
    truncated: bool
    citation: str


class ResearchResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    kind: Literal["research"] = "research"
    status: str
    items: list[dict] = Field(default_factory=list)
    read_only: bool = True


class InspectResult(Contract):
    kind: Literal['inspect'] = 'inspect'
    status: Literal['ok'] = 'ok'
    version_id: str
    total_chars: int
    count: int
    items: list[dict]
    next_offset: int | None
    comparison: dict | None = None
    readback: dict
    unit: str = 'unicode_code_point_half_open'
    scope: str = 'literal_or_structural_hints_not_complete_reading'


ReadResult = SearchResult | FetchResult | ResearchResult | InspectResult


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _scoped_row(conn, assets, request, version):
    row = conn.execute('SELECT * FROM assets WHERE version_id=?', (version,)).fetchone()
    if row is None:
        raise ValueError('version_not_found_or_withdrawn')
    if request.project_id or request.task_id:
        scopes = conn.execute('SELECT project_id,task_id FROM asset_scopes WHERE version_id=?', (version,))
        if not any((not request.project_id or canonical_project_id(project)==request.project_id) and
                   (not request.task_id or task==request.task_id) for project,task in scopes):
            raise ValueError('version_not_in_scope')
    assets.assert_available(conn, row)
    return dict(row)


_HEADING = re.compile(r'^(?:#{1,6}[ \t]+|第[一二三四五六七八九十百0-9]+[条章节]).{0,160}',re.M)
_EXCEPTION = r'除外|例外|除非|但[是凡]?|不含|不适用|不包括|更正|撤销|勘误|修订|作废|失效|仅限|以[^。\n]{1,60}为准|脚注|附注|前提是|须在|不再|\b(?:except|unless|excluding|correction|however|erratum|retracted|superseded|amended|subject to)\b'


def _readback(request, version_id, **options):
    # Keep both constraints, including history hits; never resolve by latest URL.
    scope = request.model_dump(include={'project_id', 'task_id'}, exclude_defaults=True)
    return dict(tool='read_knowledge', request=dict(action='fetch', version_id=version_id, **scope, **options))


def inspect_version(assets, request):
    with assets.connection() as conn:
        row = _scoped_row(conn, assets, request, request.version_id)
        text = assets._verified_text(row)
        comparison = None
        if request.compare_to:
            other = _scoped_row(conn, assets, request, request.compare_to)
            if (row['source_id'],row['kind']) != (other['source_id'],other['kind']):
                raise ValueError('different_source_or_kind')
            old = assets._verified_text(other)
            # Give the outer changed interval, not a claim that every character changed.
            n = min(len(old),len(text))
            left = next((i for i in range(n) if old[i]!=text[i]), n)
            suffix = next((i for i in range(n-left) if old[-1-i]!=text[-1-i]), n-left)
            comparison = dict(other_version=request.compare_to, identical=old==text,
                other_range=[left,len(old)-suffix], current_range=[left,len(text)-suffix],
                other_captured_at=other['captured_at'], captured_at=row['captured_at'])
    headings = iter(_HEADING.finditer(text))
    upcoming, section = next(headings,None), None
    pattern = re.escape(request.query) if request.query else _HEADING.pattern+'|'+_EXCEPTION
    items, count = [], 0
    for match in re.finditer(pattern,text,re.I|re.M):
        count += 1
        if count <= request.offset or len(items) >= request.limit:
            continue
        while upcoming and upcoming.start() <= match.start():
            section, upcoming = upcoming, next(headings,None)
        start, end = max(0,match.start()-request.context), min(len(text),match.end()+request.context)
        items.append(dict(match=[match.start(),match.end()],start=start,end=end,text=text[start:end],
            section_start=section.start() if section else None,
            citation=f'kr:{request.version_id}#chars={start}-{end}'))
    resume = request.offset+len(items)
    return InspectResult(version_id=request.version_id,total_chars=len(text),items=items,count=count,
                         next_offset=resume if resume<count else None,comparison=comparison,
                         readback=_readback(request, request.version_id)).model_dump()


def _preview_scope(text, terms, hit):
    ranges = sorted({(p['start'],p['end']) for p in [hit,*hit['passages']]})
    total = shown = 0
    for term in terms:
        for m in re.finditer(re.escape(term),text,re.I):
            total += 1
            shown += any(a<=m.start() and m.end()<=b for a,b in ranges)
    return dict(total_chars=len(text),returned_ranges=ranges,term_occurrences=total,
                omitted_occurrences=total-shown,unit='unicode_code_point',next_action='inspect_or_fetch')


def _fallback_terms(query):
    # Only derive contiguous fragments. Exact phrase mode is handled separately.
    fragments = list(dict.fromkeys(filter(None, [_question_subject(query), *_subject_terms(query)])))
    if not fragments and re.fullmatch(r'[一-鿿]{4,12}', query) and not re.search(r'他|她|它|这|那|吗|呢|如何|什么|之前|后来', query):
        fragments = [query]
    pairs = [term[i:i+2] for term in fragments for i in range(len(term)-1)
             if re.fullmatch('[一-鿿]{2}', term[i:i+2])]
    generic = {'公司','岗位','文章','作者','职位','这个','那个','后来','研究','问题','之前','更新','版本','时候','大家'}
    return list(dict.fromkeys(term for term in fragments+pairs if term != query and term not in generic))[:24]


def search(assets: EvidenceAssets, request: Search):
    eligible = request.match == 'terms' and request.project_id and len(request.query.split()) == 1
    if eligible and request.cursor:
        try:
            weak = json.loads(base64.urlsafe_b64decode(request.cursor.encode())).get('weak') is True
        except (AttributeError, ValueError, UnicodeError, binascii.Error) as exc:
            raise ValueError('invalid_cursor') from exc
        if weak:
            return _search(assets, request, weak=True)
    result = _search(assets, request)
    if (eligible and not request.cursor and result['status']=='ok' and not result['items']
            and not result['unavailable_count'] and not result['truncated'] and _fallback_terms(request.query.strip())):
        return _search(assets, request, weak=True)
    return result


def _search(assets: EvidenceAssets, request: Search, *, weak=False):
    if not (assets.root / "index.sqlite3").is_file():
        return SearchResult(status="not_initialized").model_dump()
    terms = [request.query.strip()] if request.match == "phrase" else list(dict.fromkeys(request.query.split()))
    terms = [x for x in terms if x]
    if weak:
        terms = _fallback_terms(request.query.strip())
        if not terms:
            raise ValueError('invalid_cursor')
    if len(terms) > 30:
        raise ValueError("too_many_query_terms")
    fingerprint = hashlib.sha256(encoded(request.model_dump(exclude={"cursor", "max_chars", "limit"})).encode()).hexdigest()
    with assets.connection() as conn:
        conn.create_function('kr_project_id', 1, canonical_project_id, deterministic=True)
        if not conn.in_transaction: conn.execute("BEGIN")
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_meta'").fetchone():
            return SearchResult(status="upgrade_required").model_dump()
        generation = conn.execute("SELECT value FROM knowledge_meta WHERE key='generation'").fetchone()[0]
        high = conn.execute("SELECT COALESCE(MAX(rowid),0) FROM assets").fetchone()[0]
        scope_high = conn.execute("SELECT COALESCE(MAX(rowid),0) FROM asset_scopes").fetchone()[0]
        last = None
        if request.cursor:
            try:
                token = json.loads(base64.urlsafe_b64decode(request.cursor.encode()))
                if token["query"] != fingerprint:
                    raise ValueError("cursor_stale_restart_search")
                high, scope_high, last = token["high"], token["scope_high"], token["last"]
                if type(high) is not int or type(scope_high) is not int or high < 0 or scope_high < 0 or not isinstance(last,list) or len(last)!=3:
                    raise ValueError("invalid_cursor")
            except (KeyError, TypeError, json.JSONDecodeError, UnicodeError, binascii.Error) as exc:
                raise ValueError("invalid_cursor") from exc
        where, params = ["s.withdrawn=0", "a.rowid<=?", "a.kind NOT IN ('academic_card','academic_inline','document_processing','document_receipt','github_checkpoint')"], [high]
        if not request.history:
            newer=["newer.rowid<=?", "newer.source_id=a.source_id", "newer.kind=a.kind", "(newer.captured_at>a.captured_at OR (newer.captured_at=a.captured_at AND newer.version_id>a.version_id))"]
            params.append(high)
            if request.project_id or request.task_id:
                scope=["ns.version_id=newer.version_id", "ns.rowid<=?"];params.append(scope_high)
                if request.project_id:scope.append("kr_project_id(ns.project_id)=kr_project_id(?)");params.append(request.project_id)
                if request.task_id:scope.append("ns.task_id=?");params.append(request.task_id)
                newer.append("EXISTS(SELECT 1 FROM asset_scopes ns WHERE "+" AND ".join(scope)+")")
            if request.captured_after is not None:newer.append("newer.captured_at>=?");params.append(request.captured_after)
            if request.captured_before is not None:newer.append("newer.captured_at<=?");params.append(request.captured_before)
            where.append("NOT EXISTS(SELECT 1 FROM assets newer WHERE "+" AND ".join(newer)+")")
        if request.project_id or request.task_id:
            scope = ["sc.version_id=a.version_id", "sc.rowid<=?"]; params.append(scope_high)
            if request.project_id: scope.append("kr_project_id(sc.project_id)=kr_project_id(?)"); params.append(request.project_id)
            if request.task_id: scope.append("sc.task_id=?"); params.append(request.task_id)
            where.append("EXISTS(SELECT 1 FROM asset_scopes sc WHERE " + " AND ".join(scope) + ")")
        if request.kind: where.append("a.kind=?"); params.append(request.kind)
        if request.captured_after is not None: where.append("a.captured_at>=?"); params.append(request.captured_after)
        if request.captured_before is not None: where.append("a.captured_at<=?"); params.append(request.captured_before)
        term_where = []
        for term in terms:
            if len(term) >= 3:
                term_where.append("(instr(lower(a.title),lower(?))>0 OR a.version_id IN (SELECT version_id FROM asset_fts WHERE asset_fts MATCH ?))")
                params.extend([term, '"' + term.replace('"', '""') + '"'])
            else:
                term_where.append("(instr(lower(a.title),lower(?))>0 OR instr(lower(f.body),lower(?))>0)")
                params.extend([term, term])
        if term_where: where.append("(" + (" OR " if weak or request.match=="any" else " AND ").join(term_where) + ")")
        scores, score_params = [], []
        for term in terms:
            scores.append("CASE WHEN instr(lower(a.title),lower(?))>0 THEN 8 ELSE 0 END")
            score_params.append(term)
            if weak:
                scores.append('CASE WHEN instr(lower(f.body),lower(?))>0 THEN 3 ELSE 0 END')
                score_params.append(term)
        scores.append("CASE WHEN ?<>'' AND instr(lower(f.body),lower(?))>0 THEN 4 ELSE 0 END")
        score_params.extend([request.query, request.query])
        sql = "SELECT a.*, ("+"+".join(scores)+") AS relevance FROM assets a JOIN sources s USING(source_id) JOIN asset_fts f ON f.version_id=a.version_id WHERE " + " AND ".join(where)
        args = [*score_params,*params]
        if last:
            sql = "SELECT * FROM ("+sql+") WHERE relevance<? OR (relevance=? AND captured_at<?) OR (relevance=? AND captured_at=? AND version_id>?)"
            args.extend([last[0],last[0],last[1],last[0],last[1],last[2]])
        sql += " ORDER BY relevance DESC,captured_at DESC,version_id LIMIT ?"
        rows = conn.execute(sql,[*args,request.limit+1]).fetchall()
        result = SearchResult(generation=generation).model_dump()
        if weak:
            result['ranking'] = 'project_literal_fragments_verify_identity_before_use'
        def cursor(consumed):
            row = rows[consumed-1] if consumed else None
            key = [row["relevance"],row["captured_at"],row["version_id"]] if row else last
            return base64.urlsafe_b64encode(encoded({"query":fingerprint,"high":high,"scope_high":scope_high,"last":key,"weak":weak}).encode()).decode()
        consumed=0
        for row in rows[:request.limit]:
            row = dict(row)
            try:
                assets.assert_available(conn,row)
                text = assets._verified_text(row)
            except ValueError as exc:
                if str(exc) not in {'version_not_found_or_withdrawn','provenance_version_missing','asset_missing','asset_integrity_mismatch'}:raise
                result['unavailable_count']+=1
                consumed+=1
                continue
            # Regex spans refer to original code points, never normalized-index offsets.
            positions = [m.start() for t in terms if (m := re.search(re.escape(t), text, re.IGNORECASE))]
            start = max(0, min(positions, default=0)-80)
            end = min(len(text), start+400)
            hit = {"asset":assets._ref(row),"excerpt":text[start:end],"start":start,"end":end,
                   "citation":f"kr:{row['version_id']}#chars={start}-{end}",
                   "match_reason":"literal_terms_and_title; excerpt_is_not_complete_source"}
            from kr_core.evidence_store import reading_windows
            spans = reading_windows(text, terms, size=320, limit=3)
            # Scattered mentions can exhaust the budget before the actual phrase.
            # Keep the first definition and a later qualification, then fill gaps.
            if len(terms) > 1:
                exact = reading_windows(text, [request.query.strip()], size=320, limit=2)
                if exact:
                    for left, right in spans:
                        if len(exact) == 3:
                            break
                        if all(right <= a or left >= b for a, b in exact):
                            exact.append((left, right))
                    spans = exact
            if spans:
                start,end = spans[0]
                hit.update(start=start,end=end,excerpt=text[start:end],citation=f"kr:{row['version_id']}#chars={start}-{end}")
            else:
                hit['match_reason']='preview_without_body_match'
            if weak:
                hit['match_reason'] = 'weak_literal_overlap_verify_identity_and_read; ' + hit['match_reason']
            hit["passages"] = [{"start":left,"end":right,"text":text[left:right],"citation":f"kr:{row['version_id']}#chars={left}-{right}"} for left,right in spans]
            hit["reading"] = _preview_scope(text, terms, hit)
            result["items"].append(hit)
            result.update(next_cursor=cursor(consumed+1),truncated=True)
            while consumed==0 and hit['passages'] and len(encoded(result)) > request.max_chars:
                hit['passages'].pop()
                hit['reading'] = _preview_scope(text, terms, hit)
            if len(encoded(result)) > request.max_chars:
                result["items"].pop()
                if not result["items"]: raise ValueError("budget_too_small_increase_max_chars")
                break
            consumed+=1
        more = len(rows) > consumed
        result.update(truncated=more,next_cursor=cursor(consumed) if more else None)
        # Spend only the space left over after evidence and pagination. A hint must
        # never displace a passage or break an existing small-budget request.
        remaining = request.max_chars - len(encoded(result))
        for hit in result['items']:
            hint = _readback(request, hit['asset']['version_id'])
            cost = len(encoded({'readback': hint})) - 1  # nonempty reading: comma, no braces
            if cost <= remaining:
                hit['reading']['readback'] = hint
                remaining -= cost
        if conn.execute("SELECT value FROM knowledge_meta WHERE key='generation'").fetchone()[0]!=generation:
            raise ValueError('index_changed_restart_search')
        return result


def _origin(asset):
    # Group same-work excerpts without merging revisions or treating reposts as independent.
    provenance = asset.get('provenance') or {}
    url = asset.get('source_url') or ''
    return dict(work_key=hashlib.sha256(url.encode('utf-8')).hexdigest()[:24] if url else asset['source_id'],
                source_id=asset['source_id'], content_sha256=asset['normalized_sha256'],
                derived=bool(provenance.get('derived_from') or provenance.get('parent_version_id') or asset['kind']=='report'),
                independence='not_established')


def _question_subject(query):
    """One literal hint from the question, never resolve pronouns or invent aliases."""
    quoted = re.search(r'“([^”\n]{2,48})”|《([^》\n]{2,48})》|"([^"\n]{2,48})"', query)
    if quoted:
        term = quoted[quoted.lastindex].strip()
        return term if len(term) >= 2 else ''
    head = re.sub(r'^(?:请问|想了解|关于|帮我查一下|之前提到的)[，, ]*', '', query)
    if re.match(r'^(?:这|那|他|她|它|我|你|谁|上次|原来|之前|以前|现在|后来|大家|什么|如何|是否|有没有|多少|什么时候|哪里|该|同一)', head):
        return ''
    match = re.match(r'([一-鿿A-Za-z0-9][一-鿿A-Za-z0-9_.+-]{1,23}?)(?=的|还在|还用|是否|有没有|能否|什么时候|现在|后来|最近|到底|反馈|评价|评论|口碑|价格|收费|付费|订阅|更新|招聘|[，,：:])', head)
    if not match or match[1] in {'作者','博主','用户','岗位','公司','论文','文章','问题','评论','视频','产品'}:
        return ''
    return match[1]


def _subject_terms(query):
    """Bounded literal fragments, not generated aliases or a guessed pronoun antecedent."""
    if not re.search('[一-鿿]', query):
        return []
    pieces = re.split(
        r'上回|上次|之前|以前|当时|后来|现在|最近|之前提到|半年后|月后|过了|哪天|什么时候|'
        r'是否|如何|怎么|了吗|还能|能否|有没有|还有|什么|那个|这个|那位|那篇|大家|普遍|'
        r'多少钱|[一二三四五六七八九十百千万两半0-9]+(?:万|千|年后|月后)|开始|用作|可以|到底|请问|帮我|看看|关于|为什么|从哪|这项|抱怨|'
        r'[的在和与及吗呢了还把有是能到从]|[^一-鿿A-Za-z0-9_.+-]+',query)
    return list(dict.fromkeys(x for x in pieces if 2 <= len(x) <= 24 and x != query
        and x not in {'后续','今天','现在','作者','博主','个人','文章','公司','用户','岗位','职位','产品','那条','同一',
                      '问题','有人','那份','这份','研究','论文','这次','那次','新版本','评论'}))[:6]


def _context_score(title, questions):
    # Prefer the title with more literal context, never treat ordering as identity.
    title = title.casefold()
    pairs = {title[i:i+2] for i in range(len(title)-1)}
    return max((sum(pair in q for pair in pairs) for q in map(str.casefold, questions)), default=0)


def prior_candidates(project_id, families, *, assets=None):
    """Round-robin previews of explicit queries. Never fall back to a global search."""
    if not project_id or not project_id.strip():
        return dict(status='unbound', reason='explicit_project_required', versions=[], searched_count=0)
    queries = list(dict.fromkeys(f['query'].strip() for f in families if f.get('query','').strip()))
    results, checks, versions, context = [], [], {}, {}
    # A short receipt, not an unbounded side-effect of opening a research task.
    def lookup(i, query, match="phrase"):
        try:
            page = read(Search(action='search', project_id=project_id, query=query,
                               match=match, limit=4, max_chars=12000), assets)
        except (ValueError, OSError, sqlite3.Error) as exc:
            checks.append(dict(query_index=i, status='unavailable', reason=type(exc).__name__))
            return
        results.append((i, page))
        checks.append(dict(query_index=i, status=page['status'], candidates=len(page['items']),
                           truncated=page['truncated'], unavailable_count=page['unavailable_count']))
    for i, query in enumerate(queries[:8]):
        lookup(i, query)
    original_count = len(queries)
    # A question is rarely a verbatim source sentence. Only retry a clean miss,
    # within the original project and search budget, and disclose the weaker match.
    hint = ''
    if len(queries)==1 and checks[0]['status']=='ok' and not any(
            checks[0][k] for k in ('candidates','unavailable_count','truncated')):
        hint = _question_subject(queries[0])
        alternatives = _fallback_terms(queries[0])
        for term in dict.fromkeys([hint, ' '.join(alternatives)]):
            if not term or term in queries:
                continue
            queries.append(term)
            lookup(len(queries)-1, term, 'any' if term != hint and ' ' in term else 'phrase')
            check = checks[-1]
            check['basis'] = 'inferred_literal_subject_verify_identity'
            if check['status'] != 'ok' or check['unavailable_count'] or check['truncated'] or check['candidates']:
                break
    for offset in range(4):
        for i, page in results:
            if len(page['items']) <= offset:
                continue
            asset = page['items'][offset]['asset']
            version = asset['version_id']
            context[version] = max(context.get(version, 0), _context_score(
                page['items'][offset].get('excerpt', ''), queries[:original_count]))
            candidate = versions.setdefault(version, dict(version_id=version, captured_at=asset['captured_at'],
                title=asset['title'][:150], origin=_origin(asset), matched_queries=[],
                inspect=dict(action='inspect', project_id=project_id, version_id=version)))
            candidate['matched_queries'].append(i)
            if i >= original_count:
                candidate['requires_identity_check']=True
    if len(versions) > 1:
        for candidate in versions.values():
            candidate['requires_identity_check'] = True
        versions = dict(sorted(versions.items(), key=lambda pair:
            (-_context_score(pair[1]['title'], queries[:original_count]), -context[pair[0]])))
    missing = sum(p['unavailable_count'] for _,p in results)
    truncated = len(queries)>len(checks) or len(versions)>8 or any(p['truncated'] for _,p in results)
    states = {c['status'] for c in checks}
    status = 'ok' if states == {'ok'} and not missing else 'partial'
    if len(states)==1 and 'ok' not in states:
        status = next(iter(states))
    return dict(status=status, scope='project_query_candidates_only', versions=list(versions.values())[:8],
                selection='compare_titles_dates_sources_then_read' if len(versions)>1 else 'verify_before_use',
                query_checks=checks, searched_count=len(checks), skipped_count=len(queries)-len(checks),
                queries=queries[:8], unavailable_count=missing, truncated=truncated,
                next_action='verify_identity_and_read' if versions else (
                    'supply_subject_or_clarify_scope' if status=='ok' and not truncated else 'check_search_scope_and_availability'),
                outcome='candidates' if versions else 'no_literal_match' if status=='ok' and not truncated else 'unknown')


def read(request: ReadRequest, assets=None):
    if isinstance(request, Cohort):
        return reconcile_cohort(request)
    if isinstance(request, EvaluationRead):
        from .evaluation_maintenance import Maintenance
        return Maintenance().read(request)
    assets = assets or EvidenceAssets(read_only=True)
    if isinstance(request, ResearchRead):
        from runtime.research_index import ResearchIndex
        return ResearchIndex().read(**request.model_dump(exclude={"action"}),assets=assets)
    if isinstance(request, Search):
        return search(assets, request)
    if isinstance(request, Inspect):
        return inspect_version(assets, request)
    if request.project_id or request.task_id:
        with assets.connection() as conn:
            _scoped_row(conn, assets, request, request.version_id)
    value = assets.fetch(request.version_id, start=request.start, max_chars=request.max_chars,
                         line_start=request.line_start, line_end=request.line_end)
    locations=value.get('locators',[])
    left, right = value['locator']['start'], value['locator']['end']
    value['origin'] = _origin(value['asset'])
    value['reading'] = dict(returned_range=[left, right], total_chars=value['asset']['chars'],
                            omitted_before=left, omitted_after=value['asset']['chars']-right,
                            entire_version_returned=left==0 and right==value['asset']['chars'],
                            basis='this_response_only_not_semantic_review')
    # A line-bounded read may end before the version ends. Do not turn it into
    # an unbounded character read when suggesting the next request.
    if value['next_start'] is not None and request.line_start is None:
        options = request.model_dump(include={'max_chars'}, exclude_defaults=True)
        value['reading']['readback'] = _readback(request, request.version_id, start=value['next_start'], **options)
    value.update(kind='fetch',status='ok',body_budget_chars=request.max_chars,
        budget_unit='unicode_code_points_body',locators_total=len(locations),
        locators_truncated=len(locations)>100,locators=locations[:100],
        citation=f"kr:{request.version_id}#chars={value['locator']['start']}-{value['locator']['end']}")
    return value


def guarded_path(root, path, *, require_file=False):
    root, path = Path(root), Path(path)
    if not root.is_absolute() or not path.is_absolute() or not root.is_dir():
        raise ValueError("existing_absolute_authorized_root_required")
    for part in (root, *root.parents, path, *path.parents):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ValueError("links_not_allowed")
    root, path = root.resolve(), path.resolve()
    if path == root or not path.is_relative_to(root): raise ValueError("outside_authorized_root")
    if require_file and not path.is_file(): raise ValueError("input_missing")
    if str(path).startswith("\\\\"): raise ValueError("network_path_not_supported")
    return path


def prepare_registered_report(*, assets, input_path, approved_input_root, input_sha256, project_id, task_id, report_id, title, derived_from):
    project_id = canonical_project_id(project_id)
    if not project_id or not task_id or not report_id: raise ValueError("project_task_report_identity_required")
    path = guarded_path(approved_input_root, input_path, require_file=True)
    if path.suffix.lower() not in {".md", ".txt"}: raise ValueError("report_text_required")
    with path.open("rb") as handle:
        raw = handle.read(2*1024*1024+1)
    if len(raw)>2*1024*1024: raise ValueError("report_too_large")
    if hashlib.sha256(raw).hexdigest()!=input_sha256: raise ValueError("input_changed")
    for version in derived_from: assets.fetch(version, max_chars=1)
    parents = sorted(set(derived_from))
    provenance = hashlib.sha256(encoded(parents).encode()).hexdigest()
    return {"title": title, "content": raw.decode("utf-8"), "metadata": {
        "project_id": project_id, "task_id": task_id, "report_id": report_id,
        "input_sha256": input_sha256, "derived_from": parents,
        "coverage": "registered_report_text_only", "extractor": "report-registration/v1:" + provenance}}


def register_report(*, assets, input_path, approved_input_root, input_sha256, project_id, task_id, report_id, title, derived_from):
    draft = prepare_registered_report(assets=assets, input_path=input_path, approved_input_root=approved_input_root,
        input_sha256=input_sha256, project_id=project_id, task_id=task_id, report_id=report_id, title=title, derived_from=derived_from)
    project_id = draft["metadata"]["project_id"]
    identity = hashlib.sha256(encoded([project_id, task_id, report_id]).encode()).hexdigest()
    ref = assets.put("kr-report:"+identity, draft["content"], kind="report", title=title, metadata=draft["metadata"])
    assets.reference_many([ref["version_id"],*derived_from],task_id,project_id=project_id,task_id=task_id)
    return {"status":"registered","asset":ref,"input_sha256":input_sha256,"evidence_assets":[ref]}
