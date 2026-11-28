package dev.clickn.translate.capture

internal data class RegionSizeLabelRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = right - left
    val height get() = bottom - top
    fun intersects(other: RegionSizeLabelRect): Boolean =
        maxOf(left, other.left) < minOf(right, other.right) && maxOf(top, other.top) < minOf(bottom, other.bottom)
}

internal object RegionSizeLabelPlacementPolicy {
    fun place(
        selection: RegionSizeLabelRect,
        viewportWidth: Int, viewportHeight: Int,
        labelWidth: Int, labelHeight: Int,
        gap: Int, margin: Int,
    ): RegionSizeLabelRect? {
        if (minOf(viewportWidth, viewportHeight, labelWidth, labelHeight) <= 0) return null
        val availableX = viewportWidth.toLong() - margin - labelWidth
        val availableY = viewportHeight.toLong() - margin - labelHeight
        if (availableX < margin || availableY < margin) return null
        val x = ((selection.left.toLong() + selection.right - labelWidth) / 2).coerceIn(margin.toLong(), availableX)
        val y = ((selection.top.toLong() + selection.bottom - labelHeight) / 2).coerceIn(margin.toLong(), availableY)
        fun fit(left: Long, top: Long): RegionSizeLabelRect? {
            if (left !in margin.toLong()..availableX || top !in margin.toLong()..availableY) return null
            return RegionSizeLabelRect(left.toInt(), top.toInt(), (left + labelWidth).toInt(), (top + labelHeight).toInt())
                .takeUnless { it.intersects(selection) }
        }
        return fit(x, selection.top.toLong() - gap - labelHeight)
            ?: fit(x, selection.bottom.toLong() + gap)
            ?: fit(selection.right.toLong() + gap, y)
            ?: fit(selection.left.toLong() - gap - labelWidth, y)
    }
}
