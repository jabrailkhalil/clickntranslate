package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.serialization.json.Json
import timber.log.Timber

/** One structured page request can finish some groups before a later group loses the connection. */
internal suspend fun translateRemotePage(
    sources: List<String>,
    settings: Settings,
    json: Json,
    provider: String,
    capabilityKey: String,
    onUpdate: (BatchTranslationUpdate) -> Unit,
    translateOne: suspend (String, Settings) -> String?,
    send: suspend (StructuredBatchAttempt) -> String,
): List<String?> {
    val tracker = RemoteStructuredOutputCapability.tracker
    val published = arrayOfNulls<String>(sources.size)
    suspend fun fallback(): List<String?> {
        val missing = sources.indices.filter { published[it] == null }
        if (missing.isEmpty()) return published.asList()
        val res = translateStructuredFallbackIndividually(
            missing.map(sources::get), settings.copy(runtimeTranslationVisualContext = null),
            { update -> onUpdate(update.copy(index = missing[update.index])) }, translateOne = translateOne,
        )
        for (i in missing.indices) published[missing[i]] = res[i]
        return published.asList()
    }

    if (settings.runtimeTranslationVisualContext == null && !tracker.shouldAttemptStructured(capabilityKey)) return fallback()
    var interpreted = false
    var deliveryFailure: Throwable? = null
    val rows = try {
        StructuredBatchTranslationRunner.translate(sources, json, { update ->
            try {
                onUpdate(update)
            } catch (error: Exception) {
                deliveryFailure = error
                throw error
            }
            published[update.index] = update.text
        }, retryEnabled = settings.retryFailedTranslation, shouldRetryTransportFailure = StructuredBatchTransportRetryPolicy::shouldRetry,
            onParsed = { attempt, parsed ->
                interpreted = interpreted || parsed.batchComplete
                Timber.i("%s parsed structured page, ids=%s accepted=%d complete=%s", provider,
                    attempt.activeIds, parsed.translationsByIndex.size, parsed.batchComplete)
            }, send = send)
    } catch (stopped: CancellationException) {
        throw stopped
    } catch (error: Exception) {
        currentCoroutineContext().ensureActive()
        if (!settings.retryFailedTranslation || deliveryFailure === error) throw error
        Timber.w(error, "%s page fallback, missing=%d", provider, published.count { it == null })
        return fallback()
    }
    tracker.record(capabilityKey, interpreted)
    return if (settings.retryFailedTranslation && rows.none { !it.isNullOrBlank() }) fallback() else rows
}
