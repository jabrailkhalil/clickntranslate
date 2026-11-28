package dev.clickn.translate.overlay

internal object OcrDebugBoxLabelFormatter {
    fun format(source: String, translation: String, showSource: Boolean, showTranslation: Boolean,
               sourceLabel: String, translationLabel: String): String = buildString {
        if (showSource) append(sourceLabel).append(": ").append(source.trim())
        if (showTranslation) {
            if (showSource) append('\n')
            append(translationLabel).append(": ").append(translation.trim())
        }
    }
}
