package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationVisualContext
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.util.Base64

class VisualDebugClockTest {
    @get:Rule val files = TemporaryFolder()

    @Test fun artifactPathsSurviveClockRollbackAndDoNotCollideBetweenInstances() {
        val input = RuntimeTranslationVisualContext(mimeType = "image/jpeg",
            base64Data = Base64.getEncoder().encodeToString(byteArrayOf(1)), width = 1, height = 1,
            byteCount = 1, sha256 = "test", items = emptyList(), combineIntoSingleOutput = false)
        fun save(time: Long, max: Int): File {
            val store = TranslationVisualDebugStore(files.root, true, max, nowMs = { time })
            val artifact = checkNotNull(store.save(input, "same"))
            return File(artifact.absolutePath)
        }
        val first = save(200, 2)
        val second = save(200, 2)
        assertNotEquals(first, second)
        assertTrue(first.isFile && second.isFile)
        val newest = save(100, 1)
        assertTrue(newest.isFile)
        assertArrayEquals(arrayOf(newest), files.root.listFiles())
    }
}
