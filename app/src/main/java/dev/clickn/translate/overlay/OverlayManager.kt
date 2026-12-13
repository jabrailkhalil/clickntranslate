package dev.clickn.translate.overlay

import android.annotation.SuppressLint
import android.app.Dialog
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Region
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.text.Spannable
import android.text.Spanned
import android.text.style.BackgroundColorSpan
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.Window
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.view.WindowCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.BorderStyle
import dev.clickn.translate.data.FloatingWindowContentMode
import dev.clickn.translate.data.OverlayPlacement
import dev.clickn.translate.data.OverlayStyleMode
import dev.clickn.translate.data.OverlayTextStyle
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.TranslationBlockInteractionMode
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.ocr.ShapeAwareBubblePatch
import dev.clickn.translate.translate.FloatingWordLookupOutcome
import dev.clickn.translate.util.VerticalDiagnosticLog
import dev.clickn.translate.util.RuntimePerformanceSnapshot
import dev.clickn.translate.util.RuntimePerformanceValueFormatter
import dev.clickn.translate.util.physicalDisplaySize
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.abs
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import timber.log.Timber

internal fun performPlaybackOverlayDismiss(
    stopPlayback: () -> Unit,
    clearOverlay: () -> Unit,
): Result<Unit> {
    val stopResult = runCatching(stopPlayback)
    clearOverlay()
    return stopResult
}

/** Coordinates transient capture feedback, the persistent reading window and on-screen text blocks. */
class OverlayManager(
    private val context: Context,
    private val settingsRepository: SettingsRepository,
    private val ioScope: CoroutineScope,
    private val onTranslationBlockDetailRequested: (source: String, translation: String) -> Unit = { _, _ -> },
    private val onTranslationCorrectionRequested: (TranslationCorrectionRequest) -> Unit = {},
    private val onFloatingWindowDismissed: () -> Unit = {},
    private val onFloatingWordLookupRequested: suspend (String) -> FloatingWordLookupOutcome = { word ->
        FloatingWordLookupOutcome(word, null, null, null)
    },
    private val onFloatingWordDetailsRequested: (FloatingWordLookupOutcome) -> Unit = {},
    @Volatile var textSizeSp: Int = 14,
    @Volatile var alpha: Float = 1f,
    @Volatile var regionOffset: android.graphics.Point = android.graphics.Point(0, 0),
    @Volatile var placement: OverlayPlacement = OverlayPlacement.BELOW,
    @Volatile var overlayStyleMode: OverlayStyleMode = OverlayStyleMode.FIXED,
    @Volatile var offsetX: Int = 0,
    @Volatile var offsetY: Int = 0,
    @Volatile var theme: OverlayTheme = OverlayTheme.CLASSIC_DARK,
    @Volatile var customBg: Int = 0xF2000000.toInt(),
    @Volatile var customFg: Int = 0xFFFFFFFF.toInt(),
    @Volatile var customBorder: Int = 0,
    @Volatile var customBorderWidthDp: Int = 0,
    @Volatile var allowWrap: Boolean = true,
    @Volatile var dictionaryTapLookupEnabled: Boolean = true,
    @Volatile var avoidCollision: Boolean = true,
    @Volatile var floatingWindowContentMode: FloatingWindowContentMode =
        FloatingWindowContentMode.SRC_AND_DST,
    @Volatile var translationBlockInteractionMode: TranslationBlockInteractionMode =
        TranslationBlockInteractionMode.COPY_BUTTON,
    @Volatile var translationBlockSelectionSpeechAction: TtsPlaybackAction? = null,
    @Volatile var floatingWordSpeechAction: TtsPlaybackAction? = null,
    @Volatile var customBorderStyle: BorderStyle = BorderStyle.SOLID,
    @Volatile var overlayTypeface: Typeface? = null,
    @Volatile var overlayTextStyle: OverlayTextStyle = OverlayTextStyle(),
    @Volatile var ocrDebugRedBoxActive: Boolean = false,
    @Volatile var ocrDebugShowSourceText: Boolean = true,
    @Volatile var ocrDebugShowTranslation: Boolean = false,
    @Volatile var performanceOverlayEnabled: Boolean = false,
) {

    private val wm by lazy { context.getSystemService(Context.WINDOW_SERVICE) as WindowManager }
    private val sourceVisibility = sourceCaptureViewVisibility()
    private var sourceRootTouchActive = false
    private var performanceTouchActive = false

    /** Skip observation while native selection, scrolling, or a window drag owns a gesture. */
    fun canObserveSource(): Boolean =
        !sourceRootTouchActive && !performanceTouchActive &&
            listOfNotNull(errorView, countdownView, loadingView).none { it.isPressed } &&
            blockViews.values.none { (it as? TextView)?.hasSelection() == true } &&
            floatingWindow.canObserveSource()

    /** Includes the separately hosted persistent floating result window. Call and close on Main. */
    fun hideForSourceObservation(): SourceObservationLease {
        val own = sourceVisibility.hideForSourceObservation()
        return try {
            combineSourceObservationLeases(own, floatingWindow.hideForSourceObservation())
        } catch (failure: Throwable) {
            own.close()
            throw failure
        }
    }

    private fun addSourceView(view: View, params: WindowManager.LayoutParams) {
        sourceVisibility.track(view, View.VISIBLE)
        try { wm.addView(view, params) }
        catch (failure: Throwable) { sourceVisibility.untrack(view); throw failure }
    }

    private fun removeSourceView(view: View) {
        sourceVisibility.untrack(view)
        wm.removeView(view)
    }

    private fun removeSourceViewImmediate(view: View) {
        sourceVisibility.untrack(view)
        wm.removeViewImmediate(view)
    }

    fun updateDictionaryTapLookupEnabled(enabled: Boolean) {
        dictionaryTapLookupEnabled = enabled
        if (!enabled) cancelFloatingWordLookup(dismissPreview = true)
    }
    private var blocksView: View? = null
    private var blocksDialog: Dialog? = null
    private var loadingView: View? = null
    private var errorView: View? = null
    private var countdownView: View? = null
    private val countdownHandler by lazy { android.os.Handler(android.os.Looper.getMainLooper()) }
    private val countdown by lazy {
        OverlayCountdown(android.os.SystemClock::uptimeMillis,
            { ms, task -> countdownHandler.postDelayed(task, ms) }, { countdownHandler.removeCallbacks(it) })
    }
    private var performanceView: StyledTranslationTextView? = null
    private var performanceLayoutParams: WindowManager.LayoutParams? = null
    private var performanceCaptureHidden: Boolean = false
    private var latestPerformanceSnapshot = RuntimePerformanceSnapshot()
    private val blockViews = mutableMapOf<Int, View>()
    private val blockContents = mutableMapOf<Int, TranslationBlockContent>()
    private val blockStreamingUpdateCounts = mutableMapOf<Int, Int>()
    private val blockFrameUpdateCoalescers =
        mutableMapOf<Int, LatestFrameUpdateCoalescer<PendingOverlayTextUpdate>>()
    private val bubblePatchViews = mutableListOf<ImageView>()
    private val bubblePatchHiddenBlockIndices = mutableSetOf<Int>()
    private val bubblePatchFallbackBlockIndices = mutableSetOf<Int>()
    private val blockPixelMaskFallbackBackgrounds = mutableMapOf<Int, Drawable>()
    private var blocksDiagnosticId: Long? = null

    private data class TranslationBlockContent(
        var source: String,
        var translation: String,
    )

    internal fun setPerformanceOverlayEnabled(
        enabled: Boolean,
        snapshot: RuntimePerformanceSnapshot = latestPerformanceSnapshot,
    ) {
        performanceOverlayEnabled = enabled
        latestPerformanceSnapshot = snapshot
        if (enabled && !performanceCaptureHidden) {
            showOrUpdatePerformanceOverlay()
        } else {
            dismissPerformanceOverlay()
        }
    }

    internal fun updatePerformanceOverlay(snapshot: RuntimePerformanceSnapshot) {
        latestPerformanceSnapshot = snapshot
        if (performanceOverlayEnabled && !performanceCaptureHidden) {
            showOrUpdatePerformanceOverlay()
        }
    }

    internal fun setPerformanceOverlayHiddenForCapture(hidden: Boolean) {
        performanceCaptureHidden = hidden
        if (hidden) {
            performanceView?.let { sourceVisibility.setDesired(it, View.INVISIBLE) }
        } else if (performanceOverlayEnabled) {
            showOrUpdatePerformanceOverlay()
            performanceView?.let { sourceVisibility.setDesired(it, View.VISIBLE) }
        }
    }

    private fun showOrUpdatePerformanceOverlay() {
        val view = performanceView ?: createPerformanceOverlayView() ?: return
        view.apply {
            textSize = textSizeSp.toFloat()
            setTextColor(themeFgColor())
            background = themeBg()
            alpha = this@OverlayManager.alpha
            applyOverlayTextStyle(overlayTextStyle, overlayTypeface)
        }
        val stats = latestPerformanceSnapshot
        val format = RuntimePerformanceValueFormatter
        val report = listOf(
            context.getString(R.string.performance_overlay_title),
            context.getString(R.string.performance_overlay_ocr, format.duration(stats.ocrElapsedMs)),
            context.getString(R.string.performance_overlay_init, format.duration(stats.translationInitMs)),
            context.getString(R.string.performance_overlay_prefill, format.duration(stats.translationPrefillMs),
                format.estimatedTokensPerSecond(stats.translationPrefillTokensPerSecond),
                format.estimatedTokens(stats.translationInputTokens)),
            context.getString(R.string.performance_overlay_decode, format.duration(stats.translationDecodeMs),
                format.tokensPerSecond(stats.translationDecodeTokensPerSecond), format.tokens(stats.translationOutputTokens)),
            context.getString(R.string.performance_overlay_total, format.duration(stats.translationInferenceTotalMs)),
            context.getString(R.string.performance_overlay_memory, format.memory(stats.memoryMb)),
            context.getString(R.string.performance_overlay_cpu, stats.cpuCoreUsage?.let {
                context.getString(R.string.performance_overlay_cpu_cores_value, format.cpuCores(it))
            } ?: "—"),
        ).joinToString("\n")
        if (view.text.toString() != report) view.text = report
    }

    private fun pixels(dp: Int) = (dp * context.resources.displayMetrics.density).toInt()

    private fun wrapWindow(gravity: Int) = newLayoutParams().also {
        it.width = WindowManager.LayoutParams.WRAP_CONTENT
        it.height = WindowManager.LayoutParams.WRAP_CONTENT
        it.gravity = gravity
    }

    private fun attachFeedback(view: View, params: WindowManager.LayoutParams): Boolean {
        try {
            addSourceView(view, params)
            return true
        } catch (failure: RuntimeException) {
            Timber.w(failure, "Could not attach overlay feedback")
            return false
        }
    }

    private fun discardFeedback(view: View?) {
        if (view != null) try { removeSourceView(view) }
        catch (failure: RuntimeException) { Timber.d(failure, "Overlay feedback already detached") }
    }

    private fun createPerformanceOverlayView(): StyledTranslationTextView? {
        val view = StyledTranslationTextView(context).apply {
            includeFontPadding = false
            setPadding(pixels(12), pixels(10), pixels(12), pixels(10))
            isClickable = true
        }
        val layout = wrapWindow(Gravity.TOP or Gravity.LEFT).apply { x = pixels(12); y = pixels(48) }
        if (!attachFeedback(view, layout)) return null
        performanceLayoutParams = layout
        performanceView = view
        configurePerformanceOverlayDrag(view)
        return view
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun configurePerformanceOverlayDrag(view: View) {
        var screenAnchorX = 0f
        var screenAnchorY = 0f
        view.setOnTouchListener { _, event ->
            val layout = performanceLayoutParams ?: return@setOnTouchListener false
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    screenAnchorX = event.rawX - layout.x
                    screenAnchorY = event.rawY - layout.y
                    performanceTouchActive = true
                }
                MotionEvent.ACTION_MOVE -> if (performanceTouchActive)
                    movePerformanceOverlay(view, layout, event.rawX - screenAnchorX, event.rawY - screenAnchorY)
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> performanceTouchActive = false
                else -> return@setOnTouchListener false
            }
            true
        }
    }

    private fun movePerformanceOverlay(view: View, params: WindowManager.LayoutParams, x: Float, y: Float) {
        val size = physicalDisplaySize(context)
        val point = PerformanceOverlayDragPolicy.resolve(0, 0, x, y, view.width, view.height, size.width, size.height)
        if (point.x == params.x && point.y == params.y) return
        params.x = point.x
        params.y = point.y
        try { wm.updateViewLayout(view, params) }
        catch (failure: RuntimeException) { Timber.d(failure, "Could not reposition performance overlay") }
    }

    private fun keepPerformanceOverlayOnScreen() {
        val view = performanceView ?: return
        val layout = performanceLayoutParams ?: return
        movePerformanceOverlay(view, layout, layout.x.toFloat(), layout.y.toFloat())
    }

    private fun raisePerformanceOverlayAboveTranslation() {
        val view = performanceView ?: return
        val layout = performanceLayoutParams ?: return
        if (performanceCaptureHidden || !performanceOverlayEnabled || !view.isAttachedToWindow) return
        try { removeSourceViewImmediate(view) }
        catch (detached: RuntimeException) {
            if (view.isAttachedToWindow) sourceVisibility.track(view, View.VISIBLE)
            return
        }
        if (!attachFeedback(view, layout)) {
            performanceView = null
            performanceLayoutParams = null
            performanceTouchActive = false
        }
    }

    private fun dismissPerformanceOverlay() {
        discardFeedback(performanceView)
        performanceView = null
        performanceLayoutParams = null
        performanceTouchActive = false
    }

    private data class PendingOverlayTextUpdate(
        val text: String,
        val phase: AdaptiveTextLayoutPhase,
    )

    private data class OcrDebugBlockState(
        val source: String,
        val showSource: Boolean,
        val showTranslation: Boolean,
    )

    private val floatingWindow by lazy { DraggableOverlayWindow(context, settingsRepository, ioScope) }
    private var floatingContentView: StyledTranslationTextView? = null
    private val readingRows = FloatingTranslations()
    private var readingFrame: LatestFrameUpdateCoalescer<AdaptiveTextLayoutPhase>? = null
    private var floatingWordLookupJob: Job? = null
    private var floatingWordRequestId: Long = 0L
    private var floatingWordHighlight: FloatingWordHighlight? = null

    private data class FloatingWordHighlight(
        val textView: TextView,
        val text: Spannable,
        val span: BackgroundColorSpan,
    )

    private val overlayType: Int = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
    } else {
        @Suppress("DEPRECATION")
        WindowManager.LayoutParams.TYPE_PHONE
    }

    fun showLoadingHint(): Boolean {
        dismissLoading()
        val spinner = android.widget.ProgressBar(context).apply {
            isIndeterminate = true
            contentDescription = context.getString(R.string.word_card_loading)
            indeterminateTintList = android.content.res.ColorStateList.valueOf(Color.WHITE)
        }
        val surface = FrameLayout(context).apply {
            val padding = pixels(8)
            setPadding(padding, padding, padding, padding)
            background = feedbackBackground(0xC0000000.toInt(), circle = true)
            addView(spinner, FrameLayout.LayoutParams(pixels(40), pixels(40)))
        }
        val layout = wrapWindow(Gravity.TOP or Gravity.CENTER_HORIZONTAL).apply {
            y = pixels(24)
            flags = flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
            alpha = 0.8f
        }
        if (!attachFeedback(surface, layout)) return false
        loadingView = surface
        return true
    }

    fun dismissLoading() {
        discardFeedback(loadingView)
        loadingView = null
    }

    private fun clearLoading() = dismissLoading()

    fun showErrorHint(message: String, durationMs: Long = 4500L) = showNotice(message, durationMs, error = true)
    fun showInfoHint(message: String, durationMs: Long = 1800L) = showNotice(message, durationMs, error = false)

    private fun feedbackBackground(color: Int, circle: Boolean = false) = GradientDrawable().apply {
        setColor(color)
        if (circle) shape = GradientDrawable.OVAL else cornerRadius = pixels(12).toFloat()
    }

    private fun showNotice(message: String, durationMs: Long, error: Boolean) {
        dismissError()
        if (message.isBlank()) return
        val verticalPadding = pixels(if (error) 12 else 10)
        val label = TextView(context).apply {
            text = message
            textSize = 14f
            setTextColor(Color.WHITE)
            setPadding(pixels(16), verticalPadding, pixels(16), verticalPadding)
            maxWidth = (context.resources.displayMetrics.widthPixels * 0.92f).toInt()
            maxLines = when { !error -> 2; durationMs >= 10_000 -> 7; else -> 4 }
            ellipsize = android.text.TextUtils.TruncateAt.END
            background = feedbackBackground(if (error) 0xF0B71C1C.toInt() else 0xE6303030.toInt())
        }
        val layout = wrapWindow(Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { y = pixels(96) }
        if (!attachFeedback(label, layout)) return
        errorView = label
        val expire = Runnable { if (label === errorView) dismissError() }
        label.setOnClickListener { expire.run() }
        label.postDelayed(expire, durationMs.coerceAtLeast(0))
    }

    fun dismissError() {
        discardFeedback(errorView)
        errorView = null
    }

    fun showStartCountdown(seconds: Int = 3, hintText: String, onFinish: () -> Unit) {
        cancelStartCountdown()
        val shade = 0xE6303030.toInt()
        val counter = TextView(context).apply {
            textSize = 56f
            gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(Color.WHITE)
            background = feedbackBackground(shade, circle = true)
        }
        val hint = TextView(context).apply {
            text = hintText
            textSize = 14f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            maxWidth = (context.resources.displayMetrics.widthPixels * 0.9f).toInt()
            setPadding(pixels(16), pixels(12), pixels(16), pixels(12))
            background = feedbackBackground(shade)
        }
        val stack = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            addView(counter, LinearLayout.LayoutParams(pixels(140), pixels(140)))
            addView(hint, LinearLayout.LayoutParams(-2, -2).apply { topMargin = pixels(12) })
        }
        if (seconds > 0 && attachFeedback(stack, wrapWindow(Gravity.CENTER))) countdownView = stack
        countdown.start(seconds, { counter.text = it.toString() }, {
            discardFeedback(countdownView)
            countdownView = null
        }, onFinish)
    }

    fun cancelStartCountdown() {
        countdown.cancel()
        discardFeedback(countdownView)
        countdownView = null
    }

    fun showFullScreen(pairs: List<Pair<String, String>>) {
        clearBlockResults()
        presentReadingRows(pairs, streaming = false)
    }

    fun prepareFloatingWindow(sources: List<String>) {
        clearBlockResults()
        presentReadingRows(sources.map { it to "…" }, streaming = true)
    }

    private fun presentReadingRows(pairs: List<Pair<String, String>>, streaming: Boolean) {
        if (pairs.isEmpty()) {
            clearFloatingWindow()
            return
        }
        readingRows.replace(pairs, streaming)
        VerticalDiagnosticLog.i("overlay floating rows=${pairs.size} streaming=$streaming mode=$floatingWindowContentMode")
        pairs.forEachIndexed { index, row ->
            VerticalDiagnosticLog.i("overlay floating #${index + 1} source=${row.first.toDiagText()} translation=${row.second.toDiagText()}")
        }
        floatingWindow.applySettings()
        val content = buildFloatingContent()
        if (floatingWindow.isShown()) floatingWindow.setContent(content)
        else floatingWindow.show(content, onDismiss = ::handleFloatingWindowUserDismiss)
        if (floatingWindow.isShown()) raisePerformanceOverlayAboveTranslation()
    }

    internal fun updateFloatingWindowText(
        index: Int,
        text: String,
        phase: AdaptiveTextLayoutPhase = AdaptiveTextLayoutPhase.FINAL,
    ) {
        if (!readingRows.update(index, text, phase)) return
        val target = floatingContentView ?: return
        if (phase == AdaptiveTextLayoutPhase.STREAMING) {
            val frame = readingFrame ?: LatestFrameUpdateCoalescer<AdaptiveTextLayoutPhase>(
                scheduleFrame = { target.postOnAnimation(it) },
                publish = { if (target === floatingContentView) renderReadingText(target) },
            ).also { readingFrame = it }
            frame.submit(phase)
        } else {
            // Rendering the final row already paints all pending partials from the same frame.
            readingFrame?.discardPending()
            renderReadingText(target)
            val snapshot = readingFrame?.stats()
            VerticalDiagnosticLog.i("overlay floating final block#${index + 1} ${text.toDiagText()} " +
                "partialFrames=${snapshot?.published ?: 0} partialSubmissions=${snapshot?.received ?: 0}")
        }
    }

    private fun renderReadingText(target: StyledTranslationTextView) {
        target.adaptiveTextLayoutPhase = readingRows.phase()
        val text = buildFloatingWindowText(readingRows.pairs)
        if (!android.text.TextUtils.equals(target.text, text)) {
            cancelFloatingWordLookup(dismissPreview = true)
            target.setText(text, TextView.BufferType.SPANNABLE)
        }
        floatingWindow.refreshSelectableTextViews()
    }

    fun isFloatingWindowShown() = floatingWindow.isShown()

    fun currentFloatingWindowBounds(): Rect? = floatingWindow.currentBounds()

    fun setFloatingWindowHiddenForCapture(hidden: Boolean) = floatingWindow.setHiddenForCapture(hidden)

    /** Read-only: observing the source must never toggle the displayed translation. */
    internal fun observationExclusionRects(): List<Rect> = buildList {
        // The host covers the display but is transparent between text/repair patches.
        // Exclude its actual children, never the full-screen transparent host.
        (blocksView as? FrameLayout)?.let { root ->
            for (i in 0 until root.childCount) root.getChildAt(i).observationBounds()?.let(::add)
        }
        listOfNotNull(loadingView, errorView, countdownView, performanceView).forEach { view ->
            view.observationBounds()?.let(::add)
        }
        addAll(floatingWindow.observationExclusionRects())
    }

    fun syncFloatingWindowFromSettings(settings: Settings, syncLockedState: Boolean) {
        floatingWindow.applyFromSettings(settings, syncLockedState)
        if (floatingWindow.isShown() && readingRows.pairs.isNotEmpty()) floatingWindow.setContent(buildFloatingContent())
    }

    fun resetFloatingWindow() = floatingWindow.resetToDefault()

    fun onConfigurationChanged() {
        val size = physicalDisplaySize(context)
        VerticalDiagnosticLog.i("${blocksDiagnosticId.toDiagPrefix()}overlay configuration screen=${size.width}x${size.height} blocks=${blockViews.size}")
        floatingWindow.onConfigurationChanged()
        keepPerformanceOverlayOnScreen()
    }

    fun clearForCaptureGeometryChange() {
        clearBlocksAndLoading()
        discardReadingFrame()
        readingRows.finish()
    }

    private fun discardReadingFrame() {
        readingFrame?.discardPending()
        readingFrame = null
    }

    private fun buildFloatingContent(): View {
        cancelFloatingWordLookup(dismissPreview = true)
        discardReadingFrame()
        val contentView = StyledTranslationTextView(context).apply {
            textSize = textSizeSp.toFloat()
            setTextColor(themeFgColor())
            setPadding(pixels(16), pixels(12), pixels(16), pixels(12))
            applyOverlayTextStyle(overlayTextStyle, overlayTypeface)
            adaptiveTextLayoutPhase = readingRows.phase()
            setText(buildFloatingWindowText(readingRows.pairs), TextView.BufferType.SPANNABLE)
        }
        floatingContentView = contentView
        floatingWindow.configureSelectableText(contentView,
            isContentSelectable = { hasSelectableFloatingWindowContent(readingRows.pairs, floatingWindowContentMode) },
            speechLabel = context.getString(R.string.word_card_speak_selection),
            selectionSpeechAction = { translationBlockSelectionSpeechAction?.onStart },
            correctionLabel = context.getString(R.string.translation_correction_action),
            selectionCorrectionAction = {
                val index = floatingWindowTranslationIndexForSelection(readingRows.pairs, floatingWindowContentMode,
                    contentView.selectionStart, contentView.selectionEnd)
                val row = index?.let(readingRows::correctable)
                row?.let { (source, translation) -> { onTranslationCorrectionRequested(TranslationCorrectionRequest(source, translation)) } }
            })
        configureFloatingEnglishWordTap(contentView)
        return contentView
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun configureFloatingEnglishWordTap(textView: TextView) {
        val gesture = ReadingTap(ViewConfiguration.get(context).scaledTouchSlop.toFloat(),
            ViewConfiguration.getLongPressTimeout().toLong())
        textView.setOnTouchListener { _, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> gesture.begin(event.x, event.y, event.eventTime)
                MotionEvent.ACTION_MOVE -> gesture.move(event.x, event.y)
                MotionEvent.ACTION_UP -> if (gesture.end(event.x, event.y, event.eventTime) && !textView.hasSelection()) {
                    if (!dictionaryTapLookupEnabled) cancelFloatingWordLookup(dismissPreview = true) else {
                        val result = wordAndAnchor(textView, event.x, event.y)
                        if (result == null) cancelFloatingWordLookup(dismissPreview = true) else {
                            val (hit, anchor) = result
                            showFloatingWordHighlight(textView, hit)
                            startFloatingWordLookup(hit.word, anchor)
                        }
                    }
                }
                MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_POINTER_DOWN -> gesture.cancel()
            }
            // Android retains ownership of selection, native long press and scrolling.
            false
        }
    }

    private fun startFloatingWordLookup(word: String, anchor: Rect) {
        cancelFloatingWordLookup(dismissPreview = false)
        val requested = floatingWordRequestId
        val target = floatingContentView
        showFloatingWordPreview(anchor, FloatingWordLookupOutcome(word, null, null, null), loading = true)
        floatingWordLookupJob = ioScope.launch {
            val result = try { onFloatingWordLookupRequested(word) }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: Exception) { FloatingWordLookupOutcome(word, null, null, failure) }
            withContext(Dispatchers.Main.immediate) {
                if (requested == floatingWordRequestId && target === floatingContentView && floatingWindow.isShown()) {
                    showFloatingWordPreview(anchor, result, loading = false)
                }
            }
        }
    }

    private fun showFloatingWordHighlight(textView: TextView, hit: FloatingEnglishWordHit) {
        clearFloatingWordHighlight()
        if (textView.text !is Spannable) textView.setText(textView.text, TextView.BufferType.SPANNABLE)
        val chars = textView.text as? Spannable ?: return
        if (hit.start < 0 || hit.start >= hit.end || hit.end > chars.length) return
        val accent = translationActionAccentColor(theme, customBorder, customFg)
        val span = BackgroundColorSpan(translationActionMarkerColor(accent))
        chars.setSpan(span, hit.start, hit.end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        floatingWordHighlight = FloatingWordHighlight(textView, chars, span)
    }

    private fun clearFloatingWordHighlight() {
        val current = floatingWordHighlight ?: return
        floatingWordHighlight = null
        current.text.removeSpan(current.span)
        current.textView.invalidate()
    }

    private fun showFloatingWordPreview(anchor: Rect, outcome: FloatingWordLookupOutcome, loading: Boolean) {
        val content = floatingWordPreviewContent(outcome.word, outcome.translation, outcome.wordResult, loading,
            failed = outcome.error != null, loadingLabel = context.getString(R.string.word_card_loading),
            failedLabel = context.getString(R.string.floating_word_lookup_failed),
            notFoundLabel = context.getString(R.string.floating_word_lookup_not_found))
        val details = shouldShowFloatingWordDetailsAction(loading, outcome.hasDetails)
        floatingWindow.showWordPreview(anchor, content, onSpeak = floatingWordSpeechAction?.let { action ->
            { action.onToggle(outcome.word) }
        }, onOpenDetails = if (details) { { onFloatingWordDetailsRequested(outcome) } } else null,
            textSizeSp = textSizeSp.toFloat(), textStyle = overlayTextStyle, typeface = overlayTypeface,
            accentColor = translationActionAccentColor(theme, customBorder, customFg),
            onPreviewDismissed = ::readingWordDismissed)
    }

    private fun readingWordDismissed() {
        // A late network response for a dismissed word must not reopen the compact preview.
        cancelFloatingWordLookup(dismissPreview = false)
        clearFloatingWordHighlight()
    }

    private fun cancelFloatingWordLookup(dismissPreview: Boolean) {
        floatingWordRequestId++
        floatingWordLookupJob?.cancel()
        floatingWordLookupJob = null
        if (dismissPreview) {
            floatingWindow.dismissWordPreview()
            clearFloatingWordHighlight()
        }
    }

    private fun buildFloatingWindowText(pairs: List<Pair<String, String>>): CharSequence {
        return styledFloatingWindowText(
            pairs = pairs,
            mode = floatingWindowContentMode,
            textSizeSp = textSizeSp.toFloat(),
            foregroundColor = themeFgColor(),
            mutedColor = themeFgMutedColor(),
        )
    }

    private fun DraggableOverlayWindow.applySettings() {
        theme = this@OverlayManager.theme
        alpha = this@OverlayManager.alpha
        customBg = this@OverlayManager.customBg
        customFg = this@OverlayManager.customFg
        customBorder = this@OverlayManager.customBorder
        customBorderWidthDp = this@OverlayManager.customBorderWidthDp
    }

    fun showBlocks(
        blocks: List<Pair<TextBlock, String>>,
        orientation: TextOrientation = TextOrientation.HORIZONTAL_LTR,
        diagnosticId: Long? = null,
        adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
        followBlockOrientations: Boolean = false,
        pixelMaskPatchPipelineEnabled: Boolean = false,
        recognizedSourcePending: Boolean = false,
    ) {
        clearBlockResults()
        clearFloatingWindow()
        if (blocks.isEmpty()) return
        blocksDiagnosticId = diagnosticId
        if (ocrDebugRedBoxActive) {
            showOcrDebugBlocks(blocks, diagnosticId)
            return
        }
        val screen = physicalDisplaySize(context)
        val shiftX = regionOffset.x + offsetX
        val shiftY = regionOffset.y + offsetY
        val bounds = blocks.map { (source, _) -> with(source.boundingBox) {
            OverlayIntRect(left + shiftX, top + shiftY, right + shiftX, bottom + shiftY)
        } }
        val page = PositionedPage(bounds, screen.width, screen.height)
        val root = SourceObservationRoot(context) { sourceRootTouchActive = it }
        val adaptive = overlayStyleMode == OverlayStyleMode.ADAPTIVE
        root.alpha = if (adaptive) 1f else alpha
        val interactionPlan = translationBlockInteractionPlan(translationBlockInteractionMode)
        val metrics = context.resources.displayMetrics
        val lineHeight = maxOf(16, (textSizeSp * metrics.density * 1.3f * overlayTextStyle.lineSpacingMultiplier).toInt())
        val minimumColumn = ceil(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP,
            textSizeSp.toFloat(), metrics) * 1.15f).toInt() + 16
        val gap = pixels(8).coerceAtLeast(8)
        val prefix = diagnosticId.toDiagPrefix()
        VerticalDiagnosticLog.i("${prefix}overlay showBlocks count=${blocks.size} orientation=$orientation " +
            "screen=${page.width}x${page.height} region=($shiftX,$shiftY) placement=$placement " +
            "wrap=$allowWrap collision=$avoidCollision theme=$theme style=$overlayStyleMode textSizeSp=$textSizeSp")
        blocks.forEachIndexed { index, (source, translation) ->
            val box = bounds[index]
            val space = page.space(index, avoidCollision)
            val adaptiveStyle = if (adaptive) adaptiveStyles.getOrNull(index) else null
            val font = describeBlockStyle(source, adaptiveStyle, adaptive && pixelMaskPatchPipelineEnabled)
            if (adaptiveStyle != null && pixelMaskPatchPipelineEnabled) {
                blockPixelMaskFallbackBackgrounds[index] = adaptiveSurface(adaptiveStyle, source, entireBlock = true)
            }
            val direction = resolveOverlayBlockOrientation(orientation, source.layoutOrientation, followBlockOrientations)
            val vertical = direction == TextOrientation.VERTICAL_RTL || direction == TextOrientation.VERTICAL_LTR
            val rtl = direction == TextOrientation.VERTICAL_RTL || direction == TextOrientation.HORIZONTAL_RTL
            val turn = Math.floorMod(source.presentationRotationDegrees, 360)
            val rotated = if (turn != 0) OverlayPresentationGeometry.layout(box, turn) else null
            val logicalWidth = rotated?.width ?: box.width
            val logicalHeight = rotated?.height ?: box.height
            val fixedTop = when {
                vertical || adaptiveStyle != null || placement == OverlayPlacement.OVERLAP -> box.top
                placement == OverlayPlacement.ABOVE -> box.top - textSizeSp * 3 - 4
                else -> box.bottom + 2
            }
            val top = fixedTop.coerceAtLeast(0)
            val phase = resolveInitialAdaptiveTextLayoutPhase(translation,
                if (recognizedSourcePending) AdaptiveTextLayoutPhase.PLACEHOLDER else null)
            val slot = if (!vertical) null else if (adaptiveStyle == null) {
                verticalOverlaySlot(box, bounds, page.width, rtl, gap, minimumColumn)
            } else {
                val left = box.left.coerceIn(0, page.width - 1)
                VerticalOverlaySlot(left, box.right.coerceIn(left + 1, page.width))
            }
            val columnHeight = if (adaptiveStyle != null) logicalHeight else maxOf(box.height, lineHeight * 2 + 8)
            val view = if (vertical) {
                verticalBlockView(translation, rtl, columnHeight, font, phase) { target, snapshot ->
                    if (adaptiveStyle != null) {
                        val grew = turn == 0 && expandAdaptiveVerticalViewport(target, index, box, bounds,
                            page.width, rtl, gap, snapshot, prefix)
                        if (!grew) logAdaptiveVerticalTextSize(prefix, index, adaptiveStyle, snapshot)
                    }
                }
            } else {
                val bottom = if (placement == OverlayPlacement.ABOVE) box.top else space.bottom
                val maxLines = horizontalOverlayMaxLines(allowWrap, adaptiveStyle != null,
                    maxOf(lineHeight, bottom - fixedTop - gap), lineHeight)
                horizontalBlockView(translation, rtl, font, phase, maxLines,
                    if (turn == 90 || turn == 270) logicalWidth else space.width,
                    logicalWidth, logicalHeight) { target, snapshot ->
                    if (adaptiveStyle != null) {
                        val grew = turn == 0 && expandAdaptiveHorizontalViewport(target, index, top,
                            page.height, space.bottom, gap, snapshot, prefix)
                        if (!grew) logAdaptiveHorizontalTextSize(prefix, index, adaptiveStyle, snapshot)
                    }
                }
            }
            val layout = when {
                rotated != null -> {
                    view.pivotX = 0f
                    view.pivotY = 0f
                    view.rotation = turn.toFloat()
                    FrameLayout.LayoutParams(rotated.width, rotated.height, Gravity.TOP or Gravity.LEFT).apply {
                        leftMargin = rotated.left
                        topMargin = rotated.top
                    }
                }
                slot != null -> FrameLayout.LayoutParams(if (adaptiveStyle == null) slot.width else logicalWidth,
                    columnHeight, Gravity.TOP or if (rtl) Gravity.RIGHT else Gravity.LEFT).apply {
                    topMargin = top
                    if (rtl) rightMargin = page.width - slot.right else leftMargin = slot.left
                }
                else -> FrameLayout.LayoutParams(if (adaptiveStyle == null) -2 else logicalWidth,
                    if (adaptiveStyle == null) -2 else logicalHeight, Gravity.TOP or Gravity.LEFT).apply {
                    topMargin = top
                    leftMargin = box.left.coerceIn(0, page.width - 1)
                }
            }
            root.addView(view, layout)
            blockContents[index] = TranslationBlockContent(source.text, translation)
            blockViews[index] = view
            configureTranslationBlockView(index, view, interactionPlan)
            VerticalDiagnosticLog.i("${prefix}overlay layout block#${index + 1} sourceBox=${source.boundingBox.toDiagString()} " +
                "display=${box.toDiagString()} direction=$direction rotation=$turn size=${layout.width}x${layout.height} " +
                "left=${layout.leftMargin} right=${layout.rightMargin} top=${layout.topMargin} available=$space " +
                "region=${source.regionGranularity} sourceBoxes=${source.sourceBoxes.size} adaptive=$adaptiveStyle " +
                "src=${source.text.toDiagText()} dst=${translation.toDiagText()}")
            view.post {
                if (blockViews[index] === view) {
                    val xy = IntArray(2)
                    view.getLocationOnScreen(xy)
                    VerticalDiagnosticLog.i("${prefix}overlay measured block#${index + 1} screen=(${xy[0]},${xy[1]}) " +
                        "measured=${view.width}x${view.height}")
                }
            }
        }
        root.setOnClickListener { clear() }
        val params = newLayoutParams(focusable = interactionPlan.windowFocusable)
        val host = if (interactionPlan.useDecorViewActionModeHost) "dialog" else "window-manager"
        val result = if (interactionPlan.useDecorViewActionModeHost) showBlocksInActionModeDialog(root, params)
            else runCatching { addSourceView(root, params) }
        result.onSuccess {
            blocksView = root
            raisePerformanceOverlayAboveTranslation()
            VerticalDiagnosticLog.i("${prefix}overlay attached host=$host flags=${params.flags} screen=${page.width}x${page.height}")
        }.onFailure {
            clearBlockResults()
            VerticalDiagnosticLog.w(it, "${prefix}overlay attach failed host=$host")
        }
    }

    private data class BlockStyle(val adaptive: AdaptiveOverlayStyle?, val text: OverlayTextStyle,
        val color: Int, val sizeSp: Float, val surface: Drawable?)

    private fun describeBlockStyle(block: TextBlock, fitted: AdaptiveOverlayStyle?, usePixelMask: Boolean): BlockStyle {
        val color = fitted?.foregroundColor ?: themeFgColor()
        val plan = if (fitted == null && !usePixelMask) null
            else AdaptiveRegionRenderPolicy.resolve(block.regionGranularity, color, usePixelMask)
        val surface = when (plan?.backgroundMode) {
            null -> themeBg()
            AdaptiveRegionBackgroundMode.ERASE_SOURCE -> fitted?.let { adaptiveSurface(it, block, entireBlock = false) }
            AdaptiveRegionBackgroundMode.TRANSPARENT -> null
        }
        return BlockStyle(fitted, plan?.textStyle ?: overlayTextStyle, color, fitted?.maxTextSizeSp ?: textSizeSp.toFloat(), surface)
    }

    private fun verticalBlockView(value: String, rtl: Boolean, columnHeight: Int, style: BlockStyle,
        phase: AdaptiveTextLayoutPhase, measured: (VerticalTextView, AdaptiveVerticalTextFitSnapshot) -> Unit): View {
        val target = VerticalTextView(context)
        with(target) {
            text = value
            leftToRight = !rtl
            typeface = overlayTypeface
            applyTextStyle(style.text)
            background = style.surface
            setTextColor(style.color)
            setTextSizeSp(style.sizeSp)
            minimumHeight = columnHeight
            if (style.adaptive != null) {
                minimumReadableTextSizeSp = ADAPTIVE_MIN_TEXT_SIZE_SP.toFloat()
                minimumReadableTextSizeRatio = 0f
                adaptiveMaximumTextSizeSp = ADAPTIVE_MAX_TEXT_SIZE_SP.toFloat()
                adaptiveTextLayoutPhase = phase
                adaptiveTextFitEnabled = true
                onAdaptiveTextFitResolved = { measured(target, it) }
            } else setPadding(8, 4, 8, 4)
        }
        return target
    }

    private fun horizontalBlockView(value: String, rtl: Boolean, style: BlockStyle, phase: AdaptiveTextLayoutPhase,
        lines: Int, widthLimit: Int, sourceWidth: Int, sourceHeight: Int,
        measured: (StyledTranslationTextView, AdaptiveHorizontalTextLayoutSnapshot) -> Unit): View {
        val target = StyledTranslationTextView(context)
        with(target) {
            horizontalRightToLeft = rtl
            gravity = if (rtl) Gravity.END else Gravity.START
            setTranslationText(value)
            setTextColor(style.color)
            textSize = style.sizeSp
            background = style.surface
            applyOverlayTextStyle(style.text, overlayTypeface, baseLineSpacingMultiplier = 1.05f)
            if (rtl) {
                gravity = (gravity and Gravity.VERTICAL_GRAVITY_MASK) or Gravity.END
                textAlignment = View.TEXT_ALIGNMENT_GRAVITY
            }
            setSingleLine(!allowWrap)
            maxLines = lines
            maxWidth = widthLimit
            isHorizontalFadingEdgeEnabled = false
            if (!allowWrap) {
                isSelected = true
                isFocusableInTouchMode = true
                isFocusable = true
                marqueeRepeatLimit = -1
                ellipsize = android.text.TextUtils.TruncateAt.MARQUEE
            } else {
                ellipsize = null
                if (style.adaptive != null) {
                    adaptiveTextFitEnabled = true
                    adaptiveTextLayoutPhase = phase
                    val maximum = if (phase == AdaptiveTextLayoutPhase.PLACEHOLDER) style.sizeSp else ADAPTIVE_MAX_TEXT_SIZE_SP.toFloat()
                    adaptiveAutoSizeMaxSp(maximum)?.let {
                        setAutoSizeTextTypeUniformWithConfiguration(ADAPTIVE_MIN_TEXT_SIZE_SP, it, 1, TypedValue.COMPLEX_UNIT_SP)
                    }
                    onAdaptiveTextLayoutResolved = { measured(target, it) }
                }
            }
            if (style.adaptive == null && placement == OverlayPlacement.OVERLAP) {
                minWidth = minOf(sourceWidth, widthLimit)
                minHeight = sourceHeight
                setPadding(8, 4, 8, 4)
            }
        }
        return target
    }

    private fun showBlocksInActionModeDialog(root: View, params: WindowManager.LayoutParams): Result<Unit> {
        val dialog = try { Dialog(context, R.style.Theme_ClickTranslate_Transparent) }
        catch (unavailable: RuntimeException) { return Result.failure(unavailable) }
        try {
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
            dialog.setCancelable(false)
            val window = requireNotNull(dialog.window)
            window.setType(params.type)
            window.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)
            window.addFlags(WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL)
            window.attributes = window.attributes.also { attributes ->
                attributes.gravity = params.gravity
                attributes.width = params.width
                attributes.height = params.height
                attributes.dimAmount = 0f
                attributes.allowOverlayInDisplayCutout()
                if (Build.VERSION.SDK_INT >= 30) {
                    attributes.fitInsetsTypes = 0
                    attributes.fitInsetsSides = 0
                }
            }
            dialog.setContentView(root)
            WindowCompat.setDecorFitsSystemWindows(window, false)
            val decor = window.decorView
            decor.setBackgroundColor(Color.TRANSPARENT)
            sourceVisibility.track(root, View.VISIBLE)
            sourceVisibility.track(decor, View.VISIBLE)
            dialog.show()
            sourceVisibility.setDesired(decor, View.VISIBLE)
            window.setLayout(params.width, params.height)
            blocksDialog = dialog
            return Result.success(Unit)
        } catch (unavailable: RuntimeException) {
            sourceVisibility.untrack(root)
            dialog.window?.decorView?.let(sourceVisibility::untrack)
            try { dialog.dismiss() } catch (_: RuntimeException) { }
            return Result.failure(unavailable)
        }
    }

    private fun showOcrDebugBlocks(blocks: List<Pair<TextBlock, String>>, diagnosticId: Long?) {
        val screen = physicalDisplaySize(context)
        val host = SourceObservationRoot(context) { sourceRootTouchActive = it }
        host.setOnClickListener { clear() }
        val border = 0xFFFF2020.toInt()
        val pad = maxOf(2, pixels(3))
        blocks.forEachIndexed { index, (block, translation) ->
            val state = OcrDebugBlockState(block.text, ocrDebugShowSourceText, ocrDebugShowTranslation)
            val label = TextView(context).apply {
                tag = state
                textSize = 10f
                maxLines = 8
                setTextColor(border)
                setPadding(pad, pad, pad, pad)
                background = GradientDrawable().apply { setColor(Color.TRANSPARENT); setStroke(maxOf(2,pixels(2)),border) }
            }
            setDebugText(label, state, translation)
            val box = block.boundingBox
            val width = maxOf(1, screen.width)
            val height = maxOf(1, screen.height)
            val left = (box.left + regionOffset.x).coerceIn(0, width - 1)
            val top = (box.top + regionOffset.y).coerceIn(0, height - 1)
            val right = (box.right + regionOffset.x).coerceIn(left + 1, width)
            val bottom = (box.bottom + regionOffset.y).coerceIn(top + 1, height)
            host.addView(label, FrameLayout.LayoutParams(right-left, bottom-top, Gravity.TOP or Gravity.LEFT).apply {
                leftMargin = left
                topMargin = top
            })
            blockViews[index] = label
        }
        if (attachFeedback(host, newLayoutParams())) {
            blocksView = host
            raisePerformanceOverlayAboveTranslation()
            VerticalDiagnosticLog.i("${diagnosticId.toDiagPrefix()}overlay OCR debug boxes=${blocks.size} " +
                "source=$ocrDebugShowSourceText translation=$ocrDebugShowTranslation")
        } else clearBlockResults()
    }

    private fun setDebugText(label: TextView, state: OcrDebugBlockState, translation: String) {
        val value = debugBoxLabel(state, translation)
        label.text = value
        label.contentDescription = value.ifBlank { context.getString(R.string.ocr_debug_box_only) }
    }

    private fun debugBoxLabel(state: OcrDebugBlockState, translation: String): String =
        OcrDebugBoxLabelFormatter.format(
            source = state.source,
            translation = translation,
            showSource = state.showSource,
            showTranslation = state.showTranslation,
            sourceLabel = context.getString(R.string.ocr_debug_source_label),
            translationLabel = context.getString(R.string.ocr_debug_translation_label),
        )

    @SuppressLint("ClickableViewAccessibility")
    private fun configureTranslationBlockView(index: Int, view: View, plan: TranslationBlockInteractionPlan) {
        view.isClickable = true
        if (plan.enableNativeTextSelection && view is TextView) {
            view.setTextIsSelectable(true)
            view.isFocusableInTouchMode = true
            if (plan.enableSelectedTextSpeech) view.enableSelectionSpeech(
                label = context.getString(R.string.word_card_speak_selection),
                isEnabled = { translationBlockSelectionSpeechAction != null },
                onSpeak = { selectedText -> translationBlockSelectionSpeechAction?.onStart?.invoke(selectedText) },
                correctionLabel = context.getString(R.string.translation_correction_action),
                correctionAction = { selectedBlockCorrection(index) })
            view.setOnTouchListener { target, touch ->
                if (touch.actionMasked == MotionEvent.ACTION_DOWN && !target.hasFocus()) target.requestFocus()
                if (touch.actionMasked != MotionEvent.ACTION_MOVE) {
                    VerticalDiagnosticLog.i("${blocksDiagnosticId.toDiagPrefix()}overlay selection block#${index + 1} " +
                        "action=${touch.actionMasked} focus=${target.hasFocus()} bounds=${view.selectionStart}..${view.selectionEnd}")
                }
                false
            }
        } else {
            view.isLongClickable = false
            view.setOnLongClickListener(null)
            view.isFocusableInTouchMode = false
            view.isFocusable = false
        }
        if (plan.openCopyPanelOnBlockTap) {
            view.setOnClickListener {
                val row = blockContents[index] ?: return@setOnClickListener
                if (isTranslationBlockTextActionable(row.translation))
                    onTranslationBlockDetailRequested(row.source, row.translation)
            }
        } else view.setOnClickListener { clear() }
        updateTranslationBlockActionState(index)
    }

    private fun selectedBlockCorrection(index: Int): (() -> Unit)? {
        val row = blockContents[index] ?: return null
        if (!isTranslationCorrectionActionAvailable(index !in blockStreamingUpdateCounts, row.source, row.translation)) return null
        val correction = TranslationCorrectionRequest(row.source, row.translation)
        return { onTranslationCorrectionRequested(correction) }
    }

    private fun updateTranslationBlockActionState(index: Int) {
        val target = blockViews[index]?.takeIf { it.isClickable } ?: return
        val text = blockContents[index]?.translation ?: return
        val label = if (translationBlockInteractionMode == TranslationBlockInteractionMode.OPEN_COPY_PANEL)
            R.string.translation_block_open_panel_accessibility else R.string.translation_block_direct_accessibility
        target.contentDescription = if (isTranslationBlockTextActionable(text)) context.getString(label, text) else text
    }

    fun applyTranslationCorrection(draft: TranslationCorrectionDraft) {
        for ((index, block) in blockContents) if (block.source == draft.observedSource) {
            block.source = draft.correctedSource
            updateBlockText(index, draft.correctedTranslation)
        }
        if (readingRows.correct(draft.observedSource, draft.correctedSource, draft.correctedTranslation))
            floatingContentView?.let(::renderReadingText)
    }

    private fun expandAdaptiveVerticalViewport(view: VerticalTextView, blockIndex: Int, sourceRect: OverlayIntRect,
        allRects: List<OverlayIntRect>, screenWidth: Int, rightToLeft: Boolean, minGapPx: Int,
        snapshot: AdaptiveVerticalTextFitSnapshot, diagPrefix: String): Boolean {
        if (!snapshot.overflow || snapshot.phase != AdaptiveTextLayoutPhase.FINAL) return false
        val layout = view.layoutParams as? FrameLayout.LayoutParams ?: return false
        val width = if (layout.width > 0) layout.width else maxOf(1,view.width)
        val space = adaptiveVerticalOverflowSlot(sourceRect, allRects, screenWidth, rightToLeft, minGapPx, snapshot.requiredWidthPx)
        if (space.width <= width) return false
        layout.width = space.width
        layout.gravity = Gravity.TOP or if (rightToLeft) Gravity.RIGHT else Gravity.LEFT
        layout.leftMargin = if (rightToLeft) 0 else space.left
        layout.rightMargin = if (rightToLeft) maxOf(0, screenWidth - space.right) else 0
        view.layoutParams = layout
        VerticalDiagnosticLog.i("${diagPrefix}adaptive expand block#${blockIndex + 1} axis=V old=$width " +
            "slot=$space requested=${snapshot.requiredWidthPx}")
        return true
    }

    private fun expandAdaptiveHorizontalViewport(view: StyledTranslationTextView, blockIndex: Int, topPx: Int,
        screenHeight: Int, lowerBoundaryPx: Int, gapPx: Int, snapshot: AdaptiveHorizontalTextLayoutSnapshot,
        diagPrefix: String): Boolean {
        if (!snapshot.overflow || snapshot.phase != AdaptiveTextLayoutPhase.FINAL) return false
        val layout = view.layoutParams as? FrameLayout.LayoutParams ?: return false
        val height = if (layout.height > 0) layout.height else maxOf(1, view.height)
        val room = adaptiveHorizontalOverflowHeight(height, snapshot.contentHeightPx, snapshot.layoutHeightPx,
            topPx, screenHeight, lowerBoundaryPx, gapPx)
        if (room <= height) return false
        layout.height = room
        view.layoutParams = layout
        VerticalDiagnosticLog.i("${diagPrefix}adaptive expand block#${blockIndex + 1} axis=H old=$height " +
            "new=$room requested=${snapshot.layoutHeightPx} lowerBoundary=$lowerBoundaryPx")
        return true
    }

    private fun fitDensity(style: AdaptiveOverlayStyle): Float = style.textSizeEstimate.scaledDensity.takeIf { it > 0f }
        ?: maxOf(1f, context.resources.displayMetrics.density * context.resources.configuration.fontScale)

    private fun logAdaptiveHorizontalTextSize(diagPrefix: String, blockIndex: Int, style: AdaptiveOverlayStyle,
        snapshot: AdaptiveHorizontalTextLayoutSnapshot) {
        val scale = fitDensity(style)
        val ratio = if (snapshot.contentHeightPx > 0) snapshot.layoutHeightPx.toFloat() / snapshot.contentHeightPx else 0f
        VerticalDiagnosticLog.i("${diagPrefix}adaptive textSize block#${blockIndex + 1} axis=H source=${style.textSizeEstimate.source} " +
            "sourceEstimateSp=${style.maxTextSizeSp} finalSp=${snapshot.finalTextSizePx / scale} " +
            "autoRangeSp=$ADAPTIVE_MIN_TEXT_SIZE_SP..${snapshot.autoSizeMaxTextSizePx / scale} heightFill=$ratio snapshot=$snapshot")
    }

    private fun logAdaptiveVerticalTextSize(diagPrefix: String, blockIndex: Int, style: AdaptiveOverlayStyle,
        snapshot: AdaptiveVerticalTextFitSnapshot) {
        val scale = fitDensity(style)
        val ratio = if (snapshot.contentWidthPx > 0) snapshot.requiredWidthPx.toFloat() / snapshot.contentWidthPx else 0f
        VerticalDiagnosticLog.i("${diagPrefix}adaptive textSize block#${blockIndex + 1} axis=V source=${style.textSizeEstimate.source} " +
            "sourceEstimateSp=${style.maxTextSizeSp} rangeSp=${snapshot.minTextSizePx / scale}..${snapshot.maxTextSizePx / scale} " +
            "startSp=${snapshot.initialTextSizePx / scale} finalSp=${snapshot.finalTextSizePx / scale} widthFill=$ratio snapshot=$snapshot")
    }

    internal fun updateBlockText(index: Int, text: String, phase: AdaptiveTextLayoutPhase = AdaptiveTextLayoutPhase.FINAL) {
        val target = blockViews[index] ?: return
        blockContents[index]?.translation = text
        val update = PendingOverlayTextUpdate(text, phase)
        if (phase != AdaptiveTextLayoutPhase.STREAMING) {
            val frame = blockFrameUpdateCoalescers.remove(index)
            frame?.discardPending()
            val partials = blockStreamingUpdateCounts.remove(index) ?: 0
            VerticalDiagnosticLog.i("${blocksDiagnosticId.toDiagPrefix()}overlay updateBlockText #${index + 1} phase=$phase " +
                "pending=$partials rendered=${frame?.stats()?.published ?: 0} ${text.toDiagText()}")
            applyBlockText(index, update)
            return
        }
        blockStreamingUpdateCounts[index] = (blockStreamingUpdateCounts[index] ?: 0) + 1
        val frame = blockFrameUpdateCoalescers.getOrPut(index) {
            LatestFrameUpdateCoalescer({ target.postOnAnimation(it) }) { next ->
                if (blockViews[index] === target) applyBlockText(index, next)
            }
        }
        frame.submit(update)
    }

    /**
     * Replaces successfully repaired adaptive blocks with transparent, shape-aware bitmap patches.
     *
     * Patch bounds use capture coordinates, so only [regionOffset] is applied. User text offsets
     * must not move the repaired pixels away from the source glyphs they cover.
     */
    internal fun showShapeAwareBubblePatches(patches: List<ShapeAwareBubblePatch>,
        fallbackBlockIndices: Set<Int> = emptySet(), diagnosticId: Long? = null): Int {
        val layer = blocksView as? FrameLayout ?: return 0
        if (overlayStyleMode != OverlayStyleMode.ADAPTIVE) return 0
        clearBubblePatches(restoreFallback = true)
        val covered = mutableSetOf<Int>()
        val prefix = diagnosticId.toDiagPrefix()
        for (patch in patches) {
            val view = addBubbleImage(layer, patch, prefix) ?: continue
            bubblePatchViews.add(view)
            covered.addAll(patch.blockIndices)
            if (patch.replacesBlockViews) bubblePatchHiddenBlockIndices.addAll(patch.blockIndices)
        }
        val unresolved = AdaptivePatchFallbackPolicy.unresolvedBlockIndices(fallbackBlockIndices, covered)
        for ((index, view) in blockViews) {
            if (index in bubblePatchHiddenBlockIndices) view.visibility = View.INVISIBLE
            else {
                if (index in unresolved) blockPixelMaskFallbackBackgrounds[index]?.let {
                    view.background = it
                    bubblePatchFallbackBlockIndices.add(index)
                }
                view.bringToFront()
            }
        }
        VerticalDiagnosticLog.i("${prefix}adaptive patch coverage displayed=${bubblePatchViews.size} covered=$covered " +
            "fallback=${bubblePatchFallbackBlockIndices.sorted()} missing=${unresolved - bubblePatchFallbackBlockIndices}")
        return bubblePatchViews.size
    }

    private fun addBubbleImage(layer: FrameLayout, patch: ShapeAwareBubblePatch, prefix: String): ImageView? {
        val displayBounds = patch.displayBounds()
        val position = FrameLayout.LayoutParams(displayBounds.width, displayBounds.height, Gravity.TOP or Gravity.LEFT).apply {
            leftMargin = displayBounds.left + regionOffset.x
            topMargin = displayBounds.top + regionOffset.y
        }
        // ImageView scales the original pixels in its draw pass. A second full-size CPU bitmap is unnecessary.
        val picture = try { Bitmap.createBitmap(patch.pixels, patch.bounds.width, patch.bounds.height, Bitmap.Config.ARGB_8888) }
        catch (exhausted: OutOfMemoryError) {
            VerticalDiagnosticLog.w(exhausted, "${prefix}not enough memory for patch ${patch.modelBubbleIndex}")
            return null
        }
        try {
            picture.density = Bitmap.DENSITY_NONE
            val drawable = android.graphics.drawable.BitmapDrawable(context.resources, picture).apply { isFilterBitmap = true }
            val image = ImageView(context).apply {
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                scaleType = ImageView.ScaleType.FIT_XY
                setImageDrawable(drawable)
            }
            layer.addView(image, if (patch.replacesBlockViews) -1 else 0, position)
            VerticalDiagnosticLog.i("${prefix}adaptive patch ${patch.role} model=${patch.modelBubbleIndex} bounds=$displayBounds " +
                "px=${picture.width}x${picture.height} blocks=${patch.blockIndices}")
            return image
        } catch (failed: RuntimeException) {
            // An image which reached RenderThread is retired by Android when the display list releases it.
            VerticalDiagnosticLog.w(failed, "${prefix}could not display patch ${patch.modelBubbleIndex}")
            return null
        }
    }

    private fun applyBlockText(index: Int, update: PendingOverlayTextUpdate) {
        when (val view = blockViews[index]) {
            is StyledTranslationTextView -> {
                if (view.adaptiveTextFitEnabled && view.adaptiveTextLayoutPhase == AdaptiveTextLayoutPhase.PLACEHOLDER &&
                    update.phase != AdaptiveTextLayoutPhase.PLACEHOLDER) {
                    view.setAutoSizeTextTypeUniformWithConfiguration(ADAPTIVE_MIN_TEXT_SIZE_SP, ADAPTIVE_MAX_TEXT_SIZE_SP,
                        1, TypedValue.COMPLEX_UNIT_SP)
                }
                view.adaptiveTextLayoutPhase = update.phase
                view.setTranslationText(update.text)
            }
            is VerticalTextView -> { view.adaptiveTextLayoutPhase = update.phase; view.text = update.text }
            is TextView -> {
                val state = view.tag as? OcrDebugBlockState
                if (state == null) view.text = update.text else setDebugText(view, state, update.text)
            }
            else -> return
        }
        updateTranslationBlockActionState(index)
    }

    fun hasBlockingLoopResult(): Boolean =
        blocksView != null && blockViews.isNotEmpty()

    private fun handleFloatingWindowUserDismiss() {
        performPlaybackOverlayDismiss(
            stopPlayback = onFloatingWindowDismissed,
            clearOverlay = ::clear,
        ).onFailure { error ->
            Timber.w(error, "Failed to stop TTS when floating window was dismissed")
        }
    }

    private fun clearBlocksAndLoading() {
        clearLoading()
        clearBlockResults()
    }

    private fun clearBlockResults() {
        dismissError()
        clearBubblePatches(restoreFallback = false)
        sourceRootTouchActive = false
        val host = blocksView
        val dialog = blocksDialog
        blocksDialog = null
        blocksView = null
        if (dialog == null) discardFeedback(host) else {
            host?.let(sourceVisibility::untrack)
            dialog.window?.decorView?.let(sourceVisibility::untrack)
            try { dialog.dismiss() } catch (failure: RuntimeException) { Timber.d(failure, "Block window was already closed") }
        }
        blockViews.clear()
        blockContents.clear()
        blockPixelMaskFallbackBackgrounds.clear()
        blockFrameUpdateCoalescers.values.forEach { it.discardPending() }
        blockFrameUpdateCoalescers.clear()
        blockStreamingUpdateCounts.clear()
        blocksDiagnosticId = null
    }

    private fun clearBubblePatches(restoreFallback: Boolean) {
        for (image in bubblePatchViews) {
            (image.parent as? FrameLayout)?.removeView(image)
            image.setImageDrawable(null)
        }
        bubblePatchViews.clear()
        if (restoreFallback) {
            for (index in bubblePatchHiddenBlockIndices) blockViews[index]?.visibility = View.VISIBLE
            for (index in bubblePatchFallbackBlockIndices) blockViews[index]?.background = null
        }
        bubblePatchHiddenBlockIndices.clear()
        bubblePatchFallbackBlockIndices.clear()
    }

    private fun clearFloatingWindow() {
        cancelFloatingWordLookup(dismissPreview = true)
        discardReadingFrame()
        floatingContentView = null
        readingRows.replace(emptyList(), streaming = false)
        floatingWindow.hide()
    }

    fun clear() {
        clearBlocksAndLoading()
        clearFloatingWindow()
    }

    /** Clears transient capture chrome while allowing a persistent floating result to stay put. */
    fun clearForCapture(preserveFloatingWindow: Boolean) {
        clearBlocksAndLoading()
        if (!preserveFloatingWindow) clearFloatingWindow()
        setPerformanceOverlayHiddenForCapture(hidden = true)
    }

    private fun newLayoutParams(focusable: Boolean = false): WindowManager.LayoutParams {
        val screen = physicalDisplaySize(context)
        val flags = WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
        return WindowManager.LayoutParams(screen.width, screen.height, overlayType,
            if (focusable) flags else flags or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT).apply {
            // OCR boxes, physical touch and window offsets all use display-left as their origin in RTL too.
            gravity = Gravity.TOP or Gravity.LEFT
            allowOverlayInDisplayCutout()
            if (Build.VERSION.SDK_INT >= 30) {
                fitInsetsTypes = 0
                fitInsetsSides = 0
            }
        }
    }

    private fun String.toDiagText(): String =
        "len=$length text=\"${VerticalDiagnosticLog.text(this)}\""

    private fun Rect.toDiagString(): String =
        "($left,$top,$right,$bottom)"

    private fun OverlayIntRect.toDiagString(): String =
        "($left,$top,$right,$bottom)"

    private fun Long?.toDiagPrefix(): String = this?.let { "capture#$it " } ?: ""

    private fun themeFgColor(): Int =
        dev.clickn.translate.data.builtInOverlayPalette(theme)?.foreground ?: customFg

    private fun themeFgMutedColor(): Int =
        dev.clickn.translate.data.builtInOverlayPalette(theme)?.muted ?: ((customFg and 0xFFFFFF) or 0x99000000.toInt())

    private fun themeBg(): GradientDrawable {
        val result = GradientDrawable()
        result.cornerRadius = 8f
        result.setColor(dev.clickn.translate.data.builtInOverlayPalette(theme)?.background ?: customBg)
        when (theme) {
            OverlayTheme.AMBER_GOLD -> result.setStroke(2, 0xFFE3B65B.toInt())
            OverlayTheme.PAPER_LIGHT -> result.setStroke(1, 0xFF604426.toInt())
            OverlayTheme.FROST_GLASS -> result.setStroke(1, 0xFF93C5FD.toInt())
            OverlayTheme.CUSTOM -> if (customBorderWidthDp > 0) {
                val density = context.resources.displayMetrics.density
                val width = pixels(customBorderWidthDp)
                when (customBorderStyle) {
                    BorderStyle.DASHED -> result.setStroke(width, customBorder, density * 8, density * 5)
                    BorderStyle.DOTTED -> result.setStroke(width, customBorder, density * 2, density * 3)
                    else -> result.setStroke(width, customBorder)
                }
            }
            else -> Unit
        }
        return result
    }

    private fun adaptiveSurface(style: AdaptiveOverlayStyle, block: TextBlock, entireBlock: Boolean): Drawable {
        fun Rect.toOverlay() = OverlayIntRect(left,top,right,bottom)
        val box = block.boundingBox
        val local = if (entireBlock) adaptiveFallbackEraseRects(box.toOverlay())
            else adaptiveEraseRects(box.toOverlay(), block.sourceBoxes.map { it.toOverlay() })
        val surfaces = OverlayPresentationGeometry.captureLocalRectsToView(local, box.width(), box.height(), block.presentationRotationDegrees)
        return AdaptiveEraseDrawable(style.backgroundColor, surfaces)
    }

}

internal fun cutoutModeLogLabel(mode: Int?): String = mode?.toString() ?: "unsupported"

/** Monotonic deadline keeps the capture on time even if rendering delays a tick. */
internal class OverlayCountdown(private val now: () -> Long, private val post: (Long, Runnable) -> Unit,
    private val remove: (Runnable) -> Unit) {
    private var pending: Runnable? = null

    fun cancel() {
        pending?.let(remove)
        pending = null
    }

    fun start(seconds: Int, display: (Int) -> Unit, detach: () -> Unit, finish: () -> Unit) {
        cancel()
        val deadline = now() + seconds.coerceAtLeast(0).toLong() * 1000L
        fun schedule(delay: Long, action: () -> Unit) {
            val task = object : Runnable {
                override fun run() {
                    if (pending !== this) return
                    pending = null
                    action()
                }
            }
            pending = task
            post(delay, task)
        }
        fun advance() {
            val remaining = deadline - now()
            if (remaining <= 0) {
                detach()
                schedule(80, finish)
            } else {
                val secondsLeft = ((remaining + 999) / 1000).toInt()
                display(secondsLeft)
                schedule(remaining - (secondsLeft - 1L) * 1000, ::advance)
            }
        }
        advance()
    }
}

/** A final row unlocks correction immediately. Other rows keep streaming until their own final result. */
internal class FloatingTranslations {
    private val rows = ArrayList<Pair<String, String>>()
    private val unfinished = HashSet<Int>()
    val pairs: List<Pair<String, String>> get() = rows

    fun replace(values: List<Pair<String, String>>, streaming: Boolean) {
        rows.clear()
        rows.addAll(values)
        unfinished.clear()
        if (streaming) unfinished.addAll(rows.indices)
    }

    fun phase() = if (unfinished.isEmpty()) AdaptiveTextLayoutPhase.FINAL else AdaptiveTextLayoutPhase.STREAMING
    fun finish() = unfinished.clear()

    fun update(index: Int, translation: String, phase: AdaptiveTextLayoutPhase): Boolean {
        val row = rows.getOrNull(index) ?: return false
        if (phase == AdaptiveTextLayoutPhase.STREAMING && index !in unfinished) return false
        val phaseChanged = phase == AdaptiveTextLayoutPhase.FINAL && unfinished.remove(index)
        if (row.second == translation) return phaseChanged
        rows[index] = row.first to translation
        return true
    }

    fun correctable(index: Int): Pair<String, String>? = rows.getOrNull(index)?.takeIf { (source, translation) ->
        isTranslationCorrectionActionAvailable(index !in unfinished, source, translation)
    }

    fun correct(source: String, correctedSource: String, translation: String): Boolean {
        var matched = false
        for (index in rows.indices) if (rows[index].first == source) {
            rows[index] = correctedSource to translation
            unfinished.remove(index)
            matched = true
        }
        return matched
    }
}

/** Neighbor search is indexed once per page; capture-local rectangles have already been mapped to the display. */
internal class PositionedPage(private val boxes: List<OverlayIntRect>, width: Int, height: Int) {
    data class Space(val width: Int, val bottom: Int)
    val width = width.coerceAtLeast(1)
    val height = height.coerceAtLeast(1)
    private val byTop = boxes.indices.sortedBy { boxes[it].top }

    private fun firstFrom(top: Int): Int {
        var first = 0
        var end = byTop.size
        while (first < end) {
            val mid = first + (end - first) / 2
            if (boxes[byTop[mid]].top < top) first = mid + 1 else end = mid
        }
        return first
    }

    fun space(index: Int, avoidCollision: Boolean): Space {
        val box = boxes[index]
        val start = box.left.coerceIn(0, width - 1)
        val usable = (width - start - 8).coerceAtLeast(1)
        if (!avoidCollision) return Space(usable, height)
        val tolerance = (1.5 * box.height).toInt().coerceAtLeast(30)
        var right = width
        var n = firstFrom(box.top - tolerance)
        while (n < byTop.size) {
            val neighborIndex = byTop[n++]
            val other = boxes[neighborIndex]
            if (other.top > box.top + tolerance) break
            if (neighborIndex != index && other != box && other.left > box.right - 10) right = minOf(right, other.left)
        }
        val lineWidth = (right - start - 8).coerceAtLeast(maxOf(120, box.width)).coerceAtMost(usable)
        val lineEnd = start + lineWidth
        var lower = height
        n = firstFrom(box.bottom - 3)
        while (n < byTop.size) {
            val neighborIndex = byTop[n++]
            val other = boxes[neighborIndex]
            if (other.top >= height) break
            if (neighborIndex != index && other != box && other.right > start && other.left < lineEnd) {
                lower = other.top.coerceAtLeast(0)
                break
            }
        }
        return Space(lineWidth, lower)
    }
}

/**
 * TextView returns the nearest *caret*, which can lie after a word or before the next
 * one. Intersect the actual glyph selection with the tapped line before opening a card.
 * The same selection path keeps mixed-direction and wrapped text anchored on that line.
 */
internal fun wordAndAnchor(textView: TextView, x: Float, y: Float): Pair<FloatingEnglishWordHit, Rect>? {
    val layout = textView.layout ?: return null
    if (x < textView.totalPaddingLeft || x >= textView.width - textView.totalPaddingRight ||
        y < textView.totalPaddingTop || y >= textView.height - textView.totalPaddingBottom) return null
    val horizontal = textView.totalPaddingLeft - textView.scrollX
    val vertical = textView.totalPaddingTop - textView.scrollY
    val localX = x - horizontal
    val localY = y - vertical
    if (localY < 0f || localY >= layout.height) return null
    val line = layout.getLineForVertical(localY.toInt())
    val start = layout.getLineStart(line)
    val end = layout.getLineVisibleEnd(line)
    val clip = Region(
        maxOf(textView.scrollX, floor(layout.getLineLeft(line)).toInt()), layout.getLineTop(line),
        minOf(textView.width - textView.totalPaddingRight - horizontal, ceil(layout.getLineRight(line)).toInt()),
        layout.getLineBottom(line),
    )
    if (!clip.contains(localX.toInt(), localY.toInt())) return null
    val path = Path()
    val selection = Region()
    fun select(first: Int, limit: Int): Boolean {
        path.reset()
        layout.getSelectionPath(first, limit, path)
        return selection.setPath(path, clip) && selection.contains(localX.toInt(), localY.toInt())
    }
    val caret = textView.getOffsetForPosition(x, y)
    for (offset in intArrayOf(caret, caret - 1)) {
        if (offset !in start until end || !select(offset, offset + 1)) continue
        val hit = floatingEnglishWordAt(textView.text, offset) ?: return null
        if (!select(maxOf(start, hit.start), minOf(end, hit.end))) return null
        val origin = IntArray(2).also(textView::getLocationInWindow)
        return hit to selection.bounds.apply { this.offset(origin[0] + horizontal, origin[1] + vertical) }
    }
    return null
}

internal fun lookupTapDuration(elapsedMs: Long, longPressMs: Long) = elapsedMs in 0 until longPressMs

/** Once a gesture exceeds touch slop or involves several fingers, ignore it even if it ends at its origin. */
internal class ReadingTap(private val slop: Float, private val timeout: Long) {
    private var started: Long? = null
    private var x = 0f
    private var y = 0f
    fun begin(x: Float, y: Float, time: Long) {
        this.x = x
        this.y = y
        started = time
    }
    fun move(x: Float, y: Float) {
        if (abs(x-this.x) > slop || abs(y-this.y) > slop) cancel()
    }
    fun end(x: Float, y: Float, time: Long): Boolean {
        move(x,y)
        val at = started ?: return false
        cancel()
        return lookupTapDuration(time - at, timeout)
    }
    fun cancel() { started = null }
}
