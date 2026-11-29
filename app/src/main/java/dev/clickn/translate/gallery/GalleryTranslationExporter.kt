package dev.clickn.translate.gallery

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.provider.DocumentsContract
import androidx.exifinterface.media.ExifInterface
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.Settings
import java.io.File
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import timber.log.Timber

data class GalleryExportProgress(val completed: Int, val total: Int, val displayName: String)
data class GalleryExportResult(val total: Int, val exported: Int, val failed: Int)

internal suspend fun <T> exportGalleryBatch(
    items: List<T>,
    name: (T) -> String,
    progress: (GalleryExportProgress) -> Unit,
    failure: (T, Exception) -> Unit,
    write: suspend (T) -> Unit,
): GalleryExportResult {
    val context = currentCoroutineContext()
    var successful = 0
    items.forEachIndexed { index, item ->
        context.ensureActive()
        val started = GalleryExportProgress(index, items.size, name(item))
        progress(started)
        try {
            write(item)
            successful++
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (problem: Exception) {
            context.ensureActive()
            failure(item, problem)
        }
        progress(started.copy(completed = index + 1))
    }
    return GalleryExportResult(items.size, successful, items.size - successful)
}

@Singleton
class GalleryTranslationExporter @Inject constructor(
    @ApplicationContext private val context: Context,
    private val repository: GalleryTranslationRepository,
    private val imageDecoder: GalleryImageDecoder,
    private val renderer: GalleryTranslatedImageRenderer,
    private val json: Json,
    private val exportReceipts: GalleryExportReceipts,
) {
    suspend fun exportTask(taskId: String, treeUri: Uri, onProgress: (GalleryExportProgress) -> Unit): GalleryExportResult {
        val task = requireNotNull(repository.getTask(taskId)) { "The gallery translation task no longer exists." }
        val settings = repository.settingsForTask(task)
        val selection = repository.getItems(taskId).filter { it.status == GalleryItemStatus.SUCCEEDED }
        if (selection.isEmpty()) return GalleryExportResult(0, 0, 0)

        exportReceipts.recoverPending()
        val destination = withContext(Dispatchers.IO) { openDestination(treeUri) }
        val textOnly = galleryExportRenderMode(settings) == GalleryExportRenderMode.UNSUPPORTED_FLOATING
        return exportGalleryBatch(selection, { it.displayName }, onProgress, { item, error ->
            Timber.w(error, "Gallery export failed task=%s item=%s", taskId, item.id)
        }) { item ->
            withContext(Dispatchers.IO) {
                val segments = json.decodeFromString<List<GalleryTranslationSegment>>(item.segmentsJson)
                if (textOnly) {
                    exportGalleryTextDocument(exportReceipts, destination, item.position, item.displayName, segments)
                } else {
                    exportImage(destination, item, settings, segments)
                }
            }
        }
    }

    private fun openDestination(tree: Uri): Uri {
        require(DocumentsContract.isTreeUri(tree)) { "The selected destination is not a writable folder." }
        try {
            val grant = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
            context.contentResolver.takePersistableUriPermission(tree, grant)
        } catch (error: SecurityException) {
            Timber.i("Gallery export using session grant")
        } catch (error: IllegalArgumentException) {
            Timber.i("Gallery export provider supports a temporary grant")
        }
        return DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
    }

    private suspend fun exportImage(
        folder: Uri, item: GalleryTranslationItemEntity, settings: Settings, segments: List<GalleryTranslationSegment>,
    ) {
        val translated = segments.filter { it.translatedText.isNotBlank() }
        require(translated.isNotEmpty()) { "No translated regions to export." }
        GalleryTransientFiles.withExportStaging(context.cacheDir) { stagingDirectory ->
            val file = File.createTempFile(GalleryTransientFiles.EXPORT_PREFIX, ".png", stagingDirectory)
            try {
                // Release the full-size source and output before the potentially slow provider copy.
                val context = currentCoroutineContext()
                context.ensureActive()
                val source = imageDecoder.decode(item, checkpoint = { context.ensureActive() }).bitmap
                try {
                    context.ensureActive()
                    val painted = renderer.render(source, item.processedWidth, item.processedHeight, translated, settings = settings)
                    try {
                        context.ensureActive()
                        encode(painted, file)
                    } finally {
                        if (painted !== source && !painted.isRecycled) painted.recycle()
                    }
                } finally {
                    if (!source.isRecycled) source.recycle()
                }
                context.ensureActive()
                exportReceipts.exportFile(folder, PNG_MIME_TYPE, galleryTranslatedFileName(item.position, item.displayName), file)
            } finally {
                if (file.exists() && !file.delete()) Timber.w("Gallery export staging retained: %s", file.name)
            }
        }
    }

    private fun encode(pixels: Bitmap, destination: File) {
        destination.outputStream().buffered().use { output ->
            check(pixels.compress(Bitmap.CompressFormat.PNG, 100, output)) { "The translated image could not be encoded." }
        }
        val attribution = galleryExportMetadata()
        ExifInterface(destination).apply {
            setAttribute(ExifInterface.TAG_SOFTWARE, attribution.software)
            setAttribute(ExifInterface.TAG_ARTIST, attribution.artist)
            saveAttributes()
        }
    }

    private companion object {
        const val PNG_MIME_TYPE = "image/png"
    }
}

internal const val GALLERY_EXPORT_CREATOR = "Click'n'Translate"
internal data class GalleryExportMetadata(val artist: String, val software: String)
internal fun galleryExportMetadata() = GalleryExportMetadata(GALLERY_EXPORT_CREATOR, GALLERY_EXPORT_CREATOR)

internal fun galleryCanExport(status: GalleryTaskStatus, successCount: Int) = !status.canRun && successCount > 0

internal fun galleryTranslatedFileName(position: Int, displayName: String): String {
    val base = displayName.substringBeforeLast('.').trim(' ', '.')
    val safe = base.take(80)
        .dropLastWhile { it.isHighSurrogate() }
        .trimEnd(' ', '.')
        .map { if (it.isISOControl() || it in "/\\:*?\"<>|") '_' else it }
        .joinToString("").ifBlank { "image" }
    val index = position.coerceAtLeast(0).toLong() + 1
    return String.format(Locale.ROOT, "%s_translated_%03d.png", safe, index)
}
