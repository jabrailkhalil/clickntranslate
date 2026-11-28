package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayIconRasterTest {
    private val names = listOf(
        "ic_menu_full_screen", "ic_menu_home", "ic_menu_input_translate", "ic_menu_language_pair",
        "ic_menu_lock", "ic_menu_lock_open", "ic_menu_loop", "ic_menu_next_page",
        "ic_menu_preset", "ic_menu_region", "ic_menu_settings", "ic_menu_word_select",
        "ic_drag_handle", "ic_pause", "ic_play_arrow", "ic_volume_up",
        "ic_overlay_button", "ic_overlay_button_input_translate", "ic_overlay_button_loop",
        "ic_overlay_button_word", "ic_quick_settings_tile",
    )

    @Test fun actionGlyphsRemainVisibleAtSmallAndLargeSizes() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val export = InstrumentationRegistry.getArguments().getString("renderOverlayIcons") == "true"
        val sheet = if (export) Bitmap.createBitmap(5 * 148, ((names.size + 4) / 5) * 104, Bitmap.Config.ARGB_8888) else null
        val canvas = sheet?.let(::Canvas)
        canvas?.drawColor(Color.rgb(28, 26, 32))
        val label = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textSize = 13f }
        names.forEachIndexed { index, name ->
            val x = index % 5 * 148
            val y = index / 5 * 104
            for (size in listOf(24, 60)) {
                val glyph = render(context, name, size)
                try {
                    val pixels = IntArray(size * size)
                    glyph.getPixels(pixels, 0, size, 0, 0, size, size)
                    val visible = pixels.count { Color.alpha(it) > 96 }
                    assertTrue("$name at $size px has no recognizable mark", visible > size)
                    assertTrue("$name at $size px covers the entire button", visible < pixels.size * 9 / 10)
                    canvas?.drawBitmap(glyph, (x + if (size == 24) 10 else 50).toFloat(), (y + 10).toFloat(), null)
                } finally { glyph.recycle() }
            }
            canvas?.drawText(name.removePrefix("ic_").removePrefix("menu_"), x + 8f, y + 91f, label)
        }
        if (sheet != null) {
            File(context.cacheDir, "overlay-icons-qa.png").outputStream().use {
                assertTrue(sheet.compress(Bitmap.CompressFormat.PNG, 100, it))
            }
            sheet.recycle()
        }
    }

    private fun render(context: Context, name: String, size: Int): Bitmap {
        val id = context.resources.getIdentifier(name, "drawable", context.packageName)
        assertTrue("Missing $name", id != 0)
        val icon = requireNotNull(context.getDrawable(id)).mutate()
        val pixels = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        icon.setBounds(0, 0, size, size)
        icon.draw(Canvas(pixels))
        return pixels
    }
}
