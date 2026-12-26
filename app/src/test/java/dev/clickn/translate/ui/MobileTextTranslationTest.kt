package dev.clickn.translate.ui

import android.content.Context
import android.content.ContextWrapper
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SettingsSecretCipher
import dev.clickn.translate.data.SettingsStorage
import dev.clickn.translate.data.TranslationSelectionSnapshot
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.history.TextHistoryEntry
import java.io.File
import java.io.IOException
import java.nio.file.Files
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.junit.Assert.*
import org.junit.Test

class MobileTextTranslationTest {
    private val initial = Settings(translatorEngine = TranslatorEngine.GOOGLE, sourceLang = "en", targetLang = "ru")
    private val offline = initial.copy(translatorEngine = TranslatorEngine.GOOGLE_ML_KIT, targetLang = "fr")

    @Test fun offlineActivationRetiresPendingTextAndAllowsNewWorkUsingRealDataStore() = runBlocking {
        val root = Files.createTempDirectory("mobile-text-route").toFile()
        val storage = SettingsStorage(File(root, "settings.preferences_pb"))
        try {
            val repository = SettingsRepository(object : ContextWrapper(null) {
                override fun getApplicationContext(): Context = this
                override fun getFilesDir(): File = root
                override fun getPackageName(): String = "dev.clickn.translate.textroutetest"
            }, FixtureCipher, storage.dataStore).apply {
                setDefaultPromptProvidersForTest({ "fixture prompt" }, { "fixture dictionary" })
            }
            repository.update { initial }
            val baseline = repository.selectionSnapshots.first()
            val provider = Provider()
            val writes = mutableListOf<TextHistoryEntry>()
            val controller = MobileTextTranslation(this, { repository.selectionSnapshots.first() },
                provider::translate, { 7L }, { entry, generation ->
                    assertEquals(7L, generation)
                    writes += entry
                    true
                }, { fail("Unexpected history failure") })
            val activated = CompletableDeferred<TranslationSelectionSnapshot>()
            val settingsObserver = launch {
                repository.selectionSnapshots.collect { selection ->
                    controller.onSelectionChanged(selection)
                    if (selection.settings.translatorEngine == TranslatorEngine.GOOGLE_ML_KIT) {
                        activated.complete(selection)
                    }
                }
            }
            val downloaded = CompletableDeferred<Unit>()
            val downloadStarted = CompletableDeferred<Unit>()
            val applying = launch {
                OfflineTranslationActivationPolicy.downloadAndActivate(baseline, offline, { false }, {
                    downloadStarted.complete(Unit)
                    downloaded.await()
                }, repository::updateTranslationSelectionIfUnchanged)
            }
            try {
                withTimeout(5_000) {
                    downloadStarted.await()
                    controller.translate("An earlier draft", baseline)
                    val earlier = provider.take()
                    assertEquals(initial.translatorEngine, earlier.settings.translatorEngine)
                    assertTrue(controller.state.value.busy)
                    downloaded.complete(Unit)
                    val current = activated.await()
                    assertEquals(baseline.revision + 1, current.revision)
                    assertEquals(MobileTranslationState(), controller.state.value)
                    controller.translate("The garden gate is open.", current)
                    val fresh = provider.take()
                    assertEquals(TranslatorEngine.GOOGLE_ML_KIT, fresh.settings.translatorEngine)
                    assertEquals("fr", fresh.settings.targetLang)
                    fresh.complete("Le portail est ouvert.")
                    val result = controller.state.first { !it.busy }
                    assertEquals("Le portail est ouvert.", result.result)
                    // The retired provider can still finish, but not publish to this workspace.
                    earlier.complete("Старый ответ")
                    applying.join()
                }
                assertEquals(listOf(Triple("The garden gate is open.", "fr", "GOOGLE_ML_KIT")),
                    writes.map { Triple(it.source, it.to, it.provider) })
            } finally {
                provider.finishOutstanding()
                controller.reset()
                applying.cancelAndJoin()
                settingsObserver.cancelAndJoin()
            }
        } finally {
            storage.closeAndJoin()
            root.deleteRecursively()
        }
    }

    @Test fun lateSuccessCannotBePublishedOrSavedBeforeTheSelectionObserverCatchesUp() = runTest {
        val fixture = Fixture(backgroundScope)
        fixture.submit("Old text").complete("Old result")
        fixture.changeRoute(offline, present = false)
        runCurrent()
        assertEquals(MobileTranslationState(), fixture.controller.state.value)
        assertTrue(fixture.history.isEmpty())
    }

    @Test fun lateFailureCannotReplaceTheNextRoutesState() = runTest {
        val fixture = Fixture(backgroundScope)
        val old = fixture.submit("Old text")
        fixture.changeRoute(offline, present = false)
        old.answer.completeExceptionally(IOException("Provider unavailable"))
        runCurrent()
        assertEquals(MobileTranslationState(), fixture.controller.state.value)
        assertTrue(fixture.history.isEmpty())
        val next = fixture.submit("Retry with installed provider")
        next.complete("Réessai")
        runCurrent()
        assertEquals("Réessai", fixture.controller.state.value.result)
        assertEquals("GOOGLE_ML_KIT", fixture.history.single().provider)
    }

    @Test fun newlySelectedPairHidesOlderResultWithoutDeletingPreviouslyAcceptedHistory() = runTest {
        val fixture = Fixture(backgroundScope)
        fixture.submit("Earlier accepted result").complete("Сохранённый перевод")
        runCurrent()
        assertEquals("Сохранённый перевод", fixture.controller.state.value.result)
        fixture.changeRoute(offline)
        assertEquals(MobileTranslationState(), fixture.controller.state.value)
        assertEquals("ru", fixture.history.single().to)
    }

    @Test fun unrelatedSettingsKeepThePendingTranslationAndItsCompletion() = runTest {
        val fixture = Fixture(backgroundScope)
        val active = fixture.submit("Read me")
        fixture.selection = fixture.selection.copy(settings = initial.copy(overlayAlpha = 0.41f))
        fixture.controller.onSelectionChanged(fixture.selection)
        assertTrue(fixture.controller.state.value.busy)
        active.complete("Прочитай")
        runCurrent()
        assertEquals("Прочитай", fixture.controller.state.value.result)
        assertEquals("ru", fixture.history.single().to)
    }

    @Test fun returningToSameLanguagesAndProviderDoesNotReviveTheOldRevision() = runTest {
        val fixture = Fixture(backgroundScope)
        val old = fixture.submit("Before revisiting settings")
        fixture.changeRoute(offline, present = false)
        fixture.changeRoute(initial)
        old.complete("This reply was retired")
        runCurrent()
        assertEquals(MobileTranslationState(), fixture.controller.state.value)
        assertTrue(fixture.history.isEmpty())
    }

    @Test fun staleButtonSelectionIsNotSilentlySentToAnotherProvider() = runTest {
        val fixture = Fixture(backgroundScope)
        val earlier = fixture.selection
        fixture.changeRoute(offline, present = false)
        fixture.controller.translate("This belongs to the old selection", earlier)
        runCurrent()
        assertEquals(MobileTranslationState(), fixture.controller.state.value)
        assertTrue(fixture.provider.invocations.isEmpty())
        assertTrue(fixture.history.isEmpty())
    }

    @Test fun changingRouteWhileHistoryOpensDoesNotSendTextToThePreviousProvider() = runTest {
        var selection = TranslationSelectionSnapshot(initial, 10)
        val opened = CompletableDeferred<Long>()
        val sent = mutableListOf<String>()
        val controller = MobileTextTranslation(backgroundScope, { selection },
            { source, _ -> sent += source; "Translated" }, { opened.await() },
            { _, _ -> fail("A retired request must not be recorded"); false },
            { fail("Unexpected history failure") })
        controller.translate("Private draft", selection)
        runCurrent()
        assertTrue(controller.state.value.busy)
        // DataStore has committed the switch, but its collector is still queued.
        selection = TranslationSelectionSnapshot(offline, 11)
        opened.complete(7L)
        runCurrent()
        assertTrue(sent.isEmpty())
        assertEquals(MobileTranslationState(), controller.state.value)
    }

    @Test fun changingRouteWhileHistoryIsSavingDoesNotDisplayTheOldResult() = runTest {
        var selection = TranslationSelectionSnapshot(initial, 10)
        val saved = CompletableDeferred<Boolean>()
        val writes = mutableListOf<TextHistoryEntry>()
        val controller = MobileTextTranslation(backgroundScope, { selection },
            { _, _ -> "Первый ответ" }, { 7L }, { entry, _ -> writes += entry; saved.await() },
            { fail("Unexpected history failure") })
        controller.translate("Text", selection)
        runCurrent()
        assertEquals("ru", writes.single().to)
        selection = TranslationSelectionSnapshot(offline, 11)
        saved.complete(true)
        runCurrent()
        assertEquals(MobileTranslationState(), controller.state.value)
    }

    @Test fun clearingHistoryDoesNotDiscardTheTranslationOnTheSameRoute() = runTest {
        val selection = TranslationSelectionSnapshot(initial, 10)
        val saved = CompletableDeferred<Boolean>()
        val controller = MobileTextTranslation(backgroundScope, { selection },
            { _, _ -> "Translated" }, { 7L }, { _, _ -> saved.await() },
            { fail("Clearing history is not a storage error") })
        controller.translate("Text", selection)
        runCurrent()
        assertTrue(controller.state.value.busy)
        saved.complete(false)
        runCurrent()
        assertEquals(MobileTranslationState(result = "Translated"), controller.state.value)
    }

    @Test fun switchingToOfflineDuringAHistoryFailureStillRetiresTheOnlineRequest() = runTest {
        var selection = TranslationSelectionSnapshot(initial, 10)
        val opened = CompletableDeferred<Long>()
        val controller = MobileTextTranslation(backgroundScope, { selection },
            { _, _ -> throw AssertionError("The retired provider must not receive text") }, { opened.await() },
            { _, _ -> throw AssertionError("No history generation") }, {})
        controller.translate("Text", selection)
        runCurrent()
        selection = TranslationSelectionSnapshot(offline, 11)
        opened.completeExceptionally(IOException("No storage"))
        runCurrent()
        assertEquals(MobileTranslationState(), controller.state.value)
    }

    @Test fun userCancelAndImmediateRetryOwnDistinctRequestsWithoutSwitchingRoutes() = runTest {
        val fixture = Fixture(backgroundScope)
        val previous = fixture.submit("Previous text")
        fixture.controller.reset()
        val retry = fixture.submit("Latest text")
        retry.complete("Актуальный текст")
        previous.complete("Отменённый текст")
        runCurrent()
        assertEquals("Актуальный текст", fixture.controller.state.value.result)
        assertEquals("Latest text", fixture.history.single().source)
    }

    @Test fun aSakuraPairChangeDoesNotDispatchOrSaveUntilAServiceIsChosen() = runTest {
        val fixture = Fixture(backgroundScope)
        val local = initial.copy(sourceLang = "ja", targetLang = "zh-CN",
            translatorEngine = TranslatorEngine.LOCAL_SAKURA, apiKey = "fixture",
            openAiRequestOptions = dev.clickn.translate.data.OpenAiRequestOptions(sendScreenImage = true))
        val changed = mobileLanguagePair(local, source = false, code = "ru")
        assertFalse(setupLanguagePairReady(changed))
        assertFalse(mobileScreenReady(changed, MobileModelState(checking = false,
            translationReady = true, ocrReady = true), overlay = true))
        fixture.changeRoute(changed)
        fixture.controller.translate("New draft", fixture.selection)
        runCurrent()
        assertTrue(fixture.provider.invocations.isEmpty())
        assertTrue(fixture.history.isEmpty())
        val explicit = changed.copy(translatorEngine = TranslatorEngine.OPENAI)
        fixture.changeRoute(explicit)
        val sent = fixture.submit("New draft")
        assertEquals(TranslatorEngine.OPENAI, sent.settings.translatorEngine)
        assertTrue(sent.settings.openAiRequestOptions.sendScreenImage)
        sent.complete("Translated")
        runCurrent()
        assertEquals("OPENAI", fixture.history.single().provider)
    }

    @Test fun unsupportedPairsReusedFromHistoryDoNotReachTheTranslator() = runTest {
        val fixture = Fixture(backgroundScope)
        for (invalid in listOf(offline.copy(sourceLang = "yue"), offline.copy(targetLang = "zu"),
            initial.copy(translatorEngine = TranslatorEngine.MYMEMORY, sourceLang = "auto"))) {
            fixture.changeRoute(invalid)
            fixture.controller.translate("Reused text", fixture.selection)
            runCurrent()
            assertFalse(fixture.controller.state.value.busy)
            assertTrue(fixture.provider.invocations.isEmpty())
            assertTrue(fixture.history.isEmpty())
        }
    }

    private inner class Fixture(scope: CoroutineScope) {
        var selection = TranslationSelectionSnapshot(initial, 10)
        val history = mutableListOf<TextHistoryEntry>()
        val provider = Provider()
        val controller = MobileTextTranslation(scope, { selection }, provider::translate, { 4L }, { entry, generation ->
            assertEquals(4L, generation)
            history += entry
            true
        }, { fail("Unexpected history failure") })

        suspend fun submit(source: String): Provider.Invocation {
            controller.translate(source, selection)
            val call = provider.take()
            assertTrue(controller.state.value.busy)
            return call
        }

        fun changeRoute(settings: Settings, present: Boolean = true) {
            selection = TranslationSelectionSnapshot(settings, selection.revision + 1)
            if (present) controller.onSelectionChanged(selection)
        }
    }

    private class Provider {
        class Invocation(val settings: Settings, val answer: CompletableDeferred<String> = CompletableDeferred()) {
            fun complete(text: String) { answer.complete(text) }
        }

        val invocations = mutableListOf<Invocation>()
        private val waiting = kotlinx.coroutines.channels.Channel<Invocation>(kotlinx.coroutines.channels.Channel.UNLIMITED)

        suspend fun translate(@Suppress("UNUSED_PARAMETER") text: String, settings: Settings): String {
            val call = Invocation(settings)
            invocations += call
            waiting.send(call)
            // Model a local provider that cannot interrupt its active native call.
            return withContext(NonCancellable) { call.answer.await() }
        }

        suspend fun take(): Invocation = waiting.receive()

        fun finishOutstanding() { invocations.forEach { it.complete("Fixture teardown") } }
    }

    private object FixtureCipher : SettingsSecretCipher {
        override fun encrypt(plainText: String) = "fixture:$plainText"
        override fun decrypt(cipherText: String) = cipherText.removePrefix("fixture:")
    }
}
