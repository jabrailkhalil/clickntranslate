package dev.clickn.translate.util

import android.os.Debug
import android.os.Process
import android.os.SystemClock
import dev.clickn.translate.data.LogRepository
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.abs
import kotlin.math.round
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

internal enum class RuntimePerformanceStage(val displayName: String, val category: LogRepository.Category, val minimumSlowdownMs: Long) {
    CAPTURE("截屏", LogRepository.Category.CAPTURE, 750),
    OCR("OCR", LogRepository.Category.OCR, 1500),
    TRANSLATION("翻译", LogRepository.Category.TRANSLATE, 3000),
}

internal data class RuntimePerformanceAnomalyDecision(val anomalous: Boolean, val baselineMs: Long?, val ratio: Double?)

internal data class RuntimePerformanceSnapshot(
    val ocrElapsedMs: Long? = null, val translationElapsedMs: Long? = null,
    val translationInferenceTotalMs: Double? = null, val translationInitMs: Double? = null,
    val translationPrefillMs: Double? = null, val translationDecodeMs: Double? = null,
    val translationInputTokens: Int? = null, val translationOutputTokens: Int? = null,
    val translationPrefillTokensPerSecond: Double? = null, val translationDecodeTokensPerSecond: Double? = null,
    val memoryMb: Int? = null, val cpuCoreUsage: Float? = null,
)

internal data class RuntimeLlmInferenceMetrics(
    val initMs: Double?, val prefillMs: Double?, val decodeMs: Double?, val totalMs: Double,
    val inputTokens: Int?, val outputTokens: Int?,
    val prefillTokensPerSecond: Double?, val decodeTokensPerSecond: Double?,
)

internal data class RuntimeResourceSample(val memoryMb: Int, val cpuCoreUsage: Float?)

internal class RuntimeResourceSampler(
    private val elapsedRealtimeMs: () -> Long = SystemClock::elapsedRealtime,
    private val processCpuTimeMs: () -> Long = Process::getElapsedCpuTime,
    private val totalPssKb: () -> Long = Debug::getPss,
) {
    private data class Reading(val wall: Long, val cpu: Long)
    private val readings = ArrayDeque<Reading>()

    fun reset() = readings.clear()

    fun sample(): RuntimeResourceSample {
        val latest = Reading(elapsedRealtimeMs(), processCpuTimeMs())
        val last = readings.lastOrNull()
        if (last != null && (latest.wall <= last.wall || latest.cpu < last.cpu)) reset()
        readings.addLast(latest)
        val cutoff = latest.wall - 2000
        while (readings.size > 1 && readings[1].wall <= cutoff) readings.removeFirst()
        val usage = if (readings.size < 2) null else {
            val first = readings.first()
            val duration = latest.wall - maxOf(cutoff, first.wall)
            var used = (latest.cpu - first.cpu).toDouble()
            if (first.wall < cutoff) {
                val following = readings[1]
                val fraction = (cutoff - first.wall).toDouble() / (following.wall - first.wall)
                used -= fraction * (following.cpu - first.cpu)
            }
            (used / duration).coerceAtLeast(0.0).toFloat()
        }
        val kb = totalPssKb().coerceAtLeast(0)
        val mb = kb / 1024 + if (kb % 1024 >= 512) 1 else 0
        return RuntimeResourceSample(mb.coerceAtMost(Int.MAX_VALUE.toLong()).toInt(), usage)
    }
}

private fun Double?.measurement() = this?.takeIf { it.isFinite() && it >= 0 }
private fun Int?.count() = this?.takeIf { it >= 0 }
private fun rate(tokens: Int?, milliseconds: Double?): Double? =
    if (tokens == null || milliseconds == null || milliseconds <= 0) null else tokens * 1000.0 / milliseconds

internal object RuntimePerformanceValueFormatter {
    private const val MISSING = "—"
    private fun decimal(value: Double, digits: Int) = String.format(Locale.US, "%.${digits}f", value)
    fun duration(elapsedMs: Number?): String {
        val ms = elapsedMs?.toDouble().measurement() ?: return MISSING
        if (ms >= 1000) return "${decimal(ms / 1000, 2)} s"
        return if (abs(ms - round(ms)) < 0.05) "${ms.toLong()} ms" else "${decimal(ms, 1)} ms"
    }
    fun cpuCores(cores: Float?) = cores?.let { decimal(it.coerceAtLeast(0f).toDouble(), 1) } ?: MISSING
    fun memory(memoryMb: Int?) = memoryMb?.let { "$it MB" } ?: MISSING
    fun tokens(count: Int?) = count?.let { "$it tokens" } ?: MISSING
    fun estimatedTokens(count: Int?) = count?.let { "~$it tokens" } ?: MISSING
    private fun speed(value: Double?, prefix: String): String =
        value.measurement()?.let { "$prefix${decimal(it, 1)} tok/s" } ?: MISSING
    fun tokensPerSecond(rate: Double?) = speed(rate, "")
    fun estimatedTokensPerSecond(rate: Double?) = speed(rate, "~")
}

internal object RuntimeLlmInferenceMetricsPolicy {
    fun resolve(initMs: Double? = null, firstTokenMs: Long?, totalMs: Long, inputTokens: Int?,
                outputTokens: Int?, reportedTokensPerSecond: Double? = null): RuntimeLlmInferenceMetrics {
        val total = totalMs.coerceAtLeast(0L).toDouble()
        val first = firstTokenMs?.takeIf { it >= 0 }?.toDouble()?.coerceAtMost(total)
        val decode = first?.let { total - it }
        val input = inputTokens.count()
        val output = outputTokens.count()
        val prefillRate = rate(input?.takeIf { it > 0 }, first)
        val laterTokens = output?.takeIf { it > 1 }?.minus(1)
        return RuntimeLlmInferenceMetrics(initMs.measurement(), first, decode, total, input, output,
            prefillRate, reportedTokensPerSecond.measurement() ?: rate(laterTokens, decode))
    }
}

internal object RuntimePerformanceAnomalyPolicy {
    const val MIN_BASELINE_SAMPLES = 3
    const val MAX_BASELINE_SAMPLES = 9
    const val SLOWDOWN_RATIO_PERCENT = 180

    fun evaluate(recentSamplesMs: List<Long>, elapsedMs: Long, minimumSlowdownMs: Long): RuntimePerformanceAnomalyDecision {
        val unknown = RuntimePerformanceAnomalyDecision(false, null, null)
        if (elapsedMs < 0 || recentSamplesMs.size < MIN_BASELINE_SAMPLES) return unknown
        val ordered = LongArray(recentSamplesMs.size)
        var count = 0
        for (ms in recentSamplesMs) if (ms >= 0) ordered[count++] = ms
        if (count < MIN_BASELINE_SAMPLES) return unknown
        ordered.sort(0, count)
        val median = ordered[count / 2]
        if (median == 0L) return RuntimePerformanceAnomalyDecision(false, median, null)
        // Compare five times elapsed with nine times median without overflowing either product.
        val high = elapsedMs / 9 - median / 5
        val slower = high > 0 || high == 0L && 5 * (elapsedMs % 9) >= 9 * (median % 5)
        return RuntimePerformanceAnomalyDecision(slower && elapsedMs - median >= minimumSlowdownMs, median, elapsedMs.toDouble() / median)
    }
}

internal data class ScreenWakePerformanceContext(val wakeAgeMs: Long, val screenOffDurationMs: Long?, val idleConnectionsCleared: Int)

internal object RuntimePerformanceKeyPolicy {
    private fun exponent(n: Long) = 63 - n.coerceAtLeast(1).countLeadingZeroBits()
    fun bitmap(operation: String, width: Int, height: Int) =
        "$operation/pixels-2^${exponent(width.coerceAtLeast(0).toLong() * height.coerceAtLeast(0))}"
    fun text(operation: String, itemCount: Int, characterCount: Int) =
        "$operation/items-2^${exponent(itemCount.toLong())}/chars-2^${exponent(characterCount.toLong())}"
}

@Singleton
class RuntimePerformanceDiagnostics @Inject constructor(private val logRepository: LogRepository) {
    private data class Workload(val durations: ArrayDeque<Long> = ArrayDeque(), var lastWarning: Long? = null)
    private data class Wake(val at: Long, val offMs: Long?, val cleared: Int, var claimed: Boolean = false)
    private val lock = Any()
    private val histories = LinkedHashMap<Pair<RuntimePerformanceStage, String>, Workload>(32, 0.75f, true)
    private val published = MutableStateFlow(RuntimePerformanceSnapshot())
    internal val performanceSnapshot = published.asStateFlow()
    private var sampler = RuntimeResourceSampler()
    private var enabled = false
    private var wake: Wake? = null

    internal constructor(logRepository: LogRepository, resourceSampler: RuntimeResourceSampler) : this(logRepository) {
        sampler = resourceSampler
    }

    fun setPerformanceOverlayEnabled(enabled: Boolean) = synchronized(lock) {
        if (this.enabled == enabled) return@synchronized
        this.enabled = enabled
        sampler.reset()
        published.value = if (enabled) sampled(published.value) else RuntimePerformanceSnapshot()
    }

    fun isPerformanceOverlayEnabled() = synchronized(lock) { enabled }

    private fun sampled(snapshot: RuntimePerformanceSnapshot): RuntimePerformanceSnapshot {
        val resource = sampler.sample()
        return snapshot.copy(memoryMb = resource.memoryMb, cpuCoreUsage = resource.cpuCoreUsage)
    }

    fun beginTranslation() = synchronized(lock) {
        if (enabled) {
            val previous = published.value
            published.value = RuntimePerformanceSnapshot(ocrElapsedMs = previous.ocrElapsedMs,
                memoryMb = previous.memoryMb, cpuCoreUsage = previous.cpuCoreUsage)
        }
    }

    fun recordLlmInference(firstTokenMs: Long?, totalMs: Long, inputTokens: Int?, outputTokens: Int?,
                           reportedTokensPerSecond: Double? = null, initMs: Double? = null) {
        synchronized(lock) {
            if (enabled) record(RuntimeLlmInferenceMetricsPolicy.resolve(initMs, firstTokenMs, totalMs,
                inputTokens, outputTokens, reportedTokensPerSecond))
        }
    }

    fun recordLlmInferencePhases(initMs: Double, prefillMs: Double, decodeMs: Double, totalMs: Double, inputTokens: Int, outputTokens: Int) {
        synchronized(lock) {
            if (!enabled) return
            val prefill = prefillMs.measurement()
            val decode = decodeMs.measurement()
            val input = inputTokens.count()
            val output = outputTokens.count()
            record(RuntimeLlmInferenceMetrics(initMs.measurement(), prefill, decode, totalMs.measurement() ?: 0.0,
                input, output, rate(input, prefill), rate(output, decode)))
        }
    }

    private fun record(metrics: RuntimeLlmInferenceMetrics) {
        published.value = sampled(published.value.copy(translationInferenceTotalMs = metrics.totalMs,
            translationInitMs = metrics.initMs, translationPrefillMs = metrics.prefillMs, translationDecodeMs = metrics.decodeMs,
            translationInputTokens = metrics.inputTokens, translationOutputTokens = metrics.outputTokens,
            translationPrefillTokensPerSecond = metrics.prefillTokensPerSecond, translationDecodeTokensPerSecond = metrics.decodeTokensPerSecond))
    }

    internal fun resetWakeContext() = synchronized(lock) { wake = null }
    internal fun onScreenOff() = resetWakeContext()
    internal fun onScreenWake(screenOffDurationMs: Long?, idleConnectionsCleared: Int, nowElapsedMs: Long = SystemClock.elapsedRealtime()) {
        synchronized(lock) { wake = Wake(nowElapsedMs, screenOffDurationMs, idleConnectionsCleared.coerceAtLeast(0)) }
    }

    private fun wakeContext(now: Long): ScreenWakePerformanceContext? {
        val event = wake ?: return null
        val age = (now - event.at).coerceAtLeast(0)
        if (age > 60_000) {
            wake = null
            return null
        }
        return ScreenWakePerformanceContext(age, event.offMs, event.cleared)
    }

    internal fun currentWakeContext(nowElapsedMs: Long = SystemClock.elapsedRealtime()) = synchronized(lock) { wakeContext(nowElapsedMs) }
    internal fun claimFirstNetworkRequestAfterWake(nowElapsedMs: Long = SystemClock.elapsedRealtime()) = synchronized(lock) {
        val context = wakeContext(nowElapsedMs)
        val event = wake
        if (context == null || event == null || event.claimed) null else {
            event.claimed = true
            context
        }
    }

    internal fun observe(stage: RuntimePerformanceStage, operationKey: String, elapsedMs: Long,
                         nowElapsedMs: Long = SystemClock.elapsedRealtime()) {
        if (elapsedMs < 0) return
        val message = synchronized(lock) {
            if (enabled && stage != RuntimePerformanceStage.CAPTURE) {
                val previous = published.value
                val timed = if (stage == RuntimePerformanceStage.OCR) previous.copy(ocrElapsedMs = elapsedMs)
                    else previous.copy(translationElapsedMs = elapsedMs)
                published.value = sampled(timed)
            }
            val history = histories.getOrPut(stage to operationKey) { Workload() }
            if (histories.size > 256) {
                val oldest = histories.entries.iterator()
                oldest.next()
                oldest.remove()
            }
            val verdict = RuntimePerformanceAnomalyPolicy.evaluate(history.durations, elapsedMs, stage.minimumSlowdownMs)
            if (history.durations.size >= RuntimePerformanceAnomalyPolicy.MAX_BASELINE_SAMPLES) history.durations.removeFirst()
            history.durations.addLast(elapsedMs)
            if (!verdict.anomalous || history.lastWarning?.let { nowElapsedMs - it in 0L until 60_000L } == true) return@synchronized null
            history.lastWarning = nowElapsedMs
            buildString {
                append("性能异常 ${stage.displayName}本次 ${elapsedMs}ms，近期中位数 ${verdict.baselineMs}ms")
                verdict.ratio?.let { append(String.format(Locale.US, "（%.1f 倍）", it)) }
                append(" $operationKey")
                wakeContext(nowElapsedMs)?.let {
                    append(" 亮屏后 ${it.wakeAgeMs}ms")
                    it.screenOffDurationMs?.let { duration -> append("（熄屏 ${duration}ms）") }
                }
            }
        }
        if (message != null) logRepository.warn(stage.category, message, elapsedMs = elapsedMs)
    }
}
