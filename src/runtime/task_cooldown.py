"""只读平台任务的持久等待计划；登录和未知执行结果不自动重放。"""
import math
import re
import hashlib
import time


def cooldown_plan(result, *, operation, attempts=0, now=None):
    if not isinstance(result,dict) or operation not in {'content_detail','academic_fulltext','academic_discovery','research_query','platform_discovery'}:
        return None
    # Only the execution envelope can request a probe. Nested safety vetoes always win.
    def envelopes(value):
        if isinstance(value, dict):
            yield value
            for key in ('error', 'metadata', 'diagnostic', 'risk_event', 'recovery',
                        'fallback', 'retry_policy', 'execution', 'details', 'cause', 'receipt', 'policy'):
                if key in value:
                    yield from envelopes(value[key])
        elif isinstance(value, list):
            for child in value:
                yield from envelopes(child)

    # A platform adapter moves the site's resume policy into the outer metadata.
    # Its generic retryable=False forbids an immediate retry, not the delayed probe.
    metadata = result.get('metadata') if isinstance(result.get('metadata'), dict) else {}
    policy = result.get('resume_policy', metadata.get('resume_policy'))
    bounded = policy == 'bounded_read_only_probe'
    seconds = 0.0
    reason = ''
    for row in envelopes(result):
        execution_row = row is result or row is metadata or row is result.get('error')
        if (row.get('automatic_retry') is False
                or (row.get('retryable') is False and not (bounded and execution_row))
                or row.get('manual_action_required') is True
                or row.get('resume_policy') in ('stop_no_auto_resume', 'explicit_retry')
                or row.get('request_executed') == 'unknown' or row.get('outcome_unknown') is True):
            return None
        for key in ('failure_type','type','reason_code','reason','code'):
            label = str(row.get(key) or '')
            text = label.lower()
            if (re.search(r'(?:^|[^a-z])(?:auth(?:entication|orization)?|unauthorized|unauthenticated|login|qr(?:code)?|cookie|password)(?:$|[^a-z])',text)
                    or any(w in text for w in ('outcome_unknown','登录','扫码'))):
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


def probe_scope(platform, operation, result):
    """One lease per execution boundary. Do not expose account names in keys."""
    metadata = result.get('metadata') if isinstance(result.get('metadata'),dict) else {}
    provider = result.get('provider') or metadata.get('provider') or ''
    account = result.get('account_id') or metadata.get('account_id') or ''
    parts = (platform,provider,account,operation)
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:32]
