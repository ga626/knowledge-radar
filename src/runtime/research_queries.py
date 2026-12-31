"""查询族只描述可执行意图；未知生态保留为机会，不按套餐关闭。"""
from __future__ import annotations
import hashlib
import re
from contextvars import ContextVar
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

CURRENT_RESEARCH_ACTION = ContextVar('kr_research_action', default=None)


class ResearchQuestion(BaseModel):
    """Agent-declared scope; absence never means universal coverage."""
    model_config = ConfigDict(extra='forbid')
    question_id: str = Field(min_length=1, max_length=128, pattern=r'\S')
    text: str = Field(min_length=1, max_length=2000, pattern=r'\S')
    required: bool = True
    languages: list[str] = Field(default_factory=list, max_length=20)
    populations: list[str] = Field(default_factory=list, max_length=20)
    regions: list[str] = Field(default_factory=list, max_length=20)
    information_roles: list[str] = Field(default_factory=list, max_length=20)
    time_scope: str = Field(default='', max_length=500)
    content_scope: str = Field(default='', max_length=500)


class ResearchQuery(BaseModel):
    """执行者查询族；枚举和约束直接投影到MCP/CLI同源合同。"""
    model_config = ConfigDict(extra='forbid')
    query: str = Field(min_length=1, max_length=500, pattern=r'\S')
    intent: Literal['discovery', 'counterevidence', 'implementation', 'experience',
                    'citation_follow', 'gap_follow', 'pagination']
    language: str = Field(default='unknown', max_length=24)
    source_ecology: str = '*'
    family_id: str = ''
    parent_event_id: str = ''
    gap_id: str = ''
    question_id: str = Field(default='', max_length=128)
    action_id: str = Field(default='', max_length=200)


def normalize_ecology(value):
    from capability_manifest.ecologies import source_ecology_manifest, ecology_for_platform
    value = str(value or '*').strip()
    if value == '*' or value in source_ecology_manifest()['ecologies']:
        return value, 'known'
    mapped = ecology_for_platform(value)
    return (mapped, 'alias') if mapped != 'unmapped' else (value, 'unsupported')


def query_families(objective, supplied=None):
    if supplied is None:
        # 默认只提出一个原语种草案；不伪造翻译或已完成跨语扩搜。
        query = re.sub(r'\s+', ' ', str(objective)).strip()
        if len(query) > 500:
            query = query[:245] + ' … ' + query[-250:]
        return [{'family_id': 'query-' + hashlib.sha256(query.encode()).hexdigest()[:16], 'query': query, 'intent': 'discovery', 'language': 'zh' if re.search('[一-鿿]', query) else 'en', 'source_ecology': '*', 'parent_event_id': '', 'gap_id': '', 'origin': 'agent_draft', 'translation_verified': False}]
    if not isinstance(supplied, list) or not supplied:
        raise ValueError('invalid_query_families')
    result = []
    for row in supplied:
        if isinstance(row, ResearchQuery):
            row = row.model_dump()
        if not isinstance(row, dict):
            raise ValueError('invalid_query_family')
        query = str(row.get('query') or '').strip()
        if not query or len(query) > 500:
            raise ValueError('query_must_be_1_to_500_characters')
        if row.get('intent') not in {'discovery', 'counterevidence', 'implementation', 'experience', 'citation_follow', 'gap_follow', 'pagination'}:
            raise ValueError('query_intent_required')
        ecology, resolution = normalize_ecology(row.get('source_ecology'))
        result.append({'family_id': str(row.get('family_id') or 'query-' + hashlib.sha256(repr((query,ecology,row['intent'],row.get('language') or 'unknown',row.get('question_id') or '',row.get('gap_id') or '',row.get('action_id') or '')).encode()).hexdigest()[:16]), 'query': query, 'intent': row['intent'], 'language': str(row.get('language') or 'unknown')[:24], 'source_ecology': ecology, 'ecology_resolution': resolution, 'parent_event_id': str(row.get('parent_event_id') or ''), 'gap_id': str(row.get('gap_id') or ''), 'origin': 'executor_supplied', 'translation_verified': False})
        result[-1].update(question_id=str(row.get('question_id') or ''), action_id=str(row.get('action_id') or ''))
    return result


def query_for_ecology(families, ecology):
    return next((row for row in families if row['source_ecology'] == ecology), next((row for row in families if row['source_ecology'] == '*'), None))


def inquiry_followups(questions, queries, gaps, candidates):
    """Observed coverage, never a requirement to search or a verdict on truth."""
    actions = []
    def add(reason, target='', **details):
        actions.append(dict(reason=reason, target=target, **details))
    by_id = {q['family_id']:q for q in queries}
    hits, routes = set(), {}
    for query in queries:
        actual = by_id.get(query.get('shared_with'),query)
        status = actual.get('status')
        target = query.get('question_id') or query.get('gap_id')
        if status in ('failed','skipped') or (status=='ok' and actual.get('returned_count')==0):
            add('change_route' if status!='ok' else 'change_terms', target or '',
                family_id=query['family_id'], outcome=status if status!='ok' else 'zero')
        elif status in ('ok','partial') and actual.get('returned_count'):
            hits.add(target)
        routes.setdefault(str(query.get('query') or '').strip().casefold(),set()).add(query.get('source_ecology'))
    unresolved = {gap['question_id'] for gap in gaps}
    for q in questions:
        qid=q['record_id']
        if q.get('required',True) and not q.get('closed') and qid not in hits and qid in unresolved:
            add('seek_missing_side' if len(questions)>1 and any(hits) else 'check_unobserved_question',qid,
                question=q.get('text','')[:180])
    for gap in gaps:
        for key in ('populations','languages','regions','time_scope','content_scope','information_roles'):
            missing=gap.get('missing_'+key)
            if missing:
                add('follow_'+key,gap['question_id'], missing=missing)
    if any(len(v)>1 for k,v in routes.items() if k):
        add('adapt_terms_to_channel')
    if queries and not any(q.get('intent')=='counterevidence' and q.get('status') in ('ok','partial') for q in queries):
        add('consider_counterexample_if_relevant')
    for c in candidates:
        if c.get('publication_conflict') or c.get('publication_window') not in ('eligible',None,''):
            add('verify_publication_on_original',c['candidate_id'])
        if c.get('suspected_reprint_group'):
            add('trace_shared_origin',c['candidate_id'])
    return actions
