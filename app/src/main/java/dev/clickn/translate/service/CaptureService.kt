// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.service

import android.app.Service
import android.content.ClipData
import android.content.ClipboardManager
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
import dev.clickn.translate.capture.CaptureCoordinateRelation
import dev.clickn.translate.capture.CaptureGeometryBarrier
import dev.clickn.translate.capture.MainCaptureUiVisibility
import dev.clickn.translate.capture.CaptureContentOrientationPolicy
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.capture.captureRegionOrigin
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
import dev.clickn.translate.data.translationLanguageCodesConflict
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
    private var captureStopRequested = false
    private var captureUiStartupJob: Job? = null
    // Main-thread state. The startup coroutine can still be active after it finishes applying settings.
    private var floatingButtonReady = false
    private var captureProbeJob: Job? = null
    private var projection: MediaProjection? = null
    private var floatingButton: FloatingButtonManager? = null
    private var overlayManager: OverlayManager? = null
    // All presentation paths, including delayed loading/error hints, share this live gate.
    // Configuration and teardown use overlayManager directly and remain effective while hidden.
    private var overlay: OverlayManager?
        get() = overlayManager.takeUnless { MainCaptureUiVisibility.snapshot().visible }
        set(value) {
            overlayManager = value
            value?.setPerformanceOverlayHiddenForCapture(MainCaptureUiVisibility.snapshot().visible)
        }
    private var stopOwnUiObservation: (() -> Unit)? = null
    private var resumeLoopAfterOwnUi = false
    private var captureRegionBorder: CaptureRegionBorderOverlay? = null
    private var regionPicker: RegionPickerOverlay? = null
    private var regionPickerJob: Job? = null
    private var languageQuickSwitch: LanguageQuickSwitchOverlay? = null
    private var presetQuickSwitch: PresetQuickSwitchOverlay? = null
    private var wordSelect: WordSelectOverlay? = null
    private var translationCard: TranslationCardOverlay? = null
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
    private var translationRenderJob: Job? = null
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
    @Volatile private var loopTranslationInFlight = false
    @Volatile private var loopSessionId = 0L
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
        captureStopRequested = true
        foregroundStart.cancel()
        stopSelf()
    }

    private fun handleStart(intent: Intent) {
        if (CaptureServiceState.running.value) return
        captureStopRequested = false
        try {
            cleanupCapture()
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
                else -> android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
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
        // 异步读 settings 应用大小 + 还原上次松手位置后再 show，避免阻塞 startForeground 流程
        captureUiStartupJob = scope.launch {
            try {
                val s = settingsRepository.get()
                withContext(Dispatchers.Main.immediate) {
                    if (captureStopRequested) return@withContext
                    floatingButton?.sizeDp = s.floatingButtonSizeDp
                    floatingButton?.initialX = s.floatingButtonX
                    floatingButton?.initialY = s.floatingButtonY
                    floatingButton?.snapToEdgeEnabled = s.floatingButtonSnapToEdge
                    floatingButton?.autoDockEnabled = s.floatingButtonAutoDock
                    floatingButton?.dockEdgeInsetPx = (s.floatingButtonDockInsetDp * resources.displayMetrics.density).toInt()
                    floatingButton?.menuItemOrder = s.floatingMenuItemOrder
                    floatingButton?.arcMenuPageSize = s.arcMenuPageSize
                    floatingButton?.skill = s.floatingButtonSkill
                    floatingButton?.inputTranslationDoubleAction = s.inputTranslationDoubleAction
                    floatingButton?.applyOpacity(s.floatingButtonAlpha)
                    floatingButtonReady = true
                    if (!MainCaptureUiVisibility.snapshot().visible) floatingButton?.show()
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                withContext(Dispatchers.Main.immediate) { failCaptureStart(error) }
            }
        }

        // Settings flow 是悬浮窗锁状态的唯一权威来源，首次 emit 同样需要应用初始状态。
        // 循环截图取得的 Settings 快照可能已经过期，只刷新渲染参数，不能覆盖刚切换的锁状态。
        settingsCollectJob?.cancel()
        settingsCollectJob = scope.launch {
            var lastEngine: dev.clickn.translate.data.TranslatorEngine? = null
            var previousSettings: Settings? = null
            settingsRepository.settings.collect { s ->
                val processingSettings = s.sourceObservationSettings()
                observedSettings = processingSettings
                if (previousSettings != null && previousSettings != processingSettings) {
                    withContext(Dispatchers.Main.immediate) {
                        captureGeometry.retire { retireCaptureGeometry("settings_changed", clearFloatingResult = true) }
                    }
                }
                previousSettings = processingSettings
                applyOverlayConfig(s, syncFloatingWindowLock = true)
                // 端侧 LLM 引擎切走时主动释放权重：避免 500MB+ 模型常驻内存抢 Bitmap / OCR 模型空间。
                val wasLocal = lastEngine?.name?.startsWith("LOCAL_") == true
                val isLocal = s.translatorEngine.name.startsWith("LOCAL_")
                if (wasLocal && !isLocal) {
                    scope.launch { runCatching { llamaEngineHolder.unload() } }
                }
                lastEngine = s.translatorEngine
            }
        }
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
            if (MainCaptureUiVisibility.snapshot().visible) return@launch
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
        if (MainCaptureUiVisibility.snapshot().visible) return
        if (captureLock.isLocked) {
            Timber.i("Skip manual trigger because capture is already running")
            return
        }
        // Give immediate feedback, but remove every app overlay before MediaProjection
        // captures the frame. The floating button and loading indicator return only
        // after the screenshot bitmap has been acquired.
        scope.launch {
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
                val message = getString(reason)
                withContext(Dispatchers.Main.immediate) {
                    val clip = ClipData.newPlainText(getString(R.string.input_translation_clip_label), result)
                    getSystemService(ClipboardManager::class.java).setPrimaryClip(clip)
                    overlay?.showInfoHint(message, durationMs = 6000L)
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
        if (MainCaptureUiVisibility.snapshot().visible) return
        val uiRevision = MainCaptureUiVisibility.snapshot().revision
        val ws = wordSelect ?: WordSelectOverlay(this).also { wordSelect = it }
        if (ws.isShown()) return
        mainScope.launch {
            val settings = settingsRepository.get()
            val screen = physicalDisplaySize(this@CaptureService)
            settingsRepository.rescaleWordSelectLastRegionIfNeeded(screen.width, screen.height)
            val initialRect: android.graphics.Rect? = if (settings.wordSelectRememberRegion) {
                settingsRepository.get().wordSelectLastRegion?.let {
                    android.graphics.Rect(it.left, it.top, it.right, it.bottom)
                }
            } else null

            if (!MainCaptureUiVisibility.allowsPresentation(uiRevision)) return@launch
            captureRegionBorder?.setHiddenForWordSelect(hidden = true)
            floatingButton?.hide()
            ws.show(
                initial = initialRect,
                skipAdjustment = !settings.wordSelectPreciseAdjust,
                extractTextOnly = settings.wordSelectExtractOnly,
                onTranslate = { rect ->
                    scope.launch {
                        try {
                            val selectedRegion = dev.clickn.translate.capture.CaptureRegion(
                                rect.left,
                                rect.top,
                                rect.right,
                                rect.bottom,
                            )
                            val plan = wordSelectCapturePlan(
                                rememberLastSelection = settings.wordSelectRememberRegion,
                                useTranslationCard = settings.wordSelectCardMode,
                                selectedRegion = selectedRegion,
                                extractTextOnly = settings.wordSelectExtractOnly,
                            )
                            // 保存本次选框
                            if (plan.saveLastSelection) {
                                val s = physicalDisplaySize(this@CaptureService)
                                settingsRepository.update { it.copy(
                                    wordSelectLastRegion = selectedRegion,
                                    wordSelectLastRegionSavedScreenW = s.width,
                                    wordSelectLastRegionSavedScreenH = s.height,
                                ) }
                            }
                            prepareCleanCaptureFrame(hideFloatingButton = true)
                            if (plan.useTranslationCard) {
                                runWordSelectPipeline(
                                    rect,
                                    restoreFloatingButtonAfterScreenshot = true,
                                    extractTextOnly = plan.extractTextOnly,
                                )
                            } else {
                                // 叠加模式仅为本次捕获传入选框，不修改用户配置的截屏区域。
                                captureOnce(
                                    showLoadingAfterScreenshot = true,
                                    restoreFloatingButtonAfterScreenshot = true,
                                    transientCaptureRegion = plan.captureRegionOverride,
                                )
                            }
                        } finally {
                            mainScope.launch {
                                captureRegionBorder?.setHiddenForWordSelect(hidden = false)
                            }
                        }
                    }
                },
                onCancel = {
                    mainScope.launch {
                        captureRegionBorder?.setHiddenForWordSelect(hidden = false)
                        if (!MainCaptureUiVisibility.snapshot().visible) floatingButton?.show()
                    }
                }
            )
        }
    }

    /** 框选后真正跑流水线。screenshot → crop → OCR → translate → 弹卡片。 */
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
        suspend fun dismissActiveCard() {
            val card = activeCard ?: return
            withContext(Dispatchers.Main) {
                if (card.isShown()) card.dismiss()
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
                (translationCard ?: TranslationCardOverlay(
                    context = this@CaptureService,
                    onDismissed = {
                        ttsEngine.stop()
                        if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this@CaptureService)) floatingButton?.hide()
                    },
                ).also {
                    translationCard = it
                }).also { shownCard ->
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
                }
            }
            activeCard = card
            logWordSelectPerf("card_visible", "phase=recognizing")
            captureTrace { traceBitmap(diagId, "wordSelect screenshot", full) }
            logCaptureGeometry(diagId, "wordSelect", full)
            val cropped = cropRect(full, rect)
            if (cropped !== full) full.recycle()
            geometryOwnedFull = cropped
            if (cropped == null) {
                dismissActiveCard()
                val msg = getString(R.string.word_card_no_text)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                return
            }
            logWordSelectPerf("crop_ready", "crop=${cropped.width}x${cropped.height}")
            val croppedStats = sampleBitmapFrameStats(cropped)
            logVerticalDiag(
                diagId,
                "wordSelect workBitmap=${cropped.width}x${cropped.height} " +
                    "rect=${rect.toDiagString()} stats=${croppedStats.toDiagString()}"
            )
            logBlankLikeFrame(diagId, "wordSelect workBitmap", croppedStats)
            val ocrStartedAt = System.currentTimeMillis()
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
            // Extraction must not prepare/upload an image or enter any translation path.
            val translationRequestSettings = try {
                if (extractTextOnly) settings else prepareVisualTranslationSettings(
                    bitmap = cropped,
                    blocks = orderedOcrBlocks,
                    settings = settings,
                    diagId = diagId,
                    presentation = RenderMode.FLOATING_WINDOW,
                    combineIntoSingleOutput = true,
                    origin = "word-select-$diagId",
                )
            } finally {
                cropped.recycle()
            }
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
            withContext(Dispatchers.Main) {
                // Only Auto+automatic source has independently identified tags. Other engines can return
                // configured-language placeholders; let the shared identifier inspect those texts on demand.
                ensureCurrentTranslationBatch(diagId)
                sourceLanguageEvidence = if (settings.ocrEngine == OcrEngineKind.ML_KIT_AUTO &&
                    settings.sourceLang == "auto") orderedOcrBlocks.map {
                    dev.clickn.translate.tts.TtsLanguageEvidence(it.text, it.recognizedLanguage)
                } else emptyList()
                card.updateSource(text)
            }
            logWordSelectPerf("source_visible")
            logRepository.info(
                LogRepository.Category.OCR,
                getString(R.string.log_msg_ocr_results_format, ocrBlocks.size, settings.ocrEngine.name, text),
                elapsedMs = elapsedSince(ocrStartedAt)
            )

            if (extractTextOnly) return

            val dictionaryCandidate = WordHeuristic.dictionaryTermOrNull(text, settings.sourceLang)
            // 词典化：只在「单词 + OpenAI 兼容引擎」时尝试 LLM JSON prompt；其他全部走纯翻译
            val dictionaryTerm = WordHeuristic.structuredDictionaryTermOrNull(
                text = text,
                sourceLang = settings.sourceLang,
                translatorEngine = settings.translatorEngine,
            )
            logVerticalDiag(
                diagId,
                "wordSelect dictionary eligible=${dictionaryCandidate != null} " +
                    "request=${dictionaryTerm != null} engine=${settings.translatorEngine.name} " +
                "term=${dictionaryTerm?.toDiagText() ?: "none"}"
            )
            // 单词先请求结构化词典；没有有效词典结果时，才回退到主翻译流式输出。
            val translateStartedAt = System.currentTimeMillis()
            val translateStartedElapsed = SystemClock.elapsedRealtime()
            val outcome = WordSelectTranslationCoordinator(translator).execute(
                source = text,
                settings = translationRequestSettings,
                dictionaryTerm = dictionaryTerm,
                onPartialTranslation = { partial ->
                    withContext(Dispatchers.Main) {
                        ensureCurrentTranslationBatch(diagId)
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
                        ensureCurrentTranslationBatch(diagId)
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
                        details = "translationMs=${SystemClock.elapsedRealtime() - translateStartedElapsed}",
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
                ensureCurrentTranslationBatch(diagId)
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

    /** 按 rect 裁出 bitmap。rect 越界自动夹回；裁出后 ≤ 8px 任一边视为无效返回 null。 */
    private fun cropRect(src: Bitmap, rect: android.graphics.Rect): Bitmap? {
        val l = rect.left.coerceIn(0, src.width)
        val t = rect.top.coerceIn(0, src.height)
        val r = rect.right.coerceIn(0, src.width)
        val b = rect.bottom.coerceIn(0, src.height)
        if (r - l <= 8 || b - t <= 8) return null
        return Bitmap.createBitmap(src, l, t, r - l, b - t)
    }

    private fun shouldRerunForTextLine180(result: OrientationResult): Boolean =
        result.source == PaddleTextLineOrientationClassifier.SOURCE && result.rawAngle == 180

    private suspend fun rerunOcrRotated180(
        bitmap: Bitmap,
        engine: OcrEngineKind,
        settings: Settings,
        diagId: Long,
    ): List<TextBlock> {
        val rotated = rotateBitmap180(bitmap)
        return try {
            logVerticalDiag(diagId, "rerun OCR rotated180 engine=${engine.name} bitmap=${bitmap.width}x${bitmap.height}")
            val blocks = ocrEngine.recognize(rotated, engine, settings)
            val mapped = mapBlocksFromRotated180(blocks, bitmap.width, bitmap.height)
            logVerticalBlocks(diagId, "rerunBlocks rotated180 engine=${engine.name}", mapped)
            mapped
        } finally {
            rotated.recycle()
        }
    }

    private fun rotateBitmap180(bitmap: Bitmap): Bitmap {
        val matrix = Matrix().apply { postRotate(180f) }
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    /**
     * 切换主球技能：写 Settings 持久化 + 同步 floatingButton 字段 + 弹个 info 提示告诉用户
     * 新行为。settings flow collect 也会触发 applyOverlayConfig 把图标同步，但这里直接调
     * applySkillIcon 避免一次跨线程延迟。
     */
    private fun applyFloatingSkill(newSkill: FloatingSkill) {
        if (newSkill != FloatingSkill.LOOP && loopMode) toggleLoopMode()
        if (newSkill != FloatingSkill.INPUT_TRANSLATE) cancelInputTranslation(silent = true)
        scope.launch {
            settingsRepository.update { it.copy(floatingButtonSkill = newSkill) }
        }
        floatingButton?.skill = newSkill
        mainScope.launch { floatingButton?.applySkillIcon() }
        val msgRes = when (newSkill) {
            FloatingSkill.FULL_SCREEN -> R.string.toast_skill_switched_full_screen
            FloatingSkill.WORD_SELECT -> R.string.toast_skill_switched_word_select
            FloatingSkill.LOOP -> R.string.toast_skill_switched_loop
            FloatingSkill.INPUT_TRANSLATE -> R.string.toast_skill_switched_input_translate
        }
        mainScope.launch {
            overlay?.showInfoHint(getString(msgRes))
            if (
                newSkill == FloatingSkill.INPUT_TRANSLATE &&
                !InputTranslationGuidePrefs.shouldShow(this@CaptureService)
            ) {
                return@launch
            }
            if (newSkill == FloatingSkill.INPUT_TRANSLATE) {
                delay(INPUT_TRANSLATION_GUIDE_DELAY_MS)
                val actionLabel = when (
                    floatingButton?.inputTranslationDoubleAction
                        ?: InputTranslationDoubleAction.FULL_SCREEN
                ) {
                    InputTranslationDoubleAction.FULL_SCREEN ->
                        getString(R.string.menu_full_screen_skill)
                    InputTranslationDoubleAction.WORD_SELECT ->
                        getString(R.string.menu_word_select)
                }
                floatingButton?.showInputTranslationGuide(actionLabel)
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
            panel.show(settings) { source, target ->
                if (!translationLanguageCodesConflict(source, target)) scope.launch {
                    settingsRepository.update { it.copy(sourceLang = source, targetLang = target) }
                    withContext(Dispatchers.Main.immediate) {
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
        val uiRevision = MainCaptureUiVisibility.snapshot().revision
        scope.launch {
            val settings = settingsRepository.get()
            val diagId = captureSequence.incrementAndGet()
            mainScope.launch {
                if (!MainCaptureUiVisibility.allowsPresentation(uiRevision)) return@launch
                translationCard?.dismiss()
                val copyOverlay = translationBlockCopyOverlay
                    ?: TranslationBlockCopyOverlay(
                        context = this@CaptureService,
                        onDismissed = {
                        ttsEngine.stop()
                        if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this@CaptureService)) floatingButton?.hide()
                    },
                    ).also {
                        translationBlockCopyOverlay = it
                    }
                copyOverlay.show(
                    sourceText = source,
                    translation = translation,
                    settings = settings,
                    onSpeakSourceSelection = wordSelectTtsAction(
                        settings = settings,
                        diagId = diagId,
                        role = "block_source_selection",
                        playbackId = "translation-block:$diagId:source",
                        sourceEvidence = { emptyList() },
                    ),
                    onSpeakTranslationSelection = wordSelectTtsAction(
                        settings = settings,
                        diagId = diagId,
                        role = "block_translation_selection",
                        playbackId = "translation-block:$diagId:translation",
                    ),
                    onCorrectTranslation = {
                        showTranslationCorrection(
                            TranslationCorrectionRequest(source, translation)
                        )
                    },
                )
            }
        }
    }

    private fun showTranslationCorrection(request: TranslationCorrectionRequest) {
        val uiRevision = MainCaptureUiVisibility.snapshot().revision
        scope.launch {
            val settings = settingsRepository.get()
            val memoryScope = translationMemoryService.currentScope(settings)
            withContext(Dispatchers.Main) {
                if (!MainCaptureUiVisibility.allowsPresentation(uiRevision)) return@withContext
                translationBlockCopyOverlay?.dismiss()
                val editor = translationCorrectionOverlay
                    ?: TranslationCorrectionOverlay(this@CaptureService).also {
                        translationCorrectionOverlay = it
                    }
                editor.show(
                    request = request,
                    scope = memoryScope,
                    onSave = { draft ->
                        overlay?.applyTranslationCorrection(draft)
                        translationCard?.applyTranslationCorrection(draft)
                        persistTranslationCorrection(
                            draft = draft,
                            settings = settings,
                            memoryScope = memoryScope,
                        )
                    },
                )
            }
        }
    }

    private fun persistTranslationCorrection(
        draft: TranslationCorrectionDraft,
        settings: Settings,
        memoryScope: dev.clickn.translate.translate.TranslationMemoryScope,
    ) {
        scope.launch {
            val result = runCatching {
                var memorySaved = false
                var glossarySaved = false
                if (draft.rememberTranslation) {
                    translationMemoryService.remember(
                        observedSource = draft.observedSource,
                        correctedSource = draft.correctedSource,
                        correctedTranslation = draft.correctedTranslation,
                        settings = settings,
                        scope = memoryScope,
                    )
                    memorySaved = true
                }
                draft.glossary?.let { glossary ->
                    translationGlossaryRepository.upsert(
                        GlossaryTermEntity(
                            scopePackage = memoryScope.packageName,
                            appLabel = memoryScope.appLabel,
                            sourceLang = settings.sourceLang,
                            targetLang = settings.targetLang,
                            sourceTerm = glossary.sourceTerm,
                            targetTerm = glossary.targetTerm,
                            category = GlossaryTermCategory.TERM,
                        )
                    )
                    glossarySaved = true
                }
                val scopeLabel = if (memoryScope.packageName.isBlank()) {
                    getString(R.string.glossary_scope_global)
                } else memoryScope.appLabel
                when {
                    memorySaved && glossarySaved -> getString(
                        R.string.translation_correction_saved_memory_and_glossary,
                        scopeLabel,
                    )
                    glossarySaved -> getString(
                        R.string.translation_correction_saved_glossary,
                    )
                    memorySaved -> getString(
                        R.string.translation_correction_saved_memory,
                        scopeLabel,
                    )
                    else -> getString(R.string.translation_correction_saved_current)
                }
            }
            withContext(Dispatchers.Main) {
                val message = result.getOrElse { error ->
                    Timber.w(error, "Failed to persist translation correction")
                    getString(
                        R.string.translation_correction_save_failed,
                        error.message ?: error.javaClass.simpleName,
                    )
                }
                Toast.makeText(this@CaptureService, message, Toast.LENGTH_SHORT).show()
            }
        }
    }

    private fun resetLoopCaptureState() {
        resetLegacyLoopCaptureState()
        settledPageAnchor = null
        settledTextWatch = null
        lastSettledSourceObservationMs = null
        settledPagePolicy.reset()
    }

    private fun resetLegacyLoopCaptureState() {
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
        loopSessionId += 1L
        loopTranslationInFlight = false
        lastLoopRuntimeLogState = null
    }

    private fun beginTranslationBatch(batchId: Long, geometryGeneration: Long = captureGeometry.snapshot()) {
        if (!captureGeometry.bindBatch(batchId, geometryGeneration)) return
        val previousBatchId = translationBatchGate.activate(batchId)
        translationRenderJob?.cancel()
        translationRenderJob = null
        logVerticalDiag(
            batchId,
            "translation batch activated previous=${previousBatchId ?: "none"}",
        )
    }

    private fun cancelActiveTranslationBatch(reason: String) {
        val previousBatchId = translationBatchGate.invalidate()
        translationRenderJob?.cancel()
        translationRenderJob = null
        previousBatchId?.let {
            logVerticalDiag(it, "translation batch invalidated reason=$reason")
        }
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
        if (!(translationBatchGate.accepts(batchId) && captureGeometry.acceptsBatch(batchId))) return
        translationRenderJob?.cancel()
        val job = scope.launch(start = CoroutineStart.LAZY) {
            try {
                block()
            } finally {
                withContext(NonCancellable + Dispatchers.Main.immediate) {
                    if ((translationBatchGate.accepts(batchId) && captureGeometry.acceptsBatch(batchId))) {
                        overlay?.dismissLoading()
                    }
                }
            }
        }
        translationRenderJob = job
        job.invokeOnCompletion {
            if (translationRenderJob === job) {
                translationRenderJob = null
            }
        }
        job.start()
    }

    private fun translationJobOwnsLoading(batchId: Long): Boolean =
        (translationBatchGate.accepts(batchId) && captureGeometry.acceptsBatch(batchId)) && translationRenderJob?.isActive == true

    private fun beginLoopTranslation(diagId: Long?): Long? {
        if (!loopMode) return null
        val sessionId = loopSessionId
        loopTranslationInFlight = true
        lastLoopRuntimeLogState = "translation_started"
        diagId?.let { logVerticalDiag(it, "loop runtime translation started session=$sessionId") }
        return sessionId
    }

    private fun finishLoopTranslation(
        diagId: Long?,
        sessionId: Long?,
    ) {
        if (sessionId == null || sessionId != loopSessionId || !loopMode) return
        loopTranslationInFlight = false
        lastLoopRuntimeLogState = "translation_finished"
        diagId?.let {
            logVerticalDiag(it, "loop runtime translation finished")
        }
    }

    private fun markLoopResultVisible(diagId: Long?) {
        if (!loopMode) return
        loopTranslationInFlight = false
        lastLoopRuntimeLogState = "result_displayed"
        diagId?.let { logVerticalDiag(it, "loop runtime result visible") }
    }

    private fun logLoopRuntimeTransition(diagId: Long, state: String, message: String) {
        if (lastLoopRuntimeLogState == state) return
        lastLoopRuntimeLogState = state
        logVerticalDiag(diagId, message)
    }

    private fun createLoopFrameFingerprint(
        bitmap: Bitmap,
        settings: Settings,
    ): LoopFrameFingerprint? {
        val needsFingerprint = settings.loopSkipSimilarFrames ||
            LoopRuntimePolicy.usesStabilityPolling(settings.loopTriggerMode)
        if (!loopMode || !needsFingerprint) {
            if (loopMode) resetLoopCaptureState()
            return null
        }
        val exclusion = floatingButton?.captureExclusionRect()?.let { screenRect ->
            val offsetX = settings.captureRegion?.left ?: 0
            val offsetY = settings.captureRegion?.top ?: 0
            Rect(screenRect).apply { offset(-offsetX, -offsetY) }
                .takeIf { it.intersect(0, 0, bitmap.width, bitmap.height) }
        }
        return LoopFrameFingerprintFactory.create(
            bitmap = bitmap,
            contextId = settings.sourceObservationSettings().hashCode(),
            excludedRect = exclusion,
        )
    }

    private suspend fun invalidateSettledPageWork(diagId: Long, reason: String) {
        settledPageExecutionJob?.cancel(CancellationException("Settled page changed: $reason"))
        // Completion releases this slot after capture cleanup, including visibility leases.
        cancelActiveTranslationBatch("settledPage:$reason")
        loopSessionId += 1L
        loopTranslationInFlight = false
        lastLoopRuntimeLogState = "settled_page_invalidated"
        resetLegacyLoopCaptureState()
        withContext(Dispatchers.Main.immediate) {
            overlay?.clear()
            ttsEngine.stop()
        }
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
        val diagId = captureSequence.incrementAndGet()
        var full: Bitmap? = null
        try {
            val screenNow = physicalDisplaySize(this@CaptureService)
            settingsRepository.rescaleCaptureRegionIfNeeded(screenNow.width, screenNow.height)
            val settings = settingsRepository.get()
            val settledMode = settings.loopTriggerMode == LoopTriggerMode.SETTLED_PAGE
            if (!settledMode && !loopTranslationInFlight && settledPageExecutionJob?.isCompleted != false) return
            val shotter = screenshotter ?: return
            lastSettledSourceObservationMs = nowMs
            full = captureCleanSourceFrame(shotter, diagId, geometryGeneration, settings)
            val captured = full ?: run {
                // A failed sample proves neither a page turn nor stability.
                settledPagePolicy.pauseObservation(SystemClock.elapsedRealtime())
                return
            }
            if (!captureGeometry.isCurrent(geometryGeneration)) return
            val workBitmap = cropIfNeeded(captured, settings.captureRegion) ?: run {
                invalidateSettledPageWork(diagId, "invalid_region")
                settledPageAnchor = null
                settledPagePolicy.reset()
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
            if (!captureGeometry.isCurrent(geometryGeneration)) return
            if (!settledMode && previousWatch == null) {
                // Bootstrap OCR may take seconds. An animated background must not repeatedly
                // cancel it before any text regions exist. Its result is checked against a
                // fresh source crop before translation/presentation.
                settledPagePolicy.pauseObservation(SystemClock.elapsedRealtime())
                return
            }
            val previousAnchor = settledPageAnchor
            val comparable = previousAnchor?.let { SettledPageVisualPolicy.comparable(it, fingerprint) } ?: true
            val similarity = previousAnchor?.takeIf { comparable }?.let { anchor ->
                SettledPageVisualPolicy.similarity(anchor, fingerprint)
            }
            // Do not mistake an occluded frame (including a full-screen menu) for a new page.
            if (SettledPageVisualPolicy.similarity(fingerprint, fingerprint) == null ||
                (previousAnchor != null && comparable && similarity == null)
            ) {
                settledPagePolicy.pauseObservation(SystemClock.elapsedRealtime())
                logVerticalDiag(diagId, "settled page observe paused reason=source_unavailable")
                return
            }
            val threshold = LoopFrameChangePolicy.normalizeThreshold(settings.loopFrameSimilarityThreshold)
            val sameAsAnchor = LoopRuntimePolicy.sameSourceDuringTranslation(
                mode = settings.loopTriggerMode,
                sameFrame = similarity?.let { it >= threshold } == true,
                sameText = textObservation?.let { it.similarity >= threshold },
            )
            val decision = settledPagePolicy.observe(
                sameAsAnchor = sameAsAnchor,
                contextUnchanged = comparable,
                nowMs = SystemClock.elapsedRealtime(),
                stableDurationMs = settings.loopTextStableDurationMs,
            )
            if (decision.replaceAnchor) {
                settledPageAnchor = fingerprint
                // The local watch must advance with the candidate, otherwise a real edit would
                // forever compare against the previous OCR text and never become stable.
                if (settledTextWatch === previousWatch) settledTextWatch = textObservation?.current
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
            settledPagePolicy.pauseObservation(SystemClock.elapsedRealtime())
            logVerticalDiag(error, diagId, "settled page observation failed; next bounded sample will retry")
        } finally {
            full?.let { if (!it.isRecycled) it.recycle() }
        }
    }

    private fun rememberLoopTextSource(bitmap: Bitmap, blocks: List<TextBlock>, settings: Settings) {
        if (!loopMode) return
        // Ignore numeric clocks/counters and retain samples only, never the source image.
        settledTextWatch = SettledTextWatch.create(
            bitmap,
            settings.sourceObservationSettings().hashCode(),
            blocks.filter { it.text.any(Char::isLetter) }.map {
                val box = it.boundingBox
                LoopTextRect(box.left, box.top, box.right, box.bottom)
            },
        )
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
                val crop = cropIfNeeded(full, settings.captureRegion)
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
        if (valid) {
            rememberLoopTextSource(original, blocks, settings)
            return true
        }
        // The source changed while OCR was running, or validation was intentionally unavailable.
        // Do not commit this captured page or leave its processed hash suppressing the next try.
        resetLegacyLoopCaptureState()
        cancelActiveTranslationBatch("source_changed_after_ocr")
        withContext(Dispatchers.Main.immediate) { overlay?.clear() }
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
                sortTextBlocksForReading(mapped, pending.renderOrientation)
            }
        }
    }

    /** A pending region ends in one of three ways: keep observing, deliver it, or resume full-page OCR. */
    private suspend fun consumePendingRegion(
        image: Bitmap, settings: Settings, diagId: Long, generation: Long, enabled: Boolean,
    ): Boolean {
        if (!enabled) {
            pendingLoopRoiResult = null
            loopRoiTextFallbackActive = false
            return false
        }
        if (loopRoiTextFallbackActive) {
            pendingLoopRoiResult = null
            return false
        }
        val pending = pendingLoopRoiResult ?: return false
        val sample = LoopRoiVisualFingerprintFactory.create(image, pending.roi, settings.sourceObservationSettings().hashCode())
        val observation = sample?.let {
            LoopRoiStabilityPolicy.observe(pending.stabilityState, it, settings.loopFrameSimilarityThreshold,
                settings.loopTextStableDurationMs, SystemClock.elapsedRealtime())
        }
        if (observation?.decision == LoopRoiStabilityDecision.WAIT) {
            pendingLoopRoiResult = pending.copy(stabilityState = observation.state)
            return true
        }
        pendingLoopRoiResult = null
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
            loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(false, LoopRoiFallbackEvent.ENTER)
            return false
        }
        if (!cached && !validateLoopTextSource(image, blocks, settings, diagId, generation)) return true
        rememberLoopTextSource(image, blocks, settings)
        val fingerprint = createLoopFrameFingerprint(image, settings)
        val styles = analyzeAdaptiveOverlayStyles(image, blocks, settings, diagId)
        val duration = if (cached) pending.initialOcrElapsedMs else SystemClock.elapsedRealtime() - started
        // No downstream renderer retains source pixels once presentation styles have been sampled.
        image.recycle()
        deliverStableLoopBlocks(diagId, blocks, settings, pending.renderOrientation, pending.effectiveEngine,
            fingerprint, duration, if (cached) "roi_cached" else "roi_final_ocr", styles)
        return true
    }

    private suspend fun deliverStableLoopBlocks(
        diagId: Long,
        blocks: List<TextBlock>,
        settings: Settings,
        renderOrientation: TextOrientation,
        effectiveEngine: OcrEngineKind,
        currentFingerprint: LoopFrameFingerprint?,
        ocrElapsedMs: Long,
        source: String,
        adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
    ) {
        ensureCurrentTranslationBatch(diagId)
        val normalizedText = LoopFrameChangePolicy.normalizeOcrText(blocks.map { it.text })
        if (blocks.isEmpty() || normalizedText.isEmpty()) {
            logVerticalDiag(diagId, "stop: no OCR blocks source=$source")
            return
        }
        val qualityIssue = findOcrResultQualityIssue(blocks)
        if (qualityIssue != null) {
            logVerticalDiag(
                diagId,
                "stop: unreliable OCR source=$source engine=${effectiveEngine.name} ${qualityIssue.toLogString()}"
            )
            return
        }
        val postOcr = LoopFrameStabilityPolicy.afterOcr(
            state = loopFrameStabilityState,
            current = currentFingerprint,
            trigger = LoopFrameStabilityDecision.PROCESS,
            normalizedOcrText = normalizedText,
            enabled = true,
            skipAlreadyProcessed = settings.loopSkipSimilarFrames,
            stableDurationMs = settings.loopTextStableDurationMs,
            nowElapsedMs = SystemClock.elapsedRealtime(),
        )
        loopFrameStabilityState = postOcr.state
        commitLoopFrame(currentFingerprint, normalizedText)
        if (postOcr.decision != LoopFramePostOcrDecision.TRANSLATE) {
            loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
                loopRoiTextFallbackActive,
                LoopRoiFallbackEvent.TEXT_FINISHED,
            )
            logVerticalDiag(
                diagId,
                "skip stable loop result source=$source relation=${postOcr.textObservation?.relation?.name ?: "none"} " +
                    "similarity=${postOcr.textObservation?.similarity?.toDiagFloat() ?: "n/a"}"
            )
            return
        }
        loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
            loopRoiTextFallbackActive,
            LoopRoiFallbackEvent.TEXT_FINISHED,
        )
        if (logRepository.verboseEnabled) {
            val joined = blocks.mapIndexed { index, block ->
                "#${index + 1} ${block.text}"
            }.joinToString(" | ")
            logRepository.info(
                LogRepository.Category.OCR,
                getString(R.string.log_msg_ocr_results_format, blocks.size, effectiveEngine.name, joined),
                elapsedMs = ocrElapsedMs,
            )
        }
        logVerticalDiag(
            diagId,
            "render stable loop result source=$source engine=${effectiveEngine.name} " +
                "orientation=$renderOrientation blocks=${blocks.size}"
        )
        val redBoxActive = DeveloperOcrDebugPolicy.redBoxActive(
            settings.developerOptionsEnabled,
            settings.ocrRedBoxModeEnabled,
        )
        val debugShouldTranslate = DeveloperOcrDebugPolicy.shouldTranslate(
            settings.developerOptionsEnabled,
            settings.ocrRedBoxModeEnabled,
            settings.ocrRedBoxShowTranslation,
        )
        if (redBoxActive && !debugShouldTranslate) {
            withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                overlay?.showBlocks(blocks.map { it to "" }, renderOrientation, diagnosticId = diagId)
            }
            markLoopResultVisible(diagId)
            return
        }
        val sourcePreservationPlan = sourcePreservationService.plan(blocks, settings)
        if (sourcePreservationPlan.retainedBlocks.isEmpty()) {
            logVerticalDiag(
                diagId,
                "source preservation matched all stable-loop blocks " +
                    "count=${sourcePreservationPlan.preservedIndexes.size} source=$source"
            )
            markLoopResultVisible(diagId)
            return
        }
        val retainedStyles = sourcePreservationPlan.retainedIndexes.mapNotNull(adaptiveStyles::getOrNull)
        if (sourcePreservationPlan.preservedIndexes.isNotEmpty()) {
            logVerticalDiag(
                diagId,
                "source preservation stable-loop matched=${sourcePreservationPlan.preservedIndexes.size} " +
                    "retained=${sourcePreservationPlan.retainedBlocks.size} source=$source"
            )
        }
        when {
            redBoxActive -> renderBlocks(
                sourcePreservationPlan.retainedBlocks,
                settings,
                renderOrientation,
                diagId,
                retainedStyles,
            )
            settings.renderMode == RenderMode.BLOCKS ->
                renderBlocks(
                    sourcePreservationPlan.retainedBlocks,
                    settings,
                    renderOrientation,
                    diagId,
                    retainedStyles,
                )
            else -> renderFloatingWindow(sourcePreservationPlan.retainedBlocks, settings, diagId)
        }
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
        val hidden: Boolean = false,
        val boundsForMask: OverlayCaptureRect? = null,
    )

    private suspend fun prepareFloatingWindowForCapture(
        settings: Settings,
        captureRegion: CaptureRegion?,
        diagId: Long?,
    ): PreparedFloatingWindowCapture {
        val windowState = withContext(Dispatchers.Main) {
            val manager = overlay
            val shown = manager?.isFloatingWindowShown() == true
            shown to manager?.currentFloatingWindowBounds()
        }
        val bounds = windowState.second?.let { rect ->
            OverlayCaptureRect(rect.left, rect.top, rect.right, rect.bottom)
        }
        val action = floatingWindowCaptureAction(
            renderMode = settings.renderMode,
            isFloatingWindowShown = windowState.first,
            autoHideWhenObstructing = settings.floatingWindowAutoHideWhenObstructing,
            windowBounds = bounds,
            captureRegion = captureRegion,
        )
        diagId?.let {
            logVerticalDiag(
                it,
                "floating window capture action=${action.name} " +
                    "autoHide=${settings.floatingWindowAutoHideWhenObstructing} " +
                    "shown=${windowState.first} bounds=$bounds region=${captureRegion.toDiagString()}"
            )
        }
        return when (action) {
            FloatingWindowCaptureAction.NONE -> PreparedFloatingWindowCapture()
            FloatingWindowCaptureAction.PRESERVE_AND_MASK ->
                PreparedFloatingWindowCapture(boundsForMask = bounds)
            FloatingWindowCaptureAction.HIDE_TEMPORARILY -> {
                val hidden = withContext(Dispatchers.Main) {
                    overlay?.setFloatingWindowHiddenForCapture(hidden = true) == true
                }
                if (hidden) {
                    PreparedFloatingWindowCapture(hidden = true)
                } else {
                    // If the window could not be hidden, masking known bounds is safer than
                    // allowing its source/translation text to re-enter OCR.
                    PreparedFloatingWindowCapture(boundsForMask = bounds)
                }
            }
        }
    }

    private suspend fun restoreFloatingWindowAfterCapture(
        preparation: PreparedFloatingWindowCapture,
    ) {
        if (!preparation.hidden) return
        withContext(Dispatchers.Main) {
            overlay?.setFloatingWindowHiddenForCapture(hidden = false)
        }
    }

    private fun elapsedSince(startMs: Long): Long =
        (System.currentTimeMillis() - startMs).coerceAtLeast(0L)

    private suspend fun captureScreenshotWithTiming(
        screenshotter: Screenshotter,
        diagId: Long,
    ): Bitmap? = screenshotLock.withLock { captureScreenshotUnlocked(screenshotter, diagId) }

    /** Caller holds screenshotLock, including any visibility lease around the capture. */
    private suspend fun captureScreenshotUnlocked(
        screenshotter: Screenshotter,
        diagId: Long,
        freshAfterNanos: Long? = null,
    ): Bitmap? {
        val startedAt = SystemClock.elapsedRealtime()
        val bitmap = if (freshAfterNanos == null) screenshotter.capture() else screenshotter.captureAfter(freshAfterNanos)
        val elapsedMs = (SystemClock.elapsedRealtime() - startedAt).coerceAtLeast(0L)
        val wakeContext = performanceDiagnostics.currentWakeContext()
        val wakeSuffix = wakeContext?.let {
            " afterWakeWindow=true wakeAgeMs=${it.wakeAgeMs} " +
                "screenOffMs=${it.screenOffDurationMs ?: -1}"
        }.orEmpty()
        logVerticalDiag(
            diagId,
            "screenshot completed type=${screenshotter.javaClass.simpleName} elapsedMs=$elapsedMs " +
                "success=${bitmap != null}$wakeSuffix",
        )
        if (bitmap != null) {
            performanceDiagnostics.observe(
                stage = RuntimePerformanceStage.CAPTURE,
                operationKey = RuntimePerformanceKeyPolicy.bitmap(
                    operation = screenshotter.javaClass.simpleName,
                    width = bitmap.width,
                    height = bitmap.height,
                ),
                elapsedMs = elapsedMs,
            )
        }
        return bitmap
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

    // Moving the control does not change capture coordinates, OCR or translation. Its screen
    // pixels are hidden by the lease; a position save must not discard a user's displayed result.
    private fun Settings.sourceObservationSettings(): Settings = copy(floatingButtonX = -1, floatingButtonY = -1)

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
        if (MainCaptureUiVisibility.snapshot().visible) {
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
            val workBitmap = cropIfNeeded(full, region) ?: run {
                logVerticalDiag(diagId, "crop skipped: invalid bitmap from region=${region.toDiagString()}")
                full.recycle()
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
                val textObservation = settledTextWatch?.observe(workBitmap, contextId)
                val threshold = LoopFrameChangePolicy.normalizeThreshold(settings.loopFrameSimilarityThreshold)
                if (textObservation != null && textObservation.similarity < threshold) {
                    // A proven source-pixel edit is not OCR spelling jitter. Forget the old
                    // processed-text anchor so a short edit of a long paragraph can translate.
                    resetLegacyLoopCaptureState()
                    settledTextWatch = textObservation.current
                    logVerticalDiag(diagId, "automatic source text changed; processed anchors reset")
                }
                settledPageAnchor = LoopFrameFingerprintFactory.createObservation(workBitmap, contextId, emptyList())
                settledPagePolicy.observe(
                    sameAsAnchor = false,
                    contextUnchanged = false,
                    nowMs = SystemClock.elapsedRealtime(),
                    stableDurationMs = settings.loopTextStableDurationMs,
                )
                if (textObservation != null) settledTextWatch = textObservation.current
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
            val forceTextStabilityFallback = loopRoiTextFallbackActive
            val currentLoopFingerprint = createLoopFrameFingerprint(workBitmap, settings)
            val stabilityResult = if (forceTextStabilityFallback) {
                null
            } else currentLoopFingerprint?.let { current ->
                LoopFrameStabilityPolicy.beforeOcr(
                    state = loopFrameStabilityState,
                    current = current,
                    enabled = smartLoopEnabled,
                    allowTextStabilityProbe = allowsFrequentTextStabilityProbe(
                        settings.ocrEngine,
                        isEndToEnd,
                    ),
                    skipAlreadyProcessed = settings.loopSkipSimilarFrames,
                    stableDurationMs = settings.loopTextStableDurationMs,
                    nowElapsedMs = SystemClock.elapsedRealtime(),
                )
            }
            stabilityResult?.let { loopFrameStabilityState = it.state }
            val stabilityTrigger = when {
                forceTextStabilityFallback -> LoopFrameStabilityDecision.PROBE_TEXT_STABILITY
                stabilityResult != null -> stabilityResult.decision
                else -> LoopFrameStabilityDecision.PROCESS
            }
            if (stabilityTrigger == LoopFrameStabilityDecision.WAIT_FOR_STABLE_FRAME ||
                stabilityTrigger == LoopFrameStabilityDecision.SKIP_ALREADY_PROCESSED
            ) {
                logVerticalDiag(
                    diagId,
                    "skip loop frame stability=${stabilityTrigger.name} " +
                        "waitMs=${settings.loopTextStableDurationMs}"
                )
                workBitmap.recycle()
                return
            }

            val loopPreOcrResult = currentLoopFingerprint?.let { current ->
                LoopFrameChangePolicy.beforeOcr(
                    previous = previousLoopFingerprint,
                    current = current,
                    enabled = settings.loopSkipSimilarFrames,
                    similarityThreshold = settings.loopFrameSimilarityThreshold,
                )
            } ?: LoopFramePreOcrResult(LoopFramePreOcrDecision.PROCESS)
            if (loopPreOcrResult.decision == LoopFramePreOcrDecision.SKIP_EXACT_FRAME) {
                logVerticalDiag(diagId, "skip loop frame reason=exact_hash similarity=1.000")
                Timber.i("Skip loop frame: exact hash match")
                workBitmap.recycle()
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
            val ocrStartedAt = System.currentTimeMillis()
            if (isEndToEnd) {
                val translatedBlocks = try {
                    retryCurrentPageRequest(
                        retryEnabled = loopMode && settings.retryFailedTranslation,
                        ensureCurrent = {
                            ensureCurrentTranslationBatch(diagId)
                            ensureCurrentSettledPage(settledPageRevision)
                        },
                        onRetry = { error, delayMs ->
                            logVerticalDiag(error, diagId, "imageTranslation recovery delayMs=$delayMs")
                            val message = getString(R.string.toast_ocr_failed_format,
                                settings.translatorEngine.name, shortError(error))
                            mainScope.launch {
                                if (translationBatchGate.accepts(diagId) && captureGeometry.acceptsBatch(diagId)) {
                                    overlay?.showErrorHint(message)
                                }
                            }
                        },
                    ) { translator.ocrAndTranslate(workBitmap, settings) }
                } catch (ce: kotlinx.coroutines.CancellationException) {
                    workBitmap.recycle()
                    throw ce
                } catch (t: Throwable) {
                    Timber.w(t, "End-to-end OCR+translate failed")
                    logRepository.error(
                        LogRepository.Category.OCR,
                        getString(R.string.log_msg_ocr_failed_format, settings.translatorEngine.name),
                        t,
                        elapsedMs = elapsedSince(ocrStartedAt)
                    )
                    val msg = getString(R.string.toast_ocr_failed_format, settings.translatorEngine.name, shortError(t))
                    mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(msg) }
                    workBitmap.recycle()
                    return
                }
                ensureCurrentTranslationBatch(diagId)
                if (!validateLoopTextSource(workBitmap, translatedBlocks.map { it.first }, settings, diagId, geometryGeneration)) {
                    return
                }
                rememberLoopTextSource(workBitmap, translatedBlocks.map { it.first }, settings)
                val adaptiveStyles = analyzeAdaptiveOverlayStyles(
                    workBitmap,
                    translatedBlocks.map { it.first },
                    settings,
                    diagId,
                )
                workBitmap.recycle()
                ensureCurrentTranslationBatch(diagId)
                ensureCurrentSettledPage(settledPageRevision)
                val normalizedEndToEndText = LoopFrameChangePolicy.normalizeOcrText(
                    translatedBlocks.map { (block, _) -> block.text }
                )
                val endToEndStability = LoopFrameStabilityPolicy.afterOcr(
                    state = loopFrameStabilityState,
                    current = currentLoopFingerprint,
                    trigger = stabilityTrigger,
                    normalizedOcrText = normalizedEndToEndText,
                    enabled = smartLoopEnabled,
                    skipAlreadyProcessed = settings.loopSkipSimilarFrames,
                    stableDurationMs = settings.loopTextStableDurationMs,
                    nowElapsedMs = SystemClock.elapsedRealtime(),
                )
                loopFrameStabilityState = endToEndStability.state
                commitLoopFrame(
                    currentLoopFingerprint,
                    normalizedEndToEndText,
                )
                logVerticalTranslatedBlocks(diagId, "endToEnd", translatedBlocks)
                if (translatedBlocks.isNotEmpty()) {
                    if (logRepository.verboseEnabled) {
                        val joined = translatedBlocks.mapIndexed { i, (b, dst) ->
                            "#${i + 1} ${b.text} → $dst"
                        }.joinToString(" | ")
                        logRepository.info(
                            LogRepository.Category.OCR,
                            "[${settings.translatorEngine.name}] ${translatedBlocks.size} 段: $joined",
                            elapsedMs = elapsedSince(ocrStartedAt),
                        )
                    }
                } else {
                    logRepository.info(
                        LogRepository.Category.OCR,
                        "[${settings.translatorEngine.name}] 无识别结果",
                        elapsedMs = elapsedSince(ocrStartedAt)
                    )
                    return
                }
                renderTranslatedBlocks(
                    translatedBlocks,
                    settings,
                    diagId,
                    translationElapsedMs = elapsedSince(ocrStartedAt),
                    adaptiveStyles = adaptiveStyles,
                )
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
            val contentRotationDegrees = recognizedPage.rotation
            val recognizedReadingOrientation = recognizedPage.readingOrder
            val renderOrientation = recognizedPage.presentation
            val orderedRawBlocks = recognizedPage.recognized
            val blocks = recognizedPage.displayBlocks
            val ocrElapsedMs = elapsedSince(ocrStartedAt)
            val normalizedLoopOcrText = LoopFrameChangePolicy.normalizeOcrText(blocks.map { it.text })
            if (blocks.isEmpty()) {
                workBitmap.recycle()
                val emptyStability = LoopFrameStabilityPolicy.afterOcr(
                    state = loopFrameStabilityState,
                    current = currentLoopFingerprint,
                    trigger = stabilityTrigger,
                    normalizedOcrText = normalizedLoopOcrText,
                    enabled = smartLoopEnabled,
                    skipAlreadyProcessed = settings.loopSkipSimilarFrames,
                    stableDurationMs = settings.loopTextStableDurationMs,
                    nowElapsedMs = SystemClock.elapsedRealtime(),
                )
                loopFrameStabilityState = emptyStability.state
                commitLoopFrame(currentLoopFingerprint, normalizedLoopOcrText)
                logVerticalDiag(diagId, "stop: no OCR blocks")
                logRepository.info(
                    LogRepository.Category.OCR,
                    getString(R.string.log_msg_ocr_no_result_format, effectiveEngine.name),
                    elapsedMs = ocrElapsedMs
                )
                val message = getString(R.string.ocr_no_text_help)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(message, durationMs = 12_000L) }
                return
            }
            val qualityIssue = findOcrResultQualityIssue(blocks)
            if (qualityIssue != null) {
                workBitmap.recycle()
                val message = getString(R.string.toast_ocr_unreliable_result)
                logVerticalDiag(
                    diagId,
                    "stop: unreliable OCR engine=${effectiveEngine.name} ${qualityIssue.toLogString()}"
                )
                Timber.tag("OcrQuality").i(
                    "unreliable result engine=%s %s",
                    effectiveEngine.name,
                    qualityIssue.toLogString()
                )
                logRepository.warn(LogRepository.Category.OCR, message, elapsedMs = ocrElapsedMs)
                mainScope.launch { if (captureGeometry.acceptsBatch(diagId)) overlay?.showErrorHint(message) }
                return
            }
            if (loopMode) {
                ensureCurrentSettledPage(settledPageRevision)
                rememberLoopTextSource(workBitmap, blocks, settings)
                logVerticalDiag(diagId, "settled text watch regions=${settledTextWatch?.regionCount ?: 0}")
            }
            val shouldSeedLoopRoi = roiOptimizationEnabled &&
                !forceTextStabilityFallback &&
                stabilityTrigger == LoopFrameStabilityDecision.PROBE_TEXT_STABILITY &&
                pendingLoopRoiResult == null
            if (shouldSeedLoopRoi) {
                val roi = selectLoopTextRoi(blocks, workBitmap, settings.loopTextRegionMode)
                val roiFingerprint = roi?.let { selected ->
                    LoopRoiVisualFingerprintFactory.create(
                        bitmap = workBitmap,
                        roi = selected,
                        contextId = settings.sourceObservationSettings().hashCode(),
                    )
                }
                if (roi != null && roiFingerprint != null) {
                    val roiBlocks = blocks.filter { block ->
                        val box = block.boundingBox
                        LoopTextRoiPolicy.containsCenter(
                            roi = roi,
                            candidate = LoopTextRect(box.left, box.top, box.right, box.bottom),
                        )
                    }
                    if (roiBlocks.isEmpty()) {
                        logVerticalDiag(diagId, "selected ROI contains no OCR blocks; fallback to OCR text stability")
                    } else {
                        val cachedBlocks = if (settings.loopTranslateRegionOnly) roiBlocks else blocks
                        pendingLoopRoiResult = PendingLoopRoiResult(
                            blocks = cachedBlocks.map { block ->
                                block.copy(
                                    boundingBox = Rect(block.boundingBox),
                                    sourceBoxes = block.sourceBoxes.map(::Rect),
                                )
                            },
                            renderOrientation = renderOrientation,
                            effectiveEngine = effectiveEngine,
                            roi = roi,
                            stabilityState = LoopRoiStabilityPolicy.start(
                                fingerprint = roiFingerprint,
                                nowElapsedMs = SystemClock.elapsedRealtime(),
                            ),
                            initialOcrElapsedMs = ocrElapsedMs,
                        )
                        logVerticalDiag(
                            diagId,
                            "seed ROI from first OCR mode=${settings.loopTextRegionMode.name} roi=$roi " +
                                "blocks=${cachedBlocks.size}/${blocks.size} regionOnly=${settings.loopTranslateRegionOnly} " +
                                "textLen=${LoopFrameChangePolicy.normalizeOcrText(roiBlocks.map { it.text }).length} " +
                                "next=visual_stability"
                        )
                        workBitmap.recycle()
                        return
                    }
                }
                loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
                    loopRoiTextFallbackActive,
                    LoopRoiFallbackEvent.ENTER,
                )
                logVerticalDiag(diagId, "first OCR produced no usable ROI; fallback to OCR text stability")
            }
            val delayedMaskCoordinateScale = if (settings.preprocess.upscale2x) 2f else 1f
            val delayedMaskOriginalDisplayWidth = workBitmap.width
            val delayedMaskOriginalDisplayHeight = workBitmap.height
            val delayedMaskOriginalImageWidth =
                (delayedMaskOriginalDisplayWidth * delayedMaskCoordinateScale).toInt()
            val delayedMaskOriginalImageHeight =
                (delayedMaskOriginalDisplayHeight * delayedMaskCoordinateScale).toInt()
            val delayedMaskOcrImageWidth = (
                CaptureContentOrientationPolicy.rotatedWidth(
                    workBitmap.width,
                    workBitmap.height,
                    contentRotationDegrees,
                ) * delayedMaskCoordinateScale
            ).toInt()
            val delayedMaskOcrImageHeight = (
                CaptureContentOrientationPolicy.rotatedHeight(
                    workBitmap.width,
                    workBitmap.height,
                    contentRotationDegrees,
                ) * delayedMaskCoordinateScale
            ).toInt()
            val postOcrStability = LoopFrameStabilityPolicy.afterOcr(
                state = loopFrameStabilityState,
                current = currentLoopFingerprint,
                trigger = stabilityTrigger,
                normalizedOcrText = normalizedLoopOcrText,
                enabled = smartLoopEnabled,
                skipAlreadyProcessed = settings.loopSkipSimilarFrames,
                stableDurationMs = settings.loopTextStableDurationMs,
                nowElapsedMs = SystemClock.elapsedRealtime(),
            )
            loopFrameStabilityState = postOcrStability.state
            when (postOcrStability.decision) {
                LoopFramePostOcrDecision.WAIT_FOR_STABLE_TEXT -> {
                    val textObservation = postOcrStability.textObservation
                    logVerticalDiag(
                        diagId,
                        "wait for stable OCR text len=${normalizedLoopOcrText.length} " +
                            "waitMs=${settings.loopTextStableDurationMs} " +
                            "fallbackActive=$loopRoiTextFallbackActive " +
                            "relation=${textObservation?.relation?.name ?: "none"} " +
                            "similarity=${textObservation?.similarity?.toDiagFloat() ?: "n/a"}"
                    )
                    loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
                        loopRoiTextFallbackActive,
                        LoopRoiFallbackEvent.TEXT_STILL_WAITING,
                    )
                    workBitmap.recycle()
                    return
                }
                LoopFramePostOcrDecision.SKIP_ALREADY_PROCESSED -> {
                    loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
                        loopRoiTextFallbackActive,
                        LoopRoiFallbackEvent.TEXT_FINISHED,
                    )
                    commitLoopFrame(currentLoopFingerprint, normalizedLoopOcrText)
                    val textObservation = postOcrStability.textObservation
                    logVerticalDiag(
                        diagId,
                        "skip already processed stable OCR text " +
                            "relation=${textObservation?.relation?.name ?: "none"} " +
                            "similarity=${textObservation?.similarity?.toDiagFloat() ?: "n/a"}"
                    )
                    workBitmap.recycle()
                    return
                }
                LoopFramePostOcrDecision.TRANSLATE -> {
                    loopRoiTextFallbackActive = LoopRoiFallbackPolicy.transition(
                        loopRoiTextFallbackActive,
                        LoopRoiFallbackEvent.TEXT_FINISHED,
                    )
                }
            }
            val skipRepeatedTranslation = LoopFrameChangePolicy.shouldSkipTranslation(
                preOcrDecision = loopPreOcrResult.decision,
                previousOcrText = previousLoopOcrText,
                currentOcrText = normalizedLoopOcrText,
            )
            commitLoopFrame(currentLoopFingerprint, normalizedLoopOcrText)
            if (skipRepeatedTranslation) {
                logVerticalDiag(
                    diagId,
                    "skip loop translation reason=same_ocr_text " +
                        "similarity=${loopPreOcrResult.similarity ?: 0f}"
                )
                Timber.i("Skip loop translation: similar frame has unchanged OCR text")
                workBitmap.recycle()
                return
            }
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
                logVerticalDiag(diagId, "render OCR debug boxes without translation")
                workBitmap.recycle()
                withContext(Dispatchers.Main) {
                    ensureCurrentTranslationBatch(diagId)
                    overlay?.showBlocks(
                        blocks.map { it to "" },
                        renderOrientation,
                        diagnosticId = diagId,
                    )
                }
                markLoopResultVisible(diagId)
                return
            }
            val sourcePreservationPlan = sourcePreservationService.plan(blocks, settings)
            val retainedTranslationBlocks = sourcePreservationPlan.retainedBlocks
            val mergeAllFloating = PageTranslationGroupingPolicy.shouldMergeAll(
                presentation = settings.renderMode,
                mergeAdjacentBlocks = settings.mergeAdjacentBlocks,
                mergeStrength = settings.mergeStrength,
            )
            val translationBlocks = if (mergeAllFloating) {
                sortTextBlocksForMergedPage(
                    retainedTranslationBlocks,
                    recognizedReadingOrientation,
                ).also { ordered ->
                    logVerticalBlocks(diagId, "mergeAll pageReadingOrder", ordered)
                }
            } else {
                retainedTranslationBlocks
            }
            val translationRequestSettings = prepareVisualTranslationSettings(
                bitmap = workBitmap,
                blocks = translationBlocks,
                settings = settings,
                diagId = diagId,
                origin = "realtime-$diagId",
            )
            val adaptiveStyles = analyzeAdaptiveOverlayStyles(
                workBitmap,
                translationBlocks,
                settings,
                diagId,
            )
            workBitmap.recycle()
            ensureCurrentTranslationBatch(diagId)
            ensureCurrentSettledPage(settledPageRevision)
            if (translationBlocks.isEmpty()) {
                logVerticalDiag(
                    diagId,
                    "source preservation matched all blocks count=${sourcePreservationPlan.preservedIndexes.size}"
                )
                markLoopResultVisible(diagId)
                return
            }
            if (sourcePreservationPlan.preservedIndexes.isNotEmpty()) {
                logVerticalDiag(
                    diagId,
                    "source preservation matched=${sourcePreservationPlan.preservedIndexes.size} " +
                        "retained=${translationBlocks.size}"
                )
            }
            logVerticalDiag(
                diagId,
                "render mode=${settings.renderMode.name} recognizedOrientation=$recognizedReadingOrientation " +
                    "renderOrientation=$renderOrientation blocks=${translationBlocks.size}"
            )
            val delayedMaskRenderSession = if (
                supportsShapeAwareBubblePatches(effectiveEngine) &&
                mangaOcrEngine.isShapeAwareRenderingEnabled(settings) &&
                settings.renderMode == RenderMode.BLOCKS &&
                adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode) &&
                !redBoxActive
            ) {
                val maskCoordinateBlocks = CaptureContentOrientationPolicy.mapBlocksToOcr(
                    blocks = translationBlocks,
                    originalWidth = delayedMaskOriginalDisplayWidth,
                    originalHeight = delayedMaskOriginalDisplayHeight,
                    counterClockwiseDegrees = contentRotationDegrees,
                )
                val claimedBatch = mangaOcrEngine.claimDelayedMaskDebugBatch(
                    imageWidth = delayedMaskOcrImageWidth,
                    imageHeight = delayedMaskOcrImageHeight,
                    coordinateScale = delayedMaskCoordinateScale,
                    blocks = maskCoordinateBlocks,
                )
                // Prepare masks in the bitmap space that produced them. The session restores
                // complete patches (bounds AND pixels) to capture space at the display boundary.
                claimedBatch?.let { batch ->
                    DelayedMaskRenderSession(
                        batch = batch,
                        originalImageWidth = delayedMaskOriginalImageWidth,
                        originalImageHeight = delayedMaskOriginalImageHeight,
                        counterClockwiseDegrees = contentRotationDegrees,
                    )
                }
            } else {
                null
            }
            delayedMaskRenderSession?.let { session ->
                logVerticalDiag(
                    diagId,
                    "delayed mask debug claimed blocks=${session.batch.blockCount} " +
                        "ocrImage=${delayedMaskOcrImageWidth}x$delayedMaskOcrImageHeight " +
                        "displayImage=${delayedMaskOriginalImageWidth}x$delayedMaskOriginalImageHeight " +
                        "rotation=$contentRotationDegrees"
                )
            }
            when {
                redBoxActive -> renderBlocks(
                    translationBlocks,
                    translationRequestSettings,
                    renderOrientation,
                    diagId,
                    adaptiveStyles,
                    delayedMaskRenderSession,
                )
                settings.renderMode == RenderMode.BLOCKS ->
                    renderBlocks(
                        translationBlocks,
                        translationRequestSettings,
                        renderOrientation,
                        diagId,
                        adaptiveStyles,
                        delayedMaskRenderSession,
                    )
                else -> renderFloatingWindow(translationBlocks, translationRequestSettings, diagId)
            }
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
                    if (captureAttemptStarted) {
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

    private data class RecognizedCapturePage(
        val recognized: List<TextBlock>,
        val displayBlocks: List<TextBlock>,
        val readingOrder: TextOrientation,
        val presentation: TextOrientation,
        val rotation: Int,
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
                        } catch (cancelled: CancellationException) {
                            throw cancelled
                        } catch (failure: Exception) {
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
                return RecognizedCapturePage(ordered, display, reading, presentation, rotation)
            } finally {
                if (preprocessed !== upright) preprocessed.recycle()
            }
        } finally {
            if (upright !== image) upright.recycle()
        }
    }

    private fun cropIfNeeded(src: Bitmap, region: CaptureRegion?): Bitmap? {
        if (region == null || !region.isValid()) return src
        val l = region.left.coerceIn(0, src.width)
        val t = region.top.coerceIn(0, src.height)
        val r = region.right.coerceIn(0, src.width)
        val b = region.bottom.coerceIn(0, src.height)
        if (r - l <= 8 || b - t <= 8) return src
        return Bitmap.createBitmap(src, l, t, r - l, b - t)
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
        bitmap: Bitmap,
        blocks: List<TextBlock>,
        settings: Settings,
        diagId: Long?,
    ): List<AdaptiveOverlayStyle> {
        if (!adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode) ||
            blocks.isEmpty()
        ) return emptyList()

        val startedAt = SystemClock.elapsedRealtimeNanos()
        val styles = runCatching {
            AdaptiveOverlayStyleAnalyzer.analyze(
                bitmap = bitmap,
                blocks = blocks,
                scaledDensity = resources.displayMetrics.density * resources.configuration.fontScale,
            )
        }.getOrElse { error ->
            Timber.tag("AdaptiveStyle").w(error, "Adaptive style analysis failed; use safe overlay fallback")
            diagId?.let {
                logVerticalDiag(error, it, "adaptive style analysis failed; use safe overlay fallback")
            }
            emptyList()
        }
        val elapsedMs = (SystemClock.elapsedRealtimeNanos() - startedAt) / 1_000_000.0
        val fallbackCount = styles.count { it.usedFallback }
        val summary = "adaptive style analyzed blocks=${styles.size} fallbacks=$fallbackCount " +
            "elapsedMs=${String.format(Locale.US, "%.2f", elapsedMs)}"
        if (diagId != null) logVerticalDiag(diagId, summary) else Timber.tag("AdaptiveStyle").i(summary)
        return styles
    }

    /**
     * 端到端引擎（有道图片翻译）专用渲染：bitmap → 已经带译文的 box 列表，无需再调翻译。
     * 直接按 renderMode 一次性吐到 overlay。每段原文/译文写一条 LogRepository pair。
     */
    private suspend fun renderTranslatedBlocks(
        items: List<Pair<TextBlock, String>>,
        settings: Settings,
        diagId: Long? = null,
        translationElapsedMs: Long? = null,
        adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
    ) {
        val recognizedOrientation = resolveTextBlockReadingOrientation(
            items.map { it.first },
        )
        val translationOutput = resolveTranslationOutputSettings(
            settings.translationOutputFollowRecognition,
            settings.translationOutputLayout,
            settings.translationOutputDirection,
        )
        val outputOrientation = TranslationOutputOrientationPolicy.resolve(
            recognized = recognizedOrientation,
            followRecognition = translationOutput.followRecognition,
            layout = translationOutput.layout,
            direction = translationOutput.direction,
        )
        diagId?.let { logVerticalTranslatedBlocks(it, "renderTranslatedBlocks", items) }
        items.forEach { (b, dst) ->
            logRepository.pair(
                LogRepository.Category.TRANSLATE,
                b.text,
                dst,
                elapsedMs = translationElapsedMs
            )
        }
        when {
            DeveloperOcrDebugPolicy.redBoxActive(
                settings.developerOptionsEnabled,
                settings.ocrRedBoxModeEnabled,
            ) -> withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                overlay?.showBlocks(
                    items,
                    outputOrientation,
                    diagnosticId = diagId,
                    followBlockOrientations = translationOutput.followRecognition,
                )
            }
            settings.renderMode == RenderMode.BLOCKS -> withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                overlay?.showBlocks(
                    items,
                    outputOrientation,
                    diagnosticId = diagId,
                    adaptiveStyles = adaptiveStyles,
                    followBlockOrientations = translationOutput.followRecognition,
                )
            }
            else -> withContext(Dispatchers.Main) {
                ensureCurrentTranslationBatch(diagId)
                overlay?.showFullScreen(items.map { (b, dst) -> b.text to dst })
            }
        }
        markLoopResultVisible(diagId)
    }

    private data class PageTranslationPlan(
        val units: List<PageTranslationUnit>,
        val contextualSettings: Settings,
        val reusedTranslationsByIndex: Map<Int, String>,
        val useBatch: Boolean,
        val structuredContextBatch: Boolean,
        val contextModeName: String,
        val presentation: RenderMode,
        val historySession: DialogueHistorySession,
    )

    private fun preparePageTranslationPlan(
        blocks: List<TextBlock>,
        settings: Settings,
        presentation: RenderMode,
        diagId: Long?,
    ): PageTranslationPlan {
        val routing = translator as? RoutingTranslator
        val prefersBatch = routing?.prefersBatchFor(settings) ?: translator.prefersBatch
        val mergeAllFloating = PageTranslationGroupingPolicy.shouldMergeAll(
            presentation = presentation,
            mergeAdjacentBlocks = settings.mergeAdjacentBlocks,
            mergeStrength = settings.mergeStrength,
        )
        val units = planPageTranslationUnits(
            blocks = blocks,
            presentation = presentation,
            mergeAdjacentBlocks = settings.mergeAdjacentBlocks,
            mergeStrength = settings.mergeStrength,
        )
        val historySession = when (presentation) {
            RenderMode.BLOCKS -> dialogueHistorySession
            RenderMode.FLOATING_WINDOW -> floatingDialogueHistorySession
        }
        val effectiveContextMode = DialogueTranslationContextPolicy.effectiveMode(settings)
        val contextKey = DialogueTranslationContextPolicy.contextKey(settings)
        val previousFrame = PageTranslationPresentationTextPolicy.normalizeHistory(
            presentation,
            historySession.historyFor(contextKey),
        )
        val reusedTranslationsByIndex = ContinuousTranslationReusePolicy.plan(
            mode = effectiveContextMode,
            current = units,
            previous = previousFrame,
        )
        val structuredContextBatch = StructuredContextBatchSelectionPolicy.shouldUse(
            mode = effectiveContextMode,
            unitCount = units.size,
            engineSupportsStructuredBatch = routing?.supportsStructuredContextBatchFor(settings)
                ?: translator.supportsStructuredContextBatch,
            forceSingleVisualBatch = settings.runtimeTranslationVisualContext != null,
        )
        val plan = PageTranslationPlan(
            units = units,
            contextualSettings = DialogueTranslationContextPolicy.contextualize(
                settings = settings,
                currentSources = units.map(PageTranslationUnit::sourceText),
                historySession = historySession,
                availableHistory = previousFrame,
                singleMergedFloating = mergeAllFloating,
            ),
            reusedTranslationsByIndex = reusedTranslationsByIndex,
            useBatch = prefersBatch || structuredContextBatch,
            structuredContextBatch = structuredContextBatch,
            contextModeName = effectiveContextMode.name,
            presentation = presentation,
            historySession = historySession,
        )
        diagId?.let { id ->
            logVerticalDiag(
                id,
                "pageTranslation plan presentation=${presentation.name} " +
                    "useBatch=${plan.useBatch} engine=${settings.translatorEngine.name} " +
                    "structuredContextBatch=${plan.structuredContextBatch} " +
                    "streaming=${settings.streamingTranslate} unitSource=OCR_FINAL " +
                    "contextMode=${plan.contextModeName} blocks=${blocks.size} units=${units.size} " +
                    "configuredMerge=${settings.mergeAdjacentBlocks} " +
                    "floatingMergeAll=$mergeAllFloating " +
                    "visual=${settings.runtimeTranslationVisualContext != null} " +
                    "reused=${reusedTranslationsByIndex.size} pending=${units.size - reusedTranslationsByIndex.size}"
            )
            units.forEachIndexed { index, unit ->
                logVerticalDiag(
                    id,
                    "pageContextUnit#${index + 1} " +
                        "blocks=${unit.blockIndexes.map { it + 1 }} " +
                        "src=${unit.sourceText.toDiagText()}"
                )
            }
        }
        return plan
    }

    private suspend fun lookupFloatingEnglishWord(word: String): FloatingWordLookupOutcome {
        val settings = settingsRepository.get()
        if (!settings.dictionaryTapLookupEnabled) {
            return FloatingWordLookupOutcome(word, null, null, null)
        }
        val startedAt = SystemClock.elapsedRealtime()
        val outcome = floatingWordLookupCoordinator.execute(word, settings)
        logVerticalDiag(
            captureSequence.get(),
            "floatingWord lookup word=${word.toDiagText()} success=${outcome.hasDetails} " +
                "dictionary=${outcome.wordResult != null} elapsedMs=${SystemClock.elapsedRealtime() - startedAt}",
        )
        return outcome
    }

    private fun showFloatingEnglishWordDetails(outcome: FloatingWordLookupOutcome) {
        val uiRevision = MainCaptureUiVisibility.snapshot().revision
        if (!MainCaptureUiVisibility.allowsPresentation(uiRevision)) return
        floatingWordDetailsJob?.cancel()
        val requestId = ++floatingWordDetailsRequestId
        floatingWordDetailsJob = scope.launch {
            val storedSettings = settingsRepository.get()
            if (!storedSettings.dictionaryTapLookupEnabled) return@launch
            val settings = storedSettings.forFloatingEnglishWordLookup()
            val diagId = captureSequence.incrementAndGet()
            val sourceSpeech = wordSelectTtsAction(
                settings = settings.copy(targetLang = "en"),
                diagId = diagId,
                role = "floating_word_source",
                playbackId = "floating-word:$diagId:source",
            )
            val translationSpeech = wordSelectTtsAction(
                settings = settings,
                diagId = diagId,
                role = "floating_word_translation",
                playbackId = "floating-word:$diagId:translation",
            )
            val dictionarySpeech = wordSelectTtsAction(
                settings = settings,
                diagId = diagId,
                role = "floating_word_dictionary",
                playbackId = "floating-word:$diagId:dictionary",
            )
            val loadingContent = floatingWordDetailsContent(
                completed = false,
                wordResult = null,
                failed = false,
                failedLabel = getString(R.string.floating_word_lookup_failed),
                notFoundLabel = getString(R.string.floating_word_lookup_not_found),
            )
            withContext(Dispatchers.Main) {
                if (requestId != floatingWordDetailsRequestId || !MainCaptureUiVisibility.allowsPresentation(uiRevision)) return@withContext
                translationBlockCopyOverlay?.dismiss()
                val card = translationCard ?: TranslationCardOverlay(
                    context = this@CaptureService,
                    onDismissed = {
                        ttsEngine.stop()
                        if (!dev.clickn.translate.data.CompanionPrefs.keepVisible(this@CaptureService)) floatingButton?.hide()
                    },
                ).also { translationCard = it }
                card.show(
                    sourceText = outcome.word,
                    translation = loadingContent.translation,
                    wordResult = loadingContent.wordResult,
                    settings = settings,
                    loading = loadingContent.loading,
                    onSpeakSource = sourceSpeech,
                    onSpeakTranslation = translationSpeech,
                    onSpeakDictionary = dictionarySpeech,
                    onCorrectTranslation = { source, translation ->
                        showTranslationCorrection(
                            TranslationCorrectionRequest(source, translation)
                        )
                    },
                    onEnglishWordTapped = if (settings.dictionaryTapLookupEnabled) {
                        { word, anchor ->
                            lookupEnglishWordInTranslationCard(card, word, anchor, settings)
                        }
                    } else null,
                )
            }
            val fullStartedAt = SystemClock.elapsedRealtime()
            val fullOutcome = try {
                floatingWordLookupCoordinator.executeFull(outcome.word, settings)
            } catch (cancellation: CancellationException) {
                throw cancellation
            } catch (error: Throwable) {
                FloatingWordLookupOutcome(outcome.word, null, null, error)
            }
            fullOutcome.error?.let { error ->
                Timber.w(error, "Floating word full dictionary lookup failed")
                logVerticalDiag(
                    diagId,
                    "floatingWord full dictionary failed error=${shortError(error)}",
                )
            }
            val fullResult = fullOutcome.wordResult
            logVerticalDiag(
                diagId,
                "floatingWord full dictionary ready=${fullResult != null} " +
                    "elapsedMs=${SystemClock.elapsedRealtime() - fullStartedAt}",
            )
            if (requestId != floatingWordDetailsRequestId) return@launch
            val finalContent = floatingWordDetailsContent(
                completed = true,
                wordResult = fullResult,
                failed = fullOutcome.error != null,
                failedLabel = getString(R.string.floating_word_lookup_failed),
                notFoundLabel = getString(R.string.floating_word_lookup_not_found),
            )
            withContext(Dispatchers.Main) {
                if (requestId != floatingWordDetailsRequestId || !MainCaptureUiVisibility.allowsPresentation(uiRevision)) return@withContext
                translationCard?.updateWordDetailsForSource(outcome.word, finalContent)
            }
        }
    }

    private fun lookupEnglishWordInTranslationCard(
        card: TranslationCardOverlay,
        word: String,
        anchorInWindow: Rect,
        settings: Settings,
    ) {
        translationCardWordLookupJob?.cancel()
        val requestId = ++translationCardWordLookupId
        card.showEnglishWordPreview(
            anchorInWindow = anchorInWindow,
            content = floatingWordPreviewContent(
                word = word,
                translation = null,
                wordResult = null,
                loading = true,
                failed = false,
                loadingLabel = getString(R.string.word_card_loading),
                failedLabel = getString(R.string.floating_word_lookup_failed),
                notFoundLabel = getString(R.string.floating_word_lookup_not_found),
            ),
            settings = settings,
            onSpeak = null,
            onOpenDetails = null,
        )
        translationCardWordLookupJob = scope.launch {
            val outcome = floatingWordLookupCoordinator.execute(word, settings)
            if (requestId != translationCardWordLookupId) return@launch
            val speech = wordSelectTtsAction(
                settings = settings.copy(sourceLang = "en", targetLang = "en"),
                diagId = captureSequence.incrementAndGet(),
                role = "translation_card_word",
                playbackId = "translation-card-word:$requestId",
            )
            withContext(Dispatchers.Main) {
                if (requestId != translationCardWordLookupId || !card.isShown()) return@withContext
                card.showEnglishWordPreview(
                    anchorInWindow = anchorInWindow,
                    content = floatingWordPreviewContent(
                        word = word,
                        translation = outcome.translation,
                        wordResult = outcome.wordResult,
                        loading = false,
                        failed = outcome.error != null,
                        loadingLabel = getString(R.string.word_card_loading),
                        failedLabel = getString(R.string.floating_word_lookup_failed),
                        notFoundLabel = getString(R.string.floating_word_lookup_not_found),
                    ),
                    settings = settings,
                    onSpeak = speech?.let { { it.onToggle(word) } },
                    onOpenDetails = outcome.takeIf(FloatingWordLookupOutcome::hasDetails)?.let {
                        { showFloatingEnglishWordDetails(it) }
                    },
                )
            }
        }
    }

    private suspend fun prepareVisualTranslationSettings(
        bitmap: Bitmap,
        blocks: List<TextBlock>,
        settings: Settings,
        diagId: Long?,
        presentation: RenderMode = settings.renderMode,
        combineIntoSingleOutput: Boolean? = null,
        origin: String,
    ): Settings {
        val combine = combineIntoSingleOutput ?: PageTranslationGroupingPolicy.shouldMergeAll(
            presentation = presentation,
            mergeAdjacentBlocks = settings.mergeAdjacentBlocks,
            mergeStrength = settings.mergeStrength,
        )
        val prepared = withContext(Dispatchers.Default) {
            TranslationVisualContextPreparer.prepare(
                bitmap = bitmap,
                blocks = blocks,
                settings = settings,
                presentation = presentation,
                combineIntoSingleOutput = combine,
                origin = origin,
                debugStore = translationVisualDebugStore,
            )
        }
        val visual = prepared.context
        if (visual == null) {
            if (TranslationVisualContextPolicy.shouldPrepare(settings, presentation)) {
                diagId?.let { logVerticalDiag(it, "visual translation context unavailable; use text only") }
            }
            return prepared.settings
        }
        diagId?.let {
            logVerticalDiag(
                it,
                "visual translation context image=${visual.width}x${visual.height} " +
                    "mime=${visual.mimeType} bytes=${visual.byteCount} sha256=${visual.sha256} " +
                    "items=${visual.items.size} combine=${visual.combineIntoSingleOutput} " +
                    "promptVersion=${visual.promptVersion} " +
                    "debugPath=${prepared.debugArtifact?.absolutePath ?: "none"}",
            )
        }
        return prepared.settings
    }

    private suspend fun renderBlocks(
        blocks: List<TextBlock>,
        settings: Settings,
        orientation: TextOrientation = TextOrientation.HORIZONTAL_LTR,
        diagId: Long? = null,
        adaptiveStyles: List<AdaptiveOverlayStyle> = emptyList(),
        delayedMaskRenderSession: DelayedMaskRenderSession? = null,
    ) {
        val translationOutput = resolveTranslationOutputSettings(
            settings.translationOutputFollowRecognition,
            settings.translationOutputLayout,
            settings.translationOutputDirection,
        )
        val followBlockOrientations = translationOutput.followRecognition
        val delayedLayoutOrientation = TranslationOutputOrientationPolicy.resolve(
            recognized = orientation,
            followRecognition = translationOutput.followRecognition,
            layout = translationOutput.layout,
            direction = translationOutput.direction,
        )
        val preparedDelayedMask = prepareDelayedMaskBeforeTranslation(
            batch = delayedMaskRenderSession?.batch,
            diagId = diagId,
        )
        val preparedDisplayPatches = preparedDelayedMask?.let {
            requireNotNull(delayedMaskRenderSession).mapPatchesToDisplay(it.backgroundPatches)
        }
        val showRecognizedSource = preparedDelayedMask != null
        diagId?.let {
            logVerticalDiag(
                it,
                "renderBlocks show waiting text source=$showRecognizedSource " +
                    "orientation=$orientation count=${blocks.size} " +
                    "followBlockOrientations=$followBlockOrientations"
            )
        }
        // A prepared background already covers the captured glyphs, so the recognized source is a
        // useful pending state. Without a prepared patch, retain the ellipsis to avoid drawing the
        // OCR source on top of the still-visible captured source.
        withContext(Dispatchers.Main) {
            ensureCurrentTranslationBatch(diagId)
            overlay?.showBlocks(
                blocks.map { block -> block to if (showRecognizedSource) block.text else "…" },
                orientation,
                diagnosticId = diagId,
                adaptiveStyles = adaptiveStyles,
                followBlockOrientations = followBlockOrientations,
                pixelMaskPatchPipelineEnabled = delayedMaskRenderSession != null,
                recognizedSourcePending = showRecognizedSource,
            )
            if (preparedDelayedMask != null) {
                overlay?.showShapeAwareBubblePatches(
                    patches = requireNotNull(preparedDisplayPatches),
                    fallbackBlockIndices = preparedDelayedMask.blockIndices,
                    diagnosticId = diagId,
                )
            }
        }
        // Recognition and semantic OCR grouping stay shared. Translation-unit presentation may
        // apply a floating-only grouping policy, while this Blocks path remains one-to-one.
        val pagePlan = preparePageTranslationPlan(blocks, settings, RenderMode.BLOCKS, diagId)
        val translationUnits = pagePlan.units
        val successfulMaskBlockIndices = java.util.concurrent.ConcurrentHashMap.newKeySet<Int>()
        val translatedMaskBlockTexts = java.util.concurrent.ConcurrentHashMap<Int, String>()
        fun recordTranslatedUnit(
            unit: PageTranslationUnit,
            translatedText: String,
        ) {
            pageTranslationRowUpdates(
                translatedText = translatedText,
                unit = unit,
            ).forEach { update ->
                translatedMaskBlockTexts[update.blockIndex] = update.text
            }
        }
        launchPageTranslationExecution(
            pagePlan = pagePlan,
            diagId = diagId,
            prepare = {},
            render = { _, unit, translatedText, _, phase ->
                withContext(Dispatchers.Main) {
                    updateTranslationUnit(
                        unit = unit,
                        translatedText = translatedText,
                        phase = phase,
                        translationBatchId = diagId,
                    )
                }
            },
            publishFailure = { pendingIndexes, error ->
                withContext(Dispatchers.Main) {
                    pendingIndexes.forEach { index ->
                        updateTranslationUnit(
                            unit = translationUnits[index],
                            translatedText = "[!] " + (error.message ?: ""),
                            phase = AdaptiveTextLayoutPhase.FINAL,
                            translationBatchId = diagId,
                        )
                    }
                }
            },
            onAccepted = { _, unit, translatedText ->
                successfulMaskBlockIndices.add(unit.blockIndex)
                recordTranslatedUnit(unit, translatedText)
            },
            onFinished = { completed ->
                finishDelayedMaskDebug(
                    session = delayedMaskRenderSession,
                    prepared = preparedDelayedMask,
                    successfulBlockIndices = successfulMaskBlockIndices,
                    translatedBlockTexts = translatedMaskBlockTexts,
                    outputOrientation = delayedLayoutOrientation,
                    followBlockOrientations = followBlockOrientations,
                    completed = completed,
                    diagId = diagId,
                )
            },
        )
    }

    private suspend fun launchPageTranslationExecution(
        pagePlan: PageTranslationPlan,
        diagId: Long?,
        prepare: suspend (List<String>) -> Unit,
        render: suspend (
            Int,
            PageTranslationUnit,
            String,
            Boolean,
            AdaptiveTextLayoutPhase,
        ) -> Unit,
        publishFailure: suspend (List<Int>, Throwable) -> Unit,
        onAccepted: (Int, PageTranslationUnit, String) -> Unit = { _, _, _ -> },
        onFinished: suspend (Boolean) -> Unit = {},
    ) {
        val translationUnits = pagePlan.units
        val contextualSettings = pagePlan.contextualSettings
        val successfulUnitTranslations = java.util.concurrent.ConcurrentHashMap<Int, String>()
        fun normalizeOutput(text: String): String =
            PageTranslationPresentationTextPolicy.normalize(pagePlan.presentation, text)
        val loopSession = beginLoopTranslation(diagId)
        launchTranslationBatch(diagId) {
            var completed = false
            try {
                prepare(translationUnits.map(PageTranslationUnit::sourceText))
                pagePlan.reusedTranslationsByIndex.forEach { (index, translatedText) ->
                    val unit = translationUnits.getOrNull(index) ?: return@forEach
                    val normalizedText = normalizeOutput(translatedText)
                    render(index, unit, normalizedText, false, AdaptiveTextLayoutPhase.FINAL)
                    successfulUnitTranslations[index] = normalizedText
                    onAccepted(index, unit, normalizedText)
                }
                val completedTranslations = recoverPageTranslations(
                    unitCount = translationUnits.size,
                    initialTranslations = successfulUnitTranslations,
                    retryEnabled = loopMode && contextualSettings.retryFailedTranslation,
                    ensureCurrent = { ensureCurrentTranslationBatch(diagId) },
                    onRetry = { pending, delayMs ->
                        diagId?.let {
                            logVerticalDiag(it, "pageTranslation recovery pending=$pending delayMs=$delayMs")
                        }
                    },
                ) { pendingIndexes, accept ->
                    val pendingUnits = pendingIndexes.map(translationUnits::get)
                    val requestSettings = settingsForPendingPageUnits(contextualSettings, pendingUnits)
                    diagId?.let {
                        logVerticalDiag(
                            it,
                            "pageTranslation attempt pending=${pendingUnits.size} " +
                                "accepted=${translationUnits.size - pendingUnits.size}",
                        )
                    }
                    if (pagePlan.useBatch) {
                        batchTranslatePage(
                            translationUnits = pendingUnits,
                            settings = requestSettings,
                            diagId = diagId,
                            render = { pendingIndex, unit, translatedText, failed, _, _ ->
                                val index = pendingIndexes[pendingIndex]
                                val normalizedText = normalizeOutput(translatedText)
                                render(index, unit, normalizedText, failed, AdaptiveTextLayoutPhase.FINAL)
                                if (!failed) {
                                    accept(index, normalizedText)
                                    onAccepted(index, unit, normalizedText)
                                }
                            },
                            publishFailure = { failedPendingIndexes, error ->
                                publishFailure(failedPendingIndexes.mapNotNull(pendingIndexes::getOrNull), error)
                            },
                        )
                    } else {
                        val translated = translatePageIndividually(
                            translationUnits = pendingUnits,
                            settings = requestSettings,
                            diagId = diagId,
                        ) { pendingIndex, unit, partial, phase ->
                            val index = pendingIndexes[pendingIndex]
                            render(index, unit, normalizeOutput(partial), false, phase)
                        }
                        translated.forEach { (pendingIndex, text) ->
                            val index = pendingIndexes[pendingIndex]
                            val unit = translationUnits[index]
                            val normalizedText = normalizeOutput(text)
                            accept(index, normalizedText)
                            onAccepted(index, unit, normalizedText)
                        }
                    }
                }
                ensureCurrentTranslationBatch(diagId)
                commitDialogueHistoryIfComplete(
                    settings = contextualSettings,
                    units = translationUnits,
                    translationsByIndex = completedTranslations,
                    historySession = pagePlan.historySession,
                    diagId = diagId,
                )
                completed = true
            } finally {
                try {
                    onFinished(completed)
                } finally {
                    finishLoopTranslation(diagId, loopSession)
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
        translationUnits: List<PageTranslationUnit>,
        settings: Settings,
        diagId: Long?,
        render: suspend (
            Int,
            PageTranslationUnit,
            String,
            AdaptiveTextLayoutPhase,
        ) -> Unit,
    ): Map<Int, String> = coroutineScope {
        val successful = java.util.concurrent.ConcurrentHashMap<Int, String>()
        translationUnits.mapIndexed { index, unit ->
            async {
                var finalText: String? = null
                val succeeded = translateOne(
                    unit.sourceText,
                    settings,
                    diagId,
                    index,
                ) { partial, phase ->
                    if (phase == AdaptiveTextLayoutPhase.FINAL) finalText = partial
                    render(index, unit, partial, phase)
                }
                if (succeeded) {
                    finalText?.takeIf(String::isNotBlank)?.let { text ->
                        successful[index] = text
                    }
                }
            }
        }.awaitAll()
        successful.toMap()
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
        translationUnits: List<PageTranslationUnit>,
        settings: Settings,
        diagId: Long? = null,
        prepare: suspend (List<String>) -> Unit = {},
        render: suspend (
            Int,
            PageTranslationUnit,
            String,
            Boolean,
            Long,
            String,
        ) -> Unit,
        publishFailure: suspend (List<Int>, Throwable) -> Unit,
    ) = coroutineScope {
        val sources = translationUnits.map { it.sourceText }
        prepare(sources)
        ensureCurrentTranslationBatch(diagId)
        suspend fun emit(
            index: Int,
            unit: PageTranslationUnit,
            initialOutput: String?,
            elapsedMs: Long,
            phase: String,
        ) {
            ensureCurrentTranslationBatch(diagId)
            val display = resolveTranslationOutput(
                initialOutput = initialOutput,
                source = unit.sourceText,
                settings = settings,
                diagId = diagId,
                label = "pageBatch#${index + 1}",
            )
            ensureCurrentTranslationBatch(diagId)
            diagId?.let { id ->
                logVerticalDiag(
                    id,
                    "pageBatch dst#${index + 1} phase=$phase " +
                        "failed=${display.failed} ${display.text.toDiagText()}"
                )
            }
            render(index, unit, display.text, display.failed, elapsedMs, phase)
            ensureCurrentTranslationBatch(diagId)
            if (display.failed) {
                logRepository.warn(
                    LogRepository.Category.TRANSLATE,
                    getString(R.string.log_msg_translate_failed_format, settings.translatorEngine.name),
                    elapsedMs = elapsedMs,
                )
            } else {
                logRepository.pair(
                    LogRepository.Category.TRANSLATE,
                    unit.sourceText,
                    display.text,
                    elapsedMs = elapsedMs,
                )
            }
        }
        diagId?.let {
            logVerticalDiag(
                it,
                "pageBatch begin engine=${settings.translatorEngine.name} count=${sources.size} " +
                    "${settings.sourceLang}->${settings.targetLang}"
            )
            sources.forEachIndexed { idx, source ->
                logVerticalDiag(it, "pageBatch src#${idx + 1} ${source.toDiagText()}")
            }
        }
        val translateStartedAt = System.currentTimeMillis()
        val translatePerformanceStartedAt = SystemClock.elapsedRealtime()
        val updates = Channel<BatchTranslationUpdate>(capacity = Channel.UNLIMITED)
        val progress = BatchTranslationProgressState(translationUnits.size)
        val consumer = launch {
            for (update in updates) {
                if (!progress.accept(update.index)) {
                    diagId?.let {
                        logVerticalDiag(
                            it,
                            "pageBatch incremental ignored index=${update.index} " +
                                "duplicate=${progress.isEmitted(update.index)}"
                        )
                    }
                    continue
                }
                emit(
                    update.index,
                    translationUnits[update.index],
                    update.text,
                    TranslationLogElapsedPolicy.resolve(
                        developerOptionsEnabled = settings.developerOptionsEnabled,
                        batchCumulativeCompletionTimeEnabled =
                            settings.batchCumulativeCompletionTimeEnabled,
                        itemElapsedMs = update.elapsedMs,
                        batchElapsedMs = elapsedSince(translateStartedAt),
                    ),
                    "incremental",
                )
            }
        }
        val translated = try {
            withContext(Dispatchers.IO) {
                translator.translateBatchIncremental(sources, settings) { update ->
                    if (updates.trySend(update).isFailure) {
                        diagId?.let {
                            logVerticalDiag(
                                it,
                                "pageBatch incremental enqueue failed index=${update.index}"
                            )
                        }
                    }
                }
            }
        } catch (ce: CancellationException) {
            consumer.cancel()
            throw ce
        } catch (t: Throwable) {
            ensureCurrentTranslationBatch(diagId)
            updates.close()
            consumer.join()
            val translateElapsedMs = elapsedSince(translateStartedAt)
            Timber.w(t, "Batch translate failed")
            diagId?.let { logVerticalDiag(t, it, "pageBatch failed engine=${settings.translatorEngine.name}") }
            logRepository.error(
                LogRepository.Category.TRANSLATE,
                getString(R.string.log_msg_batch_translate_failed_format, settings.translatorEngine.name),
                t,
                elapsedMs = translateElapsedMs
            )
            // 整批失败：在所有 box 上显示失败标记
            publishFailure(progress.pendingIndexes(), t)
            return@coroutineScope
        } finally {
            updates.close()
        }
        consumer.join()
        val translateElapsedMs = elapsedSince(translateStartedAt)
        val translatePerformanceElapsedMs =
            (SystemClock.elapsedRealtime() - translatePerformanceStartedAt).coerceAtLeast(0L)
        performanceDiagnostics.observe(
            stage = RuntimePerformanceStage.TRANSLATION,
            operationKey = RuntimePerformanceKeyPolicy.text(
                operation = "${settings.translatorEngine.name}/${settings.translationContextMode.name}/batch",
                itemCount = sources.size,
                characterCount = sources.sumOf { it.length },
            ),
            elapsedMs = translatePerformanceElapsedMs,
        )
        translationUnits.forEachIndexed { idx, unit ->
            if (progress.isEmitted(idx)) return@forEachIndexed
            emit(
                idx,
                unit,
                translated.getOrNull(idx),
                TranslationLogElapsedPolicy.resolve(
                    developerOptionsEnabled = settings.developerOptionsEnabled,
                    batchCumulativeCompletionTimeEnabled =
                        settings.batchCumulativeCompletionTimeEnabled,
                    itemElapsedMs = null,
                    batchElapsedMs = translateElapsedMs,
                ),
                "final",
            )
        }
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

    /**
     * 悬浮窗口模式（[RenderMode.FLOATING_WINDOW]）：
     * - 原生批引擎以及同屏/连续上下文 LLM：走批量增量更新路径
     * - 快速模式的流引擎：先铺占位，再逐段流式更新
     * - 快速模式关闭 streaming：逐段同步翻译后显示
     */
    private suspend fun renderFloatingWindow(
        blocks: List<TextBlock>,
        settings: Settings,
        diagId: Long? = null
    ) {
        val pagePlan = preparePageTranslationPlan(
            blocks,
            settings,
            RenderMode.FLOATING_WINDOW,
            diagId,
        )
        val translationUnits = pagePlan.units
        launchPageTranslationExecution(
            pagePlan = pagePlan,
            diagId = diagId,
            prepare = { sourceTexts ->
                withContext(Dispatchers.Main) {
                    if ((translationBatchGate.accepts(diagId) && captureGeometry.acceptsBatch(diagId))) {
                        overlay?.prepareFloatingWindow(sourceTexts)
                    }
                }
            },
            render = { _, unit, translatedText, _, phase ->
                val updates = pageTranslationRowUpdates(
                    translatedText = translatedText,
                    unit = unit,
                )
                withContext(Dispatchers.Main) {
                    if ((translationBatchGate.accepts(diagId) && captureGeometry.acceptsBatch(diagId))) {
                        updates.forEach { update ->
                            overlay?.updateFloatingWindowText(update.blockIndex, update.text, phase)
                        }
                    }
                }
            },
            publishFailure = { pendingIndexes, error ->
                withContext(Dispatchers.Main) {
                    if ((translationBatchGate.accepts(diagId) && captureGeometry.acceptsBatch(diagId))) {
                        pendingIndexes.forEach { index ->
                            pageTranslationRowUpdates(
                                translatedText = PageTranslationPresentationTextPolicy.normalize(
                                    RenderMode.FLOATING_WINDOW,
                                    "[!] " + (error.message ?: ""),
                                ),
                                unit = translationUnits[index],
                            ).forEach { update ->
                                overlay?.updateFloatingWindowText(update.blockIndex, update.text)
                            }
                        }
                    }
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

    private suspend fun applyOverlayConfig(
        settings: Settings,
        syncFloatingWindowLock: Boolean,
    ) {
        val performanceOverlayActive =
            settings.developerOptionsEnabled && settings.performanceOverlayEnabled
        performanceDiagnostics.setPerformanceOverlayEnabled(performanceOverlayActive)
        val activeRegion = activeCaptureDisplayRegion
        val displayRegion = if (activeRegion != null) activeRegion.region else settings.captureRegion
        val displayOrigin = captureRegionOrigin(displayRegion)
        val typeface = overlayFontManager.typefaceFor(settings)
        val dockEdgeInsetPx = (settings.floatingButtonDockInsetDp * resources.displayMetrics.density).toInt()
        val adaptiveBlocksEnabled =
            adaptiveOverlayActive(settings.overlayStyleMode, settings.renderMode)
        val effectiveOverlaySettings = settings.effectiveOverlayRenderSettings()
        withContext(Dispatchers.Main) {
            captureRegionBorder?.applySettings(settings)
            translationCard?.setSourceWordLookupEnabled(settings.dictionaryTapLookupEnabled)
            overlayManager?.apply {
                overlayStyleMode = if (adaptiveBlocksEnabled) {
                    OverlayStyleMode.ADAPTIVE
                } else {
                    OverlayStyleMode.FIXED
                }
                textSizeSp = effectiveOverlaySettings.overlayTextSizeSp
                alpha = effectiveOverlaySettings.overlayAlpha
                regionOffset = Point(displayOrigin.x, displayOrigin.y)
                placement = effectiveOverlaySettings.overlayPlacement
                offsetX = effectiveOverlaySettings.overlayOffsetX
                offsetY = effectiveOverlaySettings.overlayOffsetY
                theme = effectiveOverlaySettings.overlayTheme
                customBg = settings.customBgColor
                customFg = settings.customFgColor
                customBorder = settings.customBorderColor
                customBorderWidthDp = settings.customBorderWidth
                allowWrap = effectiveOverlaySettings.overlayAllowWrap
                avoidCollision = effectiveOverlaySettings.overlayAvoidCollision
                updateDictionaryTapLookupEnabled(settings.dictionaryTapLookupEnabled)
                translationBlockInteractionMode = settings.translationBlockInteractionMode
                translationBlockSelectionSpeechAction = wordSelectTtsAction(
                    settings = settings,
                    diagId = captureSequence.get(),
                    role = "block_translation_direct_selection",
                    playbackId = "translation-block:${captureSequence.get()}:direct-selection",
                )
                floatingWordSpeechAction = wordSelectTtsAction(
                    settings = settings.forFloatingEnglishWordLookup().copy(targetLang = "en"),
                    diagId = captureSequence.get(),
                    role = "floating_word_preview",
                    playbackId = "floating-word:${captureSequence.get()}:preview",
                )
                floatingWindowContentMode = settings.floatingWindowContentMode
                customBorderStyle = settings.customBorderStyle
                overlayTypeface = typeface
                overlayTextStyle = effectiveOverlaySettings.overlayTextStyle.normalized()
                ocrDebugRedBoxActive = DeveloperOcrDebugPolicy.redBoxActive(
                    settings.developerOptionsEnabled,
                    settings.ocrRedBoxModeEnabled,
                )
                ocrDebugShowSourceText = settings.ocrRedBoxShowSourceText
                ocrDebugShowTranslation = settings.ocrRedBoxShowTranslation
                setPerformanceOverlayEnabled(
                    enabled = performanceOverlayActive,
                    snapshot = performanceDiagnostics.performanceSnapshot.value,
                )
                syncFloatingWindowFromSettings(
                    effectiveOverlaySettings,
                    syncLockedState = syncFloatingWindowLock,
                )
            }
            // Overlay / floating button both own Android Views; keep every visible update on main.
            floatingButton?.let {
                it.applyOpacity(settings.floatingButtonAlpha)
                if (it.sizeDp != settings.floatingButtonSizeDp) {
                    it.sizeDp = settings.floatingButtonSizeDp
                    it.applyResize()
                }
                it.applySnapPreference(settings.floatingButtonSnapToEdge)
                it.autoDockEnabled = settings.floatingButtonAutoDock
                it.dockEdgeInsetPx = dockEdgeInsetPx
                it.menuItemOrder = settings.floatingMenuItemOrder
                it.arcMenuPageSize = settings.arcMenuPageSize
                it.inputTranslationDoubleAction = settings.inputTranslationDoubleAction
                if (it.skill != settings.floatingButtonSkill) {
                    it.skill = settings.floatingButtonSkill
                    it.applySkillIcon()
                }
            }
        }
    }

    /** Retire a session before replacing the capture backend or releasing the service. */
    private fun cleanupCapture() {
        foregroundStart.cancel()
        resumeLoopAfterOwnUi = false
        floatingButtonReady = false
        captureUiStartupJob?.cancel()
        captureUiStartupJob = null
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
