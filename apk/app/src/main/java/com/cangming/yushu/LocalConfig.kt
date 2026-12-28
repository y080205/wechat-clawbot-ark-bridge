package com.cangming.yushu

import android.content.Context

/**
 * 扫码绑定成功后写入本地的配置覆盖层。
 *
 * assets 里的 config.properties / report_token.txt 是打包进 APK 的出厂默认值，
 * 只读；扫码绑定拿到的服务器地址与上报令牌存到这里，运行期优先于出厂默认值。
 * 清除应用数据即可恢复出厂默认。
 */
object LocalConfig {

    private const val PREF = "yushu_local_config"

    private const val K_HOST = "host"
    private const val K_REPORT_PORT = "report_port"
    private const val K_CONSOLE_PORT = "console_port"
    private const val K_TOKEN = "report_token"

    private fun prefs(context: Context) =
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE)

    fun host(context: Context): String? = prefs(context).getString(K_HOST, null)

    fun reportPort(context: Context): String? = prefs(context).getString(K_REPORT_PORT, null)

    fun consolePort(context: Context): String? = prefs(context).getString(K_CONSOLE_PORT, null)

    fun reportToken(context: Context): String? = prefs(context).getString(K_TOKEN, null)

    fun hasBound(context: Context): Boolean = !reportToken(context).isNullOrBlank()

    fun save(
        context: Context,
        host: String,
        reportPort: String,
        consolePort: String,
        token: String,
    ) {
        prefs(context).edit()
            .putString(K_HOST, host)
            .putString(K_REPORT_PORT, reportPort)
            .putString(K_CONSOLE_PORT, consolePort)
            .putString(K_TOKEN, token)
            .apply()
    }

    fun clear(context: Context) {
        prefs(context).edit().clear().apply()
    }
}
