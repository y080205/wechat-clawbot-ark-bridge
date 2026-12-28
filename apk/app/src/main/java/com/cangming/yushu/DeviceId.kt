package com.cangming.yushu

import android.content.Context
import android.provider.Settings

object DeviceId {
    /**
     * 安卓 10+ 普通应用无法读取 IMEI，这里取 ANDROID_ID 作为设备标识。
     * 重装应用或恢复出厂后会变化，需在 Web 后台重新批准。
     */
    fun androidId(context: Context): String =
        Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID)
            ?: "unknown-android-id"
}
