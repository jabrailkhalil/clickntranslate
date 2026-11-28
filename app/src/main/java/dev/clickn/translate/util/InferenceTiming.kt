package dev.clickn.translate.util

internal data class GenerationTiming(
    val queueMs: Long,
    val firstOutputMs: Long?,
    val totalMs: Long,
    val outputPiecesPerSecond: Double?,
)

internal data class InferenceStageSummary(val totalUs: Long, val accountedUs: Long, val unaccountedUs: Long)

internal object InferenceTiming {
    fun elapsedMs(startMs: Long, endMs: Long): Long = positiveInterval(startMs, endMs)
    fun elapsedUs(startNs: Long, endNs: Long): Long = positiveInterval(startNs, endNs) / 1_000

    fun stageSummary(totalUs: Long, stagesUs: Iterable<Long>): InferenceStageSummary {
        val total = totalUs.coerceAtLeast(0)
        var accounted = 0L
        for (stage in stagesUs) accounted += stage.coerceIn(0, Long.MAX_VALUE - accounted)
        return InferenceStageSummary(total, accounted, (total - accounted).coerceAtLeast(0))
    }

    fun generation(
        queuedAtMs: Long,
        startedAtMs: Long,
        firstOutputAtMs: Long?,
        finishedAtMs: Long,
        outputPieces: Int,
    ): GenerationTiming {
        val duration = elapsedMs(startedAtMs, finishedAtMs)
        val first = firstOutputAtMs?.let { elapsedMs(startedAtMs, minOf(it, finishedAtMs)) }
        val rate = if (duration > 0 && outputPieces > 0) outputPieces * 1000.0 / duration else null
        return GenerationTiming(elapsedMs(queuedAtMs, startedAtMs), first, duration, rate)
    }

    private fun positiveInterval(start: Long, end: Long): Long {
        if (end <= start) return 0
        val interval = end - start
        return if (interval >= 0) interval else Long.MAX_VALUE
    }
}
