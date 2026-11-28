package dev.clickn.translate.trigger

internal inline fun readNonPasswordInputText(password: Boolean, readText: () -> String): String {
    if (password) return ""
    return readText()
}

data class FocusedInputDescriptor(
    val packageName: String, val windowId: Int, val viewId: String?, val className: String?,
    val left: Int, val top: Int, val right: Int, val bottom: Int, val text: String,
    val focused: Boolean, val editable: Boolean, val supportsSetText: Boolean, val password: Boolean,
)

enum class FocusedInputEligibility { ELIGIBLE, NOT_FOCUSED, PASSWORD, NOT_EDITABLE, EMPTY }

object FocusedInputPolicy {
    fun eligibility(candidate: FocusedInputDescriptor): FocusedInputEligibility {
        with(candidate) {
            if (!focused) return FocusedInputEligibility.NOT_FOCUSED
            if (password) return FocusedInputEligibility.PASSWORD
            if (editable || supportsSetText) return if (text.isBlank()) FocusedInputEligibility.EMPTY else FocusedInputEligibility.ELIGIBLE
        }
        return FocusedInputEligibility.NOT_EDITABLE
    }

    private fun sameField(original: FocusedInputDescriptor, current: FocusedInputDescriptor, allowHeightChange: Boolean): Boolean {
        if (original.windowId != current.windowId || original.packageName != current.packageName) return false
        if (!original.viewId.isNullOrBlank() || !current.viewId.isNullOrBlank()) return original.viewId == current.viewId
        return original.className == current.className && original.left == current.left && original.top == current.top &&
            original.right == current.right && (allowHeightChange || original.bottom == current.bottom)
    }

    fun sameTarget(original: FocusedInputDescriptor, current: FocusedInputDescriptor): Boolean =
        sameField(original, current, allowHeightChange = false)

    fun unchanged(original: FocusedInputDescriptor, current: FocusedInputDescriptor): Boolean =
        original.text == current.text && sameTarget(original, current)

    fun replacementMatches(original: FocusedInputDescriptor, current: FocusedInputDescriptor, expected: String): Boolean =
        current.focused && !current.password && current.text == expected && sameField(original, current, allowHeightChange = true)
}
