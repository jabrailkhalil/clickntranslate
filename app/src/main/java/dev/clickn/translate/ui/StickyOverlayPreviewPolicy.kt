package dev.clickn.translate.ui

internal object StickyOverlayPreviewPolicy {
    fun shouldStick(
        previewTopInWindow: Float,
        sectionBottomInWindow: Float,
        viewportTopInWindow: Float,
        previewHeightPx: Int,
    ): Boolean {
        if (previewHeightPx <= 0 || !previewTopInWindow.isFinite() ||
            !sectionBottomInWindow.isFinite() || !viewportTopInWindow.isFinite()
        ) return false

        val pinnedBottom = viewportTopInWindow + previewHeightPx
        return previewTopInWindow <= viewportTopInWindow && pinnedBottom < sectionBottomInWindow
    }
}
