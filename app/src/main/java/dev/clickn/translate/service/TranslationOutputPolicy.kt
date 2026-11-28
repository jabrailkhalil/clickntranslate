package dev.clickn.translate.service

internal data class TranslationOutputDecision(val text: String, val failed: Boolean)
internal enum class TranslationRetryAction { ACCEPT, RETRY, FAIL }

internal object TranslationOutputPolicy {
    fun shouldRetryInCaller(settingEnabled: Boolean, translatorHandlesRetry: Boolean): Boolean =
        settingEnabled && !translatorHandlesRetry

    fun action(output: String?, retryEnabled: Boolean, attempt: Int): TranslationRetryAction {
        if (!output.isNullOrBlank()) return TranslationRetryAction.ACCEPT
        return if (retryEnabled && attempt == 0) TranslationRetryAction.RETRY else TranslationRetryAction.FAIL
    }

    fun resolve(output: String?, failureText: String): TranslationOutputDecision =
        if (output.isNullOrBlank()) TranslationOutputDecision(failureText, true)
        else TranslationOutputDecision(output, false)
}
