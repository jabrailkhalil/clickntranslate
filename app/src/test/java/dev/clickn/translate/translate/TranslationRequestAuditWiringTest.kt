package dev.clickn.translate.translate

import dev.clickn.translate.BuildConfig
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.*
import org.junit.Test
import timber.log.Timber

class TranslationRequestAuditWiringTest {
    @Test fun remoteRequestsReportTheirKindAndNeverWriteHeadersToDiagnostics() {
        val output = mutableListOf<String>()
        val tree = object : Timber.Tree() {
            override fun log(priority: Int, tag: String?, message: String, t: Throwable?) { output += message }
        }
        val wire = Request.Builder().url("https://test.invalid/v1?token=keep-private").header("Authorization", "secret-value")
            .post("test-body".toRequestBody()).build()
        Timber.plant(tree)
        try {
            for (family in RemoteLlmFamily.entries) for (kind in RemoteLlmAction.entries) {
                for (stream in if (kind == RemoteLlmAction.TEXT || kind == RemoteLlmAction.PAGE) listOf(false, true) else listOf(false)) {
                    output.clear()
                    val trace = RemoteExchange(family, kind, stream)
                    trace.outbound(wire)
                    if (kind == RemoteLlmAction.PAGE) trace.inboundPage("whole-response")
                    if (!BuildConfig.DEBUG) { assertTrue(output.isEmpty()); continue }
                    assertTrue(output.any { it.contains("engine=${family.name} kind=${kind.wireName} stream=$stream") })
                    assertTrue(output.any { "test-body" in it })
                    assertEquals(kind == RemoteLlmAction.PAGE, output.any { "whole-response" in it })
                    assertFalse(output.any { "secret-value" in it || "keep-private" in it || "Authorization" in it })
                }
            }
        } finally { Timber.uproot(tree) }
    }
}
