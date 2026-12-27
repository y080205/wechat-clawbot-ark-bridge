"""豆包模型调用（火山方舟 Ark，OpenAI 兼容 /chat/completions）。"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import Settings
from .usage import record_usage

log = logging.getLogger("wechat-bridge.doubao")

_CONTINUE_NOTICE = "\n\n（这段似乎没写完，回复“继续”即可接着生成。）"
_CONTINUE_PROMPT = (
    "上次回答因长度限制被截断。请只输出尚未输出的后续部分，从截断点直接衔接，"
    "不要重复已经输出的内容，也不要解释续写过程。"
)
_INCOMPLETE_ENDINGS = (
    "因为", "所以", "但是", "而且", "如果", "比如", "例如", "包括", "接着", "然后",
    "其次", "最后", "一是", "二是", "三是", "以及",
    "，", "：", "；", "（", ",", ":", ";", "(",
)


def _text_content(content: Any) -> str:
    """从字符串或 OpenAI 多段消息结构中提取纯文本。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(str(part.get("text") or ""))
        return "".join(parts)
    return ""


def _text_only_messages(messages: list[dict]) -> list[dict[str, str]]:
    """把多模态消息压成纯文本副本，供续写请求使用。"""
    return [
        {"role": str(m.get("role", "")), "content": _text_content(m.get("content", ""))}
        for m in messages
    ]


class DoubaoError(RuntimeError):
    pass


_FRIENDLY = {
    401: "豆包 API 鉴权失败：ARK_API_KEY 无效或已过期，去火山方舟控制台换一个",
    403: "豆包 API 无权限：确认该 Key 已开通所选模型",
    404: "豆包 API 找不到模型：ARK_MODEL 填的接入点/模型 ID 不存在",
    429: "豆包 API 触发限流：稍后再发，或在方舟控制台提额",
}


def _thinking_param(settings: Settings, messages: list[dict[str, str]]) -> dict | None:
    """深度思考开关：默认 auto —— 短对话关掉，省时省钱；长问题保留思考。"""
    mode = (settings.ark_thinking or "auto").lower()
    if mode in {"off", "false", "0", "disabled"}:
        return {"type": "disabled"}
    if mode in {"on", "true", "1", "enabled"}:
        return {"type": "enabled"}
    last_user = next(
        (
            _text_content(m.get("content", ""))
            for m in reversed(messages)
            if m.get("role") == "user"
        ),
        "",
    )
    if len(last_user) <= settings.ark_thinking_chars:
        return {"type": "disabled"}
    return {"type": "enabled"}


def looks_incomplete(text: str) -> bool:
    """只提示明显悬空结尾，不因缺少句号就误判正常短回复。"""
    text = text.strip()
    if len(text) < 30:
        return False
    if text.count("```") % 2:
        return True
    return text.endswith(_INCOMPLETE_ENDINGS)


def join_continuation(original: str, continuation: str) -> str:
    """去掉续写开头与原文末尾的精确重叠，避免模型重复上一段。"""
    continuation = continuation.lstrip()
    limit = min(len(original), len(continuation), 500)
    for size in range(limit, 0, -1):
        if original.endswith(continuation[:size]):
            return original + continuation[size:]
    return original + continuation


def _with_continue_notice(text: str) -> str:
    return text if text.endswith(_CONTINUE_NOTICE) else text + _CONTINUE_NOTICE


async def _request_completion(
    settings: Settings,
    payload: dict,
    headers: dict[str, str],
    timeout: float,
    vision: bool,
) -> tuple[str, str | None]:
    """执行一次请求并记账，返回正文和网关给出的真实结束原因。"""
    url = f"{settings.ark_base_url}/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise DoubaoError(f"连不上豆包接口：{exc!r}") from exc

    if resp.status_code != 200:
        hint = _FRIENDLY.get(resp.status_code, "豆包接口返回异常")
        log.warning("Ark HTTP %s body=%s", resp.status_code, resp.text[:200])
        raise DoubaoError(hint)
    try:
        data = resp.json()
    except ValueError:
        log.warning("Ark 响应 JSON 解析失败，body=%s", resp.text[:200])
        raise DoubaoError("豆包返回了无法解析的 JSON") from None
    if not isinstance(data, dict):
        raise DoubaoError("豆包返回的 JSON 顶层不是对象")

    usage = data.get("usage") or {}
    pt = usage.get("prompt_tokens") or 0
    ct = usage.get("completion_tokens") or 0
    rt = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    afp = (pt + ct) * settings.ark_afp_coef / 10000
    choices = data.get("choices") or []
    finish_reason = choices[0].get("finish_reason") if choices else "无choices"
    log.info(
        "用量 in=%d out=%d 思考=%d ≈%.4f AFP finish=%s%s",
        pt, ct, rt, afp, finish_reason, "（视觉模型）" if vision else "",
    )
    try:
        record_usage(settings.state_dir, pt, ct, rt, afp)
    except OSError:
        log.exception("模型用量写入失败")

    if not choices:
        log.warning("Ark 返回空 choices，data=%s", str(data)[:200])
        raise DoubaoError("豆包返回空结果")
    message = choices[0].get("message") or {}
    content = (message.get("content") or "").strip()
    if not content:
        raise DoubaoError(f"豆包返回空内容（finish={finish_reason}）")
    return content, finish_reason


async def chat(
    settings: Settings,
    messages: list[dict],
    *,
    timeout: float = 60.0,
    images: list[str] | None = None,
) -> str:
    """调用方舟聊天接口；长度受限时自动续写一次，并处理明显悬空结尾。"""
    if settings.mock or not settings.ark_api_key:
        last = messages[-1]["content"] if messages else ""
        return f"【模拟回复】已收到：{last}\n（未配置 ARK_API_KEY，当前为本地联调模式）"

    if images:
        messages = [dict(m) for m in messages]
        last = messages[-1]
        text = last.get("content") or ""
        parts: list[dict] = [{"type": "text", "text": text}] if text else []
        parts += [{"type": "image_url", "image_url": {"url": url}} for url in images]
        last["content"] = parts

    payload = {
        "model": settings.ark_vision_model if images else settings.ark_model,
        "messages": messages,
        "temperature": settings.ark_temperature,
        "stream": False,
    }
    thinking = _thinking_param(settings, messages)
    if thinking:
        payload["thinking"] = thinking
    headers = {
        "Authorization": f"Bearer {settings.ark_api_key}",
        "Content-Type": "application/json",
    }
    answer, finish_reason = await _request_completion(
        settings, payload, headers, timeout, bool(images)
    )

    if finish_reason == "length":
        log.info("模型回答达到长度限制，自动续写一次")
        continued_messages = _text_only_messages(messages)
        continued_messages.append({"role": "assistant", "content": answer})
        continued_messages.append({"role": "user", "content": _CONTINUE_PROMPT})
        continued_payload = dict(payload)
        continued_payload["messages"] = continued_messages
        continued_payload["model"] = settings.ark_model
        try:
            continuation, finish_reason = await _request_completion(
                settings, continued_payload, headers, timeout, False
            )
            answer = join_continuation(answer, continuation)
        except DoubaoError as exc:
            # 第一次回答已经拿到，续写失败也不能把上半段丢掉。
            log.warning("自动续写失败，保留已生成内容：%s", exc)
            return _with_continue_notice(answer)

    if finish_reason == "length" or looks_incomplete(answer):
        answer = _with_continue_notice(answer)
    return answer


async def list_models(settings: Settings) -> list[dict]:
    """列出当前 Key 可用的模型，便于换模型。"""
    if not settings.ark_api_key:
        raise DoubaoError("未配置 ARK_API_KEY")
    if "/plan" in settings.ark_base_url:
        raise DoubaoError(
            "Agent Plan 专属网关不提供模型列表接口；可用文本模型见控制台「支持模型及 Harness」"
        )
    url = f"{settings.ark_base_url}/models"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            url, headers={"Authorization": f"Bearer {settings.ark_api_key}"}
        )
    if resp.status_code != 200:
        raise DoubaoError(f"获取模型列表失败 HTTP {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise DoubaoError(f"模型列表返回了无法解析的 JSON：{resp.text[:200]}") from exc
    if not isinstance(data, dict):
        raise DoubaoError("模型列表返回的 JSON 顶层不是对象")
    return data.get("data") or []
