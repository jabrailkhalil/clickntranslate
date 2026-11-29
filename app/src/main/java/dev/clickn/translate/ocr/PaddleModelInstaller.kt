package dev.clickn.translate.ocr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.PaddleModelVersion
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
class PaddleModelInstaller @Inject constructor(
    @ApplicationContext private val context: Context,
    private val downloader: ModelFileDownloader,
    private val settingsRepository: SettingsRepository,
) {
    val modelsDir by lazy { File(context.filesDir, "models/paddle").apply { mkdirs() } }

    data class InstalledFiles(val det: File, val rec: File, val keys: File) {
        val allReady get() = listOf(det, rec, keys).all { it.isFile && it.length() > 0L }
        val totalBytes get() = det.length() + rec.length() + keys.length()
    }

    data class Progress(val file: String, val mirror: String, val downloaded: Long,
                        val total: Long, val done: Boolean, val error: String? = null)

    private fun directory(version: PaddleModelVersion) = File(modelsDir, modelDirectoryName(version))

    fun checkInstalled() = PaddleModelVersion.entries.firstNotNullOfOrNull(::checkInstalled)

    fun checkInstalled(version: PaddleModelVersion): InstalledFiles? {
        val dir = directory(version)
        val pack = InstalledFiles(File(dir, FILE_DET), File(dir, FILE_REC), File(dir, keysFileName(version)))
        if (!pack.allReady) return null
        if (version == PaddleModelVersion.V5_ARABIC &&
            PaddleArabicModelSpec.files.any { File(dir, it.fileName).length() != it.bytes }) return null
        return pack
    }

    private fun sources(version: PaddleModelVersion, settings: Settings): Map<String, List<String>> {
        val urls = defaultModelUrls(version)
        val custom = settings.paddleModelMirrorUrl.trim().ifEmpty {
            if (settings.localLlmMirror == LlmMirrorChoice.CUSTOM) settings.localLlmMirrorUrl.trim() else ""
        }.ifEmpty { null }
        return mapOf(FILE_DET to urls.det, FILE_REC to urls.rec, keysFileName(version) to urls.keys)
            .mapValues { (file, mirrors) -> urlsFor(custom, file, mirrors, settings.localLlmMirror) }
    }

    internal suspend fun downloadProbeUrl(version: PaddleModelVersion) =
        sources(version, settingsRepository.get()).getValue(FILE_DET).first()

    fun downloadAll(): Flow<Progress> = downloadAll(PaddleModelVersion.V5_MOBILE)

    fun downloadAll(version: PaddleModelVersion): Flow<Progress> = channelFlow {
        val directory = directory(version).apply { mkdirs() }
        for ((name, urls) in sources(version, settingsRepository.get())) {
            val destination = File(directory, name)
            if (validatePackFile(version, name, destination) == null) {
                send(Progress(name, "(already installed)", destination.length(), destination.length(), true))
                continue
            }
            for ((index, url) in urls.withIndex()) {
                val host = url.substringAfter("//").substringBefore('/')
                try {
                    downloader.download(url, destination, { validatePackFile(version, name, it) }) { bytes, size ->
                        trySend(Progress(name, host, bytes, size, false))
                    }
                } catch (failure: Exception) {
                    if (failure is CancellationException || index == urls.lastIndex ||
                        !ModelDownloadWorkPolicy.mayTryAnotherSource(failure)) throw failure
                    Timber.w(failure, "Paddle download failed on %s", host)
                    continue
                }
                send(Progress(name, host, destination.length(), destination.length(), true))
                break
            }
        }
        if (version == PaddleModelVersion.V5_MOBILE) removeLegacyFiles()
    }.flowOn(Dispatchers.IO)

    fun delete(version: PaddleModelVersion) = removeInstalledVersion(modelsDir, version)

    fun deleteAll() {
        modelsDir.listFiles()?.forEach { it.deleteRecursively() }
    }

    private fun removeLegacyFiles() {
        for (name in listOf(FILE_DET, FILE_REC, "keys.txt")) {
            File(modelsDir, name).delete()
            File(modelsDir, "$name.tmp").delete()
        }
    }

    suspend fun importFromLocal(
        uris: List<Uri>,
        version: PaddleModelVersion = PaddleModelVersion.V5_MOBILE,
    ): Int = withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val destination = directory(version).apply { mkdirs() }
        val owner = currentCoroutineContext()
        var imported = 0
        for (uri in uris) {
            owner.ensureActive()
            try {
                val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: continue
                val targetName = localImportTargetFileName(name, version) ?: continue
                val stream = resolver.openInputStream(uri) ?: continue
                stream.use { importModelFile(it, File(destination, targetName), version, owner::ensureActive) }
                imported++
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: Exception) {
                Timber.w(failure, "Could not import Paddle model")
            }
        }
        if (version == PaddleModelVersion.V5_MOBILE && checkInstalled(version) != null) removeLegacyFiles()
        imported
    }

    companion object {
        const val FILE_DET = "det.onnx"
        const val FILE_REC = "rec.onnx"
        const val FILE_KEYS_YAML = "keys.yml"

        internal fun removeInstalledVersion(root: File, version: PaddleModelVersion) {
            val targets = buildList {
                add(File(root, modelDirectoryName(version)))
                if (version == PaddleModelVersion.V5_MOBILE) {
                    // Before model variants existed, the mobile pack lived directly under root.
                    for (name in listOf(FILE_DET, FILE_REC, "keys.txt")) {
                        add(File(root, name))
                        add(File(root, "$name.tmp"))
                    }
                }
            }
            for (target in targets) {
                if (target.exists() && !target.deleteRecursively()) {
                    throw IOException("Could not remove Paddle model file: ${target.name}")
                }
            }
        }

        internal fun modelDirectoryName(version: PaddleModelVersion): String = version.dirName

        internal fun keysFileName(@Suppress("UNUSED_PARAMETER") version: PaddleModelVersion): String = FILE_KEYS_YAML

        internal fun localImportTargetFileName(displayName: String, version: PaddleModelVersion): String? {
            val name = displayName.lowercase()
            return when (name.substringAfterLast('.', "")) {
                "yaml", "yml" -> keysFileName(version)
                "onnx" -> when {
                    "det" in name -> FILE_DET
                    "rec" in name -> FILE_REC
                    else -> null
                }
                else -> null
            }
        }

        internal fun validateDownloadedFile(name: String, file: File): String? {
            if (!file.isFile || file.length() == 0L) return "empty model file"
            val header = file.inputStream().use { input ->
                val bytes = ByteArray(256)
                val size = input.read(bytes)
                bytes.decodeToString(0, size.coerceAtLeast(0)).trimStart().lowercase()
            }
            val error = listOf("<!doctype", "<html", "<?xml", "version https://git-lfs").any(header::startsWith) ||
                (name.endsWith(".onnx") && header.startsWith('{'))
            return if (error) "looks like error response" else null
        }

        internal fun validatePackFile(version: PaddleModelVersion, name: String, file: File): String? {
            validateDownloadedFile(name, file)?.let { return it }
            if (version != PaddleModelVersion.V5_ARABIC) return null
            val spec = PaddleArabicModelSpec.forFile(name) ?: return "unknown Arabic pack file"
            return spec.validationError(file)
        }

        internal fun importModelFile(source: InputStream, target: File, version: PaddleModelVersion,
                                     checkpoint: () -> Unit = {}) {
            val staged = File.createTempFile("paddle-", ".import", target.parentFile)
            try {
                staged.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        checkpoint()
                        val count = source.read(buffer)
                        if (count < 0) break
                        output.write(buffer, 0, count)
                    }
                }
                validatePackFile(version, target.name, staged)?.let { throw IOException(it) }
                checkpoint()
                try {
                    Files.move(staged.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
                } catch (_: AtomicMoveNotSupportedException) {
                    Files.move(staged.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
                }
            } finally {
                staged.delete()
            }
        }

        internal data class ModelUrls(val det: List<String>, val rec: List<String>, val keys: List<String>)

        internal fun defaultModelUrls(version: PaddleModelVersion): ModelUrls {
            if (version == PaddleModelVersion.V5_ARABIC) return ModelUrls(
                PaddleArabicModelSpec.detection.urls, PaddleArabicModelSpec.recognition.urls, PaddleArabicModelSpec.keys.urls,
            )
            val v5 = version == PaddleModelVersion.V5_MOBILE || version == PaddleModelVersion.V5_KOREAN
            val family = when (version) {
                PaddleModelVersion.V5_MOBILE, PaddleModelVersion.V5_KOREAN -> "PP-OCRv5_mobile"
                PaddleModelVersion.V6_TINY -> "PP-OCRv6_tiny"
                PaddleModelVersion.V6_SMALL -> "PP-OCRv6_small"
                PaddleModelVersion.V6_MEDIUM -> "PP-OCRv6_medium"
                PaddleModelVersion.V5_ARABIC -> error("Arabic files have pinned digests")
            }
            val detectorRevision = if (v5) "e6f4fa85f00e168c862bc462aebca69eef9b3d3d" else "main"
            val korean = version == PaddleModelVersion.V5_KOREAN
            val recognizerRevision = when {
                korean -> "5c6f574b8e2230adf4287b33e736d71b9fabd28e"
                v5 -> "ed152b8b495f84de93cda5709d768548a9127622"
                else -> "main"
            }
            val rec = (if (korean) "korean_" else "") + family + "_rec_onnx"
            fun mirrors(repo: String, revision: String, fileName: String): List<String> =
                listOf("https://huggingface.co", "https://hf-mirror.com").map {
                    "$it/PaddlePaddle/$repo/resolve/$revision/$fileName"
                }
            return ModelUrls(mirrors(family + "_det_onnx", detectorRevision, "inference.onnx"),
                mirrors(rec, recognizerRevision, "inference.onnx"), mirrors(rec, recognizerRevision, "inference.yml"))
        }

        internal fun urlsFor(userMirror: String?, file: String, defaults: List<String>, choice: LlmMirrorChoice): List<String> {
            val ranked = when (choice) {
                LlmMirrorChoice.HF_MIRROR -> defaults.sortedByDescending { it.startsWith("https://hf-mirror.com/") }
                LlmMirrorChoice.HF_OFFICIAL -> defaults.sortedBy { it.startsWith("https://hf-mirror.com/") }
                LlmMirrorChoice.CUSTOM -> defaults
            }
            return buildList {
                userMirror?.let { add(it.trimEnd('/') + "/" + file) }
                addAll(ranked)
            }.distinct()
        }
    }
}
