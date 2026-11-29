package dev.clickn.translate.data

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class SettingsArchiveEntryTest {
    private val filename = "a".repeat(64) + ".ttf"

    private fun archive(declared: Int, font: ByteArray, directoryPayload: Boolean = false): ByteArray {
        val output = ByteArrayOutputStream()
        ZipOutputStream(output).use { zip ->
            zip.putNextEntry(ZipEntry("manifest.json"))
            zip.write("""{"format":"clickntranslate.settings","version":3,"settings":{"values":{}},"fonts":[{"fileName":"$filename","displayName":"test.ttf","byteCount":$declared}]}""".toByteArray())
            zip.closeEntry()
            zip.putNextEntry(ZipEntry("fonts/"))
            if (directoryPayload) zip.write(5)
            zip.closeEntry()
            zip.putNextEntry(ZipEntry("fonts/$filename"))
            zip.write(font)
            zip.closeEntry()
        }
        return output.toByteArray()
    }

    @Test fun skippingAndClosingOnlyOperateOnTheCurrentFont() {
        val result = SettingsBundleTransfer.read(ByteArrayInputStream(archive(3, byteArrayOf(1, 2, 3)))) { entry, input ->
            assertEquals(filename, entry.fileName)
            assertEquals(2L, input.skip(2))
            assertEquals(3, input.read())
            input.close()
        }
        assertEquals(3L, result.fonts.single().byteCount)
    }

    @Test fun skippingCannotBypassTheDeclaredLengthOrSmuggleDataUnderADirectory() {
        assertThrows(IllegalArgumentException::class.java) {
            SettingsBundleTransfer.read(ByteArrayInputStream(archive(1, byteArrayOf(1, 2, 3)))) { _, input -> input.skip(3) }
        }
        assertThrows(IllegalArgumentException::class.java) {
            SettingsBundleTransfer.read(ByteArrayInputStream(archive(1, byteArrayOf(1), directoryPayload = true))) { _, _ -> }
        }
    }
}
