package dev.clickn.translate.data

/** The source text carried here belongs to a single translation request. */
data class RuntimeTranslationPromptContext(
    val currentApplication: String? = null,
    val glossary: List<RuntimeGlossaryTerm> = emptyList(),
    val currentPage: List<String> = emptyList(),
    val previousFrame: List<RuntimeDialogueTurn> = emptyList(),
) {
    override fun toString() = "PromptContext(application=${currentApplication != null}, terms=${glossary.size}, " +
        "lines=${currentPage.size}, previousTurns=${previousFrame.size})"
}

data class RuntimeGlossaryTerm(val source: String, val target: String) {
    override fun toString() = "RuntimeGlossaryTerm(<redacted>)"
}

data class RuntimeDialogueTurn(val source: String, val translation: String? = null) {
    override fun toString() = "RuntimeDialogueTurn(translated=${translation != null})"
}
