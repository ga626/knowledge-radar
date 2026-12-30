def test_native_timeout_preserves_original_operation_and_phase(tmp_path, monkeypatch):
    from runtime.native_site import NativeSite
    site = NativeSite('maimai','脉脉','https://maimai.cn','https://maimai.cn',lambda _: False)
    monkeypatch.setattr(NativeSite, 'state_path', lambda _: tmp_path / 'interaction.json')
    class Bridge:
        def request(self, *a, **kw):
            return {'ok':False,'code':'native_command_timeout','request_id':'original',
                'request_executed':True,'data':{'browser_diagnostics':{
                    'last_stage':'adapter_started','stage_elapsed_ms':1200,
                    'command_elapsed_ms':20000,'secret':'must not propagate'}}}
    monkeypatch.setattr(NativeSite, 'bridge', lambda _: Bridge())
    result = site.invoke('detail', url='https://maimai.cn/article/detail')
    assert result['failure_type'] == 'request_outcome_unknown'
    assert result['operation_id'] == 'original'
    assert result['metadata']['browser_diagnostics']['last_stage'] == 'adapter_started'
    assert 'secret' not in result['metadata']['browser_diagnostics']
    assert site.state()['operation_id'] == 'original'


def test_health_carries_route_and_generation_observation(tmp_path, monkeypatch):
    import json
    from contextlib import nullcontext
    import httpx
    from runtime.browser_link import BrowserLink
    path=tmp_path/'state.json'
    path.write_text(json.dumps({'port':1234,'token':'fixture','generation':'expected','profile_id':'private-profile'}))
    bridge=BrowserLink(state_file=path)
    monkeypatch.setattr(bridge,'distribution_status',lambda:None)
    class Client:
        def get(self,*a,**kw):
            return httpx.Response(200,json={'connected':True,'protocol':1,'generation':'different'})
    monkeypatch.setattr(bridge,'_session',lambda:nullcontext(Client()))
    result=bridge.health()
    assert result['ok'] is False
    observation=result['observation']
    assert observation['driver']=='content_script_native_messaging'
    assert observation['expected_generation']=='expected'
    assert observation['observed_at']>0
    assert observation['profile_id_hash'] and 'private-profile' not in json.dumps(observation)


def test_expired_login_recreates_missing_tab_without_replaying_business(tmp_path, monkeypatch):
    import json
    from runtime.native_site import NativeSite
    site = NativeSite('maimai', '脉脉', 'https://maimai.cn', 'https://maimai.cn', lambda _: False)
    path = tmp_path / 'interaction.json'
    path.write_text(json.dumps({'expires_at': 1, 'cancelled': False}))
    monkeypatch.setattr(NativeSite, 'state_path', lambda _: path)
    calls = []
    monkeypatch.setattr(NativeSite, 'invoke', lambda _, op, **kw: calls.append(op) or {'ok': True})
    assert site.request_login()['status'] == 'waiting_for_user'
    assert calls == ['login']
    assert site.state()['expires_at'] > 1


def test_manual_hold_does_not_hide_failed_verification_phase(tmp_path, monkeypatch):
    import json
    from runtime.native_site import NativeSite
    site = NativeSite('maimai', '脉脉', 'https://maimai.cn', 'https://maimai.cn', lambda _: False)
    path = tmp_path / 'interaction.json'
    path.write_text(json.dumps({'expires_at': 1, 'cancelled': False}))
    monkeypatch.setattr(NativeSite, 'state_path', lambda _: path)
    monkeypatch.setattr(NativeSite, 'complete_login', lambda _: {'status': 'not_verified', 'failure_type': 'work_tab_unavailable'})
    result = site.invoke('search', keyword='research')
    assert result['request_executed'] is False
    assert result['metadata']['interaction_verification']['failure_type'] == 'work_tab_unavailable'
    assert result['next_action'] == 'request_explicit_login_handoff'


def test_expired_receipt_requires_exact_explicit_decision_no_replay(tmp_path, monkeypatch):
    from runtime.native_site import NativeSite
    from collectors.platform import zhihu
    path = tmp_path/'interaction.json'
    path.write_text('{"operation_id":"prior","unknown_outcome":true}',encoding='utf8')
    monkeypatch.setattr(NativeSite,'state_path',lambda _:path)
    class ReceiptOnly:
        def receipt(self, operation_id):
            assert operation_id=='prior'
            return {'status':'unknown','reason':'receipt_missing_or_expired'}
    monkeypatch.setattr(NativeSite,'bridge',lambda _:ReceiptOnly())
    blocked = zhihu._invoke('search', keyword='fixture')
    assert blocked['request_executed'] is False and '不重放' in blocked['recommended_action']
    assert blocked['reconciliation']['reconciliation_state']=='receipt_unavailable'
    site = zhihu._site()
    assert site.reconcile_outcome(operation_id='other',resolution='abandon')['status']=='conflict'
    assert site.reconcile_outcome(operation_id='prior',resolution='accept_result')['status']=='unknown'
    assert not site.admission()['allowed']
    result = site.reconcile_outcome(operation_id='prior',resolution='abandon')
    assert result['status']=='resolved' and result['automatic_replay'] is False
    assert site.admission()['allowed']

def test_missing_driver_id_is_unique_and_resolution_survives_lookup(tmp_path,monkeypatch):
    from runtime.native_site import NativeSite
    site=NativeSite('boss','boss','','',bool)
    monkeypatch.setattr(site,'state_path',lambda:tmp_path/'interaction.json')
    class Driver:
        def request(self,*a,**kw):return {'ok':False,'code':'opencli_caller_timeout','request_executed':True}
    monkeypatch.setattr(site,'bridge',Driver)
    first=site.invoke('search')['operation_id']
    assert first and first!='legacy-unidentified'
    assert site.reconcile_outcome(operation_id=first,resolution='abandon')['status']=='resolved'
    assert site.reconcile_outcome()['status']=='resolved'
    assert site.invoke('search')['operation_id']!=first
    assert site.reconcile_outcome(operation_id=first)['status']=='resolved'
    assert not site.admission()['allowed']


def test_expired_handoff_and_cleanup_retry_only(tmp_path,monkeypatch):
    from runtime.native_site import NativeSite
    site=NativeSite('maimai','maimai','','',bool)
    path=tmp_path/'interaction.json'
    path.write_text('{"expires_at":1}')
    monkeypatch.setattr(site,'state_path',lambda:path)
    assert site.interaction_status()=='expired'
    calls=[]
    def invoke(op,**kw):
        calls.append(op)
        return {'ok':True,'data':{'auth':True,'work_page_closed':len(calls)>2}}
    monkeypatch.setattr(site,'invoke',invoke)
    assert site.complete_login()['failure_type']=='manual_hold_release_failed'
    assert site.state()['cleanup_intent']['status']=='pending'
    assert site.complete_login()['status']=='ok'
    assert calls==['auth_verify','release_login','release_login']


def test_relinquished_login_page_is_not_a_closed_page(tmp_path, monkeypatch):
    from runtime.native_site import NativeSite
    site = NativeSite('maimai', 'maimai', '', '', bool)
    monkeypatch.setattr(site, 'state_path', lambda: tmp_path / 'interaction.json')
    def invoke(op, **kw):
        if op == 'auth_verify':
            return {'ok': True, 'data': {'auth': True}}
        assert op == 'release_login'
        return {'ok': True, 'data': {'work_page_closed': False, 'ownership_relinquished': True,
                                     'interaction_retained': False, 'cleanup_reason': 'no_owned_page'}}
    monkeypatch.setattr(site, 'invoke', invoke)
    assert site.complete_login()['status'] == 'ok'
    assert site.state()['cleanup_intent']['status'] == 'completed'
    assert site.cancel_login()['work_page_closed'] is False


def test_maimai_separates_new_reads_only_after_terminal_receipt(tmp_path, monkeypatch):
    from runtime.native_site import NativeSite
    from runtime.state_file import write_state
    site = NativeSite('maimai', '脉脉', '', '', bool)
    path = tmp_path/'interaction.json'
    monkeypatch.setattr(site, 'state_path', lambda: path)
    calls = []
    class Bridge:
        status = 'pending'
        def request(self, op, payload, **kwargs):
            calls.append(payload['request_id'])
            return {'ok':True}
        def receipt(self, key):
            return {'status':self.status, 'request_id':key, 'generation':'g',
                    'result':{'ok':False, 'code':'COMMAND_RESULT_UNKNOWN', 'request_id':key}}
    bridge = Bridge()
    monkeypatch.setattr(site, 'bridge', lambda: bridge)
    old = dict(operation_id='old', operation='auth_verify', unknown_outcome=True,
               expires_at=1, recovery_attempted=True, cleanup_intent={'status':'completed'},
               operation_generation='g', reason='COMMAND_RESULT_UNKNOWN', retry_at=1)
    write_state(path, old)
    assert not site.invoke('search', keyword='fresh')['ok'] and not calls
    bridge.status = 'recorded'
    assert not site.invoke('submit')['ok'] and not calls
    write_state(path, {**old, 'operation_generation':'other'})
    assert not site.invoke('detail')['ok'] and not calls
    write_state(path, old)
    assert site.invoke('search', keyword='fresh')['ok'] and len(calls)==1 and 'old' not in calls
    assert site.reconcile_outcome(operation_id='old')['automatic_replay'] is False
    assert not site.invoke('submit')['ok'] and len(calls)==1
    bridge.status = 'unknown'
    assert site.invoke('detail')['ok'] and len(calls)==2
    assert site.reconcile_outcome(operation_id='old', resolution='accept_result')['status']=='conflict'
    assert site.reconcile_outcome(operation_id='old', resolution='abandon')['status']=='resolved'
    assert site.reconcile_outcome(operation_id='old')['resolution']=='abandon'
    assert not site.state()['isolated_reads'] and len(calls)==2
    write_state(path, {**old, 'operation':'post'})
    assert not site.invoke('search')['ok'] and len(calls)==2
