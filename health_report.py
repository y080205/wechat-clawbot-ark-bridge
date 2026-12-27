#!/usr/bin/env python3
"""每小时整点采集服务器健康指标，经桥接通道发到微信。"""
import asyncio
import re
import subprocess
import sys
import time
from pathlib import Path

from app.config import get_settings
from app.ilink import IlinkClient, IlinkError
from app.report_utils import cpu_percent, expected_unban, fail2ban_details, hist_at, read_tail
from app.store import load_account, read_json, write_json
from app.usage import load_usage

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
HIST = DATA / "metrics_history.jsonl"
STATE = DATA / "health_state.json"


def sh(cmd: str) -> str:
    """执行一条 shell 命令并返回标准输出；失败调用方按空字符串处理。"""
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


def read_rx_tx() -> tuple[int, int]:
    """读取 eth0 累计收发字节数；/proc/net/dev 是 Linux 内核网络计数。"""
    with open("/proc/net/dev", encoding="utf-8") as fh:
        for line in fh:
            if line.strip().startswith("eth0"):
                parts = line.split()
                return int(parts[1]), int(parts[9])
    return 0, 0


def gb(n: int) -> float:
    """把内核字节计数换算成 GiB。"""
    return round(n / 1024 / 1024 / 1024, 2)


def cmp(hist, key, unit, cur):
    """把当前值与历史快照对比，返回旧值、单位和升降箭头。"""
    if hist is None:
        return "无有效快照"
    old = hist[key]
    diff = round(cur - old, 1)
    arrow = "↑" if diff > 0 else ("↓" if diff < 0 else "持平")
    return f"{old}{unit}（{arrow}{abs(diff)}{unit}）"


def build_text() -> str:
    """采集 CPU/内存/磁盘/网络/服务/防爆破/日志指标，拼成微信整点报文本。"""
    cpu = cpu_percent()
    load = sh("cat /proc/loadavg").split()[:3]
    mi = sh("free -m").split("\n")[1].split()
    mem_total, mem_used = int(mi[1]), int(mi[2])
    mem_pct = round(mem_used / mem_total * 100, 1)
    sw = sh("free -m").split("\n")[2].split()
    sw_used = int(sw[2])
    h1 = hist_at(HIST, 3600)
    du = sh("df -h /").split("\n")[1].split()
    disk_size, disk_used, disk_pct = du[1], du[2], du[4]
    svc = sh("systemctl is-active wechat-bridge")
    pid = sh("systemctl show -p MainPID --value wechat-bridge")
    rss = sh(f"ps -o rss= -p {pid}").strip() if pid.isdigit() else "0"
    rss_mb = round(int(rss) / 1024, 1) if rss.isdigit() else 0
    rx, tx = read_rx_tx()
    f2b = fail2ban_details()

    usage = load_usage(BASE / "data")
    err = sum(
        bool(re.search(r"ERROR|Traceback|出错", line))
        for line in read_tail(BASE / "data/bridge.log")
    )

    permanent = f2b["permanent"]
    lines = [
        f"📊 服务器整点报 {time.strftime('%m-%d %H:%M')}",
        f"CPU 占用 {cpu}%  负载 {'/'.join(load)}",
        f"内存 {mem_used}/{mem_total}MiB（{mem_pct}%） Swap {sw_used}MiB",
        f"1h前内存 {cmp(h1, 'mem_used', 'MiB', mem_used)} / Swap {cmp(h1, 'sw_used', 'MiB', sw_used)}",
        f"硬盘 {disk_used}/{disk_size}（{disk_pct}）",
        f"网卡累计 收 {gb(rx)}G / 发 {gb(tx)}G",
        f"桥接服务 {svc}，占用 {rss_mb}MB",
        f"方舟累计 {usage['calls']} 次，≈{round(usage['afp'], 3)} AFP",
        f"防爆破 本轮封 {f2b['total_banned']} / 当前在封 {f2b['cur_count']}",
        f"永久黑名单 {permanent['service']}，共 {len(permanent['active_ips'])} 个",
        f"最近200行异常 {err} 条",
    ]
    recent = sorted(f2b["ban_times"].items(), key=lambda item: item[1], reverse=True)[:2]
    for ip, stamp in recent:
        kind = "永久" if ip in permanent["active_ips"] else f"临时至 {expected_unban(stamp, f2b['bantime'])[5:16]}"
        lines.append(f"最近封禁 {stamp[5:16]} {ip}（{kind}）")
    if not recent:
        lines.append("最近封禁：无记录")
    return "\n".join(lines)


async def send_report() -> int:
    """按小时去重发送整点微信报告；微信失败时走邮件兜底。"""
    settings = get_settings()
    slot = int(time.time() // 3600)
    state = read_json(STATE, {}) or {}
    if state.get("last_slot") == slot:
        print("本小时已成功发送，跳过")
        return 0

    account = load_account(settings.state_dir)
    if account is None:
        print("未绑定，跳过")
        return 1
    ctx = read_json(settings.state_dir / "ctx.json", {}) or {}
    user_id = (ctx.get("user_id") or account.user_id or "").strip()
    token = (ctx.get("token") or "").strip()
    if not user_id or not token:
        print("无 context_token，需对方先发言")
        return 1

    text = build_text()
    try:
        async with IlinkClient(account.token, account.base_url) as client:
            await client.send_text(user_id, text, token)
    except IlinkError as exc:
        print(f"微信整点报发送失败：{exc}")
        # 微信通道失败时保留邮件兜底，不让监控静默消失。
        from probe_report import send_alert
        send_alert("⚠️ 微信整点报发送失败", f"{text}\n\n微信发送错误：{exc}")
        return 1

    write_json(STATE, {"last_slot": slot, "last_report": time.time()})
    print("已发送整点报")
    return 0


def main():
    sys.exit(asyncio.run(send_report()))


if __name__ == "__main__":
    main()
