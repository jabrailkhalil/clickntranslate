package dev.clickn.translate.ocr

import java.util.Locale

internal data class OcrResultQualityIssue(
    val blockCount: Int,
    val nonWhitespaceChars: Int,
    val averageConfidence: Float,
    val lowConfidenceBlockCount: Int,
    val lowConfidenceRatio: Float,
) {
    fun toLogString(): String = String.format(
        Locale.US, "blocks=%d chars=%d avgConf=%.3f lowConf=%d ratio=%.3f",
        blockCount, nonWhitespaceChars, averageConfidence, lowConfidenceBlockCount, lowConfidenceRatio,
    )
}

internal fun findOcrResultQualityIssue(blocks: List<TextBlock>): OcrResultQualityIssue? {
    if (blocks.isEmpty()) return null
    var sum = 0.0
    var lowCount = 0
    for (block in blocks) {
        val confidence = block.confidence.coerceIn(0f, 1f)
        sum += confidence
        if (confidence < 0.45f) lowCount++
    }
    val average = (sum / blocks.size).toFloat()
    val lowRatio = lowCount.toFloat() / blocks.size
    val veryLow = average < 0.35f && lowRatio >= 0.5f
    val mostlyLow = average < 0.45f && lowRatio >= 0.8f
    if (!veryLow && !mostlyLow) return null

    var chars = 0
    for (block in blocks) {
        chars += block.text.count { !it.isWhitespace() }
        if (!veryLow && chars > 24) return null
    }
    return OcrResultQualityIssue(blocks.size, chars, average, lowCount, lowRatio)
}
