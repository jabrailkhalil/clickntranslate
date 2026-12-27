// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import android.widget.Toast
import android.content.Context
import android.content.Intent
import android.net.Uri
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
import androidx.compose.foundation.layout.BoxWithConstraints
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
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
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
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.rememberTextMeasurer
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
import dev.clickn.translate.data.Languages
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
import dev.clickn.translate.tts.ttsPresetSummaryLabelRes
import dev.clickn.translate.update.ReleaseApk
import dev.clickn.translate.update.UpdateViewModel
import dev.clickn.translate.update.UpdateChecker
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CancellationException
import java.io.IOException
import kotlinx.coroutines.withContext
import kotlin.math.abs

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
    val serviceRunning by CaptureServiceState.running.collectAsStateWithLifecycle()
    val showCaptureControls = showCaptureStartControls(canDrawOverlay, serviceRunning, shizukuAvail)
    val appSettings by viewModel.settings.collectAsStateWithLifecycle(initialValue = null)
    val featured = remember(viewModel) {
        viewModel.featuredGalleryTask.map<GalleryTranslationTaskEntity?, MainGalleryTaskLoadState> { MainGalleryTaskLoadState.Loaded(it) }
    }
    val featuredGalleryTaskState by featured.collectAsStateWithLifecycle(initialValue = MainGalleryTaskLoadState.Loading)
    val photos = remember { ActivityResultContracts.PickMultipleVisualMedia(GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK) }
    val galleryPicker = rememberLauncherForActivityResult(photos) { uris ->
        if (uris.isNotEmpty()) onGalleryImagesSelected(uris.map(Uri::toString))
    }
    val snackbarHostState = remember { SnackbarHostState() }
    val picker = rememberHomePresetPicker(appSettings, viewModel, snackbarHostState)
    val preferredStartMode by CaptureStartPreference.mode.collectAsStateWithLifecycle()
    val accessibilityConnected by dev.clickn.translate.trigger.ClickTranslateAccessibilityService.connected.collectAsStateWithLifecycle()
    val startMode = resolveCaptureStartMode(preferredStartMode, shizukuAvail)
    var overlayPermissionRequestRunning by remember { mutableStateOf(false) }
    var showClearRegionDialog by remember { mutableStateOf(false) }
    var showSharePrompt by rememberSaveable { mutableStateOf(false) }
    var discovery by remember(viewModel) { mutableStateOf(HomeGuideProgress()) }
    fun discovered(guide: HomeGuide, persist: suspend () -> Unit) {
        if (guide in discovery.seen) return
        discovery = discovery.copy(seen = discovery.seen + guide)
        viewModel.recordGuide(persist)
    }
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
        val saved = buildSet {
            if (viewModel.hasSeenMainStatusPreset()) add(HomeGuide.STATUS)
            if (viewModel.hasSeenMainPresetCarousel()) add(HomeGuide.PRESETS)
            if (viewModel.hasSeenMainCaptureGallery()) add(HomeGuide.GALLERY)
        }
        discovery = discovery.restored(saved)
    }
    DisposableEffect(context) {
        val stopObserving = FloatingMenuTourPrefs.observeCompletion(context) { completed ->
            scope.launch { floatingTourCompleted = completed }
        }
        onDispose(stopObserving)
    }

    val updateVm: UpdateViewModel = hiltViewModel()
    val updateState by updateVm.state.collectAsStateWithLifecycle()
    val checking by updateVm.autoChecking.collectAsStateWithLifecycle()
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
    val binder by viewModel.shizukuBinderAlive.collectAsStateWithLifecycle()
    val privilege by viewModel.shizukuShellPrivilegeOk.collectAsStateWithLifecycle()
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
        val close = { showClearRegionDialog = false }
        CatalystAlertDialog(onDismissRequest = close, title = { Text(stringResource(R.string.main_clear_region_dialog_title)) },
            text = { Text(stringResource(R.string.main_clear_region_dialog_msg)) },
            confirmButton = { TextButton(onClick = {
                close()
                scope.launch { viewModel.clearRegion(); region = null }
            }) { Text(stringResource(R.string.main_clear_region_dialog_confirm)) } },
            dismissButton = { TextButton(onClick = close) { Text(stringResource(R.string.main_clear_region_dialog_cancel)) } })
    }
    if (showSharePrompt) SharePromptDialog(
        onShare = { showSharePrompt = false; onShareApp() }, onDecline = { showSharePrompt = false })

    fun requestOverlay() {
        if (overlayPermissionRequestRunning) return
        overlayPermissionRequestRunning = true
        scope.launch {
            try {
                shizukuAvail = viewModel.shizukuAvailability(context)
                val granted = when (resolveOverlayPermissionEntryAction(Settings.canDrawOverlays(context), shizukuAvail)) {
                    OverlayPermissionEntryAction.ALREADY_GRANTED -> true
                    OverlayPermissionEntryAction.TRY_SHIZUKU -> viewModel.grantOverlayPermissionViaShizuku()
                    OverlayPermissionEntryAction.OPEN_SYSTEM_SETTINGS -> false
                }
                canDrawOverlay = Settings.canDrawOverlays(context)
                shizukuAvail = viewModel.shizukuAvailability(context)
                if (!granted || !canDrawOverlay) openOverlayPermissionSettings(context)
            } finally { overlayPermissionRequestRunning = false }
        }
    }
    Scaffold(modifier = Modifier.fillMaxSize(), topBar = {
        TopAppBar(title = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Image(painterResource(R.drawable.brand_logo), null, Modifier.size(28.dp))
                Text(stringResource(R.string.app_name), Modifier.padding(start = 8.dp),
                    fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleMedium,
                    maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }, actions = {
            IconButton(onClick = onOpenLogs) { Icon(Icons.AutoMirrored.Filled.List, stringResource(R.string.main_logs)) }
            IconButton(onClick = onOpenSettings) { Icon(Icons.Default.Settings, stringResource(R.string.main_settings)) }
        }, colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background))
    }, snackbarHost = { SnackbarHost(snackbarHostState) }) { inner ->
        Column(Modifier.fillMaxSize().padding(inner).verticalScroll(rememberScrollState()).padding(vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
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
                showPresetDiscoveryHint = mainGestureGuidesEnabled && discovery.offers(HomeGuide.STATUS),
                onPresetPageSeen = { discovered(HomeGuide.STATUS) { viewModel.markMainStatusPresetSeen() } },
                showPresetCarouselDiscoveryHint = mainGestureGuidesEnabled && discovery.offers(HomeGuide.PRESETS),
                onPresetCarouselSeen = { discovered(HomeGuide.PRESETS) { viewModel.markMainPresetCarouselSeen() } },
            )
            CaptureGalleryCarousel(
                initialPageIndex = initialCarouselPageIndex, onPageChanged = onCarouselPageChanged,
                showDiscoveryHint = mainGestureGuidesEnabled && discovery.offers(HomeGuide.GALLERY),
                onCarouselSeen = { discovered(HomeGuide.GALLERY) { viewModel.markMainCaptureGallerySeen() } },
                captureMeasurementKey = listOf(canDrawOverlay, serviceRunning, startMode, shizukuAvail),
                galleryMeasurementKey = canDrawOverlay to featuredGalleryTaskState,
                capturePage = { pageModifier ->
                    HomeCaptureActions(pageModifier, showCaptureControls, serviceRunning, startMode, shizukuAvail,
                        overlayPermissionRequestRunning, ::requestOverlay, onOpenOnboarding)
                },
                galleryPage = { pageModifier ->
                    HomeGalleryActions(pageModifier, canDrawOverlay, featuredGalleryTaskState,
                        onImport = { galleryPicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                        onList = onOpenGalleryTasks, onTask = onOpenGalleryTask)
                },
            )
            if (SHOW_HOME_REGION_ACTIONS) {
                ActionCard(title = stringResource(R.string.main_section_region)) {
                    OutlinedButton(onClick = {
                        if (!serviceRunning) context.startActivity(RegionPickerActivity.newIntent(context)) else {
                            val intent = Intent(context, CaptureService::class.java).setAction(CaptureService.ACTION_PICK_REGION)
                            ContextCompat.startForegroundService(context, intent)
                        }
                    }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.main_btn_pick_region)) }
                    if (region != null) OutlinedButton(onClick = { showClearRegionDialog = true }, Modifier.fillMaxWidth()) {
                        Text(stringResource(R.string.main_btn_clear_region))
                    }
                }
            }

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

internal enum class HomeGuide { STATUS, PRESETS, GALLERY }

internal data class HomeGuideProgress(val loaded: Boolean = false, val seen: Set<HomeGuide> = emptySet()) {
    fun restored(stored: Set<HomeGuide>) = HomeGuideProgress(true, seen + stored)
    fun offers(guide: HomeGuide) = loaded && guide !in seen &&
        (guide != HomeGuide.GALLERY || (HomeGuide.STATUS in seen && HomeGuide.PRESETS in seen))
}

private const val SHOW_HOME_REGION_ACTIONS = false

@Composable
internal fun HomeCaptureActions(
    modifier: Modifier, showCaptureControls: Boolean, serviceRunning: Boolean, mode: StartMode,
    availability: ShizukuCapabilities.Availability, requestingPermission: Boolean,
    onPermission: () -> Unit, onOpenOnboarding: () -> Unit,
) {
    val context = LocalContext.current
    val colors = MaterialTheme.colorScheme
    val wide = Modifier.fillMaxWidth().height(56.dp)
    val systemMode = mode == StartMode.SYSTEM
    ActionCard(stringResource(R.string.main_section_capture), modifier) {
        if (!showCaptureControls) {
            Button(onClick = onPermission, modifier = wide, enabled = !requestingPermission) {
                Text(stringResource(R.string.main_action_grant_overlay_first))
            }
        } else {
            val modeName = if (systemMode) stringResource(R.string.main_capture_system) else "Shizuku"
            val action = if (serviceRunning) stringResource(R.string.main_action_stop)
                else stringResource(R.string.main_action_start_format, modeName)
            Button(onClick = {
                if (serviceRunning) context.startService(CaptureService.stopIntent(context))
                else context.startActivity(CaptureStartRequestActivity.newIntent(context))
            }, modifier = wide, colors = if (serviceRunning) ButtonDefaults.buttonColors(
                containerColor = colors.errorContainer, contentColor = colors.onErrorContainer) else ButtonDefaults.buttonColors()) {
                Icon(if (serviceRunning) Icons.Default.Stop else Icons.Default.PlayArrow, null)
                Text(action, Modifier.padding(start = 6.dp))
            }
            Text(stringResource(R.string.main_label_start_mode), style = MaterialTheme.typography.labelLarge, color = colors.onSurfaceVariant)
            val hasShell = availability == ShizukuCapabilities.Availability.READY || availability == ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                for ((index, option) in listOf(StartMode.SYSTEM, StartMode.SHIZUKU).withIndex()) {
                    SegmentedButton(mode == option, onClick = { CaptureStartPreference.select(option) },
                        shape = SegmentedButtonDefaults.itemShape(index, 2), enabled = !serviceRunning && (index == 0 || hasShell)) {
                        Text(if (index == 0) stringResource(R.string.main_capture_system) else "Shizuku")
                    }
                }
            }
            val hint = if (systemMode) R.string.main_hint_media_projection else when (availability) {
                ShizukuCapabilities.Availability.READY -> R.string.main_hint_shizuku_ready
                ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED -> R.string.main_hint_shizuku_not_granted
                ShizukuCapabilities.Availability.INSTALLED_NOT_PAIRED -> R.string.main_hint_shizuku_not_paired
                ShizukuCapabilities.Availability.INSTALLED_COMPATIBILITY_REQUIRED -> R.string.main_hint_shizuku_compatibility_required
                ShizukuCapabilities.Availability.NOT_RUNNING -> R.string.main_hint_shizuku_not_running
                ShizukuCapabilities.Availability.NOT_INSTALLED -> R.string.main_hint_shizuku_not_installed
            }
            Text(stringResource(hint), style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
        }
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(stringResource(R.string.main_label_usage), style = MaterialTheme.typography.labelLarge, color = colors.onSurfaceVariant)
                if (!showCaptureControls) Text(stringResource(mainUsageTextRes(showCaptureControls)),
                    style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
            }
            TextButton(onClick = onOpenOnboarding) {
                Icon(Icons.AutoMirrored.Outlined.HelpOutline, null, Modifier.size(18.dp))
                Text(stringResource(R.string.main_help), Modifier.padding(start = 4.dp))
            }
        }
        if (showCaptureControls) Text(stringResource(mainUsageTextRes(showCaptureControls)),
            style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
    }
}

@Composable
private fun HomeGalleryActions(modifier: Modifier, canDrawOverlay: Boolean, state: MainGalleryTaskLoadState,
    onImport: () -> Unit, onList: () -> Unit, onTask: (String) -> Unit) {
    val task = (state as? MainGalleryTaskLoadState.Loaded)?.task
    ActionCard(stringResource(R.string.gallery_main_title), modifier) {
        Text(stringResource(R.string.gallery_main_empty), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Button(onClick = onImport, modifier = Modifier.fillMaxWidth()) {
            Icon(Icons.Default.AddPhotoAlternate, null)
            Text(stringResource(R.string.gallery_main_import), Modifier.padding(start = 6.dp))
        }
        OutlinedButton(onClick = onList, modifier = Modifier.fillMaxWidth()) {
            Icon(Icons.AutoMirrored.Filled.List, null)
            Text(stringResource(R.string.gallery_main_all_tasks), Modifier.padding(start = 6.dp))
        }
        when (mainGalleryTaskSlot(canDrawOverlay, state is MainGalleryTaskLoadState.Loaded, task != null)) {
            MainGalleryTaskSlot.PLACEHOLDER -> MainGalleryTaskSummaryPlaceholder()
            MainGalleryTaskSlot.EMPTY -> MainGalleryTaskEmptyPlaceholder()
            MainGalleryTaskSlot.TASK -> task?.let { MainGalleryTaskSummary(it) { onTask(it.id) } }
            MainGalleryTaskSlot.HIDDEN -> Unit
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
        if (context.packageManager.canRequestPackageInstalls() &&
            !handleInstallPermissionReturn(requestedPackage, state, transfer, updateVm::check, ::install)
        ) return@LaunchedEffect
        permissionReturned = false
        requestedPackage = null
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

/** A process restart can restore the WorkManager transfer before the dialog.
 * Return false only while that same download is being restored. */
internal fun handleInstallPermissionReturn(
    hash: String?,
    state: UpdateViewModel.State,
    transfer: UpdateViewModel.State?,
    showReady: () -> Unit,
    install: (ReleaseApk) -> Unit,
): Boolean {
    val ready = when (state) {
        is UpdateViewModel.State.Ready -> state
        UpdateViewModel.State.Idle -> when (transfer) {
            is UpdateViewModel.State.Downloading -> return !isRequestedInstall(hash, transfer.apk)
            is UpdateViewModel.State.Ready -> transfer
            else -> return true
        }
        else -> return true
    }
    if (isRequestedInstall(hash, ready.apk)) {
        if (state == UpdateViewModel.State.Idle) showReady()
        install(ready.apk)
    }
    return true
}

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
    val pager = rememberPagerState(initialPage = captureGalleryCarouselInitialPage(initialPageIndex)) { Int.MAX_VALUE }
    val report by rememberUpdatedState(onPageChanged)
    val seen by rememberUpdatedState(onCarouselSeen)
    var guidePlayed by rememberSaveable { mutableStateOf(false) }
    var guide by remember { mutableStateOf(false) }
    LaunchedEffect(pager) {
        var previous = captureGalleryCarouselPageIndex(pager.settledPage)
        snapshotFlow { pager.isScrollInProgress to pager.settledPage }.collect { (moving, page) ->
            if (moving) guide = false else {
                val stable = precisionSafePagerPage(page, CAPTURE_GALLERY_PAGE_COUNT)
                if (page != stable) pager.scrollToPage(stable)
                val index = captureGalleryCarouselPageIndex(page)
                report(index)
                if (index != previous) { previous = index; seen() }
            }
        }
    }
    LaunchedEffect(pager, showDiscoveryHint) {
        if (!showDiscoveryHint || guidePlayed) return@LaunchedEffect
        delay(HORIZONTAL_DISCOVERY_HINT_DELAY_MS)
        if (!shouldRunHorizontalDiscoveryHint(showDiscoveryHint, guidePlayed,
                captureGalleryCarouselPageIndex(pager.settledPage) == CAPTURE_CAROUSEL_PAGE,
                pager.isScrollInProgress, CAPTURE_GALLERY_PAGE_COUNT)) return@LaunchedEffect
        guidePlayed = true
        guide = true
        try { delay(HORIZONTAL_DISCOVERY_HINT_VISIBLE_MS) } finally { guide = false }
    }
    Column(Modifier.fillMaxWidth()) {
        androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
            val density = LocalDensity.current
            val dimensions = remember(captureMeasurementKey, galleryMeasurementKey, maxWidth, density, LocalLayoutDirection.current) {
                HomePagerHeights()
            }
            val common = captureGalleryCarouselCommonHeightPx(dimensions.capture, dimensions.gallery)
            val viewport = if (common == null) Modifier.wrapContentHeight() else Modifier.height(with(density) { common.toDp() })
            HorizontalPager(pager, Modifier.fillMaxWidth().then(viewport), beyondViewportPageCount = 1) { page ->
                val kind = captureGalleryCarouselPageIndex(page)
                Box(Modifier.fillMaxSize().graphicsLayer {
                    val distance = ((page - pager.currentPage) - pager.currentPageOffsetFraction).coerceIn(-1f, 1f)
                    rotationY = captureGalleryCarouselRotation(distance)
                    transformOrigin = TransformOrigin(if (distance < 0f) 1f else if (distance > 0f) 0f else 0.5f, 0.5f)
                    cameraDistance = 16f * this.density
                }) {
                    // A new measurement session also reinstalls onSizeChanged, even if one page
                    // happens to retain the same pixel height after a window or font change.
                    androidx.compose.runtime.key(dimensions) {
                        val fit = if (common != null) Modifier.fillMaxHeight() else Modifier.onSizeChanged { size ->
                            if (kind == CAPTURE_CAROUSEL_PAGE) dimensions.capture = size.height else dimensions.gallery = size.height
                        }
                        if (kind == CAPTURE_CAROUSEL_PAGE) capturePage(fit) else galleryPage(fit)
                    }
                    if (guide && page == pager.currentPage) SwipeHorizontalGuide(Modifier.align(Alignment.Center)
                        .offset(y = horizontalDiscoveryGuideYOffsetDp(HorizontalDiscoveryGuideHost.CAPTURE_SERVICE).dp)
                        .size(width = 200.dp, height = 84.dp))
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
            verticalAlignment = Alignment.CenterVertically) {
            repeat(CAPTURE_GALLERY_PAGE_COUNT) { index ->
                val active = index == captureGalleryCarouselPageIndex(pager.currentPage)
                PagerMark(active = active, vertical = false)
            }
        }
    }
}

private class HomePagerHeights {
    var capture by mutableIntStateOf(0)
    var gallery by mutableIntStateOf(0)
}

@Composable
private fun PagerMark(active: Boolean, vertical: Boolean) {
    val length = if (active) (if (vertical) 16.dp else 18.dp) else 6.dp
    val dimensions = if (vertical) Modifier.size(6.dp, length) else Modifier.size(length, 6.dp)
    Box(dimensions.background(if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, CircleShape))
}

private const val CAPTURE_GALLERY_PAGE_COUNT = 2
private const val CAPTURE_CAROUSEL_PAGE = 0
private const val GALLERY_CAROUSEL_PAGE = 1
private const val HORIZONTAL_DISCOVERY_HINT_DELAY_MS = 1_000L
private const val HORIZONTAL_DISCOVERY_HINT_VISIBLE_MS = 3_000L

internal fun captureGalleryCarouselPageIndex(page: Int): Int =
    Math.floorMod(page, CAPTURE_GALLERY_PAGE_COUNT)

internal fun captureGalleryCarouselInitialPage(pageIndex: Int = CAPTURE_CAROUSEL_PAGE): Int =
    presetCarouselInitialPage(CAPTURE_GALLERY_PAGE_COUNT, pageIndex)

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
    GalleryTaskOutline(onClick) { MainGalleryTaskSummaryContent(task) }
}

@Composable
private fun MainGalleryTaskSummaryPlaceholder() {
    GalleryTaskOutline { MainGalleryTaskSummaryContent(task = null) }
}

@Composable
private fun MainGalleryTaskEmptyPlaceholder() {
    GalleryTaskOutline {
        Box {
            MainGalleryTaskSummaryContent(task = null)
            Text(stringResource(R.string.gallery_main_no_history_task), Modifier.align(Alignment.Center),
                style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun GalleryTaskOutline(onClick: (() -> Unit)? = null, content: @Composable () -> Unit) {
    val shape = RoundedCornerShape(8.dp)
    val border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    if (onClick == null) Surface(Modifier.fillMaxWidth(), shape = shape, color = Color.Transparent,
        border = border, content = content)
    else Surface(onClick = onClick, modifier = Modifier.fillMaxWidth(), shape = shape, color = Color.Transparent,
        border = border, content = content)
}

@Composable
private fun MainGalleryTaskSummaryContent(task: GalleryTranslationTaskEntity?) {
    val active = task?.let { isMainGalleryTaskActive(it.status) } ?: true
    val total = task?.totalCount ?: 0
    val done = task?.completedCount ?: 0
    val failed = task?.failedCount ?: 0
    val colors = MaterialTheme.colorScheme
    val writing = MaterialTheme.typography
    val untitled = stringResource(R.string.settings_translation_preset_unsaved_name)
    val name = mainGalleryTaskPresetLabel(task?.presetName.orEmpty(), TranslationPresetCatalog.BUILTIN_MANGA_JA_ZH_NAME,
        stringResource(R.string.settings_translation_preset_builtin_manga), untitled)
    val visibility = if (task != null) Modifier else Modifier.graphicsLayer { alpha = 0f }.clearAndSetSemantics {}
    Column(Modifier.padding(12.dp).then(visibility), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(stringResource(if (active) R.string.gallery_main_active_task else R.string.gallery_main_latest_task),
                style = writing.labelLarge, fontWeight = FontWeight.SemiBold)
            Text(pluralStringResource(R.plurals.gallery_task_images, total, total),
                style = writing.bodySmall, color = colors.onSurfaceVariant)
        }
        Text(name, style = writing.bodySmall, color = colors.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(stringResource(R.string.gallery_main_progress, done, total), style = writing.bodyMedium)
        if (active) LinearProgressIndicator(progress = { mainGalleryTaskProgress(done, total) }, modifier = Modifier.fillMaxWidth())
        androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(stringResource(R.string.gallery_task_success_count, task?.successCount ?: 0),
                style = writing.bodySmall, color = colors.primary)
            Text(stringResource(R.string.gallery_task_failed_count, failed), style = writing.bodySmall,
                color = if (failed > 0) colors.error else colors.onSurfaceVariant)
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
    val pagerState = rememberPagerState(initialPage = mainStatusPresetInitialPage(initialPageIndex)) { STATUS_PRESET_PAGE_COUNT }
    val currentOnPageChanged by rememberUpdatedState(onPageChanged)
    val markSeen by rememberUpdatedState(onPresetPageSeen)
    var nudged by rememberSaveable { mutableStateOf(false) }
    var guideVisible by remember { mutableStateOf(false) }
    LaunchedEffect(pagerState) {
        snapshotFlow { pagerState.settledPage }.collect { settledPage ->
            currentOnPageChanged(settledPage)
            if (mainStatusPresetPageWasSeen(settledPage, pagerState.pageCount)) markSeen()
        }
    }
    LaunchedEffect(pagerState, showPresetDiscoveryHint) {
        if (!showPresetDiscoveryHint || nudged) return@LaunchedEffect
        delay(STATUS_PRESET_DISCOVERY_HINT_DELAY_MS)
        if (!shouldRunMainStatusPresetHint(false, nudged, pagerState.settledPage, pagerState.isScrollInProgress,
                pagerState.pageCount)) return@LaunchedEffect
        nudged = true
        guideVisible = true
        try {
            pagerState.animateScrollToPage(STATUS_PAGE, pageOffsetFraction = STATUS_PRESET_DISCOVERY_HINT_OFFSET_FRACTION,
                animationSpec = tween(STATUS_PRESET_DISCOVERY_HINT_REVEAL_MS, easing = FastOutSlowInEasing))
            delay(STATUS_PRESET_DISCOVERY_HINT_HOLD_MS)
            pagerState.animateScrollToPage(STATUS_PAGE, animationSpec = spring(
                dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessVeryLow))
        } finally { guideVisible = false }
    }
    Box(Modifier.fillMaxWidth().height(presetPaneHeight(196, LocalDensity.current.fontScale).dp)) {
        VerticalPager(pagerState, modifier = Modifier.fillMaxSize().padding(horizontal = MainScreenHorizontalPadding),
            pageSpacing = 12.dp) { page ->
            when (page) {
                STATUS_PAGE -> StatusCard(canDrawOverlay, region, shizukuAvail, batteryOk, serviceRunning, Modifier.fillMaxSize())
                PRESET_PAGE -> PresetCarouselCard(presets, activePresetId, modelIssuesByPreset, onPresetSelected, onPresetBlocked,
                    showPresetCarouselDiscoveryHint && pagerState.settledPage == PRESET_PAGE, onPresetCarouselSeen, Modifier.fillMaxSize())
            }
        }
        Column(Modifier.align(Alignment.CenterEnd).padding(end = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            repeat(STATUS_PRESET_PAGE_COUNT) { PagerMark(active = it == pagerState.currentPage, vertical = true) }
        }
        if (guideVisible) SwipeUpGuide(Modifier.align(Alignment.Center).size(width = 64.dp, height = 148.dp))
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
    val shizukuLabel = when (shizukuAvail) {
        ShizukuCapabilities.Availability.READY -> R.string.main_status_shizuku_ready
        ShizukuCapabilities.Availability.NOT_INSTALLED -> R.string.main_status_shizuku_not_installed
        ShizukuCapabilities.Availability.NOT_RUNNING -> R.string.main_status_shizuku_not_running
        ShizukuCapabilities.Availability.INSTALLED_COMPATIBILITY_REQUIRED -> R.string.main_status_shizuku_compatibility_required
        ShizukuCapabilities.Availability.INSTALLED_NOT_GRANTED -> R.string.main_status_shizuku_not_granted
        ShizukuCapabilities.Availability.INSTALLED_NOT_PAIRED -> R.string.main_status_shizuku_not_paired
    }
    HomeSurface(modifier) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            HomeHeading(stringResource(R.string.main_status_title))
            StatusRow(stringResource(R.string.main_status_capture_service), serviceRunning,
                stringResource(if (serviceRunning) R.string.main_status_running else R.string.main_status_idle))
            StatusRow(stringResource(R.string.main_status_overlay_perm), canDrawOverlay)
            StatusRow(stringResource(R.string.main_status_region), true, region?.let {
                stringResource(R.string.main_status_region_format, it.width, it.height, it.left, it.top)
            } ?: stringResource(R.string.main_status_region_full))
            StatusRow(stringResource(R.string.main_status_shizuku), shizukuAvail == ShizukuCapabilities.Availability.READY, stringResource(shizukuLabel))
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
    HomeSurface(modifier) {
        Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            HomeHeading(stringResource(R.string.main_preset_title), Modifier.padding(horizontal = 16.dp))
            if (presets.isNotEmpty()) PresetCarousel(presets, activePresetId, modelIssuesByPreset,
                onPresetSelected, onPresetBlocked, showHorizontalDiscoveryHint, onHorizontalCarouselSeen)
            else Box(Modifier.fillMaxWidth().height(presetPaneHeight(122, LocalDensity.current.fontScale).dp), contentAlignment = Alignment.Center) {
                Text(stringResource(R.string.main_preset_loading), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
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
        val start = precisionSafePagerPage(pager.settledPage, ids.size)
        val target = if (activeIndex < 0) start else presetCarouselNearestPage(start, ids.size, activeIndex)
        if (pager.settledPage != target) pager.scrollToPage(target)
        val pages = PresetPageVisits(Math.floorMod(pager.settledPage, ids.size))
        snapshotFlow { pager.isScrollInProgress to pager.settledPage }.collectLatest { (moving, page) ->
            if (moving) {
                showGuide = false
                return@collectLatest
            }
            val stable = precisionSafePagerPage(page, ids.size)
            if (page != stable) {
                pager.scrollToPage(stable)
                return@collectLatest
            }
            val index = Math.floorMod(page, ids.size)
            if (pages.newArrival(index)) seen()
            if (!pages.needsSelection(index)) return@collectLatest
            pending = page
            try {
                progress.snapTo(0f)
                progress.animateTo(1f, tween(PRESET_AUTO_APPLY_SETTLE_DELAY_MS.toInt(), easing = LinearEasing))
                pages.handled(index)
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
            mainPresetDetailLines(translationPresetSummary(preset)).forEachIndexed { index, line ->
                when (index) {
                    0 -> {
                        val engine = stringResource(ocrEngineLabelRes(preset.ocrEngine))
                        PresetDetailText("preset-ocr-" + preset.id, line, stringResource(R.string.gallery_confirm_ocr, engine), engine)
                    }
                    1 -> PresetDetailText("preset-translator-" + preset.id, line, presetLlmLabel(preset))
                    MAIN_PRESET_LANGUAGE_ROW -> PresetLanguageDirection(preset, line)
                    else -> {
                        val speech = stringResource(ttsPresetSummaryLabelRes(preset.ttsEnabled, preset.ttsProvider))
                        PresetDetailText("preset-speech-" + preset.id, line, stringResource(R.string.preset_quick_speech_compact, speech), speech)
                    }
                }
            }
        }
    }
}

@Composable
private fun PresetLanguageDirection(preset: TranslationPreset, label: String) {
    val context = LocalContext.current
    val source = Languages.nameOf(context, preset.sourceLang)
    val target = Languages.nameOf(context, preset.targetLang)
    val names = stringResource(R.string.gallery_confirm_language, source, target)
    val codes = stringResource(R.string.gallery_confirm_language,
        preset.sourceLang.uppercase(java.util.Locale.ROOT), preset.targetLang.uppercase(java.util.Locale.ROOT))
    PresetDetailText("preset-direction-" + preset.id, label, names, codes, maxLines = 2)
}

// On narrow cards shorten the caption before truncating the service itself.
// Keep the full label available to screen readers at every font scale.
@Composable
private fun PresetDetailText(tag: String, label: String, compact: String, fallback: String = compact, maxLines: Int = 1) {
    val typography = MaterialTheme.typography.bodySmall
    val measurer = rememberTextMeasurer()
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val textArea = androidx.compose.ui.unit.Constraints(maxWidth = constraints.maxWidth, maxHeight = constraints.maxHeight)
        val visible = remember(label, compact, fallback, maxLines, textArea, typography, measurer) {
            fun fits(candidate: String, lines: Int): Boolean {
                val layout = measurer.measure(candidate, style = typography, maxLines = lines, constraints = textArea)
                return !layout.hasVisualOverflow
            }
            when {
                fits(label, 1) -> label
                compact == fallback || fits(compact, maxLines) -> compact
                else -> fallback
            }
        }
        Text(visible, modifier = Modifier.fillMaxWidth().testTag(tag).semantics { contentDescription = label },
            style = typography, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = maxLines, overflow = TextOverflow.Ellipsis)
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
    performPresetEdit(edit) { message -> Toast.makeText(context, message, Toast.LENGTH_LONG).show() }
}

internal suspend fun performPresetEdit(edit: suspend () -> Unit, onFailure: (Int) -> Unit) {
    try {
        edit()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (_: SecureSettingsUnavailableException) {
        onFailure(R.string.settings_secure_storage_unavailable)
    } catch (_: IOException) {
        onFailure(R.string.setup_settings_write_failed)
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
        applying = true
        scope.launchPresetEdit(context) {
            try {
                val done = if (draft != null) viewModel.saveTranslationPresetAndApply(draft, target.id)
                    else viewModel.applyTranslationPreset(target.id)
                dismiss()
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
    val catalog = TranslationPresetCatalog.all(settings.translationPresets)
        .filter { it.id != TranslationPresetCatalog.UNSAVED_DRAFT_ID }
    val signature = TranslationPresetCatalog.hashForSettings(settings)
    var firstCompatible: String? = null
    for (preset in catalog) {
        if (credentialMatchedPresetIds != null && preset.id !in credentialMatchedPresetIds) continue
        if (!TranslationPresetCatalog.matchesHash(preset, signature)) continue
        if (preset.id == settings.activeTranslationPresetId) return PresetCarouselPlans(catalog, preset.id)
        if (firstCompatible == null) firstCompatible = preset.id
    }
    if (firstCompatible != null) return PresetCarouselPlans(catalog, firstCompatible)
    val adjusted = TranslationPresetCatalog.fromSettings(TranslationPresetCatalog.UNSAVED_DRAFT_ID,
        unsavedPresetName, unsavedPresetName.take(8), settings)
    return PresetCarouselPlans(listOf(adjusted) + catalog, adjusted.id)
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

// preset_quick_summary_format has a separate line for OCR, translator, languages and speech.
private const val MAIN_PRESET_LANGUAGE_ROW = 2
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
    val stop = tracedBorderLength(progress, pathLength)
    return if (stop <= 0f) {
        emptyList()
    } else {
        listOf(PresetFlowSegment(0f, stop))
    }
}

private fun tracedBorderLength(progress: Float, length: Float): Float =
    if (progress.isNaN() || length <= 0f) 0f else progress.coerceIn(0f, 1f) * length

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
            val distance = tracedBorderLength(progress(), measure.length)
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
    val center = virtualPagerCenter(itemCount)
    val index = Math.floorMod(activeIndex, itemCount)
    return (center - center % itemCount + index).let { if (it >= Int.MAX_VALUE) index else it.toInt() }
}

// Accessibility reports fractional page positions as Float. Starting at Int.MAX_VALUE / 2
// rounds many neighbouring pages to the same value and degrades swipe/fling precision.
private fun virtualPagerCenter(count: Int) = (count.toLong() * 2).coerceIn(2048L, Int.MAX_VALUE / 2L)

internal fun precisionSafePagerPage(page: Int, itemCount: Int): Int {
    if (itemCount <= 1) return 0
    val center = virtualPagerCenter(itemCount)
    if (page.toLong() in (center / 4)..(center * 2)) return page
    return presetCarouselInitialPage(itemCount, page)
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
    val colors = MaterialTheme.colorScheme
    val main = MaterialTheme.typography.bodyMedium
    val note = MaterialTheme.typography.bodySmall
    val value = detail ?: stringResource(if (ok) R.string.main_status_enabled else R.string.main_status_disabled)
    val measure = androidx.compose.ui.text.rememberTextMeasurer()
    androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
        val density = LocalDensity.current
        val required = remember(label, value, main, note, measure) {
            measure.measure(label, main, softWrap = false).size.width + measure.measure(value, note, softWrap = false).size.width
        }
        val fits = with(density) { required.toDp() + 28.dp <= maxWidth }
        Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}, verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(8.dp).background(if (ok) colors.primary else colors.outline, CircleShape))
            if (fits) {
                Text(label, Modifier.weight(1f), style = main)
                Text(value, style = note, color = colors.onSurfaceVariant)
            } else Column(Modifier.weight(1f)) {
                Text(label, style = main)
                Text(value, style = note, color = colors.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun HomeHeading(text: String, modifier: Modifier = Modifier) {
    Text(text, modifier, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
}

@Composable
private fun HomeSurface(modifier: Modifier, content: @Composable () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Card(modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = colors.surface, contentColor = colors.onSurface),
        elevation = CardDefaults.cardElevation(0.dp), border = BorderStroke(1.dp, colors.outlineVariant)) { content() }
}

@Composable
private fun ActionCard(title: String, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    HomeSurface(modifier.padding(horizontal = MainScreenHorizontalPadding)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            HomeHeading(title)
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
    fun recordGuide(write: suspend () -> Unit) { viewModelScope.launch { write() } }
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

    val shizukuBinderAlive: kotlinx.coroutines.flow.StateFlow<Boolean> = shizukuManager.binderAlive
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
