package dev.clickn.translate.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.setContent
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.core.content.IntentCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.clickn.translate.R
import dev.clickn.translate.ui.theme.ThemeMode
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TextOutputActionsDeviceTest {
    @get:Rule val compose = createEmptyComposeRule()

    // Exercise the real controls while keeping all text within this test.
    private class OutputContext(base: Context) : ContextWrapper(base) {
        @Volatile var reads = 0
        @Volatile var deny = false
        @Volatile var chooser: Intent? = null
        @Volatile var rejectShare = false

        override fun getSystemService(name: String): Any? {
            if (name != Context.CLIPBOARD_SERVICE) return super.getSystemService(name)
            reads++
            if (deny) throw SecurityException("Clipboard blocked")
            return null
        }

        override fun startActivity(intent: Intent) {
            chooser = intent
            if (rejectShare) throw ActivityNotFoundException("No share target")
        }
    }

    private fun withText(text: String, test: (OutputContext) -> Unit) {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var output: OutputContext
            scenario.onActivity { activity ->
                output = OutputContext(activity)
                activity.setContent {
                    activity.MainWindowTheme(ThemeMode.LIGHT) {
                        CompositionLocalProvider(LocalContext provides output) {
                            TextOutputActions(text)
                        }
                    }
                }
            }
            compose.waitForIdle()
            test(output)
        }
    }

    @Test fun missingOrRestrictedClipboardDoesNotReportSuccessOrPreventSharing() = withText("hello") { ctx ->
        val copy = compose.onNodeWithText(ctx.getString(R.string.mobile_copy))
        assertEquals("Only request the clipboard after a click", 0, ctx.reads)
        copy.performClick()
        compose.waitForIdle()
        assertEquals(1, ctx.reads)
        ctx.deny = true
        copy.performClick()
        compose.waitForIdle()
        assertEquals(2, ctx.reads)
        copy.assertIsDisplayed()
        val share = compose.onNodeWithText(ctx.getString(R.string.mobile_share))
        ctx.rejectShare = true
        share.performClick()
        compose.waitForIdle()
        share.assertIsDisplayed()
        assertNotNull(ctx.chooser)
        ctx.chooser = null
        ctx.rejectShare = false
        val send = shareText(ctx)
        assertEquals("hello", send.getStringExtra(Intent.EXTRA_TEXT))
        assertFalse(send.hasExtra(Intent.EXTRA_STREAM))
    }

    @Test fun shareOversizedTranslationWithoutPuttingTextInTheIntent() {
        val text = "  こんにちは  مرحبا   👩‍💻\n".repeat(20_000)
        withText(text) { ctx ->
            val send = shareText(ctx)
            assertFalse("Keep oversized strings out of the Binder transaction", send.hasExtra(Intent.EXTRA_TEXT))
            val uri = requireNotNull(IntentCompat.getParcelableExtra(send, Intent.EXTRA_STREAM, Uri::class.java))
            assertEquals("content", uri.scheme)
            assertEquals(ctx.packageName + ".logfileprovider", uri.authority)
            assertEquals(uri, send.clipData?.getItemAt(0)?.uri)
            assertTrue(send.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0)
            assertEquals(0, send.flags and Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            val actual = requireNotNull(ctx.contentResolver.openInputStream(uri)).bufferedReader().use { it.readText() }
            assertTrue("Share every character, including whitespace", actual == text)
        }
    }

    private fun shareText(ctx: OutputContext): Intent {
        compose.onNodeWithText(ctx.getString(R.string.mobile_share)).performClick()
        compose.waitUntil(10_000) { ctx.chooser != null }
        val outer = requireNotNull(ctx.chooser)
        assertEquals(Intent.ACTION_CHOOSER, outer.action)
        val send = requireNotNull(IntentCompat.getParcelableExtra(outer, Intent.EXTRA_INTENT, Intent::class.java))
        assertEquals(Intent.ACTION_SEND, send.action)
        assertEquals("text/plain", send.type)
        return send
    }
}
