package dev.clickn.translate.gallery

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.data.*
import dev.clickn.translate.ocr.TextOrientation
import java.io.File
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.job
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class GalleryRenderRasterTest {
    @Test fun preserveSourcePixelsAndRenderEverySavedLayoutAndDirection() = runBlocking {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        val work = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val prefs = File(app.cacheDir, "qa-gallery-raster-${UUID.randomUUID()}.preferences_pb")
        val repository = SettingsRepository(app, object : SettingsSecretCipher {
            override fun encrypt(plainText: String): String = error("No credentials in this fixture")
            override fun decrypt(cipherText: String): String = error("No credentials in this fixture")
        }, PreferenceDataStoreFactory.create(scope = work) { prefs })
        val renderer = GalleryTranslatedImageRenderer(app, OverlayFontManager(app, repository))
        val input = Bitmap.createBitmap(480, 360, Bitmap.Config.ARGB_8888)
        try {
            val canvas = Canvas(input)
            canvas.drawColor(Color.rgb(235, 228, 212))
            val ink = Paint(Paint.ANTI_ALIAS_FLAG)
            ink.color = Color.rgb(41, 65, 91)
            for (y in 48..300 step 38) canvas.drawRect(55f, y.toFloat(), 155f, y + 12f, ink)
            val checksum = IntArray(input.width * input.height)
            input.getPixels(checksum, 0, input.width, 0, 0, input.width, input.height)
            val fixed = Settings().copy(overlayTheme = OverlayTheme.CUSTOM, customBgColor = 0xC0263556.toInt(),
                customFgColor = Color.WHITE, customBorderColor = Color.RED, customBorderWidth = 2,
                customBorderStyle = BorderStyle.DASHED)
            val effects = OverlayTextStyle(italic = true, bold = true, underline = true, strokeEnabled = true,
                shadowEnabled = true, letterSpacingEm = 0.08f, lineSpacingMultiplier = 1.22f)
            val cases = listOf(
                Triple("fixed", fixed, TextOrientation.HORIZONTAL_LTR),
                Triple("arabic", fixed.copy(overlayTextStyle = effects), TextOrientation.HORIZONTAL_RTL),
                Triple("vertical-right", fixed.copy(overlayTextStyle = effects), TextOrientation.VERTICAL_RTL),
                Triple("vertical-left", fixed, TextOrientation.VERTICAL_LTR),
                Triple("adaptive", fixed.copy(overlayStyleMode = OverlayStyleMode.ADAPTIVE), TextOrientation.HORIZONTAL_LTR),
                Triple("collision", fixed.copy(overlayPlacement = OverlayPlacement.BELOW, overlayAvoidCollision = true), TextOrientation.HORIZONTAL_LTR),
                Triple("nowrap", fixed.copy(overlayAllowWrap = false, overlayPlacement = OverlayPlacement.ABOVE), TextOrientation.HORIZONTAL_LTR),
            )
            val save = InstrumentationRegistry.getArguments().getString("gallerySnapshot") == "true"
            val dir = File(app.cacheDir, "qa-gallery-raster")
            if (save) check(dir.isDirectory || dir.mkdir())
            for ((name, options, direction) in cases) {
                val text = when (direction) {
                    TextOrientation.HORIZONTAL_RTL -> "الأمير يعود إلى المنزل"
                    TextOrientation.VERTICAL_RTL, TextOrientation.VERTICAL_LTR -> "花は咲く。\n春の日"
                    else -> "EN Перевод\nsecond line"
                }
                val first = GalleryRect(20, 18, 107, 78)
                val second = GalleryRect(24, 92, 121, 139)
                val segments = listOf(first, second).map { box ->
                    GalleryTranslationSegment("source", text, box, listOf(box), 1f, layoutOrientation = direction.name)
                }
                val finished = renderer.render(input, 240, 180, segments, options)
                try {
                    assertFalse(finished.isRecycled)
                    assertEquals(480, finished.width)
                    assertEquals(360, finished.height)
                    assertFalse("text is painted in $name", input.sameAs(finished))
                    assertEquals(checksum[0], finished.getPixel(0, 0))
                    if (save) File(dir, "$name.png").outputStream().use { assertTrue(finished.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                } finally { finished.recycle() }
            }
            val after = IntArray(checksum.size)
            input.getPixels(after, 0, input.width, 0, 0, input.width, input.height)
            assertArrayEquals(checksum, after)
        } finally {
            input.recycle()
            work.cancel()
            work.coroutineContext.job.join()
            prefs.delete()
        }
    }
}
