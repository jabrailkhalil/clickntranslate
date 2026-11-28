package dev.clickn.translate.llm

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LocalLlmArtifactFingerprintInstrumentedTest {
    @Test
    fun anAtomicReplacementWithMatchingLengthAndMtimeInvalidatesTheLoadedWeights() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val folder = Files.createTempDirectory(context.cacheDir.toPath(), "gguf-identity-").toFile()
        val path = File(folder, "active.gguf")
        val incoming = File(folder, "incoming")
        try {
            path.writeText("first")
            val first = installedGgufFingerprint(path)
            assertNotNull(first)
            assertEquals(first, installedGgufFingerprint(path))
            incoming.writeText("other")
            assertTrue(incoming.setLastModified(path.lastModified()))
            assertEquals(path.length(), incoming.length())
            assertEquals(path.lastModified(), incoming.lastModified())
            Files.move(incoming.toPath(), path.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            assertNotEquals(first, installedGgufFingerprint(path))
            assertTrue(path.delete())
            assertNull(installedGgufFingerprint(path))
        } finally {
            path.delete()
            incoming.delete()
            folder.delete()
        }
    }
}
