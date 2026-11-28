package dev.clickn.translate.tts

import android.content.Context
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.translate.executeForTranslation
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.net.URLConnection
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.BufferedSink

@Singleton
class MiniMaxVoiceManager @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val client: OkHttpClient,
    private val json: Json,
) {
    internal suspend fun loadVoices(baseUrl: String, apiKey: String): List<MiniMaxManagedVoice> =
        withContext(Dispatchers.IO) {
            decodeMiniMaxManagedVoices(post(baseUrl, apiKey, "get_voice", buildMiniMaxGetVoicesPayload().asJson()), json)
        }

    internal suspend fun designVoice(request: MiniMaxVoiceDesignRequest): MiniMaxVoiceCreationResult =
        withContext(Dispatchers.IO) {
            require(request.prompt.isNotBlank()) { "MiniMax voice description is required" }
            require(request.previewText.isNotBlank()) { "MiniMax preview text is required" }
            require(request.previewText.trim().length <= 500) { "MiniMax preview text must not exceed 500 characters" }
            val response = post(request.baseUrl, request.apiKey, "voice_design", buildMiniMaxVoiceDesignPayload(request).asJson())
            decodeMiniMaxVoiceDesignResult(response, json, request.prompt)
        }

    internal suspend fun deleteVoice(baseUrl: String, apiKey: String, voice: MiniMaxManagedVoice) {
        withContext(Dispatchers.IO) {
            val response = post(baseUrl, apiKey, "delete_voice", buildMiniMaxDeleteVoicePayload(voice).asJson())
            requireMiniMaxDeleteSucceeded(response, json, voice.voiceId)
        }
    }

    internal suspend fun cloneVoice(request: MiniMaxVoiceCloneRequest): MiniMaxVoiceCreationResult =
        withContext(Dispatchers.IO) {
            val id = request.voiceId.trim()
            miniMaxVoiceIdValidationError(id)?.let { throw MiniMaxVoiceIdValidationException(it) }
            require((request.promptAudioUri != null) == request.promptText.isNotBlank()) {
                "MiniMax prompt audio and its transcript must be provided together"
            }
            require(isValidMiniMaxClonePromptText(request.promptText)) { "MiniMax prompt audio transcript must end with punctuation" }
            require(request.apiKey.isNotBlank()) { "MiniMax API Key is required" }
            val samples = mutableListOf<PreparedSample>()
            try {
                samples += prepareSample(request.sourceAudioUri, MiniMaxAudioPurpose.VOICE_CLONE)
                request.promptAudioUri?.let { samples += prepareSample(it, MiniMaxAudioPurpose.PROMPT_AUDIO) }
                val uploaded = samples.map { sample ->
                    val multipart = MultipartBody.Builder().setType(MultipartBody.FORM)
                        .addFormDataPart("purpose", sample.purpose.apiId)
                        .addFormDataPart("file", sample.name, sample.file.asRequestBody(sample.mime.toMediaTypeOrNull()))
                        .build()
                    val raw = post(request.baseUrl, request.apiKey, "files/upload", multipart)
                    decodeMiniMaxUploadedFileId(raw, json).also { fileId ->
                        check(fileId > 0) { "MiniMax upload response contains an invalid file_id" }
                    }
                }
                val payload = buildMiniMaxVoiceClonePayload(uploaded.first(), request, uploaded.getOrNull(1))
                val result = post(request.baseUrl, request.apiKey, "voice_clone", payload.asJson())
                decodeMiniMaxVoiceCloneResult(result, json, id)
            } finally {
                samples.forEach { it.file.delete() }
            }
        }

    private data class PreparedSample(val file: File, val name: String, val mime: String, val purpose: MiniMaxAudioPurpose)

    private suspend fun prepareSample(uri: Uri, purpose: MiniMaxAudioPurpose): PreparedSample {
        val resolver = appContext.contentResolver
        var name = uri.lastPathSegment
        var declaredSize: Long? = null
        val columns = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        try {
            resolver.query(uri, columns, null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val nameColumn = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    val sizeColumn = cursor.getColumnIndex(OpenableColumns.SIZE)
                    if (nameColumn >= 0 && !cursor.isNull(nameColumn)) name = cursor.getString(nameColumn)
                    if (sizeColumn >= 0 && !cursor.isNull(sizeColumn)) declaredSize = cursor.getLong(sizeColumn)
                }
            }
        } catch (_: RuntimeException) {
            // Providers may expose only a stream and MIME type.
        }
        val mime = resolver.getType(uri) ?: name?.let(URLConnection::guessContentTypeFromName)
        val metadata = MiniMaxAudioMetadata(name, mime, declaredSize, null)
        miniMaxAudioValidationError(metadata, purpose)?.let { throw MiniMaxAudioValidationException(it) }
        val copy = File.createTempFile("minimax-sample-", ".tmp", appContext.cacheDir)
        try {
            val owner = currentCoroutineContext()
            val stream = resolver.openInputStream(uri) ?: throw FileNotFoundException("MiniMax audio could not be opened")
            stream.use { input ->
                copy.outputStream().use { output ->
                    val buffer = ByteArray(16 * 1024)
                    var size = 0L
                    while (true) {
                        owner.ensureActive()
                        val read = input.read(buffer)
                        if (read < 0) break
                        size += read
                        if (size > MINIMAX_AUDIO_MAX_BYTES) throw MiniMaxAudioValidationException(MiniMaxAudioValidationError.FILE_TOO_LARGE)
                        output.write(buffer, 0, read)
                    }
                }
            }
            val retriever = MediaMetadataRetriever()
            val duration = try {
                retriever.setDataSource(copy.absolutePath)
                retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull()
            } catch (_: RuntimeException) {
                null
            } finally {
                retriever.release()
            }
            miniMaxAudioValidationError(metadata.copy(sizeBytes = copy.length(), durationMs = duration), purpose)?.let {
                throw MiniMaxAudioValidationException(it)
            }
            return PreparedSample(copy, name ?: "audio", mime ?: "application/octet-stream", purpose)
        } catch (failure: Throwable) {
            copy.delete()
            throw failure
        }
    }

    private fun String.asJson(): RequestBody = toRequestBody("application/json; charset=utf-8".toMediaType())

    private suspend fun post(baseUrl: String, apiKey: String, operation: String, payload: RequestBody): String {
        val endpoint = requireNotNull(miniMaxVoiceManagementEndpointOrNull(baseUrl, operation)) { "MiniMax Base URL is invalid" }
        val key = apiKey.trim()
        require(key.isNotEmpty()) { "MiniMax API Key is required" }
        // Do not replay a paid creation when the service returns 503 with Retry-After: 0.
        val body = if (operation == "get_voice") payload else object : RequestBody() {
            override fun contentType() = payload.contentType()
            override fun contentLength() = payload.contentLength()
            override fun isOneShot() = true
            override fun writeTo(sink: BufferedSink) = payload.writeTo(sink)
        }
        val request = Request.Builder().url(endpoint).header("Authorization", "Bearer $key").post(body).build()
        return client.newCall(request).executeForTranslation().use { response ->
            if (!response.isSuccessful) {
                val detail = response.peekBody(1024).string().take(300)
                throw IOException("MiniMax HTTP " + response.code + ": " + detail)
            }
            response.body?.string().orEmpty()
        }
    }
}
