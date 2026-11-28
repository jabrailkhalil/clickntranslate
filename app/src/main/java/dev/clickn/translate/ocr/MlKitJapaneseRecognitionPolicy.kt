package dev.clickn.translate.ocr

import android.graphics.Rect
import kotlin.math.ceil
import kotlin.math.floor

internal object MlKitJapaneseInputPolicy {
    fun plan(width: Int, height: Int): MlKitInputScalePlan {
        require(width > 0 && height > 0)
        val shortSide = minOf(width, height)
        val longSide = maxOf(width, height)
        val targetScale = (1200f / shortSide).coerceIn(1f, 3f)
        val scale = minOf(targetScale, 3000f / longSide)
        return MlKitInputScalePlan(width, height, (width * scale).toInt().coerceAtLeast(1), (height * scale).toInt().coerceAtLeast(1))
    }
}

internal data class MlKitInputScalePlan(
    val inputWidth: Int,
    val inputHeight: Int,
    val outputWidth: Int,
    val outputHeight: Int,
) {
    val changed get() = inputWidth != outputWidth || inputHeight != outputHeight
    val scaleX get() = outputWidth.toFloat() / inputWidth
    val scaleY get() = outputHeight.toFloat() / inputHeight

    fun mapRectToInput(rect: Rect): Rect {
        val sx = scaleX
        val sy = scaleY
        return Rect(
            floor(rect.left / sx).toInt().coerceIn(0, inputWidth),
            floor(rect.top / sy).toInt().coerceIn(0, inputHeight),
            ceil(rect.right / sx).toInt().coerceIn(0, inputWidth),
            ceil(rect.bottom / sy).toInt().coerceIn(0, inputHeight),
        )
    }
}

internal data class MlKitGeometryPoint(val x: Float, val y: Float)
internal enum class MlKitGeometryAxis { HORIZONTAL, VERTICAL, UNKNOWN }

internal object MlKitJapaneseGeometryPolicy {
    fun dominantAxis(points: List<MlKitGeometryPoint>): MlKitGeometryAxis {
        if (points.size < 2) return MlKitGeometryAxis.UNKNOWN
        var left = Float.POSITIVE_INFINITY
        var top = Float.POSITIVE_INFINITY
        var right = Float.NEGATIVE_INFINITY
        var bottom = Float.NEGATIVE_INFINITY
        for (point in points) {
            left = minOf(left, point.x)
            right = maxOf(right, point.x)
            top = minOf(top, point.y)
            bottom = maxOf(bottom, point.y)
        }
        val width = right - left
        val height = bottom - top
        return when {
            width > 0f && width >= height * 1.25f -> MlKitGeometryAxis.HORIZONTAL
            height > 0f && height >= width * 1.25f -> MlKitGeometryAxis.VERTICAL
            else -> MlKitGeometryAxis.UNKNOWN
        }
    }
}
