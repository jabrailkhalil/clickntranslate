package dev.clickn.translate.capture

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.util.TypedValue
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import dev.clickn.translate.R
import dev.clickn.translate.util.TapGesture
import kotlin.math.abs
import kotlin.math.ceil

class RegionPickerView(
    context: Context,
    initial: Rect?,
    private val onCancel: () -> Unit,
    private val onClearAllRequested: (() -> Unit)? = null,
    val skipAdjustment: Boolean = false,
) : View(context) {
    enum class Mode { DRAWING, ADJUSTING }

    private enum class Handle(val x: Int, val y: Int) {
        NW(-1, -1), NE(1, -1), SW(-1, 1), SE(1, 1), NORTH(0, -1), SOUTH(0, 1), WEST(-1, 0), EAST(1, 0), PAN(0, 0)
    }

    var onRectChanged: ((Rect?) -> Unit)? = null
    var onDrawingComplete: ((Rect) -> Unit)? = null
    private var selected = initial?.let(::Rect)
    private var mode = if (selected == null) Mode.DRAWING else Mode.ADJUSTING
    private var pointer = -1
    private var originX = 0f
    private var originY = 0f
    private var activeHandle: Handle? = null
    private var anchor: Rect? = null
    private val gesture = TapGesture(context)
    private var tapTime = -1L
    private var tapX = 0f
    private var tapY = 0f
    private val doubleTapDistance = ViewConfiguration.get(context).scaledDoubleTapSlop.toFloat()

    private fun dp(value: Float) = resources.displayMetrics.density * value
    private fun sp(value: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, value, resources.displayMetrics)
    private fun ink(color: Int, line: Float = 0f) = Paint(Paint.ANTI_ALIAS_FLAG).also {
        it.color = color
        if (line > 0f) {
            it.style = Paint.Style.STROKE
            it.strokeWidth = line
        }
    }
    private val shade = Paint().also { it.color = 0x99000000.toInt() }
    private val outline = ink(Color.WHITE, dp(2f))
    private val thumb = ink(Color.WHITE)
    private val rim = ink(0xFF1976D2.toInt(), dp(1.5f))
    private val hint = ink(Color.WHITE).also { it.textSize = sp(14f) }
    private val caption = ink(Color.WHITE).also { it.textSize = sp(12f) }
    private val captionBackground = Paint().also { it.color = 0xAA000000.toInt() }
    private val radius = dp(8f)
    private val touchRadius = dp(28f)
    private val minimum = dp(40f).toInt().coerceAtLeast(1)

    init { isClickable = true; isFocusable = true }

    fun currentRect(): Rect? = selected?.let(::Rect)
    fun currentMode(): Mode = mode
    fun requestCancel() = onCancel()

    fun resetToDrawing() {
        gesture.cancel()
        pointer = -1
        activeHandle = null
        anchor = null
        tapTime = -1
        mode = Mode.DRAWING
        setSelection(null)
    }

    private fun setSelection(rect: Rect?) {
        selected = rect
        invalidate()
        onRectChanged?.invoke(currentRect())
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        val rect = selected ?: return
        if (w <= 0 || h <= 0) return
        val mw = minOf(w, minimum)
        val mh = minOf(h, minimum)
        val left = rect.left.coerceIn(0, w - mw)
        val top = rect.top.coerceIn(0, h - mh)
        setSelection(Rect(left, top, rect.right.coerceIn(left + mw, w), rect.bottom.coerceIn(top + mh, h)))
    }

    private fun coordinate(edge: Int, lo: Int, hi: Int): Float = when (edge) {
        -1 -> lo.toFloat()
        1 -> hi.toFloat()
        else -> (lo.toLong() + hi) * 0.5f
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        val rect = selected
        if (rect == null || rect.isEmpty) {
            canvas.drawRect(0f, 0f, w, h, shade)
            canvas.drawText(resources.getString(R.string.region_picker_hint_drawing), dp(20f), dp(64f), hint)
            return
        }
        val l = rect.left.toFloat()
        val t = rect.top.toFloat()
        val r = rect.right.toFloat()
        val b = rect.bottom.toFloat()
        // Leaving the interior unpainted avoids a full-screen software layer on every drag.
        canvas.drawRect(0f, 0f, w, t, shade)
        canvas.drawRect(0f, t, l, b, shade)
        canvas.drawRect(r, t, w, b, shade)
        canvas.drawRect(0f, b, w, h, shade)
        canvas.drawRect(rect, outline)
        if (mode == Mode.ADJUSTING) {
            for (handle in Handle.entries) {
                if (handle == Handle.PAN) continue
                val x = coordinate(handle.x, rect.left, rect.right)
                val y = coordinate(handle.y, rect.top, rect.bottom)
                canvas.drawCircle(x, y, radius, thumb)
                canvas.drawCircle(x, y, radius, rim)
            }
            drawSize(canvas, rect)
        }
    }

    private fun drawSize(canvas: Canvas, rect: Rect) {
        val label = "${rect.width()} × ${rect.height()}"
        val pad = dp(6f).toInt()
        val metrics = caption.fontMetrics
        val position = RegionSizeLabelPlacementPolicy.place(
            RegionSizeLabelRect(rect.left, rect.top, rect.right, rect.bottom), width, height,
            ceil(caption.measureText(label)).toInt() + 2 * pad,
            ceil(metrics.descent - metrics.ascent).toInt() + 2 * pad,
            ceil(radius + dp(3f)).toInt(), dp(4f).toInt(),
        ) ?: return
        canvas.drawRect(position.left.toFloat(), position.top.toFloat(), position.right.toFloat(), position.bottom.toFloat(), captionBackground)
        canvas.drawText(label, (position.left + pad).toFloat(), position.top + pad - metrics.ascent, caption)
    }

    private fun hit(x: Float, y: Float, rect: Rect): Handle? {
        for (handle in Handle.entries) {
            if (handle == Handle.PAN) continue
            val nearX = abs(x - coordinate(handle.x, rect.left, rect.right)) <= touchRadius
            if (nearX && abs(y - coordinate(handle.y, rect.top, rect.bottom)) <= touchRadius) return handle
        }
        return Handle.PAN.takeIf { rect.contains(x.toInt(), y.toInt()) }
    }

    private fun begin(x: Float, y: Float, id: Int) {
        pointer = id
        originX = x
        originY = y
        anchor = currentRect()
        activeHandle = anchor?.takeIf { mode == Mode.ADJUSTING }?.let { hit(x, y, it) }
        if (mode == Mode.DRAWING) updateDrawing(x, y)
    }

    private fun updateDrawing(x: Float, y: Float) {
        val sx = originX.toInt().coerceIn(0, width)
        val sy = originY.toInt().coerceIn(0, height)
        val ex = x.toInt().coerceIn(0, width)
        val ey = y.toInt().coerceIn(0, height)
        setSelection(Rect(minOf(sx, ex), minOf(sy, ey), maxOf(sx, ex), maxOf(sy, ey)))
    }

    private fun drag(x: Float, y: Float) {
        if (mode == Mode.DRAWING) {
            updateDrawing(x, y)
            return
        }
        val from = anchor ?: return
        val handle = activeHandle ?: return
        val dx = (x - originX).toInt()
        val dy = (y - originY).toInt()
        val next = Rect(from)
        if (handle == Handle.PAN) {
            next.offset(dx.coerceIn(-from.left, width - from.right), dy.coerceIn(-from.top, height - from.bottom))
        } else {
            // A fresh draw can be smaller than the preferred handle spacing.
            val mw = minOf(minimum, from.width())
            val mh = minOf(minimum, from.height())
            if (handle.x < 0) next.left = (from.left + dx).coerceIn(0, from.right - mw)
            if (handle.x > 0) next.right = (from.right + dx).coerceIn(from.left + mw, width)
            if (handle.y < 0) next.top = (from.top + dy).coerceIn(0, from.bottom - mh)
            if (handle.y > 0) next.bottom = (from.bottom + dy).coerceIn(from.top + mh, height)
        }
        if (next != selected) setSelection(next)
    }

    private fun tap(time: Long, x: Float, y: Float) {
        val dx = x - tapX
        val dy = y - tapY
        val repeated = tapTime >= 0 && time - tapTime in 0..ViewConfiguration.getDoubleTapTimeout().toLong() &&
            dx * dx + dy * dy <= doubleTapDistance * doubleTapDistance
        tapTime = if (repeated) -1 else time
        tapX = x
        tapY = y
        if (!repeated) return
        if (mode == Mode.ADJUSTING) resetToDrawing()
        else if (onClearAllRequested != null) onClearAllRequested.invoke()
        else {
            mode = Mode.ADJUSTING
            setSelection(Rect(0, 0, width, height))
        }
    }

    private fun end(x: Float, y: Float, time: Long, isTap: Boolean): Boolean {
        var clicked = false
        drag(x, y)
        val rect = selected
        if (!isTap || activeHandle != null) tapTime = -1
        if (mode == Mode.DRAWING) {
            if (rect != null && minOf(rect.width(), rect.height()) >= 20) {
                tapTime = -1
                if (skipAdjustment) onDrawingComplete?.invoke(Rect(rect))
                else {
                    mode = Mode.ADJUSTING
                    invalidate()
                }
            } else {
                setSelection(null)
                clicked = isTap
            }
        } else if (activeHandle == null && isTap) {
            clicked = true
        }
        pointer = -1
        activeHandle = null
        anchor = null
        if (clicked) tap(time, x, y)
        return clicked
    }

    private fun cancelGesture() {
        gesture.cancel()
        if (pointer != -1) setSelection(anchor)
        pointer = -1
        activeHandle = null
        anchor = null
        tapTime = -1
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val isTap = gesture.isTap(event)
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> begin(event.x, event.y, event.getPointerId(0))
            MotionEvent.ACTION_MOVE -> {
                val index = event.findPointerIndex(pointer)
                if (index >= 0) drag(event.getX(index), event.getY(index))
            }
            MotionEvent.ACTION_UP -> {
                val index = event.actionIndex
                if (event.getPointerId(index) != pointer) cancelGesture()
                else if (end(event.getX(index), event.getY(index), event.eventTime, isTap)) performClick()
            }
            MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_POINTER_DOWN, MotionEvent.ACTION_POINTER_UP -> cancelGesture()
        }
        return true
    }

    override fun performClick(): Boolean {
        super.performClick()
        return true
    }
}
