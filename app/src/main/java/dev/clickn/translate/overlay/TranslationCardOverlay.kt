package dev.clickn.translate.overlay

import android.app.Dialog
import android.content.Context
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.os.Build
import android.text.SpannableStringBuilder
import android.text.Spannable
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.BackgroundColorSpan
import android.text.style.RelativeSizeSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.Window
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.view.ViewCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.Settings
import dev.clickn.translate.translate.WordResult
import dev.clickn.translate.util.VerticalDiagnosticLog

internal fun shouldShowTranslationCardTranslationSection(
    translation: String?,
    wordResult: WordResult?,
    loading: Boolean,
    textOnly: Boolean = false,
): Boolean = when {
    textOnly -> false
    loading -> true
    wordResult != null && !wordResult.isEmpty() -> false
    else -> !translation.isNullOrBlank()
}

internal fun translationCardSectionDividerCount(
    hasSourceContent: Boolean,
    showTranslationSection: Boolean,
    hasDictionaryContent: Boolean,
): Int = if (hasSourceContent && (showTranslationSection || hasDictionaryContent)) 1 else 0

/** A streamed translation can have visible text while still waiting for the backend. */
internal enum class ReadingCardProgress {
    WAITING, STREAMING, COMPLETE;

    fun fragment(final: Boolean) = if (final || this == COMPLETE) COMPLETE else STREAMING
    fun recognized(extractionOnly: Boolean) = if (extractionOnly) COMPLETE else this

    companion object {
        fun result(loading: Boolean) = if (loading) WAITING else COMPLETE
    }
}

internal fun lookupTapDuration(elapsedMs: Long, longPressMs: Int) = elapsedMs in 0 until longPressMs.toLong()

/** A reading card closes after inactivity. Pin or interact to keep reading. */
class TranslationCardOverlay(
    context: Context,
    private val onDismissed: () -> Unit = {},
) {
    private val context = dev.clickn.translate.data.AppLocalePrefs.live(context)
    private var refreshingLocale = false
    private val idleHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private var pinned = false
    private var progress = ReadingCardProgress.COMPLETE
    private var pinButton: TextView? = null
    private var touching = false
    private var speechBusy: () -> Boolean = { false }
    private val idleDismiss = Runnable {
        if (OverlayReadingPolicy.mayDismiss(progress != ReadingCardProgress.COMPLETE, pinned, touching, speechBusy())) dismiss()
        else scheduleDismiss()
    }
    private fun scheduleDismiss() {
        idleHandler.removeCallbacks(idleDismiss)
        if (rootView != null && progress == ReadingCardProgress.COMPLETE && !pinned && !touching) {
            idleHandler.postDelayed(idleDismiss, OverlayReadingPolicy.delayMs(
                currentSource.length + currentTranslation.length + (currentWordResult?.toString()?.length ?: 0)))
        }
    }

    private val overlayType: Int = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
    } else {
        @Suppress("DEPRECATION")
        WindowManager.LayoutParams.TYPE_PHONE
    }

    private var dialog: Dialog? = null
    private var rootView: View? = null
    private var sourceView: StyledTranslationTextView? = null
    private var sourceDividerView: View? = null
    private var translationSectionView: View? = null
    private var translationView: StyledTranslationTextView? = null
    private var copySourceButton: TextView? = null
    private var copyTranslationButton: TextView? = null
    private var speakSourceButton: View? = null
    private var speakTranslationButton: View? = null
    private var currentSource: String = ""
    private var currentTranslation: String = ""
    private var currentWordResult: WordResult? = null
    private val translationLoading get() = progress == ReadingCardProgress.WAITING
    private var textOnlyMode: Boolean = false
    private var translationFinal: Boolean = false
    private var renderWordResult: ((WordResult?) -> Unit)? = null
    private var wordPreviewView: View? = null
    private var sourceWordHighlight: BackgroundColorSpan? = null
    private var sourceWordLookupEnabled: Boolean = true

    fun isShown(): Boolean = rootView != null

    fun setSourceWordLookupEnabled(enabled: Boolean) {
        sourceWordLookupEnabled = enabled
        if (!enabled) dismissEnglishWordPreview()
    }

    fun dismiss() {
        val currentDialog = dialog
        dialog = null
        rootView = null
        idleHandler.removeCallbacks(idleDismiss)
        speechBusy = { false }
        renderWordResult = null
        sourceView = null
        translationView = null
        translationSectionView = null
        sourceDividerView = null
        pinButton = null
        copySourceButton = null
        copyTranslationButton = null
        speakSourceButton = null
        speakTranslationButton = null
        sourceWordHighlight = null
        wordPreviewView = null
        currentSource = ""
        currentTranslation = ""
        currentWordResult = null
        textOnlyMode = false
        translationFinal = false
        progress = ReadingCardProgress.COMPLETE
        if (currentDialog == null) return
        performPlaybackOverlayDismiss(
            stopPlayback = { if (!refreshingLocale) onDismissed() },
            clearOverlay = { if (currentDialog.isShowing) currentDialog.dismiss() },
        ).onFailure { VerticalDiagnosticLog.w(it, "Failed to dismiss translation card") }
    }

    fun updateSource(sourceText: String) {
        currentSource = sourceText
        progress = progress.recognized(textOnlyMode)
        dismissEnglishWordPreview()
        sourceView?.apply {
            text = sourceText
            visible(sourceText.isNotBlank())
        }
        refreshTranslationSectionVisibility()
        scheduleDismiss()
    }

    fun updateTranslation(translation: String?, final: Boolean = false) {
        currentTranslation = translation.orEmpty()
        progress = progress.fragment(final)
        translationFinal = final && currentTranslation.isNotBlank()
        translationView?.text = currentTranslation
        refreshTranslationSectionVisibility()
        scheduleDismiss()
    }

    fun applyTranslationCorrection(draft: TranslationCorrectionDraft) {
        if (currentSource != draft.observedSource) return
        updateSource(draft.correctedSource)
        updateTranslation(draft.correctedTranslation, final = true)
    }

    fun updateWordResult(wordResult: WordResult?) {
        if (textOnlyMode) return
        currentWordResult = wordResult
        renderWordResult?.invoke(wordResult)
        refreshTranslationSectionVisibility()
        if (!translationLoading) scheduleDismiss()
    }

    fun updateWordResultForSource(sourceText: String, wordResult: WordResult?) {
        if (rootView == null || currentSource != sourceText) return
        updateWordResult(wordResult)
    }

    internal fun updateWordDetailsForSource(sourceText: String, content: FloatingWordDetailsContent) {
        if (rootView == null || textOnlyMode || currentSource != sourceText) return
        updateTranslation(content.translation, final = false)
        progress = ReadingCardProgress.result(content.loading)
        updateWordResult(content.wordResult)
        refreshTranslationSectionVisibility()
        scheduleDismiss()
    }

    private fun refreshTranslationSectionVisibility() {
        val translated = shouldShowTranslationCardTranslationSection(currentTranslation, currentWordResult, translationLoading, textOnlyMode)
        val sourceReady = currentSource.isNotBlank()
        val translationReady = translated && currentTranslation.isNotBlank()
        translationSectionView?.visible(translated)
        translationView?.visible(translated && (translationReady || translationLoading))
        sourceDividerView?.visible(translationCardSectionDividerCount(sourceReady, translated,
            currentWordResult?.isEmpty() == false) > 0)
        copySourceButton?.visible(sourceReady)
        speakSourceButton?.visible(sourceReady)
        speakTranslationButton?.visible(translationReady)
        copyTranslationButton?.visible(translationReady)
        rootView?.requestLayout()
    }

    internal fun showEnglishWordPreview(
        anchorInWindow: Rect,
        content: FloatingWordPreviewContent,
        settings: Settings,
        onSpeak: (() -> Unit)?,
        onOpenDetails: (() -> Unit)?,
    ) {
        val layer = rootView as? FrameLayout ?: return
        wordPreviewView?.let(layer::removeView)
        val density = context.resources.displayMetrics.density
        val colors = overlayColors(settings)
        val accent = translationActionAccentColor(settings.overlayTheme, settings.customBorderColor, settings.customFgColor)
        val preview = compactResultPreview(context, content, settings.overlayTextStyle, settings.overlayTextSizeSp.toFloat(),
            settingsTypeface(settings), colors.foreground, colors.background, colors.muted, accent, expandedTouchTarget = false,
            onSpeak = onSpeak, onOpenDetails = onOpenDetails?.let { open -> { dismissEnglishWordPreview(); open() } })

        val margin = (10 * density).toInt()
        val params = FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.WRAP_CONTENT,
        ).apply {
            leftMargin = margin
            rightMargin = margin
        }
        layer.addView(preview, params)
        wordPreviewView = preview
        preview.post {
            if (wordPreviewView !== preview || layer.height <= 0) return@post
            val location = IntArray(2)
            layer.getLocationInWindow(location)
            val gap = (6 * density).toInt()
            val minimumTop = (8 * density).toInt()
            val maximumTop = (layer.height - preview.height - minimumTop).coerceAtLeast(minimumTop)
            val above = anchorInWindow.top - location[1] - preview.height - gap
            val below = anchorInWindow.bottom - location[1] + gap
            params.topMargin = (if (above >= minimumTop) above else below)
                .coerceIn(minimumTop, maximumTop)
            preview.layoutParams = params
        }
    }

    fun dismissEnglishWordPreview() {
        val preview = wordPreviewView ?: return
        wordPreviewView = null
        (preview.parent as? FrameLayout)?.removeView(preview)
        clearSourceWordHighlight()
    }

    private fun StyledTranslationTextView.attachEnglishWordTapListener(
        onTapped: (word: String, anchorInWindow: Rect) -> Unit,
        markerColor: Int,
    ) {
        val slop = ViewConfiguration.get(context).scaledTouchSlop
        var x = 0f
        var y = 0f
        setOnTouchListener { _, event ->
            if (event.actionMasked == MotionEvent.ACTION_DOWN) {
                x = event.x
                y = event.y
            } else if (event.actionMasked == MotionEvent.ACTION_UP && sourceWordLookupEnabled &&
                lookupTapDuration(event.eventTime - event.downTime, ViewConfiguration.getLongPressTimeout()) &&
                kotlin.math.abs(x - event.x) <= slop && kotlin.math.abs(y - event.y) <= slop) {
                val textView = this
                val offset = textView.getOffsetForPosition(event.x, event.y)
                val hit = floatingEnglishWordAt(textView.text, offset)
                val lines = textView.layout
                if (hit != null && lines != null) {
                    val line = lines.getLineForOffset(hit.start)
                    val left = lines.getPrimaryHorizontal(maxOf(hit.start, lines.getLineStart(line)))
                    val right = lines.getPrimaryHorizontal(minOf(hit.end, lines.getLineEnd(line)))
                    val origin = IntArray(2)
                    textView.getLocationInWindow(origin)
                    val xOffset = origin[0] + textView.totalPaddingLeft - textView.scrollX
                    val yOffset = origin[1] + textView.totalPaddingTop - textView.scrollY
                    showSourceWordHighlight(textView, hit, markerColor)
                    onTapped(hit.word, Rect(xOffset + minOf(left, right).toInt(), yOffset + lines.getLineTop(line),
                        xOffset + maxOf(left, right).toInt(), yOffset + lines.getLineBottom(line)))
                }
            }
            false
        }
    }

    private fun showSourceWordHighlight(
        textView: TextView,
        hit: FloatingEnglishWordHit,
        markerColor: Int,
    ) {
        clearSourceWordHighlight()
        val spannable = (textView.text as? Spannable) ?: SpannableStringBuilder(textView.text).also {
            textView.text = it
        }
        val span = BackgroundColorSpan(markerColor)
        spannable.setSpan(span, hit.start, hit.end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        sourceWordHighlight = span
    }

    private fun clearSourceWordHighlight() {
        val span = sourceWordHighlight ?: return
        sourceWordHighlight = null
        (sourceView?.text as? Spannable)?.removeSpan(span)
        sourceView?.invalidate()
    }

    fun show(
        sourceText: String,
        translation: String?,
        wordResult: WordResult?,
        settings: Settings,
        loading: Boolean = false,
        onSpeakSource: TtsPlaybackAction? = null,
        onSpeakTranslation: TtsPlaybackAction? = null,
        onSpeakDictionary: TtsPlaybackAction? = null,
        onCorrectTranslation: ((source: String, translation: String) -> Unit)? = null,
        onEnglishWordTapped: ((word: String, anchorInWindow: Rect) -> Unit)? = null,
        textOnly: Boolean = false,
    ) {
        val sameCardWasPinned = isShown() && currentSource == sourceText && pinned
        dismiss()
        pinned = sameCardWasPinned
        touching = false
        progress = ReadingCardProgress.result(loading)
        textOnlyMode = textOnly
        currentSource = sourceText
        currentTranslation = translation.orEmpty()
        translationFinal = !loading && currentTranslation.isNotBlank()
        currentWordResult = wordResult.takeUnless { textOnly }
        setSourceWordLookupEnabled(!textOnly && settings.dictionaryTapLookupEnabled)
        val playback = listOfNotNull(onSpeakSource, onSpeakTranslation, onSpeakDictionary)
        speechBusy = { playback.any { action ->
            val state = action.playbackState.value
            state.playbackId == action.playbackId && state.phase != dev.clickn.translate.tts.TtsPlaybackPhase.IDLE
        } }

        val surface = ResultPanelSurface(context, ::dismiss)
        val theme = settings.overlayTheme
        val colors = overlayColors(settings)
        val accent = translationActionAccentColor(theme, settings.customBorderColor, settings.customFgColor)
        val density = surface.density
        val card = surface.panel
        val scrollContent = column()
        surface.shell.background = shellBackground(theme, settings, density)

        val sourceTitle = sectionLabel("", accent).apply {
            text = if (textOnly) "" else context.getString(R.string.word_card_section_source)
        }
        val header = sectionHeader(sourceTitle)
        if (onSpeakSource != null) {
            val action = onSpeakSource
            val label = if (textOnly) R.string.word_card_speak_selection else R.string.word_card_speak_source
            speakSourceButton = resultSpeaker(context, accent, context.getString(label), action) {
                currentSource.takeIf(String::isNotBlank)?.let(action.onToggle)
            }.also { header.addView(it) }
        }
        pinButton = TextView(context).apply {
            gravity = Gravity.CENTER
            minHeight = surface.px(44)
            setPadding(surface.px(8), 0, surface.px(8), 0)
            setTextColor(accent)
            setOnClickListener { setPinned(!pinned) }
        }.also { header.addView(it) }
        setPinned(pinned)
        header.addView(TextView(context).apply {
            text = "✕"
            gravity = Gravity.CENTER
            textSize = 18f
            setTextColor(colors.muted)
            contentDescription = context.getString(R.string.word_card_dismiss)
            setOnClickListener { dismiss() }
        }, LinearLayout.LayoutParams(surface.px(44), surface.px(44)))
        card.addView(header)

        sourceView = StyledTranslationTextView(context).apply {
            text = sourceText.ifBlank { if (loading) context.getString(R.string.word_card_recognizing) else "" }
            visible(text.isNotBlank())
            textSize = 15f
            setTextColor(colors.foreground)
            setPadding(0, surface.px(4), 0, surface.px(6))
            setLineSpacing(2f, 1.08f)
            if (textOnly) {
                setTextSize(TypedValue.COMPLEX_UNIT_SP, settings.overlayTextSizeSp.toFloat())
                applyOverlayTextStyle(settings.overlayTextStyle, settingsTypeface(settings))
            }
            setTextIsSelectable(true)
            onSpeakSource?.let { action ->
                enableSelectionSpeech(label = context.getString(R.string.word_card_speak_selection), onSpeak = action.onStart)
            }
            if (onEnglishWordTapped != null)
                attachEnglishWordTapListener(onEnglishWordTapped, translationActionMarkerColor(accent))
        }.also { scrollContent.addView(it) }
        sourceDividerView = buildDivider(density, colors.muted).also { scrollContent.addView(it) }
        val translated = column()
        translationSectionView = translated
        val translationHeader = sectionHeader(sectionLabel(context.getString(R.string.word_card_section_translation), accent))
        if (onSpeakTranslation != null) {
            speakTranslationButton = resultSpeaker(context, accent, context.getString(R.string.word_card_speak_translation), onSpeakTranslation) {
                currentTranslation.takeIf(String::isNotBlank)?.let(onSpeakTranslation.onToggle)
            }.also { translationHeader.addView(it) }
        }
        translated.addView(translationHeader)
        translationView = StyledTranslationTextView(context).apply {
            text = translation ?: if (loading) context.getString(R.string.word_card_loading) else ""
            textSize = 18f
            setTextColor(colors.foreground)
            applyOverlayTextStyle(settings.overlayTextStyle, settingsTypeface(settings))
            setPadding(0, surface.px(4), 0, surface.px(8))
            setLineSpacing(2f, 1.1f)
            setTextIsSelectable(true)
            if (onSpeakTranslation != null || onCorrectTranslation != null) {
                enableSelectionSpeech(
                    label = context.getString(R.string.word_card_speak_selection),
                    isEnabled = { onSpeakTranslation != null && currentTranslation.isNotBlank() },
                    correctionLabel = context.getString(R.string.translation_correction_action),
                    correctionAction = {
                        if (onCorrectTranslation == null || !isTranslationCorrectionActionAvailable(
                                translationFinal, currentSource, currentTranslation)) null
                        else { { setPinned(true); onCorrectTranslation(currentSource, currentTranslation) } }
                    },
                    onSpeak = { selection -> onSpeakTranslation?.onStart?.invoke(selection) },
                )
            }
        }.also { translated.addView(it) }
        scrollContent.addView(translated)

        val dictionarySection = column()
        scrollContent.addView(dictionarySection)
        renderWordResult = { result ->
            val hasDictionaryContent = result != null && !result.isEmpty()
            dictionarySection.visibility = if (hasDictionaryContent) View.VISIBLE else View.GONE
            populateWordResult(dictionarySection, result, density, colors.foreground, colors.muted, accent, onSpeakDictionary)
            dictionarySection.requestLayout()
            scrollContent.requestLayout()
            card.requestLayout()
            if (hasDictionaryContent) dictionarySection.post {
                rootView?.requestLayout()
                VerticalDiagnosticLog.i("translationCard dictionary rendered children=${dictionarySection.childCount} " +
                    "section=${dictionarySection.width}x${dictionarySection.height} contentHeight=${scrollContent.height} cardHeight=${card.height}")
            }
        }
        renderWordResult?.invoke(currentWordResult)
        surface.body(scrollContent)

        val actionRow = LinearLayout(context).apply { gravity = Gravity.END; setPadding(0, surface.px(10), 0, 0) }
        val srcCopy = context.getString(if (textOnly) android.R.string.copy else R.string.word_card_btn_copy_source)
        copySourceButton = buildPillButton(srcCopy, accent, density).apply {
            setOnClickListener { if (currentSource.isNotBlank()) { copyToClipboard(currentSource); flashCopied(this, srcCopy) } }
        }.also { actionRow.addView(it) }
        val dstCopy = context.getString(R.string.word_card_btn_copy_translation)
        copyTranslationButton = buildPillButton(dstCopy, accent, density).apply {
            setOnClickListener {
                currentTranslation.takeIf(String::isNotBlank)?.let(::copyToClipboard)
                flashCopied(this, dstCopy)
            }
        }.also { actionRow.addView(it, LinearLayout.LayoutParams(-2, -2).apply { marginStart = surface.px(8) }) }
        card.addView(actionRow)
        refreshTranslationSectionVisibility()

        installDialog(surface.backdrop) {
            val source = currentSource
            val translated = currentTranslation
            val word = currentWordResult
            val partial = translationLoading
            val wasFinal = translationFinal
            val savedProgress = progress
            refreshingLocale = true
            try {
                show(source, translated.takeUnless { partial && it.isEmpty() }, word, settings, partial,
                    onSpeakSource, onSpeakTranslation, onSpeakDictionary, onCorrectTranslation, onEnglishWordTapped, textOnly)
                translationFinal = wasFinal
                progress = savedProgress
                scheduleDismiss()
            } finally { refreshingLocale = false }
        }
    }

    private fun installDialog(backdrop: FrameLayout, localize: () -> Unit) {
        val host = object : Dialog(context, R.style.Theme_ClickTranslate_Transparent) {
            override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
                if (ev.actionMasked == MotionEvent.ACTION_DOWN) { touching = true; scheduleDismiss() }
                return try { super.dispatchTouchEvent(ev) }
                finally { if (ev.actionMasked == MotionEvent.ACTION_UP || ev.actionMasked == MotionEvent.ACTION_CANCEL) {
                    touching = false
                    scheduleDismiss()
                } }
            }
        }
        try {
            host.requestWindowFeature(Window.FEATURE_NO_TITLE)
            host.setCancelable(false)
            host.setContentView(backdrop)
            val window = requireNotNull(host.window)
            window.setType(overlayType)
            window.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            window.decorView.setBackgroundColor(Color.TRANSPARENT)
            window.setDimAmount(0f)
            window.clearFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            window.addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS)
            window.attributes = window.attributes.apply {
                width = -1
                height = -1
                gravity = Gravity.TOP or Gravity.START
                allowOverlayInDisplayCutout()
                if (Build.VERSION.SDK_INT >= 30) { fitInsetsTypes = 0; fitInsetsSides = 0 }
            }
            host.setOnDismissListener { if (dialog === host) dismiss() }
            host.show()
            dialog = host
            rootView = backdrop
            window.setLayout(-1, -1)
            dev.clickn.translate.data.AppLocalePrefs.observe(backdrop) { localize() }
            ViewCompat.requestApplyInsets(backdrop)
            scheduleDismiss()
        } catch (failure: RuntimeException) {
            if (dialog === host) dismiss() else runCatching { host.dismiss() }
            VerticalDiagnosticLog.w(failure, "Failed to show translation card overlay dialog")
        }
    }

    private fun column() = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
    private fun sectionHeader(label: TextView) = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        addView(label, LinearLayout.LayoutParams(0, -2, 1f))
    }
    private fun sectionLabel(value: String, color: Int) = TextView(context).apply {
        text = value
        textSize = 12f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(color)
    }
    private fun View.visible(value: Boolean) { visibility = if (value) View.VISIBLE else View.GONE }
    private fun setPinned(value: Boolean) {
        pinned = value
        pinButton?.apply {
            text = context.getString(if (value) R.string.overlay_unpin else R.string.overlay_pin)
            contentDescription = text
        }
        scheduleDismiss()
    }

    private fun populateWordResult(
        container: LinearLayout,
        wordResult: WordResult?,
        density: Float,
        fgColor: Int,
        mutedColor: Int,
        accentColor: Int,
        onSpeakDictionary: TtsPlaybackAction?,
    ) {
        container.removeAllViews()
        if (wordResult == null || wordResult.isEmpty()) return
        val labels = dictionaryTextLabels()
        val title = sectionHeader(sectionLabel(context.getString(R.string.word_card_section_dictionary), accentColor))
        if (onSpeakDictionary != null) {
            val speechText = dictionaryPlainText(wordResult, labels)
            if (speechText.isNotBlank()) {
                val action = onSpeakDictionary
                title.addView(resultSpeaker(context, accentColor, context.getString(R.string.word_card_speak_dictionary),
                    action, speak = { action.onToggle(speechText) }))
            }
        }
        container.addView(title)
        container.addView(StyledTranslationTextView(context).apply {
            text = buildSelectableDictionaryText(wordResult, labels, fgColor, mutedColor, accentColor)
            textSize = 14f
            setTextColor(fgColor)
            val pad = (density * 4).toInt()
            setPadding(0, pad, 0, pad)
            setLineSpacing(2f, 1.08f)
            setTextIsSelectable(true)
            onSpeakDictionary?.let { action ->
                enableSelectionSpeech(label = context.getString(R.string.word_card_speak_selection), onSpeak = action.onStart)
            }
        })
    }

    private fun buildSelectableDictionaryText(wordResult: WordResult, labels: DictionaryTextLabels, fg: Int, muted: Int, accent: Int): CharSequence {
        val text = SpannableStringBuilder()
        for (segment in dictionaryTextSegments(wordResult, labels)) {
            val start = text.length
            text.append(segment.text)
            fun mark(span: Any) = text.setSpan(span, start, text.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            when (segment.role) {
                DictionaryTextRole.LABEL -> { mark(ForegroundColorSpan(accent)); mark(RelativeSizeSpan(.86f)); mark(StyleSpan(Typeface.BOLD)) }
                DictionaryTextRole.MUTED -> { mark(ForegroundColorSpan(muted)); mark(RelativeSizeSpan(.93f)) }
                DictionaryTextRole.MONOSPACE -> { mark(ForegroundColorSpan(fg)); mark(TypefaceSpan("monospace")) }
                DictionaryTextRole.BODY -> mark(ForegroundColorSpan(fg))
            }
        }
        return text
    }

    private fun dictionaryTextLabels(): DictionaryTextLabels = DictionaryTextLabels(
            phonetic = context.getString(R.string.word_card_label_phonetic),
            partOfSpeech = context.getString(R.string.word_card_label_pos),
            definitions = context.getString(R.string.word_card_label_definitions),
            inflections = context.getString(R.string.word_card_label_inflections),
            synonyms = context.getString(R.string.word_card_label_synonyms),
            difficultyNotes = context.getString(R.string.word_card_label_difficulty_notes),
            examples = context.getString(R.string.word_card_label_examples),
        )

    private fun buildDivider(density: Float, color: Int) = View(context).apply {
        setBackgroundColor(panelAlpha(color, Color.alpha(color) / 2))
        layoutParams = LinearLayout.LayoutParams(-1, density.toInt().coerceAtLeast(1)).apply {
            topMargin = (10 * density).toInt()
            bottomMargin = topMargin / 2
        }
    }

    private fun buildPillButton(label: String, accent: Int, density: Float) = TextView(context).apply {
        text = label
        setTextColor(accent)
        textSize = 13f
        val x = (12 * density).toInt()
        val y = (5 * density).toInt()
        setPadding(x, y, x, y)
        background = roundedOverlay(panelAlpha(accent, 34), 14 * density).apply {
            setStroke(density.toInt().coerceAtLeast(1), accent)
        }
    }

    private fun flashCopied(btn: TextView, originalText: String) {
        btn.text = context.getString(R.string.word_card_btn_copied)
        btn.postDelayed({
            if (btn.isAttachedToWindow) btn.text = originalText
        }, 1200)
    }

    private fun copyToClipboard(text: String) {
        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE)
            as android.content.ClipboardManager
        cm.setPrimaryClip(android.content.ClipData.newPlainText("translation", text))
    }

    private fun settingsTypeface(settings: Settings) = resultTypeface(context, settings)

    private fun shellBackground(theme: OverlayTheme, settings: Settings, density: Float) =
        overlayThemeFrame(theme, settings.customBorderWidth, settings.customBorderColor,
            settings.customBorderStyle, overlayColors(settings).background, 16 * density, density)
}
