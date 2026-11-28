package dev.clickn.translate.translate

import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.Update
import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.data.Settings
import java.text.Normalizer
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.math.abs
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

@Entity(
    tableName = "translation_memory_entries",
    indices = [
        Index(value = ["scopePackage", "sourceLang", "targetLang", "normalizedObservedSource"], unique = true),
        Index(value = ["scopePackage", "sourceLang", "targetLang", "normalizedObservedLength"]),
    ],
)
data class TranslationMemoryEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val scopePackage: String,
    val appLabel: String,
    val sourceLang: String,
    val targetLang: String,
    val observedSource: String,
    val normalizedObservedSource: String,
    val normalizedObservedLength: Int,
    val correctedSource: String,
    val normalizedCorrectedSource: String,
    val normalizedCorrectedLength: Int,
    val correctedTranslation: String,
    val createdAtMs: Long,
    val updatedAtMs: Long,
    val lastUsedAtMs: Long,
    val hitCount: Long = 0,
)

private const val IN_SCOPE = "scopePackage = :scopePackage AND sourceLang = :sourceLang AND targetLang = :targetLang"

@Dao
interface TranslationMemoryDao {
    @Query("SELECT * FROM translation_memory_entries ORDER BY updatedAtMs DESC")
    fun observeAll(): Flow<List<TranslationMemoryEntity>>

    @Query("SELECT * FROM translation_memory_entries WHERE id = :id")
    suspend fun findById(id: Long): TranslationMemoryEntity?

    @Query("SELECT * FROM translation_memory_entries WHERE " + IN_SCOPE +
        " AND (normalizedObservedSource = :normalizedSource OR normalizedCorrectedSource = :normalizedSource)" +
        " ORDER BY (normalizedObservedSource = :normalizedSource) DESC, updatedAtMs DESC LIMIT 1")
    suspend fun findExact(scopePackage: String, sourceLang: String, targetLang: String, normalizedSource: String): TranslationMemoryEntity?

    @Query("SELECT * FROM translation_memory_entries WHERE " + IN_SCOPE + " AND normalizedObservedSource = :normalizedSource LIMIT 1")
    suspend fun findObserved(scopePackage: String, sourceLang: String, targetLang: String, normalizedSource: String): TranslationMemoryEntity?

    @Query("SELECT * FROM translation_memory_entries WHERE " + IN_SCOPE +
        " AND (normalizedObservedLength BETWEEN :minLength AND :maxLength OR normalizedCorrectedLength BETWEEN :minLength AND :maxLength)" +
        " ORDER BY updatedAtMs DESC LIMIT :limit")
    suspend fun fuzzyCandidates(scopePackage: String, sourceLang: String, targetLang: String, minLength: Int,
        maxLength: Int, limit: Int): List<TranslationMemoryEntity>

    @Insert
    suspend fun insert(entry: TranslationMemoryEntity): Long

    @Update
    suspend fun update(entry: TranslationMemoryEntity)

    @Query("DELETE FROM translation_memory_entries WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("UPDATE translation_memory_entries SET hitCount = hitCount + 1, lastUsedAtMs = :usedAtMs WHERE id = :id")
    suspend fun recordHit(id: Long, usedAtMs: Long)

    @Query("DELETE FROM translation_memory_entries WHERE id IN (SELECT id FROM translation_memory_entries WHERE " + IN_SCOPE +
        " ORDER BY updatedAtMs DESC LIMIT -1 OFFSET :keepCount)")
    suspend fun trimScope(scopePackage: String, sourceLang: String, targetLang: String, keepCount: Int)
}

/** Both the read that chooses the row and the pruning step belong to the same database transaction. */
@Dao
abstract class RoomTranslationMemoryDao : TranslationMemoryDao {
    @Transaction
    open suspend fun storeEntry(entry: TranslationMemoryEntity): Long = saveObservedEntry(entry)

    @Transaction
    open suspend fun editEntry(id: Long, source: String, translation: String, now: Long): Boolean =
        editStoredEntry(id, source, translation, now)
}

@Database(entities = [TranslationMemoryEntity::class], version = 1, exportSchema = false)
abstract class TranslationMemoryDatabase : RoomDatabase() {
    protected abstract fun storedCorrections(): RoomTranslationMemoryDao
    open fun translationMemoryDao(): TranslationMemoryDao = storedCorrections()
}

enum class TranslationMemoryMatchKind { EXACT, FUZZY }

data class TranslationMemoryMatch(
    val correctedSource: String,
    val correctedTranslation: String,
    val kind: TranslationMemoryMatchKind,
    val similarity: Double,
)

data class TranslationMemoryScope(val packageName: String, val appLabel: String) {
    companion object {
        val GLOBAL = TranslationMemoryScope("", "")
    }
}

internal fun translationMemoryScope(packageName: String?, appLabel: String?): TranslationMemoryScope {
    val name = packageName?.trim().orEmpty()
    if (name.isEmpty()) return TranslationMemoryScope.GLOBAL
    return TranslationMemoryScope(name, appLabel?.takeUnless(String::isBlank) ?: name)
}

private val memoryWhitespace = Regex("\\s+")

fun normalizeTranslationMemorySource(value: String): String =
    Normalizer.normalize(value.trim(), Normalizer.Form.NFC).lowercase().replace(memoryWhitespace, " ")

private fun String.symbolCount(): Int = codePointCount(0, length)

internal fun TranslationMemoryEntity.withEditedCorrection(
    correctedSource: String,
    correctedTranslation: String,
    updatedAtMs: Long,
): TranslationMemoryEntity {
    val source = correctedSource.trim()
    val translated = correctedTranslation.trim()
    require(source.isNotEmpty()) { "Corrected source is empty." }
    require(translated.isNotEmpty()) { "Corrected translation is empty." }
    val key = normalizeTranslationMemorySource(source)
    return copy(correctedSource = source, normalizedCorrectedSource = key, normalizedCorrectedLength = key.symbolCount(),
        correctedTranslation = translated, updatedAtMs = updatedAtMs)
}

private suspend fun TranslationMemoryDao.saveObservedEntry(entry: TranslationMemoryEntity): Long {
    val stored = findObserved(entry.scopePackage, entry.sourceLang, entry.targetLang, entry.normalizedObservedSource)
    val id = if (stored == null) insert(entry) else {
        update(entry.copy(id = stored.id, createdAtMs = stored.createdAtMs, hitCount = stored.hitCount))
        stored.id
    }
    trimScope(entry.scopePackage, entry.sourceLang, entry.targetLang, TranslationMemoryRepository.MAX_MEMORY_ENTRIES_PER_SCOPE)
    return id
}

private suspend fun TranslationMemoryDao.editStoredEntry(id: Long, source: String, translation: String, now: Long): Boolean {
    val stored = findById(id) ?: return false
    update(stored.withEditedCorrection(source, translation, now))
    return true
}

@Singleton
class TranslationMemoryRepository @Inject constructor(private val dao: TranslationMemoryDao) {
    private val writeLock = Mutex()

    fun observeAll(): Flow<List<TranslationMemoryEntity>> = dao.observeAll()

    suspend fun recall(source: String, sourceLang: String, targetLang: String, scopePackage: String): TranslationMemoryMatch? {
        val key = normalizeTranslationMemorySource(source)
        if (key.isEmpty()) return null
        val length = key.symbolCount()
        val application = scopePackage.trim()
        val scopes = if (application.isEmpty()) listOf("") else listOf(application, "")
        for (scope in scopes) {
            val exact = dao.findExact(scope, sourceLang, targetLang, key)
            val scored = if (exact != null) ScoredTranslationMemory(exact, 1.0) else {
                if (!TranslationMemoryMatcher.isFuzzyEligibleLength(length)) continue
                val delta = maxOf(2, (length * FUZZY_LENGTH_TOLERANCE).toInt())
                val choices = dao.fuzzyCandidates(scope, sourceLang, targetLang, length - delta, length + delta, FUZZY_CANDIDATE_LIMIT)
                TranslationMemoryMatcher.bestMatch(key, choices) ?: continue
            }
            dao.recordHit(scored.entry.id, System.currentTimeMillis())
            val kind = if (exact == null) TranslationMemoryMatchKind.FUZZY else TranslationMemoryMatchKind.EXACT
            return TranslationMemoryMatch(scored.entry.correctedSource, scored.entry.correctedTranslation, kind, scored.similarity)
        }
        return null
    }

    suspend fun remember(
        observedSource: String, correctedSource: String, correctedTranslation: String, sourceLang: String,
        targetLang: String, scopePackage: String, appLabel: String,
    ): Long {
        val observed = observedSource.trim()
        require(observed.isNotEmpty()) { "Observed source is empty." }
        val corrected = correctedSource.trim()
        require(corrected.isNotEmpty()) { "Corrected source is empty." }
        val translated = correctedTranslation.trim()
        require(translated.isNotEmpty()) { "Corrected translation is empty." }
        val scope = translationMemoryScope(scopePackage, appLabel)
        val observedKey = normalizeTranslationMemorySource(observed)
        val correctedKey = normalizeTranslationMemorySource(corrected)
        val now = System.currentTimeMillis()
        val row = TranslationMemoryEntity(scopePackage = scope.packageName, appLabel = scope.appLabel,
            sourceLang = sourceLang, targetLang = targetLang, observedSource = observed, normalizedObservedSource = observedKey,
            normalizedObservedLength = observedKey.symbolCount(), correctedSource = corrected,
            normalizedCorrectedSource = correctedKey, normalizedCorrectedLength = correctedKey.symbolCount(),
            correctedTranslation = translated, createdAtMs = now, updatedAtMs = now, lastUsedAtMs = now)
        return if (dao is RoomTranslationMemoryDao) dao.storeEntry(row) else writeLock.withLock { dao.saveObservedEntry(row) }
    }

    suspend fun updateCorrection(id: Long, correctedSource: String, correctedTranslation: String): Boolean {
        val now = System.currentTimeMillis()
        return if (dao is RoomTranslationMemoryDao) dao.editEntry(id, correctedSource, correctedTranslation, now)
        else writeLock.withLock { dao.editStoredEntry(id, correctedSource, correctedTranslation, now) }
    }

    suspend fun delete(id: Long) = dao.delete(id)

    companion object {
        const val FUZZY_CANDIDATE_LIMIT = 120
        const val FUZZY_LENGTH_TOLERANCE = 0.18
        const val MAX_MEMORY_ENTRIES_PER_SCOPE = 2_000
    }
}

@Singleton
class TranslationMemoryService @Inject constructor(
    private val repository: TranslationMemoryRepository,
    private val foregroundAppResolver: ForegroundAppResolver,
) {
    suspend fun currentScope(settings: Settings): TranslationMemoryScope {
        val explicitScope = settings.runtimeTranslationScopePackage
        if (explicitScope != null) return translationMemoryScope(explicitScope, settings.runtimeTranslationScopeLabel)
        val current = try {
            foregroundAppResolver.resolve(settings.foregroundAppDetectionMode)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            null
        }
        return translationMemoryScope(current?.packageName, current?.displayName)
    }

    suspend fun recall(source: String, settings: Settings): TranslationMemoryMatch? {
        if (!settings.translationMemoryEnabled || !isTranslationMemoryRecallEligible(source)) return null
        return repository.recall(source, settings.sourceLang, settings.targetLang, currentScope(settings).packageName)
    }

    suspend fun recallBatch(sources: List<String>, settings: Settings): List<TranslationMemoryMatch?> {
        if (!settings.translationMemoryEnabled || sources.none(::isTranslationMemoryRecallEligible)) return List(sources.size) { null }
        val scope = currentScope(settings).packageName
        return sources.map { text ->
            if (isTranslationMemoryRecallEligible(text)) repository.recall(text, settings.sourceLang, settings.targetLang, scope) else null
        }
    }

    suspend fun remember(observedSource: String, correctedSource: String, correctedTranslation: String,
        settings: Settings, scope: TranslationMemoryScope): Long =
        repository.remember(observedSource, correctedSource, correctedTranslation, settings.sourceLang, settings.targetLang,
            scope.packageName, scope.appLabel)
}

internal fun isTranslationMemoryRecallEligible(source: String): Boolean = source.isNotBlank() && !shouldPassthroughNumericTranslation(source)

internal data class ScoredTranslationMemory(val entry: TranslationMemoryEntity, val similarity: Double)

internal object TranslationMemoryMatcher {
    fun isFuzzyEligibleLength(length: Int): Boolean = length in 8..240

    private class Phrase(text: String) {
        val symbols = text.codePoints().toArray()
        private var pairs: Set<Long>? = null
        private var triples: Set<Long>? = null

        fun grams(width: Int): Set<Long> {
            (if (width == 2) pairs else triples)?.let { return it }
            val values = HashSet<Long>(symbols.size)
            for (i in 0..symbols.size - width) {
                var item = (symbols[i].toLong() shl 21) or symbols[i + 1].toLong()
                if (width == 3) item = (item shl 21) or symbols[i + 2].toLong()
                values.add(item)
            }
            if (width == 2) pairs = values else triples = values
            return values
        }
    }

    fun bestMatch(normalizedSource: String, candidates: List<TranslationMemoryEntity>): ScoredTranslationMemory? {
        val query = Phrase(normalizedSource)
        if (!isFuzzyEligibleLength(query.symbols.size)) return null
        var best: ScoredTranslationMemory? = null
        for (entry in candidates) {
            val observed = compare(query, Phrase(entry.normalizedObservedSource))
            val corrected = if (entry.normalizedObservedSource == entry.normalizedCorrectedSource) observed
                else compare(query, Phrase(entry.normalizedCorrectedSource))
            val score = maxOf(observed ?: -1.0, corrected ?: -1.0)
            if (score < 0.0) continue
            val previous = best
            if (previous == null || score > previous.similarity ||
                (score == previous.similarity && entry.updatedAtMs > previous.entry.updatedAtMs)) {
                best = ScoredTranslationMemory(entry, score)
            }
        }
        return best
    }

    internal fun similarity(left: String, right: String): Double? =
        compare(Phrase(normalizeTranslationMemorySource(left)), Phrase(normalizeTranslationMemorySource(right)))

    private fun compare(left: Phrase, right: Phrase): Double? {
        val a = left.symbols
        val b = right.symbols
        if (!isFuzzyEligibleLength(a.size) || !isFuzzyEligibleLength(b.size)) return null
        if (a.contentEquals(b)) return 1.0
        val longest = maxOf(a.size, b.size)
        val allowance = longest / 10
        if (abs(a.size - b.size) > allowance) return null
        val width = if (minOf(a.size, b.size) < 12) 2 else 3
        val x = left.grams(width)
        val y = right.grams(width)
        val common = x.count { it in y }
        val jaccard = common.toDouble() / (x.size + y.size - common)
        if (jaccard < 0.55) return null
        val edits = boundedDistance(a, b, allowance)
        if (edits > allowance) return null
        val similarity = 0.6 * (1.0 - edits.toDouble() / longest) + 0.4 * jaccard
        return similarity.takeIf { it >= 0.79 }
    }

    // Any path outside this diagonal band already exceeds the accepted edit distance.
    private fun boundedDistance(a: IntArray, b: IntArray, limit: Int): Int {
        val absent = limit + 1
        var last = IntArray(b.size + 1) { minOf(it, absent) }
        var next = IntArray(b.size + 1)
        for (i in 1..a.size) {
            val start = maxOf(1, i - limit)
            val end = minOf(b.size, i + limit)
            next[start - 1] = if (start == 1) i else absent
            var minimum = absent
            for (j in start..end) {
                val substitution = last[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1
                next[j] = minOf(substitution, last[j] + 1, next[j - 1] + 1)
                minimum = minOf(minimum, next[j])
            }
            if (minimum > limit) return absent
            if (end < b.size) next[end + 1] = absent
            val swap = last
            last = next
            next = swap
        }
        return last[b.size]
    }
}
