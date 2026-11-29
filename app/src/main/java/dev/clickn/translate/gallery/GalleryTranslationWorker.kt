package dev.clickn.translate.gallery

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.Rect
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.needsRawBitmap
import dev.clickn.translate.ocr.BitmapPreprocessor
import dev.clickn.translate.ocr.RoutingOcrEngine
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.TranslationVisualContextPreparer
import dev.clickn.translate.translate.TranslationVisualDebugStore
import dev.clickn.translate.ui.MainActivity
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import timber.log.Timber

@HiltWorker
class GalleryTranslationWorker @AssistedInject constructor(
    @Assisted appContext: Context, @Assisted workerParams: WorkerParameters,
    private val repository: GalleryTranslationRepository, private val imageDecoder: GalleryImageDecoder,
    private val ocrEngine: RoutingOcrEngine, private val translator: RoutingTranslator,
    private val translatedPreviewStore: GalleryTranslatedPreviewStore, private val json: Json,
) : CoroutineWorker(appContext, workerParams) {
    companion object {
        const val KEY_TASK_ID = "task_id"
        const val KEY_RETRY_ITEM_IDS = "retry_item_ids"
        const val KEY_RETRY_ITEM_VERSIONS = "retry_item_versions"
        const val KEY_RETRY_TASK_STATUS = "retry_task_status"
        const val KEY_RETRY_TASK_FINISHED_AT = "retry_task_finished_at"
        const val ROUTE_GALLERY_TASKS = "GalleryTasks"
        private const val CHANNEL = "gallery_translation"
    }

    private val labels by lazy { AppLocalePrefs.live(applicationContext) }
    private val visualLog by lazy { TranslationVisualDebugStore.forContext(applicationContext) }

    override suspend fun doWork(): Result {
        val ticket = GalleryWorkTicket.read(inputData) ?: return Result.failure()
        val id = ticket.taskId
        ticket.retry?.let { repository.resetSelectedFailures(id, it) }
        val task = repository.getTask(id) ?: return Result.failure()
        if (!task.status.canRun) return Result.success()
        val configuration = try { repository.settingsForTask(task) }
        catch (broken: GalleryTaskSnapshotException) {
            repository.failTaskConfiguration(id, broken.message ?: "Invalid gallery settings")
            return Result.failure()
        }
        val notify = GalleryTranslationWorkPolicy.shouldUseForeground(task.totalCount, configuration.translatorEngine)
        if (notify) setForeground(notification(task, task.completedCount))
        repository.resetInterruptedItems(id)
        if (!repository.markTaskRunning(id)) return Result.success()

        Timber.i("Processing gallery job %s (%d images)", id, task.totalCount)
        val job = currentCoroutineContext()
        while (true) {
            job.ensureActive()
            val current = repository.getTask(id) ?: return Result.failure()
            if (!current.status.canRun) return Result.success()
            val candidate = repository.nextPendingItem(id) ?: break
            val claim = repository.markItemRunning(id, candidate) ?: continue
            val failure = try {
                process(claim, configuration)
                null
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Throwable) { error }
            if (failure == null) {
                val counts = repository.refreshProgress(id)
                if (notify) setForeground(notification(current, counts.completed))
            } else if (recordFailure(id, claim, configuration, failure)) return Result.retry()
        }
        job.ensureActive()
        Timber.i("Gallery job %s finished with %s", id, repository.finishTask(id))
        return Result.success()
    }

    private class RequestFailure(cause: Throwable) : Exception(cause.message ?: cause.javaClass.simpleName, cause)
    private class Untranslated(val version: Long, message: String) : Exception(message)

    private suspend fun recordFailure(taskId: String, item: GalleryTranslationItemEntity, settings: Settings, why: Throwable): Boolean {
        val message = (why.message ?: why.javaClass.simpleName).take(500)
        val retry = when (why) {
            is RequestFailure, is Untranslated -> GalleryTranslationWorkPolicy.shouldRetryFailedTranslation(
                settings.retryFailedTranslation && !translator.handlesTranslationFailureRetry(settings), item.attemptCount)
            else -> GalleryTranslationWorkPolicy.shouldRetry(why, item.attemptCount)
        }
        val version = (why as? Untranslated)?.version ?: item.updatedAtMs
        Timber.w(why, "Gallery job %s item %s, attempt %d, retry %s", taskId, item.id, item.attemptCount, retry)
        if (!repository.markItemFailure(item.id, version, retry, message)) return false
        repository.refreshProgress(taskId, message)
        if (retry) repository.markTaskWaitingRetry(taskId, message)
        return retry
    }

    private suspend fun <T> request(block: suspend () -> T): T = try { block() }
    catch (cancelled: CancellationException) { throw cancelled }
    catch (error: Throwable) { throw RequestFailure(error) }

    private suspend fun process(item: GalleryTranslationItemEntity, settings: Settings) {
        val scope = currentCoroutineContext()
        val decoded = imageDecoder.decode(item, checkpoint = { scope.ensureActive() })
        val source = decoded.bitmap
        try {
            scope.ensureActive()
            val segments = translatedSegments(item, source, settings)
            val pending = GallerySegmentRecovery.missingIndices(segments)
            require(segments.any { it.sourceText.isNotBlank() || it.translatedText.isNotBlank() }) { "No text detected." }
            scope.ensureActive()
            if (pending.isNotEmpty()) {
                val saved = repository.checkpointIncompleteItem(item.id, item.updatedAtMs, decoded, source.width, source.height, segments) ?: return
                val total = segments.count { it.sourceText.isNotBlank() }
                throw Untranslated(saved.updatedAtMs, labels.getString(R.string.gallery_item_partial_error, total - pending.size, total))
            }
            val completed = repository.completeItem(item.id, item.updatedAtMs, decoded, source.width, source.height, segments) ?: return
            scope.ensureActive()
            translatedPreviewStore.storeTranslatedPreview(item = completed, source = source, processedWidth = source.width,
                processedHeight = source.height, segments = segments, settings = settings)
        } finally {
            if (!source.isRecycled) source.recycle()
        }
    }

    private suspend fun translatedSegments(item: GalleryTranslationItemEntity, image: Bitmap,
        settings: Settings): List<GalleryTranslationSegment> {
        val saved = GallerySegmentRecovery.resume(item, image.width, image.height, json)
        if (saved != null && GallerySegmentRecovery.missingIndices(saved).isEmpty()) return saved
        if (translator.isEndToEndFor(settings)) {
            val result = request { translator.ocrAndTranslate(image, settings) }
            return GallerySegmentRecovery.mergeImageOnlyResult(saved, result.map { (source, translation) -> GalleryTranslationSegment.from(source, translation) })
        }
        val blocks = saved?.map(GalleryTranslationSegment::toRecognizedBlock) ?: recognize(image, settings)
        if (blocks.isEmpty()) return emptyList()
        val visualPreparation = withContext(Dispatchers.Default) {
            TranslationVisualContextPreparer.prepare(bitmap = image, blocks = blocks, settings = settings,
                presentation = RenderMode.BLOCKS, combineIntoSingleOutput = false, origin = "gallery-${item.id}", debugStore = visualLog)
        }
        visualPreparation.context?.let {
            Timber.i("Gallery image context %s %dx%d (%d bytes) sha256=%s diagnostics=%s", item.id, it.width, it.height,
                it.byteCount, it.sha256, visualPreparation.debugArtifact?.absolutePath.orEmpty())
        }
        val checkpoint = saved ?: blocks.map { GalleryTranslationSegment.from(it, null) }
        return GallerySegmentRecovery.translateMissing(checkpoint) { missingText ->
            request { translator.translateBatch(missingText, visualPreparation.settings) }
        }
    }

    private suspend fun recognize(source: Bitmap, settings: Settings): List<TextBlock> {
        val filter = settings.preprocess.let {
            if (settings.ocrEngine.needsRawBitmap) it.copy(invert = false, binarize = false) else it
        }
        val image = BitmapPreprocessor.apply(source, filter)
        try {
            val found = ocrEngine.recognizeWithSettings(image, settings.ocrEngine, settings = settings)
            currentCoroutineContext().ensureActive()
            return if (filter.upscale2x) found.map(::downscaleGalleryOcrBlock) else found
        } finally { if (image !== source && !image.isRecycled) image.recycle() }
    }

    private fun notification(task: GalleryTranslationTaskEntity, finished: Int): ForegroundInfo {
        val manager = applicationContext.getSystemService(NotificationManager::class.java)
        if (manager.getNotificationChannel(CHANNEL) == null) {
            manager.createNotificationChannel(NotificationChannel(CHANNEL, labels.getString(R.string.gallery_notification_channel), NotificationManager.IMPORTANCE_LOW))
        }
        val route = Intent(applicationContext, MainActivity::class.java)
            .putExtra(MainActivity.EXTRA_START_ROUTE, ROUTE_GALLERY_TASKS)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        val open = PendingIntent.getActivity(applicationContext, task.id.hashCode(), route,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val progress = NotificationCompat.Builder(applicationContext, CHANNEL).apply {
            setContentIntent(open)
            setSmallIcon(android.R.drawable.ic_menu_gallery)
            setContentTitle(labels.getString(R.string.gallery_notification_title))
            setContentText(labels.getString(R.string.gallery_notification_progress, finished, task.totalCount))
            setProgress(task.totalCount, finished, false)
            setOnlyAlertOnce(true)
            setOngoing(true)
        }.build()
        val id = 6100 + (task.id.hashCode() and 0xfff)
        return if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) ForegroundInfo(id, progress)
            else ForegroundInfo(id, progress, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
    }
}

internal fun restoreGalleryTextBlock(segment: GalleryTranslationSegment) = segment.toRecognizedBlock()

/** Round outward, including odd negative detector coordinates, to retain the full original glyph. */
internal fun downscaleGalleryOcrBlock(block: TextBlock): TextBlock {
    fun scale(rect: Rect): Rect = Rect(rect.left shr 1, rect.top shr 1,
        (rect.right shr 1) + (rect.right and 1), (rect.bottom shr 1) + (rect.bottom and 1))
    return block.copy(boundingBox = scale(block.boundingBox), sourceBoxes = block.sourceBoxes.map(::scale))
}

internal fun canProcessGalleryTask(status: GalleryTaskStatus) = status.canRun
