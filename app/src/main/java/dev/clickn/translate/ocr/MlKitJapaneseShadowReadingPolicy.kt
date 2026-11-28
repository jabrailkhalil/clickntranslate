package dev.clickn.translate.ocr

import android.graphics.Rect
import kotlin.math.roundToInt

internal object MlKitJapaneseShadowReadingPolicy {
    fun orderVerticalRtl(
        blocks: List<TextBlock>,
        uprightWidth: Int,
        uprightHeight: Int,
        rotationDegrees: Int,
    ): List<TextBlock> {
        require(uprightWidth > 0 && uprightHeight > 0 && rotationDegrees in supportedRotations)
        fun restore(rect: Rect): Rect {
            val mapped = mapRectToUpright(
                MlKitGeometryRect(rect.left, rect.top, rect.right, rect.bottom), uprightWidth, uprightHeight, rotationDegrees,
            )
            return Rect().apply {
                left = mapped.left
                top = mapped.top
                right = mapped.right
                bottom = mapped.bottom
            }
        }
        val upright = blocks.map { block ->
            block.copy(
                boundingBox = restore(block.boundingBox),
                sourceBoxes = block.sourceBoxes.map(::restore),
                layoutOrientation = TextOrientation.VERTICAL_RTL,
            )
        }
        return sortTextBlocksForReading(upright, TextOrientation.VERTICAL_RTL)
    }

    private val supportedRotations = intArrayOf(-90, 0, 90)

    fun mapRectToUpright(
        rect: MlKitGeometryRect,
        uprightWidth: Int,
        uprightHeight: Int,
        rotationDegrees: Int,
    ): MlKitGeometryRect {
        require(uprightWidth > 0 && uprightHeight > 0)
        fun clip(left: Int, top: Int, right: Int, bottom: Int) = MlKitGeometryRect(
            left.coerceIn(0, uprightWidth), top.coerceIn(0, uprightHeight),
            right.coerceIn(0, uprightWidth), bottom.coerceIn(0, uprightHeight),
        )
        return when (rotationDegrees) {
            0 -> clip(rect.left, rect.top, rect.right, rect.bottom)
            90 -> clip(rect.top, uprightHeight - rect.right, rect.bottom, uprightHeight - rect.left)
            -90 -> clip(uprightWidth - rect.bottom, rect.left, uprightWidth - rect.top, rect.right)
            else -> error("Unsupported recognition rotation: " + rotationDegrees)
        }
    }
}

internal data class MlKitJapaneseShadowRepair(
    val sourceLineIndices: List<Int>,
    val replacement: TextBlock,
    val score: Float,
)

internal object MlKitJapaneseShadowRepairPolicy {
    fun apply(firstPass: List<TextBlock>, repairs: List<MlKitJapaneseShadowRepair>): List<TextBlock> {
        if (repairs.isEmpty()) return firstPass
        val used = BooleanArray(firstPass.size)
        val replacements = arrayOfNulls<TextBlock>(firstPass.size)
        for (repair in repairs.sortedByDescending { it.score }) {
            var first = firstPass.size
            var occupied = false
            for (line in repair.sourceLineIndices) {
                if (line !in used.indices) continue
                if (used[line]) {
                    occupied = true
                    break
                }
                first = minOf(first, line)
            }
            if (occupied || first == firstPass.size) continue
            replacements[first] = repair.replacement
            for (line in repair.sourceLineIndices) if (line in used.indices) used[line] = true
        }
        return buildList(firstPass.size) {
            for ((i, original) in firstPass.withIndex()) {
                val replacement = replacements[i]
                if (replacement != null) add(replacement)
                else if (!used[i]) add(original)
            }
        }
    }

    fun mapNormalizedRectToSource(
        rect: MlKitGeometryRect,
        sourceBounds: MlKitGeometryRect,
        normalizedWidth: Int,
        normalizedHeight: Int,
    ): MlKitGeometryRect {
        require(normalizedWidth > 0 && normalizedHeight > 0)
        fun project(position: Int, length: Int, origin: Int, span: Int): Int =
            origin + (position.coerceIn(0, length) * (span.toFloat() / length)).roundToInt()
        return MlKitGeometryRect(
            project(rect.left, normalizedWidth, sourceBounds.left, sourceBounds.width),
            project(rect.top, normalizedHeight, sourceBounds.top, sourceBounds.height),
            project(rect.right, normalizedWidth, sourceBounds.left, sourceBounds.width),
            project(rect.bottom, normalizedHeight, sourceBounds.top, sourceBounds.height),
        )
    }
}
