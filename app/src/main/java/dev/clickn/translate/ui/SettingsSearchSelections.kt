package dev.clickn.translate.ui

import dev.clickn.translate.R
import dev.clickn.translate.data.LlmMirrorChoice
import dev.clickn.translate.data.LoopTextRegionMode
import dev.clickn.translate.data.LoopTriggerMode
import dev.clickn.translate.data.OverlayPlacement
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationOutputDirection
import dev.clickn.translate.data.TranslationOutputLayout
import dev.clickn.translate.data.manualOverlayLayoutControlsEnabled
import dev.clickn.translate.data.resolveTranslationOutputSettings

/** Show the value from the active form and keep its technical code available for lookup. */
internal data class SettingsSearchSelection(val label: String, val code: String)

internal fun OverlayTheme.labelRes(): Int = when (this) {
    OverlayTheme.CLASSIC_DARK -> R.string.settings_theme_classic_dark
    OverlayTheme.AMBER_GOLD -> R.string.settings_theme_amber_gold
    OverlayTheme.PAPER_LIGHT -> R.string.settings_theme_paper_light
    OverlayTheme.FROST_GLASS -> R.string.settings_theme_frost_glass
    OverlayTheme.CUSTOM -> R.string.settings_theme_custom
}

internal fun LlmMirrorChoice.labelRes(): Int = when (this) {
    LlmMirrorChoice.HF_OFFICIAL -> R.string.llm_mirror_hf_official
    LlmMirrorChoice.HF_MIRROR -> R.string.llm_mirror_hf_mirror
    LlmMirrorChoice.CUSTOM -> R.string.llm_mirror_custom
}

internal fun Settings.searchSelections(
    text: (Int) -> String, languageName: (String) -> String,
): Map<Int, SettingsSearchSelection> {
    fun Enum<*>.selection(label: Int) = SettingsSearchSelection(text(label), name)
    val placement = if (manualOverlayLayoutControlsEnabled(overlayStyleMode, renderMode)) {
        overlayPlacement
    } else OverlayPlacement.OVERLAP
    val output = resolveTranslationOutputSettings(
        translationOutputFollowRecognition, translationOutputLayout, translationOutputDirection,
    )
    val layout = if (output.followRecognition) {
        SettingsSearchSelection(text(R.string.settings_translation_output_follow),
            TranslationOutputLayout.FOLLOW_RECOGNITION.name)
    } else {
        val orientation = if (output.layout == TranslationOutputLayout.VERTICAL) {
            R.string.settings_translation_output_vertical
        } else R.string.settings_translation_output_horizontal
        val order = if (output.direction == TranslationOutputDirection.RIGHT_TO_LEFT) {
            R.string.settings_translation_output_rtl
        } else R.string.settings_translation_output_ltr
        SettingsSearchSelection("${text(orientation)} · ${text(order)}", "${output.layout.name} ${output.direction.name}")
    }
    return mapOf(
        R.string.settings_search_item_translator_engine to translatorEngine.selection(translatorEngineLabelRes(translatorEngine)),
        R.string.settings_search_item_source_lang to SettingsSearchSelection(languageName(sourceLang), sourceLang),
        R.string.settings_search_item_target_lang to SettingsSearchSelection(languageName(targetLang), targetLang),
        R.string.settings_search_item_ocr_switch to ocrEngine.selection(ocrEngineLabelRes(ocrEngine)),
        R.string.settings_translation_output_layout_label to layout,
        R.string.settings_search_item_overlay_theme to overlayTheme.selection(overlayTheme.labelRes()),
        R.string.settings_search_item_llm_mirror to localLlmMirror.selection(localLlmMirror.labelRes()),
        R.string.settings_search_item_render_mode to renderMode.selection(when (renderMode) {
            RenderMode.BLOCKS -> R.string.settings_render_blocks_chip
            RenderMode.FLOATING_WINDOW -> R.string.settings_render_floating_window_chip
        }),
        R.string.settings_search_item_placement to placement.selection(when (placement) {
            OverlayPlacement.BELOW -> R.string.settings_placement_below_chip
            OverlayPlacement.OVERLAP -> R.string.settings_placement_overlap_chip
            OverlayPlacement.ABOVE -> R.string.settings_placement_above_chip
        }),
        R.string.settings_search_item_loop_trigger_mode to loopTriggerMode.selection(when (loopTriggerMode) {
            LoopTriggerMode.FIXED_INTERVAL -> R.string.settings_loop_trigger_fixed
            LoopTriggerMode.WAIT_FOR_TEXT_COMPLETE -> R.string.settings_loop_trigger_smart
            LoopTriggerMode.SETTLED_PAGE -> R.string.settings_loop_trigger_settled
        }),
        R.string.settings_search_item_loop_region to loopTextRegionMode.selection(when (loopTextRegionMode) {
            LoopTextRegionMode.AUTO -> R.string.settings_loop_text_region_auto
            LoopTextRegionMode.LOWER_SCREEN_FIRST -> R.string.settings_loop_text_region_lower
            LoopTextRegionMode.ANYWHERE -> R.string.settings_loop_text_region_anywhere
        }),
    )
}
