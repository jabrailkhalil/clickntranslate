package dev.clickn.translate.overlay

internal object OverlayPresentationGeometry {
    data class Layout(val left: Int, val top: Int, val width: Int, val height: Int)

    private fun quarter(degrees: Int): Int {
        require(degrees % 90 == 0) { "Presentation must be a right-angle turn" }
        return Math.floorMod(degrees / 90, 4)
    }

    fun layout(bounds: OverlayIntRect, clockwiseDegrees: Int): Layout = with(bounds) {
        when (quarter(clockwiseDegrees)) {
            1 -> Layout(right, top, height, width)
            2 -> Layout(right, bottom, width, height)
            3 -> Layout(left, bottom, height, width)
            else -> Layout(left, top, width, height)
        }
    }

    fun captureLocalRectsToView(rects: List<OverlayIntRect>, captureWidth: Int, captureHeight: Int,
                                clockwiseDegrees: Int): List<OverlayIntRect> {
        val turn = quarter(clockwiseDegrees)
        if (turn == 0 || rects.isEmpty()) return rects
        return rects.map { box ->
            with(box) {
                when (turn) {
                    1 -> OverlayIntRect(top, captureWidth - right, bottom, captureWidth - left)
                    2 -> OverlayIntRect(captureWidth - right, captureHeight - bottom,
                                        captureWidth - left, captureHeight - top)
                    else -> OverlayIntRect(captureHeight - bottom, left, captureHeight - top, right)
                }
            }
        }
    }
}
