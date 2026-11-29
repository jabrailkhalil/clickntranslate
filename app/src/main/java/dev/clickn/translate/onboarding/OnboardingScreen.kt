// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.onboarding

import androidx.compose.foundation.selection.selectable
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Cloud
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material.icons.filled.ViewInAr
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.ui.CatalystAlertDialog
import dev.clickn.translate.data.Languages
import dev.clickn.translate.ui.LanguagePicker
import dev.clickn.translate.ui.SettingsOptionDropdown
import dev.clickn.translate.ui.rememberModelDownloadNotificationPermissionGate
import kotlinx.coroutines.launch
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import timber.log.Timber
import androidx.compose.runtime.collectAsState
import dev.clickn.translate.translate.MlKitDownloadPhase
import dev.clickn.translate.translate.MlKitModelDownloadState
import dev.clickn.translate.ui.MlKitModelDownloadFeedback
import dev.clickn.translate.ui.MlKitModelDownloadActions
import dev.clickn.translate.ui.rememberMlKitModelDownloadSession
import dev.clickn.translate.translate.TestResult
import dev.clickn.translate.ui.ExternalBrowserLinkButton
import dev.clickn.translate.ui.TranslatorConnectionTestPanel
import dev.clickn.translate.ui.TranslatorModelPicker

/** Keep an in-flight setup in memory across rotation. Provider keys never enter a saved-state Bundle. */
internal class OnboardingDraftMemory : androidx.lifecycle.ViewModel() {
    private var visit: String? = null
    private var draft: OnboardingDraft? = null

    fun recall(id: String): OnboardingDraft? = draft.takeIf { visit == id }

    fun remember(id: String, value: OnboardingDraft) {
        visit = id
        draft = value
    }

    fun finish(id: String) {
        if (visit == id) {
            draft = null
            visit = null
        }
    }
}

private sealed interface MlKitDownloadState {
    data object Checking : MlKitDownloadState
    data class Missing(val languages: Set<String>) : MlKitDownloadState
    data class Downloading(val requestId: Long) : MlKitDownloadState
    data object Ready : MlKitDownloadState
    data object Unsupported : MlKitDownloadState
    data class Error(val detail: String, val download: MlKitModelDownloadState? = null) : MlKitDownloadState
}

internal class SetupModelTransfer<T : Any> {
    var inventory by mutableStateOf<T?>(null)
        private set
    var progress by mutableStateOf<String?>(null)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    private var change = 0L

    suspend fun refresh(read: suspend () -> T) {
        val revision = synchronized(this) {
            if (progress != null) return
            ++change
        }
        val result = onboardingAttempt { read() }
        synchronized(this) {
            if (change == revision) {
                inventory = result.getOrNull() ?: inventory
                error = result.exceptionOrNull()?.detail()
            }
        }
    }

    suspend fun download(read: suspend () -> T, request: suspend ((String) -> Unit) -> Unit) {
        val revision = synchronized(this) {
            if (progress != null) return
            error = null
            progress = ""
            ++change
        }
        try {
            val transfer = onboardingAttempt {
                request { status ->
                    synchronized(this) {
                        if (change == revision) progress = status
                    }
                }
            }
            val checked = onboardingAttempt { read() }
            synchronized(this) {
                inventory = checked.getOrNull() ?: inventory
                error = (transfer.exceptionOrNull() ?: checked.exceptionOrNull())?.detail()
            }
        } finally {
            synchronized(this) {
                change++
                progress = null
            }
        }
    }

    private fun Throwable.detail() = message ?: javaClass.simpleName
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OnboardingScreen(
    firstRun: Boolean,
    onFinished: () -> Unit,
    onSkipped: () -> Unit,
    viewModel: OnboardingViewModel = hiltViewModel(),
) {
    val scope = rememberCoroutineScope()
    val continueModelDownloadAfterNotificationPermission =
        rememberModelDownloadNotificationPermissionGate()
    val visit = rememberSaveable(firstRun) { java.util.UUID.randomUUID().toString() }
    val memory = androidx.lifecycle.viewmodel.compose.viewModel<OnboardingDraftMemory>()
    var draft by remember(visit) { mutableStateOf(memory.recall(visit)) }
    var draftWasEdited by rememberSaveable(visit) { mutableStateOf(false) }
    fun changeDraft(value: OnboardingDraft) {
        memory.remember(visit, value)
        draft = value
        draftWasEdited = true
    }
    var stepIndex by rememberSaveable { mutableIntStateOf(0) }
    var cloudMangaOcrReady by rememberSaveable { mutableStateOf(false) }
    var navigating by remember { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var showSkipConfirmation by rememberSaveable { mutableStateOf(false) }
    var checkedDownloadState by remember { mutableStateOf<MlKitDownloadState>(MlKitDownloadState.Checking) }
    LaunchedEffect(visit) {
        if (draft == null) {
            if (draftWasEdited) {
                // A process restart has discarded private draft data; restart at the corresponding step.
                stepIndex = 0
                cloudMangaOcrReady = false
                draftWasEdited = false
            }
            val loaded = viewModel.loadDraft(firstRun)
            memory.remember(visit, loaded)
            draft = loaded
        }
    }

    val currentDraft = draft
    if (currentDraft == null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        return
    }
    val localLlmSupported = remember { viewModel.isLocalLlmSupported() }
    val mlKitDownload = rememberMlKitModelDownloadSession { pair ->
        viewModel.downloadMlKitLanguagePair(pair.first, pair.second)
    }
    val mlKitState by mlKitDownload.state.collectAsState()
    val mangaDownloadState = remember(currentDraft.sourceLang, currentDraft.targetLang, currentDraft.translationMethod, currentDraft.usage) {
        SetupModelTransfer<MangaOfflineModelReadiness>()
    }
    val recommendedModelsDownloadState = remember(currentDraft.sourceLang, currentDraft.targetLang, currentDraft.translationMethod, currentDraft.usage) {
        SetupModelTransfer<RecommendedModelsReadiness>()
    }
    val currentPair = currentDraft.sourceLang to currentDraft.targetLang
    val downloadState = if (mlKitState.pair == currentPair) {
        when (mlKitState.phase) {
            MlKitDownloadPhase.DOWNLOADING -> MlKitDownloadState.Downloading(mlKitState.requestId)
            MlKitDownloadPhase.READY -> MlKitDownloadState.Ready
            MlKitDownloadPhase.FAILED, MlKitDownloadPhase.TIMED_OUT ->
                MlKitDownloadState.Error(mlKitState.error.orEmpty(), mlKitState)
            else -> checkedDownloadState
        }
    } else checkedDownloadState

    fun startMlKitDownload() {
        val missing = (checkedDownloadState as? MlKitDownloadState.Missing)?.languages.orEmpty()
        mlKitDownload.start(currentPair, missing)
    }

    val mlKitCancelRequestId = mlKitState.requestId
    fun stopWaitingForMlKitDownload() {
        mlKitDownload.cancel(mlKitCancelRequestId)
    }

    val steps = OnboardingPolicy.stepsFor(currentDraft, localLlmSupported, cloudMangaOcrReady)
    if (stepIndex > steps.lastIndex) stepIndex = steps.lastIndex
    val currentStep = steps[stepIndex]

    LaunchedEffect(currentStep, currentDraft.sourceLang, currentDraft.targetLang) {
        if (currentStep != OnboardingStep.OFFLINE_LANGUAGE_DOWNLOAD ||
            mlKitState.pair?.let { it != currentPair } == true
        ) mlKitDownload.reset()
        if (currentStep != OnboardingStep.OFFLINE_LANGUAGE_DOWNLOAD) return@LaunchedEffect
        if (!OnboardingPolicy.isMlKitPairSupported(
                currentDraft.sourceLang,
                currentDraft.targetLang,
            )
        ) {
            checkedDownloadState = MlKitDownloadState.Unsupported
            return@LaunchedEffect
        }
        checkedDownloadState = MlKitDownloadState.Checking
        checkedDownloadState = onboardingAttempt {
            val missing = viewModel.missingMlKitLanguageModels(
                currentDraft.sourceLang,
                currentDraft.targetLang,
            )
            if (missing.isEmpty()) MlKitDownloadState.Ready
            else MlKitDownloadState.Missing(missing)
        }.getOrElse { MlKitDownloadState.Error(it.message ?: it.javaClass.simpleName) }
    }

    val includeSakura = localLlmSupported && OnboardingPolicy.usesSakuraMangaTranslation(currentDraft)
    suspend fun readManga() = withContext(Dispatchers.IO) { viewModel.mangaOfflineModelReadiness(includeSakura) }
    suspend fun readRecommended() = withContext(Dispatchers.IO) { viewModel.recommendedModelsReadiness(currentDraft) }

    LaunchedEffect(currentStep, mangaDownloadState, recommendedModelsDownloadState) {
        when (currentStep) {
            OnboardingStep.MANGA_OFFLINE_DOWNLOAD -> mangaDownloadState.refresh(::readManga)
            OnboardingStep.RECOMMENDED_MODELS_DOWNLOAD -> recommendedModelsDownloadState.refresh(::readRecommended)
            else -> Unit
        }
    }

    fun downloadRecommendedModels() {
        scope.launch {
            recommendedModelsDownloadState.download(::readRecommended) { progress ->
                viewModel.downloadMissingRecommendedModels(currentDraft) { progress(it) }
            }
        }
    }

    fun downloadMangaOfflineModels() {
        scope.launch {
            mangaDownloadState.download(::readManga) { report ->
                viewModel.downloadMissingMangaOfflineModels(includeSakura, report)
            }
        }
    }

    fun requestRecommendedModelsDownload() {
        continueModelDownloadAfterNotificationPermission(::downloadRecommendedModels)
    }

    fun requestMangaOfflineModelsDownload() {
        continueModelDownloadAfterNotificationPermission(::downloadMangaOfflineModels)
    }

    fun moveStep(forward: Boolean) {
        if (saving || navigating) return
        navigating = true
        scope.launch {
            try {
                val needsMangaOcrCheck =
                    currentDraft.translationMethod == OnboardingTranslationMethod.CLOUD_LLM &&
                        OnboardingPolicy.usesJapaneseMangaOcr(currentDraft) &&
                        currentStep in setOf(
                            OnboardingStep.TRANSLATION_METHOD,
                            OnboardingStep.MANGA_OFFLINE_DOWNLOAD,
                            OnboardingStep.CLOUD_CONFIG,
                        )
                val ready = if (needsMangaOcrCheck) {
                    try {
                        withContext(Dispatchers.IO) {
                            viewModel.mangaOfflineModelReadiness(includeSakura = false).ocrReady
                        }
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (error: Exception) {
                        Timber.w(error, "Failed to check onboarding manga OCR models")
                        false // Keep the preparation page when readiness cannot be established.
                    }
                } else cloudMangaOcrReady
                if (draft != currentDraft) return@launch
                val nextIndex = OnboardingPolicy.adjacentStepIndex(
                    currentDraft, localLlmSupported, ready, currentStep, forward,
                )
                cloudMangaOcrReady = ready
                stepIndex = nextIndex
            } finally {
                navigating = false
            }
        }
    }

    fun goBack() {
        if (stepIndex > 0) moveStep(forward = false)
    }

    fun continueSetup() {
        if (saving || navigating) return
        if (currentStep == OnboardingStep.SUMMARY) {
            saving = true
            scope.launch {
                onboardingAttempt { viewModel.save(currentDraft) }
                    .onSuccess {
                        memory.finish(visit)
                        onFinished()
                    }
                    .onFailure { saving = false }
            }
        } else {
            moveStep(forward = true)
        }
    }
    BackHandler(enabled = stepIndex > 0, onBack = ::goBack)

    if (showSkipConfirmation) {
        CatalystAlertDialog(
            onDismissRequest = { showSkipConfirmation = false },
            title = { Text(stringResource(R.string.onboarding_skip_confirm_title)) },
            text = { Text(stringResource(R.string.onboarding_skip_confirm_message)) },
            confirmButton = {
                TextButton(
                    enabled = !saving,
                    onClick = {
                        showSkipConfirmation = false
                        memory.finish(visit)
                        onSkipped()
                    },
                ) {
                    Text(stringResource(R.string.onboarding_skip_confirm_action))
                }
            },
            dismissButton = {
                TextButton(onClick = { showSkipConfirmation = false }) {
                    Text(stringResource(R.string.onboarding_skip_continue_action))
                }
            },
        )
    }

    Scaffold(
        topBar = {
            CenterAlignedTopAppBar(
                title = { Text(stringResource(R.string.onboarding_title)) },
                navigationIcon = {
                    if (stepIndex > 0) {
                        IconButton(onClick = ::goBack) {
                            Icon(
                                Icons.AutoMirrored.Filled.ArrowBack,
                                contentDescription = stringResource(R.string.common_back),
                            )
                        }
                    }
                },
                actions = {
                    TextButton(
                        onClick = { showSkipConfirmation = true },
                        enabled = !saving && !navigating,
                    ) {
                        Text(stringResource(R.string.onboarding_skip))
                    }
                },
            )
        },
    ) { contentPadding ->
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxSize()
                .padding(contentPadding),
        ) {
            val page: @Composable (Modifier) -> Unit = { modifier ->
                OnboardingPageSurface(
                    modifier = modifier, step = currentStep, draft = currentDraft,
                    downloadState = downloadState, mangaDownloadState = mangaDownloadState,
                    recommendedModelsDownloadState = recommendedModelsDownloadState,
                    localLlmSupported = localLlmSupported, saving = saving || navigating,
                    onDraftChange = ::changeDraft, onTestCloudConnection = viewModel::testCloudConnection,
                    onDownload = ::startMlKitDownload, onStopMlKitDownload = ::stopWaitingForMlKitDownload,
                    onDownloadRecommendedModels = ::requestRecommendedModelsDownload,
                    onDownloadMangaModels = ::requestMangaOfflineModelsDownload, onNext = ::continueSetup,
                )
            }
            if (maxWidth >= 760.dp) {
                Row(Modifier.fillMaxSize()) {
                    OnboardingProgressRail(stepIndex, steps.size, Modifier.width(280.dp).fillMaxHeight())
                    page(Modifier.weight(1f))
                }
            } else {
                Column(Modifier.fillMaxSize()) {
                    OnboardingProgressBar(stepIndex, steps.size)
                    page(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun OnboardingProgressRail(
    current: Int,
    total: Int,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        color = MaterialTheme.colorScheme.surfaceContainerLow,
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 28.dp, vertical = 40.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            Icon(
                Icons.Default.Language,
                contentDescription = null,
                modifier = Modifier.size(40.dp),
                tint = MaterialTheme.colorScheme.primary,
            )
            Text(
                stringResource(R.string.onboarding_rail_title),
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
            )
            Text(
                stringResource(R.string.onboarding_rail_body),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            OnboardingProgressBar(current, total)
        }
    }
}

@Composable
private fun OnboardingProgressBar(current: Int, total: Int) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            stringResource(R.string.onboarding_progress, current + 1, total),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        LinearProgressIndicator(
            progress = { (current + 1).toFloat() / total.coerceAtLeast(1) },
            modifier = Modifier.fillMaxWidth(),
        )
    }
}

internal data class PersistentScrollbarGeometry(
    val thumbTop: Float,
    val thumbHeight: Float,
)

internal fun persistentScrollbarGeometry(
    scrollValue: Int,
    scrollMaxValue: Int,
    viewportSize: Int,
    trackHeight: Float,
    minimumThumbHeight: Float,
): PersistentScrollbarGeometry? {
    if (scrollMaxValue <= 0 || viewportSize <= 0 || trackHeight <= 0f) return null

    val contentHeight = viewportSize.toFloat() + scrollMaxValue
    val thumbHeight = (trackHeight * viewportSize / contentHeight)
        .coerceAtLeast(minimumThumbHeight.coerceIn(0f, trackHeight))
        .coerceAtMost(trackHeight)
    val thumbTop = (trackHeight - thumbHeight) *
        (scrollValue.toFloat() / scrollMaxValue).coerceIn(0f, 1f)
    return PersistentScrollbarGeometry(thumbTop = thumbTop, thumbHeight = thumbHeight)
}

private fun Modifier.persistentVerticalScrollbar(
    scrollState: androidx.compose.foundation.ScrollState,
    trackColor: Color,
    thumbColor: Color,
): Modifier = drawWithContent {
    drawContent()
    val verticalInset = 4.dp.toPx()
    val trackHeight = (size.height - verticalInset * 2).coerceAtLeast(0f)
    val geometry = persistentScrollbarGeometry(
        scrollValue = scrollState.value,
        scrollMaxValue = scrollState.maxValue,
        viewportSize = scrollState.viewportSize,
        trackHeight = trackHeight,
        minimumThumbHeight = 40.dp.toPx(),
    ) ?: return@drawWithContent

    val barWidth = 6.dp.toPx().coerceAtMost(size.width)
    val rightInset = 2.dp.toPx()
    val left = if (layoutDirection == androidx.compose.ui.unit.LayoutDirection.Rtl) rightInset else size.width - rightInset - barWidth
    val radius = CornerRadius(barWidth / 2f, barWidth / 2f)
    drawRoundRect(
        color = trackColor,
        topLeft = Offset(left, verticalInset),
        size = Size(barWidth, trackHeight),
        cornerRadius = radius,
    )
    drawRoundRect(
        color = thumbColor,
        topLeft = Offset(left, verticalInset + geometry.thumbTop),
        size = Size(barWidth, geometry.thumbHeight),
        cornerRadius = radius,
    )
}

@Composable
private fun OnboardingPageSurface(
    step: OnboardingStep,
    draft: OnboardingDraft,
    downloadState: MlKitDownloadState,
    mangaDownloadState: SetupModelTransfer<MangaOfflineModelReadiness>,
    recommendedModelsDownloadState: SetupModelTransfer<RecommendedModelsReadiness>,
    localLlmSupported: Boolean,
    saving: Boolean,
    onDraftChange: (OnboardingDraft) -> Unit,
    onTestCloudConnection: suspend (OnboardingDraft) -> TestResult,
    onDownload: () -> Unit,
    onStopMlKitDownload: () -> Unit,
    onDownloadRecommendedModels: () -> Unit,
    onDownloadMangaModels: () -> Unit,
    onNext: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val pageScrollState = rememberScrollState()
    val scrollbarTrackColor = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.72f)
    val scrollbarThumbColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.92f)
    LaunchedEffect(step) {
        pageScrollState.scrollTo(0)
    }
    Box(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 20.dp, vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(max = 760.dp)
                .persistentVerticalScrollbar(
                    scrollState = pageScrollState,
                    trackColor = scrollbarTrackColor,
                    thumbColor = scrollbarThumbColor,
                )
                .verticalScroll(pageScrollState)
                .padding(
                    end = 16.dp,
                    top = 12.dp,
                    bottom = 12.dp,
                ),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(24.dp),
                tonalElevation = 2.dp,
            ) {
                Column(
                    modifier = Modifier.padding(horizontal = 24.dp, vertical = 28.dp),
                    verticalArrangement = Arrangement.spacedBy(18.dp),
                ) {
                    when (step) {
                        OnboardingStep.WELCOME -> WelcomePage()
                        OnboardingStep.SOURCE_LANGUAGE -> SourceLanguagePage(
                            draft,
                            onDraftChange,
                        )
                        OnboardingStep.TARGET_LANGUAGE -> TargetLanguagePage(
                            draft,
                            onDraftChange,
                        )
                        OnboardingStep.DISPLAY_MODE -> DisplayModePage(
                            draft,
                            onDraftChange,
                        )
                        OnboardingStep.USAGE -> UsagePage(draft, onDraftChange)
                        OnboardingStep.MANGA_DIRECTION -> MangaDirectionPage(
                            draft,
                            onDraftChange,
                        )
                        OnboardingStep.TRANSLATION_METHOD -> TranslationMethodPage(
                            draft,
                            localLlmSupported,
                            onDraftChange,
                        )
                        OnboardingStep.RECOMMENDED_MODELS_DOWNLOAD ->
                            RecommendedModelsDownloadPage(
                                recommendedModelsDownloadState,
                                onDownloadRecommendedModels,
                            )
                        OnboardingStep.OFFLINE_LANGUAGE_DOWNLOAD -> MlKitDownloadPage(
                            draft,
                            downloadState,
                            onDownload,
                            onStopMlKitDownload,
                        )
                        OnboardingStep.MANGA_OFFLINE_DOWNLOAD -> MangaOfflineDownloadPage(
                            state = mangaDownloadState,
                            includeSakura = localLlmSupported &&
                                OnboardingPolicy.usesSakuraMangaTranslation(draft),
                            onDownload = onDownloadMangaModels,
                        )
                        OnboardingStep.CLOUD_CONFIG -> CloudConfigPage(
                            draft,
                            onDraftChange,
                            onTestCloudConnection,
                        )
                        OnboardingStep.TTS -> TtsPage(draft, onDraftChange)
                        OnboardingStep.SUMMARY -> SummaryPage(draft, localLlmSupported)
                    }
                    HorizontalDivider()
                    Button(
                        onClick = onNext,
                        enabled = canContinue(
                            step,
                            draft,
                            downloadState,
                            recommendedModelsDownloadState,
                            localLlmSupported,
                        ) && !saving,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(52.dp),
                    ) {
                        if (saving) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(22.dp),
                                strokeWidth = 2.dp,
                            )
                        } else {
                            Text(
                                stringResource(
                                    when (step) {
                                        OnboardingStep.WELCOME ->
                                            R.string.onboarding_welcome_action
                                        OnboardingStep.SUMMARY ->
                                            R.string.onboarding_finish
                                        else ->
                                            R.string.onboarding_next
                                    }
                                )
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun WelcomePage() {
    val palette = MaterialTheme.colorScheme
    Image(painterResource(R.drawable.brand_logo), stringResource(R.string.app_name), Modifier.size(80.dp))
    Text(stringResource(R.string.onboarding_welcome_title), fontWeight = FontWeight.Bold, style = MaterialTheme.typography.headlineSmall)
    Text(stringResource(R.string.onboarding_welcome_body), color = palette.onSurfaceVariant, style = MaterialTheme.typography.bodyLarge)
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, palette.primary.copy(alpha = 0.28f)), color = palette.primaryContainer.copy(alpha = 0.55f)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.onboarding_open_source_title), color = palette.onPrimaryContainer,
                fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.onboarding_open_source_body), color = palette.onPrimaryContainer, style = MaterialTheme.typography.bodyMedium)
            Text(stringResource(R.string.onboarding_open_source_service_note), color = palette.onPrimaryContainer.copy(alpha = 0.82f),
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun SourceLanguagePage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.Default.Language, stringResource(R.string.onboarding_source_title), stringResource(R.string.onboarding_source_body))
    SetupLanguage(R.string.onboarding_source_label, draft.sourceLang, draft.targetLang, R.string.lang_picker_already_target) {
        onDraftChange(draft.copy(sourceLang = it))
    }
}

@Composable
private fun TargetLanguagePage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.Default.Language, stringResource(R.string.onboarding_target_title), stringResource(R.string.onboarding_target_body))
    SetupLanguage(R.string.onboarding_target_label, draft.targetLang, draft.sourceLang, R.string.lang_picker_already_source) {
        onDraftChange(draft.copy(targetLang = it))
    }
    if (draft.sourceLang == draft.targetLang) SetupError(stringResource(R.string.onboarding_language_same_error))
}

@Composable
private fun SetupLanguage(label: Int, value: String, opposite: String, unavailable: Int, choose: (String) -> Unit) {
    LanguagePicker(label = stringResource(label), currentCode = value, allowAuto = false, disabledLanguageCodes = setOf(opposite),
        disabledStatusLabel = stringResource(unavailable), onSelect = choose)
}

private data class SetupChoice<E>(val value: E, val title: Int, val detail: Int)

private val displayChoices = listOf(
    SetupChoice(OnboardingDisplayMode.ADAPTIVE_OVERLAY, R.string.onboarding_display_adaptive, R.string.onboarding_display_adaptive_desc),
    SetupChoice(OnboardingDisplayMode.BELOW_SOURCE, R.string.onboarding_display_below, R.string.onboarding_display_below_desc),
    SetupChoice(OnboardingDisplayMode.FLOATING_WINDOW, R.string.onboarding_display_floating, R.string.onboarding_display_floating_desc),
)
private val usageChoices = listOf(
    SetupChoice(OnboardingUsage.DAILY, R.string.onboarding_usage_daily, R.string.onboarding_usage_daily_desc),
    SetupChoice(OnboardingUsage.MANGA, R.string.onboarding_usage_manga, R.string.onboarding_usage_manga_desc),
)
private val readingChoices = listOf(
    SetupChoice(OnboardingMangaDirection.FOLLOW_RECOGNITION, R.string.onboarding_direction_auto, R.string.onboarding_direction_auto_desc),
    SetupChoice(OnboardingMangaDirection.HORIZONTAL_LEFT_TO_RIGHT, R.string.onboarding_direction_horizontal, R.string.onboarding_direction_horizontal_desc),
    SetupChoice(OnboardingMangaDirection.VERTICAL_RIGHT_TO_LEFT, R.string.onboarding_direction_vertical, R.string.onboarding_direction_vertical_desc),
)
private val voiceChoices = listOf(
    SetupChoice(OnboardingTtsChoice.DISABLED, R.string.onboarding_tts_disabled, R.string.onboarding_tts_disabled_desc),
    SetupChoice(OnboardingTtsChoice.SYSTEM, R.string.onboarding_tts_system, R.string.onboarding_tts_system_desc),
    SetupChoice(OnboardingTtsChoice.GENERIC_HTTP, R.string.onboarding_tts_http, R.string.onboarding_tts_http_desc),
    SetupChoice(OnboardingTtsChoice.VOLCENGINE, R.string.onboarding_tts_volcengine, R.string.onboarding_tts_online_desc),
    SetupChoice(OnboardingTtsChoice.MINIMAX, R.string.onboarding_tts_minimax, R.string.onboarding_tts_online_desc),
    SetupChoice(OnboardingTtsChoice.MIMO, R.string.onboarding_tts_mimo, R.string.onboarding_tts_online_desc),
)

@Composable
private fun <E> SetupChoices(choices: List<SetupChoice<E>>, current: E, select: (E) -> Unit) {
    for (choice in choices) {
        ChoiceCard(choice.value == current, stringResource(choice.title), stringResource(choice.detail)) { select(choice.value) }
    }
}

@Composable
private fun DisplayModePage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.Default.ViewInAr, stringResource(R.string.onboarding_display_title), stringResource(R.string.onboarding_display_body))
    SetupChoices(displayChoices, draft.displayMode) { onDraftChange(draft.copy(displayMode = it)) }
}

@Composable
private fun UsagePage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.AutoMirrored.Filled.MenuBook, stringResource(R.string.onboarding_usage_title), stringResource(R.string.onboarding_usage_body))
    SetupChoices(usageChoices, draft.usage) { onDraftChange(draft.copy(usage = it)) }
}

@Composable
private fun MangaDirectionPage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.AutoMirrored.Filled.MenuBook, stringResource(R.string.onboarding_manga_direction_title),
        stringResource(R.string.onboarding_manga_direction_body))
    SetupChoices(readingChoices, draft.mangaDirection) { onDraftChange(draft.copy(mangaDirection = it)) }
}

@Composable
private fun TranslationMethodPage(draft: OnboardingDraft, localLlmSupported: Boolean, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.Default.PhoneAndroid, stringResource(R.string.onboarding_method_title), stringResource(R.string.onboarding_method_body))
    val offlineDetail = when {
        draft.usage != OnboardingUsage.MANGA -> R.string.onboarding_method_offline_desc
        !localLlmSupported -> R.string.onboarding_method_offline_mlkit_fallback_desc
        OnboardingPolicy.isSakuraPairSupported(draft.sourceLang, draft.targetLang) -> R.string.onboarding_method_offline_manga_desc
        else -> R.string.onboarding_method_offline_manga_multilingual_desc
    }
    val offline = draft.translationMethod == OnboardingTranslationMethod.OFFLINE
    ChoiceCard(offline, stringResource(R.string.onboarding_method_offline), stringResource(offlineDetail)) {
        onDraftChange(draft.copy(translationMethod = OnboardingTranslationMethod.OFFLINE))
    }
    ChoiceCard(!offline, stringResource(R.string.onboarding_method_cloud), stringResource(R.string.onboarding_method_cloud_desc)) {
        onDraftChange(draft.copy(translationMethod = OnboardingTranslationMethod.CLOUD_LLM))
    }
    if (offline && !OnboardingPolicy.canUseOfflineTranslation(draft, localLlmSupported)) {
        SetupError(stringResource(R.string.onboarding_offline_pair_unsupported))
    }
}

@Composable
private fun RecommendedModelsDownloadPage(state: SetupModelTransfer<RecommendedModelsReadiness>, onDownload: () -> Unit) {
    PageHeading(Icons.Default.Download, stringResource(R.string.onboarding_recommended_models_title),
        stringResource(R.string.onboarding_recommended_models_body))
    val readiness = state.inventory
    if (readiness != null) {
        readiness.paddleVersion?.let { model ->
            ModelRecommendationRow(stringResource(model.displayNameRes),
                stringResource(R.string.onboarding_recommended_models_ocr_desc), readiness.paddleReady)
        }
        if (readiness.includeHyMt2) {
            val description = if (readiness.hyMt2Supported) R.string.onboarding_recommended_models_translation_desc
                else R.string.err_llm_device_unsupported
            ModelRecommendationRow("Hy-MT2", stringResource(description), readiness.hyMt2Ready)
        }
    }
    DownloadStatus(
        state = state,
        ready = readiness?.allReady == true,
        downloadable = readiness?.hasDownloadableModels == true,
        unsupported = readiness?.hyMt2Supported == false,
        checkingText = R.string.onboarding_recommended_models_checking,
        progressText = R.string.onboarding_recommended_models_downloading,
        errorText = R.string.onboarding_recommended_models_error,
        readyText = R.string.onboarding_recommended_models_ready,
        buttonText = R.string.onboarding_recommended_models_download,
        detailsText = R.string.onboarding_recommended_models_optional,
        start = onDownload,
    )
}

@Composable
private fun MlKitDownloadPage(
    draft: OnboardingDraft,
    state: MlKitDownloadState,
    onDownload: () -> Unit,
    onStop: () -> Unit,
) {
    PageHeading(
        icon = Icons.Default.Download,
        title = stringResource(R.string.onboarding_mlkit_title),
        body = stringResource(
            R.string.onboarding_mlkit_body,
            Languages.nameOf(androidx.compose.ui.platform.LocalContext.current, draft.sourceLang),
            Languages.nameOf(androidx.compose.ui.platform.LocalContext.current, draft.targetLang),
        ),
    )
    when (state) {
        MlKitDownloadState.Checking -> StatusRow(
            loading = true,
            text = stringResource(R.string.onboarding_mlkit_checking),
        )
        is MlKitDownloadState.Missing -> {
            Text(
                stringResource(
                    R.string.onboarding_mlkit_missing,
                    state.languages.sorted().joinToString(", "),
                ),
                style = MaterialTheme.typography.bodyMedium,
            )
            MlKitModelDownloadActions(false, stringResource(R.string.onboarding_mlkit_download), onDownload, onStop, requestId = 0)
        }
        is MlKitDownloadState.Downloading -> {
            MlKitModelDownloadActions(true, stringResource(R.string.onboarding_mlkit_download), onDownload, onStop, requestId = state.requestId)
        }
        MlKitDownloadState.Ready -> StatusRow(
            loading = false,
            text = stringResource(R.string.onboarding_mlkit_ready),
        )
        MlKitDownloadState.Unsupported -> Text(
            stringResource(R.string.onboarding_mlkit_unsupported),
            color = MaterialTheme.colorScheme.error,
        )
        is MlKitDownloadState.Error -> {
            if (state.download != null) {
                MlKitModelDownloadFeedback(state.download)
            } else {
                Text(
                    stringResource(R.string.onboarding_mlkit_error, state.detail),
                    color = MaterialTheme.colorScheme.error,
                )
            }
            MlKitModelDownloadActions(false, stringResource(R.string.onboarding_mlkit_retry), onDownload, onStop, requestId = 0)
        }
    }
}

@Composable
private fun MangaOfflineDownloadPage(
    state: SetupModelTransfer<MangaOfflineModelReadiness>, includeSakura: Boolean, onDownload: () -> Unit,
) {
    val heading = if (includeSakura) R.string.onboarding_manga_offline_title else R.string.onboarding_manga_ocr_title
    val body = if (includeSakura) R.string.onboarding_manga_offline_body else R.string.onboarding_manga_ocr_body
    PageHeading(Icons.Default.Download, stringResource(heading), stringResource(body))
    val readiness = state.inventory
    if (readiness != null) {
        ModelRecommendationRow(stringResource(R.string.onboarding_manga_offline_ocr),
            stringResource(R.string.onboarding_manga_offline_ocr_desc), ready = readiness.ocrReady)
        if (includeSakura) {
            val description = if (readiness.sakuraSupported) R.string.onboarding_manga_offline_sakura_desc
                else R.string.err_llm_device_unsupported
            ModelRecommendationRow(stringResource(R.string.onboarding_manga_offline_sakura),
                stringResource(description), ready = readiness.sakuraReady)
        }
    }
    DownloadStatus(
        state = state,
        ready = readiness?.allReady == true,
        downloadable = readiness?.hasDownloadableModels == true,
        unsupported = readiness?.sakuraSupported == false,
        checkingText = R.string.onboarding_manga_offline_checking,
        progressText = R.string.onboarding_manga_offline_downloading,
        errorText = R.string.onboarding_manga_offline_error,
        readyText = if (includeSakura) R.string.onboarding_manga_offline_ready else R.string.onboarding_manga_ocr_ready,
        buttonText = R.string.onboarding_manga_offline_download,
        detailsText = R.string.onboarding_manga_offline_optional,
        start = onDownload,
    )
}

@Composable
private fun DownloadStatus(
    state: SetupModelTransfer<*>, ready: Boolean, downloadable: Boolean, unsupported: Boolean,
    checkingText: Int, progressText: Int, errorText: Int, readyText: Int, buttonText: Int, detailsText: Int,
    start: () -> Unit,
) {
    val progress = state.progress
    val failure = state.error
    when {
        progress != null -> StatusRow(true, progress.ifBlank { stringResource(progressText) })
        failure != null -> SetupError(stringResource(errorText, failure))
        state.inventory == null -> StatusRow(true, stringResource(checkingText))
        ready -> StatusRow(false, stringResource(readyText))
    }
    if (unsupported) SetupError(stringResource(R.string.onboarding_local_llm_fallback_mlkit))
    if (downloadable || (failure != null && state.inventory == null)) {
        OutlinedButton(onClick = start, modifier = Modifier.fillMaxWidth(), enabled = progress == null) {
            Icon(Icons.Default.Download, null)
            Text(stringResource(buttonText), Modifier.padding(start = 8.dp))
        }
        Text(stringResource(detailsText), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun SetupError(message: String) {
    Text(message, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
}

@Composable
private fun CloudConfigPage(
    draft: OnboardingDraft,
    onDraftChange: (OnboardingDraft) -> Unit,
    onTestConnection: suspend (OnboardingDraft) -> TestResult,
) {
    var fetchedModels by remember(draft.cloudProvider, draft.cloudBaseUrl, draft.cloudApiKey) {
        mutableStateOf<List<String>>(emptyList())
    }
    PageHeading(
        icon = Icons.Default.Cloud,
        title = stringResource(R.string.onboarding_cloud_title),
        body = stringResource(R.string.onboarding_cloud_body),
    )
    CloudProvider.sortedChoices.chunked(2).forEach { rowProviders ->
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            rowProviders.forEach { provider ->
                ChoiceChip(
                    label = cloudProviderLabel(provider),
                    selected = draft.cloudProvider == provider,
                    onClick = {
                        onDraftChange(OnboardingPolicy.selectCloudProvider(draft, provider))
                    },
                    modifier = Modifier.weight(1f),
                )
            }
            if (rowProviders.size == 1) Spacer(Modifier.weight(1f))
        }
    }
    draft.cloudProvider.documentationUrl?.let { url ->
        ExternalBrowserLinkButton(
            url = url,
            actionLabel = stringResource(R.string.settings_mlkit_download_open_browser),
        )
    }
    if (draft.cloudProvider.supportsRegions) {
        key(draft.cloudProvider) {
            SettingsOptionDropdown<CloudApiRegion?>(
                label = stringResource(R.string.onboarding_cloud_region),
                value = OnboardingPolicy.cloudApiRegion(draft),
                options = CloudApiRegion.entries,
                optionLabel = { region ->
                    stringResource(when (region) {
                        CloudApiRegion.MAINLAND_CHINA -> R.string.onboarding_cloud_region_mainland
                        CloudApiRegion.INTERNATIONAL -> R.string.onboarding_cloud_region_international
                        null -> R.string.onboarding_cloud_custom
                    })
                },
                onValueChange = { region ->
                    if (region != null) {
                        onDraftChange(OnboardingPolicy.selectCloudApiRegion(draft, region))
                    }
                },
            )
        }
    }
    OutlinedTextField(
        value = draft.cloudBaseUrl,
        onValueChange = { onDraftChange(draft.copy(cloudBaseUrl = it)) },
        label = { Text(stringResource(R.string.onboarding_cloud_url)) },
        singleLine = true,
        modifier = Modifier.fillMaxWidth(),
    )
    OutlinedTextField(
        value = draft.cloudApiKey,
        onValueChange = { onDraftChange(draft.copy(cloudApiKey = it)) },
        label = { Text(stringResource(R.string.onboarding_cloud_api_key)) },
        singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        modifier = Modifier.fillMaxWidth(),
    )
    OutlinedTextField(
        value = draft.cloudModel,
        onValueChange = { onDraftChange(draft.copy(cloudModel = it)) },
        label = { Text(stringResource(R.string.onboarding_cloud_model)) },
        singleLine = true,
        modifier = Modifier.fillMaxWidth(),
    )
    TranslatorConnectionTestPanel(
        inputKey = draft,
        onTest = { onTestConnection(draft) },
        onModels = { fetchedModels = it },
    )
    TranslatorModelPicker(fetchedModels) { onDraftChange(draft.copy(cloudModel = it)) }
    OnboardingPolicy.cloudConfigError(draft)?.let { error ->
        Text(
            text = stringResource(
                when (error) {
                    CloudConfigError.BASE_URL_REQUIRED ->
                        R.string.onboarding_cloud_error_url_required
                    CloudConfigError.BASE_URL_INVALID ->
                        R.string.onboarding_cloud_error_url_invalid
                    CloudConfigError.API_KEY_REQUIRED ->
                        R.string.onboarding_cloud_error_api_key
                    CloudConfigError.MODEL_REQUIRED ->
                        R.string.onboarding_cloud_error_model
                }
            ),
            color = MaterialTheme.colorScheme.error,
            style = MaterialTheme.typography.bodySmall,
        )
    }
}

@Composable
private fun cloudProviderLabel(provider: CloudProvider): String = when (provider) {
    CloudProvider.CUSTOM -> stringResource(R.string.onboarding_cloud_custom)
    CloudProvider.MODELSCOPE -> stringResource(R.string.onboarding_cloud_provider_modelscope)
    CloudProvider.SCNET -> stringResource(R.string.onboarding_cloud_provider_scnet)
    else -> provider.displayName
}

@Composable
private fun TtsPage(draft: OnboardingDraft, onDraftChange: (OnboardingDraft) -> Unit) {
    PageHeading(Icons.Default.RecordVoiceOver, stringResource(R.string.onboarding_tts_title), stringResource(R.string.onboarding_tts_body))
    SetupChoices(voiceChoices, draft.ttsChoice) { onDraftChange(draft.copy(ttsChoice = it)) }
}

@Composable
private fun SummaryPage(draft: OnboardingDraft, localLlmSupported: Boolean) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val manga = draft.usage == OnboardingUsage.MANGA
    PageHeading(Icons.Default.CheckCircle, stringResource(R.string.onboarding_summary_title), stringResource(R.string.onboarding_summary_body))
    val source = Languages.nameOf(context, draft.sourceLang)
    val target = Languages.nameOf(context, draft.targetLang)
    SummaryRow(stringResource(R.string.onboarding_summary_languages), "$source → $target")
    SummaryRow(stringResource(R.string.onboarding_summary_usage), stringResource(usageChoices.first { it.value == draft.usage }.title))
    val mode = if (manga) OnboardingDisplayMode.ADAPTIVE_OVERLAY else draft.displayMode
    SummaryRow(stringResource(R.string.onboarding_summary_display), stringResource(displayChoices.first { it.value == mode }.title))
    val translation = when {
        draft.translationMethod == OnboardingTranslationMethod.CLOUD_LLM -> cloudProviderLabel(draft.cloudProvider)
        !manga || !localLlmSupported -> stringResource(R.string.onboarding_summary_mlkit_offline)
        OnboardingPolicy.usesSakuraMangaTranslation(draft) -> stringResource(R.string.onboarding_summary_manga_offline)
        else -> stringResource(R.string.onboarding_summary_manga_multilingual_offline)
    }
    SummaryRow(stringResource(R.string.onboarding_summary_translation), translation)
    SummaryRow(stringResource(R.string.onboarding_summary_tts), stringResource(voiceChoices.first { it.value == draft.ttsChoice }.title))
    if (manga) Text(stringResource(R.string.onboarding_summary_manga_defaults),
        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
}

@Composable
private fun ModelRecommendationRow(title: String, detail: String, ready: Boolean) {
    val palette = MaterialTheme.colorScheme
    val tint = if (ready) palette.primary else palette.onSurfaceVariant
    SetupCard(title, detail, icon = {
        Icon(if (ready) Icons.Default.CheckCircle else Icons.Default.Download, null, tint = tint)
    }, footer = {
        val status = if (ready) R.string.onboarding_model_ready else R.string.onboarding_model_not_downloaded
        Text(stringResource(status), style = MaterialTheme.typography.labelMedium, color = tint)
    })
}

@Composable
private fun PageHeading(icon: ImageVector, title: String, body: String) {
    val type = MaterialTheme.typography
    val colors = MaterialTheme.colorScheme
    Icon(icon, contentDescription = null, modifier = Modifier.size(38.dp), tint = colors.primary)
    Text(title, style = type.headlineSmall, fontWeight = FontWeight.Bold)
    Text(body, style = type.bodyLarge, color = colors.onSurfaceVariant)
}

@Composable
private fun ChoiceCard(selected: Boolean, title: String, description: String, onClick: () -> Unit) {
    SetupCard(
        title = title,
        body = description,
        modifier = Modifier.selectable(selected, role = androidx.compose.ui.semantics.Role.RadioButton, onClick = onClick),
        selected = selected,
        icon = { if (selected) Icon(Icons.Default.Check, null, tint = MaterialTheme.colorScheme.primary) },
    )
}

@Composable
private fun SetupCard(
    title: String,
    body: String,
    modifier: Modifier = Modifier,
    selected: Boolean = false,
    icon: @Composable () -> Unit,
    footer: @Composable () -> Unit = {},
) {
    val palette = MaterialTheme.colorScheme
    val border = if (selected) BorderStroke(2.dp, palette.primary) else BorderStroke(1.dp, palette.outlineVariant)
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        border = border,
        colors = CardDefaults.cardColors(containerColor = if (selected) palette.primaryContainer else palette.surface),
    ) {
        Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(24.dp), contentAlignment = Alignment.Center) { icon() }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(title, fontWeight = FontWeight.SemiBold)
                Text(body, style = MaterialTheme.typography.bodyMedium, color = palette.onSurfaceVariant)
                footer()
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun ChoiceChip(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    OutlinedButton(
        onClick = onClick,
        modifier = modifier.height(48.dp),
        border = BorderStroke(
            if (selected) 2.dp else 1.dp,
            if (selected) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.outlineVariant,
        ),
    ) {
        if (selected) {
            Icon(
                Icons.Default.Check,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(6.dp))
        }
        Text(
            text = label,
            modifier = Modifier.basicMarquee(),
            maxLines = 1,
        )
    }
}

@Composable
private fun StatusRow(loading: Boolean, text: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (loading) {
            CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
        } else {
            Icon(
                Icons.Default.CheckCircle,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
            )
        }
        Text(text, style = MaterialTheme.typography.bodyLarge)
    }
}

@Composable
private fun SummaryRow(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top,
    ) {
        Text(
            label,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.weight(0.4f),
        )
        Text(
            value,
            textAlign = TextAlign.End,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.weight(0.6f),
        )
    }
}

private fun canContinue(
    step: OnboardingStep,
    draft: OnboardingDraft,
    downloadState: MlKitDownloadState,
    recommendedModelsDownloadState: SetupModelTransfer<RecommendedModelsReadiness>,
    localLlmSupported: Boolean,
): Boolean = when (step) {
    OnboardingStep.SOURCE_LANGUAGE -> draft.sourceLang.isNotBlank() &&
        draft.sourceLang != Languages.AUTO.code
    OnboardingStep.TARGET_LANGUAGE -> draft.targetLang.isNotBlank() &&
        draft.targetLang != Languages.AUTO.code &&
        draft.targetLang != draft.sourceLang
    OnboardingStep.TRANSLATION_METHOD -> when {
        draft.translationMethod != OnboardingTranslationMethod.OFFLINE -> true
        else -> OnboardingPolicy.canUseOfflineTranslation(draft, localLlmSupported)
    }
    OnboardingStep.OFFLINE_LANGUAGE_DOWNLOAD ->
        downloadState == MlKitDownloadState.Ready
    OnboardingStep.RECOMMENDED_MODELS_DOWNLOAD -> recommendedModelsDownloadState.inventory?.requiredModelsReady
        ?: !OnboardingPolicy.usesHyMt2MangaTranslation(draft)
    OnboardingStep.CLOUD_CONFIG -> OnboardingPolicy.cloudConfigError(draft) == null
    else -> true
}

/** A dismissed step must not publish a failure into a different step. */
internal inline fun <T> onboardingAttempt(block: () -> T): Result<T> =
    try {
        Result.success(block())
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (failure: Exception) {
        Result.failure(failure)
    }
