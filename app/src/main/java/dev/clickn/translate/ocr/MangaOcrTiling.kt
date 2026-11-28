package dev.clickn.translate.ocr

import dev.clickn.translate.data.PaddleDetectionProfile

internal data class OcrTile(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width get() = (right - left).coerceAtLeast(1)
    val height get() = (bottom - top).coerceAtLeast(1)
}

internal object MangaOcrTiling {
    const val DEFAULT_TILE_SIDE = 1800
    const val DEFAULT_OVERLAP = 360

    fun shouldUseTiles(
        width: Int,
        height: Int,
        profile: PaddleDetectionProfile,
        tileSide: Int = DEFAULT_TILE_SIDE,
    ): Boolean {
        val longest = maxOf(width, height)
        return profile.enableMangaTiling && longest > tileSide && longest * 0.8 > profile.maxSideLen
    }

    fun shouldUseTiles(width: Int, height: Int, tileSide: Int = DEFAULT_TILE_SIDE): Boolean =
        maxOf(width, height) > tileSide

    fun tilesFor(
        width: Int,
        height: Int,
        tileSide: Int = DEFAULT_TILE_SIDE,
        overlap: Int = DEFAULT_OVERLAP,
    ): List<OcrTile> {
        val horizontal = Axis(width, tileSide, overlap)
        val vertical = Axis(height, tileSide, overlap)
        val total = horizontal.count.toLong() * vertical.count
        require(total <= Int.MAX_VALUE)
        return List(total.toInt()) { index ->
            val left = horizontal.start(index % horizontal.count)
            val top = vertical.start(index / horizontal.count)
            OcrTile(left, top, left + horizontal.span, top + vertical.span)
        }
    }

    internal fun startsFor(length: Int, tileSide: Int, overlap: Int): List<Int> {
        val axis = Axis(length, tileSide, overlap)
        return List(axis.count, axis::start)
    }

    private class Axis(length: Int, tileSide: Int, overlap: Int) {
        private val size = length.coerceAtLeast(1)
        val span = tileSide.coerceIn(1, size)
        private val last = size - span
        private val stride = span - overlap.coerceIn(0, span - 1)
        val count = if (last == 0) 1 else 2 + (last - 1) / stride

        fun start(index: Int): Int = if (index == count - 1) last else index * stride
    }
}
