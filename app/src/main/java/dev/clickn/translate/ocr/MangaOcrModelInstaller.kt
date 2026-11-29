package dev.clickn.translate.ocr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.download.ModelDownloadWorkPolicy
import dev.clickn.translate.download.ModelFileDownloader
import java.io.File
import java.io.IOException
import java.io.InterruptedIOException
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext
import timber.log.Timber

@Singleton
class MangaOcrModelInstaller @Inject constructor(
    @ApplicationContext private val context: Context,
    private val downloader: ModelFileDownloader,
    private val settingsRepository: SettingsRepository,
) {
    data class InstalledFiles(
        val encoder: File, val decoder: File, val vocab: File, val config: File,
        val generationConfig: File, val preprocessorConfig: File, val specialTokensMap: File,
    )

    data class Progress(
        val file: String, val mirror: String, val downloaded: Long, val total: Long,
        val done: Boolean, val error: String? = null,
    )

    val modelsDir: File by lazy { context.filesDir.resolve("models/manga_ocr").also { it.mkdirs() } }

    fun checkInstalled(): InstalledFiles? {
        val directory = modelsDir
        for (name in REQUIRED_FILES) {
            val candidate = directory.resolve(name)
            val error = validateModelFile(name, candidate)
            if (error != null) {
                if (candidate.exists()) Timber.w("Manga OCR: %s (%s)", name, error)
                return null
            }
        }
        return InstalledFiles(
            directory.resolve(FILE_ENCODER), directory.resolve(FILE_DECODER), directory.resolve(FILE_VOCAB),
            directory.resolve(FILE_CONFIG), directory.resolve(FILE_GEN_CONFIG), directory.resolve(FILE_PREPROC_CONFIG),
            directory.resolve(FILE_SPECIAL_TOKENS),
        )
    }

    private suspend fun sourcePreference(): Pair<String?, LlmMirrorChoice> {
        val settings = settingsRepository.get()
        val custom = settings.mangaOcrModelMirrorUrl.trim().ifEmpty {
            if (settings.localLlmMirror == LlmMirrorChoice.CUSTOM) settings.localLlmMirrorUrl.trim() else ""
        }
        return custom.ifEmpty { null } to settings.localLlmMirror
    }

    internal suspend fun downloadProbeUrl(): String {
        val (custom, choice) = sourcePreference()
        return urlsFor(custom, FILE_CONFIG, choice).first()
    }

    fun downloadAll(): Flow<Progress> = channelFlow {
        val (custom, choice) = sourcePreference()
        for (name in REQUIRED_FILES) {
            val target = modelsDir.resolve(name)
            var provider = "(already installed)"
            if (validateModelFile(name, target) != null) {
                val sources = urlsFor(custom, name, choice)
                for ((index, url) in sources.withIndex()) {
                    provider = url.substringAfter("://").substringBefore('/')
                    try {
                        downloader.download(url, target, { validateModelFile(name, it) }) { received, total ->
                            trySend(Progress(name, provider, received, total, false))
                        }
                        break
                    } catch (cancel: CancellationException) {
                        throw cancel
                    } catch (error: Exception) {
                        if (index == sources.lastIndex || !ModelDownloadWorkPolicy.mayTryAnotherSource(error)) throw error
                        Timber.w(error, "Manga OCR download failed at %s", provider)
                    }
                }
            }
            val bytes = target.length()
            send(Progress(name, provider, bytes, bytes, true))
        }
    }.flowOn(Dispatchers.IO)

    fun deleteAll() { modelsDir.listFiles()?.forEach(File::delete) }

    suspend fun importFromLocal(uris: List<Uri>): Int = withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        var count = 0
        for (uri in uris) {
            currentCoroutineContext().ensureActive()
            try {
                val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                    if (cursor.moveToFirst()) cursor.getString(0) else null
                } ?: continue
                if (name !in REQUIRED_FILES) continue
                val target = modelsDir.resolve(name)
                val staging = File.createTempFile("manga-import-", ".tmp", modelsDir)
                try {
                    val source = resolver.openInputStream(uri) ?: continue
                    val job = currentCoroutineContext()
                    source.use { input ->
                        staging.outputStream().use { output ->
                            val buffer = ByteArray(64 * 1024)
                            while (true) {
                                job.ensureActive()
                                val n = input.read(buffer)
                                if (n < 0) break
                                output.write(buffer, 0, n)
                            }
                        }
                    }
                    val error = validateModelFile(name, staging)
                    if (error != null) throw IOException(error)
                    job.ensureActive()
                    try {
                        Files.move(staging.toPath(), target.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
                    } catch (_: AtomicMoveNotSupportedException) {
                        Files.move(staging.toPath(), target.toPath(), REPLACE_EXISTING)
                    }
                    count++
                } finally {
                    staging.delete()
                }
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (failure: Exception) {
                Timber.w(failure, "Could not import one Manga OCR file")
            }
        }
        count
    }

    companion object {
        const val HF_REPO = "l0wgear/manga-ocr-2025-onnx"
        const val FILE_ENCODER = "encoder_model.onnx"
        const val FILE_DECODER = "decoder_model.onnx"
        const val FILE_VOCAB = "vocab.txt"
        const val FILE_CONFIG = "config.json"
        const val FILE_GEN_CONFIG = "generation_config.json"
        const val FILE_PREPROC_CONFIG = "preprocessor_config.json"
        const val FILE_SPECIAL_TOKENS = "special_tokens_map.json"

        private val requiredBytes = linkedMapOf(
            FILE_ENCODER to 10L * 1024 * 1024, FILE_DECODER to 50L * 1024 * 1024, FILE_VOCAB to 1024L,
            FILE_CONFIG to 2L, FILE_GEN_CONFIG to 2L, FILE_PREPROC_CONFIG to 2L, FILE_SPECIAL_TOKENS to 2L,
        )
        val REQUIRED_FILES = requiredBytes.keys.toList()

        internal fun urlsFor(userMirror: String?, file: String, choice: LlmMirrorChoice): List<String> {
            val registryPath = "/$HF_REPO/resolve/main/$file"
            val official = "https://huggingface.co" + registryPath
            val mirror = "https://hf-mirror.com" + registryPath
            return buildList {
                userMirror?.trim()?.takeIf { it.isNotEmpty() }?.let { add(it.trimEnd('/') + "/" + file) }
                if (choice == LlmMirrorChoice.HF_MIRROR) add(mirror)
                add(official)
                if (choice == LlmMirrorChoice.HF_OFFICIAL) add(mirror)
            }.distinct()
        }

        internal fun validateModelFile(name: String, file: File): String? {
            val minimum = requiredBytes[name] ?: return "unexpected file: $name"
            if (!file.isFile) return "missing"
            if (file.length() < minimum) return "too small: " + file.length() + " bytes, expected at least $minimum bytes"
            return try {
                when (name) {
                    FILE_ENCODER, FILE_DECODER -> {
                        val prefix = header(file).trimStart().lowercase()
                        if (listOf("<html", "<!doctype", "<?xml", "{", "version https://git-lfs").any(prefix::startsWith))
                            "looks like error response" else null
                    }
                    FILE_VOCAB -> {
                        val tokens = header(file).lineSequence().take(4).toList()
                        when {
                            tokens.size < 4 -> "vocab too short"
                            tokens[0] != "[PAD]" || tokens[2] != "[CLS]" || tokens[3] != "[SEP]" -> "vocab special tokens mismatch"
                            else -> null
                        }
                    }
                    else -> jsonEnvelopeError(file)
                }
            } catch (interrupted: InterruptedIOException) {
                throw interrupted
            } catch (error: IOException) {
                "unreadable: " + error.message
            }
        }

        private fun header(file: File): String {
            val bytes = ByteArray(256)
            val n = file.inputStream().use { it.read(bytes) }
            return String(bytes, 0, n.coerceAtLeast(0), Charsets.UTF_8)
        }

        private fun jsonEnvelopeError(file: File): String? = file.bufferedReader().use { input ->
            val buffer = CharArray(4096)
            var first: Char? = null
            var last: Char? = null
            while (true) {
                if (Thread.currentThread().isInterrupted) throw InterruptedIOException("cancelled")
                val n = input.read(buffer)
                if (n < 0) break
                if (first == null) {
                    for (i in 0 until n) if (!buffer[i].isWhitespace()) { first = buffer[i]; break }
                    if (first != null && first != '{') return@use "invalid json object"
                }
                for (i in n - 1 downTo 0) if (!buffer[i].isWhitespace()) { last = buffer[i]; break }
            }
            if (first == '{' && last == '}') null else "invalid json object"
        }
    }
}
