package dev.clickn.translate.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import dev.clickn.translate.download.PendingModelDownload
import dev.clickn.translate.download.shouldRequestModelDownloadNotificationPermission

@Composable
internal fun rememberModelDownloadNotificationPermissionGate(): ((() -> Unit) -> Unit) {
    val context = LocalContext.current
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return { startDownload -> startDownload() }
    val permission = Manifest.permission.POST_NOTIFICATIONS
    val request = remember { PendingModelDownload() }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        request.release()?.invoke()
    }
    return { startDownload ->
        val granted = ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
        if (shouldRequestModelDownloadNotificationPermission(Build.VERSION.SDK_INT, granted)) {
            if (request.offer(startDownload)) launcher.launch(permission)
        } else {
            startDownload()
        }
    }
}
