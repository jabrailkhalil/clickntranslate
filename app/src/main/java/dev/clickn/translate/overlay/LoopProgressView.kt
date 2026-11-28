package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.view.View

class LoopProgressView(context: Context) : View(context) {
    private val ring = OverlayRingClock(this, linear = true)
    private val arc = RectF()
    private val brush = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = resources.displayMetrics.density * 3f
        strokeCap = Paint.Cap.ROUND
        color = 0xcc4caf50.toInt()
    }
    private var spinning = false

    fun start(durationMs: Long) = display(spin = false, period = durationMs.coerceAtLeast(200))
    fun startIndeterminate(periodMs: Long) = display(spin = true, period = periodMs.coerceAtLeast(800))

    private fun display(spin: Boolean, period: Long) {
        val changed = spin != spinning
        spinning = spin
        ring.start(period, repeat = true, restart = changed)
    }

    fun stop() = ring.stop()

    override fun onVisibilityAggregated(isVisible: Boolean) {
        super.onVisibilityAggregated(isVisible)
        if (isAttachedToWindow) ring.refresh(isVisible)
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        val inset = brush.strokeWidth * .5f
        arc.set(inset, inset, w - inset, h - inset)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!ring.active || arc.isEmpty) return
        val angle = ring.fraction * 360f
        val start = if (spinning) angle - 90f else -90f
        canvas.drawArc(arc, start, if (spinning) 96f else angle, false, brush)
    }
}
