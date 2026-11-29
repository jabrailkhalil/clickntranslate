package dev.clickn.translate.overlay

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.os.Build
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.OverlayFontPolicy
import dev.clickn.translate.data.Settings
import java.io.File

/** A result surface measures inside its host on every pass. Rotation, cutouts and keyboard changes
 * affect the scrollable content before the fixed title or action row loses space. */
internal class ResultPanelSurface(private val context: Context, private val close: () -> Unit) {
    val density = context.resources.displayMetrics.density
    fun px(dp: Int) = (density * dp).toInt()
    val shell: FrameLayout
    val panel: LinearLayout
    val backdrop: FrameLayout
    private var insets = initialInsets()
    private fun initialInsets(): TranslationCardSafeInsets {
        if (Build.VERSION.SDK_INT < 30) return TranslationCardSafeInsets()
        return try {
            val metrics = context.getSystemService(WindowManager::class.java).currentWindowMetrics
            val safe = metrics.windowInsets.getInsetsIgnoringVisibility(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            TranslationCardSafeInsets(safe.left, safe.top, safe.right, safe.bottom)
        } catch (failure: RuntimeException) { TranslationCardSafeInsets() }
    }
    init {
        panel = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        shell = FrameLayout(context).apply {
            setPadding(px(16), px(12), px(16), px(12))
            isClickable = true
            addView(panel, FrameLayout.LayoutParams(-1, -2))
        }
        backdrop = object : FrameLayout(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val width = MeasureSpec.getSize(widthMeasureSpec)
                val height = MeasureSpec.getSize(heightMeasureSpec)
                val spec = translationCardLayoutSpec(width, height, insets)
                setMeasuredDimension(width, height)
                shell.measure(MeasureSpec.makeMeasureSpec(spec.shellWidthPx(), MeasureSpec.EXACTLY),
                    MeasureSpec.makeMeasureSpec(spec.cardHeightPx(0), MeasureSpec.AT_MOST))
                for (index in 0 until childCount) {
                    val child = getChildAt(index)
                    if (child !== shell && child.visibility != View.GONE)
                        measureChildWithMargins(child, widthMeasureSpec, 0, heightMeasureSpec, 0)
                }
            }
        }
        backdrop.setPadding(insets.left, insets.top, insets.right, insets.bottom)
        backdrop.setBackgroundColor(0x55000000)
        backdrop.setOnClickListener { close() }
        backdrop.addView(shell, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        ViewCompat.setOnApplyWindowInsetsListener(backdrop) { view, value ->
            val safe = value.getInsetsIgnoringVisibility(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            val updated = TranslationCardSafeInsets(safe.left, safe.top, safe.right, safe.bottom)
            if (updated != insets) {
                insets = updated
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
                view.requestLayout()
            }
            value
        }
    }
    fun body(content: LinearLayout) {
        val scrollView = ScrollView(context).apply { addView(content) }
        panel.addView(scrollView, LinearLayout.LayoutParams(-1, -2, 1f))
    }
}

internal fun resultTypeface(context: Context, settings: Settings): Typeface? {
    val file = OverlayFontPolicy.normalizeStoredFileName(settings.overlayFontFileName) ?: return null
    return runCatching { Typeface.Builder(File(context.filesDir.resolve(OverlayFontPolicy.FONT_DIR_NAME), file)).build() }.getOrNull()
}

internal fun resultSpeaker(context: Context, tint: Int, description: String, action: TtsPlaybackAction,
    speak: () -> Unit): ImageButton {
    val density = context.resources.displayMetrics.density
    val metrics = translationCardSpeechButtonMetrics(density)
    return ImageButton(context).apply {
        setImageResource(R.drawable.ic_volume_up)
        imageTintList = ColorStateList.valueOf(tint)
        layoutParams = LinearLayout.LayoutParams(metrics.sizePx, metrics.sizePx)
        setPadding(metrics.paddingPx, metrics.paddingPx, metrics.paddingPx, metrics.paddingPx)
        val value = TypedValue()
        if (context.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, value, true)) setBackgroundResource(value.resourceId)
        else setBackgroundColor(Color.TRANSPARENT)
        bindTtsPlaybackState(action, description)
        setOnClickListener { speak() }
    }
}

/** Compact dictionary result shared by the draggable window and selection card. */
internal fun compactResultPreview(context: Context, content: FloatingWordPreviewContent,
    style: dev.clickn.translate.data.OverlayTextStyle, textSizeSp: Float, typeface: Typeface?,
    foreground: Int, fill: Int, outline: Int, accentColor: Int, expandedTouchTarget: Boolean,
    onSpeak: (() -> Unit)?, onOpenDetails: (() -> Unit)?): LinearLayout {
    val density = context.resources.displayMetrics.density
    fun dp(n: Int) = (n * density).toInt()
    val baseTextSizeSp = textSizeSp.coerceIn(10f, 32f)
    val detailsLabel = context.getString(R.string.floating_word_open_details, content.word)
    fun line(value: String, size: Float, style: dev.clickn.translate.data.OverlayTextStyle) = StyledTranslationTextView(context).apply {
        text = value
        maxLines = 1
        minLines = 1
        ellipsize = TextUtils.TruncateAt.END
        setHorizontallyScrolling(false)
        textSize = size
        setTextColor(foreground)
        applyOverlayTextStyle(style, typeface)
    }
    val panel = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        elevation = dp(8).toFloat()
        setPadding(dp(12), dp(8), dp(12), dp(8))
        background = roundedOverlay(fill, 10 * density).apply { setStroke(dp(1).coerceAtLeast(1), outline) }
        if (onOpenDetails != null) {
            contentDescription = detailsLabel
            isFocusable = true
            setOnClickListener { onOpenDetails() }
        }
    }
    val heading = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
    heading.addView(line(content.word, baseTextSizeSp + 1, style.copy(bold = true)), LinearLayout.LayoutParams(0, -2, 1f))
    onSpeak?.let { speak ->
        val metrics = translationCardSpeechButtonMetrics(density)
        val button = ImageButton(context).apply {
            setImageResource(R.drawable.ic_volume_up)
            imageTintList = ColorStateList.valueOf(accentColor)
            setPadding(metrics.paddingPx, metrics.paddingPx, metrics.paddingPx, metrics.paddingPx)
            previewSelectableBackground()
            contentDescription = context.getString(R.string.word_card_speak_source)
            setOnClickListener { speak() }
        }
        heading.addView(button, LinearLayout.LayoutParams(metrics.sizePx, metrics.sizePx))
    }
    panel.addView(heading)
    content.lines.forEachIndexed { index, value ->
        panel.addView(line(value, if (index == 0) baseTextSizeSp else (baseTextSizeSp - 1).coerceAtLeast(10f), style))
    }
    if (onOpenDetails != null) {
        val button = android.widget.TextView(context).apply {
            setText(R.string.floating_word_view_details)
            contentDescription = detailsLabel
            setTextColor(accentColor)
            textSize = (baseTextSizeSp - 1).coerceAtLeast(11f)
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            gravity = Gravity.END
            val padding = if (expandedTouchTarget) dp(10) else 0
            setPadding(padding, dp(5), padding, if (expandedTouchTarget) dp(5) else 0)
            previewSelectableBackground()
            isFocusable = true
            setOnClickListener { onOpenDetails() }
        }
        panel.addView(button, LinearLayout.LayoutParams(if (expandedTouchTarget) -2 else -1, -2).apply {
            gravity = Gravity.END
            if (expandedTouchTarget) topMargin = dp(2)
        })
    }
    return panel
}

private fun View.previewSelectableBackground() {
    val bg = TypedValue()
    if (context.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, bg, true) && bg.resourceId != 0)
        setBackgroundResource(bg.resourceId)
    else setBackgroundColor(Color.TRANSPARENT)
}
