// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.glossary

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.TypeConverter
import androidx.room.TypeConverters
import androidx.room.Update
import java.text.Normalizer
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.Flow
import kotlinx.serialization.Serializable
import dev.clickn.translate.data.SettingsImportRecoveryGate
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.flow.emptyFlow

@Serializable
enum class GlossaryTermCategory { PERSON, PLACE, ORGANIZATION, TERM, PRESERVE_SOURCE }

@Serializable
@Entity(
    tableName = "translation_glossary_terms",
    indices = [
        Index(
            value = ["scopePackage", "sourceLang", "targetLang", "normalizedSourceTerm", "caseSensitive"],
            unique = true,
        ),
    ],
)
data class GlossaryTermEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val scopePackage: String = GLOBAL_SCOPE,
    val appLabel: String = "",
    val sourceLang: String,
    val targetLang: String,
    val sourceTerm: String,
    val normalizedSourceTerm: String = normalizeGlossaryTerm(sourceTerm, caseSensitive = false),
    val targetTerm: String,
    val category: GlossaryTermCategory = GlossaryTermCategory.TERM,
    val caseSensitive: Boolean = false,
    val enabled: Boolean = true,
    val createdAtMs: Long = System.currentTimeMillis(),
    val updatedAtMs: Long = createdAtMs,
) {
    companion object {
        const val GLOBAL_SCOPE = ""
    }
}

@Dao
interface TranslationGlossaryDao {
    @Query("SELECT * FROM translation_glossary_terms ORDER BY scopePackage, sourceTerm COLLATE NOCASE")
    fun observeAll(): Flow<List<GlossaryTermEntity>>

    @Query("SELECT * FROM translation_glossary_terms ORDER BY scopePackage, sourceTerm COLLATE NOCASE")
    suspend fun listAll(): List<GlossaryTermEntity>

    @Query("SELECT * FROM translation_glossary_terms WHERE enabled = 1")
    suspend fun listEnabled(): List<GlossaryTermEntity>

    @Query(
        "SELECT * FROM translation_glossary_terms WHERE scopePackage = :scopePackage " +
            "AND sourceLang = :sourceLang AND targetLang = :targetLang " +
            "AND normalizedSourceTerm = :normalizedSourceTerm AND caseSensitive = :caseSensitive LIMIT 1"
    )
    suspend fun findTerm(
        scopePackage: String,
        sourceLang: String,
        targetLang: String,
        normalizedSourceTerm: String,
        caseSensitive: Boolean,
    ): GlossaryTermEntity?

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insert(term: GlossaryTermEntity): Long

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertAll(terms: List<GlossaryTermEntity>)

    @Update
    suspend fun update(term: GlossaryTermEntity): Int

    @Query("SELECT EXISTS(SELECT 1 FROM translation_glossary_terms WHERE id = :id)")
    suspend fun hasId(id: Long): Boolean

    @Query("DELETE FROM translation_glossary_terms WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("DELETE FROM translation_glossary_terms")
    suspend fun deleteAll()


    @Transaction
    suspend fun overwriteTerm(term: GlossaryTermEntity): Long {
        val row = term.preparedForStorage()
        val conflict = lookup(row)
        if (conflict == null || conflict.id == row.id || row.id == 0L || !hasId(row.id)) {
            return writeRow(row, conflict, fromImport = false).id
        }
        // Keep the identity of the edited term for clients already observing it.
        // Both the lookup and deletion must be in the same transaction as the replacement.
        delete(conflict.id)
        return writeRow(row, previous = null, fromImport = false).id
    }

    @Transaction
    suspend fun importTermsAtomically(terms: List<GlossaryTermEntity>): Int =
        importTermsAtomically(terms, null)

    @Transaction
    suspend fun importTermsAtomically(terms: List<GlossaryTermEntity>, journal: GlossaryImportRollback?): Int {
        journal?.begin()
        try {
            for (input in terms) {
                val row = input.preparedForStorage()
                val previous = lookup(row)
                val saved = writeRow(row, previous, fromImport = true)
                journal?.record(previous, saved)
            }
            journal?.persistBeforeCommit()
        } catch (failure: Throwable) {
            journal?.discard()
            throw failure
        }
        return terms.size
    }

    @Transaction
    suspend fun rollbackSettingsImportAtomically(journal: GlossaryImportRollback) {
        val history = journal.reverseChanges()
        if (history.isEmpty()) return
        val snapshots = listAll().associateByTo(HashMap()) { it.id }
        for ((before, after) in history) {
            val id = after.id
            // Removing a diverged row from our working set protects every earlier change to it.
            if (snapshots[id] != after) {
                snapshots.remove(id)
                continue
            }
            if (before != null) {
                update(before)
                snapshots[id] = before
            } else {
                delete(id)
                snapshots.remove(id)
            }
        }
    }

    @Transaction
    suspend fun importUserTermsAtomically(
        terms: List<GlossaryTermEntity>, conflictPolicy: GlossaryImportConflictPolicy,
    ): GlossaryImportCommitResult {
        var newRows = 0
        var kept = 0
        for (input in terms) {
            val row = input.preparedForStorage()
            require(row.sourceTerm.length <= GLOSSARY_IMPORT_MAX_SOURCE_LENGTH) { "Source term is too long." }
            require(row.targetTerm.length <= GLOSSARY_IMPORT_MAX_TARGET_LENGTH) { "Target term is too long." }
            val earlier = lookup(row)
            if (earlier != null && conflictPolicy == GlossaryImportConflictPolicy.SKIP) {
                kept++
                continue
            }
            writeRow(row, earlier, fromImport = true)
            if (earlier == null) newRows++
        }
        return GlossaryImportCommitResult(inserted = newRows, overwritten = terms.size - kept - newRows, skipped = kept)
    }

    @Transaction
    suspend fun saveTerm(term: GlossaryTermEntity): Long {
        val row = term.preparedForStorage()
        return writeRow(row, lookup(row), fromImport = false).id
    }

    @Transaction
    suspend fun replaceAllAtomically(terms: List<GlossaryTermEntity>) {
        deleteAll()
        if (terms.isNotEmpty()) insertAll(terms)
    }
}

private fun GlossaryTermEntity.preparedForStorage(): GlossaryTermEntity {
    val source = sourceTerm.trim()
    val target = targetTerm.trim()
    require(source.isNotEmpty()) { "Source term is empty." }
    require(target.isNotEmpty()) { "Target term is empty." }
    return copy(sourceTerm = source, targetTerm = target, normalizedSourceTerm = normalizeGlossaryTerm(source, caseSensitive))
}

private suspend fun TranslationGlossaryDao.lookup(term: GlossaryTermEntity) =
    findTerm(term.scopePackage, term.sourceLang, term.targetLang, term.normalizedSourceTerm, term.caseSensitive)

private suspend fun TranslationGlossaryDao.writeRow(
    input: GlossaryTermEntity, previous: GlossaryTermEntity?, fromImport: Boolean,
): GlossaryTermEntity {
    val now = System.currentTimeMillis()
    val id = previous?.id ?: if (fromImport) 0L else input.id
    val row = input.copy(
        id = id,
        createdAtMs = previous?.createdAtMs ?: if (id == 0L) now else input.createdAtMs,
        updatedAtMs = now,
    )
    if (id != 0L && update(row) == 1) return row
    // Another editor may have deleted the original while this form was open.
    val inserted = row.copy(id = 0L)
    return inserted.copy(id = insert(inserted))
}

class GlossaryTypeConverters {
    @TypeConverter
    fun fromCategory(category: GlossaryTermCategory): String = category.name

    @TypeConverter
    fun toCategory(value: String): GlossaryTermCategory =
        GlossaryTermCategory.entries.firstOrNull { it.name == value } ?: GlossaryTermCategory.TERM
}

@Database(entities = [GlossaryTermEntity::class], version = 1, exportSchema = false)
@TypeConverters(GlossaryTypeConverters::class)
abstract class TranslationGlossaryDatabase : RoomDatabase() {
    abstract fun glossaryDao(): TranslationGlossaryDao
}

data class GlossaryMatch(
    val sourceTerm: String,
    val targetTerm: String,
    val category: GlossaryTermCategory,
    val appSpecific: Boolean,
)

internal object GlossaryMatcher {
    fun match(
        source: String, sourceLang: String, targetLang: String, packageName: String?,
        terms: List<GlossaryTermEntity>, maxTerms: Int = 20, maxCharacters: Int = 2_000,
    ): List<GlossaryMatch> {
        if (source.isBlank() || maxTerms < 1 || maxCharacters < 1) return emptyList()
        val from = sourceLang.trim()
        val into = targetLang.trim()
        val autoSource = from.equals("auto", ignoreCase = true)
        val folded by lazy(LazyThreadSafetyMode.NONE) { normalizeGlossaryTerm(source, false) }
        val priority = compareByDescending<GlossaryTermEntity> { it.scopePackage.isNotEmpty() }
            .thenByDescending { it.sourceTerm.length }
            .thenByDescending { it.updatedAtMs }
        val preferred = HashMap<Pair<String, Boolean>, IndexedValue<GlossaryTermEntity>>()
        for ((index, term) in terms.withIndex()) {
            if (!term.enabled || term.category == GlossaryTermCategory.PRESERVE_SOURCE) continue
            if (term.scopePackage.isNotEmpty() && term.scopePackage != packageName) continue
            val language = term.sourceLang.trim()
            if (!autoSource && !language.equals("auto", true) && !language.equals(from, true)) continue
            if (!term.targetLang.trim().equals(into, true)) continue
            val matches = if (term.caseSensitive) source.contains(term.sourceTerm) else folded.contains(term.normalizedSourceTerm)
            if (!matches) continue
            val key = term.normalizedSourceTerm to term.caseSensitive
            val earlier = preferred[key]
            if (earlier == null || priority.compare(term, earlier.value) < 0) {
                preferred[key] = IndexedValue(index, term)
            }
        }

        var remaining = maxCharacters.toLong()
        return buildList {
            // Stable order among equal-ranked winners also preserves the database's source order.
            val winnerOrder = compareBy<IndexedValue<GlossaryTermEntity>, GlossaryTermEntity>(priority) { it.value }
                .thenBy { it.index }
            for ((_, term) in preferred.values.sortedWith(winnerOrder)) {
                val cost = term.sourceTerm.length.toLong() + term.targetTerm.length
                if (cost > remaining) continue
                add(GlossaryMatch(term.sourceTerm, term.targetTerm, term.category, term.scopePackage.isNotEmpty()))
                remaining -= cost
                if (size == maxTerms) break
            }
        }
    }
}

fun normalizeGlossaryTerm(value: String, caseSensitive: Boolean): String {
    val canonical = Normalizer.normalize(value.trim(), Normalizer.Form.NFC)
    return if (caseSensitive) canonical else canonical.lowercase(Locale.ROOT)
}

@Singleton
class TranslationGlossaryRepository @Inject constructor(
    private val dao: TranslationGlossaryDao,
    @ApplicationContext private val context: Context? = null,
    private val recoveryGate: SettingsImportRecoveryGate? = null,
) {
    private suspend fun <T> afterRecovery(action: suspend () -> T): T {
        recoveryGate?.awaitReady()
        return action()
    }

    private val bundledSounds: Set<String> by lazy {
        context?.assets?.open("source_preservation_ja.txt")?.bufferedReader()?.use { reader ->
            reader.lineSequence().map { it.trim() }.filter { it.isNotEmpty() && it.first() != '#' }.toSet()
        }.orEmpty()
    }
    private val seedMigration = Mutex()

    private suspend fun userTerms(rows: List<GlossaryTermEntity>): List<GlossaryTermEntity> {
        val preferences = context?.getSharedPreferences("source_preservation_presets", Context.MODE_PRIVATE) ?: return rows
        if (!preferences.getBoolean("ja_manga_sfx_v1", false)) return rows
        val ids = preferences.getStringSet("legacy_seed_ids_v2", null) ?: seedMigration.withLock {
            preferences.getStringSet("legacy_seed_ids_v2", null) ?: dao.listAll().asSequence()
                .filter { SourcePresetPolicy.isUntouchedLegacySeed(it, bundledSounds) }
                .map { it.id.toString() }.toSet()
                .also { preferences.edit().putStringSet("legacy_seed_ids_v2", it).apply() }
        }
        return rows.filterNot { it.id.toString() in ids && SourcePresetPolicy.isUntouchedLegacySeed(it, bundledSounds) }
    }

    fun observeAll(): Flow<List<GlossaryTermEntity>> {
        val rows = dao.observeAll().map(::userTerms)
        return recoveryGate?.state?.flatMapLatest { state ->
            if (state == dev.clickn.translate.data.SettingsImportRecoveryState.READY) rows else emptyFlow()
        } ?: rows
    }

    suspend fun listAll() = afterRecovery { userTerms(dao.listAll()) }
    suspend fun listEnabled() = afterRecovery { userTerms(dao.listEnabled()) }

    suspend fun preservationTerms(includeMangaSounds: Boolean): List<GlossaryTermEntity> =
        SourcePresetPolicy.activeTerms(listAll(), bundledSounds, includeMangaSounds)

    suspend fun matchingTerms(source: String, sourceLang: String, targetLang: String, packageName: String?) =
        GlossaryMatcher.match(source, sourceLang, targetLang, packageName, listEnabled())

    suspend fun upsert(term: GlossaryTermEntity): Long = afterRecovery { dao.saveTerm(term) }

    suspend fun findConflict(term: GlossaryTermEntity): GlossaryTermEntity? = afterRecovery {
        if (term.sourceTerm.isBlank()) return@afterRecovery null
        val key = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
        val hit = dao.lookup(term.copy(normalizedSourceTerm = key)) ?: return@afterRecovery null
        if (hit.id == term.id) null else userTerms(listOf(hit)).firstOrNull()
    }

    suspend fun overwriteConflict(term: GlossaryTermEntity): Long =
        afterRecovery { dao.overwriteTerm(term) }

    suspend fun delete(id: Long) = afterRecovery { dao.delete(id) }

    suspend fun importTerms(terms: List<GlossaryTermEntity>): Int =
        afterRecovery { dao.importTermsAtomically(terms) }

    internal suspend fun importTermsForSettingsImport(
        terms: List<GlossaryTermEntity>,
        journal: GlossaryImportRollback,
    ): Int = afterRecovery { dao.importTermsAtomically(terms, journal) }

    internal suspend fun rollbackSettingsImport(journal: GlossaryImportRollback) =
        afterRecovery { dao.rollbackSettingsImportAtomically(journal) }

    /** Startup-only journal recovery, before the public repository gate opens. */
    internal suspend fun recoverSettingsImport(changes: List<GlossaryImportRollback.Change>) =
        dao.rollbackSettingsImportAtomically(GlossaryImportRollback.restoreToken(changes))

    suspend fun importUserTerms(
        terms: List<GlossaryTermEntity>,
        conflictPolicy: GlossaryImportConflictPolicy,
    ): GlossaryImportCommitResult = afterRecovery { dao.importUserTermsAtomically(
        terms = terms,
        conflictPolicy = conflictPolicy,
    ) }

    suspend fun restoreTerms(terms: List<GlossaryTermEntity>) = afterRecovery { dao.replaceAllAtomically(terms) }

}
