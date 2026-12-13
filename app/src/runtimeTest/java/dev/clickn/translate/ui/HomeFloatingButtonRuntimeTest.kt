package dev.clickn.translate.ui

import android.provider.Settings
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.onboarding.OnboardingPrefs
import dev.clickn.translate.service.CaptureServiceState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowSettings

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = ClickTranslateApp::class, qualifiers = "en-rUS-w360dp-h800dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class HomeFloatingButtonRuntimeTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun showButtonReturnsTheTaskToTheSourceApp() = checkHome(allowed = true)

    @Test fun showButtonOpensTheGuideWhenPermissionWasRevoked() = checkHome(allowed = false)

    private fun checkHome(allowed: Boolean) {
        val app = ApplicationProvider.getApplicationContext<ClickTranslateApp>()
        val previousPermission = Settings.canDrawOverlays(app)
        val previousRunning = CaptureServiceState.running.value
        OnboardingPrefs.markCompleted(app)
        CaptureServiceState.setRunning(true)
        ShadowSettings.setCanDrawOverlays(true)
        try {
            ActivityScenario.launch(MainActivity::class.java).use { home ->
                val control = hasText(app.getString(R.string.floating_show_button)) and hasClickAction()
                compose.waitUntil(15_000) { compose.onAllNodes(control).fetchSemanticsNodes().isNotEmpty() }
                ShadowSettings.setCanDrawOverlays(allowed)
                compose.onNode(control).performClick()
                compose.waitForIdle()
                home.onActivity {
                    if (allowed) {
                        assertTrue(shadowOf(it).isTaskMovedToBack)
                    } else {
                        assertFalse(shadowOf(it).isTaskMovedToBack)
                        assertEquals(OverlayPermissionGuideActivity::class.java.name,
                            shadowOf(app).peekNextStartedActivity()?.component?.className)
                    }
                }
            }
        } finally {
            CaptureServiceState.setRunning(previousRunning)
            ShadowSettings.setCanDrawOverlays(previousPermission)
        }
    }
}
