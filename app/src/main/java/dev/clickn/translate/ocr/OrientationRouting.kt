package dev.clickn.translate.ocr

import dev.clickn.translate.data.OcrEngineKind

object OrientationRouting {
    @Suppress("UNUSED_PARAMETER")
    fun resolveEngine(
        orientation: TextOrientation,
        sourceLangBcp47: String,
        userEngine: OcrEngineKind,
        hasMangaOcr: Boolean,
        baiduConfigured: Boolean,
    ): OcrEngineKind? {
        if (userEngine != OcrEngineKind.ML_KIT_AUTO || orientation != TextOrientation.VERTICAL_RTL) return null
        if (sourceLangBcp47.startsWith("zh", ignoreCase = true)) return OcrEngineKind.ML_KIT_CHINESE
        val japanese = sourceLangBcp47.equals("ja", true) || sourceLangBcp47.startsWith("ja-", true)
        return if (hasMangaOcr && (japanese || sourceLangBcp47.equals("auto", true))) OcrEngineKind.MANGA_OCR_JA else null
    }
}
