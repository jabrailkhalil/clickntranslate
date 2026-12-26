package dev.clickn.translate.history

import android.app.Application
import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class HistoryUpgradeRuntimeTest {
    @Test fun upgrade183PreservesRowsAndClearGeneration() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        // Robolectric isolates each test's data directory. Leave room for SQLite sidecars on Windows.
        val name = "upgrade.db"
        val original = TextHistoryEntry(23, 100, "ظهر مَلَك", "Появился ангел", "ar", "ru", "GOOGLE")
        val legacy = object : LegacyTextHistorySource {
            override suspend fun read(): String = error("An imported history must not be read twice")
            override suspend fun erase() = Unit
        }
        fun open() = Room.databaseBuilder(context, TextHistoryDatabase::class.java, name).build()
        try {
            // Construct the 1.8.3 tables independently so the upgraded DAO must read the old shape.
            context.openOrCreateDatabase(name, Context.MODE_PRIVATE, null).use { sql ->
                sql.execSQL("""CREATE TABLE text_history (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    createdAtMs INTEGER NOT NULL, source TEXT NOT NULL, translated TEXT NOT NULL,
                    "from" TEXT NOT NULL, "to" TEXT NOT NULL, provider TEXT NOT NULL)""")
                sql.execSQL("CREATE INDEX index_text_history_createdAtMs ON text_history(createdAtMs)")
                sql.execSQL("""CREATE TABLE text_history_state (id INTEGER PRIMARY KEY NOT NULL,
                    legacyImported INTEGER NOT NULL, generation INTEGER NOT NULL, legacyErasePending INTEGER NOT NULL)""")
                sql.execSQL("INSERT INTO text_history VALUES (23, 100, ?, ?, 'ar', 'ru', 'GOOGLE')",
                    arrayOf(original.source, original.translated))
                sql.execSQL("INSERT INTO text_history_state VALUES (1, 1, 6, 0)")
                sql.version = 1
            }
            withTimeout(15_000) {
                val oldGeneration = open().let { db ->
                    try {
                        val repo = TextHistoryRepository(db, legacy)
                        val token = repo.writeGeneration()
                        assertEquals(6L, token)
                        assertEquals(listOf(original), db.historyDao().listAll())
                        repo.clear()
                        token
                    } finally {
                        db.close()
                    }
                }
                val db = open()
                try {
                    val repo = TextHistoryRepository(db, legacy)
                    assertEquals(7L, repo.writeGeneration())
                    assertFalse(repo.save(original, oldGeneration))
                    assertTrue(db.historyDao().listAll().isEmpty())
                    assertTrue(repo.save(original, repo.writeGeneration()))
                    assertEquals(original.source, db.historyDao().listAll().single().source)
                } finally {
                    db.close()
                }
            }
        } finally {
            context.deleteDatabase(name)
        }
    }
}
