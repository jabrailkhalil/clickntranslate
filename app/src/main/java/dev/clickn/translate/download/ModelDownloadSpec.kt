package dev.clickn.translate.download

import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.translate.MlKitLanguagePolicy
import java.io.IOException
import kotlinx.coroutines.CancellationException

enum class ModelDownloadType { LLM, PADDLE, MANGA_OCR, ORIENTATION, TESSERACT_ARABIC, ML_KIT_TRANSLATION }

data class ModelDownloadSpec(val type: ModelDownloadType, val variant: String = "") {
    fun encode() = type.name + "|" + variant

    fun mlKitLanguages(): Pair<String, String> {
        require(type == ModelDownloadType.ML_KIT_TRANSLATION)
        require(variant.length == 5 && variant[2] == ':' &&
            variant.indices.all { it == 2 || variant[it] in 'a'..'z' }) { "Invalid canonical ML Kit model pair" }
        val source = variant.take(2)
        val target = variant.takeLast(2)
        require(MlKitLanguagePolicy.resolveConfiguredSource(source) == source &&
            MlKitLanguagePolicy.resolveTarget(target) == target) { "Invalid canonical ML Kit model pair" }
        return source to target
    }

    companion object {
        private val typeNames = ModelDownloadType.entries.associateBy { it.name }
        private val llmVariants = LlmModelKind.entries.mapTo(hashSetOf()) { it.name }
        private val paddleVariants = PaddleModelVersion.entries.mapTo(hashSetOf()) { it.name }

        fun mlKitTranslation(source: String, target: String): ModelDownloadSpec {
            val route = MlKitLanguagePolicy.resolveConfiguredSource(source) + ":" + MlKitLanguagePolicy.resolveTarget(target)
            return ModelDownloadSpec(ModelDownloadType.ML_KIT_TRANSLATION, route)
        }
        fun tesseractArabic() = ModelDownloadSpec(type = ModelDownloadType.TESSERACT_ARABIC)
        fun orientation() = ModelDownloadSpec(type = ModelDownloadType.ORIENTATION)
        fun mangaOcr() = ModelDownloadSpec(type = ModelDownloadType.MANGA_OCR)
        fun paddle(version: PaddleModelVersion) = ModelDownloadSpec(type = ModelDownloadType.PADDLE, variant = version.name)
        fun llm(kind: LlmModelKind) = ModelDownloadSpec(type = ModelDownloadType.LLM, variant = kind.name)

        fun decode(value: String): ModelDownloadSpec? {
            val separator = value.indexOf('|')
            val name = if (separator < 0) value else value.substring(0, separator)
            val parsed = typeNames[name] ?: return null
            val arg = if (separator < 0) "" else value.substring(separator + 1)
            val result = ModelDownloadSpec(parsed, arg)
            return when (parsed) {
                ModelDownloadType.LLM -> result.takeIf { arg in llmVariants }
                ModelDownloadType.PADDLE -> result.takeIf { arg in paddleVariants }
                ModelDownloadType.ML_KIT_TRANSLATION -> try {
                    result.also { it.mlKitLanguages() }
                } catch (_: IllegalArgumentException) { null }
                else -> result.takeIf { arg.isEmpty() }
            }
        }

        fun decodeAll(values: Array<out String>): List<ModelDownloadSpec>? {
            if (values.isEmpty()) return null
            return buildList(values.size) { for (key in values) add(decode(key) ?: return null) }
        }
    }
}

object ModelDownloadWorkPolicy {
    const val MAX_ATTEMPTS = 3
    const val WORK_TAG = "model-download"
    private const val ownerPrefix = WORK_TAG + "-owner:"
    private const val itemPrefix = WORK_TAG + "-spec:"

    fun requestKey(specs: List<ModelDownloadSpec>) = specs.joinToString(separator = ",", transform = ModelDownloadSpec::encode)
    fun uniqueWorkName(specs: List<ModelDownloadSpec>) = WORK_TAG + ":" + requestKey(specs)
    fun ownerTag(presetId: String) = ownerPrefix + presetId
    fun specTag(spec: ModelDownloadSpec) = itemPrefix + spec.encode()

    fun specsFromTags(tags: Set<String>): List<ModelDownloadSpec> = buildList {
        for (tag in tags) if (tag.startsWith(itemPrefix)) {
            ModelDownloadSpec.decode(tag.substring(itemPrefix.length))?.let(::add)
        }
    }
    fun ownerPresetId(tags: Set<String>): String? {
        for (tag in tags) if (tag.startsWith(ownerPrefix)) {
            val id = tag.substring(ownerPrefix.length)
            if (id.isNotBlank()) return id
        }
        return null
    }

    private enum class Recovery { STOP, OTHER_SOURCE, RETRY }
    private fun recovery(error: Throwable): Recovery {
        var next: Throwable? = error
        var http: Int? = null
        var io = false
        var depth = 0
        while (next != null && depth++ < 16) {
            when (next) {
                is Error, is CancellationException, is ModelDownloadFileException, is ModelDownloadResumeException -> return Recovery.STOP
                is ModelDownloadHttpException -> {
                    if (next.code == 416) return Recovery.STOP
                    if (http == null) http = next.code
                }
                is IOException -> io = true
            }
            next = next.cause
        }
        val retryable = when (http) {
            null -> io
            408, 429, 500, 502, 503, 504 -> true
            else -> false
        }
        return if (retryable) Recovery.RETRY else Recovery.OTHER_SOURCE
    }
    internal fun mayTryAnotherSource(error: Throwable) = recovery(error) != Recovery.STOP
    fun shouldRetry(runAttemptCount: Int) = runAttemptCount < MAX_ATTEMPTS - 1
    fun shouldRetry(runAttemptCount: Int, error: Throwable) =
        shouldRetry(runAttemptCount) && recovery(error) == Recovery.RETRY
}

data class ModelDownloadTerminalRecord(
    val specs: List<ModelDownloadSpec>,
    val succeeded: Boolean,
    val status: String,
    val error: String,
    val file: String,
    val downloaded: Long,
    val total: Long,
    val finishedAt: Long,
    val ownerPresetId: String?,
)

internal fun splitModelDownloadRequests(specs: List<ModelDownloadSpec>) = ModelDownloadDependencies.independentRequests(specs)

internal fun latestUnresolvedModelDownloadFailure(
    records: List<ModelDownloadTerminalRecord>,
    activeRequestKeys: Set<String> = emptySet(),
): ModelDownloadTerminalRecord? {
    val completed = HashMap<ModelDownloadSpec, Long>()
    records.filter { it.succeeded }.forEach { row ->
        for (spec in row.specs) completed.merge(spec, row.finishedAt, ::maxOf)
    }
    val running = buildSet {
        for (key in activeRequestKeys) key.splitToSequence(',').mapNotNull(ModelDownloadSpec::decode).forEach(::add)
    }
    var latest: ModelDownloadTerminalRecord? = null
    for (row in records) {
        if (row.succeeded || (latest != null && row.finishedAt <= latest.finishedAt)) continue
        val unresolved = row.specs.filterTo(linkedSetOf()) {
            it !in running && (completed[it] ?: Long.MIN_VALUE) <= row.finishedAt
        }
        if (unresolved.isNotEmpty()) latest = row.copy(specs = unresolved.toList())
    }
    return latest
}
