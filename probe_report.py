#!/usr/bin/env python3
"""轻量探活；只有真正发送时才采集完整硬件报告。"""
from __future__ import annotations

import json
import os
import platform
import smtplib
import subprocess
import time
from email.header import Header
from email.mime.text import MIMEText
from pathlib import Path

from app.config import load_dotenv
from app.report_utils import (
    boot_id,
    cpu_percent,
    expected_unban,
    fail2ban_details,
    hist_at,
    permanent_blacklist,
    scan_new_errors,
)
from app.store import read_json, write_json, write_text_atomic
from app.usage import load_usage

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LOG = DATA / "bridge.log"
STATE = DATA / "probe_state.json"
HIST = DATA / "metrics_history.jsonl"
HIST_RETAIN_DAYS = 7
HIST_COMPACT_INTERVAL = 6 * 3600
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.example.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))


def sh(*args: str) -> str:
    """执行系统命令并返回标准输出；使用参数列表避免 shell 注入。"""
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def load_state() -> dict:
    """读取探针状态文件；损坏或缺失时返回空状态。"""
    return read_json(STATE, {}) or {}


def save_state(state: dict) -> None:
    """原子写入探针状态，避免中断时留下半份 JSON。"""
    write_json(STATE, state)


def send_alert(subject: str, body: str) -> bool:
    """通过 SMTP SSL 发送邮件告警或详细报告；配置缺失时不报错。"""
    user = os.environ.get("MAIL_USER", "").strip()
    auth = os.environ.get("MAIL_AUTH", "").strip()
    to = os.environ.get("MAIL_TO", "").strip()
    if not (user and auth and to):
        print("邮件配置缺失，跳过发送:", subject)
        return False
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"] = user
    msg["To"] = to
    msg["Subject"] = Header(subject, "utf-8")
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.login(user, auth)
            smtp.sendmail(user, [to], msg.as_string())
        print("邮件已发送:", subject)
        return True
    except Exception as exc:
        print("邮件发送失败:", exc)
        return False


def cpu_static() -> tuple[str, str]:
    """从 /proc/cpuinfo 读取 CPU 型号和主频。"""
    model = mhz = ""
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name") and not model:
                    model = line.split(":", 1)[1].strip()
                elif line.startswith("cpu MHz") and not mhz:
                    mhz = line.split(":", 1)[1].strip()
                if model and mhz:
                    break
    except OSError:
        pass
    return model or "未知", mhz or "未知"


def mem_info() -> dict:
    """读取 /proc/meminfo，返回 MiB 口径的内存、页缓存与 Swap 指标。"""
    fields = {}
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            key, value = line.split(":", 1)
            fields[key] = int(value.strip().split()[0]) // 1024
    cache = fields.get("Buffers", 0) + fields.get("Cached", 0) + fields.get("SReclaimable", 0)
    total = fields["MemTotal"]
    free = fields["MemFree"]
    avail = fields.get("MemAvailable", free)
    # 与当前系统 free 的口径一致：可用内存已综合页缓存和可回收 slab。
    used = total - avail
    swap_total = fields.get("SwapTotal", 0)
    swap_free = fields.get("SwapFree", 0)
    swap_used = swap_total - swap_free
    return {
        "total": total,
        "used": used,
        "free": free,
        "shared": fields.get("Shmem", 0),
        "cache": cache,
        "avail": avail,
        "mem_pct": round(used / total * 100, 1),
        "sw_total": swap_total,
        "sw_used": swap_used,
        "sw_free": swap_free,
        "sw_pct": round(swap_used / swap_total * 100, 1) if swap_total else 0.0,
    }


def snapshot_metrics() -> dict:
    """采集一次 CPU、内存、负载和启动标识，作为历史趋势对比基线。"""
    mem = mem_info()
    load = os.getloadavg()
    model, mhz = cpu_static()
    return {
        "ts": round(time.time(), 2),
        "cpu": cpu_percent(),
        "mem_used": mem["used"],
        "mem_total": mem["total"],
        "mem_avail": mem["avail"],
        "mem_pct": mem["mem_pct"],
        "sw_used": mem["sw_used"],
        "sw_total": mem["sw_total"],
        "sw_pct": mem["sw_pct"],
        "load1": round(load[0], 2),
        "load5": round(load[1], 2),
        "load15": round(load[2], 2),
        "cpu_model": model,
        "cpu_mhz": mhz,
        "boot_id": boot_id(),
    }


def append_snapshot(record: dict, compact: bool = False) -> bool:
    """每次只追加；每 6 小时才裁剪一次，避免反复重写整份历史。"""
    try:
        with HIST.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        if compact:
            cutoff = time.time() - HIST_RETAIN_DAYS * 86400
            kept = []
            with HIST.open(encoding="utf-8") as fh:
                for line in fh:
                    try:
                        item = json.loads(line)
                        if item.get("ts", 0) >= cutoff:
                            kept.append(item)
                    except (ValueError, TypeError, json.JSONDecodeError):
                        continue
            write_text_atomic(HIST, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in kept))
        return True
    except OSError as exc:
        print("快照写入失败:", exc)
        return False


def net_info() -> dict:
    """解析 /proc/net/dev，返回每张网卡的累计收发字节和包数。"""
    result = {}
    with open("/proc/net/dev", encoding="utf-8") as fh:
        for line in fh:
            if ":" not in line:
                continue
            name, raw = line.split(":", 1)
            parts = raw.split()
            result[name.strip()] = {
                "rx": int(parts[0]), "tx": int(parts[8]),
                "rx_pkt": int(parts[1]), "tx_pkt": int(parts[9]),
            }
    return result


def service_detail() -> tuple[str, str, float, str]:
    """返回桥接服务状态、PID、RSS 内存和运行时长。"""
    svc = sh("systemctl", "is-active", "wechat-bridge")
    pid = sh("systemctl", "show", "-p", "MainPID", "--value", "wechat-bridge")
    rss = sh("ps", "-o", "rss=", "-p", pid) if pid.isdigit() else "0"
    etime = sh("ps", "-o", "etime=", "-p", pid) if pid.isdigit() else "-"
    return svc, pid, round(int(rss) / 1024, 1) if rss.isdigit() else 0.0, etime


def heartbeat() -> tuple[float, str, bool, float]:
    """读取桥接主循环心跳，判断长轮询是否中断或仍在忙碌。"""
    raw = read_json(DATA / "heartbeat.json", {}) or {}
    try:
        stamp = float(raw.get("last_poll_at", 0))
    except (TypeError, ValueError):
        stamp = 0.0
    try:
        loop_at = float(raw.get("loop_at", 0))
    except (TypeError, ValueError):
        loop_at = 0.0
    return (
        stamp,
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp)) if stamp else "",
        bool(raw.get("busy")),
        loop_at,
    )


def build_report(issues: list[str], now_str: str, snap: dict) -> str:
    """组装详细服务器邮件报告；issues 非空时在末尾列出异常项。"""
    mem = mem_info()
    disk = sh("df", "-h", "/").splitlines()[1].split()
    svc, pid, rss_mb, etime = service_detail()
    _, last_poll, _, _ = heartbeat()
    usage = load_usage(DATA)
    try:
        f2b = fail2ban_details()
    except Exception:
        f2b = {
            "total_banned": "0",
            "total_failed": "0",
            "cur_count": "0",
            "cur_ips": [],
            "bantime": 3600,
            "last_src": "采集失败",
            "ban_times": {},
            "permanent": {"service": "unknown", "file_ips": set(), "active_ips": set()},
        }
    model, mhz = cpu_static()
    load = (snap.get("load1", 0), snap.get("load5", 0), snap.get("load15", 0))
    lines = [
        f"🖥️ 服务器详细报告  {now_str}",
        "=" * 34,
        "【系统】",
        f"  主机名 : {platform.node()}",
        f"  系统   : {platform.platform()}",
        f"  运行   : 已开机 {sh('uptime', '-p')}",
        f"  架构   : {platform.machine()}",
        "",
        "【CPU】",
        f"  型号   : {model}  @ {mhz} MHz",
        f"  核数   : {os.cpu_count()} vCPU",
        f"  占用   : {snap.get('cpu', 0.0)}%",
        f"  负载   : {load[0]} / {load[1]} / {load[2]}（1/5/15 分钟）",
        "",
        "【内存】",
        f"  总量   : {mem['total']} MiB",
        f"  已用   : {mem['used']} MiB（{mem['mem_pct']}%）",
        f"  空闲   : {mem['free']} MiB",
        f"  缓存   : {mem['cache']} MiB",
        f"  可用   : {mem['avail']} MiB",
        f"  共享   : {mem['shared']} MiB",
        f"  Swap   : 已用 {mem['sw_used']} / {mem['sw_total']} MiB（{mem['sw_pct']}%）",
    ]
    avail_pct = round(mem["avail"] / mem["total"] * 100, 1) if mem["total"] else 0
    health = (
        f"⚠️ 内存偏紧（可用 {avail_pct}%），留意是否需重启/排查泄漏"
        if mem["sw_pct"] > 20 or avail_pct < 15
        else f"✅ 内存正常（可用 {avail_pct}%，Swap 未明显占用）"
    )
    lines += [f"  健康   : {health}", "  ── 趋势对比（较前值）──"]
    for tag, ago in [("1 小时前", 3600), ("5 小时前", 18000), ("24 小时前", 86400)]:
        old = hist_at(HIST, ago)
        if old is None:
            lines.append(f"  {tag} : 无快照（历史不足）")
            continue
        if old.get("boot_id") != snap.get("boot_id"):
            lines.append(f"  {tag}: 跨重启，不比较历史内存")
            continue
        mem_diff = round(snap["mem_used"] - old["mem_used"], 1)
        sw_diff = round(snap["sw_used"] - old["sw_used"], 1)
        mem_arrow = "↑" if mem_diff > 0 else ("↓" if mem_diff < 0 else "持平")
        sw_arrow = "↑" if sw_diff > 0 else ("↓" if sw_diff < 0 else "持平")
        lines.append(
            f"  {tag}: 内存 {old['mem_used']}MiB（{mem_arrow}{abs(mem_diff)}MiB）  "
            f"Swap {old['sw_used']}MiB（{sw_arrow}{abs(sw_diff)}MiB）  负载 {old['load1']}"
        )
    lines += [
        "",
        "【磁盘】",
        f"  挂载点 : {disk[5]}",
        f"  总量   : {disk[1]}",
        f"  已用   : {disk[2]}",
        f"  可用   : {disk[3]}",
        f"  使用率 : {disk[4]}",
        "",
        "【网卡】",
    ]
    for name, item in net_info().items():
        lines.append(
            f"  {name}: 收 {round(item['rx'] / 1024**3, 3)} G（{item['rx_pkt']} 包） / "
            f"发 {round(item['tx'] / 1024**3, 3)} G（{item['tx_pkt']} 包）"
        )
    lines += [
        "",
        "【桥接服务】",
        f"  状态   : {svc}  PID={pid}  已运行 {etime}",
        f"  占用内存: {rss_mb} MB",
        f"  最近轮询: {last_poll or '无记录'}",
        "",
    ]
    permanent = f2b["permanent"]
    lines += [
        "【防爆破 fail2ban】",
        f"  本轮累计: {f2b['total_banned']} 次  当前在封: {f2b['cur_count']} 个",
        f"  失败尝试: {f2b['total_failed']} 次",
        f"  最近爆破源: {f2b['last_src']}",
        "  ── 临时封禁（含封禁/解封时间）──",
    ]
    dynamic = [ip for ip in f2b["cur_ips"] if ip not in permanent["active_ips"]]
    if dynamic:
        for ip in dynamic:
            stamp = f2b["ban_times"].get(ip, "")
            lines.append(f"  {ip} | 封于 {stamp or '时间未记录'} | 预计解封 {expected_unban(stamp, f2b['bantime'])}")
    else:
        lines.append("  无")
    lines.append(f"  ── 永久黑名单（{permanent['service']}，{len(permanent['active_ips'])} 个）──")
    for ip in sorted(permanent["active_ips"], key=lambda x: tuple(int(p) for p in x.split("."))):
        lines.append(f"  {ip} | 最近触发 {f2b['ban_times'].get(ip, '历史时间未记录')} | 永久封禁")
    lines += ["", "【方舟模型用量】", f"  累计调用: {usage['calls']} 次  ≈{round(usage['afp'], 3)} AFP"]
    if issues:
        lines += ["", "⚠️ 异常项："] + [f"  - {issue}" for issue in issues]
    return "\n".join(lines)


def main() -> None:
    """定时探活：采集快照、判断异常，按告警阶梯或半点窗口发送邮件。"""
    load_dotenv()
    state = load_state()
    now = time.time()
    issues: list[str] = []
    snap: dict = {}

    try:
        snap = snapshot_metrics()
        compact = now - state.get("last_hist_compact", 0) >= HIST_COMPACT_INTERVAL
        if append_snapshot(snap, compact) and compact:
            state["last_hist_compact"] = now
    except Exception as exc:
        issues.append(f"系统指标采集失败: {exc}")

    try:
        svc = sh("systemctl", "is-active", "wechat-bridge")
        if svc != "active":
            issues.append(f"桥接服务状态异常: {svc}")
    except Exception as exc:
        issues.append(f"服务状态采集失败: {exc}")

    try:
        last_poll, _, busy, loop_at = heartbeat()
        if not last_poll:
            issues.append("长轮询异常: 没有心跳记录")
        elif busy and loop_at and now - loop_at <= 180:
            pass
        elif now - last_poll > 180:
            issues.append(f"长轮询中断: 最后一次成功轮询距今 {int(now - last_poll)} 秒")
    except Exception as exc:
        issues.append(f"心跳状态采集失败: {exc}")

    try:
        permanent = permanent_blacklist()
        if permanent["service"] != "active":
            issues.append(f"永久黑名单服务异常: {permanent['service']}")
        if permanent["file_ips"] != permanent["active_ips"]:
            issues.append(
                f"永久黑名单未完整加载: 配置 {len(permanent['file_ips'])} / 实际 {len(permanent['active_ips'])}"
            )
    except Exception as exc:
        issues.append(f"永久黑名单采集失败: {exc}")

    latest_dead = 0.0
    try:
        dead = read_json(DATA / "outbox_deadletter.json", []) or []
        latest_dead = max((float(x.get("dead_at", 0)) for x in dead), default=0.0)
        new_dead = latest_dead > state.get("deadletter_seen", 0)
        if new_dead:
            issues.append(f"消息发件箱新增死信，累计记录 {len(dead)} 条，需要检查")
    except Exception as exc:
        issues.append(f"死信记录读取失败: {exc}")

    try:
        state["pending_errors"] = state.get("pending_errors", 0) + scan_new_errors(LOG, state)
        if state["pending_errors"]:
            issues.append(f"桥接新增 {state['pending_errors']} 条 ERROR/Traceback，需要检查")
    except Exception as exc:
        issues.append(f"错误日志扫描失败: {exc}")

    was_alert_active = bool(state.get("last_alert"))
    deliver = False
    regular_report = False
    recovery = False
    subject = ""
    next_stage = 0

    if issues:
        stage = state.get("alert_stage", 0)
        wait = {0: 0, 1: 600, 2: 1800}.get(stage, 7200)
        if now - state.get("last_alert", 0) >= wait:
            deliver = True
            next_stage = min(stage + 1, 3)
            subject = {
                0: "⚠️ 微信桥接异常告警",
                1: "⚠️ 异常未处理提醒（10 分钟）",
                2: "⚠️ 异常仍未处理（30 分钟）",
            }.get(stage, "⚠️ 异常仍未恢复（2 小时）")
        else:
            print("告警冷却中，未重复发送")
    else:
        lt = time.localtime(now)
        slot = lt.tm_hour
        already_sent = state.get("report_slot") == slot
        retry_count = state.get("report_retry", 0)
        # retry=0 表示上一封已成功或本小时尚未尝试，绝不能进入补发。
        # 首次失败后为 1，允许在 33～35 分最多再补发两次；成功立即清零。
        retry_allowed = (
            already_sent
            and 33 <= lt.tm_min <= 35
            and 0 < retry_count < 3
        )
        if 28 <= lt.tm_min <= 32 and not already_sent:
            regular_report = True
            state["report_retry"] = 0
        elif retry_allowed:
            regular_report = True
        if was_alert_active:
            deliver = True
            recovery = True
            subject = "✅ 桥接异常已恢复"
        elif regular_report:
            deliver = True
            subject = "📊 服务器详细报告"
        else:
            print("未到半点，跳过发送")

    if deliver:
        body = build_report(issues, time.strftime("%Y-%m-%d %H:%M:%S"), snap)
        if recovery:
            body = "✅ 之前上报的异常已经恢复。\n\n" + body
        if send_alert(subject, body):
            if regular_report:
                state["last_report"] = now
                state["report_slot"] = time.localtime(now).tm_hour
                state["report_retry"] = 0
                print("半点报告已发送")
            else:
                state["last_alert"] = now
                state["alert_stage"] = next_stage
                state["pending_errors"] = 0
                if latest_dead:
                    state["deadletter_seen"] = latest_dead
                print(f"告警已发送: {subject}")
            if recovery:
                state.pop("alert_stage", None)
                state.pop("last_alert", None)
                print("异常状态已清除")
        elif regular_report:
            state["report_slot"] = time.localtime(now).tm_hour
            state["report_retry"] = state.get("report_retry", 0) + 1
    save_state(state)


if __name__ == "__main__":
    main()
