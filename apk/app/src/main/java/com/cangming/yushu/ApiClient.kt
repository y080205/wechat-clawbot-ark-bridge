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

object ApiClient {

    private fun loadConfig(context: Context): Properties {
        val p = Properties()
        runCatching {
            context.assets.open("config.properties").use { p.load(it) }
        }
        return p
    }

    private fun loadToken(context: Context): String =
        runCatching {
            context.assets.open("report_token.txt").bufferedReader().use { it.readText().trim() }
        }.getOrDefault("")

    fun report(context: Context, deviceId: String, label: String): ReportResult {
        val cfg = loadConfig(context)
        val host = cfg.getProperty("console_host")?.trim().orEmpty()
        val port = cfg.getProperty("report_port")?.trim().orEmpty()
        val token = loadToken(context)

        // 未填服务器地址或令牌时不发请求，避免拼出非法 URL 或空 Bearer。
        if (host.isEmpty() || host == "<SERVER_HOST>") {
            return ReportResult("error", "未配置服务器地址", "", deviceId, false, "console_host 为空")
        }
        if (token.isEmpty()) {
            return ReportResult("error", "未配置上报令牌", "", deviceId, false, "report_token 为空")
        }

        val url = URL("https://$host:$port/api/device-report")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 10_000
            setRequestProperty("Authorization", "Bearer $token")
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

    fun consoleUrl(context: Context): String {
        val cfg = loadConfig(context)
        val host = cfg.getProperty("console_host")?.trim().orEmpty()
        val port = cfg.getProperty("console_port")?.trim().orEmpty()
        if (host.isEmpty() || host == "<SERVER_HOST>") return "about:blank"
        return "https://$host:$port/"
    }
}
