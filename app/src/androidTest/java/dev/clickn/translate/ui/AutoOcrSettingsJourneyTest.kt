package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.Settings
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AutoOcrSettingsJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun chooseEngineAndManageLanguages() {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val run = args.getString("ocrRun") ?: "candidate"
        val theme = args.getString("ocrTheme") ?: "light"
        val language = args.getString("ocrLocale") ?: "en"
        require(run.matches(Regex("[A-Za-z0-9_-]{1,40}")))
        require(theme in setOf("light", "dark") && language in setOf("en", "ru"))
        val target = instrument.targetContext
        val directory = File(target.filesDir, "qa-auto-ocr/$run/$theme-$language")
        check(directory.isDirectory || directory.mkdirs())
        val oldTag = AppLocalePrefs.read(target)
        val oldDefault = Locale.getDefault()
        AppLocalePrefs.write(target, language)
        val localized = AppLocalePrefs.wrap(target)
        fun label(id: Int) = localized.getString(id)
        fun shot(name: String) = captureUiFixture(compose, directory, name)
        val paddle = AutoOcrRoute(OcrEngineKind.PADDLE_ONNX)
        val latin = AutoOcrRoute(OcrEngineKind.ML_KIT_LATIN)
        val state = mutableStateOf(AutoOcrSettings(routes = mapOf("en" to paddle), additionalLanguages = listOf("fr")))
        val downloads = mutableListOf<AutoOcrRoute>()
        var backs = 0
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window, activity.window.decorView)
                        .hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent {
                        ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            AutoOcrSettingsScreen(
                                settings = Settings(autoOcr = state.value),
                                loadAvailable = { setOf(paddle) },
                                availabilityRevision = 0,
                                activeModels = emptySet(),
                                downloadBusy = false,
                                onDownload = { downloads += it },
                                downloadStatus = {},
                                onChange = { change -> state.value = change(state.value) },
                                onBack = { backs++ },
                                snackbarHostState = remember { SnackbarHostState() },
                            )
                        }
                    }
                }
                try {
                    val english = Languages.nameOf(localized, "en")
                    val french = Languages.nameOf(localized, "fr")
                    val spanish = Languages.nameOf(localized, "es")
                    val add = label(R.string.settings_auto_ocr_add_language)
                    val delete = label(R.string.settings_paddle_btn_delete)
                    val routes = compose.onNode(hasScrollToIndexAction())
                    routes.performScrollToNode(hasText(english))
                    compose.onNodeWithText(english).assertIsDisplayed()
                    shot("01-languages")
                    Espresso.pressBack()
                    compose.runOnIdle { assertEquals(1, backs) }
                    compose.onNodeWithText(english).performClick()
                    val option = hasText(label(autoOcrRouteLabelRes(latin))) and
                        SemanticsMatcher.keyIsDefined(SemanticsProperties.Selected)
                    compose.onNode(option).assertIsDisplayed()
                    shot("02-engines")

                    // Download and selection take independent paths. A request leaves the mapping intact.
                    val download = compose.onAllNodes(hasText(label(R.string.settings_mlkit_model_download_short)) and hasClickAction())
                    download.onFirst().performClick()
                    compose.runOnIdle {
                        assertEquals(1, downloads.size)
                        assertEquals(paddle, state.value.routes["en"])
                    }
                    compose.onNode(option).assertDoesNotExist()
                    compose.onNodeWithText(english).performClick()
                    compose.onNode(option).performClick()
                    compose.runOnIdle { assertEquals(latin, state.value.routes["en"]) }
                    shot("03-selected")

                    routes.performScrollToNode(hasContentDescription(delete))
                    compose.onNodeWithContentDescription(delete).performScrollTo().assertIsDisplayed().performClick()
                    compose.onNodeWithText(localized.getString(R.string.settings_auto_ocr_delete_language_confirm, french))
                        .assertIsDisplayed()
                    shot("04-confirm-removal")
                    Espresso.pressBack()
                    compose.runOnIdle { assertEquals(listOf("fr"), state.value.additionalLanguages) }
                    compose.onNodeWithContentDescription(delete).performClick()
                    compose.onNodeWithText(label(R.string.model_download_cancel_confirm_ok)).performClick()
                    compose.runOnIdle { assertTrue(state.value.additionalLanguages.isEmpty()) }

                    compose.onNodeWithContentDescription(add).performClick()
                    val search = compose.onNode(hasSetTextAction())
                    search.assertIsDisplayed()
                    shot("05-add-language")
                    search.performTextReplacement(spanish)
                    compose.onNode(hasText(spanish) and hasClickAction() and !hasSetTextAction()).performClick()
                    compose.runOnIdle {
                        assertEquals(listOf("es"), state.value.additionalLanguages)
                        assertEquals(latin, state.value.routes["en"])
                    }
                    compose.onNodeWithContentDescription(label(R.string.common_back)).performClick()
                    compose.runOnIdle { assertEquals(2, backs) }
                } catch (failure: Throwable) {
                    runCatching { shot("failure") }
                    throw failure
                }
            }
        } finally {
            AppLocalePrefs.write(target, oldTag)
            Locale.setDefault(oldDefault)
        }
    }
}
