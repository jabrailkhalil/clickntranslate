package dev.clickn.translate.ui

import android.graphics.Color
import kotlin.math.roundToInt

internal data class VisualColorPickerState(
    val hue: Float,
    val saturation: Float,
    val value: Float,
    val alpha: Float,
) {
    fun normalized() = copy(
        hue = hue.coerceIn(0f, MAX_HUE),
        saturation = saturation.unitInterval(),
        value = value.unitInterval(),
        alpha = alpha.unitInterval(),
    )

    fun toArgb(): Int = normalized().let { color ->
        Color.HSVToColor(alphaByte(color.alpha), floatArrayOf(color.hue, color.saturation, color.value))
    }

    companion object {
        const val MAX_HUE = 359.999f

        fun fromArgb(argb: Int): VisualColorPickerState {
            val channels = FloatArray(3)
            Color.colorToHSV(argb, channels)
            return VisualColorPickerState(channels[0], channels[1], channels[2], Color.alpha(argb) / 255f)
        }
    }
}

internal data class SaturationValueSelection(val saturation: Float, val value: Float)

internal fun saturationValueFromPosition(x: Float, y: Float, width: Float, height: Float): SaturationValueSelection {
    if (width <= 0 || height <= 0) return SaturationValueSelection(0f, 1f)
    return SaturationValueSelection(
        saturation = (x / width).unitInterval(),
        value = 1f - (y / height).unitInterval(),
    )
}

internal data class VisualColorDialogBounds(val widthDp: Float, val maxHeightDp: Float)

internal fun visualColorDialogBounds(availableWidthDp: Float, availableHeightDp: Float) =
    VisualColorDialogBounds(availableWidthDp.coerceIn(0f, 400f), availableHeightDp.coerceIn(0f, 560f))

internal fun alphaByte(alpha: Float): Int = (alpha.unitInterval() * 255f).roundToInt()

private fun Float.unitInterval() = coerceIn(0f, 1f)
