"""设备登记册与动态白名单：按已批准设备的当前出口 IP 维护 ipset。

安全边界：
- 设备标识为 ANDROID_ID（弱身份因子），只作为放行辅助，不能替代 Web 登录密码。
- 出口 IP 只取 TCP 连接的 ``client_address``，不信任客户端上报的 IP 字段。
- 新设备默认 ``pending``，需在 Web 后台批准后才进入白名单；已批准上限 5 台。
- ipset 只操作 ``web_allowlist``，不碰 SSH 链与永久黑名单。
"""
from __future__ import annotations

import hmac
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from ..store import read_json, write_json

DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
MAX_APPROVED = 5
THROTTLE_SECONDS = 60
IPSET_NAME = "web_allowlist"

_LOCK = threading.Lock()
# 设备级上报节流：device_id -> 上次成功处理时间戳（进程内存即可）。
_last_report: dict[str, float] = {}


class RegistryError(RuntimeError):
    """设备登记业务错误；消息不包含凭据。"""


def _path(state_dir: Path) -> Path:
    return state_dir / "devices.json"


def _load(state_dir: Path) -> dict[str, Any]:
    data = read_json(_path(state_dir), {})
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        return {"devices": {}}
    return data


def _save(state_dir: Path, data: dict[str, Any]) -> None:
    write_json(_path(state_dir), data)


def _validate_device_id(device_id: str) -> str:
    device_id = (device_id or "").strip()
    if not DEVICE_ID_RE.match(device_id):
        raise RegistryError("设备标识格式非法")
    return device_id


def _approved_count(devices: dict[str, dict[str, Any]]) -> int:
    return sum(1 for d in devices.values() if d.get("approved"))


def _ipset(*args: str) -> subprocess.CompletedProcess:
    """调用 ipset；参数走 list，不经过 shell。失败抛 RegistryError。"""
    return subprocess.run(
        ["ipset", *args],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )


def allow_ip(ip: str) -> None:
    res = _ipset("add", IPSET_NAME, ip, "-exist")
    if res.returncode != 0:
        raise RegistryError(f"白名单加入失败：{res.stderr.strip() or res.stdout.strip()}")


def drop_ip(ip: str) -> None:
    if not ip:
        return
    _ipset("del", IPSET_NAME, ip, "-exist")


def rebuild_allowlist(state_dir: Path) -> None:
    """服务启动时按已批准设备的绑定 IP 重建白名单。"""
    data = _load(state_dir)
    _ipset("flush", IPSET_NAME)
    for device_id, item in data["devices"].items():
        if item.get("approved") and item.get("bound_ip"):
            try:
                allow_ip(str(item["bound_ip"]))
            except RegistryError:
                # 单个 IP 重建失败不阻断服务启动，留在登记册待下次上报纠正。
                pass


def list_devices(state_dir: Path) -> list[dict[str, Any]]:
    data = _load(state_dir)
    items: list[dict[str, Any]] = []
    for device_id, item in data["devices"].items():
        items.append(
            {
                "device_id": device_id,
                "label": item.get("label", ""),
                "approved": bool(item.get("approved")),
                "bound_ip": item.get("bound_ip", ""),
                "first_seen_at": item.get("first_seen_at", 0),
                "last_seen_at": item.get("last_seen_at", 0),
            }
        )
    items.sort(key=lambda x: x.get("last_seen_at", 0), reverse=True)
    return items


def approve_device(state_dir: Path, device_id: str) -> dict[str, Any]:
    device_id = _validate_device_id(device_id)
    with _LOCK:
        data = _load(state_dir)
        devices = data["devices"]
        if device_id not in devices:
            raise RegistryError("设备不存在，无法批准")
        if not devices[device_id].get("approved") and _approved_count(devices) >= MAX_APPROVED:
            raise RegistryError(f"已批准设备已达上限 {MAX_APPROVED} 台，请先移除一台")
        devices[device_id]["approved"] = True
        _save(state_dir, data)
        # 批准后立即把当前绑定 IP 加入白名单。
        bound_ip = devices[device_id].get("bound_ip", "")
        if bound_ip:
            allow_ip(bound_ip)
        return {
            "device_id": device_id,
            "approved": True,
            "bound_ip": bound_ip,
        }


def remove_device(state_dir: Path, device_id: str) -> None:
    device_id = _validate_device_id(device_id)
    with _LOCK:
        data = _load(state_dir)
        devices = data["devices"]
        item = devices.pop(device_id, None)
        if item is None:
            raise RegistryError("设备不存在")
        _save(state_dir, data)
        drop_ip(str(item.get("bound_ip", "")))


def register_approved_device(
    state_dir: Path,
    device_id: str,
    label: str,
    remote_ip: str,
) -> dict[str, Any]:
    """扫码绑定：票据校验通过后直接登记为已放行，并把当前 IP 加入白名单。"""
    device_id = _validate_device_id(device_id)
    label = (label or "").strip()[:64]
    if not remote_ip:
        raise RegistryError("缺少来源 IP")
    now = time.time()
    with _LOCK:
        data = _load(state_dir)
        devices = data["devices"]
        item = devices.get(device_id)
        if item is None:
            if _approved_count(devices) >= MAX_APPROVED:
                return {
                    "status": "rejected",
                    "reason": "登记名额已满",
                    "device_id": device_id,
                    "ip": remote_ip,
                }
            devices[device_id] = {
                "label": label,
                "approved": True,
                "bound_ip": remote_ip,
                "first_seen_at": now,
                "last_seen_at": now,
            }
        else:
            item["last_seen_at"] = now
            if label:
                item["label"] = label
            item["bound_ip"] = remote_ip
            item["approved"] = True
        _save(state_dir, data)
        allow_ip(remote_ip)
        return {
            "status": "approved",
            "reason": "已放行",
            "device_id": device_id,
            "ip": remote_ip,
        }


def report_device(
    state_dir: Path,
    device_id: str,
    label: str,
    remote_ip: str,
) -> dict[str, Any]:
    """处理一次设备上报；返回状态与当前绑定 IP。"""
    device_id = _validate_device_id(device_id)
    label = (label or "").strip()[:64]
    if not remote_ip:
        raise RegistryError("缺少来源 IP")

    now = time.time()
    with _LOCK:
        # 同设备节流：窗口期内不重复改规则，直接回当前登记状态。
        last = _last_report.get(device_id, 0.0)
        throttled = (now - last) < THROTTLE_SECONDS

        data = _load(state_dir)
        devices = data["devices"]
        item = devices.get(device_id)

        if item is None:
            if _approved_count(devices) >= MAX_APPROVED:
                return {
                    "status": "rejected",
                    "reason": "登记名额已满",
                    "device_id": device_id,
                    "ip": remote_ip,
                }
            item = {
                "label": label,
                "approved": False,
                "bound_ip": remote_ip,
                "first_seen_at": now,
                "last_seen_at": now,
            }
            devices[device_id] = item
            _save(state_dir, data)
            _last_report[device_id] = now
            return {
                "status": "pending",
                "reason": "设备待批准",
                "device_id": device_id,
                "ip": remote_ip,
            }

        # 已有记录：更新最近上报信息。
        previous_ip = str(item.get("bound_ip", ""))
        item["last_seen_at"] = now
        if label:
            item["label"] = label
        item["bound_ip"] = remote_ip

        if not item.get("approved"):
            _save(state_dir, data)
            _last_report[device_id] = now
            return {
                "status": "pending",
                "reason": "设备待批准",
                "device_id": device_id,
                "ip": remote_ip,
            }

        # 已批准：同步白名单（节流期内跳过规则变更，避免抖动）。
        if not throttled and previous_ip != remote_ip:
            drop_ip(previous_ip)
            allow_ip(remote_ip)
        elif not throttled:
            allow_ip(remote_ip)
        _save(state_dir, data)
        _last_report[device_id] = now
        return {
            "status": "approved",
            "reason": "已放行",
            "device_id": device_id,
            "ip": remote_ip,
        }


def verify_token(settings: Any, provided: str | None) -> bool:
    """常量时间比较上报令牌；未配置令牌时拒绝一切。"""
    secret = getattr(settings, "report_token", "") or ""
    if not secret or not provided:
        return False
    return hmac.compare_digest(provided.strip(), secret)
