package dev.clickn.translate.download

import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelInstaller
import dev.clickn.translate.llm.LlmModelKind
import dev.clickn.translate.llm.LocalLlmDeviceCapability
import dev.clickn.translate.ocr.MangaOcrModelInstaller
import dev.clickn.translate.ocr.OrientationModelInstaller
import dev.clickn.translate.ocr.PaddleModelInstaller
import dev.clickn.translate.ocr.TesseractModelFiles
import dev.clickn.translate.ocr.TesseractModelStore
import dev.clickn.translate.translate.MlKitLanguagePolicy
import dev.clickn.translate.translate.MlKitOnDeviceTranslator
import java.io.File
import java.util.concurrent.atomic.AtomicReference
import javax.inject.Inject
import javax.inject.Singleton

enum class ModelReadinessState { READY, MISSING, UNSUPPORTED }

data class ModelReadiness(
    val spec: ModelDownloadSpec,
    val installed: Boolean,
    val supported: Boolean,
    val totalBytes: Long = 0L,
) {
    val ready: Boolean get() = installed && supported
    val downloadable: Boolean get() = supported && !installed
    val state: ModelReadinessState get() = when {
        ready -> ModelReadinessState.READY
        downloadable -> ModelReadinessState.MISSING
        else -> ModelReadinessState.UNSUPPORTED
    }
}

@Singleton
class ModelReadinessChecker @Inject constructor(
    private val paddleInstaller: PaddleModelInstaller,
    private val mangaOcrInstaller: MangaOcrModelInstaller,
    private val orientationModelInstaller: OrientationModelInstaller,
    private val llmInstaller: LlmModelInstaller,
    private val localLlmDeviceCapability: LocalLlmDeviceCapability,
    private val tesseractModels: TesseractModelStore,
    private val mlKit: MlKitOnDeviceTranslator,
) {
    private val languages = MlKitReadinessInventory()

    fun checkArtifact(spec: ModelDownloadSpec): ModelReadiness {
        val bytes = installedBytes(spec)
        val usableOnDevice = spec.type != ModelDownloadType.LLM || isLocalLlmSupported()
        return ModelReadiness(spec, installed = bytes != null, supported = usableOnDevice, totalBytes = bytes ?: 0L)
    }

    // A present model with an unreported size (ML Kit) has zero bytes; a missing model has no size.
    private fun installedBytes(spec: ModelDownloadSpec): Long? = when (spec.type) {
        ModelDownloadType.PADDLE ->
            paddleInstaller.checkInstalled(PaddleModelVersion.valueOf(spec.variant))?.totalBytes
        ModelDownloadType.ORIENTATION -> orientationModelInstaller.checkFullyInstalled()?.totalBytes
        ModelDownloadType.LLM -> llmInstaller.checkInstalled(LlmModelKind.valueOf(spec.variant))?.length()
        ModelDownloadType.MANGA_OCR -> mangaOcrInstaller.checkInstalled()?.run {
            listOf(encoder, decoder, vocab, config, generationConfig, preprocessorConfig, specialTokensMap).sumOf(File::length)
        }
        ModelDownloadType.TESSERACT_ARABIC -> if (tesseractModels.state.value.ready) {
            TesseractModelFiles.models.sumOf { it.bytes }
        } else null
        ModelDownloadType.ML_KIT_TRANSLATION -> {
            val (from, to) = spec.mlKitLanguages()
            val available = from == to || languages.installed.containsAll(MlKitLanguagePolicy.requiredDownloadLanguages(from, to))
            if (available) 0L else null
        }
    }

    suspend fun refresh(specs: List<ModelDownloadSpec>) {
        val requested = specs.mapTo(mutableSetOf()) { it.type }
        if (ModelDownloadType.TESSERACT_ARABIC in requested) tesseractModels.refresh()
        if (ModelDownloadType.ML_KIT_TRANSLATION in requested) languages.refresh { mlKit.getDownloadedLanguageModels() }
    }

    fun invalidateMlKitInventory() = languages.invalidate()
    fun check(spec: ModelDownloadSpec): ModelReadiness = modelReadinessWithDependencies(spec, ::checkArtifact)
    fun llm(kind: LlmModelKind) = check(ModelDownloadSpec.llm(kind))
    fun paddle(version: PaddleModelVersion) = check(ModelDownloadSpec.paddle(version))
    fun orientation() = check(ModelDownloadSpec.orientation())
    fun tesseractArabic() = check(ModelDownloadSpec.tesseractArabic())
    fun mangaOcr(): ModelReadiness = check(ModelDownloadSpec.mangaOcr())
    fun isLocalLlmSupported() = localLlmDeviceCapability.isSupported()
}

internal class MlKitReadinessInventory {
    private class Snapshot(val codes: Set<String>)
    private val latest = AtomicReference(Snapshot(emptySet()))
    val installed: Set<String> get() = latest.get().codes

    fun invalidate() { latest.set(Snapshot(emptySet())) }

    suspend fun refresh(query: suspend () -> Set<String>) {
        // Starting a read supersedes older reads while its previous result remains available.
        val ticket = latest.updateAndGet { Snapshot(it.codes) }
        val result = query().toSet()
        latest.compareAndSet(ticket, Snapshot(result))
    }
}
