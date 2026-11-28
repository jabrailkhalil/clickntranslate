package dev.clickn.translate.tts

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.audiofx.LoudnessEnhancer
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.MimoTtsModel
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TtsHttpResponseMode
import dev.clickn.translate.data.TtsProvider
import dev.clickn.translate.data.withApiTimeout
import java.io.File
import java.io.IOException
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.Json
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okhttp3.ResponseBody
import okio.BufferedSink
import okio.buffer
import okio.source
import timber.log.Timber

private const val AUDIO_LIMIT = 20L * 1024 * 1024
private const val JSON_LIMIT = 48L * 1024 * 1024
private const val SAMPLE_LIMIT = (MIMO_VOICE_SAMPLE_MAX_BASE64_BYTES / 4) * 3

internal enum class SpeechWireFormat { AUDIO, GENERIC, VOLCENGINE, MINIMAX, MIMO }

internal class SpeechHttpRequest(private val url: String, private val body: String, val format: SpeechWireFormat,
                                 private val key: String = "", private val headers: Map<String, String> = emptyMap()) {
    fun request(): Request {
        val bytes = body.encodeToByteArray()
        val payload = object : RequestBody() {
            override fun contentType() = "application/json; charset=utf-8".toMediaType()
            override fun contentLength() = bytes.size.toLong()
            override fun isOneShot() = true
            override fun writeTo(sink: BufferedSink) { sink.write(bytes) }
        }
        return Request.Builder().url(url).post(payload).apply {
            header("Accept", if (format == SpeechWireFormat.AUDIO) "audio/*" else "application/json")
            if (key.isNotBlank()) header("Authorization", "Bearer " + key.trim())
            headers.forEach { (name, value) -> header(name, value) }
        }.build()
    }
}

private fun ResponseBody.boundedAudioBytes(limit: Long): ByteArray {
    if (contentLength() > limit || source().request(limit + 1)) throw IOException("Speech response exceeds its size limit")
    return source().readByteArray()
}

internal suspend fun Call.awaitSpeechAudio(format: SpeechWireFormat, json: Json): TtsAudioPayload =
    suspendCancellableCoroutine { awaiting ->
        awaiting.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) { awaiting.resumeWith(Result.failure(e)) }
            override fun onResponse(call: Call, response: Response) {
                val result = runCatching {
                    response.use {
                        if (!it.isSuccessful) throw IOException("Speech HTTP " + it.code + ": " + it.peekBody(1024).string().take(200))
                        val body = it.body ?: throw IOException("Empty speech response")
                        val decoded = if (format == SpeechWireFormat.AUDIO) {
                            val type = it.header("Content-Type")
                            require(isSupportedBinaryTtsContentType(type)) { "Unexpected speech content type: $type" }
                            TtsAudioPayload(body.boundedAudioBytes(AUDIO_LIMIT), type)
                        } else {
                            val data = body.boundedAudioBytes(JSON_LIMIT).decodeToString()
                            when (format) {
                                SpeechWireFormat.GENERIC -> decodeTtsJsonAudioPayload(data, json)
                                SpeechWireFormat.VOLCENGINE -> decodeVolcengineTtsPayload(data, json)
                                SpeechWireFormat.MINIMAX -> decodeMiniMaxTtsPayload(data, json)
                                SpeechWireFormat.MIMO -> decodeMimoTtsPayload(data, json)
                                SpeechWireFormat.AUDIO -> error("Unexpected binary decoder")
                            }
                        }
                        require(decoded.bytes.isNotEmpty() && decoded.bytes.size <= AUDIO_LIMIT) { "Invalid speech audio length" }
                        decoded
                    }
                }
                awaiting.resumeWith(result)
            }
        })
    }

@Singleton
class HttpTtsEngine @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
    private val playbackCoordinator: TtsPlaybackCoordinator,
) {
    private val handler = Handler(Looper.getMainLooper())
    private val lock = Any()
    private var sequence = 0L
    private var owner = 0L
    private var network: Call? = null
    // A clip is created, configured, played and released on Android's main looper.
    private class Clip(val token: Long, val file: File, val player: MediaPlayer) {
        val prepared = CompletableDeferred<Boolean>()
        var enhancer: LoudnessEnhancer? = null
    }
    private var clip: Clip? = null

    private fun onMain(action: () -> Unit) {
        if (Looper.myLooper() == Looper.getMainLooper()) action() else handler.post(action)
    }
    private fun owns(generation: Long, token: Long) = synchronized(lock) {
        owner == token && sequence == generation && playbackCoordinator.state.value.token == token
    }

    private fun reserve(token: Long): Long? = synchronized(lock) {
        if (playbackCoordinator.state.value.token != token) return@synchronized null
        network?.cancel()
        network = null
        owner = token
        ++sequence
    }

    suspend fun speak(text: String, settings: Settings, token: Long) {
        val normalized = normalizedTtsTextOrNull(text) ?: return
        val generation = reserve(token) ?: return
        try {
            val spec = withContext(Dispatchers.IO) { prepareRequest(normalized, settings) }
            val call = client.withApiTimeout(settings.apiTimeoutSeconds).newCall(spec.request())
            synchronized(lock) {
                if (!owns(generation, token)) return
                network = call
            }
            val payload = try { call.awaitSpeechAudio(spec.format, json) }
                finally { synchronized(lock) { if (network === call) network = null } }
            if (owns(generation, token)) play(payload, generation, token, settings.ttsGainDb)
        } catch (e: CancellationException) {
            abandon(token, generation)
            throw e
        } catch (failure: Throwable) {
            if (abandon(token, generation)) throw failure
        }
    }

    private fun prepareRequest(text: String, s: Settings): SpeechHttpRequest {
        return when (s.ttsProvider) {
            TtsProvider.SYSTEM -> error("Android speech does not use HTTP")
            TtsProvider.GENERIC_HTTP -> {
                val format = if (s.ttsHttpResponseMode == TtsHttpResponseMode.JSON_BASE64) SpeechWireFormat.GENERIC else SpeechWireFormat.AUDIO
                SpeechHttpRequest(requireNotNull(ttsEndpointUrlOrNull(s.ttsHttpBaseUrl)) { "Speech HTTP URL is required" },
                    buildTtsHttpPayload(text, s), format, s.ttsHttpBearerToken)
            }
            TtsProvider.VOLCENGINE -> SpeechHttpRequest(
                requireNotNull(volcengineTtsEndpointUrlOrNull(s.ttsVolcengineBaseUrl)) { "Invalid Volcengine service address" },
                buildVolcengineTtsPayload(text, s), SpeechWireFormat.VOLCENGINE, headers = volcengineTtsHeaders(
                    s.ttsVolcengineApiKey, s.ttsVolcengineResource, UUID.randomUUID().toString()))
            TtsProvider.MINIMAX -> SpeechHttpRequest(
                requireNotNull(miniMaxTtsEndpointUrlOrNull(s.ttsMiniMaxBaseUrl)) { "Invalid MiniMax service address" },
                buildMiniMaxTtsPayload(text, s), SpeechWireFormat.MINIMAX, s.ttsMiniMaxApiKey.trim().ifEmpty { error("MiniMax API key is required") })
            TtsProvider.MIMO -> {
                val key = s.ttsMimoApiKey.trim().ifEmpty { error("MiMo API key is required") }
                val endpoint = requireNotNull(mimoTtsEndpointUrlOrNull(s.ttsMimoBaseUrl)) { "Invalid MiMo service address" }
                val reference = if (s.ttsMimoModel == MimoTtsModel.VOICE_CLONE) readSample(s.ttsMimoVoiceSampleUri) else null
                SpeechHttpRequest(endpoint, buildMimoTtsPayload(text, s, reference), SpeechWireFormat.MIMO, key)
            }
        }
    }

    private fun readSample(path: String): String {
        val name = path.trim().ifEmpty { MIMO_BUILTIN_VOICE_REFERENCE_1 }
        val rawId = when (name) {
            MIMO_BUILTIN_VOICE_REFERENCE_1 -> R.raw.mimo_voice_reference_1
            MIMO_BUILTIN_VOICE_REFERENCE_2 -> R.raw.mimo_voice_reference_2
            else -> 0
        }
        val type: String
        val stream = if (rawId != 0) {
            type = "audio/wav"
            appContext.resources.openRawResource(rawId)
        } else {
            val resolver = appContext.contentResolver
            val uri = Uri.parse(name)
            val display = runCatching {
                resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
            }.getOrNull() ?: uri.lastPathSegment
            type = requireNotNull(mimoVoiceSampleMimeType(resolver.getType(uri), display)) { "Select a WAV or MP3 voice sample" }
            requireNotNull(resolver.openInputStream(uri)) { "Cannot open voice sample" }
        }
        val bytes = stream.source().buffer().use {
            require(!it.request(SAMPLE_LIMIT.toLong() + 1)) { "MiMo voice sample exceeds the 10 MB base64 limit" }
            it.readByteArray()
        }
        return mimoVoiceSampleDataUrl(bytes, type)
    }

    internal suspend fun playAudio(payload: TtsAudioPayload, playbackId: String, gainDb: Int) {
        require(payload.bytes.isNotEmpty() && payload.bytes.size <= AUDIO_LIMIT) { "Invalid preview audio size" }
        val token = playbackCoordinator.begin(playbackId, TtsPlaybackBackend.HTTP)
        val generation = reserve(token) ?: return
        try { play(payload, generation, token, gainDb) }
        catch (failure: Throwable) { abandon(token, generation); throw failure }
    }

    private suspend fun play(payload: TtsAudioPayload, generation: Long, token: Long, gainDb: Int) {
        var pending: File? = null
        try {
            withContext(Dispatchers.IO) {
                if (!owns(generation, token)) return@withContext
                val dir = File(appContext.cacheDir, "tts")
                check(dir.isDirectory || dir.mkdirs() || dir.isDirectory)
                val file = File.createTempFile("tts-", "." + ttsAudioExtension(payload.mimeType), dir)
                pending = file
                file.writeBytes(payload.bytes)
            }
            val file = pending ?: return
            withContext(Dispatchers.Main.immediate) {
                if (!owns(generation, token)) return@withContext
                clip?.let(::dispose)
                val session = Clip(token, file, MediaPlayer())
                clip = session
                pending = null
                try {
                    val p = session.player
                    p.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                    p.setDataSource(file.path)
                    p.setOnPreparedListener { session.prepared.complete(true) }
                    p.setOnCompletionListener { dispose(session) }
                    p.setOnErrorListener { _, what, extra ->
                        session.prepared.completeExceptionally(IOException("Audio decoder error ($what, $extra)"))
                        dispose(session)
                        true
                    }
                    p.prepareAsync()
                    if (!withTimeout(20000L) { session.prepared.await() } || !owns(generation, token) || clip !== session) {
                        dispose(session)
                        return@withContext
                    }
                    val gain = normalizedTtsPlaybackGainDb(gainDb)
                    if (gain != 0) {
                        try {
                            session.enhancer = LoudnessEnhancer(p.audioSessionId)
                            session.enhancer?.setTargetGain(ttsPlaybackGainMillibels(gain))
                            session.enhancer?.enabled = true
                        } catch (unavailable: RuntimeException) {
                            runCatching { session.enhancer?.release() }
                            session.enhancer = null
                            Timber.d(unavailable, "Playback gain is unavailable for this audio session")
                        }
                    }
                    if (playbackCoordinator.state.value.phase != TtsPlaybackPhase.PAUSED) {
                        p.start()
                        playbackCoordinator.transition(token, TtsPlaybackPhase.PLAYING)
                    }
                } catch (failure: Throwable) {
                    dispose(session)
                    throw failure
                }
            }
        } finally { pending?.delete() }
    }

    private fun dispose(s: Clip) {
        if (clip !== s) return
        clip = null
        s.prepared.complete(false)
        s.player.setOnPreparedListener(null)
        s.player.setOnCompletionListener(null)
        s.player.setOnErrorListener(null)
        runCatching { s.enhancer?.release() }
        s.player.release()
        s.file.delete()
        playbackCoordinator.finish(s.token)
    }

    private fun abandon(token: Long, generation: Long): Boolean {
        synchronized(lock) {
            if (token != owner || generation != sequence) return false
            sequence++
            owner = 0L
            network?.cancel()
            network = null
        }
        playbackCoordinator.finish(token)
        onMain { clip?.takeIf { it.token == token }?.let(::dispose) }
        return true
    }

    fun pause() {
        val active = playbackCoordinator.state.value
        if (active.backend != TtsPlaybackBackend.HTTP || !playbackCoordinator.transition(active.token, TtsPlaybackPhase.PAUSED)) return
        onMain {
            val s = clip?.takeIf { it.token == active.token && it.prepared.isCompleted } ?: return@onMain
            if (playbackCoordinator.state.value.phase == TtsPlaybackPhase.PAUSED && s.player.isPlaying) s.player.pause()
        }
    }

    fun resume() {
        val active = playbackCoordinator.state.value
        if (active.backend != TtsPlaybackBackend.HTTP || active.phase != TtsPlaybackPhase.PAUSED) return
        playbackCoordinator.transition(active.token, TtsPlaybackPhase.LOADING)
        onMain {
            val s = clip?.takeIf { it.token == active.token && it.prepared.isCompleted } ?: return@onMain
            if (playbackCoordinator.state.value.token != active.token || playbackCoordinator.state.value.phase != TtsPlaybackPhase.LOADING) return@onMain
            try {
                s.player.start()
                playbackCoordinator.transition(active.token, TtsPlaybackPhase.PLAYING)
            } catch (failed: IllegalStateException) { dispose(s) }
        }
    }

    fun stop() {
        val reservation = synchronized(lock) { owner to sequence }
        if (reservation.first != 0L) abandon(reservation.first, reservation.second)
    }
}
