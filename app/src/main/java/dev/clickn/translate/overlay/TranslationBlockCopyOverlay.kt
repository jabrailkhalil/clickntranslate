package dev.clickn.translate.overlay

import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.Window
import android.view.WindowManager
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.view.ViewCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.Settings
import dev.clickn.translate.util.VerticalDiagnosticLog

class TranslationBlockCopyOverlay(private val context: Context, private val onDismissed: () -> Unit = {}) {
    private var shown: Dialog? = null
    fun isShown() = shown?.isShowing == true

    fun dismiss() {
        val current = shown ?: return
        shown = null
        performPlaybackOverlayDismiss(stopPlayback = onDismissed, clearOverlay = { current.dismiss() })
            .onFailure { VerticalDiagnosticLog.w(it, "Could not dismiss block translation panel") }
    }

    @Suppress("DEPRECATION")
    fun show(sourceText: String, translation: String, settings: Settings,
        onSpeakSourceSelection: TtsPlaybackAction? = null, onSpeakTranslationSelection: TtsPlaybackAction? = null,
        onCorrectTranslation: (() -> Unit)? = null) {
        dismiss()
        val surface = ResultPanelSurface(context, ::dismiss)
        val colors = overlayColors(settings)
        val brush = if (settings.overlayTheme == OverlayTheme.CLASSIC_DARK) panelAlpha(colors.background, 0xf2) else colors.background
        surface.shell.background = overlayPanelFrame(settings, brush, 12, surface.density)
        val panel = surface.panel
        fun row() = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
        fun text(value: CharSequence, sp: Float, color: Int) = TextView(context).apply { text = value; textSize = sp; setTextColor(color) }
        fun label(id: Int, size: Float, color: Int) = text(context.getString(id), size, color).apply { typeface = Typeface.DEFAULT_BOLD }
        fun weight() = LinearLayout.LayoutParams(0, -2, 1f)
        fun sectionHeader(id: Int, spoken: Int, speechText: String, action: TtsPlaybackAction?) = row().apply {
            addView(label(id, 12f, colors.accent), weight())
            if (action != null && shouldShowTranslationCardSpeechButton(true, speechText)) {
                addView(resultSpeaker(context, colors.accent, context.getString(spoken), action) { action.onToggle(speechText) })
            }
        }

        panel.addView(row().apply {
            addView(label(R.string.translation_block_copy_panel_title, 16f, colors.foreground), weight())
            addView(ImageView(context).apply {
                setImageResource(android.R.drawable.ic_menu_close_clear_cancel)
                imageTintList = ColorStateList.valueOf(colors.muted)
                val inset = surface.px(6)
                setPadding(inset, inset, inset, inset)
                isFocusable = true
                contentDescription = context.getString(R.string.word_card_dismiss)
                setOnClickListener { dismiss() }
            }, LinearLayout.LayoutParams(surface.px(36), surface.px(36)))
        })
        val body = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, surface.px(8), 0, surface.px(8))
        }
        body.addView(sectionHeader(R.string.translation_block_copy_panel_source, R.string.word_card_speak_source,
            speechText = sourceText, action = onSpeakSourceSelection))
        val sourceSpec = translationBlockCopyTextSpec(TranslationBlockCopyTextRole.SOURCE)
        body.addView(text(sourceText, sourceSpec.textSizeSp, colors.foreground).apply {
            setTextIsSelectable(true)
            setLineSpacing(2f, 1.08f)
            setPadding(0, surface.px(4), 0, surface.px(10))
            onSpeakSourceSelection?.let { enableSelectionSpeech(context.getString(R.string.word_card_speak_selection), onSpeak = it.onStart) }
        })
        body.addView(View(context).apply { setBackgroundColor(panelAlpha(colors.muted, (colors.muted ushr 24) / 2)) },
            LinearLayout.LayoutParams(-1, surface.px(1).coerceAtLeast(1)).apply { topMargin = surface.px(4); bottomMargin = surface.px(10) })
        body.addView(sectionHeader(R.string.translation_block_copy_panel_translation, R.string.word_card_speak_translation,
            speechText = translation, action = onSpeakTranslationSelection))
        val outputSpec = translationBlockCopyTextSpec(TranslationBlockCopyTextRole.TRANSLATION)
        body.addView(StyledTranslationTextView(context).apply {
            text = translation
            textSize = outputSpec.textSizeSp
            setTextColor(colors.foreground)
            setTextIsSelectable(true)
            setLineSpacing(2f, 1.08f)
            setPadding(0, surface.px(4), 0, surface.px(8))
            if (outputSpec.applyTranslationDisplayStyle) applyOverlayTextStyle(settings.overlayTextStyle, resultTypeface(context, settings))
            if (onSpeakTranslationSelection != null || onCorrectTranslation != null) {
                enableSelectionSpeech(context.getString(R.string.word_card_speak_selection),
                    isEnabled = { onSpeakTranslationSelection != null },
                    correctionLabel = context.getString(R.string.translation_correction_action),
                    correctionAction = { onCorrectTranslation?.takeIf { isTranslationCorrectionActionAvailable(true, sourceText, translation) } },
                    onSpeak = { selected -> onSpeakTranslationSelection?.onStart?.invoke(selected) })
            }
        })
        surface.body(body)
        fun copyButton(id: Int, enabled: Boolean, copy: () -> Unit) = text(context.getString(id), 13f, colors.accent).apply {
            val horizontal = surface.px(12)
            val vertical = surface.px(5)
            setPadding(horizontal, vertical, horizontal, vertical)
            background = roundedOverlay(panelAlpha(colors.accent, 0x22), surface.px(14).toFloat()).apply {
                setStroke(surface.px(1).coerceAtLeast(1), colors.accent)
            }
            isEnabled = enabled
            alpha = if (enabled) 1f else .45f
            val restore = Runnable { if (isAttachedToWindow) setText(id) }
            setOnClickListener {
                copy()
                setText(R.string.word_card_btn_copied)
                removeCallbacks(restore)
                postDelayed(restore, 1200)
            }
        }
        val actionRow = row().apply {
            gravity = Gravity.END
            setPadding(0, surface.px(10), 0, 0)
            addView(copyButton(R.string.word_card_btn_copy_source, sourceText.isNotBlank()) { copyToClipboard(sourceText) })
            val output = copyButton(R.string.word_card_btn_copy_translation, translation.isNotBlank()) { copyToClipboard(translation) }
            addView(output, LinearLayout.LayoutParams(-2, -2).apply { marginStart = surface.px(8) })
        }
        panel.addView(actionRow)

        val popup = Dialog(context, R.style.Theme_ClickTranslate_Transparent)
        val window = requireNotNull(popup.window)
        popup.requestWindowFeature(Window.FEATURE_NO_TITLE)
        popup.setCancelable(false)
        popup.setCanceledOnTouchOutside(false)
        popup.setContentView(surface.backdrop)
        window.setType(if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE)
        window.setBackgroundDrawableResource(android.R.color.transparent)
        window.setDimAmount(0f)
        window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)
        window.addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS)
        window.attributes = window.attributes.apply {
            gravity = Gravity.TOP or Gravity.START
            allowOverlayInDisplayCutout()
            if (Build.VERSION.SDK_INT >= 30) { fitInsetsTypes = 0; fitInsetsSides = 0 }
        }
        popup.setOnDismissListener {
            if (shown === popup) {
                shown = null
                runCatching(onDismissed).onFailure { VerticalDiagnosticLog.w(it, "Could not stop block speech") }
            }
        }
        try {
            popup.show()
            window.setLayout(-1, -1)
            shown = popup
            ViewCompat.requestApplyInsets(surface.backdrop)
        } catch (error: RuntimeException) {
            runCatching { popup.dismiss() }
            VerticalDiagnosticLog.w(error, "Could not open block translation panel")
        }
    }

    private fun copyToClipboard(text: String) {
        context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("translation", text))
    }
}
