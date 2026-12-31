"""借用浏览器的薄会话合同；页面知识只由打包的站点适配器提供。"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import time
import uuid

from runtime.browser_link import BrowserLink, _read_state
from runtime.file_write_lock import file_write_lock
from runtime.paths import runtime_state_dir
from runtime.state_file import write_state


@dataclass
class NativeSite:
    platform: str
    display: str
    home: str
    login_url: str
    authenticated: object

    def bridge(self):
        return BrowserLink()

    def transport_name(self):
        return 'content_script_native_messaging'

    def resource_name(self):
        return 'browser_link:' + self.platform

    def state_path(self):
        return runtime_state_dir() / 'browser_link' / self.platform / 'interaction.json'

    def state(self):
        try:
            value = json.loads(self.state_path().read_text(encoding='utf-8'))
            return value if isinstance(value, dict) else {'risk': True, 'reason': 'interaction_state_invalid'}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            return {'risk': True, 'reason': 'interaction_state_invalid'}

    def failure(self, code, **extra):
        kind = {'SECURITY_BLOCK': 'anti_bot_verification', 'AUTH_REQUIRED': 'login_required',
                'risk_latched': 'anti_bot_verification', 'outcome_latched': 'request_outcome_unknown'}.get(code, code)
        manual = kind in {'login_required', 'pending_manual_interaction'}
        return {'ok': False, 'platform': self.display, 'status': 'needs_interaction' if manual else 'failed',
                'failure_type': kind, 'error': {'type': kind, 'failure_type': kind, 'manual_action_required': manual},
                'manual_action_required': manual, 'items': [], 'retryable': False,
                'resume_policy': 'stop_no_auto_resume' if kind == 'request_outcome_unknown' else 'bounded_read_only_probe' if kind in {'anti_bot_verification','platform_cooldown','rate_limited'} else 'explicit_retry',
                'next_action': 'inspect_original_request_receipt_do_not_replay' if kind == 'request_outcome_unknown' else 'wait_for_cooldown_then_new_bounded_attempt' if kind == 'platform_cooldown' else 'inspect_platform_state',
                'metadata': {'transport': self.transport_name(), 'ownership': 'borrowed'}, **extra}

    def _independent_read(self, state, operation):
        # Only these site commands are side-effect-free. No implicit abandonment,
        # no new request from status checks, and no release of a running command.
        reads = {'search', 'detail', 'comments'}
        return (self.platform == 'maimai' and operation in reads and state.get('operation') in (reads | {'auth_verify', 'probe'})
                and state.get('unknown_outcome') and state.get('operation_id')
                and (state.get('reason') == 'COMMAND_RESULT_UNKNOWN' or (
                    state.get('reason') == 'native_command_timeout' and state.get('operation_generation')
                    and (generation := _read_state().get('generation')) and generation != state['operation_generation']))
                and isinstance(state.get('retry_at'), (int, float)) and 0 < state['retry_at'] <= time.time())

    def admission(self, operation=''):
        state = self.state()
        now = time.time()
        # 查询只解释已有时间戳，不清锁、不探测、不延长期限。
        from runtime.platform_risk import risk_retry_at
        observed = self.state_path().stat().st_mtime if self.state_path().exists() else now
        retry_at = risk_retry_at(state, observed_at=observed) if state.get('risk') else 0
        # An expired verification for a lost tab cannot require another verification
        # of that same tab. The fresh read still has to reconcile before dispatch.
        expired_verify = (self._independent_read(state, operation)
                          and state.get('recovery_attempted') and 0 < (state.get('expires_at') or 0) <= now)
        non_read = operation and operation not in {'search', 'detail', 'comments'}
        reason = ('outcome_latched' if (state.get('unknown_outcome') and not self._independent_read(state, operation))
                  or (non_read and state.get('isolated_reads')) else
                  'platform_cooldown' if retry_at > now else
                  'pending_manual_interaction' if ((state.get('expires_at') and not expired_verify) or
                    (state.get('cleanup_intent') or {}).get('status') == 'pending') and not state.get('cancelled') else 'ok')
        # Transport availability is not account authentication or remote rate state.
        return {'allowed': reason == 'ok', 'reason': reason,
                'manual_action_required': reason == 'pending_manual_interaction',
                'retry_after_s': max(0, retry_at-now) if reason == 'platform_cooldown' else 0}

    def invoke(self, operation, *, url='', **payload):
        if operation not in {'login', 'attention', 'probe', 'release_login', 'release', 'auth_verify'}:
            gate = self.admission(operation)
            if gate['reason'] == 'outcome_latched':
                return self.failure('outcome_latched', request_executed=False, reconciliation=self.reconcile_outcome())
            if gate['reason'] == 'pending_manual_interaction':
                # 新业务请求的一次被动核验；不由状态查询、定时器或后台循环触发。
                verified = self.complete_login()
                if verified.get('status') == 'ok':
                    gate = self.admission(operation)
                else:
                    failure = self.failure('pending_manual_interaction', request_executed=False)
                    failure['metadata']['interaction_verification'] = {
                        'status': verified.get('status'), 'failure_type': verified.get('failure_type')}
                    failure['next_action'] = ('request_explicit_login_handoff'
                        if verified.get('failure_type') == 'work_tab_unavailable' else 'inspect_platform_state')
                    return failure
            if not gate['allowed']:
                return self.failure(gate['reason'], request_executed=False, retry_after_s=gate.get('retry_after_s', 0))
            previous = self.state()
            if previous.get('unknown_outcome'):
                prior = previous.get('operation_id')
                receipt = self.reconcile_outcome(operation_id=prior)
                observed = receipt.get('result') or {}
                if (not self._independent_read(previous, operation) or receipt.get('status') != 'recorded'
                        or receipt.get('request_id') != prior or observed.get('ok') is not False
                        or observed.get('code') != previous.get('reason') or self.state() != previous):
                    return self.failure('outcome_latched', request_executed=False, reconciliation=receipt)
                # The terminal transport receipt does not prove a successful read.
                # Preserve the unknown result without depending on the host's short
                # receipt retention for all future *independent* reads.
                with file_write_lock(self.state_path()):
                    if self.state() != previous:
                        return self.failure('outcome_latched', request_executed=False)
                    isolated = {key:previous.get(key) for key in (
                        'operation_id','operation','operation_generation','at','reason')}
                    isolated['original_status'] = 'recorded'
                    updated = {**previous, 'unknown_outcome':False,
                               'isolated_reads':[*previous.get('isolated_reads', []), isolated]}
                    if previous.get('recovery_attempted') and (previous.get('expires_at') or 0) <= time.time():
                        updated['expires_at'] = None
                    write_state(self.state_path(), updated)
        request_id = uuid.uuid4().hex
        response = self.bridge().request(operation, {'url': url, **payload, 'request_id':request_id}, platform=self.platform)
        if not response.get('request_id'):
            response['request_id'] = request_id
        data = response.get('data') or {}
        code = response.get('code') or response.get('failure_type') or ''
        if operation in {'search', 'detail', 'comments'}:
            from platform_adapters.common import defer_browser_busy
            defer_browser_busy(self.platform, code, request_executed=response.get('request_executed'), resource=self.resource_name())
        if data.get('risk') or code == 'SECURITY_BLOCK':
            code = 'SECURITY_BLOCK'
        elif data.get('login') or data.get('detail_login_required'):
            code = 'AUTH_REQUIRED'
        if code and (not response.get('ok') or code in {'SECURITY_BLOCK', 'AUTH_REQUIRED'}):
            if code in {'RATE_LIMITED', 'rate_limited', 'HTTP_429'}:
                gate = self.record_rate_limit(response.get('retry_after_s') or (response.get('headers') or {}).get('retry-after'))
                return self.failure('rate_limited', request_executed=response.get('request_executed', False),
                                    retry_after_s=gate['retry_after_s'])
            uncertain = response.get('request_executed') is not False and code in {
                'native_command_timeout', 'native_host_unreachable', 'browser_disconnected', 'native_host_disconnected',
                'opencli_caller_timeout', 'native_host_invalid_result', 'opencli_dependency_or_output_invalid', 'COMMAND_RESULT_UNKNOWN', 'content_deadline_exceeded'}
            if code == 'SECURITY_BLOCK' or uncertain:
                with file_write_lock(self.state_path()):
                    current = self.state()
                    if uncertain and current.get('unknown_outcome') and current.get('operation_id') and current.get('operation') in {'search','detail','comments','auth_verify','probe'}:
                        # Carry the previous unresolved receipt even after a second failure.
                        prior = {key:current.get(key) for key in ('operation_id','operation','operation_generation','at','reason')}
                        current['isolated_reads'] = [*current.get('isolated_reads', []), prior]
                    # Late results must not clear a newer cancellation or risk observation.
                    write_state(self.state_path(), {**current, 'risk': bool(current.get('risk') or code == 'SECURITY_BLOCK'),
                        'unknown_outcome': bool(current.get('unknown_outcome') or uncertain), 'reason': code,
                        'operation_id': response.get('request_id', '') if uncertain else current.get('operation_id', ''),
                        'operation': operation if uncertain else current.get('operation', ''),
                        'operation_generation': (response.get('generation') or (response.get('browser_diagnostics') or {}).get('generation','')) if uncertain else current.get('operation_generation',''),
                        'at': time.time(), 'retry_at': max(time.time()+60, float(current.get('retry_at') or 0))})
            result = self.failure('outcome_latched' if uncertain else code,
                request_executed=response.get('request_executed'), operation_id=response.get('request_id', ''))
            diagnostics = data.get('browser_diagnostics') or response.get('browser_diagnostics') or {}
            if isinstance(diagnostics, dict):
                result['metadata']['browser_diagnostics'] = {key: diagnostics[key] for key in
                    ('last_stage','stage_elapsed_ms','command_elapsed_ms','tab_id','retained','phase_count') if key in diagnostics}
            if isinstance(data.get('diagnostics'), dict):
                result['metadata']['content_diagnostics'] = {key:data['diagnostics'][key] for key in
                    ('phase','elapsed_ms','replay_safe','result_known') if key in data['diagnostics']}
            result['metadata']['failure_boundary'] = 'outcome_unknown' if uncertain else 'reported_failure'
            if isinstance(response.get('browser_readiness'), dict):
                result['browser_readiness'] = response['browser_readiness']
            result['metadata']['transport_failure'] = code
            return result
        response.setdefault('metadata', {}).update(transport=self.transport_name(), ownership='borrowed',
            browser_process_owned=False, platform=self.platform)
        response['platform'] = self.display
        return response

    def reconcile_outcome(self, *, operation_id='', resolution=''):
        state = self.state()
        original = state.get('operation_id')
        if not original and state.get('unknown_outcome'):
            # Bind a legacy decision to one exact site snapshot, never to a shared placeholder.
            snapshot = json.dumps([self.platform, state], sort_keys=True).encode()
            original = 'legacy-' + hashlib.sha256(snapshot).hexdigest()
        selected = operation_id or original
        for read in state.get('isolated_reads', []):
            if selected and read.get('operation_id') == selected and not (selected == original and state.get('unknown_outcome')):
                if resolution != 'abandon' or operation_id != selected:
                    return {**read, 'status':'conflict' if resolution else 'unknown', 'automatic_replay':False,
                            'next_action':'inspect_original_request_receipt_do_not_replay'}
                with file_write_lock(self.state_path()):
                    if self.state() != state:
                        return {'status':'conflict','reason':'operation_changed_during_reconciliation','automatic_replay':False}
                    decision = {**read, 'resolution':'abandon', 'resolved_at':time.time()}
                    write_state(self.state_path(), {**state,
                        'isolated_reads':[row for row in state['isolated_reads'] if row['operation_id'] != selected],
                        'operation_resolutions':[*state.get('operation_resolutions', []), decision]})
                return {**decision,'status':'resolved','automatic_replay':False,'next_action':'none'}
        for decision in reversed(state.get('operation_resolutions', [])):
            if selected and decision.get('operation_id') == selected and not (selected == original and state.get('unknown_outcome')):
                if resolution and resolution != decision['resolution']:
                    return {'status':'conflict','automatic_replay':False}
                return {**decision,'status':'resolved','automatic_replay':False,'next_action':'none'}
        if not original or selected != original:
            return {'status':'conflict' if selected or resolution else 'none','automatic_replay':False}
        if resolution and (resolution not in {'accept_result','abandon'} or operation_id != original or not state.get('unknown_outcome')):
            return {'status':'conflict','automatic_replay':False}
        lookup = getattr(self.bridge(),'receipt',None)
        receipt = (lookup(original) if state.get('operation_id') and callable(lookup) else
                   {'status':'unknown','reason':'original_receipt_unavailable'})
        result = {**receipt, 'operation_id':original, 'automatic_replay':False,
                  'operation_generation':state.get('operation_generation',''),
                  'next_action':'inspect_original_result_or_explicitly_abandon_operation'}
        if result.get('reason') in {'original_receipt_unavailable', 'receipt_missing_or_expired','receipt_missing',
                'receipt_body_expired','receipt_too_large','receipt_corrupt','receipt_identity_mismatch'}:
            result.update(reconciliation_state='receipt_unavailable',
                          next_action='explicitly_abandon_if_no_original_result_can_be_recovered')
        if receipt.get('status') == 'pending':
            return {**result,'next_action':'wait_for_original_request'}
        observed = receipt.get('result') or {}
        if (not isinstance(observed,dict) or receipt.get('request_id',original)!=original or
                observed.get('request_id',original)!=original or observed.get('platform',self.platform)!=self.platform or
                (state.get('operation_generation') and receipt.get('status')=='recorded' and
                 receipt.get('generation')!=state['operation_generation'])):
            result.pop('result', None)
            return {**result,'status':'unknown','reason':'receipt_identity_mismatch'}
        if not resolution:
            return result
        if resolution == 'accept_result' and (receipt.get('status') != 'recorded' or not isinstance(observed.get('ok'),bool) or
                (observed.get('code') or observed.get('failure_type')) in {'COMMAND_RESULT_UNKNOWN','native_command_timeout',
                    'native_host_unreachable','browser_disconnected','native_host_disconnected','opencli_caller_timeout','content_deadline_exceeded',
                    'native_host_invalid_result','opencli_dependency_or_output_invalid'}):
            return {**result,'status':'unknown','reason':'original_result_not_conclusive'}
        with file_write_lock(self.state_path()):
            if self.state() != state:
                return {'status':'conflict','reason':'operation_changed_during_reconciliation','automatic_replay':False}
            history = list(state.get('operation_resolutions',[]))
            history.append({'operation_id':original,'resolution':resolution,'at':time.time(),
                            'original_status':receipt.get('status'),'result_code':observed.get('code','')})
            write_state(self.state_path(),{**state,'operation_id':original,'unknown_outcome':False,'operation_resolutions':history})
        return {**result,'status':'resolved','resolution':resolution,'next_action':'none'}

    def record_rate_limit(self, retry_after=None):
        from runtime.platform_risk import retry_after_seconds
        now = time.time()
        with file_write_lock(self.state_path()):
            current = self.state()
            seconds = retry_after_seconds(retry_after, now=now) or 60
            until = max(now+seconds, float(current.get('retry_at') or 0))
            write_state(self.state_path(), {**current, 'risk': True, 'reason': 'rate_limited_remote',
                        'at': now, 'retry_at': until})
        return {'retry_after_s': until-now}

    def request_login(self, *, activate=False):
        with file_write_lock(self.state_path()):
            current = self.state()
            if (current.get('expires_at') or 0) > time.time() and not current.get('cancelled') and not activate:
                return {'status': 'waiting_for_user', 'platform': self.platform, 'expires_at': current['expires_at']}
            interaction = uuid.uuid4().hex
            write_state(self.state_path(), {**current, 'interaction_id': interaction, 'cancelled': False, 'recovery_attempted':False,
                'expires_at': time.time() + 300})
        # An explicit redisplay may renew a still-recorded interaction lease
        # after its wall-clock deadline; it is a user action, not a background
        # probe.  A normal request after expiry opens a fresh login flow.
        attention = bool(current.get('expires_at') and not current.get('cancelled') and activate)
        response = self.invoke('attention' if attention else 'login', url='' if attention else self.login_url)
        if attention and response.get('failure_type') == 'work_tab_unavailable':
            response = self.invoke('login', url=self.login_url)
        if not response.get('ok') and response.get('failure_type') not in {'login_required', 'anti_bot_verification'}:
            with file_write_lock(self.state_path()):
                latest = self.state()
                if latest.get('interaction_id') == interaction:
                    write_state(self.state_path(), {**latest, 'cancelled': True, 'expires_at': None})
            return response
        return {'status': 'waiting_for_user', 'platform': self.platform, 'expires_at': self.state().get('expires_at'),
            'hint': f'在日常Chrome的{self.display}标签完成登录或验证后确认继续；等待不占执行槽，不重放原请求。'}

    def complete_login(self):
        observed = self.state()
        if observed.get('cancelled'):
            return {'status': 'not_verified', 'failure_type': 'manual_interaction_cancelled'}
        if (observed.get('cleanup_intent') or {}).get('status')=='pending' and observed.get('verified_at'):
            return self._finish_cleanup(observed, {})
        if self.platform=='maimai' and observed.get('interaction_id') and not observed.get('recovery_attempted'):
            # Permit one quiet replacement only if the original tab was actually lost.
            with file_write_lock(self.state_path()):
                if self.state()!=observed:
                    return {'status':'not_verified','failure_type':'interaction_changed_during_probe'}
                observed = {**observed,'recovery_attempted':True}
                write_state(self.state_path(),observed)
            result = self.invoke('auth_verify', url=self.home, allow_verification_page=True)
        else:
            result = self.invoke('auth_verify', url=self.home)
        if not result.get('ok') or not self.authenticated(result.get('data', {})):
            return {'status': 'not_verified', 'platform': self.platform,
                'failure_type': result.get('failure_type') or 'auth_state_unconfirmed'}
        with file_write_lock(self.state_path()):
            if self.state() != observed:
                return {'status':'not_verified', 'failure_type':'interaction_changed_during_probe'}
            intent = observed.get('cleanup_intent') or {}
            prepared = {**observed, 'verified_at': time.time(), 'auth_generation': uuid.uuid4().hex,
                'cleanup_intent': {'id': intent.get('id') if intent.get('status') == 'pending' else uuid.uuid4().hex,
                    'status': 'pending', 'verified_at': time.time()}}
            # Keep the manual hold durable until ownership-aware release succeeds.
            # A crash or failed release is resumed by the next related request, never a timer.
            write_state(self.state_path(), prepared)
        return self._finish_cleanup(prepared, result)

    def _finish_cleanup(self, prepared, result):
        cleanup=(result.get('metadata') or {}).get('manual_session_cleanup') or {}
        released = ({'ok':True} if self.transport_name()=='opencli' and cleanup.get('confirmed') is True
                    and cleanup.get('session')=='kr:'+self.platform+':login' else self.invoke('release_login'))
        details = released.get('data') or {}
        # A borrowed page can leave our ownership without Chrome closing the tab.
        relinquished = (details.get('ownership_relinquished') is True and
                        details.get('interaction_retained') is False and
                        details.get('cleanup_reason') in {'no_owned_page','ownership_not_proven','user_navigation'})
        if (not released.get('ok') or (details.get('work_page_closed') is False and not relinquished) or
                (released.get('metadata') or {}).get('work_page_closed') is False or
                details.get('interaction_retained') or details.get('released') is False):
            with file_write_lock(self.state_path()):
                if self.state() == prepared:
                    write_state(self.state_path(), {**prepared, 'cleanup_intent': {**prepared['cleanup_intent'],
                        'failure_type': released.get('failure_type') or 'manual_hold_release_failed'}})
            return {'status': 'not_verified', 'auth_state':'authenticated', 'cleanup':'pending', 'failure_type': released.get('failure_type') or 'manual_hold_release_failed'}
        with file_write_lock(self.state_path()):
            if self.state() != prepared:
                return {'status': 'not_verified', 'failure_type': 'interaction_changed_during_probe'}
            unresolved = {key: prepared[key] for key in ('unknown_outcome','operation_id','operation','reason',
                'operation_generation','operation_resolutions','isolated_reads','risk','retry_at','at') if key in prepared}
            write_state(self.state_path(), {**unresolved, 'verified_at': prepared['verified_at'],
                'auth_generation': prepared['auth_generation'], 'cleanup_intent': {**prepared['cleanup_intent'],
                    'status': 'completed', 'completed_at': time.time()}})
        return {'status': 'ok', 'platform': self.platform, 'auth_state': 'authenticated'}

    def cancel_login(self):
        with file_write_lock(self.state_path()):
            write_state(self.state_path(), {**self.state(), 'cancelled': True})
        release = self.invoke('release_login')
        closed = ((release.get('data') or {}).get('work_page_closed') is True or
                  (release.get('metadata') or {}).get('work_page_closed') is True)
        return {'status':'cancelled','platform':self.platform,'work_page_closed':bool(release.get('ok') and closed)}

    def probe_auth(self):
        if (self.state().get('expires_at') or 0) > time.time() and not self.state().get('cancelled'):
            return {'status': 'waiting_for_user', 'auth_state': 'unknown', 'platform': self.platform}
        # Never navigate, refresh or open a login window during a background auth probe.
        result = self.invoke('probe')
        ready = result.get('ok') and self.authenticated(result.get('data', {}))
        return {'status': 'ok' if ready else 'unknown', 'auth_state': 'authenticated' if ready else 'unknown',
                'platform': self.platform, 'failure_type': result.get('failure_type'), 'manual_action_required': False}

    def interaction_status(self):
        current = self.state()
        if current.get('expires_at') and not current.get('cancelled'):
            return 'waiting' if current['expires_at'] > time.time() else 'expired'
        if not self.admission()['allowed'] and not ((current.get('expires_at') or 0) > time.time()):
            return 'blocked'
        if current.get('cancelled'):
            return 'blocked'
        return 'waiting' if (current.get('expires_at') or 0) > time.time() else 'expired' if current.get('expires_at') else 'ready' if current.get('verified_at') else 'blocked'

    def runtime_identity(self):
        from runtime.browser_channel import browser_resource_contract
        state = _read_state()
        contract = browser_resource_contract(ownership='borrowed', resource_id='browser_link:' + self.platform,
            generation=str(state.get('generation') or ''), driver='content_script_native_messaging')
        return {**contract, 'auth_generation': self.state().get('auth_generation', ''),
            'profile': hashlib.sha256(str(state.get('profile_id', '')).encode()).hexdigest(), 'protocol': 1}

    def cancel_task(self, task_id):
        return self.bridge().cancel_task(task_id)
