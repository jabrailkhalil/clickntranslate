package dev.clickn.translate.data

import android.content.Context
import android.content.ContextWrapper
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import java.io.File
import java.util.Base64
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class EditorProfileTransactionsTest {
    @get:Rule val files = TemporaryFolder()
    private val owner = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val storage by lazy { PreferenceDataStoreFactory.create(scope = owner) { File(files.root, "editor.preferences_pb") } }
    private val repository by lazy {
        val context = object : ContextWrapper(null) {
            override fun getApplicationContext(): Context = this
            override fun getFilesDir(): File = files.root
            override fun getPackageName(): String = "dev.clickn.translate.editortest"
        }
        val cipher = object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String = Base64.getEncoder().encodeToString(plainText.toByteArray())
            override fun decrypt(cipherText: String): String = Base64.getDecoder().decode(cipherText).decodeToString()
        }
        SettingsRepository(context, cipher, storage).apply {
            setDefaultPromptProvidersForTest({ "test prompt" }, { "test dictionary" })
        }
    }
    @After fun close() { owner.cancel() }

    @Test fun createUsesStorageRevisionAheadOfItInTheQueue() = runBlocking {
        val repo = repository
        val started = CompletableDeferred<Unit>()
        val proceed = CompletableDeferred<Unit>()
        val earlierWrite = async(Dispatchers.IO) {
            storage.edit {
                started.complete(Unit)
                proceed.await()
                it[stringPreferencesKey("target_lang")] = "fr"
            }
        }
        started.await()
        val laterCreation = async(start = CoroutineStart.UNDISPATCHED) { repo.createCurrentPreset("  Current language  ", " ") }
        proceed.complete(Unit)
        earlierWrite.await()
        val created = laterCreation.await()
        assertEquals("fr", created.targetLang)
        assertEquals("Current language", created.name)
        assertEquals("Current ", created.shortName)
        assertEquals(created.id, repo.get().activeTranslationPresetId)
        assertEquals("fr", repo.get().targetLang)
    }

    @Test fun legacyLabelsAndStoredCustomIdsRemainUsable() = runBlocking {
        val repo = repository
        repo.update { it.copy(apiKey = "first-account") }
        val old = TranslationPresetCatalog.fromSettings("custom_1700000000000", "Old", "O", repo.get())
        repo.saveTranslationPreset(old)
        val first = repo.createCurrentPreset("   ", " ")
        val second = repo.createCurrentPreset("New", "  Label  ")
        assertEquals("Custom preset", first.name)
        assertEquals("Custom", first.shortName)
        assertEquals("Label", second.shortName)
        assertNotEquals(first.id, second.id)
        assertTrue(first.id.startsWith("custom_"))
        repo.update { it.copy(apiKey = "other-account") }
        assertEquals("first-account", repo.applyTranslationPreset(first.id)?.apiKey)
        assertEquals(old.id, repo.applyTranslationPreset(old.id)?.activeTranslationPresetId)
    }

    @Test fun copyDerivesBothLabelsFromTheVersionStoredInItsOwnTransaction() = runBlocking {
        val repo = repository
        val source = repo.createCurrentPreset("Original", "A")
        val entered = CompletableDeferred<Unit>()
        val release = java.util.concurrent.CountDownLatch(1)
        val rename = async(Dispatchers.IO) {
            repo.update { current ->
                entered.complete(Unit)
                check(release.await(10, java.util.concurrent.TimeUnit.SECONDS))
                current.copy(apiKey = "unrelated-active-account",
                    translationPresets = listOf(source.copy(name = "Renamed", shortName = "B")))
            }
        }
        entered.await()
        val queuedCopy = async(start = CoroutineStart.UNDISPATCHED) { repo.copyEditorPreset(source.id, " ", " ") }
        release.countDown()
        rename.await()
        val generated = requireNotNull(queuedCopy.await())
        assertEquals("Renamed Copy", generated.name)
        assertEquals("B", generated.shortName)
        assertEquals(source.id, repo.get().activeTranslationPresetId)
        assertEquals("x", repo.copyEditorPreset(source.id, " manual ", " x ")?.shortName)
        val literal = requireNotNull(repo.duplicateTranslationPreset(source.id, " Existing label ", " "))
        assertEquals(" Existing label ", literal.name)
        assertEquals(" ", literal.shortName)
        assertNull(repo.copyEditorPreset("missing", "ignored", "ignored"))
        assertEquals("", repo.applyTranslationPreset(generated.id)?.apiKey)
    }

    @Test fun deleteCleansOnlyOwnedCredentialsAndDoesNotChangeTheOtherSelectedProfile() = runBlocking {
        val repo = repository
        repo.update { it.copy(apiKey = "profile-A") }
        val first = repo.createCurrentPreset("First", "F")
        repo.update { it.copy(apiKey = "profile-B") }
        val second = repo.createCurrentPreset("Second", "S")
        fun localKey(id: String) = stringPreferencesKey("local_preset_credentials_v1_$id")
        assertNotNull(storage.data.first()[localKey(first.id)])
        repo.removeCustomPreset(first.id)
        repo.removeCustomPreset(first.id)
        repo.removeCustomPreset(TranslationPresetCatalog.builtIns().first().id)
        assertEquals(second.id, repo.get().activeTranslationPresetId)
        assertEquals(listOf(second.id), repo.get().translationPresets.map { it.id })
        assertNull(storage.data.first()[localKey(first.id)])
        assertNotNull(storage.data.first()[localKey(second.id)])
        repo.removeCustomPreset(second.id)
        assertEquals("", repo.get().activeTranslationPresetId)
        assertTrue(repo.get().translationPresets.isEmpty())
        assertNull(storage.data.first()[localKey(second.id)])
        assertEquals("profile-B", repo.get().apiKey)
    }
}
