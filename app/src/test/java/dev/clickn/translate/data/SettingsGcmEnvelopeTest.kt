package dev.clickn.translate.data

import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import org.junit.Assert.*
import org.junit.Test

class SettingsGcmEnvelopeTest {
    @Test fun roundTripAndReadPreviousWireLayout() {
        val key = SecretKeySpec(ByteArray(32) { (it * 3).toByte() }, "AES")
        val iv = ByteArray(12) { it.toByte() }
        val previous = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv))
        }
        val old = Base64.getEncoder().encodeToString(byteArrayOf(12) + iv + previous.doFinal("old".toByteArray()))
        assertEquals("old", SettingsGcmEnvelope.open(key, old))
        for (plain in listOf("", "مرحبا", "тест 🚀")) {
            assertEquals(plain, SettingsGcmEnvelope.open(key, SettingsGcmEnvelope.seal(key, plain)))
        }
        val broken = Base64.getDecoder().decode(old).apply { this[lastIndex]++ }
        assertTrue(runCatching { SettingsGcmEnvelope.open(key, Base64.getEncoder().encodeToString(broken)) }.isFailure)
    }
}
