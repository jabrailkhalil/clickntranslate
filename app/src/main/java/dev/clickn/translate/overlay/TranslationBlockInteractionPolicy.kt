package dev.clickn.translate.overlay

import dev.clickn.translate.data.TranslationBlockInteractionMode

internal data class TranslationBlockInteractionPlan(
    val enableNativeTextSelection: Boolean,
    val enableSelectedTextSpeech: Boolean,
    val openCopyPanelOnBlockTap: Boolean,
    val windowFocusable: Boolean,
    val useDecorViewActionModeHost: Boolean,
)

private val selectInPlace = TranslationBlockInteractionPlan(enableNativeTextSelection = true,
    enableSelectedTextSpeech = true, openCopyPanelOnBlockTap = false, windowFocusable = true,
    useDecorViewActionModeHost = true)
private val openPanel = TranslationBlockInteractionPlan(enableNativeTextSelection = false,
    enableSelectedTextSpeech = false, openCopyPanelOnBlockTap = true, windowFocusable = false,
    useDecorViewActionModeHost = false)

internal fun translationBlockInteractionPlan(mode: TranslationBlockInteractionMode): TranslationBlockInteractionPlan =
    when (mode) {
        TranslationBlockInteractionMode.COPY_BUTTON -> selectInPlace
        TranslationBlockInteractionMode.OPEN_COPY_PANEL -> openPanel
    }

internal fun isTranslationBlockTextActionable(text: String?): Boolean = when (text?.trim()) {
    null, "", "...", "…" -> false
    else -> true
}

internal fun canSelectFloatingWindowText(locked: Boolean, text: String?) = !locked && isTranslationBlockTextActionable(text)
internal fun floatingWindowNeedsKeyFocus(locked: Boolean, selectionActive: Boolean) = selectionActive && !locked
