package dev.clickn.translate.capture

import java.util.Locale

internal enum class LoopOcrTextRelation { FIRST_OBSERVATION, EXACT, GROWING, OCR_JITTER, CHANGED }

internal data class LoopOcrTextObservation(
    val relation: LoopOcrTextRelation,
    val shouldResetStableTimer: Boolean,
    val maxObservedLength: Int,
    val similarity: Float,
)

internal object LoopOcrTextStabilityPolicy {
    const val OCR_JITTER_SIMILARITY_THRESHOLD = 0.95f
    private const val EDGE_LENGTH = 1_000

    fun observe(previousText: String?, currentText: String, maxObservedLength: Int): LoopOcrTextObservation =
        classify(previousText?.let(::normalized), normalized(currentText), maxObservedLength)

    fun compareToProcessedText(processedText: String, currentText: String): LoopOcrTextObservation {
        val baseline = normalized(processedText)
        return classify(baseline, normalized(currentText), baseline.length)
    }

    fun isLikelySameProcessedText(observation: LoopOcrTextObservation): Boolean = when (observation.relation) {
        LoopOcrTextRelation.EXACT, LoopOcrTextRelation.OCR_JITTER -> true
        else -> false
    }

    private fun normalized(text: String): String = text.lowercase(Locale.ROOT).filterNot { it.isWhitespace() }

    private fun classify(old: String?, now: String, longest: Int): LoopOcrTextObservation {
        val highWater = maxOf(now.length, longest)
        if (old == null) return LoopOcrTextObservation(LoopOcrTextRelation.FIRST_OBSERVATION, true, highWater, 0f)
        if (old == now) return LoopOcrTextObservation(LoopOcrTextRelation.EXACT, false, highWater, 1f)
        val score = similarity(edges(old), edges(now))
        val growing = now.length > longest && old.isNotEmpty() &&
            old.commonPrefixWith(now).length >= (old.length * 0.8f).toInt()
        return when {
            growing -> LoopOcrTextObservation(LoopOcrTextRelation.GROWING, true, highWater, score)
            score >= OCR_JITTER_SIMILARITY_THRESHOLD -> LoopOcrTextObservation(LoopOcrTextRelation.OCR_JITTER, false, highWater, score)
            else -> LoopOcrTextObservation(LoopOcrTextRelation.CHANGED, true, now.length, score)
        }
    }

    private fun edges(value: String): String = if (value.length <= 2 * EDGE_LENGTH) value else
        value.substring(0, EDGE_LENGTH) + value.substring(value.length - EDGE_LENGTH)

    // OCR usually changes only a small span. Exact shared ends contribute zero edit cost.
    private fun similarity(a: String, b: String): Float {
        val shorter = if (a.length <= b.length) a else b
        val longer = if (a.length <= b.length) b else a
        if (longer.isEmpty()) return 1f
        var first = 0
        var end = shorter.length
        var last = longer.length
        while (first < end && shorter[first] == longer[first]) first++
        while (end > first && shorter[end - 1] == longer[last - 1]) {
            end--
            last--
        }
        val columns = end - first
        var distance = last - first
        if (columns != 0) {
            val row = IntArray(columns + 1) { it }
            for (index in first until last) {
                var diagonal = row[0]
                row[0] = index - first + 1
                for (j in 1..columns) {
                    val above = row[j]
                    val replace = diagonal + if (longer[index] == shorter[first + j - 1]) 0 else 1
                    row[j] = minOf(replace, above + 1, row[j - 1] + 1)
                    diagonal = above
                }
            }
            distance = row[columns]
        }
        return 1f - distance.toFloat() / longer.length
    }
}
