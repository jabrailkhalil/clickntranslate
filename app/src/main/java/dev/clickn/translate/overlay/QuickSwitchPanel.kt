package dev.clickn.translate.overlay

import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.os.Build
import android.text.TextUtils
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.BaseAdapter
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView
import dev.clickn.translate.R
import dev.clickn.translate.data.BorderStyle
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.OverlayThemePalette
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.builtInOverlayPalette
import timber.log.Timber

internal fun panelAlpha(color: Int, alpha: Int) = (color and 0xffffff) or (alpha.coerceIn(0, 255) shl 24)
internal fun overlayColors(settings: Settings) = builtInOverlayPalette(settings.overlayTheme) ?: OverlayThemePalette(
    background = settings.customBgColor, foreground = settings.customFgColor,
    accent = settings.customBorderColor.takeUnless { it == 0 } ?: settings.customFgColor,
    muted = panelAlpha(settings.customFgColor, 176),
)

internal fun roundedOverlay(fill: Int, radius: Float) = GradientDrawable().apply { setColor(fill); cornerRadius = radius }

internal fun panelShade(color: Int, dark: Boolean): Int {
    fun channel(shift: Int): Int {
        val value = color ushr shift and 255
        return if (dark) (value * .6f).toInt() else value + ((255 - value) * .4f).toInt()
    }
    return (color and 0xff000000.toInt()) or (channel(16) shl 16) or (channel(8) shl 8) or channel(0)
}

internal fun overlayPanelFrame(settings: Settings, background: Int, radiusDp: Int, density: Float): Drawable =
    overlayThemeFrame(settings.overlayTheme, settings.customBorderWidth, settings.customBorderColor, settings.customBorderStyle,
        background, radiusDp * density, density)

internal fun overlayThemeFrame(theme: OverlayTheme, customWidth: Int, customColor: Int, customStyle: BorderStyle,
    background: Int, radius: Float, density: Float): Drawable {
    val widthDp = when (theme) {
        OverlayTheme.AMBER_GOLD -> 2
        OverlayTheme.PAPER_LIGHT, OverlayTheme.FROST_GLASS -> 1
        OverlayTheme.CLASSIC_DARK -> 0
        OverlayTheme.CUSTOM -> customWidth
    }
    if (widthDp <= 0) return roundedOverlay(background, radius)
    val width = (widthDp * density).toInt().coerceAtLeast(1)
    val style = if (theme == OverlayTheme.CUSTOM) customStyle else BorderStyle.SOLID
    val ink = builtInOverlayPalette(theme)?.accent ?: customColor
    val outer = roundedOverlay(background, radius)
    when (style) {
        BorderStyle.SOLID -> outer.setStroke(width, ink)
        BorderStyle.DASHED -> outer.setStroke(width, ink, density * 8, density * 5)
        BorderStyle.DOTTED -> outer.setStroke(width, ink, density * 2, density * 3)
        BorderStyle.DOUBLE, BorderStyle.GROOVE -> {
            val bevel = style == BorderStyle.GROOVE
            val offset = if (bevel) width else width + (3 * density).toInt()
            outer.setStroke(width, if (bevel) panelShade(ink, true) else ink)
            val inner = roundedOverlay(Color.TRANSPARENT, (radius - offset).coerceAtLeast(radius * .5f))
            inner.setStroke(width, if (bevel) panelShade(ink, false) else ink)
            return LayerDrawable(arrayOf(outer, inner)).apply { setLayerInset(1, offset, offset, offset, offset) }
        }
    }
    return outer
}

internal class QuickSwitchPanel(private val context: Context) {
    private val windows by lazy { context.getSystemService(Context.WINDOW_SERVICE) as WindowManager }
    private var installed: FrameLayout? = null
    val shown: Boolean get() = installed != null

    fun close() {
        val view = installed ?: return
        installed = null
        try { windows.removeView(view) } catch (failure: RuntimeException) { Timber.i(failure, "Picker disappeared") }
    }

    @Suppress("DEPRECATION")
    fun open(settings: Settings, content: LinearLayout, bordered: Boolean): View? {
        close()
        val surface = object : FrameLayout(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val width = (MeasureSpec.getSize(widthMeasureSpec) * .88f).toInt()
                super.onMeasure(MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY), heightMeasureSpec)
            }
        }
        val density = context.resources.displayMetrics.density
        val bg = overlayColors(settings).background
        surface.background = if (bordered) overlayPanelFrame(settings, bg, 16, density) else roundedOverlay(bg, 16 * density)
        surface.isClickable = true
        surface.setPadding(px(16), px(12), px(16), px(12))
        surface.addView(content, FrameLayout.LayoutParams(-1, -2))
        val backdrop = object : FrameLayout(context) {
            override fun dispatchKeyEvent(event: KeyEvent): Boolean {
                if (event.keyCode != KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(event)
                if (event.action == KeyEvent.ACTION_UP && !event.isCanceled) this@QuickSwitchPanel.close()
                return true
            }
        }
        backdrop.isFocusableInTouchMode = true
        backdrop.setBackgroundColor(0x55000000)
        backdrop.setOnClickListener { close() }
        backdrop.addView(surface, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val params = WindowManager.LayoutParams(-1, -1, type, WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT)
        params.gravity = Gravity.TOP or Gravity.START
        if (bordered) params.softInputMode = WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
        params.allowOverlayInDisplayCutout()
        try { windows.addView(backdrop, params) } catch (failure: RuntimeException) {
            Timber.w(failure, "Could not attach quick switch panel")
            return null
        }
        installed = backdrop
        backdrop.requestFocus()
        return backdrop
    }

    fun px(value: Int) = (context.resources.displayMetrics.density * value).toInt()

    fun text(value: CharSequence, color: Int, sp: Int, lines: Int = 1, bold: Boolean = false) = TextView(context).apply {
        text = value
        textSize = sp.toFloat()
        setTextColor(color)
        maxLines = lines
        ellipsize = TextUtils.TruncateAt.END
        if (bold) setTypeface(typeface, Typeface.BOLD)
    }

    fun column() = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
    fun row() = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
    fun flexible() = LinearLayout.LayoutParams(0, -2, 1f)
    fun header(parent: LinearLayout, color: Int): Pair<TextView, TextView> {
        val title = text("", color, 13)
        val x = text("×", color, 22).apply { gravity = Gravity.CENTER; setOnClickListener { close() } }
        x.contentDescription = context.getString(R.string.word_card_dismiss)
        parent.addView(row().apply {
            addView(title, flexible())
            addView(x, LinearLayout.LayoutParams(px(40), px(36)))
        })
        return title to x
    }

    fun choiceRow(colors: OverlayThemePalette, selected: Boolean, enabled: Boolean, verticalDp: Int) = row().apply {
        setPadding(px(10), px(verticalDp), px(10), px(verticalDp))
        val tint = if (!enabled) colors.muted else if (selected) colors.accent else Color.TRANSPARENT
        background = roundedOverlay(if (tint == Color.TRANSPARENT) tint else panelAlpha(tint, 0x24), px(8).toFloat())
        this.isEnabled = enabled
        addView(text(if (selected) "✓" else "", colors.accent, 16).apply { gravity = Gravity.CENTER },
            LinearLayout.LayoutParams(px(28), -2))
    }

    fun <T> list(parent: LinearLayout, heightRatio: Float, content: (T) -> View, enabled: (T) -> Boolean = { true },
        onClick: (T) -> Unit): (List<T>) -> Unit {
        var rows = emptyList<T>()
        val adapter = object : BaseAdapter() {
            override fun getCount() = rows.size
            override fun getItem(index: Int) = rows[index]
            override fun getItemId(index: Int) = index.toLong()
            override fun getView(position: Int, existing: View?, owner: ViewGroup?) = content(getItem(position))
            override fun areAllItemsEnabled() = false
            override fun isEnabled(position: Int) = enabled(getItem(position))
        }
        val list = object : ListView(context) {
            override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
                val height = (resources.displayMetrics.heightPixels * heightRatio).toInt()
                val limit = if (MeasureSpec.getMode(heightMeasureSpec) == MeasureSpec.UNSPECIFIED) height else height.coerceAtMost(MeasureSpec.getSize(heightMeasureSpec))
                super.onMeasure(widthMeasureSpec, MeasureSpec.makeMeasureSpec(limit, MeasureSpec.AT_MOST))
            }
        }
        list.divider = null
        list.adapter = adapter
        list.setOnItemClickListener { _, _, position, _ -> if (adapter.isEnabled(position)) onClick(adapter.getItem(position)) }
        parent.addView(list, LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(10) })
        return { values -> rows = values; adapter.notifyDataSetChanged(); list.setSelection(0) }
    }
}
