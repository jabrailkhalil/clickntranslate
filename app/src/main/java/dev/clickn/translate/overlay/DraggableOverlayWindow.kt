package dev.clickn.translate.overlay

import android.annotation.SuppressLint
import android.app.Dialog
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.os.Build
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.doOnLayout
import android.text.Selection
import android.text.Spannable
import android.text.TextUtils
import android.util.TypedValue
import android.view.ActionMode
import android.view.Gravity
import android.view.Menu
import android.view.MenuItem
import android.view.MotionEvent
import android.view.View
import android.view.Window
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.view.WindowCompat
import dev.clickn.translate.R
import dev.clickn.translate.data.BorderStyle
import dev.clickn.translate.data.OverlayTheme
import dev.clickn.translate.data.OverlayTextStyle
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import java.util.WeakHashMap
import kotlinx.coroutines.CoroutineScope
import kotlin.math.roundToInt

internal data class FloatingWindowLockSyncDecision(val locked: Boolean, val pendingLocked: Boolean?)
internal fun resolveFloatingWindowLockSync(currentLocked: Boolean, settingsLocked: Boolean,
    syncSettingsState: Boolean, pendingLocked: Boolean?): FloatingWindowLockSyncDecision {
    val acknowledged = syncSettingsState && (pendingLocked == null || pendingLocked == settingsLocked)
    return if (acknowledged) FloatingWindowLockSyncDecision(settingsLocked, null)
        else FloatingWindowLockSyncDecision(currentLocked, pendingLocked)
}

internal data class FloatingFrame(val x: Int, val y: Int, val width: Int, val height: Int) {
    fun dragged(dx: Int, dy: Int, screen: Pair<Int, Int>) = copy(
        x = (x.toLong() + dx).coerceIn(0L, (screen.first - width).coerceAtLeast(0).toLong()).toInt(),
        y = (y.toLong() + dy).coerceIn(0L, (screen.second - height).coerceAtLeast(0).toLong()).toInt(),
    )
    fun resized(dx: Int, dy: Int, screen: Pair<Int, Int>, minWidth: Int, minHeight: Int): FloatingFrame {
        fun add(a: Int, b: Int) = (a.toLong() + b).coerceIn(1L, Int.MAX_VALUE.toLong()).toInt()
        val fit = constrainOverlayWindowSize(add(width, dx), add(height, dy), screen.first - x, screen.second - y, minWidth, minHeight)
        return copy(width = fit.widthPx, height = fit.heightPx)
    }
    companion object {
        fun open(x: Int, y: Int, width: Int, height: Int, screen: Pair<Int, Int>, topInset: Int): FloatingFrame {
            val fit = constrainOverlayWindowSize(width, height, screen.first, screen.second, 1, 1)
            fun position(saved: Int, size: Int, screen: Int, inset: Int): Int {
                val end = (screen - size).coerceAtLeast(0)
                val hidden = saved == -1 || saved.toLong() + size <= 0 || saved >= screen
                return (if (hidden) end / 2 else saved).coerceIn(inset.coerceIn(0, end), end)
            }
            return FloatingFrame(position(x, fit.widthPx, screen.first, 0), position(y, fit.heightPx, screen.second, topInset), fit.widthPx, fit.heightPx)
        }
    }
}

class DraggableOverlayWindow(
    private val context: Context,
    private val settingsRepository: SettingsRepository,
    private val ioScope: CoroutineScope
) {
    private val placementWrites = LatestOverlayWrite(ioScope)
    private val lockWrites = LatestOverlayWrite(ioScope)
    @Volatile var locked: Boolean = false

    @Volatile var theme: OverlayTheme = OverlayTheme.CLASSIC_DARK
    @Volatile var alpha: Float = 0.85f
    @Volatile var customBg: Int = 0xF2000000.toInt()
    @Volatile var customFg: Int = 0xFFFFFFFF.toInt()
    @Volatile var customBorder: Int = 0
    @Volatile var customBorderWidthDp: Int = 0
    @Volatile var borderStyle: BorderStyle = BorderStyle.SOLID

    @Volatile var initialX: Int = -1
    @Volatile var initialY: Int = -1
    @Volatile var widthDp: Int = 320
    @Volatile var heightDp: Int = 180

    private val overlayType = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY

    private val wm: WindowManager by lazy { createDisplayBoundWm() }
    private val sourceVisibility = sourceCaptureViewVisibility()
    private var hiddenForCapture = false
    private var sourceTouchActive = false

    private var rootView: View? = null
    private var dialog: Dialog? = null
    private var layoutParams: WindowManager.LayoutParams? = null
    private var contentSlot: FrameLayout? = null
    private var transientLayer: FrameLayout? = null
    private var wordPreviewView: View? = null
    private var wordPreviewDismissAction: (() -> Unit)? = null
    private var activeSelectionActionMode: ActionMode? = null
    private val selectableTextViews: MutableMap<TextView, () -> Boolean> = WeakHashMap()
    private var lastKnownScreenW: Int = 0
    private var lastKnownScreenH: Int = 0
    private var headerView: View? = null
    private var footerView: View? = null
    private var lockButtonView: ImageView? = null
    private var onDismiss: (() -> Unit)? = null
    @Volatile private var pendingLockedState: Boolean? = null

    fun isShown(): Boolean = rootView != null

    fun canObserveSource(): Boolean = !sourceTouchActive && activeSelectionActionMode == null &&
        wordPreviewView == null && selectableTextViews.keys.none { it.hasSelection() }

    fun hideForSourceObservation(): SourceObservationLease = sourceVisibility.hideForSourceObservation()

    internal fun observationExclusionRects(): List<Rect> =
        listOfNotNull(rootView?.observationBounds(), wordPreviewView?.observationBounds())

    fun setHiddenForCapture(hidden: Boolean): Boolean {
        hiddenForCapture = hidden
        val root = rootView ?: return false
        sourceVisibility.setDesired(root, if (hidden) View.INVISIBLE else View.VISIBLE)
        dialog?.window?.decorView?.let {
            sourceVisibility.setDesired(it, if (hidden) View.INVISIBLE else View.VISIBLE)
        }
        return true
    }

    fun currentBounds(): android.graphics.Rect? {
        val p = layoutParams ?: return null
        return android.graphics.Rect(p.x, p.y, p.x + p.width, p.y + p.height)
    }

    @SuppressLint("ClickableViewAccessibility")
    fun show(content: View, onDismiss: (() -> Unit)? = null) {
        hide()
        this.onDismiss = onDismiss
        val screen = currentScreenSize()
        val desired = FloatingFrame.open(initialX, initialY, dp(widthDp.coerceAtLeast(MIN_WIDTH_DP)),
            dp(heightDp.coerceAtLeast(MIN_HEIGHT_DP)), screen, statusBarHeightPx())
        val params = newLayoutParams(desired.width, desired.height)
        params.gravity = Gravity.TOP or Gravity.LEFT
        write(desired, params)
        val root = buildShell(content)
        if (showDialogHost(root, params).isFailure) {
            endActiveSelection()
            releaseViews()
            return
        }
        rootView = root
        layoutParams = params
        lastKnownScreenW = screen.first
        lastKnownScreenH = screen.second
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            root.doOnLayout {
                if (rootView !== root || layoutParams !== params) return@doOnLayout
                val top = statusBarHeightPx().coerceAtMost((screen.second - params.height).coerceAtLeast(0))
                if (params.y < top) {
                    params.y = top
                    updateWindowLayout(params)
                }
            }
        }
        applyLocked()
    }
    private fun dp(value: Int) = (value * context.resources.displayMetrics.density).roundToInt()
    private fun frame(p: WindowManager.LayoutParams) = FloatingFrame(p.x, p.y, p.width, p.height)
    private fun write(f: FloatingFrame, p: WindowManager.LayoutParams) {
        p.x = f.x; p.y = f.y; p.width = f.width; p.height = f.height
    }
    private fun releaseViews() {
        rootView = null
        layoutParams = null
        contentSlot = null
        transientLayer = null
        headerView = null
        footerView = null
        lockButtonView = null
        lastKnownScreenW = 0
        lastKnownScreenH = 0
        onDismiss = null
    }

    fun onConfigurationChanged() {
        val params = layoutParams ?: return
        val screen = currentScreenSize()
        if (screen.first <= 0 || screen.second <= 0 || screen == (lastKnownScreenW to lastKnownScreenH)) return
        fun project(value: Int, before: Int, now: Int) = (value.toLong() * now / before.coerceAtLeast(1)).toInt()
        val new = FloatingFrame.open(project(params.x, lastKnownScreenW, screen.first), project(params.y, lastKnownScreenH, screen.second),
            dp(widthDp.coerceAtLeast(MIN_WIDTH_DP)), dp(heightDp.coerceAtLeast(MIN_HEIGHT_DP)), screen, statusBarHeightPx())
        write(new, params)
        updateWindowLayout(params)
        lastKnownScreenW = screen.first
        lastKnownScreenH = screen.second
        initialX = new.x
        initialY = new.y
        persistGeometry()
    }

    fun setContent(content: View) {
        val host = contentSlot ?: return
        endActiveSelection()
        dismissWordPreview()
        host.removeAllViews()
        host.addView(content, FrameLayout.LayoutParams(-1, -1))
        applyLocked()
    }

    /** Shows the compact three-line dictionary preview inside the existing floating window. */
    internal fun showWordPreview(anchorInWindow: Rect, content: FloatingWordPreviewContent, onSpeak: (() -> Unit)?,
        onOpenDetails: (() -> Unit)?, textSizeSp: Float, textStyle: OverlayTextStyle, typeface: Typeface?, accentColor: Int,
        onPreviewDismissed: () -> Unit) {
        val layer = transientLayer ?: return
        removeWordPreview(false)
        val open = onOpenDetails?.let { callback -> { dismissWordPreview(); callback() } }
        val card = buildWordPreviewCard(content, onSpeak, open, textSizeSp, textStyle, typeface, accentColor)
        val margins = FrameLayout.LayoutParams(-1, -2).apply { leftMargin = dp(10); rightMargin = dp(10) }
        wordPreviewView = card
        wordPreviewDismissAction = onPreviewDismissed
        layer.addView(card, margins)
        card.post {
            if (wordPreviewView !== card || layer.height <= 0 || layer.width <= 0) return@post
            val location = IntArray(2)
            layer.getLocationInWindow(location)
            val edge = dp(8)
            val above = anchorInWindow.top - location[1] - card.height - dp(6)
            val target = if (above >= edge) above else anchorInWindow.bottom - location[1] + dp(6)
            margins.topMargin = target.coerceIn(edge, (layer.height - card.height - edge).coerceAtLeast(edge))
            card.layoutParams = margins
        }
    }

    fun dismissWordPreview() {
        removeWordPreview(notifyDismissed = true)
    }

    private fun removeWordPreview(notifyDismissed: Boolean) {
        val preview = wordPreviewView
        val dismissAction = wordPreviewDismissAction
        wordPreviewView = null
        wordPreviewDismissAction = null
        (preview?.parent as? FrameLayout)?.removeView(preview)
        if (notifyDismissed) dismissAction?.invoke()
    }

    /**
     * Makes this text selectable inside the current floating window and extends the platform
     * selection toolbar with the app's selected-text speech action when TTS is enabled.
     */
    fun configureSelectableText(textView: TextView, isContentSelectable: () -> Boolean, speechLabel: String,
        selectionSpeechAction: () -> ((String) -> Unit)?, correctionLabel: String, selectionCorrectionAction: () -> (() -> Unit)?) {
        selectableTextViews[textView] = isContentSelectable
        textView.isFocusableInTouchMode = true
        fun selection() = selectedTextForSpeech(textView.text, textView.selectionStart, textView.selectionEnd)
        fun visible(menu: Menu): Boolean {
            val valid = selection() != null
            menu.findItem(R.id.action_speak_selected_text)?.isVisible = valid && selectionSpeechAction() != null
            menu.findItem(R.id.action_correct_translation)?.isVisible = valid && selectionCorrectionAction() != null
            return true
        }
        textView.setCustomSelectionActionModeCallback(object : ActionMode.Callback {
            override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean {
                if (!(isContentSelectable() && !locked)) return false
                activeSelectionActionMode = mode
                setSelectionWindowFocusable(floatingWindowNeedsKeyFocus(locked, selectionActive = true))
                val speech = menu.add(Menu.NONE, R.id.action_speak_selected_text, 100, speechLabel)
                speech.setIcon(R.drawable.ic_volume_up)
                speech.setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
                menu.add(Menu.NONE, R.id.action_correct_translation, 101, correctionLabel).setShowAsAction(MenuItem.SHOW_AS_ACTION_IF_ROOM)
                return visible(menu)
            }
            override fun onPrepareActionMode(mode: ActionMode, menu: Menu) = visible(menu)
            override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean {
                val selected = selection() ?: return false
                when (item.itemId) {
                    R.id.action_speak_selected_text -> {
                        val speak = selectionSpeechAction() ?: return false
                        speak(selected)
                        mode.finish()
                    }
                    R.id.action_correct_translation -> {
                        val correct = selectionCorrectionAction() ?: return false
                        mode.finish()
                        correct()
                    }
                    else -> return false
                }
                return true
            }
            override fun onDestroyActionMode(mode: ActionMode) {
                if (mode !== activeSelectionActionMode) return
                activeSelectionActionMode = null
                setSelectionWindowFocusable(false)
            }
        })
        refreshSelectableTextViews()
    }
    fun refreshSelectableTextViews() {
        for ((field, isContentSelectable) in selectableTextViews) {
            val allow = !locked && isContentSelectable()
            if (allow != field.isTextSelectable) field.setTextIsSelectable(allow)
        }
    }

    private fun showDialogHost(root: View, params: WindowManager.LayoutParams): Result<Unit> {
        val opening = runCatching { Dialog(context, R.style.Theme_ClickTranslate_Transparent) }
        val host = opening.getOrElse { return Result.failure(it) }
        return runCatching {
            host.requestWindowFeature(Window.FEATURE_NO_TITLE)
            host.setCancelable(false)
            host.setCanceledOnTouchOutside(false)
            host.setContentView(root)
            val window = requireNotNull(host.window)
            window.setType(params.type)
            window.setDimAmount(0f)
            window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
            window.setBackgroundDrawableResource(android.R.color.transparent)
            window.decorView.setBackgroundColor(Color.TRANSPARENT)
            WindowCompat.setDecorFitsSystemWindows(window, false)
            applyWindowLayoutParams(window, params)
            val initial = if (hiddenForCapture) View.INVISIBLE else View.VISIBLE
            sourceVisibility.track(root, initial)
            sourceVisibility.track(window.decorView, initial)
            host.show()
            sourceVisibility.setDesired(window.decorView, initial)
            applyWindowLayoutParams(window, params)
            dialog = host
        }.onFailure {
            sourceVisibility.untrack(root)
            host.window?.decorView?.let(sourceVisibility::untrack)
            runCatching { host.dismiss() }
        }
    }

    private fun updateWindowLayout(params: WindowManager.LayoutParams) { dialog?.window?.let { applyWindowLayoutParams(it, params) } }
    private fun applyWindowLayoutParams(window: Window, params: WindowManager.LayoutParams) {
        val flags = WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
        window.setFlags(params.flags, flags)
        val current = window.attributes
        current.gravity = params.gravity
        current.format = params.format
        current.width = params.width
        current.height = params.height
        current.x = params.x
        current.y = params.y
        current.allowOverlayInDisplayCutout()
        if (Build.VERSION.SDK_INT >= 30) { current.fitInsetsSides = 0; current.fitInsetsTypes = 0 }
        window.attributes = current
    }
    private fun setSelectionWindowFocusable(focusable: Boolean) {
        val p = layoutParams ?: return
        val flag = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
        val shouldIgnore = locked || !focusable
        if (((p.flags and flag) != 0) == shouldIgnore) return
        p.flags = if (shouldIgnore) p.flags or flag else p.flags and flag.inv()
        updateWindowLayout(p)
    }
    private fun endActiveSelection() {
        activeSelectionActionMode?.finish()
        activeSelectionActionMode = null
        for (field in selectableTextViews.keys) {
            (field.text as? Spannable)?.let { Selection.removeSelection(it) }
            field.clearFocus()
        }
        setSelectionWindowFocusable(false)
    }

    fun hide() {
        val host = dialog
        if (rootView == null && host == null) return
        sourceTouchActive = false
        rootView?.let(sourceVisibility::untrack)
        host?.window?.decorView?.let(sourceVisibility::untrack)
        endActiveSelection()
        dismissWordPreview()
        dialog = null
        releaseViews()
        runCatching { host?.dismiss() }
    }

    fun resetToDefault() {
        widthDp = DEFAULT_WIDTH_DP
        heightDp = DEFAULT_HEIGHT_DP
        initialX = -1
        initialY = -1
        val params = layoutParams ?: return
        val centered = FloatingFrame.open(-1, -1, dp(widthDp), dp(heightDp), currentScreenSize(), 0)
        write(centered, params)
        updateWindowLayout(params)
        persistGeometry()
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun buildShell(content: View): View {
        val root = SourceObservationRoot(context) { sourceTouchActive = it }.apply {
            background = shellBackground()
            alpha = this@DraggableOverlayWindow.alpha
        }
        val wrap = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        val header = FrameLayout(context).apply { setBackgroundColor(0x40000000) }
        val footer = FrameLayout(context).apply { setBackgroundColor(0x30000000) }
        fun bar(host: FrameLayout, width: Int, height: Int, align: Int, margin: Int) {
            val detail = View(context).apply { background = roundedOverlay(themeFgMutedColor(), dp(height).toFloat()) }
            host.addView(detail, FrameLayout.LayoutParams(dp(width), dp(height), align).apply { marginEnd = dp(margin) })
        }
        fun icon(resource: Int, padding: Int, description: String, click: () -> Unit) = ImageView(context).apply {
            setImageResource(resource)
            imageTintList = android.content.res.ColorStateList.valueOf(themeFgColor())
            val inset = dp(padding)
            setPadding(inset, inset, inset, inset)
            isFocusable = true
            contentDescription = description
            setOnClickListener { click() }
        }
        bar(header, 32, 4, Gravity.CENTER, 0)
        val close = icon(android.R.drawable.ic_menu_close_clear_cancel, 6, context.getString(R.string.word_card_dismiss)) {
            onDismiss?.invoke() ?: hide()
        }
        header.addView(close, FrameLayout.LayoutParams(dp(28), dp(28), Gravity.END or Gravity.CENTER_VERTICAL).apply { marginEnd = dp(4) })
        bar(footer, 40, 6, Gravity.END or Gravity.CENTER_VERTICAL, 8)
        headerView = header
        footerView = footer
        attachDragListener(header)
        attachResizeListener(footer)
        wrap.addView(header, LinearLayout.LayoutParams(-1, dp(HEADER_HEIGHT_DP)))
        val slot = FrameLayout(context).apply { addView(content, FrameLayout.LayoutParams(-1, -1)) }
        contentSlot = slot
        val scroll = ScrollView(context).apply { addView(slot, FrameLayout.LayoutParams(-1, -2)) }
        wrap.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        wrap.addView(footer, LinearLayout.LayoutParams(-1, dp(FOOTER_HEIGHT_DP)))
        root.addView(wrap, FrameLayout.LayoutParams(-1, -1))
        val popups = FrameLayout(context).apply { clipChildren = false; clipToPadding = false }
        transientLayer = popups
        root.addView(popups, FrameLayout.LayoutParams(-1, -1))
        val lock = icon(lockIconRes(locked), 5, context.getString(R.string.settings_search_item_floating_window_locked)) { toggleLocked() }
        lockButtonView = lock
        root.addView(lock, FrameLayout.LayoutParams(dp(LOCK_BTN_DP), dp(LOCK_BTN_DP), Gravity.TOP or Gravity.START).apply {
            topMargin = dp(4); marginStart = dp(4)
        })
        return root
    }

    private fun buildWordPreviewCard(content: FloatingWordPreviewContent, onSpeak: (() -> Unit)?, onOpenDetails: (() -> Unit)?,
        textSizeSp: Float, textStyle: OverlayTextStyle, typeface: Typeface?, accentColor: Int): View {
        val border = when (theme) {
            OverlayTheme.CUSTOM -> if (customBorderWidthDp > 0) customBorder else themeFgMutedColor()
            OverlayTheme.CLASSIC_DARK -> themeFgMutedColor()
            else -> dev.clickn.translate.data.builtInOverlayPalette(theme)?.accent ?: themeFgMutedColor()
        }
        return compactResultPreview(context, content, textStyle, textSizeSp, typeface, themeFgColor(), themeBgColor(), border,
            accentColor, expandedTouchTarget = true, onSpeak = onSpeak, onOpenDetails = onOpenDetails)
    }

    private fun lockIconRes(locked: Boolean) = if (locked) R.drawable.ic_menu_lock else R.drawable.ic_menu_lock_open
    private fun toggleLocked() {
        val requested = !locked
        pendingLockedState = requested
        locked = requested
        applyLocked()
        lockWrites.submit { settingsRepository.setFloatingWindowLocked(requested) }
    }
    private fun applyLocked() {
        if (locked) endActiveSelection()
        setSelectionWindowFocusable(floatingWindowNeedsKeyFocus(locked, selectionActive = activeSelectionActionMode != null))
        refreshSelectableTextViews()
        val tools = if (locked) View.GONE else View.VISIBLE
        headerView?.visibility = tools
        footerView?.visibility = tools
        lockButtonView?.setImageResource(lockIconRes(locked))
    }

    private fun attachDragListener(handle: View) = observeGeometryGesture(handle, resize = false)
    private fun attachResizeListener(handle: View) = observeGeometryGesture(handle, resize = true)

    @SuppressLint("ClickableViewAccessibility")
    private fun observeGeometryGesture(handle: View, resize: Boolean) {
        var origin: FloatingFrame? = null
        var pointerX = 0f
        var pointerY = 0f
        handle.setOnTouchListener { _, event ->
            val p = layoutParams ?: return@setOnTouchListener false
            if (locked) { origin = null; return@setOnTouchListener false }
            if (event.actionMasked == MotionEvent.ACTION_DOWN) {
                origin = frame(p)
                pointerX = event.rawX
                pointerY = event.rawY
                return@setOnTouchListener true
            }
            val before = origin ?: return@setOnTouchListener false
            when (event.actionMasked) {
                MotionEvent.ACTION_CANCEL -> {
                    origin = null
                    write(before, p)
                    updateWindowLayout(p)
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - pointerX).toInt()
                    val dy = (event.rawY - pointerY).toInt()
                    val screen = currentScreenSize()
                    val next = if (resize) before.resized(dx, dy, screen, dp(MIN_WIDTH_DP), dp(MIN_HEIGHT_DP)) else before.dragged(dx, dy, screen)
                    if (next != frame(p)) { write(next, p); updateWindowLayout(p) }
                    if (event.actionMasked == MotionEvent.ACTION_UP) {
                        origin = null
                        if (resize) {
                            val density = context.resources.displayMetrics.density
                            widthDp = (next.width / density).roundToInt()
                            heightDp = (next.height / density).roundToInt()
                        } else { initialX = next.x; initialY = next.y }
                        persistGeometry()
                    }
                }
                else -> return@setOnTouchListener false
            }
            true
        }
    }

    private fun persistGeometry() {
        val saved = FloatingFrame(initialX, initialY, widthDp, heightDp)
        placementWrites.submit {
            settingsRepository.setFloatingWindowPlacement(saved.x, saved.y, saved.width, saved.height)
        }
    }

    private fun statusBarHeightPx(): Int {
        if (Build.VERSION.SDK_INT >= 30) return runCatching {
            val types = android.view.WindowInsets.Type.statusBars() or android.view.WindowInsets.Type.displayCutout()
            wm.currentWindowMetrics.windowInsets.getInsetsIgnoringVisibility(types).top
        }.getOrDefault(0)
        // Before Android 11 the real insets are available only after attachment.
        val insets = rootView?.let { ViewCompat.getRootWindowInsets(it) }
        val types = WindowInsetsCompat.Type.statusBars() or WindowInsetsCompat.Type.displayCutout()
        return insets?.getInsetsIgnoringVisibility(types)?.top ?: dp(24)
    }
    @Suppress("DEPRECATION")
    private fun currentScreenSize(): Pair<Int, Int> {
        if (Build.VERSION.SDK_INT >= 30) {
            val bounds = wm.currentWindowMetrics.bounds
            return bounds.width() to bounds.height()
        }
        val pixels = android.util.DisplayMetrics()
        wm.defaultDisplay.getRealMetrics(pixels)
        return pixels.widthPixels to pixels.heightPixels
    }
    private fun createDisplayBoundWm(): WindowManager {
        val local = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (Build.VERSION.SDK_INT < 31) return local
        return runCatching {
            val screens = context.getSystemService(android.hardware.display.DisplayManager::class.java)
            val target = screens?.getDisplay(android.view.Display.DEFAULT_DISPLAY)
            if (target == null) local else context.createWindowContext(target, overlayType, null).getSystemService(WindowManager::class.java) ?: local
        }.getOrDefault(local)
    }
    private fun newLayoutParams(w: Int, h: Int): WindowManager.LayoutParams {
        val flags = WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
        return WindowManager.LayoutParams(w, h, overlayType, flags, PixelFormat.TRANSLUCENT).apply {
            allowOverlayInDisplayCutout()
            if (Build.VERSION.SDK_INT >= 30) { fitInsetsSides = 0; fitInsetsTypes = 0 }
        }
    }

    private fun shellBackground() = overlayThemeFrame(theme, customBorderWidthDp, customBorder, borderStyle,
        themeBgColor(), 16f, context.resources.displayMetrics.density)
    private fun themeBgColor() = dev.clickn.translate.data.builtInOverlayPalette(theme)?.background ?: customBg
    private fun themeFgColor() = dev.clickn.translate.data.builtInOverlayPalette(theme)?.foreground ?: customFg
    private fun themeFgMutedColor() = dev.clickn.translate.data.builtInOverlayPalette(theme)?.muted ?: panelAlpha(customFg, 128)

    companion object {
        const val DEFAULT_WIDTH_DP = 320
        const val DEFAULT_HEIGHT_DP = 180
        const val MIN_WIDTH_DP = 160
        const val MIN_HEIGHT_DP = 100
        const val HEADER_HEIGHT_DP = 32
        const val FOOTER_HEIGHT_DP = 24
        const val LOCK_BTN_DP = 30
    }

    fun applyFromSettings(s: Settings, syncLockedState: Boolean) {
        val redraw = theme != s.overlayTheme || customBg != s.customBgColor || customFg != s.customFgColor ||
            customBorder != s.customBorderColor || customBorderWidthDp != s.customBorderWidth || borderStyle != s.customBorderStyle
        alpha = s.overlayAlpha
        theme = s.overlayTheme
        borderStyle = s.customBorderStyle
        customBorder = s.customBorderColor
        customBorderWidthDp = s.customBorderWidth
        customBg = s.customBgColor
        customFg = s.customFgColor
        widthDp = maxOf(MIN_WIDTH_DP, s.floatingWindowWidthDp)
        heightDp = maxOf(MIN_HEIGHT_DP, s.floatingWindowHeightDp)
        initialX = s.floatingWindowX
        initialY = s.floatingWindowY
        val (next, pending) = resolveFloatingWindowLockSync(locked, s.floatingWindowLocked, syncLockedState, pendingLockedState)
        pendingLockedState = pending
        if (next != locked) { locked = next; if (isShown()) applyLocked() }
        rootView?.let { view ->
            if (redraw) view.background = shellBackground()
            if (view.alpha != alpha) view.alpha = alpha
        }
    }
}
