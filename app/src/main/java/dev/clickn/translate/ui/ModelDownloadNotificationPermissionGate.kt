package dev.clickn.translate.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import dev.clickn.translate.download.shouldRequestModelDownloadNotificationPermission

@Composable
internal fun rememberModelDownloadNotificationPermissionGate(): ((() -> Unit) -> Unit) {
    val context = LocalContext.current
    val permission = Manifest.permission.POST_NOTIFICATIONS
    var afterRequest by remember { mutableStateOf<(() -> Unit)?>(null) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        val action = afterRequest
        afterRequest = null
        action?.invoke()
    }
    return { startDownload ->
        val granted = ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
        if (shouldRequestModelDownloadNotificationPermission(Build.VERSION.SDK_INT, granted)) {
            val pending = afterRequest != null
            afterRequest = startDownload
            if (!pending) launcher.launch(permission)
        } else {
            startDownload()
        }
    }
}
