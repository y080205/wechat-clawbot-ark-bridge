"""运行状态汇总：只返回脱敏后的只读指标，不暴露任何凭据或完整标识。"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import sys
import time
from pathlib import Path
from typing import Any

from ..config import Settings
from ..outbox import ReplyOutbox
from ..store import load_account, read_json
from ..usage import load_usage

_METRICS_HISTORY = "metrics_history.jsonl"
_METRICS_TAIL = 30
_GEO_TTL = 600
_GEO_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
# 默认兜底不带具体城市/坐标：公网 IP 归属查询失败或私网访问时使用，避免在源码中固化位置信息。
_DEFAULT_GEO: dict[str, Any] = {
    "lat": None, "lon": None, "city": "", "timezone": "Asia/Shanghai", "source": "default",
}


def _is_private_ip(ip: str) -> bool:
    if not ip:
        return True
    parts = ip.split(".")
    if len(parts) != 4:
        return True
    try:
        if parts[0] == "10" or parts[0] == "127":
            return True
        if parts[0] == "172" and 16 <= int(parts[1]) <= 31:
            return True
        if parts[0] == "192" and parts[1] == "168":
            return True
    except ValueError:
        return True
    return False


def geo_for_ip(ip: str) -> dict[str, Any]:
    """按来源 IP 做城市级粗定位；内网/失败回退默认坐标。结果内存缓存，不落盘、不存原始 IP。"""
    now = time.time()
    if _is_private_ip(ip):
        return dict(_DEFAULT_GEO)
    cached = _GEO_CACHE.get(ip)
    if cached and now - cached[0] < _GEO_TTL:
        return cached[1]
    geo = dict(_DEFAULT_GEO)
    try:
        import urllib.request

        url = f"http://ip-api.com/json/{ip}?lang=zh-CN&fields=status,message,city,regionName,lat,lon,timezone"
        with urllib.request.urlopen(url, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("status") == "success" and isinstance(data.get("lat"), (int, float)):
            geo = {
                "lat": round(float(data["lat"]), 4),
                "lon": round(float(data["lon"]), 4),
                "city": str(data.get("city") or data.get("regionName") or "未知"),
                "timezone": data.get("timezone") or "Asia/Shanghai",
                "source": "ip",
            }
    except Exception:  # 网络/解析异常一律回退默认坐标
        geo = dict(_DEFAULT_GEO)
    _GEO_CACHE[ip] = (now, geo)
    return geo


def mask_id(value: str) -> str:
    """把账号 / 用户 ID 截断成可展示形式，避免完整标识出现在页面里。"""
    value = (value or "").strip()
    if not value:
        return "—"
    if len(value) <= 4:
        return "••••"
    return f"{value[:2]}…{value[-2:]}"


def _outbox_items(outbox: ReplyOutbox) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for item in outbox.items()[:20]:
        bubbles = item.get("bubbles") or []
        items.append(
            {
                "key": str(item.get("key", ""))[:12],
                "user_id": mask_id(str(item.get("user_id", ""))),
                "prepared": bool(item.get("prepared")),
                "bubbles_sent": int(item.get("next_index", 0)),
                "bubbles_total": len(bubbles),
                "attempts": int(item.get("attempts", 0)),
                "last_error": str(item.get("last_error", ""))[:120],
                "next_retry_at": float(item.get("next_retry_at", 0.0)),
                "updated_at": float(item.get("updated_at", 0.0)),
            }
        )
    return items


def status_payload(settings: Settings) -> dict[str, Any]:
    """汇总页面需要的脱敏状态数据。"""
    account = load_account(settings.state_dir)
    usage = load_usage(settings.state_dir)
    outbox = ReplyOutbox(settings.state_dir)

    heartbeat = read_json(settings.state_dir / "heartbeat.json", {}) or {}
    deadletter = read_json(settings.state_dir / "outbox_deadletter.json", []) or []
    if not isinstance(deadletter, list):
        deadletter = []

    return {
        "generated_at": time.time(),
        "service": {
            "mock": settings.mock,
            "model": settings.ark_model,
            "vision_model": settings.ark_vision_model,
            "time_zone": settings.time_zone,
            "feishu_configured": bool(settings.feishu_webhook),
            "feishu_prefix": settings.feishu_prefix,
            "allowed_users": len(settings.allow_users),
        },
        "account": {
            "bound": account is not None,
            "bot_id": mask_id(account.bot_id) if account else "—",
            "user_id": mask_id(account.user_id) if account else "—",
            "bound_at": account.bound_at if account else "",
        },
        "heartbeat": {
            "busy": bool(heartbeat.get("busy", False)),
            "pid": int(heartbeat.get("pid", 0) or 0),
            "last_poll_at": float(heartbeat.get("last_poll_at", 0.0)),
            "loop_at": float(heartbeat.get("loop_at", 0.0)),
            "started_at": float(heartbeat.get("service_started_at", 0.0)),
        },
        "usage": usage,
        "outbox": {
            "pending": outbox.pending_count(),
            "items": _outbox_items(outbox),
        },
        "deadletter": {
            "count": len(deadletter),
            "recent": [
                {
                    "key": str(item.get("key", ""))[:12],
                    "user_id": mask_id(str(item.get("user_id", ""))),
                    "attempts": int(item.get("attempts", 0)),
                    "last_error": str(item.get("last_error", ""))[:120],
                    "bubbles_sent": int(item.get("bubbles_sent", 0)),
                    "bubbles_total": int(item.get("bubbles_total", 0)),
                    "dead_at": float(item.get("dead_at", 0.0)),
                }
                for item in deadletter[-5:]
            ],
        },
    }


def history_summary(settings: Settings) -> list[dict[str, Any]]:
    """列出所有会话用户及其上下文轮次，不返回消息原文。"""
    history = read_json(settings.state_dir / "history.json", {}) or {}
    if not isinstance(history, dict):
        return []
    result: list[dict[str, Any]] = []
    for user_id, messages in history.items():
        if isinstance(messages, list):
            result.append(
                {
                    "user_id": mask_id(str(user_id)),
                    "turns": len(messages) // 2,
                    "messages": len(messages),
                }
            )
    result.sort(key=lambda x: x["messages"], reverse=True)
    return result


def read_log_tail(state_dir: Path, lines: int = 200) -> list[str]:
    """有界读取运行日志尾部；日志不存在时返回空列表。"""
    log_path = state_dir / "bridge.log"
    if not log_path.exists():
        return []
    try:
        with open(log_path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 65536))
            data = fh.read()
    except OSError:
        return []
    return data.decode("utf-8", errors="replace").splitlines()[-lines:]


_LOG_TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+\s+\w+\s+\S+\s+(.*)$")


def _classify_log(msg: str) -> tuple[str, str]:
    """把日志一行归类成活动流事件；不识别的返回空类型。"""
    if "收到消息" in msg:
        m = re.search(r"key=(\S+).*文本=(\d+)字", msg)
        key = mask_id(m.group(1)) if m else "—"
        return "incoming", f"收到 {m.group(2) if m else '?'} 字 · {key}"
    if "已发送气泡" in msg:
        m = re.search(r"key=(\S+).*气泡 (\d+)/(\d+)", msg)
        key = mask_id(m.group(1)) if m else "—"
        return "outgoing", f"回复气泡 {m.group(2)}/{m.group(3) if m else '?'} · {key}"
    if "处理完成" in msg:
        return "done", "回复已发出"
    if "用量" in msg:
        m = re.search(r"in=(\d+) out=(\d+) 思考=(\d+)", msg)
        if m:
            return "usage", f"in {m.group(1)} / out {m.group(2)} / 思考 {m.group(3)}"
    if "失败" in msg or "死信" in msg or "跳过" in msg:
        return "error", msg[:100]
    return "", ""


def activity_stream(state_dir: Path, n: int = 50) -> list[dict[str, Any]]:
    """解析 bridge.log 尾部为最近活动流；key 掩码，不含消息原文。"""
    events: list[dict[str, Any]] = []
    for line in read_log_tail(state_dir, lines=400):
        m = _LOG_TS.match(line)
        if not m:
            continue
        ts_str, msg = m.group(1), m.group(2)
        kind, detail = _classify_log(msg)
        if not kind:
            continue
        events.append({"ts": ts_str, "type": kind, "detail": detail})
    return events[-n:]


def _proc_status() -> dict[str, str]:
    """读取 /proc/self/status 关键字段；非 Linux 或缺失时返回空。"""
    out: dict[str, str] = {}
    try:
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if ":" in line:
                    key, _, val = line.partition(":")
                    out[key.strip()] = val.strip()
    except OSError:
        pass
    return out


def _meminfo() -> dict[str, float]:
    kb: dict[str, int] = {}
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if ":" in line:
                    key, _, val = line.partition(":")
                    parts = val.strip().split()
                    if parts and parts[0].isdigit():
                        kb[key.strip()] = int(parts[0])
    except OSError:
        pass
    total = kb.get("MemTotal", 0)
    avail = kb.get("MemAvailable", kb.get("MemFree", 0))
    used = max(0, total - avail)
    return {
        "mem_total_mb": round(total / 1024, 1),
        "mem_used_mb": round(used / 1024, 1),
        "mem_pct": round(100 * used / total, 1) if total else 0.0,
    }


def _metrics_history(state_dir: Path) -> list[dict[str, Any]]:
    path = state_dir / _METRICS_HISTORY
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("ts"), (int, float)):
                    rows.append(
                        {
                            "ts": row["ts"],
                            "cpu": row.get("cpu"),
                            "mem_pct": row.get("mem_pct"),
                            "load1": row.get("load1"),
                        }
                    )
    except OSError:
        return []
    return rows[-_METRICS_TAIL:]


def _usage_derived(usage: dict[str, Any]) -> dict[str, Any]:
    calls = int(usage.get("calls", 0) or 0)
    p = int(usage.get("prompt_tokens", 0) or 0)
    c = int(usage.get("completion_tokens", 0) or 0)
    r = int(usage.get("reasoning_tokens", 0) or 0)
    total = p + c + r
    return {
        "calls": calls,
        "prompt_tokens": p,
        "completion_tokens": c,
        "reasoning_tokens": r,
        "total_tokens": total,
        "avg_tokens": round(total / calls) if calls else 0,
        "reasoning_pct": round(100 * r / total, 1) if total else 0.0,
        "afp": round(float(usage.get("afp", 0.0) or 0.0), 4),
        "updated_at": float(usage.get("updated_at", 0.0) or 0.0),
    }


def _health_summary(state_dir: Path) -> dict[str, Any]:
    probe = read_json(state_dir / "probe_state.json", {}) or {}
    health = read_json(state_dir / "health_state.json", {}) or {}
    return {
        "pending_errors": int(probe.get("pending_errors", 0) or 0),
        "report_retry": int(probe.get("report_retry", 0) or 0),
        "last_report": float(probe.get("last_report", 0.0) or 0.0),
        "last_hist_compact": float(probe.get("last_hist_compact", 0.0) or 0.0),
        "log_offset": int(probe.get("log_offset", 0) or 0),
        "log_initialized": bool(probe.get("log_initialized", False)),
        "report_slot": int(probe.get("report_slot", 0) or 0),
        "health_last_report": float(health.get("last_report", 0.0) or 0.0),
        "last_slot": int(health.get("last_slot", 0) or 0),
    }


def _files_state(state_dir: Path) -> dict[str, dict[str, Any]]:
    names = ["account.json", "ctx.json", "cursor.json", "history.json", "usage.json", "seen.json", "outbox.json"]
    out: dict[str, dict[str, Any]] = {}
    for name in names:
        key = name.replace(".json", "")
        path = state_dir / name
        if path.exists():
            st = path.stat()
            out[key] = {"exists": True, "size_kb": round(st.st_size / 1024, 1), "mtime": float(st.st_mtime)}
        else:
            out[key] = {"exists": False, "size_kb": 0.0, "mtime": 0.0}
    return out


def _os_release() -> dict[str, str]:
    """读取内核版本与发行版名称；非 Linux 或缺失时返回空串。"""
    info = {"kernel": "", "os": ""}
    try:
        with open("/proc/version", encoding="utf-8") as fh:
            info["kernel"] = fh.read().strip()
    except OSError:
        pass
    try:
        with open("/etc/os-release", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("PRETTY_NAME="):
                    info["os"] = line.split("=", 1)[1].strip().strip("'".strip('"'))
                    break
    except OSError:
        pass
    return info


def _audit_rows(state_dir: Path, n: int | None = None) -> list[dict[str, Any]]:
    path = state_dir / "web_audit.jsonl"
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("ts"), (int, float)):
                    rows.append(
                        {
                            "ts": row["ts"],
                            "action": str(row.get("action", "")),
                            "ok": bool(row.get("ok")),
                            "detail": str(row.get("detail", ""))[:80],
                        }
                    )
    except OSError:
        return []
    return rows if n is None else rows[-n:]


def _audit_tail(state_dir: Path, n: int = 20) -> list[dict[str, Any]]:
    return _audit_rows(state_dir, n)


def audit_all(state_dir: Path) -> list[dict[str, Any]]:
    """全量审计记录（导出用），不截断条数。"""
    return _audit_rows(state_dir, None)


def system_payload(settings: Settings, remote_ip: str = "") -> dict[str, Any]:
    """进程 / 资源 / 心跳 / 派生统计快照；全部只读，不暴露凭据。"""
    heartbeat = read_json(settings.state_dir / "heartbeat.json", {}) or {}
    usage = load_usage(settings.state_dir)
    account = load_account(settings.state_dir)
    outbox = ReplyOutbox(settings.state_dir)
    deadletter = read_json(settings.state_dir / "outbox_deadletter.json", []) or []
    history = read_json(settings.state_dir / "history.json", {}) or {}
    history = history if isinstance(history, dict) else {}
    messages = sum(len(v) for v in history.values() if isinstance(v, list))
    hist_rows = _metrics_history(settings.state_dir)

    proc = _proc_status()
    try:
        threads = int(proc.get("Threads", "0").split()[0])
    except (ValueError, IndexError):
        threads = 0
    try:
        rss_mb = round(int(proc.get("VmRSS", "0 kB").split()[0]) / 1024, 1)
    except (ValueError, IndexError):
        rss_mb = 0.0
    mem = _meminfo()
    if hasattr(os, "getloadavg"):
        load1, load5, load15 = os.getloadavg()
    else:
        load1 = load5 = load15 = 0.0
    try:
        disk = shutil.disk_usage(settings.state_dir)
    except OSError:
        disk = shutil.disk_usage(settings.state_dir.parent or Path("/"))
    started = float(heartbeat.get("service_started_at") or 0.0)
    uptime = max(0.0, time.time() - started) if started else 0.0
    latest_cpu = hist_rows[-1]["cpu"] if hist_rows else None

    return {
        "heartbeat": {
            "busy": bool(heartbeat.get("busy", False)),
            "busy_since": float(heartbeat.get("busy_since", 0.0) or 0.0),
            "pid": int(heartbeat.get("pid", 0) or 0),
            "last_poll_at": float(heartbeat.get("last_poll_at", 0.0) or 0.0),
            "loop_at": float(heartbeat.get("loop_at", 0.0) or 0.0),
            "started_at": started,
            "uptime_s": round(uptime, 1),
        },
        "process": {
            "pid": os.getpid(),
            "threads": threads,
            "rss_mb": rss_mb,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "host": socket.gethostname(),
            "uptime_s": round(uptime, 1),
            "os": _os_release()["os"],
            "kernel": _os_release()["kernel"],
        },
        "resource": {
            "cpu_pct": latest_cpu,
            "mem_used_mb": mem["mem_used_mb"],
            "mem_free_mb": round(mem["mem_total_mb"] - mem["mem_used_mb"], 1),
            "mem_total_mb": mem["mem_total_mb"],
            "mem_pct": mem["mem_pct"],
            "load1": round(load1, 2),
            "load5": round(load5, 2),
            "load15": round(load15, 2),
            "disk_free_gb": round(disk.free / (1024**3), 1),
            "disk_used_gb": round((disk.total - disk.free) / (1024**3), 1),
            "disk_total_gb": round(disk.total / (1024**3), 1),
            "disk_pct": round(100 * (disk.total - disk.free) / disk.total, 1) if disk.total else 0.0,
        },
        "stats": {
            "sessions": len(history),
            "messages": messages,
            "pending": outbox.pending_count(),
            "deadletter": len(deadletter) if isinstance(deadletter, list) else 0,
            "calls": int(usage.get("calls", 0)),
            "bound": account is not None,
            "seen": len(read_json(settings.state_dir / "seen.json", []) or []),
        },
        "usage": _usage_derived(usage),
        "runtime": {
            "poll_timeout": settings.poll_timeout,
            "api_timeout": settings.api_timeout,
            "ark_timeout": settings.ark_timeout,
            "history_turns": settings.history_turns,
            "reply_max_chars": settings.reply_max_chars,
            "reply_max_bubbles": settings.reply_max_bubbles,
            "cdn_base": settings.cdn_base,
        },
        "service": {
            "mock": settings.mock,
            "model": settings.ark_model,
            "vision_model": settings.ark_vision_model,
            "time_zone": settings.time_zone,
            "feishu_configured": bool(settings.feishu_webhook),
            "allowed_users": len(settings.allow_users),
        },
        "health": _health_summary(settings.state_dir),
        "files": _files_state(settings.state_dir),
        "audit": _audit_tail(settings.state_dir),
        "geo": geo_for_ip(remote_ip),
        "history": hist_rows,
    }
