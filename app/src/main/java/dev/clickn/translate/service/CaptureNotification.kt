package dev.clickn.translate.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.ui.MainActivity

internal object CaptureNotification {
    const val CHANNEL_ID = "clickntranslate_capture"
    const val NOTIF_ID = 0x0C42
    private const val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT

    fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(NotificationManager::class.java) ?: return
        val strings = AppLocalePrefs.live(context)
        val name = strings.getString(R.string.notif_channel_name)
        val description = strings.getString(R.string.notif_channel_desc)
        val existing = manager.getNotificationChannel(CHANNEL_ID)
        if (existing?.name?.toString() == name && existing.description == description) return
        val channel = existing ?: NotificationChannel(CHANNEL_ID, name, NotificationManager.IMPORTANCE_LOW).apply { setShowBadge(false) }
        channel.name = name
        channel.description = description
        manager.createNotificationChannel(channel)
    }

    fun build(context: Context): Notification {
        ensureChannel(context)
        val strings = AppLocalePrefs.live(context)
        val content = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java), flags)
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setContentIntent(content).setSmallIcon(android.R.drawable.ic_menu_camera)
            .setContentTitle(strings.getString(R.string.notif_title)).setContentText(strings.getString(R.string.notif_text))
            .setOngoing(true).setSilent(true).setPriority(NotificationCompat.PRIORITY_LOW)
        fun add(code: Int, action: String, label: Int, icon: Int) {
            val intent = Intent(context, CaptureService::class.java).setAction(action)
            notification.addAction(icon, strings.getString(label), PendingIntent.getService(context, code, intent, flags))
        }
        add(21, CaptureService.ACTION_SHOW_BUTTON, R.string.floating_show_button, android.R.drawable.ic_menu_view)
        add(22, CaptureService.ACTION_STOP, R.string.btn_stop, android.R.drawable.ic_menu_close_clear_cancel)
        return notification.build()
    }
}
