package dev.clickn.translate.llm

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

internal object LlamaMultiSequence {
    const val MAX_SEQUENCE_COUNT = 8
    const val TOKEN_LIMIT_SENTINEL = "<|clicktranslate_token_limit|>"
    const val LINE_LIMIT_SENTINEL = "<|clicktranslate_line_limit|>"

    data class Metrics(
        val initMs: Double,
        val prefillMs: Double,
        val decodeMs: Double,
        val totalMs: Double,
        val inputTokens: Int,
        val outputTokens: Int,
    )

    data class Result(val outputs: List<String>, val metrics: Metrics?)

    // The native metrics accessor describes the most recent generation of the shared engine.
    private val generation = Mutex()

    suspend fun generate(prompts: List<String>, predictLength: Int): List<String>? {
        currentCoroutineContext().ensureActive()
        if (prompts.size !in 1..MAX_SEQUENCE_COUNT || predictLength <= 0) return null
        return generate(prompts, List(prompts.size) { predictLength })
    }

    suspend fun generate(
        prompts: List<String>,
        predictLengths: List<Int>,
        maxOutputLines: List<Int> = List(prompts.size) { 0 },
        markLimitAsInvalid: Boolean = false,
    ): List<String>? = generateWithMetrics(prompts, predictLengths, maxOutputLines, markLimitAsInvalid)?.outputs

    suspend fun generateWithMetrics(
        prompts: List<String>,
        predictLengths: List<Int>,
        maxOutputLines: List<Int> = List(prompts.size) { 0 },
        markLimitAsInvalid: Boolean = false,
    ): Result? {
        currentCoroutineContext().ensureActive()
        if (prompts.size !in 1..MAX_SEQUENCE_COUNT ||
            prompts.size != predictLengths.size || prompts.size != maxOutputLines.size
        ) return null
        val text = prompts.toTypedArray()
        val tokens = predictLengths.toIntArray()
        val lines = maxOutputLines.toIntArray()
        if (text.any(String::isBlank) || tokens.any { it <= 0 } || lines.any { it < 0 }) return null

        return withContext(Dispatchers.Default) {
            generation.withLock {
                val raw = generateNative(text, tokens, lines, markLimitAsInvalid)
                ensureActive()
                val outputs = checkedOutputs(raw, text.size) ?: return@withLock null
                val metrics = try {
                    parseNativeMetrics(lastMetricsNative())
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (_: UnsatisfiedLinkError) {
                    // An older native library may support generation without the metrics extension.
                    null
                } catch (_: Exception) {
                    null
                }
                ensureActive()
                Result(outputs, metrics)
            }
        }
    }

    internal fun checkedOutputs(values: Array<String?>?, count: Int): List<String>? {
        if (values == null || values.size != count) return null
        return values.map { it ?: return null }
    }

    internal fun parseNativeMetrics(values: DoubleArray?): Metrics? {
        if (values == null || values.size != 6 || values.any { !it.isFinite() || it < 0.0 }) return null
        val input = values[4].toInt()
        val output = values[5].toInt()
        if (input.toDouble() != values[4] || output.toDouble() != values[5]) return null
        return Metrics(values[0], values[1], values[2], values[3], input, output)
    }

    private external fun generateNative(
        prompts: Array<String>,
        predictLengths: IntArray,
        maxOutputLines: IntArray,
        markLimitAsInvalid: Boolean,
    ): Array<String?>?

    private external fun lastMetricsNative(): DoubleArray?
}
