package dev.clickn.translate.ui

import android.content.res.Configuration
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.R
import dev.clickn.translate.gallery.GalleryExportResult
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class GalleryExportFeedbackDeviceTest {
    private fun localized(tag: String) = InstrumentationRegistry.getInstrumentation().targetContext.let { app ->
        app.createConfigurationContext(Configuration(app.resources.configuration).apply {
            setLocale(Locale.forLanguageTag(tag))
        })
    }

    @Test fun exportCountsUseTheSelectedLanguageAndNeverCallATextFileAnImage() {
        val saved = mapOf(
            "en" to "Saved 1 file.",
            "de" to "1 Datei gespeichert.",
            "es" to "Se guardó 1 archivo.",
            "fr" to "1 fichier enregistré.",
            "ru" to "Сохранён 1 файл.",
            "zh-CN" to "已保存 1 个文件。",
        )
        for ((tag, single) in saved) {
            val context = localized(tag)
            fun message(ok: Int, failed: Int) = GalleryExportSession.Report(
                "fixture", GalleryExportResult(ok + failed, ok, failed), null,
            ).message(context)
            assertEquals(tag, single, message(1, 0))
            assertEquals(tag, context.getString(R.string.gallery_export_empty), message(0, 0))
            val failedOnly = message(0, 2)
            assertTrue(tag, "2" in failedOnly && "0" !in failedOnly && "%" !in failedOnly)
            assertEquals(tag, "$single $failedOnly", message(1, 2))
            assertEquals(tag, message(5, 0) + " " + message(0, 1), message(5, 1))
        }
    }

    @Test fun russianImageAndFileCountsHandleTeensAndCompoundNumbers() {
        val ru = localized("ru")
        for ((count, form) in mapOf(1 to "изображение", 2 to "изображения", 5 to "изображений",
            11 to "изображений", 21 to "изображение", 22 to "изображения")) {
            assertEquals("$count $form", ru.resources.getQuantityString(R.plurals.gallery_task_images, count, count))
        }
        assertEquals("Сохранено 2 файла. Не удалось сохранить 11 файлов.",
            GalleryExportSession.Report("fixture", GalleryExportResult(13, 2, 11), null).message(ru))
    }
}
