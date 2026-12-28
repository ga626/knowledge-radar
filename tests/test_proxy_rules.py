from runtime.proxy_rules import load_proxy_rules, parse_rule_text, refresh_rule_cache


def test_proxy_rules_parse_and_classify_suffix(tmp_path):
    (tmp_path / "direct.txt").write_text("DOMAIN-SUFFIX,cn\nexample.cn\n", encoding="utf-8")
    (tmp_path / "proxy.txt").write_text("*.google.com\nDOMAIN-KEYWORD,youtube\n", encoding="utf-8")

    rules = load_proxy_rules(tmp_path)

    assert rules.classify_host("api.example.cn")["decision"] == "direct"
    assert rules.classify_host("mail.google.com")["decision"] == "proxy"
    assert rules.classify_host("www.youtube.com")["decision"] == "proxy"
    assert rules.classify_host("unknown.test")["decision"] == "unknown"


def test_proxy_rules_refresh_uses_injected_fetcher(tmp_path):
    def fetcher(url: str) -> str:
        if "direct" in url:
            return "DOMAIN,direct.example\n"
        return "DOMAIN-SUFFIX,proxy.example\n"

    result = refresh_rule_cache(cache_dir=tmp_path, fetcher=fetcher)
    rules = load_proxy_rules(tmp_path)

    assert result["status"] == "ok"
    assert result["counts"]["direct"] == 1
    assert rules.classify_host("direct.example")["decision"] == "direct"
    assert rules.classify_host("a.proxy.example")["decision"] == "proxy"


def test_parse_rule_text_supports_clash_styles():
    rules = parse_rule_text("""
    # comment
    DOMAIN,exact.example
    DOMAIN-SUFFIX,suffix.example
    DOMAIN-KEYWORD,keyword
    *.wild.example
    """)

    assert [rule.kind for rule in rules] == ["exact", "suffix", "keyword", "suffix"]


def test_parse_rule_text_supports_loyalsoldier_payload_style():
    rules = parse_rule_text("""
    payload:
      - 'github.com'
      - '+.baidu.com'
      - '*.google.com'
    """)

    assert [rule.kind for rule in rules] == ["exact", "suffix", "suffix"]
    assert [rule.value for rule in rules] == ["github.com", "baidu.com", "google.com"]


import pytest

@pytest.fixture
def route_env(monkeypatch):
    from runtime import proxy_config as pc
    for key in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY'):
        monkeypatch.delenv(key,raising=False);monkeypatch.delenv(key.lower(),raising=False)
    monkeypatch.delenv('KR_PROXY_MODE',raising=False)
    monkeypatch.setattr(pc,'_windows_settings',lambda:('http://127.0.0.1:7897','','',False))
    return pc


def test_handoff_loopback_is_direct_without_no_proxy(route_env):
    for url in ('http://localhost:18882/','http://127.0.0.2:18882/','http://[::1]/'):
        assert route_env.proxy_decision(url)['decision']=='direct'
        assert route_env.proxy_decision(url)['reason']=='loopback'


def test_handoff_scheme_and_no_proxy_selection(route_env,monkeypatch):
    monkeypatch.setenv('HTTP_PROXY','http://localhost:8111')
    monkeypatch.setenv('HTTPS_PROXY','http://localhost:8222')
    monkeypatch.setenv('NO_PROXY','example.cn')
    assert route_env.httpx_options('http://example.org')['proxy']=='http://localhost:8111'
    assert route_env.httpx_options('https://example.org')['proxy']=='http://localhost:8222'
    assert route_env.httpx_options('https://a.example.cn')['proxy'] is None
    assert route_env.httpx_options('https://badexample.cn')['proxy'] is not None


def test_handoff_redirect_reselects_route_without_replaying(route_env,monkeypatch):
    import httpx
    calls=[]
    class Transport(httpx.BaseTransport):
        def __init__(self,**kw):self.proxy=kw.get('proxy')
        def handle_request(self,request):
            calls.append((str(request.url),self.proxy))
            if request.url.host=='remote.example':return httpx.Response(302,headers={'location':'http://localhost:18882/ok'})
            return httpx.Response(200,text='ok')
    monkeypatch.setattr(httpx,'HTTPTransport',Transport)
    with route_env.http_client(follow_redirects=True) as client:
        assert client.get('https://remote.example/start').text=='ok'
    assert calls==[('https://remote.example/start','http://127.0.0.1:7897'),('http://localhost:18882/ok',None)]


def test_handoff_route_receipt_does_not_leak_proxy_password_or_target_query(route_env,monkeypatch):
    monkeypatch.setenv('HTTPS_PROXY','http://user:supersecret@proxy.example:8888/path?token=secret')
    result=route_env.proxy_decision('https://example.org/private?token=source-secret')
    assert result['source']=='HTTPS_PROXY'
    assert not any(x in str(result) for x in ('supersecret','source-secret','user:','/private','token='))
    assert result['decision']=='proxy'


def test_handoff_owned_browser_gets_proxy_bypass(route_env):
    from generic_web.browser_runtime import launch_options
    options=launch_options()
    assert options['proxy']['server']=='http://127.0.0.1:7897'
    assert 'localhost' in options['proxy']['bypass']


def test_handoff_failed_proxy_does_not_retry_direct(route_env,monkeypatch):
    import httpx
    calls=[]
    class Transport(httpx.BaseTransport):
        def __init__(self,**kw):calls.append(kw.get('proxy'))
        def handle_request(self,request):raise httpx.ConnectError('proxy offline',request=request)
    monkeypatch.setattr(httpx,'HTTPTransport',Transport)
    with route_env.http_client() as client,pytest.raises(httpx.ConnectError):
        client.get('https://example.org')
    assert calls==['http://127.0.0.1:7897']

def test_dynamic_proxy_reused_client_and_system_exclusions(monkeypatch):
    import httpx
    from runtime import proxy_config as pc
    monkeypatch.setenv('KR_PROXY_MODE','system')
    monkeypatch.setenv('HTTPS_PROXY','http://localhost:8888')
    state=['http=127.0.0.1:8010;https=127.0.0.1:8020','*.internal;<local>',None,False]
    monkeypatch.setattr(pc,'_windows_settings',lambda:tuple(state))
    class Transport(httpx.BaseTransport):
        def __init__(self,**kwargs): self.address=kwargs['proxy']
        def handle_request(self,request):return httpx.Response(200,text=self.address or 'system')
    monkeypatch.setattr(httpx,'HTTPTransport',Transport)
    with pc.http_client() as c:
        assert c.get('http://example.org').text=='http://127.0.0.1:8010'
        assert c.get('https://example.org').text=='http://127.0.0.1:8020'
        assert c.get('https://a.internal').text=='system'
        state[0]='localhost:8030'
        assert c.get('https://example.org').text=='http://localhost:8030'
        state[0]=''
        assert c.get('https://example.org').text=='system'
        state[2]='https://pac.example/config'
        monkeypatch.setattr(pc,'_auto_proxy',lambda *args:('localhost:8050',''))
        assert c.get('https://example.org').text=='http://localhost:8050'
        with pc.proxy_scope('off'):
            assert c.get('https://example.org').text=='system'
        assert c.get('https://example.org').text=='http://localhost:8050'

def test_hot_switch_profiles_does_not_leak_or_fall_back(tmp_path,monkeypatch):
    from runtime import proxy_config as pc
    path=tmp_path/'runtime.env'
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH',str(path))
    monkeypatch.setenv('HTTPS_PROXY','http://localhost:1111')
    monkeypatch.setattr(pc,'_windows_settings',lambda:('localhost:2222','','',False))
    path.write_text('KR_PROXY_MODE=system')
    target='https://example.org'
    assert pc.get_httpx_proxy(target)=='http://localhost:2222'
    path.write_text('KR_PROXY_MODE=profile:work\nKR_PROXY_PROFILES={"work":"http://user:secret@localhost:3333"}')
    assert pc.proxy_decision(target)['local_port']==3333
    assert 'secret' not in str(pc.proxy_health_summary())
    path.write_text('KR_PROXY_MODE=profile:missing')
    with pytest.raises(ValueError,match='manual_proxy_invalid'):pc.get_httpx_proxy(target)
    path.write_text('KR_PROXY_MODE=off\nKR_PROXY_REQUIRED_HOSTS=example.org')
    with pytest.raises(ValueError,match='required_proxy_unavailable'):pc.get_httpx_proxy(target)
    assert pc.get_httpx_proxy('http://127.0.0.1:18882') is None


def test_network_cli_explicit_mode_preserves_legacy_and_ignores_subscriptions(tmp_path,monkeypatch):
    from runtime import cli, proxy_config as pc
    path=tmp_path/'runtime.env'
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH',str(path))
    path.write_text('HTTPS_PROXY=http://localhost:8888\n# keep this\n',encoding='utf8')
    def run(*args):return cli.execute(cli.parser().parse_args(['network',*args]),None)
    for key in ('KR_PROXY_MODE','HTTPS_PROXY','HTTP_PROXY','ALL_PROXY'):
        monkeypatch.setenv(key, '')
    status = run('status')
    assert status['mode']=='legacy' and status['local_port']==8888
    assert run('profile','one','http://localhost:8001')['mode']=='profile:one'
    assert pc.get_httpx_proxy('https://example.org')=='http://localhost:8001'
    assert run('off')['mode']=='off'
    assert pc.get_httpx_proxy('https://example.org') is None
    assert run('profile','one')['mode']=='profile:one'
    before=path.read_bytes()
    with pytest.raises(ValueError):run('profile','wrong','https://example.org:443/subscription?key=value')
    assert path.read_bytes()==before
    path.write_text(path.read_text().replace('KR_PROXY_PROFILES=', 'KR_PROXY_PROFILES=broken'), encoding='utf8')
    assert run('system')['mode']=='system'
    assert run('status')['mode']=='system'
    assert run('legacy')['mode']=='legacy'
    assert run('status')['local_port']==8888
    assert 'HTTPS_PROXY=http://localhost:8888' in path.read_text() and '# keep this' in path.read_text()

def test_route_change_retires_only_finished_streams(monkeypatch):
    import httpx
    from runtime import proxy_config as pc
    monkeypatch.setenv('KR_PROXY_MODE','manual')
    monkeypatch.setenv('KR_PROXY_URL','http://localhost:8001')
    closed=[]
    class Transport(httpx.BaseTransport):
        def __init__(self,**kw):self.address=kw['proxy']
        def handle_request(self,request):return httpx.Response(200,stream=httpx.ByteStream(b'body'))
        def close(self):closed.append(self.address)
    monkeypatch.setattr(httpx,'HTTPTransport',Transport)
    with pc.http_client() as c:
        with c.stream('GET','https://example.org') as stream:
            monkeypatch.setenv('KR_PROXY_URL','http://localhost:8002')
            assert c.get('https://example.org').text=='body'
            assert not closed
            assert stream.read()==b'body'
        assert closed==['http://localhost:8001']
    assert closed==['http://localhost:8001','http://localhost:8002']


def test_chromium_profile_switch_and_off_override_browser_default(tmp_path, monkeypatch):
    from contextlib import ExitStack
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from playwright.sync_api import sync_playwright
    from generic_web.browser_runtime import launch_options
    from onboarding.configuration import select_network
    from runtime.proxy_config import get_runtime_proxy

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(self.server.label.encode())

        def log_message(self, *args):
            pass

    monkeypatch.setenv('KR_RUNTIME_ENV_PATH', str(tmp_path / 'runtime.env'))
    monkeypatch.setenv('NO_PROXY', '')
    with ExitStack() as stack:
        addresses = {}
        for label in ('first', 'second', 'origin'):
            listener = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
            listener.label = label
            Thread(target=listener.serve_forever, args=(0.05,), daemon=True).start()
            stack.callback(listener.shutdown)
            addresses[label] = f'http://127.0.0.1:{listener.server_port}'
        select_network('profile', name='first', address=addresses['first'])
        options = launch_options()
        options['args'] = [*options['args'], '--host-resolver-rules=MAP route.invalid 127.0.0.1']
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(**options)
        stack.callback(browser.close)
        url = addresses['origin'].replace('127.0.0.1', 'route.invalid')
        for label in ('first', 'second', 'origin', 'first'):
            if label == 'origin':
                select_network('off')
            else:
                select_network('profile', name=label, address=addresses[label])
            context = browser.new_context(proxy=get_runtime_proxy().playwright_proxy())
            try:
                page = context.new_page()
                page.goto(url, timeout=5000)
                assert page.inner_text('body') == label
            finally:
                context.close()


def test_one_check_uses_temporary_port_and_restores_even_on_failure(tmp_path, monkeypatch):
    from runtime import cli, proxy_config as pc
    import httpx
    path = tmp_path / 'runtime.env'
    path.write_text('KR_PROXY_MODE=off\n', encoding='utf8')
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH', str(path))
    monkeypatch.setenv('KR_PROXY_MODE', 'off')
    monkeypatch.setenv('NO_PROXY', '')
    before = path.read_bytes()
    seen = []
    def fail(self, url):
        seen.append(pc.proxy_decision(url)['local_port'])
        raise httpx.ConnectError('unreachable')
    monkeypatch.setattr(httpx.Client, 'head', fail)
    def run(*args):
        return cli.execute(cli.parser().parse_args(['network', 'check', 'v2ex', *args]), None)
    result = run('--port', '8791')
    assert result['phase'] == 'ConnectError' and not result['automatic_retry']
    assert pc.proxy_health_summary()['mode'] == 'off'
    assert run('--via', 'off')['local_port'] is None
    with pytest.raises(ValueError):
        run('--port', '65536')
    assert seen == [8791, None] and path.read_bytes() == before


@pytest.mark.parametrize('status,kind', [(200,'http_response'),(202,'upstream_pending'),(403,'access_forbidden'),(429,'rate_limited'),(503,'upstream_error')])
def test_network_distinguishes_http_response_and_service_status(route_env,monkeypatch,status,kind):
    import httpx
    monkeypatch.setattr(httpx.Client,'head',lambda self,url:httpx.Response(status))
    result = route_env.check_connection('v2ex')
    assert result['http_status']==status and result['phase']==kind
    assert not result['business_verified'] and result['https_reachable']
    assert (result['status']=='ok')==(status==200)


def test_upgrade_reads_legacy_file_without_restart(route_env,tmp_path,monkeypatch):
    from onboarding.configuration import select_network
    path=tmp_path/'runtime.env'
    monkeypatch.setenv('KR_RUNTIME_ENV_PATH',str(path))
    assert route_env.proxy_health_summary()['mode']=='system'
    path.write_text('HTTPS_PROXY=http://127.0.0.1:8991\n',encoding='utf8')
    assert route_env.proxy_decision('https://example.org/')['local_port']==8991
    assert route_env.proxy_health_summary()['upgrade_prompt']
    select_network('system')
    assert route_env.proxy_decision('https://example.org/')['local_port']==7897
    select_network('legacy')
    assert not route_env.proxy_health_summary()['upgrade_prompt']
    assert route_env.proxy_decision('https://example.org/')['local_port']==8991
