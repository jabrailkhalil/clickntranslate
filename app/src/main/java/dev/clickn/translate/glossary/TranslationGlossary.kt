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
    suspend fun update(term: GlossaryTermEntity)

    @Query("DELETE FROM translation_glossary_terms WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("DELETE FROM translation_glossary_terms")
    suspend fun deleteAll()

    @Transaction
    suspend fun replaceConflict(
        originalId: Long,
        conflictingId: Long,
        replacement: GlossaryTermEntity,
    ): Long {
        return if (originalId == 0L) {
            update(replacement.copy(id = conflictingId))
            conflictingId
        } else {
            delete(conflictingId)
            update(replacement.copy(id = originalId))
            originalId
        }
    }

    @Transaction
    suspend fun importTermsAtomically(terms: List<GlossaryTermEntity>): Int =
        importTermsAtomically(terms, journal = null)

    @Transaction
    suspend fun importTermsAtomically(
        terms: List<GlossaryTermEntity>,
        journal: GlossaryImportRollback?,
    ): Int {
        journal?.begin()
        try {
            terms.forEach { term ->
                val now = System.currentTimeMillis()
                val normalizedSource = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
                require(normalizedSource.isNotBlank()) { "Source term is empty." }
                require(term.targetTerm.isNotBlank()) { "Target term is empty." }
                val existing = findTerm(
                    scopePackage = term.scopePackage,
                    sourceLang = term.sourceLang,
                    targetLang = term.targetLang,
                    normalizedSourceTerm = normalizedSource,
                    caseSensitive = term.caseSensitive,
                )
                val normalized = term.copy(
                    id = existing?.id ?: 0,
                    sourceTerm = term.sourceTerm.trim(),
                    normalizedSourceTerm = normalizedSource,
                    targetTerm = term.targetTerm.trim(),
                    createdAtMs = existing?.createdAtMs ?: now,
                    updatedAtMs = now,
                )
                if (existing == null) {
                    val id = insert(normalized)
                    journal?.record(null, normalized.copy(id = id))
                } else {
                    update(normalized)
                    journal?.record(existing, normalized)
                }
            }
            journal?.persistBeforeCommit()
            return terms.size
        } catch (error: Throwable) {
            // Room rolls this transaction back; do not retain an uncommitted journal.
            journal?.discard()
            throw error
        }
    }

    @Transaction
    suspend fun rollbackSettingsImportAtomically(journal: GlossaryImportRollback) {
        val changes = journal.reverseChanges()
        if (changes.isEmpty()) return
        val current = listAll().associateBy { it.id }.toMutableMap()
        val externallyChanged = mutableSetOf<Long>()
        changes.forEach { change ->
            val id = change.after.id
            if (id in externallyChanged) return@forEach
            if (current[id] != change.after) {
                // A later edit/deletion owns this ID. Do not undo an earlier import
                // of the same ID even if that earlier value happens to match it.
                externallyChanged += id
                return@forEach
            }
            val before = change.before
            if (before == null) {
                delete(id)
                current.remove(id)
            } else {
                update(before)
                current[id] = before
            }
        }
    }

    @Transaction
    suspend fun importUserTermsAtomically(
        terms: List<GlossaryTermEntity>,
        conflictPolicy: GlossaryImportConflictPolicy,
    ): GlossaryImportCommitResult {
        var inserted = 0
        var overwritten = 0
        var skipped = 0
        terms.forEach { term ->
            val now = System.currentTimeMillis()
            val normalizedSource = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
            require(normalizedSource.isNotBlank()) { "Source term is empty." }
            require(term.targetTerm.isNotBlank()) { "Target term is empty." }
            require(term.sourceTerm.trim().length <= GLOSSARY_IMPORT_MAX_SOURCE_LENGTH) {
                "Source term is too long."
            }
            require(term.targetTerm.trim().length <= GLOSSARY_IMPORT_MAX_TARGET_LENGTH) {
                "Target term is too long."
            }
            val existing = findTerm(
                scopePackage = term.scopePackage,
                sourceLang = term.sourceLang,
                targetLang = term.targetLang,
                normalizedSourceTerm = normalizedSource,
                caseSensitive = term.caseSensitive,
            )
            val normalized = term.copy(
                id = existing?.id ?: 0,
                sourceTerm = term.sourceTerm.trim(),
                normalizedSourceTerm = normalizedSource,
                targetTerm = term.targetTerm.trim(),
                createdAtMs = existing?.createdAtMs ?: now,
                updatedAtMs = now,
            )
            when {
                existing == null -> {
                    insert(normalized)
                    inserted++
                }
                conflictPolicy == GlossaryImportConflictPolicy.SKIP -> skipped++
                else -> {
                    update(normalized)
                    overwritten++
                }
            }
        }
        return GlossaryImportCommitResult(
            inserted = inserted,
            overwritten = overwritten,
            skipped = skipped,
        )
    }

    @Transaction
    suspend fun replaceAllAtomically(terms: List<GlossaryTermEntity>) {
        deleteAll()
        if (terms.isNotEmpty()) insertAll(terms)
    }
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
        source: String,
        sourceLang: String,
        targetLang: String,
        packageName: String?,
        terms: List<GlossaryTermEntity>,
        maxTerms: Int = 20,
        maxCharacters: Int = 2_000,
    ): List<GlossaryMatch> {
        if (source.isBlank() || maxTerms <= 0 || maxCharacters <= 0) return emptyList()
        val foldedSource by lazy(LazyThreadSafetyMode.NONE) { normalizeGlossaryTerm(source, false) }
        val scoped = terms.asSequence()
            .filter(GlossaryTermEntity::enabled)
            .filter { it.category != GlossaryTermCategory.PRESERVE_SOURCE }
            .filter { it.scopePackage.isEmpty() || it.scopePackage == packageName }
            .filter { languageMatches(it.sourceLang, sourceLang, allowAuto = true) }
            .filter { languageMatches(it.targetLang, targetLang, allowAuto = false) }
            .filter { term ->
                if (term.caseSensitive) source.contains(term.sourceTerm)
                else foldedSource.contains(term.normalizedSourceTerm)
            }
            .sortedWith(
                compareByDescending<GlossaryTermEntity> {
                    packageName?.let { currentPackage -> it.scopePackage == currentPackage } == true
                }
                    .thenByDescending { it.sourceTerm.length }
                    .thenByDescending(GlossaryTermEntity::updatedAtMs)
            )
            .distinctBy { it.normalizedSourceTerm to it.caseSensitive }

        var usedCharacters = 0L
        val result = mutableListOf<GlossaryMatch>()
        for (term in scoped) {
            val cost = term.sourceTerm.length.toLong() + term.targetTerm.length
            if (result.size >= maxTerms) break
            if (usedCharacters + cost > maxCharacters) continue
            usedCharacters += cost
            result += GlossaryMatch(
                sourceTerm = term.sourceTerm,
                targetTerm = term.targetTerm,
                category = term.category,
                appSpecific = term.scopePackage.isNotEmpty(),
            )
        }
        return result
    }

    private fun languageMatches(term: String, requested: String, allowAuto: Boolean): Boolean {
        val normalizedTerm = term.trim()
        val normalizedRequested = requested.trim()
        if (allowAuto && normalizedTerm.equals("auto", ignoreCase = true)) return true
        if (allowAuto && normalizedRequested.equals("auto", ignoreCase = true)) return true
        return normalizedTerm.equals(normalizedRequested, ignoreCase = true)
    }
}

fun normalizeGlossaryTerm(value: String, caseSensitive: Boolean): String {
    val normalized = Normalizer.normalize(value.trim(), Normalizer.Form.NFC)
    return if (caseSensitive) normalized else normalized.lowercase(Locale.ROOT)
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
        context?.assets?.open(SOURCE_PRESERVATION_ASSET)?.bufferedReader()?.useLines { lines ->
            lines.map(String::trim).filter { it.isNotEmpty() && !it.startsWith("#") }.toSet()
        }.orEmpty()
    }
    private val legacySeedInstalled: Boolean get() = context?.getSharedPreferences(
        SOURCE_PRESERVATION_PREFS, Context.MODE_PRIVATE,
    )?.getBoolean(SOURCE_PRESERVATION_SEED_V1, false) == true

    @Synchronized
    private fun userTerms(terms: List<GlossaryTermEntity>): List<GlossaryTermEntity> {
        if (!legacySeedInstalled) return terms
        val prefs = requireNotNull(context).getSharedPreferences(SOURCE_PRESERVATION_PREFS, Context.MODE_PRIVATE)
        val legacyIds = prefs.getStringSet("legacy_seed_ids_v2", null) ?: terms
            .filter { SourcePresetPolicy.isUntouchedLegacySeed(it, bundledSounds) }
            .map { it.id.toString() }.toSet().also { ids ->
                prefs.edit().putStringSet("legacy_seed_ids_v2", ids).apply()
            }
        return terms.filterNot {
            it.id.toString() in legacyIds && SourcePresetPolicy.isUntouchedLegacySeed(it, bundledSounds)
        }
    }

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    fun observeAll(): Flow<List<GlossaryTermEntity>> = recoveryGate?.state?.flatMapLatest { status ->
        if (status == dev.clickn.translate.data.SettingsImportRecoveryState.READY) dao.observeAll().map(::userTerms) else emptyFlow()
    } ?: dao.observeAll().map(::userTerms)

    suspend fun listAll(): List<GlossaryTermEntity> = afterRecovery { userTerms(dao.listAll()) }

    suspend fun listEnabled(): List<GlossaryTermEntity> = afterRecovery { userTerms(dao.listEnabled()) }

    suspend fun preservationTerms(includeMangaSounds: Boolean): List<GlossaryTermEntity> =
        SourcePresetPolicy.activeTerms(listAll(), bundledSounds, includeMangaSounds)

    suspend fun matchingTerms(
        source: String,
        sourceLang: String,
        targetLang: String,
        packageName: String?,
    ): List<GlossaryMatch> = GlossaryMatcher.match(
        source = source,
        sourceLang = sourceLang,
        targetLang = targetLang,
        packageName = packageName,
        terms = listEnabled(),
    )

    suspend fun upsert(term: GlossaryTermEntity): Long {
        recoveryGate?.awaitReady()
        val now = System.currentTimeMillis()
        val normalizedSource = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
        require(normalizedSource.isNotBlank()) { "Source term is empty." }
        require(term.targetTerm.isNotBlank()) { "Target term is empty." }
        val existing = dao.findTerm(
            scopePackage = term.scopePackage,
            sourceLang = term.sourceLang,
            targetLang = term.targetLang,
            normalizedSourceTerm = normalizedSource,
            caseSensitive = term.caseSensitive,
        )
        val normalized = term.copy(
            id = existing?.id ?: term.id,
            sourceTerm = term.sourceTerm.trim(),
            normalizedSourceTerm = normalizedSource,
            targetTerm = term.targetTerm.trim(),
            createdAtMs = existing?.createdAtMs ?: if (term.id == 0L) now else term.createdAtMs,
            updatedAtMs = now,
        )
        return if (normalized.id == 0L) {
            dao.insert(normalized)
        } else {
            dao.update(normalized)
            normalized.id
        }
    }

    suspend fun findConflict(term: GlossaryTermEntity): GlossaryTermEntity? {
        recoveryGate?.awaitReady()
        val normalizedSource = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
        if (normalizedSource.isBlank()) return null
        return dao.findTerm(
            scopePackage = term.scopePackage,
            sourceLang = term.sourceLang,
            targetLang = term.targetLang,
            normalizedSourceTerm = normalizedSource,
            caseSensitive = term.caseSensitive,
        )?.takeIf { it.id != term.id && userTerms(listOf(it)).isNotEmpty() }
    }

    suspend fun overwriteConflict(term: GlossaryTermEntity): Long {
        val conflict = findConflict(term) ?: return upsert(term)
        val now = System.currentTimeMillis()
        val normalizedSource = normalizeGlossaryTerm(term.sourceTerm, term.caseSensitive)
        val replacement = term.copy(
            sourceTerm = term.sourceTerm.trim(),
            normalizedSourceTerm = normalizedSource,
            targetTerm = term.targetTerm.trim(),
            createdAtMs = if (term.id == 0L) conflict.createdAtMs else term.createdAtMs,
            updatedAtMs = now,
        )
        return dao.replaceConflict(
            originalId = term.id,
            conflictingId = conflict.id,
            replacement = replacement,
        )
    }

    suspend fun delete(id: Long) = afterRecovery { dao.delete(id) }

    suspend fun importTerms(terms: List<GlossaryTermEntity>): Int =
        afterRecovery { dao.importTermsAtomically(terms.map { it.copy(id = 0) }) }

    internal suspend fun importTermsForSettingsImport(
        terms: List<GlossaryTermEntity>,
        journal: GlossaryImportRollback,
    ): Int = afterRecovery { dao.importTermsAtomically(terms.map { it.copy(id = 0) }, journal) }

    internal suspend fun rollbackSettingsImport(journal: GlossaryImportRollback) =
        afterRecovery { dao.rollbackSettingsImportAtomically(journal) }

    /** Startup-only journal recovery, before the public repository gate opens. */
    internal suspend fun recoverSettingsImport(changes: List<GlossaryImportRollback.Change>) =
        dao.rollbackSettingsImportAtomically(GlossaryImportRollback.restoreToken(changes))

    suspend fun importUserTerms(
        terms: List<GlossaryTermEntity>,
        conflictPolicy: GlossaryImportConflictPolicy,
    ): GlossaryImportCommitResult = afterRecovery { dao.importUserTermsAtomically(
        terms = terms.map { it.copy(id = 0) },
        conflictPolicy = conflictPolicy,
    ) }

    suspend fun restoreTerms(terms: List<GlossaryTermEntity>) = afterRecovery { dao.replaceAllAtomically(terms) }

    private companion object {
        const val SOURCE_PRESERVATION_PREFS = "source_preservation_presets"
        const val SOURCE_PRESERVATION_SEED_V1 = "ja_manga_sfx_v1"
        const val SOURCE_PRESERVATION_ASSET = "source_preservation_ja.txt"
        const val SOURCE_PRESERVATION_TARGET = "*"
    }
}
