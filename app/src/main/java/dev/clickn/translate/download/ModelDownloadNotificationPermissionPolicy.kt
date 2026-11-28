package dev.clickn.translate.download

import android.os.Build.VERSION_CODES.TIRAMISU

/** Android 13 introduced the runtime permission for posting download notifications. */
internal fun shouldRequestModelDownloadNotificationPermission(sdkInt: Int, permissionGranted: Boolean): Boolean {
    if (permissionGranted) return false
    return sdkInt >= TIRAMISU
}
