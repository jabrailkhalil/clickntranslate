package dev.clickn.translate.ui

import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Bitmap
import android.net.Uri
import androidx.lifecycle.Lifecycle
import dev.clickn.translate.di.AppModule
import dev.clickn.translate.gallery.GalleryItemStatus
import dev.clickn.translate.gallery.GalleryTaskStatus
import dev.clickn.translate.gallery.GalleryTranslationItemEntity
import dev.clickn.translate.gallery.GalleryTranslationTaskEntity
import dev.clickn.translate.onboarding.OnboardingPrefs
import androidx.activity.compose.setContent
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.text.TextLayoutResult
import dev.clickn.translate.data.Languages
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.di.TextHistoryModule
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.tts.ttsPresetSummaryLabelRes
import java.net.InetAddress
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class HomeInteractionsDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    private fun saveFixture(name: String) {
        val remote = InstrumentationRegistry.getInstrumentation()
        compose.waitForIdle()
        remote.waitForIdleSync()
        // Compose can be idle while WindowManager is still rotating the whole display.
        // Sample the app area over several frames before archiving the full-resolution screenshot.
        fun appPixels(bitmap: Bitmap): IntArray {
            val thumbnail = Bitmap.createScaledBitmap(bitmap, 96, 96, true)
            val readable = if (thumbnail.config == Bitmap.Config.HARDWARE) thumbnail.copy(Bitmap.Config.ARGB_8888, false) else thumbnail
            try {
                return IntArray(96 * 76).also { readable.getPixels(it, 0, 96, 0, 10, 96, 76) }
            } finally {
                if (readable !== thumbnail) readable.recycle()
                if (thumbnail !== bitmap) thumbnail.recycle()
            }
        }
        var previous: IntArray? = null
        var steady = 0
        val until = android.os.SystemClock.uptimeMillis() + 6_000
        while (android.os.SystemClock.uptimeMillis() < until) {
            val shot = requireNotNull(remote.uiAutomation.takeScreenshot())
            try {
                val sample = appPixels(shot)
                steady = if (sample.contentEquals(previous)) steady + 1 else 0
                previous = sample
                if (steady >= 2) {
                    java.io.File(remote.targetContext.filesDir, "qa-home-" + name + ".png").outputStream().use {
                        assertTrue(shot.compress(Bitmap.CompressFormat.PNG, 100, it))
                    }
                    return
                }
            } finally { shot.recycle() }
            android.os.SystemClock.sleep(120)
        }
        fail("The display was still animating while capturing " + name)
    }

    @Test fun carouselAcceptsAnAccessibleJumpAndIgnoresExternalSelectionChanges() {
        val models = listOf(TranslationPreset("first", "Alpha"), TranslationPreset("second", "Beta", sourceLang = "zh-TW", targetLang = "zh-CN"),
            TranslationPreset("third", "Gamma", sourceLang = Languages.AUTO.code, targetLang = "en"))
        val active = mutableStateOf("first")
        val applied = mutableListOf<String>()
        var blocked = 0
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    val density = LocalDensity.current.density
                    CompositionLocalProvider(LocalDensity provides Density(density, 1.7f), LocalLayoutDirection provides LayoutDirection.Ltr) {
                        ClickTranslateTheme {
                            Surface(Modifier.fillMaxSize()) {
                                Box(Modifier.fillMaxSize().safeDrawingPadding()) {
                                    PresetCarousel(models, active.value, mapOf("first" to emptyList(), "third" to emptyList()),
                                        onPresetSelected = { applied += it.id; active.value = it.id }, onPresetBlocked = { blocked++ })
                                }
                            }
                        }
                    }
                }
            }
            compose.onNodeWithTag("preset-first").assertIsSelected()
            compose.runOnIdle { active.value = "third" }
            compose.onNodeWithTag("preset-third").assertIsDisplayed().assertIsSelected()
            var statusBarHeight = 0
            scenario.onActivity { activity ->
                val insets = androidx.core.view.ViewCompat.getRootWindowInsets(activity.window.decorView)
                statusBarHeight = requireNotNull(insets).getInsets(androidx.core.view.WindowInsetsCompat.Type.statusBars()).top
            }
            val centered = compose.onNodeWithTag("preset-third").fetchSemanticsNode()
            assertTrue("Preset sits behind the status bar: " + centered.boundsInWindow, centered.boundsInWindow.top >= statusBarHeight)
            fun checkDirection(preset: TranslationPreset) {
                val labels = AppLocalePrefs.wrap(InstrumentationRegistry.getInstrumentation().targetContext)
                val names = Languages.nameOf(labels, preset.sourceLang) + " → " + Languages.nameOf(labels, preset.targetLang)
                val codes = preset.sourceLang.uppercase(java.util.Locale.ROOT) + " → " + preset.targetLang.uppercase(java.util.Locale.ROOT)
                val node = compose.onNodeWithTag("preset-direction-" + preset.id, useUnmergedTree = true).assertIsDisplayed()
                val description = node.fetchSemanticsNode().config[SemanticsProperties.ContentDescription].joinToString()
                assertTrue(description, description.contains(names))
                node.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val layouts = mutableListOf<TextLayoutResult>()
                    assertTrue(read(layouts))
                    val layout = layouts.single()
                    val visible = layout.layoutInput.text.text
                    val input = layout.layoutInput
                    val measure = androidx.compose.ui.text.TextMeasurer(input.fontFamilyResolver, input.density, input.layoutDirection)
                    val available = androidx.compose.ui.unit.Constraints(maxWidth = layout.size.width, maxHeight = input.constraints.maxHeight)
                    val fullNames = measure.measure(names, style = input.style, maxLines = 2, constraints = available)
                    val completeNames = !fullNames.hasVisualOverflow && fullNames.getLineEnd(fullNames.lineCount - 1, visibleEnd = true) == names.length
                    if (completeNames) assertTrue("Both names fit the measured card: " + names + ", shown: " + visible, visible.contains(names))
                    else assertEquals("Use both language codes at " + available, codes, visible)
                    val paragraphs = layout.multiParagraph
                    val detail = "Direction '" + visible + "', size=" + layout.size + ", paragraph=" +
                        paragraphs.width + "x" + paragraphs.height + ", constraints=" + layout.layoutInput.constraints +
                        ", lines=" + layout.lineCount + ", font=" + layout.layoutInput.style.fontSize
                    assertFalse(detail, layout.hasVisualOverflow)
                    assertEquals(detail, visible.length, layout.getLineEnd(layout.lineCount - 1, visibleEnd = true))
                    val lastGlyph = layout.getBoundingBox(visible.lastIndex)
                    assertTrue(detail + ", final glyph=" + lastGlyph,
                        lastGlyph.left >= 0f && lastGlyph.right <= layout.size.width && lastGlyph.bottom <= layout.size.height)
                }
                val speech = labels.getString(R.string.preset_quick_summary_format, "", "", "", "",
                    labels.getString(ttsPresetSummaryLabelRes(preset.ttsEnabled, preset.ttsProvider))).lineSequence().last()
                val speechRow = hasText(speech) and hasAnyAncestor(hasTestTag("preset-" + preset.id))
                compose.onNode(speechRow, useUnmergedTree = true).assertIsDisplayed()
                    .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                        val results = mutableListOf<TextLayoutResult>()
                        assertTrue(read(results))
                        assertFalse("The language pair displaced the speech row: " + speech, results.single().didOverflowHeight)
                    }
            }
            saveFixture("preset-170")
            checkDirection(models[2])
            compose.runOnIdle { assertTrue(applied.isEmpty()); assertEquals(0, blocked) }
            val anchor = presetCarouselInitialPage(3, 0)
            compose.onNodeWithTag("preset-pages").performScrollToIndex(anchor)
            compose.waitUntil(5_000) { applied == listOf("first") }
            compose.onNodeWithTag("preset-first").assertIsSelected()
            val pages = compose.onNodeWithTag("preset-pages")
            compose.waitForIdle()
            pages.performTouchInput { swipe(start = percentOffset(.72f, .5f), end = percentOffset(.19f, .5f), durationMillis = 480) }
            compose.waitForIdle()
            compose.mainClock.advanceTimeBy(900)
            compose.waitForIdle()
            val nodes = compose.onRoot(useUnmergedTree = true).printToString()
            compose.runOnIdle { assertEquals("Expected the unavailable next page; applied=" + applied + ", tree=" + nodes, 1, blocked) }
            compose.runOnIdle { assertEquals(listOf("first"), applied); assertEquals("first", active.value) }
            checkDirection(models[1])
        }
    }

    @Test fun languagePickerKeepsPinnedOrderAndRemembersOnlyTheSourceThatWasPicked() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val stored = app.settingsRepository
        val previous = runBlocking { stored.get() }
        val prefs = app.getSharedPreferences("language_picker", android.content.Context.MODE_PRIVATE)
        val savedRecent = prefs.getString("source", null)
        val savedTargets = dev.clickn.translate.data.RecentLanguageChoices.read(app, false)
        val onboarding = app.getSharedPreferences("onboarding", android.content.Context.MODE_PRIVATE)
        val savedSetup = onboarding.all["completed_v4"] as? Boolean
        try {
            OnboardingPrefs.markCompleted(app)
            prefs.edit().putString("source", "de,es").commit()
            runBlocking { stored.update { it.copy(translatorEngine = TranslatorEngine.LIBRETRANSLATE,
                sourceLang = "ru", targetLang = "en", pinnedLanguages = listOf("es", "ru")) } }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                lateinit var labels: android.content.Context
                scenario.onActivity { labels = AppLocalePrefs.uiContext(it) }
                fun waitFor(matcher: SemanticsMatcher) = compose.waitUntil(15_000) {
                    compose.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty()
                }
                val navigateText = hasClickAction() and hasText(labels.getString(R.string.mobile_nav_text))
                waitFor(navigateText)
                compose.onNode(navigateText).performClick()
                val languageRow = SemanticsMatcher.expectValue(SemanticsProperties.Role, androidx.compose.ui.semantics.Role.RadioButton)
                fun row(code: String) = languageRow and hasText(code) and hasClickAction()
                val scrollable = hasScrollToIndexAction() and SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange)
                val sheetRows = scrollable and SemanticsMatcher.keyIsDefined(SemanticsProperties.SelectableGroup)
                fun openSource() {
                    val source = hasText(labels.getString(R.string.mobile_source)) and hasClickAction()
                    waitFor(scrollable)
                    compose.onNode(scrollable).performScrollToNode(source)
                    compose.onNode(source).performClick()
                    waitFor(sheetRows)
                }
                openSource()
                val list = compose.onNode(sheetRows)
                val index = list.fetchSemanticsNode().config[SemanticsProperties.IndexForKey]
                val pinned = R.string.language_list_pinned
                val recent = R.string.language_list_recent
                val all = R.string.language_list_all
                val expected = listOf<Any>("auto", pinned, "es", "ru", recent, "de", all)
                expected.forEachIndexed { position, key ->
                    assertEquals("Position of " + key, position, index(key))
                    list.performScrollToKey(key)
                    val matcher = if (key is Int) hasText(labels.getString(key)) else row(key as String)
                    compose.onNode(matcher).assertIsDisplayed()
                }
                val search = compose.onNode(hasSetTextAction() and hasText(labels.getString(R.string.lang_picker_search_placeholder)))
                search.performTextReplacement("no-such-language-987")
                compose.onNodeWithText(labels.getString(R.string.lang_picker_no_match)).assertIsDisplayed()
                compose.onAllNodes(languageRow).assertCountEquals(0)
                search.performTextReplacement("fr")
                compose.onNode(row("fr")).assertIsDisplayed().performClick()
                compose.waitUntil(10_000) { runBlocking { stored.get() }.sourceLang == "fr" }
                assertEquals(listOf("fr", "de", "es"), dev.clickn.translate.data.RecentLanguageChoices.read(app, true))
                assertEquals(savedTargets, dev.clickn.translate.data.RecentLanguageChoices.read(app, false))
                openSource()
                compose.onNode(sheetRows).performScrollToKey("fr")
                compose.onNode(row("fr")).assertIsSelected()
            }
        } finally {
            val editor = prefs.edit()
            if (savedRecent == null) editor.remove("source") else editor.putString("source", savedRecent)
            editor.commit()
            if (savedSetup == null) onboarding.edit().remove("completed_v4").commit()
            else onboarding.edit().putBoolean("completed_v4", savedSetup).commit()
            runBlocking { stored.update { it.copy(sourceLang = previous.sourceLang, targetLang = previous.targetLang,
                translatorEngine = previous.translatorEngine, pinnedLanguages = previous.pinnedLanguages) } }
        }
    }

    @Test fun grantingOverlaySwitchesFromThePermissionActionToCaptureAndPreservesHelp() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val labels = AppLocalePrefs.wrap(app)
        val permission = mutableStateOf(false)
        var grants = 0
        var help = 0
        ActivityScenario.launch(MainActivity::class.java).use { activity ->
            activity.onActivity { host ->
                host.setContent { ClickTranslateTheme {
                    HomeCaptureActions(androidx.compose.ui.Modifier, permission.value, false,
                        dev.clickn.translate.capture.CaptureStartMode.SYSTEM,
                        dev.clickn.translate.shizuku.ShizukuCapabilities.Availability.NOT_INSTALLED,
                        requestingPermission = false, onPermission = { grants++ }, onOpenOnboarding = { help++ })
                } }
            }
            val grant = hasText(labels.getString(R.string.main_action_grant_overlay_first)) and hasClickAction()
            val guide = hasText(labels.getString(R.string.main_help)) and hasClickAction()
            compose.onNode(grant).assertIsDisplayed().performClick()
            compose.onNode(guide).assertIsDisplayed().performClick()
            compose.runOnIdle { permission.value = true }
            compose.onNode(grant).assertDoesNotExist()
            val mode = labels.getString(R.string.main_capture_system)
            compose.onNodeWithText(labels.getString(R.string.main_action_start_format, mode)).assertIsEnabled()
            compose.onNode(guide).assertIsDisplayed().performClick()
            compose.runOnIdle { assertEquals(1, grants); assertEquals(2, help) }
        }
    }

    @Test fun clearingAnInFlightRequestAndReopeningHistoryUsesOnlyTheAcceptedResponse() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val stored = app.settingsRepository
        val previous = runBlocking { stored.get() }
        val strings = AppLocalePrefs.wrap(app)
        val id = UUID.randomUUID().toString()
        val abandoned = "outgoing-" + id
        val fresh = "confirmed-" + id
        val staleOutput = "obsolete-" + id
        val finalOutput = "translated-" + id
        val received = CountDownLatch(1)
        val release = CountDownLatch(1)
        val engine = TranslatorEngine.LIBRETRANSLATE
        val database = TextHistoryModule.database(app)
        MockWebServer().use { server ->
            server.dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse {
                    if (request.path != "/translate") return MockResponse().setResponseCode(404)
                    val source = JSONObject(request.body.readUtf8()).getString("q")
                    val response = when (source) {
                        abandoned -> { received.countDown(); release.await(20, TimeUnit.SECONDS); staleOutput }
                        fresh -> finalOutput
                        else -> return MockResponse().setResponseCode(400)
                    }
                    return MockResponse().setHeader("Content-Type", "application/json")
                        .setBody(JSONObject().put("translatedText", response).toString())
                }
            }
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            try {
                runBlocking { stored.update { it.copy(translatorEngine = engine, sourceLang = "en", targetLang = "ru",
                    libreTranslateBaseUrl = "http://127.0.0.1:" + server.port, libreTranslateApiKey = "") } }
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    lateinit var vm: MobileViewModel
                    scenario.onActivity { activity ->
                        vm = ViewModelProvider(activity)[MobileViewModel::class.java]
                        activity.setContent { ClickTranslateTheme { MobileShell({}, {}, {}, {}, {}, {}, {}, viewModel = vm) } }
                    }
                    fun action(text: Int) = hasText(strings.getString(text)) and hasClickAction()
                    val list = compose.onNode(hasScrollToIndexAction() and SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange))
                    fun tapInList(text: Int) {
                        val match = action(text) and isEnabled()
                        list.performScrollToNode(match)
                        compose.onNode(match).performClick()
                    }
                    fun type(value: String) {
                        list.performScrollToNode(hasSetTextAction())
                        compose.onNode(hasSetTextAction()).performTextReplacement(value)
                    }
                    compose.waitUntil(12_000) { compose.onAllNodes(action(R.string.mobile_nav_text)).fetchSemanticsNodes().isNotEmpty() }
                    compose.onNode(action(R.string.mobile_nav_text)).performClick()
                    type(abandoned)
                    compose.waitUntil(8_000) { !vm.modelState.value.checking }
                    tapInList(R.string.mobile_translate)
                    assertTrue("Pending translation reached the fixture", received.await(10, TimeUnit.SECONDS))
                    tapInList(R.string.mobile_clear)
                    compose.runOnIdle { assertEquals(MobileTranslationState(), vm.translation.value) }
                    release.countDown()
                    type(fresh)
                    tapInList(R.string.mobile_translate)
                    compose.waitUntil(10_000) { vm.translation.value.result == finalOutput }
                    list.performScrollToNode(hasText(finalOutput))
                    compose.onNodeWithText(finalOutput).assertIsDisplayed()
                    val sources = runBlocking { database.historyDao().listAll().map { it.source } }
                    assertTrue(fresh in sources)
                    assertFalse(abandoned in sources)

                    runBlocking { stored.update { it.copy(sourceLang = "de", targetLang = "fr") } }
                    compose.onNode(action(R.string.mobile_nav_history)).performClick()
                    val entry = hasText(fresh) and hasClickAction()
                    list.performScrollToNode(entry)
                    compose.onNode(entry).performClick()
                    compose.onNode(action(R.string.mobile_history_use_source)).performClick()
                    list.performScrollToNode(hasSetTextAction())
                    compose.onNode(hasSetTextAction()).assertTextContains(fresh)
                    compose.waitUntil(7_000) { vm.settings.value?.let { it.sourceLang == "en" && it.targetLang == "ru" } == true }
                    compose.runOnIdle { assertEquals(MobileTranslationState(), vm.translation.value) }
                    assertEquals(listOf("en", "ru"), runBlocking { stored.get().let { listOf(it.sourceLang, it.targetLang) } })
                }
            } finally {
                release.countDown()
                try {
                    runBlocking {
                        for (row in listOf(fresh, abandoned)) database.historyDao().deletePrevious(row, "en", "ru", engine.name)
                        stored.update { it.copy(translatorEngine = previous.translatorEngine, sourceLang = previous.sourceLang,
                            targetLang = previous.targetLang, libreTranslateApiKey = previous.libreTranslateApiKey,
                            libreTranslateBaseUrl = previous.libreTranslateBaseUrl) }
                    }
                } finally { database.close() }
            }
        }
    }
    @Test fun savedGalleryResultAndItsFilterSurviveBackgroundLocaleAndRotation() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext
        val previousLocale = AppLocalePrefs.read(app)
        val onboarding = app.getSharedPreferences("onboarding", android.content.Context.MODE_PRIVATE)
        val previousSetup = onboarding.all["completed_v4"] as? Boolean
        val database = AppModule.provideGalleryTranslationDatabase(app)
        val dao = database.galleryTranslationDao()
        val id = UUID.randomUUID().toString()
        val marker = "OCR-" + id.take(8)
        val source = "Original " + id.take(8)
        val translation = "Traduction " + id.take(8)
        val now = System.currentTimeMillis()
        val image = java.io.File.createTempFile("gallery-lifecycle-", ".png", app.cacheDir)
        try {
            val picture = Bitmap.createBitmap(16, 16, Bitmap.Config.ARGB_8888)
            try {
                picture.eraseColor(android.graphics.Color.WHITE)
                image.outputStream().use { assertTrue(picture.compress(Bitmap.CompressFormat.PNG, 100, it)) }
            } finally { picture.recycle() }
            val task = GalleryTranslationTaskEntity(id = id, createdAtMs = now, status = GalleryTaskStatus.SUCCEEDED,
                sourceLang = "en", targetLang = "fr", ocrEngine = marker, translatorEngine = "ML_KIT",
                presetName = "", settingsSnapshotJson = "{}", totalCount = 1, completedCount = 1, successCount = 1)
            val item = GalleryTranslationItemEntity(id = "page-" + id, taskId = id, position = 0, sourceUri = Uri.fromFile(image).toString(),
                localPath = image.path, displayName = "picture.png", status = GalleryItemStatus.SUCCEEDED,
                sourceText = source, translatedText = translation, originalWidth = 16, originalHeight = 16, updatedAtMs = now)
            runBlocking { dao.insertTaskWithItems(task, listOf(item)) }
            OnboardingPrefs.markCompleted(app)
            fun resource(res: Int) = AppLocalePrefs.wrap(app).getString(res)
            fun waitFor(matcher: SemanticsMatcher) = compose.waitUntil(15_000) {
                compose.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty()
            }
            fun action(res: Int) = hasText(resource(res)) and hasClickAction()
            fun verticalList() = compose.onNode(hasScrollToIndexAction() and
                SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange))
            fun filter() = hasText(AppLocalePrefs.wrap(app).getString(R.string.gallery_task_success_count, 1)) and
                SemanticsMatcher.expectValue(SemanticsProperties.Role, androidx.compose.ui.semantics.Role.Tab)
            fun verifyResult() {
                waitFor(hasText(resource(R.string.gallery_task_detail_title)))
                waitFor(hasScrollToIndexAction())
                verticalList().performScrollToNode(filter())
                compose.onNode(filter()).assertIsSelected()
                verticalList().performScrollToNode(hasText(translation))
                compose.onNodeWithText(source).assertExists()
                compose.onNodeWithText(translation).assertIsDisplayed()
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                waitFor(action(R.string.mobile_nav_history))
                compose.onNode(action(R.string.mobile_nav_history)).performClick()
                verticalList().performScrollToNode(action(R.string.mobile_image_history))
                compose.onNode(action(R.string.mobile_image_history)).performClick()
                waitFor(hasText(resource(R.string.gallery_tasks_title)))
                val row = hasText(marker, substring = true) and hasClickAction()
                waitFor(row)
                compose.onNode(row).performClick()
                waitFor(hasText(resource(R.string.gallery_task_detail_title)))
                waitFor(hasScrollToIndexAction())
                verticalList().performScrollToNode(filter())
                compose.onNode(filter()).performClick()
                verifyResult()
                scenario.moveToState(Lifecycle.State.CREATED)
                scenario.moveToState(Lifecycle.State.RESUMED)
                verifyResult()
                val nextLanguage = if (AppLocalePrefs.wrap(app).resources.configuration.locales[0].language == "ru") "en" else "ru"
                scenario.onActivity { AppLocalePrefs.write(it, nextLanguage) }
                verifyResult()
                val orientation = app.resources.configuration.orientation
                val landscape = orientation != Configuration.ORIENTATION_LANDSCAPE
                var previousRequest = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                scenario.onActivity { activity ->
                    previousRequest = activity.requestedOrientation
                    activity.requestedOrientation = if (landscape) ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                }
                val targetOrientation = if (landscape) Configuration.ORIENTATION_LANDSCAPE else Configuration.ORIENTATION_PORTRAIT
                try {
                    compose.waitUntil(15_000) { app.resources.configuration.orientation == targetOrientation }
                    verifyResult()
                    saveFixture("gallery-result-rotated")
                } finally {
                    scenario.onActivity { it.requestedOrientation = if (landscape) ActivityInfo.SCREEN_ORIENTATION_PORTRAIT else ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE }
                    compose.waitUntil(15_000) { app.resources.configuration.orientation == orientation }
                    scenario.onActivity { it.requestedOrientation = previousRequest }
                }
            }
        } finally {
            AppLocalePrefs.write(app, previousLocale)
            if (previousSetup == null) onboarding.edit().remove("completed_v4").commit()
            else onboarding.edit().putBoolean("completed_v4", previousSetup).commit()
            try { runBlocking { dao.deleteTask(id) } } finally { database.close(); image.delete() }
        }
    }
}
