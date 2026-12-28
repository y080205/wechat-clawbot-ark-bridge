"""命令行入口：python cli.py login | run | status | ping。"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import logging
import sys
from pathlib import Path

from app.bot import run as run_bot
from app.config import ROOT, SettingsError, get_settings
from app.ilink import IlinkClient, IlinkError
from app.store import Account, load_account, save_account
from app.web import run_web

log = logging.getLogger("wechat-bridge")


def _setup_log(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # 长轮询每十几秒一条 HTTP INFO 没有诊断价值；存活由 heartbeat.json 记录。
    logging.getLogger("httpx").setLevel(logging.INFO if verbose else logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.INFO if verbose else logging.WARNING)


async def do_login(wait_seconds: int, verbose: bool) -> int:
    """生成二维码、轮询扫码状态，确认后把绑定凭据写入 data/account.json。"""
    settings = get_settings()
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    async with IlinkClient(timeout=15) as client:
        try:
            data = await client.get_bot_qrcode()
        except IlinkError as exc:
            print(f"获取二维码失败：{exc}")
            return 1

        qrcode = data.get("qrcode") or ""
        content = data.get("qrcode_img_content") or ""
        if not qrcode:
            print(f"微信没有返回 qrcode：{data}")
            return 1

        qr_png = _render_qr(content, settings.state_dir / "qr.png")
        print("\n===== 用手机微信扫码绑定 =====")
        print(f"二维码链接：{content}")
        if qr_png:
            print(f"二维码图片：{qr_png}")
        print("（微信需已更新到带 ClawBot 插件的版本，并在 我-设置-插件 里启用）")
        print(f"等待扫码，最多 {wait_seconds} 秒……\n")

        base_url = client.base_url
        deadline = dt.datetime.now() + dt.timedelta(seconds=wait_seconds)
        last_status = ""
        while dt.datetime.now() < deadline:
            try:
                status = await client.get_qrcode_status(qrcode, timeout=35)
            except IlinkError as exc:
                if verbose:
                    print(f"[poll] {exc}")
                await asyncio.sleep(1)
                continue

            state = (status.get("status") or "").strip()
            if state != last_status:
                print(f"[状态] {state or 'wait'}")
                last_status = state

            if state == "scaned_but_redirect":
                host = status.get("redirect_host")
                if host:
                    client.base_url = f"https://{host}/"
                    print(f"[状态] 切换到 {client.base_url}")
                await asyncio.sleep(1)
                continue

            if state == "confirmed":
                token = (status.get("bot_token") or "").strip()
                if not token:
                    print("绑定返回里没有 bot_token，重来一次")
                    return 1
                account = Account(
                    {
                        "bot_token": token,
                        "baseurl": status.get("baseurl") or base_url,
                        "ilink_bot_id": status.get("ilink_bot_id") or "",
                        "ilink_user_id": status.get("ilink_user_id") or "",
                        "bound_at": dt.datetime.now().isoformat(timespec="seconds"),
                    }
                )
                save_account(settings.state_dir, account)
                print("\n✅ 绑定成功")
                print(f"   bot_id    : {account.bot_id}")
                print(f"   baseurl   : {account.base_url}")
                print(f"   凭据文件  : {settings.state_dir / 'account.json'}")
                print("\n现在可以启动服务：python cli.py run")
                return 0

            if state in {"expired", "binded_redirect"}:
                if state == "binded_redirect":
                    print("这个微信号之前已绑定过本通道，重新发起 login 即可换新会话")
                else:
                    print("二维码已过期，重新执行 python cli.py login")
                return 1

            await asyncio.sleep(1)

    print("等待超时，二维码已失效，重新执行 python cli.py login")
    return 1


def _render_qr(content: str, path: Path) -> str | None:
    """把二维码链接渲染成 PNG；渲染失败时只保留链接，不阻断扫码流程。"""
    if not content:
        return None
    try:
        import segno
    except ImportError:
        return None
    try:
        segno.make(content, error="m").save(str(path), scale=6, border=2)
        return str(path)
    except Exception:  # 二维码渲染失败不影响扫码链接
        return None


def do_status() -> int:
    """打印当前配置、绑定状态、模型和飞书转发是否可用。"""
    settings = get_settings()
    account = load_account(settings.state_dir)
    print(f"配置文件 : {ROOT / '.env'}")
    print(f"状态目录 : {settings.state_dir}")
    if account:
        print(f"微信绑定 : 已绑定  bot={account.bot_id}  user={account.user_id}")
        print(f"gateway  : {account.base_url}")
        print(f"绑定时间 : {account.bound_at}")
    else:
        print("微信绑定 : 未绑定（先执行 python cli.py login）")
    key = "已配置" if settings.ark_api_key else "未配置（会走本地模拟回复）"
    print(f"豆包 Key : {key}  模型={settings.ark_model}")
    print(f"飞书转发 : {'已配置' if settings.feishu_webhook else '未配置'}")
    return 0


async def do_ping() -> int:
    """只检查 iLink 网关能否连通，不发送任何用户消息。"""
    async with IlinkClient(timeout=10) as client:
        try:
            data = await client.get_bot_qrcode()
        except IlinkError as exc:
            print(f"❌ 连不上微信 iLink 网关：{exc}")
            return 1
    print(f"✅ iLink 网关可用，返回 qrcode={str(data.get('qrcode'))[:12]}…")
    return 0


async def do_models() -> int:
    """查询方舟 Key 可用的对话模型，并标出当前配置模型。"""
    from app.doubao import DoubaoError, list_models

    settings = get_settings()
    try:
        items = await list_models(settings)
    except DoubaoError as exc:
        print(f"❌ {exc}")
        return 1
    chat_models = [m for m in items if (m.get("api_supported") or {}).get("chat/completions")]
    print(f"可用对话模型 {len(chat_models)} 个（当前使用 {settings.ark_model}）：")
    for m in sorted(chat_models, key=lambda x: x.get("id", "")):
        ctx = m.get("context_window")
        mark = " ←当前" if m.get("id") == settings.ark_model else ""
        print(f"  {m.get('id'):40s} ctx={ctx}{mark}")
    return 0


async def do_say(text: str) -> int:
    """主动发送：复用最近一条消息的 context_token。

    iLink 的硬约束：每次发送必须带用户消息里的 context_token，且会话有 24 小时窗口。
    所以这是「窗口内主动」，不是推送服务。
    """
    from app.store import read_json

    settings = get_settings()
    account = load_account(settings.state_dir)
    if account is None:
        print("还没绑定微信账号，先 login")
        return 1
    ctx = read_json(settings.state_dir / "ctx.json", {}) or {}
    user_id = (ctx.get("user_id") or account.user_id or "").strip()
    token = (ctx.get("token") or "").strip()
    if not user_id or not token:
        print("没有可用的 context_token：需要对方先发一条消息")
        return 1
    async with IlinkClient(account.token, account.base_url) as client:
        try:
            await client.send_text(user_id, text, token)
        except IlinkError as exc:
            print(f"发送失败：{exc}")
            return 1
    print(f"已发送给 {user_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="微信 ClawBot 桥接服务")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_login = sub.add_parser("login", help="扫码绑定微信")
    p_login.add_argument("--wait", type=int, default=300, help="等待扫码秒数")
    p_login.add_argument("-v", "--verbose", action="store_true")

    p_run = sub.add_parser("run", help="启动长轮询服务")
    p_run.add_argument("-v", "--verbose", action="store_true")

    sub.add_parser("status", help="查看绑定与配置状态")
    sub.add_parser("ping", help="测试 iLink 网关连通性")
    sub.add_parser("models", help="列出当前 Key 可用的对话模型")

    p_say = sub.add_parser("say", help="主动给最后发消息的人推一条（复用 context_token）")
    p_say.add_argument("text", help="要发送的内容")

    sub.add_parser("web", help="启动可操作 Web 控制台")

    args = parser.parse_args(argv)
    _setup_log(getattr(args, "verbose", False))

    if args.cmd == "login":
        return asyncio.run(do_login(args.wait, args.verbose))
    if args.cmd == "run":
        try:
            settings = get_settings()
        except SettingsError as exc:
            print(f"配置错误：{exc}")
            return 2
        try:
            asyncio.run(run_bot(settings))
        except KeyboardInterrupt:
            print("已停止")
        return 0
    if args.cmd == "status":
        return do_status()
    if args.cmd == "ping":
        return asyncio.run(do_ping())
    if args.cmd == "models":
        return asyncio.run(do_models())
    if args.cmd == "say":
        return asyncio.run(do_say(args.text))
    if args.cmd == "web":
        try:
            settings = get_settings()
        except SettingsError as exc:
            print(f"配置错误：{exc}")
            return 2
        run_web(settings)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
