"""BOSS DOM collector through the shared OpenCLI daily-browser bridge.

本站点只保留固定 DOM 操作、城市及职位语义；公共通道不包含站点知识。
"""
from __future__ import annotations

import time
import hashlib
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import json
from runtime.native_site import NativeSite
from runtime.recruitment_city import resolve_recruitment_city

HOME = "https://www.zhipin.com/web/geek/jobs"
LOGIN_URL = 'https://www.zhipin.com/web/user/'


def authenticated(data):
    return bool(data.get('authenticated_ui') and not data.get('login') and not data.get('risk'))


def search_url(keyword: str, city: str = "", filters=None) -> str:
    resolution = resolve_recruitment_city("boss", city)
    if city and resolution.get("status") == "missing":
        raise ValueError("city_mapping_missing")
    params = {"query": keyword}
    if resolution.get("param_value"):
        params["city"] = resolution["param_value"]
    import re
    for k,v in (filters or {}).items():
        if k not in {'experience','degree','industry','salary'} or not re.fullmatch(r'[0-9]{1,8}(?:,[0-9]{1,8}){0,9}',v):
            raise ValueError('invalid_boss_filters')
        params[k]=v
    return HOME + "?" + urlencode(params)


def _failure(code: str, *, request_id: str = "", retryable: bool = False, **extra):
    manual = code in {'login_required','AUTH_REQUIRED'}
    cooling = code in {'anti_bot_verification','SECURITY_BLOCK','rate_limited'}
    return {
        "platform": "BOSS直聘",
        "status": "failed",
        "failure_type": code,
        "error": {"type": code, "failure_type": code, "manual_action_required": manual},
        "items": [],
        "retryable": retryable,
        "manual_action_required": manual,
        "resume_policy": "bounded_read_only_probe" if cooling else "stop_no_auto_resume" if code == 'request_outcome_unknown' else "explicit_retry",
        "metadata": {"transport": "opencli", "ownership": "borrowed", "request_id": request_id, **extra},
    }


class BossOpenCLI:
    def request(self, operation, payload, *, platform='boss', timeout_s=30):
        if operation == 'probe':
            return {'ok': False, 'code': 'auth_state_unconfirmed', 'request_executed': False}
        if platform != 'boss' or operation not in {'search','detail','probe','auth_verify','login','attention','release','release_login'}:
            return {'ok': False, 'code': 'unsupported_boss_operation', 'request_executed': False}
        url = str(payload.get('url') or '')
        if url and (urlsplit(url).scheme != 'https' or urlsplit(url).hostname not in {'www.zhipin.com','zhipin.com'}):
            return {'ok': False, 'code': 'invalid_boss_url', 'request_executed': False}
        from runtime.opencli_bridge import invoke_page
        source = Path(__file__).with_name('boss_dom.js').read_text(encoding='utf-8').rstrip().rstrip(';')
        expression = '(async()=>{const site=' + source + ';return await site.extract(' + json.dumps(operation) + ');})()'
        return invoke_page(session='kr:boss', operation=operation, request_id=payload.get('request_id'), url=url, expression=expression,
            wait_selector=('.nav-figure img,.user-name,.sign-dialog,.sign-form,.geetest_panel,.verify-wrap' if operation == 'auth_verify' else
                           '.job-card-wrapper,.job-sec-text,.sign-dialog,.sign-form,.geetest_panel,.verify-wrap,.job-empty-wrapper'),
            passive_manual_login=True, isolated_work=True,
            steps=([{'expression':"""(() => {
              const cards=[...document.querySelectorAll('a[href*="/job_detail/"]')];
              if(!cards.length || cards.length >= TARGET)return {ready:true};
              cards.at(-1).scrollIntoView({block:'end'});return {clicked:true};
            })()""".replace('TARGET',str(int(payload['limit']))), 'wait':{'time':.6,'timeout':2}}]
                * min(int(30/.6), 2 + int(payload['limit'])//8) if operation=='search' and payload.get('limit',0)>20 else []),
            capture_pattern='/wapi/zpgeek/search/joblist.json' if operation == 'search' else '',
            network_expression=('(rows, state)=>(' + source + ').enrich(rows,state)' if operation == 'search' else ''),
            capture_region_field='salary_capture' if operation == 'detail' else '')

    def health(self):
        from runtime.xhs_opencli import connection_status
        status = connection_status()
        return {'ok': status['connected'], 'connected': status['connected'], 'transport': 'opencli',
                'auth_state': 'not_probed', 'connection_reason': status['connection_reason']}

    def cancel_task(self, task_id):
        return {'task_id': task_id, 'browser_closed': False, 'cleanup': 'owned_session_idle_timeout'}

    def cancel(self, request_id):
        return {'request_id': request_id, 'browser_closed': False, 'cleanup': 'owned_session_idle_timeout'}


class BossSite(NativeSite):
    def bridge(self): return BossOpenCLI()
    def transport_name(self): return 'opencli'
    def resource_name(self): return 'opencli:boss'

    def runtime_identity(self):
        from runtime.opencli_bridge import connection_config
        config = connection_config()
        from runtime.browser_channel import browser_resource_contract
        contract = browser_resource_contract(ownership='borrowed', resource_id='opencli:boss', generation=str(config['context_id']), driver='opencli')
        return {**contract, 'backend': 'opencli', 'context': config['context_id'],
                'dom_sha256': hashlib.sha256(Path(__file__).with_name('boss_dom.js').read_bytes()).hexdigest(),
                'auth_generation': self.state().get('auth_generation', '')}


def _bridge():
    return BossOpenCLI()


def _site():
    return BossSite('boss', 'BOSS直聘', HOME, LOGIN_URL, authenticated)


def state_path(): return _site().state_path()
def admission(): return _site().admission()
def runtime_identity(): return _site().runtime_identity()
def interaction_status(): return _site().interaction_status()
def request_login(*, activate=False): return _site().request_login(activate=activate)
def complete_login(): return _site().complete_login()
def cancel_login(): return _site().cancel_login()
def probe_auth(): return _site().probe_auth()


def _map_response(response: dict, *, operation: str):
    if not response.get("ok"):
        code = str(response.get("code") or response.get("failure_type") or "native_command_failed")
        mapping = {
            "native_host_unavailable": "native_host_unavailable",
            "native_host_unreachable": "native_host_unreachable",
            "browser_disconnected": "browser_disconnected",
            "native_command_timeout": "native_command_timeout",
            "cancelled": "cancelled",
            "SECURITY_BLOCK": "SECURITY_BLOCK",
            "AUTH_REQUIRED": "AUTH_REQUIRED",
        }
        result = _failure(mapping.get(code, code), request_id=str(response.get("request_id") or ""), retryable=False)
        if response.get('resume_policy'):
            result['resume_policy'] = response['resume_policy']
        if response.get('request_executed') is False or code in {'native_host_unavailable', 'native_host_unreachable', 'browser_busy', 'invalid_boss_url'}:
            result['request_executed'] = False
        return result
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    if data.get("risk"):
        from runtime.file_write_lock import file_write_lock
        from runtime.native_site import write_state
        with file_write_lock(state_path()):
            write_state(state_path(), {**_site().state(), 'risk': True, 'reason': 'SECURITY_BLOCK', 'at': time.time()})
        failure = _failure("SECURITY_BLOCK", request_id=str(response.get("request_id") or ""))
        if data.get('url') == 'about:blank':
            failure.setdefault('metadata', {})['navigation_observation'] = 'blank_after_dispatch'
        return failure
    if data.get("login") or data.get("detail_login_required"):
        return _failure("AUTH_REQUIRED", request_id=str(response.get("request_id") or ""))
    if operation == "search":
        items = data.get("items") or []
        if not items and not data.get('empty'):
            return _failure('page_structure_or_not_ready', request_id=str(response.get('request_id') or ''))
        normalized = []
        ids = set()
        for item in items:
            item = dict(item)
            job_id = item.get('id') or urlsplit(str(item.get('url') or '')).path
            if job_id and job_id in ids:
                continue
            ids.add(job_id)
            salary = str(item.get('salary') or '').strip()
            raw = str(item.get('salary_raw') or salary)
            if item.get('salary_source') == 'job_list' and item.get('salary_status') == 'readable_list':
                raw = salary
            if item.get('salary_conflict'):
                item.update(salary='', salary_raw=raw, salary_status='conflict', salary_claim_allowed=False)
            elif item.get('salary_status') == 'obfuscated_dom' or any('\ue000' <= c <= '\uf8ff' for c in raw + salary):
                item.update(salary='', salary_raw=raw, salary_status='obfuscated_dom', salary_claim_allowed=False)
            else:
                item.update(salary=salary, salary_raw=raw, salary_claim_allowed=bool(salary),
                            salary_status=('readable_list' if item.get('salary_source')=='job_list' else 'readable_dom') if salary else 'missing')
            item['missing_fields'] = [key for key in ('title', 'company', 'salary') if not item.get(key)]
            normalized.append(item)
        return {
            "platform": "BOSS直聘", "status": "ok" if items else ("empty" if data.get("empty") else "failed"),
            "items": normalized, "total": len(normalized),
            "empty_reason": "no_matching_jobs" if not items and data.get("empty") else "",
            "metadata": {"transport": "opencli", "source": "dom_and_list_response" if data.get('matched_jobs') else 'dom',
                         "list_observation": data.get('list_observation','dom_only'),
                         "matched_jobs": data.get('matched_jobs',0), "query": data.get("query", ""), "observed_url": data.get("url", "")},
        }
    content = str(data.get("content") or "")
    if not content:
        return _failure("empty_detail", request_id=str(response.get("request_id") or ""), observed_url=data.get("url", ""))
    from collectors.platform.job_domain import job_detail_quality as _job_detail_quality
    quality = _job_detail_quality(content, extraction_source=str(data.get('content_source') or 'content_script_dom'), title=data.get("title") or "", company=data.get("company") or "")
    if not quality['ok']:
        result = _failure('unconfirmed_job_body', request_id=str(response.get('request_id') or ''))
        result.update(content=content, detail_quality=quality, url=data.get('url', ''))
        return result
    if any('\ue000' <= c <= '\uf8ff' for c in str(data.get('salary') or '')):
        data = {**data, 'salary_raw': data['salary'], 'salary': '', 'salary_status': 'obfuscated_dom'}
    data = _salary_ocr(data)
    import re
    extent = data.get('intro_extent') or 'unknown'
    section = re.search(r'(?:任职资格|任职要求|岗位要求|职位要求|招聘要求|应聘要求)[：:\s]+([^\n]+)', str(data.get('content') or ''))
    observed = bool(section and len(section[1].strip()) >= 4)
    complete = (observed and quality['coverage'] == 'body_observed' and extent == 'visible_section' and data.get('content_source') == 'job_intro_primary'
                and not data.get('detail_login_required'))
    return {
        **data,
        "status": "ok", "platform": "BOSS直聘", "content_type": "recruitment_job_detail",
        "detail_quality": quality, "body_verified": True, "requirements_complete": complete,
        'requirements_scope': 'published_visible_section_only',
        'requirements_status': ('visible_section' if complete else 'collapsed' if extent == 'collapsed' else
                                'extent_unverified' if observed else 'section_not_identified'),
        'salary_claim_allowed': bool(data.get('salary')) and data.get('salary_status') != 'obfuscated_dom',
        'missing_fields': [key for key in ('title', 'company', 'salary') if not data.get(key)],
        "metadata": {"transport": "opencli", "source": "dom", "observed_url": data.get("url", "")},
    }


def _salary_ocr(data):
    """只把同页薪资小区域交给统一OCR；正文成功不掩盖薪资失败。"""
    import base64
    import io
    import re
    from PIL import Image
    data = dict(data)
    image = data.pop('salary_capture_image', None)
    if data.get('salary_status') != 'obfuscated_dom':
        return data
    raw = str(data.get('salary_raw') or data.get('salary') or '')
    data.update(salary='',salary_raw=raw,salary_claim_allowed=False,salary_status='ocr_unavailable')
    evidence = {'method':'rendered_region_ocr','ocr_confidence':'not_reported',
                'source_url':data.get('url',''), 'reason':'salary_capture_unavailable'}
    data['salary_evidence'] = evidence
    if not isinstance(image, dict):
        evidence['reason'] = data.get('salary_capture_error') or evidence['reason']
        return data
    if image.get('source_url') != data.get('url'):
        evidence['reason']='salary_capture_identity_mismatch';return data
    try:
        encoded=image.get('data','')
        if not isinstance(encoded,str) or len(encoded)>2*1024*1024:raise ValueError('salary_capture_too_large')
        content=base64.b64decode(encoded,validate=True)
        with Image.open(io.BytesIO(content)) as im:
            if im.format!='PNG' or not 0<im.width<=2048 or not 0<im.height<=512:raise ValueError('salary_capture_invalid_image')
            im.verify()
        digest=hashlib.sha256(content).hexdigest()
        from runtime.media_cache import media_cache_subdir
        from runtime.optional_media import run_optional
        from runtime.model_roles import CLOUD_OCR_COMPONENT
        folder=Path(media_cache_subdir('boss_salary'));folder.mkdir(parents=True,exist_ok=True)
        target=folder/(digest+'.png')
        from runtime.file_write_lock import file_write_lock
        with file_write_lock(target):
            if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                import uuid
                temporary=target.with_suffix('.'+uuid.uuid4().hex+'.pending')
                try:
                    temporary.write_bytes(content);temporary.replace(target)
                finally:temporary.unlink(missing_ok=True)
        result=run_optional({'input_path':str(target),'approved_input_root':str(folder),
            'input_sha256':digest,'component':CLOUD_OCR_COMPONENT,'timeout_s':180})
        text=str(result.get('text') or '').strip()
        evidence.update(input_sha256=digest,clip=image.get('clip'),component=CLOUD_OCR_COMPONENT,
                        evidence_assets=result.get('evidence_assets',[]),ocr_text=text,
                        quality_warnings=result.get('quality_warnings',[]))
        # 独立小区域且整段符合薪资语法才作为OCR观察值，绝不按乱码猜数字。
        normalized=re.sub(r'\s+','',text).replace('－','-').replace('—','-').replace('：',':')
        pattern=r'(?:\d+(?:\.\d+)?(?:[-~至]\d+(?:\.\d+)?)?(?:[kK]|千|万|元)(?:[·•×*]\d{1,2}薪|/(?:月|年|天|时))?|面议)'
        if re.fullmatch(pattern,normalized) and result.get('status') not in {'failed','partial'}:
            data.update(salary=normalized,salary_status='ocr_observed',salary_source='rendered_region_ocr',salary_claim_allowed=True)
            evidence['reason']='recognized_salary_syntax; not_independently_verified'
        else:
            data['salary_status']='ocr_unverified';evidence['reason']='ocr_not_single_salary_value'
    except Exception as exc:
        from runtime.execution_context import ExecutionStopped
        if isinstance(exc,ExecutionStopped):raise
        evidence['reason']=getattr(exc,'error_code','salary_ocr_'+type(exc).__name__)
        evidence['automatic_retry']=False
    return data


def _search(keyword: str, city: str = "", limit: int = 10, filters=None):
    try:
        url = search_url(keyword, city, filters)
    except ValueError as exc:
        return {**_failure(str(exc)), 'request_executed': False}
    started = time.monotonic()
    response = _site().invoke("search", url=url, keyword=keyword, city=city, limit=limit)
    data=response.get('data') or {}
    if response.get('ok') and not data.get('risk') and not data.get('login') and data.get('url') == 'about:blank':
        return _site().failure('browser_navigation_interrupted', request_executed=True)
    if response.get('ok') and not data.get('risk') and not data.get('login') and data.get('query') != keyword:
        return _site().failure('search_query_not_applied')
    result = _map_response(response, operation="search")
    if result.get("status") in {"ok", "empty"}:
        if filters:
            from urllib.parse import parse_qs,urlsplit
            observed=parse_qs(urlsplit(data.get('url') or '').query)
            retained=all(observed.get(k)==[v] for k,v in filters.items())
            verified = retained and bool(result.get('items')) and data.get('filtered_list_joined') is True
            result.setdefault('metadata',{})['site_filters']=dict(
                requested=filters,parameters_retained=retained,results_verified=verified,
                verification_basis='matching_filtered_list_and_rendered_ids' if verified else 'unconfirmed',
                scope='returned_list_not_individual_job_eligibility')
            if not verified:
                result['status']='partial';result['metadata']['complete']=False
        items = result.get("items") or []
        from collectors.platform.job_domain import _apply_city_filter
        items,city_filter=_apply_city_filter(items,city)
        omitted=max(0,len(items)-max(1,limit))
        result["items"] = items[: max(1, limit)]
        result["total"] = len(result["items"])
        result['metadata'].update(city_filter={**city_filter,'dropped':city_filter['dropped_count']},result_limit={'omitted':omitted})
    if result.get('failure_type') == 'login_required':result['interaction']=request_login()
    result.setdefault("metadata", {})["elapsed_ms"] = round((time.monotonic() - started) * 1000, 1)
    return result


def _detail(url: str):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {"www.zhipin.com", "zhipin.com"} or not parsed.path.startswith("/job_detail/"):
        return {**_failure("invalid_boss_detail_url"), 'request_executed': False}
    started = time.monotonic()
    response = _site().invoke("detail", url=url)
    data=response.get('data') or {}
    if response.get('ok') and not data.get('risk') and not data.get('login'):
        if data.get('url') == 'about:blank':return _site().failure('browser_navigation_interrupted')
        if urlsplit(data.get('url','')).path != parsed.path:return _site().failure('page_identity_changed')
    result = _map_response(response, operation="detail")
    if result.get('failure_type') == 'login_required':result['interaction']=request_login()
    result.setdefault("metadata", {})["elapsed_ms"] = round((time.monotonic() - started) * 1000, 1)
    return result


def cancel(request_id: str):
    return _bridge().cancel(request_id)


def cancel_task(task_id: str):
    return _bridge().cancel_task(task_id)


def health():
    return _bridge().health()


def search(keyword: str, city: str = '', limit: int = 10,filters=None):
    from runtime.recruitment_governance import execute_operation
    return execute_operation('boss', 'search', lambda: _search(keyword, city, limit, **({"filters":filters} if filters else {})), keyword=keyword, city=city)


def _public_job(url):
    """Use only an anonymous primary JobPosting. Never send a browser query token."""
    import re
    import httpx
    from collectors.platform.jobposting import parse_jobposting
    from generic_web.url_policy import guarded_fetch, URLPolicyError
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.netloc not in {'www.zhipin.com', 'zhipin.com'}
            or any(not key.lower().startswith('utm_') for key, _ in parse_qsl(parsed.query, keep_blank_values=True))
            or not re.fullmatch(r'/job_detail/[a-zA-Z0-9_-]+[.]html', parsed.path)):
        return None
    public = parsed._replace(query='', fragment='').geturl()
    try:
        response = guarded_fetch(public, timeout=6, follow_redirects=False, headers={'Accept':'text/html'})
    except (httpx.HTTPError, OSError, URLPolicyError):
        return None
    if response.status_code == 429:
        gate = _site().record_rate_limit(response.headers.get('retry-after'))
        return {**_site().failure('rate_limited', retry_after_s=gate['retry_after_s']),
                'metadata': {'transport': 'http'}}
    if re.search(r'/web/common/security-check|请完成安全验证|访问过于频繁',
                                                response.headers.get('location', '') + response.text):
        return {**_failure('anti_bot_verification'), 'metadata': {'transport': 'http'}}
    if response.status_code in (401, 403):
        code = 'login_required' if response.status_code == 401 else 'access_forbidden'
        return {**_failure(code), 'metadata': {'transport': 'http'}}
    if response.status_code != 200 or str(response.url) != public:
        return None
    job = parse_jobposting(response.text, url=public)
    if not job or not job['title'] or not job['company'] or not job['salary'] or job['identity_basis'] != 'declared_job_url':
        return None
    return {**job, 'status': 'ok', 'platform': 'BOSS直聘', 'url': public,
            'content_type': 'recruitment_job_detail', 'salary_status': 'structured_jobposting',
            'metadata': {'transport': 'http', 'extraction_source': 'jobposting_jsonld'}}


def detail(url: str):
    from runtime.recruitment_governance import execute_operation, execute_browser_operation

    def collect():
        static = _public_job(url)
        if static is not None:
            return static
        return execute_browser_operation('boss', lambda: _detail(url))

    return execute_operation('boss', 'detail', collect, resource='http')
