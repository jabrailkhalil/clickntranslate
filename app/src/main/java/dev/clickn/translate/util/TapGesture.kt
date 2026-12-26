package dev.clickn.translate.util

import android.content.Context
import android.view.MotionEvent
import android.view.ViewConfiguration
import kotlin.math.abs

/** Once a gesture has moved too far or acquired a second pointer it cannot become a tap. */
internal class TapGesture(private val slop: Float, private val timeout: Long) {
    constructor(context: Context) : this(
        ViewConfiguration.get(context).scaledTouchSlop.toFloat(),
        ViewConfiguration.getLongPressTimeout().toLong(),
    )

    private var started: Long? = null
    private var x = 0f
    private var y = 0f

    fun begin(x: Float, y: Float, time: Long) {
        this.x = x
        this.y = y
        started = time
    }

    fun move(x: Float, y: Float) {
        if (abs(x - this.x) > slop || abs(y - this.y) > slop) cancel()
    }

    fun end(x: Float, y: Float, time: Long): Boolean {
        move(x, y)
        val at = started ?: return false
        cancel()
        return time - at in 0 until timeout
    }

    fun cancel() { started = null }

    fun isTap(event: MotionEvent): Boolean {
        if (event.pointerCount != 1) {
            cancel()
            return false
        }
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> begin(event.x, event.y, event.eventTime)
            MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                for (i in 0 until event.historySize) move(event.getHistoricalX(i), event.getHistoricalY(i))
                if (event.actionMasked == MotionEvent.ACTION_UP) return end(event.x, event.y, event.eventTime)
                move(event.x, event.y)
            }
            else -> cancel()
        }
        return false
    }
}
