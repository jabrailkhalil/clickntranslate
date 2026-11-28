package dev.clickn.translate.shizuku

import kotlinx.coroutines.delay

data class AppPermissionResult(val overlayGranted: Boolean, val accessibilityConnected: Boolean)

internal data class AppPermissionState(
    val overlayGranted: Boolean, val accessibilityEnabled: Boolean, val accessibilityConnected: Boolean,
) {
    val accessibilityReady: Boolean get() = accessibilityEnabled && accessibilityConnected
    val complete: Boolean get() = overlayGranted && accessibilityReady
    fun result() = AppPermissionResult(overlayGranted, accessibilityReady)
}

internal suspend fun prepareMissingAppPermissions(
    readState: () -> AppPermissionState,
    ensureShizukuReady: suspend () -> Boolean,
    grantOverlay: suspend () -> Boolean,
    enableAccessibility: suspend () -> Boolean,
    waitForRetry: suspend () -> Unit = { delay(100) },
): AppPermissionResult {
    val initial = readState()
    if (initial.complete) return initial.result()
    if (!ensureShizukuReady()) return readState().result()

    val waitForOverlay = !readState().overlayGranted && grantOverlay()
    val beforeService = readState()
    val waitForService = beforeService.accessibilityEnabled || enableAccessibility()
    var observed = readState()
    repeat(20) {
        val pendingOverlay = waitForOverlay && !observed.overlayGranted
        val pendingService = waitForService && !observed.accessibilityReady
        if (!pendingOverlay && !pendingService) return observed.result()
        waitForRetry()
        observed = readState()
    }
    return observed.result()
}
