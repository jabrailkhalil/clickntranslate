package dev.clickn.translate.translate

import dev.clickn.translate.llm.LlamaMultiSequence
import java.text.Normalizer

internal object HyMt2OutputPolicy {
    enum class Reason {
        MULTI_SECTION_ECHO, BACKGROUND_HEADER_ECHO, SOURCE_HEADER_ECHO, TRANSLATION_INSTRUCTION_ECHO,
        MULTI_ITEM_OUTPUT, UNEXPECTED_ITEM_PREFIX, PUNCTUATION_SOURCE_EXPANSION, SHORT_SOURCE_CONTEXT_EXPANSION,
        NATIVE_LINE_LIMIT,
    }

    sealed interface Decision {
        data object Accept : Decision
        data class Reject(val reason: Reason) : Decision
    }

    private val numberedOrBullet = Regex("""^(?:\d{1,3}[.)、:．：]|[-*•])\s+""")
    private val removableMarker = Regex("""^(?:[0-9０-９]{1,3}[.)）、．:：]|[-*•])\s+""")
    private val contextLabel = label("background\\s+information", "背景信息|背景资料|上下文信息")
    private val sourceLabel = label("source\\s+text", "待翻译文本|原文文本|源文本")
    private val instructions = listOf(
        """please\s+translate\s+the\s+following\s+text\s+into.{1,80}taking\s+the\s+provided\s+background\s+information\s+into\s+consideration""",
        """translate\s+the\s+following\s+text\s+into.{1,80}note\s+that\s+you\s+(?:should|must)\s+only\s+output\s+the\s+translated\s+result""",
        """请结合背景信息将以下文本翻译为.{1,30}""",
        """将以下文本翻译[为成].{1,30}[，,。.]?\s*注意.{0,20}只(?:需要|需)输出翻译后的结果""",
    ).joinToString("|").toRegex(setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))

    private fun label(english: String, chinese: String) =
        Regex("""\[\s*$english\s*]|[\[【〖]\s*(?:$chinese)\s*[\]】〗]""", RegexOption.IGNORE_CASE)

    private fun canonical(text: String): String = Normalizer.normalize(text, Normalizer.Form.NFKC)
    private fun rows(text: String) = text.lineSequence().map(String::trim).filter(String::isNotEmpty)

    fun normalizeHarmlessSingleItemPrefix(source: String, output: String, requestHadBackground: Boolean): String {
        if (!requestHadBackground) return output
        val line = rows(output).singleOrNull() ?: return output
        val prefix = removableMarker.find(line) ?: return output
        if (rows(canonical(source)).any(numberedOrBullet::containsMatchIn)) return output
        val candidate = line.substring(prefix.range.last + 1).trim()
        return if (candidate.isNotEmpty() && inspect(source, candidate, true) == Decision.Accept) candidate else output
    }

    fun inspect(source: String, output: String, requestHadBackground: Boolean): Decision {
        if (output.isBlank()) return Decision.Accept
        val sentinel = LlamaMultiSequence.LINE_LIMIT_SENTINEL
        if (sentinel in output && sentinel !in source) return Decision.Reject(Reason.NATIVE_LINE_LIMIT)
        val input = canonical(source)
        val result = canonical(output)
        val hasContext = contextLabel.containsMatchIn(result)
        val hasSource = sourceLabel.containsMatchIn(result)
        val newContext = hasContext && !contextLabel.containsMatchIn(input)
        val newSource = hasSource && !sourceLabel.containsMatchIn(input)
        val issue = when {
            requestHadBackground && hasSource && hasContext && (newSource || newContext) -> Reason.MULTI_SECTION_ECHO
            newContext -> Reason.BACKGROUND_HEADER_ECHO
            newSource -> Reason.SOURCE_HEADER_ECHO
            instructions.containsMatchIn(result) && !instructions.containsMatchIn(input) -> Reason.TRANSLATION_INSTRUCTION_ECHO
            requestHadBackground -> contextExpansion(input, result)
            else -> null
        }
        return issue?.let(Decision::Reject) ?: Decision.Accept
    }

    private fun contextExpansion(input: String, result: String): Reason? {
        val from = rows(input).toList()
        val to = rows(result).toList()
        val additions = to.count(numberedOrBullet::containsMatchIn)
        val existing = if (additions == 0) 0 else from.count(numberedOrBullet::containsMatchIn)
        if ((additions >= 2 && additions > existing) || (from.size == 1 && to.size >= 3)) return Reason.MULTI_ITEM_OUTPUT
        if (additions == 1 && existing == 0 && numberedOrBullet.containsMatchIn(to.first())) return Reason.UNEXPECTED_ITEM_PREFIX
        if (input.isNotBlank() && input.codePoints().noneMatch(Character::isLetterOrDigit) &&
            result.codePoints().anyMatch(Character::isLetterOrDigit)
        ) return Reason.PUNCTUATION_SOURCE_EXPANSION
        val n = input.codePointCount(0, input.length)
        return if (n in 1..2 && result.codePointCount(0, result.length) > 8 * (n + 1)) {
            Reason.SHORT_SOURCE_CONTEXT_EXPANSION
        } else null
    }
}
