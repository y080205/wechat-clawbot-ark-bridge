package com.cangming.yushu

import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {

    private lateinit var statusView: TextView
    private lateinit var ipView: TextView
    private lateinit var idView: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusView = findViewById(R.id.report_status)
        ipView = findViewById(R.id.report_ip)
        idView = findViewById(R.id.report_device_id)

        ReportWorker.schedule(this)
        idView.text = DeviceId.androidId(this)

        findViewById<Button>(R.id.open_console).setOnClickListener {
            startActivity(Intent(this, ConsoleActivity::class.java))
        }
        findViewById<Button>(R.id.re_report).setOnClickListener { report() }

        report()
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
