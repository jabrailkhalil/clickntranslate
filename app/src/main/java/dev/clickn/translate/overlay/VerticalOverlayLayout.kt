package dev.clickn.translate.overlay

internal data class OverlayIntRect(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width: Int get() = (right - left).coerceAtLeast(1)
    val height: Int get() = (bottom - top).coerceAtLeast(1)
}

internal data class VerticalOverlaySlot(val left: Int, val right: Int) {
    val width: Int get() = (right - left).coerceAtLeast(1)
}

private data class ColumnLimits(val left: Int, val right: Int)

/** Reserve space for columns that share scan lines with this one. */
private fun OverlayIntRect.neighborLimits(rects: List<OverlayIntRect>, screen: Int, gap: Int): ColumnLimits {
    var nearestLeft = 0
    var nearestRight = screen
    for (neighbor in rects) {
        if (neighbor == this || maxOf(top, neighbor.top) >= minOf(bottom, neighbor.bottom)) continue
        if (neighbor.right <= left) nearestLeft = maxOf(nearestLeft, neighbor.right + gap)
        if (neighbor.left >= right) nearestRight = minOf(nearestRight, neighbor.left - gap)
    }
    return ColumnLimits(nearestLeft.coerceIn(0, screen - 1), nearestRight)
}

internal fun verticalOverlaySlot(
    rect: OverlayIntRect,
    allRects: List<OverlayIntRect>,
    screenWidth: Int,
    rightToLeft: Boolean,
    minGapPx: Int,
    minReadableWidthPx: Int = 0,
): VerticalOverlaySlot {
    val screen = screenWidth.coerceAtLeast(1)
    val clearance = minGapPx.coerceAtLeast(0)
    val limits = rect.neighborLimits(allRects, screen, clearance)
    val readable = minReadableWidthPx.coerceIn(1, screen)
    val extra = maxOf(1, rect.width / 4, clearance * 2)
    val desired = maxOf(readable, rect.width + extra).coerceAtMost(screen)

    // At a screen edge the column can borrow space on the other side of its anchor.
    if (rightToLeft) {
        val anchor = rect.right.coerceIn(1, screen)
        val neighbor = minOf(limits.left, anchor - readable)
        val left = maxOf(anchor - desired, neighbor).coerceIn(0, anchor - 1)
        val right = if (left == 0) maxOf(anchor, minOf(limits.right, desired)) else anchor
        return VerticalOverlaySlot(left, right)
    }
    val anchor = rect.left.coerceIn(0, screen - 1)
    val neighbor = maxOf(limits.right, anchor + readable)
    val right = minOf(anchor + desired, neighbor).coerceIn(anchor + 1, screen)
    val left = if (right == screen) minOf(anchor, maxOf(limits.left, screen - desired)) else anchor
    return VerticalOverlaySlot(left, right)
}

internal fun adaptiveVerticalOverflowSlot(
    rect: OverlayIntRect,
    allRects: List<OverlayIntRect>,
    screenWidth: Int,
    rightToLeft: Boolean,
    minGapPx: Int,
    requiredWidthPx: Int,
): VerticalOverlaySlot {
    val screen = screenWidth.coerceAtLeast(1)
    val limits = rect.neighborLimits(allRects, screen, minGapPx.coerceAtLeast(0))
    val availableEnd = limits.right.coerceIn(limits.left + 1, screen)
    val width = maxOf(rect.width, requiredWidthPx).coerceAtMost(availableEnd - limits.left)
    val sourceLeft = rect.left.coerceIn(limits.left, availableEnd - 1)
    val sourceRight = rect.right.coerceIn(sourceLeft + 1, availableEnd)
    val preferredLeft = if (rightToLeft) sourceRight - width else sourceLeft
    val left = preferredLeft.coerceIn(limits.left, availableEnd - width)
    return VerticalOverlaySlot(left, left + width)
}
