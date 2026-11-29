package dev.clickn.translate.dictionary

import android.content.Context
import android.database.sqlite.SQLiteCantOpenDatabaseException
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteDatabaseCorruptException
import android.database.sqlite.SQLiteException
import android.net.Uri
import android.os.CancellationSignal
import android.system.Os
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.util.readChunk
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

data class DictionaryPackStatus(
    val spec: DictionaryPackSpec, val installed: Boolean, val version: String = "",
    val entryCount: Long? = null, val byteCount: Long = 0L, val invalidReason: String? = null,
    val invalidKind: DictionaryPackFailureKind? = null,
)

sealed interface DictionaryPackInstallResult {
    data class Success(val status: DictionaryPackStatus) : DictionaryPackInstallResult
    data class Failure(val reason: String, val kind: DictionaryPackFailureKind = DictionaryPackFailureKind.UNKNOWN) : DictionaryPackInstallResult
}

private class PackProblem(val kind: DictionaryPackFailureKind, cause: Exception? = null) : IOException(kind.name, cause)

private inline fun <T> classified(kind: DictionaryPackFailureKind, block: () -> T): T {
    return try { block() }
    catch (cancel: CancellationException) { throw cancel }
    catch (known: PackProblem) { throw known }
    catch (other: Exception) { throw PackProblem(kind, other) }
}

private fun failureKind(error: Exception): DictionaryPackFailureKind = when (error) {
    is PackProblem -> error.kind
    is SQLiteDatabaseCorruptException -> DictionaryPackFailureKind.CORRUPT
    is SQLiteCantOpenDatabaseException, is IOException, is SecurityException -> DictionaryPackFailureKind.READ
    is SQLiteException -> DictionaryPackFailureKind.SCHEMA
    else -> DictionaryPackFailureKind.UNKNOWN
}

internal suspend fun copyDictionaryContents(input: InputStream, output: OutputStream, limit: Long) {
    val chunk = ByteArray(DEFAULT_BUFFER_SIZE)
    var remaining = limit
    val task = currentCoroutineContext()
    while (true) {
        task.ensureActive()
        val count = classified(DictionaryPackFailureKind.READ) { input.readChunk(chunk) }
        if (count < 0) return
        if (count > remaining) throw PackProblem(DictionaryPackFailureKind.TOO_LARGE)
        classified(DictionaryPackFailureKind.STORAGE) { output.write(chunk, 0, count) }
        remaining -= count
    }
}

@Singleton
class DictionaryPackInstaller @Inject constructor(@ApplicationContext private val context: Context) {
    companion object {
        private val mutations = Mutex()
        private const val MAX_PACK_BYTES = 2L shl 30
        fun packDirectory(context: Context) = context.filesDir.resolve("dictionaries")
        fun packFile(context: Context, id: DictionaryPackId) = packDirectory(context).resolve(id.fileName)
    }

    suspend fun statuses(): List<DictionaryPackStatus> = withContext(Dispatchers.IO) {
        DictionaryPackCatalog.all.map { spec ->
            val installed = packFile(context, spec.id)
            if (installed.isFile) inspect(installed, spec) else DictionaryPackStatus(spec, false)
        }
    }

    suspend fun delete(id: DictionaryPackId) = withContext(Dispatchers.IO) {
        mutations.withLock {
            currentCoroutineContext().ensureActive()
            packFile(context, id).let { !it.exists() || it.delete() }
        }
    }

    suspend fun importPack(uri: Uri, expectedId: DictionaryPackId): DictionaryPackInstallResult = withContext(Dispatchers.IO) {
        mutations.withLock {
            try {
                val directory = packDirectory(context)
                val staged = classified(DictionaryPackFailureKind.STORAGE) {
                    if (!directory.isDirectory && !directory.mkdirs()) throw IOException("Cannot create pack directory")
                    File.createTempFile("dictionary-import-", ".db", directory)
                }
                try {
                    classified(DictionaryPackFailureKind.READ) {
                        val source = context.contentResolver.openInputStream(uri) ?: throw IOException("Cannot read selected pack")
                        source.use { input ->
                            classified(DictionaryPackFailureKind.STORAGE) {
                                FileOutputStream(staged).use { output ->
                                    copyDictionaryContents(input, output, MAX_PACK_BYTES)
                                    output.fd.sync()
                                }
                            }
                        }
                    }
                    currentCoroutineContext().ensureActive()
                    val status = inspect(staged, DictionaryPackCatalog.byId(expectedId))
                    if (!status.installed) throw PackProblem(status.invalidKind ?: DictionaryPackFailureKind.UNKNOWN)
                    currentCoroutineContext().ensureActive()
                    withContext(NonCancellable) {
                        classified(DictionaryPackFailureKind.STORAGE) {
                            Os.rename(staged.absolutePath, packFile(context, expectedId).absolutePath)
                        }
                    }
                    DictionaryPackInstallResult.Success(status)
                } finally { staged.delete() }
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (failure: Exception) {
                val kind = failureKind(failure)
                DictionaryPackInstallResult.Failure(kind.name, kind)
            }
        }
    }

    private suspend fun inspect(file: File, spec: DictionaryPackSpec): DictionaryPackStatus {
        val bytes = file.length()
        return try {
            val metadata = cancellableDictionaryRead { signal ->
                val flags = SQLiteDatabase.OPEN_READONLY or SQLiteDatabase.NO_LOCALIZED_COLLATORS
                SQLiteDatabase.openDatabase(file.path, null, flags).use { database ->
                    readMetadata(database, signal)
                }
            }
            if (metadata["pack_id"] != spec.id.wireId) throw PackProblem(DictionaryPackFailureKind.WRONG_PACK)
            if (metadata["schema_version"]?.toIntOrNull() != DictionaryPackContract.SCHEMA_VERSION) {
                throw PackProblem(DictionaryPackFailureKind.VERSION)
            }
            DictionaryPackStatus(spec, true, metadata["data_version"].orEmpty(), metadata["entry_count"]?.toLongOrNull(), bytes)
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (bad: Exception) {
            val kind = failureKind(bad)
            DictionaryPackStatus(spec, false, byteCount = bytes, invalidKind = kind, invalidReason = kind.name)
        }
    }

    private fun readMetadata(db: SQLiteDatabase, signal: CancellationSignal): Map<String, String> {
        val ok = db.rawQuery("PRAGMA quick_check(1)", null, signal).use { it.moveToFirst() && it.getString(0).equals("ok", true) }
        if (!ok) throw PackProblem(DictionaryPackFailureKind.CORRUPT)
        val tables = DictionaryPackContract.requiredColumns
        val params = tables.keys.toTypedArray()
        val slots = params.joinToString { "?" }
        val ordinary = db.rawQuery("SELECT name, type, sql FROM sqlite_master WHERE name IN ($slots)", params, signal).use { cursor ->
            buildSet {
                while (cursor.moveToNext()) {
                    if (cursor.getString(1) == "table" && !cursor.getString(2).orEmpty().trimStart().startsWith("CREATE VIRTUAL", true)) add(cursor.getString(0))
                }
            }
        }
        if (!ordinary.containsAll(tables.keys)) throw PackProblem(DictionaryPackFailureKind.SCHEMA)
        for ((table, expected) in tables) {
            val names = db.rawQuery("PRAGMA table_info($table)", null, signal).use { rows ->
                buildSet { while (rows.moveToNext()) add(rows.getString(1)) }
            }
            if (!names.containsAll(expected)) throw PackProblem(DictionaryPackFailureKind.SCHEMA)
        }
        val keys = arrayOf("pack_id", "schema_version", "data_version", "entry_count")
        val sql = "SELECT key, value FROM ${DictionaryPackContract.METADATA_TABLE} WHERE key IN (?,?,?,?)"
        return db.rawQuery(sql, keys, signal).use { rows ->
            buildMap { while (rows.moveToNext()) put(rows.getString(0), rows.getString(1)) }
        }
    }
}
