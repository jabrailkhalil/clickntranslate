package dev.clickn.translate.translate

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

internal enum class MlKitDownloadPhase { IDLE, DOWNLOADING, READY, FAILED, TIMED_OUT, CANCELLED }

internal data class MlKitModelDownloadState(
    val pair: Pair<String, String>? = null,
    val phase: MlKitDownloadPhase = MlKitDownloadPhase.IDLE,
    val missingLanguages: Set<String> = emptySet(),
    val error: String? = null,
    val requestId: Long = 0,
) {
    val browserUrl: String?
        get() = if (phase == MlKitDownloadPhase.TIMED_OUT && pair != null) {
            MlKitModelDownloadLinks.forPair(pair, missingLanguages)
        } else null
}

internal class MlKitModelDownloadSession(
    private val scope: CoroutineScope,
    private val download: suspend (Pair<String, String>) -> Unit,
) {
    private val updates = MutableStateFlow(MlKitModelDownloadState())
    val state: StateFlow<MlKitModelDownloadState> = updates.asStateFlow()
    private var generation = 0L
    private var active: Job? = null

    @Synchronized
    fun start(pair: Pair<String, String>, missingLanguages: Set<String>) {
        val previous = updates.value
        if (previous.phase == MlKitDownloadPhase.DOWNLOADING && previous.pair == pair) return

        val pending = MlKitModelDownloadState(
            pair, MlKitDownloadPhase.DOWNLOADING, missingLanguages.toSet(), requestId = ++generation,
        )
        val oldJob = active
        val next = scope.launch(start = CoroutineStart.LAZY) {
            val result = try {
                download(pair)
                pending.copy(phase = MlKitDownloadPhase.READY)
            } catch (error: TimeoutCancellationException) {
                pending.copy(phase = MlKitDownloadPhase.TIMED_OUT)
            } catch (error: CancellationException) {
                pending.copy(phase = MlKitDownloadPhase.CANCELLED)
            } catch (error: Exception) {
                pending.copy(phase = MlKitDownloadPhase.FAILED, error = error.message ?: error.javaClass.simpleName)
            }
            finish(pending, result)
        }
        active = next
        updates.value = pending
        // A cancelled parent may prevent even the first instruction of the download from running.
        next.invokeOnCompletion { cause ->
            if (cause is CancellationException) finish(pending, pending.copy(phase = MlKitDownloadPhase.CANCELLED))
        }
        oldJob?.cancel()
        next.start()
    }

    @Synchronized
    private fun finish(pending: MlKitModelDownloadState, result: MlKitModelDownloadState) {
        if (updates.value !== pending) return
        active = null
        updates.value = result
    }

    @Synchronized
    fun cancel(expectedRequestId: Long = state.value.requestId) {
        val current = updates.value
        if (current.requestId != expectedRequestId || current.phase != MlKitDownloadPhase.DOWNLOADING) return
        ++generation
        val oldJob = active
        active = null
        updates.value = current.copy(phase = MlKitDownloadPhase.CANCELLED)
        oldJob?.cancel()
    }

    @Synchronized
    fun reset() {
        ++generation
        val oldJob = active
        active = null
        updates.value = MlKitModelDownloadState()
        oldJob?.cancel()
    }
}

internal object MlKitModelDownloadLinks {
    private const val DIRECTORY = "https://redirector.gvt1.com/edgedl/translate/offline/v5/high/r29/"

    fun forPair(pair: Pair<String, String>, missingLanguages: Set<String>): String? {
        fun supported(tag: String) = runCatching { MlKitLanguagePolicy.resolveTarget(tag) }.getOrNull()
        val source = supported(pair.first) ?: return null
        val target = supported(pair.second) ?: return null
        val missing = missingLanguages.mapNotNull(::supported).toSet()
        if (source == target) return null
        val required = MlKitLanguagePolicy.requiredDownloadLanguages(source, target)
        val language = required.firstOrNull { it in missing } ?: return null
        val fileLanguage = if (language == "he") "iw" else language
        return DIRECTORY + listOf("en", fileLanguage).sorted().joinToString("_") + ".zip"
    }
}
