package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.text.TextPaint
import android.util.TypedValue
import android.view.View
import dev.clickn.translate.data.OverlayTextStyle
import kotlin.math.roundToInt

internal data class AdaptiveVerticalTextFitSnapshot(val phase: AdaptiveTextLayoutPhase, val textHash: Int,
    val textLength: Int, val initialTextSizePx: Float, val finalTextSizePx: Float, val minTextSizePx: Int,
    val maxTextSizePx: Int, val probes: Int, val requiredWidthPx: Int, val contentWidthPx: Int,
    val contentHeightPx: Int, val nextSizeFits: Boolean?, val overflow: Boolean)

class VerticalTextView(context: Context) : View(context) {
    private val brush = TextPaint(Paint.ANTI_ALIAS_FLAG)
    private var normalSize = px(14f)
    private var fill = Color.WHITE
    private var style = OverlayTextStyle()
    private var glyphs = VerticalGlyphs("")
    private var lastReport: AdaptiveVerticalTextFitSnapshot? = null
    internal var minimumReadableTextSizeSp = 12f
        set(value) { if (field != value) { field = value; updateMetrics() } }
    internal var minimumReadableTextSizeRatio = .86f
        set(value) { if (field != value) { field = value; updateMetrics() } }
    internal var adaptiveTextFitEnabled = false
        set(value) { if (field != value) { field = value; updateMetrics() } }
    internal var adaptiveMaximumTextSizeSp = ADAPTIVE_MAX_TEXT_SIZE_SP.toFloat()
        set(value) { if (field != value) { field = value; updateMetrics() } }
    internal var adaptiveTextLayoutPhase = AdaptiveTextLayoutPhase.FINAL
        set(value) { if (field != value) { field = value; updateMetrics() } }
    internal var onAdaptiveTextFitResolved: ((AdaptiveVerticalTextFitSnapshot) -> Unit)? = null
        set(value) { field = value; lastReport = null }
    var text: String = ""
        set(value) {
            if (field == value) return
            field = value
            glyphs = VerticalGlyphs(normalizeVerticalOverlayText(value))
            updateMetrics()
        }
    var leftToRight = false
        set(value) { if (field != value) { field = value; invalidate() } }
    var typeface: Typeface? = null
        set(value) { if (field != value) { field = value; configureFont() } }

    init { brush.textSize = normalSize; brush.color = fill }
    private fun px(sp: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, sp, resources.displayMetrics)
    private fun updateMetrics() { requestLayout(); invalidate() }
    fun setTextSizeSp(sp: Float) {
        normalSize = px(sp)
        brush.textSize = normalSize
        updateMetrics()
    }
    fun setTextColor(color: Int) { fill = color; brush.color = color; invalidate() }
    fun applyTextStyle(style: OverlayTextStyle) { this.style = style.normalized(); configureFont() }

    private fun configureFont() {
        val weight = (if (style.bold) Typeface.BOLD else 0) or (if (style.italic) Typeface.ITALIC else 0)
        brush.typeface = Typeface.create(typeface ?: Typeface.DEFAULT, weight)
        brush.isUnderlineText = style.underline
        updateMetrics()
    }
    private fun dimensions(h: Int) = VerticalTextDrawer.measure(glyphs, brush, h, style.letterSpacingEm, style.lineSpacingMultiplier)
    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val h = if (MeasureSpec.getMode(heightMeasureSpec) == MeasureSpec.UNSPECIFIED) 0 else
            (MeasureSpec.getSize(heightMeasureSpec) - paddingTop - paddingBottom).coerceAtLeast(0)
        brush.textSize = normalSize
        val (wText, hText) = dimensions(h)
        setMeasuredDimension(resolveSize(wText + paddingLeft + paddingRight, widthMeasureSpec),
            resolveSize(hText + paddingTop + paddingBottom, heightMeasureSpec))
    }

    private fun fit(w: Int, h: Int): AdaptiveVerticalTextFitSnapshot {
        val adaptive = adaptiveTextFitEnabled && shouldFitAdaptiveFinalBounds(adaptiveTextLayoutPhase)
        val minimum = if (adaptive) maxOf(1, px(minimumReadableTextSizeSp).roundToInt()).toFloat()
            else if (glyphs.size == 0) normalSize else verticalTextReadableMinSizePx(normalSize, px(minimumReadableTextSizeSp), minimumReadableTextSizeRatio)
        val maximum = if (adaptive) maxOf(minimum, px(adaptiveMaximumTextSizeSp).roundToInt().toFloat()) else normalSize
        var next: Boolean? = null
        var probes = 0
        var needed = 0
        when {
            glyphs.size == 0 -> brush.textSize = maximum
            adaptive -> {
                val result = adaptiveLargestFittingTextSizePx(minimum.toInt(), maximum.toInt()) { size ->
                    brush.textSize = size.toFloat()
                    dimensions(h).first <= w
                }
                brush.textSize = result.sizePx.toFloat()
                probes = result.probes
                next = result.nextSizeFits
                needed = dimensions(h).first
            }
            else -> {
                brush.textSize = normalSize
                needed = dimensions(h).first
                while (probes < 8 && needed > w && brush.textSize > minimum) {
                    val target = maxOf(minimum, brush.textSize * (w.toFloat() / needed).coerceIn(.65f, .97f))
                    if (target >= brush.textSize) break
                    brush.textSize = target
                    needed = dimensions(h).first
                    probes++
                }
            }
        }
        return AdaptiveVerticalTextFitSnapshot(adaptiveTextLayoutPhase, text.hashCode(), text.length, normalSize, brush.textSize,
            minimum.roundToInt(), maximum.roundToInt(), probes, needed, w, h, next, needed > w)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width - paddingLeft - paddingRight
        val h = height - paddingTop - paddingBottom
        if (w <= 0 || h <= 0) return
        val saved = canvas.save()
        try {
            val report = fit(w, h)
            if (shouldReportAdaptiveTextLayout(report.phase) && report != lastReport) {
                lastReport = report
                onAdaptiveTextFitResolved?.invoke(report)
            }
            canvas.translate(paddingLeft.toFloat(), paddingTop.toFloat())
            canvas.clipRect(0, 0, w, h)
            val density = resources.displayMetrics.density
            fun paintText() = VerticalTextDrawer.draw(canvas, glyphs, brush, w.toFloat(), h.toFloat(), leftToRight,
                style.letterSpacingEm, style.lineSpacingMultiplier, style.alignment)
            brush.clearShadowLayer()
            if (style.strokeEnabled) {
                brush.style = Paint.Style.STROKE
                brush.color = style.strokeColor
                brush.strokeJoin = Paint.Join.ROUND
                brush.strokeWidth = density * style.strokeWidthDp
                paintText()
            }
            brush.style = Paint.Style.FILL
            brush.color = fill
            if (style.shadowEnabled) brush.setShadowLayer(style.shadowRadiusDp * density, style.shadowOffsetXDp * density,
                style.shadowOffsetYDp * density, style.shadowColor)
            paintText()
        } finally {
            brush.textSize = normalSize
            canvas.restoreToCount(saved)
        }
    }
}
