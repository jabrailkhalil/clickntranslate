package dev.clickn.translate.overlay

import android.annotation.SuppressLint
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Rect
import android.os.Build
import android.os.SystemClock
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import androidx.dynamicanimation.animation.FloatValueHolder
import androidx.dynamicanimation.animation.SpringAnimation
import androidx.dynamicanimation.animation.SpringForce
import dev.clickn.translate.R
import dev.clickn.translate.data.FloatingMenu
import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.InputTranslationDoubleAction
import dev.clickn.translate.data.MenuItemId
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.normalizedFloatingButtonAlpha
import dev.clickn.translate.data.AppCompanion
import dev.clickn.translate.data.CompanionPrefs
import dev.clickn.translate.ui.BrandIconPrefs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlin.math.abs
import kotlin.math.roundToInt

private typealias DockSide = LiquidFloatingContainer.DockSide

/** Movement limits differ between portrait and landscape, particularly around the radial menu. */
internal data class BallTravel(val lastX: Int, val vertical: IntRange) {
    data class Anchor(val x: Double, val y: Double, val side: DockSide)

    fun anchor(x: Int, y: Int, side: DockSide): Anchor {
        fun fraction(value: Int, bounds: IntRange): Double =
            if (bounds.first == bounds.last) .5 else
                (value.coerceIn(bounds) - bounds.first).toDouble() / (bounds.last - bounds.first)
        return Anchor(fraction(x, 0..lastX), fraction(y, vertical), side)
    }

    fun place(anchor: Anchor, inset: Int): Pair<Int, Int> {
        val edge = inset.coerceIn(0, lastX / 2)
        val x = when (anchor.side) {
            DockSide.LEFT -> edge
            DockSide.RIGHT -> lastX - edge
            DockSide.NONE -> (anchor.x * lastX).roundToInt()
        }
        return x to vertical.first + (anchor.y * (vertical.last - vertical.first)).roundToInt()
    }
}

internal data class BallMetrics(val diameter: Int, val windowWidth: Int, val windowHeight: Int,
    val itemSize: Int, val orbit: Int) {
    val clearance: Int get() = orbit + (itemSize + 1) / 2

    /** Keep the chosen button size. Only compact the menu on very short landscape displays. */
    fun fitMenu(available: Int): BallMetrics {
        val radius = (available / 2 - 1).coerceAtLeast(1)
        if (clearance <= radius) return this
        for (item in itemSize downTo 1) {
            val span = radius - (item + 1) / 2
            if (span >= maxOf(minimumOrbit(item), diameter / 2 + (item + 1) / 2 + 2))
                return copy(itemSize = item, orbit = minOf(orbit, span))
        }
        return this
    }
    fun allowedY(screen: Int, status: Int, navigation: Int): IntRange {
        val last = (screen - windowHeight).coerceAtLeast(0)
        val top = (status + clearance - windowHeight / 2).coerceIn(0, last)
        val bottom = (screen - navigation - clearance - windowHeight / 2).coerceIn(0, last)
        if (top <= bottom) return top..bottom
        val middle = ((screen.toLong() + status - navigation - windowHeight) / 2).coerceIn(0, last.toLong()).toInt()
        return middle..middle
    }
    fun initial(screenW: Int, screenH: Int, savedX: Int, savedY: Int, margin: Int): Pair<Int, Int> {
        val lastY = (screenH - windowHeight).coerceAtLeast(0)
        val hasPoint = savedX >= 0 && savedY >= 0
        val x = if (hasPoint) savedX else margin
        val y = if (hasPoint) savedY else {
            val lower = windowHeight.coerceAtMost(lastY)
            val upper = (screenH - windowHeight * 2).coerceIn(lower, lastY)
            (screenH / 4).coerceIn(lower, upper)
        }
        return x.coerceIn(0, (screenW-windowWidth).coerceAtLeast(0)) to y.coerceIn(0,lastY)
    }
    companion object {
        // A six-action semicircle leaves 36° between neighbouring centres. Allow for pixel rounding.
        private val minimumChord = 2 * kotlin.math.sin(Math.PI / 10)
        private fun minimumOrbit(item: Int) = kotlin.math.ceil((item + 2) / minimumChord).toInt()

        fun of(sizeDp: Int, density: Float): BallMetrics {
            val size = (sizeDp.coerceIn(28,128) * density).toInt().coerceAtLeast(1)
            val item = (size * .85f).coerceIn(40 * density, 56 * density).toInt().coerceAtLeast(1)
            return BallMetrics(size, (size * 1.3f).toInt(), (size * 1.4f).toInt(), item,
                maxOf(minimumOrbit(item), size / 2 + item / 2 + (28 * density).toInt()))
        }
    }
}

internal object ArcMenuGeometry {
    private val arcs = doubleArrayOf(0.0, 0.0, 30.0, 45.0, 54.0, 72.0, 90.0)
    fun spreadFor(itemCount: Int): Double = Math.toRadians(arcs[itemCount.coerceIn(arcs.indices)])
    fun positions(metrics: BallMetrics, count: Int, cx: Int, cy: Int, screenW: Int, screenH: Int): List<Pair<Int,Int>> {
        if (count <= 0) return emptyList()
        val reach = metrics.clearance
        val inset = minOf((metrics.itemSize + 1) / 2, screenW / 2)
        val anchorX = cx.coerceIn(inset, screenW - inset)
        val up = cy < reach
        val down = cy > screenH - reach
        val left = cx < reach
        val right = cx > screenW - reach
        val direction = when {
            (up || down) && (left || right) -> (if (up) 1 else -1) * (if (left) 45.0 else 135.0)
            up || down -> if (up) 90.0 else -90.0
            cx < screenW / 2 -> 0.0
            else -> 180.0
        }
        val angle = Math.toRadians(direction)
        val half = spreadFor(count)
        val alignX = kotlin.math.abs(kotlin.math.sin(angle)) > .9
        return List(count) { index -> if (count == 1) angle else angle + half * (2.0 * index / (count - 1) - 1) }
            .sortedBy { if (alignX) kotlin.math.cos(it) else kotlin.math.sin(it) }
            .map { position ->
                val x = anchorX + metrics.orbit * kotlin.math.cos(position) - metrics.itemSize / 2f
                val y = cy + metrics.orbit * kotlin.math.sin(position) - metrics.itemSize / 2f
                x.toInt().coerceIn(0, (screenW - metrics.itemSize).coerceAtLeast(0)) to
                    y.toInt().coerceIn(0, (screenH - metrics.itemSize).coerceAtLeast(0))
            }
    }
}

internal class BallPointer(private val slop: Float) {
    enum class State { IDLE, PRESS, DRAG, MENU }
    var state = State.IDLE
        private set
    var origin = 0 to 0
        private set
    private var startX = 0f
    private var startY = 0f

    fun press(x: Float, y: Float, left: Int, top: Int) {
        startX = x
        startY = y
        origin = left to top
        state = State.PRESS
    }
    fun hold(): Boolean {
        if (state != State.PRESS) return false
        state = State.MENU
        return true
    }
    fun move(x: Float, y: Float): Pair<Int, Int>? {
        val dx = x - startX
        val dy = y - startY
        if (state == State.PRESS && maxOf(abs(dx), abs(dy)) > slop) state = State.DRAG
        if (state != State.DRAG) return null
        return (origin.first + dx).toInt() to (origin.second + dy).toInt()
    }
    fun take(): State = state.also { state = State.IDLE }
}

/** A single floating capture button, its radial command menu and the guided first use. */
class FloatingButtonManager(
    context: Context,
    private val onSingleTap: () -> Unit,
    private val onDoubleTap: () -> Unit,
    private val onSwitchToLoop: () -> Unit,
    private val settingsRepository: SettingsRepository,
    private val ioScope: CoroutineScope
) {
    private val context = dev.clickn.translate.data.AppLocalePrefs.live(context)
    private var localeMenuPage = 0
    @Volatile var sizeDp: Int = 56
    @Volatile private var buttonAlpha: Float = 1f

    /** Call on main. Window opacity composes with existing dock/drag animations without replacing them. */
    fun applyOpacity(value: Float) {
        buttonAlpha = normalizedFloatingButtonAlpha(value)
        val params = layoutParams ?: return
        val button = view ?: return
        if (params.alpha == buttonAlpha) return
        params.alpha = buttonAlpha
        runCatching { wm.updateViewLayout(button, params) }
    }

    @Volatile var initialX: Int = -1
    @Volatile var initialY: Int = -1
    private var previousTravel: BallTravel? = null
    private var rotationAnchor: BallTravel.Anchor? = null

    @Volatile var onMenuPickRegion: () -> Unit = {}
    @Volatile var onMenuLanguagePair: () -> Unit = {}

    @Volatile var onMenuOpenMainActivity: () -> Unit = {}
    @Volatile var onMenuOpenSettings: () -> Unit = {}
    @Volatile var onMenuPresetSwitch: () -> Unit = {}

    @Volatile var snapToEdgeEnabled: Boolean = true

    @Volatile var autoDockEnabled: Boolean = false
        set(value) {
            field = value
            if (!value) cancelAutoDock()
        }

    @Volatile var dockEdgeInsetPx: Int = 0
        set(value) {
            if (field == value) return
            field = value
            val v = view ?: return
            if (dockSide != DockSide.NONE) v.post { snapToEdge() }
        }

    @Volatile private var isLooping: Boolean = false

    @Volatile var skill: FloatingSkill = FloatingSkill.FULL_SCREEN

    @Volatile var inputTranslationDoubleAction: InputTranslationDoubleAction =
        InputTranslationDoubleAction.FULL_SCREEN

    @Volatile var menuItemOrder: List<MenuItemId> = FloatingMenu.DEFAULT_ORDER
    @Volatile var arcMenuPageSize: Int = FloatingMenu.DEFAULT_PAGE_SIZE
    @Volatile var firstUseTourPending: Boolean = false
    @Volatile var onFirstUseTourCompleted: () -> Unit = {}
    @Volatile var onInputTranslationGuideCompleted: () -> Unit = {}

    @Volatile var onSwitchSkill: (FloatingSkill) -> Unit = {}

    private var mainIcon: ImageView? = null
    private var actionBadge: ImageView? = null
    private var stopAppearanceObserver: (() -> Unit)? = null

    private var positionBeforeMenu: Pair<Int, Int>? = null

    private val wm: WindowManager by lazy { createDisplayBoundWm() }
    private val sourceVisibility = sourceCaptureViewVisibility()
    private var sourceTouchActive = false

    fun canObserveSource(): Boolean = !sourceTouchActive && arcMenuView == null &&
        tourStage == TourStage.NONE && !firstUseTourPending && !inputTranslationGuideVisible &&
        !inputSingleTapPending && positionBeforeMenu == null &&
        snapAnimX?.isRunning != true && snapAnimY?.isRunning != true

    /** Suppression does not cancel an in-progress button action; callers first check eligibility. */
    fun hideForSourceObservation(): SourceObservationLease = sourceVisibility.hideForSourceObservation()

    private fun addSourceView(view: View, params: WindowManager.LayoutParams) {
        sourceVisibility.track(view, if (hiddenForCapture) View.INVISIBLE else View.VISIBLE)
        try { wm.addView(view, params) }
        catch (failure: Throwable) { sourceVisibility.untrack(view); throw failure }
    }

    private fun removeSourceView(view: View) {
        sourceVisibility.untrack(view)
        wm.removeView(view)
    }

    private fun createDisplayBoundWm(): WindowManager {
        val defaultWm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return defaultWm
        return runCatching {
            val dm = context.getSystemService(Context.DISPLAY_SERVICE) as android.hardware.display.DisplayManager
            val display = dm.getDisplay(android.view.Display.DEFAULT_DISPLAY) ?: return@runCatching defaultWm
            val windowContext = context.createWindowContext(display, overlayType, null)
            windowContext.getSystemService(WindowManager::class.java) ?: defaultWm
        }.getOrElse {
            android.util.Log.e("FBM", "createWindowContext failed", it)
            defaultWm
        }
    }
    private var view: View? = null
    // addView can return before the first traversal. Only an observed detach invalidates the window.
    private var buttonDetached = false
    private var layoutParams: WindowManager.LayoutParams? = null
    private var progressView: LoopProgressView? = null
    private var longPressGuideView: LongPressGuideView? = null
    private var hiddenForCapture: Boolean = false
    private var cancelButtonGesture: (() -> Unit)? = null
    private var disposeButtonTouchListener: (() -> Unit)? = null

    private fun isCurrentButton(target: View, params: WindowManager.LayoutParams): Boolean =
        view === target && layoutParams === params && target.isAttachedToWindow &&
            target.visibility == View.VISIBLE && !hiddenForCapture

    private var snapAnimX: SpringAnimation? = null
    private var snapAnimY: SpringAnimation? = null
    private var arcMenuView: View? = null
    private var tourStage: TourStage = TourStage.NONE
    private var tourPlan: List<FloatingMenuTourPage> = emptyList()
    private var tourPageIndex: Int = 0
    private var tourTargetIndex: Int = 0
    private var tourMenuItems: List<MenuItem> = emptyList()
    private var tourMenuButtons: List<ImageView> = emptyList()
    private var tourPulseAnimator: ValueAnimator? = null
    private var tourPulseTarget: View? = null
    private val tourOverlay by lazy {
        FloatingMenuTourOverlay(context, wm, overlayType)
    }
    private val longPressCueOverlay by lazy {
        FloatingLongPressCueOverlay(context, wm, overlayType)
    }
    private val inputTapHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private var inputSingleTapPending = false
    private var lastInputTapAtMs = 0L
    private var inputTranslationGuideVisible = false
    private val inputSingleTapRunnable = Runnable {
        if (!inputSingleTapPending) return@Runnable
        inputSingleTapPending = false
        onSingleTap()
    }

    private val idleHideHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private val idleHide = Runnable {
        if (CompanionPrefs.keepVisible(context)) return@Runnable
        if (tourStage != TourStage.NONE || arcMenuView != null || skill == FloatingSkill.LOOP) scheduleIdleHide()
        else hide()
    }
    private fun scheduleIdleHide() {
        idleHideHandler.removeCallbacks(idleHide)
        if (isShown() && !sourceTouchActive && !CompanionPrefs.keepVisible(context)) {
            idleHideHandler.postDelayed(idleHide, 45_000L)
        }
    }

    private val autoDockHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private val autoDockRunnable = Runnable {
        val v = view ?: return@Runnable
        if (!snapToEdgeEnabled || !autoDockEnabled) return@Runnable
        if (dockSide != DockSide.NONE) return@Runnable
        snapToEdge()
        v.alpha = 1.0f
    }

    private fun scheduleAutoDock() {
        if (tourStage != TourStage.NONE) return
        if (!snapToEdgeEnabled || !autoDockEnabled) return
        if (dockSide != DockSide.NONE) return
        autoDockHandler.removeCallbacks(autoDockRunnable)
        autoDockHandler.postDelayed(autoDockRunnable, AUTO_DOCK_DELAY_MS)
    }

    private fun cancelAutoDock() {
        autoDockHandler.removeCallbacks(autoDockRunnable)
    }

    private val liquidView: LiquidFloatingContainer? get() = view as? LiquidFloatingContainer
    private val dockSide: LiquidFloatingContainer.DockSide
        get() = liquidView?.side ?: LiquidFloatingContainer.DockSide.NONE

    private val overlayType: Int = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
    } else {
        @Suppress("DEPRECATION")
        WindowManager.LayoutParams.TYPE_PHONE
    }

    fun isShown(): Boolean = view != null && !buttonDetached

    fun requestFirstUseTour() {
        if (tourStage != TourStage.NONE) cancelFirstUseTour(markCompleted = false)
        else if (arcMenuView != null) dismissArcMenu()
        firstUseTourPending = true
        view?.let(::scheduleTourStart)
    }

    /** Physical screen bounds occupied by the ball window, masked from loop-frame comparison. */
    @androidx.annotation.MainThread
    fun captureExclusionRect(): Rect? {
        val params = layoutParams ?: return null
        val currentView = view ?: return null
        val width = currentView.width.takeIf { it > 0 } ?: params.width
        val height = currentView.height.takeIf { it > 0 } ?: params.height
        if (width <= 0 || height <= 0) return null
        if (!currentView.isAttachedToWindow) return null
        val location = IntArray(2).also(currentView::getLocationOnScreen)
        return Rect(location[0], location[1], location[0] + width, location[1] + height)
    }

    internal fun observationExclusionRects(): List<Rect> =
        listOfNotNull(view?.observationBounds(), arcMenuView?.observationBounds())

    fun show() {
        if (buttonDetached) hide()
        if (isShown()) { scheduleIdleHide(); return }
        val density = context.resources.displayMetrics.density
        val metrics = ballMetrics()
        val screen = currentScreenSize()
        val initial = metrics.initial(screen.first, screen.second, initialX, initialY, (16 * density).toInt())
        val area = travel(screen, metrics.windowWidth)
        val (x, y) = if (initialX >= 0 && initialY >= 0) {
            relocate(initialX to initialY, area, DockSide.NONE) ?: initial
        } else initial
        val params = floatingParams(metrics.windowWidth, metrics.windowHeight).apply {
            this.x = x
            this.y = y
            alpha = buttonAlpha
        }
        val shell = LiquidFloatingContainer(context).apply {
            strokeColor = -1
            strokeWidthPx = 2 * density
            fillColor = androidx.core.content.ContextCompat.getColor(context, R.color.floating_button)
            ballRadius = metrics.diameter / 2f
            isClickable = true
            isFocusable = true
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        }
        val artwork = FrameLayout(context)
        val icon = ImageView(context)
        artwork.addView(icon, FrameLayout.LayoutParams(-1, -1))
        val badge = ImageView(context).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            val inset = (3 * density).toInt()
            setPadding(inset, inset, inset, inset)
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = android.graphics.drawable.GradientDrawable.OVAL
                setColor(0xFF252033.toInt())
                setStroke(density.toInt().coerceAtLeast(1), -1)
            }
            visibility = View.GONE
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        }
        artwork.addView(badge, badgeLayout(metrics))
        val ring = LoopProgressView(context)
        val cue = LongPressGuideView(context)
        listOf(artwork, ring, cue).forEach { child ->
            shell.addView(child, FrameLayout.LayoutParams(metrics.diameter, metrics.diameter, Gravity.CENTER))
        }
        shell.setOnClickListener { if (isCurrentButton(shell, params)) handleTap() }
        shell.setOnLongClickListener { if (isCurrentButton(shell, params)) showArcMenu(); true }
        try { addSourceView(shell, params) } catch (failure: RuntimeException) {
            android.util.Log.w(TAG_MENU, "Could not attach the floating button", failure)
            return
        }
        view = shell
        layoutParams = params
        previousTravel = area
        mainIcon = icon
        actionBadge = badge
        longPressGuideView = cue
        progressView = ring
        attachTouchListener(shell, params)
        applySkillIcon()
        stopAppearanceObserver = CompanionPrefs.observe(context) {
            inputTapHandler.post { if (view === shell) applySkillIcon() }
        }
        dev.clickn.translate.data.AppLocalePrefs.observe(shell) { refreshButtonLocale() }
        if (snapToEdgeEnabled) shell.post { if (view === shell) snapToEdge() }
        if (firstUseTourPending) scheduleTourStart(shell)
    }

    private fun refreshButtonLocale() {
        updateAccessibilityDescription()
        if (inputTranslationGuideVisible) refreshInputTranslationGuide()
        if (arcMenuView != null) {
            dismissArcMenu(false)
            openArcMenuPage(localeMenuPage)
        }
        when (tourStage) {
            TourStage.NONE -> Unit
            TourStage.MENU_ITEMS -> showCurrentMenuTourStep()
            TourStage.WAITING_FOR_LONG_PRESS -> showMainBallTourStep()
            TourStage.COMPLETION -> showFirstUseTourCelebration()
        }
    }

    private fun badgeLayout(metrics: BallMetrics): FrameLayout.LayoutParams {
        val size = maxOf((metrics.diameter * .38f).toInt(), (16 * context.resources.displayMetrics.density).toInt())
        return FrameLayout.LayoutParams(size, size, Gravity.BOTTOM or Gravity.END)
    }

    private fun scheduleTourStart(button: View) {
        button.postDelayed({ if (button === view && firstUseTourPending) startFirstUseTour() }, TOUR_START_DELAY_MS)
    }

    fun applyResize() {
        val shell = liquidView ?: return
        val params = layoutParams ?: return
        val metrics = ballMetrics()
        shell.ballRadius = metrics.diameter / 2f
        for (i in 0 until shell.childCount) shell.getChildAt(i).layoutParams =
            FrameLayout.LayoutParams(metrics.diameter, metrics.diameter, Gravity.CENTER)
        actionBadge?.layoutParams = badgeLayout(metrics)
        params.width = metrics.windowWidth
        params.height = metrics.windowHeight
        relocateButton(params)
        runCatching { wm.updateViewLayout(shell, params) }
        applySkillIcon()
    }

    fun onConfigurationChanged() {
        val shell = view ?: return
        val params = layoutParams ?: return
        relocateButton(params)
        runCatching { wm.updateViewLayout(shell, params) }
        shell.post {
            if (view !== shell) return@post
            if (dockSide != DockSide.NONE) snapToEdge()
            if (tourStage != TourStage.NONE) restartFirstUseTourAfterConfigurationChange()
            else if (inputTranslationGuideVisible) refreshInputTranslationGuide()
            else if (arcMenuView != null) { dismissArcMenu(false); openArcMenuPage(localeMenuPage) }
        }
    }

    private fun travel(screen: Pair<Int, Int>, width: Int) =
        BallTravel((screen.first - width).coerceAtLeast(0), menuYRange(screen.second))

    private fun relocate(point: Pair<Int, Int>, target: BallTravel, side: DockSide): Pair<Int, Int>? {
        val source = previousTravel ?: return null
        if (source == target) return null
        // Keep the original fraction until the user moves the button. A small screen can have
        // only one legal Y and must not overwrite the preferred position on a larger screen.
        val anchor = rotationAnchor ?: source.anchor(point.first, point.second, side).also { rotationAnchor = it }
        return target.place(anchor, dockEdgeInsetPx)
    }

    private fun relocateButton(params: WindowManager.LayoutParams) {
        val target = travel(currentScreenSize(), params.width)
        val rest = positionBeforeMenu ?: (params.x to params.y)
        val point = relocate(rest, target, dockSide) ?: return
        previousTravel = target
        cancelButtonGesture?.invoke()
        snapAnimX?.cancel()
        snapAnimY?.cancel()
        if (positionBeforeMenu != null) positionBeforeMenu = point
        params.x = point.first
        params.y = point.second
    }

    private fun currentScreenSize(): Pair<Int, Int> {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val cur = wm.floatingFrame()
            return cur.width() to cur.height()
        }
        @Suppress("DEPRECATION")
        val display = view?.display ?: wm.defaultDisplay
        val metrics = android.util.DisplayMetrics()
        @Suppress("DEPRECATION")
        display.getRealMetrics(metrics)
        return metrics.widthPixels to metrics.heightPixels
    }

    fun hide() {
        hiddenForCapture = false
        buttonDetached = false
        val button = view ?: return
        val p = layoutParams
        val rest = positionBeforeMenu ?: p?.let { it.x to it.y }
        if (rest != null) { initialX = rest.first; initialY = rest.second }
        positionBeforeMenu = null
        disposeButtonTouchListener?.invoke()
        cancelButtonGesture = null
        disposeButtonTouchListener = null
        idleHideHandler.removeCallbacks(idleHide)
        stopAppearanceObserver?.invoke()
        stopAppearanceObserver = null
        if (tourStage != TourStage.NONE) cancelFirstUseTour(markCompleted = false, dismissMenu = false)
        if (inputTranslationGuideVisible) tourOverlay.dismiss()
        inputTranslationGuideVisible = false
        dismissArcMenu(restorePosition = false)
        cancelPendingInputTap()
        cancelAutoDock()
        view = null
        layoutParams = null
        snapAnimX?.cancel()
        snapAnimY?.cancel()
        snapAnimX = null
        snapAnimY = null
        progressView?.stop()
        longPressGuideView?.stop()
        progressView = null
        longPressGuideView = null
        mainIcon = null
        actionBadge = null
        runCatching { removeSourceView(button) }
    }

    /** Hide capture chrome temporarily while retaining its state. */
    fun setHiddenForCapture(hidden: Boolean): Boolean {
        val currentView = view
        if (currentView == null) {
            hiddenForCapture = false
            return false
        }
        if (hidden) {
            cancelButtonGesture?.invoke()
            cancelPendingInputTap()
        }
        hiddenForCapture = hidden
        sourceVisibility.setDesired(currentView, if (hidden) View.INVISIBLE else View.VISIBLE)
        arcMenuView?.let { sourceVisibility.setDesired(it, if (hidden) View.INVISIBLE else View.VISIBLE) }
        return true
    }

    private fun setDockSide(side: LiquidFloatingContainer.DockSide) {
        liquidView?.side = side
    }

    fun applySnapPreference(enabled: Boolean) {
        val changed = snapToEdgeEnabled != enabled
        snapToEdgeEnabled = enabled
        if (changed) rotationAnchor = null
        if (!enabled) cancelAutoDock()
        if (changed && isShown()) { if (enabled) snapToEdge() else leaveDockedEdge() }
    }

    private fun leaveDockedEdge() {
        val button = view ?: return
        val params = layoutParams ?: return
        val (width, _) = currentScreenSize()
        val edge = dockSide != DockSide.NONE || params.x <= 0 || params.x + params.width >= width
        setDockSide(DockSide.NONE)
        button.animate().cancel()
        button.alpha = 1f
        if (!edge) { persistPositionDebounced(); return }
        val extent = (width - params.width).coerceAtLeast(0)
        val inset = (16 * context.resources.displayMetrics.density).toInt().coerceIn(0, extent)
        val x = if (params.x + params.width / 2 < width / 2) inset else extent - inset
        animateAxis(true, x, SpringForce.STIFFNESS_MEDIUM, SpringForce.DAMPING_RATIO_NO_BOUNCY, ::persistPositionDebounced)
    }

    private fun snapToEdge() {
        val button = view ?: return
        val params = layoutParams ?: return
        val y = params.y.coerceIn(menuYRange())
        val width = currentScreenSize().first
        val left = params.x + params.width / 2 < width / 2
        val extent = (width - params.width).coerceAtLeast(0)
        val inset = dockEdgeInsetPx.coerceIn(0, extent)
        val docking = snapToEdgeEnabled
        setDockSide(if (!docking) DockSide.NONE else if (left) DockSide.LEFT else DockSide.RIGHT)
        button.animate().cancel()
        if (docking) {
            animateAxis(true, if (left) inset else extent - inset, 400f, SpringForce.DAMPING_RATIO_LOW_BOUNCY) {
                persistPositionDebounced()
                button.animate().alpha(0.75f).setDuration(220L).start()
            }
        } else {
            snapAnimX?.cancel()
            button.alpha = 1f
        }
        animateAxis(false, y, 400f, SpringForce.DAMPING_RATIO_LOW_BOUNCY, ::persistPositionDebounced)
    }

    private val positionWrites = Mutex()
    private val positionGeneration = java.util.concurrent.atomic.AtomicLong()

    private fun persistPositionDebounced() {
        val p = layoutParams ?: return
        val x = p.x
        val y = p.y
        val generation = positionGeneration.incrementAndGet()
        ioScope.launch {
            positionWrites.withLock {
                if (positionGeneration.get() == generation) settingsRepository.update { old ->
                    if (old.floatingButtonX == x && old.floatingButtonY == y) old
                    else old.copy(floatingButtonX = x, floatingButtonY = y)
                }
            }
        }
    }

    fun setLoopActive(active: Boolean, intervalMs: Long, indeterminate: Boolean = false) {
        isLooping = active
        progressView?.let { progress ->
            when {
                !active -> progress.stop()
                indeterminate -> progress.startIndeterminate(intervalMs)
                else -> progress.start(intervalMs)
            }
        }
        updateAccessibilityDescription()
    }

    fun setInputTranslationBusy(active: Boolean) {
        if (skill != FloatingSkill.INPUT_TRANSLATE) return
        if (active) {
            progressView?.startIndeterminate(INPUT_TRANSLATION_PROGRESS_PERIOD_MS)
        } else {
            progressView?.stop()
        }
    }

    fun applySkillIcon() {
        scheduleIdleHide()
        if (skill != FloatingSkill.INPUT_TRANSLATE) cancelPendingInputTap()
        val icon = mainIcon
        val choice = CompanionPrefs.read(context)
        val companion = AppCompanion.entries.firstOrNull { it.id == choice }
        val picture = if (choice == CompanionPrefs.CUSTOM) BrandIconPrefs.bitmap(context, floating = true) else null
        val hasPicture = companion != null || choice == CompanionPrefs.LOGO || picture != null
        icon?.scaleType = ImageView.ScaleType.FIT_CENTER
        when {
            picture != null -> icon?.setImageBitmap(picture)
            companion != null -> icon?.setImageResource(companion.image)
            choice == CompanionPrefs.LOGO -> icon?.setImageResource(R.drawable.ic_clickn_logo)
            else -> icon?.setImageResource(skillIconRes())
        }
        val padding = if (hasPicture) 0 else (sizeDp * context.resources.displayMetrics.density * .18f).toInt()
        icon?.setPadding(padding, padding, padding, padding)
        actionBadge?.apply {
            setImageResource(skillIconRes())
            visibility = if (hasPicture) View.VISIBLE else View.GONE
        }
        (view as? LiquidFloatingContainer)?.apply {
            fillColor = if (hasPicture) android.graphics.Color.TRANSPARENT
                else androidx.core.content.ContextCompat.getColor(context, R.color.floating_button)
            strokeWidthPx = if (hasPicture) 0f else 2f * context.resources.displayMetrics.density
        }
        updateAccessibilityDescription()
    }

    private fun skillIconRes(): Int = when (skill) {
        FloatingSkill.FULL_SCREEN -> R.drawable.ic_overlay_button
        FloatingSkill.WORD_SELECT -> R.drawable.ic_overlay_button_word
        FloatingSkill.LOOP -> R.drawable.ic_overlay_button_loop
        FloatingSkill.INPUT_TRANSLATE -> R.drawable.ic_overlay_button_input_translate
    }

    private fun updateAccessibilityDescription() {
        val (state, hint) = when (skill) {
            FloatingSkill.FULL_SCREEN -> R.string.a11y_floating_mode_full_screen to R.string.a11y_floating_hint_full_screen
            FloatingSkill.WORD_SELECT -> R.string.a11y_floating_mode_word_select to R.string.a11y_floating_hint_word_select
            FloatingSkill.INPUT_TRANSLATE -> R.string.a11y_floating_mode_input_translate to R.string.a11y_floating_hint_input_translate
            FloatingSkill.LOOP -> if (isLooping) R.string.a11y_floating_mode_loop_running to R.string.a11y_floating_hint_loop_stop
                else R.string.a11y_floating_mode_loop_stopped to R.string.a11y_floating_hint_loop_start
        }
        view?.contentDescription = OverlayAccessibilityLabels.actionWithState(context.getString(R.string.a11y_floating_ball),
            context.getString(state), context.getString(hint))
    }

    private fun startFirstUseTour() {
        if (!firstUseTourPending || !isShown() || tourStage != TourStage.NONE) return
        cancelAutoDock()
        firstUseTourPending = false
        tourPlan = FloatingMenuTourPolicy.pages(menuItemOrder, arcMenuPageSize)
        tourStage = TourStage.WAITING_FOR_LONG_PRESS
        showMainBallTourStep()
    }

    private fun tourProgress(step: Int) = context.getString(R.string.floating_tour_progress,
        step, 1 + tourPlan.sumOf { it.targets.size })

    private fun showMainBallTourStep() {
        startTourPulse(view)
        longPressGuideView?.start()
        val target = currentBallBounds()
        val cue = longPressCueOverlay.show(target)
        // The touchable shell is larger than the painted circle, and pulses while
        // the guide is visible. Leave the entire touch target available.
        layoutParams?.let { target.union(it.x, it.y, it.x + it.width, it.y + it.height) }
        reservePulse(target)
        if (cue != null) target.union(cue)
        val skillLabel = when (skill) {
            FloatingSkill.FULL_SCREEN -> R.string.floating_skill_full_screen_label
            FloatingSkill.WORD_SELECT -> R.string.floating_skill_word_select_label
            FloatingSkill.LOOP -> R.string.menu_loop_translate
            FloatingSkill.INPUT_TRANSLATE -> R.string.menu_input_translate
        }
        tourOverlay.show(currentBallCenterY(), tourProgress(1), context.getString(R.string.floating_tour_main_title),
            context.getString(R.string.floating_tour_main_body, context.getString(skillLabel)), null, {},
            ::finishFirstUseTour, focusArea = target)
    }

    private fun refreshInputTranslationGuide() {
        inputTranslationGuideVisible = false
        val res = if (inputTranslationDoubleAction == InputTranslationDoubleAction.FULL_SCREEN)
            R.string.menu_full_screen_skill else R.string.menu_word_select
        showInputTranslationGuide(context.getString(res))
    }

    fun showInputTranslationGuide(doubleActionLabel: String): Boolean {
        if (!isShown() || inputTranslationGuideVisible || tourStage != TourStage.NONE) return false
        cancelAutoDock()
        inputTranslationGuideVisible = true
        tourOverlay.show(currentBallCenterY(), context.getString(R.string.input_translation_guide_progress),
            context.getString(R.string.menu_input_translate), context.getString(R.string.input_translation_guide_body, doubleActionLabel),
            context.getString(R.string.input_translation_guide_done), onAction = {
                inputTranslationGuideVisible = false
                tourOverlay.dismiss()
                onInputTranslationGuideCompleted()
                scheduleAutoDock()
            }, onSkip = null)
        return true
    }

    private fun currentBallCenterY(): Int = layoutParams?.let { it.y + it.height / 2 } ?: (currentScreenSize().second / 2)
    private fun currentBallBounds(): Rect {
        val r = ballMetrics().diameter / 2
        val p = layoutParams
        val x = if (p == null) currentScreenSize().first / 2 else p.x + when (dockSide) {
            DockSide.LEFT -> r
            DockSide.RIGHT -> p.width - r
            DockSide.NONE -> p.width / 2
        }
        val y = currentBallCenterY()
        return Rect(x-r, y-r, x+r, y+r)
    }

    private fun restartFirstUseTourAfterConfigurationChange() {
        val ball = view ?: return
        if (tourStage == TourStage.NONE) return
        val completion = tourStage == TourStage.COMPLETION
        stopTourPulse()
        longPressGuideView?.stop()
        longPressCueOverlay.dismiss()
        tourOverlay.dismiss()
        if (!completion) tourStage = TourStage.WAITING_FOR_LONG_PRESS
        if (arcMenuView != null) dismissArcMenu()
        ball.postDelayed({
            if (view === ball) when (tourStage) {
                TourStage.WAITING_FOR_LONG_PRESS -> showMainBallTourStep()
                TourStage.COMPLETION -> showFirstUseTourCelebration()
                else -> Unit
            }
        }, TOUR_RESTART_DELAY_MS)
    }

    private fun reservePulse(area: Rect) {
        val padding = (TOUR_PULSE_SCALE - 1f) / 2
        area.inset(-kotlin.math.ceil(area.width() * padding).toInt(), -kotlin.math.ceil(area.height() * padding).toInt())
    }

    private fun startTourPulse(target: View?) {
        stopTourPulse()
        if (target == null) return
        tourPulseTarget = target
        tourPulseAnimator = ValueAnimator.ofFloat(1f, TOUR_PULSE_SCALE).apply {
            duration = TOUR_PULSE_DURATION_MS
            repeatMode = ValueAnimator.REVERSE
            repeatCount = ValueAnimator.INFINITE
            addUpdateListener { animation ->
                target.scaleX = animation.animatedValue as Float
                target.scaleY = target.scaleX
            }
            start()
        }
    }

    private fun stopTourPulse() {
        tourPulseAnimator?.cancel()
        tourPulseAnimator = null
        tourPulseTarget?.apply { scaleX = 1f; scaleY = 1f }
        tourPulseTarget = null
    }

    private fun showCurrentMenuTourStep() {
        val target = tourPlan.getOrNull(tourPageIndex)?.targets?.getOrNull(tourTargetIndex)
        val item = tourMenuItems.getOrNull(tourTargetIndex)
        val button = tourMenuButtons.getOrNull(tourTargetIndex)
        if (target == null || item == null || button == null) { finishFirstUseTour(); return }
        tourMenuButtons.forEachIndexed { i, v -> resetTourButton(v, if (i == tourTargetIndex) 1f else TOUR_DIMMED_ALPHA) }
        startTourPulse(button)
        val next = FloatingMenuTourPolicy.advance(tourPlan, tourPageIndex, tourTargetIndex)
        val title = context.getString(item.labelRes)
        val action = when {
            target is FloatingMenuTourTarget.NextPage -> R.string.floating_tour_try_next_page
            next == FloatingMenuTourAdvance.Complete -> R.string.floating_tour_done
            else -> R.string.floating_tour_next
        }
        val body = when (item.labelRes) {
            R.string.menu_pick_region -> R.string.floating_tour_region_body
            R.string.menu_loop_translate -> R.string.floating_tour_loop_body
            R.string.menu_language_pair -> R.string.floating_tour_language_body
            R.string.menu_open_main -> R.string.floating_tour_home_body
            R.string.menu_open_settings -> R.string.floating_tour_settings_body
            R.string.menu_preset_switch -> R.string.floating_tour_preset_body
            R.string.menu_input_translate -> R.string.floating_tour_input_translation_body
            R.string.menu_full_screen_skill -> R.string.floating_tour_full_screen_body
            R.string.menu_word_select -> R.string.floating_tour_word_select_body
            R.string.menu_next_page -> if ((target as? FloatingMenuTourTarget.NextPage)?.wrapsToFirstPage == true)
                R.string.floating_tour_next_page_wrap_body else R.string.floating_tour_next_page_body
            else -> R.string.floating_tour_generic_item_body
        }
        val step = FloatingMenuTourPolicy.absoluteStepIndex(tourPlan, tourPageIndex, tourTargetIndex) + 1
        // The icon may still be animating from the ball. Reserve its final bounds.
        val focus = with(button.layoutParams as FrameLayout.LayoutParams) {
            Rect(leftMargin, topMargin, leftMargin + width, topMargin + height)
        }
        reservePulse(focus)
        tourOverlay.show(focus.centerY(), tourProgress(step), title, context.getString(body), context.getString(action),
            ::advanceFirstUseTour, ::finishFirstUseTour, focusArea = focus)
    }

    private fun advanceFirstUseTour() {
        if (tourStage != TourStage.MENU_ITEMS) return
        when (val next = FloatingMenuTourPolicy.advance(tourPlan, tourPageIndex, tourTargetIndex)) {
            FloatingMenuTourAdvance.Complete -> showFirstUseTourCelebration()
            is FloatingMenuTourAdvance.ShowTarget -> {
                tourPageIndex = next.pageIndex
                tourTargetIndex = next.targetIndex
                showCurrentMenuTourStep()
            }
            is FloatingMenuTourAdvance.OpenPage -> tourMenuItems.getOrNull(tourTargetIndex)?.onTap?.invoke()
        }
    }

    private fun showFirstUseTourCelebration() {
        if (tourStage == TourStage.NONE) return
        tourStage = TourStage.COMPLETION
        stopTourPulse()
        if (arcMenuView != null) dismissArcMenu()
        tourOverlay.show(currentBallCenterY(), context.getString(R.string.floating_tour_complete_progress),
            context.getString(R.string.floating_tour_complete_title), context.getString(R.string.floating_tour_complete_body),
            context.getString(R.string.floating_tour_start_using), ::finishFirstUseTour, null, celebration = true)
    }

    private fun finishFirstUseTour() = cancelFirstUseTour(true)

    private fun cancelFirstUseTour(markCompleted: Boolean, dismissMenu: Boolean = true) {
        val notify = markCompleted && tourStage != TourStage.NONE
        tourStage = TourStage.NONE
        tourPageIndex = 0
        tourTargetIndex = 0
        tourPlan = emptyList()
        stopTourPulse()
        longPressGuideView?.stop()
        longPressCueOverlay.dismiss()
        tourOverlay.dismiss()
        restoreMenuTourVisuals()
        if (dismissMenu && arcMenuView != null) dismissArcMenu()
        if (notify) onFirstUseTourCompleted()
    }

    private fun resetTourButton(button: View, opacity: Float) = with(button) {
        animate().cancel()
        translationX = 0f
        translationY = 0f
        rotation = 0f
        scaleX = 1f
        scaleY = 1f
        alpha = opacity
    }
    private fun restoreMenuTourVisuals() {
        tourMenuButtons.forEach { resetTourButton(it, MENU_ITEM_ALPHA) }
        tourMenuButtons = emptyList()
        tourMenuItems = emptyList()
    }

    private fun ballMetrics() = BallMetrics.of(sizeDp, context.resources.displayMetrics.density)
    fun menuVerticalSafePx(): Int = ballMetrics().clearance

    private fun menuYRange(height: Int = currentScreenSize().second): IntRange {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return ballMetrics().fitMenu(height).allowedY(height, 0, 0)
        }
        val density = context.resources.displayMetrics.density
        return ballMetrics().allowedY(height, (30 * density).toInt(), (48 * density).toInt())
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun attachTouchListener(target: View, params: WindowManager.LayoutParams) {
        disposeButtonTouchListener?.invoke()
        val tracker = BallPointer(ViewConfiguration.get(context).scaledTouchSlop * 2f)
        val delay = ViewConfiguration.getLongPressTimeout().toLong()
        val hold = Runnable { if (isCurrentButton(target, params) && tracker.hold()) showArcMenu() }
        val resumeGuide = Runnable {
            if (isCurrentButton(target, params) && tourStage == TourStage.WAITING_FOR_LONG_PRESS) showMainBallTourStep()
        }
        fun finish(): BallPointer.State {
            val wasTouching = sourceTouchActive
            sourceTouchActive = false
            target.removeCallbacks(hold)
            target.removeCallbacks(resumeGuide)
            if (wasTouching && view === target) scheduleIdleHide()
            return tracker.take()
        }
        val detached = object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                if (view === target && buttonDetached) {
                    buttonDetached = false
                    scheduleIdleHide()
                }
            }
            override fun onViewDetachedFromWindow(v: View) {
                if (view === target) {
                    buttonDetached = true
                    idleHideHandler.removeCallbacks(idleHide)
                    cancelPendingInputTap()
                }
                finish()
            }
        }
        target.addOnAttachStateChangeListener(detached)
        cancelButtonGesture = { finish() }
        disposeButtonTouchListener = {
            finish()
            target.removeOnAttachStateChangeListener(detached)
            target.setOnTouchListener(null)
        }
        target.setOnTouchListener { _, event ->
            if (!isCurrentButton(target, params) || tourStage == TourStage.COMPLETION) {
                finish()
                return@setOnTouchListener true
            }
            val guide = tourStage == TourStage.WAITING_FOR_LONG_PRESS
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    finish()
                    snapAnimX?.cancel()
                    snapAnimY?.cancel()
                    target.animate().cancel()
                    target.alpha = 1f
                    cancelAutoDock()
                    tracker.press(event.rawX, event.rawY, params.x, params.y)
                    sourceTouchActive = true
                    idleHideHandler.removeCallbacks(idleHide)
                    if (guide) longPressGuideView?.beginPress(delay)
                    target.postDelayed(hold, delay)
                }
                MotionEvent.ACTION_MOVE -> {
                    val wasPending = tracker.state == BallPointer.State.PRESS
                    val next = tracker.move(event.rawX, event.rawY)
                    if (next != null) {
                        if (wasPending) {
                            target.removeCallbacks(hold)
                            rotationAnchor = null
                            setDockSide(DockSide.NONE)
                            if (guide) { longPressGuideView?.start(); longPressCueOverlay.dismiss() }
                        }
                        params.x = next.first
                        params.y = next.second
                        runCatching { wm.updateViewLayout(target, params) }
                    }
                }
                MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_POINTER_DOWN -> {
                    if (finish() == BallPointer.State.DRAG) {
                        params.x = tracker.origin.first
                        params.y = tracker.origin.second
                        runCatching { wm.updateViewLayout(target, params) }
                    }
                    if (guide) longPressGuideView?.start()
                }
                MotionEvent.ACTION_UP -> when (finish()) {
                    BallPointer.State.PRESS -> if (guide) longPressGuideView?.start() else handleTap()
                    BallPointer.State.DRAG -> { snapToEdge(); if (guide) target.postDelayed(resumeGuide, TOUR_RESTART_DELAY_MS) }
                    else -> Unit
                }
            }
            true
        }
    }

    private fun handleTap() {
        if (skill == FloatingSkill.INPUT_TRANSLATE) {
            val now = SystemClock.uptimeMillis()
            if (inputSingleTapPending && now - lastInputTapAtMs in 0..INPUT_DOUBLE_TAP_TIMEOUT_MS) {
                cancelPendingInputTap()
                onDoubleTap()
            } else {
                if (inputSingleTapPending) { cancelPendingInputTap(); onSingleTap() }
                lastInputTapAtMs = now
                inputSingleTapPending = true
                inputTapHandler.postDelayed(inputSingleTapRunnable, INPUT_DOUBLE_TAP_TIMEOUT_MS)
            }
        } else { cancelPendingInputTap(); onSingleTap() }
    }

    private fun cancelPendingInputTap() {
        inputTapHandler.removeCallbacks(inputSingleTapRunnable)
        inputSingleTapPending = false
    }

    private fun showArcMenu() = openArcMenuPage(0)

    private fun menuPages(next: (Int) -> Unit): List<List<MenuItem>> {
        fun afterMenu(action: () -> Unit): () -> Unit = { dismissArcMenu(); action() }
        val callbacks = MenuItemRegistry.Callbacks(
            onSwitchToLoop = afterMenu(onSwitchToLoop), onRegion = afterMenu(onMenuPickRegion),
            onLanguagePair = afterMenu(onMenuLanguagePair), onOpenMain = afterMenu(onMenuOpenMainActivity),
            onOpenSettings = afterMenu(onMenuOpenSettings), onPresetSwitch = afterMenu(onMenuPresetSwitch),
            onSwitchToFullScreen = afterMenu { onSwitchSkill(FloatingSkill.FULL_SCREEN) },
            onSwitchToWordSelect = afterMenu { onSwitchSkill(FloatingSkill.WORD_SELECT) },
            onSwitchToInputTranslate = afterMenu { onSwitchSkill(FloatingSkill.INPUT_TRANSLATE) })
        return MenuItemRegistry.paginate(MenuItemRegistry.build(menuItemOrder, skill, callbacks), arcMenuPageSize, next)
    }

    private fun openArcMenuPage(pageIndex: Int) {
        if (arcMenuView != null) return
        val button = view ?: return
        val placement = layoutParams ?: return
        if (!isCurrentButton(button, placement)) return
        val pages = menuPages { index ->
            if (tourStage == TourStage.MENU_ITEMS) { stopTourPulse(); tourOverlay.dismiss() }
            dismissArcMenu(false)
            button.post { if (isCurrentButton(button, placement)) openArcMenuPage(index) }
        }
        localeMenuPage = pageIndex.takeIf { it in pages.indices } ?: 0
        val items = pages.getOrNull(localeMenuPage)?.takeUnless { it.isEmpty() } ?: return
        val safe = menuYRange()
        if (placement.y !in safe && positionBeforeMenu == null) {
            positionBeforeMenu = placement.x to placement.y
            springBallToThen(placement.x, placement.y.coerceIn(safe)) {
                if (isCurrentButton(button, placement)) openArcMenuPage(localeMenuPage)
            }
            return
        }
        val (screenW, screenH) = currentScreenSize()
        val metrics = ballMetrics().fitMenu(minOf(screenW, screenH))
        val center = currentBallBounds()
        val cx = center.centerX()
        val cy = center.centerY()
        val points = ArcMenuGeometry.positions(metrics, items.size, cx, cy, screenW, screenH)
        val root = FrameLayout(context).apply { setOnClickListener { if (tourStage == TourStage.NONE) dismissArcMenu() } }
        val controls = items.mapIndexed { index, item ->
            val (left, top) = points[index]
            val control = ImageView(context).apply {
                val pad = (metrics.itemSize * .22f).toInt()
                setPadding(pad, pad, pad, pad)
                setBackgroundResource(item.bgRes)
                setImageResource(item.iconRes)
                contentDescription = context.getString(item.labelRes)
                isFocusable = true
                setOnClickListener {
                    if (tourStage != TourStage.MENU_ITEMS) item.onTap()
                    else if (index == tourTargetIndex) advanceFirstUseTour()
                }
                alpha = 0f
                scaleX = .4f
                scaleY = .4f
                rotation = -360f
                translationX = cx - left - metrics.itemSize / 2f
                translationY = cy - top - metrics.itemSize / 2f
            }
            root.addView(control, FrameLayout.LayoutParams(metrics.itemSize, metrics.itemSize, Gravity.TOP or Gravity.LEFT).apply {
                leftMargin = left
                topMargin = top
            })
            control
        }
        val params = floatingParams(-1, -1)
        try { addSourceView(root, params) }
        catch (failure: RuntimeException) {
            android.util.Log.e(TAG_MENU, "Could not attach the floating menu", failure)
            dismissArcMenu()
            return
        }
        arcMenuView = root
        controls.forEachIndexed { index, control -> control.animate().alpha(MENU_ITEM_ALPHA)
            .translationX(0f).translationY(0f).rotation(0f).scaleX(1f).scaleY(1f)
            .setStartDelay(50L * index).setDuration(380L)
            .setInterpolator(android.view.animation.OvershootInterpolator(1.2f)).start() }
        if (tourStage == TourStage.NONE) return
        if (tourStage == TourStage.WAITING_FOR_LONG_PRESS) tourStage = TourStage.MENU_ITEMS
        tourPageIndex = localeMenuPage
        tourTargetIndex = 0
        tourMenuItems = items
        tourMenuButtons = controls
        stopTourPulse()
        longPressGuideView?.stop()
        longPressCueOverlay.dismiss()
        tourOverlay.dismiss()
        showCurrentMenuTourStep()
    }

    private fun floatingParams(width: Int, height: Int) = WindowManager.LayoutParams(width, height, overlayType,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
        PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.LEFT; fitFloatingFrame() }

    private fun dismissArcMenu(restorePosition: Boolean = true) {
        val attached = arcMenuView
        arcMenuView = null
        stopTourPulse()
        restoreMenuTourVisuals()
        if (attached != null) runCatching { removeSourceView(attached) }
        if (restorePosition) {
            val original = positionBeforeMenu
            positionBeforeMenu = null
            if (original != null) springBallTo(original.first, original.second)
        }
        scheduleAutoDock()
    }

    private fun springBallTo(targetX: Int, targetY: Int) = springBallToThen(targetX, targetY, null)

    private fun springBallToThen(targetX: Int, targetY: Int, onSettle: (() -> Unit)?) {
        animateAxis(true, targetX, SpringForce.STIFFNESS_MEDIUM, SpringForce.DAMPING_RATIO_LOW_BOUNCY)
        animateAxis(false, targetY, SpringForce.STIFFNESS_MEDIUM, SpringForce.DAMPING_RATIO_LOW_BOUNCY, onSettle)
    }

    private fun animateAxis(horizontal: Boolean, goal: Int, stiffness: Float, damping: Float, settled: (() -> Unit)? = null) {
        val button = view ?: return
        val params = layoutParams ?: return
        if (horizontal) snapAnimX?.cancel() else snapAnimY?.cancel()
        val start = if (horizontal) params.x else params.y
        if (start == goal) {
            if (settled != null) button.post { if (view === button) settled() }
            return
        }
        val springAnimation = SpringAnimation(FloatValueHolder(start.toFloat()))
        springAnimation.spring = SpringForce(goal.toFloat()).also { it.stiffness = stiffness; it.dampingRatio = damping }
        springAnimation.addUpdateListener { _, value, _ ->
            if (view === button) {
                if (horizontal) params.x = value.toInt() else params.y = value.toInt()
                runCatching { wm.updateViewLayout(button, params) }
            }
        }
        springAnimation.addEndListener { animation, canceled, _, _ ->
            if (horizontal && snapAnimX === animation) snapAnimX = null
            if (!horizontal && snapAnimY === animation) snapAnimY = null
            if (!canceled && view === button) settled?.invoke()
        }
        if (horizontal) snapAnimX = springAnimation else snapAnimY = springAnimation
        springAnimation.start()
    }

    private enum class TourStage {
        NONE,
        WAITING_FOR_LONG_PRESS,
        MENU_ITEMS,
        COMPLETION,
    }

    companion object {

        private const val AUTO_DOCK_DELAY_MS: Long = 3000L
        private const val TOUR_START_DELAY_MS: Long = 700L
        private const val TOUR_RESTART_DELAY_MS: Long = 350L
        private const val TOUR_PULSE_DURATION_MS: Long = 650L
        private const val TOUR_PULSE_SCALE: Float = 1.14f
        private const val TOUR_DIMMED_ALPHA: Float = 0.32f
        private val INPUT_DOUBLE_TAP_TIMEOUT_MS: Long =
            ViewConfiguration.getDoubleTapTimeout().toLong()
        private const val INPUT_TRANSLATION_PROGRESS_PERIOD_MS: Long = 900L

        private const val MENU_ITEM_ALPHA: Float = 0.85f

        private const val TAG_MENU: String = "FBM-Menu"
    }
}
