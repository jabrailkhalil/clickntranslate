package dev.clickn.translate.ui

import android.accessibilityservice.AccessibilityServiceInfo
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Rect
import android.os.ParcelFileDescriptor
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.text.TextLayoutResult
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.onboarding.OnboardingPrefs
import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.AssumptionViolatedException
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ProviderEditorRotationIntegrationTest {
    @get:Rule val compose = createEmptyComposeRule()
    private var checkpoint = "launch"
    private var recordedFailure = false

    private fun ActivityScenario<MainActivity>.uiString(id: Int): String {
        lateinit var label: String
        onActivity { label = AppLocalePrefs.uiContext(it).getString(id) }
        return label
    }

    private fun screenshot(file: File) {
        val frame = requireNotNull(InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot())
        try {
            file.outputStream().use { check(frame.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally {
            frame.recycle()
        }
    }

    private fun Bitmap.showsLandscapeSave(label: Rect?): Boolean {
        if (width <= height || label == null || label.isEmpty || !Rect(0, 0, width, height).contains(label)) return false
        // WindowManager can hold a portrait surface in a landscape frame after the
        // accessibility tree has rotated. Check for rendered text at the live Save bounds.
        val readable = if (config == Bitmap.Config.HARDWARE) copy(Bitmap.Config.ARGB_8888, false) else this
        val pixels = IntArray(label.width() * label.height())
        try {
            readable.getPixels(pixels, 0, label.width(), label.left, label.top, label.width(), label.height())
        } finally {
            if (readable !== this) readable.recycle()
        }
        val luminance = FloatArray(pixels.size) { Color.luminance(pixels[it]) }.apply { sort() }
        // Require contrast across at least 2% of the label, ignoring isolated pixels.
        val margin = pixels.size / 50
        return (luminance[luminance.lastIndex - margin] + 0.05f) / (luminance[margin] + 0.05f) >= 3f
    }

    private fun recordFailure(name: String, failure: Throwable) {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext
        val directory = File(app.filesDir, "qa-provider-rotation").apply { mkdirs() }
        // Capture immediately, without waiting for Compose idle or trying to focus the application.
        runCatching { screenshot(File(directory, "$name-failure.png")) }.onFailure { failure.addSuppressed(it) }
        File(directory, "$name-failure.txt").bufferedWriter().use { out ->
            val config = app.resources.configuration
            out.appendLine("scenario=$name step=$checkpoint exception=${failure.javaClass.name}")
            out.appendLine("at=${failure.stackTrace.firstOrNull { it.className.startsWith(javaClass.name) }}")
            out.appendLine("orientation=${config.orientation} sizeDp=${config.screenWidthDp}x${config.screenHeightDp} " +
                "density=${config.densityDpi} fontScale=${config.fontScale} systemLocales=${config.locales.toLanguageTags()} " +
                "appLocale=${AppLocalePrefs.read(app).ifBlank { "system" }}")
            val automation = instrumentation.uiAutomation
            val previous = automation.serviceInfo.flags
            val retrieveWindows = AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
            try {
                if (previous and retrieveWindows == 0) {
                    automation.serviceInfo = automation.serviceInfo.apply { flags = previous or retrieveWindows }
                }
                val windows = automation.windows
                out.appendLine("windows=${windows.size}")
                for (window in windows) {
                    val bounds = Rect().also(window::getBoundsInScreen)
                    val kind = when (window.type) {
                        AccessibilityWindowInfo.TYPE_APPLICATION -> "application"
                        AccessibilityWindowInfo.TYPE_INPUT_METHOD -> "keyboard"
                        else -> window.type.toString()
                    }
                    out.appendLine("window=${window.id} type=$kind layer=${window.layer} " +
                        "focused=${window.isFocused} active=${window.isActive} bounds=${bounds.toShortString()}")
                }
            } finally {
                if (previous and retrieveWindows == 0) automation.serviceInfo = automation.serviceInfo.apply { flags = previous }
            }
        }
    }

    private fun <T> withFailureEvidence(name: String, action: () -> T): T {
        try {
            return action()
        } catch (failure: Throwable) {
            if (!recordedFailure && failure !is AssumptionViolatedException) {
                recordedFailure = true
                runCatching { recordFailure(name, failure) }.onFailure { failure.addSuppressed(it) }
            }
            throw failure
        }
    }

    private fun exerciseActivity(name: String, exercise: (ActivityScenario<MainActivity>) -> Unit) {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            withFailureEvidence(name) { exercise(scenario) }
        }
    }

    @Test fun leavingAnInvalidLibreAddressPreservesAKeyBackedByTheDeviceKeystore() = withFailureEvidence("libre") {
        assumeTrue(InstrumentationRegistry.getArguments().getString("providerRotation") == "true")
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ClickTranslateApp
        val repo = app.settingsRepository
        val original = runBlocking { repo.get() }
        val savedKey = "disposable-avd-fixture-key"
        val savedUrl = "https://saved.example.invalid"
        try {
            runBlocking {
                repo.update { it.copy(translatorEngine = TranslatorEngine.GOOGLE, libreTranslateBaseUrl = savedUrl,
                    libreTranslateApiKey = savedKey) }
                assertEquals("The real Android keystore must preserve the fixture before editing", savedKey, repo.get().libreTranslateApiKey)
            }
            exerciseActivity("libre") { scenario ->
                checkpoint = "open LibreTranslate in Settings"
                fun button(id: Int) = hasText(scenario.uiString(id)) and hasClickAction()
                val settings = button(R.string.mobile_nav_settings)
                compose.waitUntil(15_000) { compose.onAllNodes(settings).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(settings).performClick()
                val service = button(R.string.mobile_provider)
                compose.onNodeWithTag("settings-hub").performScrollToNode(service)
                compose.onNode(service).performClick()
                val libre = hasText("LibreTranslate") and hasClickAction() and hasAnyAncestor(hasTestTag("translation-services"))
                compose.onNodeWithTag("translation-services").performScrollToNode(libre)
                compose.onNode(libre).performClick()
                val form = compose.onNodeWithTag("provider-form")
                val fields = compose.onAllNodes(hasSetTextAction() and hasAnyAncestor(hasTestTag("provider-form")))
                form.performScrollToNode(hasSetTextAction())
                fields[0].assertTextContains(savedUrl).performTextReplacement("bad-address")
                fields[1].performTextReplacement("unused-draft-key")
                Espresso.closeSoftKeyboard()
                compose.waitForIdle()
                val save = compose.onNodeWithTag("provider-save")
                if (!save.isDisplayed()) form.performScrollToNode(hasTestTag("provider-save"))
                save.assertIsDisplayed().assertIsNotEnabled()
                checkpoint = "leave invalid draft through Advanced"
                form.performScrollToNode(hasTestTag("provider-advanced"))
                compose.onNodeWithTag("provider-advanced").assertIsDisplayed().assertIsEnabled().performTouchInput { click() }
                compose.waitUntil(10_000) { compose.onAllNodesWithTag("provider-form").fetchSemanticsNodes().isEmpty() }
                val general = button(R.string.refine_general)
                compose.onNode(hasScrollAction()).performScrollToNode(general)
                compose.onNode(general).assertIsDisplayed()
                val stored = runBlocking { repo.get() }
                assertEquals(TranslatorEngine.GOOGLE, stored.translatorEngine)
                assertEquals(savedUrl, stored.libreTranslateBaseUrl)
                assertEquals(savedKey, stored.libreTranslateApiKey)
            }
        } finally {
            runBlocking { repo.update { it.copy(translatorEngine = original.translatorEngine,
                libreTranslateBaseUrl = original.libreTranslateBaseUrl, libreTranslateApiKey = original.libreTranslateApiKey) } }
        }
    }

    @Test fun largeTextLandscapeEditorCanDiscardAndSaveWithTheKeyboardOpen() = withFailureEvidence("landscape") {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        assumeTrue("Opt-in companion to the emulator onboarding journey",
            InstrumentationRegistry.getArguments().getString("providerRotation") == "true")
        val app = instrumentation.targetContext.applicationContext as ClickTranslateApp
        assertTrue("Finish the first-run journey before testing the settings hub", OnboardingPrefs.isCompleted(app))
        val original = runBlocking { app.settingsRepository.get() }
        val syntheticServer = "https://example.invalid/pending-translation"
        val output = File(app.filesDir, "qa-provider-rotation").apply { mkdirs() }
        val ui = instrumentation.uiAutomation
        fun shell(command: String) = ParcelFileDescriptor.AutoCloseInputStream(ui.executeShellCommand(command))
            .bufferedReader().use { it.readText().trim() }
        fun restoreSetting(table: String, name: String, value: String) {
            if (value == "null") shell("settings delete $table $name") else shell("settings put $table $name $value")
        }
        fun pressSystemBack() {
            // Inject through Android's input dispatcher even when the IME owns window focus.
            assertEquals("", shell("input keyevent KEYCODE_BACK"))
        }
        fun keyboardVisible() = ui.windows.any { it.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD }
        fun saveOnScreen(label: String): Rect? {
            fun visibleButton(node: AccessibilityNodeInfo): Rect? {
                if (node.isVisibleToUser && (node.text?.toString() == label || node.contentDescription?.toString() == label)) {
                    val bounds = Rect().also(node::getBoundsInScreen)
                    if (!bounds.isEmpty) return bounds
                }
                for (index in 0 until node.childCount) {
                    val child = node.getChild(index) ?: continue
                    visibleButton(child)?.let { return it }
                }
                return null
            }
            for (window in ui.windows) {
                if (window.type != AccessibilityWindowInfo.TYPE_APPLICATION) continue
                val root = window.root ?: continue
                if (root.packageName != app.packageName) continue
                // Compose exposes virtual children. A provider's platform text-search shortcut
                // need not enumerate them even when those children are visible to TalkBack.
                visibleButton(root)?.let { return it }
            }
            return null
        }

        fun openService(scenario: ActivityScenario<MainActivity>) {
            val service = hasText(scenario.uiString(R.string.mobile_provider)) and hasClickAction()
            compose.onNodeWithTag("settings-hub").performScrollToNode(service)
            compose.onNode(service).performClick()
            val lingva = hasText("Lingva") and hasClickAction() and hasAnyAncestor(hasTestTag("translation-services"))
            compose.onNodeWithTag("translation-services").performScrollToNode(hasText("Lingva"))
            compose.onNode(lingva).performClick()
            compose.onNodeWithTag("provider-form").performScrollToNode(hasSetTextAction())
        }
        fun exerciseForm() = exerciseActivity("landscape") { scenario ->
            checkpoint = "open Settings in portrait"
            scenario.onActivity { it.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT }
            compose.waitUntil(15_000) {
                val config = app.resources.configuration
                config.orientation == Configuration.ORIENTATION_PORTRAIT && config.fontScale >= 1.3f
            }
            val settingsTab = hasText(scenario.uiString(R.string.mobile_nav_settings)) and hasClickAction()
            compose.waitUntil(15_000) { compose.onAllNodes(settingsTab).fetchSemanticsNodes().isNotEmpty() }
            compose.onNode(settingsTab).performClick()
            openService(scenario)
            fun serverField() = compose.onNode(hasSetTextAction() and hasAnyAncestor(hasTestTag("provider-form")))
            serverField().performTextReplacement(syntheticServer)
            serverField().assertTextContains(syntheticServer)
            assertEquals(original.lingvaBaseUrl, runBlocking { app.settingsRepository.get().lingvaBaseUrl })
            val testLabel = scenario.uiString(R.string.mobile_test)
            compose.onNodeWithTag("provider-form").performScrollToNode(hasText(testLabel))
            compose.onNodeWithText(testLabel, useUnmergedTree = true)
                .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                    val results = mutableListOf<TextLayoutResult>()
                    assertTrue(read(results))
                    assertEquals("The narrow button must not split connection across lines", 1, results.single().lineCount)
                }
            compose.captureStableFrame(File(output, "portrait.png"))

            checkpoint = "rotate provider editor"
            scenario.onActivity { it.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE }
            // Resources can report the new orientation while the separate sheet window still
            // lays out at its portrait size. Exercise the editor only once its own root rotated.
            compose.waitUntil(15_000) {
                val form = compose.onAllNodesWithTag("provider-form").fetchSemanticsNodes(atLeastOneRootRequired = false).singleOrNull()
                val sheetSize = form?.let { generateSequence(it) { node -> node.parent }.last().size }
                val compactReady = app.resources.configuration.screenHeightDp >= 480 ||
                    compose.onAllNodesWithTag("provider-compact-editor").fetchSemanticsNodes(atLeastOneRootRequired = false).isNotEmpty()
                app.resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE && compactReady &&
                    sheetSize != null && sheetSize.width > sheetSize.height
            }
            compose.onNodeWithTag("provider-form").performScrollToNode(hasSetTextAction())
            serverField().assertIsDisplayed().assertTextContains(syntheticServer)
            if (keyboardVisible()) {
                pressSystemBack()
                compose.waitUntil(10_000) { !keyboardVisible() }
            }
            // The resting form must show Save in landscape without dragging the sheet handle.
            compose.onNodeWithTag("provider-save").assertIsDisplayed()
            val saveLabel = scenario.uiString(R.string.mobile_save)
            fun captureLandscape(name: String) {
                compose.captureStableFrame(File(output, "$name.png")) { frame ->
                    frame.showsLandscapeSave(saveOnScreen(saveLabel))
                }
            }
            captureLandscape("landscape")
            checkpoint = "open keyboard for draft"
            serverField().performTouchInput { click() }
            compose.waitUntil(10_000) { keyboardVisible() }
            checkpoint = "first Back hides keyboard and preserves draft"
            pressSystemBack()
            compose.waitUntil(10_000) { !keyboardVisible() }
            // The IME changes the LazyColumn viewport. Verify that Back kept the actual
            // editor, then reach its field through the same scrollable form a user sees.
            val openForm = compose.onNodeWithTag("provider-form")
            openForm.assertIsDisplayed().performScrollToNode(hasSetTextAction())
            assertEquals(syntheticServer, serverField().assertIsDisplayed().fetchSemanticsNode()
                .config[SemanticsProperties.EditableText].text)
            assertEquals(original.lingvaBaseUrl, runBlocking { app.settingsRepository.get().lingvaBaseUrl })
            checkpoint = "second Back closes editor"
            pressSystemBack()
            compose.waitUntil(10_000) { compose.onAllNodesWithTag("provider-form").fetchSemanticsNodes().isEmpty() }

            checkpoint = "reopen provider and save with keyboard visible"
            openService(scenario)
            assertEquals(original.lingvaBaseUrl, serverField().fetchSemanticsNode().config[SemanticsProperties.EditableText].text)
            assertEquals(original.translatorEngine, runBlocking { app.settingsRepository.get().translatorEngine })
            serverField().performTouchInput { click() }
            compose.waitUntil(10_000) { keyboardVisible() }
            serverField().performTextReplacement(syntheticServer)
            // On a short landscape display the primary action stays above the typing area.
            compose.onNodeWithTag("provider-save").assertIsDisplayed().assertIsEnabled()
            assertTrue("Keep the real keyboard open during Save", keyboardVisible())
            captureLandscape("landscape-ime")
            compose.waitUntil(10_000) { saveOnScreen(saveLabel) != null }
            val button = requireNotNull(saveOnScreen(saveLabel))
            val imeBounds = Rect()
            val ime = ui.windows.first { it.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD }
            ime.getBoundsInScreen(imeBounds)
            var statusBottom = 0
            scenario.onActivity { activity ->
                val insets = androidx.core.view.ViewCompat.getRootWindowInsets(activity.window.decorView)
                statusBottom = requireNotNull(insets).getInsets(androidx.core.view.WindowInsetsCompat.Type.statusBars()).top
            }
            assertTrue("Save overlaps the status bar: save=$button, safe top=$statusBottom", button.top >= statusBottom)
            assertFalse("Save must stay outside the keyboard: save=$button, ime=$imeBounds", Rect.intersects(button, imeBounds))
            val field = serverField().assertIsDisplayed().fetchSemanticsNode()
            val fieldBounds = field.boundsInWindow
            assertTrue("The entire field must fit above the IME: field=$fieldBounds, size=${field.size}, ime=$imeBounds",
                fieldBounds.top >= statusBottom && fieldBounds.bottom <= imeBounds.top + 1 &&
                    fieldBounds.height >= field.size.height - 1)
            // A system input tap also verifies that the IME is not covering the touch target.
            shell("input tap ${button.centerX()} ${button.centerY()}")
            compose.waitUntil(10_000) { compose.onAllNodesWithTag("provider-form").fetchSemanticsNodes().isEmpty() }
            val saved = runBlocking { app.settingsRepository.get() }
            assertEquals(syntheticServer, saved.lingvaBaseUrl)
            assertEquals(TranslatorEngine.LINGVA, saved.translatorEngine)
        }

        val previousScale = shell("settings get system font_scale")
        val previousKeyboard = shell("settings get secure show_ime_with_hard_keyboard")
        val previousFlags = ui.serviceInfo.flags
        try {
            shell("settings put system font_scale 1.3")
            shell("settings put secure show_ime_with_hard_keyboard 1")
            ui.serviceInfo = ui.serviceInfo.apply {
                flags = previousFlags or AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS or
                    AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
            }
            exerciseForm()
        } finally {
            ui.serviceInfo = ui.serviceInfo.apply { flags = previousFlags }
            restoreSetting("secure", "show_ime_with_hard_keyboard", previousKeyboard)
            restoreSetting("system", "font_scale", previousScale)
            runBlocking {
                app.settingsRepository.update { it.copy(lingvaBaseUrl = original.lingvaBaseUrl, translatorEngine = original.translatorEngine) }
            }
        }
    }
}
