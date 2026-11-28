package dev.clickn.translate.overlay

internal object OverlayAccessibilityLabels {
    private fun describe(vararg fragments: String): String = buildString {
        for (fragment in fragments) {
            val content = fragment.trim()
            if (content.isEmpty()) continue
            if (isNotEmpty()) append(". ")
            append(content)
        }
    }

    fun actionWithState(action: String, state: String, hint: String) = describe(action, state, hint)

    fun option(title: String, detail: String, selected: Boolean, selectedLabel: String, actionHint: String) =
        describe(title, detail, if (selected) selectedLabel else actionHint)

    fun slot(label: String, value: String, selected: Boolean, selectedLabel: String, actionHint: String): String {
        val entry = listOf(label, value).map(String::trim).filter(String::isNotEmpty).joinToString(": ")
        return describe(entry, if (selected) selectedLabel else actionHint)
    }

    fun regionPicker(title: String, width: Int?, height: Int?, drawingHint: String, adjustingHint: String): String =
        if (width == null || height == null) describe(title, drawingHint)
        else describe(title, "$width x $height", adjustingHint)
}
