package dev.clickn.translate.overlay

import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.View.MeasureSpec
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import dev.clickn.translate.R
import timber.log.Timber

internal class FloatingMenuTourOverlay(
    private val context: Context,
    private val windowManager: WindowManager,
    private val overlayType: Int,
) {
    private data class Step(val progress: String, val title: String, val body: String,
                            val primary: String?, val advance: () -> Unit, val skip: (() -> Unit)?,
                            val celebrate: Boolean, val focusArea: Rect?)

    private var attached: View? = null

    fun show(anchorCenterY: Int, progress: String, title: String, body: String,
             actionLabel: String?, onAction: () -> Unit, onSkip: (() -> Unit)?, celebration: Boolean = false,
             focusArea: Rect? = null) {
        display(anchorCenterY, Step(progress, title, body, actionLabel, onAction, onSkip, celebration, focusArea),
            confirming = false)
    }

    private fun display(anchor: Int, step: Step, confirming: Boolean) {
        dismiss()
        val dark = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
        val palette = FloatingMenuTourPalette.colors(dark)
        val bounds = screenBounds()
        val inset = minOf(dp(16), (bounds.width() - 1).coerceAtLeast(0) / 2)
        // In landscape a card above/below a centred target can show only half a title.
        // Use the wider side of the button and its cue (or the highlighted menu item).
        val focus = step.focusArea.takeUnless { confirming }
        val leftRoom = focus?.left ?: 0
        val rightRoom = focus?.let { bounds.width() - it.right } ?: 0
        val sideWidth = maxOf(leftRoom, rightRoom) - 2 * inset
        val toSide = bounds.width() > bounds.height() && sideWidth >= dp(220)
        val windowWidth = if (toSide) sideWidth else (bounds.width() - 2 * inset).coerceAtLeast(1)
        val offsetX = if (toSide && rightRoom > leftRoom) bounds.width() - rightRoom + inset else inset
        val short = bounds.height() < dp(400)
        val gap = if (short) dp(8) else dp(20)
        val below = (focus?.centerY() ?: anchor) < bounds.height() / 2
        val limit = (bounds.height() - 2 * gap).coerceAtLeast(1)
        val maxHeight = if (!toSide && focus != null) {
            val room = if (below) bounds.height() - focus.bottom else focus.top
            (room - gap - dp(8)).coerceIn(minOf(dp(120), limit), limit)
        } else limit
        val card = object : LinearLayout(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                super.onMeasure(widthMeasureSpec, MeasureSpec.makeMeasureSpec(maxHeight, MeasureSpec.AT_MOST))
            }
        }.apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), if (short) dp(10) else dp(18), dp(16), if (short) dp(8) else dp(14))
            elevation = dp(12).toFloat()
            background = rounded(20, palette.surface).apply { setStroke(dp(2), palette.border) }
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        }
        val content = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        if (!confirming && step.celebrate) {
            content.addView(TextView(context).apply {
                text = "🎉  ✨  🎊"
                gravity = Gravity.CENTER
                textSize = 32f
                alpha = 0f
                scaleX = 0.72f
                scaleY = 0.72f
                animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(450L).start()
            })
        }
        fun label(normal: String, confirmation: Int) = if (confirming) context.getString(confirmation) else normal
        content.addView(text(label(step.progress, R.string.floating_tour_skip_confirm_progress), 12, palette.accent))
        content.addView(text(label(step.title, R.string.floating_tour_skip_confirm_title), 19, palette.text).apply {
            setTypeface(typeface, Typeface.BOLD)
            setPadding(0, dp(6), 0, 0)
        })
        content.addView(text(label(step.body, R.string.floating_tour_skip_confirm_body), 15, palette.secondaryText).apply {
            setLineSpacing(0f, 1.12f)
            setPadding(0, dp(8), 0, dp(8))
        })
        val buttons = LinearLayout(context).apply { gravity = Gravity.END or Gravity.CENTER_VERTICAL }
        fun action(event: FloatingMenuTourSkipEvent) {
            when (FloatingMenuTourSkipPolicy.action(confirming, event)) {
                FloatingMenuTourSkipAction.SHOW_CONFIRMATION -> display(anchor, step, true)
                FloatingMenuTourSkipAction.RESUME_TOUR -> display(anchor, step, false)
                FloatingMenuTourSkipAction.COMPLETE_TOUR -> step.skip?.invoke()
                FloatingMenuTourSkipAction.IGNORE -> Unit
            }
        }
        fun add(caption: String, primary: Boolean, click: () -> Unit) {
            val button = Button(context).apply {
                text = caption
                isAllCaps = false
                textSize = 14f
                gravity = Gravity.CENTER
                minHeight = dp(48)
                minWidth = 0
                setTextColor(if (primary) palette.actionText else palette.secondaryText)
                setPadding(dp(14), dp(6), dp(14), dp(6))
                elevation = 0f
                stateListAnimator = null
                background = rounded(10, if (primary) palette.accent else Color.TRANSPARENT)
                setOnClickListener { if (attached === card) click() }
            }
            buttons.addView(button, LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply {
                if (buttons.childCount > 0) marginStart = dp(8)
            })
        }
        if (confirming) {
            add(context.getString(R.string.floating_tour_continue), false) { action(FloatingMenuTourSkipEvent.CONTINUE_TOUR) }
            add(context.getString(R.string.floating_tour_confirm_skip), true) { action(FloatingMenuTourSkipEvent.CONFIRM_SKIP) }
        } else {
            if (step.skip != null) add(context.getString(R.string.floating_tour_skip), false) { action(FloatingMenuTourSkipEvent.REQUEST_SKIP) }
            step.primary?.let { add(it, true, step.advance) }
        }
        layoutCard(card, content, buttons, windowWidth, maxHeight)
        val flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
        val params = WindowManager.LayoutParams(windowWidth,
            WRAP_CONTENT, overlayType, flags, PixelFormat.TRANSLUCENT).apply {
            gravity = Gravity.LEFT or if (below) Gravity.BOTTOM else Gravity.TOP
            x = offsetX
            y = gap
            fitFloatingFrame()
        }
        try {
            windowManager.addView(card, params)
            attached = card
        } catch (error: RuntimeException) { Timber.w(error, "Cannot attach the floating guide") }
    }

    private fun layoutCard(card: LinearLayout, content: LinearLayout, buttons: LinearLayout, width: Int, height: Int) {
        val available = (width - card.paddingLeft - card.paddingRight).coerceAtLeast(1)
        val exact = MeasureSpec.makeMeasureSpec(available, MeasureSpec.EXACTLY)
        val natural = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
        // A horizontal LinearLayout gives the second action only the pixels left
        // by the first. Measure both full captions before deciding to share a row.
        buttons.measure(natural, natural)
        if (buttons.childCount > 1 && buttons.measuredWidth > available) {
            buttons.orientation = LinearLayout.VERTICAL
            for (i in 0 until buttons.childCount) {
                buttons.getChildAt(i).layoutParams = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
                    if (i > 0) topMargin = dp(4)
                }
            }
        }
        buttons.measure(exact, natural)
        content.measure(exact, natural)
        val room = (height - card.paddingTop - card.paddingBottom - buttons.measuredHeight).coerceAtLeast(1)
        // Keep both actions reachable in landscape and with larger system fonts.
        if (content.measuredHeight > room) {
            val scroll = ScrollView(context).apply {
                scrollBarStyle = View.SCROLLBARS_INSIDE_INSET
                addView(content, MATCH_PARENT, WRAP_CONTENT)
            }
            card.addView(scroll, MATCH_PARENT, room)
        } else {
            card.addView(content, MATCH_PARENT, WRAP_CONTENT)
        }
        card.addView(buttons, MATCH_PARENT, WRAP_CONTENT)
    }

    @Suppress("DEPRECATION")
    private fun screenBounds(): Rect = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) windowManager.floatingFrame()
        else Rect().also { windowManager.defaultDisplay.getRectSize(it) }

    private fun dp(value: Int) = (value * context.resources.displayMetrics.density).toInt()
    private fun rounded(radius: Int, color: Int) = GradientDrawable().apply {
        cornerRadius = dp(radius).toFloat()
        setColor(color)
    }
    private fun text(value: String, size: Int, color: Int) = TextView(context).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(color)
    }

    fun dismiss() {
        val previous = attached ?: return
        attached = null
        try { windowManager.removeView(previous) }
        catch (removed: IllegalArgumentException) { Timber.d(removed, "Floating guide was already detached") }
    }
}
