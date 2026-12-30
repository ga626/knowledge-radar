"""Choose a platform route from the requested read depth."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

DEPTH_ORDER = ("discovery", "detail", "body", "comments", "transcript", "media", "ocr", "archive")
DEPTH_ALIASES = {
    "search": "discovery", "metadata": "detail", "fulltext": "body", "text": "body",
    "caption": "transcript", "video": "media", "image_text": "ocr",
}


@dataclass(frozen=True)
class CapabilityRoute:
    platform: str
    requested_depth: str
    available_depths: tuple[str, ...]
    route: str
    requires_login: bool
    status: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "requested_depth": self.requested_depth,
            "available_depths": list(self.available_depths),
            "route": self.route,
            "requires_login": self.requires_login,
            "status": self.status,
            "reason": self.reason,
        }


def normalize_depth(value: str | None) -> str:
    normalized = str(value if value is not None else "discovery").strip().lower()
    return DEPTH_ALIASES.get(normalized, normalized)


# A channel is a specific operation, not a higher/lower score. An archive is
# downstream of evidence capture and never requires another platform request.
PUBLIC_INDEX = {
    'xiaohongshu_experience_ecology': ('xiaohongshu.com',),
    'career_recruitment_ecology': ('zhipin.com', 'liepin.com', 'maimai.cn'),
}


def discovery_route(ecology: str, query: str):
    domains = PUBLIC_INDEX.get(ecology)
    if not domains:
        return None
    scope = ' OR '.join('site:' + domain for domain in domains)
    return {'query': f'{query} ({scope})' if len(domains) > 1 else f'{query} {scope}',
            'include_domains': list(domains), 'include_raw_content': False}


def public_candidates(result, domains, limit):
    """Filter before recording evidence. Do not substitute a discovery key for a read URL."""
    from urllib.parse import urlsplit
    from kr_core.source_urls import discovery_url
    import re
    patterns = {'xiaohongshu.com':r'/(?:explore|discovery/item|search_result)/[0-9a-fA-F]{24}/?',
                'zhipin.com':r'/job_detail/[a-zA-Z0-9_-]+\.html',
                'liepin.com':r'/(?:a|job)/\d+(?:\.shtml)?/?'}
    meta = dict(result.get('metadata') or {})
    raw = result.get('acquired_items') or meta.get('acquired_items') or result.get('items') or []
    kept = {}
    for row in raw:
        if not isinstance(row,dict) or not isinstance(row.get('url'),str):
            continue
        url = row['url']
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in {'http','https'} or parsed.username is not None or parsed.port is not None:
                continue
        except ValueError:
            continue
        host = parsed.hostname or ''
        domain = next((d for d in domains if host == d or host.endswith('.'+d)),None)
        if domain == 'maimai.cn':
            from collectors.platform.maimai import _is_discussion
            if not _is_discussion(url) or (parsed.path == '/article/detail' and not parsed.query):
                continue
        elif domain not in patterns or not re.fullmatch(patterns[domain],parsed.path):
            continue
        kept.setdefault(discovery_url(url), {**row, 'platform_read':False, 'evidence_strength':'weak_open_index',
             'content_type':{'xiaohongshu.com':'note_candidate','maimai.cn':'discussion_candidate'}.get(domain,'job_candidate'),
             'salary_claim_allowed':False,'market_claim_allowed':False})
    items = list(kept.values())
    meta.update(acquired_items=items, unfiltered_count=len(raw), filtered_count=len(raw)-len(items))
    filtered = {**result,'metadata':meta,'items':items[:limit],'acquired_items':items,'total':len(items[:limit]),
                'discovery_scope':'public_index_candidates_only','platform_read':False}
    if not filtered.get('status'):
        errors = result.get('error') or meta.get('errors')
        filtered['status'] = ('partial' if items else 'failed') if errors else ('ok' if items else 'empty')
    if not items and filtered.get('status') in ('ok','success','completed') and not result.get('error'):
        filtered['status'] = 'empty'
    return filtered


def _route_for(platform, capability, depth, options):
    from runtime.browser_channel import PLATFORM_CHANNELS
    channel = PLATFORM_CHANNELS.get(platform, ('', ''))[1]
    if depth == 'archive':
        return 'fixed_evidence_then_optional_vault', False
    if platform in {'', 'unknown', 'web'}:
        return ('requested_page_ocr' if depth == 'ocr' else 'public_http'), False
    if depth == 'ocr':
        return 'requested_images_or_frames_cloud_ocr', False
    if depth == 'media':
        if (options.get('media') or {}).get('visual_output') == 'frames':
            return 'local_frames_for_host', False
        return 'shared_media_on_demand', False
    if depth == 'transcript':
        if platform == 'YouTube' and options.get('youtube_browser_fallback', True):
            return 'captions_then_allowed_browser_or_asr', False
        return 'available_text_then_authorized_asr', False
    if platform == '微信':
        if depth == 'discovery':
            return 'public_index_or_explicit_weread', False
        transport = (options.get('wechat') or {}).get('transport', 'auto')
        return {'auto': 'public_http_then_bound_opencli', 'http': 'public_http', 'opencli': 'opencli'}[transport], False
    if platform == 'YouTube':
        return ('youtube_data_api_or_public_search' if depth == 'discovery' else 'youtube_data_api'), False
    if channel and depth in {'body', 'detail'} and 'public_http_detail' in capability.strategies:
        return 'public_http_then_' + channel, False
    if channel:
        return channel, bool(capability.login_required)
    return 'public_http_or_api', bool(capability.login_required)


def route_for_capability(platform, capability, requested_depth=None, *, options=None):
    requested = normalize_depth(requested_depth)
    declared = capability.depths or [key for key, enabled in (
        ('discovery', capability.search), ('detail', capability.detail),
        ('comments', capability.comments), ('media', capability.media_extract)) if enabled]
    depths = tuple(key for key in DEPTH_ORDER if key in declared or (key == 'archive' and capability.detail))
    if requested not in depths:
        return CapabilityRoute(platform, requested, depths, 'none', False, 'unsupported', '未声明此能力，不能用其他结果代替。')
    route, login = _route_for(platform, capability, requested, options or {})
    return CapabilityRoute(platform, requested, depths, route, login, 'declared', '计划路径；实际结果以采集回执和覆盖范围为准。')


def detail_plan(platform: str, options: Mapping[str, Any], *, visual=False):
    from kr_core.registry import registry
    cap = registry.get(platform).capabilities if platform in registry.platforms() else None
    if cap is None and platform in {'', 'unknown', 'web'}:
        from kr_core.models import PlatformCapability
        cap = PlatformCapability(platform, detail=True, depths=['body', 'ocr'])
    base = 'body' if cap and 'body' in cap.depths else 'detail'
    requested = [base]
    for name in ('comments', 'transcript', 'ocr'):
        if options.get('include_' + name) or (name == 'ocr' and (options.get('document') or {}).get('include_ocr')):
            requested.append(name)
    if visual or (options.get('wechat') or {}).get('include_attachments'):
        requested.append('media')
    routes = {key: route_for_capability(platform, cap, key, options=options).route if cap else 'none'
              for key in requested}
    return {'platform': platform, 'requested_depths': requested, 'routes': routes,
            'unsupported': [key for key, route in routes.items() if route == 'none'],
            'status': 'planned', 'visibility': 'current_account' if platform == '脉脉' else 'source_dependent'}


def compact_routes(registry):
    rows = {}
    for name in registry.platforms():
        cap = registry.get(name).capabilities
        rows[name] = {depth: route_for_capability(name, cap, depth).route for depth in cap.depths}
    return {'platforms': rows, 'archive': 'fixed_evidence_then_optional_vault',
            'academic': ['metadata', 'authorized_fulltext', 'requested_page_ocr'],
            '智联招聘': 'offline_parser_only', 'public_index_only': list(PUBLIC_INDEX),
            'availability': 'declared_not_live_probe'}
