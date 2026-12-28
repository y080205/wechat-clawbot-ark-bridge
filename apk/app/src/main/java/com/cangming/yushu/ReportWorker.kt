package com.cangming.yushu

import android.content.Context
import android.os.Build
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

class ReportWorker(context: Context, params: androidx.work.WorkerParameters) :
    CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val deviceId = DeviceId.androidId(applicationContext)
        val label = Build.MODEL ?: "Android"
        ApiClient.report(applicationContext, deviceId, label)
        return Result.success()
    }

    companion object {
        private const val UNIQUE = "device-report"

        fun schedule(context: Context) {
            val req = PeriodicWorkRequestBuilder<ReportWorker>(15, TimeUnit.MINUTES)
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                UNIQUE, ExistingPeriodicWorkPolicy.KEEP, req
            )
        }
    }
}
