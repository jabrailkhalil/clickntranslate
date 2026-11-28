package dev.clickn.translate.translate

import dev.clickn.translate.data.Settings
import dev.clickn.translate.util.lowercaseHex
import java.nio.ByteBuffer
import java.security.MessageDigest

/** Process-local cache. The access order and eviction are protected by the same lock. */
class TranslationCache(private val capacity: Int = 256) {
    private val entries = LinkedHashMap<String, String>(16, 0.75f, true)

    init {
        require(capacity > 0) { "capacity must be positive" }
    }

    fun key(source: String, model: String, targetLang: String, prompt: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val length = ByteBuffer.allocate(Int.SIZE_BYTES)
        for (field in listOf(model, targetLang, prompt, source)) {
            val bytes = field.toByteArray(Charsets.UTF_8)
            length.putInt(0, bytes.size)
            digest.update(length.array())
            digest.update(bytes)
        }
        return digest.digest().lowercaseHex()
    }

    @Synchronized
    fun get(key: String, settings: Settings): String? =
        if (TranslationCachePolicy.isEnabled(settings)) entries[key] else null

    @Synchronized
    fun put(key: String, value: String, settings: Settings) {
        if (!TranslationCachePolicy.shouldCache(settings, value)) return
        entries[key] = value
        if (entries.size > capacity) {
            val oldest = entries.entries.iterator()
            oldest.next()
            oldest.remove()
        }
    }

    @Synchronized
    fun remove(key: String) {
        entries.remove(key)
    }

    @Synchronized
    fun clear() = entries.clear()
}

internal object TranslationCachePolicy {
    fun isEnabled(settings: Settings) =
        isEnabled(settings.developerOptionsEnabled, settings.disableTranslationCache)

    fun isEnabled(developerOptionsEnabled: Boolean, disableTranslationCache: Boolean) =
        !developerOptionsEnabled || !disableTranslationCache

    fun shouldCache(settings: Settings, value: String) = value.isNotBlank() && isEnabled(settings)
}
