package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.view.View
import android.widget.FrameLayout
import kotlin.math.sqrt

/** Keeps the icon hit area fixed while the painted handle docks at a physical screen edge. */
internal class LiquidFloatingContainer(context: Context) : FrameLayout(context) {
    enum class DockSide { NONE, LEFT, RIGHT }

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xCC1E88E5.toInt() }
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = -1 }
    private val connector = Path()
    private val outline = Path()
    private val circle = RectF()
    private var center = 0f

    var side = DockSide.NONE
        set(value) {
            if (value == field) return
            field = value
            rebuild()
        }

    var ballRadius = 0f
        set(value) {
            val radius = value.takeIf { it.isFinite() && it > 0f } ?: 0f
            if (radius == field) return
            field = radius
            rebuild()
        }

    var fillColor: Int
        get() = fill.color
        set(value) { if (fill.color != value) { fill.color = value; invalidate() } }

    var strokeColor: Int
        get() = line.color
        set(value) { if (line.color != value) { line.color = value; invalidate() } }

    var strokeWidthPx: Float
        get() = line.strokeWidth
        set(value) {
            val width = value.takeIf { it.isFinite() && it >= 0f } ?: 0f
            if (line.strokeWidth == width) return
            line.strokeWidth = width
            invalidate()
        }

    init { setWillNotDraw(false) }

    private fun rebuild() {
        val r = ballRadius
        val cy = height / 2f
        center = when {
            side == DockSide.NONE || r == 0f -> width / 2f
            side == DockSide.LEFT -> r
            else -> width - r
        }
        for (index in 0 until childCount) getChildAt(index).translationX = center - width / 2f
        connector.rewind()
        outline.rewind()
        if (side != DockSide.NONE && r > 0f) {
            val left = side == DockSide.LEFT
            val edge = if (left) 0f else width.toFloat()
            val inward = if (left) r else -r
            val jointX = edge + inward * 0.5f
            val controlX = edge + inward * CONTROL_X
            val top = cy - 0.866f * r
            val bottom = cy + 0.866f * r
            val reach = 0.3f * r
            val upperControlY = cy - CONTROL_HEIGHT * r
            val lowerControlY = cy + CONTROL_HEIGHT * r
            circle.set(center - r, cy - r, center + r, cy + r)
            connector.moveTo(edge, top - reach)
            connector.quadTo(controlX, upperControlY, jointX, top)
            connector.arcTo(circle, if (left) 240f else 300f, if (left) -120f else 120f, false)
            connector.quadTo(controlX, lowerControlY, edge, bottom + reach)
            connector.close()
            outline.moveTo(edge, top - reach)
            outline.quadTo(controlX, upperControlY, jointX, top)
            outline.moveTo(jointX, bottom)
            outline.quadTo(controlX, lowerControlY, edge, bottom + reach)
        }
        invalidate()
    }

    override fun onViewAdded(child: View) {
        super.onViewAdded(child)
        child.translationX = if (width > 0) center - width / 2f else 0f
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        rebuild()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val radius = ballRadius
        if (radius <= 0f) return
        val middle = height / 2f
        if (side != DockSide.NONE) canvas.drawPath(connector, fill)
        canvas.drawCircle(center, middle, radius, fill)
        if (strokeWidthPx > 0f) {
            canvas.drawCircle(center, middle, (radius - strokeWidthPx / 2f).coerceAtLeast(0f), line)
            if (side != DockSide.NONE) canvas.drawPath(outline, line)
        }
    }

    private companion object {
        // Quadratic control points in units of radius, measured from the physical edge and centre line.
        private val unitLength = sqrt(0.5f * 0.5f + 0.3f * 0.3f)
        private val CONTROL_X = 0.25f - 0.4f * 0.3f / unitLength
        private val CONTROL_HEIGHT = 0.866f + 0.15f - 0.4f * 0.5f / unitLength
    }
}
