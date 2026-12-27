# 部署到 Android / Termux / Deploy on Android via Termux

中文：让 Android 平板或手机在 Termux 中运行桥接服务。全程约 20 分钟，命令可直接复制。

English: Run the bridge on an Android tablet or phone through Termux. The setup takes about 20 minutes; commands can be copied directly.

## 0. 先决条件 / Prerequisites

- 设备保持充电并连接 WiFi。Keep the device charging and connected to Wi-Fi.
- 若已有云端实例运行，先停掉旧实例，避免两边同时回复：
  If a cloud instance is already running, stop it first to avoid duplicate replies:
  ```bash
  pkill -f "cli[.]py run"
  pkill -f keepalive
  ```
- iLink 使用出站长轮询，设备不需要公网 IP 或端口映射，能联网即可。
  iLink uses outbound long polling; no public IP or port mapping is required.

## 1. 安装 Termux / Install Termux

1. 从 F-Droid 安装 Termux；应用商店或 Play 版 Termux 可能已停止维护，安装依赖时容易报错。
   Install Termux from F-Droid. Play-store or older Termux builds may be unmaintained and fail during dependency installation.
2. 同样在 F-Droid 安装 Termux:Boot，用于开机自启。
   Install Termux:Boot from F-Droid for boot autostart.

## 2. 放开后台限制 / Allow Background Operation

不同品牌的省电策略差异很大。若系统长时间锁屏后杀掉 Termux，按系统设置逐项检查：

Battery-saving policies differ by vendor. If the system kills Termux after the screen locks, check these settings:

1. 允许 Termux 完全后台运行。Allow Termux to run in the background unrestricted.
2. 允许自启动和关联启动。Allow self-start and associated startup.
3. 在最近任务列表中锁定 Termux。Lock Termux in the recent-task list.
4. 关闭睡眠待机优化或电池优化中对应限制。Disable sleep/standby optimization or the corresponding battery restriction.
5. 对 Termux:Boot 重复上述权限检查。Repeat the same checks for Termux:Boot.

## 3. 放入项目 / Place the Project

1. 把仅含代码的 `wechat-ark-bridge.tar.gz` 下载到设备下载目录。该包不应包含 `.env`、微信账号、API Key、聊天历史或日志。
   Download the code-only `wechat-ark-bridge.tar.gz` to the device download folder. It must not contain `.env`, WeChat account data, API keys, chat history, or logs.
2. 打开 Termux，执行：Open Termux and run:

```bash
termux-setup-storage
pkg update -y && pkg install -y python
cd ~
tar -xzf ~/storage/downloads/wechat-ark-bridge.tar.gz
cd wechat-ark-bridge
bash deploy/android/setup.sh
```

`setup.sh` 会安装 httpx、segno，注册开机自启脚本，并检查当前状态。
`setup.sh` installs httpx and segno, registers the boot script, and checks current status.

## 4. 填配置并绑定微信 / Configure and Bind WeChat

```bash
cd ~/wechat-ark-bridge
cp .env.example .env
chmod 600 .env
nano .env                 # 填写 ARK_API_KEY，并确认 ARK_BASE_URL 与网关匹配
                          # Fill ARK_API_KEY; confirm ARK_BASE_URL matches the gateway.
python cli.py login       # 微信扫码；凭据只保存在本机 data/account.json
                          # Scan the WeChat QR; credentials stay in local data/account.json.
python cli.py status
bash deploy/android/start.sh
```

迁移前必须先停掉旧进程，确认新端只启动一份。不要从旧压缩包或聊天工具复制 `account.json`；重新扫码可避免把旧凭据带到新设备。

Stop the old process before migration and verify only one instance starts. Do not copy `account.json` from an old archive or chat tool; rescan the QR code to avoid moving old credentials to the new device.

## 5. 保活 / Wake Lock

```bash
termux-wake-lock
```

`start.sh` 也会尝试自动获取 wake lock；`keepalive-termux.sh` 会在进程退出 5 秒后重启。安装 Termux:Boot 并完成权限设置后，设备重启会自动拉起服务。

`start.sh` also tries to acquire a wake lock; `keepalive-termux.sh` restarts the process 5 seconds after exit. After Termux:Boot and permissions are set up, the service starts automatically after reboot.

## 6. 日常维护 / Maintenance

| 想干什么 / Task | 命令（在 `~/wechat-ark-bridge` 下）/ Command in `~/wechat-ark-bridge` |
| --- | --- |
| 查看是否在运行 / Check status | `python cli.py status` |
| 手动启动 / Start manually | `bash deploy/android/start.sh` |
| 停止服务 / Stop service | `pkill -f "cli[.]py run"; pkill -f keepalive` |
| 查看日志 / View logs | `tail -f data/bridge.log` |
| 调整语气 / Adjust persona | 编辑 `prompts/persona.txt`，然后重启 / Edit `prompts/persona.txt`, then restart |
| 修改配置 / Change config | 编辑 `.env`，然后重启 / Edit `.env`, then restart |

## 7. 已知短板 / Known Limitations

- 锁屏和省电策略是主要风险：即使加入白名单，长时间不用仍可能被系统清理。隔一段时间发一条测试消息即可判断是否被杀。
  Screen lock and battery-saving policies are the main risks; even allowlisted apps may be cleaned after idle periods. Send a test message periodically to verify the bridge is alive.
- 设备关机、断网或 Termux 被杀时桥接会中断；重连后长轮询会补收消息。
  The bridge stops when the device powers off, loses network, or Termux is killed; long polling catches up after reconnect.
- 设备绑定较强，更换设备通常需要重新部署和扫码绑定。
  The binding is device-specific; replacing the device usually requires redeployment and QR login.
- 需要 7×24 稳定运行时，云服务器或 VPS 通常比手机/平板方案更合适。
  For 24/7 stability, a cloud server or VPS is usually preferable to a phone or tablet.
