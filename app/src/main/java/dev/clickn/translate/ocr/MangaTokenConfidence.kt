package dev.clickn.translate.ocr

import kotlin.math.exp

internal data class MangaTokenPrediction(val tokenId: Int, val confidence: Float)
internal data class MangaSequenceConfidence(val average: Float, val minimum: Float, val tokenCount: Int)

internal fun mangaTokenPrediction(logitsByStep: Array<FloatArray>, calculateConfidence: Boolean): MangaTokenPrediction {
    val scores = logitsByStep.lastOrNull()
    require(scores != null && scores.isNotEmpty()) { "A decoder step must contain token scores" }

    var token = 0
    for (candidate in 1 until scores.size) {
        if (scores[candidate] > scores[token]) token = candidate
    }
    if (!calculateConfidence) return MangaTokenPrediction(token, Float.NaN)

    // Subtracting the winning logit makes its normalized weight one.
    val peak = scores[token].toDouble()
    val totalWeight = scores.sumOf { exp(it.toDouble() - peak) }
    return MangaTokenPrediction(token, (1.0 / totalWeight).toFloat())
}

internal fun mangaSequenceConfidence(confidences: List<Float>): MangaSequenceConfidence {
    var count = 0
    var sum = 0.0
    var least = Float.POSITIVE_INFINITY
    for (value in confidences) {
        if (!value.isFinite()) continue
        count++
        sum += value
        least = minOf(least, value)
    }
    return if (count == 0) MangaSequenceConfidence(Float.NaN, Float.NaN, 0)
    else MangaSequenceConfidence((sum / count).toFloat(), least, count)
}
