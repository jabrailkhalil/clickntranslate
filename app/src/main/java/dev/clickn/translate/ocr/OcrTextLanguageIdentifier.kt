package dev.clickn.translate.ocr

import com.google.mlkit.nl.languageid.LanguageIdentification
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.tasks.await
import timber.log.Timber

/** ML Kit reads a bounded UTF-16 prefix. Do not send half of a supplementary character at its end. */
internal fun languageIdentificationSample(text: String): String? {
    val prefix = text.take(1000)
    val sample = if (prefix.lastOrNull()?.isHighSurrogate() == true) prefix.dropLast(1) else prefix
    var offset = 0
    var letters = 0
    while (offset < sample.length) {
        val code = sample.codePointAt(offset)
        if (Character.isLetter(code) && ++letters == 2) return sample
        offset += Character.charCount(code)
    }
    return null
}

@Singleton
class OcrTextLanguageIdentifier @Inject constructor() {
    private val detector by lazy { LanguageIdentification.getClient() }

    suspend fun identify(text: String): String? {
        val sample = languageIdentificationSample(text) ?: return null
        return try {
            val languages = detector.identifyPossibleLanguages(sample).await()
            val candidates = languages.map { result -> LanguageScore(result.languageTag, result.confidence) }
            AutoOcrLanguagePolicy.choose(sample, candidates)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (unavailable: Exception) {
            Timber.tag("AutoOCR").w(unavailable, "Could not identify OCR language")
            null
        }
    }
}
