package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.SemanticsProperties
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

    @Test fun carouselAcceptsAnAccessibleJumpAndIgnoresExternalSelectionChanges() {
        val models = listOf(TranslationPreset("first", "Alpha"), TranslationPreset("second", "Beta"), TranslationPreset("third", "Gamma"))
        val active = mutableStateOf("first")
        val applied = mutableListOf<String>()
        var blocked = 0
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    val density = LocalDensity.current.density
                    CompositionLocalProvider(LocalDensity provides Density(density, 1.7f), LocalLayoutDirection provides LayoutDirection.Ltr) {
                        ClickTranslateTheme {
                            PresetCarousel(models, active.value, mapOf("first" to emptyList(), "third" to emptyList()),
                                onPresetSelected = { applied += it.id; active.value = it.id }, onPresetBlocked = { blocked++ })
                        }
                    }
                }
            }
            compose.onNodeWithTag("preset-first").assertIsSelected()
            compose.runOnIdle { active.value = "third" }
            compose.onNodeWithTag("preset-third").assertIsDisplayed().assertIsSelected()
            compose.runOnIdle { assertTrue(applied.isEmpty()); assertEquals(0, blocked) }
            val anchor = presetCarouselInitialPage(3, 0)
            compose.onNodeWithTag("preset-pages").performScrollToIndex(anchor)
            compose.waitUntil(5_000) { applied == listOf("first") }
            compose.onNodeWithTag("preset-first").assertIsSelected()
            compose.onNodeWithTag("preset-pages").performTouchInput { swipeLeft() }
            compose.waitUntil(5_000) { blocked == 1 }
            compose.runOnIdle { assertEquals(listOf("first"), applied); assertEquals("first", active.value) }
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
}
