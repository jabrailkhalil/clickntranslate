// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.data

import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.os.Build
import android.provider.Settings as AndroidSettings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.MessageDigest
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton

interface SettingsSecretCipher {
    fun encrypt(plainText: String): String
    fun decrypt(cipherText: String): String
}

@Singleton
class AndroidKeystoreSettingsSecretCipher @Inject constructor(
    @ApplicationContext private val context: Context
) : SettingsSecretCipher {

    override fun encrypt(plainText: String): String =
        KEYSTORE_PREFIX + SettingsGcmEnvelope.seal(getOrCreateKey(), plainText)

    override fun decrypt(cipherText: String): String =
        when {
            cipherText.startsWith(KEYSTORE_PREFIX) ->
                decryptWithKey(requiredExistingKey(), cipherText.removePrefix(KEYSTORE_PREFIX))
            cipherText.startsWith(FALLBACK_PREFIX) ->
                decryptWithKey(fallbackKey, cipherText.removePrefix(FALLBACK_PREFIX))
            else ->
                decryptWithKey(requiredExistingKey(), cipherText)
        }

    private fun decryptWithKey(key: SecretKey, value: String): String = SettingsGcmEnvelope.open(key, value)

    // Read-only compatibility for existing fb: records. Never write new fallback ciphertext.
    private val fallbackKey: SecretKey by lazy {
        val androidId = AndroidSettings.Secure.getString(
            context.contentResolver,
            AndroidSettings.Secure.ANDROID_ID
        ).orEmpty()
        val material = listOf(
            FALLBACK_KEY_PURPOSE,
            context.packageName,
            androidId,
            signingCertificateDigest()
        ).joinToString(separator = "\u001f")
        SecretKeySpec(sha256(material.toByteArray(Charsets.UTF_8)), KeyProperties.KEY_ALGORITHM_AES)
    }

    private fun storedKey(): SecretKey? = KeyStore.getInstance(ANDROID_KEYSTORE).run {
        load(null)
        getKey(KEY_ALIAS, null) as? SecretKey
    }

    private fun requiredExistingKey(): SecretKey = storedKey()
        ?: throw java.security.UnrecoverableKeyException("Settings key is unavailable")

    @Synchronized
    private fun getOrCreateKey(): SecretKey {
        storedKey()?.let { return it }
        val keyGenerator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        keyGenerator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setKeySize(KEY_BITS)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return keyGenerator.generateKey()
    }

    private fun signingCertificateDigest(): String = runCatching {
        val signatures = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val info = context.packageManager.getPackageInfo(
                context.packageName,
                PackageManager.GET_SIGNING_CERTIFICATES
            )
            val signingInfo = info.signingInfo
            if (signingInfo?.hasMultipleSigners() == true) {
                signingInfo.apkContentsSigners
            } else {
                signingInfo?.signingCertificateHistory
            }
        } else {
            @Suppress("DEPRECATION")
            context.packageManager.getPackageInfo(
                context.packageName,
                PackageManager.GET_SIGNATURES
            ).signatures
        }
        signatures.orEmpty()
            .map(Signature::toByteArray)
            .joinToString("|") { bytes -> Base64.getEncoder().encodeToString(sha256(bytes)) }
    }.getOrDefault("unknown-signature")

    private fun sha256(bytes: ByteArray): ByteArray =
        MessageDigest.getInstance("SHA-256").digest(bytes)

    private companion object {
        const val ANDROID_KEYSTORE = "AndroidKeyStore"
        const val KEY_ALIAS = "clickntranslate_settings_secret_aes_gcm_v1"
        const val KEYSTORE_PREFIX = "ak:"
        const val FALLBACK_PREFIX = "fb:"
        const val FALLBACK_KEY_PURPOSE = "clickntranslate_settings_fallback_aes_gcm_v1"
        const val KEY_BITS = 256
    }
}

/** Compatible wire format: one unsigned length byte, provider-generated nonce, then authenticated ciphertext. */
internal object SettingsGcmEnvelope {
    private const val ALGORITHM = "AES/GCM/NoPadding"
    private const val IV_BYTES = 12
    private const val TAG_BYTES = 16

    fun seal(key: SecretKey, value: String): String {
        val cipher = Cipher.getInstance(ALGORITHM)
        cipher.init(Cipher.ENCRYPT_MODE, key)
        val iv = requireNotNull(cipher.iv)
        require(iv.size == IV_BYTES) { "Android settings keys require a 96-bit GCM nonce" }
        val bytes = value.toByteArray(Charsets.UTF_8)
        val envelope = ByteArray(1 + iv.size + cipher.getOutputSize(bytes.size))
        envelope[0] = iv.size.toByte()
        iv.copyInto(envelope, destinationOffset = 1)
        val count = cipher.doFinal(bytes, 0, bytes.size, envelope, 1 + iv.size)
        val used = 1 + iv.size + count
        return Base64.getEncoder().encodeToString(if (used == envelope.size) envelope else envelope.copyOf(used))
    }

    fun open(key: SecretKey, encoded: String): String {
        val bytes = Base64.getDecoder().decode(encoded)
        require(bytes.size >= 1 + IV_BYTES + TAG_BYTES && bytes[0].toInt() == IV_BYTES) {
            "Encrypted settings payload has an invalid nonce or tag"
        }
        val cipher = Cipher.getInstance(ALGORITHM)
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(TAG_BYTES * 8, bytes, 1, IV_BYTES))
        return cipher.doFinal(bytes, 1 + IV_BYTES, bytes.size - 1 - IV_BYTES).toString(Charsets.UTF_8)
    }
}
