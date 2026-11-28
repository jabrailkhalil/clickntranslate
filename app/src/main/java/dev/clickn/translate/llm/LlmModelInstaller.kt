package dev.clickn.translate.llm

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.download.ModelFileDownloader
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/**
 * Transfers for one model commit in order. Deletion invalidates the current generation
 * immediately, including a provider or file read that is still unwinding on another thread.
 */
internal object LlmModelFileOperations {
    private class Slot {
        val mutex = Mutex()
        val owners = mutableSetOf<Job>()
        var generation = 0L
    }
    private val slots = mutableMapOf<File, Slot>()

    suspend fun <T> transfer(file: File, action: suspend CoroutineScope.() -> T): T = coroutineScope {
        val owner = coroutineContext[Job]!!
        val path = file.absoluteFile
        val (slot, initial) = synchronized(slots) {
            val slot = slots.getOrPut(path, ::Slot)
            slot.owners.add(owner)
            slot to slot.generation
        }
        try {
            slot.mutex.withLock {
                ensureActive()
                synchronized(slots) {
                    if (initial != slot.generation) throw CancellationException("Model was deleted")
                }
                try {
                    val result = action()
                    ensureActive()
                    result
                } finally {
                    synchronized(slots) {
                        if (initial != slot.generation) removeFiles(path)
                    }
                }
            }
        } finally {
            synchronized(slots) {
                slot.owners.remove(owner)
                if (slot.owners.isEmpty()) slots.remove(path)
            }
        }
    }

    fun delete(file: File): Boolean {
        val path = file.absoluteFile
        val (active, removed) = synchronized(slots) {
            val slot = slots[path]
            if (slot != null) slot.generation++
            slot?.owners?.toList().orEmpty() to removeFiles(path)
        }
        active.forEach { it.cancel(CancellationException("Model was deleted")) }
        return removed
    }

    private fun removeFiles(file: File): Boolean {
        val removed = file.delete()
        val partial = File(file.path + ".tmp")
        partial.delete()
        File(partial.path + ".metadata").delete()
        return removed
    }
}

@Singleton
class LlmModelInstaller @Inject constructor(
    @ApplicationContext private val context: Context,
    private val downloader: ModelFileDownloader,
    private val settingsRepository: SettingsRepository,
) {
    val modelsDir: File by lazy { File(context.filesDir, "models/llm").also { it.mkdirs() } }

    data class Progress(
        val kind: LlmModelKind,
        val mirror: String,
        val downloaded: Long,
        val total: Long,
        val done: Boolean,
        val error: String? = null,
    )

    fun checkInstalled(kind: LlmModelKind): File? =
        File(modelsDir, kind.fileName).takeIf { validateGgufFile(it, minimumSizeBytes(kind)) == null }

    internal suspend fun downloadProbeUrl(kind: LlmModelKind): String = downloadLocation(kind, settingsRepository.get()).toString()

    fun download(kind: LlmModelKind): Flow<Progress> = channelFlow {
        val destination = File(modelsDir, kind.fileName)
        LlmModelFileOperations.transfer(destination) {
            val owner = currentCoroutineContext()
            val existing = checkInstalled(kind)
            if (existing != null && GgufTensorRanges.validate(existing) == null) {
                owner.ensureActive()
                val bytes = existing.length()
                send(Progress(kind, "(already installed)", bytes, bytes, true))
                return@transfer
            }
            val url = downloadLocation(kind, settingsRepository.get())
            downloader.download(url.toString(), destination, { file ->
                owner.ensureActive()
                validateGgufFile(file, minimumSizeBytes(kind)) ?: LlmModelIntegrity.validate(
                    file, kind.expectedSizeBytes, kind.expectedSha256, owner::ensureActive,
                )
            }) { read, total ->
                owner.ensureActive()
                trySend(Progress(kind, url.host, read, total, false))
            }
            owner.ensureActive()
            val size = destination.length()
            send(Progress(kind, url.host, size, size, true))
        }
    }.flowOn(Dispatchers.IO)

    fun delete(kind: LlmModelKind): Boolean = LlmModelFileOperations.delete(File(modelsDir, kind.fileName))

    suspend fun importFromLocal(uris: List<Uri>, defaultKind: LlmModelKind): Int = withContext(Dispatchers.IO) {
        val owner = currentCoroutineContext()
        var imported = 0
        for (uri in uris) {
            owner.ensureActive()
            try {
                val name = displayName(uri)
                val lower = name.lowercase(Locale.ROOT)
                val kind = when {
                    "sakura" in lower -> LlmModelKind.SAKURA_1_5B_Q4
                    "hy-mt" in lower || "hymt" in lower -> LlmModelKind.HY_MT2_1_8B_Q4_K_M
                    else -> defaultKind
                }
                val destination = File(modelsDir, kind.fileName)
                val copied = LlmModelFileOperations.transfer(destination) {
                    val transfer = currentCoroutineContext()
                    val stream = context.contentResolver.openInputStream(uri) ?: return@transfer false
                    val lifetime = Job(transfer[Job])
                    val closeOnCancel = lifetime.invokeOnCompletion { cause ->
                        if (cause != null) runCatching { stream.close() }
                    }
                    try {
                        stream.use {
                            installImportedModel(it, destination, minimumSizeBytes(kind), LlmModelIntegrity.importPin(kind, name), transfer::ensureActive)
                        }
                    } finally {
                        closeOnCancel.dispose()
                        lifetime.complete()
                    }
                    true
                }
                if (copied) imported++
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                owner.ensureActive()
            }
        }
        imported
    }

    private fun displayName(uri: Uri): String {
        val display = try {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                val index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (index >= 0 && cursor.moveToFirst()) cursor.getString(index) else null
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            null
        }
        return display?.takeIf(String::isNotBlank) ?: uri.lastPathSegment.orEmpty().substringAfterLast('/')
    }

    companion object {
        internal fun downloadLocation(kind: LlmModelKind, settings: Settings): HttpUrl {
            val official = kind.downloadUrl.toHttpUrl()
            return when (settings.localLlmMirror) {
                LlmMirrorChoice.HF_OFFICIAL -> official
                LlmMirrorChoice.HF_MIRROR -> official.newBuilder().host("hf-mirror.com").build()
                LlmMirrorChoice.CUSTOM -> {
                    val raw = settings.localLlmMirrorUrl.trim()
                    require(raw.isNotEmpty()) { "Custom model download source is empty" }
                    val base = requireNotNull(raw.toHttpUrlOrNull()) { "Custom model download source must be an HTTP or HTTPS URL" }
                    val url = base.newBuilder().fragment(null)
                    val path = base.encodedPath.trimEnd('/')
                    url.encodedPath(path.ifEmpty { "/" })
                    if (base.pathSegments.lastOrNull(String::isNotEmpty) != kind.fileName) url.addPathSegment(kind.fileName)
                    url.build()
                }
            }
        }

        internal fun minimumSizeBytes(kind: LlmModelKind): Long = kind.approxSizeMb * 1024L * 1024L * 80 / 100

        internal fun installImportedModel(
            input: InputStream,
            destination: File,
            minimumSize: Long,
            pin: LlmModelIntegrity.Pin?,
            checkpoint: () -> Unit,
        ) {
            val target = destination.absoluteFile
            val dir = target.parentFile ?: throw IOException("Model directory is missing")
            if (!dir.isDirectory && !dir.mkdirs() && !dir.isDirectory) throw IOException("Cannot create model directory")
            checkpoint()
            val staging = File.createTempFile(target.name + ".import-", ".tmp", dir)
            try {
                val integrity = staging.outputStream().use { LlmModelIntegrity.copyAndVerify(input, it, pin, checkpoint) }
                val error = integrity ?: validateGgufFile(staging, minimumSize) ?: if (pin == null) GgufTensorRanges.validate(staging) else null
                if (error != null) throw IOException("Invalid model " + target.name + ": " + error)
                checkpoint()
                Files.move(staging.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
            } finally {
                staging.delete()
            }
        }

        internal fun validateGgufFile(file: File, minSizeBytes: Long): String? {
            if (!file.isFile) return "missing"
            val size = file.length()
            if (size < 4) return "too small: $size bytes"
            if (size < minSizeBytes) return "too small: $size bytes, expected at least $minSizeBytes bytes"
            return try {
                file.inputStream().buffered().use {
                    if (it.read() == 'G'.code && it.read() == 'G'.code && it.read() == 'U'.code && it.read() == 'F'.code) null else "invalid GGUF magic"
                }
            } catch (error: IOException) {
                error.message ?: "could not read GGUF header"
            }
        }
    }
}
