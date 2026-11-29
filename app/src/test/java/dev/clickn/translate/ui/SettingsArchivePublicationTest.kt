package dev.clickn.translate.ui

import java.io.File
import java.io.OutputStream
import java.io.RandomAccessFile
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class SettingsArchivePublicationTest {
    @get:Rule val temp = TemporaryFolder()

    @Test fun overwritingALargerDocumentRemovesTheOldTail() = runBlocking {
        val source = temp.newFile().apply { writeText("new archive") }
        val target = temp.newFile().apply { writeText("previous archive with additional private data") }
        publishSettingsArchive(source) { mode ->
            val handle = RandomAccessFile(target, "rw")
            if ("t" in mode) handle.setLength(0)
            object : OutputStream() {
                override fun write(value: Int) = handle.write(value)
                override fun write(bytes: ByteArray, offset: Int, length: Int) = handle.write(bytes, offset, length)
                override fun close() = handle.close()
            }
        }
        assertArrayEquals(source.readBytes(), target.readBytes())
    }

    @Test fun invalidSourceLeavesDestinationAlone() = runBlocking {
        var opened = false
        val error = runCatching {
            publishSettingsArchive(File(temp.root, "missing")) {
                opened = true
                temp.newFile().outputStream()
            }
        }
        assertTrue(error.isFailure)
        assertFalse(opened)
    }

    @Test fun oncePublicationStartsAllBytesAreWrittenBeforeCancellationIsReported() = runBlocking {
        val source = temp.newFile().apply { writeBytes(ByteArray(42_321) { it.toByte() }) }
        val target = temp.newFile()
        val publication = async {
            val owner = currentCoroutineContext()
            publishSettingsArchive(source) { mode ->
                assertEquals("wt", mode)
                owner.cancel()
                target.outputStream()
            }
        }
        val failure = runCatching { publication.await() }.exceptionOrNull()
        assertTrue(failure is CancellationException)
        assertArrayEquals(source.readBytes(), target.readBytes())
    }
}
