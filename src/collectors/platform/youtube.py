"""YouTube Data API v3 collection helpers."""

from __future__ import annotations

import concurrent.futures
import logging
import os
import re
import time
from typing import Dict, List, Optional

import httpx

from kr_core.affordance import attach_result_affordance
from runtime.proxy_config import get_httpx_proxy

log = logging.getLogger("mcp-server")

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"


def youtube_api_key() -> str:
    from runtime.search_configuration import config_path, read_env
    path = config_path()
    if path.is_file() and os.environ.get('KR_RUNTIME_ENV_PATH'):
        return read_env(path).get('YOUTUBE_API_KEY', '')
    return os.environ.get('YOUTUBE_API_KEY') or ''


def youtube_configured() -> bool:
    return bool(youtube_api_key())


def extract_youtube_video_id(url: str) -> Optional[str]:
    text = str(url or "").strip()
    patterns = [
        r"(?:youtube\.com/watch\?[^#\s]*v=)([A-Za-z0-9_-]{6,})",
        r"(?:youtu\.be/)([A-Za-z0-9_-]{6,})",
        r"(?:youtube\.com/shorts/)([A-Za-z0-9_-]{6,})",
        r"(?:youtube\.com/embed/)([A-Za-z0-9_-]{6,})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        return text
    return None


def canonical_youtube_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def public_search(keyword, limit):
    """Read only video cards on the public search page. Never reuse account state."""
    import json
    from runtime.proxy_config import httpx_options
    from runtime.execution_context import check_execution
    endpoint = 'https://www.youtube.com/results'
    check_execution()
    try:
        with httpx.stream('GET', endpoint, params={'search_query': keyword},
                          timeout=_youtube_operation_timeout_s(), follow_redirects=False,
                          **httpx_options(endpoint, adapter='youtube')) as response:
            if response.status_code != 200:
                return _youtube_error('Public search unavailable', error_type='public_http_'+str(response.status_code))
            raw = bytearray()
            for chunk in response.iter_bytes(65536):
                check_execution()
                raw.extend(chunk)
                if len(raw) > 6 * 1024 * 1024:
                    raise ValueError('oversized')
        text = raw.decode('utf-8')
        match = re.search(r'(?:var\s+)?ytInitialData\s*=\s*(?=\{)', text)
        if not match:
            raise ValueError('unrecognized')
        data, _ = json.JSONDecoder().raw_decode(text, match.end())
        return public_video_cards(data, limit)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        return _youtube_error('Public search unavailable', error_type='public_transport_error' if isinstance(exc,httpx.HTTPError) else 'public_structure_unrecognized')


def public_video_cards(data, limit):
    sections = data['contents']['twoColumnSearchResultsRenderer']['primaryContents']['sectionListRenderer']['contents']
    def label(value):
        return value.get('simpleText') or ''.join(r.get('text','') for r in value.get('runs', []))
    seen, rows = set(), []
    for section in sections:
        for entry in section.get('itemSectionRenderer', {}).get('contents', []):
            card = entry.get('videoRenderer') or {}
            vid = card.get('videoId','')
            title = label(card.get('title', {}))
            if not title or not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) or vid in seen:
                continue
            seen.add(vid)
            rows.append(attach_result_affordance('YouTube', {'platform':'YouTube','title':title,
                'url':canonical_youtube_url(vid), 'content_type':'video', 'author':label(card.get('ownerText',{})),
                'metadata':{'video_id':vid,'source':'youtube_public_search'}}))
    if not rows:
        return _youtube_error('No readable public video cards',error_type='public_video_cards_unconfirmed')
    return {'platform':'YouTube','items':rows[:limit], 'total':len(rows[:limit]), 'status':'ok',
            'metadata':{'source':'youtube_public_search','api_key_required':False,'coverage':'visible_video_cards_only'}}


def search_youtube(keyword: str, limit: int = 10, page_token: str = '') -> Dict:
    if not isinstance(page_token, str) or len(page_token) > 4096:
        raise ValueError('invalid_youtube_page_token')
    api_key = youtube_api_key()
    if not api_key and not page_token:
        return public_search(keyword, max(1,min(limit,50)))
    if not api_key:
        return _youtube_error("YOUTUBE_API_KEY is not configured", error_type="not_configured")
    # Data API search.list permits up to 50 results per request.  Keep the
    # caller's breadth request bounded by the provider contract, not an older
    # local 25-item cap; pagination remains explicit through page_token.
    limit = max(1, min(int(limit or 10), 50))
    try:
        data = _run_with_timeout(
            lambda: _youtube_get(
                "search",
                {
                    "part": "snippet",
                    "q": keyword,
                    "type": "video",
                    "maxResults": limit,
                    **({'pageToken': page_token} if page_token else {}),
                    "key": api_key,
                },
            ),
            timeout_s=_youtube_operation_timeout_s(),
        )
        items: List[Dict] = []
        for item in data.get("items") or []:
            video_id = ((item.get("id") or {}).get("videoId") or "").strip()
            snippet = item.get("snippet") or {}
            if not video_id:
                continue
            items.append(
                attach_result_affordance(
                    "YouTube",
                    {
                    "title": snippet.get("title", ""),
                    "url": canonical_youtube_url(video_id),
                    "author": snippet.get("channelTitle", ""),
                    "desc": snippet.get("description", ""),
                    "platform": "YouTube",
                    "content_type": "video",
                    "published_at": snippet.get("publishedAt", ""),
                    "metadata": {
                        "video_id": video_id,
                        "channel_id": snippet.get("channelId", ""),
                        "published_at": snippet.get("publishedAt", ""),
                        "thumbnail": _best_thumbnail(snippet.get("thumbnails") or {}),
                        "source": "youtube_search_list",
                    },
                    },
                )
            )
        return {
            "items": items,
            "total": len(items),
            "platform": "YouTube",
            "metadata": {
                "continuation": {
                    "status": ('cursor_not_advanced' if data.get('nextPageToken') == page_token and page_token
                               else 'more_available' if data.get('nextPageToken') else 'source_exhausted'),
                    "next_page_token": data.get('nextPageToken', ''),
                    "requested_page_token": page_token, "effective_limit": limit,
                    "scope": "same_query_and_filters_only",
                },
                "collection": {
                    "platform": "YouTube",
                    "strategy_tree": ["http_api", "youtube_data_api_v3", "search.list"],
                    "selected_strategy": "http_api",
                }
            },
        }
    except Exception as exc:
        error_type = _youtube_error_type(exc)
        return _youtube_error('YouTube rejected the page token; select a fresh continuation' if error_type == 'invalid_page_token' else str(exc), error_type=error_type)


def _transcript_attempt(result: Dict, path: str) -> Dict:
    # 正文只保留一份；尝试账保留原失败和所有已确认阶段，不含签名URL。
    return {**{key: value for key, value in result.items()
               if key not in {'text', 'timestamped_segments', 'locators', 'segments', 'attempts'}},
            'path': path, 'text_chars': len(result.get('text') or '')}


def _resolve_youtube_transcript(video_id: str, *, include: bool, language: str | None, browser_fallback: bool) -> Dict:
    if not include:
        return {'status': 'skipped', 'text': '', 'reason': 'explicitly_disabled', 'attempts': []}
    from runtime.asr_policy import AsrPolicy
    from runtime.execution_context import check_execution, ExecutionStopped
    check_execution()
    requested = AsrPolicy.for_request(language).language
    primary = fetch_youtube_transcript(video_id, preferred_languages=[requested] if requested else None)
    if primary.get('failure_type') == 'rate_limited_or_ip_blocked':
        primary.setdefault('failure_class', 'http_429_or_provider_block')
        primary.setdefault('retryable', False)
        primary.setdefault('next_action', 'use_independent_transcript_path_or_continue_other_features')
    attempts = [_transcript_attempt(primary, 'subtitle_api')]
    notices = list(primary.get('notices') or [])
    if primary.get('observed_http_status') == 429 or any(row.get('http_status') == 429 for row in primary.get('requests', [])):
        primary = {**primary, 'observed_http_status': 429}
        attempts[0]['observed_http_status'] = 429
        notices.append({'code': 'youtube_http_429', 'http_status': 429, 'user_action': 'wait_or_use_authorized_transcript',
                        'message': 'YouTube 字幕主路返回 HTTP 429；请等待限流解除；可使用作者提供的文字稿或获授权的本地音视频。'})
        log.warning('YouTube subtitle HTTP 429; user_action=wait_or_use_authorized_transcript; browser_fallback=%s', browser_fallback)
    elif primary.get('failure_type') == 'rate_limited_or_ip_blocked':
        notices.append({'code': 'youtube_access_restricted', 'user_action': 'wait_or_use_authorized_transcript',
                        'message': 'YouTube 字幕库报告访问受限，没有确认 HTTP 429 或代理故障；如需视频说法，请核对可见文字稿或获授权的音视频。'})
    selected = primary
    eligible = (browser_fallback and primary.get('status') in {'failed', 'timeout', 'unavailable'}
                and primary.get('failure_type') not in {'transcript_unavailable', 'verification_required',
                    'private_or_authorization_required', 'region_restricted', 'cancelled'}
                and primary.get('result_known') is not False)
    if eligible:
        check_execution()
        from runtime.youtube_browser import fetch_browser_transcript
        try:
            browser = fetch_browser_transcript(video_id, language=language)
        except ExecutionStopped:
            raise
        except Exception as exc:
            browser = {'status': 'failed', 'text': '', 'failure_type': 'browser_transcript_failed',
                       'error_code': type(exc).__name__, 'failure_phase': 'browser_request',
                       'automatic_retry': False}
        attempts.append(_transcript_attempt(browser, 'daily_chrome'))
        if browser.get('status') == 'ok' and browser.get('text'):
            selected = {**browser, 'fallback_from': primary.get('failure_type') or primary.get('status')}
        else:
            selected = {**primary, 'automatic_retry': False, 'retryable': False,
                        'next_action': 'inspect_browser_attempt_or_use_authorized_local_asr'}
            if browser.get('failure_type') == 'verification_required':
                selected.update(failure_type='verification_required', failure_phase='browser_verification',
                                next_action='complete_browser_verification_or_supply_authorized_local_audio')
                notices.append({'code':'youtube_browser_verification', 'user_action':'manual_verification',
                                'message':'浏览器要求验证。保留简介和评论；验证后可显式续读，或提供有权处理的本地音频。'})
    return {**selected, 'attempts': attempts, 'notices': notices, 'browser_fallback_attempted': bool(eligible)}


def get_youtube_detail(video_id_or_url: str, *, include_transcript: bool = True,
                       language: str | None = None, browser_fallback: bool = True) -> Dict:
    video_id = extract_youtube_video_id(video_id_or_url)
    if not video_id:
        return {"platform": "YouTube", "url": video_id_or_url, "error": "无法从 URL 提取 YouTube video_id"}
    api_key = youtube_api_key()
    detail = {'platform': 'YouTube', 'url': canonical_youtube_url(video_id), 'video_id': video_id,
              'content_type': 'video', 'title': '', 'desc': '',
              'feature_status': {'metadata': 'not_configured' if not api_key else 'blocked',
                                 'comments': 'available_via_data_api' if api_key else 'not_configured',
                                 'transcript': 'pending', 'media': 'available_via_authorized_local_download'}}
    metadata_error = {'type': 'not_configured', 'message': 'YOUTUBE_API_KEY is not configured'} if not api_key else None
    if api_key:
        from runtime.execution_context import ExecutionStopped
        try:
            data = _run_with_timeout(lambda: _youtube_get("videos", {
                "part": "snippet,contentDetails,statistics", "id": video_id, "key": api_key}),
                timeout_s=_youtube_operation_timeout_s())
            items = data.get("items") or []
            if not items:
                metadata_error = {'type': 'video_metadata_unavailable', 'message': 'YouTube metadata returned no video'}
            else:
                item = items[0]
                snippet, stats = item.get("snippet") or {}, item.get("statistics") or {}
                detail.update(title=snippet.get("title", ""), desc=snippet.get("description", ""),
                    author=snippet.get("channelTitle", ""), channel_id=snippet.get("channelId", ""),
                    published_at=snippet.get("publishedAt", ""), stats=stats,
                    duration_original=(item.get("contentDetails") or {}).get("duration", ""),
                    video_play_count=_optional_count(stats.get("viewCount")), liked_count=_optional_count(stats.get("likeCount")),
                    video_comment=_optional_count(stats.get("commentCount")), cover=_best_thumbnail(snippet.get("thumbnails") or {}),
                    metadata={"video_id": video_id, "source": "youtube_videos_list", "strategy": "http_api"})
                from kr_core.content_contracts import duration_seconds
                detail["duration"] = duration_seconds(detail["duration_original"])
                detail["duration_unit"] = "seconds"
                detail['feature_status']['metadata'] = 'available'
        except ExecutionStopped:
            raise
        except Exception as exc:
            metadata_error = {'type': _youtube_error_type(exc), 'error_code': type(exc).__name__,
                              'message': 'YouTube metadata request failed'}
    transcript = _resolve_youtube_transcript(video_id, include=include_transcript,
                                             language=language, browser_fallback=browser_fallback)
    detail.update(transcript=transcript.get('text', ''), transcript_metadata=transcript,
                  transcript_notices=transcript.get('notices', []),
                  captions=list_youtube_captions(video_id) if include_transcript else
                           {'status': 'skipped', 'reason': 'explicitly_disabled'})
    detail['feature_status']['transcript'] = ('available' if transcript.get('status') == 'ok' else
                                              'skipped' if transcript.get('status') == 'skipped' else 'blocked')
    if metadata_error:
        detail['metadata_error'] = {**metadata_error, 'metadata_independent_transcript': True}
        if not detail['transcript']:
            detail['error'] = detail['metadata_error']
    return detail


def list_youtube_captions(video_id: str) -> Dict:
    # captions.list需要OAuth且面向有权管理的视频；API Key不能代替授权。
    return {'status': 'authorization_required', 'reason': 'captions.list_requires_owner_oauth',
            'source': 'captions.list', 'tracks': []}


def fetch_youtube_transcript(video_id: str, preferred_languages: Optional[List[str]] = None) -> Dict:
    automatic = not preferred_languages
    languages = preferred_languages or ["zh-Hans", "zh", "en"]
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "youtube_transcript_api",
            "error_code": "transcript_fallback_unavailable",
            "error": f"youtube-transcript-api not installed: {exc}",
            "text": "",
        }
    # The library's default requests.Session has no HTTP timeout. A timed
    # thread.join merely abandoned that request, losing its failure stage.
    # Bound each real request and keep it inside the durable task process.
    from requests import Session, Timeout
    from urllib.parse import urlsplit

    started = time.monotonic()
    timeout_s = max(1.0, float(os.environ.get("KR_YOUTUBE_TRANSCRIPT_TIMEOUT_S", "20")))
    deadline = started + timeout_s
    requests_log = []
    phase = 'track_discovery'

    class TranscriptSession(Session):
        def request(self, method, url, **kwargs):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Timeout("transcript overall request budget exhausted")
            kwargs["timeout"] = (min(3.0, remaining / 2), min(10.0, remaining / 2))
            stage = urlsplit(url).path
            event = {"stage": stage, "method": method}
            requests_log.append(event)
            request_started = time.monotonic()
            try:
                response = super().request(method, url, **kwargs)
                event["http_status"] = response.status_code
                retry_after = getattr(response, 'headers', {}).get('Retry-After')
                if retry_after:
                    event['retry_after'] = retry_after[:32]
                return response
            except Exception as exc:
                event["error_code"] = type(exc).__name__
                raise
            finally:
                event["elapsed_s"] = round(time.monotonic() - request_started, 3)

    with TranscriptSession() as session:
        session.trust_env = False
        proxy = get_httpx_proxy('https://www.youtube.com/')
        if proxy:
            session.proxies.update({"http": proxy, "https": proxy})
        try:
            api = YouTubeTranscriptApi(http_client=session)
            tracks = api.list(video_id)
            try:
                selected = tracks.find_transcript(languages)
            except Exception as exc:
                if type(exc).__name__ != 'NoTranscriptFound':
                    raise
                # 自动模式：首选中英未命中时读取现有原文字幕，不翻译、不重发探针。
                available = sorted(list(tracks), key=lambda track: bool(track.is_generated))
                families = {code.lower().replace('_', '-').split('-')[0] for code in languages}
                matching = [track for track in available
                            if track.language_code.lower().replace('_', '-').split('-')[0] in families]
                if matching:
                    selected = matching[0]
                elif automatic and available:
                    selected = available[0]
                else:
                    raise
            phase = 'caption_download'
            fetched = selected.fetch()
            transcript_language = getattr(fetched, 'language_code', '')
            snippets = list(fetched)
            text = "\n".join(str(row.text).strip() for row in snippets if getattr(row, "text", ""))
            from kr_core.evidence_locators import transcript_locators
            segments = [{'text': row.text.strip(), 'start_s': float(row.start),
                         'end_s': float(row.start + row.duration)} for row in snippets if getattr(row, 'text', '').strip()]
            mapping = transcript_locators(text, segments)
            result = {'status': 'ok', 'segments': len(snippets), 'text_chars': len(text), 'text': text,
                      'timestamped_segments': segments, 'locators': mapping,
                      'language': transcript_language}
        except Exception as exc:
            name = type(exc).__name__
            status = "timeout" if isinstance(exc, Timeout) else "failed"
            blocked = name in {"RequestBlocked", "IpBlocked", "TooManyRequests"} or any(token in str(exc).lower() for token in ('http 429', 'too many requests', 'rate limit'))
            category = "network_timeout" if status == "timeout" else (
                "rate_limited_or_ip_blocked" if blocked
                else "transcript_unavailable" if name in {"NoTranscriptFound", "TranscriptsDisabled", "VideoUnavailable"}
                else "transcript_request_failed")
            result = {"status": status, "error_code": name, "failure_type": category,
                      "error": f"{name}: {category}", "text": "", 'failure_phase': phase,
                      'automatic_retry': False, 'retryable': False,
                      'next_action': 'use_independent_transcript_path_or_continue_other_features'}
            if category == 'rate_limited_or_ip_blocked':
                result['failure_class'] = 'http_429_or_provider_block'
                last_event = requests_log[-1] if requests_log else {}
                if last_event.get('http_status'):
                    result['observed_http_status'] = last_event['http_status']
                if last_event.get('retry_after'):
                    result['retry_after'] = last_event['retry_after']
                result['block_evidence'] = 'http_429' if result.get('observed_http_status') == 429 else 'provider_refusal'
                result['permitted_alternatives'] = ['author_transcript', 'authorized_local_media_asr', 'owner_oauth_captions']
    return {**result, "source": "youtube_transcript_api", "languages": languages,
            "elapsed_s": round(time.monotonic() - started, 3), "timeout_s": timeout_s,
            "requests": requests_log, "proxy_configured": bool(proxy)}


def _youtube_get(resource: str, params: Dict) -> Dict:
    url = f"{YOUTUBE_API_BASE}/{resource}"
    params = dict(params)
    api_key = str(params.pop("key", "") or "")
    proxy = get_httpx_proxy(url)
    timeout_s = float(os.environ.get("KR_YOUTUBE_API_TIMEOUT_S", "20"))
    retries = max(0, int(os.environ.get("KR_YOUTUBE_API_RETRIES", "2")))
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return _youtube_get_once(url, params, api_key=api_key, timeout_s=timeout_s, proxy=proxy)
        except _YouTubeRateLimitError:
            raise
        except (httpx.TimeoutException, httpx.ConnectError, httpx.ProxyError) as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(min(4.0, 1.5 * (2**attempt)))
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError("YouTube API request failed")


def _youtube_operation_timeout_s() -> float:
    return float(os.environ.get("KR_YOUTUBE_OPERATION_TIMEOUT_S", "45"))


def _run_with_timeout(fn, *, timeout_s: float):
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=max(1.0, timeout_s))
    except concurrent.futures.TimeoutError as exc:
        future.cancel()
        executor.shutdown(wait=False, cancel_futures=True)
        raise httpx.TimeoutException(f"YouTube operation timed out after {timeout_s}s") from exc
    finally:
        if future.done():
            executor.shutdown(wait=False, cancel_futures=True)


class _YouTubeRateLimitError(RuntimeError):
    pass


class _YouTubePageTokenError(RuntimeError):
    pass


def _youtube_get_once(url: str, params: Dict, *, api_key: str, timeout_s: float, proxy: str | None) -> Dict:
    timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, 3.0), read=timeout_s, write=min(timeout_s, 3.0), pool=min(timeout_s, 3.0))
    headers = {"X-Goog-Api-Key": api_key} if api_key else {}
    # 已选择的出口失败就报告该出口的错误；不得偷偷换直连重放请求。
    with httpx.Client(timeout=timeout, proxy=proxy, trust_env=False, headers=headers) as client:
        resp = client.get(url, params=params)
    if resp.status_code >= 400:
        try:
            payload = resp.json()
        except Exception:
            payload = {}
        if _invalid_page_token(payload):
            raise _YouTubePageTokenError('YouTube rejected the page token')
        message = ((payload.get("error") or {}).get("message") if isinstance(payload, dict) else "") or resp.text[:300]
        if resp.status_code == 429:
            raise _YouTubeRateLimitError(f"YouTube API HTTP 429: {message}")
        raise RuntimeError(f"YouTube API HTTP {resp.status_code}: {message}")
    return resp.json()


def _youtube_error_type(exc: Exception) -> str:
    if isinstance(exc, _YouTubePageTokenError):
        return 'invalid_page_token'
    if isinstance(exc, httpx.HTTPStatusError):
        try:
            if _invalid_page_token(exc.response.json()):
                return 'invalid_page_token'
        except ValueError:
            pass
    text = str(exc).lower()
    if isinstance(exc, _YouTubeRateLimitError) or "429" in text or "rate" in text or "quota" in text:
        return "rate_limited"
    if isinstance(exc, httpx.TimeoutException) or "timeout" in text or "timed out" in text:
        return "timeout"
    if isinstance(exc, (httpx.ConnectError, httpx.ProxyError)):
        return "network_error"
    return type(exc).__name__


def _invalid_page_token(payload) -> bool:
    error = payload.get('error') if isinstance(payload, dict) else None
    errors = error.get('errors', []) if isinstance(error, dict) else []
    return isinstance(errors, list) and any(isinstance(item, dict) and item.get('reason') == 'invalidPageToken' for item in errors)


def _best_thumbnail(thumbnails: Dict) -> str:
    for key in ("maxres", "standard", "high", "medium", "default"):
        item = thumbnails.get(key) if isinstance(thumbnails, dict) else None
        if isinstance(item, dict) and item.get("url"):
            return str(item.get("url"))
    return ""


def _optional_count(value) -> int | None:
    try:
        count = int(value)
        return count if count >= 0 else None
    except (TypeError,ValueError,OverflowError):
        return None


def _youtube_error(message: str, *, error_type: str = "request_failed", url: str = "") -> Dict:
    result = {
        "items": [],
        "total": 0,
        "platform": "YouTube",
        "url": url,
        "error": {
            "error": message,
            "type": error_type,
            "retryable": error_type not in {"not_configured", "invalid_page_token"},
            "hint": "Set YOUTUBE_API_KEY for YouTube Data API v3" if error_type == "not_configured" else "",
        },
    }
    if error_type == 'invalid_page_token':
        result['metadata'] = {'continuation': {'status': 'cursor_rejected', 'source_exhausted': False}}
    return result


def collect_video_detail(request):
    detail = get_youtube_detail(request.url, include_transcript=bool(request.options.get('include_transcript')),
                                language=request.options.get('language'),
                                browser_fallback=bool(request.options.get('youtube_browser_fallback', True)))
    # A missing Data API key is a metadata capability gap, not permission to
    # discard an independently acquired transcript.
    if detail.get('error') and not detail.get('feature_status'):
        return detail
    if ((request.options.get('media') or {}).get('visual_output') in {'frames','both'}
            and (detail.get('metadata_error') or {}).get('type') == 'not_configured'
            and detail.get('error') == detail['metadata_error']):
        # Metadata and authorized visual reads are separate. Keep metadata_error visible.
        detail.pop('error', None)
    video_id = detail['video_id']
    detail['content_id'] = video_id
    detail['media_manifest'] = [{'type': kind, 'url': canonical_youtube_url(video_id)} for kind in ('audio', 'video')]
    if request.options.get('include_comments', request.enable_comment_filtering):
        detail.update(collect_comments(video_id, options=request.options.get('comments')))
        detail.setdefault('feature_status', {})['comments'] = 'available' if detail.get('comments_complete') else 'partial'
    return detail


def collect_comments(video_id, *, options=None):
    from runtime.read_options import CommentReadOptions, normalized_options
    from runtime.execution_context import check_execution, ExecutionStopped
    scope = normalized_options(CommentReadOptions, options)
    rows, gaps, replies = [], [], []
    resume = scope.get('youtube_continue')
    if resume and (resume['video_id'] != video_id or resume['order'] != scope['order']):
        raise ValueError('youtube_comment_cursor_target_mismatch')
    token = resume['next_root'] if resume else ''
    pages, roots, exhausted = 0, 0, token is None
    replies = list(resume['pending']) if resume else []
    reply_coverage = []
    seen = set(resume['seen_ids']) if resume else set()
    def get(resource, params):
        nonlocal pages
        check_execution()
        if pages >= scope['max_pages']:
            raise ValueError('comment_page_budget')
        pages += 1
        return _youtube_get(resource, {**params, 'key': youtube_api_key()})
    def row(item, root=None):
        snippet = item.get('snippet') or {}
        identifier = str(item['id'])
        picture = snippet.get('imageUrl')
        images = ([picture] if isinstance(picture, str) else list(picture or []) if isinstance(picture, list) else [])
        return {'comment_id': identifier, 'content': snippet.get('textOriginal', snippet.get('textDisplay', '')),
                'author': snippet.get('authorDisplayName', ''), 'created_at': snippet.get('publishedAt'),
                'updated_at': snippet.get('updatedAt'), 'likes': snippet.get('likeCount'),
                'parent_comment_id': str(snippet.get('parentId') or root) if root else None,
                'root_comment_id': root or identifier, 'is_reply': bool(root), 'images': images,
                'relationship_confidence': 'native_parent' if root else 'root',
                'media_provenance': {'image_url_ttl_s': 21600, 'source': 'CommentSnippet.imageUrl',
                                     'audio_video': 'not_exposed_by_comment_api'}}
    try:
        if not youtube_api_key():
            raise ValueError('youtube_api_key_missing')
        def read_pending(pending):
            for pos in pending:
                parent, total = pos['root'], pos['total']
                target = min(total, pos['read'] + scope['reply_limit'])
                while pos['read'] < target and len(rows) < scope['total_limit']:
                    previous = pos['token']
                    data = get('comments', {'part':'snippet', 'parentId':parent, 'textFormat':'plainText',
                        'maxResults':min(100, target-pos['read'], scope['total_limit']-len(rows)),
                        **({'pageToken':previous} if previous else {})})
                    overflow = False
                    for child in data.get('items') or []:
                        if str(child['id']) in seen:
                            continue
                        if pos['read'] >= target or len(rows) >= scope['total_limit']:
                            overflow = True
                            break
                        seen.add(str(child['id']))
                        rows.append(row(child, parent))
                        pos['read'] += 1
                    if overflow:
                        break
                    pos['token'] = data.get('nextPageToken', '')
                    if pos['token'] and pos['token'] == previous:
                        raise ValueError('reply_cursor_not_advanced')
                    if not pos['token']:
                        if pos['read'] < total:
                            raise ValueError('reply_count_discrepancy')
                        break
                reply_coverage.append({'root_comment_id':parent, 'observed_total':total, 'returned':pos['read'],
                    'requested_window_complete':pos['read'] >= target, 'exhausted':pos['read'] >= total and not pos['token'],
                    'has_more':pos['read'] < total or bool(pos['token'])})
        carried = len(replies)
        read_pending(replies)
        while not exhausted and roots < scope['root_limit'] and len(rows) < scope['total_limit']:
            data = get('commentThreads', {'part':'snippet', 'videoId':video_id, 'textFormat':'plainText',
                'maxResults':min(100, scope['root_limit']-roots, scope['total_limit']-len(rows)),
                'order':scope['order'], **({'pageToken':token} if token else {})})
            overflow = False
            for thread in data.get('items') or []:
                top = thread['snippet']['topLevelComment']
                if str(top['id']) in seen:
                    continue
                if roots >= scope['root_limit'] or len(rows) >= scope['total_limit']:
                    overflow = True
                    break
                seen.add(str(top['id']))
                rows.append(row(top)); roots += 1
                total = int(thread['snippet'].get('totalReplyCount') or 0)
                if total:
                    replies.append(dict(root=str(top['id']), total=total, read=0, token=''))
            if overflow:
                break  # Replay the same page, skipping already accepted IDs.
            previous, token = token, data.get('nextPageToken') or None
            exhausted = not token
            if token and previous == token:
                raise ValueError('root_cursor_not_advanced')
        read_pending(replies[carried:])
        satisfied = (roots >= scope['root_limit'] or exhausted) and all(r['requested_window_complete'] for r in reply_coverage)
        source_done = exhausted and all(r['exhausted'] for r in reply_coverage)
    except ExecutionStopped:
        raise
    except Exception as exc:
        gaps.append({'reason': str(exc) if isinstance(exc, ValueError) else _youtube_error_type(exc),
                     'layer': 'youtube_comments', 'automatic_retry': False})
        satisfied, source_done = False, False
    pending = [p for p in replies if scope['reply_limit'] and p['read'] < p['total']]
    continuation = None
    if (token is not None or pending) and all(g['reason']=='comment_page_budget' for g in gaps):
        continuation = dict(video_id=video_id, order=scope['order'], next_root=token, pending=pending, seen_ids=sorted(seen))
    return {'comments': rows, 'comments_complete': satisfied, 'comments_exhausted': source_done,
            'comments_empty_confirmed': source_done and not rows,
            'comments_coverage': 'observed_zero_comments' if source_done and not rows else 'bounded_api_window',
            'comments_metadata': {'pages': pages, 'actual_order':scope['order'], 'returned_roots': roots, 'reply_coverage': reply_coverage,
                'gaps': gaps, 'next_root_token': token or '', 'continuation':continuation, 'stop_reason': gaps[0]['reason'] if gaps else 'source_exhausted' if source_done else 'requested_window',
                'relationship_scope': 'api_parent_is_top_level; UI_mentions_do_not_define_deeper_parent'}}


def deep_analyze_youtube(video_id, basic_info, research_session_id='', scope_options=None):
    from runtime.video_tasks import submit_video_detail
    return submit_video_detail('YouTube', canonical_youtube_url(video_id),
        research_session_id=research_session_id, scope=(scope_options or {}).get('task_scope'), deep=True)


def channel_directory(action, key, size, position):
    """Resolve a channel to its uploads, or page a specific playlist. Never use a search approximation."""
    from .public_catalog import item, require, checked
    from runtime.execution_context import check_execution
    if action not in ('author','playlist','series'):raise ValueError('action_not_supported')
    require(key,r'[A-Za-z0-9_-]{8,128}')
    def once(resource, **values):
        check_execution()
        url=YOUTUBE_API_BASE+'/'+resource
        try:
            return _youtube_get_once(url,values,api_key=youtube_api_key(),timeout_s=12,proxy=get_httpx_proxy(url))
        except RuntimeError as exc:
            raise ValueError('youtube_directory_rejected') from exc
    if action=='author':
        rows=once('channels',part='contentDetails,snippet',id=key)['items']
        if not rows:return [],None,'not_found'
        row=checked(rows[0],'id',key)
        uploads=row['contentDetails']['relatedPlaylists']['uploads']
        return [item(uploads,row['snippet']['title'],'https://www.youtube.com/playlist?list='+uploads,channel=key)],None,'uploads_playlist'
    listing=action=='series'
    data=once('playlists' if listing else 'playlistItems',part='snippet',maxResults=size,
              **({'channelId':key} if listing else {'playlistId':key}),**({'pageToken':position} if position else {}))
    rows=[]
    for row in data['items']:
        info=checked(row['snippet'],'channelId' if listing else 'playlistId',key)
        ident=row['id'] if listing else info['resourceId']['videoId']
        link='https://www.youtube.com/playlist?list='+ident if listing else canonical_youtube_url(ident)
        rows.append(item(ident,info['title'],link,parent=key,position=info.get('position'),published=info.get('publishedAt')))
    return rows,data.get('nextPageToken'),'playlists' if listing else 'video_directory_not_transcript'
