package dev.clickn.translate.data

internal data class ResolvedTranslationOutputSettings(
    val followRecognition: Boolean,
    val layout: TranslationOutputLayout,
    val direction: TranslationOutputDirection,
)

internal fun resolveTranslationOutputSettings(
    storedFollowRecognition: Boolean?,
    layout: TranslationOutputLayout,
    direction: TranslationOutputDirection,
): ResolvedTranslationOutputSettings {
    val vertical = layout == TranslationOutputLayout.VERTICAL
    val manualDirection = when (direction) {
        TranslationOutputDirection.FOLLOW_RECOGNITION ->
            if (vertical) TranslationOutputDirection.RIGHT_TO_LEFT else TranslationOutputDirection.LEFT_TO_RIGHT
        else -> direction
    }
    return ResolvedTranslationOutputSettings(
        followRecognition = storedFollowRecognition ?: true,
        layout = if (vertical) TranslationOutputLayout.VERTICAL else TranslationOutputLayout.HORIZONTAL,
        direction = manualDirection,
    )
}
