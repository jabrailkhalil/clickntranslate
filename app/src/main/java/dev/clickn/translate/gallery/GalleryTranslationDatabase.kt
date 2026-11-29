package dev.clickn.translate.gallery

import androidx.room.*
import kotlinx.coroutines.flow.Flow

@Entity(tableName = "gallery_translation_tasks")
data class GalleryTranslationTaskEntity(
    @PrimaryKey val id: String,
    val createdAtMs: Long,
    // First processing start, or admission of the latest explicit retry; not cumulative active time.
    val startedAtMs: Long? = null,
    val finishedAtMs: Long? = null,
    val status: GalleryTaskStatus = GalleryTaskStatus.QUEUED,
    val sourceLang: String,
    val targetLang: String,
    val ocrEngine: String,
    val translatorEngine: String,
    val presetName: String,
    val settingsSnapshotJson: String,
    val scopePackage: String = "",
    val scopeLabel: String = "",
    val totalCount: Int,
    val completedCount: Int = 0,
    val successCount: Int = 0,
    val failedCount: Int = 0,
    val currentItemName: String = "",
    val lastError: String = "",
)

@Entity(
    tableName = "gallery_translation_items",
    foreignKeys = [
        ForeignKey(
            entity = GalleryTranslationTaskEntity::class,
            parentColumns = ["id"],
            childColumns = ["taskId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [
        Index(value = ["taskId", "position"], unique = true),
        Index(value = ["taskId", "status"]),
        Index(value = ["sourceUri"]),
    ],
)
data class GalleryTranslationItemEntity(
    @PrimaryKey val id: String,
    val taskId: String,
    val position: Int,
    val sourceUri: String,
    val localPath: String = "",
    val displayName: String,
    val status: GalleryItemStatus = GalleryItemStatus.QUEUED,
    val attemptCount: Int = 0,
    val originalWidth: Int = 0,
    val originalHeight: Int = 0,
    val processedWidth: Int = 0,
    val processedHeight: Int = 0,
    val sourceText: String = "",
    val translatedText: String = "",
    val segmentsJson: String = "[]",
    val errorMessage: String = "",
    val updatedAtMs: Long,
)

data class GalleryProgressRow(
    val total: Int,
    val succeeded: Int,
    val failed: Int,
    val canceled: Int = 0,
    val partial: Int = 0,
) {
    fun snapshot() = GalleryTaskProgress(total, succeeded, failed, canceled, partial)
}


private const val TASK = "gallery_translation_tasks"
private const val ITEM = "gallery_translation_items"
private const val ACTIVE = "status IN ('QUEUED', 'RUNNING', 'WAITING_RETRY')"
private const val ENDED = "status IN ('PARTIAL', 'FAILED', 'SUCCEEDED')"
private const val OWNED = "taskId IN (SELECT id FROM $TASK WHERE $ACTIVE)"
private const val FINAL_OWNER = "taskId IN (SELECT id FROM $TASK WHERE $ENDED)"
private const val REVISION = "updatedAtMs = MAX(:now, updatedAtMs + 1)"
private const val CLAIM = "id = :itemId AND updatedAtMs = :expectedVersion AND status = 'RUNNING' AND $OWNED"
private const val RETRY = "status = 'QUEUED', attemptCount = 0, errorMessage = '', $REVISION"
private const val TASK_BY_ID = "SELECT * FROM $TASK WHERE id = :taskId"
private const val TASKS_NEWEST = "SELECT * FROM $TASK ORDER BY createdAtMs DESC"
private const val TASK_IMAGES = "SELECT * FROM $ITEM WHERE taskId = :taskId ORDER BY position ASC"
private const val IMAGE_BY_ID = "SELECT * FROM $ITEM WHERE id = :itemId"

@Dao
interface GalleryTranslationDao {
    @Query("""$TASK_BY_ID""")
    fun observeTask(taskId: String): Flow<GalleryTranslationTaskEntity?>

    @Query("""$TASK_BY_ID""")
    suspend fun getTask(taskId: String): GalleryTranslationTaskEntity?

    @Query("""$TASKS_NEWEST""")
    fun observeTasks(): Flow<List<GalleryTranslationTaskEntity>>

    @Query("""$TASKS_NEWEST LIMIT 1""")
    fun observeLatestTask(): Flow<GalleryTranslationTaskEntity?>

    @Query("""SELECT * FROM $TASK ORDER BY ($ACTIVE) DESC, createdAtMs DESC LIMIT 1""")
    fun observeFeaturedTask(): Flow<GalleryTranslationTaskEntity?>

    @Query("""$TASK_IMAGES""")
    suspend fun getItems(taskId: String): List<GalleryTranslationItemEntity>

    @Query("""$TASK_IMAGES""")
    fun observeItems(taskId: String): Flow<List<GalleryTranslationItemEntity>>

    @Query("""$IMAGE_BY_ID""")
    suspend fun getItem(itemId: String): GalleryTranslationItemEntity?

    @Query("""$IMAGE_BY_ID""")
    fun observeItem(itemId: String): Flow<GalleryTranslationItemEntity?>

    @Query("""SELECT * FROM $ITEM WHERE status = 'QUEUED' AND taskId = :taskId ORDER BY position LIMIT 1""")
    suspend fun nextPendingItem(taskId: String): GalleryTranslationItemEntity?

    @Query("""SELECT COUNT(1) FROM $ITEM WHERE sourceUri = :sourceUri""")
    suspend fun countSourceUriReferences(sourceUri: String): Int

    @Query("""SELECT taskId, localPath FROM $ITEM WHERE length(localPath) > 0 UNION ALL SELECT id AS taskId, '' AS localPath FROM $TASK""")
    suspend fun privateInputReferences(): List<GalleryPrivateInputReference>

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertTask(task: GalleryTranslationTaskEntity)

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertItems(items: List<GalleryTranslationItemEntity>)

    @Transaction
    suspend fun insertTaskWithItems(
        task: GalleryTranslationTaskEntity,
        items: List<GalleryTranslationItemEntity>,
    ) {
        require(items.all { it.taskId == task.id }) { "Gallery images must belong to their imported task." }
        insertTask(task)
        if (items.isNotEmpty()) insertItems(items)
    }

    @Query("""DELETE FROM $TASK WHERE id = :taskId""")
    suspend fun deleteTask(taskId: String)

    @Query("""UPDATE $TASK SET finishedAtMs = NULL, lastError = '', startedAtMs = IFNULL(startedAtMs, :now), status = :status WHERE $ACTIVE AND id = :taskId""")
    suspend fun markTaskRunning(taskId: String, status: GalleryTaskStatus, now: Long): Int

    @Query("""UPDATE $TASK SET lastError = :lastError, currentItemName = '', status = 'WAITING_RETRY' WHERE $ACTIVE AND id = :taskId""")
    suspend fun markTaskWaitingRetry(taskId: String, lastError: String)

    @Query("""UPDATE $TASK SET finishedAtMs = :finishedAtMs, status = :status, lastError = :lastError, currentItemName = '' WHERE id = :taskId AND status <> 'CANCELED'""")
    suspend fun finishTask(
        taskId: String,
        status: GalleryTaskStatus,
        finishedAtMs: Long,
        lastError: String,
    ): Int

    @Query("""UPDATE $TASK SET currentItemName = '', status = 'CANCELED', finishedAtMs = MAX(:now, IFNULL(finishedAtMs, 0) + 1) WHERE id = :taskId""")
    suspend fun cancelTask(taskId: String, now: Long)

    @Query("""UPDATE $ITEM SET $REVISION, status = 'CANCELED' WHERE status IN ('RUNNING', 'QUEUED') AND taskId = :taskId""")
    suspend fun cancelPendingItems(taskId: String, now: Long)

    @Transaction
    suspend fun cancelTaskAndItems(taskId: String, now: Long) {
        cancelPendingItems(taskId, now)
        cancelTask(taskId, now)
    }

    @Query("""UPDATE $ITEM SET $REVISION, status = 'QUEUED' WHERE status = 'RUNNING' AND taskId = :taskId AND $OWNED""")
    suspend fun resetInterruptedItems(taskId: String, now: Long)

    @Query("""UPDATE $ITEM SET errorMessage = '', attemptCount = attemptCount + 1, $REVISION, status = 'RUNNING'
        WHERE updatedAtMs = :expectedVersion AND id = :itemId AND taskId = :taskId AND status = 'QUEUED' AND $OWNED""")
    suspend fun markItemRunning(itemId: String, taskId: String, expectedVersion: Long, now: Long): Int

    @Query("""UPDATE $TASK SET currentItemName = :displayName WHERE $ACTIVE AND id = :taskId""")
    suspend fun updateCurrentItem(taskId: String, displayName: String)

    @Transaction
    suspend fun claimItem(item: GalleryTranslationItemEntity, now: Long): GalleryTranslationItemEntity? {
        val updated = markItemRunning(item.id, item.taskId, item.updatedAtMs, now)
        if (updated == 0) return null
        val claimed = getItem(item.id) ?: error("Gallery item disappeared during claim")
        updateCurrentItem(claimed.taskId, claimed.displayName)
        return claimed
    }

    @Query("""UPDATE $ITEM SET $REVISION, status = :status, errorMessage = '',
        segmentsJson = :segmentsJson, sourceText = :sourceText, translatedText = :translatedText,
        processedWidth = :processedWidth, processedHeight = :processedHeight,
        originalWidth = :originalWidth, originalHeight = :originalHeight WHERE $CLAIM""")
    suspend fun completeItem(
        itemId: String,
        expectedVersion: Long,
        originalWidth: Int,
        originalHeight: Int,
        processedWidth: Int,
        processedHeight: Int,
        sourceText: String,
        translatedText: String,
        segmentsJson: String,
        now: Long,
        status: GalleryItemStatus = GalleryItemStatus.SUCCEEDED,
    ): Int

    @Transaction
    suspend fun publishResult(
        itemId: String, expectedVersion: Long, originalWidth: Int, originalHeight: Int,
        processedWidth: Int, processedHeight: Int, sourceText: String, translatedText: String,
        segmentsJson: String, now: Long, status: GalleryItemStatus,
    ): GalleryTranslationItemEntity? {
        val changed = completeItem(itemId, expectedVersion, originalWidth, originalHeight, processedWidth, processedHeight,
            sourceText, translatedText, segmentsJson, now, status)
        return if (changed == 1) getItem(itemId) else null
    }

    @Query("""UPDATE $ITEM SET $REVISION, status = :status, errorMessage = :message WHERE $CLAIM""")
    suspend fun markItemFailed(
        itemId: String,
        expectedVersion: Long,
        status: GalleryItemStatus,
        message: String,
        now: Long,
    ): Int

    @Query("""SELECT COUNT(*) AS total, COUNT(CASE WHEN status = 'SUCCEEDED' THEN 1 END) AS succeeded,
        COUNT(CASE WHEN status = 'CANCELED' THEN 1 END) AS canceled,
        COUNT(CASE WHEN status = 'FAILED' THEN 1 END) AS failed,
        COUNT(CASE WHEN status = 'FAILED' AND length(translatedText) > 0 THEN 1 END) AS partial
        FROM $ITEM WHERE taskId = :taskId""")
    suspend fun progress(taskId: String): GalleryProgressRow

    @Query("""UPDATE $TASK SET totalCount = :total, successCount = :succeeded, failedCount = :failed,
        completedCount = :completed, lastError = CASE status WHEN 'CANCELED' THEN lastError ELSE :lastError END WHERE id = :taskId""")
    suspend fun updateProgress(
        taskId: String,
        total: Int,
        completed: Int,
        succeeded: Int,
        failed: Int,
        lastError: String,
    )

    @Transaction
    suspend fun refreshTaskProgress(taskId: String, lastError: String): GalleryTaskProgress {
        return progress(taskId).snapshot().also { totals ->
            updateProgress(taskId, totals.total, totals.completed, totals.succeeded, totals.failed, lastError)
        }
    }

    @Transaction
    suspend fun finishIfComplete(taskId: String, lastError: String, now: Long): Boolean {
        if (getTask(taskId)?.status?.canRun != true) return false
        val counts = refreshTaskProgress(taskId, lastError)
        val terminal = GalleryTranslationWorkPolicy.terminalStatus(counts, false)
        return !terminal.canRun && finishTask(taskId, terminal, now, lastError) > 0
    }

    @Query("""UPDATE $ITEM SET $RETRY WHERE status = 'FAILED' AND taskId = :taskId""")
    suspend fun resetFailedItems(taskId: String, now: Long): Int

    @Query("""UPDATE $ITEM SET $RETRY WHERE updatedAtMs = :expectedVersion AND id = :itemId AND status = 'FAILED' AND taskId = :taskId""")
    suspend fun resetFailedItemIfUnchanged(taskId: String, itemId: String, expectedVersion: Long, now: Long): Int

    @Query("""UPDATE $TASK SET currentItemName = '', lastError = '', finishedAtMs = NULL, startedAtMs = :now, status = 'QUEUED' WHERE id = :taskId""")
    suspend fun beginRetryInterval(taskId: String, now: Long)

    @Transaction
    suspend fun resetTaskForRetry(taskId: String, now: Long) {
        beginRetryInterval(taskId, now)
        refreshTaskProgress(taskId, "")
    }

    @Transaction
    suspend fun resetFailedTask(taskId: String, now: Long): Int {
        val reset = resetFailedItems(taskId, now)
        if (reset != 0) resetTaskForRetry(taskId, now)
        return reset
    }

    @Query("""UPDATE $ITEM SET $REVISION, status = 'FAILED', errorMessage = :message WHERE status IN ('RUNNING', 'QUEUED')
        AND taskId = :taskId AND taskId IN (SELECT id FROM $TASK WHERE status <> 'CANCELED')""")
    suspend fun failPendingConfiguration(taskId: String, message: String, now: Long)

    @Query("""SELECT id, updatedAtMs AS version FROM $ITEM WHERE taskId = :taskId AND status = 'FAILED' ORDER BY position""")
    suspend fun retryableRows(taskId: String): List<GalleryRetryItem>

    @Transaction
    suspend fun failedRetrySelection(taskId: String): GalleryRetrySelection? {
        val task = getTask(taskId)?.takeIf { it.status.canRetryFailures } ?: return null
        val stamp = task.finishedAtMs ?: return null
        val failures = retryableRows(taskId)
        return if (failures.isEmpty()) null else GalleryRetrySelection(task.status, stamp, failures)
    }

    @Transaction
    suspend fun resetSelectedFailures(taskId: String, selection: GalleryRetrySelection, now: Long): Int {
        val owner = getTask(taskId) ?: return 0
        if (!owner.status.canRetryFailures || owner.status != selection.taskStatus || owner.finishedAtMs != selection.finishedAtMs) return 0
        val admitted = selection.items.sumOf { item -> resetFailedItemIfUnchanged(taskId, item.id, item.version, now) }
        if (admitted != 0) resetTaskForRetry(taskId, now)
        return admitted
    }

    @Query("""SELECT * FROM $ITEM WHERE id > :afterId AND status = 'SUCCEEDED' AND $FINAL_OWNER ORDER BY id LIMIT 32""")
    suspend fun legacyCompletedResults(afterId: String): List<GalleryTranslationItemEntity>

    @Query("""UPDATE $ITEM SET $REVISION, status = 'FAILED', errorMessage = :message
        WHERE updatedAtMs = :expectedVersion AND id = :itemId AND status = 'SUCCEEDED' AND $FINAL_OWNER""")
    suspend fun reclassifyIncompleteResult(itemId: String, expectedVersion: Long, message: String, now: Long): Int

    @Query("""UPDATE $TASK SET lastError = :message, status = :status, successCount = :succeeded,
        failedCount = :failed, completedCount = :completed, totalCount = :total WHERE $ENDED AND id = :taskId""")
    suspend fun repairTerminalSummary(taskId: String, status: GalleryTaskStatus, total: Int,
        completed: Int, succeeded: Int, failed: Int, message: String)

    @Transaction
    suspend fun repairIncompleteResult(item: GalleryTranslationItemEntity, message: String, now: Long): Boolean {
        val changed = reclassifyIncompleteResult(item.id, item.updatedAtMs, message, now)
        if (changed == 0) return false
        val tally = progress(item.taskId).snapshot()
        val state = GalleryTranslationWorkPolicy.terminalStatus(tally, false)
        repairTerminalSummary(item.taskId, state, tally.total, tally.completed, tally.succeeded, tally.failed, message)
        return true
    }

}

class GalleryTranslationTypeConverters {
    private val tasks = GalleryTaskStatus.entries.associateBy { it.name }
    private val items = GalleryItemStatus.entries.associateBy { it.name }

    @TypeConverter fun fromTaskStatus(value: GalleryTaskStatus) = value.name
    @TypeConverter fun toTaskStatus(value: String) = tasks[value] ?: GalleryTaskStatus.FAILED
    @TypeConverter fun fromItemStatus(value: GalleryItemStatus) = value.name
    @TypeConverter fun toItemStatus(value: String) = items[value] ?: GalleryItemStatus.FAILED
}

@Database(entities = [GalleryTranslationTaskEntity::class, GalleryTranslationItemEntity::class], version = 1, exportSchema = false)
@TypeConverters(GalleryTranslationTypeConverters::class)
abstract class GalleryTranslationDatabase : RoomDatabase() {
    abstract fun galleryTranslationDao(): GalleryTranslationDao
}
