// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLException
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelKind
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelDownloadNetworkPolicyTest {
    @Test
    fun settingsNetworkProbe_onlyChecksManagedModelSources_tableDriven() {
        for (paddle in PaddleModelVersion.entries) {
            assertEquals(listOf(ModelDownloadSpec.llm(LlmModelKind.SAKURA_1_5B_Q4),
                ModelDownloadSpec.paddle(paddle), ModelDownloadSpec.mangaOcr()),
                ModelDownloadNetworkPolicy.configuredModels(paddle))
        }
    }

    @Test
    fun finalHostStatusAndActualPayloadDetermineTheReportedResult() {
        val request = Request.Builder().url("https://mirror.example.org/model").build()
        for ((status, body, expectedFailure) in listOf(
            Triple(206, "x", null), Triple(200, "", ModelDownloadNetworkFailureKind.CONNECTION),
            Triple(403, "unavailable", ModelDownloadNetworkFailureKind.HTTP))) {
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(status)
                .message("fixture").body(body.toResponseBody()).build().use { reply ->
                    val result = ModelDownloadNetworkPolicy.response(ModelDownloadNetworkTarget.PADDLE_OCR, reply, System.nanoTime())
                    assertEquals("mirror.example.org", result.host)
                    assertEquals(status, result.httpCode)
                    assertEquals(expectedFailure, result.failureKind)
                    assertEquals(expectedFailure == null, result.successful)
                }
        }
    }

    @Test
    fun settingsNetworkProbe_usesApprovedHintWithoutMlKitResultRow() {
        val ui = java.io.File("src/main/java/dev/clickn/translate/ui/SettingsScreen.kt").readText()
        assertTrue(ui.contains("stringResource(R.string.settings_model_network_test_hint)"))
        assertFalse(ui.contains("settings_model_network_target_mlkit"))
        listOf(
            "values-zh-rCN" to "检查当前模型下载源是否可用",
            "values" to "Check which of the configured model download sources can be reached from this device.",
        ).forEach { (locale, expected) ->
            val strings = java.io.File("src/main/res/$locale/strings.xml").readText()
            val hints = Regex("<string name=\"settings_model_network_test_hint\">([^<]*)</string>")
                .findAll(strings).map { it.groupValues[1] }.toList()
            assertEquals(locale, listOf(expected), hints)
            assertFalse(locale, strings.contains("settings_model_network_target_mlkit"))
        }
    }

    @Test
    fun acceptsHttpCode_onlyAcceptsSuccessfulResponses() {
        val cases = listOf(
            199 to false,
            200 to true,
            206 to true,
            299 to true,
            300 to false,
            404 to false,
            500 to false,
        )

        cases.forEach { (code, expected) ->
            assertEquals("HTTP $code", expected, ModelDownloadNetworkPolicy.acceptsHttpCode(code))
        }
    }

    @Test
    fun classifyFailure_reportsActionableNetworkStage() {
        val cases = listOf(
            UnknownHostException("dns") to ModelDownloadNetworkFailureKind.DNS,
            SSLException("tls") to ModelDownloadNetworkFailureKind.TLS,
            SocketTimeoutException("timeout") to ModelDownloadNetworkFailureKind.TIMEOUT,
            ConnectException("connect") to ModelDownloadNetworkFailureKind.CONNECTION,
            IllegalArgumentException("url") to ModelDownloadNetworkFailureKind.INVALID_SOURCE,
            RuntimeException("other") to ModelDownloadNetworkFailureKind.UNKNOWN,
        )

        cases.forEach { (error, expected) ->
            assertEquals(error.javaClass.simpleName, expected, ModelDownloadNetworkPolicy.classifyFailure(error))
        }
    }
}
