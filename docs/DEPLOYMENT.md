# 部署指南 / Deployment Guide

> 本文件从零到跑通，覆盖：后端主桥接、Web 可操作控制台、设备上报接口（TLS）、安卓 APK 构建与接入。
> 所有凭据、IP、令牌均以占位符表示，**不要**把真实值提交到公开仓库。
>
> This guide covers the backend bridge, the read-write web console, the TLS device-report endpoint, and the Android APK build. Never commit real secrets or IPs to a public repo.

---

## 1. 架构与端口 / Architecture & Ports

```
安卓 APK (Yushu)
   │  ① 设备上报  HTTPS  :8081   Bearer <REPORT_TOKEN>
   │  ② 打开控制台 WebView  HTTPS :8080  会话 Cookie 登录
   │  ③ 扫码绑定  HTTPS  :8081   POST /api/device-bind，凭一次性绑定票据
   ▼
ECS / 服务器
   ├─ 主桥接进程 cli.py run        轮询微信 iLink → 调用方舟模型 → 回写 / 飞书转发
   ├─ Web 控制台 HTTP  :8080       会话 Cookie 鉴权，只读 + 受控写操作 API
   └─ 设备上报 HTTP    :8081       独立端口，令牌鉴权；绑定接口凭一次性票据
```

| 端口 | 用途 | 鉴权方式 | 是否对外 |
| --- | --- | --- | --- |
| 8080 | Web 控制台页面与 JSON API | 会话 Cookie（`WEB_USER` / `WEB_PASSWORD` 登录） | 建议按来源 IP 白名单放行 |
| 8081 | 安卓设备上报与配置下发 | 上报接口 `Bearer <REPORT_TOKEN>`；绑定接口 `POST /api/device-bind` 凭 20 秒一次性票据 | 可全源放行，令牌/票据即门槛 |
| 22 | SSH 运维 | 密钥或密码 | 按白名单 / 限速处理，勿对 0.0.0.0 裸奔 |

> 8080 与 8081 共用同一套自签 TLS 证书（见第 5 节）。未配置 `TLS_CERT` / `TLS_KEY` 时这两个接口不启用 TLS，仅适合本机回环调试。

---

## 2. 环境要求 / Prerequisites

- Linux 服务器（本项目在 Alibaba Cloud Linux / 2 核 4GB 轻量常驻环境验证；2 核 2GB 亦可承载轻量机器人，需留内存余量）。
- Python 3.10+（开发验证版本 3.12）。
- 可选：`systemd` 用于常驻守护；无 systemd 环境可用 `deploy/up.sh` + `keepalive.sh`。
- 构建 APK 需要单独的安卓工具链（见第 8 节），**不**需要在服务器上安装。
- 一个火山方舟（Ark）API Key；如需飞书推送，再准备一个自定义群机器人 Webhook。

---

## 3. 后端部署 / Backend Deploy

### 3.1 取代码与虚拟环境

```bash
# 克隆你自己的仓库（公开只读克隆，私有部署不影响）
git clone https://github.com/<OWNER>/wechat-clawbot-ark-bridge.git
cd wechat-clawbot-ark-bridge

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-server.txt
```

### 3.2 配置环境变量

```bash
cp .env.example .env
chmod 600 .env          # 仅所有者可读；.env 已在 .gitignore 中，不会入库
```

逐字段填写，下表为关键项：

| 变量 | 说明 | 留空 / 默认 |
| --- | --- | --- |
| `ARK_API_KEY` | 火山方舟 API Key | **必填**，留空无法调用模型 |
| `ARK_MODEL` | 模型 ID 或推理接入点 ID（`ep-xxxx`） | 默认内置一个豆包模型 |
| `ARK_VISION_MODEL` | 图片消息专用模型；留空复用 `ARK_MODEL` | 空 |
| `ALLOW_USER_IDS` | 允许使用的微信用户 ID，逗号分隔；留空回退绑定账号 | 空 → 拒绝启动 |
| `FEISHU_WEBHOOK` | 飞书自定义群机器人 Webhook | 空 = 不转发飞书 |
| `FEISHU_SECRET` | 飞书机器人签名密钥；未开签名校验则留空 | 空 |
| `MAIL_USER` / `MAIL_AUTH` / `MAIL_TO` / `SMTP_HOST` / `SMTP_PORT` | 邮件告警与详细报告 | 空 = 不发邮件 |
| `STATE_DIR` | 运行数据目录（会话、用量、死信、日志） | `./data` |
| `MOCK` | `true` 时不调模型、直接回显，仅用于联调 | `false` |
| `WEB_HOST` | 控制台监听地址；远程访问才改 `0.0.0.0` | `127.0.0.1` |
| `WEB_PORT` | Web 控制台端口 | `8080` |
| `WEB_USER` | 控制台登录用户名 | `admin` |
| `WEB_PASSWORD` | 控制台登录密码；**留空 = 面板锁定不可登录** | 空 |
| `REPORT_TOKEN` | 设备上报令牌，须与 APK 内一致 | 空 = 上报接口拒绝 |
| `REPORT_PORT` | 设备上报端口 | `8081` |
| `PUBLIC_HOST` | 扫码绑定二维码与绑定下发用的公网 IP / 域名；留空回退 `WEB_HOST` | 空 |
| `TLS_CERT` / `TLS_KEY` | 自签证书 / 私钥路径 | 空 = 不启用 TLS |

> 完整字段说明以仓库根目录 `.env.example` 内注释为准。任何凭据都不要写进源码、README 或截图。

### 3.3 启动方式（二选一）

**方式 A：systemd（推荐生产环境）**

```bash
# 把仓库放到固定目录，例如 /opt/wechat-ark-bridge
sudo cp deploy/wechat-bridge.service /etc/systemd/system/
# 按实际路径修改 Service 段的 WorkingDirectory / User / ExecStart
sudo systemctl daemon-reload
sudo systemctl enable --now wechat-bridge
systemctl status wechat-bridge
```

**方式 B：脚本保活（无 systemd 环境）**

```bash
./deploy/up.sh          # 幂等：已在运行则跳过；机器重启后再跑一次
# 日志：data/bridge.log、data/keepalive.out
```

---

## 4. Web 控制台 / Web Console

- 前端是单页应用，后端只提供 JSON API；除登录、会话查询和页面本身外，所有 `/api/*` 都要求有效会话。
- 首次登录：在 `.env` 设好 `WEB_USER`、`WEB_PASSWORD`，浏览器（或 APK 内 WebView）访问 `https://<服务器IP>:8080`。
- 会话有有效期，超时后需重新登录；写操作集中在 `/api/action/*`，并写入审计记录。
- 控制台默认只监听回环。要从手机 / 外网访问，先把 `WEB_HOST=0.0.0.0`，再在防火墙 / 安全组按来源 IP 放行 8080，**不要**把管理台对全网裸开放。

---

## 5. 自签 TLS 证书 / Self-signed Certificate

> 浏览器 / 安卓 WebView 访问自签站点会提示证书不受信。安卓端通过在 `res/raw/ca.crt` 内置 CA 公钥并配置 `network_security_config.xml` 来信任它；PC 浏览器需手动导入 CA。

### 5.1 生成 CA 与服务器证书

```bash
mkdir -p certs && cd certs

# 1) CA 私钥与自签根证书（一次性，长期保留）
openssl genrsa -out ca.key 4096
openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 -out ca.crt \
  -subj "/CN=Yushu-Bridge-CA"

# 2) 服务器私钥与证书请求（把 IP 换成服务器公网 IP；含 SAN）
openssl genrsa -out server.key 2048
openssl req -new -key server.key -out server.csr \
  -subj "/CN=<服务器公网IP>" \
  -addext "subjectAltName=IP:<服务器公网IP>"

# 3) 用 CA 签发服务器证书
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -days 825 -sha256 -out server.crt \
  -extfile <(printf "subjectAltName=IP:<服务器公网IP>")
```

### 5.2 接到后端

在 `.env` 填写：

```ini
TLS_CERT=/opt/wechat-ark-bridge/certs/server.crt
TLS_KEY=/opt/wechat-ark-bridge/certs/server.key
```

重启主桥接后，8080 / 8081 走 HTTPS。`ca.crt`（CA 公钥）放入安卓工程 `app/src/main/res/raw/ca.crt`；**CA 私钥 `ca.key` 与服务器私钥 `server.key` 绝不入库、不外发。**

---

## 6. 防火墙与安全组 / Firewall & Security Group

以 iptables 为例（云厂商另在控制台安全组做同样的端口放行）：

| 端口 | 来源 | 说明 |
| --- | --- | --- |
| 8081 | 0.0.0.0/0 | 设备上报，靠 `REPORT_TOKEN` 鉴权 |
| 8080 | 管理端固定 IP 段 | 控制台，建议白名单，不要全网 |
| 22 | 运维固定 IP 段 | SSH；建议配 fail2ban / 新连接限速 |

> 上报接口虽可全源放行，但令牌是唯一门槛：令牌强度不足等同于裸奔。令牌轮换见第 7.3 节。

---

## 7. 设备上报接口与 REPORT_TOKEN / Device Report Token

### 7.1 两端必须一致

| 位置 | 字段 / 文件 | 内容 |
| --- | --- | --- |
| 服务端 `.env` | `REPORT_TOKEN` | 服务端校验请求的 Bearer 令牌 |
| 安卓 APK | `assets/report_token.txt` | 打包进 APK，上报时读取并放入 `Authorization: Bearer <token>` |

两者必须**完全一致**；不一致时上报接口返回 `401 unauthorized`，APK 侧表现为上报失败、控制台设备列表为空。

### 7.2 生成一个强随机令牌

```bash
openssl rand -base64 32     # 输出约 43 字符的随机串，复制到两侧
```

### 7.3 轮换与重打包流程

1. 服务端 `.env` 的 `REPORT_TOKEN` 换成新值，重启主桥接生效。
2. 安卓工程 `assets/report_token.txt` 写入同一新值。
3. **重新打包并安装 APK**：令牌是编译进包内的，旧 APK 仍带旧令牌，不会自动跟随服务端更新。
4. 旧令牌即作废；若旧 APK 仍在他人设备上使用，需提醒其更换新包。

> 仓库内的 `assets/report_token.txt` 是**空占位**（见第 8.3 节），真实令牌只存在于你的私有部署环境与最终安装包中。

### 7.4 扫码绑定（免手工填令牌）

除手工在打包前填 `report_token.txt` 外，设备也可在装好 App 后扫码一键绑定：

1. 在 Web 控制台「设备」页点「扫码绑定」，后端 `POST /api/bind-ticket`（需登录会话）生成一张一次性票据，并渲染成二维码。
2. APK 内点「扫码绑定」扫码，App 解析二维码内容 `{"v":1,"host":...,"rp":...,"t":票据}`，向 `:8081/api/device-bind` 提交 `ticket / device_id / label`（**不带** Bearer）。
3. 服务端校验票据后直接把该设备登记为已放行，经 HTTPS 在响应里回传 `report_token`、`host`、`report_port`；App 把这些写入本地覆盖层（`SharedPreferences`），之后周期上报自动使用。
4. 绑定成功后仍保留原手工上报流程；清除 App 数据即清掉本地覆盖层，回到打包出厂默认值。

**安全模型：**

- 票据只存进程内存，20 秒未使用自动清理；**一次性消费**，绑定成功或校验失败后立即作废，不可复用。
- 二维码每 20 秒自动刷新一次，截图留存的旧票据到期即失效，不影响正常用户当场扫码。
- 二维码内**只携带临时票据与对外地址**，不携带长期 `REPORT_TOKEN`；令牌只在绑定成功后经加密连接随响应下发。
- 生成票据必须经过 Web 登录会话；绑定接口只凭票据本身鉴权。`PUBLIC_HOST` 必须填手机能访问到的公网地址，否则二维码里的地址不可达。

---

## 8. 安卓 APK 构建 / Android APK Build

### 8.1 工具链

- JDK 17
- Android SDK（compileSdk / targetSdk 34，minSdk 24）
- Gradle 8.1.1（AGP 8.1.4，Kotlin 1.9.20）
- 本工程在命令行下构建，不依赖 Android Studio。

### 8.2 工程结构（仓库 `apk/` 目录）

```
apk/
├─ app/
│  ├─ src/main/
│  │  ├─ java/com/cangming/yushu/   # Kotlin：ApiClient / LocalConfig / ConsoleActivity / DeviceId / MainActivity / ScanActivity / ReportWorker
│  │  ├─ res/
│  │  │  ├─ layout/                 # 主页、控制台、扫码页布局
│  │  │  ├─ drawable/                # 扫码框与扫描线动画资源
│  │  │  ├─ raw/ca.crt              # 内置 CA 公钥（可入库）
│  │  │  └─ xml/network_security_config.xml
│  │  ├─ assets/
│  │  │  ├─ config.properties       # 服务器地址 / 端口占位（见 8.3）
│  │  │  └─ report_token.txt         # 空占位令牌（见 7.2）
│  │  └─ AndroidManifest.xml
│  └─ build.gradle
├─ settings.gradle / build.gradle / gradle.properties
├─ gradle/wrapper/gradle-wrapper.properties
└─ README.md / build.ps1
```

> 扫码页 `ScanActivity` 为竖屏锁定，自带取景框与上下往返扫描线动画；相机权限在 `AndroidManifest.xml` 声明。

### 8.3 打包前必填的占位项

| 文件 | 占位 | 填什么 |
| --- | --- | --- |
| `assets/config.properties` | `console_host=<服务器公网IP>` | 你的服务器公网 IP / 域名 |
| `assets/config.properties` | `console_port` / `report_port` | 与服务端 `WEB_PORT` / `REPORT_PORT` 一致 |
| `assets/report_token.txt` | 空文件 | 手工上报方式填与服务端 `REPORT_TOKEN` 相同的令牌；扫码绑定方式可留空，绑定成功后由服务端经 HTTPS 下发并写入本地 |
| `res/xml/network_security_config.xml` | `<domain>` | 与 `console_host` 相同的 IP / 域名 |
| `res/raw/ca.crt` | 占位 | 替换为第 5.1 节生成的 `ca.crt` 公钥 |

> 安卓网络安全配置不支持运行时动态域名，`network_security_config.xml` 里的域名需在打包前替换为真实值。

**不要入库**：`local.properties`（本机 SDK 路径）、`build/`、`.gradle/`、任何 `.bak` 备份、真实令牌文件、真实 `config.properties`。

### 8.4 构建 debug 包

```bash
# Windows PowerShell（脚本内固化本机 JDK / SDK / Gradle 路径，按需修改）
./build.ps1

# 或命令行：
gradle assembleDebug
# 产物：app/build/outputs/apk/debug/app-debug.apk
```

安装到手机后：先在控制台设备登记确认上报成功，再在 APK 内打开控制台，用 `WEB_USER` / `WEB_PASSWORD` 登录。

---

## 9. 设备登记流程 / Device Registration

1. 服务端起好上报接口（`REPORT_TOKEN`、端口、TLS、`PUBLIC_HOST` 就绪）。
2. **扫码绑定路径**：Web 控制台生成一次性二维码，App 扫码提交票据；服务端校验通过后直接登记为已放行，并在响应里回传令牌与地址（第 7.4 节）。
3. **手工上报路径**：APK 启动后 `ReportWorker` 携带设备标识、出口 IP、令牌周期性上报到 `:8081`；新设备默认待批准，需在 Web 控制台放行。
4. 服务端 `device_registry` 登记 / 更新设备，记录首末上报时间、IP、状态；Web 控制台「设备管理」页可见。
5. 服务端可向已登记设备回传配置；令牌不匹配、IP 不在白名单（若启用）会被拒绝并记入日志。

---

## 10. 校验与排障 / Verify & Troubleshoot

| 现象 | 排查方向 |
| --- | --- |
| 控制台打不开 / 连接被重置 | `WEB_HOST` 是否监听外网；安全组 / iptables 是否放行 8080；是否漏写 `https://`；TLS 证书是否配置 |
| 输入正确账号密码登录无反应 | WebView 是否开启 JS 与 DOM 存储、Cookie 是否允许；后端会话接口是否返回 200；查看 `data/bridge.log` |
| 登录返回 `unauthorized` | `WEB_USER` / `WEB_PASSWORD` 与 `.env` 是否一致；面板是否因密码为空被锁定 |
| 上报失败、设备列表为空 | 两端 `REPORT_TOKEN` 是否一致；8081 是否放行；CA 是否被 APK 信任；`config.properties` 地址端口是否正确 |
| 扫码提示绑定码无效 / 已过期 | 票据 20 秒有效且一次性，截图旧码不可用；在控制台重新生成二维码后当场扫码 |
| 扫码后连接失败 | `PUBLIC_HOST` 是否为公网可达地址；8081 是否放行；CA 是否被 APK 信任；二维码内端口是否为 `REPORT_PORT` |
| 扫码无法识别 / 打不开相机 | 系统设置里是否授予 App 相机权限；确认二维码清晰、光线充足 |
| 模型不回复 | `ARK_API_KEY` / `ARK_MODEL` 是否填对；`ALLOW_USER_IDS` 是否包含当前用户；`MOCK` 是否被误开 |

查看日志：`data/bridge.log`、`data/keepalive.out`；审计记录在控制台「审计」页导出。

---

## 11. 安全边界 / Security Boundaries

- 仓库只放源码、示例配置、CA 公钥、文档与图标；**不含** API Key、Bot Token、SMTP 授权码、SSH 密码、上报令牌、私钥、聊天内容与个人标识。
- 运行数据全部位于 `STATE_DIR`（默认 `data/`），已被 `.gitignore` 排除。
- 管理台与上报接口按第 4、6 节做最小暴露；凭据轮换流程见第 7.3 节。
- 服务端代码如需对外复核，请使用脱敏后的审计包，不要直接外发整盘原始文件。
