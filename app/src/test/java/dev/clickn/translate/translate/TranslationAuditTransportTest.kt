package dev.clickn.translate.translate

import okhttp3.MediaType
import okhttp3.Request
import okhttp3.RequestBody
import okio.BufferedSink
import org.junit.Assert.*
import org.junit.Test

class TranslationAuditTransportTest {
    @Test fun auditingDoesNotConsumeStreamingBodies() {
        for (duplex in listOf(true, false)) {
            val streaming = object : RequestBody() {
                override fun contentType(): MediaType? = null
                override fun isDuplex() = duplex
                override fun isOneShot() = !duplex
                override fun writeTo(sink: BufferedSink) { throw AssertionError("audit consumed transport") }
            }
            val request = Request.Builder().url("https://example.test/").post(streaming).build()
            assertEquals("[streaming body omitted]", TranslationRequestAudit.requestPayload(request))
        }
    }

    @Test fun spacedJsonDoesNotExposeMedia() {
        val image = "A".repeat(200)
        val payload = """{"data" : "$image"}"""
        assertFalse(TranslationRequestAudit.redactVisualPayload(payload).contains(image))
    }
}
