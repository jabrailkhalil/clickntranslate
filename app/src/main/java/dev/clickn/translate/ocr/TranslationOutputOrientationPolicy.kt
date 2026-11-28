package dev.clickn.translate.ocr

import dev.clickn.translate.data.TranslationOutputDirection
import dev.clickn.translate.data.TranslationOutputLayout

internal object TranslationOutputOrientationPolicy {
    fun resolve(
        recognized: TextOrientation,
        followRecognition: Boolean,
        layout: TranslationOutputLayout,
        direction: TranslationOutputDirection,
    ): TextOrientation {
        if (followRecognition) {
            return if (recognized == TextOrientation.UNKNOWN) TextOrientation.HORIZONTAL_LTR else recognized
        }
        val rtl = direction == TranslationOutputDirection.RIGHT_TO_LEFT
        return when (layout) {
            TranslationOutputLayout.VERTICAL -> if (rtl) TextOrientation.VERTICAL_RTL else TextOrientation.VERTICAL_LTR
            else -> if (rtl) TextOrientation.HORIZONTAL_RTL else TextOrientation.HORIZONTAL_LTR
        }
    }
}
