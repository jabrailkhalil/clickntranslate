package dev.clickn.translate.ui

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class SettingsColorPickerDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun renderedHueFollowsTheNativeSliderInBothDirectionsAndPlaneEdgesStayReachable() {
        var ringRadius = 0f
        var direction by mutableStateOf(LayoutDirection.Ltr)
        var selected by mutableStateOf(VisualColorPickerState(180f, 0.5f, 0.5f, 0.42f))
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                activity.setContent {
                    CompositionLocalProvider(LocalLayoutDirection provides direction) {
                        ringRadius = with(androidx.compose.ui.platform.LocalDensity.current) { 11.dp.toPx() }
                        MaterialTheme {
                            Column(Modifier.width(240.dp)) {
                                VisualHueSlider(selected.hue, "Hue") { selected = selected.copy(hue = it) }
                                SaturationValuePicker(selected, "Color plane", "", "More color", "Less color",
                                    "Brighter", "Darker") { selected = it }
                            }
                        }
                    }
                }
            }
            for (layout in listOf(LayoutDirection.Ltr, LayoutDirection.Rtl)) {
                compose.runOnIdle { direction = layout; selected = selected.copy(hue = 180f) }
                val slider = compose.onNodeWithContentDescription("Hue")
                val image = slider.captureToImage().asAndroidBitmap()
                fun greenMinusBlue(x: Int): Int {
                    val pixel = image.getPixel(x, image.height / 2)
                    return android.graphics.Color.green(pixel) - android.graphics.Color.blue(pixel)
                }
                val left = greenMinusBlue(image.width / 4)
                val right = greenMinusBlue(image.width * 3 / 4)
                val sign = if (layout == LayoutDirection.Ltr) 1 else -1
                assertTrue("$layout left=$left right=$right", sign * left > 90 && sign * right < -90)
                slider.performTouchInput { click(center.copy(x = width * 0.25f)) }
                compose.runOnIdle {
                    assertTrue("$layout selected hue=${selected.hue}",
                        if (layout == LayoutDirection.Ltr) selected.hue < 135f else selected.hue > 225f)
                }
                val plane = compose.onNodeWithContentDescription("Color plane")
                plane.performTouchInput { click(topLeft + androidx.compose.ui.geometry.Offset(ringRadius / 2f, ringRadius / 2f)) }
                compose.runOnIdle {
                    assertEquals(0f, selected.saturation, 0f)
                    assertEquals(1f, selected.value, 0f)
                }
                val picked = plane.captureToImage().asAndroidBitmap()
                for ((x, y) in listOf(0.10f to 1f, 1.90f to 1f, 1f to 0.10f, 1f to 1.90f)) {
                    val color = picked.getPixel(Math.round(x * ringRadius), Math.round(y * ringRadius))
                    assertTrue("$layout cropped indicator at $x,$y: ${Integer.toHexString(color)}",
                        maxOf(android.graphics.Color.red(color), android.graphics.Color.green(color),
                            android.graphics.Color.blue(color)) < 65)
                }
                plane.performTouchInput { click(bottomRight - androidx.compose.ui.geometry.Offset(ringRadius / 2f, ringRadius / 2f)) }
                compose.runOnIdle {
                    assertEquals(1f, selected.saturation, 0f)
                    assertEquals(0f, selected.value, 0f)
                    assertEquals(0.42f, selected.alpha, 0f)
                }
            }
        }
    }
}
