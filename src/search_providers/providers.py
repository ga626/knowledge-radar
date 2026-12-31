"""Concrete generic web search providers."""

from __future__ import annotations

import math
import os
import threading
import time
from typing import Any, Dict, List

import httpx

from runtime.search_configuration import config_value

from .models import SearchProviderResult, WebSearchRequest, utc_now_iso
from runtime.page_access_state import http_failure_type
from .http_client import request_json


class SearchProviderError(Exception):
    def __init__(self, provider: str, message: str, *, error_type: str = "provider_error", status_code: int | None = None, retry_after: str = "") -> None:
        super().__init__(message)
        self.provider = provider
        self.message = message
        self.error_type = error_type
        self.status_code = status_code
        self.retry_after = retry_after

    def to_dict(self) -> Dict[str, str]:
        return {'provider': self.provider, 'type': self.error_type, 'message': self.message,
                'status_code': self.status_code, 'retry_after': self.retry_after,
                'retryable': self.error_type in {'rate_limited','upstream_error'},
                'next_action': 'Correct configuration/constraints or choose an authorized alternative; unknown sent requests are not automatically replayed.'}


class BaseSearchProvider:
    name = "base"

    def available(self) -> bool:
        return bool(self.api_key) or self.endpoint_explicit

    def status(self) -> Dict[str, Any]:
        return {"configured": self.available(), "available": self.available()}

    def search(self, request: WebSearchRequest) -> List[SearchProviderResult]:
        raise NotImplementedError


def _clean_limit(limit: int) -> int:
    return max(1, min(int(limit or 5), 20))


def _freshness_to_tavily_range(freshness: str) -> str:
    value = (freshness or "").strip().lower()
    mapping = {
        "day": "day",
        "d": "day",
        "week": "week",
        "w": "week",
        "month": "month",
        "m": "month",
        "year": "year",
        "y": "year",
    }
    return mapping.get(value, "")


def _result_rows(provider, data, *, host=False):
    """Only a recognized, explicitly empty list can establish zero results."""
    from urllib.parse import urlsplit
    malformed = SearchProviderError(provider, 'Unrecognized search response.', error_type='upstream_parse_error')
    if not isinstance(data, dict):
        raise malformed
    body = data.get('data') if isinstance(data.get('data'), dict) else data
    if provider == 'brave':
        body = data.get('web')
    elif host or (provider == 'exa' and ('results' in data or 'items' in data)):
        body = data
    for obj in (data, body):
        if isinstance(obj, dict) and (obj.get('error') or obj.get('errors') or obj.get('success') is False
                                     or obj.get('ok') is False or obj.get('status') in ('failed', 'error')):
            raise SearchProviderError(provider, 'Upstream reported an error.', error_type='upstream_error')
    if not isinstance(body, dict):
        raise malformed
    keys = ('items',) if host else ('results',) if provider == 'brave' else ('results', 'items')
    rows = next((body[k] for k in keys if k in body), None)
    if not isinstance(rows, list):
        raise malformed
    valid = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('title'), str) or not row['title'].strip():
            continue
        if not isinstance(row.get('url'), str):
            continue
        try:
            url = urlsplit(row['url'])
            if url.scheme in ('http', 'https') and url.hostname:
                valid.append(row)
        except ValueError:
            continue
    if rows and not valid:
        raise SearchProviderError(provider, 'No usable search rows.', error_type='upstream_no_usable_results')
    return valid


class TavilySearchProvider(BaseSearchProvider):
    name = "tavily"

    def __init__(self, api_key: str | None = None, timeout: float = 15.0) -> None:
        self.api_key = api_key or config_value("TAVILY_API_KEY", "")
        self.timeout = timeout
        self.endpoint = config_value("TAVILY_SEARCH_ENDPOINT", "https://api.tavily.com/search")

    def available(self) -> bool:
        return bool(self.api_key)

    def status(self) -> Dict[str, Any]:
        return {
            "configured": bool(self.api_key),
            "available": bool(self.api_key),
            "endpoint_configured": bool(self.endpoint),
        }

    def search(self, request: WebSearchRequest) -> List[SearchProviderResult]:
        if not self.available():
            raise SearchProviderError(self.name, "TAVILY_API_KEY is not configured", error_type="not_configured")

        limit = _clean_limit(request.limit)
        payload: Dict[str, Any] = {
            "api_key": self.api_key,
            "query": request.query,
            "max_results": limit,
            "search_depth": request.options.get("search_depth") or "basic",
            "include_answer": False,
            "include_raw_content": bool(request.include_raw_content),
        }
        time_range = _freshness_to_tavily_range(request.freshness)
        if time_range:
            payload["time_range"] = time_range
        topic = request.options.get("topic")
        if topic:
            payload["topic"] = topic
        include_domains = request.options.get("include_domains")
        if include_domains:
            payload["include_domains"] = include_domains
        exclude_domains = request.options.get("exclude_domains")
        if exclude_domains:
            payload["exclude_domains"] = exclude_domains

        try:
            from runtime.paid_execution import paid_send, PaidAdmissionError
            import json
            with paid_send("tavily", {k: v for k, v in payload.items() if k != "api_key"},
                           bound=len(json.dumps(payload).encode("utf-8"))):
                data = request_json("POST", self.endpoint, search_request=request, provider_name=self.name, timeout=self.timeout, json=payload)
        except PaidAdmissionError as exc:
            raise SearchProviderError(self.name, exc.error_code, error_type="budget_blocked") from exc
        except Exception as exc:
            raise _request_error(self.name, exc) from exc

        now = utc_now_iso()
        results = []
        for item in _result_rows(self.name, data):
            url, title = item['url'], item['title']
            raw = {k: v for k, v in item.items() if k not in {"raw_content"}}
            if request.include_raw_content and item.get("raw_content"):
                raw["raw_content"] = item.get("raw_content")
            score = item.get("score")
            try:
                score_value = float(score) if score is not None else None
            except (TypeError, ValueError):
                score_value = None
            results.append(
                SearchProviderResult(
                    title=title,
                    url=url,
                    snippet=str(item.get("content") or ""),
                    source_provider=self.name,
                    published_at=str(item.get("published_date") or item.get("publishedDate") or ""),
                    retrieved_at=now,
                    score=score_value,
                    raw=raw,
                )
            )
        return results


class BraveSearchProvider(BaseSearchProvider):
    name = "brave"

    def __init__(self, api_key: str | None = None, timeout: float = 12.0) -> None:
        self.api_key = api_key or config_value("BRAVE_SEARCH_API_KEY", "")
        self.timeout = timeout
        self.endpoint = config_value("BRAVE_SEARCH_ENDPOINT", "https://api.search.brave.com/res/v1/web/search")

    def available(self) -> bool:
        return bool(self.api_key)

    def status(self) -> Dict[str, Any]:
        configured = bool(self.api_key)
        return {
            "configured": configured,
            "available": configured,
            "endpoint_configured": bool(self.endpoint),
            "status": "available" if configured else "not_configured_optional",
            "role": "optional_quality_provider",
            "degraded_ok": not configured,
            "notes": "BRAVE_SEARCH_API_KEY is not configured; Brave is an optional quality provider, so explicit smoke failures without a key are EXPECTED_DEGRADED.",
        }

    def search(self, request: WebSearchRequest) -> List[SearchProviderResult]:
        if not self.available():
            raise SearchProviderError(self.name, "BRAVE_SEARCH_API_KEY is not configured", error_type="not_configured")

        params: Dict[str, Any] = {
            "q": request.query,
            "count": _clean_limit(request.limit),
            "text_decorations": "false",
            "summary": "false",
        }
        if request.language:
            params["search_lang"] = request.language
        freshness = (request.freshness or "").strip().lower()
        freshness_map = {"day": "pd", "week": "pw", "month": "pm", "year": "py"}
        if freshness in freshness_map:
            params["freshness"] = freshness_map[freshness]

        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self.api_key,
        }
        try:
            from runtime.paid_execution import paid_send, PaidAdmissionError
            import json
            with paid_send("brave", params, bound=len(json.dumps(params).encode("utf-8"))):
                data = request_json("GET", self.endpoint, search_request=request, provider_name=self.name, timeout=self.timeout, headers=headers, params=params)
        except PaidAdmissionError as exc:
            raise SearchProviderError(self.name, exc.error_code, error_type="budget_blocked") from exc
        except Exception as exc:
            raise _request_error(self.name, exc) from exc

        now = utc_now_iso()
        results = []
        for item in _result_rows(self.name, data):
            url, title = item['url'], item['title']
            results.append(
                SearchProviderResult(
                    title=title,
                    url=url,
                    snippet=str(item.get("description") or ""),
                    source_provider=self.name,
                    published_at=str(item.get("age") or ""),
                    retrieved_at=now,
                    raw={**item, "date_type":"relative_age"},
                )
            )
        return results


class ExaSearchProvider(BaseSearchProvider):
    name = "exa"

    def __init__(self, api_key: str | None = None, timeout: float = 15.0) -> None:
        self.api_key = api_key or config_value("EXA_API_KEY", "")
        self.timeout = timeout
        self.endpoint = config_value("EXA_SEARCH_ENDPOINT", "https://api.exa.ai/search")

    def available(self) -> bool:
        return bool(self.api_key)

    def status(self) -> Dict[str, Any]:
        configured = bool(self.api_key)
        return {
            "configured": configured,
            "available": configured,
            "endpoint_configured": bool(self.endpoint),
            "status": "available" if configured else "not_configured_optional",
            "role": "optional_quality_provider",
            "degraded_ok": not configured,
            "notes": "EXA_API_KEY is not configured; Exa is an optional quality provider, so explicit smoke failures without a key are EXPECTED_DEGRADED.",
        }

    def search(self, request: WebSearchRequest) -> List[SearchProviderResult]:
        if not self.available():
            raise SearchProviderError(self.name, "EXA_API_KEY is not configured", error_type="not_configured")

        payload: Dict[str, Any] = {
            "query": request.query,
            "numResults": _clean_limit(request.limit),
            "type": request.options.get("type") or "auto",
            "contents": {"text": bool(request.include_raw_content)},
        }
        include_domains = request.options.get("include_domains")
        if include_domains:
            payload["includeDomains"] = include_domains
        exclude_domains = request.options.get("exclude_domains")
        if exclude_domains:
            payload["excludeDomains"] = exclude_domains

        if request.freshness:
            from datetime import datetime, timedelta, timezone
            days = {'day': 1, 'week': 7, 'month': 30, 'year': 365}[request.freshness]
            payload['startPublishedDate'] = (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
        }
        try:
            from runtime.paid_execution import paid_send, PaidAdmissionError
            import json
            with paid_send("exa", payload, bound=len(json.dumps(payload).encode("utf-8"))):
                data = request_json("POST", self.endpoint, search_request=request, provider_name=self.name, timeout=self.timeout, headers=headers, json=payload)
        except PaidAdmissionError as exc:
            raise SearchProviderError(self.name, exc.error_code, error_type="budget_blocked") from exc
        except Exception as exc:
            raise _request_error(self.name, exc) from exc

        now = utc_now_iso()
        results = []
        for item in _result_rows(self.name, data):
            url, title = item['url'], item['title']
            raw = dict(item)
            snippet = str(item.get("text") or item.get("summary") or "")
            if not request.include_raw_content:
                raw.pop("text", None)
            score = item.get("score")
            try:
                score_value = float(score) if score is not None else None
            except (TypeError, ValueError):
                score_value = None
            results.append(
                SearchProviderResult(
                    title=title,
                    url=url,
                    snippet=snippet[:800],
                    source_provider=self.name,
                    published_at=str(item.get("publishedDate") or ""),
                    retrieved_at=now,
                    score=score_value,
                    raw=raw,
                )
            )
        return results


class AnySearchProvider(BaseSearchProvider):
    name = "anysearch"

    def __init__(self, api_key: str | None = None, timeout: float = 15.0) -> None:
        self.api_key = api_key or config_value("ANYSEARCH_API_KEY", "")
        self.timeout = timeout
        self.endpoint = config_value("ANYSEARCH_SEARCH_ENDPOINT", "https://api.anysearch.com/v1/search")
        self.endpoint_explicit = bool(config_value("ANYSEARCH_SEARCH_ENDPOINT"))

    def available(self) -> bool:
        return bool(self.api_key) or self.endpoint_explicit

    def status(self) -> Dict[str, Any]:
        configured = bool(self.api_key) or self.endpoint_explicit
        return {
            "configured": configured,
            "available": configured,
            "endpoint_configured": bool(self.endpoint),
            "anonymous_access": not bool(self.api_key),
            "status": "configured_unverified" if configured else "not_configured_optional",
            "role": "preferred",
            "degraded_ok": True,
            "notes": "AnySearch is the preferred configurable discovery route; explicit provider smoke may be EXPECTED_DEGRADED when the endpoint is absent, refused, or circuit-open.",
        }

    def search(self, request: WebSearchRequest) -> List[SearchProviderResult]:
        if not self.available():
            raise SearchProviderError(
                self.name,
                "ANYSEARCH_API_KEY or ANYSEARCH_SEARCH_ENDPOINT is not configured",
                error_type="not_configured_optional",
            )

        payload: Dict[str, Any] = {
            "query": request.query,
            "max_results": _clean_limit(request.limit),
        }
        if request.language:
            payload["language"] = request.language
        if request.freshness:
            payload["constraint"] = {"freshness": request.freshness}
        for key in ("domains", "tags", "content_types", "zone", "providers"):
            value = request.options.get(key)
            if value:
                payload[key] = value

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            from runtime.paid_execution import paid_send, PaidAdmissionError
            import json
            admission = paid_send("anysearch", payload, bound=len(json.dumps(payload).encode("utf-8")), endpoint=self.endpoint)
            with admission:
                data = request_json("POST", self.endpoint, search_request=request, provider_name=self.name, timeout=self.timeout, headers=headers, json=payload)
        except PaidAdmissionError as exc:
            raise SearchProviderError(self.name, exc.error_code, error_type="budget_blocked") from exc
        except Exception as exc:
            raise _request_error(self.name, exc) from exc

        now = utc_now_iso()
        results = []
        for item in _result_rows(self.name, data):
            url, title = item['url'], item['title']
            raw = dict(item)
            if not request.include_raw_content:
                raw.pop("raw_content", None)
                raw.pop("content", None)
            score = item.get("quality_score", item.get("score"))
            try:
                score_value = float(score) if score is not None else None
            except (TypeError, ValueError):
                score_value = None
            snippet = str(item.get("snippet") or item.get("description") or item.get("content") or "")
            results.append(
                SearchProviderResult(
                    title=title,
                    url=url,
                    snippet=snippet[:800],
                    source_provider=self.name,
                    published_at=str(item.get("published_at") or ""),
                    retrieved_at=now,
                    score=score_value,
                    raw=raw,
                )
            )
        return results


def _request_error(provider, exc):
    from runtime.execution_context import ExecutionStopped
    if isinstance(exc, ExecutionStopped):
        raise exc
    import json
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError, httpx.DecodingError)):
        return SearchProviderError(provider, 'Invalid search response.', error_type='upstream_parse_error')
    if isinstance(exc, TimeoutError):
        return SearchProviderError(provider, 'Search deadline exceeded.', error_type='deadline_exceeded')
    if isinstance(exc, ValueError) and str(exc) in {'required_proxy_unavailable','manual_proxy_invalid','unknown_proxy_mode'}:
        return SearchProviderError(provider, 'Proxy route unavailable.', error_type='proxy_configuration_error')
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        kind = http_failure_type(status) or 'http_error'
        return SearchProviderError(provider, f'HTTP {status}', error_type=kind,
            status_code=status, retry_after=exc.response.headers.get('retry-after', ''))
    if isinstance(exc, PermissionError):
        return SearchProviderError(provider, str(exc), error_type='permission_revoked')
    if isinstance(exc, httpx.TimeoutException):
        return SearchProviderError(provider, 'Request timed out; sent outcome may be unknown', error_type='timeout_unknown_outcome')
    return SearchProviderError(provider, type(exc).__name__, error_type='transport_error')


# One active runtime owns the search workers. Serialize DuckDuckGo sends so
# a waiting query sees a challenge recorded by the first worker before sending.
_DDG_SEND_LOCK = threading.Lock()
_DDG_BREAKER = 'provider:ddgs:duckduckgo:challenge'
_DDG_PAUSE_S = 1800


def _duckduckgo_page(text):
    # Do not match query text/snippets mentioning a challenge or no results.
    if 'challenge-form' not in text and 'no-results' not in text:
        return None
    from lxml import html
    tree = html.fromstring(text)
    if tree.xpath('//form[@id="challenge-form"]') and tree.xpath('//*[contains(@class,"anomaly-modal")]'):
        return 'upstream_challenge'
    if tree.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," no-results ") or '
                  'contains(concat(" ",normalize-space(@class)," ")," no-results__message ")]'):
        return 'empty_results'
    return None


def _ddgs_transport_error(exc):
    from ddgs.exceptions import TimeoutException, RatelimitException
    if isinstance(exc, (TimeoutException, TimeoutError, httpx.TimeoutException)):
        return SearchProviderError('ddgs', 'Request timed out; outcome unknown.', error_type='timeout_unknown_outcome')
    if isinstance(exc, RatelimitException):
        return SearchProviderError('ddgs', 'Upstream rate limit.', error_type='rate_limited')
    # DDGS wraps client errors with URLs. Never copy these into receipts.
    detail = str(exc).lower()
    phase = next((label for label, markers in (
        ('TLS', ('tls', 'ssl', 'certificate', 'handshake')),
        ('DNS', ('dns', 'name resolution', 'getaddrinfo')),
        ('proxy', ('proxy', 'tunnel')),
    ) if any(marker in detail for marker in markers)), 'network')
    return SearchProviderError('ddgs', f'{phase} failure before HTTP response.', error_type='transport_error')


class DdgsSearchProvider(BaseSearchProvider):
    name = 'ddgs'

    def __init__(self, timeout=12.0):
        self.timeout = timeout

    def available(self):
        from importlib.util import find_spec
        return find_spec('ddgs') is not None

    def status(self):
        return {'configured': True, 'available': self.available(), 'degraded_ok': True,
                'status': 'library_ready' if self.available() else 'component_missing',
                'notes': 'Search-only library; no daemon, no content extraction, no auto backend fallback.'}

    def search(self, request):
        from runtime.search_configuration import check_search_send
        check_search_send()
        if not self.available():
            raise SearchProviderError(self.name, 'DDGS component is missing', error_type='component_missing')
        from ddgs.engines import ENGINES
        backend = str(request.options.get('ddgs_backend') or config_value('DDGS_BACKENDS', 'duckduckgo'))
        from runtime.search_configuration import DDGS_BACKENDS
        allowed = set(ENGINES.get('text', {})) & DDGS_BACKENDS
        if backend not in allowed or backend in {'auto','all'}:
            raise SearchProviderError(self.name, 'Choose one supported backend: '+', '.join(sorted(allowed)), error_type='invalid_backend')
        if backend != 'duckduckgo':
            return self._search_engine(request, backend, ENGINES['text'][backend])
        from runtime.degradation import get_degradation_policy
        if not _DDG_SEND_LOCK.acquire(timeout=self.timeout):
            raise SearchProviderError(self.name, 'DuckDuckGo busy; request not sent.', error_type='provider_busy')
        try:
            policy = get_degradation_policy()
            state = policy.is_open(_DDG_BREAKER)
            if state['open']:
                raise self.cooldown_error(self._remaining(state))
            try:
                rows = self._search_engine(request, backend, ENGINES['text'][backend])
            except SearchProviderError as exc:
                if exc.error_type == 'upstream_challenge':
                    policy.mark_failure(_DDG_BREAKER, 'search_provider', exc.error_type,
                                        failure_threshold=1, cooldown_seconds=_DDG_PAUSE_S, retryable=False)
                    exc.retry_after = str(_DDG_PAUSE_S)
                raise
            if state.get('probe_allowed'):
                policy.mark_success(_DDG_BREAKER, 'search_provider')
            return rows
        finally:
            _DDG_SEND_LOCK.release()

    @classmethod
    def cooldown_error(cls, remaining):
        return SearchProviderError(cls.name, 'DuckDuckGo paused after human verification; request not sent.',
                                   error_type='challenge_cooldown', retry_after=remaining)

    @staticmethod
    def _remaining(state):
        return str(max(1, math.ceil(state['half_open_until'] - time.time())))

    @classmethod
    def cooldown_status(cls):
        from runtime.degradation import get_degradation_policy
        if config_value('DDGS_BACKENDS', 'duckduckgo') != 'duckduckgo':
            return {}
        # Rendering the console should not initialize a database on a fresh install.
        from pathlib import Path
        policy = get_degradation_policy()
        if not Path(policy.db_path).is_file():
            return {}
        state = policy.is_open(_DDG_BREAKER)
        if not state['open']:
            return {}
        return {'usable_for_routing': False, 'status': 'challenge_cooldown',
                'health': 'upstream_challenge', 'retry_after': cls._remaining(state)}

    def _search_engine(self, request, backend, engine_type):
        from runtime.search_configuration import check_search_send
        region = str(request.options.get('region') or config_value('DDGS_REGION') or
                     {'zh':'cn-zh', 'zh-CN':'cn-zh', 'en':'us-en'}.get(request.language, 'wt-wt'))
        from runtime.proxy_config import httpx_options
        from dataclasses import asdict
        from runtime.execution_context import ExecutionStopped
        try:
            route = httpx_options(engine_type.search_url, adapter='ddgs')
            if route.get('proxy'):
                from runtime.tool_trace import privacy_fingerprint
                request.options.setdefault('_proxy_routes', {})['ddgs'] = privacy_fingerprint(route['proxy'])
        except ValueError as exc:
            raise SearchProviderError(self.name, 'Proxy route unavailable; request not sent.',
                                      error_type='proxy_configuration_error') from exc

        class SingleEngine(engine_type):
            empty_confirmed = False

            def request(self, *args, **kwargs):
                check_search_send()
                request.options.setdefault('_sent_providers', []).append('ddgs')
                try:
                    response = self.http_client.request(*args, **kwargs)
                except ExecutionStopped:
                    raise
                except Exception as exc:
                    raise _ddgs_transport_error(exc) from exc
                status = response.status_code
                if backend == 'duckduckgo' and status in (200, 202, 403):
                    page = _duckduckgo_page(response.text)
                    if page == 'upstream_challenge':
                        raise SearchProviderError('ddgs', 'DuckDuckGo requires human verification; searches paused.',
                                                  error_type=page, status_code=status)
                    self.empty_confirmed = page == 'empty_results'
                if status != 200:
                    kind = http_failure_type(status) or 'upstream_http_error'
                    raise SearchProviderError('ddgs', f'{backend} returned HTTP {status}; no automatic retry.',
                                              error_type=kind, status_code=status)
                return response.text

        try:
            engine = SingleEngine(proxy=route['proxy'], timeout=self.timeout)
            check_search_send()
            results = engine.search(request.query, region=region,
                timelimit={'day':'d','week':'w','month':'m','year':'y'}.get(request.freshness))
            rows = [x if isinstance(x, dict) else asdict(x) for x in results or []]
        except (ExecutionStopped, SearchProviderError):
            raise
        except PermissionError as exc:
            raise _request_error(self.name, exc) from exc
        except TimeoutError as exc:
            raise SearchProviderError(self.name, 'Search deadline exceeded.', error_type='deadline_exceeded') from exc
        except Exception as exc:
            raise SearchProviderError(self.name, type(exc).__name__, error_type='upstream_parse_error') from exc
        check_search_send()
        items = [SearchProviderResult(title=str(x['title']), url=str(x.get('href') or x.get('url')),
            snippet=str(x.get('body') or '')[:800], source_provider=self.name, retrieved_at=utc_now_iso(),
            raw={'upstream_engine':getattr(engine_type, 'provider', 'unknown'),
                 'discovery_backend':backend,'region':region,'discovery_only':True}) for x in rows
            if x.get('title') and (x.get('href') or x.get('url'))]
        if not items and not engine.empty_confirmed:
            raise SearchProviderError(self.name, 'No recognizable results or explicit empty page.',
                                      error_type='upstream_no_usable_results')
        return items[:_clean_limit(request.limit)]
