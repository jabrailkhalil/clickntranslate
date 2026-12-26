package dev.clickn.translate.gallery

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkRequest
import androidx.work.await
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.TranslatorEngine
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton

/** WorkManager persists only task identity and the exact versions from an explicit retry. */
internal class GalleryWorkTicket(val taskId: String, val retry: GalleryRetrySelection? = null) {
    fun toData(): Data {
        val out = Data.Builder().putString(GalleryTranslationWorker.KEY_TASK_ID, taskId)
        if (retry != null) {
            out.putString(GalleryTranslationWorker.KEY_RETRY_TASK_STATUS, retry.taskStatus.name)
            out.putLong(GalleryTranslationWorker.KEY_RETRY_TASK_FINISHED_AT, retry.finishedAtMs)
            out.putStringArray(GalleryTranslationWorker.KEY_RETRY_ITEM_IDS, retry.items.map { it.id }.toTypedArray())
            out.putLongArray(GalleryTranslationWorker.KEY_RETRY_ITEM_VERSIONS, retry.items.map { it.version }.toLongArray())
        }
        return out.build()
    }

    companion object {
        fun read(data: Data): GalleryWorkTicket? {
            val taskId = data.getString(GalleryTranslationWorker.KEY_TASK_ID)?.takeUnless(String::isBlank) ?: return null
            val ids = data.getStringArray(GalleryTranslationWorker.KEY_RETRY_ITEM_IDS).orEmpty()
            val versions = data.getLongArray(GalleryTranslationWorker.KEY_RETRY_ITEM_VERSIONS) ?: longArrayOf()
            if (ids.size != versions.size || ids.size > GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK) return null
            if (ids.isEmpty()) return GalleryWorkTicket(taskId)
            val status = GalleryTaskStatus.entries.find { it.name == data.getString(GalleryTranslationWorker.KEY_RETRY_TASK_STATUS) } ?: return null
            if (!status.canRetryFailures) return null
            val seen = HashSet<String>(ids.size)
            val items = ArrayList<GalleryRetryItem>(ids.size)
            for ((index, id) in ids.withIndex()) {
                if (id.isBlank() || !seen.add(id)) return null
                items += GalleryRetryItem(id, versions[index])
            }
            val finishedAt = data.getLong(GalleryTranslationWorker.KEY_RETRY_TASK_FINISHED_AT, 0)
            return GalleryWorkTicket(taskId, GalleryRetrySelection(status, finishedAt, items))
        }
    }
}

@Singleton
class GalleryTranslationManager @Inject constructor(@ApplicationContext context: Context, private val repository: GalleryTranslationRepository) {
    private val scheduler = WorkManager.getInstance(context)

    suspend fun enqueue(task: GalleryPreparedTask) {
        schedule(GalleryWorkTicket(task.id), task.ocrEngine, task.translatorEngine, task.sourceLang, task.targetLang, task.automatic)
    }

    /** A completed Room result may be visible before its worker returns. An explicit retry follows its predecessor. */
    suspend fun retryFailed(taskId: String): Boolean {
        val selection = repository.failedRetrySelection(taskId) ?: return false
        val task = repository.getTask(taskId) ?: return false
        val (preset, automatic) = try { repository.configurationForTask(task) }
            catch (_: GalleryTaskSnapshotException) { return false }
        schedule(GalleryWorkTicket(taskId, selection), preset.ocrEngine, preset.translatorEngine,
            task.sourceLang, task.targetLang, automatic)
        return true
    }

    private suspend fun schedule(ticket: GalleryWorkTicket, ocr: OcrEngineKind, translator: TranslatorEngine,
                                 source: String, target: String, automatic: AutoOcrSettings) {
        val route = GalleryTranslationWorkPolicy.resolvedTranslator(translator, source, target)
        val needsNetwork = GalleryTranslationWorkPolicy.requiresNetwork(ocr, route, automatic)
        val network = if (needsNetwork) NetworkType.CONNECTED else NetworkType.NOT_REQUIRED
        val request = OneTimeWorkRequestBuilder<GalleryTranslationWorker>()
            .addTag(GalleryTranslationWorkPolicy.WORK_TAG).addTag(ticket.taskId)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(network).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, WorkRequest.MIN_BACKOFF_MILLIS, TimeUnit.MILLISECONDS)
            .setInputData(ticket.toData())
            .build()
        val conflict = if (ticket.retry == null) ExistingWorkPolicy.KEEP else ExistingWorkPolicy.APPEND_OR_REPLACE
        scheduler.enqueueUniqueWork(GalleryTranslationWorkPolicy.uniqueWorkName(ticket.taskId), conflict, request).await()
    }

    suspend fun cancel(taskId: String) {
        repository.cancelTask(taskId)
        stop(taskId)
    }

    suspend fun delete(taskId: String) {
        stop(taskId)
        repository.deleteTask(taskId)
    }

    private suspend fun stop(id: String) {
        scheduler.cancelUniqueWork(GalleryTranslationWorkPolicy.uniqueWorkName(id)).await()
    }
}
