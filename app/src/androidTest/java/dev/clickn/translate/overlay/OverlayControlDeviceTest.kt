package dev.clickn.translate.overlay

import android.graphics.Rect
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageButton
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.clickn.translate.tts.TtsPlaybackPhase
import dev.clickn.translate.tts.TtsPlaybackState
import dev.clickn.translate.ui.MainActivity
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OverlayControlDeviceTest {
    @Test fun masksFollowOnScreenPositionAndParentOpacity() {
        ActivityScenario.launch(MainActivity::class.java).use { activity ->
            lateinit var container: FrameLayout
            lateinit var target: View
            activity.onActivity { host ->
                val content = host.findViewById<FrameLayout>(android.R.id.content)
                container = FrameLayout(host)
                target = View(host)
                content.addView(container, FrameLayout.LayoutParams(160, 130).apply { leftMargin = 30
                    topMargin = 18 })
                container.addView(target, FrameLayout.LayoutParams(80, 70).apply { leftMargin = 4
                    topMargin = 7 })
            }
            InstrumentationRegistry.getInstrumentation().waitForIdleSync()
            activity.onActivity {
                val origin = IntArray(2).also { target.getLocationOnScreen(it) }
                val rect = Rect(origin[0], origin[1], origin[0] + target.width, origin[1] + target.height)
                val margin = kotlin.math.ceil(2 * target.resources.displayMetrics.density).toInt()
                rect.inset(-margin, -margin)
                assertEquals(rect, target.observationBounds())
                container.alpha = 0f
                assertNull(target.observationBounds())
                container.alpha = 1f
                assertNotNull(target.observationBounds())
            }
        }
    }

    @Test fun recycledSpeechButtonObservesOnlyTheActionItNowRepresents() {
        val first = MutableStateFlow(TtsPlaybackState())
        val second = MutableStateFlow(TtsPlaybackState())
        ActivityScenario.launch(MainActivity::class.java).use { activity ->
            lateinit var button: ImageButton
            lateinit var content: FrameLayout
            activity.onActivity { host ->
                content = host.findViewById(android.R.id.content)
                button = ImageButton(host)
                content.addView(button, FrameLayout.LayoutParams(64, 64))
                button.bindTtsPlaybackState(TtsPlaybackAction("a", first, {}, {}), "first")
                button.bindTtsPlaybackState(TtsPlaybackAction("b", second, {}, {}), "second")
                first.value = TtsPlaybackState(phase = TtsPlaybackPhase.PLAYING, playbackId = "a")
            }
            InstrumentationRegistry.getInstrumentation().waitForIdleSync()
            activity.onActivity {
                assertEquals("second", button.contentDescription)
                assertFalse(button.isActivated)
                content.removeView(button)
                second.value = TtsPlaybackState(phase = TtsPlaybackPhase.PAUSED, playbackId = "b")
                content.addView(button, FrameLayout.LayoutParams(64, 64))
            }
            InstrumentationRegistry.getInstrumentation().waitForIdleSync()
            activity.onActivity { assertTrue(button.isActivated) }
        }
    }
}
