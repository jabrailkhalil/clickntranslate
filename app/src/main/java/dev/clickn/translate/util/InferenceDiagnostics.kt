package dev.clickn.translate.util

import java.util.PriorityQueue
import java.util.RandomAccess
import kotlin.math.roundToInt

internal data class DecoderStepTimingSample(val stepIndex: Int, val inputLength: Int, val runUs: Long)

internal data class DecoderStepTimingSummary(
    val count: Int = 0, val averageUs: Long = 0, val minUs: Long = 0,
    val p50Us: Long = 0, val p90Us: Long = 0, val p95Us: Long = 0, val maxUs: Long = 0,
    val firstQuarterAverageUs: Long = 0, val lastQuarterAverageUs: Long = 0,
    val slowest: List<DecoderStepTimingSample> = emptyList(),
)

internal data class InferenceRuntimeSnapshot(
    val elapsedRealtimeNs: Long, val processCpuMs: Long, val callerThreadCpuNs: Long?,
    val callerThreadId: Int? = null, val callerThreadName: String? = null, val callerThreadPriority: Int? = null,
    val gcCount: Long? = null, val gcTimeMs: Long? = null,
    val blockingGcCount: Long? = null, val blockingGcTimeMs: Long? = null,
    val javaHeapUsedBytes: Long = 0, val nativeHeapAllocatedBytes: Long = 0, val thermalStatus: Int? = null,
)

internal data class InferenceRuntimeDelta(
    val wallUs: Long, val processCpuMs: Long, val processCpuCorePermille: Int?,
    val callerThreadCpuUs: Long?, val callerThreadCpuWallPermille: Int?,
    val callerThreadStartId: Int?, val callerThreadEndId: Int?,
    val callerThreadStartName: String?, val callerThreadEndName: String?,
    val callerThreadStartPriority: Int?, val callerThreadEndPriority: Int?,
    val gcCount: Long?, val gcTimeMs: Long?, val blockingGcCount: Long?, val blockingGcTimeMs: Long?,
    val javaHeapDeltaBytes: Long, val nativeHeapDeltaBytes: Long,
    val javaHeapEndBytes: Long, val nativeHeapEndBytes: Long, val thermalStart: Int?, val thermalEnd: Int?,
)

internal object InferenceDiagnostics {
    private val thermalLevels = listOf("none", "light", "moderate", "severe", "critical", "emergency", "shutdown")

    fun thermalStatusName(status: Int?): String =
        if (status == null) "unsupported" else thermalLevels.getOrNull(status) ?: "unknown($status)"

    fun summarizeDecoderSteps(samples: List<DecoderStepTimingSample>, maxSlowest: Int = 3): DecoderStepTimingSummary {
        val count = samples.size
        if (count == 0) return DecoderStepTimingSummary()
        val quarter = (count - 1) / 4 + 1
        val durations = LongArray(count)
        var firstSum = 0.0
        var lastSum = 0.0
        val topCount = maxSlowest.coerceIn(0, count)
        val indexed = if (samples is RandomAccess) samples else samples.toList()
        // Preserve input order for equal timing and step, even when retaining only the top few.
        val order = Comparator<Int> { a, b ->
            val priority = durations[b].compareTo(durations[a])
            if (priority != 0) priority else {
                val step = indexed[a].stepIndex.compareTo(indexed[b].stepIndex)
                if (step == 0) a.compareTo(b) else step
            }
        }
        val top = PriorityQueue<Int>(order.reversed())
        for ((index, sample) in indexed.withIndex()) {
            val elapsed = sample.runUs.coerceAtLeast(0L)
            durations[index] = elapsed
            if (index < quarter) firstSum += elapsed
            if (index >= count - quarter) lastSum += elapsed
            if (top.size < topCount) top.add(index)
            else if (topCount > 0 && order.compare(index, top.peek()) < 0) {
                top.remove()
                top.add(index)
            }
        }
        val slowest = top.sortedWith(order).map { index ->
            val sample = indexed[index]
            if (sample.runUs < 0L) sample.copy(runUs = 0L) else sample
        }
        durations.sort()
        fun percentile(pct: Int) = durations[((count.toLong() * pct - 1) / 100).toInt()]
        return DecoderStepTimingSummary(
            count = count, minUs = durations.first(), maxUs = durations.last(), averageUs = durations.average().toLong(),
            p50Us = percentile(50), p90Us = percentile(90), p95Us = percentile(95),
            firstQuarterAverageUs = (firstSum / quarter).toLong(), lastQuarterAverageUs = (lastSum / quarter).toLong(),
            slowest = slowest,
        )
    }

    fun runtimeDelta(start: InferenceRuntimeSnapshot, end: InferenceRuntimeSnapshot): InferenceRuntimeDelta {
        fun counter(a: Long?, b: Long?) = if (a == null || b == null) null else InferenceTiming.elapsedMs(a, b)
        val wall = InferenceTiming.elapsedUs(start.elapsedRealtimeNs, end.elapsedRealtimeNs)
        fun relative(value: Long, scale: Double): Int? =
            if (wall == 0L) null else (value * scale / wall).roundToInt()
        val cpu = InferenceTiming.elapsedMs(start.processCpuMs, end.processCpuMs)
        val thread = if (start.callerThreadId == null || start.callerThreadId != end.callerThreadId) null
            else counter(start.callerThreadCpuNs, end.callerThreadCpuNs)?.div(1_000)
        return InferenceRuntimeDelta(
            wallUs = wall, processCpuMs = cpu, processCpuCorePermille = relative(cpu, 1_000_000.0),
            callerThreadCpuUs = thread, callerThreadCpuWallPermille = thread?.let { relative(it, 1_000.0) },
            callerThreadStartId = start.callerThreadId, callerThreadEndId = end.callerThreadId,
            callerThreadStartName = start.callerThreadName, callerThreadEndName = end.callerThreadName,
            callerThreadStartPriority = start.callerThreadPriority, callerThreadEndPriority = end.callerThreadPriority,
            gcCount = counter(start.gcCount, end.gcCount), gcTimeMs = counter(start.gcTimeMs, end.gcTimeMs),
            blockingGcCount = counter(start.blockingGcCount, end.blockingGcCount),
            blockingGcTimeMs = counter(start.blockingGcTimeMs, end.blockingGcTimeMs),
            javaHeapDeltaBytes = end.javaHeapUsedBytes - start.javaHeapUsedBytes,
            nativeHeapDeltaBytes = end.nativeHeapAllocatedBytes - start.nativeHeapAllocatedBytes,
            javaHeapEndBytes = end.javaHeapUsedBytes, nativeHeapEndBytes = end.nativeHeapAllocatedBytes,
            thermalStart = start.thermalStatus, thermalEnd = end.thermalStatus,
        )
    }
}
