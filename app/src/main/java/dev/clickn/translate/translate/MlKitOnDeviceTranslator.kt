package dev.clickn.translate.translate

import com.google.android.gms.tasks.Task
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.common.model.RemoteModelManager
import com.google.mlkit.nl.translate.TranslateLanguage
import com.google.mlkit.nl.translate.TranslateRemoteModel
import com.google.mlkit.nl.translate.Translation
import com.google.mlkit.nl.translate.TranslatorOptions
import dev.clickn.translate.data.Settings
import java.io.Closeable
import java.util.Locale
import java.util.concurrent.Executor
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.tasks.await

interface MlKitTranslationClient : Closeable {
    suspend fun downloadModelIfNeeded()
    suspend fun translate(text: String): String
}

fun interface MlKitTranslationClientFactory {
    fun create(sourceLanguage: String, targetLanguage: String): MlKitTranslationClient
}

fun interface MlKitDownloadedLanguageProvider {
    suspend fun getDownloadedLanguages(): Set<String>
}

fun interface MlKitLanguageModelDeleter {
    suspend fun deleteDownloadedLanguage(language: String)
}

class GoogleMlKitDownloadedLanguageProvider @Inject constructor() : MlKitDownloadedLanguageProvider, MlKitLanguageModelDeleter {
    override suspend fun getDownloadedLanguages(): Set<String> =
        RemoteModelManager.getInstance().getDownloadedModels(TranslateRemoteModel::class.java).await()
            .mapTo(linkedSetOf()) { it.language }

    override suspend fun deleteDownloadedLanguage(language: String) {
        val model = TranslateRemoteModel.Builder(language).build()
        RemoteModelManager.getInstance().deleteDownloadedModel(model).await()
    }
}

/** A cancelled Kotlin waiter can finish while ML Kit still owns its native translator. */
internal class MlKitTaskLifetime(private val closeClient: () -> Unit) : Closeable {
    private var activeTasks = 0
    private var closing = false

    suspend fun <T> await(start: () -> Task<T>): T {
        currentCoroutineContext().ensureActive()
        synchronized(this) {
            check(!closing) { "ML Kit translator is closed" }
            activeTasks++
        }
        val task = try {
            start()
        } catch (failure: Throwable) {
            finished()
            throw failure
        }
        task.addOnCompleteListener(directExecutor) { finished() }
        return task.await()
    }

    private fun finished() {
        val release = synchronized(this) { --activeTasks == 0 && closing }
        if (release) closeClient()
    }

    override fun close() {
        val release = synchronized(this) {
            if (closing) return
            closing = true
            activeTasks == 0
        }
        if (release) closeClient()
    }

    private companion object {
        val directExecutor = Executor(Runnable::run)
    }
}

class GoogleMlKitTranslationClientFactory @Inject constructor() : MlKitTranslationClientFactory {
    override fun create(sourceLanguage: String, targetLanguage: String): MlKitTranslationClient {
        val options = TranslatorOptions.Builder().setSourceLanguage(sourceLanguage).setTargetLanguage(targetLanguage).build()
        val client = Translation.getClient(options)
        val lifetime = MlKitTaskLifetime(client::close)
        return object : MlKitTranslationClient {
            override suspend fun downloadModelIfNeeded() {
                lifetime.await { client.downloadModelIfNeeded(DownloadConditions.Builder().build()) }
            }
            override suspend fun translate(text: String): String = lifetime.await { client.translate(text) }
            override fun close() = lifetime.close()
        }
    }
}

@Singleton
class MlKitOnDeviceTranslator @Inject constructor(
    private val clientFactory: MlKitTranslationClientFactory,
    private val downloadedLanguageProvider: MlKitDownloadedLanguageProvider,
    private val modelDeleter: MlKitLanguageModelDeleter,
    private val cache: TranslationCache,
) : Translator {
    override val prefersBatch: Boolean get() = true

    override suspend fun translate(source: String, settings: Settings): String? = translateOne(source, settings, useCache = true)

    private suspend fun translateOne(source: String, settings: Settings, useCache: Boolean): String? {
        val owner = currentCoroutineContext()
        owner.ensureActive()
        val text = source.trim()
        if (text.isEmpty()) return null
        val from = MlKitLanguagePolicy.resolveConfiguredSource(settings.sourceLang)
        val to = MlKitLanguagePolicy.resolveTarget(settings.targetLang)
        if (from == to) return text

        val key = cache.key(text, "mlkit:" + from, to, "")
        val raw = if (useCache) cache.get(key, settings) else null
        if (raw != null) return raw
        val translated = createClient(from, to).use { client ->
            download(client)
            owner.ensureActive()
            withFailureMessage("ML Kit translation failed") { client.translate(text) }
        }
        owner.ensureActive()
        if (translated.isBlank()) throw TranslationException("ML Kit returned an empty translation")
        if (useCache) cache.put(key, translated, settings)
        return translated
    }

    override fun translateStream(source: String, settings: Settings): Flow<String> = flow {
        translate(source, settings)?.let { emit(it) }
    }

    override suspend fun translateBatch(sources: List<String>, settings: Settings): List<String?> =
        translateBatchIncremental(sources, settings) {}

    override suspend fun translateBatchIncremental(
        sources: List<String>,
        settings: Settings,
        onUpdate: (BatchTranslationUpdate) -> Unit,
    ): List<String?> {
        val owner = currentCoroutineContext()
        return sources.mapIndexed { index, text ->
            owner.ensureActive()
            val started = System.nanoTime()
            val value = try {
                translate(text, settings)
            } catch (failure: TranslationException) {
                null
            }
            owner.ensureActive()
            onUpdate(BatchTranslationUpdate(index, value, (System.nanoTime() - started) / 1_000_000))
            value
        }
    }

    override suspend fun testConnection(settings: Settings): TestResult = try {
        val text = when (MlKitLanguagePolicy.resolveConfiguredSource(settings.sourceLang)) {
            "ja" -> "こんにちは"
            "ko" -> "안녕하세요"
            "zh" -> "你好"
            "es" -> "hola"
            else -> "hello"
        }
        val result = translateOne(text, settings, useCache = false)
        TestResult(true, "OK $text → $result")
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        TestResult(false, failure.message.orEmpty())
    }

    suspend fun ensureLanguagePairModelsDownloaded(sourceTag: String, targetTag: String, timeoutSeconds: Int) {
        val from = MlKitLanguagePolicy.resolveConfiguredSource(sourceTag)
        val to = MlKitLanguagePolicy.resolveTarget(targetTag)
        if (from == to) return
        createClient(from, to).use { client ->
            MlKitModelDownloadPolicy.awaitDownload(timeoutSeconds) { download(client) }
        }
    }

    suspend fun areLanguagePairModelsDownloaded(sourceTag: String, targetTag: String): Boolean =
        getMissingLanguageModels(sourceTag, targetTag).isEmpty()

    suspend fun getDownloadedLanguageModels(): Set<String> = downloadedLanguageProvider.getDownloadedLanguages()

    suspend fun deleteSourceLanguageModel(sourceTag: String, targetTag: String) {
        val source = MlKitSourceModelPolicy.deletableSource(sourceTag, targetTag, getDownloadedLanguageModels()) ?: return
        modelDeleter.deleteDownloadedLanguage(source)
    }

    suspend fun getMissingLanguageModels(sourceTag: String, targetTag: String): Set<String> {
        val from = MlKitLanguagePolicy.resolveConfiguredSource(sourceTag)
        val to = MlKitLanguagePolicy.resolveTarget(targetTag)
        val required = MlKitLanguagePolicy.requiredDownloadLanguages(from, to)
        return if (required.isEmpty()) emptySet() else required - getDownloadedLanguageModels()
    }

    private inline fun <T> withFailureMessage(message: String, action: () -> T): T = try {
        action()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        throw TranslationException(message + ": " + (failure.message ?: failure.javaClass.simpleName), failure)
    }

    private fun createClient(from: String, to: String) = withFailureMessage("ML Kit translation client could not be created") {
        clientFactory.create(from, to)
    }

    private suspend fun download(client: MlKitTranslationClient) =
        withFailureMessage("ML Kit language model download failed") { client.downloadModelIfNeeded() }
}

internal object MlKitLanguagePolicy {
    val supportedLanguageTags: Set<String> = TranslateLanguage.getAllLanguages().toSet()

    fun isSupportedLanguageTag(languageTag: String): Boolean = canonical(languageTag) in supportedLanguageTags

    fun sameLanguage(first: String, second: String): Boolean {
        val code = canonical(first)
        return code in supportedLanguageTags && code == canonical(second)
    }

    fun resolveConfiguredSource(languageTag: String): String = resolve(languageTag, source = true)
    fun resolveTarget(languageTag: String): String = resolve(languageTag, source = false)

    fun requiredDownloadLanguages(sourceLanguage: String, targetLanguage: String): Set<String> =
        if (sourceLanguage == targetLanguage) emptySet() else setOf(sourceLanguage, targetLanguage) - "en"

    private fun canonical(raw: String): String = when (val root = raw.trim().lowercase(Locale.ROOT).replace('_', '-').substringBefore('-')) {
        "iw" -> "he"
        "nb", "nn" -> "no"
        "fil" -> "tl"
        else -> root
    }

    private fun resolve(raw: String, source: Boolean): String {
        val tag = raw.trim().lowercase(Locale.ROOT).replace('_', '-')
        if (tag.isEmpty() || tag == "auto") throw TranslationException(if (source) "" else "ML Kit requires an explicit target language")
        val code = canonical(tag)
        if (code in supportedLanguageTags) return code
        val role = if (source) "source" else "target"
        val display = Locale.forLanguageTag(tag).displayLanguage.ifBlank { tag }
        throw TranslationException("ML Kit does not support the $role language: $display")
    }
}
