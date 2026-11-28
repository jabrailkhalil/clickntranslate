package dev.clickn.translate.dictionary

import dev.clickn.translate.translate.WordResult

/** A lookup can be suspended for storage I/O. A miss lets the caller choose its configured fallback. */
fun interface OfflineWordDictionary {
    suspend fun lookup(word: String, languageCode: String): WordResult?
}

object EmptyOfflineWordDictionary : OfflineWordDictionary {
    override suspend fun lookup(word: String, languageCode: String): WordResult? = null
}
