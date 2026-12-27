// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.service

import android.app.AppOpsManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Point
import android.graphics.Rect
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.view.Surface
import android.view.WindowManager
import android.widget.Toast
import androidx.core.app.ServiceCompat
import dev.clickn.translate.R
import dev.clickn.translate.util.tryCopyText
import dev.clickn.translate.capture.CaptureCoordinateRelation
import dev.clickn.translate.capture.CaptureGeometryBarrier
import dev.clickn.translate.capture.MainCaptureUiVisibility
import dev.clickn.translate.capture.CaptureContentOrientationPolicy
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.capture.captureRegionOrigin
import dev.clickn.translate.capture.selectedCaptureBitmap
import dev.clickn.translate.capture.wordSelectCapturePlan
import dev.clickn.translate.capture.FloatingWindowCaptureAction
import dev.clickn.translate.capture.LoopFrameChangePolicy
import dev.clickn.translate.capture.LoopFrameFingerprint
import dev.clickn.translate.capture.LoopFrameFingerprintFactory
import dev.clickn.translate.capture.LoopFramePreOcrDecision
import dev.clickn.translate.capture.LoopFramePreOcrResult
import dev.clickn.translate.capture.LoopFramePostOcrDecision
import dev.clickn.translate.capture.LoopFrameStabilityDecision
import dev.clickn.translate.capture.LoopFrameStabilityPolicy
import dev.clickn.translate.capture.LoopFrameStabilityState
import dev.clickn.translate.capture.LoopRoiStabilityDecision
import dev.clickn.translate.capture.LoopRoiFallbackEvent
import dev.clickn.translate.capture.LoopRoiFallbackPolicy
import dev.clickn.translate.capture.LoopRoiStabilityPolicy
import dev.clickn.translate.capture.LoopRoiStabilityState
import dev.clickn.translate.capture.LoopRoiVisualFingerprintFactory
import dev.clickn.translate.capture.LoopRoiCoordinatePolicy
import dev.clickn.translate.capture.LoopTextRect
import dev.clickn.translate.capture.LoopTextRoiCandidate
import dev.clickn.translate.capture.LoopTextRoiPolicy
import dev.clickn.translate.capture.LoopActiveResultDecision
import dev.clickn.translate.capture.LoopIndicatorMode
import dev.clickn.translate.capture.LoopRuntimePolicy
import dev.clickn.translate.capture.MediaProjectionScreenshotter
import dev.clickn.translate.capture.AccessibilityScreenshotter
import dev.clickn.translate.capture.CaptureBackend
import dev.clickn.translate.capture.OverlayCaptureRect
import dev.clickn.translate.capture.Screenshotter
import dev.clickn.translate.capture.SettledPagePolicy
import dev.clickn.translate.capture.SettledPageFrame
import dev.clickn.translate.capture.SettledPageVisualPolicy
import dev.clickn.translate.capture.SettledTextWatch
import dev.clickn.translate.capture.ShizukuScreenshotter
import dev.clickn.translate.capture.diagnoseCaptureGeometry
import dev.clickn.translate.capture.floatingWindowCaptureAction
import dev.clickn.translate.capture.mapOverlayBoundsToCapture
import dev.clickn.translate.capture.shouldHideFloatingButtonForCapture
import dev.clickn.translate.shizuku.ShizukuCapabilities
import dev.clickn.translate.data.LogRepository
import dev.clickn.translate.data.LoopTriggerMode
import dev.clickn.translate.data.LoopTextRegionMode
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.OverlayFontManager
import dev.clickn.translate.data.OverlayStyleMode
import dev.clickn.translate.data.adaptiveOverlayActive
import dev.clickn.translate.data.effectiveOverlayRenderSettings
import dev.clickn.translate.data.RenderMode
import dev.clickn.translate.data.Settings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SecureSettingsUnavailableException
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.data.needsRawBitmap
import dev.clickn.translate.data.Languages
import dev.clickn.translate.appcontext.ForegroundAppResolver
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.SourcePreservationService
import dev.clickn.translate.glossary.TranslationGlossaryRepository
import dev.clickn.translate.dictionary.OfflineDictionaryRepository
import dev.clickn.translate.ocr.BitmapPreprocessor
import dev.clickn.translate.ocr.MangaOcrEngine
import dev.clickn.translate.ocr.MangaDelayedMaskDebugSessionManager
import dev.clickn.translate.ocr.MangaOcrModelInstaller
import dev.clickn.translate.ocr.MangaOcrStartupPolicy
import dev.clickn.translate.ocr.LocalTextBackgroundRepairer
import dev.clickn.translate.ocr.OcrEngine
import dev.clickn.translate.ocr.OrientationCoordinator
import dev.clickn.translate.ocr.OrientationResult
import dev.clickn.translate.ocr.PaddleTextLineOrientationClassifier
import dev.clickn.translate.ocr.ShapeAwareBubblePatch
import dev.clickn.translate.ocr.TextBlock
import dev.clickn.translate.ocr.TextOrientation
import dev.clickn.translate.ocr.TranslationOutputOrientationPolicy
import dev.clickn.translate.ocr.findOcrResultQualityIssue
import dev.clickn.translate.ocr.mapBlocksFromRotated180
import dev.clickn.translate.ocr.orientationHintFromLayout
import dev.clickn.translate.ocr.resolveTextBlockReadingOrientation
import dev.clickn.translate.ocr.shouldRerunLowQualityChinesePaddleOcr
import dev.clickn.translate.ocr.sortTextBlocksForMergedPage
import dev.clickn.translate.ocr.sortTextBlocksForReading
import dev.clickn.translate.data.resolveTranslationOutputSettings
import dev.clickn.translate.data.FloatingSkill
import dev.clickn.translate.data.InputTranslationDoubleAction
import dev.clickn.translate.tts.ttsFailureMessage
import dev.clickn.translate.overlay.FloatingButtonManager
import dev.clickn.translate.overlay.FloatingMenuTourPrefs
import dev.clickn.translate.overlay.InputTranslationGuidePrefs
import dev.clickn.translate.overlay.CaptureRegionBorderOverlay
import dev.clickn.translate.overlay.AdaptiveOverlayStyle
import dev.clickn.translate.overlay.AdaptiveOverlayStyleAnalyzer
import dev.clickn.translate.overlay.AdaptiveTextLayoutPhase
import dev.clickn.translate.overlay.LanguageQuickSwitchOverlay
import dev.clickn.translate.overlay.LanguageQuickSwitchOptions
import dev.clickn.translate.overlay.OverlayManager
import dev.clickn.translate.overlay.PresetQuickSwitchOverlay
import dev.clickn.translate.overlay.RegionPickerOverlay
import dev.clickn.translate.overlay.TranslationBlockCopyOverlay
import dev.clickn.translate.overlay.TranslationCardOverlay
import dev.clickn.translate.overlay.TranslationCorrectionDraft
import dev.clickn.translate.overlay.TranslationCorrectionOverlay
import dev.clickn.translate.overlay.TranslationCorrectionRequest
import dev.clickn.translate.overlay.TtsPlaybackAction
import dev.clickn.translate.overlay.WordSelectOverlay
import dev.clickn.translate.overlay.floatingWordDetailsContent
import dev.clickn.translate.overlay.floatingWordPreviewContent
import dev.clickn.translate.ui.MainActivity
import dev.clickn.translate.translate.BatchTranslationProgressState
import dev.clickn.translate.translate.BatchTranslationUpdate
import dev.clickn.translate.translate.PageTranslationGroupingPolicy
import dev.clickn.translate.translate.PageTranslationUnit
import dev.clickn.translate.translate.PageTranslationPresentationTextPolicy
import dev.clickn.translate.translate.DialogueHistorySession
import dev.clickn.translate.translate.DialogueTranslationContextPolicy
import dev.clickn.translate.translate.FloatingWordLookupCoordinator
import dev.clickn.translate.translate.FloatingWordLookupOutcome
import dev.clickn.translate.translate.InputTranslationPolicy
import dev.clickn.translate.translate.InputTranslationAppPolicy
import dev.clickn.translate.translate.InputTranslationPreparation
import dev.clickn.translate.translate.InputTranslationPreparationError
import dev.clickn.translate.translate.ContinuousTranslationReusePolicy
import dev.clickn.translate.translate.TranslationException
import dev.clickn.translate.translate.TranslationMemoryService
import dev.clickn.translate.translate.Translator
import dev.clickn.translate.translate.RoutingTranslator
import dev.clickn.translate.translate.StructuredContextBatchSelectionPolicy
import dev.clickn.translate.translate.TranslationVisualContextPreparer
import dev.clickn.translate.translate.TranslationVisualDebugStore
import dev.clickn.translate.translate.TranslationVisualContextPolicy
import dev.clickn.translate.translate.pageTranslationRowUpdates
import dev.clickn.translate.translate.planPageTranslationUnits
import dev.clickn.translate.translate.WordHeuristic
import dev.clickn.translate.translate.WordResult
import dev.clickn.translate.translate.WordSelectTranslationCoordinator
import dev.clickn.translate.translate.WordSelectTranslationStage
import dev.clickn.translate.translate.forFloatingEnglishWordLookup
import dev.clickn.translate.trigger.FocusedInputCaptureResult
import dev.clickn.translate.trigger.FocusedInputReadError
import dev.clickn.translate.trigger.FocusedInputReplaceResult
import dev.clickn.translate.trigger.ClickTranslateAccessibilityService
import dev.clickn.translate.tts.TtsEngine
import dev.clickn.translate.util.InferenceTiming
import dev.clickn.translate.util.RuntimePerformanceDiagnostics
import dev.clickn.translate.util.RuntimePerformanceKeyPolicy
import dev.clickn.translate.util.RuntimePerformanceStage
import dev.clickn.translate.util.VerticalDiagnosticLog
import dev.clickn.translate.util.physicalDisplaySize
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import timber.log.Timber
import java.util.Locale
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

internal fun allowsFrequentTextStabilityProbe(
    ocrEngine: OcrEngineKind,
    configuredEndToEnd: Boolean,
): Boolean {
    if (configuredEndToEnd) return false
    return when (ocrEngine) {
        OcrEngineKind.UMI_OCR,
        OcrEngineKind.LUNA_OCR,
        OcrEngineKind.ML_KIT_AUTO,
        OcrEngineKind.ML_KIT_LATIN,
        OcrEngineKind.ML_KIT_JAPANESE,
        OcrEngineKind.ML_KIT_CHINESE,
        OcrEngineKind.ML_KIT_KOREAN,
        OcrEngineKind.PADDLE_ONNX,
        OcrEngineKind.MANGA_OCR_JA,
        OcrEngineKind.TESSERACT_ARABIC -> true
        OcrEngineKind.BAIDU,
        OcrEngineKind.TENCENT,
        OcrEngineKind.YOUDAO,
        OcrEngineKind.PADDLE_AI_STUDIO -> false
    }
}

internal fun supportsShapeAwareBubblePatches(engine: OcrEngineKind): Boolean =
    engine == OcrEngineKind.MANGA_OCR_JA || engine == OcrEngineKind.PADDLE_ONNX

/**
 * 截屏前台服务：所有截屏 + OCR + 翻译 + 悬浮窗显示都在这里串。
 *
 * Android 14+ 要求 MediaProjection 必须 (1) 先 startForeground(..., FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)，
 * (2) 之后才能拿 MediaProjectionManager.getMediaProjection(token)。本服务严格按这个顺序。
 */
@AndroidEntryPoint
class CaptureService : Service() {
    override fun attachBaseContext(newBase: android.content.Context) {
        super.attachBaseContext(dev.clickn.translate.data.AppLocalePrefs.live(newBase))
    }

    private data class DelayedMaskRenderSession(
        val batch: MangaDelayedMaskDebugSessionManager.Batch,
        val originalImageWidth: Int,
        val originalImageHeight: Int,
        val counterClockwiseDegrees: Int,
    ) {
        suspend fun mapPatchesToDisplay(patches: List<ShapeAwareBubblePatch>): List<ShapeAwareBubblePatch> {
            if (counterClockwiseDegrees == 0) return patches
            // Both display phases may call from Main. Pixel permutation must not block drawing.
            return withContext(Dispatchers.Default) {
                val startedNs = System.nanoTime()
                val mapped = CaptureContentOrientationPolicy.mapPatchesToOriginal(
                    patches = patches,
                    originalImageWidth = originalImageWidth,
                    originalImageHeight = originalImageHeight,
                    counterClockwiseDegrees = counterClockwiseDegrees,
                )
                VerticalDiagnosticLog.i(
                    "content-orientation patches restored rotation=$counterClockwiseDegrees " +
                        "patches=${mapped.size}/${patches.size} image=${originalImageWidth}x$originalImageHeight " +
                        "elapsedUs=${(System.nanoTime() - startedNs) / 1_000}",
                )
                mapped
            }
        }
    }

    private data class PendingLoopRoiResult(
        val blocks: List<TextBlock>,
        val readingOrientation: TextOrientation,
        val renderOrientation: TextOrientation,
        val effectiveEngine: OcrEngineKind,
        val roi: LoopTextRect,
        val stabilityState: LoopRoiStabilityState,
        val initialOcrElapsedMs: Long,
    )

    @Inject lateinit var settingsRepository: SettingsRepository
    @Inject lateinit var foregroundAppResolver: ForegroundAppResolver
    @Inject lateinit var overlayFontManager: OverlayFontManager
    @Inject lateinit var ocrEngine: OcrEngine
    @Inject lateinit var translator: Translator
    @Inject lateinit var shizukuCapabilities: ShizukuCapabilities
    @Inject lateinit var logRepository: LogRepository
    @Inject lateinit var performanceDiagnostics: RuntimePerformanceDiagnostics
    // 端侧 LLM 翻译共享层。设置里切走 LOCAL_* 引擎或 Service 销毁时主动 unload 释放 ~500 MB 内存。
    @Inject lateinit var llamaEngineHolder: dev.clickn.translate.llm.LlamaEngineHolder
    // 文本方向自动判别 + 路由。仅在 settings.textOrientationAutoDetect = true 时启用。
    @Inject lateinit var orientationCoordinator: OrientationCoordinator
    // 用于路由层判断"manga-ocr 模型是否已下载"——未下载时 (VERTICAL_RTL, ja) 不会被路由到 manga
    @Inject lateinit var mangaOcrModelInstaller: MangaOcrModelInstaller
    @Inject lateinit var mangaOcrEngine: MangaOcrEngine
    @Inject lateinit var ttsEngine: TtsEngine
    @Inject lateinit var translationMemoryService: TranslationMemoryService
    @Inject lateinit var translationGlossaryRepository: TranslationGlossaryRepository
    @Inject lateinit var sourcePreservationService: SourcePreservationService
    @Inject lateinit var offlineDictionaryRepository: OfflineDictionaryRepository

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val mainScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val foregroundStart = CaptureForegroundStart(mainScope)
    private val captureLock = Mutex()
    private val screenshotLock = Mutex()
    private val sourceObservationCapture = SourceObservationCapture()
    private val translationVisualDebugStore by lazy {
        TranslationVisualDebugStore.forContext(this)
    }
    private val translationBatchGate = TranslationBatchGate(MainCaptureUiVisibility)
    private val floatingWordLookupCoordinator by lazy {
        FloatingWordLookupCoordinator(translator, scope, offlineDictionaryRepository)
    }

    private var screenshotter: Screenshotter? = null
    // Only ACTION_START opens a session, including its short foreground-promotion retry.
    @Volatile private var captureStopRequested = true
    private var floatingButtonReady = false
    private var captureProbeJob: Job? = null
    private var manualCaptureJob: Job? = null
    private var projection: MediaProjection? = null
    private var floatingButton: FloatingButtonManager? = null
    @Volatile private var overlayManager: OverlayManager? = null
    private val overlayPreferences = CaptureOverlayPreferences()
    // All presentation paths, including delayed loading/error hints, share this live gate.
    // Configuration and teardown use overlayManager directly and remain effective while hidden.
    private var overlay: OverlayManager?
        get() = overlayManager.takeUnless { MainCaptureUiVisibility.snapshot().visible }
        set(value) {
            overlayPreferences.reset()
            overlayManager = value
            value?.setPerformanceOverlayHiddenForCapture(MainCaptureUiVisibility.snapshot().visible)
        }
    private var stopOwnUiObservation: (() -> Unit)? = null
    private var stopOverlayPermissionObservation: (() -> Unit)? = null
    private var resumeLoopAfterOwnUi = false
    private var captureRegionBorder: CaptureRegionBorderOverlay? = null
    private var regionPicker: RegionPickerOverlay? = null
    private var regionPickerJob: Job? = null
    private var languageQuickSwitch: LanguageQuickSwitchOverlay? = null
    private var presetQuickSwitch: PresetQuickSwitchOverlay? = null
    private var wordSelect: WordSelectOverlay? = null
    private var wordSelectorStart: Job? = null
    private var translationCard: TranslationCardOverlay? = null
    private val shownWordCard = CaptureCardOwner()
    private val floatingSkillChoices = CaptureSkillChoices()
    private val ocrNotices = CaptureOcrNotices()
    private var inputSkillGuide: Job? = null
    private var translationBlockCopyOverlay: TranslationBlockCopyOverlay? = null
    private var translationCorrectionOverlay: TranslationCorrectionOverlay? = null
    private var translationCardWordLookupJob: Job? = null
    private var translationCardWordLookupId: Long = 0L
    private var floatingWordDetailsJob: Job? = null
    private var floatingWordDetailsRequestId: Long = 0L
    private var inputTranslationJob: Job? = null
    private var inputTranslationRequestId: Long = 0L

    private var loopJob: Job? = null
    private val loopStarts = CaptureCountdownOwner()
    private var settledPageExecutionJob: Job? = null
    @Volatile private var translationRenderJob: Job? = null
    private var ocrWarmupJob: Job? = null
    private var localLlmWarmupJob: Job? = null
    private var previousLoopFingerprint: LoopFrameFingerprint? = null
    private var previousLoopOcrText: String? = null
    private val dialogueHistorySession = DialogueHistorySession()
    private val floatingDialogueHistorySession = DialogueHistorySession()
    private var loopFrameStabilityState = LoopFrameStabilityState()
    private val settledPagePolicy = SettledPagePolicy()
    @Volatile private var settledPageAnchor: SettledPageFrame? = null
    @Volatile private var settledTextWatch: SettledTextWatch? = null
    private var lastSettledSourceObservationMs: Long? = null
    private var pendingLoopRoiResult: PendingLoopRoiResult? = null
    private var loopRoiTextFallbackActive: Boolean = false
    private val loopTranslations = CaptureLoopTranslationOwner()
    private val loopTranslationInFlight get() = loopTranslations.busy
    @Volatile private var lastLoopRuntimeLogState: String? = null
    private data class ActiveCaptureDisplayRegion(val region: CaptureRegion?)
    @Volatile private var activeCaptureDisplayRegion: ActiveCaptureDisplayRegion? = null
    // 订阅 SettingsRepository.settings flow，让设置页保存后所有显示项立即生效
    // （悬浮按钮大小、配色主题、字号、透明度、紧贴文位置 …）。原先只在 captureOnce
    // 时读 settings，导致用户必须停止/重启服务或触发一次截屏才能看到改动。
    private var settingsCollectJob: Job? = null
    @Volatile private var observedSettings: Settings? = null
    private var performanceOverlayCollectJob: Job? = null
    @Volatile private var loopMode: Boolean = false
    private val captureSequence = AtomicLong(0L)
    private val captureGeometry = CaptureGeometryBarrier()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        stopOwnUiObservation = MainCaptureUiVisibility.observe(::onOwnUiVisibilityChanged)
    }

    /** Main lifecycle notification: remove old windows before our Activity can draw its first frame. */
    private fun onOwnUiVisibilityChanged() {
        if (captureStopRequested) return
        if (stopOverlayPermissionObservation == null && !android.provider.Settings.canDrawOverlays(this)) {
            requestCaptureStop()
            return
        }
        if (!MainCaptureUiVisibility.snapshot().visible) {
            overlayManager?.setPerformanceOverlayHiddenForCapture(hidden = false)
            captureRegionBorder?.setHiddenForCapture(hidden = false)
            if (CaptureServiceState.running.value && floatingButtonReady) floatingButton?.show()
            if (resumeLoopAfterOwnUi) {
                resumeLoopAfterOwnUi = false
                if (!loopMode && CaptureServiceState.running.value) toggleLoopMode()
            }
            return
        }
        if (loopMode) {
            resumeLoopAfterOwnUi = true
            toggleLoopMode()
        }
        // Also rejects pre-OCR work that has not yet bound its translation batch.
        captureGeometry.retire { retireCaptureGeometry("ownUiVisible") }
        cancelInputTranslation(silent = true)
        floatingWordDetailsRequestId++
        floatingWordDetailsJob?.cancel()
        translationCardWordLookupId++
        translationCardWordLookupJob?.cancel()
        regionPickerJob?.cancel()
        regionPicker?.dismiss()
        wordSelectorStart?.cancel()
        wordSelect?.dismiss()
        languageQuickSwitch?.dismiss()
        presetQuickSwitch?.dismiss()
        translationCorrectionOverlay?.dismiss()
        overlayManager?.cancelStartCountdown()
        overlayManager?.clear()
        overlayManager?.setPerformanceOverlayHiddenForCapture(hidden = true)
        captureRegionBorder?.setHiddenForCapture(hidden = true)
        floatingButton?.hide()
    }

    override fun onConfigurationChanged(newConfig: android.content.res.Configuration) {
        super.onConfigurationChanged(newConfig)
        VerticalDiagnosticLog.i(
            "service configurationChanged orientation=${newConfig.orientation.toDiagOrientation()} " +
                "display=${currentDisplayGeometry().toDiagString()} projection=${projectionDiagnosticSummary()}"
        )
        val screen = physicalDisplaySize(this)
        captureGeometry.observeDisplay(screen.width, screen.height) {
            retireCaptureGeometry("displaySizeChanged")
        }
        resizeProjectionForCurrentDisplay("serviceConfigurationChanged")
        // 屏幕方向变了把圆球 + 悬浮窗口 + 截屏区域都按比例重算位置。
        // captureRegion 走 SettingsRepository.rescaleCaptureRegionIfNeeded——
        // 它用 saved 元数据按当前屏幕尺寸自动算比例，比"上次 onConfigurationChanged 拿到的尺寸"更稳。
        floatingButton?.onConfigurationChanged()
        mainScope.launch { overlayManager?.onConfigurationChanged() }
        scope.launch {
            val screen = physicalDisplaySize(this@CaptureService)
            settingsRepository.rescaleCaptureRegionIfNeeded(screen.width, screen.height)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action != ACTION_START && captureStopRequested) {
            // A delayed notification or shortcut may create a fresh service after capture ended.
            // Do not keep it alive or stop a newer start which is already queued.
            stopSelf(startId)
            return START_NOT_STICKY
        }
        when (intent?.action) {
            ACTION_START -> handleStart(intent)
            ACTION_STOP -> requestCaptureStop()
            ACTION_TRIGGER_ONCE -> triggerOnce()
            ACTION_SHOW_BUTTON -> if (floatingButtonReady && !captureStopRequested &&
                !MainCaptureUiVisibility.snapshot().visible) floatingButton?.show()
            ACTION_PICK_REGION -> showRegionPickerOverlay()
            ACTION_RUN_FLOATING_TOUR -> {
                FloatingMenuTourPrefs.reset(this)
                floatingButton?.requestFirstUseTour()
            }
        }
        return START_NOT_STICKY
    }

    /** Runs on Main. The automatic polling coroutine remains alive after a geometry change. */
    private fun retireCaptureGeometry(reason: String, clearFloatingResult: Boolean = false) {
        cancelActiveTranslationBatch(reason)
        settledPageExecutionJob?.cancel(CancellationException(reason))
        settledPageExecutionJob = null
        resetLoopCaptureState()
        resetLoopRuntimeState()
        activeCaptureDisplayRegion = null
        if (clearFloatingResult) overlayManager?.clear()
        else overlayManager?.clearForCaptureGeometryChange()
        translationCard?.dismiss()
        translationBlockCopyOverlay?.dismiss()
        ttsEngine.stop()
        VerticalDiagnosticLog.i("capture geometry retired reason=$reason generation=${captureGeometry.snapshot()}")
    }

    private fun requestCaptureStop() {
        if (!captureStopRequested) {
            captureStopRequested = true
            // Android may deliver onDestroy after an outstanding OCR/translation callback.
            captureGeometry.retire { cancelActiveTranslationBatch("stop_requested") }
        }
        foregroundStart.cancel()
        stopSelf()
    }

    /** Revoking "display over other apps" hides the controls but does not revoke MediaProjection.
     *  End the session when permission is actually withdrawn. A system screen temporarily
     *  suppressing overlays (for example Settings) must not interrupt translation. */
    private fun observeOverlayPermission() {
        if (stopOverlayPermissionObservation != null) return
        val ops = getSystemService(AppOpsManager::class.java) ?: return
        val listener = AppOpsManager.OnOpChangedListener { _, _ ->
            mainScope.launch {
                if (!captureStopRequested && !android.provider.Settings.canDrawOverlays(this@CaptureService)) {
                    requestCaptureStop()
                }
            }
        }
        try {
            ops.startWatchingMode(AppOpsManager.OPSTR_SYSTEM_ALERT_WINDOW, packageName, listener)
            stopOverlayPermissionObservation = {
                runCatching { ops.stopWatchingMode(listener) }
                    .onFailure { Timber.w(it, "Could not remove overlay permission listener") }
            }
        } catch (e: RuntimeException) {
            // Some Android variants restrict AppOps. Recheck when our UI changes visibility.
            Timber.w(e, "Overlay permission monitoring unavailable")
        }
    }

    private fun handleStart(intent: Intent) {
        if (CaptureServiceState.running.value) return
        captureStopRequested = false
        try {
            cleanupCapture()
            observeOverlayPermission()
            if (!android.provider.Settings.canDrawOverlays(this)) return requestCaptureStop()
            val backend = serviceCaptureBackend(
                intent.getStringExtra(EXTRA_CAPTURE_BACKEND), intent.getBooleanExtra(EXTRA_USE_SHIZUKU, false),
            )
            when (backend) {
                CaptureBackend.ACCESSIBILITY -> check(ClickTranslateAccessibilityService.isScreenshotReady())
                CaptureBackend.SHIZUKU -> check(shizukuCapabilities.availability(this) == ShizukuCapabilities.Availability.READY)
                CaptureBackend.MEDIA_PROJECTION -> check(
                    intent.getIntExtra(EXTRA_RESULT_CODE, android.app.Activity.RESULT_CANCELED) == android.app.Activity.RESULT_OK
                ) { "Screen capture permission was not granted" }
            }
            val display = physicalDisplaySize(this)
            captureGeometry.observeDisplay(display.width, display.height)
            scope.launch { settingsRepository.rescaleCaptureRegionIfNeeded(display.width, display.height) }

            val foregroundType = when {
                Build.VERSION.SDK_INT < Build.VERSION_CODES.Q -> 0
                backend == CaptureBackend.MEDIA_PROJECTION -> android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE ->
                    android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
                else -> 0
            }
            startForegroundCompat(foregroundType) {
                when (backend) {
                    CaptureBackend.MEDIA_PROJECTION -> attachProjection(intent)
                    CaptureBackend.ACCESSIBILITY -> screenshotter = AccessibilityScreenshotter()
                    CaptureBackend.SHIZUKU -> screenshotter = ShizukuScreenshotter()
                }
                attachCaptureControls(backend)
            }
        } catch (error: Exception) {
            failCaptureStart(error)
        }
    }

    private fun failCaptureStart(error: Exception? = null) {
        if (captureStopRequested) return
        logRepository.error(LogRepository.Category.CAPTURE, getString(R.string.log_msg_capture_failed), error)
        requestCaptureStop()
    }

    /** A consent token is consumed once, after foreground promotion succeeded. */
    private fun attachProjection(intent: Intent) {
        val data: Intent? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            intent.getParcelableExtra(EXTRA_RESULT_DATA, Intent::class.java)
        } else {
            @Suppress("DEPRECATION") intent.getParcelableExtra(EXTRA_RESULT_DATA)
        }
        val manager = getSystemService(MediaProjectionManager::class.java)
        val token = checkNotNull(manager.getMediaProjection(android.app.Activity.RESULT_OK, checkNotNull(data)))
        projection = token
        fun notifyOwner(action: () -> Unit) {
            mainScope.launch {
                if (token === projection && !captureStopRequested) action()
            }
        }
        val capture = MediaProjectionScreenshotter(this, token,
            onCaptureSizeChanged = { width, height -> notifyOwner {
                captureGeometry.observeCapture(width, height) { retireCaptureGeometry("capturedContentSizeChanged") }
            } },
            onProjectionStopped = { notifyOwner(::requestCaptureStop) },
        )
        screenshotter = capture
        capture.start()
        check(capture.isReady) { "Screen capture stopped during startup" }
    }

    private fun attachCaptureControls(backend: CaptureBackend) {
        val useShizuku = backend == CaptureBackend.SHIZUKU
        VerticalDiagnosticLog.i("service capture path=$backend display=${currentDisplayGeometry().toDiagString()} " +
            "projection=${projectionDiagnosticSummary()}")
        overlay = OverlayManager(
            context = this,
            settingsRepository = settingsRepository,
            ioScope = scope,
            onTranslationBlockDetailRequested = ::showTranslationBlockCopyPanel,
            onTranslationCorrectionRequested = ::showTranslationCorrection,
            onFloatingWindowDismissed = {
                ttsEngine.stop()
                if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this@CaptureService)) floatingButton?.hide()
            },
            onFloatingWordLookupRequested = ::lookupFloatingEnglishWord,
            onFloatingWordDetailsRequested = ::showFloatingEnglishWordDetails,
        )
        captureRegionBorder = CaptureRegionBorderOverlay(this) { region, screenWidth, screenHeight ->
            scope.launch {
                settingsRepository.setCaptureRegion(region, screenWidth, screenHeight)
            }
        }
        captureRegionBorder?.setHiddenForCapture(MainCaptureUiVisibility.snapshot().visible)
        floatingButton = FloatingButtonManager(
            this,
            // 主球单击：按当前 skill 路由。FloatingButtonManager.skill 由 settings collect 同步保持最新；
            // 这里读 floatingButton?.skill 而不是构造时快照，保证用户从菜单切技能后立刻生效。
            onSingleTap = {
                when (floatingButton?.skill ?: FloatingSkill.FULL_SCREEN) {
                    FloatingSkill.FULL_SCREEN -> triggerOnce()
                    FloatingSkill.WORD_SELECT -> triggerWordSelect()
                    FloatingSkill.LOOP -> toggleLoopMode()
                    FloatingSkill.INPUT_TRANSLATE -> triggerInputTranslation()
                }
            },
            onDoubleTap = {
                when (
                    floatingButton?.inputTranslationDoubleAction
                        ?: InputTranslationDoubleAction.FULL_SCREEN
                ) {
                    InputTranslationDoubleAction.FULL_SCREEN -> triggerOnce()
                    InputTranslationDoubleAction.WORD_SELECT -> triggerWordSelect()
                }
            },
            onSwitchToLoop = { applyFloatingSkill(FloatingSkill.LOOP) },
            settingsRepository = settingsRepository,
            ioScope = scope
        ).also {
            // The introduction explains the button. The full gesture tour is available from Help.
            it.firstUseTourPending = false
            it.onFirstUseTourCompleted = {
                FloatingMenuTourPrefs.markCompleted(this@CaptureService)
            }
            it.onInputTranslationGuideCompleted = {
                InputTranslationGuidePrefs.markCompleted(this@CaptureService)
            }
            // 截图区域调整：用悬浮窗版替代旧的 Activity 跳转——不再切走游戏 / 漫画，且重复
            // 点菜单也只弹一次（show 内部去重）。
            it.onMenuPickRegion = { showRegionPickerOverlay() }
            it.onMenuLanguagePair = { showLanguageQuickSwitchOverlay() }
            it.onMenuPresetSwitch = { showPresetQuickSwitchOverlay() }
            it.onMenuOpenSettings = {
                startActivity(
                    Intent(this, MainActivity::class.java)
                        .putExtra(MainActivity.EXTRA_START_ROUTE, MainActivity.ROUTE_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
                )
            }
            it.onMenuOpenMainActivity = { startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
            ) }
            // 主球技能切换：菜单点了「划词翻译 / 全屏翻译」时由 FloatingButtonManager 触发，
            // 这里负责持久化到 Settings + 弹个 info 提示告知新行为；图标切换由 FloatingButtonManager
            // 在 applySkillIcon 里同步。
            it.onSwitchSkill = { newSkill -> applyFloatingSkill(newSkill) }
        }
        observeCaptureSettings(requireNotNull(floatingButton))
        performanceOverlayCollectJob?.cancel()
        performanceOverlayCollectJob = scope.launch {
            performanceDiagnostics.performanceSnapshot.collect { snapshot ->
                withContext(Dispatchers.Main) {
                    overlay?.updatePerformanceOverlay(snapshot)
                }
            }
        }

        CaptureServiceState.setRunning(true)
        startOcrWarmupIfNeeded()
        startLocalLlmWarmupIfNeeded()

        // Keep the existing Shizuku trial capture and its failure hint.
        if (useShizuku) {
            captureProbeJob = scope.launch {
                try {
                    val shotter = screenshotter ?: return@launch
                    val test = shotter.capture()
                    try {
                        withContext(Dispatchers.Main.immediate) {
                            if (captureStopRequested) return@withContext
                            if (test == null) {
                                Timber.w("Shizuku dry-run failed; stopping service")
                                logRepository.error(LogRepository.Category.CAPTURE,
                                    getString(R.string.log_msg_shizuku_dry_run_failed))
                                overlay?.showErrorHint(getString(R.string.toast_shizuku_dry_run_failed), durationMs = 8000L)
                                delay(8500L)
                                if (!captureStopRequested) stopSelf()
                            }
                        }
                    } finally {
                        test?.recycle()
                    }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    withContext(Dispatchers.Main.immediate) { failCaptureStart(error) }
                }
            }
        }
    }

    private fun observeCaptureSettings(button: FloatingButtonManager) {
        settingsCollectJob?.cancel()
        settingsCollectJob = scope.launch {
            val timeline = CaptureSettingsChanges()
            try {
                settingsRepository.settings.collect { s ->
                    val change = timeline.receive(s)
                    observedSettings = change.processing
                    if (change.invalidatesCapture) withContext(Dispatchers.Main.immediate) {
                        if (floatingButton === button) captureGeometry.retire {
                            retireCaptureGeometry("settings_changed", clearFloatingResult = true)
                        }
                    }
                    applyOverlayConfig(s, syncFloatingWindowLock = true)
                    if (change.initial) withContext(Dispatchers.Main.immediate) {
                        if (floatingButton !== button || captureStopRequested) return@withContext
                        button.initialX = s.floatingButtonX
                        button.initialY = s.floatingButtonY
                        floatingButtonReady = true
                        if (!MainCaptureUiVisibility.snapshot().visible) button.show()
                    }
                    if (change.retireLocalModel) llamaEngineHolder.releaseWhenIdle()
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                withContext(Dispatchers.Main.immediate) {
                    if (floatingButton === button && !captureStopRequested) failCaptureStart(failure)
                }
            }
        }
    }

    private fun startOcrWarmupIfNeeded() {
        ocrWarmupJob?.cancel()
        ocrWarmupJob = scope.launch {
            val selected = settingsRepository.get().ocrEngine
            if (selected != OcrEngineKind.MANGA_OCR_JA) return@launch
            if (!MangaOcrStartupPolicy.shouldPrewarm(selected, mangaOcrModelInstaller.checkInstalled() != null)) return@launch
            try {
                mangaOcrEngine.prewarm()
            } catch (cancellation: CancellationException) {
                throw cancellation
            } catch (failure: Exception) {
                Timber.w(failure, "Manga OCR warmup failed")
            }
        }
    }

    private fun startLocalLlmWarmupIfNeeded() {
        localLlmWarmupJob?.cancel()
        localLlmWarmupJob = scope.launch {
            // Avoid running two large cold-start inference workloads against each other. If Manga
            // OCR is selected, let its short real-inference warmup finish before loading the LLM.
            ocrWarmupJob?.join()
            val routing = translator as? RoutingTranslator
            if (routing == null) {
                Timber.tag("LocalLlmPerf").i("prewarm skipped decision=SKIP_ROUTER_UNAVAILABLE")
                return@launch
            }
            val settings = settingsRepository.get()
            val startedAt = SystemClock.elapsedRealtime()
            runCatching { routing.prewarmLocalModel(settings) }
                .onSuccess { result ->
                    Timber.tag("LocalLlmPerf").i(
                        "prewarm decision=%s kind=%s totalMs=%d",
                        result.decision.name,
                        result.modelKind ?: "none",
                        InferenceTiming.elapsedMs(startedAt, SystemClock.elapsedRealtime()),
                    )
                }
                .onFailure { error ->
                    if (error is CancellationException) throw error
                    Timber.tag("LocalLlmPerf").w(
                        error,
                        "prewarm failed engine=%s totalMs=%d",
                        settings.translatorEngine.name,
                        InferenceTiming.elapsedMs(startedAt, SystemClock.elapsedRealtime()),
                    )
                }
        }
    }

    private suspend fun prepareCleanCaptureFrame(
        hideFloatingButton: Boolean
    ) {
        cancelActiveTranslationBatch("prepareCleanCaptureFrame")
        mainScope.launch {
            overlay?.clearForCapture(preserveFloatingWindow = true)
            translationCard?.dismiss()
            translationBlockCopyOverlay?.dismiss()
            captureRegionBorder?.setHiddenForCapture(hidden = true)
            if (hideFloatingButton) floatingButton?.hide()
        }.join()
        Timber.d(
            "Capture chrome hidden before screenshot loadingHidden=true floatingButtonHidden=%s",
            hideFloatingButton,
        )
        delay(CAPTURE_CHROME_SETTLE_MS)
    }

    private fun restoreCaptureChrome(
        showLoading: Boolean,
        restoreFloatingButton: Boolean,
        loadingBatchId: Long? = null,
    ) {
        mainScope.launch {
            if (captureStopRequested || MainCaptureUiVisibility.snapshot().visible) return@launch
            overlay?.setPerformanceOverlayHiddenForCapture(hidden = false)
            captureRegionBorder?.setHiddenForCapture(hidden = false)
            if (restoreFloatingButton) floatingButton?.show()
            if (showLoading && !captureStopRequested &&
                translationBatchGate.accepts(loadingBatchId) && captureGeometry.acceptsBatch(loadingBatchId)
            ) {
                overlay?.showLoadingHint()
            }
            Timber.d(
                "Capture chrome restored after screenshot loading=%s floatingButton=%s",
                showLoading,
                restoreFloatingButton,
            )
        }
    }

    private fun startForegroundCompat(fgType: Int, onReady: () -> Unit) {
        foregroundStart.start(
            promote = {
                ServiceCompat.startForeground(this, CaptureNotification.NOTIF_ID, CaptureNotification.build(this), fgType)
            },
            onReady = onReady,
            onRetryFailed = ::failCaptureStart,
        )
    }

    private fun triggerOnce() {
        if (captureStopRequested || MainCaptureUiVisibility.snapshot().visible) return
        // All manual actions arrive on the main thread. The capture lock is taken
        // only after hiding overlays, so guard that preparation interval as well.
        if (manualCaptureJob?.isActive == true || captureLock.isLocked) {
            Timber.i("Skip manual trigger because capture is already running")
            return
        }
        // Give immediate feedback, but remove every app overlay before MediaProjection
        // captures the frame. The floating button and loading indicator return only
        // after the screenshot bitmap has been acquired.
        manualCaptureJob = scope.launch {
            mainScope.async { overlay?.showLoadingHint() }.await()
            prepareCleanCaptureFrame(hideFloatingButton = true)
            captureOnce(
                showLoadingAfterScreenshot = true,
                restoreFloatingButtonAfterScreenshot = true
            )
        }
    }

    /**
     * 翻译当前获得输入焦点的可编辑文本。读取与替换都由无障碍服务在主线程重新获取焦点；
     * 翻译期间如果输入框、窗口或原文发生变化，就拒绝覆盖，避免把结果写进错误位置。
     */
    /** Main owns the pending request. A second press cancels it before a new editor can be written. */
    private fun triggerInputTranslation() {
        if (MainCaptureUiVisibility.snapshot().visible || captureStopRequested) return
        if (inputTranslationJob?.isActive == true) return cancelInputTranslation(silent = false)
        val owner = ++inputTranslationRequestId
        val started = SystemClock.elapsedRealtime()
        val task = scope.launch(start = CoroutineStart.LAZY) {
            try {
                translateFocusedEditor(started)
            } catch (cancelled: CancellationException) {
                logRepository.info(LogRepository.Category.TRANSLATE, getString(R.string.input_translation_cancelled),
                    elapsedMs = SystemClock.elapsedRealtime() - started)
                throw cancelled
            } catch (failure: Exception) {
                val message = getString(R.string.input_translation_failed)
                logRepository.error(LogRepository.Category.TRANSLATE, message, failure,
                    elapsedMs = SystemClock.elapsedRealtime() - started)
                withContext(Dispatchers.Main.immediate) { overlay?.showErrorHint(message) }
            } finally {
                withContext(NonCancellable + Dispatchers.Main.immediate) {
                    if (owner == inputTranslationRequestId) {
                        inputTranslationJob = null
                        floatingButton?.setInputTranslationBusy(false)
                    }
                }
            }
        }
        inputTranslationJob = task
        task.start()
    }

    private suspend fun translateFocusedEditor(started: Long) {
        val settings = settingsRepository.get()
        val foreground = foregroundAppResolver.resolve(settings.foregroundAppDetectionMode)
        if (InputTranslationAppPolicy.isBlocked(foreground?.packageName)) {
            return rejectInputTranslation(getString(R.string.input_translation_wechat_unsupported))
        }
        val captured = withContext(Dispatchers.Main.immediate) { ClickTranslateAccessibilityService.captureFocusedInput() }
        val field = when (captured) {
            is FocusedInputCaptureResult.Ready -> captured.descriptor
            is FocusedInputCaptureResult.Error -> {
                val resource = when (captured.reason) {
                    FocusedInputReadError.PASSWORD -> R.string.input_translation_password_rejected
                    FocusedInputReadError.EMPTY -> R.string.input_translation_empty_input
                    FocusedInputReadError.SERVICE_UNAVAILABLE -> R.string.input_translation_accessibility_required
                    FocusedInputReadError.NOT_EDITABLE -> R.string.input_translation_not_editable
                    FocusedInputReadError.NO_FOCUSED_INPUT -> R.string.input_translation_no_focused_input
                }
                return rejectInputTranslation(getString(resource))
            }
        }
        // Foreground discovery and reading the actual target occur at different times.
        if (InputTranslationAppPolicy.isBlocked(field.packageName)) {
            return rejectInputTranslation(getString(R.string.input_translation_wechat_unsupported))
        }
        val request = when (val plan = InputTranslationPolicy.prepare(field.text, settings)) {
            is InputTranslationPreparation.Ready -> plan
            is InputTranslationPreparation.Rejected -> {
                val message = when (plan.error) {
                    InputTranslationPreparationError.AUTO_TARGET -> getString(R.string.input_translation_explicit_source_required)
                    InputTranslationPreparationError.EMPTY_INPUT -> getString(R.string.input_translation_empty_input)
                    InputTranslationPreparationError.UNSUPPORTED_ENGINE -> getString(R.string.input_translation_engine_unsupported_format,
                        Languages.nameOf(this, settings.sourceLang))
                }
                return rejectInputTranslation(message)
            }
        }
        withContext(Dispatchers.Main.immediate) {
            floatingButton?.setInputTranslationBusy(true)
            overlay?.showInfoHint(getString(R.string.input_translation_translating))
        }
        val options = request.requestSettings.copy(runtimeTranslationScopePackage = field.packageName.takeIf(String::isNotBlank))
        val result = translator.translate(request.sourceText, options)?.trim().orEmpty()
        if (result.isEmpty()) {
            return rejectInputTranslation(getString(R.string.input_translation_empty_result), SystemClock.elapsedRealtime() - started)
        }
        val report = withContext(Dispatchers.Main.immediate) {
            val status = ClickTranslateAccessibilityService.replaceFocusedInput(field, result)
            inputReplacementOutcome(status) {
                dev.clickn.translate.trigger.awaitInputReplacement {
                    ClickTranslateAccessibilityService.verifyFocusedInput(field, result)
                }
            }
        }
        when (report) {
            InputApplyOutcome.CHANGED -> rejectInputTranslation(getString(R.string.input_translation_target_changed))
            InputApplyOutcome.APPLIED -> {
                logRepository.pair(LogRepository.Category.TRANSLATE, request.sourceText, result,
                    elapsedMs = SystemClock.elapsedRealtime() - started)
                val language = Languages.nameOf(this, options.targetLang)
                withContext(Dispatchers.Main.immediate) {
                    overlay?.showInfoHint(getString(R.string.input_translation_success_format, language))
                }
            }
            else -> {
                val reason = when (report) {
                    InputApplyOutcome.CLIPBOARD_UNCONFIRMED -> R.string.input_translation_replace_unconfirmed_copied
                    InputApplyOutcome.CLIPBOARD_DISCONNECTED -> R.string.input_translation_service_disconnected_copied
                    InputApplyOutcome.CLIPBOARD_REJECTED -> R.string.input_translation_replace_failed_copied
                    else -> error("Unexpected replacement outcome")
                }
                val message = withContext(Dispatchers.Main.immediate) {
                    val copied = tryCopyText(result, getString(R.string.input_translation_clip_label))
                    val hint = getString(if (copied) reason else R.string.mobile_copy_failed)
                    overlay?.showInfoHint(hint, durationMs = 6000L)
                    hint
                }
                logRepository.warn(LogRepository.Category.TRANSLATE, message)
            }
        }
    }

    private suspend fun rejectInputTranslation(message: String, elapsedMs: Long? = null) {
        logRepository.warn(LogRepository.Category.TRANSLATE, message, elapsedMs = elapsedMs)
        withContext(Dispatchers.Main.immediate) { overlay?.showErrorHint(message) }
    }

    private fun cancelInputTranslation(silent: Boolean) {
        val active = inputTranslationJob ?: return
        inputTranslationRequestId++
        inputTranslationJob = null
        active.cancel()
        floatingButton?.setInputTranslationBusy(false)
        if (!silent) overlay?.showInfoHint(getString(R.string.input_translation_cancelled))
    }

    private fun triggerWordSelect() {
        val ui = MainCaptureUiVisibility.snapshot()
        if (ui.visible || captureStopRequested || wordSelectorStart?.isActive == true || wordSelect?.isShown() == true) return
        val picker = wordSelect ?: WordSelectOverlay(this).also { wordSelect = it }
        wordSelectorStart = mainScope.launch {
            val settings = settingsRepository.get()
            val screen = physicalDisplaySize(this@CaptureService)
            val initial = initialWordSelection(settings, screen.width, screen.height) {
                settingsRepository.rescaleWordSelectLastRegionIfNeeded(screen.width, screen.height)
                settingsRepository.get().wordSelectLastRegion
            }
            if (captureStopRequested || !MainCaptureUiVisibility.allowsPresentation(ui.revision) || picker.isShown()) return@launch
            captureRegionBorder?.setHiddenForWordSelect(hidden = true)
            floatingButton?.hide()
            picker.show(initial = initial?.let { Rect(it.left, it.top, it.right, it.bottom) },
                skipAdjustment = !settings.wordSelectPreciseAdjust, extractTextOnly = settings.wordSelectExtractOnly,
                onTranslate = { rect ->
                    val region = CaptureRegion(rect.left, rect.top, rect.right, rect.bottom)
                    val plan = wordSelectCapturePlan(settings.wordSelectRememberRegion, settings.wordSelectCardMode,
                        region, settings.wordSelectExtractOnly)
                    val geometry = captureGeometry.snapshot()
                    scope.launch {
                        var handedOff = false
                        try {
                            if (!MainCaptureUiVisibility.allowsPresentation(ui.revision) || !captureGeometry.isCurrent(geometry)) return@launch
                            if (plan.saveLastSelection) {
                                val display = physicalDisplaySize(this@CaptureService)
                                settingsRepository.update { it.copy(wordSelectLastRegion = region,
                                    wordSelectLastRegionSavedScreenW = display.width, wordSelectLastRegionSavedScreenH = display.height) }
                            }
                            prepareCleanCaptureFrame(hideFloatingButton = true)
                            if (!MainCaptureUiVisibility.allowsPresentation(ui.revision) || !captureGeometry.isCurrent(geometry)) return@launch
                            handedOff = true
                            if (plan.useTranslationCard) runWordSelectPipeline(rect, restoreFloatingButtonAfterScreenshot = true,
                                extractTextOnly = plan.extractTextOnly)
                            else captureOnce(showLoadingAfterScreenshot = true, restoreFloatingButtonAfterScreenshot = true,
                                transientCaptureRegion = plan.captureRegionOverride)
                        } finally {
                            withContext(NonCancellable + Dispatchers.Main.immediate) { captureRegionBorder?.setHiddenForWordSelect(hidden = false) }
                            // A turn or a settings change can retire the selection before either
                            // pipeline takes ownership of the button hidden by the picker.
                            if (!handedOff) restoreCaptureChrome(showLoading = false, restoreFloatingButton = true)
                        }
                    }
                },
                onCancel = {
                    captureRegionBorder?.setHiddenForWordSelect(hidden = false)
                    if (!captureStopRequested && !MainCaptureUiVisibility.snapshot().visible) floatingButton?.show()
                },
            )
        }
    }

    private suspend fun runWordSelectPipeline(
        rect: android.graphics.Rect,
        restoreFloatingButtonAfterScreenshot: Boolean = false,
        extractTextOnly: Boolean = false,
    ) {
        if (MainCaptureUiVisibility.snapshot().visible) return
        if (!captureLock.tryLock()) {
            restoreCaptureChrome(
                showLoading = false,
                restoreFloatingButton = restoreFloatingButtonAfterScreenshot
            )
            mainScope.launch { overlay?.dismissLoading() }
            return
        }
        val diagId = captureSequence.incrementAndGet()
        val geometryGeneration = captureGeometry.snapshot()
        beginTranslationBatch(diagId, geometryGeneration)
        val perfStartedAt = SystemClock.elapsedRealtime()
        fun logWordSelectPerf(stage: String, details: String = "") {
            Timber.tag("WordSelectPerf").i(
                "capture=%d stage=%s totalMs=%d%s",
                diagId,
                stage,
                SystemClock.elapsedRealtime() - perfStartedAt,
                details.takeIf { it.isNotBlank() }?.let { " $it" }.orEmpty(),
            )
        }
        logWordSelectPerf("started", "rect=${rect.width()}x${rect.height()}")
        var captureChromeRestored = false
        var activeCard: TranslationCardOverlay? = null
        var geometryOwnedFull: Bitmap? = null
        var floatingWindowPreparation = PreparedFloatingWindowCapture()
        fun restoreCaptureChromeOnce(showLoading: Boolean) {
            if (captureChromeRestored) return
            captureChromeRestored = true
            restoreCaptureChrome(
                showLoading = showLoading,
                restoreFloatingButton = restoreFloatingButtonAfterScreenshot,
                loadingBatchId = diagId,
            )
        }
        fun requireVisibleCard() {
            ensureCurrentTranslationBatch(diagId)
            if (!shownWordCard.accepts(diagId)) throw CancellationException("Word card closed or replaced")
        }
        suspend fun dismissActiveCard() {
            val card = activeCard ?: return
            withContext(NonCancellable + Dispatchers.Main.immediate) {
                if (shownWordCard.accepts(diagId)) card.dismiss()
            }
            activeCard = null
        }
        try {
            logVerticalDiag(diagId, "wordSelect start rect=${rect.toDiagString()}")
            val shotter = screenshotter ?: run {
                logVerticalDiag(diagId, "skip: screenshotter is null")
                restoreCaptureChromeOnce(showLoading = false)
                return
            }
            val settings = settingsRepository.get()
            val screenNow = physicalDisplaySize(this@CaptureService)
            val selectedRegion = CaptureRegion(rect.left, rect.top, rect.right, rect.bottom)
            floatingWindowPreparation = prepareFloatingWindowForCapture(
                settings = settings,
                captureRegion = selectedRegion,
                diagId = diagId,
            )
            if (floatingWindowPreparation.hidden) delay(CAPTURE_CHROME_SETTLE_MS)
            var full = captureScreenshotWithTiming(shotter, diagId)
            geometryOwnedFull = full
            restoreFloatingWindowAfterCapture(floatingWindowPreparation)
            floatingWindowPreparation = floatingWindowPreparation.copy(hidden = false)
            if (full == null) {
                restoreCaptureChromeOnce(showLoading = false)
                val msg = getString(R.string.toast_capture_failed)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                return
            }
            val captureMask = mapOverlayBoundsToCapture(
                bounds = floatingWindowPreparation.boundsForMask,
                overlayWidth = screenNow.width,
                overlayHeight = screenNow.height,
                captureWidth = full.width,
                captureHeight = full.height,
            )
            if (captureMask != null) {
                full = maskFloatingWindowFromCapture(full, captureMask)
                logVerticalDiag(
                    diagId,
                    "wordSelect floating window preserved and masked bounds=$captureMask"
                )
            }
            geometryOwnedFull = full
            ensureCurrentTranslationBatch(diagId)
            logWordSelectPerf("screenshot_ready", "frame=${full.width}x${full.height}")
            restoreCaptureChromeOnce(showLoading = false)
            var sourceLanguageEvidence = emptyList<dev.clickn.translate.tts.TtsLanguageEvidence>()
            val sourceSpeech = wordSelectTtsAction(
                settings = settings,
                diagId = diagId,
                role = "source",
                playbackId = "word-select:$diagId:source",
                sourceEvidence = { sourceLanguageEvidence },
            )
            val translationSpeech = if (extractTextOnly) null else wordSelectTtsAction(
                settings = settings,
                diagId = diagId,
                role = "translation",
                playbackId = "word-select:$diagId:translation",
            )
            val dictionarySpeech = if (extractTextOnly) null else wordSelectTtsAction(
                settings = settings,
                diagId = diagId,
                role = "dictionary",
                playbackId = "word-select:$diagId:dictionary",
            )
            val card = withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                captureWordCard().also { shownCard ->
                    shownCard.show(
                        sourceText = "",
                        translation = null,
                        wordResult = null,
                        settings = settings,
                        loading = true,
                        textOnly = extractTextOnly,
                        onSpeakSource = sourceSpeech,
                        onSpeakTranslation = translationSpeech,
                        onSpeakDictionary = dictionarySpeech,
                        onCorrectTranslation = if (extractTextOnly) null else { source, translation ->
                            showTranslationCorrection(
                                TranslationCorrectionRequest(source, translation)
                            )
                        },
                        onEnglishWordTapped = if (!extractTextOnly && settings.dictionaryTapLookupEnabled) {
                            { word, anchor ->
                                lookupEnglishWordInTranslationCard(shownCard, word, anchor, settings)
                            }
                        } else null,
                    )
                    shownWordCard.show(diagId)
                }
            }
            activeCard = card
            logWordSelectPerf("card_visible", "phase=recognizing")
            captureTrace { traceBitmap(diagId, "wordSelect screenshot", full) }
            logCaptureGeometry(diagId, "wordSelect", full)
            val cropped = cropRect(full, rect, screenNow.width, screenNow.height)
            if (cropped !== full) full.recycle()
            geometryOwnedFull = cropped
            if (cropped == null) {
                dismissActiveCard()
                val msg = getString(R.string.word_card_no_text)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                return
            }
            logWordSelectPerf("crop_ready", "crop=${cropped.width}x${cropped.height}")
            val croppedStats by lazy(LazyThreadSafetyMode.NONE) { sampleBitmapFrameStats(cropped) }
            captureTrace {
                logVerticalDiag(diagId, "wordSelect workBitmap=${cropped.width}x${cropped.height} " +
                    "rect=${rect.toDiagString()} stats=${croppedStats.toDiagString()}")
                logBlankLikeFrame(diagId, "wordSelect workBitmap", croppedStats)
            }
            val ocrStartedAt = SystemClock.elapsedRealtime()
            logWordSelectPerf("ocr_started", "engine=${settings.ocrEngine.name}")
            val ocrBlocks = try {
                ocrEngine.recognize(cropped, settings.ocrEngine,
                    dev.clickn.translate.capture.wordSelectOcrSettings(settings, extractTextOnly))
            } catch (ce: kotlinx.coroutines.CancellationException) {
                cropped.recycle()
                throw ce
            } catch (t: Throwable) {
                Timber.w(t, "Word-select OCR failed")
                logRepository.error(
                    LogRepository.Category.OCR,
                    getString(R.string.log_msg_ocr_failed_format, settings.ocrEngine.name),
                    t,
                    elapsedMs = elapsedSince(ocrStartedAt)
                )
                val msg = getString(
                    R.string.toast_word_select_ocr_failed_format,
                    settings.ocrEngine.name,
                    shortError(t)
                )
                dismissActiveCard()
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                cropped.recycle()
                return
            }
            logWordSelectPerf(
                "ocr_finished",
                "ocrMs=${elapsedSince(ocrStartedAt)} blocks=${ocrBlocks.size}",
            )
            logVerticalBlocks(diagId, "wordSelect rawBlocks engine=${settings.ocrEngine.name}", ocrBlocks)
            val orderedOcrBlocks = sortTextBlocksForReading(ocrBlocks)
            logVerticalBlocks(diagId, "wordSelect orderedBlocks", orderedOcrBlocks)
            ensureCurrentTranslationBatch(diagId)
            val text = if (extractTextOnly) {
                dev.clickn.translate.capture.extractedCardText(ocrBlocks, settings)
            } else dev.clickn.translate.capture.wordSelectRecognizedText(
                orderedOcrBlocks.map { it.text }, false,
            )
            logVerticalDiag(diagId, "wordSelect joined ${text.toDiagText()}")
            if (text.isEmpty()) {
                dismissActiveCard()
                val msg = getString(if (croppedStats.blankLike) R.string.ocr_empty_capture_help else R.string.ocr_no_text_help)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg, durationMs = 12_000L) }
                return
            }
            val speechEvidence = if (settings.ocrEngine == OcrEngineKind.ML_KIT_AUTO && settings.sourceLang == "auto")
                orderedOcrBlocks.map { dev.clickn.translate.tts.TtsLanguageEvidence(it.text, it.recognizedLanguage) }
                else emptyList()
            withContext(Dispatchers.Main) {
                requireVisibleCard()
                sourceLanguageEvidence = speechEvidence
                card.updateSource(text)
            }
            logWordSelectPerf("source_visible")
            logRepository.info(
                LogRepository.Category.OCR,
                getString(R.string.log_msg_ocr_results_format, ocrBlocks.size, settings.ocrEngine.name, text),
                elapsedMs = elapsedSince(ocrStartedAt)
            )

            if (extractTextOnly) return

            // The text is already visible even if encoding a visual request takes time.
            val translationRequestSettings = try {
                prepareVisualTranslationSettings(bitmap = cropped, blocks = orderedOcrBlocks, settings = settings,
                    diagId = diagId, presentation = RenderMode.FLOATING_WINDOW, combineIntoSingleOutput = true,
                    origin = "word-select-$diagId")
            } finally {
                cropped.recycle()
                geometryOwnedFull = null
            }
            ensureCurrentTranslationBatch(diagId)
            val dictionaryTerm = WordHeuristic.structuredDictionaryTermOrNull(text, settings.sourceLang, settings.translatorEngine)
            captureTrace {
                val candidate = WordHeuristic.dictionaryTermOrNull(text, settings.sourceLang)
                logVerticalDiag(diagId, "wordSelect dictionary eligible=${candidate != null} request=${dictionaryTerm != null} " +
                    "engine=${settings.translatorEngine.name} term=${dictionaryTerm?.toDiagText() ?: "none"}")
            }
            val translateStartedAt = SystemClock.elapsedRealtime()
            val outcome = WordSelectTranslationCoordinator(translator).execute(
                source = text,
                settings = translationRequestSettings,
                dictionaryTerm = dictionaryTerm,
                onPartialTranslation = { partial ->
                    withContext(Dispatchers.Main) {
                        requireVisibleCard()
                        card.updateTranslation(partial)
                    }
                },
                onWordResult = { result ->
                    logVerticalDiag(
                        diagId,
                        "wordSelect dictionary result=ready " +
                            "phonetic=${result.phonetic.isNotBlank()} senses=${result.senses.size} " +
                            "pos=${result.effectivePartsOfSpeech().size} " +
                            "definitions=${result.effectiveDefinitions().size} notes=${result.difficultyNotes.size} " +
                            "examples=${result.examples.size}"
                    )
                    withContext(Dispatchers.Main) {
                        requireVisibleCard()
                        card.updateWordResult(result)
                    }
                },
                onStage = { stage ->
                    logWordSelectPerf(
                        stage = when (stage) {
                            WordSelectTranslationStage.PRIMARY_STARTED -> "primary_started"
                            WordSelectTranslationStage.FIRST_PARTIAL_VISIBLE -> "first_partial_visible"
                            WordSelectTranslationStage.PRIMARY_FINISHED -> "primary_finished"
                            WordSelectTranslationStage.DICTIONARY_STARTED -> "dictionary_started"
                            WordSelectTranslationStage.DICTIONARY_FINISHED -> "dictionary_finished"
                        },
                        details = "translationMs=${elapsedSince(translateStartedAt)}",
                    )
                },
            )
            outcome.dictionaryError?.let { error ->
                Timber.w(error, "Word-select dictionary request failed")
                logVerticalDiag(diagId, "wordSelect dictionary failed error=${shortError(error)}")
            }
            logVerticalDiag(
                diagId,
                "wordSelect translation chunks=${outcome.chunkCount} " +
                    "firstChunkMs=${outcome.firstChunkLatencyMs ?: -1}"
            )
            outcome.translationError?.let { error ->
                Timber.w(error, "Word-select translate failed")
                logRepository.error(
                    LogRepository.Category.TRANSLATE,
                    getString(R.string.log_msg_translate_failed_format, settings.translatorEngine.name),
                    error,
                    elapsedMs = elapsedSince(translateStartedAt)
                )
            }

            val dictionaryFallback = outcome.wordResult?.fallbackTranslation
                ?: outcome.wordResult?.effectiveDefinitions()?.firstOrNull()
            val displayedTranslation = outcome.translation?.takeIf { it.isNotBlank() }
                ?: dictionaryFallback?.takeIf { it.isNotBlank() }
                ?: resolveTranslationOutput(
                    initialOutput = outcome.translation,
                    source = text,
                    settings = settings,
                    diagId = diagId,
                    label = "wordSelect",
                ).text
            withContext(Dispatchers.Main) {
                requireVisibleCard()
                card.updateWordResult(outcome.wordResult)
                card.updateTranslation(displayedTranslation, final = true)
            }
            if (outcome.translationError != null && outcome.wordResult == null) {
                val msg = getString(
                    R.string.toast_word_select_translate_failed_format,
                    settings.translatorEngine.name,
                    shortError(outcome.translationError)
                )
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
            }
            if (outcome.translation?.isNotBlank() == true) {
                logRepository.pair(
                    LogRepository.Category.TRANSLATE,
                    text,
                    outcome.translation,
                    elapsedMs = elapsedSince(translateStartedAt)
                )
            }
            logWordSelectPerf(
                "result_complete",
                "translationMs=${elapsedSince(translateStartedAt)} chunks=${outcome.chunkCount}",
            )
        } catch (ce: kotlinx.coroutines.CancellationException) {
            dismissActiveCard()
            if (captureGeometry.isCurrent(geometryGeneration)) throw ce
        } catch (t: Throwable) {
            dismissActiveCard()
            throw t
        } finally {
            try {
                withContext(NonCancellable) {
                    geometryOwnedFull?.let { if (!it.isRecycled) it.recycle() }
                    restoreFloatingWindowAfterCapture(floatingWindowPreparation)
                    restoreCaptureChromeOnce(showLoading = false)
                    logWordSelectPerf("pipeline_finished")
                    logVerticalDiag(diagId, "finish")
                    withContext(Dispatchers.Main.immediate) {
                        if (captureGeometry.acceptsBatch(diagId)) overlay?.dismissLoading()
                    }
                }
            } finally {
                captureLock.unlock()
            }
        }
    }

    private fun cropRect(src: Bitmap, selection: Rect, displayWidth: Int, displayHeight: Int): Bitmap? {
        val pixels = wordSelectionPixels(selection, displayWidth, displayHeight, src.width, src.height) ?: return null
        return Bitmap.createBitmap(src, pixels.left, pixels.top, pixels.right - pixels.left, pixels.bottom - pixels.top)
    }

    private fun shouldRerunForTextLine180(result: OrientationResult): Boolean =
        result.source == PaddleTextLineOrientationClassifier.SOURCE && result.rawAngle == 180

    private suspend fun rerunOcrRotated180(
        bitmap: Bitmap, engine: OcrEngineKind, settings: Settings, diagId: Long,
    ): List<TextBlock> {
        val rotation = Matrix().apply { setRotate(180f) }
        val rotated = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, rotation, true)
        return try {
            logVerticalDiag(diagId, "rerun OCR rotated180 engine=$engine bitmap=${bitmap.width}x${bitmap.height}")
            val rows = ocrEngine.recognize(rotated, engine, settings)
            mapBlocksFromRotated180(rows, bitmap.width, bitmap.height).also {
                logVerticalBlocks(diagId, "rerunBlocks rotated180 engine=${engine.name}", it)
            }
        } finally {
            // Android may return the original bitmap for a transformation it can elide.
            if (rotated !== bitmap) rotated.recycle()
        }
    }

    private fun applyFloatingSkill(skill: FloatingSkill) {
        mainScope.launch {
            val button = floatingButton ?: return@launch
            val choice = floatingSkillChoices.select(skill)
            val uiRevision = MainCaptureUiVisibility.snapshot().revision
            inputSkillGuide?.cancel()
            inputSkillGuide = null
            if (skill != FloatingSkill.LOOP && loopMode) toggleLoopMode()
            if (skill != FloatingSkill.INPUT_TRANSLATE) cancelInputTranslation(silent = true)
            scope.launch { settingsRepository.update { floatingSkillChoices.settingsFor(choice, it) } }

            button.skill = skill
            button.applySkillIcon()
            val message = when (skill) {
                FloatingSkill.WORD_SELECT -> R.string.toast_skill_switched_word_select
                FloatingSkill.FULL_SCREEN -> R.string.toast_skill_switched_full_screen
                FloatingSkill.INPUT_TRANSLATE -> R.string.toast_skill_switched_input_translate
                FloatingSkill.LOOP -> R.string.toast_skill_switched_loop
            }
            overlay?.showInfoHint(getString(message))
            if (skill != FloatingSkill.INPUT_TRANSLATE || !InputTranslationGuidePrefs.shouldShow(this@CaptureService))
                return@launch
            inputSkillGuide = mainScope.launch guide@{
                delay(INPUT_TRANSLATION_GUIDE_DELAY_MS)
                if (button !== floatingButton || !canShowCapturePanel(uiRevision) ||
                    !floatingSkillChoices.canGuide(choice, button.skill) ||
                    !InputTranslationGuidePrefs.shouldShow(this@CaptureService)) return@guide
                val label = when (button.inputTranslationDoubleAction) {
                    InputTranslationDoubleAction.FULL_SCREEN -> R.string.menu_full_screen_skill
                    InputTranslationDoubleAction.WORD_SELECT -> R.string.menu_word_select
                }
                button.showInputTranslationGuide(getString(label))
            }
        }
    }

    /** Panels are tied to both the running session and the foreground app that requested them. */
    private fun canShowCapturePanel(revision: Long): Boolean =
        !captureStopRequested && CaptureServiceState.running.value && MainCaptureUiVisibility.allowsPresentation(revision)

    private fun showLanguageQuickSwitchOverlay() {
        val revision = MainCaptureUiVisibility.snapshot().revision
        if (!canShowCapturePanel(revision)) return
        val panel = languageQuickSwitch ?: LanguageQuickSwitchOverlay(this).also { languageQuickSwitch = it }
        mainScope.launch {
            if (panel.isShown()) return@launch
            val settings = settingsRepository.get()
            if (panel !== languageQuickSwitch || panel.isShown() || !canShowCapturePanel(revision)) return@launch
            // Sakura has exactly one language pair. The service picker is in the main window.
            if (settings.translatorEngine == dev.clickn.translate.data.TranslatorEngine.LOCAL_SAKURA) {
                overlay?.showInfoHint(getString(R.string.sakura_pair_action))
                return@launch
            }
            panel.show(settings) { source, target ->
                scope.launch {
                    var applied = false
                    settingsRepository.update { current ->
                        applied = LanguageQuickSwitchOptions.canCommit(settings.translatorEngine,
                            current.translatorEngine, source, target)
                        if (applied) current.copy(sourceLang = source, targetLang = target) else current
                    }
                    if (applied) withContext(Dispatchers.Main.immediate) {
                        if (canShowCapturePanel(revision)) overlay?.showInfoHint(getString(R.string.language_quick_updated_format,
                            Languages.nameOf(this@CaptureService, source), Languages.nameOf(this@CaptureService, target)))
                    }
                }
            }
        }
    }

    private fun showPresetQuickSwitchOverlay() {
        val revision = MainCaptureUiVisibility.snapshot().revision
        if (!canShowCapturePanel(revision)) return
        val panel = presetQuickSwitch ?: PresetQuickSwitchOverlay(this).also { presetQuickSwitch = it }
        mainScope.launch {
            if (panel.isShown()) return@launch
            val settings = settingsRepository.get()
            if (panel !== presetQuickSwitch || panel.isShown() || !canShowCapturePanel(revision)) return@launch
            panel.show(settings) { preset ->
                scope.launch apply@{
                    val message = try {
                        settingsRepository.applyTranslationPreset(preset.id) ?: return@apply
                        getString(R.string.preset_quick_applied_format, presetDisplayName(preset))
                    } catch (_: SecureSettingsUnavailableException) {
                        getString(R.string.settings_secure_storage_unavailable)
                    }
                    withContext(Dispatchers.Main.immediate) {
                        if (canShowCapturePanel(revision)) overlay?.showInfoHint(message)
                    }
                }
            }
        }
    }

    private fun presetDisplayName(preset: TranslationPreset): String = when (preset.id) {
        TranslationPresetCatalog.BUILTIN_MANGA_JA_ZH ->
            getString(R.string.settings_translation_preset_builtin_manga)
        else -> preset.name
    }

    private fun toggleLoopMode() {
        val visibility = MainCaptureUiVisibility.snapshot()
        if (!loopMode && visibility.visible) {
            resumeLoopAfterOwnUi = true
            return
        }
        loopMode = !loopMode
        loopJob?.cancel()
        loopJob = null
        resetLoopCaptureState()
        resetLoopRuntimeState()
        val event = if (loopMode) R.string.log_msg_loop_on else R.string.log_msg_loop_off
        logRepository.info(LogRepository.Category.CAPTURE, getString(event))
        if (!loopMode) {
            loopStarts.stop()
            settledPageExecutionJob?.cancel()
            settledPageExecutionJob = null
            cancelActiveTranslationBatch("loopModeOff")
            overlay?.cancelStartCountdown()
            overlay?.dismissLoading()
            floatingButton?.setLoopActive(false, 0L)
            overlay?.showInfoHint(getString(R.string.toast_loop_off))
            return
        }

        val ticket = loopStarts.start()
        loopJob = mainScope.launch {
            val settings = settingsRepository.get()
            if (!loopStarts.pending(ticket) || !MainCaptureUiVisibility.allowsPresentation(visibility.revision)) return@launch
            val controller = overlay ?: return@launch
            val interval = settings.captureLoopIntervalMs.takeIf { it > 0L } ?: 2000L
            val mode = settings.loopTriggerMode
            val smart = LoopRuntimePolicy.usesStabilityPolling(mode)
            val indicator = LoopRuntimePolicy.indicatorSpec(interval, smart)
            val message = when {
                mode == LoopTriggerMode.SETTLED_PAGE -> getString(R.string.toast_loop_on_settled, settings.loopTextStableDurationMs)
                smart -> getString(R.string.toast_loop_on_smart, settings.loopTextStableDurationMs)
                else -> {
                    val seconds = if (interval % 1000L == 0L) (interval / 1000L).toString()
                        else String.format(java.util.Locale.US, "%.1f", interval / 1000.0)
                    getString(R.string.toast_loop_on, seconds)
                }
            }
            VerticalDiagnosticLog.i("loop start mode=$mode intervalMs=$interval stableMs=${settings.loopTextStableDurationMs} " +
                "indicator=${indicator.mode}/${indicator.periodMs}ms")
            floatingButton?.setLoopActive(true, 3000L, indeterminate = true)
            controller.showInfoHint(message)
            controller.showStartCountdown(3, getString(R.string.loop_countdown_hint)) {
                if (!MainCaptureUiVisibility.allowsPresentation(visibility.revision) ||
                    !loopStarts.finish(ticket)) return@showStartCountdown
                floatingButton?.setLoopActive(true, indicator.periodMs, indicator.mode == LoopIndicatorMode.INDETERMINATE)
                loopJob = scope.launch { pollCaptureSource() }
            }
        }
    }

    private suspend fun pollCaptureSource() {
        while (kotlinx.coroutines.currentCoroutineContext().isActive && loopMode) {
            val settings = settingsRepository.get()
            val settled = settings.loopTriggerMode == LoopTriggerMode.SETTLED_PAGE
            if (settled || loopTranslationInFlight || settledPageExecutionJob?.isCompleted == false) observeSettledPage()
            if (!settled) launchLegacyLoopCapture()
            val pause = LoopRuntimePolicy.pollingIntervalMs(
                settings.captureLoopIntervalMs, settings.loopTriggerMode,
                screenshotter?.minimumLoopObservationIntervalMs ?: 0L,
                sourceResultPresent = previousLoopOcrText != null || loopTranslationInFlight,
            )
            delay(pause)
        }
    }

    private fun launchLegacyLoopCapture() {
        if (settledPageExecutionJob?.isCompleted == false || captureLock.isLocked || loopTranslationInFlight) return
        val job = scope.launch(start = CoroutineStart.LAZY) { captureOnce() }
        settledPageExecutionJob = job
        job.invokeOnCompletion {
            if (settledPageExecutionJob === job) settledPageExecutionJob = null
        }
        job.start()
    }

    private fun showTranslationBlockCopyPanel(source: String, translation: String) {
        val revision = MainCaptureUiVisibility.snapshot().revision
        mainScope.launch {
            val settings = settingsRepository.get()
            if (!canShowCapturePanel(revision)) return@launch
            translationCard?.dismiss()
            val panel = translationBlockCopyOverlay ?: TranslationBlockCopyOverlay(this@CaptureService, onDismissed = {
                ttsEngine.stop()
                if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this@CaptureService)) floatingButton?.hide()
            }).also { translationBlockCopyOverlay = it }
            val id = captureSequence.incrementAndGet()
            panel.show(sourceText = source, translation = translation, settings = settings,
                onSpeakSourceSelection = wordSelectTtsAction(settings, id, "block_source_selection",
                    "translation-block:$id:source", sourceEvidence = { emptyList() }),
                onSpeakTranslationSelection = wordSelectTtsAction(settings, id, "block_translation_selection",
                    "translation-block:$id:translation"),
                onCorrectTranslation = { showTranslationCorrection(TranslationCorrectionRequest(source, translation)) })
        }
    }

    private fun showTranslationCorrection(request: TranslationCorrectionRequest) {
        val revision = MainCaptureUiVisibility.snapshot().revision
        mainScope.launch {
            val settings = settingsRepository.get()
            val memory = withContext(Dispatchers.Default) { translationMemoryService.currentScope(settings) }
            if (!canShowCapturePanel(revision)) return@launch
            translationBlockCopyOverlay?.dismiss()
            val editor = translationCorrectionOverlay ?: TranslationCorrectionOverlay(this@CaptureService).also { translationCorrectionOverlay = it }
            editor.show(request, memory) { draft ->
                overlay?.applyTranslationCorrection(draft)
                translationCard?.applyTranslationCorrection(draft)
                persistTranslationCorrection(draft, settings, memory)
            }
        }
    }

    private fun persistTranslationCorrection(
        draft: TranslationCorrectionDraft, settings: Settings, memoryScope: dev.clickn.translate.translate.TranslationMemoryScope,
    ) {
        scope.launch {
            val saved = writeCaptureCorrection(
                memory = if (draft.rememberTranslation) suspend {
                    translationMemoryService.remember(observedSource = draft.observedSource, correctedSource = draft.correctedSource,
                        correctedTranslation = draft.correctedTranslation, settings = settings, scope = memoryScope)
                    Unit
                } else null,
                glossary = draft.glossary?.let { term -> suspend {
                    translationGlossaryRepository.upsert(GlossaryTermEntity(scopePackage = memoryScope.packageName,
                        appLabel = memoryScope.appLabel, sourceLang = settings.sourceLang, targetLang = settings.targetLang,
                        sourceTerm = term.sourceTerm, targetTerm = term.targetTerm, category = GlossaryTermCategory.TERM))
                    Unit
                } },
            )
            val scopeLabel = if (memoryScope.packageName.isBlank()) getString(R.string.glossary_scope_global) else memoryScope.appLabel
            val confirmation = when {
                saved.memory && saved.glossary -> getString(R.string.translation_correction_saved_memory_and_glossary, scopeLabel)
                saved.memory -> getString(R.string.translation_correction_saved_memory, scopeLabel)
                saved.glossary -> getString(R.string.translation_correction_saved_glossary)
                saved.errors.isEmpty() -> getString(R.string.translation_correction_saved_current)
                else -> null
            }
            val problems = saved.errors.map { error ->
                Timber.w(error, "Could not save a requested translation correction")
                getString(R.string.translation_correction_save_failed, error.message ?: error.javaClass.simpleName)
            }
            val message = (listOfNotNull(confirmation) + problems).distinct().joinToString("\n")
            withContext(Dispatchers.Main.immediate) { Toast.makeText(this@CaptureService, message, Toast.LENGTH_SHORT).show() }
        }
    }

    private fun resetLoopCaptureState() = synchronized(captureGeometry) {
        ocrNotices.reset()
        resetLegacyLoopCaptureState()
        settledPageAnchor = null
        settledTextWatch = null
        lastSettledSourceObservationMs = null
        settledPagePolicy.reset()
    }

    private fun resetLegacyLoopCaptureState() = synchronized(captureGeometry) {
        previousLoopFingerprint = null
        previousLoopOcrText = null
        loopFrameStabilityState = LoopFrameStabilityState()
        pendingLoopRoiResult = null
        loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
            loopRoiTextFallbackActive,
            LoopRoiFallbackEvent.RESET,
        )
    }

    private fun resetLoopRuntimeState() {
        loopTranslations.reset()
        lastLoopRuntimeLogState = null
    }

    private fun beginTranslationBatch(batchId: Long, geometryGeneration: Long = captureGeometry.snapshot()) {
        val previous = synchronized(captureGeometry) {
            if (captureStopRequested) return
            if (!captureGeometry.bindBatch(batchId, geometryGeneration)) return
            translationBatchGate.activate(batchId).also {
                translationRenderJob?.cancel()
                translationRenderJob = null
            }
        }
        logVerticalDiag(batchId, "translation batch activated previous=${previous ?: "none"}")
    }

    private fun cancelActiveTranslationBatch(reason: String) {
        val previous = synchronized(captureGeometry) {
            translationBatchGate.invalidate().also {
                translationRenderJob?.cancel()
                translationRenderJob = null
            }
        }
        previous?.let { logVerticalDiag(it, "translation batch invalidated reason=$reason") }
    }

    private fun ensureCurrentTranslationBatch(batchId: Long?) {
        if (!(translationBatchGate.accepts(batchId) && captureGeometry.acceptsBatch(batchId))) {
            throw CancellationException("Stale translation batch")
        }
    }

    private fun ensureCurrentSettledPage(revision: Long?, recycleOnReject: Bitmap? = null) {
        if (revision != null && (!loopMode || !settledPagePolicy.accepts(revision))) {
            recycleOnReject?.let { if (!it.isRecycled) it.recycle() }
            throw CancellationException("Stale settled page")
        }
    }

    private fun launchTranslationBatch(
        batchId: Long?,
        block: suspend CoroutineScope.() -> Unit,
    ) {
        val job = scope.launch(start = CoroutineStart.LAZY) {
            val owner = kotlinx.coroutines.currentCoroutineContext()[Job]
            try {
                block()
            } finally {
                withContext(NonCancellable + Dispatchers.Main.immediate) {
                    if (translationRenderJob === owner && translationBatchGate.accepts(batchId) &&
                        captureGeometry.acceptsBatch(batchId)) overlay?.dismissLoading()
                }
            }
        }
        val previous = synchronized(captureGeometry) {
            if (!captureGeometry.acceptsBatch(batchId) || !translationBatchGate.accepts(batchId)) {
                job.cancel()
                return
            }
            translationRenderJob.also { translationRenderJob = job }
        }
        job.invokeOnCompletion {
            synchronized(captureGeometry) {
                if (translationRenderJob === job) translationRenderJob = null
            }
        }
        previous?.cancel()
        job.start()
    }

    private fun translationJobOwnsLoading(batchId: Long): Boolean =
        (translationBatchGate.accepts(batchId) && captureGeometry.acceptsBatch(batchId)) && translationRenderJob?.isActive == true

    private fun beginLoopTranslation(diagId: Long?): Long? {
        if (diagId == null || !loopMode) return null
        synchronized(captureGeometry) {
            loopTranslations.start(diagId) { ensureCurrentTranslationBatch(diagId) }
        }
        lastLoopRuntimeLogState = "translation_started"
        logVerticalDiag(diagId, "loop runtime translation started")
        return diagId
    }

    private fun finishLoopTranslation(diagId: Long?) {
        if (diagId == null || !loopTranslations.finish(diagId)) return
        lastLoopRuntimeLogState = "translation_finished"
        logVerticalDiag(diagId, "loop runtime translation finished")
    }

    private fun markLoopResultVisible(diagId: Long?) {
        if (!loopMode || diagId == null) return
        loopTranslations.finish(diagId)
        lastLoopRuntimeLogState = "result_displayed"
        diagId?.let { logVerticalDiag(it, "loop runtime result visible") }
    }

    private fun logLoopRuntimeTransition(diagId: Long, state: String, message: String) {
        if (lastLoopRuntimeLogState == state) return
        lastLoopRuntimeLogState = state
        logVerticalDiag(diagId, message)
    }

    private suspend fun createLoopFrameFingerprint(
        bitmap: Bitmap, settings: Settings, diagId: Long,
    ): LoopFrameFingerprint? {
        val needsFingerprint = settings.loopSkipSimilarFrames ||
            LoopRuntimePolicy.usesStabilityPolling(settings.loopTriggerMode)
        if (!loopMode || !needsFingerprint) {
            if (loopMode) inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) { resetLoopCaptureState() }
            return null
        }
        val buttonBounds = withContext(Dispatchers.Main.immediate) { floatingButton?.captureExclusionRect() }
        val exclusion = buttonBounds?.let { screenRect ->
            val origin = captureRegionOrigin(settings.captureRegion)
            Rect(screenRect).apply { offset(-origin.x, -origin.y) }
                .takeIf { it.intersect(0, 0, bitmap.width, bitmap.height) }
        }
        return LoopFrameFingerprintFactory.create(
            bitmap = bitmap,
            contextId = settings.sourceObservationSettings().hashCode(),
            excludedRect = exclusion,
        )
    }

    private suspend fun invalidateSettledPageWork(
        diagId: Long, reason: String, generation: Long, page: Long?, observedAnchor: SettledPageFrame?,
    ) = withContext(Dispatchers.Main.immediate) {
        // A result from an old observation can reach the UI after a different page was drawn.
        synchronized(captureGeometry) {
            if (!loopMode || captureStopRequested || !captureGeometry.isCurrent(generation) ||
                MainCaptureUiVisibility.snapshot().visible || settledPageAnchor !== observedAnchor ||
                (page != null && !settledPagePolicy.accepts(page))) return@withContext
            if (page == null) {
                settledPageAnchor = null
                settledPagePolicy.reset()
            }
            settledPageExecutionJob?.cancel(CancellationException("Settled page changed: $reason"))
            cancelActiveTranslationBatch("settledPage:$reason")
            resetLoopRuntimeState()
            resetLegacyLoopCaptureState()
            lastLoopRuntimeLogState = "settled_page_invalidated"
        }
        overlay?.clear()
        ttsEngine.stop()
        logVerticalDiag(diagId, "settled page invalidated reason=$reason")
    }

    /**
     * Observe source pixels even under the displayed translation. A short reversible visibility
     * lease includes roots created during streaming; the screenshot mutex covers the whole lease.
     * Observations compare visual anchors. When a page settles, OCR uses the accepted
     * observation instead of waiting for another clean capture.
     */
    private suspend fun observeSettledPage() {
        if (MainCaptureUiVisibility.snapshot().visible) return
        val nowMs = SystemClock.elapsedRealtime()
        val lastObservation = lastSettledSourceObservationMs
        if (lastObservation != null && nowMs >= lastObservation &&
            nowMs - lastObservation < SETTLED_SOURCE_OBSERVATION_INTERVAL_MS
        ) return
        val geometryGeneration = captureGeometry.snapshot()
        val originalAnchor = settledPageAnchor
        fun sourceStillCurrent() = loopMode && !captureStopRequested && captureGeometry.isCurrent(geometryGeneration) &&
            !MainCaptureUiVisibility.snapshot().visible && settledPageAnchor === originalAnchor
        fun pauseIfCurrent() = synchronized(captureGeometry) {
            if (sourceStillCurrent()) settledPagePolicy.pauseObservation(SystemClock.elapsedRealtime())
        }
        val diagId = captureSequence.incrementAndGet()
        var full: Bitmap? = null
        try {
            val screenNow = physicalDisplaySize(this@CaptureService)
            settingsRepository.rescaleCaptureRegionIfNeeded(screenNow.width, screenNow.height)
            val settings = settingsRepository.get()
            val settledMode = settings.loopTriggerMode == LoopTriggerMode.SETTLED_PAGE
            if (!settledMode && !loopTranslationInFlight && settledPageExecutionJob?.isCompleted != false) return
            val shotter = screenshotter ?: return
            synchronized(captureGeometry) {
                if (!sourceStillCurrent()) return
                lastSettledSourceObservationMs = nowMs
            }
            full = captureCleanSourceFrame(shotter, diagId, geometryGeneration, settings)
            val captured = full ?: run {
                pauseIfCurrent()
                return
            }
            if (!sourceStillCurrent()) return
            val workBitmap = selectedCaptureBitmap(captured, settings.captureRegion) ?: run {
                invalidateSettledPageWork(diagId, "invalid_region", geometryGeneration, null, originalAnchor)
                return
            }
            val previousWatch = settledTextWatch
            var textObservation: SettledTextWatch.Observation? = null
            val fingerprint = try {
                val contextId = settings.sourceObservationSettings().hashCode()
                textObservation = previousWatch?.observe(workBitmap, contextId)
                LoopFrameFingerprintFactory.createObservation(workBitmap, contextId, emptyList())
            } finally {
                if (workBitmap !== captured) workBitmap.recycle()
            }
            if (!sourceStillCurrent()) return
            if (!settledMode && previousWatch == null) {
                // Bootstrap OCR has no known text areas yet. Wait for its source validation.
                pauseIfCurrent()
                return
            }
            val previousAnchor = originalAnchor
            val comparable = previousAnchor?.let { SettledPageVisualPolicy.comparable(it, fingerprint) } ?: true
            val similarity = previousAnchor?.takeIf { comparable }?.let { anchor ->
                SettledPageVisualPolicy.similarity(anchor, fingerprint)
            }
            // Do not mistake an occluded frame (including a full-screen menu) for a new page.
            if (SettledPageVisualPolicy.similarity(fingerprint, fingerprint) == null ||
                (previousAnchor != null && comparable && similarity == null)
            ) {
                pauseIfCurrent()
                logVerticalDiag(diagId, "settled page observe paused reason=source_unavailable")
                return
            }
            val threshold = LoopFrameChangePolicy.normalizeThreshold(settings.loopFrameSimilarityThreshold)
            val sameAsAnchor = LoopRuntimePolicy.sameSourceDuringTranslation(
                mode = settings.loopTriggerMode,
                sameFrame = similarity?.let { it >= threshold } == true,
                sameText = textObservation?.let { it.similarity >= threshold },
            )
            val decision = synchronized(captureGeometry) {
                if (!sourceStillCurrent()) return
                settledPagePolicy.observe(sameAsAnchor, comparable, SystemClock.elapsedRealtime(),
                    settings.loopTextStableDurationMs).also { update ->
                    if (update.replaceAnchor) {
                        settledPageAnchor = fingerprint
                        if (settledTextWatch === previousWatch) settledTextWatch = textObservation?.current
                    }
                }
            }
            val firstAnchor = previousAnchor == null
            logVerticalDiag(
                diagId,
                "settled page observe revision=${decision.revision} same=$sameAsAnchor " +
                    "similarity=${similarity?.toDiagFloat() ?: "n/a"} clean=true " +
                    "textSimilarity=${textObservation?.similarity?.toDiagFloat() ?: "n/a"} " +
                    "replace=${decision.replaceAnchor} invalidate=${decision.invalidatePrevious} " +
                    "ready=${decision.ready} busy=${settledPageExecutionJob?.isActive == true || captureLock.isLocked}",
            )
            if ((firstAnchor && settledMode) || decision.invalidatePrevious) {
                invalidateSettledPageWork(
                    diagId,
                    if (firstAnchor) "initial_anchor" else "page_changed",
                    geometryGeneration, decision.revision, fingerprint,
                )
            }
            if (!settledMode || !decision.ready) return
            if (settledPageExecutionJob?.isActive == true || captureLock.isLocked) return
            val attempt = settledPagePolicy.claimAttempt(decision.revision) ?: return

            // The lazy job may be cancelled before entering captureOnce. Its completion
            // callback owns any frame that the body did not take.
            val pendingFrame = AtomicReference<Bitmap?>(captured)
            val job = scope.launch(start = CoroutineStart.LAZY) {
                val frame = pendingFrame.getAndSet(null) ?: return@launch
                captureOnce(
                    showLoadingAfterScreenshot = true,
                    preparedFullScreen = frame,
                    preparedSettings = settings,
                    settledPageRevision = decision.revision,
                    settledPageAttempt = attempt,
                    preparedGeometryGeneration = geometryGeneration,
                )
            }
            full = null
            settledPageExecutionJob = job
            job.invokeOnCompletion {
                pendingFrame.getAndSet(null)?.recycle()
                if (settledPageExecutionJob === job) settledPageExecutionJob = null
            }
            job.start()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            pauseIfCurrent()
            logVerticalDiag(error, diagId, "settled page observation failed; next bounded sample will retry")
        } finally {
            full?.let { if (!it.isRecycled) it.recycle() }
        }
    }

    private suspend fun rememberLoopTextSource(bitmap: Bitmap, blocks: List<TextBlock>, settings: Settings, diagId: Long) {
        if (!loopMode) return
        val source = SettledTextWatch.create(bitmap, settings.sourceObservationSettings().hashCode(),
            blocks.filter { it.text.any(Char::isLetter) }.map {
                val box = it.boundingBox
                LoopTextRect(box.left, box.top, box.right, box.bottom)
            })
        inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) { settledTextWatch = source }
    }

    /** Validate slow interval/text bootstraps against their OCR regions, not animated backgrounds. */
    private suspend fun validateLoopTextSource(
        original: Bitmap,
        blocks: List<TextBlock>,
        settings: Settings,
        diagId: Long,
        geometryGeneration: Long,
    ): Boolean {
        if (!loopMode || settings.loopTriggerMode == LoopTriggerMode.SETTLED_PAGE) return true
        ensureCurrentTranslationBatch(diagId)
        val contextId = settings.sourceObservationSettings().hashCode()
        val witness = SettledTextWatch.create(original, contextId, blocks.map {
            val box = it.boundingBox
            LoopTextRect(box.left, box.top, box.right, box.bottom)
        })
        val shotter = screenshotter
        var fresh: Bitmap? = null
        val valid = try {
            fresh = shotter?.let { captureCleanSourceFrame(it, diagId, geometryGeneration, settings) }
            val full = fresh
            if (full == null) false else {
                val crop = selectedCaptureBitmap(full, settings.captureRegion)
                if (crop == null) false else try {
                    val observation = witness?.observe(crop, contextId)
                    val threshold = LoopFrameChangePolicy.normalizeThreshold(settings.loopFrameSimilarityThreshold)
                    observation != null && observation.similarity >= threshold
                } finally {
                    if (crop !== full) crop.recycle()
                }
            }
        } finally {
            fresh?.let { if (!it.isRecycled) it.recycle() }
        }
        ensureCurrentTranslationBatch(diagId)
        if (valid) return true
        withContext(Dispatchers.Main.immediate) {
            inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                resetLegacyLoopCaptureState()
                cancelActiveTranslationBatch("source_changed_after_ocr")
            }
            overlay?.clear()
        }
        logVerticalDiag(diagId, "text result discarded: fresh source validation unavailable or changed")
        return false
    }

    private fun selectLoopTextRoi(
        blocks: List<TextBlock>,
        bitmap: Bitmap,
        mode: LoopTextRegionMode,
    ): LoopTextRect? = LoopTextRoiPolicy.select(
        candidates = blocks.map { block ->
            val box = block.boundingBox
            LoopTextRoiCandidate(
                text = block.text,
                rect = LoopTextRect(box.left, box.top, box.right, box.bottom),
            )
        },
        imageWidth = bitmap.width,
        imageHeight = bitmap.height,
        mode = mode,
    )

    private suspend fun recognizeLoopRoi(
        bitmap: Bitmap, pending: PendingLoopRoiResult, settings: Settings,
    ): List<TextBlock> {
        val area = pending.roi
        val options = if (pending.effectiveEngine.needsRawBitmap)
            settings.preprocess.copy(invert = false, binarize = false) else settings.preprocess
        fun toDisplay(box: Rect): Rect {
            val region = LoopRoiCoordinatePolicy.mapFromRoi(LoopTextRect(box.left, box.top, box.right, box.bottom),
                area, options.upscale2x)
            return Rect(region.left, region.top, region.right, region.bottom)
        }
        return useCaptureDerivative(bitmap, { Bitmap.createBitmap(it, area.left, area.top, area.width, area.height) },
            Bitmap::recycle) { crop ->
            useCaptureDerivative(crop, { BitmapPreprocessor.apply(it, options) }, Bitmap::recycle) { preprocessed ->
                val blocks = ocrEngine.recognize(preprocessed, pending.effectiveEngine, settings)
                val mapped = blocks.map { it.copy(boundingBox = toDisplay(it.boundingBox), sourceBoxes = it.sourceBoxes.map(::toDisplay)) }
                sortTextBlocksForReading(mapped, pending.readingOrientation)
            }
        }
    }

    /** A pending region ends in one of three ways: keep observing, deliver it, or resume full-page OCR. */
    private suspend fun consumePendingRegion(
        image: Bitmap, settings: Settings, diagId: Long, generation: Long, enabled: Boolean,
    ): Boolean {
        val pending = inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
            if (!enabled || loopRoiTextFallbackActive) {
                pendingLoopRoiResult = null
                if (!enabled) loopRoiTextFallbackActive = false
            }
            pendingLoopRoiResult
        } ?: return false
        val sample = LoopRoiVisualFingerprintFactory.create(image, pending.roi, settings.sourceObservationSettings().hashCode())
        val observation = sample?.let {
            LoopRoiStabilityPolicy.observe(pending.stabilityState, it, settings.loopFrameSimilarityThreshold,
                settings.loopTextStableDurationMs, SystemClock.elapsedRealtime())
        }
        val waiting = observation?.decision == LoopRoiStabilityDecision.WAIT
        inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
            pendingLoopRoiResult = if (waiting) pending.copy(stabilityState = requireNotNull(observation).state) else null
        }
        if (waiting) return true
        val started = SystemClock.elapsedRealtime()
        val cached = observation?.decision == LoopRoiStabilityDecision.TRANSLATE_CACHED
        val blocks = when (observation?.decision) {
            LoopRoiStabilityDecision.TRANSLATE_CACHED -> pending.blocks
            LoopRoiStabilityDecision.RUN_FINAL_ROI_OCR -> try {
                recognizeLoopRoi(image, pending, settings)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                logVerticalDiag(error, diagId, "ROI recognition failed; trying full page")
                emptyList()
            }
            else -> emptyList()
        }
        if (blocks.isEmpty() || (!cached && findOcrResultQualityIssue(blocks) != null)) {
            inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(false, LoopRoiFallbackEvent.ENTER)
            }
            return false
        }
        if (!cached && !validateLoopTextSource(image, blocks, settings, diagId, generation)) return true
        rememberLoopTextSource(image, blocks, settings, diagId)
        val fingerprint = createLoopFrameFingerprint(image, settings, diagId)
        val duration = if (cached) pending.initialOcrElapsedMs else SystemClock.elapsedRealtime() - started
        try {
            deliverStableLoopBlocks(diagId, image, blocks, pending, settings, fingerprint, duration)
        } finally {
            image.recycle()
        }
        return true
    }

    private suspend fun deliverStableLoopBlocks(
        diagId: Long, image: Bitmap, blocks: List<TextBlock>, pending: PendingLoopRoiResult,
        settings: Settings, fingerprint: LoopFrameFingerprint?, ocrElapsedMs: Long,
    ) {
        ensureCurrentTranslationBatch(diagId)
        val normalized = LoopFrameChangePolicy.normalizeOcrText(blocks.map(TextBlock::text))
        if (normalized.isEmpty() || findOcrResultQualityIssue(blocks) != null) return
        if (!acceptCaptureText(normalized, fingerprint, LoopFrameStabilityDecision.PROCESS,
                LoopFramePreOcrDecision.PROCESS, settings, diagId)) return
        if (logRepository.verboseEnabled) {
            val recognized = blocks.mapIndexed { index, block -> "#${index + 1} ${block.text}" }.joinToString(" | ")
            logRepository.info(LogRepository.Category.OCR, getString(R.string.log_msg_ocr_results_format,
                blocks.size, pending.effectiveEngine.name, recognized), elapsedMs = ocrElapsedMs)
        }
        val redBoxes = DeveloperOcrDebugPolicy.redBoxActive(settings.developerOptionsEnabled, settings.ocrRedBoxModeEnabled)
        if (redBoxes && !settings.ocrRedBoxShowTranslation) {
            showRecognitionBoxes(diagId, blocks, pending.renderOrientation)
            return
        }
        val kept = sourcePreservationService.plan(blocks, settings).retainedBlocks
        if (kept.isEmpty()) {
            markLoopResultVisible(diagId)
            return
        }
        val page = captureVisualReadingOrder(kept, pending.readingOrientation, settings)
        val request = prepareVisualTranslationSettings(image, page, settings, diagId, origin = "realtime-$diagId")
        val styles = analyzeAdaptiveOverlayStyles(image, page, settings, diagId)
        presentRecognizedPage(diagId, page, request, pending.renderOrientation, redBoxes, styles)
    }

    private suspend fun showRecognitionBoxes(id: Long, blocks: List<TextBlock>, direction: TextOrientation) {
        val placeholders = blocks.map { it to "" }
        withContext(Dispatchers.Main.immediate) {
            ensureCurrentTranslationBatch(id)
            overlay?.showBlocks(placeholders, direction, diagnosticId = id)
            markLoopResultVisible(id)
        }
    }

    private suspend fun presentRecognizedPage(
        id: Long, blocks: List<TextBlock>, request: Settings, direction: TextOrientation, forceBoxes: Boolean,
        styles: List<AdaptiveOverlayStyle>, mask: DelayedMaskRenderSession? = null,
    ) {
        ensureCurrentTranslationBatch(id)
        if (forceBoxes || request.renderMode == RenderMode.BLOCKS) renderBlocks(blocks, request, direction, id, styles, mask)
        else renderFloatingWindow(blocks, request, id)
    }

    private fun commitLoopFrame(
        fingerprint: LoopFrameFingerprint?,
        normalizedOcrText: String,
    ) {
        if (!loopMode || fingerprint == null) return
        previousLoopFingerprint = fingerprint
        previousLoopOcrText = normalizedOcrText
    }

    /**
     * 启动悬浮窗版区域选择。流程：
     *  1) 拉框前隐藏悬浮球（避免遮挡 + 防止它跑进选区影响后续截屏 OCR）
     *  2) 把当前 captureRegion 作为初始框传入，用户可在原基础上调整
     *  3) 确认 → 写回 Settings；取消 → 不写
     *  4) 不管哪种结束都恢复悬浮球
     *
     * 重复点菜单时通过 [RegionPickerOverlay.isShown] 去重，永远只有一个 picker。
     */
    private fun showRegionPickerOverlay() {
        val revision = MainCaptureUiVisibility.snapshot().revision
        if (!canShowCapturePanel(revision) || regionPickerJob?.isActive == true) return
        val picker = regionPicker ?: RegionPickerOverlay(this).also { regionPicker = it }
        if (picker.isShown()) return
        regionPickerJob = mainScope.launch {
            val screen = physicalDisplaySize(this@CaptureService)
            val region = settingsRepository.rescaleCaptureRegionIfNeeded(screen.width, screen.height)
            if (picker !== regionPicker || !canShowCapturePanel(revision)) return@launch
            captureRegionBorder?.setHiddenForEditor(hidden = true)
            floatingButton?.hide()
            picker.show(
                initial = region?.let { Rect(it.left, it.top, it.right, it.bottom) },
                onConfirm = { commitPickedRegion(CaptureRegion(it.left, it.top, it.right, it.bottom), revision) },
                onCancel = { restoreRegionEditorChrome(revision) },
                onClearAll = { commitPickedRegion(null, revision) },
            )
        }
    }

    private fun commitPickedRegion(region: CaptureRegion?, revision: Long) {
        regionPickerJob = mainScope.launch {
            try {
                val screen = physicalDisplaySize(this@CaptureService)
                settingsRepository.setCaptureRegion(region, screen.width, screen.height)
                if (canShowCapturePanel(revision)) captureRegionBorder?.applyCommittedRegion(region)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                Timber.w(error, "Could not save capture region")
            } finally {
                restoreRegionEditorChrome(revision)
            }
        }
    }

    private fun restoreRegionEditorChrome(revision: Long) {
        captureRegionBorder?.setHiddenForEditor(hidden = false)
        if (floatingButtonReady && canShowCapturePanel(revision)) floatingButton?.show()
    }

    private fun shortError(t: Throwable): String {
        val raw = t.message?.takeIf { it.isNotBlank() } ?: t.javaClass.simpleName
        return if (raw.length > 140) raw.take(140) + "…" else raw
    }

    private data class PreparedFloatingWindowCapture(
        val hidden: Boolean = false, val boundsForMask: OverlayCaptureRect? = null, val owner: OverlayManager? = null,
    )

    private suspend fun prepareFloatingWindowForCapture(
        settings: Settings, captureRegion: CaptureRegion?, diagId: Long?,
    ): PreparedFloatingWindowCapture = captureVisibilityLease(restore = ::restoreFloatingWindowAfterCapture) { acquired ->
        withContext(Dispatchers.Main.immediate) {
            val manager = overlay
            if (manager == null || !manager.isFloatingWindowShown()) return@withContext PreparedFloatingWindowCapture()
            val bounds = manager.currentFloatingWindowBounds()?.let { OverlayCaptureRect(it.left, it.top, it.right, it.bottom) }
            val action = floatingWindowCaptureAction(settings.renderMode, true, settings.floatingWindowAutoHideWhenObstructing,
                bounds, captureRegion)
            captureTrace { diagId?.let { logVerticalDiag(it, "floating window capture action=$action bounds=$bounds") } }
            when (action) {
                FloatingWindowCaptureAction.NONE -> PreparedFloatingWindowCapture()
                FloatingWindowCaptureAction.PRESERVE_AND_MASK -> PreparedFloatingWindowCapture(boundsForMask = bounds)
                FloatingWindowCaptureAction.HIDE_TEMPORARILY -> {
                    if (manager.setFloatingWindowHiddenForCapture(hidden = true)) {
                        PreparedFloatingWindowCapture(hidden = true, owner = manager).also(acquired)
                    } else PreparedFloatingWindowCapture(boundsForMask = bounds)
                }
            }
        }
    }

    private suspend fun restoreFloatingWindowAfterCapture(preparation: PreparedFloatingWindowCapture) {
        if (!preparation.hidden) return
        withContext(Dispatchers.Main.immediate) {
            val owner = preparation.owner
            if (owner != null && owner === overlay) owner.setFloatingWindowHiddenForCapture(hidden = false)
        }
    }

    private fun elapsedSince(startMs: Long): Long = SystemClock.elapsedRealtime() - startMs

    private suspend fun captureScreenshotWithTiming(screenshotter: Screenshotter, diagId: Long): Bitmap? =
        screenshotLock.withLock { captureScreenshotUnlocked(screenshotter, diagId) }

    private suspend fun captureScreenshotUnlocked(screenshotter: Screenshotter, diagId: Long, freshAfterNanos: Long? = null): Bitmap? {
        val started = SystemClock.elapsedRealtime()
        val frame = if (freshAfterNanos == null) screenshotter.capture() else screenshotter.captureAfter(freshAfterNanos)
        val cost = elapsedSince(started)
        val source = screenshotter.javaClass.simpleName
        try {
            if (frame != null) performanceDiagnostics.observe(RuntimePerformanceStage.CAPTURE,
                RuntimePerformanceKeyPolicy.bitmap(source, frame.width, frame.height), cost)
            captureTrace {
                val wake = performanceDiagnostics.currentWakeContext()
                val age = if (wake == null) "" else " afterWakeWindow=true wakeAgeMs=${wake.wakeAgeMs} screenOffMs=${wake.screenOffDurationMs ?: -1}"
                logVerticalDiag(diagId, "screenshot completed type=$source elapsedMs=$cost success=${frame != null}$age")
            }
            return frame
        } catch (failure: Throwable) {
            frame?.recycle()
            throw failure
        }
    }

    private suspend fun captureCleanSourceFrame(
        shotter: Screenshotter,
        diagId: Long,
        geometryGeneration: Long,
        settings: Settings,
    ): Bitmap? = screenshotLock.withLock {
        val uiRevision = MainCaptureUiVisibility.snapshot().revision
        sourceObservationCapture.capture(
            isValid = {
                !captureStopRequested && captureGeometry.isCurrent(geometryGeneration) &&
                    screenshotter === shotter && MainCaptureUiVisibility.allowsPresentation(uiRevision) &&
                    (observedSettings == null || observedSettings == settings.sourceObservationSettings()) &&
                    overlayManager?.canObserveSource() != false &&
                    floatingButton?.canObserveSource() != false &&
                    captureRegionBorder?.canObserveSource() != false &&
                    regionPicker?.isShown() != true && wordSelect?.isShown() != true &&
                    languageQuickSwitch?.isShown() != true && presetQuickSwitch?.isShown() != true &&
                    translationCard?.isShown() != true && translationBlockCopyOverlay?.isShown() != true &&
                    translationCorrectionOverlay?.isShown() != true && inputTranslationJob?.isActive != true
            },
            acquire = {
                overlayManager?.let { add(it.hideForSourceObservation()) }
                floatingButton?.let { add(it.hideForSourceObservation()) }
                captureRegionBorder?.let { add(it.hideForSourceObservation()) }
            },
            capture = { fence -> captureScreenshotUnlocked(shotter, diagId, fence) },
        )
    }

    private fun retrySettledPageAttempt(attempt: SettledPagePolicy.AttemptTicket?, diagId: Long, reason: String) {
        if (attempt == null || !loopMode || captureStopRequested || MainCaptureUiVisibility.snapshot().visible) return
        if (settledPagePolicy.retryAfterFailure(attempt, SystemClock.elapsedRealtime())) {
            logVerticalDiag(diagId, "settled page retry scheduled revision=${attempt.revision} reason=$reason")
        }
    }

    private suspend fun captureOnce(
        showLoadingAfterScreenshot: Boolean = false,
        restoreFloatingButtonAfterScreenshot: Boolean = false,
        transientCaptureRegion: CaptureRegion? = null,
        preparedFullScreen: Bitmap? = null,
        preparedSettings: Settings? = null,
        settledPageRevision: Long? = null,
        settledPageAttempt: SettledPagePolicy.AttemptTicket? = null,
        preparedGeometryGeneration: Long? = null,
    ) {
        if (captureStopRequested || MainCaptureUiVisibility.snapshot().visible) {
            preparedFullScreen?.let { if (!it.isRecycled) it.recycle() }
            return
        }
        if (!captureLock.tryLock()) {
            retrySettledPageAttempt(settledPageAttempt, captureSequence.get(), "capture_busy")
            preparedFullScreen?.let { if (!it.isRecycled) it.recycle() }
            restoreCaptureChrome(
                showLoading = false,
                restoreFloatingButton = restoreFloatingButtonAfterScreenshot
            )
            mainScope.launch { overlay?.dismissLoading() }
            return
        }
        val diagId = captureSequence.incrementAndGet()
        val geometryGeneration = preparedGeometryGeneration ?: captureGeometry.snapshot()
        var geometryOwnedBitmap: Bitmap? = null
        var captureAttemptStarted = false
        var captureChromeRestored = false
        var floatingButtonHiddenForCapture = false
        var captureRegionBorderHiddenForCapture = false
        var floatingWindowPreparation = PreparedFloatingWindowCapture()
        var unclaimedPreparedFull = preparedFullScreen
        fun restoreCaptureChromeOnce(showLoading: Boolean) {
            if (captureChromeRestored) return
            captureChromeRestored = true
            restoreCaptureChrome(
                showLoading = showLoading,
                restoreFloatingButton = restoreFloatingButtonAfterScreenshot,
                loadingBatchId = diagId,
            )
        }
        suspend fun restoreFloatingButtonAfterCapture() {
            if (!floatingButtonHiddenForCapture) return
            floatingButtonHiddenForCapture = false
            withContext(Dispatchers.Main) {
                floatingButton?.setHiddenForCapture(hidden = false)
            }
        }
        suspend fun restoreCaptureRegionBorderAfterCapture() {
            if (!captureRegionBorderHiddenForCapture) return
            captureRegionBorderHiddenForCapture = false
            withContext(Dispatchers.Main) {
                captureRegionBorder?.setHiddenForCapture(MainCaptureUiVisibility.snapshot().visible)
            }
        }
        try {
            val screenNow = physicalDisplaySize(this@CaptureService)
            if (preparedSettings == null) {
                settingsRepository.rescaleCaptureRegionIfNeeded(screenNow.width, screenNow.height)
            }
            val persistedSettings = preparedSettings ?: settingsRepository.get()
            val settings = transientCaptureRegion?.let { region ->
                persistedSettings.copy(captureRegion = region)
            } ?: persistedSettings
            if (!captureGeometry.isCurrent(geometryGeneration)) {
                throw CancellationException("Capture geometry changed before OCR")
            }
            ensureCurrentSettledPage(settledPageRevision)
            // The settings flow remains live while a capture is running. Keep this capture's
            // coordinate space independent so an unrelated settings emission cannot reset a
            // transient region to the full-screen origin before its OCR boxes are rendered.
            activeCaptureDisplayRegion = ActiveCaptureDisplayRegion(settings.captureRegion)
            if (loopMode && settledPageRevision == null) {
                val hasBlockingResult = overlay?.hasBlockingLoopResult() == true
                val activeResultDecision = LoopRuntimePolicy.activeResultDecision(
                    hasBlockingResult = hasBlockingResult,
                    translationInFlight = loopTranslationInFlight,
                    canCaptureCleanSource = true,
                )
                when (activeResultDecision) {
                    LoopActiveResultDecision.CAPTURE -> lastLoopRuntimeLogState = null
                    LoopActiveResultDecision.KEEP_TRANSLATING -> {
                        logLoopRuntimeTransition(
                            diagId,
                            state = "translation_in_flight",
                            message = "loop wait reason=translation_in_flight blockingResult=$hasBlockingResult",
                        )
                        return
                    }
                    LoopActiveResultDecision.KEEP_VISIBLE -> {
                        logLoopRuntimeTransition(
                            diagId,
                            state = "result_visible",
                            message = "loop wait reason=result_visible manualDismissRequired=true " +
                                "mode=${settings.loopTriggerMode.name}",
                        )
                        return
                    }
                }
            }
            captureAttemptStarted = true
            beginTranslationBatch(diagId, geometryGeneration)
            ensureCurrentTranslationBatch(diagId)
            logVerticalDiag(diagId, "start loopMode=$loopMode")
            var full = preparedFullScreen
            if (full != null) {
                unclaimedPreparedFull = null
            } else {
                val shotter = screenshotter ?: run {
                    restoreCaptureChromeOnce(showLoading = false)
                    return
                }
                if (loopMode || settledPageRevision != null) {
                    lastSettledSourceObservationMs = SystemClock.elapsedRealtime()
                    full = captureCleanSourceFrame(shotter, diagId, geometryGeneration, settings)
                } else {
                var captureChromeChanged = false
                captureRegionBorderHiddenForCapture = withContext(Dispatchers.Main) {
                    captureRegionBorder?.setHiddenForCapture(hidden = true) == true
                }
                captureChromeChanged = captureRegionBorderHiddenForCapture
                if (loopMode) {
                    val floatingButtonShown = withContext(Dispatchers.Main) {
                        floatingButton?.isShown() == true
                    }
                    if (
                        shouldHideFloatingButtonForCapture(
                            loopMode = true,
                            isFloatingButtonShown = floatingButtonShown,
                        )
                    ) {
                        floatingButtonHiddenForCapture = withContext(Dispatchers.Main) {
                            floatingButton?.setHiddenForCapture(hidden = true) == true
                        }
                        captureChromeChanged = floatingButtonHiddenForCapture
                    }
                }
                floatingWindowPreparation = prepareFloatingWindowForCapture(
                    settings = settings,
                    captureRegion = settings.captureRegion,
                    diagId = diagId,
                )
                captureChromeChanged = captureChromeChanged || floatingWindowPreparation.hidden
                if (captureChromeChanged) delay(CAPTURE_CHROME_SETTLE_MS)
                full = captureScreenshotWithTiming(shotter, diagId)
                restoreCaptureRegionBorderAfterCapture()
                restoreFloatingButtonAfterCapture()
                restoreFloatingWindowAfterCapture(floatingWindowPreparation)
                floatingWindowPreparation = floatingWindowPreparation.copy(hidden = false)
                }
            }
            if (full == null) {
                retrySettledPageAttempt(settledPageAttempt, diagId, "capture_unavailable")
                if (loopMode) {
                    // A visibility lease may be intentionally unavailable during dragging,
                    // selection or an open panel. Pause quietly instead of reporting a false
                    // permission/capture failure on every automatic poll.
                    logVerticalDiag(diagId, "automatic source unavailable; retry on next observation")
                    return
                }
                // 截屏链路返回 null（MediaProjection token 失效 / Shizuku 调用失败等），
                // 之前直接 return，用户只看到圈转一下；现在显式提示。
                Timber.w("Screenshot capture returned null")
                restoreCaptureChromeOnce(showLoading = false)
                logRepository.error(LogRepository.Category.CAPTURE, getString(R.string.log_msg_capture_failed))
                val msg = getString(R.string.toast_capture_failed)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                return
            }
            geometryOwnedBitmap = full
            ensureCurrentTranslationBatch(diagId)
            ensureCurrentSettledPage(settledPageRevision, recycleOnReject = full)
            // 在拿 settings 之前先 rescale region，免得拿到的是旧屏幕方向的坐标。
            restoreCaptureChromeOnce(showLoading = showLoadingAfterScreenshot)
            val captureMask = mapOverlayBoundsToCapture(
                bounds = floatingWindowPreparation.boundsForMask,
                overlayWidth = screenNow.width,
                overlayHeight = screenNow.height,
                captureWidth = full.width,
                captureHeight = full.height,
            )
            if (captureMask != null) {
                full = maskFloatingWindowFromCapture(full, captureMask)
                logVerticalDiag(
                    diagId,
                    "floating window preserved during capture and masked bounds=$captureMask"
                )
            }
            geometryOwnedBitmap = full
            captureTrace { traceBitmap(diagId, "screenshot", full) }
            logCaptureGeometry(diagId, "fullScreen", full)
            applyOverlayConfig(settings, syncFloatingWindowLock = false)
            logVerticalSettings(diagId, settings, screenNow.width, screenNow.height)

            val region = settings.captureRegion
            val workBitmap = selectedCaptureBitmap(full, region) ?: run {
                logVerticalDiag(diagId, "selected capture region rejected: ${region.toDiagString()}")
                // Keep the frame private. A manual capture needs actionable feedback,
                // while automatic retries should not repeatedly interrupt the user.
                if (!loopMode) {
                    val message = getString(R.string.capture_select_area_again)
                    logRepository.warn(LogRepository.Category.CAPTURE, message)
                    withContext(Dispatchers.Main.immediate) {
                        if (captureGeometry.acceptsBatch(diagId) && !MainCaptureUiVisibility.snapshot().visible) {
                            overlay?.showErrorHint(message)
                        }
                    }
                }
                // The enclosing finally releases geometryOwnedBitmap.
                return
            }
            geometryOwnedBitmap = workBitmap
            logVerticalDiag(
                diagId,
                "workBitmap=${workBitmap.width}x${workBitmap.height} region=${region.toDiagString()}"
            )
            if (workBitmap !== full) {
                full.recycle()
                captureTrace { traceBitmap(diagId, "workBitmap", workBitmap) }
            }

            val redBoxActive = DeveloperOcrDebugPolicy.redBoxActive(
                settings.developerOptionsEnabled,
                settings.ocrRedBoxModeEnabled,
            )
            val debugShouldTranslate = DeveloperOcrDebugPolicy.shouldTranslate(
                settings.developerOptionsEnabled,
                settings.ocrRedBoxModeEnabled,
                settings.ocrRedBoxShowTranslation,
            )
            val routingT = translator as? dev.clickn.translate.translate.RoutingTranslator
            val configuredEndToEnd = routingT?.isEndToEndFor(settings) ?: translator.isEndToEnd
            // Source-only red-box mode needs the regular OCR pipeline so no translator/API is called.
            val isEndToEnd = configuredEndToEnd && debugShouldTranslate

            if (loopMode && settledPageRevision == null) {
                val contextId = settings.sourceObservationSettings().hashCode()
                val previousWatch = settledTextWatch
                val observation = previousWatch?.observe(workBitmap, contextId)
                val anchor = LoopFrameFingerprintFactory.createObservation(workBitmap, contextId, emptyList())
                val threshold = LoopFrameChangePolicy.normalizeThreshold(settings.loopFrameSimilarityThreshold)
                val edited = inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                    val changed = observation != null && previousWatch === settledTextWatch &&
                        observation.similarity < threshold
                    if (changed) resetLegacyLoopCaptureState()
                    if (observation != null && previousWatch === settledTextWatch) settledTextWatch = observation.current
                    settledPageAnchor = anchor
                    settledPagePolicy.observe(false, false, SystemClock.elapsedRealtime(), settings.loopTextStableDurationMs)
                    changed
                }
                if (edited) logVerticalDiag(diagId, "automatic source text changed; processed anchors reset")
            }
            val smartLoopEnabled = loopMode &&
                settings.loopTriggerMode == LoopTriggerMode.WAIT_FOR_TEXT_COMPLETE
            val roiOptimizationEnabled = smartLoopEnabled &&
                !TranslationVisualContextPolicy.shouldPrepare(settings) &&
                allowsFrequentTextStabilityProbe(
                    settings.ocrEngine,
                    isEndToEnd,
                )
            val pendingHandled = consumePendingRegion(workBitmap, settings, diagId, geometryGeneration, roiOptimizationEnabled)
            if (pendingHandled) return
            val currentLoopFingerprint = createLoopFrameFingerprint(workBitmap, settings, diagId)
            val frame = inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                decideCaptureFrame(currentLoopFingerprint, previousLoopFingerprint, loopFrameStabilityState, settings,
                    smartLoopEnabled, allowsFrequentTextStabilityProbe(settings.ocrEngine, isEndToEnd),
                    loopRoiTextFallbackActive, SystemClock.elapsedRealtime()).also { loopFrameStabilityState = it.state }
            }
            val stabilityTrigger = frame.stability
            if (frame.waiting) {
                logVerticalDiag(diagId, "skip loop frame stability=${stabilityTrigger.name} waitMs=${settings.loopTextStableDurationMs}")
                return
            }
            val loopPreOcrResult = frame.change
            if (loopPreOcrResult.decision == LoopFramePreOcrDecision.SKIP_EXACT_FRAME) {
                logVerticalDiag(diagId, "skip loop frame reason=exact_hash similarity=1.000")
                Timber.i("Skip loop frame: exact hash match")
                return
            }
            loopPreOcrResult.similarity?.let { similarity ->
                logVerticalDiag(
                    diagId,
                    "loop frame comparison decision=${loopPreOcrResult.decision.name} " +
                        "similarity=${String.format(Locale.US, "%.3f", similarity)} " +
                        "threshold=${String.format(Locale.US, "%.2f", settings.loopFrameSimilarityThreshold)}"
                )
            }

            // 端到端引擎（有道图片翻译）：跳过 OCR 阶段，直接拿带译文的 box；不走 mergeAdjacentBlocks
            // 也不走后续 translateOne，因为译文已经在 region 粒度上对齐好了。
            logVerticalDiag(
                diagId,
                "translator=${settings.translatorEngine.name} isEndToEnd=$isEndToEnd " +
                    "configuredEndToEnd=$configuredEndToEnd redBox=$redBoxActive " +
                    "debugTranslate=$debugShouldTranslate stability=${stabilityTrigger.name} " +
                    "renderMode=${settings.renderMode.name}"
            )
            val ocrStartedAt = SystemClock.elapsedRealtime()
            if (isEndToEnd) {
                translateCapturedImage(workBitmap, settings, currentLoopFingerprint, stabilityTrigger, loopPreOcrResult.decision,
                    settledPageRevision, geometryGeneration, diagId)
                return
            }

            val effectiveEngine = settings.ocrEngine
            val recognizedPage = try {
                recognizeCapturePage(workBitmap, settings, diagId)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                retrySettledPageAttempt(settledPageAttempt, diagId, "ocr_failure")
                val message = getString(R.string.toast_ocr_failed_format, effectiveEngine.name, shortError(failure))
                logRepository.error(LogRepository.Category.OCR,
                    getString(R.string.log_msg_ocr_failed_format, effectiveEngine.name), failure, elapsedMs = elapsedSince(ocrStartedAt))
                logVerticalDiag(failure, diagId, "OCR failed engine=$effectiveEngine")
                withContext(Dispatchers.Main.immediate) {
                    if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(message)
                }
                return
            }
            ensureCurrentTranslationBatch(diagId)
            val recognizedReadingOrientation = recognizedPage.readingOrder
            val renderOrientation = recognizedPage.presentation
            val orderedRawBlocks = recognizedPage.recognized
            val blocks = recognizedPage.displayBlocks
            val ocrElapsedMs = elapsedSince(ocrStartedAt)
            val normalizedLoopOcrText = LoopFrameChangePolicy.normalizeOcrText(blocks.map { it.text })
            val qualityIssue = if (normalizedLoopOcrText.isEmpty()) null else findOcrResultQualityIssue(blocks)
            val unreadable = captureOcrIssue(normalizedLoopOcrText, qualityIssue != null)
            if (unreadable != null) {
                when (unreadable) {
                    CaptureOcrIssue.EMPTY -> {
                        inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                            val after = LoopFrameStabilityPolicy.afterOcr(loopFrameStabilityState, currentLoopFingerprint,
                                stabilityTrigger, normalizedLoopOcrText, smartLoopEnabled, settings.loopSkipSimilarFrames,
                                settings.loopTextStableDurationMs, SystemClock.elapsedRealtime())
                            loopFrameStabilityState = after.state
                            commitLoopFrame(currentLoopFingerprint, normalizedLoopOcrText)
                        }
                        logVerticalDiag(diagId, "stop: no OCR blocks")
                        logRepository.info(LogRepository.Category.OCR, getString(R.string.log_msg_ocr_no_result_format,
                            effectiveEngine.name), elapsedMs = ocrElapsedMs)
                    }
                    CaptureOcrIssue.UNRELIABLE -> {
                        val details = requireNotNull(qualityIssue).toLogString()
                        logVerticalDiag(diagId, "stop: unreliable OCR engine=${effectiveEngine.name} $details")
                        Timber.tag("OcrQuality").i("Unreliable OCR from %s: %s", effectiveEngine.name, details)
                        logRepository.warn(LogRepository.Category.OCR, getString(unreadable.message), elapsedMs = ocrElapsedMs)
                    }
                }
                withContext(Dispatchers.Main.immediate) {
                    if (captureGeometry.acceptsBatch(diagId) && ocrNotices.publish(unreadable, loopMode)) {
                        overlay?.showErrorHint(getString(unreadable.message), durationMs = unreadable.durationMs)
                    }
                }
                // The common capture finally owns this bitmap for all early returns.
                return
            }
            ocrNotices.reset()
            if (loopMode) {
                ensureCurrentSettledPage(settledPageRevision)
                rememberLoopTextSource(workBitmap, blocks, settings, diagId)
                logVerticalDiag(diagId, "settled text watch regions=${settledTextWatch?.regionCount ?: 0}")
            }
            if (roiOptimizationEnabled && !frame.fullPageFallback && pendingLoopRoiResult == null &&
                stabilityTrigger == LoopFrameStabilityDecision.PROBE_TEXT_STABILITY) {
                val pending = seedCaptureRegion(workBitmap, settings, blocks, recognizedReadingOrientation, renderOrientation,
                    effectiveEngine, ocrElapsedMs)
                inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
                    if (pending == null) loopRoiTextFallbackActive = true else pendingLoopRoiResult = pending
                }
                if (pending != null) return
            }
            if (!acceptCaptureText(normalizedLoopOcrText, currentLoopFingerprint, stabilityTrigger,
                    loopPreOcrResult.decision, settings, diagId)) return
            ensureCurrentSettledPage(settledPageRevision, recycleOnReject = workBitmap)
            if (!validateLoopTextSource(workBitmap, blocks, settings, diagId, geometryGeneration)) return
            if (logRepository.verboseEnabled) {
                val joined = orderedRawBlocks.mapIndexed { i, b ->
                    "#${i + 1} ${b.text}"
                }.joinToString(" | ")
                logRepository.info(
                    LogRepository.Category.OCR,
                    getString(
                        R.string.log_msg_ocr_results_format,
                        orderedRawBlocks.size,
                        effectiveEngine.name,
                        joined,
                    ),
                    elapsedMs = ocrElapsedMs,
                )
            }

            if (redBoxActive && !debugShouldTranslate) {
                workBitmap.recycle()
                showRecognitionBoxes(diagId, blocks, renderOrientation)
                return
            }
            val sourcePreservationPlan = sourcePreservationService.plan(blocks, settings)
            val retained = sourcePreservationPlan.retainedBlocks
            val translationBlocks = captureVisualReadingOrder(retained, recognizedReadingOrientation, settings)
            if (translationBlocks !== retained) logVerticalBlocks(diagId, "mergeAll pageReadingOrder", translationBlocks)
            if (translationBlocks.isEmpty()) {
                workBitmap.recycle()
                markLoopResultVisible(diagId)
                return
            }
            val translationRequestSettings = prepareVisualTranslationSettings(workBitmap, translationBlocks, settings, diagId,
                origin = "realtime-$diagId")
            val adaptiveStyles = analyzeAdaptiveOverlayStyles(workBitmap, translationBlocks, settings, diagId)
            workBitmap.recycle()
            ensureCurrentTranslationBatch(diagId)
            ensureCurrentSettledPage(settledPageRevision)
            val delayedMaskRenderSession = recognizedPage.maskFrame?.let { frame ->
                if (redBoxActive || settings.renderMode != RenderMode.BLOCKS ||
                    !adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode) ||
                    !mangaOcrEngine.isShapeAwareRenderingEnabled(settings)) return@let null
                val batch = mangaOcrEngine.claimDelayedMaskDebugBatch(imageWidth = frame.ocrWidth,
                    imageHeight = frame.ocrHeight, coordinateScale = frame.scale, blocks = frame.toOcr(translationBlocks))
                batch?.let { DelayedMaskRenderSession(it, frame.scaledDisplayWidth, frame.scaledDisplayHeight, frame.rotation) }
            }
            presentRecognizedPage(diagId, translationBlocks, translationRequestSettings, renderOrientation, redBoxActive,
                adaptiveStyles, delayedMaskRenderSession)
        } catch (cancelled: CancellationException) {
            if (captureGeometry.isCurrent(geometryGeneration)) throw cancelled
            // Retire this attempt without cancelling its caller's automatic polling loop.
            logVerticalDiag(diagId, "capture discarded after geometry change")
        } catch (error: Exception) {
            retrySettledPageAttempt(settledPageAttempt, diagId, "execution_failure")
            logVerticalDiag(error, diagId, "capture execution failed")
            Timber.w(error, "Capture execution failed")
        } finally {
            try {
                withContext(NonCancellable) {
                    geometryOwnedBitmap?.let { if (!it.isRecycled) it.recycle() }
                    unclaimedPreparedFull?.let { if (!it.isRecycled) it.recycle() }
                    restoreCaptureRegionBorderAfterCapture()
                    restoreFloatingButtonAfterCapture()
                    restoreFloatingWindowAfterCapture(floatingWindowPreparation)
                    // A manual action hides the button before the settings snapshot is read.
                    // Cancellation during that read must return it even with no OCR batch.
                    if (captureAttemptStarted || restoreFloatingButtonAfterScreenshot) {
                        restoreCaptureChromeOnce(showLoading = false)
                        logVerticalDiag(diagId, "finish")
                        // Async block/stream rendering owns loading until every translation (and any
                        // delayed text repair) reaches its terminal path. Capture cleanup only handles
                        // failures and synchronous rendering paths that did not transfer that ownership.
                        if (!translationJobOwnsLoading(diagId)) {
                            withContext(Dispatchers.Main.immediate) { overlay?.dismissLoading() }
                        } else {
                            logVerticalDiag(diagId, "loading retained until translation batch finishes")
                        }
                    }
                }
            } finally {
                activeCaptureDisplayRegion = null
                captureLock.unlock()
            }
        }
    }

    private fun seedCaptureRegion(
        bitmap: Bitmap, settings: Settings, blocks: List<TextBlock>, reading: TextOrientation, orientation: TextOrientation,
        engine: OcrEngineKind, duration: Long,
    ): PendingLoopRoiResult? {
        val area = selectLoopTextRoi(blocks, bitmap, settings.loopTextRegionMode) ?: return null
        val fingerprint = LoopRoiVisualFingerprintFactory.create(bitmap, area, settings.sourceObservationSettings().hashCode()) ?: return null
        val members = blocks.filter { block ->
            val b = block.boundingBox
            LoopTextRoiPolicy.containsCenter(area, LoopTextRect(b.left, b.top, b.right, b.bottom))
        }
        if (members.isEmpty()) return null
        val retained = if (settings.loopTranslateRegionOnly) members else blocks
        return PendingLoopRoiResult(
            blocks = retained.map { it.copy(boundingBox = Rect(it.boundingBox), sourceBoxes = it.sourceBoxes.map(::Rect)) },
            readingOrientation = reading, renderOrientation = orientation, effectiveEngine = engine, roi = area,
            stabilityState = LoopRoiStabilityPolicy.start(fingerprint, SystemClock.elapsedRealtime()), initialOcrElapsedMs = duration,
        )
    }

    /** A still-changing observation must never become the frame that suppresses the next recognition. */
    private suspend fun acceptCaptureText(
        text: String, fingerprint: LoopFrameFingerprint?, trigger: LoopFrameStabilityDecision,
        before: LoopFramePreOcrDecision, settings: Settings, diagId: Long,
    ): Boolean = inCurrentCaptureFrame(captureGeometry, translationBatchGate, diagId) {
        val tracking = loopMode && settings.loopTriggerMode == LoopTriggerMode.WAIT_FOR_TEXT_COMPLETE
        val after = LoopFrameStabilityPolicy.afterOcr(loopFrameStabilityState, fingerprint, trigger, text,
            tracking, settings.loopSkipSimilarFrames, settings.loopTextStableDurationMs, SystemClock.elapsedRealtime())
        loopFrameStabilityState = after.state
        val waiting = after.decision == LoopFramePostOcrDecision.WAIT_FOR_STABLE_TEXT
        loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(loopRoiTextFallbackActive,
            if (waiting) LoopRoiFallbackEvent.TEXT_STILL_WAITING else LoopRoiFallbackEvent.TEXT_FINISHED)
        val duplicate = LoopFrameChangePolicy.shouldSkipTranslation(before, previousLoopOcrText, text)
        val publish = commitStableCapture(after.decision, duplicate) { commitLoopFrame(fingerprint, text) }
        if (!publish) logVerticalDiag(diagId, "frame deferred decision=${after.decision} duplicate=$duplicate")
        publish
    }

    private suspend fun translateCapturedImage(
        image: Bitmap, settings: Settings, fingerprint: LoopFrameFingerprint?, trigger: LoopFrameStabilityDecision,
        before: LoopFramePreOcrDecision, page: Long?, geometry: Long, diagId: Long,
    ) {
        val started = SystemClock.elapsedRealtime()
        val engineName = settings.translatorEngine.name
        fun current() {
            ensureCurrentTranslationBatch(diagId)
            ensureCurrentSettledPage(page)
        }
        suspend fun showFailure(error: Throwable) = withContext(Dispatchers.Main.immediate) {
            if (captureGeometry.acceptsBatch(diagId) && translationBatchGate.accepts(diagId))
                overlay?.showErrorHint(getString(R.string.toast_ocr_failed_format, engineName, shortError(error)))
            Unit
        }
        val pairs = try {
            retryCurrentPageRequest(retryEnabled = loopMode && settings.retryFailedTranslation,
                ensureCurrent = ::current, onRetry = { error, timeout ->
                    logVerticalDiag(error, diagId, "imageTranslation recovery delayMs=$timeout")
                    mainScope.launch { showFailure(error) }
                }) { translator.ocrAndTranslate(image, settings) }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            logRepository.error(LogRepository.Category.OCR, getString(R.string.log_msg_ocr_failed_format, engineName),
                failure, elapsedMs = SystemClock.elapsedRealtime() - started)
            showFailure(failure)
            return
        }
        current()
        val blocks = pairs.map { it.first }
        if (!validateLoopTextSource(image, blocks, settings, diagId, geometry)) return
        val normalized = LoopFrameChangePolicy.normalizeOcrText(blocks.map { it.text })
        if (!acceptCaptureText(normalized, fingerprint, trigger, before, settings, diagId)) {
            if (settings.loopTriggerMode != LoopTriggerMode.SETTLED_PAGE) rememberLoopTextSource(image, blocks, settings, diagId)
            return
        }
        if (pairs.isEmpty()) {
            logRepository.info(LogRepository.Category.OCR, getString(R.string.log_msg_ocr_no_result_format, engineName),
                elapsedMs = SystemClock.elapsedRealtime() - started)
            return
        }
        rememberLoopTextSource(image, blocks, settings, diagId)
        val styles = analyzeAdaptiveOverlayStyles(image, blocks, settings, diagId)
        image.recycle()
        current()
        logVerticalTranslatedBlocks(diagId, "endToEnd", pairs)
        val duration = SystemClock.elapsedRealtime() - started
        if (logRepository.verboseEnabled) {
            val results = pairs.mapIndexed { index, (block, text) -> "#${index + 1} ${block.text} → $text" }.joinToString(" | ")
            logRepository.info(LogRepository.Category.OCR, getString(R.string.log_msg_ocr_results_format, pairs.size, engineName, results), elapsedMs = duration)
        }
        renderTranslatedBlocks(pairs, settings, diagId, translationElapsedMs = duration, adaptiveStyles = styles)
    }

    private data class RecognizedCapturePage(
        val recognized: List<TextBlock>,
        val displayBlocks: List<TextBlock>,
        val readingOrder: TextOrientation,
        val presentation: TextOrientation,
        val maskFrame: CaptureMaskFrame?,
    )

    /** The caller owns the screenshot. Local transforms never escape this operation. */
    private suspend fun recognizeCapturePage(image: Bitmap, settings: Settings, diagId: Long): RecognizedCapturePage {
        val requested = settings.captureContentOrientation
        val angle = if (requested.needsRotationEstimate(image.width, image.height))
            orientationCoordinator.classifyPreOcr(image) else null
        val rotation = CaptureContentOrientationPolicy.resolveRotationDegrees(requested, image.width, image.height, angle?.rawAngle ?: 0)
        val upright = CaptureContentOrientationPolicy.rotateForOcr(image, rotation)
        try {
            val manual = settings.manualTextOrientation?.let { OrientationResult(it, 1f, source = "manual") }
            val before = when {
                !settings.textOrientationAutoDetect -> null
                manual != null -> manual
                rotation != 0 -> OrientationResult(TextOrientation.UNKNOWN, 1f, source = "content-normalized")
                else -> angle ?: orientationCoordinator.classifyPreOcr(upright)
            }?.takeUnless { it.orientation == TextOrientation.UNKNOWN && it.source == "heuristic-bitmap-na" }
            val effectiveEngine = settings.ocrEngine
            val preprocess = if (effectiveEngine.needsRawBitmap) settings.preprocess.copy(invert = false, binarize = false)
                else settings.preprocess
            val preprocessed = BitmapPreprocessor.apply(upright, preprocess)
            try {
                // The automatic engine routes by language internally; orientation cannot switch an explicit engine.
                var blocks = ocrEngine.recognize(preprocessed, effectiveEngine, settings)
                var maskFrame = if (supportsShapeAwareBubblePatches(effectiveEngine)) CaptureMaskFrame(image.width, image.height,
                    preprocessed.width, preprocessed.height, rotation, if (preprocess.upscale2x) 2f else 1f) else null
                val refineEmpty = blocks.isEmpty() && shouldRerunLowQualityChinesePaddleOcr(
                    settings.sourceLang, effectiveEngine, settings.textOrientationAutoDetect, manual != null,
                    preprocessed.width, preprocessed.height, 0, 0, 0,
                )
                val orientation = when {
                    !settings.textOrientationAutoDetect || (blocks.isEmpty() && !refineEmpty) -> before
                    manual != null -> manual
                    else -> {
                        val unknown = OrientationResult(TextOrientation.UNKNOWN, 0f, source = "post-ocr")
                        val refined = if (blocks.isEmpty()) unknown.copy(source = "post-ocr-empty")
                            else orientationCoordinator.classifyPostOcr(preprocessed, blocks, before ?: unknown)
                        chooseCaptureOrientation(refined, orientationHintFromLayout(blocks), before)
                    }
                }
                if (orientation != null) {
                    logVerticalOrientation(diagId, "capture", orientation)
                    if (settings.textOrientationAutoDetect) logRepository.info(LogRepository.Category.OCR,
                        "OCR orientation ${orientation.orientation} (${orientation.source}); engine $effectiveEngine")
                    if (shouldRerunForTextLine180(orientation)) {
                        try {
                            blocks = rerunOcrRotated180(preprocessed, effectiveEngine, settings, diagId)
                            maskFrame = maskFrame?.halfTurn()
                        } catch (cancelled: CancellationException) {
                            throw cancelled
                        } catch (failure: Exception) {
                            // The model may already have replaced its mask inputs before throwing.
                            maskFrame = null
                            logVerticalDiag(failure, diagId, "Rotated OCR failed; retained first pass for $effectiveEngine")
                        }
                    }
                }
                val reading = resolveTextBlockReadingOrientation(blocks, orientation?.orientation)
                val ordered = sortTextBlocksForReading(blocks, reading)
                val output = resolveTranslationOutputSettings(settings.translationOutputFollowRecognition,
                    settings.translationOutputLayout, settings.translationOutputDirection)
                val presentation = TranslationOutputOrientationPolicy.resolve(reading, output.followRecognition, output.layout, output.direction)
                val coordinates = if (preprocess.upscale2x) ordered.map { block ->
                    fun half(r: Rect) = Rect(r.left / 2, r.top / 2, r.right / 2, r.bottom / 2)
                    block.copy(boundingBox = half(block.boundingBox), sourceBoxes = block.sourceBoxes.map(::half))
                } else ordered
                val display = CaptureContentOrientationPolicy.mapBlocksToOriginal(coordinates, image.width, image.height, rotation)
                logVerticalDiag(diagId, "OCR engine=$effectiveEngine rotation=$rotation reading=$reading display=$presentation")
                logVerticalBlocks(diagId, "OCR display coordinates", display)
                return RecognizedCapturePage(ordered, display, reading, presentation, maskFrame)
            } finally {
                if (preprocessed !== upright) preprocessed.recycle()
            }
        } finally {
            if (upright !== image) upright.recycle()
        }
    }

    private fun maskFloatingWindowFromCapture(
        source: Bitmap,
        bounds: OverlayCaptureRect,
    ): Bitmap {
        val target = if (source.isMutable) {
            source
        } else {
            source.copy(Bitmap.Config.ARGB_8888, true) ?: return source
        }
        Canvas(target).drawRect(
            bounds.left.toFloat(),
            bounds.top.toFloat(),
            bounds.right.toFloat(),
            bounds.bottom.toFloat(),
            Paint().apply {
                color = Color.WHITE
                style = Paint.Style.FILL
                isAntiAlias = false
            },
        )
        if (target !== source) source.recycle()
        return target
    }

    private fun analyzeAdaptiveOverlayStyles(
        bitmap: Bitmap, blocks: List<TextBlock>, settings: Settings, diagId: Long?,
    ): List<AdaptiveOverlayStyle> {
        if (blocks.isEmpty() || !adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode)) return emptyList()
        val start = SystemClock.elapsedRealtimeNanos()
        val metrics = resources.displayMetrics
        val styles = try {
            AdaptiveOverlayStyleAnalyzer.analyze(bitmap, blocks, metrics.density * resources.configuration.fontScale)
        } catch (failure: Exception) {
            Timber.tag("AdaptiveStyle").w(failure, "Could not sample the overlay background")
            diagId?.let { logVerticalDiag(failure, it, "adaptive style fallback") }
            return emptyList()
        }
        captureTrace {
            val elapsed = (SystemClock.elapsedRealtimeNanos() - start) / 1_000_000.0
            val message = "adaptive style blocks=${blocks.size} fallbacks=${styles.count { it.usedFallback }} elapsedMs=$elapsed"
            if (diagId == null) Timber.tag("AdaptiveStyle").i(message) else logVerticalDiag(diagId, message)
        }
        return styles
    }

    private suspend fun renderTranslatedBlocks(
        items: List<Pair<TextBlock, String>>, settings: Settings, diagId: Long? = null,
        translationElapsedMs: Long? = null, adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
    ) {
        ensureCurrentTranslationBatch(diagId)
        diagId?.let { logVerticalTranslatedBlocks(it, "renderTranslatedBlocks", items) }
        val boxes = DeveloperOcrDebugPolicy.redBoxActive(settings.developerOptionsEnabled, settings.ocrRedBoxModeEnabled)
        val blockLayout = boxes || settings.renderMode == RenderMode.BLOCKS
        val output = resolveTranslationOutputSettings(settings.translationOutputFollowRecognition,
            settings.translationOutputLayout, settings.translationOutputDirection)
        val direction = if (blockLayout) TranslationOutputOrientationPolicy.resolve(
            resolveTextBlockReadingOrientation(items.map { it.first }), output.followRecognition, output.layout, output.direction,
        ) else null
        val floating = if (blockLayout) emptyList() else items.map { (block, translated) -> block.text to translated }
        withContext(Dispatchers.Main.immediate) {
            ensureCurrentTranslationBatch(diagId)
            if (direction != null) overlay?.showBlocks(items, direction, diagnosticId = diagId,
                adaptiveStyles = if (boxes) emptyList() else adaptiveStyles, followBlockOrientations = output.followRecognition)
            else overlay?.showFullScreen(floating)
            markLoopResultVisible(diagId)
        }
        for ((block, translated) in items) {
            logRepository.pair(LogRepository.Category.TRANSLATE, block.text, translated, elapsedMs = translationElapsedMs)
        }
    }

    private data class PageTranslationPlan(
        val units: List<PageTranslationUnit>,
        val contextualSettings: Settings,
        val reusedTranslationsByIndex: Map<Int, String>,
        val useBatch: Boolean,
        val presentation: RenderMode,
        val historySession: DialogueHistorySession,
    )

    private fun preparePageTranslationPlan(
        blocks: List<TextBlock>, settings: Settings, presentation: RenderMode, diagId: Long?,
    ): PageTranslationPlan {
        val units = planPageTranslationUnits(blocks = blocks, presentation = presentation,
            mergeAdjacentBlocks = settings.mergeAdjacentBlocks, mergeStrength = settings.mergeStrength)
        val history = if (presentation == RenderMode.BLOCKS) dialogueHistorySession else floatingDialogueHistorySession
        val key = DialogueTranslationContextPolicy.contextKey(settings)
        val previous = PageTranslationPresentationTextPolicy.normalizeHistory(presentation, history.historyFor(key))
        val mode = DialogueTranslationContextPolicy.effectiveMode(settings)
        val route = translator as? RoutingTranslator
        val structured = StructuredContextBatchSelectionPolicy.shouldUse(mode, units.size,
            route?.supportsStructuredContextBatchFor(settings) ?: translator.supportsStructuredContextBatch,
            forceSingleVisualBatch = settings.runtimeTranslationVisualContext != null)
        val reuse = ContinuousTranslationReusePolicy.plan(mode, units, previous)
        val mergeAllFloating = PageTranslationGroupingPolicy.shouldMergeAll(presentation, settings.mergeAdjacentBlocks, settings.mergeStrength)
        val request = DialogueTranslationContextPolicy.contextualize(settings = settings,
            currentSources = units.map(PageTranslationUnit::sourceText), historySession = history,
            availableHistory = previous, singleMergedFloating = mergeAllFloating)
        val useBatch = structured || (route?.prefersBatchFor(settings) ?: translator.prefersBatch)
        captureTrace {
            if (diagId != null) {
                logVerticalDiag(diagId, "pageTranslation plan presentation=$presentation engine=${settings.translatorEngine} " +
                    "context=$mode batch=$useBatch structured=$structured visual=${settings.runtimeTranslationVisualContext != null} " +
                    "blocks=${blocks.size} units=${units.size} reused=${reuse.size} single=$mergeAllFloating")
                units.forEachIndexed { index, unit ->
                    logVerticalDiag(diagId, "pageContextUnit#${index + 1} blocks=${unit.blockIndexes} src=${unit.sourceText.toDiagText()}")
                }
            }
        }
        return PageTranslationPlan(units, request, reuse, useBatch, presentation, history)
    }

    private suspend fun lookupFloatingEnglishWord(word: String): FloatingWordLookupOutcome {
        val settings = settingsRepository.get()
        return if (settings.dictionaryTapLookupEnabled) floatingWordLookupCoordinator.execute(word, settings)
        else FloatingWordLookupOutcome(word, null, null, null)
    }

    /** Created and used on the Android main thread. A recycled card can host a different request. */
    private fun captureWordCard(): TranslationCardOverlay =
        translationCard ?: TranslationCardOverlay(this) {
            shownWordCard.close()
            translationCardWordLookupJob?.cancel()
            ttsEngine.stop()
            if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this)) floatingButton?.hide()
        }.also { translationCard = it }

    private fun showFloatingEnglishWordDetails(outcome: FloatingWordLookupOutcome) {
        val revision = MainCaptureUiVisibility.snapshot().revision
        if (!canShowCapturePanel(revision)) return
        floatingWordDetailsJob?.cancel()
        val requestId = ++floatingWordDetailsRequestId
        floatingWordDetailsJob = mainScope.launch {
            val stored = settingsRepository.get()
            if (!stored.dictionaryTapLookupEnabled || requestId != floatingWordDetailsRequestId || !canShowCapturePanel(revision)) return@launch
            val settings = stored.forFloatingEnglishWordLookup()
            val id = captureSequence.incrementAndGet()
            val failureLabel = getString(R.string.floating_word_lookup_failed)
            val emptyLabel = getString(R.string.floating_word_lookup_not_found)
            val loadingContent = floatingWordDetailsContent(completed = false, wordResult = null, failed = false,
                failedLabel = failureLabel, notFoundLabel = emptyLabel)
            fun speech(role: String, options: Settings = settings) = wordSelectTtsAction(options, id,
                "floating_word_$role", "floating-word:$id:$role")
            translationBlockCopyOverlay?.dismiss()
            val card = captureWordCard()
            card.show(sourceText = outcome.word, translation = loadingContent.translation,
                wordResult = loadingContent.wordResult, settings = settings, loading = loadingContent.loading,
                onSpeakSource = speech("source", settings.copy(targetLang = "en")),
                onSpeakTranslation = speech("translation"), onSpeakDictionary = speech("dictionary"),
                onCorrectTranslation = { src, dst -> showTranslationCorrection(TranslationCorrectionRequest(src, dst)) },
                onEnglishWordTapped = { word, anchor -> lookupEnglishWordInTranslationCard(card, word, anchor, settings) })
            shownWordCard.show(id)
            val fullOutcome = try {
                withContext(Dispatchers.Default) { floatingWordLookupCoordinator.executeFull(outcome.word, settings) }
            } catch (cancellation: CancellationException) {
                throw cancellation
            } catch (error: Exception) {
                FloatingWordLookupOutcome(outcome.word, null, null, error)
            }
            if (requestId != floatingWordDetailsRequestId || !canShowCapturePanel(revision) || !shownWordCard.accepts(id)) return@launch
            fullOutcome.error?.let { Timber.w(it, "Dictionary details lookup failed") }
            val finalContent = floatingWordDetailsContent(completed = true, wordResult = fullOutcome.wordResult,
                failed = fullOutcome.error != null, failedLabel = failureLabel, notFoundLabel = emptyLabel)
            card.updateWordDetailsForSource(outcome.word, finalContent)
        }
    }

    private fun lookupEnglishWordInTranslationCard(card: TranslationCardOverlay, word: String, anchorInWindow: Rect, settings: Settings) {
        val owner = shownWordCard.current ?: return
        val revision = MainCaptureUiVisibility.snapshot().revision
        if (!settings.dictionaryTapLookupEnabled || !canShowCapturePanel(revision)) return
        translationCardWordLookupJob?.cancel()
        val requestId = ++translationCardWordLookupId
        val anchor = Rect(anchorInWindow)
        fun show(outcome: FloatingWordLookupOutcome, loading: Boolean) {
            val content = floatingWordPreviewContent(word = word, translation = outcome.translation, wordResult = outcome.wordResult,
                loading = loading, failed = outcome.error != null, loadingLabel = getString(R.string.word_card_loading),
                failedLabel = getString(R.string.floating_word_lookup_failed), notFoundLabel = getString(R.string.floating_word_lookup_not_found))
            val speech = if (loading) null else wordSelectTtsAction(settings.copy(sourceLang = "en", targetLang = "en"), owner,
                "translation_card_word", "translation-card-word:$requestId")
            card.showEnglishWordPreview(anchor, content, settings, onSpeak = speech?.let { { it.onToggle(word) } },
                onOpenDetails = outcome.takeIf(FloatingWordLookupOutcome::hasDetails)?.let { { showFloatingEnglishWordDetails(it) } })
        }
        show(FloatingWordLookupOutcome(word, null, null, null), true)
        translationCardWordLookupJob = mainScope.launch {
            val result = withContext(Dispatchers.Default) { floatingWordLookupCoordinator.execute(word, settings) }
            if (requestId == translationCardWordLookupId && canShowCapturePanel(revision) && shownWordCard.accepts(owner) && card.isShown()) {
                show(result, false)
            }
        }
    }

    private suspend fun prepareVisualTranslationSettings(
        bitmap: Bitmap, blocks: List<TextBlock>, settings: Settings, diagId: Long?,
        presentation: RenderMode = settings.renderMode, combineIntoSingleOutput: Boolean? = null, origin: String,
    ): Settings {
        if (!TranslationVisualContextPolicy.shouldPrepare(settings, presentation)) {
            return if (settings.runtimeTranslationVisualContext == null) settings else settings.copy(runtimeTranslationVisualContext = null)
        }
        val combined = combineIntoSingleOutput ?: PageTranslationGroupingPolicy.shouldMergeAll(
            presentation, settings.mergeAdjacentBlocks, settings.mergeStrength)
        val ready = withContext(Dispatchers.Default) {
            TranslationVisualContextPreparer.prepare(bitmap, blocks, settings, presentation, combined, origin, translationVisualDebugStore)
        }
        captureTrace {
            if (diagId != null) {
                val image = ready.context
                if (image == null) logVerticalDiag(diagId, "visual translation unavailable; using recognized text")
                else logVerticalDiag(diagId, "visual translation ${image.width}x${image.height} mime=${image.mimeType} " +
                    "bytes=${image.byteCount} sha256=${image.sha256} items=${image.items.size} combined=$combined " +
                    "promptVersion=${image.promptVersion} debugPath=${ready.debugArtifact?.absolutePath ?: "none"}")
            }
        }
        return ready.settings
    }

    private suspend fun renderBlocks(
        blocks: List<TextBlock>, settings: Settings, orientation: TextOrientation = TextOrientation.HORIZONTAL_LTR,
        diagId: Long? = null, adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
        delayedMaskRenderSession: DelayedMaskRenderSession? = null,
    ) {
        val output = resolveTranslationOutputSettings(settings.translationOutputFollowRecognition,
            settings.translationOutputLayout, settings.translationOutputDirection)
        val prepared = prepareDelayedMaskBeforeTranslation(delayedMaskRenderSession?.batch, diagId)
        val preparedDisplayPatches = prepared?.let { requireNotNull(delayedMaskRenderSession).mapPatchesToDisplay(it.backgroundPatches) }
        val showRecognizedSource = prepared != null
        val waiting = blocks.map { block -> block to if (showRecognizedSource) block.text else "…" }
        withContext(Dispatchers.Main) {
            ensureCurrentTranslationBatch(diagId)
            overlay?.showBlocks(waiting, orientation, diagnosticId = diagId, adaptiveStyles = adaptiveStyles,
                followBlockOrientations = output.followRecognition, pixelMaskPatchPipelineEnabled = delayedMaskRenderSession != null,
                recognizedSourcePending = showRecognizedSource)
            if (prepared != null) overlay?.showShapeAwareBubblePatches(patches = requireNotNull(preparedDisplayPatches),
                fallbackBlockIndices = prepared.blockIndices, diagnosticId = diagId)
        }
        val pagePlan = preparePageTranslationPlan(blocks, settings, RenderMode.BLOCKS, diagId)
        // No mask is requested in ordinary OCR. Keep per-row repair data only when a repair batch owns it.
        val maskText = delayedMaskRenderSession?.let { java.util.concurrent.ConcurrentHashMap<Int, String>() }
        launchPageTranslationExecution(pagePlan, diagId,
            render = { unit, text, phase -> withContext(Dispatchers.Main) {
                updateTranslationUnit(unit, text, phase, translationBatchId = diagId)
            } },
            onAccepted = { unit, text -> maskText?.set(unit.blockIndex, text) },
            onFinished = { completed ->
                if (delayedMaskRenderSession != null && maskText != null) {
                    val direction = TranslationOutputOrientationPolicy.resolve(orientation, output.followRecognition, output.layout, output.direction)
                    finishDelayedMaskDebug(delayedMaskRenderSession, prepared, maskText.keys, maskText,
                        direction, output.followRecognition, completed, diagId)
                }
            },
        )
    }

    private suspend fun launchPageTranslationExecution(
        pagePlan: PageTranslationPlan,
        diagId: Long?,
        prepare: suspend (List<String>) -> Unit = {},
        render: suspend (PageTranslationUnit, String, AdaptiveTextLayoutPhase) -> Unit,
        onAccepted: (PageTranslationUnit, String) -> Unit = { _, _ -> },
        onFinished: suspend (Boolean) -> Unit = {},
    ) {
        val units = pagePlan.units
        val settings = pagePlan.contextualSettings
        fun output(text: String) = PageTranslationPresentationTextPolicy.normalize(pagePlan.presentation, text)
        launchTranslationBatch(diagId) {
            val owner = beginLoopTranslation(diagId)
            var completed = false
            try {
                prepare(units.map(PageTranslationUnit::sourceText))
                val restored = buildMap<Int, String> {
                    for ((index, cached) in pagePlan.reusedTranslationsByIndex) {
                        val unit = units.getOrNull(index) ?: continue
                        val text = output(cached).takeIf(String::isNotBlank) ?: continue
                        ensureCurrentTranslationBatch(diagId)
                        render(unit, text, AdaptiveTextLayoutPhase.FINAL)
                        put(index, text)
                        onAccepted(unit, text)
                    }
                }
                val final = recoverPageTranslations(units.size, restored, loopMode && settings.retryFailedTranslation,
                    ensureCurrent = { ensureCurrentTranslationBatch(diagId) },
                    onRetry = { missing, wait ->
                        diagId?.let { logVerticalDiag(it, "pageTranslation recovery pending=$missing delayMs=$wait") }
                    },
                ) { indexes, accept ->
                    val requested = indexes.map(units::get)
                    val attempt = settingsForPendingPageUnits(settings, requested)
                    fun accepted(position: Int, text: String) {
                        if (text.isBlank()) return
                        val index = indexes[position]
                        accept(index, text)
                        onAccepted(units[index], text)
                    }
                    if (pagePlan.useBatch) {
                        batchTranslatePage(requested, attempt, diagId,
                            render = { position, unit, raw, failed, _, _ ->
                                val text = output(raw)
                                render(unit, text, AdaptiveTextLayoutPhase.FINAL)
                                if (!failed) accepted(position, text)
                            },
                            publishFailure = { missing, error ->
                                val text = output("[!] " + error.message.orEmpty())
                                for (position in missing) {
                                    ensureCurrentTranslationBatch(diagId)
                                    render(requested[position], text, AdaptiveTextLayoutPhase.FINAL)
                                }
                            },
                        )
                    } else {
                        translatePageIndividually(requested, attempt, diagId,
                            render = { _, unit, raw, phase -> render(unit, output(raw), phase) },
                            accepted = { position, text -> accepted(position, output(text)) },
                        )
                    }
                }
                ensureCurrentTranslationBatch(diagId)
                commitDialogueHistoryIfComplete(settings, units, final, pagePlan.historySession, diagId)
                completed = true
            } finally {
                try {
                    onFinished(completed)
                } finally {
                    finishLoopTranslation(owner)
                }
            }
        }
    }

    private fun commitDialogueHistoryIfComplete(
        settings: Settings,
        units: List<PageTranslationUnit>,
        translationsByIndex: Map<Int, String>,
        historySession: DialogueHistorySession,
        diagId: Long?,
    ) {
        if (!DialogueTranslationContextPolicy.shouldCommitHistory(
                settings = settings,
                expectedCount = units.size,
                translationsByIndex = translationsByIndex,
            )
        ) return
        val committed = historySession.commitUnits(
            contextKey = DialogueTranslationContextPolicy.contextKey(settings),
            units = units,
            translationsByIndex = translationsByIndex,
        )
        val translatedCount = translationsByIndex.count { (index, text) ->
            index in units.indices && text.isNotBlank()
        }
        diagId?.let {
            logVerticalDiag(
                it,
                "dialogueContext historyCommitted=$committed items=${units.size} " +
                    "translated=$translatedCount " +
                    "failed=${(units.size - translatedCount).coerceAtLeast(0)}"
            )
        }
    }

    private suspend fun translatePageIndividually(
        translationUnits: List<PageTranslationUnit>, settings: Settings, diagId: Long?,
        render: suspend (Int, PageTranslationUnit, String, AdaptiveTextLayoutPhase) -> Unit,
        accepted: (Int, String) -> Unit,
    ) {
        runCaptureRows(translationUnits.size) { index ->
            val unit = translationUnits[index]
            var final: String? = null
            val ok = translateOne(unit.sourceText, settings, diagId, index) { text, phase ->
                render(index, unit, text, phase)
                if (phase == AdaptiveTextLayoutPhase.FINAL) final = text
            }
            if (ok) final?.let { accepted(index, it) }
        }
    }

    private suspend fun prepareDelayedMaskBeforeTranslation(
        batch: MangaDelayedMaskDebugSessionManager.Batch?, diagId: Long?,
    ): MangaDelayedMaskDebugSessionManager.Prepared? {
        if (batch == null) return null
        val started = SystemClock.elapsedRealtime()
        return try {
            mangaOcrEngine.prepareDelayedMaskDebugBatch(batch, blockIndices = (0 until batch.blockCount).toSet()).also { ready ->
                captureTrace {
                    val details = "background prepared blocks=${ready.blockIndices.size}/${batch.blockCount} " +
                        "accepted=${ready.result.acceptedBlockCount} patches=${ready.modelBackgroundPatches.size}/${ready.textBackgroundPatches.size} " +
                        "repairMs=${ready.repairDurationMs}/${ready.textRepairDurationMs} totalMs=${SystemClock.elapsedRealtime() - started}"
                    if (diagId == null) Timber.i(details) else logVerticalDiag(diagId, details)
                }
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Could not prepare OCR background")
            null
        }
    }

    private suspend fun finishDelayedMaskDebug(
        session: DelayedMaskRenderSession?,
        prepared: MangaDelayedMaskDebugSessionManager.Prepared?,
        successfulBlockIndices: Set<Int>,
        translatedBlockTexts: Map<Int, String>,
        outputOrientation: TextOrientation, followBlockOrientations: Boolean,
        completed: Boolean, diagId: Long?,
    ) {
        if (session == null) return
        val fallback = prepared?.blockIndices ?: successfulBlockIndices
        suspend fun publish(patches: List<ShapeAwareBubblePatch>): Int {
            if (!translationBatchGate.accepts(diagId) || !captureGeometry.acceptsBatch(diagId)) return 0
            val mapped = session.mapPatchesToDisplay(patches)
            return withContext(Dispatchers.Main.immediate) {
                if (!translationBatchGate.accepts(diagId) || !captureGeometry.acceptsBatch(diagId)) return@withContext 0
                overlay?.showShapeAwareBubblePatches(mapped, fallback, diagId) ?: 0
            }
        }
        if (!completed) {
            if (prepared != null) {
                diagId?.let { logVerticalDiag(it, "prepared background retained with OCR source after translation cancellation") }
            } else {
                withContext(NonCancellable) { publish(emptyList()) }
            }
            return
        }
        val result = try {
            if (prepared == null) mangaOcrEngine.finishDelayedMaskDebugBatch(session.batch, successfulBlockIndices,
                translatedBlockTexts, outputOrientation, followBlockOrientations, ::publish)
            else mangaOcrEngine.finishPreparedDelayedMaskDebugBatch(prepared, successfulBlockIndices,
                translatedBlockTexts, outputOrientation, followBlockOrientations, ::publish)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            Timber.w(failure, "Background repair failed")
            publish(emptyList())
            return
        }
        captureTrace { traceMaskRepair(result, session.batch.blockCount, diagId) }
    }

    /** Retain model, block, pixel, colour and timing diagnostics without formatting raster buffers. */
    private fun traceMaskRepair(dump: MangaDelayedMaskDebugSessionManager.Dump, expected: Int, id: Long?) {
        fun record(row: String) = if (id == null) Timber.i(row) else logVerticalDiag(id, row)
        with(dump) {
            record("background translated=$translatedBlockCount/$expected accepted=${result.acceptedBlockCount} " +
                "fallback=${result.fallbackBlockCount} shapeMs=$shapeLayoutDurationMs repairMs=$repairDurationMs " +
                "textMaskUs=$textMaskDurationUs textRepairMs=$textRepairDurationMs coreUs=$textRepairCoreDurationUs " +
                "patches=${shapeAwarePatches.size}/${modelBackgroundPatches.size}/${textBackgroundPatches.size}/$displayedPatchCount")
            with(localRepairResult) {
                record("background regions count=$cropCount pixels=$totalWorkingPixels largest=$maximumCropPixels ratio=$workingPixelRatio")
                crops.forEach { record("background crop $it") }
            }
            with(repairResult) {
                val reasons = decisions.asSequence().filterNot { it.accepted }.groupingBy { it.reason }.eachCount()
                record("background components=$acceptedComponentCount/${decisions.size} flat=$dominantFillComponentCount repaired=$repairedPixelCount rejected=$reasons")
            }
            result.decisions.forEach { record("background mask $it") }
            textMaskResult.decisions.forEach { record("background text mask $it") }
            shapeLayoutDecisions.forEach { record("background shape $it") }
            with(textRepairResult) {
                record("background text blocks=${blocks.size} repaired=$fullyRepairedBlockCount published=$publishableBlockCount " +
                    "displayable=$displayableBlockCount pixels=$repairedPixelCount residual=$residualPixelCount " +
                    "residualRepairs=$residualRepairBlockCount/$residualRepairPixelCount working=$totalWorkingPixels timing=${timing.toLogString()}")
                blocks.forEach { b ->
                    record("background text block=${b.blockIndex} components=${b.acceptedComponentCount}/${b.componentCount} " +
                        "repaired=${b.repairedPixels} residual=${b.initialResidualPixels}/${b.residualRepairPasses}/${b.residualRepairPixels}/${b.residualPixels} " +
                        "erase=${b.repairedRequiredErasePixels}/${b.requiredErasePixels} solid=${b.coverage.solidExpansionPx}/${b.coverage.repairPixelCount} " +
                        "foreground=${b.regionForegroundAddedPixels}/${b.regionForegroundReason} semantic=${b.repairedSemanticPixels}/${b.completion.semanticPixels} " +
                        "completion=${b.completion.strategy}/${b.completion.reliable}/${b.completion.boundarySamples}/${b.completion.boundaryInlierFraction}/${b.completion.boundaryColorSpread} " +
                        "published=${b.publishable} displayable=${b.displayable} complete=${b.fullyRepaired}")
                    b.decisions.forEach { part ->
                        record("background component=${part.componentIndex} mode=${part.mode} reference=${part.referenceColor?.toUInt()?.toString(16)} " +
                            "boundary=${part.boundaryLuminanceMin}..${part.boundaryLuminanceMax} output=${part.outputLuminanceMin}..${part.outputLuminanceMax}")
                    }
                }
                LocalTextBackgroundRepairer.rejectionDiagnostics(this).forEach { record("background rejected $it") }
            }
        }
    }

    private suspend fun batchTranslatePage(
        translationUnits: List<PageTranslationUnit>, settings: Settings, diagId: Long? = null,
        prepare: suspend (List<String>) -> Unit = {},
        render: suspend (Int, PageTranslationUnit, String, Boolean, Long, String) -> Unit,
        publishFailure: suspend (List<Int>, Throwable) -> Unit,
    ) {
        val sources = translationUnits.map { it.sourceText }
        prepare(sources)
        ensureCurrentTranslationBatch(diagId)
        val started = SystemClock.elapsedRealtime()
        val failureMessage = getString(R.string.log_msg_translate_failed_format, settings.translatorEngine.name)
        val completed = deliverCaptureBatch(sources.size,
            request = { onRow -> withContext(Dispatchers.IO) { translator.translateBatchIncremental(sources, settings, onRow) } },
            deliver = { row, source ->
                ensureCurrentTranslationBatch(diagId)
                val unit = translationUnits[row.index]
                val output = resolveTranslationOutput(row.text, unit.sourceText, settings, diagId, "pageBatch#${row.index+1}")
                ensureCurrentTranslationBatch(diagId)
                val elapsed = TranslationLogElapsedPolicy.resolve(settings.developerOptionsEnabled,
                    settings.batchCumulativeCompletionTimeEnabled, row.elapsedMs, SystemClock.elapsedRealtime() - started)
                render(row.index, unit, output.text, output.failed, elapsed, source)
                ensureCurrentTranslationBatch(diagId)
                if (output.failed) logRepository.warn(LogRepository.Category.TRANSLATE, failureMessage, elapsedMs = elapsed)
                else logRepository.pair(LogRepository.Category.TRANSLATE, unit.sourceText, output.text, elapsedMs = elapsed)
            },
            failed = { missing, error ->
                ensureCurrentTranslationBatch(diagId)
                logRepository.error(LogRepository.Category.TRANSLATE, failureMessage, error, elapsedMs = SystemClock.elapsedRealtime() - started)
                publishFailure(missing, error)
            },
        )
        if (completed) performanceDiagnostics.observe(RuntimePerformanceStage.TRANSLATION,
            RuntimePerformanceKeyPolicy.text("${settings.translatorEngine.name}/${settings.translationContextMode.name}/batch",
                sources.size, sources.sumOf { it.length }), SystemClock.elapsedRealtime() - started)
    }

    private fun updateTranslationUnit(
        unit: PageTranslationUnit,
        translatedText: String,
        phase: AdaptiveTextLayoutPhase,
        translationBatchId: Long?,
    ) {
        if (!(translationBatchGate.accepts(translationBatchId) && captureGeometry.acceptsBatch(translationBatchId))) return
        pageTranslationRowUpdates(
            translatedText = translatedText,
            unit = unit,
        ).forEach { update ->
            overlay?.updateBlockText(update.blockIndex, update.text, phase)
        }
    }

    private suspend fun renderFloatingWindow(blocks: List<TextBlock>, settings: Settings, diagId: Long? = null) {
        val page = preparePageTranslationPlan(blocks, settings, RenderMode.FLOATING_WINDOW, diagId)
        launchPageTranslationExecution(page, diagId,
            prepare = { sourceTexts -> withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                overlay?.prepareFloatingWindow(sourceTexts)
            } },
            render = { unit, text, phase ->
                val changes = pageTranslationRowUpdates(text, unit)
                withContext(Dispatchers.Main) {
                    ensureCurrentTranslationBatch(diagId)
                    for (update in changes) overlay?.updateFloatingWindowText(update.blockIndex, update.text, phase)
                }
            },
        )
    }

    private suspend fun translateOne(
        text: String, settings: Settings, diagId: Long? = null, blockIndex: Int? = null,
        onUpdate: suspend (String, AdaptiveTextLayoutPhase) -> Unit,
    ): Boolean {
        ensureCurrentTranslationBatch(diagId)
        val started = SystemClock.elapsedRealtime()
        val category = LogRepository.Category.TRANSLATE
        val name = settings.translatorEngine.name
        val failedText = getString(R.string.log_msg_translate_failed_format, name)
        val label = blockIndex.toDiagBlockLabel()
        try {
            val initial = readCaptureTranslation(settings.streamingTranslate, { translator.translate(text, settings) },
                { translator.translateStream(text, settings) }) {
                ensureCurrentTranslationBatch(diagId)
                onUpdate(it, AdaptiveTextLayoutPhase.STREAMING)
            }
            ensureCurrentTranslationBatch(diagId)
            val failure = initial.failure
            if (failure != null) {
                val retry = TranslationOutputPolicy.shouldRetryInCaller(settings.retryFailedTranslation,
                    translator.handlesTranslationFailureRetry(settings))
                if (settings.streamingTranslate) {
                    logRepository.error(category, getString(R.string.log_msg_stream_translate_failed_format, name),
                        failure, elapsedMs = SystemClock.elapsedRealtime() - started)
                    if (!retry) {
                        onUpdate("[!] " + failure.message.orEmpty(), AdaptiveTextLayoutPhase.FINAL)
                        return false
                    }
                } else if (!retry) throw failure
            }
            val display = resolveTranslationOutput(initial.output, text, settings, diagId, label)
            ensureCurrentTranslationBatch(diagId)
            onUpdate(display.text, AdaptiveTextLayoutPhase.FINAL)
            ensureCurrentTranslationBatch(diagId)
            val elapsed = SystemClock.elapsedRealtime() - started
            if (display.failed) logRepository.warn(category, failedText, elapsedMs = elapsed)
            else logRepository.pair(LogRepository.Category.TRANSLATE, text, display.text, elapsedMs = elapsed)
            return !display.failed
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            ensureCurrentTranslationBatch(diagId)
            val explained = failure is TranslationException
            onUpdate(if (explained) "[!] " + failure.message.orEmpty() else "[!]", AdaptiveTextLayoutPhase.FINAL)
            val message = if (explained) failedText else getString(R.string.log_msg_translate_exception_format, name)
            logRepository.error(category, message, failure, elapsedMs = SystemClock.elapsedRealtime() - started)
            diagId?.let { logVerticalDiag(failure, it, "translation failed $label") }
            return false
        }
    }

    private suspend fun resolveTranslationOutput(
        initialOutput: String?, source: String, settings: Settings, diagId: Long?, label: String,
    ): TranslationOutputDecision {
        val fallback = "[!] " + getString(R.string.process_text_translate_failed)
        ensureCurrentTranslationBatch(diagId)
        val canRetry = TranslationOutputPolicy.shouldRetryInCaller(settings.retryFailedTranslation,
            translator.handlesTranslationFailureRetry(settings))
        if (TranslationOutputPolicy.action(initialOutput, canRetry, 0) != TranslationRetryAction.RETRY) {
            return TranslationOutputPolicy.resolve(initialOutput, fallback)
        }
        val second = try {
            withContext(Dispatchers.IO) { translator.translate(source, settings) }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (failure: Exception) {
            diagId?.let { logVerticalDiag(failure, it, "translation retry failed $label") }
            logRepository.error(LogRepository.Category.TRANSLATE,
                getString(R.string.log_msg_translate_failed_format, settings.translatorEngine.name), failure)
            null
        }
        ensureCurrentTranslationBatch(diagId)
        return TranslationOutputPolicy.resolve(second, fallback)
    }

    private data class DisplayGeometrySnapshot(val overlayWidth: Int, val overlayHeight: Int, val info: String) {
        fun toDiagString() = "physicalOverlay=${overlayWidth}x$overlayHeight $info"
    }

    private fun currentDisplayGeometry(): DisplayGeometrySnapshot {
        val size = physicalDisplaySize(this)
        val wm = getSystemService(WindowManager::class.java)
        val metrics = resources.displayMetrics
        val bounds = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                "currentBounds=${wm.currentWindowMetrics.bounds.toDiagString()} maximumBounds=${wm.maximumWindowMetrics.bounds.toDiagString()}"
            } catch (failure: RuntimeException) {
                "bounds=unavailable(${failure.javaClass.simpleName})"
            }
        } else "bounds=legacy"
        val configuration = resources.configuration
        return DisplayGeometrySnapshot(size.width, size.height, listOf(
            "resources=${metrics.widthPixels}x${metrics.heightPixels}", bounds,
            "rotation=${currentDisplayRotation(wm).toDiagRotation()}", "config=${configuration.orientation.toDiagOrientation()}",
            "densityDpi=${configuration.densityDpi}",
        ).joinToString(" "))
    }

    @Suppress("DEPRECATION")
    private fun currentDisplayRotation(wm: WindowManager): Int = wm.defaultDisplay.rotation

    private fun projectionDiagnosticSummary(): String = when (val active = screenshotter) {
        is MediaProjectionScreenshotter -> active.diagnosticSummary()
        null -> "type=none ready=false"
        else -> "type=${active.javaClass.simpleName} ready=${active.isReady}"
    }

    private fun resizeProjectionForCurrentDisplay(reason: String) {
        val active = screenshotter as? MediaProjectionScreenshotter ?: return
        val display = physicalDisplaySize(this)
        active.resizeProjection(display.width, display.height, reason)
    }

    private fun logCaptureGeometry(diagId: Long, stage: String, bitmap: Bitmap) = captureTrace {
        val display = currentDisplayGeometry()
        val size = diagnoseCaptureGeometry(bitmap.width, bitmap.height, display.overlayWidth, display.overlayHeight)
        val line = "capture#$diagId coordinateSpace stage=$stage ${size.toDiagString()} display=${display.toDiagString()} " +
            "projection=${projectionDiagnosticSummary()}"
        if (size.relation == CaptureCoordinateRelation.MATCH) VerticalDiagnosticLog.i(line)
        else VerticalDiagnosticLog.w("$line COORDINATE_SPACE_WARNING")
    }

    private fun logVerticalDiag(diagId: Long, message: String) {
        VerticalDiagnosticLog.i("capture#$diagId $message")
    }

    private fun logVerticalDiag(t: Throwable, diagId: Long, message: String) {
        VerticalDiagnosticLog.w(t, "capture#$diagId $message")
    }

    private fun wordSelectTtsAction(
        settings: Settings, diagId: Long, role: String, playbackId: String,
        sourceEvidence: (() -> List<dev.clickn.translate.tts.TtsLanguageEvidence>)? = null,
    ): TtsPlaybackAction? {
        if (!settings.ttsEnabled) return null
        fun play(text: String, toggle: Boolean) {
            mainScope.launch {
                if (!captureStopRequested) speakWordSelectText(text, settings, diagId, role, playbackId, toggle, sourceEvidence?.invoke())
            }
        }
        return TtsPlaybackAction(playbackId, ttsEngine.playbackState,
            onToggle = { play(it, true) }, onStart = { play(it, false) })
    }

    private suspend fun speakWordSelectText(
        text: String, settings: Settings, diagId: Long, role: String, playbackId: String,
        toggle: Boolean, sourceEvidence: List<dev.clickn.translate.tts.TtsLanguageEvidence>? = null,
    ) {
        try {
            when {
                sourceEvidence == null && toggle -> ttsEngine.toggle(text, settings, playbackId)
                sourceEvidence == null -> ttsEngine.speak(text, settings, playbackId)
                toggle -> ttsEngine.toggleSource(text, settings, playbackId, sourceEvidence)
                else -> ttsEngine.speakSource(text, settings, playbackId, sourceEvidence)
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            logVerticalDiag(error, diagId, "voice playback failed role=$role")
            logRepository.warn(LogRepository.Category.TRANSLATE, ttsFailureMessage(error))
            overlay?.showErrorHint(ttsFailureMessage(error), durationMs = 6000L)
        }
    }

    private fun traceBitmap(id: Long, label: String, image: Bitmap) {
        val stats = sampleBitmapFrameStats(image)
        logVerticalDiag(id, "$label size=${image.width}x${image.height} ${stats.toDiagString()}")
        logBlankLikeFrame(id, label, stats)
    }

    private fun logBlankLikeFrame(diagId: Long, label: String, stats: BitmapFrameStats) {
        if (!stats.blankLike) return
        logVerticalDiag(
            diagId,
            "$label blank-like frame; MediaProjection may be seeing a protected or empty surface"
        )
    }

    private fun logVerticalSettings(diagId: Long, settings: Settings, screenW: Int, screenH: Int) = captureTrace {
        val poll = LoopRuntimePolicy.pollingIntervalMs(settings.captureLoopIntervalMs, settings.loopTriggerMode,
            screenshotter?.minimumLoopObservationIntervalMs ?: 0L)
        with(settings) {
            logVerticalDiag(diagId, listOf(
                "settings screen=${screenW}x$screenH region=${captureRegion.toDiagString()}",
                "source=$sourceLang target=$targetLang ocr=$ocrEngine translator=$translatorEngine paddleVersion=$paddleModelVersion",
                "baiduEndpoint=$baiduOcrEndpoint baiduLanguage=$baiduOcrLanguage",
                "dbnet=prob:$dbnetProbThresh,box:$dbnetBoxScoreThresh,unclip:$dbnetUnclipRatio",
                "render=$renderMode streaming=$streamingTranslate retryFailedTranslation=$retryFailedTranslation",
                "loopTrigger=$loopTriggerMode loopIntervalMs=$captureLoopIntervalMs loopPollMs=$poll loopStableMs=$loopTextStableDurationMs",
                "loopSkipSimilar=$loopSkipSimilarFrames loopSimilarity=$loopFrameSimilarityThreshold",
                "loopTextRegion=$loopTextRegionMode loopTranslateRegionOnly=$loopTranslateRegionOnly",
                "autoOrient=$textOrientationAutoDetect manualOrient=$manualTextOrientation preprocess=${preprocess.toDiagString()}",
                "merge=$mergeAdjacentBlocks/$mergeStrength overlayPlacement=$overlayPlacement overlayTextSizeSp=$overlayTextSizeSp",
                "allowWrap=$overlayAllowWrap avoidCollision=$overlayAvoidCollision",
            ).joinToString(" "))
        }
    }

    private fun logVerticalOrientation(diagId: Long, stage: String, result: OrientationResult) = captureTrace {
        logVerticalDiag(diagId, "orientation-$stage orientation=${result.orientation} raw=${result.rawAngle} " +
            "conf=${result.confidence.toDiagFloat()} source=${result.source}")
    }

    private fun logVerticalBlocks(diagId: Long, label: String, blocks: List<TextBlock>) = captureTrace {
        logVerticalDiag(diagId, "$label count=${blocks.size}")
        blocks.forEachIndexed { index, block ->
            val box = block.boundingBox
            logVerticalDiag(diagId, "$label #${index + 1} box=${box.toDiagString()} size=${box.width()}x${box.height()} " +
                "lang=${block.recognizedLanguage} conf=${block.confidence.toDiagFloat()} layout=${block.layoutOrientation} ${block.text.toDiagText()}")
        }
    }

    private fun logVerticalTranslatedBlocks(diagId: Long, label: String, items: List<Pair<TextBlock, String>>) = captureTrace {
        logVerticalDiag(diagId, "$label translated count=${items.size}")
        items.forEachIndexed { index, (block, translated) ->
            logVerticalDiag(diagId, "$label #${index + 1} box=${block.boundingBox.toDiagString()} layout=${block.layoutOrientation} " +
                "src=${block.text.toDiagText()} dst=${translated.toDiagText()}")
        }
    }

    private fun String.toDiagText(): String =
        "len=$length text=\"${VerticalDiagnosticLog.text(this)}\""

    private fun Int?.toDiagBlockLabel(): String =
        this?.let { "block#${it + 1}" } ?: "block#?"

    private fun Float.toDiagFloat(): String =
        String.format(Locale.US, "%.3f", this)

    private fun dev.clickn.translate.data.PreprocessOptions.toDiagString(): String =
        "upscale2x=$upscale2x,invert=$invert,binarize=$binarize"

    private fun CaptureRegion?.toDiagString(): String =
        this?.let { "(${it.left},${it.top},${it.right},${it.bottom})" } ?: "full"

    private fun android.graphics.Rect.toDiagString(): String =
        "($left,$top,$right,$bottom)"

    private suspend fun applyOverlayConfig(settings: Settings, syncFloatingWindowLock: Boolean) {
        val owner = overlayManager ?: return
        // Font lookup may read storage. Completed captures generally only update placement and speech.
        val typeface = if (overlayPreferences.needsStyle(syncFloatingWindowLock)) overlayFontManager.typefaceFor(settings) else null
        withContext(Dispatchers.Main) {
            if (owner !== overlayManager) return@withContext
            val presentation = overlayPreferences.style(settings, syncFloatingWindowLock)
            val area = activeCaptureDisplayRegion
            val origin = captureRegionOrigin(if (area == null) presentation.captureRegion else area.region)
            owner.regionOffset = Point(origin.x, origin.y)
            owner.bindCaptureSpeech(presentation, captureSequence.get())

            // A settings emission may have applied live preferences while the capture resolved a font.
            if (!overlayPreferences.needsStyle(syncFloatingWindowLock)) return@withContext
            val result = presentation.effectiveOverlayRenderSettings()
            val performance = presentation.developerOptionsEnabled && presentation.performanceOverlayEnabled
            performanceDiagnostics.setPerformanceOverlayEnabled(performance)
            captureRegionBorder?.applySettings(settings)
            translationCard?.setSourceWordLookupEnabled(presentation.dictionaryTapLookupEnabled)

            overlayManager?.apply {
                overlayStyleMode = if (adaptiveOverlayActive(presentation.overlayStyleMode, presentation.renderMode))
                    OverlayStyleMode.ADAPTIVE else OverlayStyleMode.FIXED
                textSizeSp = result.overlayTextSizeSp
                alpha = result.overlayAlpha
                placement = result.overlayPlacement
                offsetX = result.overlayOffsetX
                offsetY = result.overlayOffsetY
                theme = result.overlayTheme
                customBg = presentation.customBgColor
                customFg = presentation.customFgColor
                customBorder = presentation.customBorderColor
                customBorderStyle = presentation.customBorderStyle
                customBorderWidthDp = presentation.customBorderWidth
                overlayTypeface = typeface
                overlayTextStyle = result.overlayTextStyle.normalized()
                allowWrap = result.overlayAllowWrap
                avoidCollision = result.overlayAvoidCollision
                floatingWindowContentMode = presentation.floatingWindowContentMode
                translationBlockInteractionMode = presentation.translationBlockInteractionMode
                updateDictionaryTapLookupEnabled(presentation.dictionaryTapLookupEnabled)
                ocrDebugRedBoxActive = DeveloperOcrDebugPolicy.redBoxActive(presentation.developerOptionsEnabled,
                    presentation.ocrRedBoxModeEnabled)
                ocrDebugShowSourceText = presentation.ocrRedBoxShowSourceText
                ocrDebugShowTranslation = presentation.ocrRedBoxShowTranslation
                setPerformanceOverlayEnabled(performance, performanceDiagnostics.performanceSnapshot.value)
                syncFloatingWindowFromSettings(result, syncLockedState = syncFloatingWindowLock)
            }
            floatingButton?.let {
                it.applyOpacity(settings.floatingButtonAlpha)
                if (it.sizeDp != settings.floatingButtonSizeDp) {
                    it.sizeDp = settings.floatingButtonSizeDp
                    it.applyResize()
                }
                it.applySnapPreference(settings.floatingButtonSnapToEdge)
                it.autoDockEnabled = settings.floatingButtonAutoDock
                it.dockEdgeInsetPx = (settings.floatingButtonDockInsetDp * resources.displayMetrics.density).toInt()
                it.menuItemOrder = settings.floatingMenuItemOrder
                it.arcMenuPageSize = settings.arcMenuPageSize
                it.inputTranslationDoubleAction = settings.inputTranslationDoubleAction
                if (it.skill != settings.floatingButtonSkill) {
                    it.skill = settings.floatingButtonSkill
                    it.applySkillIcon()
                }
            }
            if (syncFloatingWindowLock) overlayPreferences.applied(presentation)
        }
    }

    private fun OverlayManager.bindCaptureSpeech(settings: Settings, captureId: Long) {
        translationBlockSelectionSpeechAction = wordSelectTtsAction(settings, captureId, "block_translation_direct_selection",
            "translation-block:$captureId:direct-selection")
        floatingWordSpeechAction = wordSelectTtsAction(settings.forFloatingEnglishWordLookup().copy(targetLang = "en"),
            captureId, "floating_word_preview", "floating-word:$captureId:preview")
    }

    /** Retire a session before replacing the capture backend or releasing the service. */
    private fun cleanupCapture() {
        foregroundStart.cancel()
        resumeLoopAfterOwnUi = false
        floatingButtonReady = false
        inputSkillGuide?.cancel()
        inputSkillGuide = null
        captureProbeJob?.cancel()
        captureProbeJob = null
        captureGeometry.retire { cancelActiveTranslationBatch("cleanupCapture") }
        regionPickerJob?.cancel()
        regionPickerJob = null
        floatingWordDetailsRequestId++
        floatingWordDetailsJob?.cancel()
        floatingWordDetailsJob = null
        translationCardWordLookupId++
        translationCardWordLookupJob?.cancel()
        translationCardWordLookupJob = null
        observedSettings = null
        cancelInputTranslation(silent = true)
        loopMode = false
        loopStarts.stop()
        loopJob?.cancel()
        loopJob = null
        settledPageExecutionJob?.cancel()
        settledPageExecutionJob = null
        ocrWarmupJob?.cancel()
        ocrWarmupJob = null
        localLlmWarmupJob?.cancel()
        localLlmWarmupJob = null
        resetLoopCaptureState()
        dialogueHistorySession.clear()
        floatingDialogueHistorySession.clear()
        resetLoopRuntimeState()
        settingsCollectJob?.cancel()
        settingsCollectJob = null
        performanceOverlayCollectJob?.cancel()
        performanceOverlayCollectJob = null
        performanceDiagnostics.setPerformanceOverlayEnabled(false)
        overlayManager?.setPerformanceOverlayEnabled(false)
        overlayManager?.clear()
        overlay = null
        captureRegionBorder?.hide()
        captureRegionBorder = null
        floatingButton?.hide()
        floatingButton = null
        regionPicker?.dismiss()
        regionPicker = null
        languageQuickSwitch?.dismiss()
        languageQuickSwitch = null
        presetQuickSwitch?.dismiss()
        presetQuickSwitch = null
        wordSelectorStart?.cancel()
        wordSelectorStart = null
        wordSelect?.dismiss()
        wordSelect = null
        translationCard?.dismiss()
        translationCard = null
        translationBlockCopyOverlay?.dismiss()
        translationBlockCopyOverlay = null
        translationCorrectionOverlay?.dismiss()
        translationCorrectionOverlay = null
        ttsEngine.stop()
        val activeScreenshotter = screenshotter
        val activeProjection = projection
        screenshotter = null
        projection = null
        if (activeScreenshotter != null) {
            activeScreenshotter.release()
        } else if (activeProjection != null) {
            runCatching { activeProjection.stop() }
                .onFailure { Timber.w(it, "Failed to stop projection after startup failure") }
        }
    }

    override fun onDestroy() {
        captureStopRequested = true
        stopOverlayPermissionObservation?.invoke()
        stopOverlayPermissionObservation = null
        stopOwnUiObservation?.invoke()
        stopOwnUiObservation = null
        cleanupCapture()
        scope.cancel()
        mainScope.cancel()
        llamaEngineHolder.releaseWhenIdle()
        CaptureServiceState.setRunning(false)
        Timber.i("CaptureService destroyed")
        super.onDestroy()
    }

    companion object {
        const val ACTION_START = "dev.clickn.translate.action.START"
        const val ACTION_STOP = "dev.clickn.translate.action.STOP"
        const val ACTION_SHOW_BUTTON = "dev.clickn.translate.action.SHOW_BUTTON"
        const val ACTION_TRIGGER_ONCE = "dev.clickn.translate.action.TRIGGER_ONCE"
        const val ACTION_RUN_FLOATING_TOUR =
            "dev.clickn.translate.action.RUN_FLOATING_TOUR"
        /** 主屏框选区域时走这条——floating window 模式，绕开 Activity 的横屏 long-edge cutout letterbox。 */
        const val ACTION_PICK_REGION = "dev.clickn.translate.action.PICK_REGION"
        const val EXTRA_RESULT_CODE = "extra_result_code"
        const val EXTRA_RESULT_DATA = "extra_result_data"
        const val EXTRA_USE_SHIZUKU = "extra_use_shizuku"
        const val EXTRA_CAPTURE_BACKEND = "extra_capture_backend"
        private const val CAPTURE_CHROME_SETTLE_MS = 80L
        private const val SETTLED_SOURCE_OBSERVATION_INTERVAL_MS = 1_500L
        private const val INPUT_TRANSLATION_GUIDE_DELAY_MS = 250L

        fun stopIntent(context: Context): Intent =
            Intent(context, CaptureService::class.java).apply { action = ACTION_STOP }

        fun runFloatingTourIntent(context: Context): Intent =
            Intent(context, CaptureService::class.java).apply {
                action = ACTION_RUN_FLOATING_TOUR
            }
    }
}

/** Return the lease to the caller, or undo it if cancellation wins the dispatcher handoff after hiding a window. */
internal suspend fun <T : Any> captureVisibilityLease(restore: suspend (T) -> Unit, change: suspend ((T) -> Unit) -> T): T {
    var applied: T? = null
    try {
        return change { applied = it }
    } catch (failure: Throwable) {
        try { applied?.let { withContext(NonCancellable) { restore(it) } } }
        catch (cleanup: Throwable) { failure.addSuppressed(cleanup) }
        throw failure
    }
}

internal data class CaptureCorrectionWrites(val memory: Boolean, val glossary: Boolean, val errors: List<Exception>)

/** These are separate user choices and independent stores. One unavailable store must not drop the other edit. */
internal suspend fun writeCaptureCorrection(memory: (suspend () -> Unit)?, glossary: (suspend () -> Unit)?): CaptureCorrectionWrites {
    val errors = mutableListOf<Exception>()
    suspend fun save(action: (suspend () -> Unit)?): Boolean {
        if (action == null) return false
        return try { action(); true }
        catch (cancelled: CancellationException) { throw cancelled }
        catch (failure: Exception) { errors += failure; false }
    }
    val savedMemory = save(memory)
    val savedGlossary = save(glossary)
    return CaptureCorrectionWrites(savedMemory, savedGlossary, errors)
}

// Overlay placement updates arrive asynchronously, sometimes after rotation and
// after the next capture has begun. Actual crop and capture options remain live.
private fun Settings.sourceObservationSettings(): Settings = copy(
    floatingButtonX = -1,
    floatingButtonY = -1,
    floatingWindowX = -1,
    floatingWindowY = -1,
    floatingWindowWidthDp = 320,
    floatingWindowHeightDp = 180,
    floatingWindowLocked = false,
    wordSelectLastRegion = null,
    wordSelectLastRegionSavedScreenW = 0,
    wordSelectLastRegionSavedScreenH = 0,
)

/** The foreground service initializes once and then follows this same ordered preference stream. */
internal class CaptureSettingsChanges {
    data class Change(val processing: Settings, val initial: Boolean, val invalidatesCapture: Boolean, val retireLocalModel: Boolean)
    private var previous: Settings? = null

    fun receive(next: Settings): Change {
        val old = previous
        val processing = next.sourceObservationSettings()
        previous = processing
        return Change(processing, old == null, old != null && old != processing,
            old?.hasNativeModel() == true && !next.hasNativeModel())
    }

    private fun Settings.hasNativeModel() = translatorEngine == dev.clickn.translate.data.TranslatorEngine.LOCAL_SAKURA ||
        translatorEngine == dev.clickn.translate.data.TranslatorEngine.LOCAL_HY_MT2
}

/** The model owns masks in the exact raster space of the pass whose text was accepted. */
internal data class CaptureMaskFrame(
    val displayWidth: Int, val displayHeight: Int, val ocrWidth: Int, val ocrHeight: Int,
    val rotation: Int, val scale: Float,
) {
    val scaledDisplayWidth get() = CaptureContentOrientationPolicy.rotatedWidth(ocrWidth, ocrHeight, rotation)
    val scaledDisplayHeight get() = CaptureContentOrientationPolicy.rotatedHeight(ocrWidth, ocrHeight, rotation)
    fun halfTurn() = copy(rotation = Math.floorMod(rotation + 180, 360))
    fun toOcr(blocks: List<TextBlock>) =
        CaptureContentOrientationPolicy.mapBlocksToOcr(blocks, displayWidth, displayHeight, rotation)
}

internal enum class CaptureOcrIssue(val message: Int, val durationMs: Long) {
    EMPTY(R.string.ocr_no_text_help, 12_000L),
    UNRELIABLE(R.string.toast_ocr_unreliable_result, 4_500L),
}

internal fun captureOcrIssue(normalizedText: String, unreliable: Boolean): CaptureOcrIssue? = when {
    normalizedText.isBlank() -> CaptureOcrIssue.EMPTY
    unreliable -> CaptureOcrIssue.UNRELIABLE
    else -> null
}

/** Manual actions always give feedback. An unchanged automatic scan must let its hint expire. */
internal class CaptureOcrNotices {
    private var automaticIssue: CaptureOcrIssue? = null

    @Synchronized fun publish(issue: CaptureOcrIssue, automatic: Boolean): Boolean {
        val show = !automatic || automaticIssue != issue
        automaticIssue = if (automatic) issue else null
        return show
    }

    @Synchronized fun reset() { automaticIssue = null }
}

/** A capture can initialize a new window; only preference changes restyle an already initialized window. */
internal class CaptureOverlayPreferences {
    @Volatile private var live: Settings? = null
    fun needsStyle(authoritative: Boolean) = authoritative || live == null
    fun style(snapshot: Settings, authoritative: Boolean) = if (authoritative) snapshot else live ?: snapshot
    fun applied(settings: Settings) { live = settings }
    fun reset() { live = null }
}

/** An asynchronous settings write belongs to the menu choice that produced it, including A → B → A. */
internal class CaptureSkillChoices {
    class Choice(val value: FloatingSkill)

    @Volatile private var latest: Choice? = null
    fun select(skill: FloatingSkill): Choice = Choice(skill).also { latest = it }
    fun settingsFor(choice: Choice, stored: Settings): Settings =
        if (latest === choice && stored.floatingButtonSkill != choice.value) stored.copy(floatingButtonSkill = choice.value)
        else stored
    fun canGuide(choice: Choice, shown: FloatingSkill): Boolean =
        latest === choice && choice.value == FloatingSkill.INPUT_TRANSLATE && shown == choice.value
}

/** One reusable overlay belongs to one capture or dictionary request at a time. Main-thread only. */
internal class CaptureCardOwner {
    var current: Long? = null
        private set
    fun show(id: Long) { current = id }
    fun close() { current = null }
    fun accepts(id: Long) = current == id
}

internal suspend fun initialWordSelection(settings: Settings, width: Int, height: Int,
    refresh: suspend () -> CaptureRegion?): CaptureRegion? {
    if (!settings.wordSelectRememberRegion || settings.wordSelectLastRegion == null) return null
    if (width == settings.wordSelectLastRegionSavedScreenW && height == settings.wordSelectLastRegionSavedScreenH)
        return settings.wordSelectLastRegion
    return refresh()
}

internal fun wordSelectionPixels(selection: Rect, displayWidth: Int, displayHeight: Int, imageWidth: Int, imageHeight: Int): OverlayCaptureRect? {
    val requested = OverlayCaptureRect(selection.left, selection.top, selection.right, selection.bottom)
    val pixels = mapOverlayBoundsToCapture(requested, displayWidth, displayHeight, imageWidth, imageHeight) ?: return null
    return pixels.takeIf { it.right - it.left > 8 && it.bottom - it.top > 8 }
}

/** OCR is already in source order. Only the single-output layout needs page-wide column/tier ordering. */
internal fun captureVisualReadingOrder(blocks: List<TextBlock>, reading: TextOrientation, settings: Settings): List<TextBlock> =
    if (PageTranslationGroupingPolicy.shouldMergeAll(settings.renderMode, settings.mergeAdjacentBlocks, settings.mergeStrength))
        sortTextBlocksForMergedPage(blocks, reading)
    else blocks

internal class CaptureLoopTranslationOwner {
    private var active: Long? = null
    val busy: Boolean get() = synchronized(this) { active != null }
    @Synchronized fun start(id: Long, ensureCurrent: () -> Unit) { ensureCurrent(); active = id }
    @Synchronized fun reset() { active = null }
    @Synchronized fun finish(id: Long): Boolean {
        if (active != id) return false
        active = null
        return true
    }
}

/** Bound simultaneously running individual requests, including suspended HTTP requests. */
internal suspend fun runCaptureRows(size: Int, maxConcurrent: Int = 8, translate: suspend (Int) -> Unit) = coroutineScope {
    require(size >= 0 && maxConcurrent > 0)
    val cursor = java.util.concurrent.atomic.AtomicInteger()
    List(minOf(size, maxConcurrent)) {
        async {
            while (true) {
                kotlinx.coroutines.currentCoroutineContext().ensureActive()
                val index = cursor.getAndIncrement()
                if (index >= size) break
                translate(index)
            }
        }
    }.awaitAll()
    Unit
}

internal data class CaptureFrameDecision(
    val state: LoopFrameStabilityState, val stability: LoopFrameStabilityDecision,
    val change: LoopFramePreOcrResult, val fullPageFallback: Boolean,
) {
    val waiting: Boolean get() = stability == LoopFrameStabilityDecision.WAIT_FOR_STABLE_FRAME ||
        stability == LoopFrameStabilityDecision.SKIP_ALREADY_PROCESSED
}

internal fun decideCaptureFrame(current: LoopFrameFingerprint?, previous: LoopFrameFingerprint?,
    state: LoopFrameStabilityState, settings: Settings, smart: Boolean, canProbeText: Boolean, fallback: Boolean,
    now: Long): CaptureFrameDecision {
    val stable = if (current == null || fallback) null else LoopFrameStabilityPolicy.beforeOcr(state, current,
        smart, canProbeText, settings.loopSkipSimilarFrames, settings.loopTextStableDurationMs, now)
    val trigger = if (fallback) LoopFrameStabilityDecision.PROBE_TEXT_STABILITY else stable?.decision ?: LoopFrameStabilityDecision.PROCESS
    val ready = trigger == LoopFrameStabilityDecision.PROCESS || trigger == LoopFrameStabilityDecision.PROBE_TEXT_STABILITY
    val change = if (current != null && ready) LoopFrameChangePolicy.beforeOcr(previous, current, settings.loopSkipSimilarFrames,
        settings.loopFrameSimilarityThreshold) else LoopFramePreOcrResult(LoopFramePreOcrDecision.PROCESS)
    return CaptureFrameDecision(stable?.state ?: state, trigger, change, fallback)
}

/** Only inexpensive frame bookkeeping runs here; pixel analysis and all I/O are performed before entry. */
internal suspend inline fun <T> inCurrentCaptureFrame(geometry: CaptureGeometryBarrier, batches: TranslationBatchGate,
    id: Long, action: () -> T): T {
    val context = kotlinx.coroutines.currentCoroutineContext()
    return synchronized(geometry) {
        context.ensureActive()
        if (!geometry.acceptsBatch(id) || !batches.accepts(id)) throw CancellationException("Capture frame expired")
        action()
    }
}

internal inline fun commitStableCapture(decision: LoopFramePostOcrDecision, duplicate: Boolean, commit: () -> Unit): Boolean {
    if (decision == LoopFramePostOcrDecision.WAIT_FOR_STABLE_TEXT) return false
    commit()
    return decision == LoopFramePostOcrDecision.TRANSLATE && !duplicate
}

/** One accepted callback per source row. Late callbacks cannot claim a missing row after close. */
internal suspend fun deliverCaptureBatch(
    size: Int,
    request: suspend ((BatchTranslationUpdate) -> Unit) -> List<String?>,
    deliver: suspend (BatchTranslationUpdate, String) -> Unit,
    failed: suspend (List<Int>, Exception) -> Unit,
): Boolean = coroutineScope {
    require(size >= 0)
    val rows = Channel<BatchTranslationUpdate>(maxOf(1, size))
    val accepted = BatchTranslationProgressState(size)
    val gate = Any()
    var open = true
    val consumer = launch {
        for (row in rows) deliver(row, "incremental")
    }
    var failure: Exception? = null
    val results = try {
        request { row -> synchronized(gate) {
            if (open && accepted.accept(row.index)) check(rows.trySend(row).isSuccess)
        } }
    } catch (cancelled: CancellationException) {
        consumer.cancel()
        throw cancelled
    } catch (error: Exception) {
        failure = error
        emptyList()
    } finally {
        synchronized(gate) {
            open = false
            rows.close()
        }
    }
    consumer.join()
    val pending = accepted.pendingIndexes()
    if (failure != null) {
        failed(pending, failure)
        false
    } else {
        for (index in pending) deliver(BatchTranslationUpdate(index, results.getOrNull(index)), "final")
        true
    }
}

internal data class CaptureTranslationRead(val output: String? = null, val failure: Exception? = null)

/** Read a single result or snapshots of the increasing translated text. Only upstream failures are retryable. */
internal suspend fun readCaptureTranslation(
    streaming: Boolean,
    single: suspend () -> String?,
    stream: () -> kotlinx.coroutines.flow.Flow<String>,
    showPartial: suspend (String) -> Unit,
): CaptureTranslationRead {
    if (!streaming) return try {
        CaptureTranslationRead(output = single())
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        CaptureTranslationRead(failure = failure)
    }
    val updates = try {
        stream()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        return CaptureTranslationRead(failure = failure)
    }
    var final: String? = null
    var failed: Exception? = null
    updates.catch { error ->
        if (error is CancellationException || error !is Exception) throw error
        failed = error
    }.collect {
        showPartial(it)
        final = it
    }
    return CaptureTranslationRead(output = if (failed == null) final else null, failure = failed)
}

/** Building bitmap diagnostics can read native pixels and ask WindowManager for screen geometry. */
internal inline fun captureTrace(write: () -> Unit) {
    if (Timber.treeCount != 0) write()
}

/** Android may return its unmodified input for a full-size crop or a no-op transform. */
internal inline fun <T : Any, R> useCaptureDerivative(
    borrowed: T, transform: (T) -> T, release: (T) -> Unit, read: (T) -> R,
): R {
    val output = transform(borrowed)
    return try { read(output) } finally { if (output !== borrowed) release(output) }
}

internal fun chooseCaptureOrientation(
    refined: OrientationResult, geometry: OrientationResult?, initial: OrientationResult?,
): OrientationResult {
    if (refined.orientation != TextOrientation.UNKNOWN) return refined
    if (geometry != null) return geometry
    return initial?.takeUnless { it.orientation == TextOrientation.UNKNOWN } ?: refined
}

/** Main-thread countdown registration. A late animation completion can never start a second poller. */
internal class CaptureCountdownOwner {
    private var current: Any? = null
    fun start(): Any = Any().also { current = it }
    fun stop() { current = null }
    fun pending(ticket: Any) = current === ticket
    fun finish(ticket: Any): Boolean {
        if (!pending(ticket)) return false
        stop()
        return true
    }
}

internal enum class InputApplyOutcome { APPLIED, CHANGED, CLIPBOARD_UNCONFIRMED, CLIPBOARD_REJECTED, CLIPBOARD_DISCONNECTED }

internal suspend fun inputReplacementOutcome(result: FocusedInputReplaceResult, verify: suspend () -> Boolean): InputApplyOutcome =
    when (result) {
        FocusedInputReplaceResult.TARGET_CHANGED -> InputApplyOutcome.CHANGED
        FocusedInputReplaceResult.ACTION_REJECTED -> InputApplyOutcome.CLIPBOARD_REJECTED
        FocusedInputReplaceResult.SERVICE_UNAVAILABLE -> InputApplyOutcome.CLIPBOARD_DISCONNECTED
        FocusedInputReplaceResult.ACTION_ACCEPTED ->
            if (verify()) InputApplyOutcome.APPLIED else InputApplyOutcome.CLIPBOARD_UNCONFIRMED
    }

/** Explicit requests come from the coordinator. Older shortcuts may only carry its Shizuku flag. */
internal fun serviceCaptureBackend(explicit: String?, legacyShizuku: Boolean): CaptureBackend =
    if (explicit == null) {
        if (legacyShizuku) CaptureBackend.SHIZUKU else CaptureBackend.MEDIA_PROJECTION
    } else {
        CaptureBackend.entries.firstOrNull { it.name == explicit } ?: error("Unknown capture backend")
    }

private fun Int.toDiagRotation(): String = when (this) {
    Surface.ROTATION_0 -> "ROTATION_0"
    Surface.ROTATION_90 -> "ROTATION_90"
    Surface.ROTATION_180 -> "ROTATION_180"
    Surface.ROTATION_270 -> "ROTATION_270"
    else -> "UNKNOWN($this)"
}

private fun Int.toDiagOrientation(): String = when (this) {
    android.content.res.Configuration.ORIENTATION_PORTRAIT -> "PORTRAIT"
    android.content.res.Configuration.ORIENTATION_LANDSCAPE -> "LANDSCAPE"
    android.content.res.Configuration.ORIENTATION_UNDEFINED -> "UNDEFINED"
    else -> "UNKNOWN($this)"
}
