package dev.clickn.translate.data

/** Migrate the retired OCR controls whenever a saved configuration enters the app. */
object MangaOcrAdvancedSettingsPolicy {
    const val BUBBLE_CLUSTER_GAP = 0
    const val CROP_PADDING_PX = 0

    @Suppress("UNUSED_PARAMETER")
    fun effectiveBubbleClusterGap(storedValue: Int) = BUBBLE_CLUSTER_GAP

    @Suppress("UNUSED_PARAMETER")
    fun effectiveCropPaddingPx(storedValue: Int) = CROP_PADDING_PX

    private fun legacy(gap: Int, padding: Int) = gap != BUBBLE_CLUSTER_GAP || padding != CROP_PADDING_PX

    fun normalize(settings: Settings): Settings {
        val presets = settings.translationPresets
        val needsPresets = presets.any { legacy(it.bubbleClusterGap, it.mangaOcrCropPaddingPx) }
        if (!needsPresets && !legacy(settings.bubbleClusterGap, settings.mangaOcrCropPaddingPx)) return settings
        return settings.copy(bubbleClusterGap = BUBBLE_CLUSTER_GAP, mangaOcrCropPaddingPx = CROP_PADDING_PX,
            translationPresets = if (needsPresets) presets.map(::normalize) else presets)
    }

    fun normalize(preset: TranslationPreset): TranslationPreset = with(preset) {
        if (legacy(bubbleClusterGap, mangaOcrCropPaddingPx)) {
            TranslationPresetCatalog.fromSettings(id, name, shortName, applyPayloadTo(Settings()))
        } else preset
    }
}
