package dev.clickn.translate.tts

import android.content.ContextWrapper
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TtsPlaybackDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()

    private fun silentWav(seconds: Int): TtsAudioPayload {
        val samples = seconds * 8000 * 2
        val buffer = ByteBuffer.allocate(44 + samples).order(ByteOrder.LITTLE_ENDIAN)
        buffer.put("RIFF".toByteArray()).putInt(samples + 36)
        buffer.put("WAVEfmt ".toByteArray()).putInt(16)
        buffer.putShort(1).putShort(1).putInt(8000).putInt(16000).putShort(2).putShort(16)
        buffer.put("data".toByteArray()).putInt(samples)
        return TtsAudioPayload(buffer.array(), "audio/wav")
    }

    private fun withEngine(block: suspend (HttpTtsEngine, TtsPlaybackCoordinator, File) -> Unit) = runBlocking {
        val dir = kotlin.io.path.createTempDirectory(instrumentation.targetContext.cacheDir.toPath(), "voice-test").toFile()
        val context = object : ContextWrapper(instrumentation.targetContext) {
            override fun getCacheDir(): File = dir
        }
        val coordinator = TtsPlaybackCoordinator()
        val client = OkHttpClient()
        val engine = HttpTtsEngine(context, client, Json, coordinator)
        try { withTimeout(25000L) { block(engine, coordinator, File(dir, "tts")) } }
        finally {
            engine.stop()
            instrumentation.waitForIdleSync()
            client.connectionPool.evictAll()
            client.dispatcher.executorService.shutdown()
            dir.deleteRecursively()
        }
    }

    @Test fun twoPreviewsCanPauseResumeAndReplaceEachOther() = withEngine { engine, state, dir ->
        val audio = silentWav(6)
        engine.playAudio(audio, "first", 0)
        assertEquals(TtsPlaybackPhase.PLAYING, state.state.value.phase)
        val first = state.state.value.token
        engine.pause()
        instrumentation.waitForIdleSync()
        assertEquals(TtsPlaybackPhase.PAUSED, state.state.value.phase)
        engine.resume()
        state.state.first { it.phase == TtsPlaybackPhase.PLAYING }
        engine.playAudio(audio, "second", 0)
        assertEquals("second", state.state.value.playbackId)
        assertNotEquals(first, state.state.value.token)
        assertFalse(state.finish(first))
        assertEquals(1, dir.listFiles()!!.size)
        engine.stop()
        instrumentation.waitForIdleSync()
        assertEquals(TtsPlaybackPhase.IDLE, state.state.value.phase)
        assertTrue(dir.listFiles()!!.isEmpty())
    }

    @Test fun failedDecoderReleasesItsClipAndTheNextPreviewCompletes() = withEngine { engine, state, dir ->
        val bad = TtsAudioPayload("invalid wave".encodeToByteArray(), "audio/wav")
        assertTrue(runCatching { engine.playAudio(bad, "invalid", 0) }.isFailure)
        assertEquals(TtsPlaybackPhase.IDLE, state.state.value.phase)
        assertTrue(dir.listFiles()!!.isEmpty())
        engine.playAudio(silentWav(1), "valid", 0)
        state.state.first { it.phase == TtsPlaybackPhase.IDLE }
        while (!dir.listFiles()!!.isEmpty()) delay(10)
    }

    @Test fun bundledDirectoryIsAvailableToTheAndroidClassLoader() {
        assertEquals(327, MINIMAX_SYSTEM_VOICES.size)
        assertEquals(327, MINIMAX_SYSTEM_VOICES.map { it.voiceId }.distinct().size)
        assertEquals(24, MINIMAX_SYSTEM_VOICES.map { it.language }.distinct().size)
        val voice = MINIMAX_SYSTEM_VOICES.first()
        assertTrue(voice in searchMiniMaxSystemVoices(voice.voiceId))
    }
}
