package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.os.Build
import android.view.Display
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import dev.clickn.translate.R
import dev.clickn.translate.capture.*
import dev.clickn.translate.data.Settings
import dev.clickn.translate.util.physicalDisplaySize
import dev.clickn.translate.util.TapGesture
import timber.log.Timber
import kotlin.math.roundToInt

internal enum class BorderControl(val corner: CaptureRegionResizeCorner?) {
    NW(CaptureRegionResizeCorner.TOP_LEFT), NE(CaptureRegionResizeCorner.TOP_RIGHT),
    SW(CaptureRegionResizeCorner.BOTTOM_LEFT), SE(CaptureRegionResizeCorner.BOTTOM_RIGHT), CENTER(null);

    fun center(r: CaptureRegion): Pair<Int, Int> {
        val x = when (this) { NW, SW -> r.left; NE, SE -> r.right; CENTER -> r.left + r.width / 2 }
        val y = when (this) { NW, NE -> r.top; SW, SE -> r.bottom; CENTER -> r.top + r.height / 2 }
        return x to y
    }

    fun adjust(r: CaptureRegion, dx: Int, dy: Int, w: Int, h: Int, minimum: Int): CaptureRegion? =
        if (corner == null) movedCaptureRegion(r, dx, dy, w, h) else resizedCaptureRegion(r, corner, dx, dy, w, h, minimum)
}

private const val MAX_TOUCH_THROUGH_ALPHA: Float = 0.8f

internal class CaptureRegionBorderOverlay(private val context: Context,
    private val onRegionAdjusted: (CaptureRegion, Int, Int) -> Unit = { _, _, _ -> }) {
    private val density = context.resources.displayMetrics.density
    private val type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
    private val windows by lazy {
        val base = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (Build.VERSION.SDK_INT < 31) base else runCatching {
            val displays = context.getSystemService(Context.DISPLAY_SERVICE) as DisplayManager
            val display = displays.getDisplay(Display.DEFAULT_DISPLAY)
            if (display == null) base else context.createWindowContext(display, type, null).getSystemService(WindowManager::class.java) ?: base
        }.getOrElse { base }
    }
    private val visibility = sourceCaptureViewVisibility()
    private var borderView: RegionDrawing? = null
    private val handles = linkedMapOf<BorderControl, View>()
    private var region: CaptureRegion? = null
    private var width = 0
    private var height = 0
    private var capture = false
    private var editor = false
    private var wordPicker = false
    private var autoHideOnCapture = true
    private data class Gesture(val kind: BorderControl, val original: CaptureRegion, val x: Float, val y: Float,
                               val pointerId: Int)
    private var drag: Gesture? = null

    fun canObserveSource() = drag == null
    fun hideForSourceObservation() = visibility.hideForSourceObservation()
    private fun requested() = if (shouldHideCaptureRegionBorder(capture, editor, wordPicker, autoHideOnCapture = autoHideOnCapture)) View.INVISIBLE else View.VISIBLE
    private fun sync() {
        val value = requested()
        borderView?.let { visibility.setDesired(it, value) }
        handles.values.forEach { visibility.setDesired(it, value) }
    }
    fun setHiddenForCapture(hidden: Boolean): Boolean {
        if (capture == hidden) return false
        val wasVisible = borderView?.visibility == View.VISIBLE
        capture = hidden
        sync()
        return wasVisible && borderView?.visibility != View.VISIBLE
    }
    fun setHiddenForEditor(hidden: Boolean) { editor = hidden; sync() }
    fun setHiddenForWordSelect(hidden: Boolean) { wordPicker = hidden; sync() }

    fun applySettings(settings: Settings) {
        autoHideOnCapture = settings.captureRegionHideOnCapture
        val saved = settings.captureRegion
        if (!shouldShowCaptureRegionBorder(settings.captureRegionBorderEnabled, saved) || saved == null) { hide(); return }
        val display = physicalDisplaySize(context)
        // Never commit a preview from a previous screen or an obsolete selection.
        if (width != display.width || height != display.height || drag?.original != saved) drag = null
        width = display.width
        height = display.height
        region = saved
        val border = borderView ?: RegionDrawing(context)
        border.appearance(settings, saved)
        val canvasParams = params(width, height, WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE).apply { alpha = MAX_TOUCH_THROUGH_ALPHA }
        if (borderView == null) {
            if (!attach(border, canvasParams)) return
            borderView = border
        } else layout(border, canvasParams)
        if (settings.captureRegionAdjustmentEnabled) {
            // Only these five small overlay windows consume input. The central control is added last.
            for (kind in BorderControl.entries) {
                val existing = handles[kind]
                val size = ((if (kind == BorderControl.CENTER) 52 else 40) * density).roundToInt().coerceAtLeast(1)
                val hit = placement(kind, saved, size)
                if (existing != null) layout(existing, hit) else {
                    val touch = View(context)
                    touch.isClickable = true
                    touch.contentDescription = context.getString(if (kind == BorderControl.CENTER) R.string.capture_region_move_handle else R.string.capture_region_resize_handle)
                    val taps = TapGesture(context)
                    touch.setOnTouchListener { view, event ->
                        val tap = taps.isTap(event)
                        val before = drag?.original
                        val handled = onTouch(kind, event)
                        if (handled && tap && region == before) view.performClick()
                        handled
                    }
                    if (attach(touch, hit)) handles[kind] = touch
                }
            }
        } else clearHandles()
        sync()
    }

    fun applyCommittedRegion(region: CaptureRegion?) {
        if (region == null) { hide(); return }
        drag = null
        preview(region)
        syncHandlePositions(region)
    }
    fun hide() { clearHandles(); borderView?.let(::remove); borderView = null; region = null }
    private fun clearHandles() { drag = null; handles.values.forEach(::remove); handles.clear() }

    private fun attach(view: View, params: WindowManager.LayoutParams): Boolean {
        visibility.track(view, requested())
        return try { windows.addView(view, params); true } catch (error: RuntimeException) {
            visibility.untrack(view)
            Timber.w(error, "Capture border window unavailable")
            false
        }
    }
    private fun layout(view: View, p: WindowManager.LayoutParams) { runCatching { windows.updateViewLayout(view, p) } }
    private fun remove(view: View) { visibility.untrack(view); runCatching { windows.removeView(view) } }

    private fun params(w: Int, h: Int, mode: Int) = WindowManager.LayoutParams(w, h, type,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or mode,
        PixelFormat.TRANSLUCENT).apply {
        // Capture coordinates always use the physical top-left, including on RTL devices.
        gravity = Gravity.TOP or Gravity.LEFT
        allowOverlayInDisplayCutout()
        if (Build.VERSION.SDK_INT >= 30) { fitInsetsTypes = 0; fitInsetsSides = 0 }
    }

    private fun placement(kind: BorderControl, frame: CaptureRegion, size: Int): WindowManager.LayoutParams {
        val (cx, cy) = kind.center(frame)
        return params(size, size, WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL).apply {
            x = (cx - size / 2).coerceIn(0, (this@CaptureRegionBorderOverlay.width - size).coerceAtLeast(0))
            y = (cy - size / 2).coerceIn(0, (this@CaptureRegionBorderOverlay.height - size).coerceAtLeast(0))
        }
    }
    private fun syncHandlePositions(frame: CaptureRegion) {
        handles.forEach { (kind, view) ->
            val size = ((if (kind == BorderControl.CENTER) 52 else 40) * density).roundToInt().coerceAtLeast(1)
            layout(view, placement(kind, frame, size))
        }
    }
    private fun preview(frame: CaptureRegion) {
        region = frame
        borderView?.update(frame)
    }
    private fun onTouch(kind: BorderControl, event: MotionEvent): Boolean {
        if (event.actionMasked == MotionEvent.ACTION_DOWN) {
            val original = region ?: return false
            if (drag != null || event.pointerCount != 1) return false
            drag = Gesture(kind, original, event.rawX, event.rawY, event.getPointerId(0))
            return true
        }
        val start = drag?.takeIf { it.kind == kind } ?: return false
        // rawX/rawY refer to index 0. If another finger takes its place,
        // restore the last committed region rather than jumping to that finger.
        if (event.actionMasked == MotionEvent.ACTION_CANCEL || event.pointerCount != 1 ||
            event.getPointerId(0) != start.pointerId) {
            drag = null
            preview(start.original)
            syncHandlePositions(start.original)
            return true
        }
        when (event.actionMasked) {
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                val adjusted = start.kind.adjust(start.original, (event.rawX - start.x).roundToInt(), (event.rawY - start.y).roundToInt(),
                    width, height, (40 * density).roundToInt()) ?: start.original
                if (adjusted != region) preview(adjusted)
                if (event.actionMasked == MotionEvent.ACTION_UP) {
                    drag = null
                    if (adjusted != start.original) {
                        syncHandlePositions(adjusted)
                        onRegionAdjusted(adjusted, width, height)
                    }
                }
            }
        }
        return true
    }
}

private class RegionDrawing(context: Context) : View(context) {
    private val unit = resources.displayMetrics.density
    private val outline = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val white = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
    private val controls = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 2.5f * unit; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND }
    private val halo = Paint(controls).apply { color = 0xe6ffffff.toInt(); strokeWidth = 5 * unit }
    private val arrows = Path().apply {
        val arm = 15 * unit
        val head = 5 * unit
        for ((dx, dy) in listOf(1 to 0, -1 to 0, 0 to -1, 0 to 1)) {
            val x = dx * arm
            val y = dy * arm
            moveTo(0f, 0f); lineTo(x, y)
            moveTo(x - dx * head - dy * head, y - dy * head + dx * head)
            lineTo(x, y); lineTo(x - dx * head + dy * head, y - dy * head - dx * head)
        }
    }
    private var edit = false
    private var frame: CaptureRegion? = null
    fun appearance(settings: Settings, r: CaptureRegion) {
        outline.color = settings.captureRegionBorderColor
        controls.color = outline.color
        outline.strokeWidth = normalizedCaptureRegionBorderWidthDp(settings.captureRegionBorderWidthDp) * unit
        outline.strokeCap = if (settings.captureRegionBorderStyle == CaptureRegionBorderStyle.DOTTED) Paint.Cap.ROUND else Paint.Cap.BUTT
        outline.pathEffect = when (settings.captureRegionBorderStyle) {
            CaptureRegionBorderStyle.SOLID -> null
            CaptureRegionBorderStyle.DASHED -> DashPathEffect(floatArrayOf(10 * unit, 6 * unit), 0f)
            CaptureRegionBorderStyle.DOTTED -> DashPathEffect(floatArrayOf(.1f, outline.strokeWidth * 2), 0f)
        }
        edit = settings.captureRegionAdjustmentEnabled
        update(r)
    }
    fun update(r: CaptureRegion) { frame = r; postInvalidateOnAnimation() }
    override fun onDraw(canvas: Canvas) {
        val r = frame ?: return
        val b = captureRegionBorderRect(r, width, height, outline.strokeWidth) ?: return
        canvas.drawRect(b.left, b.top, b.right, b.bottom, outline)
        if (!edit) return
        fun corner(x: Int, y: Int) {
            canvas.drawCircle(x.toFloat(), y.toFloat(), 7 * unit, white)
            canvas.drawCircle(x.toFloat(), y.toFloat(), 7 * unit, controls)
        }
        corner(r.left, r.top); corner(r.right, r.top); corner(r.left, r.bottom); corner(r.right, r.bottom)
        canvas.save()
        canvas.translate(r.left + r.width / 2f, r.top + r.height / 2f)
        canvas.drawPath(arrows, halo); canvas.drawPath(arrows, controls)
        canvas.restore()
    }
}
