package dev.clickn.translate.capture

import dev.clickn.translate.data.RenderMode

internal enum class FloatingWindowCaptureAction { NONE, HIDE_TEMPORARILY, PRESERVE_AND_MASK }

internal fun floatingWindowCaptureAction(
    renderMode: RenderMode,
    isFloatingWindowShown: Boolean,
    autoHideWhenObstructing: Boolean,
    windowBounds: OverlayCaptureRect?,
    captureRegion: CaptureRegion?,
): FloatingWindowCaptureAction = when {
    !isFloatingWindowShown -> FloatingWindowCaptureAction.NONE
    renderMode != RenderMode.FLOATING_WINDOW -> FloatingWindowCaptureAction.HIDE_TEMPORARILY
    !floatingWindowOverlapsCaptureRegion(windowBounds, captureRegion) -> FloatingWindowCaptureAction.NONE
    autoHideWhenObstructing || windowBounds == null || windowBounds.isEmpty ->
        FloatingWindowCaptureAction.HIDE_TEMPORARILY
    else -> FloatingWindowCaptureAction.PRESERVE_AND_MASK
}

internal fun floatingWindowOverlapsCaptureRegion(windowBounds: OverlayCaptureRect?, captureRegion: CaptureRegion?): Boolean {
    if (windowBounds == null || windowBounds.isEmpty || captureRegion == null || !captureRegion.isValid()) return true
    return maxOf(windowBounds.left, captureRegion.left) < minOf(windowBounds.right, captureRegion.right) &&
        maxOf(windowBounds.top, captureRegion.top) < minOf(windowBounds.bottom, captureRegion.bottom)
}

internal fun shouldHideFloatingButtonForCapture(loopMode: Boolean, isFloatingButtonShown: Boolean) =
    isFloatingButtonShown && loopMode

internal data class OverlayCaptureRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val isEmpty get() = left >= right || top >= bottom
}

internal fun mapOverlayBoundsToCapture(
    bounds: OverlayCaptureRect?, overlayWidth: Int, overlayHeight: Int, captureWidth: Int, captureHeight: Int,
): OverlayCaptureRect? {
    if (bounds == null || bounds.isEmpty || minOf(overlayWidth, overlayHeight, captureWidth, captureHeight) <= 0) return null
    fun scaled(value: Int, from: Int, to: Int) = value.coerceIn(0, from).toLong() * to
    fun low(value: Int, from: Int, to: Int) = (scaled(value, from, to) / from).toInt()
    fun high(value: Int, from: Int, to: Int) = ((scaled(value, from, to) + from - 1) / from).toInt()
    val mask = OverlayCaptureRect(
        low(bounds.left, overlayWidth, captureWidth), low(bounds.top, overlayHeight, captureHeight),
        high(bounds.right, overlayWidth, captureWidth), high(bounds.bottom, overlayHeight, captureHeight),
    )
    return mask.takeUnless { it.isEmpty }
}
