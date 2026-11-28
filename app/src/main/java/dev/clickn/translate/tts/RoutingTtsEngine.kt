package dev.clickn.translate.tts

import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TtsProvider
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.StateFlow

@Singleton
class RoutingTtsEngine @Inject constructor(
    private val systemTtsEngine: SystemTtsEngine,
    private val httpTtsEngine: HttpTtsEngine,
    private val playbackCoordinator: TtsPlaybackCoordinator,
    private val sourceLanguageResolver: SourceTtsLanguageResolver,
) : TtsEngine {
    override val playbackState: StateFlow<TtsPlaybackState> get() = playbackCoordinator.state
    private val preparation = TtsPreparationGate(playbackCoordinator)

    override suspend fun speak(text: String, settings: Settings, playbackId: String) =
        speakWithLanguage(text, settings, playbackId, sourceEvidence = null)

    override suspend fun speakSource(text: String, settings: Settings, playbackId: String, evidence: List<TtsLanguageEvidence>) =
        speakWithLanguage(text, settings, playbackId, evidence)

    private suspend fun speakWithLanguage(text: String, settings: Settings, playbackId: String, sourceEvidence: List<TtsLanguageEvidence>?) {
        if (!settings.ttsEnabled) return
        val normalized = normalizedTtsTextOrNull(text) ?: return
        val system = settings.ttsProvider == TtsProvider.SYSTEM
        val token = synchronized(this) {
            stop()
            playbackCoordinator.begin(playbackId, if (system) TtsPlaybackBackend.SYSTEM else TtsPlaybackBackend.HTTP)
                .also(preparation::begin)
        }
        try {
            val language = if (sourceEvidence == null) resolvedSpokenTtsLanguageTag(normalized, settings.targetLang)
                else sourceLanguageResolver.resolve(normalized, sourceEvidence, settings.sourceLang)
            val routedSettings = if (settings.targetLang == language) settings else settings.copy(targetLang = language)
            while (true) {
                if (!preparation.awaitReady(token)) return
                if (synchronized(this) {
                    if (playbackState.value.token != token) return
                    val ready = playbackState.value.phase != TtsPlaybackPhase.PAUSED
                    if (ready) preparation.finish(token)
                    ready
                }) break
            }
            if (system) systemTtsEngine.speak(normalized, routedSettings, token)
            else httpTtsEngine.speak(normalized, routedSettings, token)
        } catch (failure: Throwable) {
            playbackCoordinator.finish(token)
            throw failure
        } finally {
            preparation.finish(token)
        }
    }

    @Synchronized override fun pause() {
        if (preparation.pause()) return
        val active = playbackState.value
        if (active.phase == TtsPlaybackPhase.IDLE || active.phase == TtsPlaybackPhase.PAUSED) return
        when (active.backend) {
            TtsPlaybackBackend.HTTP -> httpTtsEngine.pause()
            TtsPlaybackBackend.SYSTEM -> systemTtsEngine.pause()
            null -> return
        }
        if (playbackState.value == active) playbackCoordinator.transition(active.token, TtsPlaybackPhase.PAUSED)
    }

    @Synchronized override fun resume() {
        if (preparation.resume()) return
        val active = playbackState.value
        if (active.phase != TtsPlaybackPhase.PAUSED) return
        when (active.backend) {
            TtsPlaybackBackend.HTTP -> httpTtsEngine.resume()
            TtsPlaybackBackend.SYSTEM -> systemTtsEngine.resume()
            null -> Unit
        }
    }

    @Synchronized override fun stop() {
        preparation.clear()
        when (playbackState.value.backend) {
            TtsPlaybackBackend.HTTP -> httpTtsEngine.stop()
            TtsPlaybackBackend.SYSTEM -> systemTtsEngine.stop()
            null -> Unit
        }
        playbackCoordinator.clear()
    }
}
