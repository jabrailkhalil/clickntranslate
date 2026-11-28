package dev.clickn.translate.data

/** Import, preferences and preset switching all apply the same manga detector and crop rules. */
object MangaOcrSettingsPolicy {
    fun normalize(settings: Settings): Settings {
        val detector = MangaOcrModelPolicy.effectiveDetectorVersion(settings.ocrEngine, settings.paddleModelVersion)
        val gap = MangaOcrAdvancedSettingsPolicy.effectiveBubbleClusterGap(settings.bubbleClusterGap)
        val padding = MangaOcrAdvancedSettingsPolicy.effectiveCropPaddingPx(settings.mangaOcrCropPaddingPx)
        val old = settings.translationPresets
        var changed: MutableList<TranslationPreset>? = null
        old.forEachIndexed { index, preset ->
            val migrated = normalize(preset)
            if (migrated !== preset) {
                val output = changed ?: old.toMutableList().also { changed = it }
                output[index] = migrated
            }
        }
        if (changed == null && detector == settings.paddleModelVersion &&
            gap == settings.bubbleClusterGap && padding == settings.mangaOcrCropPaddingPx) return settings
        return settings.copy(paddleModelVersion = detector, bubbleClusterGap = gap, mangaOcrCropPaddingPx = padding,
            translationPresets = changed ?: old)
    }

    fun normalize(preset: TranslationPreset): TranslationPreset {
        val crop = MangaOcrAdvancedSettingsPolicy.normalize(preset)
        return MangaOcrModelPolicy.normalize(crop)
    }
}
