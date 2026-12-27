package dev.clickn.translate.download

import android.content.Context
import dev.clickn.translate.R
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.llm.LlmModelKind

internal fun modelDownloadSpecDisplayName(
    context: Context,
    spec: ModelDownloadSpec,
): String = runCatching {
    when (spec.type) {
        ModelDownloadType.LLM -> LlmModelKind.valueOf(spec.variant).displayName
        ModelDownloadType.PADDLE ->
            context.getString(PaddleModelVersion.valueOf(spec.variant).displayNameRes)
        ModelDownloadType.MANGA_OCR ->
            context.getString(R.string.settings_manga_ocr_model_name)
        ModelDownloadType.ORIENTATION ->
            context.getString(R.string.settings_orientation_model_name)
        ModelDownloadType.TESSERACT_ARABIC -> context.getString(R.string.settings_ocr_chip_tesseract_arabic)
        ModelDownloadType.ML_KIT_TRANSLATION -> spec.mlKitLanguages().let { (from, to) ->
            context.getString(R.string.mlkit_model_pair, from, to)
        }
    }
}.getOrDefault(spec.encode())
