package com.cangming.yushu

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.os.Bundle
import android.view.View
import android.view.ViewTreeObserver
import android.view.animation.LinearInterpolator
import com.journeyapps.barcodescanner.CaptureActivity
import com.journeyapps.barcodescanner.DecoratedBarcodeView

/**
 * 自定义扫码页：竖屏 + 微信风格取景框与扫描线动画。
 * 复用 zxing CaptureActivity 的相机、权限与结果回传，识别结果经 SCAN_RESULT 返回给 MainActivity。
 */
class ScanActivity : CaptureActivity() {

    private lateinit var scanner: DecoratedBarcodeView
    private var lineAnimator: ObjectAnimator? = null

    override fun initializeContent(): DecoratedBarcodeView {
        setContentView(R.layout.activity_scan)
        scanner = findViewById(R.id.zxing_barcode_scanner)
        // 隐藏库默认取景框，使用自定义四角框与扫描线
        scanner.viewFinder.visibility = View.GONE
        return scanner
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        findViewById<View>(R.id.scan_close).setOnClickListener { finish() }

        val frame = findViewById<View>(R.id.scan_frame)
        val line = findViewById<View>(R.id.scan_line)
        frame.viewTreeObserver.addOnGlobalLayoutListener(object :
            ViewTreeObserver.OnGlobalLayoutListener {
            override fun onGlobalLayout() {
                frame.viewTreeObserver.removeOnGlobalLayoutListener(this)
                startLineAnimation(frame.height, line)
            }
        })
    }

    private fun startLineAnimation(frameHeight: Int, line: View) {
        if (frameHeight <= 0) return
        lineAnimator?.cancel()
        val animator = ObjectAnimator.ofFloat(line, "translationY", 0f, frameHeight.toFloat())
        animator.duration = 1800
        animator.repeatMode = ValueAnimator.REVERSE
        animator.repeatCount = ValueAnimator.INFINITE
        animator.interpolator = LinearInterpolator()
        animator.start()
        lineAnimator = animator
    }

    override fun onResume() {
        super.onResume()
        lineAnimator?.resume()
    }

    override fun onPause() {
        super.onPause()
        lineAnimator?.pause()
    }

    override fun onDestroy() {
        lineAnimator?.cancel()
        lineAnimator = null
        super.onDestroy()
    }
}
