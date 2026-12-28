# 鱼书 · 控制台客户端（Android）

配合服务端 Web 控制台使用：App 启动后把本机 ANDROID_ID 和当前出口 IP 上报到服务器，
经 Web 后台批准后放行；也可在控制台「设备」页生成绑定二维码，用 App 扫码一键绑定。
App 内可直接打开控制台 WebView。

## 一、前置环境

命令行构建，不依赖 Android Studio：

| 组件 | 版本 | 说明 |
|---|---|---|
| JDK | 17（Temurin 17 推荐） | 用环境变量 `JAVA_HOME` 指定 |
| Android SDK | platform-tools / android-34 / build-tools 34.0.0 | 用环境变量 `ANDROID_HOME` 指定，minSdk 24 |
| Gradle | 8.1.1（AGP 8.1.4，Kotlin 1.9.20） | 用环境变量 `GRADLE_HOME` 指定 |

也可以用 Android Studio（Hedgehog 或更新），首次打开本目录会自动补全 Gradle Wrapper 并同步依赖。AGP 8.1.4 必须配 JDK 17。

## 二、打包前必填的占位项

> 仓库内的服务器地址、令牌均为占位，**先填好再打包**，真实值不要提交到公开仓库。

### 1. 服务器地址：`app/src/main/assets/config.properties`

```properties
# 替换为你的服务器公网 IP 或域名
console_host=<SERVER_HOST>
report_port=8081
console_port=8080
```

### 2. 上报令牌：`app/src/main/assets/report_token.txt`

把服务端 `.env` 里的 `REPORT_TOKEN` 原样写入这个文件（纯文本，不要加引号或换行）。
两端令牌必须完全一致，否则上报接口返回 `401 unauthorized`。

> 令牌是编译进 APK 的，可被反编译提取；轮换令牌后必须重新打包安装。
> 扫码绑定成功后，服务端下发的长期上报令牌会写入本地覆盖层，优先于本文件。

### 3. 网络安全配置：`app/src/main/res/xml/network_security_config.xml`

把 `<domain>SERVER_HOST</domain>` 替换成与 `console_host` 相同的 IP 或域名。
安卓网络安全配置不支持运行时动态域名，需在打包前替换。

### 4. 信任的 CA 公钥：`app/src/main/res/raw/ca.crt`

放入服务端自签根 CA 的公钥（PEM）。WebView 只信任它 + 系统 CA。
**CA 私钥绝不入库、不外发。**

## 三、打包步骤

### 方式 A：命令行一键（PowerShell）

先设置环境变量，再在本 `apk/` 目录执行：

```powershell
.\build.ps1
```

脚本从 `JAVA_HOME` / `ANDROID_HOME` / `GRADLE_HOME` 读取工具链路径，产物复制到上一级目录 `..\yushu-bridge-debug.apk`。

### 方式 B：手动命令行

```powershell
$env:JAVA_HOME    = "<你的 JDK17 路径>"
$env:ANDROID_HOME= "<你的 Android SDK 路径>"
$env:GRADLE_HOME  = "<你的 Gradle 8.1.1 路径>"
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH
& "$env:GRADLE_HOME\bin\gradle.bat" -p . --no-daemon assembleDebug
```

### 方式 C：Android Studio

1. Open → 选择本 `apk/` 目录（含 `settings.gradle`）。
2. 等待 Gradle 同步完成（首次会下载依赖）。
3. Build → Build Bundle(s) / APK(s) → Build APK(s)。

产物在 `app/build/outputs/apk/debug/app-debug.apk`。Release 签名需在 Generate Signed Bundle / APK 里新建 keystore。

## 四、工作流程

1. App 取 `ANDROID_ID`（安卓 10+ 普通应用读不到 IMEI，故用 ANDROID_ID）。
2. 立即上报一次，之后 WorkManager 每 15 分钟定时上报；点「重新上报」可手动触发。
3. 服务端返回 `approved`（已放行）/ `pending`（待批准）/ `rejected`（未放行）。
4. 新设备先登记为待批准，在 Web 控制台「设备」页批准后才放行。
5. **扫码绑定（推荐）**：在 Web 控制台「设备」页生成绑定二维码，App 点「扫码绑定」对准二维码即可。二维码内容为 `{"v":1,"host":...,"rp":...,"t":...}`；票据 20 秒有效、一次性消费，页面上二维码每 20 秒自动刷新，截图无法复用。绑定放行成功后，服务端下发长期上报令牌并写入本地覆盖层。
6. 「打开控制台」在 WebView 内加载 `https://<host>:8080/`，仍需输入 Web 用户名密码。

## 五、上报接口协议

### 上报登记

- `POST https://<host>:8081/api/device-report`
- Header：`Authorization: Bearer <report_token>`
- Body：`{"device_id": "<ANDROID_ID>", "label": "<机型>"}`
- 响应：`{"status":"approved|pending|rejected","reason":"...","ip":"...","device_id":"..."}`
- 服务端只取 TCP 连接的真实出口 IP，不信任客户端上报的 IP 字段。

### 扫码绑定

- `POST https://<host>:8081/api/device-bind`（免 Bearer，凭一次性票据）
- Body：`{"ticket": "<绑定票据>", "device_id": "<ANDROID_ID>", "label": "<机型>"}`
- 放行成功响应：`{"status":"approved","reason":"...","ip":"...","report_token":"<长期令牌>"}`
- 票据无效/过期返回 `401`；绑定被拒绝返回 `400`；服务端未配置令牌返回 `503`。

## 六、安全提示与已知限制

- **令牌打进 APK 可被反编译提取**：这是内嵌客户端的固有弱点。服务端靠令牌 + 接口限流 + 只允许「登记设备」一个动作兜底；令牌可在服务端 `.env` 的 `REPORT_TOKEN` 轮换，轮换后需重新打包。
- **ANDROID_ID 会变**：重装应用、恢复出厂后标识变化，需在 Web 后台重新批准。
- **自签证书**：系统浏览器打开控制台会有证书警告；App 内 WebView 因内置 CA 不报警。更换服务器证书后，需把新 `ca.crt` 替换进 `res/raw/` 并重新打包。
- **保活**：部分 ROM（如 OPPO/ColorOS）需在系统设置里给本应用开启「自启动」「无限制后台」，否则定时上报可能被系统杀掉。
- **安全组**：上报端口 8081 需要在云厂商控制台安全组入方向放行 TCP 8081，否则公网访问会被边缘网关拦截。
- **扫码权限**：扫码需相机权限；首次进入扫码页系统会申请，拒绝后无法扫码，但不影响手动上报。

## 七、仓库内不包含的内容

- `local.properties`（本机 SDK 路径）、`build/`、`.gradle/`、各类 `.bak` 备份；
- 真实 `report_token.txt`、真实服务器 IP / 域名；
- 签名 keystore、CA 私钥；
- 打包好的 debug APK（二进制包请通过 GitHub Release 分发）。
