package dev.clickn.translate.dictionary

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.os.CancellationSignal
import dagger.hilt.android.qualifiers.ApplicationContext
import dev.clickn.translate.translate.WordResult
import dev.clickn.translate.translate.WordSense
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import timber.log.Timber

@Singleton
class OfflineDictionaryRepository @Inject constructor(
    @ApplicationContext private val context: Context,
) : OfflineWordDictionary {
    override suspend fun lookup(word: String, languageCode: String): WordResult? {
        val pack = DictionaryPackCatalog.forLanguage(languageCode) ?: return null
        val key = normalizeDictionaryHeadword(word)
        if (key.isEmpty()) return null
        val file = DictionaryPackInstaller.packFile(context, pack.id)
        return try {
            cancellableDictionaryRead { signal ->
                if (!file.isFile) return@cancellableDictionaryRead null
                val flags = SQLiteDatabase.OPEN_READONLY or SQLiteDatabase.NO_LOCALIZED_COLLATORS
                SQLiteDatabase.openDatabase(file.path, null, flags).use { db -> query(db, key, signal) }
            }
        } catch (cancellation: CancellationException) {
            throw cancellation
        } catch (error: Exception) {
            Timber.e(error, "Offline dictionary lookup for %s failed", pack.id.wireId)
            throw error
        }
    }

    private data class Entry(val id: Long, val lemma: String, val pronunciation: String, val forms: List<String>)

    private fun query(db: SQLiteDatabase, key: String, signal: CancellationSignal): WordResult? {
        val entries = readEntries(db, key, signal)
        val primary = entries.firstOrNull() ?: return null

        // One bound parameter per selected homograph, at most eight. Group within each entry
        // before returning to its original rank; the same grammatical label may have multiple notes.
        val ids = entries.map { it.id.toString() }.toTypedArray()
        val parameters = ids.joinToString(",") { "?" }
        val byEntry = HashMap<Long, LinkedHashMap<Pair<String, String>, LinkedHashSet<String>>>()
        val statement = "SELECT entry_id, part_of_speech, form_note, definition FROM dictionary_senses " +
            "WHERE entry_id IN ($parameters) ORDER BY position"
        db.rawQuery(statement, ids, signal).use { rows ->
            while (rows.moveToNext()) {
                val meaning = rows.getString(3).orEmpty().trim()
                if (meaning.isEmpty()) continue
                val group = rows.getString(1).orEmpty().trim() to rows.getString(2).orEmpty().trim()
                val senses = byEntry.getOrPut(rows.getLong(0)) { LinkedHashMap() }
                senses.getOrPut(group) { LinkedHashSet() }.add(meaning)
            }
        }
        val senses = entries.flatMap { entry ->
            byEntry[entry.id].orEmpty().map { (group, meanings) ->
                WordSense(group.first, meanings.toList(), group.second)
            }
        }
        if (senses.isEmpty() && entries.none { it.pronunciation.isNotBlank() }) return null
        return WordResult(
            phonetic = primary.pronunciation,
            lemma = primary.lemma,
            inflections = entries.flatMap(Entry::forms).distinct(),
            senses = senses,
        )
    }

    private fun readEntries(db: SQLiteDatabase, key: String, signal: CancellationSignal): List<Entry> {
        val sql = """
            WITH candidates(id) AS (
                SELECT entry_id FROM dictionary_forms WHERE normalized_form = ?
                UNION SELECT id FROM dictionary_entries WHERE normalized_headword = ?
            )
            SELECT e.id, e.lemma, e.phonetic, e.reading, e.inflections
            FROM candidates c JOIN dictionary_entries e ON e.id = c.id
            ORDER BY (e.normalized_headword = ?) DESC, e.id LIMIT 8
        """.trimIndent()
        return db.rawQuery(sql, arrayOf(key, key, key), signal).use { rows ->
            buildList {
                while (rows.moveToNext()) {
                    val pronunciation = rows.getString(2).orEmpty().ifBlank { rows.getString(3).orEmpty() }
                    add(Entry(rows.getLong(0), rows.getString(1).orEmpty(), pronunciation, readForms(rows.getString(4))))
                }
            }
        }
    }

    private fun readForms(text: String?): List<String> {
        if (text.isNullOrBlank()) return emptyList()
        return try {
            Json.decodeFromString<List<String>>(text)
        } catch (_: SerializationException) {
            emptyList()
        }
    }
}
