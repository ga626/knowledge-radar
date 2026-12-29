"""只读平台任务的持久等待计划；登录和未知执行结果不自动重放。"""
import math
import time


def cooldown_plan(result, *, operation, attempts=0, now=None):
    if not isinstance(result,dict) or operation not in {'content_detail','academic_fulltext','academic_discovery','research_query','platform_discovery'}:
        return None
    # Only the execution envelope can request a probe. Nested safety vetoes always win.
    def envelopes(value):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from envelopes(child)
        elif isinstance(value, list):
            for child in value:
                yield from envelopes(child)

    seconds = 0.0
    reason = ''
    for row in envelopes(result):
        if (row.get('automatic_retry') is False or row.get('manual_action_required') is True
                or row.get('resume_policy') in ('stop_no_auto_resume', 'explicit_retry')
                or row.get('request_executed') == 'unknown' or row.get('outcome_unknown') is True):
            return None
        for key in ('failure_type','type','reason_code','reason','code'):
            label = str(row.get(key) or '')
            text = label.lower()
            if any(w in text for w in ('login','auth','qr','cookie','password','outcome_unknown','登录','扫码')):
                return None
            if not reason and (row is result or row is result.get('error') or row is result.get('risk_event')):
                if any(w in text for w in ('cooldown','rate_limit','429','too_many','frequent','captcha','verification','security_block','risk','频繁','风控','验证码')):
                    reason = label
        for field in ('retry_after_s','cooldown_remaining_s'):
            if field not in row:
                continue
            try:
                delay = float(row[field])
            except (TypeError, ValueError, OverflowError):
                return None
            if not math.isfinite(delay) or delay < 0:
                return None
            seconds = max(seconds, delay)
    if not reason:
        return None
    # 保留服务端Retry-After，不将其裁成客户端上限；本地退避仅60至300秒。
    seconds=math.ceil(seconds) if seconds else min(300,60*2**min(attempts,3))
    return {'not_before':float(time.time() if now is None else now)+seconds,'cooldown_reason':reason,
        'cooldown_attempts':attempts,'cooldown_limit':3,'resume_policy':'bounded_read_only_probe'}
