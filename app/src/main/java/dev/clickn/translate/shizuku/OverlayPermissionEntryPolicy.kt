package dev.clickn.translate.shizuku

import dev.clickn.translate.shizuku.ShizukuCapabilities.Availability

internal enum class OverlayPermissionEntryAction { ALREADY_GRANTED, TRY_SHIZUKU, OPEN_SYSTEM_SETTINGS }

internal fun resolveOverlayPermissionEntryAction(
    overlayPermissionGranted: Boolean, shizukuAvailability: Availability,
): OverlayPermissionEntryAction {
    if (overlayPermissionGranted) return OverlayPermissionEntryAction.ALREADY_GRANTED
    return when (shizukuAvailability) {
        Availability.READY, Availability.INSTALLED_NOT_GRANTED -> OverlayPermissionEntryAction.TRY_SHIZUKU
        Availability.INSTALLED_NOT_PAIRED, Availability.INSTALLED_COMPATIBILITY_REQUIRED,
        Availability.NOT_RUNNING, Availability.NOT_INSTALLED -> OverlayPermissionEntryAction.OPEN_SYSTEM_SETTINGS
    }
}

/** Only called after the user has authorized the backend. Keep each argument separate. */
internal fun overlayPermissionAppOpsCommand(packageName: String, user: String = "current"): Array<String> {
    require(user == "current" || (user.toIntOrNull() ?: -1) >= 0)
    require(packageName.isNotEmpty() && packageName.all { it.isLetterOrDigit() || it == '_' || it == '.' })
    return arrayOf("appops", "set", "--user", user, packageName, "android:system_alert_window", "allow")
}
