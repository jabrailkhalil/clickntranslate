package dev.clickn.translate.data

import android.content.Context
import android.content.ContextWrapper
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CrashRecorderDeviceTest {
    @Test fun reportsArePublishedOnceDelegatedAndReadAlongsideLegacyFiles() {
        val target = InstrumentationRegistry.getInstrumentation().targetContext
        val base = File(target.cacheDir, "qa-crash-" + UUID.randomUUID()).also { check(it.mkdir()) }
        val context = object : ContextWrapper(target) {
            override fun getFilesDir(): File = base
            override fun getApplicationContext(): Context = this
        }
        val original = Thread.getDefaultUncaughtExceptionHandler()
        var delegated = 0
        try {
            Thread.setDefaultUncaughtExceptionHandler { _, _ -> delegated++ }
            CrashRecorder.install(context)
            val handler = requireNotNull(Thread.getDefaultUncaughtExceptionHandler())
            CrashRecorder.install(context)
            assertSame(handler, Thread.getDefaultUncaughtExceptionHandler())
            repeat(7) { handler.uncaughtException(Thread.currentThread(), RuntimeException("fixture $it")) }
            assertEquals(7, delegated)
            val dir = File(base, "crash")
            val files = requireNotNull(dir.listFiles())
            assertEquals(7, files.size)
            assertTrue(files.all { it.extension == "crash" })
            File(dir, "100.crash").writeText("historical crash")
            val repo = LogRepository()
            CrashRecorder.loadPendingCrashes(context, repo)
            assertEquals(5, repo.entries.value.size)
            assertTrue(repo.entries.value.all { it.category == LogRepository.Category.CRASH &&
                it.message.contains("Stacktrace:") && it.message.contains("RuntimeException: fixture") })
            assertEquals(0, requireNotNull(dir.list()).size)
            File(dir, "123.crash").writeText("prior format")
            CrashRecorder.loadPendingCrashes(context, repo)
            CrashRecorder.loadPendingCrashes(context, repo)
            val entry = repo.entries.value.single { it.timestamp == 123L }
            assertEquals("[CRASH] prior format", entry.message)
        } finally {
            Thread.setDefaultUncaughtExceptionHandler(original)
            base.deleteRecursively()
        }
    }
}
