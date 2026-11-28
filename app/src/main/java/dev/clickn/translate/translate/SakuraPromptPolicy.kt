package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationPromptContext

internal object SakuraPromptPolicy {
    const val BASIC_INSTRUCTION = "将下面的日文文本翻译成中文："
    const val GLOSSARY_HEADER = "根据以下术语表（可以为空）："
    const val GLOSSARY_INSTRUCTION = "将下面的日文文本根据对应关系和备注翻译成中文："

    private val lineBoundary = Regex("""[^\S\r\n\u0085\u2028\u2029]*[\r\n\u0085\u2028\u2029]\s*""")

    fun build(source: String, context: RuntimeTranslationPromptContext): String {
        val terms = linkedMapOf<String, String>()
        fun add(original: String, translation: String?, replace: Boolean) {
            val key = original.trim().replace(lineBoundary, " ")
            val value = translation?.trim()?.replace(lineBoundary, " ").orEmpty()
            if (key.isNotEmpty() && value.isNotEmpty() && (replace || key !in terms)) terms[key] = value
        }
        for (term in context.glossary) add(term.source, term.target, true)
        for (turn in context.previousFrame) add(turn.source, turn.translation, false)
        if (terms.isEmpty()) return BASIC_INSTRUCTION + source
        return buildString {
            appendLine(GLOSSARY_HEADER)
            for ((key, value) in terms) append(key).append("->").appendLine(value)
            append(GLOSSARY_INSTRUCTION).append(source)
        }
    }
}
