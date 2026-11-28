package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.view.View

internal class LongPressGuideView(context: Context) : View(context) {
    private val density = resources.displayMetrics.density
    private val oval = RectF()
    private val ring = OverlayRingClock(this, linear = false)
    private val brush = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }

    init { visibility = GONE }

    fun start() {
        visibility = VISIBLE
        ring.start(1000, repeat = true, restart = false)
    }

    fun beginPress(durationMs: Long) {
        visibility = VISIBLE
        ring.start(durationMs, repeat = false, restart = true)
    }

    fun stop() {
        ring.stop()
        visibility = GONE
    }

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isAttachedToWindow) ring.refresh(isVisible)
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        val border = density * 3.5f
        oval.set(border, border, w - border, h - border)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (oval.isEmpty) return
        brush.color = 0x66ffffff
        brush.strokeWidth = 3f * density
        canvas.drawOval(oval, brush)
        brush.color = Color.WHITE
        brush.strokeWidth = 4f * density
        canvas.drawArc(oval, -90f, ring.fraction * 360f, false, brush)
    }
}
