package dev.clickn.translate.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import dev.clickn.translate.R
import dev.clickn.translate.data.AutoOcrLanguageListPolicy
import dev.clickn.translate.data.AutoOcrRoute
import dev.clickn.translate.data.AutoOcrRoutingPolicy
import dev.clickn.translate.data.AutoOcrSettings
import dev.clickn.translate.data.Language
import dev.clickn.translate.data.OcrEngineKind
import dev.clickn.translate.data.PaddleModelVersion
import dev.clickn.translate.data.Settings
import dev.clickn.translate.download.ModelDownloadSpec

@Composable
internal fun AutoOcrSettingsScreen(
    settings: Settings,
    loadAvailable: suspend (Settings) -> Set<AutoOcrRoute>,
    availabilityRevision: Any,
    activeModels: Set<ModelDownloadSpec>,
    downloadBusy: Boolean,
    onDownload: (AutoOcrRoute) -> Unit,
    downloadStatus: @Composable () -> Unit,
    onChange: ((AutoOcrSettings) -> AutoOcrSettings) -> Unit,
    onBack: () -> Unit,
    snackbarHostState: SnackbarHostState,
) {
    var showLanguagePicker by rememberSaveable { mutableStateOf(false) }
    var pendingDeleteLanguage by rememberSaveable { mutableStateOf<String?>(null) }
    var selectedLanguage by rememberSaveable { mutableStateOf<String?>(null) }
    var revealLanguage by remember { mutableStateOf<String?>(null) }
    val config = remember(settings.autoOcr) { settings.autoOcr.normalized() }
    val languages = remember(config) { AutoOcrLanguageListPolicy.visible(config) }
    val addableCodes = remember(config) { AutoOcrLanguageListPolicy.addable(config).mapTo(mutableSetOf()) { it.code } }
    val listState = rememberLazyListState()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var resumes by remember { mutableIntStateOf(0) }
    var available by remember { mutableStateOf<Set<AutoOcrRoute>?>(null) }
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_RESUME) resumes++ }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(settings, availabilityRevision, selectedLanguage, resumes) {
        available = loadAvailable(settings)
    }
    LaunchedEffect(languages, pendingDeleteLanguage, selectedLanguage, revealLanguage) {
        fun missing(code: String) = languages.none { it.code == code }
        if (pendingDeleteLanguage?.let(::missing) == true) pendingDeleteLanguage = null
        if (selectedLanguage?.let(::missing) == true) selectedLanguage = null
        revealLanguage?.let { added ->
            val index = languages.indexOfFirst { it.code == added }
            if (index >= 0) {
                listState.animateScrollToItem(index + 1)
                revealLanguage = null
            }
        }
    }
    BackHandler(enabled = !showLanguagePicker && selectedLanguage == null && pendingDeleteLanguage == null, onBack = onBack)
    val arabicReady = available?.contains(AutoOcrRoute(OcrEngineKind.PADDLE_ONNX, PaddleModelVersion.V5_ARABIC)) == true
    Scaffold(
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.settings_auto_ocr_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back))
                    }
                },
            )
        },
        floatingActionButton = {
            if (addableCodes.isNotEmpty()) {
                FloatingActionButton(onClick = { showLanguagePicker = true }) {
                    Icon(Icons.Default.Add, stringResource(R.string.settings_auto_ocr_add_language))
                }
            }
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.fillMaxSize().padding(padding),
            state = listState,
            contentPadding = PaddingValues(start = 16.dp, top = 12.dp, end = 16.dp, bottom = 96.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Column(Modifier.padding(horizontal = 4.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.settings_auto_ocr_description), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    downloadStatus()
                }
            }
            items(languages, key = { it.code }) { language ->
                SectionCard(title = null) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        LanguageRouteButton(language, config.routeFor(language.code, arabicReady), Modifier.weight(1f)) {
                            selectedLanguage = language.code
                        }
                        if (!AutoOcrLanguageListPolicy.isDefault(language.code)) {
                            IconButton(onClick = { pendingDeleteLanguage = language.code }) {
                                Icon(Icons.Default.Close, stringResource(R.string.settings_paddle_btn_delete))
                            }
                        }
                    }
                }
            }
        }
    }
    if (showLanguagePicker) {
        LanguagePickerSheet(
            currentCode = "", pinned = emptyList(), allowAuto = false, allowedLanguageCodes = addableCodes,
            onTogglePin = null,
            onSelect = { code ->
                showLanguagePicker = false
                onChange { latest -> AutoOcrLanguageListPolicy.add(latest, code) }
                revealLanguage = code
            },
            onDismiss = { showLanguagePicker = false },
        )
    }
    pendingDeleteLanguage?.let { code ->
        if (AutoOcrLanguageListPolicy.isDefault(code)) return@let
        val language = languages.firstOrNull { it.code == code } ?: return@let
        CatalystAlertDialog(
            onDismissRequest = { pendingDeleteLanguage = null },
            title = { Text(stringResource(R.string.settings_auto_ocr_delete_language_confirm, stringResource(language.nameRes))) },
            dismissButton = {
                TextButton(onClick = { pendingDeleteLanguage = null }) { Text(stringResource(R.string.settings_model_delete_confirm_no)) }
            },
            confirmButton = {
                TextButton(onClick = {
                    if (pendingDeleteLanguage == code) {
                        pendingDeleteLanguage = null
                        onChange { latest -> AutoOcrLanguageListPolicy.remove(latest, code) }
                    }
                }) { Text(stringResource(R.string.model_download_cancel_confirm_ok)) }
            },
        )
    }
    selectedLanguage?.let { code ->
        val language = languages.firstOrNull { it.code == code } ?: return@let
        val options = AutoOcrRoutingPolicy.candidates
        AutoOcrEngineSheet(
            title = stringResource(language.routeNameRes),
            current = config.routeFor(code, arabicReady),
            options = options,
            state = { route -> autoOcrOptionState(settings, code, route, available, activeModels) },
            canSelect = { route, state -> autoOcrCanSelect(settings, code, route, state) },
            downloadBusy = downloadBusy,
            onSelect = { selected ->
                val key = AutoOcrSettings.languageKey(code)
                onChange { latest ->
                    latest.copy(routes = if (selected == null) latest.routes - key else latest.routes + (key to selected))
                }
                selectedLanguage = null
            },
            onDownload = { route ->
                if (!downloadBusy && autoOcrOptionState(settings, code, route, available, activeModels) == AutoOcrOptionState.DOWNLOAD) {
                    selectedLanguage = null
                    onDownload(route)
                }
            },
            onDismiss = { selectedLanguage = null },
        )
    }
}

@Composable
private fun LanguageRouteButton(language: Language, current: AutoOcrRoute?, modifier: Modifier, onClick: () -> Unit) {
    Row(
        modifier.heightIn(min = 52.dp).clickable(role = Role.Button, onClick = onClick),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(stringResource(language.routeNameRes), style = MaterialTheme.typography.titleMedium)
            Text(autoOcrRouteLabel(current), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Icon(Icons.Default.KeyboardArrowDown, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

// Automatic routing groups regional Chinese tags into one entry.
private val Language.routeNameRes: Int
    get() = if (AutoOcrSettings.languageKey(code) == "zh") R.string.settings_ocr_chinese else nameRes
