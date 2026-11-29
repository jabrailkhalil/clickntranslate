package dev.clickn.translate.overlay

import android.app.Dialog
import android.content.Context
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.Window
import android.view.WindowManager
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import dev.clickn.translate.R
import dev.clickn.translate.translate.TranslationMemoryScope
import timber.log.Timber

data class TranslationCorrectionRequest(val observedSource: String, val translation: String)
data class TranslationCorrectionGlossaryDraft(val sourceTerm: String, val targetTerm: String)
data class TranslationCorrectionDraft(
    val observedSource: String, val correctedSource: String, val correctedTranslation: String,
    val rememberTranslation: Boolean, val glossary: TranslationCorrectionGlossaryDraft?,
)

internal fun buildTranslationCorrectionGlossaryDraft(enabled: Boolean, sourceTerm: String, targetTerm: String): TranslationCorrectionGlossaryDraft? {
    if (!enabled) return null
    val pair = TranslationCorrectionGlossaryDraft(sourceTerm.trim(), targetTerm.trim())
    require(pair.sourceTerm.isNotEmpty()) { "Glossary source term is empty." }
    require(pair.targetTerm.isNotEmpty()) { "Glossary target term is empty." }
    return pair
}

internal fun isTranslationCorrectionActionAvailable(isFinal: Boolean, source: String?, translation: String?) =
    !source.isNullOrBlank() && isFinal && isTranslationBlockTextActionable(translation)

internal enum class CorrectionInput(val error: Int) {
    SOURCE(R.string.translation_correction_source_required), TRANSLATION(R.string.translation_correction_translation_required),
    TERM(R.string.translation_correction_glossary_source_required), MEANING(R.string.translation_correction_glossary_target_required),
}
internal fun missingCorrectionInput(source: String, translation: String, glossary: Boolean, term: String, meaning: String): CorrectionInput? =
    when {
        source.isBlank() -> CorrectionInput.SOURCE
        translation.isBlank() -> CorrectionInput.TRANSLATION
        glossary && term.isBlank() -> CorrectionInput.TERM
        glossary && meaning.isBlank() -> CorrectionInput.MEANING
        else -> null
    }

class TranslationCorrectionOverlay(private val context: Context) {
    private var current: Dialog? = null
    fun isShown() = current?.isShowing == true
    fun dismiss() {
        val held = current
        current = null
        try { held?.dismiss() } catch (closed: RuntimeException) { Timber.i(closed) }
    }

    @Suppress("DEPRECATION")
    fun show(request: TranslationCorrectionRequest, scope: TranslationMemoryScope?, onSave: (TranslationCorrectionDraft) -> Unit) {
        dismiss()
        val dark = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
        val colors = FloatingMenuTourPalette.colors(dark)
        val unit = context.resources.displayMetrics.density
        fun px(dp: Int) = (unit * dp).toInt()
        fun text(label: Int, color: Int, size: Int) = TextView(context).apply { setText(label); setTextColor(color); textSize = size.toFloat() }
        fun column() = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        fun add(parent: LinearLayout, view: View, gap: Int = 0) {
            parent.addView(view, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(gap) })
        }
        fun field(hint: Int, initial: String = "", single: Boolean = false) = EditText(context).apply {
            setHint(hint)
            setText(initial)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or if (single) 0 else InputType.TYPE_TEXT_FLAG_MULTI_LINE
            if (single) setSingleLine(true)
            minLines = if (single) 1 else 2
            maxLines = if (single) 1 else 6
            textSize = 15f
            setTextColor(colors.text)
            setHintTextColor(colors.secondaryText)
            backgroundTintList = ColorStateList.valueOf(colors.border)
            setPadding(px(12), px(8), px(12), px(8))
        }
        fun check(label: String, checked: Boolean) = CheckBox(context).apply {
            text = label
            isChecked = checked
            setTextColor(colors.text)
            textSize = 14f
            buttonTintList = ColorStateList.valueOf(colors.accent)
        }
        fun note(id: Int) = text(id, colors.secondaryText, 13).apply { setPaddingRelative(px(32), 0, 0, px(4)) }
        fun button(label: Int, foreground: Int, brush: Int, edge: Int) = text(label, foreground, 14).apply {
            gravity = Gravity.CENTER
            setPadding(px(14), px(9), px(14), px(9))
            background = roundedOverlay(brush, 6 * unit).apply { setStroke(px(1).coerceAtLeast(1), edge) }
        }

        val source = field(R.string.translation_correction_source_hint, request.observedSource)
        val output = field(R.string.translation_correction_translation_hint, request.translation)
        val term = field(R.string.translation_correction_glossary_source_hint, single = true)
        val meaning = field(R.string.translation_correction_glossary_target_hint, single = true)
        val remember = check(context.getString(R.string.translation_correction_remember), checked = true)
        val app = scope?.takeIf { it.packageName.isNotBlank() }
        val glossaryLabel = if (app == null) context.getString(R.string.translation_correction_glossary_global)
            else context.getString(R.string.translation_correction_glossary_format, app.appLabel)
        val glossary = check(glossaryLabel, checked = false)
        val glossaryFields = column().apply {
            setPaddingRelative(px(32), 0, 0, px(4))
            add(this, term)
            add(this, meaning, 8)
            visibility = View.GONE
        }
        glossary.setOnCheckedChangeListener { _, checked ->
            if (checked && term.text.isNullOrBlank()) term.setText(source.text.toString().trim())
            if (checked && meaning.text.isNullOrBlank()) meaning.setText(output.text.toString().trim())
            glossaryFields.visibility = if (checked) View.VISIBLE else View.GONE
        }

        val fields = column().apply {
            add(this, source)
            add(this, output, 12)
            add(this, remember, 12)
            add(this, note(R.string.translation_correction_remember_summary))
            add(this, glossary)
            add(this, note(R.string.translation_correction_glossary_summary))
            add(this, glossaryFields)
        }
        val scroll = ScrollView(context).apply { addView(fields) }
        val cancel = button(R.string.translation_correction_cancel, colors.text, Color.TRANSPARENT, colors.border)
        cancel.setOnClickListener { dismiss() }
        val save = button(R.string.translation_correction_save, colors.actionText, colors.accent, colors.accent)
        save.setOnClickListener {
            val original = source.text.toString().trim()
            val translated = output.text.toString().trim()
            val sourceTerm = term.text.toString()
            val targetTerm = meaning.text.toString()
            val missing = missingCorrectionInput(original, translated, glossary.isChecked, sourceTerm, targetTerm)
            if (missing != null) {
                val invalid = when (missing) {
                    CorrectionInput.SOURCE -> source
                    CorrectionInput.TRANSLATION -> output
                    CorrectionInput.TERM -> term
                    CorrectionInput.MEANING -> meaning
                }
                invalid.error = context.getString(missing.error)
                invalid.requestFocus()
            } else {
                onSave(TranslationCorrectionDraft(request.observedSource, original, translated,
                    rememberTranslation = remember.isChecked,
                    glossary = buildTranslationCorrectionGlossaryDraft(glossary.isChecked, sourceTerm, targetTerm)))
                dismiss()
            }
        }
        val actions = LinearLayout(context).apply {
            gravity = Gravity.END
            setPadding(px(12), px(12), px(12), px(12))
            addView(cancel)
            addView(save, LinearLayout.LayoutParams(-2, -2).apply { marginStart = px(8) })
        }
        val panel = object : LinearLayout(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val width = minOf(px(560), MeasureSpec.getSize(widthMeasureSpec)).coerceAtLeast(1)
                val height = minOf(px(640), (MeasureSpec.getSize(heightMeasureSpec) * .85f).toInt()).coerceAtLeast(1)
                super.onMeasure(MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(height, MeasureSpec.AT_MOST))
            }
        }.apply {
            orientation = LinearLayout.VERTICAL
            isClickable = true
            elevation = 8 * unit
            background = roundedOverlay(colors.surface, 8 * unit).apply { setStroke(px(1).coerceAtLeast(1), colors.border) }
            add(this, text(R.string.translation_correction_title, colors.text, 21).apply {
                setTypeface(typeface, Typeface.BOLD)
                setPadding(px(24), px(24), px(24), px(16))
            })
            addView(scroll, LinearLayout.LayoutParams(-1, -2, 1f).apply { leftMargin = px(24); rightMargin = px(24) })
            add(this, actions)
        }
        val backdrop = FrameLayout(context).apply {
            setPadding(px(16), px(16), px(16), px(16))
            setBackgroundColor(0x66000000)
            setOnClickListener { dismiss() }
            addView(panel, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        }
        val popup = Dialog(context, R.style.Theme_ClickTranslate_Transparent)
        popup.requestWindowFeature(Window.FEATURE_NO_TITLE)
        popup.setContentView(backdrop)
        popup.setOnDismissListener { if (current === popup) current = null }
        val window = requireNotNull(popup.window)
        window.setType(if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE)
        window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        window.setBackgroundDrawableResource(android.R.color.transparent)
        try {
            popup.show()
            window.setLayout(-1, -1)
            current = popup
        } catch (failure: RuntimeException) {
            runCatching { popup.dismiss() }
            Timber.w(failure, "Correction editor window unavailable")
        }
    }
}
