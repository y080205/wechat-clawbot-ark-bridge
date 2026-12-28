"""Web 控制台 HTTP 层：路由分发、会话鉴权、请求/响应序列化。

前端是单页应用，后端只提供 JSON API。除登录、会话查询和页面本身外，
所有 ``/api/*`` 都要求有效会话；写操作集中在 ``/api/action/*``。
"""
from __future__ import annotations

import json
import os
import secrets
import ssl
import threading
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..config import Settings
from . import actions, bind, device_registry, overviews
from .auth import COOKIE_NAME, SESSION_TTL_SECONDS, SessionStore, parse_cookies, verify_login
from .pages import render_page

MAX_BODY_BYTES = 64 * 1024

ASSET_DIR = Path(__file__).resolve().parent / "assets" / "logo"
ASSET_FILES = {"cangming-brand.png", "yushu-project.png"}


class WebActionError(RuntimeError):
    pass


def _route(path: str) -> str:
    return path.split("?")[0]


class _Handler(BaseHTTPRequestHandler):
    settings: Settings
    sessions: SessionStore

    # ------------------------------------------------------------------ 基础

    def log_message(self, fmt: str, *args: Any) -> None:
        return  # 面板请求不写业务日志，避免刷屏。

    def _send_json(
        self,
        payload: dict[str, Any],
        status: HTTPStatus = HTTPStatus.OK,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_asset(self, name: str) -> None:
        if name not in ASSET_FILES:
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            return
        path = ASSET_DIR / name
        if not path.is_file():
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise WebActionError("请求体过大")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebActionError("请求体不是合法 JSON") from exc
        return data if isinstance(data, dict) else {}

    def _session_token(self) -> str | None:
        return parse_cookies(self.headers.get("Cookie")).get(COOKIE_NAME)

    def _authenticated(self) -> bool:
        return self.sessions.is_valid(self._session_token())

    def _require_auth(self) -> bool:
        if self._authenticated():
            return True
        self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
        return False

    def _session_cookie(self, token: str) -> str:
        return f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_TTL_SECONDS}"

    def _clear_cookie_header(self) -> str:
        return f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"

    # ------------------------------------------------------------------ GET

    def do_GET(self) -> None:
        route = _route(self.path)
        try:
            if route == "/":
                self._send_html(render_page())
                return
            if route.startswith("/assets/logo/"):
                self._send_asset(os.path.basename(urlparse(self.path).path))
                return
            if route == "/api/session":
                self._send_json(
                    {
                        "authenticated": self._authenticated(),
                        "setup_required": not self.settings.web_password,
                        "user": self.settings.web_user,
                    }
                )
                return
            if not self._require_auth():
                return

            if route == "/api/status":
                self._send_json(overviews.status_payload(self.settings))
            elif route == "/api/config":
                self._send_json(actions.config_view(self.settings))
            elif route == "/api/history":
                self._send_json({"items": actions.list_history(self.settings)})
            elif route == "/api/history-detail":
                query = parse_qs(urlparse(self.path).query)
                self._send_json(actions.history_detail(self.settings, query.get("user_id", [""])[0]))
            elif route == "/api/activity":
                self._send_json({"items": overviews.activity_stream(self.settings.state_dir)})
            elif route == "/api/export":
                self._send_json(actions.export_bundle(self.settings))
            elif route == "/api/system":
                remote_ip = self.client_address[0] if self.client_address else ""
                self._send_json(overviews.system_payload(self.settings, remote_ip))
            elif route == "/api/models":
                self._send_json(actions.list_models(self.settings))
            elif route == "/api/audit":
                self._send_json(actions.export_audit(self.settings))
            elif route == "/api/logs":
                query = parse_qs(urlparse(self.path).query)
                lines = int(query.get("lines", ["200"])[0])
                self._send_json({"lines": overviews.read_log_tail(self.settings.state_dir, lines)})
            elif route == "/api/devices":
                self._send_json({"items": device_registry.list_devices(self.settings.state_dir)})
            else:
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
        except actions.ActionError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001 - 兜底不向浏览器暴露堆栈
            self._send_json({"error": f"内部错误：{type(exc).__name__}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    # ------------------------------------------------------------------ POST

    def do_POST(self) -> None:
        route = _route(self.path)
        try:
            if route == "/api/login":
                self._handle_login()
                return
            if route == "/api/logout":
                self.sessions.destroy(self._session_token())
                self._send_json({"ok": True}, extra_headers={"Set-Cookie": self._clear_cookie_header()})
                return
            if not self._require_auth():
                return

            body = self._read_body()
            if route == "/api/config":
                self._send_json(actions.save_config(self.settings, body))
            elif route == "/api/action/reset-history":
                self._send_json(actions.reset_history(self.settings, body.get("user_id", "")))
            elif route == "/api/action/reset-all-history":
                self._send_json(actions.reset_all_history(self.settings))
            elif route == "/api/action/reset-overrides":
                self._send_json(actions.reset_overrides(self.settings))
            elif route == "/api/action/clear-deadletter":
                self._send_json(actions.clear_deadletter(self.settings))
            elif route == "/api/action/redeliver-deadletter":
                self._send_json(actions.redeliver_deadletter(self.settings, body.get("key", "")))
            elif route == "/api/action/reset-usage":
                self._send_json(actions.reset_usage(self.settings))
            elif route == "/api/action/test-feishu":
                self._send_json(actions.test_feishu(self.settings, body.get("text", "")))
            elif route == "/api/action/test-ilink":
                self._send_json(actions.test_ilink(self.settings))
            elif route == "/api/action/debug-chat":
                self._send_json(actions.debug_chat(self.settings, body.get("text", "")))
            elif route == "/api/action/say":
                self._send_json(actions.say_now(self.settings, body.get("text", "")))
            elif route == "/api/devices/approve":
                self._send_json(
                    device_registry.approve_device(self.settings.state_dir, body.get("device_id", ""))
                )
            elif route == "/api/devices/remove":
                device_registry.remove_device(self.settings.state_dir, body.get("device_id", ""))
                self._send_json({"ok": True})
            elif route == "/api/bind-ticket":
                public_host = self.settings.public_host or self.settings.web_host
                self._send_json(
                    bind.issue_ticket(public_host, self.settings.report_port)
                )
            else:
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
        except actions.ActionError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except device_registry.RegistryError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except WebActionError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": f"内部错误：{type(exc).__name__}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_login(self) -> None:
        if not self.settings.web_password:
            self._send_json(
                {"error": "未配置 WEB_PASSWORD，面板已锁定"}, HTTPStatus.SERVICE_UNAVAILABLE
            )
            return
        body = self._read_body()
        if verify_login(body.get("username", ""), body.get("password", ""), self.settings):
            token = self.sessions.create()
            self._send_json(
                {"ok": True}, extra_headers={"Set-Cookie": self._session_cookie(token)}
            )
        else:
            self._send_json({"error": "用户名或密码错误"}, HTTPStatus.UNAUTHORIZED)


class _ReportHandler(BaseHTTPRequestHandler):
    """设备上报接口：独立端口、Bearer 令牌鉴权，只暴露 IP 登记这一个动作。"""

    settings: Settings

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(
        self,
        payload: dict[str, Any],
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY_BYTES:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _bearer_token(self) -> str:
        auth = self.headers.get("Authorization", "")
        if auth[:7].lower() == "bearer ":
            return auth[7:]
        return auth

    def do_GET(self) -> None:
        if _route(self.path) == "/api/device-report/ping":
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if _route(self.path) == "/api/device-bind":
            self._handle_bind()
            return
        if _route(self.path) != "/api/device-report":
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            return
        if not device_registry.verify_token(self.settings, self._bearer_token()):
            self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return
        body = self._read_body()
        remote_ip = self.client_address[0] if self.client_address else ""
        try:
            result = device_registry.report_device(
                self.settings.state_dir,
                body.get("device_id", ""),
                body.get("label", ""),
                remote_ip,
            )
            self._send_json(result)
        except device_registry.RegistryError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                {"error": f"内部错误：{type(exc).__name__}"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_bind(self) -> None:
        if not self.settings.report_token:
            self._send_json({"error": "上报接口未启用"}, HTTPStatus.SERVICE_UNAVAILABLE)
            return
        body = self._read_body()
        remote_ip = self.client_address[0] if self.client_address else ""
        try:
            result = bind.consume_ticket(
                self.settings.state_dir,
                body.get("ticket", ""),
                body.get("device_id", ""),
                body.get("label", ""),
                remote_ip,
            )
            # 仅放行成功才下发长期上报令牌；名额满/被拒不下发。
            if result.get("status") == "approved":
                result["report_token"] = self.settings.report_token
            self._send_json(result)
        except bind.BindError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
        except device_registry.RegistryError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                {"error": f"内部错误：{type(exc).__name__}"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )


@dataclass
class WebServer:
    console: ThreadingHTTPServer
    report: ThreadingHTTPServer | None
    host: str
    port: int
    _console_thread: threading.Thread | None = None
    _report_thread: threading.Thread | None = None
    _stop_event: threading.Event = field(default_factory=threading.Event)

    def start(self) -> None:
        # 控制台与设备上报接口都在后台线程服务；主线程由 serve_forever() 阻塞等待，
        # 不再二次 accept 同一监听套接字，避免多线程竞争。
        self._console_thread = threading.Thread(
            target=self.console.serve_forever, daemon=True
        )
        self._console_thread.start()
        if self.report is not None:
            self._report_thread = threading.Thread(
                target=self.report.serve_forever, daemon=True
            )
            self._report_thread.start()

    def serve_forever(self) -> None:
        self._stop_event.wait()

    def close(self) -> None:
        self._stop_event.set()
        for httpd in (self.console, self.report):
            if httpd is None:
                continue
            httpd.shutdown()
            httpd.server_close()
        for t in (self._console_thread, self._report_thread):
            if t and t.is_alive():
                t.join(timeout=2)


def _wrap_tls(httpd: ThreadingHTTPServer, cert: str, key: str) -> None:
    if not cert or not key:
        return
    cert_path, key_path = Path(cert), Path(key)
    if not cert_path.is_file() or not key_path.is_file():
        return
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)


def create_server(settings: Settings, sessions: SessionStore | None = None) -> WebServer:
    sessions = sessions or SessionStore()
    handler = type(
        "BoundHandler",
        (_Handler,),
        {"settings": settings, "sessions": sessions},
    )
    console = ThreadingHTTPServer((settings.web_host, settings.web_port), handler)
    _wrap_tls(console, settings.tls_cert, settings.tls_key)

    report: ThreadingHTTPServer | None = None
    if settings.report_token:
        report_handler = type(
            "ReportBoundHandler",
            (_ReportHandler,),
            {"settings": settings},
        )
        report = ThreadingHTTPServer(("0.0.0.0", settings.report_port), report_handler)
        _wrap_tls(report, settings.tls_cert, settings.tls_key)
    else:
        print("警告：未配置 REPORT_TOKEN，设备上报接口未启用。")

    device_registry.rebuild_allowlist(settings.state_dir)
    return WebServer(
        console=console,
        report=report,
        host=settings.web_host,
        port=console.server_address[1],
    )


def run_web(settings: Settings) -> WebServer:
    server = create_server(settings)
    scheme = "https" if settings.tls_cert else "http"
    print(f"Web 控制台已启动: {scheme}://{server.host}:{server.port}/")
    if server.report is not None:
        print(f"设备上报接口已启动: {scheme}://0.0.0.0:{settings.report_port}/api/device-report")
    if not settings.web_password:
        print("警告：未配置 WEB_PASSWORD，面板处于锁定状态，无法登录。")
    try:
        server.start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return server
