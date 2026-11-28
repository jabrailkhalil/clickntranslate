package dev.clickn.translate.ocr

internal object PaddleRecognitionAcceptancePolicy {
    const val MINIMUM_SCORE = 0.5f

    fun accepts(text: String, score: Float) =
        score >= MINIMUM_SCORE && score <= 1f && text.any { !it.isWhitespace() }
}
