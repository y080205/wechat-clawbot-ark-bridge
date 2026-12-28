"""长轮询主循环：先持久化消息，再推进游标，回复按发送进度续传。"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time

import httpx

from . import media as media_mod
from .config import Settings, SettingsError, get_settings
from .ilink import (
    MSG_TYPE_USER,
    TYPING_CANCEL,
    TYPING_START,
    IlinkClient,
    IlinkError,
    extract_items,
)
from .outbox import ReplyOutbox
from .router import RouteResult, Router
from .store import DedupeStore, HistoryStore, load_account, read_json, write_json

log = logging.getLogger("wechat-bridge")


def _sanitize_error(exc: Exception) -> str:
    """剥离异常文本里的 Bearer、token、secret、password、API Key，避免凭据写进日志。"""
    text = str(exc)
    text = re.sub(r"Bearer\s+\S+", "Bearer ***", text, flags=re.I)
    text = re.sub(
        r"(?i)(token|secret|password|api[_-]?key)\s*=\s*\S+", r"\1=***", text
    )
    return text[:300]


def _reload_settings(current: Settings) -> Settings:
    """每轮重读配置覆盖文件；配置非法时沿用当前值，不让主循环崩溃。"""
    try:
        return get_settings()
    except SettingsError:
        return current


async def run(settings: Settings) -> None:
    account = load_account(settings.state_dir)
    if account is None:
        raise SystemExit("还没绑定微信账号，先执行：python cli.py login")

    history = HistoryStore(settings.state_dir, settings.history_turns)
    dedupe = DedupeStore(settings.state_dir)
    outbox = ReplyOutbox(settings.state_dir)
    router = Router(settings, history)
    cursor_path = settings.state_dir / "cursor.json"
    cursor = (read_json(cursor_path, {}) or {}).get("buf", "")
    typing_tickets: dict[str, str] = {}
    heartbeat_path = settings.state_dir / "heartbeat.json"
    heartbeat_started = time.time()
    last_heartbeat = 0.0
    backoff = 1.0
    if not (settings.allow_users or ()) and not account.user_id:
        raise SystemExit("ALLOW_USER_IDS 未配置，且 account.json 没有绑定用户 ID；为避免向陌生人应答，已拒绝启动")

    async with IlinkClient(account.token, account.base_url, settings.api_timeout) as client:
        log.info("已连接 %s（bot=%s）", account.base_url, account.bot_id)
        try:
            await client.notify("start")
        except IlinkError as exc:
            log.warning("notifystart 失败（不影响收发）：%s", exc)

        while True:
            # Web 覆盖文件改动后在下一轮生效；配置非法时沿用当前设置。
            settings = _reload_settings(settings)
            router.settings = settings
            history.max_messages = max(2, settings.history_turns * 2)
            allowed_users = tuple(settings.allow_users or ()) or (account.user_id,)
            _write_heartbeat(heartbeat_path, heartbeat_started, busy=True)
            # 重启后先续传上次未完成的回复，再拉取新消息。
            await _process_outbox(client, settings, router, history, dedupe, outbox, typing_tickets)
            _write_heartbeat(heartbeat_path, heartbeat_started, busy=False)
            try:
                resp = await client.get_updates(cursor, timeout=settings.poll_timeout)
                backoff = 1.0
                if time.monotonic() - last_heartbeat >= 30:
                    if _write_heartbeat(heartbeat_path, heartbeat_started, busy=False):
                        last_heartbeat = time.monotonic()
            except IlinkError as exc:
                log.warning("拉取消息失败，%.0fs 后重试：%s", backoff, exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            except asyncio.CancelledError:
                raise

            # 只有整批消息都安全写入发件箱后才保存游标。
            queued = True
            for msg in resp.get("msgs") or []:
                try:
                    _enqueue_message(settings, allowed_users, dedupe, outbox, msg)
                except Exception:
                    queued = False
                    log.exception("消息写入发件箱失败，暂不推进游标")
                    break
            if not queued:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue

            new_cursor = resp.get("get_updates_buf")
            if isinstance(new_cursor, str) and new_cursor:
                cursor = new_cursor
                write_json(cursor_path, {"buf": cursor})
            if not (resp.get("msgs") or []):
                await asyncio.sleep(0.5)
            # 新消息在下一轮开头立即处理；失败时每轮只计一次重试。


def _write_heartbeat(path, started_at: float, *, busy: bool) -> bool:
    """记录轮询时间、主循环时间和忙碌状态；忙碌期由探针按有限宽限判断。"""
    try:
        now = time.time()
        data = {
            "last_poll_at": now if not busy else read_json(path, {}).get("last_poll_at", 0),
            "loop_at": now,
            "busy": busy,
            "busy_since": now if busy else 0,
            "service_started_at": started_at,
            "pid": os.getpid(),
        }
        write_json(path, data)
        return True
    except OSError as exc:
        log.warning("心跳写入失败：%s", exc)
        return False


def _enqueue_message(
    settings: Settings,
    allowed_users: tuple[str, ...],
    dedupe: DedupeStore,
    outbox: ReplyOutbox,
    msg: dict,
) -> None:
    """校验用户、去重和上下文 token，通过后把原始消息写入发件箱等待处理。"""
    if msg.get("message_type") != MSG_TYPE_USER:
        return
    key = outbox.key_for(msg)
    if dedupe.seen(key) or outbox.has(key):
        return
    user_id = (msg.get("from_user_id") or "").strip()
    context_token = (msg.get("context_token") or "").strip()
    if not user_id or not context_token:
        log.warning("消息 %s 缺少用户或 context_token，跳过", key)
        dedupe.mark(key)
        return
    if user_id not in allowed_users:
        log.warning("消息 %s 不在白名单，忽略", key)
        dedupe.mark(key)
        return

    outbox.enqueue(msg)
    write_json(settings.state_dir / "ctx.json", {"user_id": user_id, "token": context_token})
    content = extract_items(msg)
    log.info(
        "收到消息 key=%s 文本=%d字 图片=%d 语音=%d",
        key, len(content["text"]), len(content["images"]), len(content["voices"]),
    )


async def _prepare_reply(
    client: IlinkClient,
    settings: Settings,
    router: Router,
    typing_tickets: dict[str, str],
    msg: dict,
) -> RouteResult:
    """发送“正在输入”状态，下载解密图片，再交给路由层生成回复。"""
    user_id = (msg.get("from_user_id") or "").strip()
    context_token = (msg.get("context_token") or "").strip()
    content = extract_items(msg)
    text = content["text"]
    ticket = typing_tickets.get(user_id)
    try:
        if not ticket:
            try:
                cfg = await client.get_config(user_id, context_token)
                ticket = (cfg.get("typing_ticket") or "").strip()
                if ticket:
                    typing_tickets[user_id] = ticket
            except IlinkError as exc:
                log.debug("getconfig 失败：%s", exc)
        if ticket:
            try:
                await client.send_typing(user_id, ticket, TYPING_START)
            except IlinkError:
                typing_tickets.pop(user_id, None)

        images: list[str] = []
        notice = ""
        failed_images: list[int] = []
        # 图片最多处理前 4 张；单张失败只记录提示，不阻塞其他图片和文字回复。
        if content["images"]:
            async with httpx.AsyncClient() as http:
                for idx, item in enumerate(content["images"][:4], 1):
                    try:
                        buf = await media_mod.fetch_and_decrypt(
                            http, item["media"], settings.cdn_base,
                            aes_key=item["aes_key"], label=f"图片{idx}",
                        )
                        images.append(media_mod.to_data_url(buf))
                        log.info("图片%d 解密成功 %d KB %s", idx, len(buf) // 1024, media_mod.sniff_mime(buf))
                    except media_mod.MediaError as exc:
                        failed_images.append(idx)
                        log.warning("图片%d 处理失败：%s", idx, exc)
            if failed_images:
                failed_text = "、".join(str(i) for i in failed_images)
                notice = f"（第{failed_text}张图我没打开，可能太大或者过期了，重发一张？）"
        if content["voices"] and not text and not images:
            notice = "语音我暂时还听不了，你打字或者发图都行呀～"
        if notice and not images:
            return RouteResult([notice])
        result = await router.handle_result(user_id, text, images=images)
        if notice and result.bubbles:
            result.bubbles[0] = notice + " " + result.bubbles[0]
        return result
    finally:
        if ticket:
            try:
                await client.send_typing(user_id, ticket, TYPING_CANCEL)
            except IlinkError:
                typing_tickets.pop(user_id, None)


async def _process_outbox(
    client: IlinkClient,
    settings: Settings,
    router: Router,
    history: HistoryStore,
    dedupe: DedupeStore,
    outbox: ReplyOutbox,
    typing_tickets: dict[str, str],
) -> int:
    """串行处理发件箱；每条气泡发送成功后立即保存进度。"""
    completed = 0
    for record in outbox.items():
        key = record["key"]
        if not outbox.due(key):
            continue
        try:
            if not record.get("prepared"):
                result = await _prepare_reply(client, settings, router, typing_tickets, record["msg"])
                outbox.prepare(key, result.bubbles, result.history_turn)
                record = outbox.get(key)

            bubbles = record.get("bubbles") or []
            for index in range(int(record.get("next_index", 0)), len(bubbles)):
                client_id = outbox.client_id(key, index)
                await client.send_text(
                    record["user_id"], bubbles[index], record["context_token"], client_id=client_id
                )
                outbox.advance(key)
                log.info("消息 key=%s 已发送气泡 %d/%d", key, index + 1, len(bubbles))
                await asyncio.sleep(0.3)

            turn = record.get("history_turn")
            if turn:
                history.append_turn(record["user_id"], turn[0], turn[1])
            dedupe.mark(key)
            outbox.complete(key)
            completed += 1
            log.info("消息 key=%s 处理完成", key)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            attempts = outbox.fail(key, _sanitize_error(exc))
            log.warning("消息 key=%s 处理失败，第 %d/%d 次：%s", key, attempts, outbox.max_attempts, exc)
            if attempts >= outbox.max_attempts:
                outbox.deadletter(key)
                log.error("消息 key=%s 连续失败，已转入死信记录", key)
            # 保持单用户会话顺序，失败消息之后的任务下一轮再处理。
            break
    return completed
