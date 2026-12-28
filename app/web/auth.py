"""Web 控制台认证：用户名密码校验 + 内存会话 Cookie。

说明：
- 面板自身的用户名/密码来自环境变量 ``WEB_USER`` / ``WEB_PASSWORD``，
  不走 Web 覆盖文件，避免在 Web 上把自己锁死。
- 会话只保存在内存，服务重启后需要重新登录；不落地会话票据。
- 未配置 ``WEB_PASSWORD`` 时，面板拒绝登录，避免默认空密码对外开放。
"""
from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass

SESSION_TTL_SECONDS = 12 * 60 * 60  # 12 小时
COOKIE_NAME = "web_session"


@dataclass
class Session:
    token: str
    expires_at: float


class SessionStore:
    """线程安全的内存会话表。"""

    def __init__(self, ttl: int = SESSION_TTL_SECONDS) -> None:
        self._ttl = ttl
        self._sessions: dict[str, float] = {}
        self._lock = threading.Lock()

    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = time.time() + self._ttl
        return token

    def is_valid(self, token: str | None) -> bool:
        if not token:
            return False
        now = time.time()
        with self._lock:
            expires = self._sessions.get(token)
            if expires is None:
                return False
            if expires < now:
                self._sessions.pop(token, None)
                return False
            return True

    def destroy(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            self._sessions.pop(token, None)

    def purge_expired(self) -> None:
        now = time.time()
        with self._lock:
            expired = [t for t, exp in self._sessions.items() if exp < now]
            for t in expired:
                self._sessions.pop(t, None)


def parse_cookies(header: str | None) -> dict[str, str]:
    """把 Cookie 头解析成字典；忽略非法片段。"""
    cookies: dict[str, str] = {}
    if not header:
        return cookies
    for part in header.split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            cookies[key.strip()] = value.strip()
    return cookies


def verify_login(username: str, password: str, settings) -> bool:
    """校验用户名和密码；密码为空时一律拒绝。"""
    if not settings.web_password:
        return False
    user_ok = hmac.compare_digest(username or "", settings.web_user)
    pass_ok = hmac.compare_digest(password or "", settings.web_password)
    return user_ok and pass_ok
