// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.download

import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.translate.MlKitLanguagePolicy

enum class ModelDownloadType {
    LLM,
    PADDLE,
    MANGA_OCR,
    ORIENTATION,
    TESSERACT_ARABIC,
    ML_KIT_TRANSLATION,
}

data class ModelDownloadSpec(
    val type: ModelDownloadType,
    val variant: String = "",
) {
    fun encode(): String = "${type.name}|$variant"

    fun mlKitLanguages(): Pair<String, String> {
        require(type == ModelDownloadType.ML_KIT_TRANSLATION)
        require(Regex("[a-z]{2}:[a-z]{2}").matches(variant)) { "Invalid canonical ML Kit model pair" }
        val pair = variant.split(':', limit = 2)
        require(pair.size == 2)
        val resolved = MlKitLanguagePolicy.resolveConfiguredSource(pair[0]) to MlKitLanguagePolicy.resolveTarget(pair[1])
        require(variant == "${resolved.first}:${resolved.second}") { "Invalid canonical ML Kit model pair" }
        return resolved
    }

    companion object {
        fun llm(kind: LlmModelKind) = ModelDownloadSpec(ModelDownloadType.LLM, kind.name)
        fun paddle(version: PaddleModelVersion) = ModelDownloadSpec(ModelDownloadType.PADDLE, version.name)
        fun mangaOcr() = ModelDownloadSpec(ModelDownloadType.MANGA_OCR)
        fun orientation() = ModelDownloadSpec(ModelDownloadType.ORIENTATION)
        fun tesseractArabic() = ModelDownloadSpec(ModelDownloadType.TESSERACT_ARABIC)
        fun mlKitTranslation(source: String, target: String): ModelDownloadSpec = ModelDownloadSpec(
            ModelDownloadType.ML_KIT_TRANSLATION,
            "${MlKitLanguagePolicy.resolveConfiguredSource(source)}:${MlKitLanguagePolicy.resolveTarget(target)}")

        fun decode(value: String): ModelDownloadSpec? {
            val type = ModelDownloadType.entries.find { it.name == value.substringBefore('|') } ?: return null
            val variant = value.substringAfter('|', "")
            val spec = ModelDownloadSpec(type, variant)
            val valid = when (type) {
                ModelDownloadType.LLM -> LlmModelKind.entries.any { it.name == variant }
                ModelDownloadType.PADDLE -> PaddleModelVersion.entries.any { it.name == variant }
                ModelDownloadType.ML_KIT_TRANSLATION -> try {
                    spec.mlKitLanguages()
                    true
                } catch (_: IllegalArgumentException) { false }
                else -> variant.isEmpty()
            }
            return spec.takeIf { valid }
        }

        fun decodeAll(values: Array<out String>): List<ModelDownloadSpec>? =
            values.map { decode(it) ?: return null }.takeIf { it.isNotEmpty() }
    }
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

internal fun splitModelDownloadRequests(
    specs: List<ModelDownloadSpec>,
): List<List<ModelDownloadSpec>> =
    ModelDownloadDependencies.independentRequests(specs)

internal fun latestUnresolvedModelDownloadFailure(
    records: List<ModelDownloadTerminalRecord>,
    activeRequestKeys: Set<String> = emptySet(),
): ModelDownloadTerminalRecord? {
    val recoveredAt = mutableMapOf<ModelDownloadSpec, Long>()
    for (record in records) {
        if (record.succeeded) for (model in record.specs) {
            recoveredAt[model] = maxOf(recoveredAt[model] ?: Long.MIN_VALUE, record.finishedAt)
        }
    }
    val inProgress = activeRequestKeys.flatMapTo(HashSet()) { key ->
        key.split(',').mapNotNull(ModelDownloadSpec::decode)
    }
    return records.asSequence().filterNot { it.succeeded }.mapNotNull { failed ->
        val missing = failed.specs.distinct().filter { model ->
            model !in inProgress && (recoveredAt[model] ?: Long.MIN_VALUE) <= failed.finishedAt
        }
        if (missing.isEmpty()) null else failed.copy(specs = missing)
    }.maxByOrNull { it.finishedAt }
}

object ModelDownloadWorkPolicy {
    const val WORK_TAG = "model-download"
    const val MAX_ATTEMPTS = 3
    private const val OWNER_TAG_PREFIX = "$WORK_TAG-owner:"
    private const val SPEC_TAG_PREFIX = "$WORK_TAG-spec:"

    fun uniqueWorkName(specs: List<ModelDownloadSpec>): String =
        "$WORK_TAG:${specs.joinToString(",") { it.encode() }}"

    fun requestKey(specs: List<ModelDownloadSpec>): String =
        specs.joinToString(",") { it.encode() }

    fun ownerTag(presetId: String): String = "$OWNER_TAG_PREFIX$presetId"
    fun specTag(spec: ModelDownloadSpec): String = "$SPEC_TAG_PREFIX${spec.encode()}"

    fun specsFromTags(tags: Set<String>): List<ModelDownloadSpec> = tags.mapNotNull { tag ->
        if (tag.startsWith(SPEC_TAG_PREFIX)) ModelDownloadSpec.decode(tag.removePrefix(SPEC_TAG_PREFIX)) else null
    }

    fun ownerPresetId(tags: Set<String>): String? = tags.asSequence()
        .filter { it.startsWith(OWNER_TAG_PREFIX) }
        .map { it.removePrefix(OWNER_TAG_PREFIX) }
        .firstOrNull { it.isNotBlank() }

    /** WorkManager's runAttemptCount starts at zero. */
    fun shouldRetry(runAttemptCount: Int): Boolean = runAttemptCount < MAX_ATTEMPTS - 1

    fun shouldRetry(runAttemptCount: Int, error: Throwable): Boolean {
        if (!shouldRetry(runAttemptCount)) return false
        val causes = generateSequence(error) { it.cause }.take(16).toList()
        if (!mayTryAnotherSource(error)) return false
        val http = causes.filterIsInstance<ModelDownloadHttpException>().firstOrNull()
        return if (http != null) http.code in setOf(408, 429, 500, 502, 503, 504)
            else causes.any { it is java.io.IOException }
    }

    internal fun mayTryAnotherSource(error: Throwable): Boolean =
        generateSequence(error) { it.cause }.take(16).none {
            it is Error || it is kotlinx.coroutines.CancellationException ||
                it is ModelDownloadFileException || it is ModelDownloadResumeException ||
                (it is ModelDownloadHttpException && it.code == 416)
        }
}
