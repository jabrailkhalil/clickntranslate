package dev.clickn.translate.ocr

import kotlin.math.abs

internal object MlKitTextResultPolicy {
    fun confidence(lineConfidence: Float, elementConfidences: List<Float>): Float {
        if (lineConfidence.isFinite() && lineConfidence >= 0f) return lineConfidence.coerceAtMost(1f)
        var valid = 0
        var total = 0.0
        for (element in elementConfidences) {
            if (element.isFinite() && element >= 0f) {
                valid++
                total += element
            }
        }
        return if (valid == 0) 0f else (total / valid).toFloat().coerceAtMost(1f)
    }

    fun effectiveLanguage(detectedLineLanguage: String?, detectedBlockLanguage: String?, configuredLanguage: String): String {
        fun detected(tag: String?) = tag?.trim()?.takeIf { it.isNotEmpty() && !it.equals("und", ignoreCase = true) }
        return detected(detectedLineLanguage) ?: detected(detectedBlockLanguage) ?: configuredLanguage
    }

    fun layoutOrientation(
        width: Int,
        height: Int,
        angleDegrees: Float,
        languageTag: String,
        geometryPoints: List<MlKitGeometryPoint> = emptyList(),
    ): TextOrientation {
        val vertical = when (MlKitJapaneseGeometryPolicy.dominantAxis(geometryPoints)) {
            MlKitGeometryAxis.VERTICAL -> true
            MlKitGeometryAxis.HORIZONTAL -> false
            MlKitGeometryAxis.UNKNOWN ->
                height >= width.coerceAtLeast(1) * 1.25f || abs(angleDegrees % 180f) in 60f..120f
        }
        if (!vertical) return TextOrientation.HORIZONTAL_LTR
        val tag = languageTag.trim()
        val end = tag.indexOf('-').let { if (it < 0) tag.length else it }
        val eastAsian = end == 2 && (tag.startsWith("ja", true) || tag.startsWith("zh", true) || tag.startsWith("ko", true))
        return if (eastAsian) TextOrientation.VERTICAL_RTL else TextOrientation.STACKED
    }
}
