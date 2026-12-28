"""扫码绑定票据：20 秒一次性临时凭证，配合 Web 控制台生成的二维码使用。

安全边界：
- 票据只在进程内存保存，重启即失效；20 秒未使用自动清理。
- 票据一次性消费：绑定成功或校验失败后立即作废，不可复用。
- 二维码内只携带票据与对外地址，不携带长期上报令牌；令牌在绑定成功后
  通过加密连接（HTTPS）随绑定响应下发给 App。
- 生成票据必须经过 Web 登录会话鉴权；绑定接口凭票据本身鉴权。
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any

import segno

from . import device_registry

TICKET_TTL_SECONDS = 20

_LOCK = threading.Lock()
_tickets: dict[str, dict[str, Any]] = {}


class BindError(RuntimeError):
    """绑定业务错误；消息不包含凭据。"""


def _purge(now: float) -> None:
    expired = [t for t, v in _tickets.items() if now - v["created"] > TICKET_TTL_SECONDS]
    for t in expired:
        _tickets.pop(t, None)


def _payload(ticket: str, host: str, report_port: int) -> str:
    import json

    return json.dumps(
        {"v": 1, "host": host, "rp": report_port, "t": ticket},
        separators=(",", ":"),
    )


def issue_ticket(public_host: str, report_port: int) -> dict[str, Any]:
    """生成一张一次性绑定票据，并返回二维码 data URI。"""
    now = time.time()
    with _LOCK:
        _purge(now)
        ticket = secrets.token_urlsafe(24)
        _tickets[ticket] = {
            "created": now,
            "used": False,
            "host": public_host,
            "report_port": report_port,
        }
    payload = _payload(ticket, public_host, report_port)
    qr = segno.make(payload, error="m")
    return {
        "ticket": ticket,
        "expires_in": TICKET_TTL_SECONDS,
        "host": public_host,
        "report_port": report_port,
        "qr_svg": qr.svg_data_uri(scale=8, border=2),
    }


def consume_ticket(
    state_dir: Any,
    ticket: str,
    device_id: str,
    label: str,
    remote_ip: str,
) -> dict[str, Any]:
    """校验并消费票据；通过后登记设备并返回绑定下发配置。"""
    now = time.time()
    ticket = (ticket or "").strip()
    with _LOCK:
        _purge(now)
        entry = _tickets.get(ticket)
        if entry is None:
            raise BindError("绑定码无效或已过期，请在控制台刷新后重试")
        if entry["used"]:
            raise BindError("绑定码已被使用，请刷新后重试")
        # 一次性：先作废，后续登记成功与否都不复活。
        entry["used"] = True

    result = device_registry.register_approved_device(
        state_dir, device_id, label, remote_ip
    )
    result["host"] = entry["host"]
    result["report_port"] = entry["report_port"]
    return result
