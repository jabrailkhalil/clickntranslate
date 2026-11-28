package dev.clickn.translate.overlay

import android.graphics.Canvas
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.drawable.Drawable

internal class AdaptiveEraseDrawable(color: Int, private val eraseRects: List<OverlayIntRect>) : Drawable() {
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).also { it.color = color }

    override fun draw(canvas: Canvas) {
        if (eraseRects.isEmpty()) return
        val saved = canvas.save()
        try {
            canvas.translate(bounds.left.toFloat(), bounds.top.toFloat())
            for (area in eraseRects) canvas.drawRect(area.left.toFloat(), area.top.toFloat(),
                area.right.toFloat(), area.bottom.toFloat(), fill)
        } finally { canvas.restoreToCount(saved) }
    }

    override fun setAlpha(alpha: Int) {
        val opacity = alpha.coerceIn(0, 255)
        if (fill.alpha != opacity) {
            fill.alpha = opacity
            invalidateSelf()
        }
    }

    override fun setColorFilter(colorFilter: ColorFilter?) {
        if (fill.colorFilter !== colorFilter) {
            fill.colorFilter = colorFilter
            invalidateSelf()
        }
    }

    @Suppress("OVERRIDE_DEPRECATION")
    override fun getOpacity() = PixelFormat.TRANSLUCENT
}
