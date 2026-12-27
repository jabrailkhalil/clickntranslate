package dev.clickn.translate.download

import android.os.Build.VERSION_CODES.TIRAMISU

/** Android 13 introduced the runtime permission for posting download notifications. */
internal fun shouldRequestModelDownloadNotificationPermission(sdkInt: Int, permissionGranted: Boolean): Boolean {
    if (permissionGranted) return false
    return sdkInt >= TIRAMISU
}

/** The button and the permission callback run on the main thread.
 * A second tap must not substitute a different model while the dialog is open. */
internal class PendingModelDownload {
    private var action: (() -> Unit)? = null

    fun offer(download: () -> Unit): Boolean {
        if (action != null) return false
        action = download
        return true
    }

    fun release(): (() -> Unit)? = action.also { action = null }
}
