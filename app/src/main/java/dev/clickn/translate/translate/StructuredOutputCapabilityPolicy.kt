package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch

internal class StructuredOutputCapabilityTracker(
    private val failureThreshold: Int = 2,
    private val cooldownMs: Long = 5 * 60_000L,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private data class Failures(val count: Int, val lastFailureMs: Long)
    private val failures = HashMap<String, Failures>()

    @Synchronized
    fun shouldAttemptStructured(key: String): Boolean {
        val failure = failures[key] ?: return true
        return failure.count < failureThreshold || nowMs() - failure.lastFailureMs >= cooldownMs
    }

    @Synchronized
    fun record(key: String, completeStructuredBatchObserved: Boolean) {
        if (completeStructuredBatchObserved) {
            failures.remove(key)
        } else {
            val previous = failures[key]?.count ?: 0
            val count = if (previous < failureThreshold) previous + 1 else previous
            failures[key] = Failures(count, nowMs())
        }
    }
}

internal class JsonResponseFormatCapabilityTracker(
    private val cacheTtlMs: Long = 10 * 60_000L,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private val rejectedAt = HashMap<String, Long>()

    @Synchronized
    fun shouldSend(key: String): Boolean {
        val recorded = rejectedAt[key] ?: return true
        if (nowMs() - recorded < cacheTtlMs) return false
        rejectedAt.remove(key)
        return true
    }

    @Synchronized
    fun recordSupported(key: String) {
        rejectedAt.remove(key)
    }

    @Synchronized
    fun recordUnsupported(key: String) {
        rejectedAt[key] = nowMs()
    }
}

internal object JsonResponseFormatRejectionPolicy {
    private val fieldNames = listOf("response_format", "response format", "json_object")
    private val rejectionTerms = listOf("unsupported", "not supported", "does not support", "not allowed",
        "extra_forbidden", "unexpected", "unrecognized", "unknown", "invalid")

    fun isExplicitRejection(statusCode: Int, responseBody: String): Boolean {
        if (statusCode != 400 && statusCode != 422) return false
        val message = responseBody.lowercase()
        return fieldNames.any { it in message } && rejectionTerms.any { it in message }
    }
}

internal suspend fun translateStructuredFallbackIndividually(
    sources: List<String>,
    settings: Settings,
    onUpdate: (BatchTranslationUpdate) -> Unit,
    maxConcurrency: Int = 4,
    translateOne: suspend (String, Settings) -> String?,
): List<String?> {
    val results = arrayOfNulls<String>(sources.size)
    val next = AtomicInteger()
    val startedAt = System.nanoTime()
    coroutineScope {
        repeat(minOf(sources.size, maxConcurrency.coerceAtLeast(1))) {
            launch {
                while (true) {
                    currentCoroutineContext().ensureActive()
                    val index = next.getAndIncrement()
                    if (index >= sources.size) break
                    val result = runCatching { translateOne(sources[index], settings) }.getOrNull()
                    currentCoroutineContext().ensureActive()
                    results[index] = result
                    onUpdate(BatchTranslationUpdate(index, result, elapsedMs = (System.nanoTime() - startedAt) / 1_000_000))
                }
            }
        }
    }
    return results.asList()
}

internal object RemoteStructuredOutputCapability {
    val tracker = StructuredOutputCapabilityTracker()

    fun openAiKey(settings: Settings): String = key("openai", settings.baseUrl, settings.model)
    fun anthropicKey(settings: Settings): String = key("anthropic", settings.anthropicBaseUrl, settings.anthropicModel)

    private fun key(provider: String, endpoint: String, model: String): String =
        listOf(provider, endpoint.trim().trimEnd('/'), model.trim()).joinToString("|")
}

internal object RemoteJsonResponseFormatCapability {
    val tracker = JsonResponseFormatCapabilityTracker()
    fun openAiKey(settings: Settings): String = RemoteStructuredOutputCapability.openAiKey(settings)
}
