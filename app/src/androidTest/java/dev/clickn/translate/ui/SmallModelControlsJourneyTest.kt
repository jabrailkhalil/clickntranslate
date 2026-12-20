package dev.clickn.translate.ui

import android.content.Context
import android.content.ContextWrapper
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.compose.setContent
import androidx.activity.result.ActivityResultRegistry
import androidx.activity.result.ActivityResultRegistryOwner
import androidx.activity.result.contract.ActivityResultContract
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Button
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.dp
import androidx.core.app.ActivityOptionsCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.translate.MlKitDownloadPhase
import dev.clickn.translate.translate.MlKitModelDownloadState
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import java.util.concurrent.atomic.AtomicInteger
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SmallModelControlsJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun downloadActionsFeedbackAndConfirmation() {
        val current = mutableStateOf(MlKitDownloadPhase.IDLE)
        val pair = mutableStateOf("ja" to "en")
        val downloads = AtomicInteger()
        val cancelled = AtomicInteger()
        val removed = mutableListOf<Pair<String,String>>()
        fixture(content = {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                ExternalBrowserLinkButton("https://example.invalid/manual/model/download/supported-languages", "Fixture documentation")
                Row {
                    DestructiveTextButton("Remove active", {}, true)
                    DestructiveTextButton("Remove disabled", {}, false)
                }
                MlKitModelDownloadActions(current.value == MlKitDownloadPhase.DOWNLOADING, "Start fixture",
                    { downloads.incrementAndGet() }, { cancelled.incrementAndGet() }, 72L,
                    downloadEnabled = current.value != MlKitDownloadPhase.READY) {
                    MlKitSourceModelDeleteButton(pair.value, "Fixture Japanese", enabled = current.value == MlKitDownloadPhase.READY) { removed += it }
                }
                MlKitModelDownloadFeedback(MlKitModelDownloadState(pair = pair.value, phase = current.value,
                    missingLanguages = setOf("ja"), error = "Fixture reason", requestId = 72L))
            }
        }) { context, output ->
            fun set(phase: MlKitDownloadPhase) = compose.runOnIdle { current.value = phase }
            fun node(id: Int) = compose.onNodeWithText(context.getString(id))
            fun capture(name: String) = captureUiFixture(compose, output, name)
            compose.onNodeWithText("Remove disabled").assertIsNotEnabled()
            compose.onNodeWithContentDescription("Fixture documentation").assertIsDisplayed()
            capture("01-idle")
            compose.onNodeWithText("Start fixture").performClick()
            assertEquals(1,downloads.get())
            set(MlKitDownloadPhase.DOWNLOADING)
            compose.onNodeWithText("Start fixture").assertIsNotEnabled()
            capture("02-active")
            node(R.string.model_download_cancel).performClick()
            capture("03-cancel")
            compose.onNode(hasText(context.getString(R.string.model_download_cancel_confirm_ok)) and hasAnyAncestor(isDialog())).performClick()
            assertEquals(1,cancelled.get())
            for ((phase, name) in listOf(MlKitDownloadPhase.CANCELLED to "04-cancelled", MlKitDownloadPhase.FAILED to "05-failed",
                MlKitDownloadPhase.TIMED_OUT to "06-timeout", MlKitDownloadPhase.READY to "07-ready")) {
                set(phase)
                capture(name)
            }
            node(R.string.settings_model_delete_confirm_yes).performClick()
            capture("08-delete")
            compose.onNode(hasText(context.getString(R.string.settings_model_delete_confirm_yes)) and hasAnyAncestor(isDialog())).performClick()
            assertEquals(listOf("ja" to "en"),removed)
            node(R.string.settings_model_delete_confirm_yes).performClick()
            compose.runOnIdle { pair.value = "ko" to "en" }
            compose.onAllNodes(isDialog()).assertCountEquals(0)
        }
    }

    @Test fun permissionContinuationRunsWithGrantedAndDeniedCallbacks() {
        val requested = mutableListOf<Int>()
        val resumed = mutableListOf<String>()
        var granted = false
        val registry = object : ActivityResultRegistry() {
            override fun <I,O> onLaunch(requestCode: Int, contract: ActivityResultContract<I,O>, input: I, options: ActivityOptionsCompat?) {
                requested += requestCode
            }
        }
        val owner = object : ActivityResultRegistryOwner { override val activityResultRegistry = registry }
        fixture(content = {
            val underlying = LocalContext.current
            val fake = remember(underlying) {
                object : ContextWrapper(underlying) {
                    override fun checkPermission(permission: String, pid: Int, uid: Int): Int =
                        if (permission == android.Manifest.permission.POST_NOTIFICATIONS) {
                            if (granted) PackageManager.PERMISSION_GRANTED else PackageManager.PERMISSION_DENIED
                        } else super.checkPermission(permission,pid,uid)
                }
            }
            CompositionLocalProvider(LocalContext provides fake, LocalActivityResultRegistryOwner provides owner) {
                val gate = rememberModelDownloadNotificationPermissionGate()
                Column { for (label in listOf("First","Second","Allowed")) Button(onClick = { gate { resumed += label } }) { Text(label) } }
            }
        }) { _, output ->
            compose.onNodeWithText("First").performClick()
            val runtimePermission = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
            if (runtimePermission) {
                assertEquals(1, requested.size)
                assertTrue(resumed.isEmpty())
                compose.runOnIdle { registry.dispatchResult(requested.single(), false) }
            } else {
                assertTrue(requested.isEmpty())
            }
            assertEquals(listOf("First"),resumed)
            compose.onNodeWithText("Second").performClick()
            if (runtimePermission) {
                assertEquals(2, requested.size)
                assertEquals(listOf("First"), resumed)
                compose.runOnIdle { granted = true; registry.dispatchResult(requested.last(), true) }
            }
            assertEquals(listOf("First", "Second"), resumed)
            compose.onNodeWithText("Allowed").performClick()
            assertEquals(if (runtimePermission) 2 else 0, requested.size)
            assertEquals(listOf("First","Second","Allowed"),resumed)
            File(output,"permission-contract.json").writeText(JSONObject().put("requests",requested.size).put("actions",JSONArray(resumed)).toString())
        }
    }

    private fun fixture(content: @Composable () -> Unit, check: (Context,File) -> Unit) {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val context = instrument.targetContext
        val args = InstrumentationRegistry.getArguments()
        val run = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val lang = args.getString("journeyLocale") ?: "en"
        require(run in setOf("baseline","candidate") && theme in setOf("dark","light") && lang in setOf("en","ru"))
        val directory = File(context.filesDir, "qa-model-controls/$run/$theme-$lang")
        kotlin.check(directory.isDirectory || directory.mkdirs())
        val old = AppLocalePrefs.read(context)
        val locale = Locale.getDefault()
        try {
            AppLocalePrefs.write(context,lang)
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window,activity.window.decorView).hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent { ClickTranslateTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                        Surface(Modifier.fillMaxSize()) { content() }
                    } }
                }
                try { check(AppLocalePrefs.wrap(context),directory) }
                catch (t: Throwable) { runCatching { captureUiFixture(compose,directory,"failure") }; throw t }
            }
        } finally {
            AppLocalePrefs.write(context,old)
            Locale.setDefault(locale)
        }
    }
}
