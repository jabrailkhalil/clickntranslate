package dev.clickn.translate.util

import java.security.MessageDigest
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

internal fun ByteArray.lowercaseHex(): String {
    val digits = "0123456789abcdef"
    return buildString(size * 2) {
        for (octet in this@lowercaseHex) {
            val n = octet.toInt() and 0xff
            append(digits[n ushr 4])
            append(digits[n and 0xf])
        }
    }
}

internal fun sha256Hex(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).lowercaseHex()

/** Derive each step from the previous key; only the final signature leaves this function. */
internal fun signHmacChain(secret: ByteArray, scope: List<String>, message: String): String {
    val mac = Mac.getInstance("HmacSHA256")
    var key = secret
    try {
        for (part in scope) {
            mac.init(SecretKeySpec(key, "HmacSHA256"))
            val next = mac.doFinal(part.toByteArray(Charsets.UTF_8))
            key.fill(0)
            key = next
        }
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(message.toByteArray(Charsets.UTF_8)).lowercaseHex()
    } finally {
        key.fill(0)
    }
}
