// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import android.annotation.SuppressLint
import android.widget.Toast
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.VerticalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.clickn.translate.AppBrand
import dev.clickn.translate.R
import dev.clickn.translate.capture.CaptureRegion
import dev.clickn.translate.capture.CaptureStartRequestActivity
import dev.clickn.translate.capture.CaptureStartPreference
import dev.clickn.translate.capture.resolveCaptureStartMode
import dev.clickn.translate.capture.showCaptureStartControls
import dev.clickn.translate.capture.CaptureStartMode as StartMode
import dev.clickn.translate.shizuku.AppPermissionCoordinator
import dev.clickn.translate.capture.RegionPickerActivity
import dev.clickn.translate.data.Settings as AppSettings
import dev.clickn.translate.data.SettingsRepository
import dev.clickn.translate.data.SecureSettingsUnavailableException
import dev.clickn.translate.data.TranslationPreset
import dev.clickn.translate.data.TranslationPresetCatalog
import dev.clickn.translate.gallery.GalleryTaskStatus
import dev.clickn.translate.gallery.GalleryTranslationTaskEntity
import dev.clickn.translate.gallery.GalleryTranslationRepository
import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy
import dev.clickn.translate.llm.LlamaEngineHolder
import dev.clickn.translate.ocr.MangaOcrModelInstaller
import dev.clickn.translate.ocr.OrientationModelInstaller
import dev.clickn.translate.ocr.PaddleModelInstaller
import dev.clickn.translate.overlay.FloatingMenuTourPalette
import dev.clickn.translate.overlay.FloatingMenuTourPrefs
import dev.clickn.translate.rom.RomHelper
import dev.clickn.translate.service.CaptureService
import dev.clickn.translate.service.CaptureServiceState
import dev.clickn.translate.shizuku.ShizukuCapabilities
import dev.clickn.translate.shizuku.ShizukuManager
import dev.clickn.translate.shizuku.OverlayPermissionEntryAction
import dev.clickn.translate.shizuku.resolveOverlayPermissionEntryAction
import dev.clickn.translate.trigger.AccessibilityServiceStatus
import dev.clickn.translate.update.ReleaseApk
import dev.clickn.translate.update.UpdateViewModel
import dev.clickn.translate.update.UpdateChecker
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.withContext
import kotlin.math.abs

@SuppressLint("ProduceStateDoesNotAssignValue")
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MainScreen(
    onOpenSettings: () -> Unit,
    onOpenLogs: () -> Unit,
    onOpenOnboarding: () -> Unit,
    onGalleryImagesSelected: (List<String>) -> Unit,
    onOpenGalleryTasks: () -> Unit,
    onOpenGalleryTask: (String) -> Unit,
    initialStatusPresetPageIndex: Int,
    onStatusPresetPageChanged: (Int) -> Unit,
    initialCarouselPageIndex: Int,
    onCarouselPageChanged: (Int) -> Unit,
    viewModel: MainViewModel = hiltViewModel()
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var canDrawOverlay by remember { mutableStateOf(Settings.canDrawOverlays(context)) }
    var region by remember { mutableStateOf<CaptureRegion?>(null) }
    var shizukuAvail by remember { mutableStateOf(ShizukuCapabilities.Availability.NOT_INSTALLED) }
    var batteryOk by remember {
        mutableStateOf(RomHelper.isIgnoringBatteryOptimizations(context))
    }
    var accessibilityServiceEnabled by remember {
        mutableStateOf(AccessibilityServiceStatus.isEnabled(context))
    }
    val serviceRunning by CaptureServiceState.running.collectAsState()
    val showCaptureControls = showCaptureStartControls(canDrawOverlay, serviceRunning, shizukuAvail)
    val appSettings by viewModel.settings.collectAsState(initial = null)
    val featuredGalleryTaskState by produceState<MainGalleryTaskLoadState>(
        initialValue = MainGalleryTaskLoadState.Loading,
        key1 = viewModel,
    ) {
        viewModel.featuredGalleryTask.collectLatest { task ->
            value = MainGalleryTaskLoadState.Loaded(task)
        }
    }
    val featuredGalleryTask =
        (featuredGalleryTaskState as? MainGalleryTaskLoadState.Loaded)?.task
    val galleryPicker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickMultipleVisualMedia(
            GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK
        )
    ) { uris ->
        if (uris.isNotEmpty()) onGalleryImagesSelected(uris.map { it.toString() })
    }
    val snackbarHostState = remember { SnackbarHostState() }
    val picker = rememberHomePresetPicker(appSettings, viewModel, snackbarHostState)
    val preferredStartMode by CaptureStartPreference.mode.collectAsState()
    val accessibilityConnected by dev.clickn.translate.trigger.ClickTranslateAccessibilityService.connected.collectAsState()
    val startMode = resolveCaptureStartMode(preferredStartMode, shizukuAvail)
    var overlayPermissionRequestRunning by remember { mutableStateOf(false) }
    var showClearRegionDialog by remember { mutableStateOf(false) }
    var showSharePrompt by rememberSaveable { mutableStateOf(false) }
    var presetPageSeen by rememberSaveable { mutableStateOf<Boolean?>(null) }
    var presetCarouselSeen by rememberSaveable { mutableStateOf<Boolean?>(null) }
    var captureGallerySeen by rememberSaveable { mutableStateOf<Boolean?>(null) }
    var floatingTourCompleted by remember(context) {
        mutableStateOf(FloatingMenuTourPrefs.isCompleted(context))
    }
    val shareSubject = stringResource(R.string.settings_about_share_subject)
    val shareText = stringResource(
        R.string.settings_about_share_text,
        UpdateChecker.RELEASE_PAGE_URL,
        GITHUB_URL,
    )
    val shareChooserTitle = stringResource(R.string.settings_about_share_chooser)
    val onShareApp: () -> Unit = {
        launchAppShare(
            context = context,
            subject = shareSubject,
            text = shareText,
            chooserTitle = shareChooserTitle,
        )
    }
    LaunchedEffect(viewModel) {
        val storedPresetPageSeen = viewModel.hasSeenMainStatusPreset()
        val storedPresetCarouselSeen = viewModel.hasSeenMainPresetCarousel()
        val storedCaptureGallerySeen = viewModel.hasSeenMainCaptureGallery()
        if (presetPageSeen != true) presetPageSeen = storedPresetPageSeen
        if (presetCarouselSeen != true) presetCarouselSeen = storedPresetCarouselSeen
        if (captureGallerySeen != true) captureGallerySeen = storedCaptureGallerySeen
    }
    DisposableEffect(context) {
        val stopObserving = FloatingMenuTourPrefs.observeCompletion(context) { completed ->
            scope.launch { floatingTourCompleted = completed }
        }
        onDispose(stopObserving)
    }

    val updateVm: UpdateViewModel = hiltViewModel()
    val updateState by updateVm.state.collectAsState()
    val checking by updateVm.autoChecking.collectAsState()
    val mainGestureGuidesEnabled = shouldEnableMainGestureGuides(
        floatingTourCompleted, checking, showSharePrompt, updateState !is UpdateViewModel.State.Idle)
    LaunchedEffect(viewModel, updateVm) {
        updateVm.autoCheckIfDue()
        if (viewModel.recordMainScreenEntryForSharePrompt()) {
            delay(SHARE_PROMPT_DELAY_MS)
            if (updateVm.autoChecking.value || updateVm.state.value !is UpdateViewModel.State.Idle) return@LaunchedEffect
            viewModel.markSharePromptShown()
            showSharePrompt = true
        }
    }
    ReleaseUpdateHost(updateVm)

    val owner = LocalLifecycleOwner.current
    val binder by viewModel.shizukuBinderAlive.collectAsState()
    val privilege by viewModel.shizukuShellPrivilegeOk.collectAsState()
    LaunchedEffect(owner, viewModel, binder, privilege, accessibilityConnected) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            canDrawOverlay = Settings.canDrawOverlays(context)
            accessibilityServiceEnabled = AccessibilityServiceStatus.isEnabled(context)
            shizukuAvail = viewModel.shizukuAvailability(context)
            region = viewModel.currentRegion()
            batteryOk = RomHelper.isIgnoringBatteryOptimizations(context)
            // Some OEM settings screens commit the power exemption shortly after onResume.
            // The scope cancels the retry when the user leaves the page again.
            var remaining = 5
            while (!batteryOk && remaining-- > 0) {
                delay(200)
                batteryOk = RomHelper.isIgnoringBatteryOptimizations(context)
            }
        }
    }

    if (showClearRegionDialog) {
        CatalystAlertDialog(
            onDismissRequest = { showClearRegionDialog = false },
            title = { Text(stringResource(R.string.main_clear_region_dialog_title)) },
            text = { Text(stringResource(R.string.main_clear_region_dialog_msg)) },
            confirmButton = {
                TextButton(onClick = {
                    showClearRegionDialog = false
                    scope.launch {
                        viewModel.clearRegion()
                        region = null
                    }
                }) { Text(stringResource(R.string.main_clear_region_dialog_confirm)) }
            },
            dismissButton = {
                TextButton(onClick = { showClearRegionDialog = false }) {
                    Text(stringResource(R.string.main_clear_region_dialog_cancel))
                }
            }
        )
    }

    if (showSharePrompt) {
        SharePromptDialog(
            onShare = {
                showSharePrompt = false
                onShareApp()
            },
            onDecline = { showSharePrompt = false },
        )
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Image(
                            painter = painterResource(R.drawable.brand_logo),
                            contentDescription = null,
                            modifier = Modifier.size(28.dp),
                        )
                        Text(
                            stringResource(R.string.app_name),
                            modifier = Modifier.padding(start = 8.dp),
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.SemiBold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                },
                actions = {
                    IconButton(onClick = onOpenLogs) {
                        Icon(Icons.AutoMirrored.Filled.List, contentDescription = stringResource(R.string.main_logs))
                    }
                    IconButton(onClick = onOpenSettings) {
                        Icon(Icons.Default.Settings, contentDescription = stringResource(R.string.main_settings))
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background
                )
            )
        },
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { inner ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(inner)
                .verticalScroll(rememberScrollState())
                .padding(vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // 状态卡
            StatusPresetCarousel(
                initialPageIndex = initialStatusPresetPageIndex,
                onPageChanged = onStatusPresetPageChanged,
                canDrawOverlay = canDrawOverlay,
                region = region,
                shizukuAvail = shizukuAvail,
                batteryOk = batteryOk,
                serviceRunning = serviceRunning,
                presets = picker.entries,
                activePresetId = picker.active,
                modelIssuesByPreset = picker.issues,
                onPresetSelected = picker.select,
                onPresetBlocked = picker.blocked,
                showPresetDiscoveryHint =
                    presetPageSeen == false &&
                        mainGestureGuidesEnabled,
                onPresetPageSeen = {
                    if (presetPageSeen != true) {
                        presetPageSeen = true
                        scope.launch { viewModel.markMainStatusPresetSeen() }
                    }
                },
                showPresetCarouselDiscoveryHint =
                    presetCarouselSeen == false &&
                        mainGestureGuidesEnabled,
                onPresetCarouselSeen = {
                    if (presetCarouselSeen != true) {
                        presetCarouselSeen = true
                        scope.launch { viewModel.markMainPresetCarouselSeen() }
                    }
                },
            )

            CaptureGalleryCarousel(
                initialPageIndex = initialCarouselPageIndex,
                onPageChanged = onCarouselPageChanged,
                showDiscoveryHint =
                        captureGallerySeen == false &&
                        presetPageSeen == true &&
                        presetCarouselSeen == true &&
                        mainGestureGuidesEnabled,
                onCarouselSeen = {
                    if (captureGallerySeen != true) {
                        captureGallerySeen = true
                        scope.launch { viewModel.markMainCaptureGallerySeen() }
                    }
                },
                captureMeasurementKey = listOf(
                    canDrawOverlay,
                    serviceRunning,
                    startMode,
                    shizukuAvail,
                ),
                galleryMeasurementKey = listOf(
                    canDrawOverlay,
                    featuredGalleryTaskState,
                ),
                capturePage = { pageModifier ->
                    // 主操作：截屏服务
                    ActionCard(
                        title = stringResource(R.string.main_section_capture),
                        modifier = pageModifier,
                    ) {
                if (!showCaptureControls) {
                    Button(
                        enabled = !overlayPermissionRequestRunning,
                        modifier = Modifier.fillMaxWidth().height(56.dp),
                        onClick = {
                            if (overlayPermissionRequestRunning) return@Button
                            overlayPermissionRequestRunning = true
                            scope.launch {
                                try {
                                    shizukuAvail = viewModel.shizukuAvailability(context)
                                    val action = resolveOverlayPermissionEntryAction(
                                        overlayPermissionGranted = Settings.canDrawOverlays(context),
                                        shizukuAvailability = shizukuAvail,
                                    )
                                    val granted = when (action) {
                                        OverlayPermissionEntryAction.ALREADY_GRANTED -> true
                                        OverlayPermissionEntryAction.TRY_SHIZUKU ->
                                            viewModel.grantOverlayPermissionViaShizuku()
                                        OverlayPermissionEntryAction.OPEN_SYSTEM_SETTINGS -> false
                                    }
                                    canDrawOverlay = Settings.canDrawOverlays(context)
                                    shizukuAvail = viewModel.shizukuAvailability(context)
                                    if (!granted || !canDrawOverlay) {
                                        openOverlayPermissionSettings(context)
                                    }
                                } finally {
                                    overlayPermissionRequestRunning = false
                                }
                            }
                        }
                    ) { Text(stringResource(R.string.main_action_grant_overlay_first)) }
                } else {
                    val shizukuUsable = shizukuAvail == ShizukuCapabilities.Availability.READY ||
                        shizukuAvail == ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED

                    // 大主按钮：未运行 → primary 色"启动"；运行中 → error 色"停止"
                    if (serviceRunning) {
                        Button(
                            modifier = Modifier.fillMaxWidth().height(56.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = MaterialTheme.colorScheme.errorContainer,
                                contentColor = MaterialTheme.colorScheme.onErrorContainer
                            ),
                            onClick = { context.startService(CaptureService.stopIntent(context)) }
                        ) {
                            Icon(Icons.Default.Stop, contentDescription = null)
                            Text("  ${stringResource(R.string.main_action_stop)}", modifier = Modifier.padding(start = 4.dp))
                        }
                    } else {
                        val modeLabel = if (startMode == StartMode.SHIZUKU) "Shizuku" else stringResource(R.string.main_capture_system)
                        Button(
                            modifier = Modifier.fillMaxWidth().height(56.dp),
                            onClick = {
                                context.startActivity(CaptureStartRequestActivity.newIntent(context))
                            }
                        ) {
                            Icon(Icons.Default.PlayArrow, contentDescription = null)
                            Text(
                                "  ${stringResource(R.string.main_action_start_format, modeLabel)}",
                                modifier = Modifier.padding(start = 4.dp)
                            )
                        }
                    }

                    // 启动方式 tabs：服务运行中禁止切换；Shizuku 不可用时该项禁用
                    Text(
                        stringResource(R.string.main_label_start_mode),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                        SegmentedButton(
                            selected = startMode == StartMode.SYSTEM,
                            onClick = {
                                CaptureStartPreference.select(StartMode.SYSTEM)
                            },
                            enabled = !serviceRunning,
                            shape = SegmentedButtonDefaults.itemShape(index = 0, count = 2),
                            label = { Text(stringResource(R.string.main_capture_system)) }
                        )
                        SegmentedButton(
                            selected = startMode == StartMode.SHIZUKU,
                            onClick = {
                                CaptureStartPreference.select(StartMode.SHIZUKU)
                            },
                            enabled = !serviceRunning && shizukuUsable,
                            shape = SegmentedButtonDefaults.itemShape(index = 1, count = 2),
                            label = { Text("Shizuku") }
                        )
                    }
                    val hintRes = when {
                        startMode == StartMode.SYSTEM -> R.string.main_hint_media_projection
                        shizukuAvail == ShizukuCapabilities.Availability.READY -> R.string.main_hint_shizuku_ready
                        shizukuAvail == ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED -> R.string.main_hint_shizuku_not_granted
                        shizukuAvail == ShizukuCapabilities.Availability.INSTALLED_NOT_PAIRED -> R.string.main_hint_shizuku_not_paired
                        shizukuAvail == ShizukuCapabilities.Availability.INSTALLED_COMPATIBILITY_REQUIRED -> R.string.main_hint_shizuku_compatibility_required
                        shizukuAvail == ShizukuCapabilities.Availability.NOT_RUNNING -> R.string.main_hint_shizuku_not_running
                        else -> R.string.main_hint_shizuku_not_installed
                    }
                    Text(
                        stringResource(hintRes),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                // 可启动时使用完整说明布局；需要单独授权时紧凑显示授权提示。
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 8.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (showCaptureControls) {
                        Text(
                            stringResource(R.string.main_label_usage),
                            style = MaterialTheme.typography.labelLarge,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    } else {
                        Column(
                            modifier = Modifier.weight(1f),
                            verticalArrangement = Arrangement.spacedBy(2.dp),
                        ) {
                            Text(
                                stringResource(R.string.main_label_usage),
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            Text(
                                stringResource(mainUsageTextRes(showCaptureControls)),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                    TextButton(onClick = onOpenOnboarding) {
                        Icon(
                            Icons.AutoMirrored.Outlined.HelpOutline,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Text(
                            stringResource(R.string.main_help),
                            modifier = Modifier.padding(start = 4.dp),
                        )
                    }
                }
                if (showCaptureControls) {
                    Text(
                        stringResource(mainUsageTextRes(showCaptureControls)),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                    }
                },
                galleryPage = { pageModifier ->
                    ActionCard(
                        title = stringResource(R.string.gallery_main_title),
                        modifier = pageModifier,
                    ) {
                Text(
                    text = stringResource(R.string.gallery_main_empty),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Button(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        galleryPicker.launch(
                            PickVisualMediaRequest(
                                ActivityResultContracts.PickVisualMedia.ImageOnly
                            )
                        )
                    },
                ) {
                    Icon(Icons.Default.AddPhotoAlternate, contentDescription = null)
                    Text(
                        stringResource(R.string.gallery_main_import),
                        modifier = Modifier.padding(start = 6.dp),
                    )
                }
                OutlinedButton(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = onOpenGalleryTasks,
                ) {
                    Icon(Icons.AutoMirrored.Filled.List, contentDescription = null)
                    Text(
                        stringResource(R.string.gallery_main_all_tasks),
                        modifier = Modifier.padding(start = 6.dp),
                    )
                }
                when (
                    mainGalleryTaskSlot(
                        canDrawOverlay = canDrawOverlay,
                        isLoaded = featuredGalleryTaskState is MainGalleryTaskLoadState.Loaded,
                        hasTask = featuredGalleryTask != null,
                    )
                ) {
                    MainGalleryTaskSlot.PLACEHOLDER -> MainGalleryTaskSummaryPlaceholder()
                    MainGalleryTaskSlot.EMPTY -> MainGalleryTaskEmptyPlaceholder()
                    MainGalleryTaskSlot.TASK -> {
                        val task = requireNotNull(featuredGalleryTask)
                        MainGalleryTaskSummary(
                            task = task,
                            onClick = { onOpenGalleryTask(task.id) },
                        )
                    }
                    MainGalleryTaskSlot.HIDDEN -> Unit
                }
                    }
                },
            )

            // 截屏区域入口暂时隐藏；按产品要求保留完整代码，便于后续恢复。
            /* BEGIN_DISABLED_SCREENSHOT_REGION
            ActionCard(title = stringResource(R.string.main_section_region)) {
                OutlinedButton(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        // serviceRunning 时走 CaptureService 的 overlay 路径——floating window 模式，
                        // 绕开 Activity 在 HyperOS 横屏 long-edge cutout 上被强制 letterbox 的 OS 级硬限制。
                        // overlay 是 TYPE_APPLICATION_OVERLAY，会直接覆盖到当前主屏上方，无需切走 Activity。
                        // service 没跑时 fallback 到老 Activity 路径（这种场景通常竖屏，letterbox 影响小）。
                        if (serviceRunning) {
                            val intent = Intent(context, CaptureService::class.java).apply {
                                action = CaptureService.ACTION_PICK_REGION
                            }
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                                ContextCompat.startForegroundService(context, intent)
                            } else {
                                context.startService(intent)
                            }
                        } else {
                            context.startActivity(RegionPickerActivity.newIntent(context))
                        }
                    }
                ) { Text(stringResource(R.string.main_btn_pick_region)) }
                if (region != null) {
                    // 跟「选择截屏区域」按钮同样的 OutlinedButton 样式，视觉对等；
                    // 清除是破坏性操作，弹二次确认避免误触。
                    OutlinedButton(
                        modifier = Modifier.fillMaxWidth(),
                        onClick = { showClearRegionDialog = true }
                    ) { Text(stringResource(R.string.main_btn_clear_region)) }
                }
            }
            END_DISABLED_SCREENSHOT_REGION */

            // 系统兼容：自启动 + 电池白名单是两件事，拆成两个按钮分别引导。
            // 电池白名单可通过 PowerManager 检测当前状态，已加入时按钮显示已开启并禁用，
            // 让用户清楚下一步该点哪个；自启动没有公开 API 可探测，按钮始终可点。
            ActionCard(title = stringResource(R.string.main_section_rom_guide)) {
                OutlinedButton(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        if (!RomHelper.launchFirstAvailable(context, RomHelper.autoStartIntents(context))) {
                            Toast.makeText(context, R.string.setup_settings_unavailable, Toast.LENGTH_LONG).show()
                        }
                    }
                ) { Text(stringResource(R.string.main_btn_open_autostart)) }
                OutlinedButton(
                    enabled = !batteryOk,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        if (!RomHelper.launchFirstAvailable(context, RomHelper.batteryWhitelistIntents(context))) {
                            Toast.makeText(context, R.string.setup_settings_unavailable, Toast.LENGTH_LONG).show()
                        }
                    }
                ) {
                    Text(
                        stringResource(
                            if (batteryOk) R.string.main_btn_battery_already_ok
                            else R.string.main_btn_open_battery_whitelist
                        )
                    )
                }
                OutlinedButton(
                    enabled = !accessibilityServiceEnabled,
                    modifier = Modifier.fillMaxWidth(),
                    onClick = {
                        scope.launch {
                            if (!viewModel.enableAccessibilityViaShizuku()) {
                                if (!RomHelper.launchFirstAvailable(context, listOf(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))) {
                                    Toast.makeText(context, R.string.setup_settings_unavailable, Toast.LENGTH_LONG).show()
                                }
                            }
                            accessibilityServiceEnabled = AccessibilityServiceStatus.isEnabled(context)
                        }
                    },
                ) {
                    Text(
                        stringResource(
                            if (accessibilityServiceEnabled) {
                                R.string.settings_btn_a11y_enabled
                            } else {
                                R.string.settings_btn_open_a11y
                            }
                        )
                    )
                }
            }

            ActionCard(title = stringResource(R.string.settings_section_about)) {
                AboutContent(
                    onShareApp = onShareApp,
                )
            }

            // 底部留空
            Box(Modifier.size(24.dp))
        }
    }
}

internal const val GITHUB_URL = AppBrand.SOURCE_CODE_URL
internal const val USER_GUIDE_URL = AppBrand.WEBSITE_URL
private const val SHARE_PROMPT_DELAY_MS = 1_200L

@Composable
private fun AboutContent(
    onShareApp: () -> Unit,
) {
    val context = LocalContext.current
    val updater = hiltViewModel<UpdateViewModel>()
    val state by updater.state.collectAsState()
    val checking = state is UpdateViewModel.State.Checking
    val checkLabel = when {
        !AppBrand.updatesEnabled -> R.string.update_dialog_btn_open_release
        checking -> R.string.update_btn_checking
        else -> R.string.update_btn_check
    }
    val colors = MaterialTheme.colorScheme
    Image(painterResource(R.drawable.brand_logo), stringResource(R.string.app_name), Modifier.size(56.dp))
    Text(stringResource(R.string.settings_about_tagline), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
    OutlinedButton(onClick = {
        if (AppBrand.updatesEnabled) updater.check() else openExternalBrowser(context, UpdateChecker.RELEASE_PAGE_URL)
    }, Modifier.fillMaxWidth(), enabled = !checking) { Text(stringResource(checkLabel)) }

    Text(stringResource(R.string.settings_about_github_label), style = MaterialTheme.typography.labelLarge)
    Text(GITHUB_URL, style = MaterialTheme.typography.bodySmall, color = colors.primary)
    OutlinedButton(onClick = { openExternalBrowser(context, GITHUB_URL) }, Modifier.fillMaxWidth()) {
        Text(stringResource(R.string.settings_about_open_github))
    }
    OutlinedButton(onClick = { openExternalBrowser(context, USER_GUIDE_URL) }, Modifier.fillMaxWidth()) {
        Text(stringResource(R.string.settings_about_user_guide))
    }
    Text(stringResource(R.string.settings_about_share_label), style = MaterialTheme.typography.labelLarge)
    Text(stringResource(R.string.settings_about_share_summary), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
    OutlinedButton(onClick = onShareApp, Modifier.fillMaxWidth()) {
        Icon(Icons.Default.Share, null)
        Text(stringResource(R.string.settings_about_share_action), Modifier.padding(start = 8.dp))
    }
    Text(stringResource(R.string.brand_community_label), style = MaterialTheme.typography.labelLarge)
    Text("@jabrail_digital", style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
    OutlinedButton(onClick = { openExternalBrowser(context, AppBrand.COMMUNITY_URL) }, Modifier.fillMaxWidth()) {
        Icon(Icons.AutoMirrored.Filled.OpenInNew, null)
        Text(stringResource(R.string.brand_join_community), Modifier.padding(start = 8.dp))
    }
}

private fun launchAppShare(
    context: Context,
    subject: String,
    text: String,
    chooserTitle: String,
) {
    val payload = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_SUBJECT, subject)
        putExtra(Intent.EXTRA_TITLE, subject)
        putExtra(Intent.EXTRA_TEXT, text)
    }
    val chooser = Intent.createChooser(payload, chooserTitle)
    if (!RomHelper.launchFirstAvailable(context, listOf(chooser))) {
        Toast.makeText(context, R.string.setup_settings_unavailable, Toast.LENGTH_SHORT).show()
    }
}

@Composable
private fun SharePromptDialog(
    onShare: () -> Unit,
    onDecline: () -> Unit,
) {
    val ink = FloatingMenuTourPalette.colors(MaterialTheme.colorScheme.background.luminance() < 0.5f)
    val accent = Color(ink.accent)
    val secondary = Color(ink.secondaryText)
    val borderColor = Color(ink.border)
    Dialog(onDismissRequest = onDecline,
        properties = DialogProperties(dismissOnClickOutside = false, usePlatformDefaultWidth = false)) {
        Surface(Modifier.padding(horizontal = 24.dp).widthIn(max = 440.dp).fillMaxWidth(),
            shape = RoundedCornerShape(20.dp), color = Color(ink.surface), contentColor = Color(ink.text),
            border = BorderStroke(1.dp, borderColor), shadowElevation = 16.dp) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                Surface(Modifier.size(44.dp), shape = CircleShape, color = borderColor.copy(alpha = .24f)) {
                    Box(contentAlignment = Alignment.Center) { Icon(Icons.Default.Share, null, Modifier.size(22.dp), tint = accent) }
                }
                Text(stringResource(R.string.main_share_prompt_title), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
                Text(stringResource(R.string.main_share_prompt_message), style = MaterialTheme.typography.bodyMedium, color = secondary)
                androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    OutlinedButton(onClick = onDecline, border = BorderStroke(1.dp, borderColor),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = secondary)) { Text(stringResource(R.string.main_share_prompt_decline)) }
                    Button(onClick = onShare, colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color(ink.actionText))) {
                        Text(stringResource(R.string.main_share_prompt_confirm))
                    }
                }
            }
        }
    }
}

@Composable
internal fun ReleaseUpdateHost(updateVm: UpdateViewModel = hiltViewModel()) {
    val context = LocalContext.current
    val state by updateVm.state.collectAsState()
    val transfer by updateVm.transfer.collectAsState()
    var requestedPackage by rememberSaveable { mutableStateOf<String?>(null) }
    var permissionReturned by rememberSaveable { mutableStateOf(false) }
    val installer = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {}
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        permissionReturned = context.packageManager.canRequestPackageInstalls()
        if (!permissionReturned) requestedPackage = null
    }
    fun install(apk: ReleaseApk) { updateVm.install(apk) { installer.launch(it) } }
    LaunchedEffect(updateVm) { updateVm.autoCheckIfDue() }
    LaunchedEffect(permissionReturned, requestedPackage, state, transfer) {
        if (!permissionReturned) return@LaunchedEffect
        val ready = (state as? UpdateViewModel.State.Ready ?: transfer as? UpdateViewModel.State.Ready) ?: return@LaunchedEffect
        val sameFile = isRequestedInstall(requestedPackage, ready.apk)
        permissionReturned = false
        requestedPackage = null
        if (sameFile && context.packageManager.canRequestPackageInstalls()) install(ready.apk)
    }
    UpdateResultDialog(state, onDismiss = updateVm::reset, onSkipVersion = updateVm::skipVersion,
        onDownload = updateVm::download, onCancel = updateVm::cancelDownload, onRetry = updateVm::retry,
        onInstall = { apk ->
            if (context.packageManager.canRequestPackageInstalls()) install(apk) else {
                requestedPackage = apk.sha256
                permissionReturned = false
                try { permission.launch(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.fromParts("package",context.packageName,null))) }
                catch (_: RuntimeException) {
                    requestedPackage = null
                    Toast.makeText(context, R.string.update_install_failed, Toast.LENGTH_LONG).show()
                }
            }
        }, onOpenRelease = { url ->
            try { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            catch (_: RuntimeException) { Toast.makeText(context,R.string.setup_settings_unavailable,Toast.LENGTH_SHORT).show() }
            updateVm.reset()
        })
}

internal fun isRequestedInstall(hash: String?, apk: ReleaseApk) = !hash.isNullOrEmpty() && hash == apk.sha256

@Composable
internal fun UpdateResultDialog(state: UpdateViewModel.State, onDismiss: () -> Unit, onOpenRelease: (String) -> Unit,
    onSkipVersion: (String) -> Unit, onDownload: (ReleaseApk) -> Unit, onInstall: (ReleaseApk) -> Unit,
    onCancel: () -> Unit, onRetry: () -> Unit) {
    val later: @Composable (String) -> Unit = { version ->
        TextButton(onClick = { onSkipVersion(version) }) { Text(stringResource(R.string.update_dialog_btn_skip)) }
        TextButton(onClick = onDismiss) { Text(stringResource(R.string.update_dialog_btn_later)) }
    }
    when (state) {
        is UpdateViewModel.State.Loaded -> {
            val info = state.info
            val offer = info.apk
            val title = when {
                info.compareBuild || info.noCompatiblePackage -> R.string.update_btn_check
                offer != null -> R.string.update_dialog_title_new
                else -> R.string.update_dialog_title_uptodate
            }
            CatalystAlertDialog(onDismissRequest = onDismiss, modifier = Modifier.testTag(UPDATE_DIALOG_TAG),
                title = { Text(stringResource(title), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold) },
                contentScrollable = false, text = {
                    Column {
                        val description = when {
                            info.compareBuild -> stringResource(R.string.update_compare_build, info.currentVersion)
                            info.noCompatiblePackage -> stringResource(R.string.update_no_compatible)
                            else -> stringResource(R.string.update_dialog_versions_format, info.currentVersion, info.latestVersion)
                        }
                        Text(description, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
                        if (offer != null) {
                            Text(android.text.format.Formatter.formatFileSize(LocalContext.current,offer.bytes),
                                style = MaterialTheme.typography.bodySmall)
                            val notes = info.changelog
                            if (!notes.isNullOrBlank()) Text(notes, modifier = Modifier.weight(1f,fill = false).padding(top = 8.dp)
                                .verticalScroll(rememberScrollState()).testTag(UPDATE_DIALOG_RELEASE_NOTES_TAG),
                                color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }, confirmButton = {
                    Button(onClick = { if (offer != null) onDownload(offer) else onDismiss() }) {
                        Text(stringResource(if (offer == null) R.string.update_dialog_btn_ok else R.string.update_dialog_btn_download))
                    }
                }, dismissButton = if (offer == null) null else { { later(info.latestVersion) } })
        }
        is UpdateViewModel.State.Downloading -> CatalystAlertDialog(onDismissRequest = onDismiss,
            title = { Text(stringResource(R.string.update_dialog_title_new)) }, text = {
                val percent = state.percent.coerceIn(0,100)
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.update_download_progress,percent))
                    LinearProgressIndicator(progress = { percent / 100f }, modifier = Modifier.fillMaxWidth())
                }
            }, confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.update_dialog_btn_close)) } },
            dismissButton = { TextButton(onClick = onCancel) { Text(stringResource(R.string.model_download_cancel)) } })
        is UpdateViewModel.State.Ready -> CatalystAlertDialog(onDismissRequest = onDismiss,
            title = { Text(stringResource(R.string.update_dialog_title_new)) },
            text = { Text(stringResource(R.string.update_ready,state.apk.version)) },
            confirmButton = { Button(onClick = { onInstall(state.apk) }) { Text(stringResource(R.string.update_install)) } },
            dismissButton = { later(state.apk.version) })
        is UpdateViewModel.State.Failed -> CatalystAlertDialog(onDismissRequest = onDismiss,
            title = { Text(stringResource(R.string.update_error_title)) }, text = { Text(state.errorMessage) },
            confirmButton = { Button(onClick = onRetry) { Text(stringResource(R.string.model_download_retry)) } },
            dismissButton = { TextButton(onClick = { onOpenRelease(UpdateChecker.RELEASE_PAGE_URL) }) {
                Text(stringResource(R.string.update_dialog_btn_open_release))
            } })
        else -> Unit
    }
}

internal const val UPDATE_DIALOG_TAG = "update_dialog"
internal const val UPDATE_DIALOG_RELEASE_NOTES_TAG = "update_dialog_release_notes"

@Composable
private fun CaptureGalleryCarousel(
    initialPageIndex: Int,
    onPageChanged: (Int) -> Unit,
    showDiscoveryHint: Boolean,
    onCarouselSeen: () -> Unit,
    captureMeasurementKey: Any?,
    galleryMeasurementKey: Any?,
    capturePage: @Composable (Modifier) -> Unit,
    galleryPage: @Composable (Modifier) -> Unit,
) {
    val initialPage = remember { captureGalleryCarouselInitialPage(initialPageIndex) }
    val pagerState = rememberPagerState(initialPage = initialPage) { Int.MAX_VALUE }
    val currentOnPageChanged by rememberUpdatedState(onPageChanged)
    val currentOnCarouselSeen by rememberUpdatedState(onCarouselSeen)
    val density = LocalDensity.current
    var captureHeightPx by remember { mutableIntStateOf(0) }
    var galleryHeightPx by remember { mutableIntStateOf(0) }
    var discoveryHintPlayed by rememberSaveable { mutableStateOf(false) }
    var discoveryGuideVisible by remember { mutableStateOf(false) }
    var discoveryScrollObserved by remember(pagerState) { mutableStateOf(false) }
    var discoveryScrollStartPage by remember(pagerState) {
        mutableIntStateOf(pagerState.settledPage)
    }
    LaunchedEffect(pagerState) {
        snapshotFlow { pagerState.isScrollInProgress to pagerState.settledPage }
            .distinctUntilChanged()
            .collect { (scrolling, settledPage) ->
                if (scrolling) {
                    if (!discoveryScrollObserved) {
                        discoveryScrollStartPage = settledPage
                    }
                    discoveryScrollObserved = true
                    discoveryGuideVisible = false
                } else {
                    currentOnPageChanged(captureGalleryCarouselPageIndex(settledPage))
                    if (
                        discoveryScrollObserved &&
                        settledPage != discoveryScrollStartPage
                    ) {
                        currentOnCarouselSeen()
                    }
                    discoveryScrollObserved = false
                }
            }
    }
    LaunchedEffect(pagerState, showDiscoveryHint) {
        discoveryGuideVisible = false
        if (!showDiscoveryHint) return@LaunchedEffect
        delay(HORIZONTAL_DISCOVERY_HINT_DELAY_MS)
        if (
            !shouldRunHorizontalDiscoveryHint(
                hintEnabled = showDiscoveryHint,
                hintAlreadyPlayed = discoveryHintPlayed,
                hostVisible = captureGalleryCarouselPageIndex(pagerState.settledPage) ==
                    CAPTURE_CAROUSEL_PAGE,
                isScrollInProgress = pagerState.isScrollInProgress,
                itemCount = CAPTURE_GALLERY_PAGE_COUNT,
            )
        ) {
            return@LaunchedEffect
        }
        discoveryHintPlayed = true
        discoveryGuideVisible = true
        try {
            delay(HORIZONTAL_DISCOVERY_HINT_VISIBLE_MS)
        } finally {
            discoveryGuideVisible = false
        }
    }
    LaunchedEffect(captureMeasurementKey) {
        captureHeightPx = 0
    }
    LaunchedEffect(galleryMeasurementKey) {
        galleryHeightPx = 0
    }
    val commonHeightPx = captureGalleryCarouselCommonHeightPx(
        captureHeightPx = captureHeightPx,
        galleryHeightPx = galleryHeightPx,
    )
    val commonHeight = commonHeightPx?.let { with(density) { it.toDp() } }
    val indicatorPage = captureGalleryCarouselPageIndex(pagerState.currentPage)

    Column(modifier = Modifier.fillMaxWidth()) {
        HorizontalPager(
            state = pagerState,
            modifier = Modifier
                .fillMaxWidth()
                .then(
                    commonHeight?.let { Modifier.height(it) }
                        ?: Modifier.wrapContentHeight()
                ),
            beyondViewportPageCount = 1,
        ) { page ->
            val pageOffset = (
                (page - pagerState.currentPage) - pagerState.currentPageOffsetFraction
            ).coerceIn(-1f, 1f)
            val pivotX = when {
                pageOffset < 0f -> 1f
                pageOffset > 0f -> 0f
                else -> 0.5f
            }
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        rotationY = captureGalleryCarouselRotation(pageOffset)
                        cameraDistance = 16f * density.density
                        transformOrigin = TransformOrigin(pivotX, 0.5f)
                    },
            ) {
                when (captureGalleryCarouselPageIndex(page)) {
                    CAPTURE_CAROUSEL_PAGE -> capturePage(
                        Modifier
                            .onSizeChanged { size ->
                                if (commonHeightPx == null && size.height > 0) {
                                    captureHeightPx = size.height
                                }
                            }
                            .then(
                                if (commonHeightPx != null) Modifier.fillMaxHeight()
                                else Modifier
                            )
                    )
                    GALLERY_CAROUSEL_PAGE -> galleryPage(
                        Modifier
                            .onSizeChanged { size ->
                                if (commonHeightPx == null && size.height > 0) {
                                    galleryHeightPx = size.height
                                }
                            }
                            .then(
                                if (commonHeightPx != null) Modifier.fillMaxHeight()
                                else Modifier
                            )
                    )
                }
                if (discoveryGuideVisible && page == pagerState.currentPage) {
                    SwipeHorizontalGuide(
                        modifier = Modifier
                            .align(Alignment.Center)
                            .offset(
                                y = horizontalDiscoveryGuideYOffsetDp(
                                    HorizontalDiscoveryGuideHost.CAPTURE_SERVICE,
                                ).dp,
                            )
                            .size(width = 200.dp, height = 84.dp),
                    )
                }
            }
        }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 8.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            repeat(CAPTURE_GALLERY_PAGE_COUNT) { page ->
                val selected = page == indicatorPage
                Surface(
                    modifier = Modifier
                        .padding(horizontal = 3.dp)
                        .size(
                            width = if (selected) 18.dp else 6.dp,
                            height = 6.dp,
                        ),
                    shape = CircleShape,
                    color = if (selected) {
                        MaterialTheme.colorScheme.primary
                    } else {
                        MaterialTheme.colorScheme.outlineVariant
                    },
                ) {}
            }
        }
    }
}

private const val CAPTURE_GALLERY_PAGE_COUNT = 2
private const val CAPTURE_CAROUSEL_PAGE = 0
private const val GALLERY_CAROUSEL_PAGE = 1
private const val HORIZONTAL_DISCOVERY_HINT_DELAY_MS = 1_000L
private const val HORIZONTAL_DISCOVERY_HINT_VISIBLE_MS = 3_000L

internal fun captureGalleryCarouselPageIndex(page: Int): Int =
    Math.floorMod(page, CAPTURE_GALLERY_PAGE_COUNT)

internal fun captureGalleryCarouselInitialPage(pageIndex: Int = CAPTURE_CAROUSEL_PAGE): Int {
    val anchor = Int.MAX_VALUE / 2
    val captureAnchor = anchor - Math.floorMod(anchor, CAPTURE_GALLERY_PAGE_COUNT)
    return captureAnchor + Math.floorMod(pageIndex, CAPTURE_GALLERY_PAGE_COUNT)
}

internal fun captureGalleryCarouselRotation(pageOffset: Float): Float =
    pageOffset.coerceIn(-1f, 1f) * 90f

internal fun captureGalleryCarouselCommonHeightPx(
    captureHeightPx: Int,
    galleryHeightPx: Int,
): Int? = if (captureHeightPx > 0 && galleryHeightPx > 0) {
    maxOf(captureHeightPx, galleryHeightPx)
} else {
    null
}

internal fun shouldRunHorizontalDiscoveryHint(
    hintEnabled: Boolean,
    hintAlreadyPlayed: Boolean,
    hostVisible: Boolean,
    isScrollInProgress: Boolean,
    itemCount: Int,
): Boolean =
    hintEnabled &&
        !hintAlreadyPlayed &&
        hostVisible &&
        !isScrollInProgress &&
        itemCount > 1

internal fun shouldEnableMainGestureGuides(
    floatingTourCompleted: Boolean,
    autoChecking: Boolean,
    sharePromptVisible: Boolean,
    updateDialogVisible: Boolean,
): Boolean =
    floatingTourCompleted &&
        !autoChecking &&
        !sharePromptVisible &&
        !updateDialogVisible

internal enum class HorizontalDiscoveryGuideHost {
    PRESET,
    CAPTURE_SERVICE,
}

internal fun horizontalDiscoveryGuideYOffsetDp(
    host: HorizontalDiscoveryGuideHost,
): Int = when (host) {
    HorizontalDiscoveryGuideHost.PRESET -> 0
    HorizontalDiscoveryGuideHost.CAPTURE_SERVICE -> 24
}

@Composable
private fun MainGalleryTaskSummary(
    task: GalleryTranslationTaskEntity,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        color = Color.Transparent,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        MainGalleryTaskSummaryContent(task)
    }
}

@Composable
private fun MainGalleryTaskSummaryPlaceholder() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        color = Color.Transparent,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        MainGalleryTaskSummaryContent(task = null)
    }
}

@Composable
private fun MainGalleryTaskEmptyPlaceholder() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        color = Color.Transparent,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Box {
            MainGalleryTaskSummaryContent(task = null)
            Text(
                stringResource(R.string.gallery_main_no_history_task),
                modifier = Modifier.align(Alignment.Center),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun MainGalleryTaskSummaryContent(
    task: GalleryTranslationTaskEntity?,
) {
    val placeholder = task == null
    val active = placeholder || isMainGalleryTaskActive(task.status)
    val totalCount = task?.totalCount ?: 0
    val completedCount = task?.completedCount ?: 0
    val successCount = task?.successCount ?: 0
    val failedCount = task?.failedCount ?: 0
    val contentModifier = if (placeholder) {
        Modifier
            .graphicsLayer { alpha = 0f }
            .clearAndSetSemantics {}
    } else {
        Modifier
    }

        Column(
            modifier = Modifier
                .padding(12.dp)
                .then(contentModifier),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    stringResource(
                        if (active) {
                            R.string.gallery_main_active_task
                        } else {
                            R.string.gallery_main_latest_task
                        }
                    ),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                )
                Text(
                    stringResource(R.string.gallery_task_images, totalCount),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Text(
                task?.let {
                    mainGalleryTaskPresetLabel(
                        storedName = it.presetName,
                        builtInStoredName = TranslationPresetCatalog.BUILTIN_MANGA_JA_ZH_NAME,
                        builtInDisplayName = stringResource(
                            R.string.settings_translation_preset_builtin_manga
                        ),
                        unsavedDisplayName = stringResource(
                            R.string.settings_translation_preset_unsaved_name
                        ),
                    )
                } ?: stringResource(R.string.settings_translation_preset_unsaved_name),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                stringResource(
                    R.string.gallery_main_progress,
                    completedCount,
                    totalCount,
                ),
                style = MaterialTheme.typography.bodyMedium,
            )
            if (active) {
                LinearProgressIndicator(
                    progress = {
                        mainGalleryTaskProgress(completedCount, totalCount)
                    },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    stringResource(
                        R.string.gallery_task_success_count,
                        successCount,
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
                Text(
                    stringResource(
                        R.string.gallery_task_failed_count,
                        failedCount,
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = if (failedCount > 0) {
                        MaterialTheme.colorScheme.error
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    },
                )
            }
        }
}

internal sealed interface MainGalleryTaskLoadState {
    data object Loading : MainGalleryTaskLoadState
    data class Loaded(
        val task: GalleryTranslationTaskEntity?,
    ) : MainGalleryTaskLoadState
}

internal enum class MainGalleryTaskSlot {
    HIDDEN,
    PLACEHOLDER,
    EMPTY,
    TASK,
}

internal fun mainGalleryTaskSlot(
    canDrawOverlay: Boolean,
    isLoaded: Boolean,
    hasTask: Boolean,
): MainGalleryTaskSlot = when {
    !canDrawOverlay -> MainGalleryTaskSlot.HIDDEN
    !isLoaded -> MainGalleryTaskSlot.PLACEHOLDER
    hasTask -> MainGalleryTaskSlot.TASK
    else -> MainGalleryTaskSlot.EMPTY
}

internal fun isMainGalleryTaskActive(status: GalleryTaskStatus): Boolean =
    status == GalleryTaskStatus.QUEUED ||
        status == GalleryTaskStatus.RUNNING ||
        status == GalleryTaskStatus.WAITING_RETRY

internal fun mainUsageTextRes(showCaptureControls: Boolean): Int =
    if (showCaptureControls) {
        R.string.main_usage_text
    } else {
        R.string.main_usage_overlay_permission_required
    }

internal fun mainGalleryTaskProgress(completedCount: Int, totalCount: Int): Float =
    if (totalCount <= 0) {
        0f
    } else {
        (completedCount.toFloat() / totalCount).coerceIn(0f, 1f)
    }

internal fun mainGalleryTaskPresetLabel(
    storedName: String,
    builtInStoredName: String,
    builtInDisplayName: String,
    unsavedDisplayName: String,
): String = when {
    storedName.isBlank() -> unsavedDisplayName
    storedName == builtInStoredName -> builtInDisplayName
    else -> storedName
}

@Composable
private fun StatusPresetCarousel(
    initialPageIndex: Int,
    onPageChanged: (Int) -> Unit,
    canDrawOverlay: Boolean,
    region: CaptureRegion?,
    shizukuAvail: ShizukuCapabilities.Availability,
    batteryOk: Boolean,
    serviceRunning: Boolean,
    presets: List<TranslationPreset>,
    activePresetId: String,
    modelIssuesByPreset: Map<String, List<TranslationPresetModelIssue>>?,
    onPresetSelected: (TranslationPreset) -> Unit,
    onPresetBlocked: () -> Unit,
    showPresetDiscoveryHint: Boolean,
    onPresetPageSeen: () -> Unit,
    showPresetCarouselDiscoveryHint: Boolean,
    onPresetCarouselSeen: () -> Unit,
) {
    val initialPage = remember {
        mainStatusPresetInitialPage(initialPageIndex)
    }
    val pagerState = rememberPagerState(
        initialPage = initialPage,
        pageCount = { STATUS_PRESET_PAGE_COUNT },
    )
    val currentOnPageChanged by rememberUpdatedState(onPageChanged)
    val currentOnPresetPageSeen by rememberUpdatedState(onPresetPageSeen)
    var discoveryHintPlayed by rememberSaveable { mutableStateOf(false) }
    var discoveryGuideVisible by remember { mutableStateOf(false) }

    LaunchedEffect(pagerState) {
        snapshotFlow { pagerState.settledPage }
            .distinctUntilChanged()
            .collect { settledPage ->
                currentOnPageChanged(settledPage)
                if (mainStatusPresetPageWasSeen(settledPage, pagerState.pageCount)) {
                    currentOnPresetPageSeen()
                }
            }
    }

    LaunchedEffect(pagerState, showPresetDiscoveryHint) {
        if (!showPresetDiscoveryHint) return@LaunchedEffect
        delay(STATUS_PRESET_DISCOVERY_HINT_DELAY_MS)
        if (
            !shouldRunMainStatusPresetHint(
                presetPageSeen = false,
                hintAlreadyPlayed = discoveryHintPlayed,
                settledPage = pagerState.settledPage,
                isScrollInProgress = pagerState.isScrollInProgress,
                pageCount = pagerState.pageCount,
            )
        ) {
            return@LaunchedEffect
        }

        discoveryHintPlayed = true
        discoveryGuideVisible = true
        try {
            pagerState.animateScrollToPage(
                page = STATUS_PAGE,
                pageOffsetFraction = STATUS_PRESET_DISCOVERY_HINT_OFFSET_FRACTION,
                animationSpec = tween(
                    durationMillis = STATUS_PRESET_DISCOVERY_HINT_REVEAL_MS,
                    easing = FastOutSlowInEasing,
                ),
            )
            delay(STATUS_PRESET_DISCOVERY_HINT_HOLD_MS)
            pagerState.animateScrollToPage(
                page = STATUS_PAGE,
                animationSpec = spring(
                    dampingRatio = Spring.DampingRatioMediumBouncy,
                    stiffness = Spring.StiffnessVeryLow,
                ),
            )
        } finally {
            discoveryGuideVisible = false
        }
    }

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(presetPaneHeight(196, LocalDensity.current.fontScale).dp),
    ) {
        VerticalPager(
            state = pagerState,
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = MainScreenHorizontalPadding),
            pageSpacing = 12.dp,
        ) { page ->
            when (page) {
                STATUS_PAGE -> StatusCard(
                    canDrawOverlay = canDrawOverlay,
                    region = region,
                    shizukuAvail = shizukuAvail,
                    batteryOk = batteryOk,
                    serviceRunning = serviceRunning,
                    modifier = Modifier.fillMaxSize(),
                )
                PRESET_PAGE -> PresetCarouselCard(
                    presets = presets,
                    activePresetId = activePresetId,
                    modelIssuesByPreset = modelIssuesByPreset,
                    onPresetSelected = onPresetSelected,
                    onPresetBlocked = onPresetBlocked,
                    showHorizontalDiscoveryHint =
                        showPresetCarouselDiscoveryHint &&
                            pagerState.settledPage == PRESET_PAGE,
                    onHorizontalCarouselSeen = onPresetCarouselSeen,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
        Column(
            modifier = Modifier
                .align(Alignment.CenterEnd)
                .padding(end = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            repeat(STATUS_PRESET_PAGE_COUNT) { page ->
                Surface(
                    modifier = Modifier.size(
                        width = 6.dp,
                        height = if (page == pagerState.currentPage) 16.dp else 6.dp,
                    ),
                    shape = CircleShape,
                    color = if (page == pagerState.currentPage) {
                        MaterialTheme.colorScheme.primary
                    } else {
                        MaterialTheme.colorScheme.outlineVariant
                    },
                ) {}
            }
        }
        if (discoveryGuideVisible) {
            SwipeUpGuide(
                modifier = Modifier
                    .align(Alignment.Center)
                    .size(width = 64.dp, height = 148.dp),
            )
        }
    }
}

private const val STATUS_PRESET_PAGE_COUNT = 2
private const val STATUS_PAGE = 0
private const val PRESET_PAGE = 1
private const val STATUS_PRESET_DISCOVERY_HINT_DELAY_MS = 1_000L
private const val STATUS_PRESET_DISCOVERY_HINT_REVEAL_MS = 650
private const val STATUS_PRESET_DISCOVERY_HINT_HOLD_MS = 1_500L
private const val STATUS_PRESET_DISCOVERY_HINT_OFFSET_FRACTION = 0.18f

internal fun mainStatusPresetInitialPage(pageIndex: Int): Int =
    pageIndex.coerceIn(STATUS_PAGE, PRESET_PAGE)

internal fun shouldRunMainStatusPresetHint(
    presetPageSeen: Boolean,
    hintAlreadyPlayed: Boolean,
    settledPage: Int,
    isScrollInProgress: Boolean,
    pageCount: Int,
): Boolean =
    !presetPageSeen &&
        !hintAlreadyPlayed &&
        settledPage == STATUS_PAGE &&
        !isScrollInProgress &&
        pageCount > PRESET_PAGE

internal fun mainStatusPresetPageWasSeen(settledPage: Int, pageCount: Int): Boolean =
    pageCount > PRESET_PAGE && settledPage == PRESET_PAGE

@Composable
private fun StatusCard(
    canDrawOverlay: Boolean,
    region: CaptureRegion?,
    shizukuAvail: ShizukuCapabilities.Availability,
    batteryOk: Boolean,
    serviceRunning: Boolean,
    modifier: Modifier = Modifier,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface
        ),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                stringResource(R.string.main_status_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold
            )
            StatusRow(
                stringResource(R.string.main_status_capture_service),
                ok = serviceRunning,
                detail = stringResource(if (serviceRunning) R.string.main_status_running else R.string.main_status_idle)
            )
            StatusRow(stringResource(R.string.main_status_overlay_perm), canDrawOverlay)
            StatusRow(
                stringResource(R.string.main_status_region),
                ok = true,
                detail = region?.let {
                    stringResource(R.string.main_status_region_format, it.width, it.height, it.left, it.top)
                } ?: stringResource(R.string.main_status_region_full)
            )
            StatusRow(
                stringResource(R.string.main_status_shizuku),
                ok = shizukuAvail == ShizukuCapabilities.Availability.READY,
                detail = stringResource(
                    when (shizukuAvail) {
                        ShizukuCapabilities.Availability.READY -> R.string.main_status_shizuku_ready
                        ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED -> R.string.main_status_shizuku_not_granted
                        ShizukuCapabilities.Availability.INSTALLED_NOT_PAIRED -> R.string.main_status_shizuku_not_paired
                        ShizukuCapabilities.Availability.INSTALLED_COMPATIBILITY_REQUIRED -> R.string.main_status_shizuku_compatibility_required
                        ShizukuCapabilities.Availability.NOT_RUNNING -> R.string.main_status_shizuku_not_running
                        ShizukuCapabilities.Availability.NOT_INSTALLED -> R.string.main_status_shizuku_not_installed
                    }
                )
            )
            StatusRow(stringResource(R.string.main_status_battery_whitelist), batteryOk)
        }
    }
}

@Composable
internal fun PresetCarouselCard(
    presets: List<TranslationPreset>,
    activePresetId: String,
    modelIssuesByPreset: Map<String, List<TranslationPresetModelIssue>>?,
    onPresetSelected: (TranslationPreset) -> Unit,
    onPresetBlocked: () -> Unit,
    showHorizontalDiscoveryHint: Boolean = false,
    onHorizontalCarouselSeen: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface,
        ),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(
            modifier = Modifier.padding(vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(R.string.main_preset_title),
                modifier = Modifier.padding(horizontal = 16.dp),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            if (presets.isEmpty()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(122.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = stringResource(R.string.main_preset_loading),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            } else {
                PresetCarousel(
                    presets = presets,
                    activePresetId = activePresetId,
                    modelIssuesByPreset = modelIssuesByPreset,
                    onPresetSelected = onPresetSelected,
                    onPresetBlocked = onPresetBlocked,
                    showHorizontalDiscoveryHint = showHorizontalDiscoveryHint,
                    onHorizontalCarouselSeen = onHorizontalCarouselSeen,
                )
            }
        }
    }
}

@Composable
internal fun PresetCarousel(
    presets: List<TranslationPreset>,
    activePresetId: String,
    modelIssuesByPreset: Map<String, List<TranslationPresetModelIssue>>?,
    onPresetSelected: (TranslationPreset) -> Unit,
    onPresetBlocked: () -> Unit,
    showHorizontalDiscoveryHint: Boolean = false,
    onHorizontalCarouselSeen: () -> Unit = {},
) {
    val ids = remember(presets) { presets.map { it.id } }
    val pager = rememberPagerState(initialPage = presetCarouselInitialPage(ids.size, presetCarouselActiveIndex(ids, activePresetId))) {
        presetCarouselPageCount(ids.size)
    }
    val scope = rememberCoroutineScope()
    val seen by rememberUpdatedState(onHorizontalCarouselSeen)
    val select by rememberUpdatedState<(Int) -> Unit> {
        selectSettledPreset(it, presets, activePresetId, modelIssuesByPreset, onPresetSelected, onPresetBlocked)
    }
    val progress = remember { Animatable(0f) }
    var pending by remember { mutableStateOf<Int?>(null) }
    var showGuide by remember { mutableStateOf(false) }
    var guidePlayed by rememberSaveable { mutableStateOf(false) }
    val fonts = LocalDensity.current.fontScale

    // Finish synchronising an externally changed selection before listening to the pager.
    // Accessibility can reach a page without ever emitting an intermediate scrolling frame.
    LaunchedEffect(pager, ids, activePresetId) {
        pending = null
        if (ids.isEmpty()) return@LaunchedEffect
        val activeIndex = ids.indexOf(activePresetId)
        if (activeIndex >= 0) {
            val target = presetCarouselNearestPage(pager.settledPage, ids.size, activeIndex)
            if (pager.settledPage != target) pager.scrollToPage(target)
        }
        val pages = PresetPageVisits(pager.settledPage)
        snapshotFlow { pager.isScrollInProgress to pager.settledPage }.collectLatest { (moving, page) ->
            if (moving) {
                showGuide = false
                return@collectLatest
            }
            if (pages.newArrival(page)) seen()
            if (!pages.needsSelection(page)) return@collectLatest
            pending = page
            try {
                progress.snapTo(0f)
                progress.animateTo(1f, tween(PRESET_AUTO_APPLY_SETTLE_DELAY_MS.toInt(), easing = LinearEasing))
                pages.handled(page)
                select(page)
            } finally {
                pending = null
            }
        }
    }
    LaunchedEffect(showHorizontalDiscoveryHint, ids.size, pager) {
        if (!showHorizontalDiscoveryHint || guidePlayed || ids.size < 2) return@LaunchedEffect
        delay(HORIZONTAL_DISCOVERY_HINT_DELAY_MS)
        if (pager.isScrollInProgress) return@LaunchedEffect
        guidePlayed = true
        showGuide = true
        try { delay(HORIZONTAL_DISCOVERY_HINT_VISIBLE_MS) } finally { showGuide = false }
    }

    Box(Modifier.fillMaxWidth().height(presetPaneHeight(140, fonts).dp)) {
        HorizontalPager(state = pager, modifier = Modifier.fillMaxSize().testTag("preset-pages"),
            contentPadding = PaddingValues(horizontal = 46.dp), pageSpacing = 12.dp) { page ->
            val index = presetCarouselItemIndex(page, presets.size) ?: return@HorizontalPager
            val entry = presets[index]
            val centered = page == pager.settledPage
            val applied = entry.id == activePresetId
            val accent = MaterialTheme.colorScheme.primary
            val style = Modifier.fillMaxWidth().height(presetPaneHeight(132, fonts).dp)
                .presetAutoApplyFlowBorder(page == pending, { progress.value }, accent)
                .graphicsLayer {
                    val offset = ((page - pager.currentPage) - pager.currentPageOffsetFraction).coerceIn(-1f, 1f)
                    cameraDistance = 14f * density
                    transformOrigin = TransformOrigin(when {
                        offset < 0f -> 1f
                        offset > 0f -> 0f
                        else -> 0.5f
                    }, 0.5f)
                    rotationY = presetCarouselOutwardRotation(offset)
                    scaleX = presetCarouselScale(offset)
                    scaleY = scaleX
                    alpha = 1f - 0.22f * abs(offset)
                }
                .semantics { selected = applied }
                .testTag("preset-" + entry.id)
            // A side card and a TalkBack click both move to the same page; the selection
            // is applied only after the page settles, also for key and swipe navigation.
            val navigation = if (centered) Modifier else Modifier.clickable {
                scope.launch { pager.animateScrollToPage(page) }
            }
            PresetChoiceCard(entry, applied, style.then(navigation))
        }
        if (showGuide) SwipeHorizontalGuide(
            Modifier.align(Alignment.Center)
                .offset(y = horizontalDiscoveryGuideYOffsetDp(HorizontalDiscoveryGuideHost.PRESET).dp)
                .size(width = 200.dp, height = 84.dp)
        )
    }
}

internal class PresetPageVisits(initialPage: Int) {
    private var arrival = initialPage
    private var completed = initialPage

    fun newArrival(page: Int): Boolean {
        if (page == arrival) return false
        arrival = page
        return true
    }

    fun needsSelection(page: Int): Boolean = page != completed
    fun handled(page: Int) { completed = page }
}

internal fun presetPaneHeight(base: Int, fontScale: Float): Float =
    base + 110f * (fontScale - 1f).coerceAtLeast(0f)

@Composable
private fun PresetChoiceCard(preset: TranslationPreset, active: Boolean, modifier: Modifier) {
    val colors = MaterialTheme.colorScheme
    val accent = if (active) colors.primary else colors.outlineVariant
    Card(modifier, colors = CardDefaults.cardColors(containerColor = Color.Transparent, contentColor = colors.onSurface),
        border = BorderStroke(1.dp, accent), elevation = CardDefaults.cardElevation(0.dp)) {
        Column(Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(translationPresetDisplayName(preset), style = MaterialTheme.typography.titleSmall,
                color = if (active) colors.primary else colors.onSurface, fontWeight = FontWeight.SemiBold,
                maxLines = mainTranslationPresetNameMaxLines(preset.id), overflow = TextOverflow.Ellipsis)
            for (line in mainPresetDetailLines(translationPresetSummary(preset))) {
                Text(line, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant,
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

internal fun selectSettledPreset(
    page: Int,
    presets: List<TranslationPreset>,
    activePresetId: String,
    modelIssuesByPreset: Map<String, List<TranslationPresetModelIssue>>?,
    onPresetSelected: (TranslationPreset) -> Unit,
    onPresetBlocked: () -> Unit,
) {
    val index = presetCarouselItemIndex(page, presets.size) ?: return
    val preset = presets[index]
    if (preset.id == activePresetId) return
    if (presetCarouselCanApply(modelIssuesByPreset?.get(preset.id))) {
        onPresetSelected(preset)
    } else {
        onPresetBlocked()
    }
}

internal fun CoroutineScope.launchPresetEdit(context: Context, edit: suspend () -> Unit) = launch {
    try {
        edit()
    } catch (_: SecureSettingsUnavailableException) {
        Toast.makeText(context, R.string.settings_secure_storage_unavailable, Toast.LENGTH_LONG).show()
    }
}

internal class HomePresetPicker(
    val entries: List<TranslationPreset>,
    val active: String,
    val issues: Map<String, List<TranslationPresetModelIssue>>?,
    val select: (TranslationPreset) -> Unit,
    val blocked: () -> Unit,
)

@Composable
internal fun rememberHomePresetPicker(
    settings: AppSettings?, viewModel: MainViewModel, snackbar: SnackbarHostState, enabled: Boolean = true,
): HomePresetPicker {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val owner = LocalLifecycleOwner.current
    val draftLabel = stringResource(R.string.settings_translation_preset_unsaved_name)
    val missingModels = stringResource(R.string.main_preset_models_not_ready_message)
    val credentials = remember(settings) { settings?.let { dev.clickn.translate.data.PresetCredentialPolicy.capture("", it) } }
    var matching by remember(viewModel, settings?.translationPresets, credentials) { mutableStateOf<Set<String>?>(null) }
    LaunchedEffect(viewModel, settings?.translationPresets, credentials) {
        if (settings != null) {
            matching = try { viewModel.matchingCredentialPresetIds(settings) }
            catch (_: SecureSettingsUnavailableException) { emptySet() }
        }
    }
    val plans = remember(settings, draftLabel, matching) {
        if (settings == null) null else matching?.let { presetCarouselPlans(settings, draftLabel, it) }
    }
    val entries = plans?.presets.orEmpty()
    val active = plans?.currentPresetId.orEmpty()
    var issues by remember(viewModel, entries) { mutableStateOf<Map<String, List<TranslationPresetModelIssue>>?>(null) }
    LaunchedEffect(owner, viewModel, entries) {
        if (entries.isNotEmpty()) owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            issues = viewModel.presetModelIssues(entries)
        }
    }
    var targetId by rememberSaveable { mutableStateOf<String?>(null) }
    var saving by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var applying by remember { mutableStateOf(false) }
    val target = entries.find { it.id == targetId }
    fun dismiss() { targetId = null; saving = false; name = "" }
    fun apply(target: TranslationPreset, draft: TranslationPreset? = null) {
        if (!enabled || applying) return
        dismiss()
        applying = true
        scope.launchPresetEdit(context) {
            try {
                val done = if (draft != null) viewModel.saveTranslationPresetAndApply(draft, target.id)
                    else viewModel.applyTranslationPreset(target.id)
                if (!done) {
                    issues = viewModel.presetModelIssues(entries)
                    snackbar.showSnackbar(missingModels)
                }
            } finally { applying = false }
        }
    }
    if (enabled && target != null) {
        if (saving) {
            val draft = entries.firstOrNull { it.id == TranslationPresetCatalog.UNSAVED_DRAFT_ID }
            val existing = entries.filter { it.id != TranslationPresetCatalog.UNSAVED_DRAFT_ID }.map { translationPresetDisplayName(it) }
            val duplicate = translationPresetNameExists(name, existing)
            CatalystAlertDialog(onDismissRequest = ::dismiss,
                title = { Text(stringResource(R.string.settings_translation_preset_save_dialog_title)) },
                text = {
                    OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(),
                        label = { Text(stringResource(R.string.settings_translation_preset_name)) },
                        placeholder = { Text(stringResource(R.string.settings_translation_preset_name_placeholder)) },
                        singleLine = true, isError = duplicate, supportingText = if (duplicate) {
                            { Text(stringResource(R.string.settings_translation_preset_name_duplicate)) }
                        } else null)
                },
                confirmButton = {
                    TextButton(enabled = draft != null && normalizedTranslationPresetName(name) != null && !duplicate,
                        onClick = { draft?.let { namedTranslationPresetOrNull(it, name, newCustomPresetId()) }?.let { apply(target, it) } }) {
                        Text(stringResource(R.string.main_preset_save_then_apply))
                    }
                }, dismissButton = { CancelPresetSwitch(::dismiss) })
        } else {
            CatalystAlertDialog(onDismissRequest = ::dismiss, title = { Text(stringResource(R.string.main_preset_unsaved_switch_title)) },
                text = { Text(stringResource(R.string.main_preset_unsaved_switch_message, translationPresetDisplayName(target))) },
                confirmButton = { TextButton(onClick = { saving = true }) { Text(stringResource(R.string.main_preset_save_then_apply)) } },
                dismissButton = { androidx.compose.foundation.layout.FlowRow {
                    TextButton(onClick = { apply(target) }) { Text(stringResource(R.string.main_preset_discard_then_apply)) }
                    CancelPresetSwitch(::dismiss)
                } })
        }
    }
    return HomePresetPicker(entries, active, issues, select = { chosen ->
        if (enabled && !applying) {
            if (shouldConfirmUnsavedPresetSwitch(active, chosen.id)) targetId = chosen.id
            else apply(chosen)
        }
    }, blocked = { if (enabled && !applying) scope.launch { snackbar.showSnackbar(missingModels) } })
}

@Composable
private fun CancelPresetSwitch(close: () -> Unit) {
    TextButton(onClick = close) { Text(stringResource(R.string.main_preset_switch_cancel)) }
}

internal data class PresetCarouselPlans(
    val presets: List<TranslationPreset>,
    val currentPresetId: String,
)

internal fun mainTranslationPresetNameMaxLines(presetId: String): Int =
    if (TranslationPresetCatalog.isBuiltIn(presetId)) 1 else 2

internal fun presetCarouselPlans(
    settings: AppSettings,
    unsavedPresetName: String,
    credentialMatchedPresetIds: Set<String>? = null,
): PresetCarouselPlans {
    val savedPresets = TranslationPresetCatalog.all(settings.translationPresets)
        .filterNot { it.id == TranslationPresetCatalog.UNSAVED_DRAFT_ID }
    val settingsHash = TranslationPresetCatalog.hashForSettings(settings)
    val matchingPreset = savedPresets.firstOrNull {
        it.id == settings.activeTranslationPresetId &&
            (credentialMatchedPresetIds == null || it.id in credentialMatchedPresetIds) &&
            TranslationPresetCatalog.matchesHash(it, settingsHash)
    } ?: savedPresets.firstOrNull {
        (credentialMatchedPresetIds == null || it.id in credentialMatchedPresetIds) &&
        TranslationPresetCatalog.matchesHash(it, settingsHash)
    }
    if (matchingPreset != null) {
        return PresetCarouselPlans(
            presets = savedPresets,
            currentPresetId = matchingPreset.id,
        )
    }

    val draft = TranslationPresetCatalog.fromSettings(
        id = TranslationPresetCatalog.UNSAVED_DRAFT_ID,
        name = unsavedPresetName,
        shortName = unsavedPresetName.take(8),
        settings = settings,
    )
    return PresetCarouselPlans(
        presets = listOf(draft) + savedPresets,
        currentPresetId = draft.id,
    )
}

internal fun presetCarouselPageCount(itemCount: Int): Int = when {
    itemCount <= 0 -> 0
    itemCount == 1 -> 1
    else -> Int.MAX_VALUE
}

internal fun presetCarouselActiveIndex(presetIds: List<String>, activePresetId: String): Int =
    presetIds.indexOf(activePresetId).takeIf { it >= 0 } ?: 0

internal fun presetCarouselItemIndex(page: Int, itemCount: Int): Int? =
    itemCount.takeIf { it > 0 }?.let { Math.floorMod(page, it) }

internal fun presetCarouselCanApply(modelIssues: List<TranslationPresetModelIssue>?): Boolean =
    modelIssues?.let(::translationPresetCanApply) == true

internal fun presetCarouselIsApplied(
    presetId: String,
    activePresetId: String,
): Boolean = presetId == activePresetId

internal fun mainPresetDetailLines(summary: String): List<String> =
    summary.lineSequence().take(MAIN_PRESET_DETAIL_COUNT).toList()

private const val MAIN_PRESET_DETAIL_COUNT = 4
private const val PRESET_AUTO_APPLY_SETTLE_DELAY_MS = 600L

internal data class PresetFlowSegment(
    val startDistance: Float,
    val stopDistance: Float,
)

internal fun presetFlowSegments(
    progress: Float,
    pathLength: Float,
): List<PresetFlowSegment> {
    if (pathLength <= 0f) return emptyList()
    val stop = progress.coerceIn(0f, 1f) * pathLength
    return if (stop <= 0f) {
        emptyList()
    } else {
        listOf(PresetFlowSegment(0f, stop))
    }
}

private fun Modifier.presetAutoApplyFlowBorder(
    visible: Boolean,
    progress: () -> Float,
    color: Color,
): Modifier = if (!visible) {
    this
} else {
    drawWithCache {
        val strokeWidth = 1.dp.toPx()
        val outset = strokeWidth / 2
        val corner = CornerRadius(12.dp.toPx() + outset)
        val outline = Path().apply {
            addRoundRect(RoundRect(-outset, -outset, size.width + outset, size.height + outset, corner))
        }
        val measure = PathMeasure().apply { setPath(outline, true) }
        val stroke = Stroke(width = strokeWidth, cap = StrokeCap.Round)
        val traced = Path()
        onDrawWithContent {
            drawContent()
            val distance = progress().coerceIn(0f, 1f) * measure.length
            if (distance > 0f) {
                traced.reset()
                measure.getSegment(0f, distance, traced)
                drawPath(traced, color, style = stroke)
            }
        }
    }
}

internal fun shouldConfirmUnsavedPresetSwitch(
    currentPresetId: String,
    targetPresetId: String,
): Boolean =
    currentPresetId == TranslationPresetCatalog.UNSAVED_DRAFT_ID &&
        targetPresetId != currentPresetId

internal fun presetCarouselInitialPage(itemCount: Int, activeIndex: Int): Int {
    if (itemCount <= 1) return 0
    val anchor = Int.MAX_VALUE / 2
    val normalizedIndex = Math.floorMod(activeIndex, itemCount)
    return anchor - Math.floorMod(anchor, itemCount) + normalizedIndex
}

internal fun presetCarouselNearestPage(
    currentPage: Int,
    itemCount: Int,
    targetIndex: Int,
): Int {
    if (itemCount <= 1) return 0
    val lastPage = (Int.MAX_VALUE - 1).toLong()
    val current = currentPage.toLong().coerceIn(0L, lastPage)
    val target = Math.floorMod(targetIndex, itemCount)
    val forward = Math.floorMod(target - (current % itemCount).toInt(), itemCount)
    val next = current + forward
    val previous = next - itemCount
    return when {
        next > lastPage -> previous
        previous < 0L -> next
        current - previous < next - current -> previous
        else -> next
    }.toInt()
}

internal fun presetCarouselOutwardRotation(pageOffset: Float, maxRotation: Float = 18f): Float =
    pageOffset.coerceIn(-1f, 1f) * maxRotation

internal fun presetCarouselScale(pageOffset: Float): Float =
    1f - abs(pageOffset.coerceIn(-1f, 1f)) * 0.08f

@Composable
private fun StatusRow(label: String, ok: Boolean, detail: String? = null) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.fillMaxWidth()
    ) {
        Surface(
            shape = CircleShape,
            color = if (ok) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.outline,
            modifier = Modifier.size(8.dp)
        ) {}
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier
                .padding(start = 12.dp)
                .weight(1f)
        )
        Text(
            text = detail ?: stringResource(if (ok) R.string.main_status_enabled else R.string.main_status_disabled),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun ActionCard(
    title: String,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = modifier
            .padding(horizontal = MainScreenHorizontalPadding)
            .fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface
        ),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Text(
                title,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold
            )
            content()
        }
    }
}

private val MainScreenHorizontalPadding = 16.dp

internal fun openOverlayPermissionSettings(context: Context) {
    context.startActivity(Intent(context, OverlayPermissionGuideActivity::class.java))
}

@HiltViewModel
class MainViewModel @Inject constructor(
    private val repo: SettingsRepository,
    galleryTranslationRepository: GalleryTranslationRepository,
    private val shizukuManager: ShizukuManager,
    private val appPermissions: AppPermissionCoordinator,
    private val shizukuCapabilities: ShizukuCapabilities,
    private val llamaEngineHolder: LlamaEngineHolder,
    private val paddleModelInstaller: PaddleModelInstaller,
    private val mangaOcrModelInstaller: MangaOcrModelInstaller,
    private val orientationModelInstaller: OrientationModelInstaller,
    private val arabicModels: dagger.Lazy<dev.clickn.translate.ocr.TesseractModelStore>,
    private val mlKit: dagger.Lazy<dev.clickn.translate.translate.MlKitOnDeviceTranslator>,
) : ViewModel() {
    private var sharePromptEntryRecorded = false
    val settings = repo.settings
    val featuredGalleryTask = galleryTranslationRepository.observeFeaturedTask()

    suspend fun currentRegion(): CaptureRegion? = repo.get().captureRegion
    suspend fun clearRegion() {
        repo.update { it.copy(captureRegion = null) }
    }
    suspend fun recordMainScreenEntryForSharePrompt(): Boolean {
        if (sharePromptEntryRecorded) return false
        sharePromptEntryRecorded = true
        return repo.recordMainScreenEntryForSharePrompt()
    }
    suspend fun markSharePromptShown() {
        repo.markSharePromptShown()
    }
    suspend fun hasSeenMainStatusPreset(): Boolean = repo.hasSeenMainStatusPreset()
    suspend fun markMainStatusPresetSeen() {
        repo.markMainStatusPresetSeen()
    }
    suspend fun hasSeenMainPresetCarousel(): Boolean = repo.hasSeenMainPresetCarousel()
    suspend fun markMainPresetCarouselSeen() {
        repo.markMainPresetCarouselSeen()
    }
    suspend fun hasSeenMainCaptureGallery(): Boolean = repo.hasSeenMainCaptureGallery()
    suspend fun markMainCaptureGallerySeen() {
        repo.markMainCaptureGallerySeen()
    }
    fun shizukuAvailability(context: android.content.Context): ShizukuCapabilities.Availability =
        shizukuCapabilities.availability(context)
    suspend fun enableAccessibilityViaShizuku(): Boolean = appPermissions.configureIfReady().accessibilityConnected
    suspend fun grantOverlayPermissionViaShizuku(): Boolean = appPermissions.configure().overlayGranted
    internal suspend fun presetModelIssues(presets: List<TranslationPreset>): Map<String, List<TranslationPresetModelIssue>> =
        withContext(Dispatchers.IO) {
            inspectHomePresets(presets,
                deviceSupportsLlm = llamaEngineHolder::isDeviceCapable,
                llmInstalled = llamaEngineHolder::isModelInstalled,
                paddleInstalled = { paddleModelInstaller.checkInstalled(it) != null },
                mangaInstalled = { mangaOcrModelInstaller.checkInstalled() != null },
                orientationInstalled = { orientationModelInstaller.checkFullyInstalled() != null },
                arabicInstalled = {
                    val store = arabicModels.get()
                    store.refresh()
                    store.state.value.ready
                },
                downloadedLanguages = { mlKit.get().getDownloadedLanguageModels() })
        }

    suspend fun applyTranslationPreset(id: String): Boolean {
        if (!canSelect(id)) return false
        return repo.applyTranslationPreset(id) != null
    }

    suspend fun matchingCredentialPresetIds(source: AppSettings) = repo.matchingCredentialPresetIds(source)

    suspend fun saveTranslationPresetAndApply(presetToSave: TranslationPreset, targetId: String): Boolean {
        if (!canSelect(targetId)) return false
        return repo.applyTranslationPreset(targetId, presetToSave) != null
    }

    private suspend fun canSelect(id: String): Boolean {
        val preset = TranslationPresetCatalog.find(repo.get().translationPresets, id) ?: return false
        return translationPresetCanApply(presetModelIssues(listOf(preset)).getValue(id))
    }

    /** 透传 Shizuku binder 状态 flow——UI collect 后状态变化立即重算 Availability。 */
    val shizukuBinderAlive: kotlinx.coroutines.flow.StateFlow<Boolean> = shizukuManager.binderAlive
    /** Shizuku 是否拿到了 shell 特权（已配对）。binder 通但未配对时为 false。 */
    val shizukuShellPrivilegeOk: kotlinx.coroutines.flow.StateFlow<Boolean> = shizukuManager.shellPrivilegeOk
}

/** Resolve installed packages once for the requested set. A new call re-reads storage after a download or removal. */
internal suspend fun inspectHomePresets(presets: List<TranslationPreset>, deviceSupportsLlm: () -> Boolean,
    llmInstalled: (dev.clickn.translate.llm.LlmModelKind) -> Boolean,
    paddleInstalled: (dev.clickn.translate.data.PaddleModelVersion) -> Boolean, mangaInstalled: () -> Boolean,
    orientationInstalled: () -> Boolean, arabicInstalled: suspend () -> Boolean,
    downloadedLanguages: suspend () -> Set<String>): Map<String,List<TranslationPresetModelIssue>> {
    if (presets.isEmpty()) return emptyMap()
    val requiresArabic = presets.any { preset ->
        preset.ocrEngine == dev.clickn.translate.data.OcrEngineKind.TESSERACT_ARABIC ||
            preset.ocrEngine == dev.clickn.translate.data.OcrEngineKind.ML_KIT_AUTO &&
            dev.clickn.translate.data.AutoOcrSettings.languageKey(preset.sourceLang) == "ar"
    }
    val arabic = requiresArabic && arabicInstalled()
    val languages = if (presets.any { it.translatorEngine == dev.clickn.translate.data.TranslatorEngine.GOOGLE_ML_KIT }) {
        try { downloadedLanguages() } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
        catch (_: Exception) { emptySet() }
    } else emptySet()
    val capable = presets.any { localLlmModelKindFor(it.translatorEngine) != null } && deviceSupportsLlm()
    val manga = presets.any { it.ocrEngine == dev.clickn.translate.data.OcrEngineKind.MANGA_OCR_JA } && mangaInstalled()
    val orientation = presets.any { it.textOrientationAutoDetect } && orientationInstalled()
    val local = mutableMapOf<dev.clickn.translate.llm.LlmModelKind,Boolean>()
    val paddle = mutableMapOf<dev.clickn.translate.data.PaddleModelVersion,Boolean>()
    return presets.associate { p -> p.id to translationPresetModelIssues(p, capable,
        { kind -> local.getOrPut(kind) { llmInstalled(kind) } },
        { version -> paddle.getOrPut(version) { paddleInstalled(version) } }, manga, orientation, arabic, languages) }
}
