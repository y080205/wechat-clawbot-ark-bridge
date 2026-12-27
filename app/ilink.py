"""iLink 协议客户端 —— 微信 ClawBot 官方通道。

端点与报文格式对齐微信官方通道插件 openclaw-weixin 3.3.4 的实现：
    POST /ilink/bot/get_bot_qrcode?bot_type=3   获取绑定二维码
    GET  /ilink/bot/get_qrcode_status?qrcode=.. 长轮询扫码结果
    POST /ilink/bot/getupdates                  长轮询接收消息
    POST /ilink/bot/sendmessage                 发送消息
    POST /ilink/bot/getconfig                   取 typing_ticket
    POST /ilink/bot/sendtyping                  “对方正在输入”
    POST /ilink/bot/msg/notifystart|notifystop  上/下线通知

鉴权头：AuthorizationType: ilink_bot_token + Authorization: Bearer <bot_token>
"""
from __future__ import annotations

import base64
import secrets
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://ilinkai.weixin.qq.com"
DEFAULT_BOT_TYPE = "3"
# 微信侧会读取该字段做通道版本识别，保持与官方通道插件一致的版本号最稳妥
CHANNEL_VERSION = "3.3.4"
BOT_AGENT = "wechat-bridge"

# api/types.js 中的枚举
MSG_TYPE_USER = 1
MSG_TYPE_BOT = 2
ITEM_TEXT = 1
ITEM_IMAGE = 2
ITEM_VOICE = 3
STATE_FINISH = 2
TYPING_START = 1
TYPING_CANCEL = 2


class IlinkError(RuntimeError):
    """iLink 接口返回 ret != 0 或 HTTP 异常。"""


def base_info() -> dict[str, str]:
    """通道基础信息：版本号和客户端标识，随大多数 iLink 报文上报。"""
    return {"channel_version": CHANNEL_VERSION, "bot_agent": BOT_AGENT}


def _wechat_uin() -> str:
    """X-WECHAT-UIN：随机 uint32 的十进制字符串再做 base64。"""
    return base64.b64encode(str(secrets.randbelow(2**32)).encode()).decode()


def _protocol_error(resp: dict[str, Any], endpoint: str) -> str | None:
    ret = resp.get("ret")
    errcode = resp.get("errcode")
    if ret not in (0, None) or errcode not in (0, None):
        detail = resp.get("errmsg") or "context_token 可能已过期，等用户再发一条消息即可刷新"
        return f"{endpoint} ret={ret} errcode={errcode} errmsg={detail}"
    return None


def build_headers(token: str = "") -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "X-WECHAT-UIN": _wechat_uin(),
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


class IlinkClient:
    """异步 iLink HTTP 客户端；连接在 `async with` 内复用，退出时关闭。"""

    def __init__(
        self,
        token: str = "",
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 15.0,
    ):
        self.token = token
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "IlinkClient":
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, read=self.timeout + 15))
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("IlinkClient 需在 async with 中使用")
        return self._client

    # ------------------------------------------------------------------ 传输
    async def _post(
        self,
        endpoint: str,
        body: dict[str, Any],
        *,
        timeout: float | None = None,
        with_base_info: bool = True,
        auth: bool = True,
    ) -> dict[str, Any]:
        payload = dict(body)
        if with_base_info:
            payload["base_info"] = base_info()
        url = self.base_url + endpoint
        try:
            resp = await self.client.post(
                url,
                content=_dumps(payload),
                headers=build_headers(self.token if auth else ""),
                timeout=timeout or self.timeout,
            )
        except httpx.HTTPError as exc:
            raise IlinkError(f"{endpoint} 网络错误: {exc!r}") from exc
        if resp.status_code != 200:
            raise IlinkError(f"{endpoint} HTTP {resp.status_code}: {resp.text[:200]}")
        return _parse(endpoint, resp.text)

    async def _get(self, endpoint: str, *, timeout: float | None = None) -> dict[str, Any]:
        url = self.base_url + endpoint
        try:
            resp = await self.client.get(
                url, headers=build_headers(self.token), timeout=timeout or self.timeout
            )
        except httpx.HTTPError as exc:
            raise IlinkError(f"{endpoint} 网络错误: {exc!r}") from exc
        if resp.status_code != 200:
            raise IlinkError(f"{endpoint} HTTP {resp.status_code}: {resp.text[:200]}")
        return _parse(endpoint, resp.text)

    # ------------------------------------------------------------------ 登录
    async def get_bot_qrcode(self, bot_type: str = DEFAULT_BOT_TYPE) -> dict[str, Any]:
        return await self._post(
            f"ilink/bot/get_bot_qrcode?bot_type={bot_type}",
            {"local_token_list": []},
            with_base_info=False,
            auth=False,
        )

    async def get_qrcode_status(
        self, qrcode: str, verify_code: str = "", timeout: float = 35.0
    ) -> dict[str, Any]:
        endpoint = f"ilink/bot/get_qrcode_status?qrcode={qrcode}"
        if verify_code:
            endpoint += f"&verify_code={verify_code}"
        return await self._get(endpoint, timeout=timeout)

    # ------------------------------------------------------------------ 消息
    async def get_updates(
        self, cursor: str = "", timeout: float = 35.0
    ) -> dict[str, Any]:
        resp = await self._post(
            "ilink/bot/getupdates",
            {"get_updates_buf": cursor or ""},
            timeout=timeout + 10,
        )
        error = _protocol_error(resp, "getupdates")
        if error:
            raise IlinkError(error)
        if not isinstance(resp.get("msgs", []), list):
            raise IlinkError("getupdates 返回的 msgs 不是列表")
        return resp

    async def send_text(
        self,
        to_user_id: str,
        text: str,
        context_token: str = "",
        run_id: str = "",
        client_id: str = "",
    ) -> None:
        if not context_token:
            raise IlinkError("缺少 context_token，微信会静默丢消息，已拒绝发送")
        msg = {
            "from_user_id": "",
            "to_user_id": to_user_id,
            "client_id": client_id or f"wechat-bridge-{secrets.token_hex(8)}",
            "message_type": MSG_TYPE_BOT,
            "message_state": STATE_FINISH,
            "item_list": [{"type": ITEM_TEXT, "text_item": {"text": text}}],
            "context_token": context_token,
        }
        if run_id:
            msg["run_id"] = run_id
        resp = await self._post("ilink/bot/sendmessage", {"msg": msg})
        if not resp:
            raise IlinkError("sendmessage 返回空响应，无法确认消息已送达")
        error = _protocol_error(resp, "sendmessage")
        if error:
            raise IlinkError(error)

    async def get_config(self, ilink_user_id: str, context_token: str) -> dict[str, Any]:
        return await self._post(
            "ilink/bot/getconfig",
            {"ilink_user_id": ilink_user_id, "context_token": context_token},
            timeout=10,
        )

    async def send_typing(
        self, ilink_user_id: str, typing_ticket: str, status: int = TYPING_START
    ) -> None:
        await self._post(
            "ilink/bot/sendtyping",
            {
                "ilink_user_id": ilink_user_id,
                "typing_ticket": typing_ticket,
                "status": status,
            },
            timeout=10,
        )

    async def notify(self, action: str) -> dict[str, Any]:
        if action not in {"start", "stop"}:
            raise ValueError("action 只能是 start 或 stop")
        return await self._post(f"ilink/bot/msg/notify{action}", {}, timeout=10)


def _dumps(data: dict[str, Any]) -> str:
    import json

    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _parse(endpoint: str, text: str) -> dict[str, Any]:
    import json

    try:
        data = json.loads(text or "{}")
    except json.JSONDecodeError as exc:
        raise IlinkError(f"{endpoint} 返回非 JSON: {text[:200]}") from exc
    if not isinstance(data, dict):
        raise IlinkError(f"{endpoint} 返回的 JSON 顶层不是对象")
    return data


def extract_items(msg: dict[str, Any]) -> dict[str, Any]:
    """把一条消息拆成文本、图片、语音三部分。"""
    texts: list[str] = []
    images: list[dict[str, Any]] = []
    voices: list[dict[str, Any]] = []
    for item in msg.get("item_list") or []:
        kind = item.get("type")
        if kind == ITEM_TEXT:
            text = (item.get("text_item") or {}).get("text") or ""
            if text:
                texts.append(text)
        elif kind == ITEM_IMAGE:
            img = item.get("image_item") or {}
            media = img.get("media") or {}
            # image_item.aeskey 是 hex，media.aes_key 是 base64，官方优先用前者
            aes_hex = (img.get("aeskey") or "").strip()
            aes_key = ""
            if aes_hex:
                try:
                    aes_key = base64.b64encode(bytes.fromhex(aes_hex)).decode()
                except ValueError:
                    aes_key = ""
            if not aes_key:
                aes_key = (media.get("aes_key") or "").strip()
            if media:
                images.append({"media": media, "aes_key": aes_key})
        elif kind == ITEM_VOICE:
            voice = item.get("voice_item") or {}
            media = voice.get("media") or {}
            if media:
                voices.append({"media": media, "aes_key": (media.get("aes_key") or "").strip()})
    return {"text": "\n".join(texts).strip(), "images": images, "voices": voices}


def extract_text(msg: dict[str, Any]) -> str:
    """从 item_list 里取文本；非文本消息返回空串。"""
    parts: list[str] = []
    for item in msg.get("item_list") or []:
        if item.get("type") == ITEM_TEXT:
            text = (item.get("text_item") or {}).get("text") or ""
            if text:
                parts.append(text)
    return "\n".join(parts).strip()
