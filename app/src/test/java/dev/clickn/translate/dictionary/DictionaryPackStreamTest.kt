package dev.clickn.translate.dictionary

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class DictionaryPackStreamTest {
    @Test fun copiesTheExactLimitAndRejectsTheFirstOversizeBlock() = runBlocking {
        val bytes = ByteArray(2 * DEFAULT_BUFFER_SIZE) { (it % 241).toByte() }
        val destination = ByteArrayOutputStream()
        copyDictionaryContents(bytes.inputStream(), destination, bytes.size.toLong())
        assertArrayEquals(bytes, destination.toByteArray())
        destination.reset()
        val failure = runCatching { copyDictionaryContents(bytes.inputStream(), destination, DEFAULT_BUFFER_SIZE.toLong()) }.exceptionOrNull()
        assertEquals(DictionaryPackFailureKind.TOO_LARGE.name, failure?.message)
        assertArrayEquals(bytes.copyOf(DEFAULT_BUFFER_SIZE), destination.toByteArray())
    }

    @Test fun brokenInputAndOutputHaveDifferentActionableErrors() = runBlocking {
        val reader = object : InputStream() { override fun read(): Int = throw IOException("fixture") }
        val readError = runCatching { copyDictionaryContents(reader, ByteArrayOutputStream(), 3) }.exceptionOrNull()
        assertEquals(DictionaryPackFailureKind.READ.name, readError?.message)
        val disk = object : java.io.OutputStream() { override fun write(b: Int) { throw IOException("full") } }
        val writeError = runCatching { copyDictionaryContents(byteArrayOf(1).inputStream(), disk, 3) }.exceptionOrNull()
        assertEquals(DictionaryPackFailureKind.STORAGE.name, writeError?.message)
    }
}
