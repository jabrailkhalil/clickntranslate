package dev.clickn.translate.ui

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.compose.setContent
import androidx.activity.result.ActivityResultRegistry
import androidx.activity.result.ActivityResultRegistryOwner
import androidx.activity.result.contract.ActivityResultContract
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.app.ActivityOptionsCompat
import androidx.core.content.FileProvider
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.lifecycle.viewModelScope
import androidx.room.Room
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.appcontext.InstalledAppCatalog
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SettingsSecretCipher
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.TranslationGlossaryDatabase
import dev.clickn.translate.glossary.TranslationGlossaryRepository
import dev.clickn.translate.translate.TranslationMemoryDatabase
import dev.clickn.translate.translate.TranslationMemoryRepository
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.json.JSONArray
import org.json.JSONObject

@RunWith(AndroidJUnit4::class)
class GlossaryAddJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    private class ScreenFixture(
        val context: Context,
        val glossary: TranslationGlossaryDatabase,
        val exits: AtomicInteger,
        val opens: AtomicInteger,
        val requestedDocument: AtomicReference<Intent?>,
        val output: File,
        val importFile: File,
        val capture: (String) -> Unit,
    ) {
        fun text(id: Int, vararg arguments: Any) = context.getString(id, *arguments)
        fun rows() = runBlocking { glossary.glossaryDao().listAll() }
    }

    private fun actionMatcher(label: String) = (hasText(label) or hasContentDescription(label)) and hasClickAction()

    private fun action(label: String) = compose.onNode(actionMatcher(label))

    private fun visibleControl(list: SemanticsNodeInteraction, matcher: SemanticsMatcher): SemanticsNodeInteraction {
        // The list first composes the item. Its options card can be taller than the viewport.
        list.performScrollToNode(matcher)
        return compose.onNode(matcher).performScrollTo().assertIsDisplayed()
    }

    @Test fun singleTermRequiresBothFieldsAndConfirmsReplacingAnExistingEntry() = withScreen(false) { f ->
        val list = compose.onNode(hasScrollToIndexAction())
        val inputs = compose.onAllNodes(hasSetTextAction())
        val label = f.text(R.string.settings_save)
        fun saveButton() = visibleControl(list, actionMatcher(label))
        inputs.assertCountEquals(2)
        f.capture("01-single-empty")
        saveButton().assertIsNotEnabled()
        list.performScrollToIndex(0)
        inputs[0].performTextReplacement("Fixture term")
        saveButton().assertIsNotEnabled()
        list.performScrollToIndex(0)
        inputs[1].performTextReplacement("Новая запись")
        saveButton().assertIsEnabled()
        list.performScrollToIndex(0)
        f.capture("02-single-ready")
        saveButton().performClick()
        compose.waitUntil(5_000) { compose.onAllNodesWithText(f.text(R.string.glossary_duplicate_title)).fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText(f.text(R.string.glossary_duplicate_title)).assertIsDisplayed()
        f.capture("03-duplicate")
        Espresso.pressBack()
        assertEquals("Старая запись", f.rows().single().targetTerm)
        saveButton().performClick()
        action(f.text(R.string.glossary_duplicate_overwrite)).performClick()
        compose.waitUntil(8_000) { f.exits.get() == 1 }
        val updated = f.rows().single()
        assertEquals("Новая запись", updated.targetTerm)
        assertEquals("Fixture term", updated.sourceTerm)
        assertEquals("en", updated.sourceLang)
        assertEquals("ru", updated.targetLang)
        list.performScrollToIndex(0)
        inputs[0].performTextReplacement("Scoped sample")
        inputs[1].performTextReplacement("Локальная запись")
        val appButton = f.text(R.string.glossary_scope_select_app)
        visibleControl(list, actionMatcher(appButton)).performClick()
        compose.onNode(hasText(f.text(R.string.glossary_app_picker_title)) and hasAnyAncestor(isDialog())).assertIsDisplayed()
        f.capture("08-scope-picker")
        compose.onNodeWithText("Fixture Reader").performClick()
        val category = visibleControl(list, actionMatcher(f.text(R.string.glossary_category_person)))
        category.performClick()
        category.assertIsSelected()
        val matchCase = visibleControl(list, actionMatcher(f.text(R.string.glossary_case_sensitive)) and isToggleable())
        matchCase.assertIsOff().performClick()
        matchCase.assertIsOn()
        val enabled = visibleControl(list, actionMatcher(f.text(R.string.glossary_enabled)) and isToggleable())
        enabled.assertIsOn().performClick()
        enabled.assertIsOff()
        f.capture("09-scoped-term")
        saveButton().performClick()
        compose.waitUntil(8_000) { f.exits.get() == 2 }
        val scoped = f.rows().single { it.sourceTerm == "Scoped sample" }
        assertEquals("dev.fixture.reader", scoped.scopePackage)
        assertEquals("Fixture Reader", scoped.appLabel)
        assertEquals(GlossaryTermCategory.PERSON, scoped.category)
        assertTrue(scoped.caseSensitive)
        assertFalse(scoped.enabled)
    }

    @Test fun jsonImportPreviewsSelectableRowsBeforeWritingToTheDatabase() = withScreen(true) { f ->
        val choose = action(f.text(R.string.glossary_import_choose_file))
        choose.assertIsDisplayed()
        f.capture("04-import-empty")
        choose.performClick()
        compose.waitUntil(8_000) { f.opens.get() == 1 }
        val firstImport = actionMatcher(f.text(R.string.glossary_import_action_count, 1))
        compose.waitUntil(8_000) { compose.onAllNodes(firstImport).fetchSemanticsNodes().isNotEmpty() }
        compose.onNode(firstImport).assertIsEnabled()
        assertEquals(listOf("Fixture term"), f.rows().map { it.sourceTerm })
        f.capture("05-import-preview")
        val issues = actionMatcher(f.text(R.string.glossary_import_filter_problem, 1))
        val lazyList = compose.onNode(hasScrollToIndexAction())
        lazyList.performScrollToNode(issues)
        // The last tab is in a horizontal scroller inside the vertical list. A generic
        // performScrollTo can keep retrying at the edge of the tab row indefinitely.
        val tabs = compose.onNode(
            SemanticsMatcher.keyIsDefined(SemanticsProperties.HorizontalScrollAxisRange) and hasAnyDescendant(issues)
        )
        val range = tabs.fetchSemanticsNode().config[SemanticsProperties.HorizontalScrollAxisRange]
        tabs.performSemanticsAction(SemanticsActions.ScrollBy) { it(range.maxValue() - range.value(), 0f) }
        compose.onNode(issues).assertIsDisplayed().performClick().assertIsSelected()
        compose.onNodeWithText(f.text(R.string.glossary_import_status_empty_target)).assertExists()
        compose.onNodeWithText("Station").assertDoesNotExist()
        f.capture("06-import-issues")
        lazyList.performScrollToIndex(0)
        val replace = f.text(R.string.glossary_import_conflict_overwrite)
        val replaceButton = visibleControl(lazyList, hasText(replace) and isSelectable())
        replaceButton.assertIsNotSelected().performClick()
        replaceButton.assertIsSelected()
        val commit = action(f.text(R.string.glossary_import_action_count, 2))
        commit.assertIsEnabled()
        f.capture("07-import-replace")
        commit.performClick()
        compose.waitUntil(8_000) { f.rows().size == 2 }
        assertEquals(
            mapOf("Fixture term" to "Перевод из файла", "Station" to "Станция"),
            f.rows().associate { it.sourceTerm to it.targetTerm },
        )
        val request = requireNotNull(f.requestedDocument.get())
        val contract = JSONObject().put("action",request.action).put("type",request.type)
            .put("mimeTypes", JSONArray(request.getStringArrayExtra(Intent.EXTRA_MIME_TYPES)?.toList().orEmpty()))
        compose.mainClock.advanceTimeBy(8_000)
        compose.waitForIdle()
        contract.put("exitsFollowingCommit", f.exits.get())
        File(f.output,"import-contract.json").writeText(contract.toString())
    }

    @Test fun replacingAnImportWithTheSameFilenameOnlyCommitsTheLatestPreview() = withScreen(true) { f ->
        val choose = action(f.text(R.string.glossary_import_choose_file))
        val first = actionMatcher(f.text(R.string.glossary_import_action_count, 1))
        val second = actionMatcher(f.text(R.string.glossary_import_action_count, 2))
        choose.performClick()
        compose.waitUntil(8_000) { compose.onAllNodes(first).fetchSemanticsNodes().isNotEmpty() }
        compose.onNode(first).assertIsEnabled()

        f.importFile.writeText("""[{"source":"River","target":"Река"},{"source":"Forest","target":"Лес"}]""")
        choose.performClick()
        compose.waitUntil(8_000) { compose.onAllNodes(second).fetchSemanticsNodes().isNotEmpty() }
        assertEquals(2, f.opens.get())
        compose.onNode(first).assertDoesNotExist()
        assertEquals(listOf("Fixture term"), f.rows().map { it.sourceTerm })
        compose.onNode(second).assertIsEnabled().performClick()
        compose.waitUntil(8_000) { f.rows().size == 3 }
        assertEquals(
            mapOf("Fixture term" to "Старая запись", "River" to "Река", "Forest" to "Лес"),
            f.rows().associate { it.sourceTerm to it.targetTerm },
        )
    }

    private fun withScreen(batch: Boolean, verify: (ScreenFixture) -> Unit) {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val target = instrument.targetContext
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val language = args.getString("journeyLocale") ?: "en"
        require(mode.matches(Regex("[A-Za-z0-9_-]{1,40}")) && theme in setOf("light","dark") && language in setOf("en","ru"))
        val frames = File(target.filesDir, "qa-glossary-add/$mode/$theme-$language")
        check(frames.isDirectory || frames.mkdirs())
        val exportDir = File(target.cacheDir, "log_exports")
        check(exportDir.isDirectory || exportDir.mkdirs())
        val jsonFile = File(exportDir, "qa-glossary-journey.json")
        jsonFile.writeText("""[{"source":"Fixture term","target":"Перевод из файла"},{"source":"Station","target":"Станция"},{"source":"Missing","target":""}]""")
        val uri = FileProvider.getUriForFile(target, "${target.packageName}.logfileprovider", jsonFile)
        val selected = fakePicker(target, uri)
        val exits = AtomicInteger()
        val oldTag = AppLocalePrefs.read(target)
        val oldLocale = Locale.getDefault()
        val db = Room.inMemoryDatabaseBuilder(target, TranslationGlossaryDatabase::class.java).build()
        val memory = Room.inMemoryDatabaseBuilder(target, TranslationMemoryDatabase::class.java).build()
        val job = SupervisorJob()
        val preferences = File(target.cacheDir, "qa-glossary-form-${System.nanoTime()}.preferences_pb")
        val store = PreferenceDataStoreFactory.create(scope = CoroutineScope(job + Dispatchers.IO)) { preferences }
        val cipher = object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String = error("The glossary form must not write credentials")
            override fun decrypt(cipherText: String): String = error("The glossary form must not read credentials")
        }
        val repository = TranslationGlossaryRepository(db.glossaryDao())
        val model = GlossaryViewModel(repository, ForegroundAppResolver(target), InstalledAppCatalog(target),
            SettingsRepository(target, cipher, store), TranslationMemoryRepository(memory.translationMemoryDao()))
        try {
            val existing = runBlocking {
                repository.upsert(GlossaryTermEntity(sourceLang = "en", targetLang = "ru", sourceTerm = "Fixture term",
                    targetTerm = "Старая запись", createdAtMs = 100, updatedAtMs = 100))
                db.glossaryDao().listAll()
            }
            AppLocalePrefs.write(target, language)
            val localized = AppLocalePrefs.wrap(target)
            val apps = listOf(SelectableApp("dev.fixture.reader", "Fixture Reader"))
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window, activity.window.decorView).hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent {
                        CompositionLocalProvider(LocalActivityResultRegistryOwner provides selected.owner) {
                            ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                                if (batch) {
                                    GlossaryImportScreen(existing, null, apps, false, "en", "ru", model) { exits.incrementAndGet() }
                                } else {
                                    GlossaryAddScreen(null, apps, false, "en", "ru", model) { exits.incrementAndGet() }
                                }
                            }
                        }
                    }
                }
                try {
                    verify(ScreenFixture(localized, db, exits, selected.opens, selected.intent, frames, jsonFile) {
                        captureUiFixture(compose, frames, it)
                    })
                } catch (failure: Throwable) {
                    runCatching { captureUiFixture(compose, frames, if (batch) "failure-import" else "failure-single") }
                    throw failure
                }
            }
        } finally {
            model.viewModelScope.cancel()
            runBlocking { job.cancelAndJoin() }
            db.close()
            memory.close()
            preferences.delete()
            jsonFile.delete()
            AppLocalePrefs.write(target, oldTag)
            Locale.setDefault(oldLocale)
        }
    }

    private data class PickerFixture(val owner: ActivityResultRegistryOwner, val opens: AtomicInteger, val intent: AtomicReference<Intent?>)

    private fun fakePicker(context: Context, document: Uri): PickerFixture {
        val count = AtomicInteger()
        val requestedIntent = AtomicReference<Intent?>()
        val registry = object : ActivityResultRegistry() {
            override fun <I, O> onLaunch(
                requestCode: Int, contract: ActivityResultContract<I, O>, input: I, options: ActivityOptionsCompat?,
            ) {
                val intent = contract.createIntent(context, input)
                assertEquals(Intent.ACTION_OPEN_DOCUMENT, intent.action)
                requestedIntent.set(intent)
                count.incrementAndGet()
                Handler(Looper.getMainLooper()).post {
                    dispatchResult(requestCode, Activity.RESULT_OK, Intent().setData(document))
                }
            }
        }
        val owner = object : ActivityResultRegistryOwner { override val activityResultRegistry = registry }
        return PickerFixture(owner, count, requestedIntent)
    }
}
