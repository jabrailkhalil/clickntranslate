package dev.clickn.translate.overlay

internal data class OverlayWindowSize(val widthPx: Int, val heightPx: Int)

internal fun constrainOverlayWindowSize(
    requestedWidthPx: Int,
    requestedHeightPx: Int,
    screenWidthPx: Int,
    screenHeightPx: Int,
    minimumWidthPx: Int,
    minimumHeightPx: Int,
): OverlayWindowSize {
    fun fit(requested: Int, minimum: Int, screen: Int): Int {
        val available = screen.coerceAtLeast(1)
        return maxOf(requested, minimum, 1).coerceAtMost(available)
    }
    return OverlayWindowSize(
        widthPx = fit(requestedWidthPx, minimumWidthPx, screenWidthPx),
        heightPx = fit(requestedHeightPx, minimumHeightPx, screenHeightPx),
    )
}
