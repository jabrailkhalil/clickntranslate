package dev.clickn.translate.overlay

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.TextView
import dev.clickn.translate.R
import timber.log.Timber

internal class FloatingLongPressCueOverlay(
    private val context: Context,
    private val windowManager: WindowManager,
    private val overlayType: Int,
) {
    private var shown: TextView? = null
    private var motion: ValueAnimator? = null
    private fun dp(n: Int) = (context.resources.displayMetrics.density * n).toInt()

    fun show(ballBounds: Rect) {
        dismiss()
        try {
            val bounds = if (Build.VERSION.SDK_INT >= 30) windowManager.currentWindowMetrics.bounds else {
                @Suppress("DEPRECATION")
                Rect().also { windowManager.defaultDisplay.getRectSize(it) }
            }
            if (bounds.isEmpty) return
            val ball = OverlayIntRect(ballBounds.left - bounds.left, ballBounds.top - bounds.top,
                ballBounds.right - bounds.left, ballBounds.bottom - bounds.top)
            val rightOfBall = ball.left.toLong() + ball.right < bounds.width().toLong()
            val caption = context.getString(R.string.floating_tour_hold_cue)
            val cue = TextView(context).apply {
                text = if (rightOfBall) "← $caption" else "$caption →"
                setTextColor(Color.WHITE)
                textSize = 16f
                setTypeface(typeface, Typeface.BOLD)
                setPadding(dp(14), dp(9), dp(14), dp(9))
                background = GradientDrawable().also {
                    it.setColor(Color.rgb(24, 92, 190))
                    it.cornerRadius = dp(18).toFloat()
                }
                elevation = dp(8).toFloat()
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
            }
            cue.measure(View.MeasureSpec.makeMeasureSpec(bounds.width(), View.MeasureSpec.AT_MOST),
                View.MeasureSpec.makeMeasureSpec(bounds.height(), View.MeasureSpec.AT_MOST))
            val location = cuePosition(ball, rightOfBall, bounds.width(), bounds.height(),
                cue.measuredWidth, cue.measuredHeight, dp(10), dp(24), dp(22))
            val params = WindowManager.LayoutParams(cue.measuredWidth, cue.measuredHeight, overlayType,
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT).apply {
                gravity = Gravity.LEFT or Gravity.TOP
                x = location.first
                y = location.second
                if (Build.VERSION.SDK_INT >= 30) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
                else if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
            windowManager.addView(cue, params)
            shown = cue
            val travel = if (rightOfBall) -minOf(dp(7), location.first) else minOf(dp(7), bounds.width() - location.first - cue.measuredWidth)
            if (travel != 0 && ValueAnimator.areAnimatorsEnabled()) {
                val clock = ValueAnimator.ofFloat(0f, travel.toFloat())
                motion = clock
                clock.repeatMode = ValueAnimator.REVERSE
                clock.repeatCount = ValueAnimator.INFINITE
                clock.duration = 550
                clock.addUpdateListener { cue.translationX = it.animatedValue as Float }
                cue.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
                    override fun onViewAttachedToWindow(v: View) = Unit
                    override fun onViewDetachedFromWindow(v: View) {
                        clock.removeAllUpdateListeners()
                        clock.cancel()
                        if (shown === cue) { shown = null; motion = null }
                        v.removeOnAttachStateChangeListener(this)
                    }
                })
                clock.start()
            }
        } catch (unavailable: RuntimeException) {
            dismiss()
            Timber.d(unavailable, "Android could not display the long-press hint")
        }
    }

    fun dismiss() {
        motion?.let { it.removeAllUpdateListeners(); it.cancel() }
        motion = null
        val old = shown ?: return
        shown = null
        try { windowManager.removeView(old) }
        catch (gone: RuntimeException) { Timber.d(gone, "Long-press hint already detached") }
    }
}

internal fun cuePosition(ball: OverlayIntRect, rightOfBall: Boolean, viewportWidth: Int, viewportHeight: Int,
                        labelWidth: Int, labelHeight: Int, gap: Int, topMargin: Int, centerOffset: Int): Pair<Int, Int> {
    val right = (viewportWidth - labelWidth).coerceAtLeast(0)
    val bottom = (viewportHeight - labelHeight).coerceAtLeast(0)
    val x = if (rightOfBall) ball.right.toLong() + gap else ball.left.toLong() - gap - labelWidth
    val y = (ball.top.toLong() + ball.bottom) / 2L - centerOffset
    return x.coerceIn(0L, right.toLong()).toInt() to y.coerceIn(topMargin.coerceIn(0, bottom).toLong(), bottom.toLong()).toInt()
}
