package dev.clickn.translate.capture

import android.accessibilityservice.AccessibilityServiceInfo
import android.app.Activity
import android.app.ActivityManager
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.accessibility.AccessibilityNodeInfo
import android.view.inspector.WindowInspector
import android.widget.TextView
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import dev.clickn.translate.ClickTranslateApp
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.CompanionPrefs
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.overlay.FloatingMenuTourPrefs
import dev.clickn.translate.service.CaptureService
import dev.clickn.translate.service.CaptureServiceState
import dev.clickn.translate.trigger.AccessibilityServiceStatus
import dev.clickn.translate.ui.MainActivity
import dev.clickn.translate.util.physicalDisplaySize
import java.io.File
import java.net.InetAddress
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import timber.log.Timber

/** Uses a real SystemUI grant. Opt in only on a freshly provisioned, unlocked Google API 35 AVD. */
@RunWith(AndroidJUnit4::class)
class MediaProjectionConsentIntegrationTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val context get() = instrumentation.targetContext
    private val ui get() = instrumentation.uiAutomation
    private val lastFrameMs = AtomicLong()
    private val preparations = AtomicLong()
    private val repeatedCardRequests = AtomicLong()
    private val phrases = mapOf(
        "Blue door" to "Синяя дверь", "Green door" to "Зелёная дверь",
        "Amber leaf" to "Янтарный лист", "White moon" to "Белая луна",
    )
    private val recognizedAtMs = ConcurrentHashMap<String, Long>()
    private val frameObserver = object : Timber.Tree() {
        override fun log(priority: Int, tag: String?, message: String, t: Throwable?) {
            if (message.startsWith("Capture chrome hidden before screenshot")) preparations.incrementAndGet()
            // Diagnostic timing only. Successful recognition of the card proves frame delivery.
            if (tag == "VerticalDiag" && message.contains("screenshot completed type=MediaProjectionScreenshotter ") &&
                message.contains(" success=true")) {
                lastFrameMs.set(SystemClock.elapsedRealtime())
            }
        }
    }

    @Test fun denyThenGrantSystemRevokeAndRestart() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("projectionConsent") == "true")
        assertEquals("This fixture uses the API 35 SystemUI consent dialog", 35, Build.VERSION.SDK_INT)
        assertTrue("Use a disposable AVD", Build.HARDWARE == "ranchu" || Build.HARDWARE == "goldfish")
        assertFalse("The AVD already has an active recording", shell("dumpsys media_projection").contains(", uid="))
        assertTrue("The app must start with no capture resources", appCaptureReleased())
        val opMode = Regex("""SYSTEM_ALERT_WINDOW:\s*([a-z_]+)""")
            .find(shell("cmd appops get ${context.packageName} SYSTEM_ALERT_WINDOW"))?.groupValues?.get(1) ?: "default"
        val restoreOverlay = !Settings.canDrawOverlays(context)
        val oldFlags = ui.serviceInfo.flags
        val peerConsent = CompletableFuture<Intent>()
        var competingProjection: MediaProjection? = null
        var peerLauncher: ActivityResultLauncher<Intent>? = null
        val allowFirstResponse = CountDownLatch(1)
        val firstResponseIssued = CountDownLatch(1)
        val allowRotatedResponse = CountDownLatch(1)
        val rotatedResponseIssued = CountDownLatch(1)
        val settings = (context.applicationContext as ClickTranslateApp).settingsRepository
        val previous = runBlocking { settings.get() }
        runBlocking { CaptureStartPreference.initialize(context) }
        val previousBackend = requireNotNull(CaptureStartPreference.mode.value)
        val translator = MockWebServer()
        translator.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                if (request.method != "POST" || request.path != "/translate") return MockResponse().setResponseCode(404)
                val body = JSONObject(request.body.readUtf8())
                if (body.optString("source") != "en" || body.optString("target") != "ru") return MockResponse().setResponseCode(400)
                val text = body.getString("q").replace(Regex("\\s+"), " ")
                val match = phrases.entries.firstOrNull { text.contains(it.key, ignoreCase = true) }
                if (match != null) recognizedAtMs.putIfAbsent(match.key, SystemClock.elapsedRealtime())
                if (match?.key == "Green door") repeatedCardRequests.incrementAndGet()
                if (match?.key == "Blue door") {
                    if (!allowFirstResponse.await(90, TimeUnit.SECONDS)) return MockResponse().setResponseCode(504)
                    firstResponseIssued.countDown()
                }
                if (match?.key == "Amber leaf") {
                    if (!allowRotatedResponse.await(90, TimeUnit.SECONDS)) return MockResponse().setResponseCode(504)
                    rotatedResponseIssued.countDown()
                }
                return MockResponse().setHeader("Content-Type", "application/json")
                    .setBody(JSONObject().put("translatedText", match?.value ?: text).toString())
            }
        }
        translator.start(InetAddress.getByName("127.0.0.1"), 0)
        Timber.plant(frameObserver)
        try {
            ui.serviceInfo = ui.serviceInfo.apply { flags = flags or AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS }
            if (restoreOverlay) shell("cmd appops set ${context.packageName} SYSTEM_ALERT_WINDOW allow")
            waitFor("overlay app-op") { Settings.canDrawOverlays(context) }
            CaptureStartPreference.select(CaptureStartMode.SYSTEM)
            assertTrue("The fixture must persist the system backend", runBlocking { CaptureStartPreference.awaitPersistence() })
            assertFalse("The disposable AVD must not have the app's Accessibility capture enabled",
                AccessibilityServiceStatus.isEnabled(context))
            runBlocking {
                settings.update { it.copy(
                    ocrEngine = OcrEngineKind.ML_KIT_LATIN, sourceLang = "en", targetLang = "ru",
                    captureRegion = null,
                    // This fixture needs the entire source, including text underneath
                    // the last result after a turn. The default intentionally masks it.
                    floatingWindowAutoHideWhenObstructing = true,
                    translatorEngine = TranslatorEngine.LIBRETRANSLATE, libreTranslateApiKey = "",
                    apiTimeoutSeconds = 120,
                    libreTranslateBaseUrl = "http://127.0.0.1:${translator.port}", renderMode = RenderMode.FLOATING_WINDOW,
                ) }
            }

            ActivityScenario.launch(MainActivity::class.java).use { home ->
                home.onActivity { activity ->
                    activity.startActivity(CaptureStartRequestActivity.newIntent(activity))
                }
                chooseConsent(grant = false, stage = "deny first capture")
                waitFor("denial returns to the app") { appInFront() && appCaptureReleased() }
                assertFalse("Denial registered a system projection", ownsProjection())

                val firstDisplay = grantCapture(home, "immediate retry after denial")
                // Obtain independent consent now, but do not activate it. Returning to MainActivity
                // to ask for permission during translation would cancel work before Android revoked it.
                home.onActivity { activity ->
                    val manager = requireNotNull(activity.getSystemService(MediaProjectionManager::class.java))
                    peerLauncher = activity.activityResultRegistry.register(
                        "qa-independent-projection", ActivityResultContracts.StartActivityForResult(),
                    ) { result ->
                        try {
                            check(result.resultCode == Activity.RESULT_OK) { "Independent consent was denied" }
                            peerConsent.complete(requireNotNull(result.data))
                        } catch (failure: Exception) {
                            peerConsent.completeExceptionally(failure)
                        }
                    }
                    peerLauncher!!.launch(manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()))
                }
                chooseConsent(grant = true, stage = "approve independent system token")
                val secondGrant = peerConsent.get(25, TimeUnit.SECONDS)
                triggerTranslation(home, "Blue door", expectResult = false)
                assertEquals("The pending request must belong to the first display", listOf(firstDisplay), captureDisplays())
                assertTrue(CaptureServiceState.running.value && !MainCaptureUiVisibility.snapshot().visible)
                assertEquals("First HTTP reply must still be withheld", 1L, firstResponseIssued.count)
                // Activating the new token makes Android revoke the in-flight capture, without
                // any activity transition, app stop command, or user navigation during that request.
                val manager = requireNotNull(context.getSystemService(MediaProjectionManager::class.java))
                competingProjection = requireNotNull(manager.getMediaProjection(Activity.RESULT_OK, secondGrant))
                waitFor("Android revokes the old capture and the service releases its resources") { appCaptureReleased() }
                // Only after observing the application's termination may the test retire its own token.
                competingProjection?.stop()
                waitFor("system projection grant cleared") { !ownsProjection() }
                allowFirstResponse.countDown()
                assertTrue("Withheld reply was not released", firstResponseIssued.await(5, TimeUnit.SECONDS))
                val quietUntil = SystemClock.elapsedRealtime() + 1_500
                do {
                    assertTrue("Late HTTP result recreated capture resources or an overlay", appCaptureReleased())
                    SystemClock.sleep(100)
                } while (SystemClock.elapsedRealtime() < quietUntil)

                // MainActivity keeps its most recent Intent. ActivityScenario tracks this host by
                // the original launcher action/category and otherwise loses its STOPPED/DESTROYED events.
                shell("am start -W -a ${Intent.ACTION_MAIN} -c ${Intent.CATEGORY_LAUNCHER} " +
                    "--activity-reorder-to-front -n ${context.packageName}/${MainActivity::class.java.name}")
                waitFor("the original test activity resumes after the system stop") {
                    appInFront() && home.state == Lifecycle.State.RESUMED
                }
                val restartedDisplay = grantCapture(home, "restart after system revocation")
                assertNotEquals("Restart reused the old display", firstDisplay, restartedDisplay)
                if (InstrumentationRegistry.getArguments().getString("projectionRotation") == "true") {
                    verifyRotationDuringTranslation(home, allowRotatedResponse, rotatedResponseIssued)
                }
                triggerTranslation(home, "Green door", expectResult = true)
                waitFor("the floating control returns after the fresh frame") { floatingButtonVisible() }
                // The two translated cards have already proven the real network path works.
                // An out-of-frame selection must not send text from any part of this third card.
                val display = physicalDisplaySize(context)
                val outside = CaptureRegion(display.width + 10, 16, display.width + 50, 48)
                runBlocking { settings.setCaptureRegion(outside, display.width, display.height) }
                // R8 strips internal diagnostics. Observe the actual result and rejection
                // instead, including on the minified validation APK.
                waitFor("the running capture service clears the previous result") {
                    !overlayShows(phrases.getValue("Green door"))
                }
                val rejection = AppLocalePrefs.live(context).getString(R.string.capture_select_area_again)
                val requests = translator.requestCount
                withSourceCard("Private region marker") {
                    context.startService(Intent(context, CaptureService::class.java).setAction(CaptureService.ACTION_TRIGGER_ONCE))
                    waitFor("the user is asked to select the area again") {
                        overlayShows(rejection) || translator.requestCount > requests
                    }
                    assertEquals("Outside selection reached the translation provider", requests, translator.requestCount)
                    waitFor("the rejected selection also returns the floating control") { floatingButtonVisible() }
                    saveResultScreenshot(rejection, "qa-projection-region-rejected.png")
                }
                context.startService(CaptureService.stopIntent(context))
                waitFor("normal stop outside the app removes service, display, thread, windows and grant") {
                    appCaptureReleased() && !ownsProjection()
                }
                assertEquals("Late translation of rejected pixels", requests, translator.requestCount)
            }
        } catch (failure: Throwable) {
            // The AVD is disposable. Preserve evidence before teardown dismisses its activities.
            runCatching { saveFailureDiagnostics(failure) }.onFailure { failure.addSuppressed(it) }
            throw failure
        } finally {
            allowFirstResponse.countDown()
            allowRotatedResponse.countDown()
            instrumentation.runOnMainSync { peerLauncher?.unregister() }
            competingProjection?.stop()
            context.stopService(Intent(context, CaptureService::class.java))
            Timber.uproot(frameObserver)
            translator.shutdown()
            CaptureStartPreference.select(previousBackend)
            runBlocking { CaptureStartPreference.awaitPersistence() }
            runBlocking {
                settings.update { it.copy(
                    ocrEngine = previous.ocrEngine, sourceLang = previous.sourceLang, targetLang = previous.targetLang,
                    captureRegion = previous.captureRegion, captureRegionSavedScreenW = previous.captureRegionSavedScreenW,
                    captureRegionSavedScreenH = previous.captureRegionSavedScreenH,
                    floatingWindowAutoHideWhenObstructing = previous.floatingWindowAutoHideWhenObstructing,
                    floatingWindowX = previous.floatingWindowX, floatingWindowY = previous.floatingWindowY,
                    floatingWindowWidthDp = previous.floatingWindowWidthDp,
                    floatingWindowHeightDp = previous.floatingWindowHeightDp,
                    translatorEngine = previous.translatorEngine, libreTranslateApiKey = previous.libreTranslateApiKey,
                    apiTimeoutSeconds = previous.apiTimeoutSeconds,
                    libreTranslateBaseUrl = previous.libreTranslateBaseUrl, renderMode = previous.renderMode,
                ) }
            }
            if (restoreOverlay) shell("cmd appops set ${context.packageName} SYSTEM_ALERT_WINDOW $opMode")
            ui.serviceInfo = ui.serviceInfo.apply { flags = oldFlags }
        }
    }

    @Test fun withdrawingOverlayPermissionStopsCaptureAndRegrantRequiresFreshConsent() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("projectionConsent") == "true")
        assertTrue("Use the disposable Android 35 AVD", Build.VERSION.SDK_INT == 35 &&
            Build.HARDWARE in setOf("ranchu", "goldfish"))
        assertTrue(appCaptureReleased() && !shell("dumpsys media_projection").contains(", uid="))
        val op = "cmd appops set ${context.packageName} SYSTEM_ALERT_WINDOW"
        val previous = Regex("""SYSTEM_ALERT_WINDOW:\s*([a-z_]+)""")
            .find(shell("cmd appops get ${context.packageName} SYSTEM_ALERT_WINDOW"))?.groupValues?.get(1) ?: "default"
        val savedFlags = ui.serviceInfo.flags
        runBlocking { CaptureStartPreference.initialize(context) }
        val backend = requireNotNull(CaptureStartPreference.mode.value)
        try {
            ui.serviceInfo = ui.serviceInfo.apply { flags = savedFlags or AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS }
            shell("$op allow")
            waitFor("window permission enabled") { Settings.canDrawOverlays(context) }
            CaptureStartPreference.select(CaptureStartMode.SYSTEM)
            assertTrue(runBlocking { CaptureStartPreference.awaitPersistence() })
            ActivityScenario.launch(MainActivity::class.java).use { home ->
                val oldDisplay = grantCapture(home, "before withdrawing overlay permission")
                shell("$op ignore")
                waitFor("permission withdrawal stops the virtual display, projection, thread and service") {
                    !Settings.canDrawOverlays(context) && appCaptureReleased() && !ownsProjection()
                }
                shell("$op allow")
                waitFor("permission restored without reviving capture") {
                    Settings.canDrawOverlays(context) && appCaptureReleased() && !ownsProjection()
                }
                assertNotEquals(oldDisplay, grantCapture(home, "new consent after restoring overlay permission"))
                context.startService(CaptureService.stopIntent(context))
                waitFor("normal stop after regrant") { appCaptureReleased() && !ownsProjection() }
            }
        } finally {
            context.stopService(Intent(context, CaptureService::class.java))
            shell("$op $previous")
            CaptureStartPreference.select(backend)
            runBlocking { CaptureStartPreference.awaitPersistence() }
            ui.serviceInfo = ui.serviceInfo.apply { flags = savedFlags }
        }
    }

    @Test fun delayedRestoreAfterCaptureStopsDoesNotLeaveAnIdleServiceRunning() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("projectionConsent") == "true")
        assertTrue("Use the disposable Android 35 AVD", Build.VERSION.SDK_INT == 35 &&
            Build.HARDWARE in setOf("ranchu", "goldfish"))
        assertTrue(appCaptureReleased())
        ActivityScenario.launch(MainActivity::class.java).use { home ->
            try {
                // A notification tap can arrive after Android has already destroyed the service.
                home.onActivity { activity ->
                    val restore = Intent(activity, CaptureService::class.java).setAction(CaptureService.ACTION_SHOW_BUTTON)
                    repeat(2) { assertTrue(activity.startService(restore) != null) }
                }
                instrumentation.waitForIdleSync()
                waitFor("a stale Show button action releases the service", 5_000) { appCaptureReleased() }
            } finally {
                context.stopService(Intent(context, CaptureService::class.java))
            }
        }
    }

    /** Run both phases on the same fresh installation, with a real process stop between them. */
    @Test fun floatingButtonStaysUntilTheUserOptsInAndReturnsFromItsNotification() {
        val phase = InstrumentationRegistry.getArguments().getString("floatingVisibility")
        assumeTrue(phase == "default" || phase == "restart")
        assertEquals(35, Build.VERSION.SDK_INT)
        assertTrue("Use the disposable Android 35 AVD", Build.HARDWARE in setOf("ranchu", "goldfish"))
        assertTrue("Overlay permission is required for this scenario", Settings.canDrawOverlays(context))
        val notifications = requireNotNull(context.getSystemService(NotificationManager::class.java))
        assertTrue("Grant POST_NOTIFICATIONS on this AVD", notifications.areNotificationsEnabled())
        val prefs = context.getSharedPreferences("clickn_floating_picture", Context.MODE_PRIVATE)
        assertEquals("Only the second phase should have a saved user choice", phase == "restart", prefs.contains("keep_visible"))
        assertEquals("Visibility preference after launching this process", phase == "default", CompanionPrefs.keepVisible(context))
        runBlocking { CaptureStartPreference.initialize(context) }
        val previousBackend = requireNotNull(CaptureStartPreference.mode.value)
        val hadTour = FloatingMenuTourPrefs.isCompleted(context)
        val oldFlags = ui.serviceInfo.flags
        try {
            ui.serviceInfo = ui.serviceInfo.apply { flags = flags or AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS }
            FloatingMenuTourPrefs.markCompleted(context)
            CaptureStartPreference.select(CaptureStartMode.SYSTEM)
            assertTrue(runBlocking { CaptureStartPreference.awaitPersistence() })
            ActivityScenario.launch(MainActivity::class.java).use { home ->
                val display = grantCapture(home, "floating button $phase")
                home.onActivity {
                    it.startActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }
                waitFor("floating button visible above the launcher") {
                    !MainCaptureUiVisibility.snapshot().visible && floatingButtonVisible()
                }
                if (phase == "default") {
                    SystemClock.sleep(47_000)
                    assertTrue("A fresh installation hid its button after 45 seconds", floatingButtonVisible())
                    saveScreenshot("qa-floating-default.png")
                    CompanionPrefs.setKeepVisible(context, false)
                } else {
                    waitFor("opt-in hides the real overlay after idle", 62_000) { !floatingButtonVisible() }
                    assertTrue("Hiding the button stopped capture", CaptureServiceState.running.value && ownsProjection())
                    saveScreenshot("qa-floating-hidden.png")
                    val title = AppLocalePrefs.live(context).getString(R.string.floating_show_button)
                    val showButton = notifications.activeNotifications.flatMap { it.notification.actions.orEmpty().asList() }
                        .single { it.title.toString() == title }
                    repeat(2) { showButton.actionIntent.send() }
                    waitFor("notification restores the real overlay") { floatingButtonVisible() }
                    instrumentation.waitForIdleSync()
                    assertEquals("Repeated notification actions duplicated the overlay", 1, floatingButtonWindows())
                    saveScreenshot("qa-floating-restored.png")
                    shell("am start -W -a ${Intent.ACTION_MAIN} -c ${Intent.CATEGORY_LAUNCHER} " +
                        "--activity-reorder-to-front -n ${context.packageName}/${MainActivity::class.java.name}")
                    waitFor("Home is foreground and its own UI is clear of overlays") {
                        appInFront() && !floatingButtonVisible()
                    }
                    for (orientation in listOf(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE, ActivityInfo.SCREEN_ORIENTATION_PORTRAIT)) {
                        home.onActivity { it.requestedOrientation = orientation }
                        waitFor("the capture survives rotation without drawing over Home") {
                            val screen = physicalDisplaySize(context)
                            (screen.width > screen.height) == (orientation == ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE) &&
                                appInFront() && MainCaptureUiVisibility.snapshot().visible && !floatingButtonVisible() &&
                                CaptureServiceState.running.value && captureDisplays() == listOf(display)
                        }
                        showButton.actionIntent.send()
                        instrumentation.waitForIdleSync()
                        assertFalse("An action over Home exposed the overlay", floatingButtonVisible())
                    }
                    saveScreenshot("qa-floating-home.png")
                    waitFor("Home's Show button control is actionable") {
                        ui.rootInActiveWindow?.takeIf { it.packageName?.toString() == context.packageName }
                            ?.clickableForLabel(title)?.performAction(AccessibilityNodeInfo.ACTION_CLICK) == true
                    }
                    waitFor("Show button returns to the previous app and restores its overlay") {
                        !MainCaptureUiVisibility.snapshot().visible && floatingButtonVisible()
                    }
                    assertEquals(1, floatingButtonWindows())
                }
                context.stopService(Intent(context, CaptureService::class.java))
                waitFor("stopping capture removes the button and releases the grant") { appCaptureReleased() && !ownsProjection() }
            }
        } catch (failure: Throwable) {
            runCatching { saveFailureDiagnostics(failure) }.onFailure { failure.addSuppressed(it) }
            throw failure
        } finally {
            context.stopService(Intent(context, CaptureService::class.java))
            // Instrumentation can stop its process immediately after this method returns.
            if (phase == "restart") check(prefs.edit().remove("keep_visible").commit())
            if (!hadTour) FloatingMenuTourPrefs.reset(context)
            CaptureStartPreference.select(previousBackend)
            runBlocking { CaptureStartPreference.awaitPersistence() }
            ui.serviceInfo = ui.serviceInfo.apply { flags = oldFlags }
        }
    }

    // Framework text search can miss virtual Compose nodes. Follow the actual accessibility
    // children and perform the action on the labelled node or its nearest clickable ancestor.
    private fun AccessibilityNodeInfo.clickableForLabel(
        title: String, enclosing: AccessibilityNodeInfo? = null,
    ): AccessibilityNodeInfo? {
        val target = takeIf { it.isVisibleToUser && it.isEnabled && it.isClickable } ?: enclosing
        if (isVisibleToUser && (text?.toString() == title || contentDescription?.toString() == title)) return target
        for (index in 0 until childCount) {
            getChild(index)?.clickableForLabel(title, target)?.let { return it }
        }
        return null
    }

    private fun floatingButtonVisible() = floatingButtonWindows() > 0

    private fun floatingButtonWindows(): Int {
        val label = AppLocalePrefs.live(context).getString(R.string.a11y_floating_ball)
        fun hasButton(view: View): Boolean {
            if (!view.isShown) return false
            if (view.contentDescription?.startsWith(label) == true) return true
            return view is ViewGroup && (0 until view.childCount).any { hasButton(view.getChildAt(it)) }
        }
        var shown = 0
        instrumentation.runOnMainSync {
            shown = WindowInspector.getGlobalWindowViews().count {
                (it.layoutParams as? WindowManager.LayoutParams)?.type == WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY &&
                    it.isAttachedToWindow && hasButton(it)
            }
        }
        return shown
    }

    private fun saveScreenshot(name: String) {
        val bitmap = requireNotNull(ui.takeScreenshot()) { "Could not capture $name" }
        try {
            File(context.filesDir, name).outputStream().use {
                assertTrue("Could not encode $name", bitmap.compress(Bitmap.CompressFormat.PNG, 100, it))
            }
        } finally {
            bitmap.recycle()
        }
    }

    private fun grantCapture(home: ActivityScenario<MainActivity>, stage: String): Int {
        home.onActivity { it.startActivity(CaptureStartRequestActivity.newIntent(it)) }
        chooseConsent(grant = true, stage = stage)
        waitFor("running capture, virtual display and Android projection grant") {
            CaptureServiceState.running.value && serviceRunning() && captureDisplays().size == 1 && ownsProjection()
        }
        return captureDisplays().single()
    }

    private fun verifyRotationDuringTranslation(
        home: ActivityScenario<MainActivity>, release: CountDownLatch, issued: CountDownLatch,
    ) {
        val rotation = shell("wm user-rotation").trim()
        check(rotation.matches(Regex("free|lock [0-3]")))
        fun awaitCaptureSize(landscape: Boolean) {
            val manager = requireNotNull(context.getSystemService(DisplayManager::class.java))
            waitFor("projection surface matches the rotated screen (landscape=$landscape)") {
                val screen = physicalDisplaySize(context)
                val mode = manager.displays.singleOrNull { it.name == MEDIA_PROJECTION_CAPTURE_DISPLAY }?.mode
                (screen.width > screen.height) == landscape && mode?.physicalWidth == screen.width &&
                    mode.physicalHeight == screen.height && floatingButtonVisible() && CaptureServiceState.running.value
            }
        }
        try {
            // The Pixel launcher can lock orientation. Clock permits rotation and app overlays.
            check(shell("am start -W -a android.intent.action.SHOW_ALARMS").contains("Status: ok"))
            shell("wm user-rotation lock 0")
            awaitCaptureSize(landscape = false)
            triggerTranslation(home, "Amber leaf", expectResult = false, openLauncher = false)
            assertEquals(1L, issued.count)
            shell("wm user-rotation lock 1")
            awaitCaptureSize(landscape = true)
            release.countDown()
            assertTrue("The portrait response was not released", issued.await(5, TimeUnit.SECONDS))
            repeat(15) {
                assertFalse("Portrait result appeared after the turn", overlayShows(phrases.getValue("Amber leaf")))
                SystemClock.sleep(100)
            }
            triggerTranslation(home, "White moon", expectResult = true, openLauncher = false)
            // wm returns before the virtual surface changes. A card drawn before that
            // transition is correctly retired with the old capture generation.
            shell("wm user-rotation lock 0")
            awaitCaptureSize(landscape = false)
        } finally {
            release.countDown()
            shell("wm user-rotation $rotation")
        }
    }

    private fun triggerTranslation(home: ActivityScenario<MainActivity>, source: String, expectResult: Boolean,
                                   openLauncher: Boolean = true) {
        // Android Settings can deliberately hide every application overlay. The launcher allows
        // both the floating control and the controlled source to be composited into a real frame.
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (openLauncher) home.onActivity { it.startActivity(launcher) }
        waitFor("floating capture control over the launcher") {
            !MainCaptureUiVisibility.snapshot().visible && overlayCount() > 0
        }
        withSourceCard(source) {
            assertFalse("The card was submitted before its capture action", recognizedAtMs.containsKey(source))
            lastFrameMs.set(0)
            val startedMs = SystemClock.elapsedRealtime()
            val before = preparations.get()
            val taps = if (source == "Green door") 3 else 1
            instrumentation.runOnMainSync {
                repeat(taps) {
                    context.startService(Intent(context, CaptureService::class.java).setAction(CaptureService.ACTION_TRIGGER_ONCE))
                }
            }
            // Only the displayed card contains the expected source. The action carries no text,
            // and the card after restart differs from the first, so a stale frame cannot pass.
            waitFor("ML Kit recognizes '$source' in a fresh projected frame and submits it", 60_000) {
                recognizedAtMs.containsKey(source)
            }
            val recognizedMs = requireNotNull(recognizedAtMs[source])
            assertTrue("The recognition belongs to an earlier capture", recognizedMs >= startedMs)
            if (!expectResult) return@withSourceCard
            val translated = phrases.getValue(source)
            waitFor("the real floating window shows '$translated'") { overlayShows(translated) }
            if (taps > 1) {
                assertEquals("Duplicate taps submitted the same card", 1L, repeatedCardRequests.get())
                // R8 removes diagnostic logging. In debug builds also catch rejected
                // contenders restoring the overlay before the first image is captured.
                if (preparations.get() > before) {
                    assertEquals("Duplicate taps ran separate capture preparations", 1L, preparations.get() - before)
                }
            }
            val bitmapMs = lastFrameMs.get().takeIf { it >= startedMs }?.minus(startedMs)
            Log.i("ProjectionConsentTest", "restart: trigger_to_bitmap_ms=${bitmapMs ?: "unavailable"} " +
                "trigger_to_received_ocr_ms=${recognizedMs - startedMs} " +
                "trigger_to_rendered_loopback_translation_ms=${SystemClock.elapsedRealtime() - startedMs}")
            saveResultScreenshot(translated, if (openLauncher) "qa-projection-restart.png" else "qa-projection-rotated.png")
        }
    }

    // A controlled source drawn on Android's real display, separate from the app's floating controls.
    private fun withSourceCard(text: String, action: () -> Unit) {
        val display = requireNotNull(context.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY))
        val windowContext = context.createDisplayContext(display)
            .createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null)
        val windows = requireNotNull(windowContext.getSystemService(WindowManager::class.java))
        val drawn = CountDownLatch(1)
        lateinit var label: TextView
        instrumentation.runOnMainSync {
            label = TextView(windowContext).apply {
                this.text = text
                textSize = 42f
                gravity = Gravity.CENTER
                setTextColor(Color.BLACK)
                setBackgroundColor(Color.WHITE)
                viewTreeObserver.addOnDrawListener { drawn.countDown() }
            }
            windows.addView(label, WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                PixelFormat.OPAQUE,
            ))
        }
        try {
            assertTrue("Test text did not draw on the display", drawn.await(10, TimeUnit.SECONDS))
            action()
        } finally {
            instrumentation.runOnMainSync { windows.removeViewImmediate(label) }
        }
    }

    private fun overlayShows(text: String): Boolean {
        var shown = false
        instrumentation.runOnMainSync {
            shown = WindowInspector.getGlobalWindowViews().any { hasVisibleText(it, text) }
        }
        return shown
    }

    private fun hasVisibleText(view: View, text: String): Boolean {
        if (!view.isShown) return false
        if (view is TextView && view.text?.contains(text) == true) return true
        return view is ViewGroup && (0 until view.childCount).any { hasVisibleText(view.getChildAt(it), text) }
    }

    private fun saveResultScreenshot(translated: String, filename: String) {
        val drawn = CountDownLatch(1)
        instrumentation.runOnMainSync {
            val result = WindowInspector.getGlobalWindowViews().first { hasVisibleText(it, translated) }
            // Let the confirmed label reach the compositor before taking the fixture screenshot.
            result.postOnAnimation { result.postOnAnimation { drawn.countDown() } }
        }
        assertTrue("Result window did not draw", drawn.await(5, TimeUnit.SECONDS))
        saveScreenshot(filename)
    }

    private fun chooseConsent(grant: Boolean, stage: String) {
        Log.i("ProjectionConsentTest", "awaiting SystemUI for $stage")
        waitFor("SystemUI consent ($stage)") {
            val root = ui.rootInActiveWindow ?: return@waitFor false
            if (root.packageName?.toString() != "com.android.systemui") return@waitFor false
            val positive = root.findAccessibilityNodeInfosByViewId("android:id/button1").firstOrNull()
            val negative = root.findAccessibilityNodeInfosByViewId("android:id/button2").firstOrNull()
            if (positive == null || negative == null) return@waitFor false
            val target = if (grant) positive else negative
            target.isVisibleToUser && target.isEnabled && target.performAction(AccessibilityNodeInfo.ACTION_CLICK)
        }
    }

    private fun appInFront(): Boolean {
        if (ui.rootInActiveWindow?.packageName?.toString() != context.packageName) return false
        var mainResumed = false
        instrumentation.runOnMainSync {
            mainResumed = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                .any { it is MainActivity && !it.isFinishing }
        }
        return mainResumed
    }

    private fun saveFailureDiagnostics(failure: Throwable) {
        val dir = File(context.filesDir, "qa-projection-failure").also { it.mkdirs() }
        val activities = shell("dumpsys activity activities")
        val windows = shell("dumpsys window windows")
        val recentLog = shell("logcat -d -t 1800 -v threadtime")
        File(dir, "activities.txt").writeText(activities)
        File(dir, "windows.txt").writeText(windows)
        File(dir, "logcat.txt").writeText(recentLog)
        val state = "backend=${CaptureStartPreference.mode.value}, overlay=${Settings.canDrawOverlays(context)}, " +
            "accessibility=${AccessibilityServiceStatus.isEnabled(context)}, " +
            activities.lineSequence().filter { it.contains("ResumedActivity") || it.contains("topResumedActivity") }
                .take(3).joinToString(" ").trim()
        File(dir, "failure.txt").writeText("${failure.stackTraceToString()}\n$state")
        Log.e("ProjectionConsentTest", state)
        failure.addSuppressed(AssertionError("$state; full Activity/Window stacks and logcat: files/qa-projection-failure/"))
    }

    private fun ownsProjection() = shell("dumpsys media_projection").contains("(${context.packageName}, uid=")

    private fun captureDisplays() = requireNotNull(context.getSystemService(DisplayManager::class.java)).displays
        .filter { it.name == MEDIA_PROJECTION_CAPTURE_DISPLAY }.map { it.displayId }

    @Suppress("DEPRECATION") // Android still reports this app's own running services.
    private fun serviceRunning() = requireNotNull(context.getSystemService(ActivityManager::class.java))
        .getRunningServices(Int.MAX_VALUE).any { it.service.className == CaptureService::class.java.name }

    private fun captureWorkerAlive() = Thread.getAllStackTraces().keys.any { it.isAlive && it.name == "MediaProjection-Capture" }

    private fun overlayCount(): Int {
        var count = 0
        instrumentation.runOnMainSync {
            count = WindowInspector.getGlobalWindowViews().count {
                it.isAttachedToWindow && (it.layoutParams as? WindowManager.LayoutParams)?.type ==
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            }
        }
        return count
    }

    private fun appCaptureReleased() = !CaptureServiceState.running.value && captureDisplays().isEmpty() &&
        !serviceRunning() && !captureWorkerAlive() && overlayCount() == 0

    private fun waitFor(label: String, timeoutMs: Long = 25_000L, condition: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + timeoutMs
        do {
            if (condition()) return
            SystemClock.sleep(150)
        } while (SystemClock.elapsedRealtime() < deadline)
        val root = ui.rootInActiveWindow
        val buttons = listOf("button1", "button2").map { id ->
            root?.findAccessibilityNodeInfosByViewId("android:id/$id")?.map { it.text }
        }
        throw AssertionError(
            "$label timed out. Foreground=${root?.packageName}, buttons=$buttons, service=${serviceRunning()}, " +
                "running=${CaptureServiceState.running.value}, displays=${captureDisplays()}, worker=${captureWorkerAlive()}, " +
                "overlays=${overlayCount()}, recognized=${recognizedAtMs.keys}, ${shell("dumpsys media_projection").trim()}",
        )
    }

    private fun shell(command: String): String =
        ParcelFileDescriptor.AutoCloseInputStream(ui.executeShellCommand(command)).bufferedReader().use { it.readText() }
}
