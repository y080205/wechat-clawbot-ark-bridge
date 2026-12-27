"""桥接核心单元测试：协议报文、上下文历史、发件箱续传、媒体解密与告警状态机。"""
import asyncio
import base64
import json

import pytest

from app import feishu, ilink
from app.config import Settings
from app.router import Router, split_text
from app.store import HistoryStore


def make_settings(tmp_path, **overrides) -> Settings:
    """构造测试用 Settings；默认走 mock 模型，避免真实调用外部 API。"""
    base = dict(
        ark_api_key="",
        ark_base_url="https://ark.cn-beijing.volces.com/api/v3",
        ark_model="doubao-seed-1-6-250615",
        ark_vision_model="doubao-seed-1-6-vision-250815",
        cdn_base="https://novac2c.cdn.weixin.qq.com/c2c",
        ark_system_prompt="test",
        user_nickname="用户",
        ark_temperature=0.6,
        ark_thinking="auto",
        ark_thinking_chars=200,
        ark_afp_coef=2.0,
        feishu_webhook="",
        feishu_secret="",
        feishu_prefix="/fs",
        state_dir=tmp_path,
        history_turns=3,
        reply_max_chars=60,
        reply_max_bubbles=2,
        poll_timeout=5,
        api_timeout=5,
        ark_timeout=60.0,
        time_zone="Asia/Shanghai",
        mock=True,
        allow_users=(),
    )
    base.update(overrides)
    return Settings(**base)


def test_headers_contain_required_fields():
    headers = ilink.build_headers("tok123")
    assert headers["Authorization"] == "Bearer tok123"
    assert headers["AuthorizationType"] == "ilink_bot_token"
    # X-WECHAT-UIN 必须是「十进制数字串」的 base64
    decoded = base64.b64decode(headers["X-WECHAT-UIN"]).decode()
    assert decoded.isdigit()


def test_split_text_limits_bubbles_and_length():
    text = "第一句。" * 30
    chunks = split_text(text, limit=40, max_bubbles=2)
    assert len(chunks) == 2
    assert all(len(c) <= 60 for c in chunks)
    assert chunks[-1].endswith("（内容过长已截断）")


def test_split_text_empty():
    assert split_text("   ", 10, 2) == []


def test_feishu_sign_is_stable_and_base64():
    sig_a = feishu.sign("secret", "1700000000")
    sig_b = feishu.sign("secret", "1700000000")
    assert sig_a == sig_b
    assert len(base64.b64decode(sig_a)) == 32


def test_extract_text_from_item_list():
    msg = {
        "item_list": [
            {"type": 1, "text_item": {"text": "你好"}},
            {"type": 2, "image_item": {}},
        ]
    }
    assert ilink.extract_text(msg) == "你好"


def test_router_mock_reply_and_history(tmp_path):
    settings = make_settings(tmp_path)
    history = HistoryStore(tmp_path, settings.history_turns)
    router = Router(settings, history)

    out = asyncio.run(router.handle("user-a", "你好"))
    assert out and "模拟回复" in out[0]
    # 模拟回复不得写入上下文，否则真实模型会照着模板续写
    assert history.get("user-a") == []

    asyncio.run(router.handle("user-a", "/reset"))
    assert history.get("user-a") == []


def test_history_filters_polluted_mock_entries(tmp_path):
    history = HistoryStore(tmp_path, 3)
    history.append("u", "user", "哈喽")
    history.append("u", "assistant", "【模拟回复】已收到：哈喽")
    assert [m["role"] for m in history.get("u")] == ["user"]


def test_router_feishu_prefix_without_webhook(tmp_path):
    settings = make_settings(tmp_path)
    router = Router(settings, HistoryStore(tmp_path, 3))
    out = asyncio.run(router.handle("u", "/fs 今晚开会"))
    assert "转发失败" in out[0]
    assert "FEISHU_WEBHOOK" in out[0]


def test_router_help_and_status(tmp_path):
    settings = make_settings(tmp_path)
    router = Router(settings, HistoryStore(tmp_path, 3))
    assert "微信桥用法" in asyncio.run(router.handle("u", "/help"))[0]
    assert "本地模拟模式" in asyncio.run(router.handle("u", "/status"))[0]


def test_send_text_requires_context_token():
    client = ilink.IlinkClient(token="t")
    with pytest.raises(ilink.IlinkError):
        asyncio.run(client.send_text("u", "hi", context_token=""))


def test_aes_ecb_nist_vector():
    from app import aes_ecb
    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    ct = bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")
    assert aes_ecb.decrypt_raw(key, ct).hex() == "00112233445566778899aabbccddeeff"


def test_parse_aes_key_both_encodings():
    from app import media
    raw = bytes(range(16))
    assert media.parse_aes_key(base64.b64encode(raw).decode()) == raw
    hexed = base64.b64encode(raw.hex().encode()).decode()
    assert media.parse_aes_key(hexed) == raw


def test_extract_items_separates_image_and_text():
    msg = {
        "item_list": [
            {"type": ilink.ITEM_IMAGE, "image_item": {"aeskey": "00" * 16,
             "media": {"encrypt_query_param": "abc", "aes_key": ""}}},
            {"type": ilink.ITEM_TEXT, "text_item": {"text": "这题咋做"}},
            {"type": ilink.ITEM_VOICE, "voice_item": {"media": {"aes_key": "k"}}},
        ]
    }
    got = ilink.extract_items(msg)
    assert got["text"] == "这题咋做"
    assert len(got["images"]) == 1 and len(got["voices"]) == 1
    # hex 形式的 aeskey 要转成 base64(16 字节)
    assert base64.b64decode(got["images"][0]["aes_key"]) == bytes(16)


def test_history_append_turn_is_idempotent(tmp_path):
    history = HistoryStore(tmp_path, 3)
    history.append_turn("u", "问", "答")
    history.append_turn("u", "问", "答")
    assert history.get("u") == [
        {"role": "user", "content": "问"},
        {"role": "assistant", "content": "答"},
    ]


def test_router_injects_current_time(tmp_path, monkeypatch):
    from app import doubao

    captured = {}

    async def fake_chat(settings, messages, images=None):
        captured["messages"] = messages
        return "好"

    monkeypatch.setattr(doubao, "chat", fake_chat)
    router = Router(make_settings(tmp_path), HistoryStore(tmp_path, 3))
    assert asyncio.run(router.handle("u", "现在适合学习吗")) == ["好"]
    system = captured["messages"][0]["content"]
    assert "当前时间：" in system
    assert "Asia/Shanghai" in system
    assert "星期" in system
    assert "不代表你掌握实时新闻" in system


def test_get_updates_rejects_protocol_error():
    async def run():
        client = ilink.IlinkClient(token="t")

        async def fake_post(*args, **kwargs):
            return {"ret": -2, "errmsg": "bad"}

        client._post = fake_post
        with pytest.raises(ilink.IlinkError, match="ret=-2"):
            await client.get_updates("cursor")

    asyncio.run(run())


def test_get_updates_does_not_mask_timeout_as_success():
    async def run():
        client = ilink.IlinkClient(token="t")

        async def fake_post(*args, **kwargs):
            raise ilink.IlinkError("getupdates 网络错误: ReadTimeout")

        client._post = fake_post
        with pytest.raises(ilink.IlinkError, match="ReadTimeout"):
            await client.get_updates("cursor")

    asyncio.run(run())


def test_parse_ban_times_includes_restore_and_latest(tmp_path):
    from app.report_utils import parse_ban_times

    (tmp_path / "fail2ban.log").write_text(
        "2026-12-27 01:00:00,000 fail2ban.actions NOTICE [sshd] Ban 1.2.3.4\n"
        "2026-12-27 01:02:00,000 fail2ban.actions NOTICE [sshd] Restore Ban 1.2.3.4\n"
        "2026-12-27 01:01:00,000 fail2ban.actions NOTICE [sshd] Ban 5.6.7.8\n",
        encoding="utf-8",
    )
    assert parse_ban_times(tmp_path) == {
        "1.2.3.4": "2026-12-27 01:02:00",
        "5.6.7.8": "2026-12-27 01:01:00",
    }


def test_poll_cycle_processes_outbox_only_once(tmp_path, monkeypatch):
    from app import bot
    from app.store import Account, save_account

    save_account(tmp_path, Account({"bot_token": "t", "ilink_user_id": "u"}))
    calls = []
    polls = []

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def notify(self, action): return {}
        async def get_updates(self, cursor, timeout):
            polls.append(cursor)
            if len(polls) == 1:
                return {"msgs": [], "get_updates_buf": "next"}
            raise asyncio.CancelledError

    async def fake_process(*args):
        calls.append(1)
        return 0

    monkeypatch.setattr(bot, "IlinkClient", FakeClient)
    monkeypatch.setattr(bot, "_process_outbox", fake_process)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(bot.run(make_settings(tmp_path)))
    assert len(calls) == 2  # 启动一次、下一轮开头一次，不在轮询末尾重复执行


def test_outbox_resumes_only_unsent_bubbles_after_restart(tmp_path):
    from app import bot
    from app.outbox import ReplyOutbox
    from app.router import RouteResult
    from app.store import DedupeStore

    msg = {
        "message_type": ilink.MSG_TYPE_USER,
        "message_id": "m-1",
        "from_user_id": "u",
        "context_token": "ctx",
        "item_list": [{"type": ilink.ITEM_TEXT, "text_item": {"text": "你好"}}],
    }

    class FakeRouter:
        async def handle_result(self, user_id, text, images=None):
            return RouteResult(["a", "b"], ("你好", "ab"))

    class FlakyClient:
        def __init__(self):
            self.sent = []
            self.fail_next = {"b"}

        async def get_config(self, user_id, context_token):
            return {}

        async def send_text(self, user_id, text, context_token, client_id=""):
            if text in self.fail_next:
                self.fail_next.remove(text)
                raise ilink.IlinkError("boom")
            self.sent.append(text)

    client = FlakyClient()
    settings = make_settings(tmp_path)
    history = HistoryStore(tmp_path, 3)
    dedupe = DedupeStore(tmp_path)
    outbox = ReplyOutbox(tmp_path)
    outbox.enqueue(msg)

    asyncio.run(bot._process_outbox(
        client, settings, FakeRouter(), history, dedupe, outbox, {}
    ))
    assert client.sent == ["a"]
    assert outbox.get("m-1")["next_index"] == 1
    outbox._items["m-1"]["next_retry_at"] = 0

    # 模拟进程重启：重新读取发件箱，只续发 b。
    resumed = ReplyOutbox(tmp_path)
    resumed._items["m-1"]["next_retry_at"] = 0
    asyncio.run(bot._process_outbox(
        client, settings, FakeRouter(), history, dedupe, resumed, {}
    ))
    assert client.sent == ["a", "b"]
    assert resumed.items() == []
    assert dedupe.seen("m-1")
    assert history.get("u") == [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "ab"},
    ]


def test_media_decrypt_matches_nist_vector():
    from app import media

    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    ciphertext = bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")
    assert media.decrypt_aes(key, ciphertext).hex() == "00112233445566778899aabbccddeeff"


def test_media_import_does_not_load_native_library_eagerly():
    import subprocess
    import sys

    code = (
        "import sys; import app.media as m; "
        "assert not any(x.startswith('cryptography') for x in sys.modules); "
        "assert m.native_aes_available()"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_media_stream_download_and_limit(monkeypatch):
    import httpx
    from app import media

    async def run(content: bytes):
        transport = httpx.MockTransport(lambda request: httpx.Response(200, content=content))
        async with httpx.AsyncClient(transport=transport) as client:
            return await media.fetch_and_decrypt(
                client, {"full_url": "https://novac2c.cdn.weixin.qq.com/image"}, "", aes_key=""
            )

    assert asyncio.run(run(b"plain-image")) == b"plain-image"
    monkeypatch.setattr(media, "MAX_BYTES", 4)
    with pytest.raises(media.MediaError, match="已停止下载"):
        asyncio.run(run(b"12345"))


def test_media_stream_and_native_decrypt_round_trip():
    import httpx
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from app import media

    key = bytes(range(16))
    plain = b"wechat-image"
    padded = plain + bytes([16 - len(plain) % 16]) * (16 - len(plain) % 16)
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, content=ciphertext))
        async with httpx.AsyncClient(transport=transport) as client:
            return await media.fetch_and_decrypt(
                client,
                {"full_url": "https://novac2c.cdn.weixin.qq.com/image", "aes_key": base64.b64encode(key).decode()},
                "",
            )

    assert asyncio.run(run()) == plain


def test_usage_record_and_log_migration(tmp_path):
    from app.usage import load_usage, migrate_log_usage, record_usage

    record_usage(tmp_path, 100, 20, 3, 0.024)
    record_usage(tmp_path, 50, 10, 2, 0.012)
    usage = load_usage(tmp_path)
    assert usage["calls"] == 2
    assert usage["prompt_tokens"] == 150
    assert usage["completion_tokens"] == 30
    assert usage["reasoning_tokens"] == 5
    assert usage["afp"] == pytest.approx(0.036)

    log = tmp_path / "old.log"
    log.write_text("用量 in=100 out=20 思考=3 ≈0.0240 AFP\n", encoding="utf-8")
    migrated = migrate_log_usage(tmp_path, log)
    assert migrated["calls"] == 1
    assert migrated["prompt_tokens"] == 100
    assert migrated["afp"] == pytest.approx(0.024)


def test_incremental_error_scan_handles_append_and_truncate(tmp_path):
    from app.report_utils import scan_new_errors

    log = tmp_path / "bridge.log"
    log.write_text("ERROR old\n", encoding="utf-8")
    state = {}
    assert scan_new_errors(log, state) == 0  # 首次只建立基线
    with log.open("a", encoding="utf-8") as fh:
        fh.write("INFO ok\nERROR new\n")
    assert scan_new_errors(log, state) == 1
    assert scan_new_errors(log, state) == 0
    log.write_text("Traceback: rotated\n", encoding="utf-8")
    assert scan_new_errors(log, state) == 1


def test_heartbeat_is_persistent(tmp_path):
    from app.bot import _write_heartbeat
    from app.store import read_json

    path = tmp_path / "heartbeat.json"
    assert _write_heartbeat(path, 123.0, busy=True)
    data = read_json(path, {})
    assert data["service_started_at"] == 123.0
    assert data["loop_at"] > 0
    assert data["busy"] is True
    assert data["pid"] > 0


def test_probe_skips_detailed_report_when_not_sending(tmp_path, monkeypatch):
    from datetime import datetime
    import probe_report as probe

    fixed = datetime(2026, 12, 27, 1, 10).timestamp()
    monkeypatch.setattr(probe.time, "time", lambda: fixed)
    monkeypatch.setattr(probe, "load_dotenv", lambda: None)
    monkeypatch.setattr(probe, "load_state", lambda: {})
    monkeypatch.setattr(probe, "snapshot_metrics", lambda: {"ts": fixed})
    monkeypatch.setattr(probe, "append_snapshot", lambda *args: True)
    monkeypatch.setattr(probe, "sh", lambda *args: "active")
    monkeypatch.setattr(probe, "heartbeat", lambda: (fixed, "now", False, fixed))
    monkeypatch.setattr(probe, "permanent_blacklist", lambda: {
        "service": "active", "file_ips": set(), "active_ips": set()
    })
    monkeypatch.setattr(probe, "read_json", lambda path, default: default)
    monkeypatch.setattr(probe, "scan_new_errors", lambda *args: 0)
    monkeypatch.setattr(probe, "save_state", lambda state: None)

    def forbidden(*args):
        raise AssertionError("不发送时不应生成详细报告")

    monkeypatch.setattr(probe, "build_report", forbidden)
    monkeypatch.setattr(probe, "send_alert", forbidden)
    probe.main()


def _stub_probe_report_runtime(monkeypatch, probe, clock, state, send_results, sends):
    """隔离系统指标与SMTP，只验证半点报告/失败补发状态机。"""
    monkeypatch.setattr(probe.time, "time", lambda: clock[0])
    monkeypatch.setattr(probe, "load_dotenv", lambda: None)
    monkeypatch.setattr(probe, "load_state", lambda: state)
    monkeypatch.setattr(probe, "snapshot_metrics", lambda: {"ts": clock[0]})
    monkeypatch.setattr(probe, "append_snapshot", lambda *args: True)
    monkeypatch.setattr(probe, "sh", lambda *args: "active")
    monkeypatch.setattr(probe, "heartbeat", lambda: (clock[0], "now", False, clock[0]))
    monkeypatch.setattr(probe, "permanent_blacklist", lambda: {
        "service": "active", "file_ips": set(), "active_ips": set()
    })
    monkeypatch.setattr(probe, "read_json", lambda path, default: default)
    monkeypatch.setattr(probe, "scan_new_errors", lambda *args: 0)
    monkeypatch.setattr(probe, "save_state", lambda value: None)
    monkeypatch.setattr(probe, "build_report", lambda *args: "report")

    def fake_send(subject, body):
        sends.append((clock[0], subject))
        return send_results.pop(0) if send_results else True

    monkeypatch.setattr(probe, "send_alert", fake_send)


def test_probe_successful_halfhour_report_does_not_retry_at_33(tmp_path, monkeypatch):
    from datetime import datetime
    import probe_report as probe

    clock = [datetime(2026, 12, 27, 3, 30).timestamp()]
    state = {}
    sends = []
    _stub_probe_report_runtime(monkeypatch, probe, clock, state, [], sends)

    probe.main()
    assert len(sends) == 1
    assert state["report_slot"] == 3
    assert state["report_retry"] == 0

    clock[0] = datetime(2026, 12, 27, 3, 33).timestamp()
    probe.main()
    assert len(sends) == 1  # 已成功，33分不得再发同一份详细报告


def test_probe_only_retries_failed_report_and_stops_after_success(tmp_path, monkeypatch):
    from datetime import datetime
    import probe_report as probe

    clock = [datetime(2026, 12, 27, 3, 30).timestamp()]
    state = {}
    sends = []
    # 首次失败、第一次补发失败、第二次补发成功。
    _stub_probe_report_runtime(monkeypatch, probe, clock, state, [False, False, True], sends)

    for minute in (30, 33, 34):
        clock[0] = datetime(2026, 12, 27, 3, minute).timestamp()
        probe.main()
    assert len(sends) == 3
    assert state["report_retry"] == 0
    assert state["last_report"] == clock[0]

    clock[0] = datetime(2026, 12, 27, 3, 35).timestamp()
    probe.main()
    assert len(sends) == 3  # 补发成功后立即停止


def test_incomplete_detection_is_conservative():
    from app.doubao import looks_incomplete

    assert looks_incomplete("这里把后续处理步骤列出来，首先检查服务状态，然后再检查网络连接：")
    assert not looks_incomplete("可以的")
    assert not looks_incomplete("这是一条长度足够但语义完整、正常结束的回答。")
    # 单个“和/与/或/是”结尾不再单独误判为残句。
    assert not looks_incomplete("重心放在安全和管理上是")


def test_join_continuation_removes_exact_overlap():
    from app.doubao import join_continuation

    assert join_continuation("abcdef", "cdefXYZ") == "abcdefXYZ"
    assert join_continuation("abc", "abc") == "abc"


def test_length_finish_automatically_continues_once(tmp_path, monkeypatch):
    from app import doubao

    responses = iter([("前半段是", "length"), ("后半段。", "stop")])
    calls = []

    async def fake_request(settings, payload, headers, timeout, vision):
        calls.append(payload["messages"])
        return next(responses)

    monkeypatch.setattr(doubao, "_request_completion", fake_request)
    settings = make_settings(tmp_path, mock=False, ark_api_key="key")
    result = asyncio.run(doubao.chat(settings, [{"role": "user", "content": "详细分析"}]))
    assert result == "前半段是后半段。"
    assert len(calls) == 2
    assert calls[1][-2] == {"role": "assistant", "content": "前半段是"}
    assert calls[1][-1]["role"] == "user"
    assert "不要重复" in calls[1][-1]["content"]


def test_continuation_failure_keeps_original_answer(tmp_path, monkeypatch):
    from app import doubao

    calls = []

    async def fake_request(*args):
        calls.append(1)
        if len(calls) == 1:
            return "已经生成的上半段是", "length"
        raise doubao.DoubaoError("network")

    monkeypatch.setattr(doubao, "_request_completion", fake_request)
    settings = make_settings(tmp_path, mock=False, ark_api_key="key")
    result = asyncio.run(doubao.chat(settings, [{"role": "user", "content": "详细分析"}]))
    assert result.startswith("已经生成的上半段是")
    assert "回复“继续”" in result
    assert len(calls) == 2


def test_stop_with_obvious_fragment_gets_continue_notice(tmp_path, monkeypatch):
    from app import doubao

    fragment = "这段说明会先把重点一条一条列出来，重心放在安全和管理上，因为"

    async def fake_request(*args):
        return fragment, "stop"

    monkeypatch.setattr(doubao, "_request_completion", fake_request)
    settings = make_settings(tmp_path, mock=False, ark_api_key="key")
    result = asyncio.run(doubao.chat(settings, [{"role": "user", "content": "看看"}]))
    assert result.startswith(fragment)
    assert result.endswith("（这段似乎没写完，回复“继续”即可接着生成。）")


def test_state_corrupt_restores_from_backup(tmp_path):
    from app.store import read_json

    path = tmp_path / "state.json"
    (tmp_path / "state.json.bak").write_text('{"ok": true}', encoding="utf-8")
    path.write_text("{broken", encoding="utf-8")

    assert read_json(path, {}) == {"ok": True}
    corrupt_files = list(tmp_path.glob("state.json.corrupt.*"))
    assert corrupt_files
    assert read_json(path, {}) == {"ok": True}


def test_outbox_client_ids_are_stable_per_bubble(tmp_path):
    from app.outbox import ReplyOutbox

    outbox = ReplyOutbox(tmp_path)
    msg = {"message_id": "m-cid", "from_user_id": "u", "context_token": "ctx"}
    key = outbox.enqueue(msg)
    outbox.prepare(key, ["第一条", "第二条"], None)

    id_a1 = outbox.client_id(key, 0)
    id_b1 = outbox.client_id(key, 1)
    id_a2 = outbox.client_id(key, 0)
    assert id_a1 == id_a2
    assert id_a1 != id_b1

    resumed = ReplyOutbox(tmp_path)
    assert resumed.client_id(key, 0) == id_a1
    assert resumed.client_id(key, 1) == id_b1


def test_config_rejects_invalid_number(monkeypatch):
    from app.config import SettingsError, get_settings

    monkeypatch.setenv("ARK_TEMPERATURE", "99")
    with pytest.raises(SettingsError, match="ARK_TEMPERATURE"):
        get_settings()


def test_media_url_rejects_unofficial_host():
    from app.media import MediaError, _valid_media_url

    with pytest.raises(MediaError, match="白名单"):
        _valid_media_url("https://evil.example.com/image", "https://novac2c.cdn.weixin.qq.com/c2c")


def test_continuation_request_strips_image_blocks(tmp_path, monkeypatch):
    from app import doubao

    responses = iter([("前半段", "length"), ("后半段。", "stop")])
    calls = []

    async def fake_request(settings, payload, headers, timeout, vision):
        calls.append(payload["messages"])
        return next(responses)

    monkeypatch.setattr(doubao, "_request_completion", fake_request)
    settings = make_settings(tmp_path, mock=False, ark_api_key="key")
    asyncio.run(doubao.chat(
        settings,
        [{"role": "user", "content": [{"type": "text", "text": "看图"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,xx"}}]}],
        images=["data:image/png;base64,xx"],
    ))
    assert len(calls) == 2
    for message in calls[1]:
        assert not isinstance(message["content"], list)
