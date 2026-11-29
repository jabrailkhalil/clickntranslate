package dev.clickn.translate.ocr

import dev.clickn.translate.data.PaddleModelVersion
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.CancellationException
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class PaddleLocalImportTest {
    @get:Rule val temp = TemporaryFolder()
    private val version = PaddleModelVersion.V6_TINY

    @Test fun replacingModelRequiresCompleteValidInput() {
        val target = File(temp.root, PaddleModelInstaller.FILE_REC)
        target.writeText("original")
        val broken = object : InputStream() {
            var readStarted = false
            override fun read(): Int = error("buffered reads only")
            override fun read(bytes: ByteArray, offset: Int, length: Int): Int {
                if (readStarted) throw IOException("provider disconnected")
                readStarted = true
                bytes[offset] = 1
                return 1
            }
        }
        for (source in listOf(broken, "<html>unavailable".byteInputStream(), "".byteInputStream())) {
            assertThrows(IOException::class.java) { PaddleModelInstaller.importModelFile(source, target, version) }
            assertEquals("original", target.readText())
            assertEquals(listOf(target.name), temp.root.list()?.toList())
        }
        PaddleModelInstaller.importModelFile("complete model".byteInputStream(), target, version)
        assertEquals("complete model", target.readText())
    }

    @Test fun cancellationBeforePublishKeepsPreviousFile() {
        val target = File(temp.root, PaddleModelInstaller.FILE_DET)
        target.writeText("old detector")
        var checkpoints = 0
        assertThrows(CancellationException::class.java) {
            PaddleModelInstaller.importModelFile("valid detector".byteInputStream(), target, version) {
                if (++checkpoints == 3) throw CancellationException()
            }
        }
        assertEquals("old detector", target.readText())
        assertEquals(listOf(target.name), temp.root.list()?.toList())
    }

    @Test fun readinessRejectsAnEmptyLanguageFile() {
        val det = temp.newFile("det.onnx").apply { writeText("det") }
        val rec = temp.newFile("rec.onnx").apply { writeText("rec") }
        val keys = temp.newFile("keys.yml")
        val group = PaddleModelInstaller.InstalledFiles(det, rec, keys)
        assertFalse(group.allReady)
        keys.writeText("character_dict: []")
        assertTrue(group.allReady)
    }
}
