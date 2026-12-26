// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.pm.ServiceInfo
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import dev.clickn.translate.R
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelInstaller
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.ocr.MangaOcrModelInstaller
import dev.clickn.translate.ocr.OrientationModelInstaller
import dev.clickn.translate.ocr.PaddleModelInstaller
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import dev.clickn.translate.ocr.TesseractModelStore
import dev.clickn.translate.ocr.TesseractModelFiles
import dev.clickn.translate.translate.MlKitOnDeviceTranslator
import timber.log.Timber

@HiltWorker
class ModelDownloadWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted workerParams: WorkerParameters,
    private val llmInstaller: LlmModelInstaller,
    private val paddleInstaller: PaddleModelInstaller,
    private val mangaOcrInstaller: MangaOcrModelInstaller,
    private val orientationModelInstaller: OrientationModelInstaller,
    private val modelReadinessChecker: ModelReadinessChecker,
    private val networkTester: ModelDownloadNetworkTester,
    private val tesseractModels: TesseractModelStore,
    private val mlKit: MlKitOnDeviceTranslator,
) : CoroutineWorker(appContext, workerParams) {

    private var requiredSpecKeys = emptyArray<String>()
    private val progress = ModelTransferProgress()
    private var channelRegistered = false

    override suspend fun doWork(): Result {
        val specs = ModelDownloadSpec.decodeAll(inputData.getStringArray(KEY_SPECS).orEmpty())
            ?.let(ModelDownloadDependencies::expand)
        if (specs == null) {
            val reason = "Invalid model download request"
            return Result.failure(terminalData(reason, reason))
        }
        requiredSpecKeys = specs.map(ModelDownloadSpec::encode).toTypedArray()
        try {
            for ((index, spec) in specs.withIndex()) transfer(spec, index + 1, specs.size)
            modelReadinessChecker.refresh(specs)
            check(specs.all { modelReadinessChecker.check(it).ready }) { "Required model components did not pass the shared installation check" }
        } catch (stopped: CancellationException) {
            throw stopped
        } catch (failure: Exception) {
            val detail = modelFailureDetail(failure.message ?: failure.javaClass.simpleName)
            val retry = ModelDownloadWorkPolicy.shouldRetry(runAttemptCount, failure)
            val label = if (retry) R.string.model_download_retrying_format else R.string.model_download_failed_format
            val status = applicationContext.getString(label, detail)
            Timber.w(failure, "Model download attempt %d failed for %s", runAttemptCount, id)
            report(progress.current.copy(status = status, active = false), force = true)
            return if (retry) Result.retry() else Result.failure(terminalData(status, detail))
        }
        val status = applicationContext.getString(R.string.model_download_complete)
        report(progress.current.copy(status = status, active = false), force = true)
        return Result.success(terminalData(status))
    }

    private suspend fun transfer(spec: ModelDownloadSpec, position: Int, count: Int) {
        val label = displayName(spec)
        val component = ModelTransferFrame(spec = spec, file = label, index = position, count = count)
        suspend fun phase(message: Int) = report(component.copy(status = applicationContext.getString(message, label, position, count)), force = true)
        phase(R.string.model_download_preparing_format)
        modelReadinessChecker.refresh(listOf(spec))
        val initialReadiness = modelReadinessChecker.checkArtifact(spec)
        check(initialReadiness.supported) { applicationContext.getString(R.string.err_llm_device_unsupported) }
        if (initialReadiness.installed) return

        phase(R.string.model_download_starting_format)
        if (spec.type != ModelDownloadType.ML_KIT_TRANSLATION) networkTester.requireReachable(spec)
        suspend fun update(file: String, bytes: Long, total: Long, done: Boolean = false, error: String? = null) {
            val description = when {
                error != null -> applicationContext.getString(R.string.model_download_failed_format, modelFailureDetail(error))
                total > 0 -> applicationContext.getString(R.string.model_download_progress_batch_format,
                    label, downloadPercent(bytes, total), file, position, count)
                else -> applicationContext.getString(R.string.model_download_progress_bytes_batch_format,
                    label, bytes.coerceAtLeast(0) / 1_048_576L, file, position, count)
            }
            report(component.copy(status = description, file = file, downloaded = bytes.coerceAtLeast(0),
                total = total.takeIf { it > 0 } ?: -1L), force = done || error != null)
        }
        when (spec.type) {
            ModelDownloadType.ML_KIT_TRANSLATION -> {
                val (from, to) = spec.mlKitLanguages()
                mlKit.ensureLanguagePairModelsDownloaded(from, to, 120)
            }
            ModelDownloadType.TESSERACT_ARABIC -> coroutineScope {
                val bytes = TesseractModelFiles.models.sumOf { it.bytes }
                val subscriber = launch {
                    tesseractModels.state.collect { state ->
                        if (state.busy) update("ara + eng", ((state.progress ?: 0f).coerceIn(0f, 1f) * bytes).toLong(), bytes)
                    }
                }
                try { tesseractModels.download() }
                finally { withContext(NonCancellable) { subscriber.cancelAndJoin() } }
            }
            ModelDownloadType.MANGA_OCR -> mangaOcrInstaller.downloadAll().collect {
                update(it.file, it.downloaded, it.total, it.done, it.error)
            }
            ModelDownloadType.ORIENTATION -> orientationModelInstaller.downloadAll().collect {
                update(it.file, it.downloaded, it.total, it.done, it.error)
            }
            ModelDownloadType.LLM -> llmInstaller.download(LlmModelKind.valueOf(spec.variant)).collect {
                update(it.kind.fileName, it.downloaded, it.total, it.done, it.error)
            }
            ModelDownloadType.PADDLE -> paddleInstaller.downloadAll(PaddleModelVersion.valueOf(spec.variant)).collect {
                update(it.file, it.downloaded, it.total, it.done, it.error)
            }
        }
        modelReadinessChecker.refresh(listOf(spec))
        check(modelReadinessChecker.checkArtifact(spec).installed) { "Downloaded model did not pass the shared installation check: ${spec.encode()}" }
    }

    private suspend fun report(snapshot: ModelTransferFrame, force: Boolean) {
        progress.offer(snapshot, SystemClock.elapsedRealtime(), force) { frame ->
            setProgress(transferData(frame))
            if (frame.active) {
                setForeground(createForegroundInfo(frame))
            }
        }
    }

    private fun transferData(frame: ModelTransferFrame) = workDataOf(
        KEY_STATUS to frame.status, KEY_SPECS to requiredSpecKeys, KEY_ACTIVE to frame.active,
        KEY_FILE to frame.file, KEY_CURRENT_SPEC to frame.spec?.encode().orEmpty(),
        KEY_TOTAL to frame.total, KEY_DOWNLOADED to frame.downloaded,
        KEY_BATCH_INDEX to frame.index, KEY_BATCH_COUNT to frame.count,
    )

    private fun terminalData(status: String, error: String = "") = androidx.work.Data.Builder()
        .putAll(transferData(progress.current.copy(status = status, active = false)))
        .putString(KEY_ERROR, error).putLong(KEY_FINISHED_AT, System.currentTimeMillis()).build()

    private fun createForegroundInfo(frame: ModelTransferFrame): ForegroundInfo {
        if (!channelRegistered) {
            val notifications = applicationContext.getSystemService(NotificationManager::class.java)
            val channel = NotificationChannel(NOTIFICATION_CHANNEL_ID, applicationContext.getString(R.string.model_download_channel_name),
                NotificationManager.IMPORTANCE_DEFAULT).apply { setSound(null, null); enableVibration(false); setShowBadge(false) }
            notifications.createNotificationChannel(channel)
            channelRegistered = true
        }
        val bounded = frame.total > 0
        val notice = NotificationCompat.Builder(applicationContext, NOTIFICATION_CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle(applicationContext.getString(R.string.model_download_notification_title))
            .setContentText(frame.status).setCategory(NotificationCompat.CATEGORY_PROGRESS)
            .setOnlyAlertOnce(true).setOngoing(true).setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setProgress(if (bounded) 100 else 0, downloadPercent(frame.downloaded, frame.total), !bounded)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, applicationContext.getString(R.string.model_download_cancel),
                ModelDownloadCancelActivity.pendingIntent(applicationContext, id))
            .build()
        return ForegroundInfo(NOTIFICATION_ID_BASE + ((id.hashCode() and Int.MAX_VALUE) % NOTIFICATION_ID_RANGE),
            notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
    }

    private fun displayName(spec: ModelDownloadSpec): String = when (spec.type) {
        ModelDownloadType.TESSERACT_ARABIC -> applicationContext.getString(R.string.settings_ocr_chip_tesseract_arabic)
        ModelDownloadType.ML_KIT_TRANSLATION -> "Google ML Kit: ${spec.variant.replace(':', '→')}"
        ModelDownloadType.LLM -> LlmModelKind.valueOf(spec.variant).displayName
        ModelDownloadType.PADDLE -> applicationContext.getString(PaddleModelVersion.valueOf(spec.variant).displayNameRes)
        ModelDownloadType.MANGA_OCR -> applicationContext.getString(R.string.settings_manga_ocr_model_name)
        ModelDownloadType.ORIENTATION -> applicationContext.getString(R.string.settings_orientation_model_name)
    }

    companion object {
        const val KEY_SPECS = "model_download_specs"
        const val KEY_STATUS = "model_download_status"
        const val KEY_ACTIVE = "model_download_active"
        const val KEY_ERROR = "model_download_error"
        const val KEY_FILE = "model_download_file"
        const val KEY_DOWNLOADED = "model_download_downloaded"
        const val KEY_TOTAL = "model_download_total"
        const val KEY_CURRENT_SPEC = "model_download_current_spec"
        const val KEY_BATCH_INDEX = "model_download_batch_index"
        const val KEY_BATCH_COUNT = "model_download_batch_count"
        const val KEY_OWNER_PRESET_ID = "model_download_owner_preset_id"
        const val KEY_FINISHED_AT = "model_download_finished_at"

        private const val NOTIFICATION_CHANNEL_ID = "model_downloads_visible_v2"
        private const val NOTIFICATION_ID_BASE = 2002
        private const val NOTIFICATION_ID_RANGE = 100_000
        private const val PROGRESS_UPDATE_INTERVAL_MS = 750L
    }
}

// WorkManager limits Data to 10 KiB. The terminal record includes the cause twice
// (localized status and raw error). Modified UTF-8 needs up to 3 bytes per UTF-16
// code unit, so leave about 4 KiB for the file name, component keys and progress.
internal fun modelFailureDetail(message: String): String {
    val limit = 1024
    if (message.length <= limit) return message
    val end = if (message[limit - 2].isHighSurrogate()) limit - 2 else limit - 1
    return message.substring(0, end) + "…"
}

internal fun downloadPercent(downloaded: Long, total: Long): Int = when {
    total <= 0 || downloaded <= 0 -> 0
    downloaded >= total -> 100
    else -> (100.0 * downloaded / total).toInt().coerceAtMost(99)
}

internal data class ModelTransferFrame(
    val spec: ModelDownloadSpec? = null, val index: Int = 0, val count: Int = 0, val file: String = "",
    val downloaded: Long = 0L, val total: Long = -1L, val status: String = "", val active: Boolean = true,
)

/** Serialize the WorkManager row and its notification; a new file or restarted transfer is immediately visible. */
internal class ModelTransferProgress {
    private val changes = Mutex()
    @Volatile var current = ModelTransferFrame()
        private set
    private var lastSentAt: Long? = null

    suspend fun offer(frame: ModelTransferFrame, now: Long, force: Boolean, publish: suspend (ModelTransferFrame) -> Unit) {
        changes.withLock {
            val previous = current
            if (!previous.active || frame.index < previous.index) return
            current = frame
            val sent = lastSentAt
            val boundary = previous.index != frame.index || previous.file != frame.file || previous.active != frame.active ||
                (previous.total <= 0) != (frame.total <= 0) || frame.downloaded < previous.downloaded
            if (!force && !boundary && sent != null && now - sent < 750L) return
            publish(frame)
            lastSentAt = now
        }
    }
}
