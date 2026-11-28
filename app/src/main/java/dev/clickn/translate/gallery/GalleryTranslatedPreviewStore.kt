package dev.clickn.translate.gallery

import android.content.Context
import android.graphics.Bitmap
import android.system.Os
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Settings
import java.io.File
import java.io.IOException
import java.nio.file.FileVisitResult
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.SimpleFileVisitor
import java.nio.file.attribute.BasicFileAttributes
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import timber.log.Timber

@Singleton
class GalleryTranslatedPreviewStore @Inject constructor(
    @ApplicationContext context: Context,
    private val imageDecoder: GalleryImageDecoder,
    private val renderer: GalleryTranslatedImageRenderer,
    private val json: Json,
    private val dao: GalleryTranslationDao,
) {
    private val root = File(context.cacheDir, CACHE_ROOT)
    private val gate = GalleryTransientFiles.previewGenerationMutex

    suspend fun storeTranslatedPreview(item: GalleryTranslationItemEntity, source: Bitmap, processedWidth: Int,
        processedHeight: Int, segments: List<GalleryTranslationSegment>, settings: Settings): Boolean {
        if (galleryExportRenderMode(settings) == GalleryExportRenderMode.UNSUPPORTED_FLOATING) return false
        return safely(item, "store") {
            withContext(Dispatchers.IO) {
                gate.withLock {
                    GalleryTransientFiles.preparePreviews(root.parentFile!!)
                    writePreview(item, settings, source, processedWidth, processedHeight, segments) != null
                }
            }
        } ?: false
    }

    suspend fun loadTranslatedThumbnail(item: GalleryTranslationItemEntity, settings: Settings): Bitmap? =
        load(item, settings, thumbnail = true)
    suspend fun loadTranslatedPreview(item: GalleryTranslationItemEntity, settings: Settings): Bitmap? =
        load(item, settings, thumbnail = false)

    private suspend fun load(item: GalleryTranslationItemEntity, settings: Settings, thumbnail: Boolean): Bitmap? {
        if (!galleryResultUsesTranslatedPreview(item.status, galleryExportRenderMode(settings),
                item.translatedText.isNotBlank())) return null
        return safely(item, if (thumbnail) "thumbnail" else "preview") {
            val cache = withContext(Dispatchers.IO) {
                gate.withLock {
                    GalleryTransientFiles.preparePreviews(root.parentFile!!)
                    if (!current(item)) return@withLock null
                    val directory = GalleryTransientFiles.previewTaskDirectory(root.parentFile!!, item.taskId)
                    val file = destination(directory, item)
                    if (Files.isRegularFile(file.toPath(), NOFOLLOW_LINKS) && file.length() > 0) return@withLock file

                    val segments = json.decodeFromString<List<GalleryTranslationSegment>>(item.segmentsJson)
                        .filter { it.translatedText.isNotBlank() }
                    if (segments.isEmpty()) return@withLock null
                    val decodeContext = currentCoroutineContext()
                    val image = imageDecoder.decode(item, checkpoint = { decodeContext.ensureActive() })
                    try {
                        writePreview(item, settings, image.bitmap, item.processedWidth, item.processedHeight, segments)
                    } finally {
                        image.bitmap.recycle()
                    }
                }
            } ?: return@safely null
            loadGalleryBitmap {
                if (thumbnail) imageDecoder.decodeThumbnail("", cache.path) else imageDecoder.decodePreview("", cache.path)
            }
        }
    }

    private fun destination(folder: File, item: GalleryTranslationItemEntity): File {
        require(isName(item.id))
        return File(folder, "${item.id}-${item.updatedAtMs}-v2.jpg")
    }

    private suspend fun writePreview(item: GalleryTranslationItemEntity, settings: Settings, source: Bitmap,
        width: Int, height: Int, segments: List<GalleryTranslationSegment>): File? {
        val request = currentCoroutineContext()
        request.ensureActive()
        if (!current(item)) return null
        val directory = GalleryTransientFiles.previewTaskDirectory(root.parentFile!!, item.taskId)
        val output = destination(directory, item)
        val picture = renderer.render(source, width, height, segments, settings)
        try {
            request.ensureActive()
            val pending = File.createTempFile((item.id + "-").padEnd(3, '-'), ".tmp", directory)
            try {
                pending.outputStream().use {
                    check(picture.compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, it)) { "Unable to encode translated preview." }
                }
                request.ensureActive()
                if (!current(item)) return null
                Os.rename(pending.path, output.path)
                return output
            } finally {
                pending.delete()
            }
        } finally {
            if (picture !== source) picture.recycle()
        }
    }

    private suspend fun current(item: GalleryTranslationItemEntity): Boolean {
        val saved = dao.getItem(item.id) ?: return false
        return saved.taskId == item.taskId && saved.updatedAtMs == item.updatedAtMs && saved.status == item.status &&
            (saved.status == GalleryItemStatus.SUCCEEDED || saved.status == GalleryItemStatus.FAILED && saved.translatedText.isNotBlank())
    }

    suspend fun deleteTask(taskId: String) = withContext(Dispatchers.IO) {
        if (!isName(taskId)) return@withContext
        gate.withLock {
            val folder = root.toPath()
            if (!Files.isDirectory(folder, NOFOLLOW_LINKS)) return@withLock
            val target = folder.resolve(taskId)
            if (!Files.exists(target, NOFOLLOW_LINKS)) return@withLock
            Files.walkFileTree(target, object : SimpleFileVisitor<Path>() {
                override fun visitFile(file: Path, attrs: BasicFileAttributes): FileVisitResult {
                    Files.deleteIfExists(file)
                    return FileVisitResult.CONTINUE
                }
                override fun postVisitDirectory(dir: Path, failure: IOException?): FileVisitResult {
                    failure?.let { throw it }
                    Files.deleteIfExists(dir)
                    return FileVisitResult.CONTINUE
                }
            })
            Unit
        }
    }

    private suspend fun <T> safely(item: GalleryTranslationItemEntity, operation: String, call: suspend () -> T): T? =
        try {
            call()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Gallery translated preview %s failed for item %s", operation, item.id)
            null
        } catch (failure: OutOfMemoryError) {
            Timber.w(failure, "Gallery translated preview %s exceeded available memory", operation)
            null
        }

    private companion object {
        const val CACHE_ROOT = GalleryTransientFiles.PREVIEW_ROOT
        const val JPEG_QUALITY = 90
        fun isName(value: String) = value.isNotBlank() && value != "." && value != ".." &&
            value.none { it == '/' || it == '\\' || it == '\u0000' }
    }
}

internal fun galleryResultUsesTranslatedPreview(status: GalleryItemStatus, renderMode: GalleryExportRenderMode,
                                                hasTranslatedText: Boolean = false): Boolean {
    if (renderMode == GalleryExportRenderMode.UNSUPPORTED_FLOATING) return false
    return when (status) {
        GalleryItemStatus.SUCCEEDED -> true
        GalleryItemStatus.FAILED -> hasTranslatedText
        else -> false
    }
}
