package dev.clickn.translate.translate

import android.content.Context
import dev.clickn.translate.BuildConfig
import dev.clickn.translate.data.RuntimeTranslationVisualContext
import java.io.File
import java.nio.file.Files
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.StandardCopyOption
import java.util.Base64
import java.util.Locale
import timber.log.Timber

internal data class TranslationVisualDebugArtifact(val absolutePath: String, val byteCount: Int, val sha256: String)

internal class TranslationVisualDebugStore(
    private val directory: File,
    private val enabled: Boolean,
    private val maxFiles: Int = DEFAULT_MAX_FILES,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    fun save(context: RuntimeTranslationVisualContext, origin: String): TranslationVisualDebugArtifact? {
        if (!enabled || maxFiles <= 0) return null
        return try {
            val image = Base64.getDecoder().decode(context.base64Data)
            if (image.size != context.byteCount) return null
            val safeOrigin = filenamePart(origin, 48).ifBlank { "translation" }
            val hash = filenamePart(context.sha256, 12)
            val file = synchronized(fileLock) {
                Files.createDirectories(directory.toPath())
                val time = nowMs()
                var destination: File
                do {
                    val name = String.format(Locale.ROOT, "%013d_%019d_%s_%s.jpg", time, ++sequence, safeOrigin, hash)
                    destination = File(directory, name)
                } while (destination.exists())
                val temporary = File.createTempFile(".incoming-", ".part", directory)
                try {
                    temporary.writeBytes(image)
                    temporary.setLastModified(time)
                    try {
                        Files.move(temporary.toPath(), destination.toPath(), StandardCopyOption.ATOMIC_MOVE)
                    } catch (_: AtomicMoveNotSupportedException) {
                        Files.move(temporary.toPath(), destination.toPath())
                    }
                } finally {
                    temporary.delete()
                }
                val images = directory.listFiles { f -> f.isFile && f.extension.equals("jpg", true) }.orEmpty()
                if (images.size > maxFiles) {
                    images.asSequence().filter { it != destination }.sortedWith(compareBy<File>({ it.lastModified() }, { it.name })).take(images.size - maxFiles)
                        .forEach { stale -> if (!stale.delete()) Timber.tag(TAG).w("Could not remove %s", stale.name) }
                }
                destination
            }
            Timber.tag(TAG).i("saved origin=%s path=%s bytes=%d sha256=%s", origin, file.absolutePath, image.size, context.sha256)
            TranslationVisualDebugArtifact(file.absolutePath, image.size, context.sha256)
        } catch (e: Exception) {
            Timber.tag(TAG).w(e, "Unable to save visual request diagnostic")
            null
        }
    }

    private fun filenamePart(value: String, limit: Int) =
        value.take(limit).replace(unsafeFilenameCharacter, "_")

    companion object {
        internal const val DEFAULT_MAX_FILES = 20
        private const val TAG = "TranslationVisualDebug"
        private val fileLock = Any()
        private var sequence = 0L
        private val unsafeFilenameCharacter = Regex("[^A-Za-z0-9_.-]")

        fun forContext(context: Context) = TranslationVisualDebugStore(
            File(context.externalCacheDir ?: context.cacheDir, "translation-visual-debug"),
            BuildConfig.DEBUG,
        )
    }
}
