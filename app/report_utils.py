"""微信/邮件报告共用的采集函数，避免两套脚本各写一套口径。"""
from __future__ import annotations

import gzip
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path


def _run(args: list[str]) -> str:
    """执行只读系统命令，统一返回去除首尾空白的标准输出。"""
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def cpu_percent(sample: float = 0.3) -> float:
    """采样两次 /proc/stat 计算 CPU 忙时占比；sample 为两次采样间隔秒数。"""
    def snapshot() -> tuple[int, int]:
        with open("/proc/stat", encoding="utf-8") as fh:
            values = [int(x) for x in fh.readline().split()[1:]]
        idle = values[3] + values[4]
        return sum(values) - idle, sum(values)

    busy1, total1 = snapshot()
    time.sleep(sample)
    busy2, total2 = snapshot()
    return round((busy2 - busy1) / (total2 - total1) * 100, 1) if total2 > total1 else 0.0


def boot_id() -> str:
    """读取本机 boot_id，用于判断探针是否经历过重启。"""
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return "unknown"


def hist_at(path: str | Path, ago_sec: float, tolerance: float = 900) -> dict | None:
    """取距离目标时间最近且不超过容差的快照，防止把很久以前的数据冒充 1h 前。"""
    target = time.time() - ago_sec
    best = None
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                    distance = abs(float(rec["ts"]) - target)
                    if distance <= tolerance and (best is None or distance < best[0]):
                        best = (distance, rec)
                except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                    continue
    except (FileNotFoundError, OSError):
        return None
    return best[1] if best else None


def parse_ban_times(log_dir: str | Path = "/var/log") -> dict[str, str]:
    """从 fail2ban 当前/轮转日志提取每个 IP 最近一次 Ban 时间。"""
    result: dict[str, str] = {}
    pattern = re.compile(
        r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+.*\bBan\s+((?:\d{1,3}\.){3}\d{1,3})"
    )
    for path in sorted(Path(log_dir).glob("fail2ban.log*")):
        try:
            if path.suffix == ".gz":
                text = gzip.open(path, "rt", encoding="utf-8", errors="replace").read()
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            match = pattern.search(line)
            if match:
                stamp, ip = match.groups()
                if stamp > result.get(ip, ""):
                    result[ip] = stamp
    return result


def permanent_blacklist() -> dict:
    """读取永久黑名单文件和当前 ipset 活动集合，便于报告比对是否一致。"""
    path = Path("/etc/ipset.permanent")
    file_ips = set()
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "add" and parts[1] == "permanent_blacklist":
                file_ips.add(parts[2])
    except OSError:
        pass
    saved = _run(["/usr/sbin/ipset", "save", "permanent_blacklist"])
    active_ips = set(re.findall(r"^add permanent_blacklist\s+(\S+)\s*$", saved, re.M))
    return {
        "service": _run(["systemctl", "is-active", "permanent-blacklist"]),
        "file_ips": file_ips,
        "active_ips": active_ips,
    }


def fail2ban_details() -> dict:
    """汇总 fail2ban 封禁状态、最近来源和永久黑名单信息。"""
    status = _run(["fail2ban-client", "status", "sshd"])

    def number(label: str) -> str:
        match = re.search(rf"{re.escape(label)}:\s*(\d+)", status)
        return match.group(1) if match else "0"

    match = re.search(r"Banned IP list:\s*(.*)", status)
    current_ips = match.group(1).split() if match else []
    raw_bantime = _run(["fail2ban-client", "get", "sshd", "bantime"])
    try:
        bantime = int(raw_bantime)
    except ValueError:
        bantime = 3600

    sshd_log = _run(["journalctl", "-u", "sshd", "--since", "-30 min", "--no-pager", "-o", "cat"])
    last_src = ""
    for line in sshd_log.splitlines():
        if "Invalid user" in line:
            ips = re.findall(r"(?:\d{1,3}\.){3}\d{1,3}", line)
            if ips:
                last_src = ips[-1]
    return {
        "total_banned": number("Total banned"),
        "total_failed": number("Total failed"),
        "cur_count": number("Currently banned"),
        "cur_ips": current_ips,
        "bantime": bantime,
        "last_src": last_src or "无",
        "ban_times": parse_ban_times(),
        "permanent": permanent_blacklist(),
    }


def read_tail(path: str | Path, max_lines: int = 200, max_bytes: int = 65536) -> list[str]:
    """有界读取日志末尾，避免为了最后 200 行扫描整个文件。"""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            data = fh.read()
    except OSError:
        return []
    return data.decode("utf-8", errors="replace").splitlines()[-max_lines:]


def scan_new_errors(path: str | Path, state: dict, max_read: int = 4 * 1024 * 1024) -> int:
    """只扫描上次偏移之后的新日志，兼容日志改名轮转和 copytruncate。"""
    try:
        stat = os.stat(path)
    except OSError:
        return 0
    inode = stat.st_ino
    offset = state.get("log_offset")
    if state.get("log_inode") != inode or not isinstance(offset, int) or offset > stat.st_size:
        # 第一次建立基线时忽略旧日志；之后检测到轮转则从新文件开头读。
        offset = 0 if state.get("log_initialized") else stat.st_size
    if stat.st_size - offset > max_read:
        offset = stat.st_size - max_read
    count = 0
    try:
        with open(path, "rb") as fh:
            fh.seek(offset)
            data = fh.read(max_read)
    except OSError:
        return 0
    end = data.rfind(b"\n")
    if end < 0:
        state.update({"log_inode": inode, "log_offset": offset, "log_initialized": True})
        return 0
    consumed = data[: end + 1]
    for line in consumed.decode("utf-8", errors="replace").splitlines():
        if re.search(r"ERROR|Traceback|出错", line):
            count += 1
    state.update({
        "log_inode": inode,
        "log_offset": offset + len(consumed),
        "log_initialized": True,
    })
    return count


def expected_unban(ban_time: str, bantime: int) -> str:
    """按封禁时间和 bantime 推算预计解封时间；格式无法解析时返回占位说明。"""
    if not ban_time:
        return "时间未记录"
    try:
        return (datetime.strptime(ban_time, "%Y-%m-%d %H:%M:%S") + timedelta(seconds=bantime)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    except ValueError:
        return "时间未记录"
