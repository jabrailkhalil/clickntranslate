package dev.clickn.translate.gallery

import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslationPresetCatalog
import java.io.IOException
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import timber.log.Timber

internal fun galleryTaskMatchingPreset(settings: Settings): TranslationPreset? {
    val hash = TranslationPresetCatalog.hashForSettings(settings)
    var first: TranslationPreset? = null
    for (preset in TranslationPresetCatalog.all(settings.translationPresets)) {
        if (preset.id == TranslationPresetCatalog.UNSAVED_DRAFT_ID || !TranslationPresetCatalog.matchesHash(preset, hash)) continue
        if (preset.id == settings.activeTranslationPresetId) return preset
        if (first == null) first = preset
    }
    return first
}

@Singleton
class GalleryTranslationRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val dao: GalleryTranslationDao,
    private val settingsRepository: SettingsRepository,
    private val translatedPreviewStore: GalleryTranslatedPreviewStore,
    private val json: Json,
) {
    private val inputs get() = context.filesDir.toPath()
    private val resolver get() = context.contentResolver
    private val repairs = GalleryLegacyResultRepair(dao, json) { done, total ->
        AppLocalePrefs.live(context).getString(R.string.gallery_item_partial_error, done, total)
    }

    private suspend fun prepareReads() {
        GalleryPrivateInputAccess.prepare(inputs, dao::privateInputReferences)
        repairs.run()
    }

    private fun <T> Flow<T>.prepared() = onStart { prepareReads() }.flowOn(Dispatchers.IO)
    fun observeTasks() = dao.observeTasks().prepared()
    fun observeLatestTask() = dao.observeLatestTask().prepared()
    fun observeFeaturedTask() = dao.observeFeaturedTask().prepared()
    fun observeTask(taskId: String) = dao.observeTask(taskId).prepared()
    fun observeItems(taskId: String) = dao.observeItems(taskId).prepared()
    fun observeItem(itemId: String) = dao.observeItem(itemId).prepared()

    suspend fun getTask(taskId: String): GalleryTranslationTaskEntity? {
        prepareReads()
        return dao.getTask(taskId)
    }

    suspend fun getItems(taskId: String): List<GalleryTranslationItemEntity> {
        prepareReads()
        return dao.getItems(taskId)
    }

    suspend fun createTask(uriStrings: List<String>, settingsSnapshot: Settings? = null): GalleryPreparedTask {
        val sources = GalleryTranslationWorkPolicy.normalizeSelection(uriStrings)
        require(sources.isNotEmpty()) { "No images selected." }
        val id = UUID.randomUUID().toString()
        var touched = false
        try {
            return GalleryPrivateInputAccess.publication(inputs, dao::privateInputReferences) {
                touched = true
                val settings = settingsSnapshot ?: settingsRepository.get()
                val automatic = GalleryTranslationWorkPolicy.automaticRoutes(settings)
                val selected = galleryTaskMatchingPreset(settings)
                val preset = TranslationPresetCatalog.fromSettings("gallery_$id", selected?.name.orEmpty(), selected?.shortName.orEmpty(), settings)
                val time = System.currentTimeMillis()
                val images = sources.mapIndexed { index, source -> importImage(id, index, source, time) }
                val failures = images.filter { it.status == GalleryItemStatus.FAILED }
                val record = GalleryTranslationTaskEntity(id = id, createdAtMs = time, sourceLang = settings.sourceLang,
                    targetLang = settings.targetLang, ocrEngine = settings.ocrEngine.name, translatorEngine = settings.translatorEngine.name,
                    presetName = selected?.name.orEmpty(), settingsSnapshotJson = encodeGalleryTaskSnapshot(preset, automatic, json),
                    totalCount = images.size,
                    completedCount = failures.size, failedCount = failures.size, lastError = failures.firstOrNull()?.errorMessage.orEmpty())
                currentCoroutineContext().ensureActive()
                settingsRepository.rememberSnapshotCredentials(preset, settings, automatic)
                dao.insertTaskWithItems(record, images)
                GalleryPreparedTask(id, record.sourceLang, record.targetLang, settings.ocrEngine, settings.translatorEngine,
                    images.size, automatic)
            }
        } catch (problem: Throwable) {
            // Publication may commit just as the dispatch back to the requester is canceled.
            if (touched) withContext(NonCancellable) {
                try { removeTask(id) } catch (cleanup: Exception) {
                    problem.addSuppressed(cleanup)
                    Timber.w(cleanup, "Failed to roll back gallery import %s", id)
                }
            }
            throw problem
        }
    }

    internal fun configurationForTask(task: GalleryTranslationTaskEntity) = decodeGalleryTaskConfiguration(task, json)

    suspend fun settingsForTask(task: GalleryTranslationTaskEntity): Settings {
        val (snapshot, automatic) = configurationForTask(task)
        return settingsRepository.settingsForSnapshot(snapshot, automatic).copy(
            sendAppNameToTranslator = false, runtimeTranslationScopePackage = task.scopePackage,
            runtimeTranslationScopeLabel = task.scopeLabel,
        )
    }

    internal fun exportRenderModeForTask(task: GalleryTranslationTaskEntity): GalleryExportRenderMode = try {
        val preset = json.decodeFromString<TranslationPreset>(task.settingsSnapshotJson)
        galleryExportRenderMode(preset.renderMode, preset.overlayStyleMode)
    } catch (invalid: IllegalArgumentException) {
        Timber.w(invalid, "Invalid gallery export settings for %s", task.id)
        GalleryExportRenderMode.FIXED_BLOCKS
    }

    suspend fun resetInterruptedItems(taskId: String) = dao.resetInterruptedItems(taskId, System.currentTimeMillis())
    suspend fun markTaskRunning(taskId: String) = dao.markTaskRunning(taskId, GalleryTaskStatus.RUNNING, System.currentTimeMillis()) > 0
    suspend fun markTaskWaitingRetry(taskId: String, lastError: String) = dao.markTaskWaitingRetry(taskId, lastError)
    suspend fun nextPendingItem(taskId: String) = dao.nextPendingItem(taskId)

    suspend fun markItemRunning(taskId: String, item: GalleryTranslationItemEntity): GalleryTranslationItemEntity? {
        require(taskId == item.taskId)
        return dao.claimItem(item, System.currentTimeMillis())
    }

    suspend fun completeItem(itemId: String, expectedVersion: Long, decoded: GalleryDecodedImage,
        processedWidth: Int, processedHeight: Int, segments: List<GalleryTranslationSegment>): GalleryTranslationItemEntity? {
        require(GallerySegmentRecovery.missingIndices(segments).isEmpty()) { "An incomplete image cannot be marked complete." }
        return storeResult(itemId, expectedVersion, decoded, processedWidth, processedHeight, segments, GalleryItemStatus.SUCCEEDED)
    }

    internal suspend fun checkpointIncompleteItem(itemId: String, expectedVersion: Long, decoded: GalleryDecodedImage,
        processedWidth: Int, processedHeight: Int, segments: List<GalleryTranslationSegment>) =
        storeResult(itemId, expectedVersion, decoded, processedWidth, processedHeight, segments, GalleryItemStatus.RUNNING)

    private suspend fun storeResult(id: String, revision: Long, image: GalleryDecodedImage, width: Int, height: Int,
        segments: List<GalleryTranslationSegment>, state: GalleryItemStatus): GalleryTranslationItemEntity? {
        val source = segments.joinToString("\n", transform = GalleryTranslationSegment::sourceText)
        val result = segments.asSequence().map { it.translatedText }.filter(String::isNotBlank).joinToString("\n")
        return dao.publishResult(id, revision, image.originalWidth, image.originalHeight, width, height, source, result,
            json.encodeToString(segments), System.currentTimeMillis(), state)
    }

    suspend fun markItemFailure(itemId: String, expectedVersion: Long, retry: Boolean, message: String): Boolean {
        val state = if (retry) GalleryItemStatus.QUEUED else GalleryItemStatus.FAILED
        return dao.markItemFailed(itemId, expectedVersion, state, message, System.currentTimeMillis()) > 0
    }

    suspend fun refreshProgress(taskId: String, lastError: String = "") = dao.refreshTaskProgress(taskId, lastError)
    suspend fun finishTask(taskId: String, lastError: String = ""): GalleryTaskStatus {
        val finished = dao.finishIfComplete(taskId, lastError, System.currentTimeMillis())
        if (finished) repairs.repairTask(taskId)
        return dao.getTask(taskId)?.status ?: GalleryTaskStatus.CANCELED
    }

    suspend fun failTaskConfiguration(taskId: String, message: String) {
        dao.failPendingConfiguration(taskId, message, System.currentTimeMillis())
        finishTask(taskId, message)
    }

    suspend fun cancelTask(taskId: String) {
        dao.cancelTaskAndItems(taskId, System.currentTimeMillis())
        refreshProgress(taskId)
    }

    suspend fun failedRetrySelection(taskId: String) = dao.failedRetrySelection(taskId)
    suspend fun resetSelectedFailures(taskId: String, selection: GalleryRetrySelection) =
        dao.resetSelectedFailures(taskId, selection, System.currentTimeMillis())
    suspend fun resetFailedTask(taskId: String) = dao.resetFailedTask(taskId, System.currentTimeMillis())

    suspend fun deleteTask(taskId: String) = removeTask(taskId)

    private suspend fun removeTask(id: String) = GalleryPrivateInputAccess.rollback {
        val legacyUris = dao.getItems(id).asSequence().filter { it.localPath.isBlank() }
            .map { it.sourceUri }.filter(String::isNotBlank).toSet()
        currentCoroutineContext().ensureActive()
        withContext(NonCancellable) {
            dao.deleteTask(id)
            try {
                settingsRepository.forgetSnapshotCredentials("gallery_$id")
            } finally {
                try {
                    for (value in legacyUris) if (dao.countSourceUriReferences(value) == 0) release(Uri.parse(value))
                } finally {
                    try {
                        removeGalleryInputsForTask(inputs, id, dao.privateInputReferences())
                    } finally {
                        translatedPreviewStore.deleteTask(id)
                    }
                }
            }
        }
    }

    private suspend fun importImage(task: String, position: Int, address: String, time: Long): GalleryTranslationItemEntity {
        val operation = currentCoroutineContext()
        operation.ensureActive()
        val uri = Uri.parse(address)
        val id = UUID.randomUUID().toString()
        val label = fileName(uri).ifBlank { "image_${position + 1}" }
        val directory = context.filesDir.resolve("gallery_translation").resolve(task).resolve("source")
        val destination = directory.resolve(id + extension(label))
        val base = GalleryTranslationItemEntity(id = id, taskId = task, position = position, sourceUri = address,
            localPath = destination.absolutePath, displayName = label, updatedAtMs = time)
        val borrowed = runCatching { resolver.persistedUriPermissions.any { it.uri == uri && it.isReadPermission } }.getOrDefault(false)
        val acquired = !borrowed && uri.scheme != ContentResolver.SCHEME_FILE && try {
            resolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            true
        } catch (failure: Exception) {
            Timber.i("Gallery input uses temporary read access")
            false
        }
        try {
            operation.ensureActive()
            check(directory.isDirectory || directory.mkdirs()) { "Cannot open the gallery input folder." }
            val limit = galleryImageCopyBudget(borrowed || acquired, directory.usableSpace)
            checkNotNull(resolver.openInputStream(uri)) { "Cannot open selected image." }.use { input ->
                destination.outputStream().use { output ->
                    copyGalleryImage(input, output, limit) {
                        operation.ensureActive()
                        if (directory.usableSpace <= GALLERY_COPY_STORAGE_RESERVE) throw IOException("Not enough free space to copy the selected image.")
                    }
                    output.fd.sync()
                }
            }
            operation.ensureActive()
            return base
        } catch (canceled: CancellationException) {
            destination.delete()
            throw canceled
        } catch (failure: Exception) {
            destination.delete()
            return base.copy(status = GalleryItemStatus.FAILED, errorMessage = failure.message ?: failure.javaClass.simpleName)
        } finally {
            if (acquired) release(uri)
        }
    }

    private fun release(uri: Uri) {
        try { resolver.releasePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        catch (problem: RuntimeException) { Timber.i(problem, "Gallery read grant unavailable at release") }
    }

    private fun fileName(uri: Uri): String {
        if (uri.scheme == ContentResolver.SCHEME_FILE) return uri.lastPathSegment.orEmpty()
        return try {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { rows ->
                val name = rows.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (name >= 0 && rows.moveToFirst()) rows.getString(name) else null
            }.orEmpty()
        } catch (error: RuntimeException) { "" }
    }

    private fun extension(label: String): String {
        val value = label.substringAfterLast('.', "")
        return if (value.length in 1..8 && value.all { it in '0'..'9' || it in 'A'..'Z' || it in 'a'..'z' }) ".$value" else ""
    }
}
