"""模型用量持久化：调用时记账，报告不再重复扫描运行日志。"""
from __future__ import annotations

import re
import time
from pathlib import Path

from .store import read_json, write_json

_ZERO = {
    "calls": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "reasoning_tokens": 0,
    "afp": 0.0,
    "updated_at": 0.0,
}


def usage_path(state_dir: Path) -> Path:
    return state_dir / "usage.json"


def load_usage(state_dir: Path) -> dict:
    raw = read_json(usage_path(state_dir), {}) or {}
    result = dict(_ZERO)
    if isinstance(raw, dict):
        for key in result:
            if isinstance(raw.get(key), (int, float)):
                result[key] = raw[key]
    return result


def record_usage(
    state_dir: Path,
    prompt_tokens: int,
    completion_tokens: int,
    reasoning_tokens: int,
    afp: float,
) -> dict:
    """桥接单进程串行写入；原子替换避免报告读到半个 JSON。"""
    usage = load_usage(state_dir)
    usage["calls"] += 1
    usage["prompt_tokens"] += int(prompt_tokens)
    usage["completion_tokens"] += int(completion_tokens)
    usage["reasoning_tokens"] += int(reasoning_tokens)
    usage["afp"] = round(float(usage["afp"]) + float(afp), 6)
    usage["updated_at"] = time.time()
    write_json(usage_path(state_dir), usage)
    return usage


def migrate_log_usage(state_dir: Path, log_path: Path) -> dict:
    """部署迁移用：把现有日志中的估算用量作为初始基线，只执行一次。"""
    usage = dict(_ZERO)
    if log_path.exists():
        pattern = re.compile(r"用量 in=(\d+) out=(\d+) 思考=(\d+) ≈([0-9.]+) AFP")
        with log_path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                match = pattern.search(line)
                if not match:
                    continue
                prompt, completion, reasoning, afp = match.groups()
                usage["calls"] += 1
                usage["prompt_tokens"] += int(prompt)
                usage["completion_tokens"] += int(completion)
                usage["reasoning_tokens"] += int(reasoning)
                usage["afp"] += float(afp)
    usage["afp"] = round(usage["afp"], 6)
    usage["updated_at"] = time.time() if usage["calls"] else 0.0
    write_json(usage_path(state_dir), usage)
    return usage
