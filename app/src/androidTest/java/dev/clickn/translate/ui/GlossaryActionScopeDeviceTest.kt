package dev.clickn.translate.ui

import android.os.Looper
import androidx.activity.compose.setContent
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotSame
import org.junit.Rule
import org.junit.Test

class GlossaryActionScopeDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun delayedReadStaysOffTheUiThreadAndResumesOnIt() {
        val readOn = AtomicReference<Thread>()
        val finish = CompletableDeferred<Unit>()
        val resumedOn = AtomicReference<Thread>()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            try {
                scenario.onActivity { activity ->
                    activity.setContent {
                        val scope = rememberGlossaryActionScope()
                        LaunchedEffect(Unit) {
                            scope.launch {
                                withContext(Dispatchers.IO) {
                                    readOn.set(Thread.currentThread())
                                    finish.await()
                                }
                                resumedOn.set(Thread.currentThread())
                            }
                        }
                    }
                }
                compose.waitUntil(5_000) { readOn.get() != null }
                runBlocking(Dispatchers.IO) { finish.complete(Unit) }
                compose.waitUntil(5_000) { resumedOn.get() != null }
                val ui = Looper.getMainLooper().thread
                assertNotSame(ui, readOn.get())
                assertEquals(ui, resumedOn.get())
            } finally {
                finish.cancel()
            }
        }
    }
}
