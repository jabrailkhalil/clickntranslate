package dev.clickn.translate.ui

import android.app.Activity
import android.app.Instrumentation
import android.content.ClipboardManager
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.setContent
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.state.ToggleableState
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.content.IntentCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicReference
import java.util.zip.ZipInputStream
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LogScreenJourneyTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun filterPreviewAndExportSyntheticImage() = withLogScreen { ctx, repo, image, output, capture ->
        val imageDescription = ctx.getString(R.string.log_capture_image_content_description)
        compose.onNodeWithText(ctx.getString(R.string.log_empty_no_logs)).assertIsDisplayed()
        capture("01-empty")
        compose.runOnIdle {
            repo.info(LogRepository.Category.CAPTURE, "Synthetic capture", imagePath = image.path, timestamp = 1_700_000_000_000)
            repo.warn(LogRepository.Category.OCR, "Synthetic recognition", elapsedMs = 523, timestamp = 1_700_000_001_000)
            repo.error(LogRepository.Category.TRANSLATE, "Synthetic service error", elapsedMs = 1_250, timestamp = 1_700_000_002_000)
        }
        compose.onNodeWithText("Synthetic service error").assertIsDisplayed()
        capture("02-entries")
        compose.onNode(hasText(ctx.getString(R.string.log_filter_errors)) and hasClickAction()).performClick()
        compose.onNodeWithText("Synthetic service error").assertIsDisplayed()
        compose.onNodeWithText("Synthetic recognition").assertIsDisplayed()
        compose.onNodeWithText("Synthetic capture").assertDoesNotExist()
        capture("03-errors")
        compose.onNodeWithContentDescription(ctx.getString(R.string.log_share)).performClick()
        compose.onNodeWithText(ctx.getString(R.string.log_export_include_images_unavailable)).assertIsDisplayed()
        capture("04-export-text")
        compose.onNodeWithText(ctx.getString(R.string.log_export_cancel)).performClick()
        compose.onNode(hasText(ctx.getString(R.string.log_category_ocr)) and hasClickAction()).performClick()
        compose.onNodeWithText("Synthetic recognition").assertIsDisplayed()
        capture("08-ocr-filter")
        compose.onNode(hasText(ctx.getString(R.string.log_filter_all_format, 3)) and hasClickAction()).performClick()
        compose.onNodeWithText("Synthetic capture").assertIsDisplayed()
        compose.onNodeWithContentDescription(imageDescription).performClick()
        compose.onNodeWithText(ctx.getString(R.string.log_capture_image_dialog_title)).assertIsDisplayed()
        capture("05-image")
        Espresso.pressBack()
        val expired = File(image.parentFile, "expired-capture.png")
        compose.runOnIdle {
            repo.pair(LogRepository.Category.TRANSLATE, "fixture source", "fixture translation")
            repo.info(LogRepository.Category.CAPTURE, "Expired capture", imagePath = expired.path)
        }
        compose.onNodeWithContentDescription(ctx.getString(R.string.log_share)).performClick()
        val checkbox = compose.onNode(isToggleable())
        val initiallyChecked = checkbox.fetchSemanticsNode().config[SemanticsProperties.ToggleableState] == ToggleableState.On
        if (!initiallyChecked) {
            checkbox.performClick()
        }
        checkbox.assertIsOn()
        compose.mainClock.advanceTimeBy(500)
        compose.waitForIdle()
        capture("06-export-zip")
        interceptShare { chooser ->
            val data = requireNotNull(IntentCompat.getParcelableExtra(chooser, Intent.EXTRA_INTENT, Intent::class.java))
            assertEquals(Intent.ACTION_SEND, data.action)
            val uri = requireNotNull(IntentCompat.getParcelableExtra(data, Intent.EXTRA_STREAM, Uri::class.java))
            val names = mutableListOf<String>()
            val export = JSONObject().put("mime", data.type).put("subject", data.getStringExtra(Intent.EXTRA_SUBJECT))
                .put("initialIncludeImages", initiallyChecked)
                .put("fileName", sharedName(ctx, uri)).put("grantsRead", data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0)
            ZipInputStream(requireNotNull(ctx.contentResolver.openInputStream(uri))).use { archive ->
                while (true) {
                    val entry = archive.nextEntry ?: break
                    names += entry.name
                    if (entry.name.endsWith(".png")) assertTrue(archive.readBytes().contentEquals(image.readBytes()))
                    if (entry.name.endsWith(".txt")) export.put(entry.name, archive.readBytes().toString(Charsets.UTF_8))
                }
            }
            assertTrue(names.any { it.endsWith(".txt") })
            assertTrue(names.any { it.startsWith("images/") && it.endsWith(".png") })
            val log = export.getString("clickntranslate-log.txt")
            val included = names.single { it.startsWith("images/") }
            val imageLabel = ctx.getString(R.string.log_export_image).trimEnd()
            val timeLabel = ctx.getString(R.string.log_export_export_time).trimEnd()
            assertTrue("The text should identify the attached image", log.contains("$imageLabel $included"))
            assertFalse("Keep the cache path on the device", log.contains(image.absolutePath))
            assertFalse("An expired image should have no attachment link", log.contains(expired.name))
            assertTrue(log.contains("Expired capture"))
            assertTrue(log.contains(ctx.getString(R.string.log_export_source).trimEnd() + " fixture source"))
            assertTrue(log.contains(ctx.getString(R.string.log_export_translated).trimEnd() + " fixture translation"))
            assertTrue("Separate the export time from its label", log.contains("$timeLabel "))
            File(output, "export-contract.json").writeText(export.toString())
        }
        compose.onNodeWithContentDescription(ctx.getString(R.string.log_share)).performClick()
        if (checkbox.fetchSemanticsNode().config[SemanticsProperties.ToggleableState] == ToggleableState.On) {
            checkbox.performClick()
        }
        interceptShare { chooser ->
            val data = sharePayload(chooser)
            assertEquals("text/plain", data.type)
            val text = requireNotNull(data.getStringExtra(Intent.EXTRA_TEXT))
            assertTrue(text.contains(ctx.getString(R.string.log_export_image).trimEnd() + " " + image.name))
            assertFalse(text.contains(image.absolutePath))
            assertFalse(data.hasExtra(Intent.EXTRA_STREAM))
        }
        compose.onNodeWithContentDescription(ctx.getString(R.string.log_clear)).performClick()
        compose.runOnIdle { assertTrue(repo.entries.value.isEmpty()) }
    }

    @Test fun longMessageAndTranslationPair() = withLogScreen { ctx, repo, image, output, capture ->
        val longText = (1..100).joinToString("\n") { "Synthetic line " + it.toString().padStart(3, '0') }
        val expand = ctx.getString(R.string.log_action_expand_full)
        val collapse = ctx.getString(R.string.log_action_collapse)
        // Record document states before a clipboard write opens Android's system preview.
        compose.runOnIdle { repo.pair(LogRepository.Category.TRANSLATE, "fixture source", "fixture translation", 630) }
        compose.onNodeWithText("fixture source", substring = true).assertIsDisplayed()
        compose.onNodeWithText("fixture translation", substring = true).assertIsDisplayed()
        capture("09-pair")
        val missing = File(image.parentFile, "qa-log-image-does-not-exist.png")
        check(!missing.exists())
        compose.runOnIdle {
            repo.clear()
            repo.info(LogRepository.Category.CAPTURE, "Missing screenshot", imagePath = missing.path, timestamp = 1_700_000_004_000)
        }
        compose.waitUntil(5_000) { compose.onAllNodesWithText(missing.name, substring = true).fetchSemanticsNodes().isNotEmpty() }
        capture("10-missing-image")
        compose.runOnIdle {
            repo.clear()
            repo.pair(LogRepository.Category.TRANSLATE, longText + " SOURCE END", longText + " TARGET END")
        }
        val pairDetails = JSONObject().apply {
            put("sourceEndPresent", compose.onAllNodesWithText("SOURCE END", substring = true).fetchSemanticsNodes().isNotEmpty())
            put("translationEndPresent", compose.onAllNodesWithText("TARGET END", substring = true).fetchSemanticsNodes().isNotEmpty())
            put("expandAction", compose.onAllNodes(hasText(expand) or hasContentDescription(expand)).fetchSemanticsNodes().isNotEmpty())
        }
        File(output, "long-pair-contract.json").writeText(pairDetails.toString())
        compose.runOnIdle {
            repo.clear()
            repo.error(LogRepository.Category.CRASH, longText, timestamp = 1_700_000_003_000)
        }
        compose.onNode(hasText(expand) or hasContentDescription(expand)).performScrollTo().performClick()
        compose.onNodeWithText("Synthetic line 100", substring = true).assertExists()
        compose.onNode(hasText(collapse) or hasContentDescription(collapse)).performScrollTo()
        capture("07-expanded")
        // Android 8 creates a Handler when this service is first resolved.
        val clipboard = compose.runOnIdle { requireNotNull(ctx.getSystemService(ClipboardManager::class.java)) }
        val priorClip = compose.runOnIdle { clipboard.primaryClip }
        val actions = JSONObject()
        try {
            // The copy snackbar shares the bottom edge with these buttons. Exercise share first.
            interceptShare(click = {
                compose.onNodeWithText(ctx.getString(R.string.log_action_share_full)).performScrollTo().performClick()
            }) { outer ->
                val inner = sharePayload(outer)
                val shared = inner.getStringExtra(Intent.EXTRA_TEXT).orEmpty()
                assertEquals(longText, shared)
                actions.put("shared", shared).put("shareMime", inner.type).put("shareAction", outer.action)
            }
            compose.onNodeWithText(ctx.getString(R.string.log_action_copy_full)).performClick()
            val copied = compose.runOnIdle { clipboard.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString().orEmpty() }
            assertEquals(longText, copied)
            actions.put("clipboard", copied)
            File(output, "action-contract.json").writeText(actions.toString())
        } finally {
            compose.runOnIdle {
                when {
                    priorClip != null -> clipboard.setPrimaryClip(priorClip)
                    android.os.Build.VERSION.SDK_INT >= 28 -> clipboard.clearPrimaryClip()
                    else -> clipboard.setPrimaryClip(ClipData.newPlainText("", ""))
                }
            }
        }
        compose.waitUntil(8_000) {
            compose.onAllNodesWithText(ctx.getString(R.string.log_snack_copied_full)).fetchSemanticsNodes().isEmpty()
        }
        compose.onNode(hasText(collapse) or hasContentDescription(collapse)).performScrollTo().performClick()
        compose.onNodeWithText("Synthetic line 100", substring = true).assertDoesNotExist()
        val oversized = "Synthetic oversized note\n" + "0123456789".repeat(30_000)
        compose.runOnIdle {
            repo.clear()
            repo.error(LogRepository.Category.CRASH, oversized, timestamp = 1_700_000_007_000)
        }
        val large = JSONObject()
        interceptShare(click = {
            // Android may still place its clipboard preview over the app on the second share.
            compose.onNodeWithText(ctx.getString(R.string.log_action_share_full)).performScrollTo()
                .performSemanticsAction(SemanticsActions.OnClick)
        }) { outer ->
            val send = sharePayload(outer)
            val attachment = requireNotNull(IntentCompat.getParcelableExtra(send, Intent.EXTRA_STREAM, Uri::class.java))
            val actual = ctx.contentResolver.openInputStream(attachment)!!.use { it.readBytes().toString(Charsets.UTF_8) }
            assertEquals(oversized, actual)
            large.put("fileName", sharedName(ctx, attachment)).put("mime", send.type)
                .put("grantsRead", send.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0)
        }
        val previous = compose.runOnIdle { clipboard.primaryClip }
        try {
            compose.onNodeWithText(ctx.getString(R.string.log_action_copy_full)).performScrollTo()
                .performSemanticsAction(SemanticsActions.OnClick)
            val full = compose.runOnIdle { clipboard.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString().orEmpty() }
            assertTrue(full.isNotEmpty())
            val hash = MessageDigest.getInstance("SHA-256").digest(full.toByteArray()).joinToString("") { "%02x".format(it) }
            large.put("clipboardChars", full.length).put("clipboardSHA256", hash)
                .put("clipboardPrefix", full.take(100)).put("clipboardSuffix", full.takeLast(100))
            File(output, "large-contract.json").writeText(large.toString())
        } finally {
            compose.runOnIdle {
                when {
                    previous != null -> clipboard.setPrimaryClip(previous)
                    android.os.Build.VERSION.SDK_INT >= 28 -> clipboard.clearPrimaryClip()
                    else -> clipboard.setPrimaryClip(ClipData.newPlainText("", ""))
                }
            }
        }
    }

    private fun sharedName(context: Context, uri: Uri): String = context.contentResolver.query(
        uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null,
    )?.use { if (it.moveToFirst()) it.getString(0) else null }.orEmpty()

    private fun sharePayload(intent: Intent): Intent = if (intent.action == Intent.ACTION_CHOOSER) {
        requireNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_INTENT, Intent::class.java))
    } else intent

    private fun interceptShare(click: (() -> Unit)? = null, verify: (Intent) -> Unit) {
        val instrument = InstrumentationRegistry.getInstrumentation()
        val shared = AtomicReference<Intent?>()
        val monitor = object : Instrumentation.ActivityMonitor() {
            override fun onStartActivity(intent: Intent): Instrumentation.ActivityResult? {
                if (intent.action !in setOf(Intent.ACTION_CHOOSER, Intent.ACTION_SEND)) return null
                shared.set(intent)
                return Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null)
            }
        }
        instrument.addMonitor(monitor)
        try {
            val ctx = AppLocalePrefs.wrap(instrument.targetContext)
            if (click == null) compose.onNodeWithText(ctx.getString(R.string.log_export_action)).performClick() else click()
            compose.waitUntil(10_000) { shared.get() != null }
            verify(requireNotNull(shared.get()))
        } finally {
            instrument.removeMonitor(monitor)
        }
    }

    private fun withLogScreen(actions: (Context, LogRepository, File, File, (String) -> Unit) -> Unit) {
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun") ?: "candidate"
        val theme = args.getString("journeyTheme") ?: "light"
        val language = args.getString("journeyLocale") ?: "en"
        require(mode.matches(Regex("[A-Za-z0-9_-]{1,40}")) && theme in setOf("light", "dark") &&
            language in setOf("en", "ru", "de", "es", "fr", "zh-CN"))
        val directory = File(target.filesDir, "qa-log-screen/$mode/$theme-$language")
        check(directory.isDirectory || directory.mkdirs())
        val picture = File(target.cacheDir, "qa-journey-log-image.png")
        val bitmap = Bitmap.createBitmap(128, 72, Bitmap.Config.ARGB_8888)
        try {
            Canvas(bitmap).apply {
                drawColor(0xff9c9cb4.toInt())
                drawRect(20f, 16f, 104f, 55f, Paint().apply { color = 0xff35455e.toInt() })
            }
            picture.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        } finally {
            bitmap.recycle()
        }
        val oldTag = AppLocalePrefs.read(target)
        val oldLocale = Locale.getDefault()
        val repository = LogRepository()
        try {
            AppLocalePrefs.write(target, language)
            val ctx = AppLocalePrefs.wrap(target)
            val model = LogViewModel(repository)
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    WindowCompat.getInsetsController(activity.window, activity.window.decorView).hide(WindowInsetsCompat.Type.statusBars())
                    activity.setContent {
                        activity.MainWindowTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            LogScreen(onBack = {}, viewModel = model)
                        }
                    }
                }
                try {
                    actions(ctx, repository, picture, directory) { captureUiFixture(compose, directory, it) }
                } catch (failure: Throwable) {
                    runCatching { captureUiFixture(compose, directory, "failure") }
                    throw failure
                }
            }
        } finally {
            picture.delete()
            AppLocalePrefs.write(target, oldTag)
            Locale.setDefault(oldLocale)
        }
    }
}
