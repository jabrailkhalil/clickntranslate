package dev.clickn.translate.overlay

import android.animation.ValueAnimator
import android.view.View
import android.view.animation.LinearInterpolator

/** The view owns the request, while Android owns the timebase and its motion preferences. */
internal class OverlayRingClock(private val view: View, private val linear: Boolean) :
    View.OnAttachStateChangeListener {
    var fraction = 0f
        private set
    private var requestedPeriod: Long? = null
    private var repeating = false
    private var current: ValueAnimator? = null
    val active get() = requestedPeriod != null

    init { view.addOnAttachStateChangeListener(this) }

    fun start(period: Long, repeat: Boolean, restart: Boolean) {
        val millis = period.coerceAtLeast(0L)
        if (!restart && requestedPeriod == millis && repeating == repeat) return
        cancelCallbacks()
        fraction = 0f
        requestedPeriod = millis
        repeating = repeat
        refresh(view.isShown)
        view.invalidate()
    }

    fun stop() {
        requestedPeriod = null
        cancelCallbacks()
        fraction = 0f
        view.invalidate()
    }

    fun refresh(visible: Boolean) {
        val period = requestedPeriod ?: return
        if (!visible || !view.isAttachedToWindow || view.windowVisibility != View.VISIBLE) {
            cancelCallbacks()
            return
        }
        if (current != null) return
        if (period == 0L || !ValueAnimator.areAnimatorsEnabled()) {
            fraction = 1f
            view.invalidate()
            return
        }
        val clock = ValueAnimator.ofFloat(0f, 1f)
        current = clock
        clock.duration = period
        if (linear) clock.interpolator = LinearInterpolator()
        if (repeating) clock.repeatCount = ValueAnimator.INFINITE
        clock.addUpdateListener {
            fraction = it.animatedFraction
            view.invalidate()
        }
        clock.start()
    }

    private fun cancelCallbacks() {
        current?.let {
            it.removeAllUpdateListeners()
            it.cancel()
        }
        current = null
    }

    override fun onViewAttachedToWindow(v: View) { refresh(v.isShown) }
    override fun onViewDetachedFromWindow(v: View) { cancelCallbacks() }
}
