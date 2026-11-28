package dev.clickn.translate.data

internal object SharePromptPolicy {
    const val PROMPT_ON_MAIN_ENTRY = 3

    data class Decision(val nextEntryCount: Int, val eligibleToShow: Boolean)

    fun onMainScreenEntry(storedEntryCount: Int, promptAlreadyShown: Boolean): Decision {
        val visits = storedEntryCount.coerceIn(0, PROMPT_ON_MAIN_ENTRY)
        if (promptAlreadyShown) return Decision(visits, false)
        val next = minOf(visits + 1, PROMPT_ON_MAIN_ENTRY)
        return Decision(next, next == PROMPT_ON_MAIN_ENTRY)
    }
}
