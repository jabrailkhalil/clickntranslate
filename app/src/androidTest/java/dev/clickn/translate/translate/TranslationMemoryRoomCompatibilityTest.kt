package dev.clickn.translate.translate

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.room.Room
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.util.UUID
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TranslationMemoryRoomCompatibilityTest {
    private val context: Context get() = InstrumentationRegistry.getInstrumentation().targetContext

    private inline fun <T> TranslationMemoryDatabase.withDatabase(block: (TranslationMemoryDatabase) -> T): T =
        try {
            block(this)
        } finally {
            close()
        }

    @Test
    fun versionOneFileRetainsRowsAliasesHitsAndEditsAcrossReopen() = runBlocking {
        val name = "test-memory-upgrade-" + UUID.randomUUID() + ".db"
        val file = context.getDatabasePath(name)
        file.parentFile?.mkdirs()
        try {
            SQLiteDatabase.openOrCreateDatabase(file, null).use { legacy ->
                legacy.execSQL("""CREATE TABLE translation_memory_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, scopePackage TEXT NOT NULL, appLabel TEXT NOT NULL,
                    sourceLang TEXT NOT NULL, targetLang TEXT NOT NULL, observedSource TEXT NOT NULL,
                    normalizedObservedSource TEXT NOT NULL, normalizedObservedLength INTEGER NOT NULL,
                    correctedSource TEXT NOT NULL, normalizedCorrectedSource TEXT NOT NULL,
                    normalizedCorrectedLength INTEGER NOT NULL, correctedTranslation TEXT NOT NULL,
                    createdAtMs INTEGER NOT NULL, updatedAtMs INTEGER NOT NULL, lastUsedAtMs INTEGER NOT NULL, hitCount INTEGER NOT NULL)""")
                legacy.execSQL("""CREATE UNIQUE INDEX index_translation_memory_entries_scopePackage_sourceLang_targetLang_normalizedObservedSource
                    ON translation_memory_entries (scopePackage, sourceLang, targetLang, normalizedObservedSource)""")
                legacy.execSQL("""CREATE INDEX index_translation_memory_entries_scopePackage_sourceLang_targetLang_normalizedObservedLength
                    ON translation_memory_entries (scopePackage, sourceLang, targetLang, normalizedObservedLength)""")
                legacy.execSQL("CREATE TABLE room_master_table (id INTEGER PRIMARY KEY,identity_hash TEXT)")
                legacy.execSQL("INSERT INTO room_master_table VALUES (42, 'fdd74d73097e18866575927566ae75ff')")
                legacy.execSQL("""INSERT INTO translation_memory_entries VALUES
                    (11,'app.game','Game','en','ru','0pen','0pen',4,'Open','open',4,'Открыть',10,20,30,3),
                    (12,'','','en','ru','Save','save',4,'Save','save',4,'Сохранить',10,20,30,1)""")
                legacy.version = 1
            }

            Room.databaseBuilder(context, TranslationMemoryDatabase::class.java, name).build().withDatabase { db ->
                val dao = db.translationMemoryDao()
                val memory = TranslationMemoryRepository(dao)
                assertEquals("Открыть", memory.recall("open", "en", "ru", "app.game")?.correctedTranslation)
                assertEquals("Сохранить", memory.recall("Save", "en", "ru", "other.app")?.correctedTranslation)
                assertTrue(memory.updateCorrection(11, "Open", "Открывай"))
                assertEquals(4L, dao.findById(11)?.hitCount)
            }
            Room.databaseBuilder(context, TranslationMemoryDatabase::class.java, name).build().withDatabase { db ->
                val dao = db.translationMemoryDao()
                assertEquals("Открывай", dao.findById(11)?.correctedTranslation)
                assertEquals(setOf(11L, 12L), dao.observeAll().first().map { it.id }.toSet())
                assertEquals(2L, dao.findById(12)?.hitCount)
            }
        } finally {
            context.deleteDatabase(name)
        }
    }

    @Test
    fun concurrentSavesOfTheSameCorrectionKeepOneRowAndTheSameIdentity() = runBlocking {
        Room.inMemoryDatabaseBuilder(context, TranslationMemoryDatabase::class.java).build().withDatabase { db ->
            val dao = db.translationMemoryDao()
            val ids = coroutineScope {
                val start = CompletableDeferred<Unit>()
                val writes = List(20) { index -> async(Dispatchers.IO) {
                    val memory = TranslationMemoryRepository(dao)
                    start.await()
                    memory.remember("  Bank ", "Bank", "вариант $index", "en", "ru", "app", "Game")
                } }
                start.complete(Unit)
                writes.awaitAll()
            }
            assertEquals(1, ids.distinct().size)
            assertEquals(ids.first(), dao.observeAll().first().single().id)
        }
    }
}
