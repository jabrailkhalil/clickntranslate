package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.*
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AutoOcrRouteStatesJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun showEveryOptionStatusAndProviderGroup() {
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
        val priorTag = AppLocalePrefs.read(target)
        val priorDefault = Locale.getDefault()
        AppLocalePrefs.write(target, language)
        val localized = AppLocalePrefs.wrap(target)
        fun label(id: Int) = localized.getString(id)
        val states = linkedMapOf<AutoOcrRoute?, AutoOcrOptionState>(
            null to AutoOcrOptionState.READY,
            AutoOcrRoute(OcrEngineKind.ML_KIT_JAPANESE) to AutoOcrOptionState.UNSUPPORTED,
            AutoOcrRoute(OcrEngineKind.ML_KIT_LATIN) to AutoOcrOptionState.READY,
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V5_MOBILE) to AutoOcrOptionState.CHECKING,
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V5_KOREAN) to AutoOcrOptionState.DOWNLOADING,
            AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V6_SMALL) to AutoOcrOptionState.DOWNLOAD,
            AutoOcrRoute(OcrEngineKind.UMI_OCR) to AutoOcrOptionState.UNCONFIGURED,
            AutoOcrRoute(OcrEngineKind.BAIDU) to AutoOcrOptionState.UNCONFIGURED,
        )
        var cancellations = 0
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window, activity.window.decorView)
                        .hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent {
                        ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            AutoOcrEngineSheet(
                                title = label(R.string.settings_auto_ocr_title),
                                current = null,
                                options = states.keys.toList(),
                                state = states::getValue,
                                canSelect = { _, status -> status == AutoOcrOptionState.READY },
                                downloadBusy = true,
                                onSelect = { error("No selection requested") },
                                onDownload = { error("Downloads are busy") },
                                onDismiss = { cancellations++ },
                            )
                        }
                    }
                }
                try {
                    compose.onNodeWithText(label(R.string.settings_auto_ocr_group_on_device)).assertIsDisplayed()
                    captureUiFixture(compose, directory, "06-option-statuses")
                    val list = compose.onAllNodes(SemanticsMatcher.keyIsDefined(SemanticsActions.ScrollToIndex)).onLast()
                    list.performScrollToNode(hasText(label(R.string.settings_auto_ocr_group_cloud)))
                    compose.onNodeWithText(label(R.string.settings_auto_ocr_group_cloud)).assertIsDisplayed()
                    captureUiFixture(compose, directory, "07-provider-groups")
                    Espresso.pressBack()
                    compose.runOnIdle { assertEquals(1, cancellations) }
                } catch (failure: Throwable) {
                    runCatching { captureUiFixture(compose, directory, "failure-options") }
                    throw failure
                }
            }
        } finally {
            AppLocalePrefs.write(target, priorTag)
            Locale.setDefault(priorDefault)
        }
    }
}
