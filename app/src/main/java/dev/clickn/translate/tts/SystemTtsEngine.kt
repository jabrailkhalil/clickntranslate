package dev.clickn.translate.tts

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.languageDisplayName
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

internal const val SYSTEM_TTS_MAX_START_ATTEMPTS = 2
internal enum class SystemTtsTerminalAction { RETRY, FINISH }
internal class SystemTtsLanguageUnavailableException(val languageTag: String, languageName: String = languageDisplayName(languageTag)) :
    IllegalStateException("System TTS language is not supported: $languageName")

internal fun systemTtsTerminalAction(utteranceStarted: Boolean, startAttempt: Int, maxStartAttempts: Int = SYSTEM_TTS_MAX_START_ATTEMPTS) =
    if (utteranceStarted || startAttempt >= maxStartAttempts) SystemTtsTerminalAction.FINISH else SystemTtsTerminalAction.RETRY

/** Accessed on Android's main looper, including callbacks originally delivered on binder threads. */
internal class NativeSpeechTurn(val token: Long, val text: String) {
    var configured = false
    var activeId: String? = null
        private set
    var hasStarted = false
    var attempts = 0
        private set
    private var cursor = 0
    private var submittedAt = 0
    private var serial = 0L

    fun nextId(): String? {
        if (!configured || activeId != null || cursor >= text.length) return null
        submittedAt = cursor
        attempts++
        hasStarted = false
        return "cnt-tts-$token-${++serial}".also { activeId = it }
    }

    fun remaining() = text.substring(submittedAt)
    fun position(relative: Int) {
        val absolute = (submittedAt.toLong() + relative).coerceIn(0, text.length.toLong()).toInt()
        cursor = systemTtsResumeOffset(text, absolute)
    }
    fun releaseUtterance() { activeId = null }

    fun restartAfterPause() {
        activeId = null
        attempts = 0
        hasStarted = false
    }
}

@Singleton
class SystemTtsEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val playbackCoordinator: TtsPlaybackCoordinator,
) {
    private val main = Handler(Looper.getMainLooper())
    private val initializing = Mutex()
    private var engine: TextToSpeech? = null
    private var turn: NativeSpeechTurn? = null

    private fun onMain(action: () -> Unit) {
        if (Looper.myLooper() == Looper.getMainLooper()) action() else main.post(action)
    }

    private fun current(id: String?): NativeSpeechTurn? =
        turn?.takeIf { id != null && it.activeId == id && playbackCoordinator.state.value.token == it.token }

    private val listener = object : UtteranceProgressListener() {
        override fun onStart(utteranceId: String?) = onMain {
            val s = current(utteranceId) ?: return@onMain
            if (playbackCoordinator.state.value.phase != TtsPlaybackPhase.PAUSED) {
                s.hasStarted = true
                main.removeCallbacksAndMessages(s)
                playbackCoordinator.transition(s.token, TtsPlaybackPhase.PLAYING)
            }
        }

        override fun onRangeStart(utteranceId: String?, start: Int, end: Int, frame: Int) =
            onMain { current(utteranceId)?.position(start) }

        override fun onDone(utteranceId: String?) = completed(utteranceId)
        @Deprecated("Android callback") override fun onError(utteranceId: String?) = completed(utteranceId)
        override fun onError(utteranceId: String?, errorCode: Int) = completed(utteranceId)
        override fun onStop(utteranceId: String?, interrupted: Boolean) = completed(utteranceId)
    }

    private fun completed(id: String?) = onMain {
        val s = current(id) ?: return@onMain
        if (playbackCoordinator.state.value.phase != TtsPlaybackPhase.PAUSED) endAttempt(s, timeout = false)
    }

    private suspend fun ready(): TextToSpeech = initializing.withLock {
        engine?.let { return@withLock it }
        val initialized = CompletableDeferred<Int>()
        val candidate = TextToSpeech(appContext) { initialized.complete(it) }
        try {
            check(withTimeoutOrNull(5000L) { initialized.await() } == TextToSpeech.SUCCESS) { "System speech initialization failed" }
            candidate.setOnUtteranceProgressListener(listener)
            engine = candidate
            candidate
        } finally {
            if (engine !== candidate) candidate.shutdown()
        }
    }

    suspend fun availableVoices(preferredLanguageTag: String): List<SystemTtsVoiceOption> = withContext(Dispatchers.Main.immediate) {
        orderedSystemTtsVoiceOptions(ready().voices.orEmpty().map { it.option() }, preferredLanguageTag)
    }

    private fun Voice.option() = SystemTtsVoiceOption(name, locale.toLanguageTag(), isNetworkConnectionRequired)

    private fun configure(tts: TextToSpeech, settings: Settings) {
        val tag = if (settings.targetLang == Languages.AUTO.code) Locale.getDefault().toLanguageTag() else settings.targetLang
        val language = tts.setLanguage(Locale.forLanguageTag(tag))
        if (language == TextToSpeech.LANG_MISSING_DATA || language == TextToSpeech.LANG_NOT_SUPPORTED) {
            throw SystemTtsLanguageUnavailableException(tag, Languages.nameOf(appContext, tag))
        }
        if (settings.ttsVoice.isNotBlank()) {
            val voices = tts.voices.orEmpty()
            val name = selectSystemTtsVoiceForLanguage(voices.map { it.option() }, settings.ttsVoice, tag)
            voices.firstOrNull { it.name == name }?.let { tts.voice = it }
        }
        tts.setSpeechRate(ttsSpeechRate(settings.ttsSpeed))
        tts.setPitch(ttsPitch(settings.ttsPitch))
    }

    suspend fun speak(text: String, settings: Settings, token: Long) {
        val value = normalizedTtsTextOrNull(text) ?: return
        try {
            withContext(Dispatchers.Main.immediate) {
                if (playbackCoordinator.state.value.token != token) return@withContext
                turn?.let { retire(it, stopEngine = true) }
                val s = NativeSpeechTurn(token, value)
                turn = s
                val tts = ready()
                if (turn !== s || playbackCoordinator.state.value.token != token) return@withContext
                configure(tts, settings)
                s.configured = true
                if (playbackCoordinator.state.value.phase != TtsPlaybackPhase.PAUSED) submit(s, tts, notifyCaller = true)
            }
        } catch (failure: Throwable) {
            withContext(NonCancellable + Dispatchers.Main.immediate) {
                turn?.takeIf { it.token == token }?.let { retire(it, stopEngine = true) }
            }
            throw failure
        }
    }

    private fun submit(s: NativeSpeechTurn, tts: TextToSpeech, notifyCaller: Boolean = false) {
        if (turn !== s || s.activeId != null || !s.configured || playbackCoordinator.state.value.token != s.token) return
        val id = s.nextId()
        if (id == null) { retire(s, stopEngine = false); return }
        val result = tts.speak(s.remaining(), TextToSpeech.QUEUE_FLUSH, null, id)
        if (result == TextToSpeech.ERROR) {
            retire(s, stopEngine = false)
            if (notifyCaller) error("System speech rejected the utterance")
        } else main.postAtTime({
            if (current(id) === s && !s.hasStarted && playbackCoordinator.state.value.phase == TtsPlaybackPhase.LOADING) {
                endAttempt(s, timeout = true)
            }
        }, s, SystemClock.uptimeMillis() + 1500L)
    }

    private fun endAttempt(s: NativeSpeechTurn, timeout: Boolean) {
        main.removeCallbacksAndMessages(s)
        s.releaseUtterance()
        if (timeout) engine?.stop()
        if (systemTtsTerminalAction(s.hasStarted, s.attempts) == SystemTtsTerminalAction.FINISH) {
            retire(s, stopEngine = false)
        } else main.postAtTime({
            val state = playbackCoordinator.state.value
            if (turn === s && state.token == s.token && state.phase == TtsPlaybackPhase.LOADING) {
                engine?.let { submit(s, it) }
            }
        }, s, SystemClock.uptimeMillis() + 180L)
    }

    fun pause() {
        val state = playbackCoordinator.state.value
        if (state.backend != TtsPlaybackBackend.SYSTEM || !playbackCoordinator.transition(state.token, TtsPlaybackPhase.PAUSED)) return
        onMain {
            val s = turn?.takeIf { it.token == state.token } ?: return@onMain
            if (playbackCoordinator.state.value.phase != TtsPlaybackPhase.PAUSED) return@onMain
            main.removeCallbacksAndMessages(s)
            s.restartAfterPause()
            engine?.stop()
        }
    }

    fun resume() {
        val state = playbackCoordinator.state.value
        if (state.backend != TtsPlaybackBackend.SYSTEM || state.phase != TtsPlaybackPhase.PAUSED) return
        if (!playbackCoordinator.transition(state.token, TtsPlaybackPhase.LOADING)) return
        onMain {
            val s = turn?.takeIf { it.token == state.token } ?: return@onMain
            if (s.activeId != null && s.hasStarted) {
                playbackCoordinator.transition(s.token, TtsPlaybackPhase.PLAYING)
            } else engine?.let { submit(s, it) }
        }
    }

    fun stop() {
        val active = playbackCoordinator.state.value
        if (active.backend != TtsPlaybackBackend.SYSTEM) return
        playbackCoordinator.finish(active.token)
        onMain { turn?.takeIf { it.token == active.token }?.let { retire(it, stopEngine = true) } }
    }

    private fun retire(s: NativeSpeechTurn, stopEngine: Boolean) {
        if (turn !== s) return
        turn = null
        main.removeCallbacksAndMessages(s)
        if (stopEngine) engine?.stop()
        playbackCoordinator.finish(s.token)
    }
}
