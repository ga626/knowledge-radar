"""Bounded public requests; no private browser, paid fallback or redirect following."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import hashlib
import time
import uuid
from urllib.parse import urlsplit
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field
from runtime.execution_context import check_execution
from runtime.proxy_config import http_client
from runtime.operation_checkpoint import OperationCheckpoint
from runtime.paths import runtime_state_dir
from kr_core.source_urls import public_evidence_payload
from runtime.file_write_lock import file_write_lock
from kr_core.evidence_assets import EvidenceAssets
from collectors.platform.public_catalog import catalog


# Declared, not a health claim. Keep one whitelist for discovery and execution.
ACTIONS = {
    'hn': 'search latest popular jobs author detail replies',
    'stackoverflow': 'search latest detail answers replies history',
    'npm': 'search detail history', 'github': 'releases history compare replies',
    'reddit': 'search latest popular author detail replies',
    'apple_podcasts': 'search popular detail episodes', 'wayback': 'history',
    'openalex': 'detail citations references', 'sec':'history detail',
    'bilibili':'popular author series replies','v2ex':'author replies',
    'youtube':'author series playlist',
    'nowcoder':'browse search detail replies','nowcoder_jobs':'browse search detail',
    'nowcoder_feed':'browse search detail replies',
    'linkedin':'browse search detail','linkedin_posts':'search detail',
    'douyin':'browse search detail author topic','douyin_note':'browse search detail',
    'xiaoyuzhou':'browse search detail author',
}


def suggested_routes(*terms):
    """Offer related directories, never start a platform or claim coverage."""
    import re
    aliases = {
        'hn': ('hacker news',), 'stackoverflow': ('stack overflow',),
        'apple_podcasts': ('苹果播客', 'apple podcast', 'apple podcasts'),
        'wayback': ('internet archive', '网页快照', '互联网档案馆'),
        'nowcoder': ('牛客',), 'douyin': ('抖音',), 'linkedin': ('领英',),
        'xiaoyuzhou': ('小宇宙',), 'bilibili': ('b站', 'b 站', '哔哩哔哩'),
        'youtube': ('油管',), 'sec': ('美国证监会',),
    }
    text = ' '.join(terms).casefold()
    def mentioned(name):
        if not name.isascii():
            return name in text
        return bool(re.search(r'(?<![a-z0-9_])' + re.escape(name) + r'(?![a-z0-9_])', text))
    options = {}
    for key, actions in action_catalog()['routes'].items():
        parent = key.split('_', 1)[0] if key.split('_', 1)[0] in ACTIONS else key
        if any(mentioned(name) for name in (key, parent, *aliases.get(parent, ()))):
            options[key] = actions
    return options


def action_catalog(platform='',action=''):
    return dict(basis='declared_not_probed',tool='search_public_catalog',
        routes={k:v.split() for k,v in ACTIONS.items() if (not platform or k==platform) and (not action or action in v.split())},
        read='read_knowledge:fetch(version_id)',resume='repeat_same_request_with_next_cursor',
        limits='anonymous_only_except_explicit_youtube_key; directory_is_not_body')


class PublicRequest(BaseModel):
    model_config=ConfigDict(extra='forbid', json_schema_extra={'x-kr-catalog':action_catalog()})
    platform: Literal['hn','stackoverflow','reddit','apple_podcasts','npm','github','sec','wayback','openalex','bilibili','v2ex','youtube',
                      'nowcoder','nowcoder_feed','nowcoder_jobs','linkedin','linkedin_posts','douyin','douyin_note','xiaoyuzhou']
    action: Literal['latest','popular','jobs','browse','search','detail','answers','replies','history','author','topic',
                    'episodes','series','playlist','citations','references','compare','releases']
    query: str=Field(default='',max_length=300)
    object_id: str=Field(default='',max_length=500)
    region: str=Field(default='',max_length=100)
    limit: int=Field(default=10,ge=1,le=50)
    cursor: str=Field(default='',pattern=r'^([0-9a-f]{32})?$')


class PublicGet:
    has_next=False
    backoff=0

    def render(self,url,html,**options):
        from generic_web.dynamic import render_public_document
        if url!=self.page_url:raise ValueError('render_origin_rejected')
        self.render_attempted=True
        return render_public_document(url,html,headers=self.render_headers,**options)

    def __call__(self,url,*,html=False):
        check_execution()
        if urlsplit(url).scheme!='https':raise ValueError('https_required')
        with http_client(timeout=12,follow_redirects=False) as client:
            with client.stream('GET',url,headers={'User-Agent':'KnowledgeRadar public research/1.0'}) as r:
                if r.status_code!=200:raise ValueError('http_'+str(r.status_code))
                self.has_next='next' in r.links
                data=bytearray();deadline=time.monotonic()+25
                for chunk in r.iter_bytes(65536):
                    check_execution()
                    if len(data)+len(chunk)>12*1024*1024:raise ValueError('catalog_response_too_large')
                    if time.monotonic()>deadline:raise ValueError('catalog_time_budget')
                    data.extend(chunk)
                if html:
                    if 'html' not in r.headers.get('Content-Type',''):raise ValueError('unexpected_content_type')
                    self.page_url=url
                    self.render_headers={k:v for k,v in r.headers.items() if k.lower() in
                                         ('content-security-policy','referrer-policy','permissions-policy')}
                    return bytes(data).decode(r.encoding or 'utf-8')
                result=json.loads(data)
                if isinstance(result,dict):self.backoff=int(result.get('backoff',0))
                return result


def _store(rows,scope,site):
    assets=EvidenceAssets()
    for row in rows:
        check_execution()
        body=row.pop('body','')
        if not body.strip() or row.get('deleted') or row.get('dead'):continue
        ref=assets.put(row['url'],body,kind='description' if scope=='description_not_media' else 'content',
            title=row['title'],metadata={'coverage':scope,'extractor':site+'/public-v1',
                      'catalog_object_key':site+':'+row['object_id']})
        row.update(version_id=ref['version_id'],source_id=ref['source_id'],total_chars=len(body))


def _available(result):
    # Pin only the delivered page. Re-check availability even on replay; never
    # carry forward a stale aggregate or grant a pending version to this page.
    rows=[]
    refs=[]
    for row in result.get('items',[]):
        if row.get('version_id'):
            try:
                asset=EvidenceAssets(read_only=True).fetch(row['version_id'],max_chars=1)['asset']
            except (OSError,ValueError):
                continue
            refs.append({k:asset[k] for k in ('source_id','version_id','kind','coverage')})
        rows.append(row)
    value={**result,'evidence_assets':refs}
    if len(rows)!=len(result.get('items',[])):
        value.update(status='partial',items=rows,returned_count=len(rows),
                     stop_reason='unavailable_version',end_proven=False)
    if value.get('action')=='detail' and len(rows)==1:
        row=rows[0]
        if refs and refs[0]['kind']=='content':
            value['url']=row['url']
            value['content_coverage']={'mode':'catalog_detail_text','coverage':refs[0]['coverage']}
        elif refs and refs[0]['kind']=='description' and value['platform'] in ('douyin','douyin_note','xiaoyuzhou'):
            missing = ['images'] if value['platform']=='douyin_note' else ['speech','subtitles','frames']
            if value['platform']=='xiaoyuzhou':missing=['audio','transcript']
            value.update(status='partial',url=row['url'],stop_reason='description_not_media',end_proven=False,
                         content_coverage={'mode':'description_only','request_satisfied':False,
                                           'unobserved':missing+['comments','replies']})
        elif not refs and value.get('scope') not in ('metadata_only','directory_first_200_not_transcript'):
            reason=('deleted' if row.get('deleted') else 'dead' if row.get('dead') else
                    'external_link_only' if row.get('external_url') else 'detail_body_unavailable')
            value.update(status='partial',stop_reason=reason,end_proven=False)
    if value.get('platform')=='nowcoder_jobs' and value.get('action')=='search':
        value['site_search'] = dict(visible_matches=value.get('scope')=='school_search_visible_matches',
            complete=False, gap=next((x['site_search_gap'] for x in rows if x.get('site_search_gap')),None))
        if not value['site_search']['visible_matches']:
            value.update(status='partial',end_proven=False,next_action='verify_site_search_or_open_known_job',
                         stop_reason='recommendations_not_search_results')
    if 'scope' in value:
        if not rows and value.get('status')=='ok' and not value.get('end_proven'):
            value.update(status='partial',stop_reason='empty_window_not_confirmed_zero')
        # Remote pagination and draining a previously fetched window are different operations.
        value['window'] = dict(
            next='buffered_items' if value.get('pending_count') else
                 'remote_page' if value.get('next_cursor') else
                 'confirmed_end' if value.get('end_proven') else 'unconfirmed_end',
            text_versions=len(refs), cards_without_text=len(rows)-len(refs),
            unread_replies=value['scope']=='visible_replies_more_unread',
            zero_confirmed=not rows and bool(value.get('end_proven')) and not value.get('duplicates')
                           and value.get('first_page') is True,
            basis='current_listing_only_not_population_or_reading')
    return value


def follow(req, research_task_id='', *, get=None):
    from runtime.research_ledger import _read
    task=_read(research_task_id) if research_task_id else None
    if research_task_id and not task:raise ValueError('unknown_research_task')
    if req.action not in ACTIONS[req.platform].split():raise ValueError('action_not_supported')
    if req.region and req.platform!='linkedin':raise ValueError('region_not_supported')
    getter=get or PublicGet()
    digest=hashlib.sha256(req.model_dump_json(exclude={'cursor'}).encode()).hexdigest()
    actor='anonymous'
    if req.platform=='youtube':
        from collectors.platform.youtube import youtube_api_key
        if not youtube_api_key():return dict(status='failed',failure_type='youtube_api_key_missing',items=[],request_executed=False)
        actor=hashlib.sha256(youtube_api_key().encode()).hexdigest()
    scope=dict(task=research_task_id,query_hash=digest,actor=actor,contract=1)
    root=runtime_state_dir()/'public-catalog'
    def checkpoint(token):
        return OperationCheckpoint(root,{'token':token},scope,max_age_s=None)
    token=req.cursor or uuid.uuid4().hex
    state=checkpoint(token)
    with file_write_lock(state.path.with_suffix('.inflight')):
        saved=state.read()
        if req.cursor and not saved:raise ValueError('cursor_scope_or_version_mismatch')
        if saved.get('inflight'):return dict(status='failed',failure_type='request_outcome_unknown',retryable=False)
        if saved and saved.get('expires',0)<time.time():raise ValueError('cursor_expired_restart_with_overlap')
        if 'receipt' in saved:
            return _available({**saved['receipt'],'reused':True})
        if time.time()<saved.get('resume_after',0):return dict(status='pending',resume_after=saved['resume_after'],next_cursor=token)
        seen=set(saved.get('seen',[]));pending=saved.get('pending',[])
        pos=saved.get('position');at=saved.get('observed_at')
        kind=saved.get('kind','');blocked=None;duplicates=0
        if not pending:
            state.write(dict(inflight=True))
            try:
                at=datetime.now(timezone.utc).isoformat()
                rows,pos,kind=catalog(req,pos,getter)

                unique=[]
                for row in rows:
                    ident=row['object_id']
                    if ident in seen:duplicates+=1;continue
                    seen.add(ident);unique.append(row)
                if (rows or pos is not None) and not unique:blocked='no_progress'
                if kind in ('not_found','no_closest_snapshot'):blocked=kind
                if req.platform=='hn' and req.action=='replies' and kind=='parent_unavailable':blocked=kind
                if req.action=='detail' and not unique:blocked='detail_not_returned'
                if len(seen)>20000:raise ValueError('collection_too_large')
                _store(unique,kind,req.platform)
                pending=public_evidence_payload(unique)
            except (httpx.HTTPError,ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError,LookupError) as exc:
                code=str(exc) if type(exc) is ValueError and str(exc).isascii() and str(exc).replace('_','').isalnum() else type(exc).__name__
                next_step = {'http_429':'wait_for_platform_cooldown', 'http_403':'check_access_or_alternate_source',
                             'school_search_service_unavailable':'verify_site_search_or_open_known_job',
                             'http_404':'check_public_entry_or_known_object', 'manual_action_required':'manual_action_required',
                             'render_navigation_blocked':'review_original_page_no_auto_retry'}.get(code,
                             'check_canonical_public_entry' if code.startswith('http_3') else 'review_failure_no_auto_retry')
                if isinstance(exc,httpx.TransportError):next_step='check_transport_before_new_request'
                result=dict(platform=req.platform,action=req.action,status='failed',failure_type=code,items=[],observed_at=at,retryable=False,
                            manual_action_required=code=='manual_action_required',next_action=next_step,returned_count=0,
                            last_confirmed_count=len(seen),end_proven=False)
                if req.platform in ('douyin','douyin_note') and getattr(getter,'page_url',''):
                    result.update(action=req.action,page_url=getter.page_url,
                                  render_attempted=bool(getattr(getter,'render_attempted',False)),
                                  navigation_blocked=code=='render_navigation_blocked')
                state.write(dict(receipt=result,expires=time.time()+1800));return result
        batch,pending=public_evidence_payload(pending[:req.limit]),pending[req.limit:]
        for row in batch:
            actions=ACTIONS[req.platform].split()
            options={}
            if 'detail' in actions and req.action in ('search','latest','popular','jobs','browse','author','replies','topic'):
                if req.platform not in ('reddit','stackoverflow','nowcoder','nowcoder_feed') or req.action!='replies':options['detail']=row['object_id']
            if req.platform=='xiaoyuzhou' and req.action=='detail' and row.get('parent'):options['author']=row['parent']
            if req.platform=='hn':options['replies']=row['object_id']
            if req.platform=='stackoverflow' and req.action in ('detail','answers','latest','search'):
                options.update(replies=row['object_id'], history=row['object_id'])
            if req.platform=='sec' and req.action=='history':
                target='history' if row.get('kind')=='older_segment' else 'detail'
                row['follow']=[dict(platform='sec',action=target,object_id=req.object_id,query=row['object_id'])]
            if req.platform=='bilibili' and row.get('aid') and req.action!='replies':
                row['detail_url']=row['url']
            if req.platform in ('reddit','nowcoder','nowcoder_feed') and req.action in ('search','latest','popular','detail','author','browse'):options['replies']=row['object_id']
            if req.platform=='stackoverflow' and req.action in ('search','latest','detail'):options['answers']=row['object_id']
            if req.platform=='apple_podcasts' and req.action!='episodes':options['episodes']=row['object_id']
            if req.platform=='youtube' and req.action in ('series','author'):options['playlist']=row['object_id']
            if req.platform=='npm' and req.action in ('search','detail'):options['history']=row['object_id']
            if req.platform=='openalex':options.update(citations=row['object_id'],references=row['object_id'])
            if row.get('author') and 'author' in actions and row['author']!='[deleted]':options['author']=str(row['author'])
            if options:row['follow']=[dict(platform=req.platform,action=act,object_id=obj) for act,obj in options.items()]
            if row.get('version_id'):row['read']=dict(action='fetch',version_id=row['version_id'],task_id=research_task_id)
        resume=None
        if kind in ('school_search_visible_matches','school_recommendations_only','local_filter_recommendations_only','search_page_links_unverified','visible_replies_more_unread'):
            blocked=kind
        if pending or (not blocked and pos is not None):
            resume=uuid.uuid4().hex
            checkpoint(resume).write(dict(position=pos,seen=sorted(seen),pending=pending,kind=kind,observed_at=at,
                expires=time.time()+1800,resume_after=max(saved.get('resume_after',0),time.time()+getattr(getter,'backoff',0))))
        result=dict(platform=req.platform,action=req.action,status='partial' if blocked else 'ok',scope=kind,observed_at=at,
                    first_page=not req.cursor,requested_limit=req.limit,items=batch,returned_count=len(batch),pending_count=len(pending),duplicates=duplicates,
                    next_cursor=resume,stop_reason=blocked or ('continue' if resume else 'no_more_confirmed_positions'),
                    end_proven=not blocked and not resume and kind in {'site_page','listed_ids','published_versions','references','immediate_children_only'},
                    coverage='returned_window_not_population')
        delivered=_available(result)
        if research_task_id and delivered['evidence_assets']:
            EvidenceAssets().reference_many([x['version_id'] for x in delivered['evidence_assets']],
                research_task_id,project_id=task.get('project_id',''),task_id=research_task_id)
        state.write(dict(receipt=result,expires=time.time()+1800))
        return delivered
