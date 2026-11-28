package dev.clickn.translate.tts

import android.net.Uri
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MiniMaxVoiceSampleInstrumentedTest {
    private fun wav(directory: File, seconds: Int): File {
        val file = File.createTempFile("voice-" + seconds, ".wav", directory)
        val size = seconds * 8000 * 2
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
            .put("RIFF".toByteArray()).putInt(36 + size).put("WAVEfmt ".toByteArray())
            .putInt(16).putShort(1).putShort(1).putInt(8000).putInt(16000).putShort(2).putShort(16)
            .put("data".toByteArray()).putInt(size).array()
        RandomAccessFile(file, "rw").use {
            it.write(header)
            it.setLength(44L + size)
        }
        return file
    }

    @Test
    fun validatesTheActualBytesAndBothDurationsBeforeCreatingAnyRemoteUpload() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val folder = File.createTempFile("test-minimax-samples-", ".tmp", context.cacheDir)
        check(folder.delete() && folder.mkdir())
        val routes = mutableListOf<String>()
        val http = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            routes += request.url.encodedPath
            requireNotNull(request.body).writeTo(Buffer())
            val body = if (request.url.encodedPath.endsWith("/upload")) """{"file":{"file_id":47}}""" else """{"demo_audio":"preview"}"""
            Response.Builder().protocol(Protocol.HTTP_1_1).message("ok").code(200).request(request).body(body.toResponseBody()).build()
        }.build()
        try {
            val manager = MiniMaxVoiceManager(context, http, Json)
            val valid = wav(folder, 10)
            val tooShort = wav(folder, 9)
            val prompt = wav(folder, 7)
            val tooLongPrompt = wav(folder, 8)
            val tooLarge = File(folder, "too-large.wav").apply { RandomAccessFile(this, "rw").use { it.setLength(MINIMAX_AUDIO_MAX_BYTES + 1) } }
            fun request(source: File, extra: File? = null) = MiniMaxVoiceCloneRequest(
                "https://fake.invalid", "local", Uri.fromFile(source), "LocalVoice25", extra?.let(Uri::fromFile),
                if (extra == null) "" else "Prompt.",
            )
            val failures = listOf(
                request(tooShort) to MiniMaxAudioValidationError.CLONE_TOO_SHORT,
                request(valid, tooLongPrompt) to MiniMaxAudioValidationError.PROMPT_TOO_LONG,
                request(tooLarge) to MiniMaxAudioValidationError.FILE_TOO_LARGE,
                request(valid, tooLarge) to MiniMaxAudioValidationError.FILE_TOO_LARGE,
            )
            for ((input, expected) in failures) {
                val error = runCatching { manager.cloneVoice(input) }.exceptionOrNull()
                assertEquals(expected, (error as? MiniMaxAudioValidationException)?.reason)
                assertTrue(routes.isEmpty())
            }
            assertEquals("preview", manager.cloneVoice(request(valid, prompt)).previewAudio)
            assertEquals(listOf("/v1/files/upload", "/v1/files/upload", "/v1/voice_clone"), routes)
        } finally {
            folder.listFiles()?.forEach(File::delete)
            folder.delete()
            http.connectionPool.evictAll()
            http.dispatcher.executorService.shutdownNow()
        }
    }
}
