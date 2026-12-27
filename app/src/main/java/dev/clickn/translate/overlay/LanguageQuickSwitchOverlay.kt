package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Typeface
import android.view.Gravity
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.widget.doAfterTextChanged
import dev.clickn.translate.R
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.Language
import dev.clickn.translate.data.Languages
import dev.clickn.translate.data.RecentLanguageChoices
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.prioritizeLanguages
import dev.clickn.translate.data.translationLanguageCodesConflict
import dev.clickn.translate.data.TranslatorEngine
import dev.clickn.translate.translate.MlKitLanguagePolicy
import dev.clickn.translate.translate.RoutingTranslator

internal enum class LanguageSlot { SOURCE, TARGET }

internal object LanguageQuickSwitchOptions {
    fun supported(engine: TranslatorEngine, slot: LanguageSlot, code: String): Boolean = when (engine) {
        TranslatorEngine.GOOGLE_ML_KIT -> MlKitLanguagePolicy.isSupportedLanguageTag(code)
        TranslatorEngine.MYMEMORY -> code.isNotBlank() && !code.trim().equals(Languages.AUTO.code, true)
        TranslatorEngine.LOCAL_SAKURA -> if (slot == LanguageSlot.SOURCE) RoutingTranslator.supportsSakuraSource(code)
            else RoutingTranslator.supportsSakuraTarget(code)
        else -> slot == LanguageSlot.SOURCE || code != Languages.AUTO.code
    }

    private fun conflicts(engine: TranslatorEngine?, first: String, second: String): Boolean =
        translationLanguageCodesConflict(first, second) ||
            (engine == TranslatorEngine.GOOGLE_ML_KIT && MlKitLanguagePolicy.sameLanguage(first, second))

    /** The provider can change while a quick-switch panel remains open. */
    fun canCommit(openedFor: TranslatorEngine, current: TranslatorEngine, source: String, target: String): Boolean =
        openedFor == current && !conflicts(current, source, target) &&
            supported(current, LanguageSlot.SOURCE, source) && supported(current, LanguageSlot.TARGET, target)

    private fun allowed(slot: LanguageSlot, language: Language) = slot == LanguageSlot.SOURCE || language.code != Languages.AUTO.code

    fun ordered(slot: LanguageSlot, pinned: List<String>, currentSource: String, currentTarget: String,
        allLanguages: List<Language>, recent: List<String> = emptyList()): List<Language> {
        val favorites = buildList {
            add(if (slot == LanguageSlot.SOURCE) currentSource else currentTarget)
            addAll(pinned)
            addAll(recent)
        }
        return prioritizeLanguages(allLanguages.filter { allowed(slot, it) }, favorites)
    }

    fun filtered(context: Context, slot: LanguageSlot, query: String, pinned: List<String>,
        currentSource: String, currentTarget: String): List<Language> {
        val found = Languages.search(context, query)
        return if (query.isBlank()) ordered(slot, pinned, currentSource, currentTarget, found,
            RecentLanguageChoices.read(context, slot == LanguageSlot.SOURCE)) else found.filter { allowed(slot, it) }
    }

    fun conflictsWithOtherSlot(slot: LanguageSlot, candidateCode: String, currentSource: String, currentTarget: String,
                               engine: TranslatorEngine? = null): Boolean =
        conflicts(engine, candidateCode, if (slot == LanguageSlot.TARGET) currentSource else currentTarget)
}

internal data class QuickLanguagePair(val source: String, val target: String, val editing: LanguageSlot = LanguageSlot.SOURCE,
                                      val engine: TranslatorEngine? = null) {
    fun blocked(code: String): Boolean = (editing == LanguageSlot.TARGET && code == Languages.AUTO.code) ||
        LanguageQuickSwitchOptions.conflictsWithOtherSlot(editing, code, source, target, engine)

    fun accept(code: String): QuickLanguagePair? {
        if (blocked(code)) return null
        return when (editing) {
            LanguageSlot.SOURCE -> copy(source = code, editing = LanguageSlot.TARGET)
            LanguageSlot.TARGET -> copy(target = code)
        }
    }
}

class LanguageQuickSwitchOverlay(context: Context) {
    private val locale = AppLocalePrefs.live(context)
    private val panel = QuickSwitchPanel(locale)
    fun isShown() = panel.shown
    fun dismiss() = panel.close()

    fun show(settings: Settings, onPairChanged: (source: String, target: String) -> Unit) {
        val colors = overlayColors(settings)
        val content = panel.column()
        val (heading, close) = panel.header(content, colors.muted)
        val summary = panel.text("", colors.foreground, 18, 2, true).apply {
            setPadding(0, panel.px(6), 0, panel.px(10))
        }
        content.addView(summary)
        val selectors = panel.row()
        content.addView(selectors)
        fun slotChip() = panel.text("", colors.foreground, 14, 2, true).apply {
            setPadding(panel.px(10), panel.px(8), panel.px(10), panel.px(8))
            gravity = Gravity.CENTER
        }
        val source = slotChip()
        val target = slotChip()
        val direction = panel.text("→", colors.muted, 18).apply { gravity = Gravity.CENTER }
        selectors.addView(source, panel.flexible())
        selectors.addView(direction, LinearLayout.LayoutParams(panel.px(34), -2))
        selectors.addView(target, panel.flexible())
        // LinearLayout mirrors the chips in RTL. The arrow glyph has no automatic mirroring.
        selectors.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ ->
            val arrow = if (source.left > target.left) "←" else "→"
            if (direction.text != arrow) direction.text = arrow
        }

        val search = EditText(locale).apply {
            setSingleLine(true)
            setTextColor(colors.foreground)
            setHintTextColor(colors.muted)
            textSize = 14f
            setPadding(panel.px(12), 0, panel.px(12), 0)
            background = roundedOverlay(panelAlpha(colors.background, 0x33), panel.px(10).toFloat())
        }
        content.addView(search, LinearLayout.LayoutParams(-1, panel.px(42)).apply { topMargin = panel.px(12) })
        var pair = QuickLanguagePair(settings.sourceLang.ifBlank { Languages.AUTO.code },
            settings.targetLang.ifBlank { Languages.ZH_CN.code }, engine = settings.translatorEngine)
        fun blocked(language: Language) = pair.blocked(language.code)
        lateinit var refresh: () -> Unit
        val replace = panel.list<Language?>(content, .48f, { language ->
            if (language == null) {
                panel.text(locale.getString(R.string.lang_picker_no_match), colors.muted, 14).apply {
                    gravity = Gravity.CENTER
                    setPadding(0, panel.px(24), 0, panel.px(24))
                }
            } else {
                val enabled = !blocked(language)
                val active = language.code.equals(if (pair.editing == LanguageSlot.SOURCE) pair.source else pair.target, ignoreCase = true)
                val row = panel.choiceRow(colors, active, enabled, 9)
                val nameColor = if (!enabled) colors.muted else if (active) colors.accent else colors.foreground
                row.addView(panel.text(locale.getString(language.nameRes), nameColor, 15), panel.flexible())
                val description = if (enabled) language.code else {
                    val reason = if (pair.editing == LanguageSlot.SOURCE) R.string.lang_picker_already_target else R.string.lang_picker_already_source
                    language.code + "\n" + locale.getString(reason)
                }
                row.addView(panel.text(description, colors.muted, 12, 2).apply {
                    gravity = Gravity.END
                    maxWidth = (locale.resources.displayMetrics.widthPixels * .40f).toInt()
                    setPaddingRelative(panel.px(8), 0, 0, 0)
                    if (!enabled) {
                        background = roundedOverlay(panelAlpha(colors.muted, 0x20), panel.px(8).toFloat())
                        setPadding(panel.px(8), panel.px(3), panel.px(8), panel.px(3))
                    }
                })
                row
            }
        }, { it != null && !blocked(it) }) { language ->
            if (language != null) {
                val before = pair
                val accepted = before.accept(language.code)
                if (accepted != null) {
                    pair = accepted
                    RecentLanguageChoices.record(locale, before.editing == LanguageSlot.SOURCE, language.code)
                    onPairChanged(accepted.source, accepted.target)
                    refresh()
                }
            }
        }

        fun updateChip(view: TextView, slot: LanguageSlot, label: Int, name: String) {
            val active = pair.editing == slot
            view.text = locale.getString(R.string.language_quick_chip, locale.getString(label), name)
            view.isSelected = active
            val fill = panelAlpha(if (active) colors.accent else colors.background, if (active) 0x24 else 0x22)
            view.background = roundedOverlay(fill, panel.px(12).toFloat()).apply {
                setStroke(panel.px(1).coerceAtLeast(1), if (active) colors.accent else panelAlpha(colors.accent, 0x66))
            }
        }
        refresh = {
            val a = Languages.nameOf(locale, pair.source)
            val b = Languages.nameOf(locale, pair.target)
            summary.text = locale.getString(R.string.gallery_confirm_language, a, b)
            heading.setText(R.string.language_quick_title)
            close.contentDescription = locale.getString(R.string.word_card_dismiss)
            search.setHint(R.string.lang_picker_search_placeholder)
            updateChip(source, LanguageSlot.SOURCE, R.string.settings_source_lang, a)
            updateChip(target, LanguageSlot.TARGET, R.string.settings_target_lang, b)
            val matches = LanguageQuickSwitchOptions.filtered(locale, pair.editing, search.text.toString(), settings.pinnedLanguages, pair.source, pair.target)
                .filter { LanguageQuickSwitchOptions.supported(settings.translatorEngine, pair.editing, it.code) }
            replace(if (matches.isEmpty()) listOf(null) else matches)
        }
        source.setOnClickListener { pair = pair.copy(editing = LanguageSlot.SOURCE); refresh() }
        target.setOnClickListener { pair = pair.copy(editing = LanguageSlot.TARGET); refresh() }
        search.doAfterTextChanged { refresh() }
        refresh()
        panel.open(settings, content, bordered = true)?.let { AppLocalePrefs.observe(it, refresh) }
    }
}
