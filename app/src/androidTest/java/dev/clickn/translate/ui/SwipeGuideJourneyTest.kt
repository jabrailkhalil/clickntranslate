package dev.clickn.translate.ui

import android.graphics.Bitmap
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SwipeGuideJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun gesturesFollowTheComposeClockAtTheirHomeScreenSizes() {
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val lang = args.getString("journeyLocale") ?: "en"
        require(mode.matches(Regex("[A-Za-z0-9_-]{1,40}")) && theme in setOf("light","dark") && lang in setOf("en","ru"))
        val output = File(InstrumentationRegistry.getInstrumentation().targetContext.filesDir, "qa-swipe-guides/$mode/$theme-$lang")
        check(output.isDirectory || output.mkdirs())
        val auto = compose.mainClock.autoAdvance
        try {
            compose.mainClock.autoAdvance = false
            ActivityScenario.launch(MainActivity::class.java).use { session ->
                session.onActivity { activity ->
                    activity.setContent {
                        ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                                Column(
                                    Modifier.size(256.dp, 270.dp).background(MaterialTheme.colorScheme.surface)
                                        .testTag("swipe-guides"),
                                    verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally,
                                ) {
                                    SwipeUpGuide(Modifier.size(64.dp,148.dp))
                                    Spacer(Modifier.height(12.dp))
                                    SwipeHorizontalGuide(Modifier.size(200.dp,84.dp))
                                }
                            }
                        }
                    }
                }
                compose.mainClock.advanceTimeByFrame()
                val samples = intArrayOf(0,160,320,560,840,1120,1440,1920,2480,3200)
                var previous = 0
                var first: IntArray? = null
                var differs = false
                for (ms in samples) {
                    if (ms > previous) compose.mainClock.advanceTimeBy((ms-previous).toLong(), ignoreFrameDuration = true)
                    compose.waitForIdle()
                    val image = compose.onNodeWithTag("swipe-guides").captureToImage().asAndroidBitmap()
                    check(image.width>0 && image.height>0)
                    val pixels = IntArray(image.width*image.height)
                    image.getPixels(pixels,0,image.width,0,0,image.width,image.height)
                    if (first == null) first = pixels else if (!first.contentEquals(pixels)) differs = true
                    val path = File(output,"frame-${ms.toString().padStart(4,'0')}.png")
                    path.outputStream().use { assertTrue(image.compress(Bitmap.CompressFormat.PNG,100,it)) }
                    previous = ms
                }
                assertTrue("The guide must draw visible movement across the sampled playback", differs)
            }
        } finally {
            compose.mainClock.autoAdvance = auto
        }
    }
}
