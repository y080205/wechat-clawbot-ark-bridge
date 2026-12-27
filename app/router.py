"""消息路由：默认走方舟模型，支持飞书转发和少量内置指令。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import doubao, feishu
from .config import Settings
from .store import HistoryStore

HELP_TEXT = (
    "【微信桥用法】\n"
    "直接发文字 = 豆包回答\n"
    "/fs 内容 = 转发到飞书群\n"
    "/reset = 清空当前对话上下文\n"
    "/status = 查看桥接状态\n"
    "/help = 显示本说明\n"
    "提示：微信官方通道每 24 小时最多向同一会话发 10 条消息，回复过长会被截断。"
)

_SPLIT_PATTERN = re.compile(r"(?<=[。！？!?\n])")
_TRUNCATE_SUFFIX = "……（内容过长已截断）"


@dataclass
class RouteResult:
    """路由结果：气泡文本列表，以及发送成功后才允许写入历史的对话轮次。"""

    bubbles: list[str]
    # 只有真实模型回答需要写入历史；发送成功后由桥接层一次性提交。
    history_turn: tuple[str, str] | None = None


def split_text(text: str, limit: int, max_bubbles: int) -> list[str]:
    """按句切分成若干条消息，控制气泡数量（每条气泡都占微信配额）。"""
    text = text.strip()
    if not text:
        return []
    effective_limit = max(20, limit - len(_TRUNCATE_SUFFIX))
    if len(text) <= limit:
        return [re.sub(r"\n+", " ", text).strip()]
    chunks: list[str] = []
    buf = ""
    for piece in _SPLIT_PATTERN.split(text):
        if not piece:
            continue
        if len(buf) + len(piece) > limit and buf:
            chunks.append(buf.strip())
            buf = piece
        else:
            buf += piece
        while len(buf) > limit:
            chunks.append(buf[:limit].strip())
            buf = buf[limit:]
    if buf.strip():
        chunks.append(buf.strip())
    if len(chunks) > max_bubbles:
        head = chunks[: max_bubbles - 1]
        rest = "".join(chunks[max_bubbles - 1 :])
        head.append(rest[:effective_limit].rstrip() + _TRUNCATE_SUFFIX)
        chunks = head
    return [c for c in chunks if c]


def current_time_prompt(tz_name: str) -> str:
    """每次回答前生成时间基准，避免模型凭训练数据猜日期。"""
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("Asia/Shanghai")
        tz_name = "Asia/Shanghai"
    now = datetime.now(tz)
    weekday = "一二三四五六日"[now.weekday()]
    return (
        f"当前时间：{now.isoformat(timespec='seconds')}，星期{weekday}，时区 {tz_name}。"
        "涉及日期、早晚、作息、日程或“今天/明天/上周”等相对时间时，以这个时间为基准，"
        "需要时自然调整回答，但不要每次主动报时。这里只提供时钟，不代表你掌握实时新闻、天气、"
        "股价等外部数据；没有对应工具或数据时不要编造。"
    )


class Router:
    """把微信消息分类为内置指令、飞书转发或模型对话，并组装模型请求。"""

    def __init__(self, settings: Settings, history: HistoryStore):
        self.settings = settings
        self.history = history

    async def handle_result(
        self, user_id: str, text: str, images: list[str] | None = None
    ) -> RouteResult:
        """生成回复但不提交历史，供发件箱在全部发送成功后提交。"""
        text = (text or "").strip()
        images = images or []
        if images:
            return await self._answer_with_doubao(user_id, text or "看看这张图", images=images)
        if not text:
            return RouteResult(["这条消息我没看懂，请发文字或者图片说明一下。"])

        lowered = text.lower()
        if lowered in {"帮助", "/help", "help", "?", "？"}:
            return RouteResult(split_text(HELP_TEXT, self.settings.reply_max_chars, self.settings.reply_max_bubbles))
        if lowered in {"/reset", "重置", "重开"}:
            self.history.reset(user_id)
            return RouteResult(["已清空当前会话上下文，我们重新开始。"])
        if lowered in {"/status", "状态"}:
            return RouteResult([self._status_text(user_id)])

        forward_prefixes = (self.settings.feishu_prefix, "#fs", "飞书 ")
        for prefix in forward_prefixes:
            if prefix and text.startswith(prefix):
                body = text[len(prefix) :].strip()
                if not body:
                    return RouteResult(["格式：/fs 要转发的内容"])
                return await self._forward_feishu(body)
        return await self._answer_with_doubao(user_id, text)

    async def handle(
        self, user_id: str, text: str, images: list[str] | None = None
    ) -> list[str]:
        """兼容测试和简单调用：立即提交历史；线上桥接使用 handle_result。"""
        result = await self.handle_result(user_id, text, images=images)
        if result.history_turn:
            user_text, answer = result.history_turn
            self.history.append_turn(user_id, user_text, answer)
        return result.bubbles

    async def _forward_feishu(self, body: str) -> RouteResult:
        """调用飞书 Webhook；失败时把错误转成微信可读回复。"""
        try:
            await feishu.send_text(self.settings, body)
        except feishu.FeishuError as exc:
            return RouteResult([f"转发失败：{exc}"])
        return RouteResult(["已转发到飞书。"])

    async def _answer_with_doubao(
        self, user_id: str, text: str, images: list[str] | None = None
    ) -> RouteResult:
        """组装系统提示、历史上下文和图片，调用模型并拆成微信气泡。"""
        images = images or []
        system = (
            f"{self.settings.ark_system_prompt}\n\n"
            f"称呼：叫对方「{self.settings.user_nickname}」，不要使用命令式昵称或过度敬称。\n\n"
            f"{current_time_prompt(self.settings.time_zone)}"
        )
        messages = [{"role": "system", "content": system}]
        messages += self.history.get(user_id)
        messages.append({"role": "user", "content": text})
        try:
            answer = await doubao.chat(self.settings, messages, images=images)
        except doubao.DoubaoError as exc:
            return RouteResult([f"豆包这边出错了：{exc}"])

        history_turn = None
        if not (self.settings.mock or not self.settings.ark_api_key):
            note = f"［附图片{len(images)}张］" if images else ""
            history_turn = (text + note, answer)
        bubbles = split_text(answer, self.settings.reply_max_chars, self.settings.reply_max_bubbles)
        return RouteResult(bubbles or ["（模型返回了空内容）"], history_turn)

    def _status_text(self, user_id: str) -> str:
        """生成 /status 回复，展示模型、飞书配置和当前上下文轮次。"""
        if self.settings.mock or not self.settings.ark_api_key:
            model = "本地模拟模式"
        elif self.settings.ark_vision_model != self.settings.ark_model:
            model = f"{self.settings.ark_model}（图片走 {self.settings.ark_vision_model}）"
        else:
            model = self.settings.ark_model
        feishu_state = "已配置" if self.settings.feishu_webhook else "未配置"
        turns = len(self.history.get(user_id)) // 2
        return (
            f"模型：{model}\n飞书转发：{feishu_state}\n"
            f"当前上下文：{turns} 轮\n回复上限：每条 {self.settings.reply_max_chars} 字，最多 {self.settings.reply_max_bubbles} 条"
        )
