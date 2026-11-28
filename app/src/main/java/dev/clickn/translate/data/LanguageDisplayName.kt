package dev.clickn.translate.data

import java.util.Locale

internal fun languageDisplayName(tag: String, displayLocale: Locale = Locale.getDefault()): String {
    val parsed = Locale.forLanguageTag(tag.trim().replace('_', '-'))
    return when {
        parsed.language.isEmpty() -> tag
        else -> parsed.getDisplayName(displayLocale).ifBlank { tag }
    }
}
