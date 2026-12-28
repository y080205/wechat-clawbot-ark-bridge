package com.cangming.yushu

import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.appcompat.app.AppCompatActivity

class ConsoleActivity : AppCompatActivity() {

    private lateinit var web: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_console)

        web = findViewById(R.id.console_web)
        web.settings.apply {
            javaScriptEnabled = true
            // 控制台页面会读写 localStorage（主题/标签页偏好），WebView 默认关闭 DOM 存储，
            // 不开会导致脚本在顶层抛错、登录按钮事件无法绑定。
            domStorageEnabled = true
            loadWithOverviewMode = true
            useWideViewPort = true
        }

        val cookieManager = CookieManager.getInstance()
        cookieManager.setAcceptCookie(true)
        cookieManager.setAcceptThirdPartyCookies(web, true)

        web.webChromeClient = WebChromeClient()
        web.webViewClient = WebViewClient()
        web.loadUrl(ApiClient.consoleUrl(this))
    }

    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else super.onBackPressed()
    }
}
