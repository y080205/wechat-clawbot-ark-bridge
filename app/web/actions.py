"""Web 控制台写操作：历史清理、用量重置、飞书/网关测试、调试对话等。

所有动作都要求已经通过 Web 认证；异步调用在 HTTP 工作线程内用
``asyncio.run`` 桥接。操作结果写入审计日志，但不记录任何凭据或消息原文。
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from .. import doubao, feishu
from ..config import Settings, save_overrides
from ..ilink import IlinkClient, IlinkError
from ..outbox import ReplyOutbox
from ..store import HistoryStore, load_account, read_json, write_json
from ..usage import load_usage
from . import overviews
from .overviews import audit_all, mask_id


class ActionError(RuntimeError):
    """面向 Web 端返回的业务错误；消息不包含凭据。"""


def _run_async(coro) -> Any:
    return asyncio.run(coro)


def _audit(settings: Settings, action: str, ok: bool, detail: str = "") -> None:
    record = {
        "ts": time.time(),
        "action": action,
        "ok": ok,
        "detail": detail[:120],
    }
    try:
        with open(settings.state_dir / "web_audit.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- 配置视图

# 凭据类字段：只返回是否已配置和掩码，不回显明文。
_SECRET_FIELDS = frozenset({
    "ARK_API_KEY", "FEISHU_WEBHOOK", "FEISHU_SECRET",
})


def _mask_secret(value: str) -> dict[str, Any]:
    if not value:
        return {"configured": False, "masked": ""}
    tail = value[-4:] if len(value) > 4 else "••••"
    return {"configured": True, "masked": f"••••{tail}"}


def config_view(settings: Settings) -> dict[str, Any]:
    """返回脱敏后的当前配置，供配置页展示。"""
    overrides = read_json(settings.state_dir / "web_overrides.json", {}) or {}
    return {
        "non_secret": {
            "ARK_BASE_URL": settings.ark_base_url,
            "ARK_MODEL": settings.ark_model,
            "ARK_VISION_MODEL": settings.ark_vision_model,
            "ARK_TEMPERATURE": settings.ark_temperature,
            "ARK_THINKING": settings.ark_thinking,
            "ARK_THINKING_CHARS": settings.ark_thinking_chars,
            "ARK_AFP_COEF": settings.ark_afp_coef,
            "HISTORY_TURNS": settings.history_turns,
            "REPLY_MAX_CHARS": settings.reply_max_chars,
            "REPLY_MAX_BUBBLES": settings.reply_max_bubbles,
            "TIME_ZONE": settings.time_zone,
            "USER_NICKNAME": settings.user_nickname,
            "FEISHU_PREFIX": settings.feishu_prefix,
            "MOCK": settings.mock,
            "ALLOW_USER_IDS": ",".join(settings.allow_users),
        },
        "secrets": {
            "ARK_API_KEY": _mask_secret(settings.ark_api_key),
            "FEISHU_WEBHOOK": _mask_secret(settings.feishu_webhook),
            "FEISHU_SECRET": _mask_secret(settings.feishu_secret),
        },
        "override_keys": sorted(overrides.keys()) if isinstance(overrides, dict) else [],
    }


def reset_overrides(settings: Settings) -> dict[str, Any]:
    """清空 Web 覆盖文件，让所有配置回退到 .env 基线；可重新保存覆盖。"""
    write_json(settings.state_dir / "web_overrides.json", {})
    _audit(settings, "reset_overrides", True)
    return config_view(settings)


def save_config(settings: Settings, updates: dict[str, str]) -> dict[str, Any]:
    """保存 Web 修改到覆盖文件；凭据字段留空表示不改动。

    非敏感字段直接写入；敏感字段只有在传入非空新值时才覆盖。
    """
    clean: dict[str, str] = {}
    for key, value in updates.items():
        if key in _SECRET_FIELDS:
            # 空值 = 不修改；前端不回传旧明文。
            if (value or "").strip():
                clean[key] = value.strip()
        else:
            clean[key] = (value or "").strip()
    save_overrides(settings.state_dir, clean)
    _audit(settings, "save_config", True, f"keys={','.join(sorted(clean.keys()))}")
    return config_view(settings)


# ---------------------------------------------------------------- 历史与会话

def reset_history(settings: Settings, user_id: str) -> dict[str, Any]:
    user_id = (user_id or "").strip()
    if not user_id:
        raise ActionError("缺少用户 ID")
    store = HistoryStore(settings.state_dir, settings.history_turns)
    store.reset(user_id)
    _audit(settings, "reset_history", True, f"user={mask_id(user_id)}")
    return {"ok": True, "user_id": mask_id(user_id)}


def reset_all_history(settings: Settings) -> dict[str, Any]:
    """清空全部会话上下文；返回被清空的会话数量。"""
    history = read_json(settings.state_dir / "history.json", {}) or {}
    count = len(history) if isinstance(history, dict) else 0
    write_json(settings.state_dir / "history.json", {})
    _audit(settings, "reset_all_history", True, f"sessions={count}")
    return {"ok": True, "sessions": count}


def list_history(settings: Settings) -> list[dict[str, Any]]:
    history = read_json(settings.state_dir / "history.json", {}) or {}
    if not isinstance(history, dict):
        return []
    result: list[dict[str, Any]] = []
    for user_id, messages in history.items():
        if isinstance(messages, list):
            result.append(
                {
                    "user_id": str(user_id),
                    "masked": mask_id(str(user_id)),
                    "turns": len(messages) // 2,
                    "messages": len(messages),
                }
            )
    result.sort(key=lambda x: x["messages"], reverse=True)
    return result


def history_detail(settings: Settings, user_id: str) -> dict[str, Any]:
    """返回单个会话的上下文原文（已在 L1 边界内开放），不返回其他会话。"""
    history = read_json(settings.state_dir / "history.json", {}) or {}
    if not isinstance(history, dict):
        raise ActionError("历史数据异常")
    raw = (user_id or "").strip()
    if raw not in history:
        raise ActionError("会话不存在或已清空")
    messages = [
        {"role": str(m.get("role", "")), "content": str(m.get("content", ""))}
        for m in history[raw] if isinstance(m, dict)
    ]
    return {
        "user_id": mask_id(raw),
        "turns": len(messages) // 2,
        "messages": messages,
    }


# ---------------------------------------------------------------- 发件箱 / 用量

def clear_deadletter(settings: Settings) -> dict[str, Any]:
    write_json(settings.state_dir / "outbox_deadletter.json", [])
    _audit(settings, "clear_deadletter", True)
    return {"ok": True}


def redeliver_deadletter(settings: Settings, key: str) -> dict[str, Any]:
    """把指定死信重新加入发件箱投递（L2，会真实重发消息，需二次确认）。"""
    key = (key or "").strip()
    if not key:
        raise ActionError("缺少死信 key")
    outbox = ReplyOutbox(settings.state_dir)
    try:
        result = outbox.redeliver(key)
    except KeyError as exc:
        raise ActionError("死信不存在或载荷已丢失，无法重投") from exc
    _audit(settings, "redeliver_deadletter", True, f"user={mask_id(result['user_id'])}")
    return {
        "ok": True,
        "message": "已重新加入发件箱，将在下一轮投递",
        "bubbles_total": int(result["bubbles_total"]),
    }


def export_bundle(settings: Settings) -> dict[str, Any]:
    """脱敏打包：状态快照、系统快照、全量审计、日志尾部；不含凭据与 token 明文。"""
    return {
        "exported_at": time.time(),
        "status": overviews.status_payload(settings),
        "system": overviews.system_payload(settings, ""),
        "audit": audit_all(settings.state_dir),
        "logs": {"bridge": overviews.read_log_tail(settings.state_dir, 300)},
    }


def reset_usage(settings: Settings) -> dict[str, Any]:
    zero = {
        "calls": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "afp": 0.0,
        "updated_at": 0.0,
    }
    write_json(settings.state_dir / "usage.json", zero)
    _audit(settings, "reset_usage", True)
    return {"ok": True, "usage": zero}


# ---------------------------------------------------------------- 外部调用

def test_feishu(settings: Settings, text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ActionError("缺少测试内容")
    try:
        _run_async(feishu.send_text(settings, text))
    except feishu.FeishuError as exc:
        _audit(settings, "test_feishu", False, str(exc))
        raise ActionError(str(exc)) from exc
    _audit(settings, "test_feishu", True)
    return {"ok": True, "message": "已发送到飞书"}


def test_ilink(settings: Settings) -> dict[str, Any]:
    account = load_account(settings.state_dir)
    if account is None:
        raise ActionError("尚未绑定微信账号")
    try:
        async def _probe() -> None:
            async with IlinkClient(account.token, account.base_url, settings.api_timeout) as client:
                await client.get_bot_qrcode()
        _run_async(_probe())
    except IlinkError as exc:
        _audit(settings, "test_ilink", False, str(exc))
        raise ActionError(str(exc)) from exc
    _audit(settings, "test_ilink", True)
    return {"ok": True, "message": "iLink 网关可达"}


def debug_chat(settings: Settings, text: str) -> dict[str, Any]:
    """Web 内调试对话：不读取、不写入微信历史，仅调用模型并返回结果。"""
    text = (text or "").strip()
    if not text:
        raise ActionError("缺少对话内容")
    messages = [{"role": "user", "content": text}]
    try:
        answer = _run_async(doubao.chat(settings, messages))
    except doubao.DoubaoError as exc:
        _audit(settings, "debug_chat", False, str(exc))
        raise ActionError(str(exc)) from exc
    usage = load_usage(settings.state_dir)
    _audit(settings, "debug_chat", True, f"chars={len(answer)}")
    return {"ok": True, "answer": answer, "usage": usage}


def list_models(settings: Settings) -> dict[str, Any]:
    try:
        items = _run_async(doubao.list_models(settings))
    except doubao.DoubaoError as exc:
        raise ActionError(str(exc)) from exc
    return {"models": [m.get("id", "") for m in items if isinstance(m, dict)]}


def say_now(settings: Settings, text: str) -> dict[str, Any]:
    """复用最近一条消息的 context_token 主动发一条到微信。"""
    text = (text or "").strip()
    if not text:
        raise ActionError("缺少发送内容")
    account = load_account(settings.state_dir)
    if account is None:
        raise ActionError("尚未绑定微信账号")
    ctx = read_json(settings.state_dir / "ctx.json", {}) or {}
    user_id = (ctx.get("user_id") or account.user_id or "").strip()
    token = (ctx.get("token") or "").strip()
    if not user_id or not token:
        raise ActionError("没有可用的 context_token：需要对方先在微信里发一条消息")

    async def _send() -> None:
        async with IlinkClient(account.token, account.base_url, settings.api_timeout) as client:
            await client.send_text(user_id, text, token)

    try:
        _run_async(_send())
    except IlinkError as exc:
        _audit(settings, "say_now", False, str(exc))
        raise ActionError(str(exc)) from exc
    _audit(settings, "say_now", True, f"user={mask_id(user_id)}")
    return {"ok": True, "message": "已发送"}


def export_audit(settings: Settings) -> dict[str, Any]:
    """全量 Web 审计记录导出（只读，不含凭据与消息原文）。"""
    return {"items": audit_all(settings.state_dir)}
