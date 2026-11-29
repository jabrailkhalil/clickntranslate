package dev.clickn.translate.overlay

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.view.ActionMode
import android.view.Gravity
import android.view.View
import android.widget.TextView
import dev.clickn.translate.data.OverlayTextAlignment
import dev.clickn.translate.data.OverlayTextStyle
import dev.clickn.translate.util.VerticalDiagnosticLog

internal data class AdaptiveHorizontalTextLayoutSnapshot(val phase: AdaptiveTextLayoutPhase, val textHash: Int,
    val textLength: Int, val finalTextSizePx: Float, val autoSizeMaxTextSizePx: Int, val measuredWidthPx: Int,
    val measuredHeightPx: Int, val contentWidthPx: Int, val contentHeightPx: Int, val layoutHeightPx: Int,
    val lineCount: Int, val visibleTextEnd: Int, val ellipsized: Boolean, val overflowReasons: Set<AdaptiveTextOverflowReason>,
    val overflow: Boolean)

@SuppressLint("AppCompatCustomView")
class StyledTranslationTextView(context: Context) : TextView(context) {
    var horizontalRightToLeft = false
        set(value) {
            field = value
            textDirection = if (value) View.TEXT_DIRECTION_FIRST_STRONG_RTL else View.TEXT_DIRECTION_FIRST_STRONG_LTR
        }
    internal fun setTranslationText(value: String) {
        textDirection = if (horizontalRightToLeft) View.TEXT_DIRECTION_FIRST_STRONG_RTL else View.TEXT_DIRECTION_FIRST_STRONG_LTR
        text = horizontalRtlDisplayText(value)
    }
    internal var adaptiveTextFitEnabled = false
    internal var adaptiveTextLayoutPhase = AdaptiveTextLayoutPhase.FINAL
        set(value) {
            if (field != value) { field = value; requestLayout(); invalidate() }
        }
    internal var onAdaptiveTextLayoutResolved: ((AdaptiveHorizontalTextLayoutSnapshot) -> Unit)? = null
        set(value) { field = value; lastLayout = null }
    private var lastLayout: AdaptiveHorizontalTextLayoutSnapshot? = null
    private var outline = 0f
    private var edgeColor = 0
    private var paintPass = false
    private data class Shadow(val radius: Float, val x: Float, val y: Float, val color: Int)
    private var shadow: Shadow? = null

    override fun startActionMode(callback: ActionMode.Callback, type: Int): ActionMode? {
        val mode = super.startActionMode(callback, type)
        VerticalDiagnosticLog.i("overlay selection type=$type started=${mode != null} focus=${hasFocus()} windowFocus=${hasWindowFocus()}")
        return mode
    }
    fun configureOutline(widthPx: Float, color: Int) {
        outline = maxOf(0f, widthPx)
        edgeColor = color
        invalidate()
    }
    fun configureShadow(enabled: Boolean, radiusPx: Float, dxPx: Float, dyPx: Float, color: Int) {
        shadow = if (enabled) Shadow(maxOf(0f, radiusPx), dxPx, dyPx, color) else null
        restoreShadow()
        invalidate()
    }
    private fun restoreShadow() {
        val s = shadow
        if (s == null) paint.clearShadowLayer() else setShadowLayer(s.radius, s.x, s.y, s.color)
    }
    override fun invalidate() { if (!paintPass) super.invalidate() }

    override fun onDraw(canvas: Canvas) {
        if (outline <= 0f) super.onDraw(canvas) else {
            // setTextColor(Int) replaces the entire ColorStateList. Restore the list before
            // the fill pass so pressed, selected and disabled colors survive every redraw.
            val colors = textColors
            val normal = paint.style
            val join = paint.strokeJoin
            val width = paint.strokeWidth
            paintPass = true
            try {
                paint.clearShadowLayer()
                paint.style = Paint.Style.STROKE
                paint.strokeJoin = Paint.Join.ROUND
                paint.strokeWidth = outline
                super.setTextColor(edgeColor)
                super.onDraw(canvas)
                super.setTextColor(colors)
                paint.style = Paint.Style.FILL
                restoreShadow()
                super.onDraw(canvas)
            } finally {
                paint.style = normal
                paint.strokeWidth = width
                paint.strokeJoin = join
                if (textColors !== colors) super.setTextColor(colors)
                restoreShadow()
                paintPass = false
            }
        }
        publishMeasurements()
    }

    private fun publishMeasurements() {
        if (!shouldReportAdaptiveTextLayout(adaptiveTextLayoutPhase)) return
        val notify = onAdaptiveTextLayoutResolved ?: return
        val measured = layout ?: return
        val n = measured.lineCount
        val last = if (n == 0) 0 else measured.getLineEnd(n - 1)
        val truncated = (0 until n).any { measured.getEllipsisCount(it) > 0 }
        val availableH = (measuredHeight - extendedPaddingBottom - extendedPaddingTop).coerceAtLeast(0)
        val availableW = (measuredWidth - totalPaddingLeft - totalPaddingRight).coerceAtLeast(0)
        val reasons = adaptiveTextLayoutOverflowReasons(text.length, last, measured.height, availableH, n, maxLines, truncated)
        val now = AdaptiveHorizontalTextLayoutSnapshot(adaptiveTextLayoutPhase, text.toString().hashCode(), text.length,
            textSize, autoSizeMaxTextSize, measuredWidth, measuredHeight, availableW, availableH, measured.height, n,
            last, truncated, reasons, reasons.isNotEmpty())
        if (now != lastLayout) { lastLayout = now; notify(now) }
    }
}

fun StyledTranslationTextView.applyOverlayTextStyle(style: OverlayTextStyle, baseTypeface: Typeface?, baseLineSpacingMultiplier: Float = 1f) {
    val s = style.normalized()
    val weight = (if (s.bold) Typeface.BOLD else 0) or (if (s.italic) Typeface.ITALIC else 0)
    typeface = Typeface.create(baseTypeface ?: Typeface.DEFAULT, weight)
    paintFlags = if (s.underline) paintFlags or Paint.UNDERLINE_TEXT_FLAG else paintFlags and Paint.UNDERLINE_TEXT_FLAG.inv()
    letterSpacing = s.letterSpacingEm
    setLineSpacing(0f, s.lineSpacingMultiplier * baseLineSpacingMultiplier)
    val horizontal = when (s.alignment) {
        OverlayTextAlignment.CENTER -> Gravity.CENTER_HORIZONTAL
        OverlayTextAlignment.END -> Gravity.END
        OverlayTextAlignment.START -> Gravity.START
    }
    gravity = ((gravity and Gravity.VERTICAL_GRAVITY_MASK).takeIf { it != 0 } ?: Gravity.TOP) or horizontal
    textAlignment = View.TEXT_ALIGNMENT_GRAVITY
    val d = resources.displayMetrics.density
    configureOutline(if (s.strokeEnabled) d * s.strokeWidthDp else 0f, s.strokeColor)
    configureShadow(s.shadowEnabled, d * s.shadowRadiusDp, d * s.shadowOffsetXDp, d * s.shadowOffsetYDp, s.shadowColor)
}
