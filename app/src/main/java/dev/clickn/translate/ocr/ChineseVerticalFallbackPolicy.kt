package dev.clickn.translate.ocr

import dev.clickn.translate.data.OcrEngineKind

internal fun shouldRerunLowQualityChinesePaddleOcr(
    sourceLangBcp47: String,
    engine: OcrEngineKind,
    autoDetect: Boolean,
    manualOrientationLocked: Boolean,
    imageWidth: Int,
    imageHeight: Int,
    blockCount: Int,
    portraitBlockCount: Int,
    nonWhitespaceChars: Int,
): Boolean {
    if (!autoDetect || manualOrientationLocked || engine != OcrEngineKind.PADDLE_ONNX) return false
    if (imageWidth <= 0 || imageHeight <= 0 || blockCount !in 0..3 || portraitBlockCount !in 0..blockCount) return false
    if (nonWhitespaceChars !in 0..12 || blockCount > 0 && nonWhitespaceChars > blockCount * 5) return false

    val portraitPage = imageHeight >= imageWidth * 1.25f
    val portraitText = blockCount > 0 && portraitBlockCount == blockCount
    if (!portraitPage && !portraitText) return false
    val tag = sourceLangBcp47.trim()
    return tag.equals("zh", ignoreCase = true) || tag.startsWith("zh-", ignoreCase = true)
}
