// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.await
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

internal data class IndependentDownloadFailure<T>(val item: T, val cause: Throwable)

internal suspend fun <T> runModelDownloadsIndependently(items: List<T>, download: suspend (T) -> Unit) = coroutineScope {
    val requests = items.map { item -> async {
        try {
            download(item)
            null
        } catch (stopped: CancellationException) {
            throw stopped
        } catch (failure: Exception) {
            IndependentDownloadFailure(item, failure)
        }
    } }
    requests.awaitAll().filterNotNull()
}

@Singleton
class ModelDownloadManager @Inject constructor(@ApplicationContext context: Context) {
    private val scheduler = WorkManager.getInstance(context)
    private val submission = Mutex()
    val workInfos: Flow<List<WorkInfo>> = scheduler.getWorkInfosByTagFlow(ModelDownloadWorkPolicy.WORK_TAG)

    suspend fun enqueueAndAwait(specs: List<ModelDownloadSpec>, onProgress: (String) -> Unit, ownerPresetId: String? = null) {
        val id = enqueue(specs, ownerPresetId)
        awaitModelDownload(scheduler.getWorkInfoByIdFlow(id), onProgress)
    }

    suspend fun enqueueIndependentlyAndAwait(specs: List<ModelDownloadSpec>, onProgress: (String) -> Unit,
        ownerPresetId: String? = null) {
        val failures = runModelDownloadsIndependently(splitModelDownloadRequests(specs)) {
            enqueueAndAwait(it, onProgress, ownerPresetId)
        }
        if (failures.isEmpty()) return
        val summary = failures.joinToString("; ") { it.cause.message ?: it.cause.javaClass.simpleName }
        val error = IllegalStateException(summary, failures.first().cause)
        failures.drop(1).forEach { error.addSuppressed(it.cause) }
        throw error
    }

    fun cancel(workId: UUID) { scheduler.cancelWorkById(workId) }
    fun cancel(spec: ModelDownloadSpec) { scheduler.cancelAllWorkByTag(ModelDownloadWorkPolicy.specTag(spec)) }

    private suspend fun enqueue(specs: List<ModelDownloadSpec>, ownerPresetId: String?): UUID {
        require(specs.isNotEmpty()) { "At least one model download is required" }
        val requiredSpecs = ModelDownloadDependencies.expand(specs)
        val name = ModelDownloadWorkPolicy.uniqueWorkName(requiredSpecs)
        val input = Data.Builder()
            .putStringArray(ModelDownloadWorker.KEY_SPECS, requiredSpecs.map(ModelDownloadSpec::encode).toTypedArray())
            .putString(ModelDownloadWorker.KEY_OWNER_PRESET_ID, ownerPresetId.orEmpty()).build()
        val request = OneTimeWorkRequestBuilder<ModelDownloadWorker>().setInputData(input)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .addTag(ModelDownloadWorkPolicy.WORK_TAG).also { builder ->
                for (spec in requiredSpecs) builder.addTag(ModelDownloadWorkPolicy.specTag(spec))
                if (!ownerPresetId.isNullOrBlank()) builder.addTag(ModelDownloadWorkPolicy.ownerTag(ownerPresetId))
            }.build()
        return submission.withLock {
            val history = scheduler.getWorkInfosForUniqueWorkFlow(name)
            val before = history.first()
            before.firstOrNull { !it.state.isFinished }?.let { return@withLock it.id }
            scheduler.enqueueUniqueWork(name, ExistingWorkPolicy.KEEP, request).await()
            persistedModelWorkId(request.id, history.first(), before.mapTo(hashSetOf(), WorkInfo::id))
        }
    }
}

/** KEEP may select a competing process's job and that job can finish before the database is read. */
@JvmOverloads
internal fun persistedModelWorkId(proposed: UUID, committed: List<WorkInfo>, older: Set<UUID> = emptySet()): UUID {
    committed.find { it.id == proposed }?.let { return proposed }
    committed.singleOrNull { !it.state.isFinished }?.let { return it.id }
    return committed.singleOrNull { it.id !in older }?.id
        ?: error("Model download could not be identified in the work queue")
}

internal suspend fun awaitModelDownload(changes: Flow<WorkInfo?>, progress: (String) -> Unit) {
    var lastStatus: String? = null
    val terminal = changes.first { row ->
        checkNotNull(row) { "Model download is no longer in the work queue" }
        val visible = if (row.state.isFinished) row.outputData else row.progress
        val status = visible.getString(ModelDownloadWorker.KEY_STATUS)?.takeIf(String::isNotBlank)
        if (status != null && status != lastStatus) {
            progress(status)
            lastStatus = status
        }
        row.state.isFinished
    } ?: error("Missing completed model download")
    if (terminal.state == WorkInfo.State.SUCCEEDED) return
    val detail = sequenceOf(ModelDownloadWorker.KEY_ERROR, ModelDownloadWorker.KEY_STATUS)
        .mapNotNull(terminal.outputData::getString).firstOrNull(String::isNotBlank)
    throw IllegalStateException(detail ?: "Model download ${terminal.state.name.lowercase()}")
}
