package dev.clickn.translate.util

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale

internal object TencentSigner {
    private const val contentType = "application/json; charset=utf-8"
    private const val signedHeaders = "content-type;host;x-tc-action"
    private const val algorithm = "TC3-HMAC-SHA256"

    /** The timestamp used to derive the key is also sent in X-TC-Timestamp. */
    fun signTc3(
        secretId: String,
        secretKey: String,
        service: String,
        host: String,
        region: String,
        action: String,
        version: String,
        payload: String,
        timestamp: Long = Instant.now().epochSecond,
    ): Map<String, String> {
        val day = Instant.ofEpochSecond(timestamp).atOffset(ZoneOffset.UTC)
            .format(DateTimeFormatter.ISO_LOCAL_DATE)
        val scope = listOf(day, service, "tc3_request")
        val credential = scope.joinToString("/")
        val bodyHash = sha256Hex(payload.toByteArray(Charsets.UTF_8))
        val headers = "content-type:$contentType\nhost:$host\nx-tc-action:${action.lowercase(Locale.ROOT)}\n"
        val request = "POST\n/\n\n$headers\n$signedHeaders\n$bodyHash"
        val requestHash = sha256Hex(request.toByteArray(Charsets.UTF_8))
        val signature = signHmacChain(
            "TC3$secretKey".toByteArray(Charsets.UTF_8), scope,
            "$algorithm\n$timestamp\n$credential\n$requestHash",
        )
        return mapOf(
            "Host" to host,
            "Content-Type" to contentType,
            "Authorization" to "$algorithm Credential=$secretId/$credential, SignedHeaders=$signedHeaders, Signature=$signature",
            "X-TC-Action" to action,
            "X-TC-Version" to version,
            "X-TC-Region" to region,
            "X-TC-Timestamp" to timestamp.toString(),
        )
    }
}
