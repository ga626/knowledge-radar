"""Runtime proxy discovery and safe health reporting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional
from urllib.parse import urlsplit, urlunsplit
import os
import json
import re
import time
import threading
from contextvars import ContextVar
from contextlib import contextmanager
from fnmatch import fnmatchcase
from .windows_proxy import current_connection, auto_proxy as _auto_proxy

_override = ContextVar('proxy_mode', default=None)
_health_lock = threading.Lock()
_recent = {}


@contextmanager
def proxy_scope(mode, *, local_port=None):
    if local_port is not None:
        if mode or not 1 <= local_port <= 65535:
            raise ValueError('invalid_temporary_proxy')
        mode = ProxyConfig('temporary', f'http://127.0.0.1:{local_port}', _read_no_proxy())
    elif mode is None:
        yield
        return
    elif mode not in {'system', 'off', 'legacy', 'manual'} and not re.fullmatch(r'profile:[\w.-]{1,40}', mode):
        raise ValueError('unknown_proxy_mode')
    token = _override.set(mode)
    try:
        yield
    finally:
        _override.reset(token)


def _preferences():
    keys = {'KR_PROXY_MODE','KR_PROXY_PROFILES','KR_PROXY_URL','KR_PROXY_REQUIRED_HOSTS'}
    keys.update(PROXY_ENV_KEYS)
    keys.add('NO_PROXY')
    settings = {k:os.environ.get(k) or os.environ.get(k.lower(), '') for k in keys}
    path = os.environ.get('KR_RUNTIME_ENV_PATH') or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),'.env')
    if os.path.isfile(path):
        with open(path,encoding='utf-8-sig') as source:
            for line in source:
                key, _, value = line.partition('=')
                if key.strip().upper() in keys:
                    settings[key.strip().upper()] = value.strip().strip('"').strip("'")
    return settings


def _mode(settings=None):
    if isinstance(_override.get(), ProxyConfig):
        return 'temporary'
    settings = settings or _preferences()
    configured = _override.get() or settings['KR_PROXY_MODE'].strip()
    return configured or ('legacy' if any(settings[k] for k in PROXY_ENV_KEYS) else 'system')


def _windows_settings():
    if os.name != 'nt' or os.getenv('KR_DISABLE_WINDOWS_PROXY_FALLBACK','').lower() in {'1','yes','true','on'}:
        return '', '', '', False
    return current_connection()


def _server(value, scheme):
    if not value:
        return ''
    parts = re.split(r'[;\s]+', value.strip())
    selected = next((p.split('=',1)[1] for p in parts if p.lower().startswith(scheme+'=')),None)
    if selected is None:
        selected = next((p for p in parts if '=' not in p and p), '')
    if not selected:
        return ''
    return selected if '://' in selected else 'http://'+selected


def _excluded(url, exceptions):
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower().rstrip('.')
    port = parsed.port or (443 if parsed.scheme=='https' else 80)
    for part in re.split(r'[;\s,]+',exceptions.lower()):
        if part=='<local>' and '.' not in host and ':' not in host:
            return True
        if part and any(fnmatchcase(name,part) for name in (host, f'{host}:{port}')):
            return True
    return False

PROXY_ENV_KEYS = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY")
NO_PROXY_KEYS = ("NO_PROXY", "no_proxy")


@dataclass(frozen=True)
class ProxyConfig:
    source: str = ""
    url: str = ""
    no_proxy: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.url)

    def httpx_proxy(self) -> Optional[str]:
        return self.url or None

    def playwright_proxy(self) -> Optional[Dict[str, str]]:
        if self.source=='off':
            # Playwright rewrites direct:// to http://direct. Chromium accepts a
            # context-wide bypass; port zero cannot route traffic to a service.
            return {'server': 'http://127.0.0.1:0', 'bypass': '*'}
        if not self.url:
            return None
        parsed = urlsplit(self.url)
        if not parsed.scheme or not parsed.hostname:
            return {"server": self.url}
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        if parsed.port:
            host = f"{host}:{parsed.port}"
        payload: Dict[str, str] = {"server": f"{parsed.scheme}://{host}"}
        if parsed.username:
            payload["username"] = parsed.username
        if parsed.password:
            payload["password"] = parsed.password
        payload["bypass"] = ",".join(dict.fromkeys(["localhost", "127.0.0.0/8", "[::1]", *[s.strip() for s in self.no_proxy.split(",") if s.strip()]]))
        return payload

    def summary(self) -> Dict[str, object]:
        return {
            "status": "ok" if self.configured else "not_configured",
            "configured": self.configured,
            "source": self.source,
            "proxy": _redact_proxy_url(self.url),
            "no_proxy_configured": bool(self.no_proxy),
            "no_proxy_count": len([v for v in self.no_proxy.split(",") if v.strip()]),
            "formats": {
                "httpx": self.configured,
                "playwright": self.configured,
            },
        }


def get_runtime_proxy(url: str = '') -> ProxyConfig:
    settings = _preferences()
    mode = _mode(settings)
    if mode == 'temporary':
        if not isinstance(_override.get(), ProxyConfig):
            raise ValueError('unknown_proxy_mode')
        return _override.get()
    if mode == 'off':
        return ProxyConfig(source='off')
    if mode == 'manual' or mode.startswith('profile:'):
        try:
            address = (settings['KR_PROXY_URL'] if mode=='manual' else
                       json.loads(settings['KR_PROXY_PROFILES'])[mode[8:]])
            proxy = urlsplit(address)
            if proxy.scheme not in ('http','https') or not proxy.hostname or not proxy.port or proxy.query or proxy.fragment or proxy.path not in ('','/'):
                raise ValueError
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError('manual_proxy_invalid') from None
        return ProxyConfig(mode, address, _read_no_proxy())
    if mode == 'legacy':
        scheme = urlsplit(url).scheme
        keys = (scheme.upper()+'_PROXY','ALL_PROXY') if scheme in ('http','https') else PROXY_ENV_KEYS
        for key in keys:
            value = settings[key]
            if value and value.strip():
                return ProxyConfig(key,value.strip(),settings['NO_PROXY'])
    elif mode != 'system':
        raise ValueError('unknown_proxy_mode')
    server, exceptions, pac, detect = _windows_settings()
    source = 'windows_user_proxy'
    if pac or detect:
        if not url:
            return ProxyConfig('windows_auto')
        decision = _auto_proxy(str(url),pac,detect)
        if decision is not None:
            server, exceptions = decision
            source = 'windows_auto'
    if not url and (exceptions or '=' in server):
        return ProxyConfig('windows_auto')
    if _excluded(url,exceptions):
        return ProxyConfig('windows_bypass')
    server = _server(server,urlsplit(url).scheme or 'https')
    return ProxyConfig(source if server or source=='windows_auto' else 'system',server,_read_no_proxy() if mode=='legacy' else '')


def get_httpx_proxy(url='') -> Optional[str]:
    return _route(url)[0] if url else get_runtime_proxy().httpx_proxy()


def get_yt_dlp_proxy(url) -> Optional[str]:
    return _route(url)[0]


def proxy_health_summary() -> Dict[str, object]:
    settings = _preferences()
    mode = _mode(settings)
    config = get_runtime_proxy()
    with _health_lock:
        recent = list(_recent.values())[-8:]
    return {**config.summary(), 'legacy_override':mode=='legacy', 'mode':mode,
            'has_legacy':any(settings[k] for k in PROXY_ENV_KEYS),
            'upgrade_prompt':mode=='legacy' and not settings['KR_PROXY_MODE'].strip(), 'status':'ok', 'configuration_only':True,
            'applies_to': ['routed_requests', 'new_owned_browser_contexts'],
            'daily_chrome': 'browser_managed', 'tunnel_egress': 'not_observed',
            'local_port':_local_port(config.url), 'connectivity':'not_probed', 'recent_requests':recent}


def _local_port(url):
    proxy = urlsplit(url or '')
    return proxy.port if proxy.hostname in {'localhost','127.0.0.1','::1'} else None


def _read_no_proxy() -> str:
    for key in NO_PROXY_KEYS:
        value = os.environ.get(key)
        if value:
            return value.strip()
    return ""


def _redact_proxy_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlsplit(url)
        scheme = parsed.scheme or "proxy"
        if parsed.hostname in {"127.0.0.1", "localhost", "::1"}:
            return f"{scheme}://<local-proxy>"
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:<port>"
        netloc = f"<proxy-host>" if not host else host
        if parsed.username or parsed.password:
            netloc = f"***:***@{netloc}"
        return urlunsplit((parsed.scheme, netloc, "", "", ""))
    except Exception:
        return "***"


def _route(url, config=None, *, required=False):
    """选择配置不探测出口；只对显式NO_PROXY/回环直连，不猜国家或重试换路。"""
    import ipaddress
    from urllib.request import proxy_bypass_environment
    parsed = urlsplit(str(url))
    host = (parsed.hostname or '').rstrip('.').lower()
    if parsed.scheme not in {'http', 'https'} or not host:
        raise ValueError('proxy_route_requires_http_url')
    try:
        ip = ipaddress.ip_address(host)
        loopback = ip.is_loopback or bool(getattr(ip, 'ipv4_mapped', None) and ip.ipv4_mapped.is_loopback)
    except ValueError:
        loopback = host == 'localhost' or host.endswith('.localhost')
    config = ProxyConfig() if loopback else config or get_runtime_proxy(str(url))
    bypass = bool(config.no_proxy) and proxy_bypass_environment(parsed.netloc, {'no': config.no_proxy})
    reason = 'loopback' if loopback else 'no_proxy' if bypass else 'configured_proxy' if config.url else 'no_proxy_configured'
    proxy = config.url if not (loopback or bypass) and config.url else None
    mandatory = [] if loopback else _preferences()['KR_PROXY_REQUIRED_HOSTS'].split(',')
    if not loopback and not proxy and (required or any(host==k.strip().lower() or host.endswith('.'+k.strip().lower()) for k in mandatory if k.strip())):
        raise ValueError('required_proxy_unavailable')
    return proxy, {'local_port':_local_port(proxy), 'schema': 'knowledgeradar-network-route/v1', 'decision': 'proxy' if proxy else 'direct',
                   'reason': reason, 'source': config.source or 'none', 'target_host': host,
                   'scope': 'selection_not_verified_egress', 'rules': 'advisory_only'}


def proxy_decision(url):
    return _route(url)[1]


def _record_route(decision, adapter):
    from runtime.tool_trace import record_trace_child
    record_trace_child('network_route', metadata={**decision, 'adapter': adapter})


def httpx_options(url, *, adapter='httpx'):
    """适用于已按跳校验URL的调用方；不能用固定IP替代原域名作分流。"""
    proxy, decision = _route(url)
    _record_route(decision, adapter)
    return {'proxy': proxy, 'trust_env': False}


def transport_phase(exc):
    """Return only a cause category, never endpoints or upstream exception text."""
    import socket
    import ssl
    import httpx
    if isinstance(exc, httpx.TimeoutException):
        return 'timeout'
    if isinstance(exc, httpx.ProxyError):
        return 'proxy_error'
    cause = exc
    for _ in range(6):
        if not cause:
            break
        if isinstance(cause, ssl.SSLError):
            return 'tls_error'
        if isinstance(cause, socket.gaierror):
            return 'dns_error'
        if isinstance(cause, ConnectionRefusedError):
            return 'connection_refused'
        cause = cause.__cause__ or cause.__context__
    return type(exc).__name__


def check_connection(target):
    import httpx
    hosts = {'openalex':'api.openalex.org', 'v2ex':'www.v2ex.com', 'github':'api.github.com',
             'anysearch':'api.anysearch.com', 'tavily':'api.tavily.com'}
    if target not in hosts:
        raise ValueError('unknown_network_target')
    url = 'https://' + hosts[target] + '/'
    proxy, decision = _route(url, required=target=='github')
    base = {**decision, 'scope':'https_reachable_only', 'business_verified':False, 'automatic_retry':False}
    try:
        with httpx.Client(proxy=proxy, trust_env=False, timeout=8, follow_redirects=False) as client:
            result = client.head(url)
    except httpx.TransportError as exc:
        phase = transport_phase(exc)
        _observe(decision, phase)
        return {**base, 'status':'failed', 'phase':phase, 'https_reachable':False}
    code = result.status_code
    from runtime.page_access_state import http_failure_type
    phase = http_failure_type(code) or ('redirect' if code >= 300 else 'http_response')
    _observe(decision, phase, code)
    return {**base, 'status':'ok' if phase == 'http_response' else 'http_response',
            'phase':phase, 'http_status':code, 'https_reachable':True}


def _observe(decision, phase, status=None):
    host = (decision['target_host'],decision['source'],decision['local_port'])
    now = time.time()
    with _health_lock:
        previous = _recent.pop(host, {})
        _recent[host] = {'host':host[0],'source':decision['source'],'local_port':decision['local_port'],
                         'phase':phase,'status_code':status,'observed_at':now,
                         'last_response_at':now if status else previous.get('last_response_at')}
        if len(_recent)>32:
            del _recent[next(iter(_recent))]


def http_client(**kwargs):
    """非固定IP客户端逐请求/重定向分流；禁止失败后自动直连。"""
    import httpx
    if any(key in kwargs for key in ('proxy', 'transport', 'mounts', 'trust_env')):
        raise ValueError('proxy_transport_owned_by_runtime')
    verify = kwargs.pop('verify', True)
    if verify is True and (os.getenv('SSL_CERT_FILE') or os.getenv('SSL_CERT_DIR')):
        import ssl
        verify = ssl.create_default_context(cafile=os.getenv('SSL_CERT_FILE'),capath=os.getenv('SSL_CERT_DIR'))
    limits = kwargs.pop('limits', httpx.Limits())
    class LeaseStream(httpx.SyncByteStream):
        def __init__(self, stream, release):
            self.stream, self.release = stream, release

        def __iter__(self):
            yield from self.stream

        def close(self):
            if self.release:
                release, self.release = self.release, None
                try:
                    self.stream.close()
                finally:
                    release()

    class RoutingTransport(httpx.BaseTransport):
        def __init__(self):
            self.lock = threading.Lock()
            self.routes = {}
            self.active = {}
            self.last_request = time.monotonic()

        def _collect(self):
            live = {entry[2] for entry in self.routes.values()}
            for transport, count in list(self.active.items()):
                if not count and transport not in live:
                    del self.active[transport]
                    transport.close()

        def _release(self, transport):
            with self.lock:
                self.active[transport] -= 1
                self._collect()

        def handle_request(self, request):
            proxy, decision = _route(str(request.url))
            _record_route(decision, 'httpx-routed')
            origin = (request.url.scheme, request.url.host, request.url.port)
            with self.lock:
                now = time.monotonic()
                if now - self.last_request > 30:
                    self.routes.clear()
                self.last_request = now
                previous = self.routes.pop(origin, None)
                if not previous or previous[:2] != (proxy, decision['source']):
                    transport = httpx.HTTPTransport(proxy=proxy, verify=verify, limits=limits, trust_env=False)
                else:
                    transport = previous[2]
                self.routes[origin] = (proxy, decision['source'], transport)
                if len(self.routes)>32:
                    del self.routes[next(iter(self.routes))]
                self.active[transport] = self.active.get(transport,0) + 1
                self._collect()
            try:
                response = transport.handle_request(request)
            except BaseException as exc:
                self._release(transport)
                _observe(decision, type(exc).__name__)
                raise
            _observe(decision, 'http_response', response.status_code)
            response.extensions['kr_network_route'] = decision
            if response.is_closed:
                self._release(transport)
            else:
                response.stream = LeaseStream(response.stream, lambda: self._release(transport))
            return response

        def close(self):
            with self.lock:
                self.routes.clear()
                self._collect()
    return httpx.Client(transport=RoutingTransport(), trust_env=False, **kwargs)
