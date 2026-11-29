package dev.clickn.translate.overlay

import android.content.Context
import android.widget.LinearLayout
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.OcrEngineCatalog
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.data.visibleTranslationPresets
import dev.clickn.translate.tts.ttsPresetSummaryLabelRes
import dev.clickn.translate.ui.translatorEngineLabelRes
import java.util.Locale

class PresetQuickSwitchOverlay(context: Context) {
    private val locale = AppLocalePrefs.live(context)
    private val panel = QuickSwitchPanel(locale)
    fun isShown() = panel.shown
    fun dismiss() = panel.close()

    fun show(settings: Settings, onPresetSelected: (TranslationPreset) -> Unit) {
        val colors = overlayColors(settings)
        val body = panel.column()
        val (title, close) = panel.header(body, colors.muted)
        val update = panel.list<TranslationPreset>(body, .52f, { preset ->
            val selected = preset.id == settings.activeTranslationPresetId
            val name = if (preset.id == TranslationPresetCatalog.BUILTIN_MANGA_JA_ZH)
                locale.getString(R.string.settings_translation_preset_builtin_manga) else preset.name
            val labels = panel.column()
            labels.addView(panel.text(name, if (selected) colors.accent else colors.foreground, 15, bold = true))
            val overview = locale.getString(R.string.preset_quick_summary_format,
                locale.getString(OcrEngineCatalog.option(preset.ocrEngine).labelRes), provider(preset),
                Languages.nameOf(locale, preset.sourceLang), Languages.nameOf(locale, preset.targetLang),
                locale.getString(ttsPresetSummaryLabelRes(preset.ttsEnabled, preset.ttsProvider)))
            labels.addView(panel.text(overview, colors.muted, 12, 4))
            panel.choiceRow(colors, selected, true, 10).apply { addView(labels, panel.flexible()) }
        }) { preset -> onPresetSelected(preset); dismiss() }
        fun refresh() {
            title.setText(R.string.preset_quick_title)
            close.contentDescription = locale.getString(R.string.word_card_dismiss)
            update(visibleTranslationPresets(TranslationPresetCatalog.all(settings.translationPresets), settings.targetLang,
                settings.activeTranslationPresetId, locale.resources.configuration.locales[0]))
        }
        refresh()
        val view = panel.open(settings, body, bordered = false) ?: return
        AppLocalePrefs.observe(view, ::refresh)
    }

    private fun provider(preset: TranslationPreset): String {
        val kind = preset.translatorEngine
        if (kind == TranslatorEngine.OPENAI && preset.model.isNotBlank()) return preset.model
        if (kind == TranslatorEngine.ANTHROPIC && preset.anthropicModel.isNotBlank()) return preset.anthropicModel
        val label = if (kind == TranslatorEngine.GOOGLE_ML_KIT) {
            when (Locale.forLanguageTag(preset.sourceLang).language) {
                "en" -> R.string.settings_on_device_translation_english
                "zh" -> R.string.settings_ocr_chip_chinese
                "ko" -> R.string.settings_ocr_chip_korean
                "ja" -> R.string.settings_ocr_chip_japanese
                else -> R.string.settings_translator_group_on_device
            }
        } else translatorEngineLabelRes(kind)
        return locale.getString(label)
    }
}
