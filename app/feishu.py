"""飞书自定义群机器人：把微信消息转发到飞书群。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time

import httpx

from .config import Settings


class FeishuError(RuntimeError):
    pass


def sign(secret: str, timestamp: str) -> str:
    """飞书自定义机器人签名：以 "{timestamp}\n{secret}" 为密钥对空串做 HMAC-SHA256。"""
    string_to_sign = f"{timestamp}\n{secret}".encode()
    digest = hmac.new(string_to_sign, b"", digestmod=hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


async def send_text(settings: Settings, text: str, *, timeout: float = 10.0) -> None:
    if not settings.feishu_webhook:
        raise FeishuError("未配置 FEISHU_WEBHOOK，飞书转发不可用")

    payload: dict[str, object] = {"msg_type": "text", "content": {"text": text}}
    if settings.feishu_secret:
        ts = str(int(time.time()))
        payload["timestamp"] = ts
        payload["sign"] = sign(settings.feishu_secret, ts)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(settings.feishu_webhook, json=payload)
    except httpx.HTTPError as exc:
        raise FeishuError(f"连不上飞书：{exc!r}") from exc

    if resp.status_code != 200:
        raise FeishuError(f"飞书返回 HTTP {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise FeishuError(f"飞书返回了无法解析的 JSON：{resp.text[:200]}") from exc
    if not isinstance(data, dict):
        raise FeishuError("飞书返回的 JSON 顶层不是对象")
    if "code" not in data and "StatusCode" not in data:
        raise FeishuError("飞书响应缺少 code/StatusCode，无法确认转发结果")
    code = data.get("code", data.get("StatusCode"))
    if code not in (0, None):
        raise FeishuError(f"飞书返回错误 code={code} msg={data.get('msg')}")
