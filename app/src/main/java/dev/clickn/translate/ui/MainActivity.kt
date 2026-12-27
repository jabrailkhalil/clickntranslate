// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Window
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.window.DialogWindowProvider
import androidx.core.view.WindowCompat
import dev.clickn.translate.ui.theme.komiPaperGrid
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.core.content.IntentCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.clickn.translate.gallery.GalleryTranslationWorkPolicy
import dev.clickn.translate.capture.MainCaptureUiVisibility
import dev.clickn.translate.data.AppLocalePrefs
import dev.clickn.translate.data.ThemeModePrefs
import dev.clickn.translate.data.SettingsImportRecoveryGate
import dev.clickn.translate.data.SettingsImportRecoveryState
import dev.clickn.translate.onboarding.OnboardingPrefs
import dev.clickn.translate.onboarding.OnboardingScreen
import dev.clickn.translate.onboarding.FloatingTourRerunPolicy
import dev.clickn.translate.overlay.FloatingMenuTourPrefs
import dev.clickn.translate.service.CaptureService
import dev.clickn.translate.service.CaptureServiceState
import dev.clickn.translate.ui.theme.ClickTranslateTheme
import dev.clickn.translate.ui.theme.LocalThemeMode
import dev.clickn.translate.ui.theme.ThemeModeController
import dev.clickn.translate.ui.theme.ThemeAccent
import dev.clickn.translate.ui.theme.ThemeAccentPrefs
import dev.clickn.translate.ui.theme.ThemeAccentController
import dev.clickn.translate.ui.theme.LocalThemeAccent
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    @Inject lateinit var settingsImportRecoveryGate: SettingsImportRecoveryGate
    private val routeRequest = mutableStateOf(AppRouteRequest())
    private val galleryShareRequest = mutableStateOf(GalleryShareRequest())
    private var launchRequestId = 0L
    private val captureUiOwner = Any()

    companion object {
        const val EXTRA_START_ROUTE: String = "dev.clickn.translate.extra.START_ROUTE"
        const val ROUTE_SETTINGS: String = "Settings"
        private const val SAVED_LAUNCH_ID = "clickn.launch.id"
        private const val SAVED_LAUNCH_ROUTE = "clickn.launch.route"
        private const val SAVED_SHARE_URIS = "clickn.launch.uris"
        private const val SAVED_SHARE_ID = "clickn.launch.shareId"
    }

    /**
     * 在 Activity 的 baseContext 被设置之前，用持久化的 locale 包装它。
     * 重写在 [onCreate] 之前就被调用，确保整个 Activity 生命周期内 Resources 用对的 locale。
     */
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(AppLocalePrefs.wrap(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        BrandIconPrefs.migrate(this)
        if (savedInstanceState?.containsKey(SAVED_LAUNCH_ID) == true) {
            launchRequestId = savedInstanceState.getLong(SAVED_LAUNCH_ID)
            routeRequest.value = AppRouteRequest(launchRequestId,
                savedInstanceState.getString(SAVED_LAUNCH_ROUTE))
            galleryShareRequest.value = GalleryShareRequest(savedInstanceState.getLong(SAVED_SHARE_ID),
                savedInstanceState.getStringArrayList(SAVED_SHARE_URIS).orEmpty())
        } else {
            acceptLaunchIntent(intent)
        }
        enableEdgeToEdge()
        setContent {
            val activityContext = this@MainActivity
            var localeTag by remember { mutableStateOf(AppLocalePrefs.read(activityContext)) }
            DisposableEffect(activityContext) {
                val stop = AppLocalePrefs.observe(activityContext) {
                    val chosen = AppLocalePrefs.read(activityContext)
                    if (chosen != localeTag) {
                        localeTag = chosen
                        activityContext.recreate()
                    }
                }
                onDispose { stop() }
            }
            val systemConfiguration = LocalConfiguration.current
            val context = remember(localeTag, systemConfiguration) { AppLocalePrefs.uiContext(activityContext) }
            // 主题模式：从 prefs 初始化；切换后通过 CompositionLocal 透传到 ClickTranslateTheme，
            // 无需重建 Activity 即可瞬时生效。
            var themeMode by remember { mutableIntStateOf(ThemeModePrefs.read(context)) }
            val controller = ThemeModeController(
                mode = themeMode,
                setMode = { newMode ->
                    themeMode = newMode
                    ThemeModePrefs.write(context, newMode)
                }
            )
            var accent by remember { mutableStateOf(ThemeAccentPrefs.read(context)) }
            DisposableEffect(activityContext) {
                fun refresh() {
                    themeMode = ThemeModePrefs.read(activityContext)
                    accent = ThemeAccentPrefs.read(activityContext)
                }
                val stopTheme = ThemeModePrefs.observe(activityContext, ::refresh)
                val stopAccent = ThemeAccentPrefs.observe(activityContext, ::refresh)
                refresh()
                onDispose { stopTheme(); stopAccent() }
            }
            val accentController = ThemeAccentController(accent) { choice ->
                accent = choice
                ThemeAccentPrefs.write(context, choice)
            }
            val localized = context.resources.configuration
            val direction = if (localized.layoutDirection == android.view.View.LAYOUT_DIRECTION_RTL)
                LayoutDirection.Rtl else LayoutDirection.Ltr
            CompositionLocalProvider(
                LocalContext provides context,
                LocalConfiguration provides localized,
                LocalLayoutDirection provides direction,
                LocalThemeMode provides controller,
                LocalThemeAccent provides accentController,
            ) {
                MainWindowTheme(themeMode, accent) {
                    val recovery by settingsImportRecoveryGate.state.collectAsStateWithLifecycle()
                    if (recovery == SettingsImportRecoveryState.READY) {
                        AppRoot(routeRequest, galleryShareRequest, onShowFloatingButton = { moveTaskToBack(true) })
                    } else {
                        SettingsRecoveryScreen(recovery, settingsImportRecoveryGate::retry)
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        acceptLaunchIntent(intent)
    }

    override fun onResume() {
        // Background recreation can run Start -> Stop without ever resuming. It must not
        // tear down a floating gesture in the foreground app. Keep ownership until Stop,
        // so a dialog that merely pauses our visible screen does not restore overlays.
        MainCaptureUiVisibility.started(captureUiOwner)
        super.onResume()
    }

    override fun onStop() {
        super.onStop()
        MainCaptureUiVisibility.stopped(captureUiOwner)
    }

    override fun onDestroy() {
        MainCaptureUiVisibility.stopped(captureUiOwner)
        super.onDestroy()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putLong(SAVED_LAUNCH_ID, launchRequestId)
        outState.putString(SAVED_LAUNCH_ROUTE, routeRequest.value.route)
        outState.putLong(SAVED_SHARE_ID, galleryShareRequest.value.id)
        outState.putStringArrayList(SAVED_SHARE_URIS, ArrayList(galleryShareRequest.value.uris))
        super.onSaveInstanceState(outState)
    }

    private fun acceptLaunchIntent(intent: Intent?) {
        launchRequestId += 1
        val sharedUris = sharedGalleryImageUris(intent)
        if (sharedUris.isNotEmpty()) {
            galleryShareRequest.value = GalleryShareRequest(
                id = launchRequestId,
                uris = sharedUris,
            )
            routeRequest.value = AppRouteRequest(launchRequestId, Route.GalleryConfirm.name)
        } else {
            routeRequest.value = AppRouteRequest(launchRequestId, intent?.getStringExtra(EXTRA_START_ROUTE))
        }
    }
}

/** Keep the system bar icons in sync with the theme of this edge-to-edge window. */
@Composable
internal fun MainActivity.MainWindowTheme(
    themeMode: Int,
    accent: ThemeAccent = ThemeAccent.LAVENDER,
    content: @Composable () -> Unit,
) {
    ClickTranslateTheme(themeMode, accent) {
        SystemBarIcons(window, MaterialTheme.colorScheme.background.luminance() > .5f)
        content()
    }
}

// Material sheets own a separate window. Its default icon colors follow the device
// even when the user has selected a different theme inside the app.
@Composable
internal fun SheetSystemBars() {
    val window = (LocalView.current.parent as? DialogWindowProvider)?.window ?: return
    SystemBarIcons(window, MaterialTheme.colorScheme.surface.luminance() > .5f)
}

// A full-screen Compose dialog measures its content against the whole display. If
// the platform first fits the window between the bars, its last rows are clipped.
// The content handles its own safe drawing and keyboard insets instead.
@Composable
internal fun FullScreenDialogBars(lightBackground: Boolean) {
    val window = (LocalView.current.parent as? DialogWindowProvider)?.window ?: return
    LaunchedEffect(window) {
        window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.attributes = window.attributes.apply { setFitInsetsTypes(0) }
        } else {
            window.addFlags(WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN)
        }
    }
    SystemBarIcons(window, lightBackground)
}

@Composable
private fun SystemBarIcons(window: Window, lightBackground: Boolean) {
    SideEffect {
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = lightBackground
            isAppearanceLightNavigationBars = lightBackground
        }
    }
}

private data class AppRouteRequest(val id: Long = 0, val route: String? = null)

private data class GalleryShareRequest(
    val id: Long = 0,
    val uris: List<String> = emptyList(),
)

internal fun sharedGalleryImageUris(intent: Intent?): List<String> {
    val action = intent?.action
    if (intent == null || action !in setOf(Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE) ||
        intent.type?.startsWith("image/", ignoreCase = true) != true) return emptyList()

    fun accepted(values: List<String>): List<String> = GalleryTranslationWorkPolicy.sharedImageSelection(
        Intent.ACTION_SEND_MULTIPLE, intent.type, singleUri = null, multipleUris = values)
    val fromStream = try {
        if (action == Intent.ACTION_SEND) {
            listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)?.toString())
        } else {
            // Some older senders mix parcelable types in the list. Keep the usable images.
            val extras: List<*> = IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM,
                android.os.Parcelable::class.java).orEmpty()
            extras.filterIsInstance<Uri>().map(Uri::toString)
        }
    } catch (_: android.os.BadParcelableException) {
        emptyList()
    } catch (_: ClassCastException) {
        emptyList()
    }
    accepted(fromStream).takeIf { it.isNotEmpty() }?.let { return it }
    val clip = intent.clipData
    val fromClip = (0 until minOf(clip?.itemCount ?: 0, GalleryTranslationWorkPolicy.MAX_IMAGES_PER_TASK))
        .mapNotNull { clip?.getItemAt(it)?.uri?.toString() }
    val data = listOfNotNull(intent.dataString)
    return if (action == Intent.ACTION_SEND) accepted(data + fromClip).take(1)
        else accepted(fromClip).ifEmpty { accepted(data) }
}

private enum class Route {
    Main,
    Onboarding,
    Engines,
    Settings,
    Glossary,
    DictionaryLibrary,
    Logs,
    GalleryConfirm,
    GalleryTasks,
    GalleryTaskDetail,
}

@Composable
private fun AppRoot(
    routeRequest: State<AppRouteRequest>,
    galleryShareRequest: State<GalleryShareRequest>,
    onShowFloatingButton: () -> Unit,
) {
    val context = LocalContext.current
    var onboardingFirstRun by rememberSaveable {
        mutableStateOf(!OnboardingPrefs.isCompleted(context))
    }
    var onboardingOpenedFromHelp by rememberSaveable {
        mutableStateOf(false)
    }
    // 用 rememberSaveable：语言切换会触发系统 recreate Activity，route 须跨重建保留。
    var routeName by rememberSaveable {
        mutableStateOf(
            if (onboardingFirstRun) {
                Route.Onboarding.name
            } else {
                routeRequest.value.route ?: Route.Main.name
            }
        )
    }
    val settingsListState = rememberLazyListState()
    val screenState = rememberSaveableStateHolder()
    var settingsReturn by rememberSaveable { mutableStateOf(Route.Main.name) }
    var settingsSection by rememberSaveable { mutableStateOf<String?>(null) }
    var photoSelection by rememberSaveable(stateSaver = listSaver<PhotoSelectionState, String>(
        save = { it.save() }, restore = { PhotoSelectionState.restore(it) },
    )) {
        mutableStateOf(PhotoSelectionState())
    }
    var handledRouteId by rememberSaveable { mutableLongStateOf(0) }
    var routeAfterSetup by rememberSaveable { mutableStateOf<String?>(null) }
    var selectedGalleryTaskId by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(routeRequest.value.id) {
        val event = routeRequest.value
        if (event.id == 0L || event.id == handledRouteId) return@LaunchedEffect
        handledRouteId = event.id
        val requested = event.route ?: return@LaunchedEffect
        if (Route.entries.any { it.name == requested }) {
            if (onboardingFirstRun && requested != Route.Onboarding.name) {
                routeAfterSetup = requested
            } else {
                routeName = requested
            }
        }
    }
    LaunchedEffect(galleryShareRequest.value.id) {
        val sharedUris = galleryShareRequest.value.uris
        val next = photoSelection.acceptShare(galleryShareRequest.value.id, sharedUris)
        if (next != photoSelection) {
            photoSelection = next
            if (onboardingFirstRun) routeAfterSetup = Route.GalleryConfirm.name
            else routeName = Route.GalleryConfirm.name
        }
    }
    val route = Route.entries.firstOrNull { it.name == routeName } ?: Route.Main
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .komiPaperGrid(LocalThemeMode.current.mode, MaterialTheme.colorScheme.onBackground)
    ) {
        when (route) {
            Route.Main -> screenState.SaveableStateProvider("mobile") { MobileShell(
                onShowFloatingButton = onShowFloatingButton,
                onAdvanced = { settingsReturn = Route.Main.name; settingsSection = null; routeName = Route.Settings.name },
                onAdvancedSection = { section -> settingsReturn = Route.Main.name; settingsSection = section; routeName = Route.Settings.name },
                onEngines = { routeName = Route.Engines.name },
                onLogs = { routeName = Route.Logs.name },
                onHelp = {
                    val decision = FloatingTourRerunPolicy.onHelpOpened()
                    if (decision.resetCompletion) {
                        FloatingMenuTourPrefs.reset(context)
                    }
                    onboardingOpenedFromHelp = true
                    onboardingFirstRun = false
                    routeName = Route.Onboarding.name
                },
                onImages = { uris ->
                    photoSelection = photoSelection.select(uris)
                    routeName = Route.GalleryConfirm.name
                },
                onImageHistory = { routeName = Route.GalleryTasks.name },
                onGlossary = { routeName = Route.Glossary.name },
                onDictionaries = { routeName = Route.DictionaryLibrary.name },
            ) }
            Route.Onboarding -> screenState.SaveableStateProvider("setup") { MobileSetupScreen(
                firstRun = onboardingFirstRun,
                openedFromHelp = onboardingOpenedFromHelp,
                onAdvanced = { section -> settingsSection = section; settingsReturn = Route.Onboarding.name; routeName = Route.Settings.name },
                onFinished = {
                    val decision = FloatingTourRerunPolicy.onOnboardingExit(
                        openedFromHelp = onboardingOpenedFromHelp,
                        completed = true,
                        captureServiceRunning = CaptureServiceState.running.value,
                    )
                    OnboardingPrefs.markCompleted(context)
                    onboardingFirstRun = false
                    onboardingOpenedFromHelp = false
                    routeName = when {
                        photoSelection.uris.isNotEmpty() -> Route.GalleryConfirm.name
                        routeAfterSetup != null && routeAfterSetup != Route.Onboarding.name -> routeAfterSetup!!
                        else -> Route.Main.name
                    }
                    routeAfterSetup = null
                    if (decision.notifyRunningService) {
                        context.startService(
                            CaptureService.runFloatingTourIntent(context)
                        )
                    }
                },
            ) }
            Route.Engines -> MobileEngineSettingsScreen(onBack = { routeName = Route.Main.name },
                onAdvanced = { section -> settingsReturn = Route.Engines.name; settingsSection = section; routeName = Route.Settings.name })
            Route.Settings -> SettingsScreen(
                initialSection = settingsSection,
                onBack = { routeName = settingsReturn },
                onOpenGlossary = { routeName = Route.Glossary.name },
                onOpenDictionaryLibrary = { routeName = Route.DictionaryLibrary.name },
                listState = settingsListState,
            )
            Route.Glossary -> GlossaryScreen(onBack = { routeName = Route.Main.name })
            Route.DictionaryLibrary -> DictionaryLibraryScreen(
                onBack = { routeName = Route.Main.name }
            )
            Route.Logs -> LogScreen(onBack = { routeName = Route.Main.name })
            Route.GalleryConfirm -> key(photoSelection.handledShareId) {
                val submittedSelection = photoSelection
                GalleryTranslationConfirmScreen(
                    selectedUris = photoSelection.uris,
                    onSelectionChanged = { photoSelection = photoSelection.select(it) },
                    onBack = {
                        photoSelection = photoSelection.select(emptyList())
                        routeName = Route.Main.name
                    },
                    onCreated = { taskId ->
                        // A newer share must not be cleared by the completion of an older import.
                        if (photoSelection == submittedSelection) {
                            photoSelection = photoSelection.select(emptyList())
                            selectedGalleryTaskId = taskId
                            routeName = Route.GalleryTaskDetail.name
                        }
                    },
                )
            }
            Route.GalleryTasks -> GalleryTranslationTasksScreen(
                onBack = { routeName = Route.Main.name },
                onImagesSelected = { uris ->
                    photoSelection = photoSelection.select(uris)
                    routeName = Route.GalleryConfirm.name
                },
                onOpenTask = { taskId ->
                    selectedGalleryTaskId = taskId
                    routeName = Route.GalleryTaskDetail.name
                },
            )
            Route.GalleryTaskDetail -> GalleryTranslationTaskDetailScreen(
                taskId = selectedGalleryTaskId,
                onBack = { routeName = Route.GalleryTasks.name },
                onDeleted = {
                    selectedGalleryTaskId = ""
                    routeName = Route.GalleryTasks.name
                },
            )
        }
    }
}
