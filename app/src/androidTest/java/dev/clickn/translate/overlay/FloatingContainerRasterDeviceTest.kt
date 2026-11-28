package dev.clickn.translate.overlay

import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import android.widget.FrameLayout
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FloatingContainerRasterDeviceTest {
    private val probe = InstrumentationRegistry.getInstrumentation()

    @Test fun rendersTheBallAndAnchorsItsContentAtEveryDock() {
        val context = probe.targetContext
        val export = InstrumentationRegistry.getArguments().getString("floatingRaster") == "true"
        val output = File(context.cacheDir, "floating-container-qa")
        if (export) check(output.isDirectory || output.mkdirs())
        probe.runOnMainSync {
            val view = LiquidFloatingContainer(context)
            val icon = View(context)
            view.addView(icon, FrameLayout.LayoutParams(8, 8, android.view.Gravity.CENTER))
            for (radius in listOf(12f, 23.5f, 36f)) {
                val w = 180
                val h = 120
                view.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY),
                             View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY))
                view.layout(0, 0, w, h)
                view.ballRadius = radius
                for (side in LiquidFloatingContainer.DockSide.entries) {
                    view.side = side
                    val x = when (side) {
                        LiquidFloatingContainer.DockSide.NONE -> w / 2f
                        LiquidFloatingContainer.DockSide.LEFT -> radius
                        LiquidFloatingContainer.DockSide.RIGHT -> w - radius
                    }
                    assertEquals(x - w / 2f, icon.translationX, 0.01f)
                    for (outline in listOf(0f, 2.5f)) {
                        view.fillColor = 0xCC465BA8.toInt()
                        view.strokeColor = 0xFFE7D8FF.toInt()
                        view.strokeWidthPx = outline
                        val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
                        try {
                            view.draw(Canvas(bitmap))
                            assertTrue(bitmap.getPixel(x.toInt(), h / 2) ushr 24 >= 190)
                            assertEquals(0, bitmap.getPixel(w / 2, 0))
                            if (export) File(output, "ball-" + side.name + "-" + radius + "-" + outline + ".png")
                                .outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                        } finally { bitmap.recycle() }
                    }
                }
            }
        }
    }

    @Test fun removingTheRadiusReleasesTheDockedChildOffset() {
        probe.runOnMainSync {
            val view = LiquidFloatingContainer(probe.targetContext)
            view.ballRadius = 10f
            view.side = LiquidFloatingContainer.DockSide.LEFT
            val icon = View(view.context)
            view.addView(icon)
            view.layout(0, 0, 100, 80)
            assertEquals(-40f, icon.translationX, 0f)
            view.ballRadius = 0f
            assertEquals(0f, icon.translationX, 0f)
        }
    }
}
