package dev.clickn.translate.translate

import dev.clickn.translate.data.RuntimeTranslationPromptContext
import dev.clickn.translate.data.defaultTranslationTarget
import java.util.Locale

internal object HyMt2PromptPolicy {
    private const val BACKGROUND = "[Background Information]\n"
    private const val INPUT = "[Source Text]\n"
    private val lineBreaks = Regex("[\\r\\n]+")
    private val multipleSpaces = Regex("\\s{2,}")
    private fun inline(value: String) = multipleSpaces.replace(lineBreaks.replace(value.trim(), " "), " ")

    fun normalizeTargetLang(targetLang: String): String {
        val tag = targetLang.trim()
        return if (tag.isEmpty() || tag.equals("auto", true)) defaultTranslationTarget() else tag.replace('_', '-')
    }

    fun targetLanguageName(targetLang: String): String {
        val tag = normalizeTargetLang(targetLang)
        val locale = Locale.forLanguageTag(tag)
        // Match the wording of the model's translation protocol on all Android ICU versions.
        return when {
            ChineseScriptNormalizer.targetScriptFor(tag) == ChineseScriptNormalizer.TargetScript.TRADITIONAL -> "Traditional Chinese"
            locale.language == "zh" -> "Chinese"
            locale.language == "tl" || locale.language == "fil" -> "Filipino"
            locale.language == "yue" -> "Cantonese"
            locale.language == "ug" -> "Uyghur"
            locale.language == "my" -> "Burmese"
            locale.language == "bn" -> "Bengali"
            else -> locale.getDisplayLanguage(Locale.ENGLISH).takeIf { it.isNotBlank() && !it.equals("und", true) } ?: tag
        }
    }

    fun build(source: String, targetLang: String, context: RuntimeTranslationPromptContext) =
        render(source, targetLang, context, includeBackground = true)

    fun buildWithoutBackground(source: String, targetLang: String, context: RuntimeTranslationPromptContext) =
        render(source, targetLang, context, includeBackground = false)

    fun isBackgroundPrompt(prompt: String) = prompt.contains(BACKGROUND) && prompt.contains(INPUT)

    private fun render(source: String, targetLang: String, context: RuntimeTranslationPromptContext, includeBackground: Boolean): String {
        val language = targetLanguageName(targetLang)
        val sections = if (includeBackground) contextSections(source.trim(), context) else emptyList()
        return buildString {
            var firstTerm = true
            for (term in context.glossary) {
                val from = inline(term.source)
                val to = inline(term.target)
                if (from.isEmpty() || to.isEmpty()) continue
                if (firstTerm) append("Reference the following translations:\n") else append('\n')
                append(from).append(" translates to ").append(to)
                firstTerm = false
            }
            if (!firstTerm) append("\n\n")
            if (sections.isEmpty()) {
                val instruction = if (firstTerm) "should only" else "must ONLY"
                append("Translate the following text into $language. Note that you $instruction output the translated result without any additional explanation:\n")
            } else {
                append(BACKGROUND)
                sections.joinTo(this, "\n\n")
                append("\nPlease translate the following text into $language, taking the provided background information into consideration.\n")
                append(INPUT)
            }
            append(source)
        }
    }

    private fun contextSections(active: String, context: RuntimeTranslationPromptContext): List<String> = buildList {
        val app = context.currentApplication?.let(::inline)
        if (!app.isNullOrEmpty()) add("Current application: $app")
        val history = buildList {
            for (turn in context.previousFrame) {
                val from = turn.source.trim()
                if (from.isEmpty()) continue
                val to = turn.translation?.trim()
                add(if (to.isNullOrEmpty()) "Source: $from" else "Source: $from\nTranslation: $to")
            }
        }
        if (history.isNotEmpty()) add(history.joinToString("\n\n", prefix = "Previous dialogue:\n"))
        val other = context.currentPage.map(String::trim).filter(String::isNotEmpty).toMutableList()
        other.remove(active) // One occurrence is the selection; identical neighbouring rows are meaningful.
        if (other.isNotEmpty()) add(other.joinToString("\n", prefix = "Other text on the current page:\n"))
    }
}
