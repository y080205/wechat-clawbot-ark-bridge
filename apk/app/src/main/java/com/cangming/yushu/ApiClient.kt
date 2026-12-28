package com.cangming.yushu

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Properties

data class ReportResult(
    val status: String,      // approved / pending / rejected / error
    val reason: String,
    val ip: String,
    val deviceId: String,
    val httpOk: Boolean,
    val error: String? = null
)

data class BindResult(
    val status: String,      // approved / rejected / error
    val reason: String,
    val ip: String,
    val saved: Boolean,       // 是否已把下发配置写入本地
    val error: String? = null
)

object ApiClient {

    private fun baseConfig(context: Context): Properties {
        val p = Properties()
        context.assets.open("config.properties").use { p.load(it) }
        return p
    }

    /** 合并出厂默认配置与扫码绑定后写入的本地覆盖值。 */
    fun loadConfig(context: Context): Properties {
        val p = baseConfig(context)
        LocalConfig.host(context)?.let { p.setProperty("console_host", it) }
        LocalConfig.reportPort(context)?.let { p.setProperty("report_port", it) }
        LocalConfig.consolePort(context)?.let { p.setProperty("console_port", it) }
        return p
    }

    private fun loadToken(context: Context): String {
        LocalConfig.reportToken(context)?.let { if (it.isNotBlank()) return it }
        return context.assets.open("report_token.txt").bufferedReader().use { it.readText().trim() }
    }

    fun report(context: Context, deviceId: String, label: String): ReportResult {
        val cfg = loadConfig(context)
        val host = cfg.getProperty("console_host")
        val port = cfg.getProperty("report_port")
        val url = URL("https://$host:$port/api/device-report")

        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 10_000
            setRequestProperty("Authorization", "Bearer ${loadToken(context)}")
            setRequestProperty("Content-Type", "application/json")
            doOutput = true
        }

        return try {
            val body = JSONObject()
                .put("device_id", deviceId)
                .put("label", label)
                .toString()
            conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }

            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.readText().orEmpty()
            conn.disconnect()

            val obj = JSONObject(text)
            ReportResult(
                status = obj.optString("status", "unknown"),
                reason = obj.optString("reason", ""),
                ip = obj.optString("ip", ""),
                deviceId = obj.optString("device_id", deviceId),
                httpOk = code in 200..299
            )
        } catch (e: Exception) {
            conn.disconnect()
            ReportResult("error", e.message ?: "请求失败", "", deviceId, false, e.message)
        }
    }

    /**
     * 凭一次性绑定票据换取上报配置。
     * 二维码内容：{"v":1,"host":...,"rp":...,"t":...}；host/port 缺省时回退本地或出厂默认。
     * 票据 20 秒有效、一次性消费，服务端仅在放行成功时下发长期上报令牌。
     */
    fun bind(
        context: Context,
        qrHost: String,
        qrPort: Int,
        ticket: String,
        deviceId: String,
        label: String,
    ): BindResult {
        val cfg = loadConfig(context)
        val host = qrHost.ifBlank { LocalConfig.host(context) ?: cfg.getProperty("console_host") }
        val reportPort = if (qrPort > 0) qrPort.toString()
            else LocalConfig.reportPort(context) ?: cfg.getProperty("report_port")
        val consolePort = LocalConfig.consolePort(context) ?: cfg.getProperty("console_port")

        val url = URL("https://$host:$reportPort/api/device-bind")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 10_000
            setRequestProperty("Content-Type", "application/json")
            doOutput = true
        }

        return try {
            val body = JSONObject()
                .put("ticket", ticket)
                .put("device_id", deviceId)
                .put("label", label)
                .toString()
            conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }

            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.readText().orEmpty()
            conn.disconnect()
            val obj = JSONObject(text)

            when {
                code in 200..299 -> {
                    val status = obj.optString("status", "unknown")
                    val reason = obj.optString("reason", "")
                    val ip = obj.optString("ip", "")
                    val token = obj.optString("report_token", "")
                    var saved = false
                    if (status == "approved" && token.isNotBlank()) {
                        LocalConfig.save(context, host, reportPort, consolePort, token)
                        saved = true
                    }
                    BindResult(status, reason, ip, saved)
                }
                code == 401 -> BindResult("error", obj.optString("error", "绑定码无效或已过期"), "", false)
                code == 400 -> BindResult("error", obj.optString("error", "绑定被拒绝"), "", false)
                else -> BindResult("error", "服务返回 $code", "", false)
            }
        } catch (e: Exception) {
            conn.disconnect()
            BindResult("error", e.message ?: "绑定请求失败", "", false, e.message)
        }
    }

    fun consoleUrl(context: Context): String {
        val cfg = loadConfig(context)
        return "https://${cfg.getProperty("console_host")}:${cfg.getProperty("console_port")}/"
    }
}
