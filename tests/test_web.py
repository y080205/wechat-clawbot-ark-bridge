"""Web 控制台测试：登录鉴权、配置脱敏、覆盖文件与写操作。"""
from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.config import Settings
from app.store import Account, load_account, read_json, save_account, write_json
from app.usage import record_usage
from app.web import create_server
from app.web import bind, device_registry


@pytest.fixture(autouse=True)
def _mock_ipset(monkeypatch):
    """测试环境没有 ipset 命令；白名单规则操作全部空跑，行为与有 ipset 时一致。"""

    class _FakeResult:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(device_registry, "_ipset", lambda *a, **k: _FakeResult())


def _make_settings(tmp_path: Path, **overrides) -> Settings:
    base = dict(
        ark_api_key="",
        ark_base_url="https://ark.cn-beijing.volces.com/api/v3",
        ark_model="test-model",
        ark_vision_model="test-vision-model",
        cdn_base="https://novac2c.cdn.weixin.qq.com/c2c",
        ark_system_prompt="test",
        user_nickname="用户",
        ark_temperature=0.6,
        ark_thinking="auto",
        ark_thinking_chars=200,
        ark_afp_coef=2.0,
        feishu_webhook="https://open.feishu.cn/open-apis/bot/v2/hook/SECRET-WEBHOOK",
        feishu_secret="feishu-secret",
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
        web_host="127.0.0.1",
        web_port=0,
        web_user="admin",
        web_password="panel-secret",
    )
    base.update(overrides)
    return Settings(**base)


def _seed_state(tmp_path: Path) -> None:
    save_account(
        tmp_path,
        Account(
            {
                "bot_token": "super-secret-bot-token",
                "baseurl": "https://ilinkai.weixin.qq.com",
                "ilink_bot_id": "bot-1234567890",
                "ilink_user_id": "wechat-user-9876543210",
                "bound_at": "2026-12-28 08:00:00",
            }
        ),
    )
    record_usage(tmp_path, prompt_tokens=120, completion_tokens=80, reasoning_tokens=20, afp=0.18)
    write_json(
        tmp_path / "history.json",
        {"wechat-user-9876543210": [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好呀"},
        ]},
    )
    write_json(
        tmp_path / "outbox_deadletter.json",
        [{"key": "msg-x", "user_id": "wechat-user-9876543210", "attempts": 5,
          "last_error": "timeout", "bubbles_sent": 2, "bubbles_total": 3, "dead_at": 0.0}],
    )


def _port(server) -> int:
    return server.console.server_address[1]


def _call(server, path, method="GET", body=None, cookie=None, port=None):
    target_port = port or _port(server)
    url = f"http://127.0.0.1:{target_port}{path}"
    req = urllib.request.Request(url, method=method)
    if body is not None:
        req.data = json.dumps(body).encode("utf-8")
        req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status, resp.read().decode("utf-8"), resp.headers.get("Set-Cookie", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8"), exc.headers.get("Set-Cookie", "")


def _login(server) -> str:
    status, _, set_cookie = _call(
        server, "/api/login", method="POST", body={"username": "admin", "password": "panel-secret"}
    )
    assert status == 200
    token = set_cookie.split("web_session=")[1].split(";")[0]
    return f"web_session={token}"


def test_unknown_api_requires_login(tmp_path):
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        status, _, _ = _call(server, "/api/status")
        assert status == 401
        status, body, _ = _call(server, "/")
        assert status == 200 and "鱼书" in body
    finally:
        server.close()


def test_login_success_and_status_is_redacted(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/status", cookie=cookie)
        assert status == 200
        data = json.loads(body)
        assert data["usage"]["calls"] == 1
        assert "super-secret-bot-token" not in body
        assert "9876543210" not in body
    finally:
        server.close()


def test_login_wrong_password_rejected(tmp_path):
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        status, _, _ = _call(
            server, "/api/login", method="POST", body={"username": "admin", "password": "wrong"}
        )
        assert status == 401
    finally:
        server.close()


def test_config_view_redacts_and_save_writes_overrides(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/config", cookie=cookie)
        assert status == 200
        data = json.loads(body)
        assert data["secrets"]["ARK_API_KEY"]["configured"] is False
        assert "SECRET-WEBHOOK" not in body
        assert "feishu-secret" not in body

        status, body, _ = _call(
            server, "/api/config", method="POST", cookie=cookie,
            body={"ARK_MODEL": "ep-new-model", "USER_NICKNAME": "老大",
                  "ARK_API_KEY": "", "FEISHU_WEBHOOK": ""},
        )
        assert status == 200
        overrides = read_json(tmp_path / "web_overrides.json", {})
        assert overrides["ARK_MODEL"] == "ep-new-model"
        assert overrides["USER_NICKNAME"] == "老大"
        assert "ARK_API_KEY" not in overrides
    finally:
        server.close()


def test_reset_history_clears_target_session(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, _, _ = _call(
            server, "/api/action/reset-history", method="POST", cookie=cookie,
            body={"user_id": "wechat-user-9876543210"},
        )
        assert status == 200
        history = read_json(tmp_path / "history.json", {})
        assert history == {}
    finally:
        server.close()


def test_clear_deadletter_and_reset_usage(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, _, _ = _call(server, "/api/action/clear-deadletter", method="POST", cookie=cookie)
        assert status == 200
        assert read_json(tmp_path / "outbox_deadletter.json", []) == []

        status, body, _ = _call(server, "/api/action/reset-usage", method="POST", cookie=cookie)
        assert status == 200
        usage = json.loads(body)["usage"]
        assert usage["calls"] == 0
    finally:
        server.close()


def test_debug_chat_works_in_mock_mode(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(
            server, "/api/action/debug-chat", method="POST", cookie=cookie,
            body={"text": "你好"},
        )
        assert status == 200
        assert "你好" in json.loads(body)["answer"]
    finally:
        server.close()


def test_locked_panel_rejects_login(tmp_path):
    settings = _make_settings(tmp_path, web_password="")
    server = create_server(settings)
    server.start()
    try:
        status, _, _ = _call(
            server, "/api/login", method="POST", body={"username": "admin", "password": ""}
        )
        assert status == 503
    finally:
        server.close()


def test_system_payload_redacted_and_fields(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        status, _, _ = _call(server, "/api/system")
        assert status == 401
        cookie = _login(server)
        status, body, _ = _call(server, "/api/system", cookie=cookie)
        assert status == 200
        data = json.loads(body)
        for key in ("heartbeat", "process", "resource", "stats", "history", "service", "health", "files", "geo", "audit", "usage", "runtime"):
            assert key in data
        assert data["stats"]["sessions"] == 1
        assert data["stats"]["messages"] == 2
        for rk in ("mem_free_mb", "disk_used_gb", "disk_pct"):
            assert rk in data["resource"]
        for hk in ("last_hist_compact", "log_offset", "log_initialized", "report_slot"):
            assert hk in data["health"]
        for uk in ("total_tokens", "avg_tokens", "reasoning_pct"):
            assert uk in data["usage"]
        for rk in ("poll_timeout", "api_timeout", "ark_timeout", "history_turns", "reply_max_chars", "reply_max_bubbles"):
            assert rk in data["runtime"]
        assert "lat" in data["geo"] and "lon" in data["geo"] and "city" in data["geo"]
        assert isinstance(data["files"], dict)
        assert isinstance(data["audit"], list)
        assert "super-secret-bot-token" not in body
        assert "9876543210" not in body
    finally:
        server.close()


def test_audit_export_lists_all_records(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        # 先产生一条审计记录
        _call(server, "/api/action/clear-deadletter", method="POST", cookie=cookie, body={})
        status, body, _ = _call(server, "/api/audit", cookie=cookie)
        assert status == 200
        items = json.loads(body)["items"]
        assert isinstance(items, list) and len(items) >= 1
        assert items[-1]["action"] == "clear_deadletter"
        # 未登录不能导出
        status, _, _ = _call(server, "/api/audit")
        assert status == 401
    finally:
        server.close()


def test_reset_overrides_falls_back_to_env(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        _call(
            server, "/api/config", method="POST", cookie=cookie,
            body={"ARK_MODEL": "ep-overridden", "USER_NICKNAME": "临时昵称"},
        )
        overrides = read_json(tmp_path / "web_overrides.json", {})
        assert overrides.get("ARK_MODEL") == "ep-overridden"

        status, body, _ = _call(server, "/api/action/reset-overrides", method="POST", cookie=cookie, body={})
        assert status == 200
        assert read_json(tmp_path / "web_overrides.json", {}) == {}
        data = json.loads(body)
        assert data["override_keys"] == []
    finally:
        server.close()


def test_system_payload_includes_file_meta_and_os(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/system", cookie=cookie)
        assert status == 200
        data = json.loads(body)
        usage_file = data["files"]["usage"]
        assert usage_file["exists"] is True
        assert isinstance(usage_file["size_kb"], (int, float))
        assert isinstance(usage_file["mtime"], (int, float))
        assert "python" in data["process"] and "host" in data["process"]
    finally:
        server.close()


def test_history_detail_returns_messages(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(
            server, "/api/history-detail?user_id=wechat-user-9876543210", cookie=cookie
        )
        assert status == 200
        data = json.loads(body)
        assert data["turns"] == 1
        assert data["messages"][0]["content"] == "你好"
        assert "9876543210" not in data["user_id"]
        # 不存在的会话报错
        status, _, _ = _call(server, "/api/history-detail?user_id=nobody", cookie=cookie)
        assert status == 400
    finally:
        server.close()


def test_activity_stream_parses_log(tmp_path):
    _seed_state(tmp_path)
    (tmp_path / "bridge.log").write_text(
        "2026-12-28 08:33:02,138 INFO wechat-bridge 收到消息 key=7543111734802798984 文本=4字 图片=0 语音=0\n"
        "2026-12-28 08:33:03,730 INFO wechat-bridge 消息 key=7543111734802798984 已发送气泡 1/1\n",
        encoding="utf-8",
    )
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/activity", cookie=cookie)
        assert status == 200
        items = json.loads(body)["items"]
        assert [x["type"] for x in items] == ["incoming", "outgoing"]
    finally:
        server.close()


def test_redeliver_deadletter_moves_back_to_outbox(tmp_path):
    settings = _make_settings(tmp_path)
    # 构造一条带完整载荷的死信
    write_json(
        tmp_path / "outbox_deadletter.json",
        [{
            "key": "msg-dead-1", "user_id": "wechat-user-9876543210",
            "context_token": "ctx-secret", "msg": {"text": "原始"},
            "prepared": True, "bubbles": ["回复内容"], "client_ids": ["c1"],
            "next_index": 0, "history_turn": None, "attempts": 5,
            "last_error": "timeout", "bubbles_sent": 0, "bubbles_total": 1,
            "created_at": 0.0, "dead_at": 0.0,
        }],
    )
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(
            server, "/api/action/redeliver-deadletter", method="POST", cookie=cookie,
            body={"key": "msg-dead-1"},
        )
        assert status == 200
        outbox = read_json(tmp_path / "outbox.json", {})
        assert "msg-dead-1" in outbox["items"]
        assert read_json(tmp_path / "outbox_deadletter.json", []) == []
        # 载荷丢失的旧死信无法重投
        write_json(tmp_path / "outbox_deadletter.json", [{"key": "old", "user_id": "u"}])
        status, _, _ = _call(
            server, "/api/action/redeliver-deadletter", method="POST", cookie=cookie,
            body={"key": "old"},
        )
        assert status == 400
    finally:
        server.close()


def test_export_bundle_is_redacted(tmp_path):
    _seed_state(tmp_path)
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/export", cookie=cookie)
        assert status == 200
        data = json.loads(body)
        for key in ("status", "system", "audit", "logs"):
            assert key in data
        assert "super-secret-bot-token" not in body
        assert "9876543210" not in body
    finally:
        server.close()


def test_reset_all_history_clears_everyone(tmp_path):
    write_json(
        tmp_path / "history.json",
        {
            "user-a": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],
            "user-b": [{"role": "user", "content": "c"}],
        },
    )
    settings = _make_settings(tmp_path)
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(
            server, "/api/action/reset-all-history", method="POST", cookie=cookie, body={}
        )
        assert status == 200
        assert json.loads(body)["sessions"] == 2
        assert read_json(tmp_path / "history.json", {}) == {}
    finally:
        server.close()


def _report_port(server) -> int:
    return server.report.server_address[1]


def test_bind_ticket_requires_login(tmp_path):
    settings = _make_settings(
        tmp_path, report_token="test-token", public_host="203.0.11.10", report_port=0
    )
    server = create_server(settings)
    server.start()
    try:
        status, _, _ = _call(server, "/api/bind-ticket", method="POST")
        assert status == 401
    finally:
        server.close()


def test_bind_flow_consumes_ticket_once_and_delivers_token(tmp_path):
    settings = _make_settings(
        tmp_path, report_token="test-token", public_host="203.0.11.10", report_port=0
    )
    server = create_server(settings)
    server.start()
    try:
        cookie = _login(server)
        status, body, _ = _call(server, "/api/bind-ticket", method="POST", cookie=cookie)
        assert status == 200
        ticket_data = json.loads(body)
        ticket = ticket_data["ticket"]
        assert ticket_data["host"] == "203.0.11.10"
        assert "report_port" in ticket_data
        assert ticket_data["qr_svg"].startswith("data:")

        rport = _report_port(server)
        # 缺少有效票据 → 401
        status, _, _ = _call(
            server, "/api/device-bind", method="POST",
            body={"device_id": "android-id-0001", "label": "Pixel"}, port=rport,
        )
        assert status == 401

        # 正常绑定 → approved，仅此时下发长期令牌
        status, body, _ = _call(
            server, "/api/device-bind", method="POST",
            body={"ticket": ticket, "device_id": "android-id-0001", "label": "Pixel"},
            port=rport,
        )
        assert status == 200
        result = json.loads(body)
        assert result["status"] == "approved"
        assert result["report_token"] == "test-token"
        assert result["host"] == "203.0.11.10"

        # 票据一次性：二次使用 → 401
        status, _, _ = _call(
            server, "/api/device-bind", method="POST",
            body={"ticket": ticket, "device_id": "android-id-0001", "label": "Pixel"},
            port=rport,
        )
        assert status == 401

        # 伪造票据 → 401
        status, _, _ = _call(
            server, "/api/device-bind", method="POST",
            body={"ticket": "forged-ticket-xxxx", "device_id": "android-id-0001"},
            port=rport,
        )
        assert status == 401

        # 原上报接口仍要求 Bearer，不能凭票据访问
        status, _, _ = _call(
            server, "/api/device-report", method="POST",
            body={"device_id": "android-id-0001"}, port=rport,
        )
        assert status == 401
    finally:
        server.close()
