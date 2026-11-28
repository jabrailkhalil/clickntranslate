package dev.clickn.translate.capture

import android.content.Context
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import dev.clickn.translate.R

internal data class PickerToolbarPosition(val x: Int, val y: Int)

internal fun pickerToolbarPosition(
    width: Int, height: Int, barWidth: Int, barHeight: Int, selection: RegionSizeLabelRect?,
    gap: Int, margin: Int, bottomInset: Int, rtl: Boolean,
): PickerToolbarPosition {
    val roomX = (width - barWidth).coerceAtLeast(0)
    val roomY = (height - barHeight).coerceAtLeast(0)
    val edgeX = margin.coerceIn(0, roomX / 2)
    val edgeY = margin.coerceIn(0, roomY / 2)
    if (selection == null || minOf(selection.width, selection.height) < 20) {
        return PickerToolbarPosition(if (rtl) edgeX else roomX - edgeX, (roomY - bottomInset).coerceAtLeast(0))
    }
    val center = (selection.left.toLong() + selection.right) / 2
    val x = (center - barWidth / 2).coerceIn(edgeX.toLong(), (roomX - edgeX).toLong())
    val bottom = roomY - edgeY
    val below = selection.bottom.toLong() + gap
    val above = selection.top.toLong() - gap - barHeight
    val y = when {
        below >= edgeY && below <= bottom -> below.toInt()
        above >= edgeY && above <= bottom -> above.toInt()
        else -> bottom
    }
    return PickerToolbarPosition(x.toInt(), y)
}

/** The activity, transient translation tool and persistent region editor share the same toolbar. */
internal class RegionPickerPanel(
    context: Context,
    val picker: RegionPickerView,
    private val cancel: () -> Unit,
    confirm: (Rect) -> Unit,
    redrawText: Int = R.string.region_picker_btn_redo,
    cancelText: Int = R.string.region_picker_btn_cancel,
    confirmText: Int = R.string.region_picker_btn_confirm,
) : FrameLayout(context) {
    private val labels = intArrayOf(redrawText, cancelText, confirmText)
    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private fun shape(color: Int, radius: Int) = GradientDrawable().also {
        it.setColor(color)
        it.cornerRadius = dp(radius).toFloat()
    }

    private val tools = object : LinearLayout(context) {
        override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
            fun distribute(shrink: Boolean) {
                for (index in 0 until childCount) {
                    val params = getChildAt(index).layoutParams as LinearLayout.LayoutParams
                    params.width = if (shrink) 0 else WRAP_CONTENT
                    params.weight = if (shrink) 1f else 0f
                }
            }
            distribute(false)
            super.onMeasure(MeasureSpec.UNSPECIFIED, heightMeasureSpec)
            if (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) return
            val limit = MeasureSpec.getSize(widthMeasureSpec)
            if (measuredWidth > limit) {
                distribute(true)
                super.onMeasure(MeasureSpec.makeMeasureSpec(limit, MeasureSpec.EXACTLY), heightMeasureSpec)
            }
        }
    }

    init {
        isFocusable = true
        isFocusableInTouchMode = true
        tools.orientation = LinearLayout.HORIZONTAL
        tools.background = shape(0xCC222222.toInt(), 28)
        val inset = dp(8)
        tools.setPadding(inset, inset, inset, inset)
        labels.forEachIndexed { index, title ->
            val primary = index == labels.lastIndex
            val button = Button(context).apply {
                setText(title)
                isAllCaps = false
                setTextColor(if (primary) android.graphics.Color.WHITE else 0xFFE0E0E0.toInt())
                background = shape(if (primary) 0xFF1976D2.toInt() else 0xFF424242.toInt(), 20)
                minWidth = dp(72)
                setOnClickListener {
                    when (index) {
                        0 -> picker.resetToDrawing()
                        1 -> cancel()
                        else -> {
                            val rect = picker.currentRect()
                            if (rect != null && minOf(rect.width(), rect.height()) >= 20) confirm(rect) else cancel()
                        }
                    }
                }
            }
            tools.addView(button, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).also {
                it.marginStart = dp(4)
                it.marginEnd = dp(4)
            })
        }
        addView(picker, LayoutParams(MATCH_PARENT, MATCH_PARENT))
        addView(tools, LayoutParams(WRAP_CONTENT, WRAP_CONTENT))
        picker.onRectChanged = { if (isLaidOut) placeTools() }
    }

    fun updateLabels() {
        labels.forEachIndexed { index, resource -> (tools.getChildAt(index) as Button).setText(resource) }
        picker.invalidate()
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        super.onLayout(changed, left, top, right, bottom)
        placeTools()
    }

    private fun placeTools() {
        val selection = picker.currentRect()?.let { RegionSizeLabelRect(it.left, it.top, it.right, it.bottom) }
        val (x, y) = pickerToolbarPosition(width, height, tools.measuredWidth, tools.measuredHeight,
            selection, dp(12), dp(16), dp(32), layoutDirection == View.LAYOUT_DIRECTION_RTL)
        tools.layout(x, y, x + tools.measuredWidth, y + tools.measuredHeight)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode != KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(event)
        if (event.action == KeyEvent.ACTION_UP && !event.isCanceled) cancel()
        return true
    }
}
