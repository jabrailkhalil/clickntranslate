// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.data

import android.content.Context
import android.graphics.Typeface
import android.net.Uri
import android.provider.OpenableColumns
import android.util.AtomicFile
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.InputStream
import java.io.FileOutputStream
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import dev.clickn.translate.util.readChunk
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import timber.log.Timber

internal data class StagedOverlayFont(
    val entry: OverlayFontEntry,
    val file: File,
)

internal data class OverlayFontCommit(
    val entry: OverlayFontEntry,
    val target: File,
    val backup: File?,
    val modified: Boolean,
)

@Singleton
class OverlayFontManager @Inject constructor(
    @ApplicationContext private val context: Context,
    private val settingsRepository: SettingsRepository
) {
    private val mutationMutex = Mutex()

    internal suspend fun <T> withImportMutationLock(action: suspend () -> T): T {
        settingsRepository.awaitImportRecovery()
        return mutationMutex.withLock {
            // A call may have queued while the preceding import failed and closed its gate.
            settingsRepository.awaitImportRecovery()
            action()
        }
    }

    private val fontDir: File
        get() = File(context.filesDir, OverlayFontPolicy.FONT_DIR_NAME)

    @Volatile private var cachedFileName: String? = null
    @Volatile private var cachedTypeface: Typeface? = null

    suspend fun importFont(uri: Uri): OverlayFontImportResult = withImportMutationLock { importFontLocked(uri) }

    private suspend fun importFontLocked(uri: Uri): OverlayFontImportResult = withContext(Dispatchers.IO) {
        val displayName = OverlayFontPolicy.sanitizeDisplayName(queryDisplayName(uri) ?: uri.lastPathSegment)
        OverlayFontPolicy.validateCandidate(displayName, byteCount = 1L)?.let {
            return@withContext OverlayFontImportResult.Failure(it)
        }

        val dir = fontDir
        if (!dir.exists() && !dir.mkdirs()) {
            return@withContext OverlayFontImportResult.Failure(OverlayFontImportError.COPY_FAILED)
        }

        val tmp = File(dir, "import-${System.nanoTime()}.tmp")
        val digest = MessageDigest.getInstance("SHA-256")
        var bytes = 0L

        val copyError = runCatching {
            context.contentResolver.openInputStream(uri)?.use { input ->
                tmp.outputStream().use { output ->
                    val buffer = ByteArray(8 * 1024)
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val read = input.readChunk(buffer)
                        if (read < 0) break
                        bytes += read
                        if (bytes > OverlayFontPolicy.MAX_FONT_BYTES) {
                            return@withContext failAndDelete(tmp, OverlayFontImportError.TOO_LARGE)
                        }
                        digest.update(buffer, 0, read)
                        output.write(buffer, 0, read)
                    }
                }
            } ?: return@withContext failAndDelete(tmp, OverlayFontImportError.UNREADABLE)
        }.exceptionOrNull()

        if (copyError is CancellationException) {
            tmp.delete()
            throw copyError
        }
        if (copyError != null) {
            Timber.w(copyError, "Failed to import overlay font")
            return@withContext failAndDelete(tmp, OverlayFontImportError.UNREADABLE)
        }

        OverlayFontPolicy.validateCandidate(displayName, bytes)?.let {
            return@withContext failAndDelete(tmp, it)
        }

        if (!canLoadTypeface(tmp)) {
            return@withContext failAndDelete(tmp, OverlayFontImportError.INVALID_FONT)
        }

        val targetName = OverlayFontPolicy.storedFileNameForSha256(digest.digest().toHexString())
        val target = File(dir, targetName)
        val installed = runCatching {
            publishAtomicFont(tmp, target)
            tmp.delete()
        }.isSuccess

        if (!installed) {
            return@withContext failAndDelete(tmp, OverlayFontImportError.COPY_FAILED)
        }

        settingsRepository.update {
            it.copy(
                overlayFontFileName = targetName,
                overlayFontDisplayName = displayName,
                overlayFonts = OverlayFontPolicy.upsertImportedFont(
                    it.overlayFonts,
                    targetName,
                    displayName
                )
            )
        }
        invalidateCache()

        OverlayFontImportResult.Success(
            fileName = targetName,
            displayName = displayName
        )
    }

    suspend fun resetFont() = withImportMutationLock { resetFontLocked() }

    private suspend fun resetFontLocked() = withContext(Dispatchers.IO) {
        val current = settingsRepository.get()
        val retainedFonts = OverlayFontPolicy.upsertImportedFont(
            current.overlayFonts,
            current.overlayFontFileName,
            current.overlayFontDisplayName
        )
        settingsRepository.update {
            it.copy(
                overlayFontFileName = "",
                overlayFontDisplayName = "",
                overlayFonts = retainedFonts
            )
        }
        invalidateCache()
    }

    suspend fun selectFont(fileName: String, displayName: String): Boolean =
        withImportMutationLock { selectFontLocked(fileName, displayName) }

    private suspend fun selectFontLocked(fileName: String, displayName: String): Boolean = withContext(Dispatchers.IO) {
        val normalized = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: return@withContext false
        val cleanDisplayName = OverlayFontPolicy.sanitizeDisplayName(displayName)
        val file = File(fontDir, normalized)
        if (!file.isFile || !canLoadTypeface(file)) {
            return@withContext false
        }
        settingsRepository.update {
            it.copy(
                overlayFontFileName = normalized,
                overlayFontDisplayName = cleanDisplayName,
                overlayFonts = OverlayFontPolicy.upsertImportedFont(
                    it.overlayFonts,
                    normalized,
                    cleanDisplayName
                )
            )
        }
        invalidateCache()
        true
    }

    suspend fun deleteFont(fileName: String): Boolean = withImportMutationLock { deleteFontLocked(fileName) }

    private suspend fun deleteFontLocked(fileName: String): Boolean = withContext(Dispatchers.IO) {
        val normalized = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: return@withContext false
        val current = settingsRepository.get()
        val nextFonts = OverlayFontPolicy.removeImportedFont(current.overlayFonts, normalized)
        val wasSelected = current.overlayFontFileName == normalized
        val file = File(fontDir, normalized)
        val fileDeleted = !file.exists() || runCatching { file.delete() }
            .onFailure { Timber.w(it, "Failed to delete overlay font: %s", normalized) }
            .getOrDefault(false)
        if (!fileDeleted) return@withContext false

        settingsRepository.update {
            it.copy(
                overlayFontFileName = if (wasSelected) "" else it.overlayFontFileName,
                overlayFontDisplayName = if (wasSelected) "" else it.overlayFontDisplayName,
                overlayFonts = nextFonts
            )
        }
        invalidateCache()
        true
    }

    @Synchronized
    fun typefaceFor(settings: Settings): Typeface? = typefaceFor(settings.overlayFontFileName)

    @Synchronized
    fun typefaceFor(fileName: String): Typeface? {
        if (!settingsRepository.isImportRecoveryReady()) return null
        val normalized = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: run {
            invalidateCache()
            return null
        }
        cachedTypeface?.let { cached ->
            if (cachedFileName == normalized) return cached
        }

        val file = File(fontDir, normalized)
        if (!file.isFile) {
            invalidateCache()
            return null
        }

        val typeface = runCatching { Typeface.Builder(file).build() }.getOrNull()
        if (typeface == null) {
            Timber.w("Overlay font file exists but cannot be loaded: %s", normalized)
            invalidateCache()
            return null
        }

        cachedFileName = normalized
        cachedTypeface = typeface
        return typeface
    }

    internal fun transferFileFor(fileName: String): File? {
        if (!settingsRepository.isImportRecoveryReady()) return null
        val normalized = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: return null
        return File(fontDir, normalized).takeIf { it.isFile }
    }

    internal fun existingFontEntries(fonts: List<OverlayFontEntry>): List<OverlayFontEntry> =
        OverlayFontPolicy.normalizeImportedFonts(fonts).filter { entry ->
            val file = File(fontDir, entry.fileName)
            file.isFile && canLoadTypeface(file)
        }

    internal fun installTransferredFont(
        font: SettingsBundleFont,
        input: InputStream,
    ): OverlayFontEntry {
        val stagingDir = File(context.cacheDir, "settings-font-${System.nanoTime()}")
        require(stagingDir.mkdirs()) { "Could not create the font staging directory." }
        return try {
            val staged = stageTransferredFont(font, input, stagingDir)
            val commit = commitTransferredFont(staged)
            finishTransferredFont(commit)
            commit.entry
        } finally {
            stagingDir.deleteRecursively()
        }
    }

    internal fun stageTransferredFont(
        font: SettingsBundleFont,
        input: InputStream,
        stagingDir: File,
    ): StagedOverlayFont {
        val normalizedFileName = requireNotNull(
            OverlayFontPolicy.normalizeStoredFileName(font.fileName),
        ) { "Transferred font has an invalid file name." }
        val displayName = OverlayFontPolicy.sanitizeDisplayName(font.displayName)
        require(font.byteCount in 1..OverlayFontPolicy.MAX_FONT_BYTES) {
            "Transferred font has an invalid size."
        }
        require(stagingDir.isDirectory || stagingDir.mkdirs()) {
            "Could not create the font staging directory."
        }
        val tmp = File(stagingDir, "font-${System.nanoTime()}.tmp")
        val digest = MessageDigest.getInstance("SHA-256")
        var byteCount = 0L
        try {
            tmp.outputStream().buffered().use { output ->
                val buffer = ByteArray(8 * 1024)
                while (true) {
                    val count = input.readChunk(buffer)
                    if (count < 0) break
                    byteCount += count
                    require(byteCount <= OverlayFontPolicy.MAX_FONT_BYTES) {
                        "Transferred font is too large."
                    }
                    digest.update(buffer, 0, count)
                    output.write(buffer, 0, count)
                }
            }
            require(byteCount == font.byteCount) { "Transferred font size does not match its manifest." }
            require(OverlayFontPolicy.storedFileNameForSha256(digest.digest().toHexString()) == normalizedFileName) {
                "Transferred font checksum does not match its file name."
            }
            require(canLoadTypeface(tmp)) { "Transferred font cannot be loaded." }
            FileOutputStream(tmp, true).use { it.fd.sync() }
            SettingsImportJournal.syncDirectory(stagingDir)
            return StagedOverlayFont(
                entry = OverlayFontEntry(normalizedFileName, displayName),
                file = tmp,
            )
        } catch (error: Throwable) {
            runCatching { tmp.delete() }
            throw error
        }
    }

    internal fun commitTransferredFont(
        staged: StagedOverlayFont,
        beforePublish: ((ImportFontChange) -> Unit)? = null,
        afterPublish: ((String) -> Unit)? = null,
    ): OverlayFontCommit {
        val dir = fontDir
        require(dir.exists() || dir.mkdirs()) { "Could not create the font directory." }
        val target = File(dir, staged.entry.fileName)
        SettingsImportJournal.ensureNoLinks(dir)
        SettingsImportJournal.ensureNoLinks(target)
        restoreAtomicFontIfNeeded(target)
        val afterHash = fontSha256(staged.file)
        if (target.isFile && fontSha256(target) == afterHash && canLoadTypeface(target)) {
            return OverlayFontCommit(staged.entry, target, backup = null, modified = false)
        }

        val backup = target.takeIf(File::exists)?.let { existing ->
            File(staged.file.parentFile, "backup-${staged.entry.fileName}").also { backupFile ->
                SettingsImportJournal.copyAndSync(existing, backupFile)
            }
        }
        return try {
            // Intent and original bytes are durable before AtomicFile can rename the target.
            beforePublish?.invoke(ImportFontChange(staged.entry.fileName, backup?.name,
                backup?.let(::fontSha256), afterHash))
            publishAtomicFont(staged.file, target)
            afterPublish?.invoke(staged.entry.fileName)
            require(canLoadTypeface(target)) { "Committed font cannot be loaded." }
            invalidateCache()
            OverlayFontCommit(staged.entry, target, backup, modified = true)
        } catch (error: Throwable) {
            if (backup?.isFile == true) {
                runCatching {
                    publishAtomicFont(backup, target)
                    backup.delete()
                }.exceptionOrNull()?.let(error::addSuppressed)
            } else {
                runCatching { target.delete() }
            }
            invalidateCache()
            throw error
        }
    }

    internal fun rollbackTransferredFont(commit: OverlayFontCommit) {
        if (!commit.modified) return
        if (commit.backup?.isFile == true) {
            publishAtomicFont(commit.backup, commit.target)
            commit.backup.delete()
        } else {
            require(!commit.target.exists() || commit.target.delete()) {
                "Could not roll back imported font ${commit.entry.displayName}."
            }
        }
        invalidateCache()
    }

    internal fun finishTransferredFont(commit: OverlayFontCommit) {
        runCatching { commit.backup?.delete() }
        invalidateCache()
    }

    /** Startup-only bypass; the gate prevents any public font operation until this finishes. */
    internal fun recoverTransferredFont(change: ImportFontChange, staging: File, referenced: Set<String>) {
        require(OverlayFontPolicy.normalizeStoredFileName(change.fileName) == change.fileName)
        val target = File(fontDir, change.fileName)
        SettingsImportJournal.ensureNoLinks(fontDir)
        SettingsImportJournal.ensureNoLinks(target)
        restoreAtomicFontIfNeeded(target)
        val currentHash = target.takeIf(File::isFile)?.let(::fontSha256)
        if (currentHash != null && currentHash == change.beforeSha256) return
        // Published targets use CAS. Before publication was recorded, the import held the
        // font mutex: an API26 interrupted first AtomicFile write may still be partial.
        if (change.published && currentHash != change.afterSha256) return
        if (change.backupName == null) {
            if (change.referencedBefore || change.fileName !in referenced) {
                AtomicFile(target).delete()
                check(!target.exists()) { "Could not roll back imported font." }
                SettingsImportJournal.syncDirectory(fontDir)
            }
        } else {
            require(change.backupName == "backup-${change.fileName}")
            val backup = File(staging, change.backupName)
            check(backup.canonicalFile.parentFile == staging.canonicalFile)
            SettingsImportJournal.ensureNoLinks(backup)
            check(backup.isFile && fontSha256(backup) == change.beforeSha256) { "Original imported font backup is unavailable." }
            publishAtomicFont(backup, target)
        }
        invalidateCache()
    }

    private fun restoreAtomicFontIfNeeded(target: File) {
        listOf(target, File(target.path + ".bak"), File(target.path + ".new"))
            .forEach { SettingsImportJournal.ensureNoLinks(it) }
        val atomic = AtomicFile(target)
        if (target.exists() || File(target.path + ".bak").exists()) atomic.openRead().use { }
    }

    private fun publishAtomicFont(source: File, target: File) {
        listOf(target, File(target.path + ".bak"), File(target.path + ".new"))
            .forEach { SettingsImportJournal.ensureNoLinks(it) }
        val atomic = AtomicFile(target)
        val output = atomic.startWrite()
        var published = false
        try {
            source.inputStream().use { it.copyTo(output) }
            output.fd.sync()
            atomic.finishWrite(output)
            published = true
            SettingsImportJournal.syncDirectory(checkNotNull(target.parentFile))
        } catch (error: Throwable) {
            // On API26 failWrite can remove the sole base file after finishWrite has already
            // published it. A directory-sync failure must not destroy that committed font.
            if (!published) atomic.failWrite(output)
            throw error
        }
    }

    private fun fontSha256(file: File): String = file.inputStream().use { source ->
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(8 * 1024)
        while (true) {
            val size = source.read(buffer)
            if (size < 0) break
            digest.update(buffer, 0, size)
        }
        digest.digest().toHexString()
    }

    private fun queryDisplayName(uri: Uri): String? {
        return runCatching {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { cursor ->
                    if (!cursor.moveToFirst()) return@use null
                    val idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    if (idx >= 0) cursor.getString(idx) else null
                }
        }.getOrNull()
    }

    private fun canLoadTypeface(file: File): Boolean =
        runCatching { Typeface.Builder(file).build() != null }.getOrDefault(false)

    private fun failAndDelete(file: File, error: OverlayFontImportError): OverlayFontImportResult.Failure {
        runCatching { file.delete() }
        return OverlayFontImportResult.Failure(error)
    }

    private fun invalidateCache() {
        cachedFileName = null
        cachedTypeface = null
    }

    private fun ByteArray.toHexString(): String =
        joinToString(separator = "") { "%02x".format(it) }
}
