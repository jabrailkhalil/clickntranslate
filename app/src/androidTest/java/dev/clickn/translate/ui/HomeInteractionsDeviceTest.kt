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
import androidx.compose.ui.semantics.SemanticsNode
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

    // In Compose 1.7, fetching roots waits for Espresso on the instrumentation thread.
    // Fetch using a read-free predicate, then match and inspect the attached nodes on their UI thread.
    private fun <T> inspectNodes(
        matcher: SemanticsMatcher, unmerged: Boolean = false, inspect: (List<SemanticsNode>) -> T,
    ): T {
        val candidates = compose.onAllNodes(SemanticsMatcher("all nodes") { true }, useUnmergedTree = unmerged)
            .fetchSemanticsNodes(atLeastOneRootRequired = false)
        return compose.runOnUiThread {
            inspect(candidates.filter { node -> node.layoutInfo.isAttached && node.layoutInfo.isPlaced && matcher.matches(node) })
        }
    }

    private fun waitForVisible(matcher: SemanticsMatcher) = compose.waitUntil(15_000) {
        inspectNodes(matcher) { nodes -> nodes.count { !it.boundsInWindow.isEmpty } == 1 }
    }

    private fun <T> inspectNode(matcher: SemanticsMatcher, unmerged: Boolean = false, inspect: (SemanticsNode) -> T): T =
        inspectNodes(matcher, unmerged) { nodes -> inspect(nodes.single { !it.boundsInWindow.isEmpty }) }

    private fun clickVisible(matcher: SemanticsMatcher) {
        waitForVisible(matcher)
        inspectNode(matcher) { node -> assertTrue(requireNotNull(node.config[SemanticsActions.OnClick].action).invoke()) }
    }

    private fun scrollToIndex(list: SemanticsMatcher, index: Int) {
        inspectNode(list) { assertTrue(requireNotNull(it.config[SemanticsActions.ScrollToIndex].action).invoke(index)) }
    }

    private fun assertSelected(matcher: SemanticsMatcher) {
        waitForVisible(matcher)
        assertTrue(inspectNode(matcher) { it.config[SemanticsProperties.Selected] })
    }

    private fun scrollToKey(list: SemanticsMatcher, key: Any): Int = inspectNode(list) { node ->
        val index = node.config[SemanticsProperties.IndexForKey].invoke(key)
        assertTrue("Missing list key " + key, index >= 0)
        assertTrue(requireNotNull(node.config[SemanticsActions.ScrollToIndex].action).invoke(index))
        index
    }

    private fun saveFixture(name: String) {
        val dir = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
        compose.captureStableFrame(java.io.File(dir, "qa-home-" + name + ".png"))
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
            assertSelected(hasTestTag("preset-first"))
            compose.runOnIdle { active.value = "third" }
            assertSelected(hasTestTag("preset-third"))
            var statusBarHeight = 0
            scenario.onActivity { activity ->
                val insets = androidx.core.view.ViewCompat.getRootWindowInsets(activity.window.decorView)
                statusBarHeight = requireNotNull(insets).getInsets(androidx.core.view.WindowInsetsCompat.Type.statusBars()).top
            }
            val centered = inspectNode(hasTestTag("preset-third")) { it.boundsInWindow }
            assertTrue("Preset sits behind the status bar: " + centered, centered.top >= statusBarHeight)
            fun checkDirection(preset: TranslationPreset) {
                val labels = AppLocalePrefs.wrap(InstrumentationRegistry.getInstrumentation().targetContext)
                val names = Languages.nameOf(labels, preset.sourceLang) + " → " + Languages.nameOf(labels, preset.targetLang)
                val codes = preset.sourceLang.uppercase(java.util.Locale.ROOT) + " → " + preset.targetLang.uppercase(java.util.Locale.ROOT)
                inspectNode(hasTestTag("preset-direction-" + preset.id), unmerged = true) { node ->
                    val description = node.config[SemanticsProperties.ContentDescription].joinToString()
                    assertTrue(description, description.contains(names))
                    val read = requireNotNull(node.config[SemanticsActions.GetTextLayoutResult].action)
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
                val state = labels.getString(ttsPresetSummaryLabelRes(preset.ttsEnabled, preset.ttsProvider))
                val speech = labels.getString(R.string.preset_quick_summary_format, "", "", "", "", state).lineSequence().last()
                inspectNode(hasTestTag("preset-speech-" + preset.id), unmerged = true) { node ->
                    assertTrue(speech, speech in node.config[SemanticsProperties.ContentDescription])
                    val results = mutableListOf<TextLayoutResult>()
                    assertTrue(requireNotNull(node.config[SemanticsActions.GetTextLayoutResult].action).invoke(results))
                    val layout = results.single()
                    assertTrue(speech, layout.layoutInput.text.text.contains(state))
                    assertFalse("The language pair displaced the speech row: " + speech, layout.didOverflowHeight)
                    assertFalse("Speech state hidden at 170%: " + speech, layout.isLineEllipsized(0))
                }
            }
            saveFixture("preset-170")
            checkDirection(models[2])
            // Both values fit at 170%, even though the full captions do not.
            val selected = models[2]
            val resources = AppLocalePrefs.wrap(InstrumentationRegistry.getInstrumentation().targetContext)
            fun checkService(tag: String, value: String) {
                inspectNode(hasTestTag(tag + selected.id), unmerged = true) { node ->
                    val full = node.config[SemanticsProperties.ContentDescription].joinToString()
                    assertTrue(full, full.contains(value) && full.length > value.length)
                    val layouts = mutableListOf<TextLayoutResult>()
                    assertTrue(requireNotNull(node.config[SemanticsActions.GetTextLayoutResult].action).invoke(layouts))
                    val layout = layouts.single()
                    val text = layout.layoutInput.text.text
                    assertTrue("Missing service value in $text", text.contains(value))
                    assertFalse("Service value hidden at 170%: $text", layout.isLineEllipsized(0) || layout.didOverflowHeight)
                }
            }
            checkService("preset-ocr-", resources.getString(ocrEngineLabelRes(selected.ocrEngine)))
            checkService("preset-translator-", selected.model)
            compose.runOnIdle { assertTrue(applied.isEmpty()); assertEquals(0, blocked) }
            val anchor = presetCarouselInitialPage(3, 0)
            scrollToIndex(hasTestTag("preset-pages"), anchor)
            compose.waitUntil(5_000) { compose.runOnUiThread { applied == listOf("first") } }
            assertSelected(hasTestTag("preset-first"))
            val pages = compose.onNodeWithTag("preset-pages")
            compose.waitForIdle()
            pages.performTouchInput { swipe(start = percentOffset(.72f, .5f), end = percentOffset(.19f, .5f), durationMillis = 480) }
            compose.waitForIdle()
            compose.mainClock.advanceTimeBy(900)
            compose.waitForIdle()
            val nodes = inspectNodes(SemanticsMatcher.keyIsDefined(SemanticsProperties.TestTag), unmerged = true) {
                it.map { node -> node.config[SemanticsProperties.TestTag] }
            }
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
                val navigateText = hasClickAction() and hasText(labels.getString(R.string.mobile_nav_text))
                clickVisible(navigateText)
                val languageRow = SemanticsMatcher.expectValue(SemanticsProperties.Role, androidx.compose.ui.semantics.Role.RadioButton)
                fun row(code: String) = languageRow and hasText(code) and hasClickAction()
                val scrollable = hasScrollToIndexAction() and SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange)
                val sheetRows = scrollable and SemanticsMatcher.keyIsDefined(SemanticsProperties.SelectableGroup)
                fun openSource() {
                    val source = hasText(labels.getString(R.string.mobile_source)) and hasClickAction()
                    waitForVisible(scrollable)
                    scrollToIndex(scrollable, 0)
                    clickVisible(source)
                    waitForVisible(sheetRows)
                }
                openSource()
                val pinned = R.string.language_list_pinned
                val recent = R.string.language_list_recent
                val all = R.string.language_list_all
                val expected = listOf<Any>("auto", pinned, "es", "ru", recent, "de", all)
                expected.forEachIndexed { position, key ->
                    assertEquals("Position of " + key, position, scrollToKey(sheetRows, key))
                    val matcher = if (key is Int) hasText(labels.getString(key)) else row(key as String)
                    waitForVisible(matcher)
                }
                val search = compose.onNode(hasSetTextAction() and hasText(labels.getString(R.string.lang_picker_search_placeholder)))
                search.performTextReplacement("no-such-language-987")
                waitForVisible(hasText(labels.getString(R.string.lang_picker_no_match)))
                assertEquals(0, inspectNodes(languageRow) { it.size })
                search.performTextReplacement("fr")
                clickVisible(row("fr"))
                compose.waitUntil(10_000) { runBlocking { stored.get() }.sourceLang == "fr" }
                assertEquals(listOf("fr", "de", "es"), dev.clickn.translate.data.RecentLanguageChoices.read(app, true))
                assertEquals(savedTargets, dev.clickn.translate.data.RecentLanguageChoices.read(app, false))
                openSource()
                scrollToKey(sheetRows, "fr")
                assertSelected(row("fr"))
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

    @Test fun changingSakuraTargetAsksForAServiceBeforeSendingOrSavingText() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val stored = app.settingsRepository
        val previous = runBlocking { stored.get() }
        val strings = AppLocalePrefs.wrap(app)
        val marker = "offline-only-" + UUID.randomUUID()
        val database = TextHistoryModule.database(app)
        MockWebServer().use { server ->
            server.enqueue(MockResponse().setResponseCode(401))
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            try {
                runBlocking {
                    stored.update { it.copy(translatorEngine = TranslatorEngine.LOCAL_SAKURA,
                        sourceLang = "ja", targetLang = "zh-CN", baseUrl = "http://127.0.0.1:" + server.port + "/v1",
                        apiKey = "fixture-only", model = "test-model") }
                }
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    lateinit var vm: MobileViewModel
                    scenario.onActivity { activity ->
                        vm = ViewModelProvider(activity)[MobileViewModel::class.java]
                        activity.setContent {
                            ClickTranslateTheme {
                                MobileShell({}, {}, {}, {}, {}, {}, {},
                                    onShowFloatingButton = { activity.moveTaskToBack(true) }, viewModel = vm)
                            }
                        }
                    }
                    val tab = hasText(strings.getString(R.string.mobile_nav_text)) and hasClickAction()
                    waitForVisible(tab)
                    compose.onNode(tab).performClick()
                    compose.waitUntil(10_000) { vm.settings.value?.targetLang == "zh-CN" }
                    compose.runOnIdle {
                        vm.selectTranslation { mobileLanguagePair(it, source = false, code = "ru") }
                    }
                    compose.waitUntil(10_000) { vm.settings.value?.targetLang == "ru" && !vm.modelState.value.checking }
                    val list = compose.onNode(hasScrollToIndexAction() and
                        SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange))
                    list.performScrollToNode(hasSetTextAction())
                    compose.onNode(hasSetTextAction()).performTextReplacement(marker)
                    val warning = hasText(strings.getString(R.string.sakura_pair_action))
                    list.performScrollToNode(warning)
                    compose.onNode(warning).assertIsDisplayed()
                    val submit = hasText(strings.getString(R.string.mobile_translate)) and hasClickAction() and isEnabled()
                    compose.scrollToControl(list, submit).performClick()
                    waitForVisible(hasText(strings.getString(R.string.mobile_select_service)))
                    compose.runOnIdle { assertEquals(MobileTranslationState(), vm.translation.value) }
                    assertEquals(TranslatorEngine.LOCAL_SAKURA, runBlocking { stored.get().translatorEngine })
                    assertFalse(runBlocking { database.historyDao().listAll().any { it.source == marker } })
                    assertEquals(0, server.requestCount)
                }
            } finally {
                try {
                    runBlocking {
                        stored.update { it.copy(translatorEngine = previous.translatorEngine,
                            sourceLang = previous.sourceLang, targetLang = previous.targetLang,
                            baseUrl = previous.baseUrl, apiKey = previous.apiKey, model = previous.model) }
                    }
                } finally { database.close() }
            }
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
                        activity.setContent {
                            ClickTranslateTheme {
                                MobileShell({}, {}, {}, {}, {}, {}, {},
                                    onShowFloatingButton = { activity.moveTaskToBack(true) }, viewModel = vm)
                            }
                        }
                    }
                    fun action(text: Int) = hasText(strings.getString(text)) and hasClickAction()
                    val list = compose.onNode(hasScrollToIndexAction() and SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange))
                    fun tapInList(text: Int) {
                        val match = action(text) and isEnabled()
                        compose.scrollToControl(list, match).performClick()
                    }
                    fun type(value: String) {
                        list.performScrollToNode(hasSetTextAction())
                        val editor = compose.onNode(hasSetTextAction())
                        editor.assertIsDisplayed().performTextReplacement(value)
                        editor.assertTextContains(value)
                    }
                    waitForVisible(action(R.string.mobile_nav_text))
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
                    waitForVisible(hasText(finalOutput))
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
            fun resource(res: Int, vararg args: Any): String = compose.runOnUiThread { AppLocalePrefs.wrap(app).getString(res, *args) }
            fun action(res: Int) = hasText(resource(res)) and hasClickAction()
            val verticalList = hasScrollToIndexAction() and SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange)
            fun filter() = hasText(resource(R.string.gallery_task_success_count, 1)) and
                SemanticsMatcher.expectValue(SemanticsProperties.Role, androidx.compose.ui.semantics.Role.Tab)
            fun verifyResult() {
                waitForVisible(hasText(resource(R.string.gallery_task_detail_title)))
                waitForVisible(verticalList)
                scrollToKey(verticalList, "gallery-result-tabs")
                assertSelected(filter())
                scrollToKey(verticalList, item.id)
                val translatedText = hasText(translation)
                // In landscape the card can be taller than the viewport. Its key positions
                // the start of the card, while the translation is in the lower text pane.
                compose.waitUntil(15_000) {
                    val readable = inspectNodes(translatedText) { nodes ->
                        nodes.singleOrNull()?.let { !it.boundsInWindow.isEmpty && it.boundsInWindow.height >= it.size.height } == true
                    }
                    if (!readable) {
                        inspectNode(verticalList) { list ->
                            val scroll = requireNotNull(list.config[SemanticsActions.ScrollBy].action)
                            assertTrue(scroll(0f, list.boundsInWindow.height / 2f))
                        }
                    }
                    readable
                }
                assertEquals(1, inspectNodes(hasText(source)) { it.size })
                assertTrue(inspectNode(translatedText) { !it.boundsInWindow.isEmpty })
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                clickVisible(action(R.string.mobile_nav_history))
                waitForVisible(verticalList)
                scrollToIndex(verticalList, 0)
                clickVisible(action(R.string.mobile_image_history))
                waitForVisible(hasText(resource(R.string.gallery_tasks_title)))
                waitForVisible(verticalList)
                scrollToKey(verticalList, task.id)
                clickVisible(hasText(marker, substring = true) and hasClickAction())
                waitForVisible(hasText(resource(R.string.gallery_task_detail_title)))
                waitForVisible(verticalList)
                scrollToKey(verticalList, "gallery-result-tabs")
                clickVisible(filter())
                verifyResult()
                scenario.moveToState(Lifecycle.State.CREATED)
                scenario.moveToState(Lifecycle.State.RESUMED)
                verifyResult()
                val nextLanguage = if (AppLocalePrefs.wrap(app).resources.configuration.locales[0].language == "ru") "en" else "ru"
                scenario.onActivity { AppLocalePrefs.write(it, nextLanguage) }
                verifyResult()
                val orientation = compose.runOnUiThread { app.resources.configuration.orientation }
                val landscapeFirst = orientation != Configuration.ORIENTATION_LANDSCAPE
                var previousRequest = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                scenario.onActivity { previousRequest = it.requestedOrientation }
                fun rotate(landscape: Boolean) {
                    val requested = if (landscape) ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                    val target = if (landscape) Configuration.ORIENTATION_LANDSCAPE else Configuration.ORIENTATION_PORTRAIT
                    scenario.onActivity { it.requestedOrientation = requested }
                    compose.waitUntil(15_000) { compose.runOnUiThread { app.resources.configuration.orientation == target } }
                }
                try {
                    repeat(4) { turn ->
                        val landscape = if (turn % 2 == 0) landscapeFirst else !landscapeFirst
                        rotate(landscape)
                        verifyResult()
                        if (landscape && turn < 2) saveFixture("gallery-result-rotated")
                    }
                } finally {
                    rotate(!landscapeFirst)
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
