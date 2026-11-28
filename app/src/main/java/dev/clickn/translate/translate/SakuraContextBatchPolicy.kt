package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationPromptContext
import dev.clickn.translate.data.TranslationContextMode

internal object SakuraBatchPromptScopePolicy {
    fun resolve(mode: TranslationContextMode): BatchPromptScope =
        if (mode == TranslationContextMode.FAST_PER_SEGMENT) BatchPromptScope.ISOLATED_ITEMS else BatchPromptScope.SHARED_PAGE

    fun promptContext(mode: TranslationContextMode, context: RuntimeTranslationPromptContext): RuntimeTranslationPromptContext =
        if (resolve(mode) == BatchPromptScope.ISOLATED_ITEMS) {
            context.copy(currentPage = emptyList(), previousFrame = emptyList())
        } else context
}

internal data class SakuraContextBatchPlan(val sourceLines: List<String>, val joinedSource: String)
internal data class SakuraContextGroup(val startIndex: Int, val sourceLines: List<String>) {
    val joinedSource: String get() = sourceLines.joinToString("\n")
}

internal object SakuraContextBatchPolicy {
    private fun normalizedLines(sources: List<String>): List<String>? =
        sources.map { source ->
            val line = source.lineSequence().joinToString(" ").trim()
            if (line.isEmpty()) return null
            line
        }

    fun plan(sources: List<String>): SakuraContextBatchPlan? {
        if (sources.size < 2) return null
        val lines = normalizedLines(sources) ?: return null
        return SakuraContextBatchPlan(lines, lines.joinToString("\n"))
    }

    fun parse(output: String?, expectedCount: Int): List<String>? {
        if (expectedCount <= 0 || output.isNullOrBlank()) return null
        val lines = mutableListOf<String>()
        for (line in output.trim().lineSequence()) {
            if (lines.size == expectedCount || line.isBlank()) return null
            lines += line.trim()
        }
        return lines.takeIf { it.size == expectedCount }
    }

    fun groups(
        sources: List<String>,
        maxPromptTokens: Int,
        promptTokenCount: (String) -> Int,
    ): List<SakuraContextGroup>? {
        require(maxPromptTokens > 0)
        val lines = normalizedLines(sources) ?: return null
        if (lines.isEmpty()) return emptyList()

        val result = mutableListOf<SakuraContextGroup>()
        val prompt = StringBuilder(lines.first())
        var start = 0
        for (index in 1 until lines.size) {
            prompt.append('\n').append(lines[index])
            if (promptTokenCount(prompt.toString()) > maxPromptTokens) {
                result += SakuraContextGroup(start, lines.subList(start, index))
                start = index
                prompt.setLength(0)
                prompt.append(lines[index])
            }
        }
        result += SakuraContextGroup(start, lines.subList(start, lines.size))
        return result
    }
}
