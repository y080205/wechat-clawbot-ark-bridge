# wechat-clawbot-ark-bridge

![License](https://img.shields.io/badge/license-Apache--2.0-blue)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Tests](https://img.shields.io/badge/tests-59%20passed-brightgreen)

中文说明：把微信消息接入火山方舟（Ark / OpenAI 兼容协议）模型的自建桥接服务，并支持把消息转发到飞书自定义群机器人。

English: A self-hosted bridge that forwards WeChat messages to an Ark-compatible (OpenAI-compatible) chat model. It can also relay selected messages to a Feishu custom group bot.

项目走微信官方 ClawBot / iLink 通道，不依赖个人号 hook、公众号或微信客服。账号、套餐和接口规则仍以微信与火山方舟最新条款为准。

This project uses the official WeChat ClawBot / iLink channel. It does not rely on personal-account hooks, official accounts, or WeChat customer-service bots. Account, plan, and API rules remain subject to the latest WeChat and Volcengine Ark terms.

## 项目定位 / Positioning

这是一个**轻量、可读、可二次开发的 Python 自托管桥接示例**：

This is a lightweight, readable, and hackable self-hosted Python bridge example:

- 微信侧通过 ClawBot / iLink 长轮询收发消息。
  The WeChat side uses ClawBot / iLink long polling to receive and send messages.
- 模型侧直连 OpenAI 兼容协议，可接入 Ark / 火山方舟及其他兼容同一协议的模型服务。
  The model side speaks the OpenAI-compatible protocol, so it can work with Ark / Volcengine and other compatible model providers.
- 附加飞书群机器人转发、用量统计、健康探活、历史快照和邮件告警。
  It also includes Feishu group relay, usage accounting, health probes, history snapshots, and email alerts.

它不是大而全的 Bot 框架：内置一个带登录认证的可操作 Web 控制台，可查看状态、改运行参数、清理会话和做模型调试；但不提供插件市场、多用户运营或服务器级运维后台，也不在 Web 上展示聊天记录原文。

It is not a full-featured Bot framework. It ships a login-protected web console for status, runtime settings, session cleanup, and model debugging; it has no plugin marketplace, no multi-user operation, no server-level admin, and does not expose raw chat history.

## 适合谁 / Who This Is For

- 想参考一个自托管微信 Bot 完整链路的人：登录、长轮询、上下文、模型调用、回复拆分、失败续传。
  People who want a complete reference implementation of a self-hosted WeChat bot: login, long polling, context, model calls, reply splitting, and failure recovery.
- 需要把 OpenAI 兼容模型接到微信，同时保留飞书转发和运行告警的个人用户。
  Individual users who want to connect an OpenAI-compatible model to WeChat with Feishu relay and operational alerts.
- 学习 Python 后端服务、持久化状态、HTTP 客户端和单元测试写法的学生或开发者。
  Students or developers learning Python backend services, persisted state, HTTP clients, and unit testing.

## 不适合谁 / Not For

- 需要开箱即用、多用户运营、群管理和插件生态的团队。
  Teams that need a ready-to-run multi-user bot, group management, and a plugin ecosystem.
- 希望依赖个人号 hook、PC RPA 或微信客户端自动化的方案。
  Projects relying on personal-account hooks, PC RPA, or WeChat client automation.
- 把本项目直接作为生产客服系统使用，而不复核通道条款、账号权限和数据留存策略的人。
  Anyone who treats this repository as a production customer-service system without reviewing channel terms, account permissions, and data-retention policy.

## 功能 / Features

- 微信文字对话，保留最近多轮上下文。
  WeChat text chat with a retained recent-turn history.
- 图片消息下载、解密后发送给多模态模型。
  Download and decrypt image messages before sending them to a multimodal model.
- `/fs 内容` 转发到飞书群机器人。
  Use `/fs <message>` to forward text to a Feishu group bot.
- 发件箱续传：回复生成后逐条发送并保存进度，进程重启后从断点继续。
  Outbox resume: replies are sent bubble by bubble with persisted progress; after a restart, unsent bubbles resume from the saved state.
- 用量统计、历史快照、健康探活和邮件告警接口。
  Usage statistics, historical snapshots, health probes, and email alerts.
- 内置带认证的 Web 控制台：概览、模型调试、配置覆盖、会话管理和系统操作，玻璃风单页界面。
  Built-in login-protected web console: dashboard, model debug, config overrides, session management, and system actions in a glassmorphism single-page UI.
- 配置写入独立覆盖文件，主循环每轮重载，改完即时生效；凭据只做掩码展示，不在页面回显明文。
  Config writes to a separate override file reloaded by the main loop; credentials are masked and never shown in plaintext.
- Termux 看护脚本与 systemd 服务模板。
  Termux keepalive scripts and a systemd service template.

## 链路 / Flow

```text
手机微信 ── ClawBot / iLink ──> ilinkai.weixin.qq.com
                                      ▲ long polling: getupdates / sendmessage
                                      │
                           cli.py run bridge process (local)
                                      ├──> Ark /chat/completions
                                      └──> Feishu custom group webhook
```

## 与其他方案的区别 / How It Compares

| 方案类型 | 代表项目 | 主要特点 | 本项目位置 |
| --- | --- | --- | --- |
| 综合 Bot 框架 / 平台 | CowAgent、AnyModelBot、nekro-agent、openilink-hub | 多通道、插件、管理后台和生态完整 | 本项目不拼广度，聚焦单链路轻量示例 |
| Agent 通道桥 | CodexBridge、hermesclaw、Claude Code 微信通道、Muse 桥 | 通常绑定 Claude Code、Codex、DSH、Muse、OpenClaw 等 Agent 运行时 | 本项目直连 OpenAI/Ark 兼容模型，不绑定特定 Agent 客户端 |
| iLink SDK / 推送 API | WeClawBot-API、weilink、weixin-bot-sdk | 提供协议层收发能力，不包含完整对话上下文、发件箱和告警 | 本项目提供从消息接入到回复续传、探活告警的完整链路 |
| 老一代个人号 / RPA 方案 | wechaty、itchat、wxauto 等 | 依赖个人号协议或 PC 客户端自动化，账号风险更高 | 本项目走 ClawBot / iLink 官方长轮询，不做个人号 hook |

## 目录结构 / Directory

```text
app/
  bot.py          # 桥接主循环 / Main bridge loop
  router.py       # 命令、上下文与回复拆分 / Commands, context, reply splitting
  doubao.py       # Ark 模型调用与续写 / Ark model call and continuation
  ilink.py        # iLink HTTP 客户端 / iLink HTTP client
  feishu.py       # 飞书签名与 Webhook 转发 / Feishu sign and webhook relay
  media.py        # 图片下载与 AES-ECB 解密 / Image download and AES-ECB decryption
  store.py        # 账号、历史、游标、发件箱持久化 / Account, history, cursor, outbox storage
  outbox.py       # 待发送消息与气泡进度 / Pending replies and bubble progress
  usage.py        # 调用次数与 token 统计 / Call count and token accounting
  web/            # Web 控制台：认证、覆盖配置、写操作与单页界面 / Console: auth, overrides, actions, SPA
  report_utils.py # 健康报告公共工具 / Shared health-report helpers
deploy/
  wechat-bridge.service   # systemd 模板 / systemd template
  android/                # Termux 部署脚本与说明 / Termux scripts and docs
apk/                      # Android 上报客户端源码（扫码绑定 + 定时上报）/ Android report client
prompts/persona.txt        # 示例人格提示词 / Example persona prompt
tests/test_bridge.py       # 桥接单元测试 / Bridge unit tests
tests/test_web.py          # 控制台登录鉴权、配置脱敏与写操作测试 / Console auth, redaction, and action tests
health_report.py           # 整点微信健康报告 / Hourly WeChat health report
probe_report.py            # 定时探活、快照与邮件告警 / Probe, snapshots, email alerts
```

## 前置条件 / Prerequisites

1. 微信客户端已安装并启用 ClawBot 插件（入口以微信实际版本为准）。
   The WeChat client has the ClawBot plugin enabled; the entry point may differ by client version.
2. 火山方舟 API Key、模型 ID 或推理接入点 ID。
   An Ark API key, model ID, or inference endpoint ID.
3. 可选：飞书目标群自定义机器人 Webhook；若开启签名校验，再准备签名 Secret。
   Optional: a Feishu custom bot webhook. Prepare the signing secret only if signature verification is enabled.

## 快速开始 / Quick Start

```bash
python3.11 -m venv .venv
./.venv/bin/pip install -r requirements-server.txt
cp .env.example .env
chmod 600 .env
# 编辑 .env，填写 ARK_API_KEY、ARK_MODEL 等配置
# Edit .env and fill ARK_API_KEY, ARK_MODEL, and related settings.
./.venv/bin/python cli.py login
./.venv/bin/python cli.py run
```

测试依赖单独安装 / Install test dependencies separately:

```bash
./.venv/bin/pip install -r requirements-dev.txt
PYTHONPATH=. ./.venv/bin/python -m pytest -q
```

### systemd 部署 / systemd Deployment

`deploy/wechat-bridge.service` 是模板。安装前按实际部署目录修改 `WorkingDirectory`、`ExecStart` 和日志路径；生产环境建议使用专用普通用户而不是 root。

`deploy/wechat-bridge.service` is a template. Before installation, update `WorkingDirectory`, `ExecStart`, and log paths to your real deployment directory. Production deployments should use a dedicated unprivileged user rather than root.

```bash
sudo cp deploy/wechat-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wechat-bridge
```

### Android / Termux

见 `deploy/android/README.md`。Termux 方案适合个人设备测试；需要 7×24 稳定运行时，云服务器或 VPS 通常更可靠。

See `deploy/android/README.md`. Termux is suitable for personal-device testing; a cloud server or VPS is usually more reliable for 24/7 operation.

### Android 上报客户端 / Android report client

`apk/` 是配套的安卓上报客户端：App 取本机 ANDROID_ID 与出口 IP 上报到服务端，支持在 Web 控制台「设备」页扫码一键绑定，也可在 App 内打开控制台 WebView。打包前需按 `apk/README.md` 填好服务器地址、上报令牌与网络安全配置。

预编译的脱敏 debug 包（服务器地址占位、令牌留空，不含真实凭据）通过 GitHub Release 分发：

- Release：https://github.com/y080205/wechat-clawbot-ark-bridge/releases/tag/v1.0.2-beta
- APK：`yushu-bridge-v1.0.2-beta-debug.apk`

The `apk/` client reports the device ANDROID_ID and outbound IP to the server, supports QR-code one-tap binding from the web console, and embeds a WebView to open the console. Prebuilt sanitized debug APKs are published on GitHub Release; fill in your own host and token before packaging.

## 常用命令 / CLI

| 命令 / Command | 作用 / Purpose |
| --- | --- |
| `python cli.py login` | 生成二维码并等待扫码绑定 / Show QR code and wait for login |
| `python cli.py run` | 前台运行桥接服务 / Run the bridge in the foreground |
| `python cli.py status` | 查看绑定状态、模型和飞书配置 / Show binding, model, and Feishu configuration |
| `python cli.py ping` | 测试 iLink 网关连通性 / Check iLink gateway reachability |
| `python cli.py say "文本"` | 复用最近一条消息的 context_token 主动发一条 / Send one message with the latest context token |
| `python cli.py web` | 启动可操作 Web 控制台 / Start the web control console |

### Web 控制台 / Web Console

控制台由 `python cli.py web` 启动，浏览器打开 `/`；未登录只显示登录页，登录后访问各 JSON API。概览页每 10 秒自动刷新。

The console runs with `python cli.py web`. Open `/` in a browser; unauthenticated visitors see only the login page, and all JSON APIs require a valid session. The dashboard refreshes every 10 seconds.

**登录认证 / Authentication**

- 用 `WEB_USER`（默认 `admin`）和 `WEB_PASSWORD` 登录；会话是内存里的随机票据，通过 HttpOnly Cookie 传递，服务重启后需要重新登录。
  Login with `WEB_USER` (default `admin`) and `WEB_PASSWORD`. The session is an in-memory random token carried by an HttpOnly cookie; it expires on restart.
- **未设置 `WEB_PASSWORD` 时面板锁定**，无法登录。请务必设置强随机密码，不要留空。
  The panel is locked when `WEB_PASSWORD` is empty. Always use a strong random password; do not leave it blank.

**访问规则 / Access rules**

- **默认只监听本机**（`WEB_HOST=127.0.0.1`），不对外暴露。
  **Loopback only by default** (`WEB_HOST=127.0.0.1`); it is not reachable from outside the host.
- 在云服务器上使用，推荐用 SSH 本地隧道把端口转发到本机，再访问 `http://127.0.0.1:8080/`：
  On a cloud server, prefer an SSH local tunnel, then open `http://127.0.0.1:8080/`:

  ```bash
  ssh -L 8080:127.0.0.1:8080 <user>@<server>
  ```

- 确实需要公网访问时，再把 `WEB_HOST` 改为 `0.0.0.0`，并确认 `WEB_PASSWORD` 足够强；写操作面板一旦暴露，等同把 Bot 控制权交出。
  If public access is genuinely required, set `WEB_HOST=0.0.0.0` and use a strong `WEB_PASSWORD`; an exposed write console is equivalent to handing over Bot control.

**控制台能力 / What it can do**

- 概览：绑定状态、心跳、用量、发件箱、死信。
  Dashboard: binding, heartbeat, usage, outbox, dead letters.
- 调试对话：在页面直接调用当前模型，不读取、不写入微信历史。
  Debug chat: call the current model from the page without touching WeChat history.
- 配置：修改模型、温度、思考开关、历史轮次、回复字数/气泡、昵称、时区、飞书前缀和白名单；保存到独立覆盖文件，主循环下一轮生效。
  Config: edit model, temperature, thinking, history turns, reply limits, nickname, timezone, Feishu prefix, and allowlist; saved to an override file and applied next main-loop pass.
- 会话：查看各会话轮次，清空指定用户上下文。
  Sessions: list per-session turns and clear a given user's context.
- 系统：测试 iLink 网关、推送飞书测试消息、复用最近 context_token 主动发一条、重置用量、清除死信、查看日志尾部。
  System: test the iLink gateway, send a Feishu test message, proactively send one message with the latest context token, reset usage, clear dead letters, and tail logs.

**安全边界 / Security boundaries**

- API 不返回 API Key、bot/context token、飞书 webhook、SMTP 授权码、密码或完整账号标识；凭据在配置页只显示掩码，留空表示不修改。
  The API never returns API keys, bot/context tokens, Feishu webhooks, SMTP codes, passwords, or full identifiers; secrets are masked in the config page, and a blank field means "leave unchanged".
- 控制台不在 Web 上提供：查看聊天记录原文、SSH/系统运维、启停服务器、解绑删号。
  The console does not expose: raw chat history, SSH/server administration, service restart, or account unbinding.
- 敏感写操作会写入 `data/web_audit.jsonl` 审计日志（不含凭据和消息原文）。
  Sensitive actions are recorded in `data/web_audit.jsonl` (no credentials or message content).

## 微信内用法 / In WeChat

| 输入 / Input | 行为 / Behavior |
| --- | --- |
| 任意文字 / Any text | 交给模型回答，带上下文 / Answer with context |
| `/fs 内容` | 转发到飞书群 / Forward to Feishu group |
| `/reset` | 清空当前对话上下文 / Clear current session context |
| `/status` | 查看桥接状态 / Show bridge status |
| `/help` | 用法说明 / Show help |

## 配置项 / Configuration

完整示例见 `.env.example`。Full examples are in `.env.example`.

| 变量 / Variable | 说明 / Description |
| --- | --- |
| `ARK_API_KEY` | 火山方舟 API Key；留空且 `MOCK=false` 时模型调用不可用 / Ark API key; model calls fail when empty and `MOCK=false` |
| `ARK_BASE_URL` | Ark 网关地址，套餐网关与按量网关 Key 不通用 / Ark gateway URL; plan and pay-as-you-go keys are not interchangeable |
| `ARK_MODEL` | 模型 ID 或推理接入点 ID（`ep-xxx`）/ Model ID or inference endpoint ID |
| `ARK_VISION_MODEL` | 图片模型；留空则复用 `ARK_MODEL` / Image model; falls back to `ARK_MODEL` |
| `ARK_THINKING` | `auto` / `on` / `off` 思考开关 / Thinking mode switch |
| `FEISHU_WEBHOOK` | 飞书自定义机器人地址 / Feishu custom bot webhook |
| `FEISHU_SECRET` | 飞书签名校验 Secret，未开启则留空 / Feishu signing secret; leave empty if disabled |
| `HISTORY_TURNS` | 保留最近几轮上下文，默认 6 / Recent turns kept; default 6 |
| `REPLY_MAX_CHARS` | 单条回复最大字数，默认 600 / Max characters per reply; default 600 |
| `REPLY_MAX_BUBBLES` | 单次回复最多拆几条，默认 3 / Max bubbles per reply; default 3 |
| `TIME_ZONE` | 注入模型回答的时区，默认 `Asia/Shanghai` / Time zone injected into model prompts |
| `ALLOW_USER_IDS` | 用户白名单，逗号分隔；留空时回退绑定用户，再为空则拒绝启动 / Comma-separated allowlist; falls back to bound user |
| `WEB_HOST` | 控制台监听地址，默认 `127.0.0.1`；要远程访问才改成 `0.0.0.0` / Console bind address; loopback by default |
| `WEB_PORT` | 控制台端口，默认 `8080` / Console port; default 8080 |
| `WEB_USER` | 控制台登录用户名，默认 `admin` / Console login username; default `admin` |
| `WEB_PASSWORD` | 控制台登录密码；留空则面板锁定，无法登录 / Console password; empty locks the panel |
| `MAIL_USER` / `MAIL_AUTH` / `MAIL_TO` | 邮件告警账号、SMTP 授权码和收件人 / Alert mailbox, SMTP authorization code, recipient |
| `SMTP_HOST` / `SMTP_PORT` | SMTP 服务器与端口，默认示例主机需自行替换 / SMTP host and port; replace the example host |

## 运行数据与安全边界 / Runtime Data and Security Boundaries

所有运行态数据都放在 `data/`，并已在 `.gitignore` 中排除：

All runtime state lives in `data/` and is excluded by `.gitignore`:

| 文件 / File | 内容 / Contents |
| --- | --- |
| `account.json` | 扫码绑定凭据，权限 600 / Login binding credential, mode 600 |
| `history.json` | 各用户对话上下文 / Per-user conversation history |
| `seen.json` | 已处理消息 ID，用于去重 / Processed message IDs for deduplication |
| `cursor.json` | 长轮询偏移量 / Long-polling cursor |
| `outbox.json` | 待处理消息、生成结果和气泡发送进度 / Pending replies and bubble progress |
| `outbox_deadletter.json` | 连续失败消息诊断信息 / Diagnostics for repeatedly failed messages |
| `usage.json` | 模型调用次数、token 和估算用量 / Call count, tokens, estimated usage |
| `bridge.log` | 运行日志 / Runtime log |
| `qr.png` | 最近一次登录二维码 / Latest login QR code |

仓库中只包含代码、配置示例、测试和部署模板；不要提交 `.env`、`data/`、日志、二维码、账号文件或聊天记录。

This repository contains code, configuration examples, tests, and deployment templates only. Do not commit `.env`, `data/`, logs, QR codes, account files, or chat records.

## 协议要点 / Protocol Notes

- 鉴权头：`Authorization: Bearer <bot_token>` 与 `AuthorizationType: ilink_bot_token`。
  Auth headers: `Authorization: Bearer <bot_token>` and `AuthorizationType: ilink_bot_token`.
- `X-WECHAT-UIN`：随机 uint32 十进制字符串的 Base64。
  `X-WECHAT-UIN`: Base64 of a random uint32 decimal string.
- 端点包括：`get_bot_qrcode`、`get_qrcode_status`、`getupdates`、`sendmessage`、`getconfig`、`sendtyping`、`msg/notifystart|notifystop`。
  Endpoints include: `get_bot_qrcode`, `get_qrcode_status`, `getupdates`, `sendmessage`, `getconfig`, `sendtyping`, `msg/notifystart|notifystop`.
- 回复必须携带该消息的 `context_token`，否则微信侧会静默丢弃。
  Replies must include the message's `context_token`; otherwise WeChat silently drops them.
- 扫码返回的 `baseurl` 需要缓存；后续请求发往该 host，出现 `scaned_but_redirect` 时按 `redirect_host` 切换。
  Cache the scanned `baseurl`; send later requests to that host and switch to `redirect_host` when `scaned_but_redirect` appears.

## 可靠性设计 / Reliability

- 收到消息后先写入 `data/outbox.json`，保存成功才推进游标。
  Messages are first persisted to `data/outbox.json`; the cursor advances only after the save succeeds.
- 生成回复后逐条发送并保存进度；崩溃或发送失败时从发件箱续传，不重复调用模型。
  Replies are sent and persisted bubble by bubble. Crash or failure resumes from the outbox without recalling the model.
- 同一发件箱最多尝试 5 轮，仍失败则进入死信记录，避免无限重试占用队列。
  Each outbox item retries at most 5 rounds before entering dead-letter diagnostics to avoid unbounded queue retries.
- 模型返回 `length` 时自动续写一次并去除精确重叠；续写失败保留上半段。
  When the model returns `length`, the code continues once and removes exact overlap; if continuation fails, the first half is kept.
- `probe_report.py` 定时探活、保存历史快照并按配置发送邮件告警；`health_report.py` 负责整点健康摘要。
  `probe_report.py` probes health, stores snapshots, and sends staged email alerts; `health_report.py` sends hourly summaries.

## 已知限制 / Known Limitations

- 微信侧存在 24 小时会话主动消息配额；长回复按句拆气泡，每条占用一条配额。
  WeChat has a 24-hour proactive-message quota; long replies are split into bubbles, each consuming one message.
- 当前支持文字和图片；语音、文件暂未接入。
  Text and images are supported; voice and files are not wired in yet.
- 二维码有效期较短，过期后重新执行 `login`。
  The QR code expires quickly; rerun `login` after expiry.
- 该项目是自建示例，不代表微信、火山方舟或飞书官方；生产使用前请自行复核依赖版本、通道条款、账号权限和数据留存策略。
  This is a self-hosted sample and is not affiliated with WeChat, Volcengine Ark, or Feishu. Before production use, review dependency versions, channel terms, account permissions, and data-retention policy.

## 开发测试 / Development Tests

```bash
PYTHONPATH=. python -m pytest -q
```

测试覆盖配置加载、iLink 鉴权、飞书签名、图片解密、上下文、发件箱、用量统计、续写和状态恢复等路径。

Tests cover configuration loading, iLink authentication, Feishu signing, image decryption, context history, outbox, usage accounting, continuation, and state recovery.

## Roadmap

- 语音消息与文件消息接入。
  Voice and file message support.
- 多用户、多会话状态管理。
  Multi-user and multi-session state management.
- Docker 镜像与一键部署示例。
  Docker image and one-command deployment example.
- 更多 OpenAI 兼容模型提供商的连接测试。
  Compatibility tests with more OpenAI-compatible model providers.

## 反馈与讨论 / Feedback

- 部署问题、功能建议或缺陷报告请在 GitHub Issues 中提交。
  Please use GitHub Issues for deployment questions, feature requests, and bug reports.
- 提交 Issue 时请附上运行环境、复现步骤和脱敏后的日志；不要贴 API Key、token、Webhook、账号密码或聊天记录。
  When opening an issue, include your runtime environment, reproduction steps, and redacted logs. Do not paste API keys, tokens, webhooks, passwords, or chat records.

## 作者 / Author

- 姓名 / Name：杨思晨（Yang Sichen）
- 学校 / School：内蒙古民族大学（Inner Mongolia Minzu University）
- 专业 / Major：食品科学与工程（Food Science and Engineering）

## License / 开源协议

本项目自有代码采用 Apache-2.0 License，详见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。第三方依赖的许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

This project's original code is licensed under Apache-2.0 License. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Third-party dependency licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
