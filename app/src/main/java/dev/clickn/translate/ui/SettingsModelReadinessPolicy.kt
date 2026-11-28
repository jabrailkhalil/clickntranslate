package dev.clickn.translate.ui

import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.llm.LlmModelKind

internal data class SettingsModelReadinessRequest(
    val llmKinds: Set<LlmModelKind>,
    val paddleVersions: Set<PaddleModelVersion>,
)

internal fun settingsModelReadinessRequest(
    translatorEngine: TranslatorEngine,
    paddleModelVersion: PaddleModelVersion,
    presets: List<TranslationPreset>,
): SettingsModelReadinessRequest {
    val languageModels = linkedSetOf<LlmModelKind>()
    val textModels = linkedSetOf(paddleModelVersion)
    localLlmModelKindFor(translatorEngine)?.let(languageModels::add)
    for (preset in presets) {
        localLlmModelKindFor(preset.translatorEngine)?.let(languageModels::add)
        when (preset.ocrEngine) {
            OcrEngineKind.MANGA_OCR_JA, OcrEngineKind.PADDLE_ONNX -> textModels.add(preset.paddleModelVersion)
            else -> Unit
        }
    }
    return SettingsModelReadinessRequest(languageModels, textModels)
}

internal data class SettingsModelStates<L, D>(
    val llm: Map<LlmModelKind, L>,
    val paddle: Map<PaddleModelVersion, D>,
    val manga: D,
    val orientation: D,
)

internal fun <L, D> checkSettingsModels(
    request: SettingsModelReadinessRequest,
    llm: (LlmModelKind) -> L,
    paddle: (PaddleModelVersion) -> D,
    manga: () -> D,
    orientation: () -> D,
): SettingsModelStates<L, D> {
    val languageModels = request.llmKinds.associateWith(llm)
    val textModels = request.paddleVersions.associateWith(paddle)
    return SettingsModelStates(languageModels, textModels, manga(), orientation())
}
