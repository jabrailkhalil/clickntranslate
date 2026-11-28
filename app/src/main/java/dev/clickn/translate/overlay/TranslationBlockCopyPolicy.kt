package dev.clickn.translate.overlay

internal data class TranslationBlockCopyTextSpec(val textSizeSp: Float, val applyTranslationDisplayStyle: Boolean)

internal enum class TranslationBlockCopyTextRole(useDisplayStyle: Boolean) {
    SOURCE(false),
    TRANSLATION(true);

    internal val spec = TranslationBlockCopyTextSpec(16f, useDisplayStyle)
}

internal fun translationBlockCopyTextSpec(role: TranslationBlockCopyTextRole): TranslationBlockCopyTextSpec = role.spec
