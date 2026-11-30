package dev.clickn.translate.data

import android.content.Context
import android.graphics.Typeface
import android.net.Uri
import android.provider.OpenableColumns
import android.util.AtomicFile
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.util.lowercaseHex
import dev.clickn.translate.util.readChunk
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber

internal fun OverlayTextStyle.resolveTypeface(base: Typeface?): Typeface {
    val style = when {
        bold && italic -> Typeface.BOLD_ITALIC
        bold -> Typeface.BOLD
        italic -> Typeface.ITALIC
        else -> Typeface.NORMAL
    }
    return Typeface.create(base ?: Typeface.DEFAULT, style)
}

internal data class StagedOverlayFont(val entry: OverlayFontEntry, val file: File)
internal data class OverlayFontCommit(val entry: OverlayFontEntry, val target: File, val backup: File?, val modified: Boolean)

private class InvalidImport(val reason: OverlayFontImportError) : IllegalArgumentException(reason.name)
internal data class VerifiedFontContent(val bytes: Long, val sha256: String)

/** Disk staging and fingerprinting share a single bounded pass over the provider stream. */
internal fun copyFontContent(input: InputStream, output: OutputStream?, limit: Long, checkpoint: () -> Unit = {}): VerifiedFontContent {
    val digest = MessageDigest.getInstance("SHA-256")
    val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
    var size = 0L
    while (true) {
        checkpoint()
        val count = input.readChunk(buffer)
        if (count < 0) break
        size += count
        if (size > limit) throw InvalidImport(OverlayFontImportError.TOO_LARGE)
        digest.update(buffer, 0, count)
        output?.write(buffer, 0, count)
    }
    return VerifiedFontContent(size, digest.digest().lowercaseHex())
}

@Singleton
class OverlayFontManager @Inject constructor(
    @ApplicationContext private val context: Context,
    private val settingsRepository: SettingsRepository,
) {
    private val lock = Mutex()
    private val directory get() = File(context.filesDir, OverlayFontPolicy.FONT_DIR_NAME)
    private var lastTypeface: Pair<String, Typeface>? = null

    internal suspend fun <T> withImportMutationLock(action: suspend () -> T): T {
        settingsRepository.awaitImportRecovery()
        return lock.withLock {
            settingsRepository.awaitImportRecovery()
            action()
        }
    }

    private suspend fun <T> edit(action: suspend () -> T): T =
        withImportMutationLock { withContext(Dispatchers.IO) { action() } }

    private fun directoryReady(dir: File) = dir.isDirectory || dir.mkdirs()
    private fun load(file: File): Typeface? = if (file.isFile) runCatching { Typeface.Builder(file).build() }.getOrNull() else null
    @Synchronized private fun invalidateCache() { lastTypeface = null }

    fun typefaceFor(settings: Settings): Typeface? = typefaceFor(settings.overlayFontFileName)

    @Synchronized fun typefaceFor(fileName: String): Typeface? {
        if (!settingsRepository.isImportRecoveryReady()) return null
        val name = OverlayFontPolicy.normalizeStoredFileName(fileName)
        if (name != null && name == lastTypeface?.first) return lastTypeface?.second
        val face = name?.let { load(File(directory, it)) }
        lastTypeface = if (name != null && face != null) name to face else null
        return face
    }

    private suspend fun activate(entry: OverlayFontEntry) {
        settingsRepository.update { current ->
            current.copy(overlayFontFileName = entry.fileName, overlayFontDisplayName = entry.displayName,
                overlayFonts = OverlayFontPolicy.upsertImportedFont(current.overlayFonts, entry.fileName, entry.displayName))
        }
        invalidateCache()
    }

    private fun displayName(uri: Uri): String {
        val key = OpenableColumns.DISPLAY_NAME
        val fromProvider = runCatching {
            context.contentResolver.query(uri, arrayOf(key), null, null, null)?.use { cursor ->
                val column = cursor.getColumnIndex(key)
                if (column >= 0 && cursor.moveToFirst()) cursor.getString(column) else null
            }
        }.getOrNull()
        return OverlayFontPolicy.sanitizeDisplayName(fromProvider ?: uri.lastPathSegment)
    }

    suspend fun importFont(uri: Uri): OverlayFontImportResult = edit {
        val title = displayName(uri)
        OverlayFontPolicy.validateCandidate(title, 1)?.let { return@edit OverlayFontImportResult.Failure(it) }
        val dir = directory
        if (!directoryReady(dir)) return@edit OverlayFontImportResult.Failure(OverlayFontImportError.COPY_FAILED)
        val temp = try { File.createTempFile("font-", ".tmp", dir) }
        catch (e: java.io.IOException) { return@edit OverlayFontImportResult.Failure(OverlayFontImportError.COPY_FAILED) }
        try {
            val coroutine = currentCoroutineContext()
            val info = try {
                context.contentResolver.openInputStream(uri)?.use { stream ->
                    temp.outputStream().use { copyFontContent(stream, it, OverlayFontPolicy.MAX_FONT_BYTES, coroutine::ensureActive) }
                } ?: return@edit OverlayFontImportResult.Failure(OverlayFontImportError.UNREADABLE)
            } catch (cancel: CancellationException) { throw cancel }
            catch (invalid: InvalidImport) { return@edit OverlayFontImportResult.Failure(invalid.reason) }
            catch (e: Exception) {
                Timber.w(e, "Cannot read the selected font")
                return@edit OverlayFontImportResult.Failure(OverlayFontImportError.UNREADABLE)
            }
            OverlayFontPolicy.validateCandidate(title, info.bytes)?.let { return@edit OverlayFontImportResult.Failure(it) }
            if (load(temp) == null) return@edit OverlayFontImportResult.Failure(OverlayFontImportError.INVALID_FONT)
            val entry = OverlayFontEntry(OverlayFontPolicy.storedFileNameForSha256(info.sha256), title)
            val target = File(dir, entry.fileName)
            try { publish(temp, target) }
            catch (e: Exception) {
                Timber.w(e, "Cannot install the selected font")
                return@edit OverlayFontImportResult.Failure(OverlayFontImportError.COPY_FAILED)
            }
            activate(entry)
            OverlayFontImportResult.Success(entry.fileName, entry.displayName)
        } finally { temp.delete() }
    }

    suspend fun resetFont(): Unit = edit {
        settingsRepository.update { current ->
            current.copy(overlayFontFileName = "", overlayFontDisplayName = "", overlayFonts =
                OverlayFontPolicy.upsertImportedFont(current.overlayFonts, current.overlayFontFileName, current.overlayFontDisplayName))
        }
        invalidateCache()
    }

    suspend fun selectFont(fileName: String, displayName: String): Boolean = edit {
        val name = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: return@edit false
        if (load(File(directory, name)) == null) return@edit false
        activate(OverlayFontEntry(name, OverlayFontPolicy.sanitizeDisplayName(displayName)))
        true
    }

    suspend fun deleteFont(fileName: String): Boolean = edit {
        val name = OverlayFontPolicy.normalizeStoredFileName(fileName) ?: return@edit false
        val path = File(directory, name)
        if (path.exists() && !path.delete()) return@edit false
        settingsRepository.update { current ->
            val keepSelection = current.overlayFontFileName != name
            current.copy(overlayFontFileName = if (keepSelection) current.overlayFontFileName else "",
                overlayFontDisplayName = if (keepSelection) current.overlayFontDisplayName else "",
                overlayFonts = OverlayFontPolicy.removeImportedFont(current.overlayFonts, name))
        }
        invalidateCache()
        true
    }

    internal fun transferFileFor(fileName: String): File? {
        if (!settingsRepository.isImportRecoveryReady()) return null
        return OverlayFontPolicy.normalizeStoredFileName(fileName)?.let { File(directory, it).takeIf(File::isFile) }
    }

    internal fun existingFontEntries(fonts: List<OverlayFontEntry>): List<OverlayFontEntry> =
        OverlayFontPolicy.normalizeImportedFonts(fonts).filter { load(File(directory, it.fileName)) != null }

    internal fun installTransferredFont(font: SettingsBundleFont, input: InputStream): OverlayFontEntry {
        val temporary = java.nio.file.Files.createTempDirectory(context.cacheDir.toPath(), "settings-font-").toFile()
        try {
            val published = commitTransferredFont(stageTransferredFont(font, input, temporary))
            finishTransferredFont(published)
            return published.entry
        } finally { temporary.deleteRecursively() }
    }

    internal fun stageTransferredFont(font: SettingsBundleFont, input: InputStream, stagingDir: File): StagedOverlayFont {
        val name = requireNotNull(OverlayFontPolicy.normalizeStoredFileName(font.fileName)) { "Transferred font has an invalid file name." }
        require(font.byteCount in 1..OverlayFontPolicy.MAX_FONT_BYTES) { "Transferred font has an invalid size." }
        require(directoryReady(stagingDir)) { "Could not create the font staging directory." }
        val staged = File.createTempFile("font-", ".tmp", stagingDir)
        try {
            val result = staged.outputStream().use { output ->
                copyFontContent(input, output, font.byteCount).also { output.fd.sync() }
            }
            require(result.bytes == font.byteCount) { "Transferred font size does not match its manifest." }
            require(name == OverlayFontPolicy.storedFileNameForSha256(result.sha256)) { "Transferred font checksum does not match its file name." }
            require(load(staged) != null) { "Transferred font cannot be loaded." }
            SettingsImportJournal.syncDirectory(stagingDir)
            return StagedOverlayFont(OverlayFontEntry(name, OverlayFontPolicy.sanitizeDisplayName(font.displayName)), staged)
        } catch (failure: Throwable) {
            staged.delete()
            throw failure
        }
    }

    internal fun commitTransferredFont(staged: StagedOverlayFont, beforePublish: ((ImportFontChange) -> Unit)? = null,
                                      afterPublish: ((String) -> Unit)? = null): OverlayFontCommit {
        val name = staged.entry.fileName
        require(directoryReady(directory)) { "Could not create the font directory." }
        val target = File(directory, name)
        recoverAtomicWrite(target)
        val newHash = sha(staged.file)
        require(OverlayFontPolicy.storedFileNameForSha256(newHash) == name) { "Staged font changed before import." }
        val oldHash = if (target.isFile) sha(target) else null
        if (oldHash == newHash && load(target) != null) return OverlayFontCommit(staged.entry, target, null, modified = false)
        val backup = if (target.exists()) File(staged.file.parentFile, "backup-$name").also {
            SettingsImportJournal.copyAndSync(target, it)
        } else null
        val commit = OverlayFontCommit(staged.entry, target, backup, modified = true)
        beforePublish?.invoke(ImportFontChange(name, backup?.name, oldHash, newHash))
        try {
            publish(staged.file, target)
            afterPublish?.invoke(name)
            require(load(target) != null) { "Committed font cannot be loaded." }
        } catch (failure: Throwable) {
            runCatching { rollbackTransferredFont(commit) }.exceptionOrNull()?.let(failure::addSuppressed)
            throw failure
        }
        invalidateCache()
        return commit
    }

    internal fun rollbackTransferredFont(commit: OverlayFontCommit) {
        if (!commit.modified) return
        val backup = commit.backup
        if (backup == null) {
            check(!commit.target.exists() || commit.target.delete()) { "Could not roll back imported font ${commit.entry.displayName}." }
            SettingsImportJournal.syncDirectory(directory)
        } else {
            publish(backup, commit.target)
            backup.delete()
        }
        invalidateCache()
    }

    internal fun finishTransferredFont(commit: OverlayFontCommit) {
        commit.backup?.delete()
        invalidateCache()
    }

    internal fun recoverTransferredFont(change: ImportFontChange, staging: File, referenced: Set<String>) {
        val name = change.fileName
        require(name == OverlayFontPolicy.normalizeStoredFileName(name))
        val target = File(directory, name)
        recoverAtomicWrite(target)
        val found = target.takeIf(File::isFile)?.let(::sha)
        if (found != null && change.beforeSha256 == found) return
        // Do not overwrite a newer user edit made after an already-published import.
        if (change.published && found != change.afterSha256) return
        val backupName = change.backupName
        if (backupName != null) {
            require(backupName == "backup-$name")
            val backup = File(staging, backupName)
            SettingsImportJournal.ensureNoLinks(backup)
            check(backup.canonicalFile.parentFile == staging.canonicalFile && backup.isFile && sha(backup) == change.beforeSha256) {
                "Original imported font backup is unavailable."
            }
            publish(backup, target)
        } else if (change.referencedBefore || name !in referenced) {
            atomic(target).delete()
            check(!target.exists()) { "Could not roll back imported font." }
            SettingsImportJournal.syncDirectory(directory)
        }
        invalidateCache()
    }

    private fun sha(path: File) = path.inputStream().use { copyFontContent(it, null, Long.MAX_VALUE).sha256 }

    private fun atomic(target: File): AtomicFile {
        SettingsImportJournal.ensureNoLinks(directory)
        for (suffix in listOf("", ".bak", ".new")) SettingsImportJournal.ensureNoLinks(File(target.path + suffix))
        return AtomicFile(target)
    }

    private fun recoverAtomicWrite(target: File) {
        val handle = atomic(target)
        if (target.exists() || File(target.path + ".bak").exists()) handle.openRead().close()
    }

    private fun publish(source: File, target: File) {
        val handle = atomic(target)
        val output = handle.startWrite()
        try {
            source.inputStream().use { it.copyTo(output) }
            output.fd.sync()
            handle.finishWrite(output)
        } catch (failure: Throwable) {
            handle.failWrite(output)
            throw failure
        }
        // Once finishWrite returns, failWrite could discard a committed font on Android 8.
        SettingsImportJournal.syncDirectory(checkNotNull(target.parentFile))
    }
}
