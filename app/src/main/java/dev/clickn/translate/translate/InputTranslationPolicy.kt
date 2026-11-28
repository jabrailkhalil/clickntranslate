package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationPromptContext
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationContextMode
import dev.clickn.translate.data.TranslatorEngine

enum class InputTranslationPreparationError { EMPTY_INPUT, AUTO_TARGET, UNSUPPORTED_ENGINE }

sealed interface InputTranslationPreparation {
    data class Ready(val sourceText: String, val requestSettings: Settings) : InputTranslationPreparation
    data class Rejected(val error: InputTranslationPreparationError) : InputTranslationPreparation
}

object InputTranslationPolicy {
    fun prepare(text: String, settings: Settings): InputTranslationPreparation {
        fun reject(reason: InputTranslationPreparationError) = InputTranslationPreparation.Rejected(reason)
        if (text.isBlank()) return reject(InputTranslationPreparationError.EMPTY_INPUT)
        val to = settings.sourceLang.trim()
        val from = settings.targetLang.trim().ifEmpty { "auto" }
        if (to.isEmpty() || to.equals("auto", true)) return reject(InputTranslationPreparationError.AUTO_TARGET)
        val usable = when (settings.translatorEngine) {
            TranslatorEngine.YOUDAO_PICTRANS -> false
            TranslatorEngine.LOCAL_SAKURA -> RoutingTranslator.supportsSakuraSource(from) && RoutingTranslator.supportsSakuraTarget(to)
            TranslatorEngine.GOOGLE_ML_KIT -> MlKitLanguagePolicy.isSupportedLanguageTag(from) && MlKitLanguagePolicy.isSupportedLanguageTag(to)
            else -> true
        }
        if (!usable) return reject(InputTranslationPreparationError.UNSUPPORTED_ENGINE)
        return InputTranslationPreparation.Ready(text, settings.copy(
            sourceLang = from, targetLang = to,
            translationContextMode = TranslationContextMode.FAST_PER_SEGMENT,
            runtimeTranslationContext = "",
            runtimeTranslationPromptContext = RuntimeTranslationPromptContext(),
            runtimeTranslationVisualContext = null,
            openAiRequestOptions = settings.openAiRequestOptions.copy(sendScreenImage = false),
        ))
    }
}
