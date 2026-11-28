package dev.clickn.translate.capture

import kotlinx.serialization.Serializable

const val DEFAULT_CAPTURE_REGION_BORDER_COLOR = 0xFF1976D2.toInt()
const val DEFAULT_CAPTURE_REGION_BORDER_WIDTH_DP = 2
const val MIN_CAPTURE_REGION_BORDER_WIDTH_DP = 1
const val MAX_CAPTURE_REGION_BORDER_WIDTH_DP = 6

@Serializable
enum class CaptureRegionBorderStyle { SOLID, DASHED, DOTTED }

internal enum class CaptureRegionResizeCorner { TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT }

internal data class CaptureRegionBorderRect(val left: Float, val top: Float, val right: Float, val bottom: Float)

internal fun shouldShowCaptureRegionBorder(enabled: Boolean, region: CaptureRegion?) = enabled && region?.isValid() == true

internal fun shouldHideCaptureRegionBorder(
    hiddenForCapture: Boolean, hiddenForEditor: Boolean, hiddenForWordSelect: Boolean, autoHideOnCapture: Boolean = true,
) = hiddenForEditor || hiddenForWordSelect || (autoHideOnCapture && hiddenForCapture)

internal fun normalizedCaptureRegionBorderWidthDp(widthDp: Int) =
    widthDp.coerceIn(MIN_CAPTURE_REGION_BORDER_WIDTH_DP, MAX_CAPTURE_REGION_BORDER_WIDTH_DP)

private fun translatedEdge(position: Int, delta: Int, lo: Int, hi: Int): Int =
    (position.toLong() + delta).coerceIn(lo.toLong(), hi.toLong()).toInt()

internal fun movedCaptureRegion(
    region: CaptureRegion, deltaX: Int, deltaY: Int, screenWidth: Int, screenHeight: Int,
): CaptureRegion? {
    if (!region.isValid() || region.width > screenWidth || region.height > screenHeight) return null
    val x = translatedEdge(region.left, deltaX, 0, screenWidth - region.width)
    val y = translatedEdge(region.top, deltaY, 0, screenHeight - region.height)
    return CaptureRegion(x, y, x + region.width, y + region.height)
}

internal fun resizedCaptureRegion(
    region: CaptureRegion, corner: CaptureRegionResizeCorner,
    deltaX: Int, deltaY: Int, screenWidth: Int, screenHeight: Int, minSidePx: Int,
): CaptureRegion? {
    if (!region.isValid() || minOf(screenWidth, screenHeight) <= 0) return null
    val minSide = minSidePx.coerceAtLeast(9)
    val left = region.left.coerceIn(0, screenWidth)
    val right = region.right.coerceIn(0, screenWidth)
    val top = region.top.coerceIn(0, screenHeight)
    val bottom = region.bottom.coerceIn(0, screenHeight)
    if (right - left < minSide || bottom - top < minSide) return null
    val movesLeft = corner == CaptureRegionResizeCorner.TOP_LEFT || corner == CaptureRegionResizeCorner.BOTTOM_LEFT
    val movesTop = corner == CaptureRegionResizeCorner.TOP_LEFT || corner == CaptureRegionResizeCorner.TOP_RIGHT
    return CaptureRegion(
        if (movesLeft) translatedEdge(region.left, deltaX, 0, right - minSide) else left,
        if (movesTop) translatedEdge(region.top, deltaY, 0, bottom - minSide) else top,
        if (movesLeft) right else translatedEdge(region.right, deltaX, left + minSide, screenWidth),
        if (movesTop) bottom else translatedEdge(region.bottom, deltaY, top + minSide, screenHeight),
    )
}

internal fun captureRegionBorderRect(
    region: CaptureRegion, viewportWidth: Int, viewportHeight: Int, strokeWidthPx: Float,
): CaptureRegionBorderRect? {
    if (!region.isValid() || minOf(viewportWidth, viewportHeight) <= 0) return null
    val inset = if (strokeWidthPx.isNaN()) 0f else strokeWidthPx.coerceAtLeast(1f) / 2
    val l = maxOf(region.left.toFloat(), inset)
    val t = maxOf(region.top.toFloat(), inset)
    val r = minOf(region.right.toFloat(), viewportWidth - inset)
    val b = minOf(region.bottom.toFloat(), viewportHeight - inset)
    return if (l < r && t < b) CaptureRegionBorderRect(l, t, r, b) else null
}
