"""Loopback-only configuration and maintenance console for installed products."""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from onboarding.configuration import apply_updates, public_snapshot, runtime_env_path
from runtime.account_alerts import account_alert_snapshot, recover_account
from onboarding.console_page import render_console_page
from onboarding.console_access import ConsoleAccess
from runtime.evaluation_view import evaluation_summary, evaluation_dashboard
from onboarding.product_status import (
    capability_packs,
    console_configuration_snapshot,
    dashboard_snapshot,
    data_root_move_console_plan,
    data_root_move_console_apply,
    data_root_move_console_rollback,
    bundled_component_prepare,
    browser_host_console_action,
    diagnostic_snapshot,
    expired_media_cleanup,
    installation_summary,
    local_component_catalog,
    optional_capabilities,
    optional_capability_apply,
    optional_capability_plan,
    storage_summary,
)


def _preview_config_is_isolated() -> bool:
    """开发配置只能写独立数据根；稳定研究记录仍只读。"""
    writable = os.environ.get("KR_DATA_ROOT", "")
    read_root = os.environ.get("KR_RESEARCH_READ_ROOT", "")
    if os.environ.get("KR_CONSOLE_ROLE") != "dev" or not writable or not read_root:
        return False
    target = runtime_env_path().resolve()
    local_root = Path(writable).resolve()
    stable_root = Path(read_root).resolve().parent
    return (target.is_relative_to(local_root / "config")
            and not local_root.is_relative_to(stable_root)
            and not stable_root.is_relative_to(local_root))


class WizardServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], *, access: ConsoleAccess | None = None):
        self.access = access
        self.setup_token = access.csrf_token if access else secrets.token_urlsafe(32)
        self.gate_nonce = secrets.token_urlsafe(32)
        self.setup_token_created_at = time.monotonic()
        super().__init__(server_address, _handler_factory(self))


CONSOLE_HEALTH_SCHEMA = "knowledgeradar-local-console/v2"
GUIDE_ASSETS = Path(__file__).with_name("assets").resolve()
GUIDE_SCREENSHOTS = frozenset(path.name for path in GUIDE_ASSETS.glob("*.jpg"))


def _page(token: str, snapshot: dict[str, Any]) -> str:
    """Render the static application shell; snapshots arrive over local APIs."""
    del snapshot
    return render_console_page(token)


def _handler_factory(server: WizardServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any], *, cookie: str = '') -> None:
            if status == HTTPStatus.FORBIDDEN and self.command == 'POST' and not getattr(self, '_body_consumed', False):
                # Drain only a small declared body before closing. On Windows an
                # unread body can reset the socket and hide the structured 403.
                previous_timeout = self.connection.gettimeout()
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if 0 < length <= 16384:
                        self.connection.settimeout(.2)
                        self.rfile.read(length)
                except (OSError, ValueError):
                    pass
                finally:
                    self.connection.settimeout(previous_timeout)
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._security_headers()
            if cookie:
                self.send_header('Set-Cookie', cookie)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _security_headers(self) -> None:
            nonce = server.setup_token if (self.path != '/api/health' and self._local_request_allowed() and self._session_authenticated()) else server.gate_nonce
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                f"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'nonce-{nonce}'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            )
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")

        def do_GET(self) -> None:
            if not self._local_request_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "local_origin_required"})
                return
            if server.access and self.path != '/api/health' and self._peer_identity() is False:
                self._send_json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '无法确认当前 Windows 账号的本机连接。请在安装此版本的账号中刷新页面。'})
                return
            if server.access and self.path != '/api/health' and not self._session_authenticated():
                if self.path == '/':
                    body = server.access.gate_page(server.gate_nonce).encode('utf-8')
                    self.send_response(HTTPStatus.OK)
                    # 门页不能通过 CSP 泄露有效 CSRF 令牌。
                    self.send_header('Content-Security-Policy', f"default-src 'none'; script-src 'nonce-{server.gate_nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Referrer-Policy', 'no-referrer')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send_json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '请从本机 KnowledgeRadar 启动入口打开。'})
                return
            if self.path.startswith("/api/") and self.path != "/api/health" and not self._valid_page_token():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "本地会话校验失败。请刷新页面后重试。"})
                return
            if self.path == "/api/account-alerts":
                self._send_json(HTTPStatus.OK, {**account_alert_snapshot(), "read_only": os.environ.get("KR_CONSOLE_READ_ONLY") == "1"})
                return
            if self.path == '/api/runtime':
                from runtime.runtime_control import runtime_snapshot
                try:
                    self._send_json(HTTPStatus.OK, runtime_snapshot())
                except (OSError, ValueError, RuntimeError):
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {'status': 'unknown', 'error': 'runtime_observation_unavailable'})
                return
            if self.path == "/api/evaluation" or self.path.startswith('/api/evaluation-page?'):
                from onboarding.console_page import _developer_view_enabled
                if not _developer_view_enabled():
                    self._send_json(HTTPStatus.FORBIDDEN, {'error':'maintainer_view_required'})
                    return
                if self.path == '/api/evaluation':
                    self._send_json(HTTPStatus.OK, evaluation_dashboard())
                else:
                    from urllib.parse import urlsplit, parse_qs
                    from runtime.evaluation_maintenance import Maintenance, EvaluationRead
                    try:
                        query = parse_qs(urlsplit(self.path).query, strict_parsing=True)
                        if set(query)-{'view','after','limit','case_id','example_index','role','start','max_chars'} or any(len(v)!=1 for v in query.values()):
                            raise ValueError('invalid_pagination')
                        request = EvaluationRead(action='evaluation', **{k:v[0] for k,v in query.items()})
                        self._send_json(HTTPStatus.OK, Maintenance().read(request))
                    except ValueError:
                        self._send_json(HTTPStatus.BAD_REQUEST, {'error':'分页参数无效。'})
                return
            if self.path == "/favicon.ico":
                # Keep the browser console quiet without adding a static-file
                # surface to the loopback-only configuration server.
                self.send_response(HTTPStatus.NO_CONTENT)
                self._security_headers()
                self.end_headers()
                return
            if self.path.startswith("/assets/"):
                name = self.path.removeprefix("/assets/")
                if name not in GUIDE_SCREENSHOTS:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                body = (GUIDE_ASSETS / name).read_bytes()
                self.send_response(HTTPStatus.OK)
                self._security_headers()
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/status":
                snapshot = public_snapshot()
                self._send_json(
                    HTTPStatus.OK,
                    {"packs": capability_packs(snapshot), "optional": optional_capabilities(), "components": local_component_catalog(), "installation": installation_summary()},
                )
                return
            if self.path == "/api/health":
                # This deliberately exposes no version, path, account, task or
                # configuration value.  The supervisor must nevertheless prove
                # that the loopback process is its own role and generation, not
                # a stale worker or an unrelated service on the fixed port.
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "schema": CONSOLE_HEALTH_SCHEMA,
                        "status": "ready",
                        "role": os.environ.get("KR_CONSOLE_ROLE", "unmanaged"),
                        "fingerprint": os.environ.get("KR_CONSOLE_FINGERPRINT", ""),
                        "generation": int(os.environ.get("KR_CONSOLE_GENERATION", "0") or 0),
                        **({'challenge': server.access.challenge} if server.access else {}),
                    },
                )
                return
            if self.path == "/api/dashboard":
                self._send_json(HTTPStatus.OK, dashboard_snapshot())
                return
            if self.path == '/api/network':
                from onboarding.configuration import network_snapshot
                editable = os.environ.get('KR_CONSOLE_READ_ONLY') != '1' or _preview_config_is_isolated()
                self._send_json(HTTPStatus.OK, {**network_snapshot(), 'editable':editable})
                return
            if self.path == "/api/configuration":
                self._send_json(HTTPStatus.OK, console_configuration_snapshot())
                return
            if self.path == "/api/storage":
                self._send_json(HTTPStatus.OK, storage_summary())
                return
            if self.path == "/api/diagnostics":
                self._send_json(HTTPStatus.OK, diagnostic_snapshot())
                return
            if self.path != "/":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            if not server.access and time.monotonic() - server.setup_token_created_at >= 1800:
                server.setup_token = secrets.token_urlsafe(32)
                server.setup_token_created_at = time.monotonic()
            body = _page(server.setup_token, {}).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self._security_headers()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            if not self._local_request_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "local_origin_required"})
                return
            expected_origin = "http://" + self.headers.get("Host", "").lower()
            if server.access and self._peer_identity() is False:
                self._send_json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': 'local_user_required'})
                return
            if server.access and self.path == '/api/session':
                if self.headers.get('Origin') != expected_origin:
                    self._send_json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': 'local_origin_required'})
                    return
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 4096:
                        raise ValueError()
                    self._body_consumed = True
                    payload = json.loads(self.rfile.read(length))
                    if not isinstance(payload, dict) or not isinstance(payload.get('ticket'), str) or not server.access.redeem(payload['ticket']):
                        raise ValueError()
                except (ValueError, UnicodeError):
                    self._send_json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '启动凭证无效或已过期。'})
                    return
                self._send_json(HTTPStatus.OK, {'ok': True}, cookie=server.access.session_cookie())
                return
            control = bool(server.access and self.path == '/api/console/stop' and server.access.valid_control(self.headers.get('X-KR-Control', '')))
            session = self._session_authenticated()
            if self.headers.get("Origin") != expected_origin or not (control or (session and self._valid_page_token())):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "本地会话校验失败。请刷新页面后重试。"})
                return
            allowed = {
                '/api/runtime/recover', '/api/runtime/receipt', '/api/runtime/wait',
                "/api/evaluation-feedback",
                "/api/research",
                "/api/account-recovery",
                "/api/config",
                "/api/network",
                "/api/media-cleanup",
                "/api/data-move-plan",
                "/api/data-move-apply",
                "/api/data-move-rollback",
                "/api/component-prepare",
                "/api/browser-host-plan",
                "/api/browser-host-apply",
                "/api/capability-plan",
                "/api/capability-apply",
                "/api/console/stop",
            }
            if self.path not in allowed:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "不存在的操作。"})
                return
            install_root=os.environ.get('KR_INSTALL_ROOT','')
            if install_root and (Path(install_root)/'backup/data-move-pending.json').is_file() and self.path not in {'/api/data-move-plan','/api/data-move-apply','/api/data-move-rollback','/api/console/stop'}:
                self._send_json(HTTPStatus.CONFLICT,{'ok':False,'error':'数据迁移尚未完成，请在原迁移计划中继续；其他写入已暂停。'})
                return
            local_config = self.path in {"/api/config", "/api/network"} and _preview_config_is_isolated()
            evaluation_feedback = self.path == '/api/evaluation-feedback' and _preview_config_is_isolated()
            if os.environ.get("KR_CONSOLE_READ_ONLY") == "1" and self.path not in {"/api/console/stop", "/api/research"} and not local_config and not evaluation_feedback:
                self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "开发预览只读复用稳定数据；配置必须写入独立开发目录，其他维护请使用正式版。"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 65536:
                    raise ValueError("请求大小无效。")
                self._body_consumed = True
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("请求必须是JSON对象。")
                if self.path.startswith('/api/runtime/'):
                    from runtime.runtime_control import console_runtime_action
                    response = console_runtime_action(self.path.rsplit('/', 1)[1], payload)
                    self._send_json(HTTPStatus.CONFLICT if response.get('status') == 'rejected' else HTTPStatus.OK, response)
                    return
                if self.path == '/api/network':
                    from onboarding.configuration import network_action
                    self._send_json(HTTPStatus.OK, network_action(payload))
                    return
                if self.path == '/api/evaluation-feedback':
                    from onboarding.console_page import _developer_view_enabled
                    from runtime.evaluation_maintenance import Maintenance
                    if not _developer_view_enabled():
                        self._send_json(HTTPStatus.FORBIDDEN, {'error':'maintainer_view_required'})
                        return
                    if set(payload) != {'case_id','revision','text','request_id'}:
                        raise ValueError('纠错请求字段无效。')
                    response = Maintenance().feedback(**payload)
                elif self.path == "/api/research":
                    from runtime.research_workspace import workspace_for_console
                    from onboarding.research_api import workspace_api
                    from onboarding.console_page import _developer_view_enabled
                    response = workspace_api(workspace_for_console(), payload, developer=_developer_view_enabled())
                elif self.path == "/api/console/stop":
                    # Only the local page session can stop the host.  The
                    # version-neutral launcher uses this during an explicit
                    # product update/restart, then starts the active version.
                    response = {"ok": True, "status": "STOPPING"}
                    threading.Thread(target=server.shutdown, daemon=True).start()
                elif self.path == "/api/media-cleanup":
                    response = expired_media_cleanup(apply=payload.get("apply") is True)
                elif self.path == "/api/account-recovery":
                    response = recover_account(str(payload.get("profile_id") or ""), str(payload.get("action") or ""))
                elif self.path == "/api/data-move-plan":
                    response = data_root_move_console_plan(str(payload.get("target_root") or ""))
                elif self.path=='/api/data-move-apply':
                    response=data_root_move_console_apply(str(payload.get('target_root') or ''),str(payload.get('confirmation') or ''))
                elif self.path=='/api/data-move-rollback':
                    response=data_root_move_console_rollback(str(payload.get('confirmation') or ''))
                elif self.path == '/api/component-prepare':
                    response=bundled_component_prepare(str(payload.get('component') or ''))
                elif self.path == '/api/browser-host-plan':
                    response=browser_host_console_action()
                elif self.path == '/api/browser-host-apply':
                    confirmation=str(payload.get('confirmation') or '')
                    if not confirmation:raise ValueError('请先生成Host接管计划。')
                    response=browser_host_console_action(confirmation)
                elif self.path == "/api/capability-plan":
                    response = optional_capability_plan(str(payload.get("capability") or ""))
                elif self.path == "/api/capability-apply":
                    response = optional_capability_apply(str(payload.get("capability") or ""), str(payload.get("confirmation") or ""))
                else:
                    changed = apply_updates(payload.get('values') or {},
                        delete_keys=payload.get('delete_keys', []), provider_updates=payload.get('providers'),
                        connections=payload.get('connections'), expected_generation=payload.get('expected_generation'))
                    from runtime.search_configuration import current_configuration
                    response = {'ok': True, 'changed_count': len(changed),
                                'configuration_generation': current_configuration(fresh=True).generation,
                                'application': 'applied_for_next_search', 'active_tasks': 'pinned_with_send_revocation_check'}
                self._send_json(HTTPStatus.OK, response)
            except (OSError, RuntimeError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": 'runtime_control_request_failed', 'error_type': type(error).__name__}
                    if self.path.startswith('/api/runtime/') else {"ok": False, "error": str(error)})

        def _valid_page_token(self) -> bool:
            return (bool(server.access) or time.monotonic() - server.setup_token_created_at < 1800) and secrets.compare_digest(
                self.headers.get("X-KR-Setup-Token", ""), server.setup_token
            )

        def _peer_identity(self) -> bool | None:
            if not hasattr(self, '_verified_peer'):
                self._verified_peer = server.access.connection_identity(self.connection) if server.access else None
            return self._verified_peer

        def _session_authenticated(self) -> bool:
            if not server.access:
                return True
            peer = self._peer_identity()
            return peer is True or (peer is None and server.access.valid_cookie(self.headers.get('Cookie', '')))

        def _local_request_allowed(self) -> bool:
            allowed = {f"127.0.0.1:{server.server_port}", f"localhost:{server.server_port}"}
            if self.headers.get("Host", "").lower() not in allowed:
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in {f"http://{host}" for host in allowed}:
                return False
            return self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}

    return Handler


def run_wizard(*, port: int = 0, open_browser: bool = True) -> str:
    access_root = Path(os.environ.get('KR_CONSOLE_ACCESS_ROOT') or Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'KnowledgeRadar' / 'console-access')
    access = ConsoleAccess(access_root, os.environ.get('KR_CONSOLE_ROLE', 'stable'))
    server = WizardServer(("127.0.0.1", port), access=access)
    url = f"http://localhost:{server.server_port}/"
    if open_browser:
        webbrowser.open(url if os.name == 'nt' else url + '#launch=' + access.issue_ticket(access.challenge))
    print(f"KnowledgeRadar 本地配置向导：{url}")
    print("只监听 127.0.0.1；按 Ctrl+C 关闭。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return url
