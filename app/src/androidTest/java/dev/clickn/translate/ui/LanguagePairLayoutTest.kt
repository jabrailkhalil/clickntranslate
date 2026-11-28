package dev.clickn.translate.ui

import android.content.res.Configuration
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.data.Settings
import java.util.Locale
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LanguagePairLayoutTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun russianPairKeepsNamesWholeAndBothChoicesReachable() {
        var width by mutableIntStateOf(320)
        var scale by mutableFloatStateOf(1f)
        val taps = mutableListOf<String>()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                val config = Configuration(activity.resources.configuration).apply { setLocale(Locale.forLanguageTag("ru")) }
                val localized = activity.createConfigurationContext(config)
                activity.setContent {
                    val density = LocalDensity.current.density
                    CompositionLocalProvider(LocalContext provides localized, LocalConfiguration provides config,
                        LocalDensity provides Density(density, scale)) {
                        MaterialTheme {
                            Box(Modifier.width(width.dp)) {
                                LanguagePair(Settings(sourceLang = "ru", targetLang = "en"),
                                    { taps += "source" }, { taps += "target" }, { taps += "swap" })
                            }
                        }
                    }
                }
            }
            for ((dp, font) in listOf(320 to 1f, 280 to 1.3f, 268 to 1.7f)) {
                compose.runOnIdle { width = dp; scale = font }
                for (name in listOf("Русский", "Английский")) {
                    compose.onNodeWithText(name, useUnmergedTree = true).assertIsDisplayed()
                        .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                            val results = mutableListOf<TextLayoutResult>()
                            assertTrue(read(results))
                            val layout = results.single()
                            val detail = "$name at ${dp}dp × $font, measured ${layout.size}, paragraph " +
                                "${layout.multiParagraph.width} × ${layout.multiParagraph.height}, " +
                                "visible characters ${layout.getLineEnd(0, visibleEnd = true)}/${name.length}"
                            assertEquals(detail, 1, layout.lineCount)
                            assertEquals(detail, name.length, layout.getLineEnd(0, visibleEnd = true))
                            assertFalse(detail, layout.hasVisualOverflow)
                        }
                }
                compose.onNodeWithText("Русский").performClick()
                compose.onNodeWithText("Английский").performClick()
            }
            compose.runOnIdle { assertEquals(List(3) { listOf("source", "target") }.flatten(), taps) }
        }
    }
}
