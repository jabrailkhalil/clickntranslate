package dev.clickn.translate.data

import android.content.Context
import android.content.ContextWrapper
import dev.clickn.translate.capture.CaptureRegion
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class WordRegionStorageBoundaryTest {
    @get:Rule val files = TemporaryFolder()

    @Test fun screenChangeUpdatesOnlyPersistedWordRegionCoordinates() = runBlocking {
        val ctx = object : ContextWrapper(null) {
            override fun getApplicationContext(): Context = this
            override fun getFilesDir(): File = files.root
            override fun getPackageName() = "dev.clickn.translate.regiontest"
        }
        var cipherCalls = 0
        val cipher = object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String { cipherCalls++; return "test:$plainText" }
            override fun decrypt(cipherText: String): String { cipherCalls++; return cipherText.removePrefix("test:") }
        }
        val storage = SettingsStorage(ctx)
        try {
            val repo = SettingsRepository(ctx, cipher, storage.dataStore)
            repo.setDefaultPromptProvidersForTest(prompt = { "prompt" }, dictionaryPrompt = { "dictionary" })
            repo.update { it.copy(apiKey = "local-fixture", wordSelectLastRegion = CaptureRegion(2, 4, 10, 12),
                wordSelectLastRegionSavedScreenW = 100, wordSelectLastRegionSavedScreenH = 200) }
            cipherCalls = 0
            repo.rescaleWordSelectLastRegionIfNeeded(200, 100)
            assertEquals(0, cipherCalls)
            val saved = repo.get()
            assertEquals(CaptureRegion(4, 2, 20, 6), saved.wordSelectLastRegion)
            assertEquals(200, saved.wordSelectLastRegionSavedScreenW)
            assertEquals(100, saved.wordSelectLastRegionSavedScreenH)
            assertEquals("local-fixture", saved.apiKey)
        } finally { storage.closeAndJoin() }
    }
}
