package com.cangming.yushu

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.google.zxing.integration.android.IntentIntegrator
import org.json.JSONException
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var statusView: TextView
    private lateinit var ipView: TextView
    private lateinit var idView: TextView
    private lateinit var bindView: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusView = findViewById(R.id.report_status)
        ipView = findViewById(R.id.report_ip)
        idView = findViewById(R.id.report_device_id)
        bindView = findViewById(R.id.bind_status)

        ReportWorker.schedule(this)
        idView.text = DeviceId.androidId(this)

        findViewById<Button>(R.id.open_console).setOnClickListener {
            startActivity(Intent(this, ConsoleActivity::class.java))
        }
        findViewById<Button>(R.id.re_report).setOnClickListener { report() }
        findViewById<Button>(R.id.bind_scan).setOnClickListener { startScan() }

        report()
    }

    private fun startScan() {
        bindView.text = "请对准控制台显示的绑定二维码…"
        IntentIntegrator(this)
            .setCaptureActivity(ScanActivity::class.java)
            .setPrompt("将控制台二维码放入框内")
            .setBeepEnabled(false)
            .setOrientationLocked(false)
            .initiateScan()
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        val result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data)
        if (result != null) {
            val content = result.contents
            if (content.isNullOrBlank()) {
                bindView.text = "已取消扫码"
                return
            }
            handleScan(content)
            return
        }
        super.onActivityResult(requestCode, resultCode, data)
    }

    private fun handleScan(content: String) {
        val ticket: String
        val qrHost: String
        val qrPort: Int
        try {
            val obj = JSONObject(content)
            ticket = obj.optString("t", "")
            qrHost = obj.optString("host", "")
            qrPort = obj.optInt("rp", 0)
        } catch (e: JSONException) {
            bindView.text = "不是有效的绑定码"
            return
        }
        if (ticket.isBlank()) {
            bindView.text = "绑定码缺失，请重新扫码"
            return
        }

        bindView.text = "绑定中…"
        Thread {
            val r = ApiClient.bind(
                this,
                qrHost,
                qrPort,
                ticket,
                DeviceId.androidId(this),
                Build.MODEL ?: "Android"
            )
            runOnUiThread {
                when (r.status) {
                    "approved" -> {
                        bindView.text = "绑定成功：${r.reason}"
                        report()
                    }
                    "rejected" -> bindView.text = "绑定被拒绝：${r.reason}"
                    else -> bindView.text = "绑定失败：${r.reason}"
                }
            }
        }.start()
    }

    private fun report() {
        statusView.text = "上报中…"
        Thread {
            val r = ApiClient.report(this, DeviceId.androidId(this), Build.MODEL ?: "Android")
            runOnUiThread {
                ipView.text = r.ip.ifEmpty { "—" }
                statusView.text = when (r.status) {
                    "approved" -> "已放行"
                    "pending" -> "待批准"
                    "rejected" -> "未放行：${r.reason}"
                    else -> "上报失败：${r.error ?: r.reason}"
                }
            }
        }.start()
    }
}
