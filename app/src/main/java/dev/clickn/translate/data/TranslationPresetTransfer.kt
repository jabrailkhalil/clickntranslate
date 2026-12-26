package dev.clickn.translate.data

import dev.clickn.translate.util.decodeStrictUtf8
import dev.clickn.translate.util.readChunk
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import java.util.Locale
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

data class TranslationPresetImportPlan(val importedPresets: List<TranslationPreset>, val importedCount: Int,
    val overwrittenNames: List<String>, val addedNames: List<String>)

data class TranslationPresetImportResult(val presets: List<TranslationPreset>, val importedCount: Int,
    val overwrittenNames: List<String>, val addedNames: List<String>)

object TranslationPresetTransfer {
    const val DEFAULT_FILE_NAME = "clickntranslate-presets.ctpresets"
    const val MAX_FILE_BYTES = 2 * 1024 * 1024
    const val MAX_PRESET_COUNT = 100

    // The field names and authentication parameters are part of the V1 file format.
    @Serializable private data class Envelope(
        val format: String, val version: Int, val algorithm: String, val nonce: String, val ciphertext: String,
    )
    @Serializable private data class Payload(val version: Int, val presets: List<TranslationPreset>)
    private const val format = "clickntranslate.translation-presets"
    private const val transformation = "AES/GCM/NoPadding"
    private val codec = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private val random = SecureRandom()
    private val key by lazy {
        val material = "clickntranslate_translation_preset_export_v1".toByteArray(Charsets.UTF_8)
        SecretKeySpec(MessageDigest.getInstance("SHA-256").digest(material), "AES")
    }

    private fun cipher(mode: Int, iv: ByteArray): Cipher = Cipher.getInstance(transformation).apply {
        init(mode, key, GCMParameterSpec(128, iv))
        updateAAD(format.toByteArray(Charsets.UTF_8))
    }

    fun encodeEncrypted(presets: List<TranslationPreset>): String {
        val entries = normalize(presets)
        checkCount(entries.size)
        val plaintext = codec.encodeToString(Payload.serializer(), Payload(1, entries)).toByteArray(Charsets.UTF_8)
        val iv = ByteArray(12).also(random::nextBytes)
        val bytes = cipher(Cipher.ENCRYPT_MODE, iv).doFinal(plaintext)
        val base64 = Base64.getEncoder()
        val encoded = codec.encodeToString(Envelope.serializer(),
            Envelope(format, 1, transformation, base64.encodeToString(iv), base64.encodeToString(bytes)))
        // The generated envelope uses ASCII only, including the Base64 payload.
        require(encoded.length <= MAX_FILE_BYTES) { "Preset export exceeds the ${MAX_FILE_BYTES / 1024} KiB file limit." }
        return encoded
    }

    private inline fun <T> decodePart(reason: String, read: () -> T): T =
        try { read() } catch (e: Exception) { throw IllegalArgumentException(reason, e) }

    fun decodeEncrypted(text: String): List<TranslationPreset> {
        require(text.length <= MAX_FILE_BYTES && text.toByteArray(Charsets.UTF_8).size <= MAX_FILE_BYTES) { "Preset export file is too large." }
        val envelope = decodePart("Invalid preset export file.") { codec.decodeFromString(Envelope.serializer(), text) }
        require(envelope.format == format) { "Unsupported preset export format." }
        require(envelope.version == 1) { "Unsupported preset export version." }
        require(envelope.algorithm == transformation) { "Unsupported preset export encryption." }
        val decoder = Base64.getDecoder()
        val iv = decodePart("Invalid preset export nonce.") { decoder.decode(envelope.nonce) }
        require(iv.size == 12) { "Invalid preset export nonce." }
        val data = decodePart("Invalid preset export ciphertext.") { decoder.decode(envelope.ciphertext) }
        val plain = decodePart("Preset export decrypt failed.") { cipher(Cipher.DECRYPT_MODE, iv).doFinal(data) }
        val payload = decodePart("Invalid preset export payload.") {
            codec.decodeFromString(Payload.serializer(), decodeStrictUtf8(plain).removePrefix("\uFEFF"))
        }
        require(payload.version == 1) { "Unsupported preset payload version." }
        checkCount(payload.presets.size)
        return normalize(payload.presets)
    }

    fun readUtf8Limited(input: InputStream, maxBytes: Int = MAX_FILE_BYTES) =
        readBoundedTransferText(input, maxBytes, "Preset export file is too large.")

    private fun checkCount(count: Int) {
        require(count <= MAX_PRESET_COUNT) { "Preset export exceeds the $MAX_PRESET_COUNT item limit." }
    }

    private fun identity(name: String) = name.trim().lowercase(Locale.ROOT)

    private fun normalize(source: List<TranslationPreset>): List<TranslationPreset> {
        if (source.isEmpty()) return emptyList()
        val defaults = Settings()
        val byName = LinkedHashMap<String, TranslationPreset>()
        for (entry in source) {
            val title = entry.name.trim()
            if (title.isEmpty() || TranslationPresetCatalog.isBuiltIn(entry.id)) continue
            val portable = TranslationPresetCatalog.fromSettings(entry.id.trim(), title,
                entry.shortName.trim().ifEmpty { title.take(8) }, entry.applyPayloadTo(defaults))
            byName[identity(title)] = portable
        }
        return byName.values.toList()
    }

    fun planImport(existing: List<TranslationPreset>, imported: List<TranslationPreset>): TranslationPresetImportPlan {
        val source = normalize(imported)
        val savedNames = existing.asSequence().filterNot { TranslationPresetCatalog.isBuiltIn(it.id) }
            .associate { identity(it.name) to it.name }
        val added = mutableListOf<String>()
        val replaced = mutableListOf<String>()
        source.forEach { entry ->
            val oldName = savedNames[identity(entry.name)]
            if (oldName == null) added += entry.name else replaced += oldName
        }
        return TranslationPresetImportPlan(source, source.size, replaced, added)
    }

    fun mergeImportedPresets(existing: List<TranslationPreset>, imported: List<TranslationPreset>): TranslationPresetImportResult {
        val incoming = normalize(imported)
        val output = existing.filterNot { TranslationPresetCatalog.isBuiltIn(it.id) }.toMutableList()
        val ids = output.mapTo(hashSetOf(), TranslationPreset::id)
        val positions = HashMap<String, Int>(output.size)
        output.forEachIndexed { index, item -> positions.putIfAbsent(identity(item.name), index) }
        val added = mutableListOf<String>()
        val replaced = mutableListOf<String>()
        for (entry in incoming) {
            val name = identity(entry.name)
            val index = positions[name]
            if (index == null) {
                val id = importedId(entry, ids)
                positions[name] = output.size
                ids.add(id)
                output.add(entry.copy(id = id))
                added.add(entry.name)
            } else {
                val saved = output[index]
                output[index] = entry.copy(id = saved.id, name = saved.name,
                    shortName = saved.shortName.ifBlank { saved.name.take(8) })
                replaced.add(saved.name)
            }
        }
        return TranslationPresetImportResult(output, incoming.size, replaced, added)
    }

    private fun importedId(preset: TranslationPreset, used: Set<String>): String {
        if (preset.id.isNotEmpty() && preset.id !in used && !TranslationPresetCatalog.isBuiltIn(preset.id)) return preset.id
        val hash = MessageDigest.getInstance("SHA-256")
        for (part in listOf(preset.name, preset.settingsHash, preset.model)) {
            hash.update("${part.length}:$part|".toByteArray(Charsets.UTF_8))
        }
        val prefix = "custom_imported_" + hash.digest().take(6).joinToString("") { "%02x".format(Locale.ROOT, it) }
        var result = prefix
        var count = 1
        while (result in used || TranslationPresetCatalog.isBuiltIn(result)) result = prefix + "_" + ++count
        return result
    }
}

internal fun readBoundedTransferText(input: InputStream, maxBytes: Int, tooLarge: String): String {
    require(maxBytes > 0) { "maxBytes must be positive." }
    val output = ByteArrayOutputStream(minOf(maxBytes, 8192))
    val buffer = ByteArray(8192)
    while (true) {
        val n = input.readChunk(buffer)
        if (n < 0) break
        require(n <= maxBytes - output.size()) { tooLarge }
        output.write(buffer, 0, n)
    }
    return decodeStrictUtf8(output.toByteArray()).removePrefix("\uFEFF")
}
