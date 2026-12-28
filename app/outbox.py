"""持久化回复发件箱：先保存消息，再推进拉取游标，发送失败可续传。"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Any

from .store import read_json, write_json

_RETRY_BACKOFF = (5.0, 15.0, 30.0, 60.0, 120.0)


class ReplyOutbox:
    def __init__(self, state_dir: Path, max_attempts: int = 5):
        self.path = state_dir / "outbox.json"
        self.deadletter_path = state_dir / "outbox_deadletter.json"
        self.max_attempts = max_attempts
        raw = read_json(self.path, {}) or {}
        self._items: dict[str, dict[str, Any]] = raw.get("items", {}) if isinstance(raw, dict) else {}

    @staticmethod
    def key_for(msg: dict[str, Any]) -> str:
        message_id = str(msg.get("message_id") or msg.get("msg_id") or "").strip()
        if message_id:
            return message_id
        canonical = json.dumps(msg, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "auto-" + hashlib.sha256(canonical.encode()).hexdigest()[:24]

    def _save(self) -> None:
        write_json(self.path, {"items": self._items})

    def has(self, key: str) -> bool:
        return key in self._items

    def get(self, key: str) -> dict[str, Any]:
        return self._items[key]

    def items(self) -> list[dict[str, Any]]:
        return sorted(self._items.values(), key=lambda item: item.get("created_at", 0))

    def pending_count(self) -> int:
        return len(self._items)

    def enqueue(self, msg: dict[str, Any]) -> str:
        key = self.key_for(msg)
        if key in self._items:
            return key
        now = time.time()
        self._items[key] = {
            "key": key,
            "msg": msg,
            "user_id": (msg.get("from_user_id") or "").strip(),
            "context_token": (msg.get("context_token") or "").strip(),
            "prepared": False,
            "bubbles": [],
            "client_ids": [],
            "next_index": 0,
            "history_turn": None,
            "attempts": 0,
            "next_retry_at": 0.0,
            "last_error": "",
            "created_at": now,
            "updated_at": now,
        }
        self._save()
        return key

    def prepare(self, key: str, bubbles: list[str], history_turn: tuple[str, str] | None) -> None:
        item = self._items[key]
        item["prepared"] = True
        item["bubbles"] = bubbles
        ids = item.setdefault("client_ids", [])
        while len(ids) < len(bubbles):
            ids.append(f"wechat-bridge-{secrets.token_hex(8)}")
        item["history_turn"] = history_turn
        item["updated_at"] = time.time()
        self._save()

    def client_id(self, key: str, bubble_index: int) -> str:
        item = self._items[key]
        ids = item.setdefault("client_ids", [])
        while len(ids) <= bubble_index:
            ids.append(f"wechat-bridge-{secrets.token_hex(8)}")
        self._save()
        return ids[bubble_index]

    def due(self, key: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return now >= float(self._items[key].get("next_retry_at", 0.0))

    def advance(self, key: str) -> None:
        item = self._items[key]
        item["next_index"] = int(item.get("next_index", 0)) + 1
        item["updated_at"] = time.time()
        self._save()

    def fail(self, key: str, error: str) -> int:
        item = self._items[key]
        item["attempts"] = int(item.get("attempts", 0)) + 1
        item["last_error"] = error[:300]
        delay = _RETRY_BACKOFF[min(item["attempts"] - 1, len(_RETRY_BACKOFF) - 1)]
        item["next_retry_at"] = time.time() + delay
        item["updated_at"] = time.time()
        self._save()
        return item["attempts"]

    def complete(self, key: str) -> None:
        self._items.pop(key, None)
        self._save()

    def deadletter(self, key: str) -> None:
        item = self._items.get(key)
        if item is None:
            return
        dead = read_json(self.deadletter_path, []) or []
        if not isinstance(dead, list):
            dead = []
        # 保留可还原回发件箱的完整载荷，供后续重新投递；旧死信可能缺这些字段。
        dead.append({
            "key": key,
            "user_id": item.get("user_id", ""),
            "context_token": item.get("context_token", ""),
            "msg": item.get("msg"),
            "prepared": item.get("prepared", False),
            "bubbles": item.get("bubbles") or [],
            "client_ids": item.get("client_ids", []),
            "next_index": item.get("next_index", 0),
            "history_turn": item.get("history_turn"),
            "attempts": item.get("attempts", 0),
            "last_error": item.get("last_error", ""),
            "bubbles_sent": item.get("next_index", 0),
            "bubbles_total": len(item.get("bubbles") or []),
            "next_retry_at": item.get("next_retry_at", 0.0),
            "created_at": item.get("created_at", 0),
            "dead_at": time.time(),
        })
        write_json(self.deadletter_path, dead[-20:])
        self._items.pop(key, None)
        self._save()

    def redeliver(self, key: str) -> dict[str, Any]:
        """把指定死信条目还原回发件箱重新投递；返回死信里的用户掩码与气泡进度。

        旧死信若已丢失 msg/bubbles 载荷，无法重投，抛 KeyError 由上层转成业务错误。
        """
        dead = read_json(self.deadletter_path, []) or []
        if not isinstance(dead, list):
            dead = []
        idx = next((i for i, d in enumerate(dead) if isinstance(d, dict) and d.get("key") == key), -1)
        if idx < 0:
            raise KeyError(key)
        item = dead[idx]
        if not item.get("bubbles") and not item.get("msg"):
            raise KeyError(f"载荷丢失: {key}")

        now = time.time()
        self._items[key] = {
            "key": key,
            "msg": item.get("msg"),
            "user_id": item.get("user_id", ""),
            "context_token": item.get("context_token", ""),
            "prepared": bool(item.get("prepared")) and bool(item.get("bubbles")),
            "bubbles": item.get("bubbles") or [],
            "client_ids": item.get("client_ids", []),
            "next_index": int(item.get("next_index", 0)),
            "history_turn": item.get("history_turn"),
            "attempts": 0,
            "next_retry_at": 0.0,
            "last_error": "",
            "created_at": item.get("created_at", now),
            "updated_at": now,
        }
        dead.pop(idx)
        write_json(self.deadletter_path, dead)
        self._save()
        return {
            "user_id": str(item.get("user_id", "")),
            "bubbles_total": len(item.get("bubbles") or []),
            "bubbles_sent": int(item.get("next_index", 0)),
        }
