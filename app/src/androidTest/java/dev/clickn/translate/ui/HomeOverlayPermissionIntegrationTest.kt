package dev.clickn.translate.ui

import android.app.Activity
import android.content.IntentFilter
import android.os.Build
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.Settings
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.capture.CaptureStartMode
import dev.clickn.translate.capture.CaptureStartPreference
import dev.clickn.translate.capture.CaptureStartRequestActivity
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.onboarding.OnboardingPrefs
import dev.clickn.translate.service.CaptureServiceState
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class HomeOverlayPermissionIntegrationTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun denyingOverlayAndGrantingItLaterDoesNotReplayAHomeStart() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("homeOverlayDenial") == "true")
        assertTrue("Use a disposable AVD", Build.HARDWARE == "ranchu" || Build.HARDWARE == "goldfish")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.applicationContext as ClickTranslateApp
        val ui = instrumentation.uiAutomation
        fun shell(command: String): String = ParcelFileDescriptor.AutoCloseInputStream(ui.executeShellCommand(command))
            .bufferedReader().use { it.readText() }
        fun waitFor(description: String, predicate: () -> Boolean) {
            val end = SystemClock.elapsedRealtime() + 15_000
            do {
                if (predicate()) return
                SystemClock.sleep(100)
            } while (SystemClock.elapsedRealtime() < end)
            fail("$description; foreground=${ui.rootInActiveWindow?.packageName}")
        }
        fun isSettings() = ui.rootInActiveWindow?.packageName == "com.android.settings"
        fun isResumed(host: Class<out Activity>, previous: Activity? = null): Boolean {
            if (ui.rootInActiveWindow?.packageName != app.packageName) return false
            var resumed = false
            instrumentation.runOnMainSync {
                resumed = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                    .any { host.isInstance(it) && it !== previous && !it.isFinishing && !it.isDestroyed }
            }
            return resumed
        }
        val settings = app.settingsRepository
        val original = runBlocking { CaptureStartPreference.initialize(app); settings.get() }
        val previousMode = requireNotNull(CaptureStartPreference.mode.value)
        val appOp = "cmd appops"
        val permission = "${app.packageName} SYSTEM_ALERT_WINDOW"
        val previousOp = Regex("""SYSTEM_ALERT_WINDOW:\s*([a-z_]+)""").find(shell("$appOp get $permission"))
            ?.groupValues?.get(1) ?: "default"
        val monitor = instrumentation.addMonitor(CaptureStartRequestActivity::class.java.name, null, false)
        val guide = instrumentation.addMonitor(OverlayPermissionGuideActivity::class.java.name, null, false)
        val appInfoIntent = IntentFilter(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply { addDataScheme("package") }
        val details = instrumentation.addMonitor(appInfoIntent, null, false)
        try {
            assertTrue("Finish onboarding before testing the real home screen", OnboardingPrefs.isCompleted(app))
            shell("$appOp set $permission deny")
            assertFalse(Settings.canDrawOverlays(app))
            CaptureStartPreference.select(CaptureStartMode.SYSTEM)
            runBlocking { settings.update { it.copy(sourceLang = "en", targetLang = "ru",
                ocrEngine = OcrEngineKind.ML_KIT_LATIN, translatorEngine = TranslatorEngine.GOOGLE) } }
            val strings = AppLocalePrefs.wrap(app)
            val start = hasText(strings.getString(R.string.mobile_start)) and hasClickAction()
            val configure = hasText(strings.getString(R.string.overlay_guide_open_overlay)) and hasClickAction()
            fun awaitNode(
                matcher: SemanticsMatcher,
                host: Class<out Activity> = OverlayPermissionGuideActivity::class.java,
                previous: Activity? = null,
            ): SemanticsNodeInteraction {
                // The transparent capture Activity and system Settings have no application Compose root.
                compose.waitUntil(20_000) {
                    isResumed(host, previous) &&
                        compose.onAllNodes(matcher).fetchSemanticsNodes(atLeastOneRootRequired = false).size == 1
                }
                return compose.onNode(matcher).assertIsDisplayed()
            }
            ActivityScenario.launch(MainActivity::class.java).use { home ->
                awaitNode(start and isEnabled(), MainActivity::class.java).performClick()
                awaitNode(configure)
                val firstGuide = requireNotNull(instrumentation.waitForMonitorWithTimeout(guide, 10_000))
                instrumentation.runOnMainSync { firstGuide.recreate() }
                awaitNode(configure, previous = firstGuide).performClick()

                waitFor("System overlay settings opened") { isSettings() }
                shell("input keyevent KEYCODE_BACK")
                if (Build.VERSION.SDK_INT >= 33) {
                    awaitNode(hasText(strings.getString(R.string.overlay_guide_still_off)))
                    compose.onNodeWithText(strings.getString(R.string.overlay_guide_later)).performClick()
                }
                // The transparent capture-request Activity has the same package as home.
                // Its permission result and the subsequent model refresh must finish first.
                awaitNode(start, MainActivity::class.java)
                assertFalse(Settings.canDrawOverlays(app))
                val completedStarts = monitor.hits
                assertEquals("The requested start must own its permission result", 1, completedStarts)

                // Open Settings independently, exactly as the permission checklist does.
                home.onActivity { openOverlayPermissionSettings(it) }
                if (Build.VERSION.SDK_INT >= 33) {
                    awaitNode(hasText(strings.getString(R.string.overlay_guide_locked))).performClick()
                    compose.onNodeWithText(strings.getString(R.string.overlay_guide_open_info)).performClick()
                    waitFor("Opened the app's system info page") { details.hits == 1 && isSettings() }
                    shell("input keyevent KEYCODE_BACK")
                    val label = app.applicationInfo.loadLabel(app.packageManager).toString()
                    awaitNode(hasText(strings.getString(R.string.overlay_guide_retry, label)))
                    assertFalse("App info alone does not grant overlay access", Settings.canDrawOverlays(app))
                }
                awaitNode(configure).performClick()
                waitFor("Separate visit to Settings") { isSettings() }
                shell("$appOp set $permission allow")
                shell("input keyevent KEYCODE_BACK")
                waitFor("New grant handed back to the home screen") {
                    isResumed(MainActivity::class.java) && Settings.canDrawOverlays(app)
                }
                compose.waitUntil(20_000) {
                    compose.onAllNodesWithText(strings.getString(R.string.mobile_ready))
                        .fetchSemanticsNodes(atLeastOneRootRequired = false).isNotEmpty()
                }
                assertEquals("An old start reappeared after an unrelated grant", completedStarts, monitor.hits)
                assertFalse(CaptureServiceState.running.value)

                awaitNode(start and isEnabled(), MainActivity::class.java).performClick()
                waitFor("A new tap requests capture") { monitor.hits == completedStarts + 1 }
                waitFor("MediaProjection asks for consent") { ui.rootInActiveWindow?.packageName == "com.android.systemui" }
                shell("input keyevent KEYCODE_BACK")
                awaitNode(start, MainActivity::class.java)
                assertFalse(CaptureServiceState.running.value)
            }
        } finally {
            instrumentation.removeMonitor(details)
            instrumentation.removeMonitor(guide)
            instrumentation.removeMonitor(monitor)
            shell("$appOp set $permission $previousOp")
            CaptureStartPreference.select(previousMode)
            runBlocking { settings.update { it.copy(sourceLang = original.sourceLang, targetLang = original.targetLang,
                ocrEngine = original.ocrEngine, translatorEngine = original.translatorEngine) } }
        }
    }
}
