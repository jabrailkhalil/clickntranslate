package dev.clickn.translate.capture

import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import dev.clickn.translate.data.CaptureContentOrientation
import dev.clickn.translate.ocr.BubbleClusterer.IntRect
import dev.clickn.translate.ocr.ShapeAwareBubblePatch
import dev.clickn.translate.ocr.TextBlock

internal object CaptureContentOrientationPolicy {
    private fun normalized(angle: Int): Int = Math.floorMod(angle, 360)

    fun canUseOcrSpacePixelMask(counterClockwiseDegrees: Int): Boolean = counterClockwiseDegrees % 90 == 0

    fun resolveRotationDegrees(
        requested: CaptureContentOrientation, imageWidth: Int, imageHeight: Int, modelAngle: Int,
    ): Int {
        if (!requested.needsRotationEstimate(imageWidth, imageHeight)) return 0
        return normalized(modelAngle).takeIf { it == 90 || it == 270 } ?: 0
    }

    fun rotateForOcr(bitmap: Bitmap, counterClockwiseDegrees: Int): Bitmap {
        val angle = normalized(counterClockwiseDegrees)
        if (angle == 0) return bitmap
        val transform = Matrix().apply { setRotate(-angle.toFloat()) }
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, transform, true)
    }

    fun rotatedWidth(originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int): Int =
        if (normalized(counterClockwiseDegrees) % 180 == 90) originalHeight else originalWidth

    fun rotatedHeight(originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int): Int =
        if (normalized(counterClockwiseDegrees) % 180 == 90) originalWidth else originalHeight

    /** A rotation of half-open edges, clipped in the destination frame. */
    private class Mapping(val width: Int, val height: Int, val clockwise: Int) {
        fun bounds(left: Int, top: Int, right: Int, bottom: Int): IntRect {
            fun edge(x: Long, limit: Int) = x.coerceIn(0L, limit.toLong()).toInt()
            fun box(l: Long, t: Long, r: Long, b: Long) =
                IntRect(edge(l, width), edge(t, height), edge(r, width), edge(b, height))
            val w = width.toLong()
            val h = height.toLong()
            return when (clockwise) {
                90 -> box(w - bottom, left.toLong(), w - top, right.toLong())
                180 -> box(w - right, h - bottom, w - left, h - top)
                270 -> box(top.toLong(), h - right, bottom.toLong(), h - left)
                else -> box(left.toLong(), top.toLong(), right.toLong(), bottom.toLong())
            }
        }

        fun rect(value: Rect): Rect {
            val mapped = bounds(value.left, value.top, value.right, value.bottom)
            return Rect(mapped.left, mapped.top, mapped.right, mapped.bottom)
        }

        fun patch(value: ShapeAwareBubblePatch): ShapeAwareBubblePatch? {
            val src = value.bounds
            val dst = bounds(src.left, src.top, src.right, src.bottom)
            if (dst.width <= 0 || dst.height <= 0) return null
            if (clockwise == 0 && dst == src) return value

            // Derive the two source strides once, then copy only visible output pixels.
            val stepX: Int
            val stepY: Int
            val firstX: Int
            val firstY: Int
            when (clockwise) {
                90 -> {
                    firstX = dst.top
                    firstY = width - 1 - dst.left
                    stepX = -src.width
                    stepY = 1
                }
                180 -> {
                    firstX = width - 1 - dst.left
                    firstY = height - 1 - dst.top
                    stepX = -1
                    stepY = -src.width
                }
                270 -> {
                    firstX = height - 1 - dst.top
                    firstY = dst.left
                    stepX = src.width
                    stepY = -1
                }
                else -> {
                    firstX = dst.left
                    firstY = dst.top
                    stepX = 1
                    stepY = src.width
                }
            }
            val colors = IntArray(dst.width * dst.height)
            var sourceRow = (firstY - src.top) * src.width + (firstX - src.left)
            var next = 0
            repeat(dst.height) {
                if (stepX == 1) {
                    value.pixels.copyInto(colors, next, sourceRow, sourceRow + dst.width)
                    next += dst.width
                } else {
                    var source = sourceRow
                    repeat(dst.width) {
                        colors[next++] = value.pixels[source]
                        source += stepX
                    }
                }
                sourceRow += stepY
            }
            return value.copy(bounds = dst, pixels = colors)
        }
    }

    private fun toOcr(width: Int, height: Int, angle: Int) = Mapping(
        rotatedWidth(width, height, angle), rotatedHeight(width, height, angle), (360 - normalized(angle)) % 360,
    )

    internal fun mapRectToOriginal(rect: Rect, originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int): Rect =
        Mapping(originalWidth, originalHeight, normalized(counterClockwiseDegrees)).rect(rect)

    internal fun mapRectToOcr(rect: Rect, originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int): Rect =
        toOcr(originalWidth, originalHeight, counterClockwiseDegrees).rect(rect)

    private fun remap(blocks: List<TextBlock>, mapping: Mapping, presentationAngle: Int): List<TextBlock> =
        blocks.map { block ->
            block.copy(
                boundingBox = mapping.rect(block.boundingBox),
                sourceBoxes = block.sourceBoxes.map(mapping::rect),
                presentationRotationDegrees = presentationAngle,
            )
        }

    fun mapBlocksToOriginal(
        blocks: List<TextBlock>, originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int,
    ): List<TextBlock> {
        val angle = normalized(counterClockwiseDegrees)
        if (angle == 0) return blocks
        return remap(blocks, Mapping(originalWidth, originalHeight, angle), angle)
    }

    fun mapBlocksToOcr(
        blocks: List<TextBlock>, originalWidth: Int, originalHeight: Int, counterClockwiseDegrees: Int,
    ): List<TextBlock> {
        val angle = normalized(counterClockwiseDegrees)
        if (angle == 0) return blocks
        return remap(blocks, toOcr(originalWidth, originalHeight, angle), 0)
    }

    fun mapPatchesToOriginal(
        patches: List<ShapeAwareBubblePatch>, originalImageWidth: Int, originalImageHeight: Int,
        counterClockwiseDegrees: Int,
    ): List<ShapeAwareBubblePatch> {
        if (patches.isEmpty()) return patches
        val angle = normalized(counterClockwiseDegrees)
        require(canUseOcrSpacePixelMask(angle)) { "Pixel masks need a quarter-turn transform" }
        if (angle == 0 && patches.all { patch ->
                val b = patch.bounds
                b.left >= 0 && b.top >= 0 && b.right <= originalImageWidth && b.bottom <= originalImageHeight
            }) return patches
        val mapping = Mapping(originalImageWidth, originalImageHeight, angle)
        return patches.mapNotNull(mapping::patch)
    }
}
