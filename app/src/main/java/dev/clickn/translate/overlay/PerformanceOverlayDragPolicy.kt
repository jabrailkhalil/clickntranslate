package dev.clickn.translate.overlay

import kotlin.math.roundToInt

internal data class PerformanceOverlayPosition(val x: Int, val y: Int)

internal object PerformanceOverlayDragPolicy {
    fun resolve(
        startX: Int,
        startY: Int,
        deltaX: Float,
        deltaY: Float,
        overlayWidth: Int,
        overlayHeight: Int,
        screenWidth: Int,
        screenHeight: Int,
    ): PerformanceOverlayPosition {
        fun drag(origin: Int, movement: Float, extent: Int, screen: Int): Int {
            val travel = (screen.coerceAtLeast(0) - extent.coerceAtLeast(0)).coerceAtLeast(0)
            return (origin + movement).roundToInt().coerceIn(0, travel)
        }
        return PerformanceOverlayPosition(
            x = drag(startX, deltaX, overlayWidth, screenWidth),
            y = drag(startY, deltaY, overlayHeight, screenHeight),
        )
    }
}
