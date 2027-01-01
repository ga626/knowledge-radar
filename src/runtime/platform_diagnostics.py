"""Shared platform health probe schema helpers.

This module is intentionally transport-agnostic: it does not call platform
collectors or browsers. Collectors use it to expose diagnostic state without
turning diagnostics into another acquisition path.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, Optional


SCHEMA_VERSION = "platform-health-probe/v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_hash(value: Any, *, length: int = 12) -> str:
    text = str(value or "")
    if not text:
        return ""
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:length]


def build_platform_health_probe(
    *,
    platform: str,
    tool: str,
    mode: str,
    status: str,
    reason_code: str = "OK",
    started_at: Optional[str] = None,
    ended_at: Optional[str] = None,
    elapsed_ms: Optional[float] = None,
    confidence: float = 0.0,
    account_id_hash: str = "",
    profile_id: str = "",
    profile_path: str = "",
    browser_base: str = "",
    risk_scope: str = "unknown",
    risk_level: str = "none",
    safe_to_retry: bool = False,
    safe_to_switch_account: bool = False,
    cooldown_seconds: int = 0,
    manual_action_required: bool = False,
    health: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
    recommended_action: str = "",
) -> Dict[str, Any]:
    """Return a normalized diagnostic probe payload."""
    end = ended_at or _now_iso()
    start = started_at or end
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "reason_code": reason_code,
        "platform": platform,
        "tool": tool,
        "mode": mode,
        "started_at": start,
        "ended_at": end,
        "elapsed_ms": round(float(elapsed_ms), 2) if elapsed_ms is not None else None,
        "confidence": float(confidence),
        "scope": {
            "account_id_hash": account_id_hash,
            "profile_id": profile_id,
            "profile_path_hash": stable_hash(profile_path),
            "browser_base": browser_base,
        },
        "health": health or {},
        "risk": {
            "risk_scope": risk_scope,
            "risk_level": risk_level,
            "safe_to_retry": bool(safe_to_retry),
            "safe_to_switch_account": bool(safe_to_switch_account),
            "cooldown_seconds": int(cooldown_seconds or 0),
            "manual_action_required": bool(manual_action_required),
        },
        "evidence": evidence or {},
        "recommended_action": recommended_action,
    }


def probe_from_error(
    *,
    platform: str,
    tool: str,
    mode: str,
    error: Dict[str, Any],
    profile_id: str = "",
    browser_base: str = "",
    confidence: float = 0.7,
) -> Dict[str, Any]:
    reason = str(error.get("failure_type") or error.get("type") or "UNKNOWN").upper()
    platform_state = str(error.get("platform_state") or "")
    manual = bool(error.get("manual_action_required"))
    risk_level = "high" if manual or "verification" in platform_state else "medium"
    status = "manual_action" if manual else ("cooldown" if risk_level == "high" else "fail")
    return build_platform_health_probe(
        platform=platform,
        tool=tool,
        mode=mode,
        status=status,
        reason_code=reason,
        confidence=confidence,
        profile_id=profile_id,
        browser_base=browser_base,
        risk_scope="platform" if status == "cooldown" else "unknown",
        risk_level=risk_level,
        safe_to_retry=bool(error.get("retryable")) and status != "manual_action",
        safe_to_switch_account=False,
        manual_action_required=manual,
        evidence={
            "platform_state": platform_state,
            "failure_tags": error.get("failure_tags", []),
        },
        recommended_action=str(error.get("recommended_action") or ""),
    )

# These are declared routes, never account readiness or permission to retry.
_ROUTES = {
    'boss': {'search': ['opencli_dom', 'matched_list_fields', 'public_index_candidates'],
             'detail': ['opencli_dom'], 'salary': ['visible_text', 'optional_region_ocr']},
    'xiaohongshu': {'search': ['opencli_visible_cards','public_index_candidates'], 'detail': ['opencli_note'],
                    'comments': ['opencli_thread'], 'media': ['note_media']},
    'liepin': {'search':['job_search','public_index_candidates'], 'detail':['job_detail']},
    'v2ex': {'search':['jobs','node','latest','popular'], 'detail':['topic'], 'comments':['topic_replies']},
    'maimai': {'search': ['community_search','public_index_candidates'], 'detail': ['community_share'], 'comments': ['community_thread']},
    'wechat': {'search': ['public_index', 'weread'], 'detail': ['article_http', 'explicit_opencli']},
    'bilibili': {'search': ['video_search', 'popular', 'related', 'trending'], 'detail': ['video_info'],
                 'comments': ['roots_pins_replies'], 'transcript': ['subtitles', 'authorized_asr']},
    'youtube': {'search': ['data_api', 'public_video_cards'], 'detail': ['data_api'], 'comments': ['data_api'],
                'transcript': ['subtitle_tracks', 'optional_browser_transcript', 'authorized_local_asr']},
}
_SEARCH = {'search_recruitment': ('boss', 'maimai', 'liepin', 'v2ex'), 'search_xiaohongshu': ('xiaohongshu',),
           'search_bilibili': ('bilibili',), 'search_youtube': ('youtube',), 'search_wechat_articles': ('wechat',)}
_PLATFORM_IDS = {'猎聘':'liepin','V2EX':'v2ex','BOSS直聘':'boss', '小红书':'xiaohongshu', '脉脉':'maimai', 'B站':'bilibili',
                 '微信':'wechat', '微信公众号':'wechat', 'YouTube':'youtube', 'xhs':'xiaohongshu'}


def operation_routes(tool=''):
    platforms = _SEARCH.get(tool, _ROUTES if tool in ('', 'get_content_detail') else ())
    return {key:{op:list(paths) for op,paths in _ROUTES[key].items()
                 if not tool or (op=='search') == (tool in _SEARCH)} for key in platforms}


def operation_observation(tool, arguments, result):
    """Only describe this result. A missing component must not poison sibling actions."""
    if tool=='search_public_catalog' and isinstance(result,dict):
        request=arguments.get('request') or {}
        if hasattr(request, 'model_dump'):
            request=request.model_dump()
        if not isinstance(request,dict):return None
        key=result.get('platform') or request.get('platform')
        action=result.get('action') or request.get('action')
        from runtime.source_follow import ACTIONS
        if action not in ACTIONS.get(key,'').split():return None
        signal=result.get('status','unobserved')
        if signal=='ok':
            signal='text_available' if result.get('evidence_assets') else 'candidates' if result.get('items') else (
                'empty' if (result.get('window') or {}).get('zero_confirmed') else 'unconfirmed')
        elif result.get('failure_type')=='request_outcome_unknown':signal='unknown_outcome'
        elif result.get('manual_action_required'):signal='needs_interaction'
        return dict(platform=key,scope='this_result_only',states={action:signal})
    if not isinstance(result,dict) or tool not in (*_SEARCH,'get_content_detail','get_task_status'):
        return None
    def obj(value):
        return value if isinstance(value,dict) else {}
    if tool=='get_task_status':
        result=obj(result.get('result'))
        if not result.get('content_coverage'):
            return None
    platform=str(result.get('platform') or arguments.get('platform') or '')
    key=_PLATFORM_IDS.get(platform,platform.lower())
    if tool in _SEARCH and len(_SEARCH[tool])==1:
        key=_SEARCH[tool][0]
    if key not in _ROUTES or (tool in _SEARCH and key not in _SEARCH[tool]):
        return None
    states=dict.fromkeys(_ROUTES[key],'unobserved')
    status=result.get('status')
    error=obj(result.get('error'))
    code=(result.get('failure_type') or result.get('error_code') or error.get('failure_type')
          or error.get('error_code') or error.get('type') or '')
    if code in ('COMMAND_RESULT_UNKNOWN','request_outcome_unknown','outcome_latched') or result.get('result_known') is False:
        outcome='unknown_outcome'
    elif (code in ('verification_required','auth_required','login_required','manual_action_required')
          or result.get('manual_action_required') or error.get('manual_action_required')
          or status in ('waiting_for_user','needs_interaction')):
        outcome='needs_interaction'
    elif status in ('running','queued','pending','accepted'):
        outcome='pending'
    elif code or result.get('error') or status in ('error','failed','blocked'):
        outcome='blocked'
    elif status=='empty':
        outcome='empty'
    else:
        outcome='unobserved'
    meta=obj(result.get('metadata'))
    if tool in _SEARCH:
        if result.get('items'):
            limited=(outcome!='unobserved' or status=='partial' or meta.get('complete') is False or meta.get('fallback_used')
                     or meta.get('coverage')=='visible_cards_only' or result.get('fallback_from') or result.get('error'))
            states['search']='partial' if limited else 'candidates'
        else:
            states['search']=outcome
    else:
        parts=obj(obj(result.get('content_coverage')).get('parts'))
        states['detail']=outcome
        for op,part in (('detail','content'),('comments','comments'),('transcript','transcript')):
            if op not in states:continue
            signal=obj(parts.get(part))
            phase=signal.get('state') or signal.get('status')
            if phase in ('queued','running','pending'):
                states[op]='pending'
            elif phase in ('failed','missing','blocked') and signal.get('requested'):
                states[op]='blocked'
            if result.get(part) or phase in ('acquired','complete'):
                limited=(outcome!='unobserved' or phase in ('pending','queued','running','failed','blocked','missing') or signal.get('coverage')=='partial' or (op=='comments' and result.get('comments_complete') is False)
                         or (op=='detail' and (result.get('body_complete') is False or obj(result.get('detail_quality')).get('coverage')=='limited')))
                states[op]='partial' if limited else 'observed'
        if 'comments' in states and result.get('comments_empty_confirmed'):
            states['comments']='empty'
        if 'salary' in states and 'salary_claim_allowed' in result:
            states['salary']='observed' if result['salary_claim_allowed'] and result.get('salary') else 'unconfirmed'
        if 'media' in states and result.get('media_manifest'):states['media']='manifest_only'
        if 'transcript' in states and not result.get('transcript'):
            tr=obj(result.get('transcript_metadata')) or obj(result.get('transcript_result'))
            if tr.get('failure_type')=='verification_required':states['transcript']='needs_interaction'
            elif tr.get('status') in ('failed','blocked','error','missing'):states['transcript']='blocked'
            elif tr.get('status')=='skipped':states['transcript']='skipped'
    return {'platform':key,'scope':'this_result_only','states':states,**({'operation_outcome':outcome} if outcome!='unobserved' else {})}
