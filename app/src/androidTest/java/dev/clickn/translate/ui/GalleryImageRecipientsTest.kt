package dev.clickn.translate.ui

import android.graphics.Bitmap
import android.net.Uri
import androidx.activity.compose.setContent
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.text.TextLayoutResult
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.OpenAiRequestOptions
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy
import dev.clickn.translate.ui.theme.ThemeMode
import java.io.File
import java.util.Locale
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class GalleryImageRecipientsTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun changingThePresetUpdatesTheCardButKeepsThePendingSubmission() {
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val mode = args.getString("journeyRun")
        val language = args.getString("journeyLocale") ?: "en"
        val theme = args.getString("journeyTheme") ?: "light"
        require(language in setOf("en", "ru", "de", "es", "fr", "zh-CN") && theme in setOf("light", "dark"))
        val frames = mode?.let {
            require(it.matches(Regex("[A-Za-z0-9_-]{1,40}")))
            File(target.filesDir, "qa-gallery-recipients/$it/$theme-$language").apply { check(isDirectory || mkdirs()) }
        }
        val oldLanguage = AppLocalePrefs.read(target)
        val oldLocale = Locale.getDefault()
        val directory = File(target.cacheDir, "gallery-notice-${System.nanoTime()}")
        check(directory.mkdir())
        try {
            AppLocalePrefs.write(target, language)
            val context = AppLocalePrefs.wrap(target)
            val image = Bitmap.createBitmap(10, 10, Bitmap.Config.ARGB_8888)
            val images = try {
                List(GalleryTranslationWorkPolicy.FOREGROUND_IMAGE_THRESHOLD) { index ->
                    val file = File(directory, "$index.png")
                    file.outputStream().use { assertTrue(image.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                    Uri.fromFile(file).toString()
                }
            } finally { image.recycle() }
            val textOnly = Settings(ocrEngine = OcrEngineKind.ML_KIT_LATIN, translatorEngine = TranslatorEngine.OPENAI)
            val visual = textOnly.copy(openAiRequestOptions = OpenAiRequestOptions(sendScreenImage = true))
            val current = mutableStateOf(textOnly)
            val selection = mutableStateOf(images.take(1))
            val screen = mutableStateOf(R.string.gallery_confirm_title)
            ActivityScenario.launch(MainActivity::class.java).use { session ->
                session.onActivity { activity ->
                    activity.setContent {
                        activity.MainWindowTheme(if (theme == "dark") ThemeMode.DARK else ThemeMode.LIGHT) {
                            when (screen.value) {
                                R.string.gallery_tasks_title -> GalleryTranslationTasksScreen({}, {}, {})
                                R.string.gallery_task_detail_title -> GalleryTranslationTaskDetailScreen("test-missing", {}, {})
                                else -> GalleryTranslationConfirmContent(
                                    current.value, selection.value, { fail("Unexpected selection change") },
                                    { fail("Left the gallery") }, { fail("Unexpected import") }, hiltViewModel(), hiltViewModel(),
                                )
                            }
                        }
                    }
                }
                val list = compose.onNode(hasScrollToIndexAction())
                val translator = context.getString(translatorEngineLabelRes(TranslatorEngine.OPENAI))
                val ocr = context.getString(ocrEngineLabelRes(OcrEngineKind.UMI_OCR))
                fun notice(name: String) = hasText(context.getString(R.string.gallery_confirm_image_recipients, name))
                val dialog = hasAnyAncestor(isDialog())
                val clipped = mutableListOf<String>()
                fun checkLabel(key: Int, button: Boolean = false) {
                    val label = context.getString(key)
                    val action = hasAnyAncestor(hasClickAction())
                    val text = compose.onNode(hasText(label) and (if (button) action else !action), useUnmergedTree = true)
                    text.assertIsDisplayed()
                    val bounds = text.fetchSemanticsNode().boundsInWindow
                    text.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { read ->
                        val layouts = mutableListOf<TextLayoutResult>()
                        assertTrue(label, read(layouts))
                        val layout = layouts.single()
                        // The paragraph can occupy the entire app bar slot while the text wraps content.
                        // Compare the rendered lines with the visible label, including any parent clipping.
                        val lines = 0 until layout.lineCount
                        val width = lines.maxOf { layout.getLineRight(it) - layout.getLineLeft(it) }
                        if (layout.didOverflowHeight || layout.multiParagraph.height > bounds.height + 1f ||
                            width > bounds.width + 1f || lines.any { layout.isLineEllipsized(it) } ||
                            layout.getLineEnd(lines.last, visibleEnd = true) != label.length) {
                            clipped += "$label: ${width}x${layout.multiParagraph.height} in ${bounds.width}x${bounds.height}"
                        }
                    }
                }
                checkLabel(R.string.gallery_confirm_title)
                checkLabel(R.string.gallery_confirm_create, button = true)
                compose.scrollToControl(list, hasText(context.getString(R.string.gallery_confirm_translator, translator)))
                compose.onNode(notice(translator)).assertDoesNotExist()
                compose.runOnIdle { current.value = visual }
                compose.scrollToControl(list, notice(translator))
                frames?.let { captureUiFixture(compose, it, "one-image") }
                compose.runOnIdle { selection.value = images }
                val create = hasText(context.getString(R.string.gallery_confirm_create)) and hasClickAction()
                compose.onNode(create).assertIsEnabled().performClick()
                compose.scrollToControl(compose.onNode(hasScrollAction() and dialog), notice(translator) and dialog)
                compose.runOnIdle { current.value = textOnly.copy(ocrEngine = OcrEngineKind.UMI_OCR) }
                compose.onNode(notice(translator) and dialog).assertIsDisplayed()
                compose.onNode(notice(ocr) and dialog).assertDoesNotExist()
                frames?.let { captureUiFixture(compose, it, "confirmation") }
                compose.onNode(hasText(context.getString(android.R.string.cancel)) and dialog).performClick()
                compose.onNode(notice(translator)).assertDoesNotExist()
                compose.scrollToControl(list, notice(ocr))
                compose.runOnIdle { current.value = visual.copy(ocrEngine = OcrEngineKind.UMI_OCR) }
                val names = android.icu.text.ListFormatter.getInstance(context.resources.configuration.locales[0])
                    .format(listOf(ocr, translator))
                compose.scrollToControl(list, notice(names))
                frames?.let { captureUiFixture(compose, it, "two-services") }
                val direct = context.getString(translatorEngineLabelRes(TranslatorEngine.YOUDAO_PICTRANS))
                compose.runOnIdle {
                    current.value = visual.copy(ocrEngine = OcrEngineKind.UMI_OCR, translatorEngine = TranslatorEngine.YOUDAO_PICTRANS)
                }
                compose.scrollToControl(list, hasText(context.getString(R.string.gallery_confirm_ocr, direct)))
                compose.scrollToControl(list, notice(direct))
                compose.onNode(hasText(context.getString(R.string.gallery_confirm_ocr, ocr))).assertDoesNotExist()
                frames?.let { captureUiFixture(compose, it, "direct-image") }
                compose.runOnIdle { current.value = textOnly.copy(translatorEngine = TranslatorEngine.GOOGLE_ML_KIT) }
                compose.onNode(notice(direct)).assertDoesNotExist()
                compose.onNode(notice(names)).assertDoesNotExist()
                compose.onNode(notice(ocr)).assertDoesNotExist()
                compose.onNode(notice(translator)).assertDoesNotExist()
                compose.runOnIdle { screen.value = R.string.gallery_tasks_title }
                frames?.let { captureUiFixture(compose, it, "tasks") }
                checkLabel(R.string.gallery_tasks_title)
                val add = context.getString(R.string.gallery_tasks_new)
                compose.onNode((hasText(add) or hasContentDescription(add)) and hasClickAction()).assertIsDisplayed()
                if (compose.onAllNodesWithText(add).fetchSemanticsNodes().isNotEmpty())
                    checkLabel(R.string.gallery_tasks_new, button = true)
                compose.runOnIdle { screen.value = R.string.gallery_task_detail_title }
                frames?.let { captureUiFixture(compose, it, "detail") }
                checkLabel(R.string.gallery_task_detail_title)
                compose.onNodeWithContentDescription(context.getString(R.string.gallery_task_more_actions)).assertIsDisplayed()
                assertTrue("Clipped gallery labels: $clipped", clipped.isEmpty())
            }
        } finally {
            AppLocalePrefs.write(target, oldLanguage)
            Locale.setDefault(oldLocale)
            directory.deleteRecursively()
        }
    }
}
