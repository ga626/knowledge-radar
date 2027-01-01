"""Dynamic web page extraction using Playwright as a high-cost fallback."""

from __future__ import annotations

import asyncio
import time

import httpx
from typing import Callable, Dict, NamedTuple
from urllib.parse import urlparse

from .collector import collect_rendered_html
from .models import GenericWebRequest, GenericWebResponse, utc_now_iso
from runtime.tool_trace import record_trace_child
from .url_policy import public_addresses, guarded_fetch, URLPolicyError


def collect_dynamic_url(request: GenericWebRequest, *, wait_ms: int = 3000) -> GenericWebResponse:
    try:
        public_addresses(request.url)
    except URLPolicyError as exc:
        return GenericWebResponse(url=request.url, collector="dynamic_playwright", fetched_at=utc_now_iso(),
                                  error={"type": "restricted_url", "message": str(exc), "collector": "dynamic_playwright"})
    from .browser_runtime import run
    from runtime.execution_context import ExecutionStopped
    try:
        return run(_collect_dynamic_url_async(request,wait_ms=wait_ms,started=time.time()), timeout=request.timeout)
    except ExecutionStopped:
        raise
    except (URLPolicyError, httpx.RequestError, TimeoutError) as exc:
        if isinstance(exc, URLPolicyError):
            kind, action = 'restricted_url', 'Inspect the public URL and redirect policy.'
        elif isinstance(exc, (httpx.TimeoutException, TimeoutError)):
            kind, action = 'network_timeout', 'Check the acquisition deadline and network route.'
        else:
            kind, action = 'network_error', 'Check the configured network route and TLS connectivity.'
        return GenericWebResponse(url=request.url, final_url=request.url, collector='dynamic_playwright',
            fetched_at=utc_now_iso(), error={'type':kind, 'message':type(exc).__name__,
                'phase':'acquisition_deadline' if isinstance(exc, TimeoutError) else 'navigation',
                'collector':'dynamic_playwright', 'next_action':action})
    except Exception as exc:
        return GenericWebResponse(url=request.url,final_url=request.url,collector='dynamic_playwright',fetched_at=utc_now_iso(),
            error={'type':'dynamic_failed','message':type(exc).__name__,'collector':'dynamic_playwright',
                   'next_action':'Inspect acquisition failure; no shared or user browser was closed.'})


_PENDING_TABLE = "table:has(thead th):not(:has(tbody td))"


async def _observe_table_readiness(page, deadline, wait_ms):
    """Only wait on explicit table shells. Page-owned data still uses the URL policy."""
    count = await page.locator(_PENDING_TABLE).count()
    if not count:
        return 'no_empty_table_observed'
    seconds = min(max(wait_ms, 0) / 1000, max(0, deadline - time.monotonic()) - .1)
    if seconds > 0:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
        try:
            await page.wait_for_function(
                "selector => !document.querySelector(selector) && !!document.querySelector('table tbody td')",
                arg=_PENDING_TABLE, timeout=max(1, int(seconds * 1000)))
            return 'rows_observed'
        except PlaywrightTimeoutError:
            pass
    return 'empty_table_data_unconfirmed'


class _PublicDocument(NamedTuple):
    html: str
    headers: dict
    allowed_hosts: frozenset[str]
    capture: Callable


def render_public_document(url, html, *, headers, allowed_hosts, capture, timeout=18):
    """Render one already fetched public document, never a second navigation or login."""
    from .browser_runtime import run
    from runtime.execution_context import ExecutionStopped
    request = GenericWebRequest(url=url, timeout=timeout, use_jina=False)
    if urlparse(url).scheme != 'https' or urlparse(url).hostname not in allowed_hosts:
        raise ValueError('render_origin_rejected')
    try:
        return run(_collect_dynamic_url_async(request, wait_ms=0, started=time.time(),
            document=_PublicDocument(html,headers,frozenset(allowed_hosts),capture)), timeout=timeout)
    except (ValueError, ExecutionStopped):
        raise
    except TimeoutError as exc:
        raise ValueError('render_deadline') from exc
    except Exception as exc:
        raise ValueError('render_unavailable') from exc


async def _collect_dynamic_url_async(request: GenericWebRequest, *, wait_ms: int, started: float, document=None):

    timeout_ms = max(1000, int(float(request.timeout or 20.0) * 1000))
    deadline = time.monotonic() + timeout_ms / 1000
    phases = {}
    resource_failures = []
    resource_bytes, resource_count = 0, 0
    fetch_slots = asyncio.Semaphore(6)
    from .browser_runtime import context as owned_context
    async with owned_context() as (context, browser_reused):
        navigation_redirects = {}
        navigation_error = None
        document_served = navigation_blocked = False
        async def guarded_route(route):
            nonlocal document_served, navigation_blocked
            nonlocal resource_bytes, resource_count, navigation_error
            req = route.request
            if document is not None:
                target_url = urlparse(req.url)
                if req.is_navigation_request():
                    if req.frame == page.main_frame:
                        if not document_served and req.method == 'GET' and req.url == request.url:
                            document_served = True
                            await route.fulfill(status=200, body=document.html, headers={**document.headers, 'content-type':'text/html; charset=utf-8'})
                            return
                        navigation_blocked = True
                    await route.abort('blockedbyclient')
                    return
                if (req.method != 'GET' or target_url.scheme != 'https' or req.url == request.url
                        or target_url.hostname not in document.allowed_hosts or target_url.port not in (None,443)
                        or req.resource_type not in {'script','stylesheet','fetch','xhr'}):
                    await route.abort('blockedbyclient')
                    return
            # Text extraction does not need large galleries, video or fonts.
            # Loading them kept the anonymous OCR landing page busy until
            # the outer subprocess deadline, even after its text rendered.
            if req.resource_type in {"image", "media", "font"}:
                await route.abort("blockedbyclient")
                return
            declaration, form = None, None
            if req.method == 'POST':
                from urllib.parse import parse_qsl
                declaration = next((d for d in request.readonly_posts if d.endpoint == req.url), None)
                if declaration is None or not req.headers.get('content-type','').lower().startswith('application/x-www-form-urlencoded'):
                    await route.abort('blockedbyclient')
                    return
                raw_body = req.post_data or ''
                if len(raw_body.encode('utf-8')) > declaration.max_body_bytes:
                    await route.abort('blockedbyclient')
                    return
                try:
                    pairs = parse_qsl(raw_body, keep_blank_values=True, max_num_fields=50)
                except ValueError:
                    await route.abort('blockedbyclient')
                    return
                form = dict(pairs)
                if len(form) != len(pairs):
                    await route.abort('blockedbyclient')
                    return
            elif req.method != "GET":
                await route.abort("blockedbyclient")
                return
            resource_count += 1
            if resource_count > 80 or resource_bytes >= 32 * 1024 * 1024:
                resource_failures.append({'type': 'resource_budget_exceeded'})
                await route.abort('blockedbyclient')
                return
            try:
                navigation = req.is_navigation_request() and req.frame == page.main_frame
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    await route.abort("timedout")
                    return
                for attempt in range(1 if declaration or document is not None else 2):
                    try:
                        async with fetch_slots:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise httpx.TimeoutException('dynamic resource deadline exceeded')
                            post_options = {'readonly_post':declaration, 'form':form} if declaration else {}
                            fetched = await asyncio.to_thread(guarded_fetch, req.url, timeout=min(12.0, remaining), follow_redirects=not navigation and document is None,
                                max_bytes=min(4 * 1024 * 1024, max(1,32 * 1024 * 1024-resource_bytes)), **post_options)
                            resource_bytes += len(fetched.content)
                            if resource_bytes > 32 * 1024 * 1024:
                                raise URLPolicyError('dynamic resource budget exceeded')
                        break
                    except httpx.TransportError:
                        remaining = deadline - time.monotonic()
                        if document is not None or declaration or attempt or remaining <= 1:
                            raise
                        await asyncio.sleep(0.2)
                if document is not None and 300 <= fetched.status_code < 400:
                    await route.abort('blockedbyclient')
                    return
                if navigation and fetched.status_code in {301, 302, 303, 307, 308}:
                    # Playwright不会再次拦截HTTP重定向的下一跳。以空白成功页截住，
                    # 再由显式goto逐跳导航，避免浏览器自行访问未验证目标。
                    navigation_redirects[req.url] = fetched.headers["location"]
                    await route.fulfill(status=200, headers={"content-type": "text/html"}, body="")
                    return
                await route.fulfill(status=fetched.status_code, headers=dict(fetched.headers), body=fetched.content)
            except (URLPolicyError, httpx.RequestError) as exc:
                if navigation:
                    # Playwright reports route.abort as a generic failure. Preserve the
                    # main frame cause without promoting optional resource failures.
                    navigation_error = exc
                from .url_policy import redact_url
                if len(resource_failures) < 15:
                    resource_failures.append({"url": redact_url(req.url), "type": type(exc).__name__})
                await route.abort("blockedbyclient")
        await context.route("**/*", guarded_route)
        if hasattr(context, "route_web_socket"):
            async def close_socket(ws):
                await ws.close()
            await context.route_web_socket("**/*", close_socket)
        await context.add_init_script("window.WebSocket = class { constructor() { throw new Error('URL_POLICY_BLOCKED'); } }; window.RTCPeerConnection = undefined; window.WebTransport = undefined;")
        page = await context.new_page()
        navigation_start = time.monotonic()
        phases['browser_ready_s'] = round(time.time()-started, 3)
        target = request.url
        if document is not None:
            # Do not wait on unrelated application bundles before watching for a wall.
            await page.goto(target, wait_until='commit', timeout=max(1, int((deadline-time.monotonic())*1000)))
            if not document_served:
                raise ValueError('render_origin_rejected')
            from runtime.execution_context import ExecutionStopped
            try:
                result = await document.capture(page, deadline-1, lambda: navigation_blocked)
            except ExecutionStopped:
                raise
            except Exception as exc:
                if navigation_blocked:
                    raise ValueError('render_navigation_blocked') from exc
                raise
            if navigation_blocked or page.url != target:
                raise ValueError('render_navigation_blocked')
            return result
        for _ in range(6):
            navigation_error = None
            try:
                response = await page.goto(target, wait_until="domcontentloaded", timeout=max(1, int((deadline-time.monotonic())*1000)))
            except Exception:
                if navigation_error is not None:
                    raise navigation_error from None
                raise
            redirected = navigation_redirects.pop(target, None)
            if not redirected:
                break
            target = redirected
        else:
            raise URLPolicyError("dynamic navigation redirect limit exceeded")
        dom_ready = time.monotonic()
        phases['navigation_s'] = round(dom_ready-navigation_start, 3)
        networkidle_status = "text_ready"
        try:
            await page.wait_for_function("(document.querySelector('article,main,[role=main]') || document.body)?.innerText.trim().length >= 1", timeout=max(1, int((deadline-time.monotonic())*1000)))
        except Exception as exc:
            networkidle_status = f"text_not_ready:{type(exc).__name__}"
        phases['body_ready_s'] = round(time.monotonic()-dom_ready, 3)
        table_readiness = await _observe_table_readiness(page, deadline, wait_ms)
        if table_readiness == 'no_empty_table_observed' and wait_ms > 0:
            await page.wait_for_timeout(min(wait_ms, 1000, max(0, (deadline-time.monotonic())*1000)))
        html = await page.content()
        final_url = page.url
        status_code = response.status if response else 200
    parsing_start = time.monotonic()
    phases['settle_s'] = round(parsing_start-dom_ready-phases['body_ready_s'], 3)
    cleaned = collect_rendered_html(
        request,
        html=html,
        final_url=final_url,
        status_code=status_code,
        content_type="text/html",
        render_metadata={
            "navigation_wait_until": "domcontentloaded",
            "networkidle": networkidle_status,
            "additional_wait_ms": min(wait_ms, 1000),
            "html_chars": len(html),
            "readiness": networkidle_status,
            "table_readiness": table_readiness,
            "resource_failures": resource_failures,
            "resource_bytes":resource_bytes, "resource_count":resource_count,
            "browser_reused":browser_reused, "ownership":"owned", "identity":"anonymous_per_request",
        },
    )
    record_trace_child(
        "collector_phase",
        metadata={
            "status": "ok" if not cleaned.error else "failed",
            "collector": "dynamic_playwright",
            "phase": "rendered_dom_cleanup",
            "outcome": str((cleaned.error or {}).get("type") or "usable_result"),
            "content_chars": int((cleaned.metadata or {}).get("content_chars") or 0),
            "content_selector": str((cleaned.metadata or {}).get("content_selector") or ""),
            "networkidle": networkidle_status,
        },
    )
    metadata: Dict = dict(cleaned.metadata)
    phases['parse_s'] = round(time.monotonic()-parsing_start, 3)
    metadata['phase_seconds'] = phases
    metadata["render_elapsed_s"] = round(time.time() - started, 3)
    if table_readiness == 'empty_table_data_unconfirmed':
        # Preserve independent text; never present an observed empty shell as verified table data.
        metadata.update(table_readiness=table_readiness, actual_scope='page_text_table_data_unverified')
    return GenericWebResponse(
        url=cleaned.url,
        final_url=cleaned.final_url,
        title=cleaned.title,
        content=cleaned.content,
        content_format=cleaned.content_format,
        collector=cleaned.collector,
        fetched_at=cleaned.fetched_at,
        elapsed_s=round(time.time() - started, 3),
        metadata=metadata,
        error=cleaned.error,
    )


def _valid_http_url(url: str) -> bool:
    try:
        public_addresses(url, resolve=False)
        return True
    except URLPolicyError:
        return False
