package dev.clickn.translate.ocr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.download.ModelDownloadWorkPolicy
import dev.clickn.translate.download.ModelFileDownloader
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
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
class OrientationModelInstaller @Inject constructor(
    @ApplicationContext private val context: Context,
    private val downloader: ModelFileDownloader,
    private val settingsRepository: SettingsRepository,
) {
    val modelsDir: File by lazy { File(context.filesDir, "models/doc_orientation").apply { mkdirs() } }
    private val disabled get() = File(modelsDir, BUNDLED_DISABLED_MARKER)

    data class InstalledFiles(val doc: File, val textLine: File?) {
        val model get() = doc
        val allReady get() = textLine != null
        val totalBytes get() = doc.length() + (textLine?.length() ?: 0L)
    }
    data class Progress(val file: String, val mirror: String, val downloaded: Long,
                        val total: Long, val done: Boolean, val error: String? = null)

    @Synchronized
    fun checkInstalled(): InstalledFiles? {
        fun available(name: String, asset: String): File? {
            val file = File(modelsDir, name)
            if (validateModelFile(name, file) == null) return file
            if (disabled.exists()) return null
            return try {
                context.assets.open(asset).use { installStream(it, file) }
                file
            } catch (failure: Exception) {
                Timber.d(failure, "Bundled orientation model unavailable: %s", name)
                null
            }
        }
        val doc = available(FILE_MODEL, BUNDLED_ASSET_MODEL) ?: return null
        return InstalledFiles(doc, available(FILE_TEXTLINE_MODEL, BUNDLED_ASSET_TEXTLINE_MODEL))
    }

    fun checkFullyInstalled() = checkInstalled()?.takeIf { it.allReady }

    private fun sources(name: String, settings: Settings) = urlsFor(
        name, settings.localLlmMirror,
        settings.localLlmMirrorUrl.trim().takeIf { it.isNotEmpty() && settings.localLlmMirror == LlmMirrorChoice.CUSTOM },
        settings.orientationModelMirrorUrl.trim().takeIf(String::isNotEmpty),
    )

    internal suspend fun downloadProbeUrl() = sources(FILE_MODEL, settingsRepository.get()).first()

    fun downloadAll(): Flow<Progress> = channelFlow {
        val settings = settingsRepository.get()
        for (item in MODEL_SPECS) {
            val name = item.fileName
            val target = File(modelsDir, name)
            if (validateModelFile(name, target) == null) {
                send(Progress(name, "(already installed)", target.length(), target.length(), true))
                continue
            }
            val urls = sources(name, settings)
            for ((i, url) in urls.withIndex()) {
                val mirror = url.substringAfter("//").substringBefore("/")
                try {
                    downloader.download(url, target, { validateModelFile(name, it) }) { bytes, size ->
                        trySend(Progress(name, mirror, bytes, size, false))
                    }
                } catch (failure: Exception) {
                    if (failure is CancellationException || i == urls.lastIndex ||
                        !ModelDownloadWorkPolicy.mayTryAnotherSource(failure)) throw failure
                    Timber.w(failure, "Orientation download failed on %s", mirror)
                    continue
                }
                disabled.delete()
                send(Progress(name, mirror, target.length(), target.length(), true))
                break
            }
        }
    }.flowOn(Dispatchers.IO)

    @Synchronized
    fun deleteAll() {
        modelsDir.mkdirs()
        modelsDir.listFiles()?.forEach { it.delete() }
        disabled.createNewFile()
    }

    suspend fun importFromLocal(uris: List<Uri>): Int = withContext(Dispatchers.IO) {
        var imported = 0
        for (uri in uris) {
            val owner = currentCoroutineContext()
            owner.ensureActive()
            try {
                val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: continue
                val target = localImportTargetFileName(name, uris.size) ?: continue
                val stream = context.contentResolver.openInputStream(uri) ?: continue
                stream.use { installStream(it, File(modelsDir, target), owner::ensureActive) }
                imported++
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: Exception) {
                Timber.w(failure, "Could not import orientation model")
            }
        }
        imported
    }

    @Synchronized
    private fun installStream(stream: InputStream, target: File, checkpoint: () -> Unit = {}) {
        modelsDir.mkdirs()
        val staged = File.createTempFile("orientation-", ".onnx.tmp", modelsDir)
        try {
            staged.outputStream().use { out ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    checkpoint()
                    val count = stream.read(buffer)
                    if (count < 0) break
                    out.write(buffer, 0, count)
                }
            }
            validateModelFile(target.name, staged)?.let { throw IOException(it) }
            checkpoint()
            try {
                Files.move(staged.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(staged.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
            }
            disabled.delete()
        } finally {
            staged.delete()
        }
    }

    companion object {
        const val FILE_MODEL = "doc_ori.onnx"
        const val FILE_TEXTLINE_MODEL = "textline_ori.onnx"
        const val BUNDLED_DISABLED_MARKER = ".bundled_disabled"
        const val UPSTREAM_FILE_MODEL = "inference.onnx"
        private const val ASSETS = "models/doc_orientation/"
        const val BUNDLED_ASSET_MODEL = ASSETS + FILE_MODEL
        const val BUNDLED_ASSET_TEXTLINE_MODEL = ASSETS + FILE_TEXTLINE_MODEL
        const val HF_REPO = "PaddlePaddle/PP-LCNet_x1_0_doc_ori_onnx"
        const val TEXTLINE_HF_REPO = "PaddlePaddle/PP-LCNet_x0_25_textline_ori_onnx"
        private const val DOWNLOAD_PATH = "/resolve/main/" + UPSTREAM_FILE_MODEL
        const val DEFAULT_MODEL_URL = "https://huggingface.co/" + HF_REPO + DOWNLOAD_PATH
        const val HF_MIRROR_MODEL_URL = "https://hf-mirror.com/" + HF_REPO + DOWNLOAD_PATH
        const val DEFAULT_TEXTLINE_MODEL_URL = "https://huggingface.co/" + TEXTLINE_HF_REPO + DOWNLOAD_PATH
        const val HF_MIRROR_TEXTLINE_MODEL_URL = "https://hf-mirror.com/" + TEXTLINE_HF_REPO + DOWNLOAD_PATH

        internal data class ModelSpec(val fileName: String, val defaultUrl: String, val mirrorUrl: String)
        internal val MODEL_SPECS = listOf(
            ModelSpec(FILE_MODEL, DEFAULT_MODEL_URL, HF_MIRROR_MODEL_URL),
            ModelSpec(FILE_TEXTLINE_MODEL, DEFAULT_TEXTLINE_MODEL_URL, HF_MIRROR_TEXTLINE_MODEL_URL),
        )
        private fun isTextLine(name: String) = "textline" in name || "text_line" in name

        internal fun urlsFor(fileName: String, choice: LlmMirrorChoice, networkMirror: String?, legacyMirror: String?): List<String> {
            val model = MODEL_SPECS.first { it.fileName == fileName }
            val urls = linkedSetOf<String>()
            val custom = legacyMirror ?: networkMirror
            if (custom != null) {
                val lower = custom.lowercase()
                if (!lower.endsWith(".onnx")) {
                    val base = if (custom.endsWith('/')) custom else "$custom/"
                    urls.add(base + fileName)
                    if (fileName == FILE_MODEL) urls.add(base + UPSTREAM_FILE_MODEL)
                } else if (isTextLine(lower) == (fileName == FILE_TEXTLINE_MODEL)) {
                    urls.add(custom)
                }
            }
            if (choice == LlmMirrorChoice.HF_MIRROR) urls.add(model.mirrorUrl)
            urls.add(model.defaultUrl)
            if (choice == LlmMirrorChoice.HF_OFFICIAL) urls.add(model.mirrorUrl)
            return urls.toList()
        }

        internal fun localImportTargetFileName(displayName: String, selectedFileCount: Int): String? {
            val name = displayName.lowercase()
            if (!name.endsWith(".onnx")) return null
            return when {
                isTextLine(name) -> FILE_TEXTLINE_MODEL
                selectedFileCount == 1 || name == UPSTREAM_FILE_MODEL -> FILE_MODEL
                listOf("doc_ori", "orientation", "pp-lcnet", "pplcnet").any { it in name } -> FILE_MODEL
                else -> null
            }
        }

        internal fun validateModelFile(name: String, file: File): String? {
            val minimum = when (name) {
                FILE_MODEL -> 1_048_576L
                FILE_TEXTLINE_MODEL -> 262_144L
                else -> return "unexpected file: $name"
            }
            if (!file.isFile) return "missing"
            val bytes = file.length()
            if (bytes < minimum) return "too small: $bytes bytes, expected at least $minimum bytes"
            return try {
                val prefix = file.inputStream().use { input ->
                    val header = ByteArray(256)
                    val count = input.read(header)
                    if (count <= 0) return "looks like error response"
                    header.decodeToString(0, count).trimStart().lowercase()
                }
                if (listOf("<!doctype", "<html", "{", "<?xml", "version https://git-lfs").any(prefix::startsWith))
                    "looks like error response" else null
            } catch (failure: IOException) {
                "unreadable: ${failure.message}"
            }
        }
    }
}
