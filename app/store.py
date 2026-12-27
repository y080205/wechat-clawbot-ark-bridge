"""轻量持久化：账号凭据 + 每个用户的会话历史，全部落 JSON 文件。"""
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("wechat-bridge.store")


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        # 某些文件系统不支持目录 fsync；不阻断业务主流程。
        pass


def _is_valid_json(path: Path) -> bool:
    try:
        json.loads(path.read_text(encoding="utf-8"))
        return True
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False


def read_json(path: Path, default: Any) -> Any:
    """读取 JSON；损坏文件保留现场并尽量回退上一份有效备份。

    静默返回空字典会把待发消息、历史和去重记录当成“不存在”。遇到损坏文件时：
    1. 改名保留 `.corrupt.<时间戳>` 现场；
    2. 若存在同目录 `.bak` 且可解析，则读取备份；
    3. 没有可用备份时才回退默认值，并留下可排查日志。
    """
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
        backup = path.with_name(path.name + ".bak")
        corrupt = path.with_name(f"{path.name}.corrupt.{int(time.time())}")
        restored = False
        try:
            os.replace(path, corrupt)
            if backup.exists() and _is_valid_json(backup):
                shutil.copyfile(backup, path)
                restored = True
        except OSError:
            log.warning("状态文件损坏且备份保留失败：%s", exc)
        log.warning("状态文件损坏，已保留现场并%s：%s", "恢复上一份有效备份" if restored else "回退默认值", exc)
        if restored:
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pass
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        # 替换前把上一份有效文件保留为 .bak，供损坏时回退。
        if path.exists() and _is_valid_json(path):
            shutil.copyfile(path, path.with_name(path.name + ".bak"))
        os.replace(tmp, path)
        os.chmod(path, 0o600)
        _fsync_dir(path.parent)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_text_atomic(path: Path, text: str) -> None:
    """同目录临时文件 + 原子替换，避免监控状态被截断。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        _fsync_dir(path.parent)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Account:
    """扫码绑定后拿到的凭据：bot_token / baseurl / ilink_bot_id / ilink_user_id。"""

    def __init__(self, data: dict[str, Any]):
        self.token: str = (data.get("bot_token") or "").strip()
        self.base_url: str = (data.get("baseurl") or "https://ilinkai.weixin.qq.com").strip()
        self.bot_id: str = (data.get("ilink_bot_id") or "").strip()
        self.user_id: str = (data.get("ilink_user_id") or "").strip()
        self.bound_at: str = (data.get("bound_at") or "").strip()

    @property
    def ready(self) -> bool:
        return bool(self.token)

    def to_dict(self) -> dict[str, Any]:
        return {
            "bot_token": self.token,
            "baseurl": self.base_url,
            "ilink_bot_id": self.bot_id,
            "ilink_user_id": self.user_id,
            "bound_at": self.bound_at,
        }


def account_path(state_dir: Path) -> Path:
    return state_dir / "account.json"


def load_account(state_dir: Path) -> Account | None:
    data = read_json(account_path(state_dir), None)
    if not isinstance(data, dict):
        return None
    account = Account(data)
    return account if account.ready else None


def save_account(state_dir: Path, account: Account) -> None:
    path = account_path(state_dir)
    write_json(path, account.to_dict())
    os.chmod(path, 0o600)


class HistoryStore:
    """按微信用户维度保存最近若干轮对话。"""

    def __init__(self, state_dir: Path, max_turns: int):
        self.path = state_dir / "history.json"
        self.max_messages = max(2, max_turns * 2)
        self._data: dict[str, list[dict[str, str]]] = read_json(self.path, {}) or {}

    def get(self, user_id: str) -> list[dict[str, str]]:
        # 过滤掉历史遗留的模拟回复，避免模型照着模板续写
        return [
            m for m in self._data.get(user_id, []) if "【模拟回复】" not in m.get("content", "")
        ]

    def append(self, user_id: str, role: str, content: str) -> None:
        items = self._data.setdefault(user_id, [])
        items.append({"role": role, "content": content})
        del items[: max(0, len(items) - self.max_messages)]
        write_json(self.path, self._data)

    def append_turn(self, user_id: str, user_content: str, assistant_content: str) -> None:
        """一轮对话一次原子写入；恢复重试时避免重复追加同一轮。"""
        items = self._data.setdefault(user_id, [])
        turn = [
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": assistant_content},
        ]
        if len(items) >= 2 and items[-2:] == turn:
            return
        items.extend(turn)
        del items[: max(0, len(items) - self.max_messages)]
        write_json(self.path, self._data)

    def reset(self, user_id: str) -> None:
        self._data.pop(user_id, None)
        write_json(self.path, self._data)


class DedupeStore:
    """消息去重：长轮询重试时同一条消息可能被重复下发。"""

    def __init__(self, state_dir: Path, keep: int = 500):
        self.path = state_dir / "seen.json"
        self.keep = keep
        self._seen: list[str] = read_json(self.path, []) or []

    def seen(self, message_id: str) -> bool:
        if not message_id:
            return False
        return message_id in self._seen

    def mark(self, message_id: str) -> None:
        if not message_id or message_id in self._seen:
            return
        self._seen.append(message_id)
        del self._seen[: max(0, len(self._seen) - self.keep)]
        write_json(self.path, self._seen)
