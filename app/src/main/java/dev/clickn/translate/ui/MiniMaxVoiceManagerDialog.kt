@file:OptIn(ExperimentalFoundationApi::class, ExperimentalMaterial3Api::class)

package dev.clickn.translate.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import dev.clickn.translate.R
import dev.clickn.translate.tts.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

private enum class VoiceTab(val label: Int) {
    CATALOG(R.string.settings_tts_minimax_voice_tab_search),
    CLONE(R.string.settings_tts_minimax_voice_tab_clone),
    DESIGN(R.string.settings_tts_minimax_voice_tab_design),
}

internal class MiniMaxVoiceInventory(pendingAtOpen: List<MiniMaxManagedVoice>) {
    var pending by mutableStateOf(pendingAtOpen)
        private set
    private var account by mutableStateOf(emptyList<MiniMaxManagedVoice>())
    var loaded by mutableStateOf(false)
        private set
    val voices by derivedStateOf { mergeMiniMaxManagedVoices(account, pending) }

    fun refresh(reported: List<MiniMaxManagedVoice>) {
        val synced = reported.mapTo(HashSet()) { it.type to it.voiceId }
        pending = pending.filterNot { (it.type to it.voiceId) in synced }
        account = reported
        loaded = true
    }

    fun created(voice: MiniMaxManagedVoice) {
        fun List<MiniMaxManagedVoice>.withoutVoice() = filterNot {
            it.type == voice.type && it.voiceId == voice.voiceId
        }
        account = account.withoutVoice()
        pending = listOf(voice) + pending.withoutVoice()
    }

    fun removed(voice: MiniMaxManagedVoice) {
        account = account.filterNot { it.type == voice.type && it.voiceId == voice.voiceId }
        pending = pending.filterNot { it.type == voice.type && it.voiceId == voice.voiceId }
    }
}

private data class VoiceActions(
    val load: suspend (String, String) -> List<MiniMaxManagedVoice>,
    val clone: suspend (MiniMaxVoiceCloneRequest) -> MiniMaxVoiceCreationResult,
    val design: suspend (MiniMaxVoiceDesignRequest) -> MiniMaxVoiceCreationResult,
    val playTrial: suspend (String) -> Unit,
    val refine: suspend (String) -> String,
    val delete: suspend (String, String, MiniMaxManagedVoice) -> Unit,
    val preview: suspend (String, String) -> Unit,
)

private sealed interface VoiceChoice {
    data class Select(val id: String, val name: String, val language: String) : VoiceChoice
    data class Remove(val voice: MiniMaxManagedVoice) : VoiceChoice
    data class Clone(val request: MiniMaxVoiceCloneRequest) : VoiceChoice
    data class Design(val request: MiniMaxVoiceDesignRequest) : VoiceChoice
}

@Composable
internal fun MiniMaxVoiceField(
    value: String,
    onValueChange: (String) -> Unit,
    baseUrl: String,
    apiKey: String,
    onLoadManagedVoices: suspend (String, String) -> List<MiniMaxManagedVoice>,
    onCloneVoice: suspend (MiniMaxVoiceCloneRequest) -> MiniMaxVoiceCreationResult,
    onDesignVoice: suspend (MiniMaxVoiceDesignRequest) -> MiniMaxVoiceCreationResult,
    onPlayTrialAudio: suspend (String) -> Unit,
    onGenerateVoiceDescription: suspend (String) -> String,
    onDeleteVoice: suspend (String, String, MiniMaxManagedVoice) -> Unit,
    previewLanguageTag: String,
    onTestTextChange: (String) -> Unit,
    onPreviewVoice: suspend (String, String) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    OutlinedTextField(
        value, onValueChange, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text(stringResource(R.string.settings_tts_voice_id)) },
        placeholder = { Text("male-qn-qingse") },
        trailingIcon = { VoiceIcon(Icons.Default.Search, R.string.settings_tts_minimax_voice_search) { open = true } },
    )

    key(baseUrl, apiKey) {
        // A new voice can take time to reach MiniMax's account listing. Keep it for
        // this account when the picker closes.
        var pending by remember { mutableStateOf(emptyList<MiniMaxManagedVoice>()) }
        if (open) {
            val directory = remember { MiniMaxVoiceInventory(pending) }
            VoiceManager(
                value, baseUrl, apiKey, previewLanguageTag, directory, onValueChange, onTestTextChange,
                persistPending = { pending = directory.pending }, close = { open = false },
                actions = VoiceActions(onLoadManagedVoices, onCloneVoice, onDesignVoice, onPlayTrialAudio,
                    onGenerateVoiceDescription, onDeleteVoice, onPreviewVoice),
            )
        }
    }
}

@Composable
private fun VoiceManager(
    selectedId: String, baseUrl: String, apiKey: String, previewLocale: String,
    directory: MiniMaxVoiceInventory, selectId: (String) -> Unit, changeSample: (String) -> Unit,
    persistPending: () -> Unit, close: () -> Unit, actions: VoiceActions,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val messages = remember { SnackbarHostState() }
    var tab by remember { mutableStateOf(VoiceTab.CATALOG) }
    var choice by remember { mutableStateOf<VoiceChoice?>(null) }
    var working by remember { mutableStateOf(false) }
    var playing by remember { mutableStateOf(false) }
    var trial by remember { mutableStateOf<String?>(null) }
    val canConnect = shouldLoadMiniMaxManagedVoices(apiKey)

    fun announce(text: String) {
        messages.currentSnackbarData?.dismiss()
        scope.launch { messages.showSnackbar(text) }
    }
    fun request(operation: suspend () -> Unit) {
        if (working) return
        working = true
        scope.launch {
            try {
                operation()
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (failure: Exception) {
                announce(context.getString(R.string.settings_tts_minimax_voice_operation_error, context.voiceError(failure)))
            } finally {
                working = false
            }
        }
    }
    fun refresh() = request {
        directory.refresh(actions.load(baseUrl, apiKey))
        persistPending()
    }
    fun replay() {
        val clip = trial ?: return
        if (playing || working) return
        playing = true
        scope.launch {
            try {
                actions.playTrial(clip)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (failure: Exception) {
                announce(context.getString(R.string.settings_tts_minimax_design_trial_error, context.voiceError(failure)))
            } finally {
                playing = false
            }
        }
    }
    fun accept(action: VoiceChoice) {
        if (choice != action || working) return
        choice = null
        when (action) {
            is VoiceChoice.Select -> {
                changeSample(miniMaxVoicePreviewText(action.language, previewLocale))
                selectId(action.id)
                close()
            }
            is VoiceChoice.Remove -> request {
                actions.delete(baseUrl, apiKey, action.voice)
                directory.removed(action.voice)
                persistPending()
                if (selectedId == action.voice.voiceId) selectId("")
                announce(context.getString(R.string.settings_tts_minimax_voice_deleted, action.voice.voiceId))
            }
            is VoiceChoice.Clone, is VoiceChoice.Design -> request {
                val result = when (action) {
                    is VoiceChoice.Clone -> actions.clone(action.request)
                    is VoiceChoice.Design -> actions.design(action.request)
                    else -> error("Unexpected voice action")
                }
                directory.created(result.voice)
                persistPending()
                selectId(result.voice.voiceId)
                val message = if (action is VoiceChoice.Design) {
                    trial = result.previewAudio?.takeIf(String::isNotBlank)
                    if (trial == null) R.string.settings_tts_minimax_voice_created_no_trial else R.string.settings_tts_minimax_voice_created
                } else R.string.settings_tts_minimax_voice_created
                announce(context.getString(message))
            }
        }
    }
    LaunchedEffect(baseUrl, apiKey) { if (canConnect) refresh() }
    Dialog(onDismissRequest = { if (!working) close() },
        properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        FullScreenDialogBars(MaterialTheme.colorScheme.background.luminance() > .5f)
        Scaffold(Modifier.fillMaxSize(), containerColor = MaterialTheme.colorScheme.background) { insets ->
            BoxWithConstraints(Modifier.fillMaxSize().padding(insets).consumeWindowInsets(insets).safeDrawingPadding()) {
                // On short displays a tall keyboard leaves too little room for the first
                // result. Keep Back in the search field while the header is collapsed.
                val fontScale = LocalDensity.current.fontScale
                val largeText = fontScale > 1.3f
                // Use natural widths when three fixed columns would split a single word.
                val scrollTabs = maxWidth < 320.dp * fontScale
                val viewportWidth = maxWidth
                val compactCatalog = tab == VoiceTab.CATALOG && (maxHeight < 320.dp || (largeText && maxHeight < 600.dp))
                // Keep the search, cost warning and actionable match above a tall keyboard.
                // Tabs return as soon as the keyboard closes, even in landscape.
                val searchOnly = compactCatalog && WindowInsets.isImeVisible && (largeText || maxHeight < 240.dp)
                Column(Modifier.fillMaxSize()) {
                    if (!compactCatalog) {
                        TopAppBar(
                            title = { Text(stringResource(R.string.settings_tts_minimax_voice_manager_title),
                                maxLines = 1, overflow = TextOverflow.Ellipsis) },
                            navigationIcon = { VoiceIcon(Icons.AutoMirrored.Filled.ArrowBack, R.string.common_back, !working, close) },
                        )
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    }
                    if (!searchOnly) {
                        val tabs: @Composable () -> Unit = {
                            VoiceTab.entries.forEach { section ->
                                if (scrollTabs) {
                                    Tab(selected = tab == section, onClick = { tab = section },
                                        modifier = Modifier.heightIn(min = 48.dp)) {
                                        Text(stringResource(section.label),
                                            Modifier.widthIn(max = viewportWidth).padding(horizontal = 6.dp, vertical = 10.dp),
                                            style = MaterialTheme.typography.titleSmall)
                                    }
                                } else {
                                    Tab(selected = tab == section, onClick = { tab = section },
                                        text = { Text(stringResource(section.label)) })
                                }
                            }
                        }
                        if (scrollTabs) SecondaryScrollableTabRow(selectedTabIndex = tab.ordinal, edgePadding = 0.dp, tabs = tabs)
                        else SecondaryTabRow(selectedTabIndex = tab.ordinal, tabs = tabs)
                    }
                    Column(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 20.dp, vertical = 8.dp)) {
                        when (tab) {
                            VoiceTab.CATALOG -> VoiceCatalog(directory, canConnect, working, ::refresh,
                                onEditQuery = { messages.currentSnackbarData?.dismiss() },
                                inlineBack = if (compactCatalog) close else null,
                                choose = { choice = it }) { id, language ->
                                request {
                                    val sample = miniMaxVoicePreviewText(language, previewLocale)
                                    changeSample(sample)
                                    actions.preview(id, sample)
                                }
                            }
                            VoiceTab.CLONE -> CloneVoiceForm(baseUrl, apiKey, working) { choice = VoiceChoice.Clone(it) }
                            VoiceTab.DESIGN -> DesignVoiceForm(baseUrl, apiKey, working, trial != null, playing, ::replay, actions.refine) {
                                choice = VoiceChoice.Design(it)
                            }
                        }
                    }
                    // Reserve the message's own space so it cannot intercept the trial or a catalog action.
                    SnackbarHost(messages)
                }
            }
        }
    }
    choice?.let { action -> VoiceConfirmation(action, { choice = null }) { accept(action) } }
}

@Composable
private fun VoiceConfirmation(action: VoiceChoice, dismiss: () -> Unit, confirm: () -> Unit) {
    val title: Int
    val button: Int
    val description: String
    when (action) {
        is VoiceChoice.Select -> {
            title = R.string.settings_tts_minimax_voice_use_title
            button = R.string.settings_tts_minimax_voice_use
            description = stringResource(R.string.settings_tts_minimax_voice_use_message, action.name)
        }
        is VoiceChoice.Remove -> {
            title = R.string.settings_tts_minimax_voice_delete_title
            button = R.string.settings_tts_minimax_voice_delete
            description = stringResource(R.string.settings_tts_minimax_voice_delete_message, action.voice.voiceId)
        }
        is VoiceChoice.Clone, is VoiceChoice.Design -> {
            title = R.string.settings_tts_minimax_create_confirm_title
            button = R.string.settings_tts_minimax_create
            description = stringResource(R.string.settings_tts_minimax_create_confirm_message)
        }
    }
    CatalystAlertDialog(
        onDismissRequest = dismiss, title = { Text(stringResource(title)) }, text = { Text(description) },
        confirmButton = {
            TextButton(onClick = confirm) {
                if (action is VoiceChoice.Remove) Text(stringResource(button), color = MaterialTheme.colorScheme.error)
                else Text(stringResource(button))
            }
        },
        dismissButton = { TextButton(onClick = dismiss) { Text(stringResource(R.string.settings_model_delete_confirm_no)) } },
    )
}

@Composable
private fun VoiceIcon(
    image: androidx.compose.ui.graphics.vector.ImageVector, label: Int, enabled: Boolean = true, click: () -> Unit,
) = IconButton(onClick = click, enabled = enabled) { Icon(image, stringResource(label)) }

private fun Context.voiceError(failure: Throwable): String {
    failure.miniMaxApiExceptionOrNull()?.let { return miniMaxApiErrorMessage(it) }
    return when (failure) {
        is MiniMaxVoiceIdValidationException -> getString(failure.reason.explanation())
        is MiniMaxAudioValidationException -> getString(when (failure.reason) {
            MiniMaxAudioValidationError.UNSUPPORTED_FORMAT -> R.string.settings_tts_minimax_audio_unsupported
            MiniMaxAudioValidationError.FILE_TOO_LARGE -> R.string.settings_tts_minimax_audio_too_large
            MiniMaxAudioValidationError.CLONE_TOO_SHORT -> R.string.settings_tts_minimax_clone_audio_too_short
            MiniMaxAudioValidationError.CLONE_TOO_LONG -> R.string.settings_tts_minimax_clone_audio_too_long
            MiniMaxAudioValidationError.PROMPT_TOO_LONG -> R.string.settings_tts_minimax_prompt_audio_too_long
        })
        else -> failure.localizedMessage ?: failure.javaClass.simpleName
    }
}

private fun MiniMaxVoiceIdValidationError.explanation(): Int = when (this) {
    MiniMaxVoiceIdValidationError.TOO_SHORT -> R.string.settings_tts_minimax_voice_id_too_short
    MiniMaxVoiceIdValidationError.TOO_LONG -> R.string.settings_tts_minimax_voice_id_too_long
    MiniMaxVoiceIdValidationError.INVALID_FIRST_CHARACTER -> R.string.settings_tts_minimax_voice_id_first
    MiniMaxVoiceIdValidationError.INVALID_CHARACTER -> R.string.settings_tts_minimax_voice_id_chars
    MiniMaxVoiceIdValidationError.INVALID_LAST_CHARACTER -> R.string.settings_tts_minimax_voice_id_last
}

@Composable
private fun VoiceCatalog(
    directory: MiniMaxVoiceInventory,
    canConnect: Boolean,
    busy: Boolean,
    onRefresh: () -> Unit,
    onEditQuery: () -> Unit,
    inlineBack: (() -> Unit)?,
    choose: (VoiceChoice) -> Unit,
    preview: (String, String) -> Unit,
) {
    val results = rememberLazyListState()
    var query by remember { mutableStateOf("") }
    fun editQuery(value: String) {
        if (value == query) return
        // On a short screen the previous operation's snackbar can fill the space
        // between the search field and the keyboard, hiding the next match.
        onEditQuery()
        query = value
        // Apply the new filter and list position together. A synchronous
        // scroll during the dialog's initial measure can re-enter layout.
        results.requestScrollToItem(0)
    }
    val voices = directory.voices
    val account = remember(query, voices) { searchMiniMaxManagedVoices(query, voices) }
    val system = remember(query) { searchMiniMaxSystemVoices(query) }
    val resultsFocus = remember { FocusRequester() }
    val keyboard = LocalSoftwareKeyboardController.current
    val count = account.size + system.size
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val compact = maxHeight < 340.dp
        val compactSearch = (compact || LocalDensity.current.fontScale > 1.3f) && query.isNotBlank()
        val showSections = !compactSearch || (account.isNotEmpty() && system.isNotEmpty())
        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(if (compactSearch) 4.dp else 8.dp)) {
            OutlinedTextField(
                value = query, onValueChange = ::editQuery, modifier = Modifier.fillMaxWidth(),
                label = { Text(stringResource(R.string.settings_tts_minimax_voice_search_placeholder),
                    maxLines = 1, overflow = TextOverflow.Ellipsis) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = {
                    // Clearing focus alone can reselect the editor on Android 8.
                    // Hand navigation to the matches without choosing a paid preview.
                    resultsFocus.requestFocus()
                    keyboard?.hide()
                }),
                singleLine = true, leadingIcon = {
                    if (inlineBack != null) VoiceIcon(Icons.AutoMirrored.Filled.ArrowBack, R.string.common_back, !busy, inlineBack)
                    else Icon(Icons.Default.Search, null)
                },
                trailingIcon = if (query.isEmpty()) null else {
                    { IconButton(onClick = { editQuery("") }) { Icon(Icons.Default.Close, stringResource(android.R.string.cancel)) } }
                },
            )
            if (compactSearch) {
                if (!compact) VoiceCatalogSummary(count, canConnect, busy, onRefresh)
                // Leave room for the first match above the keyboard and retain the cost warning.
                if (canConnect) VoiceHint(R.string.settings_tts_minimax_voice_preview_cost_hint, warning = true)
                else VoiceHint(R.string.settings_tts_minimax_api_key_required)
            } else {
                VoiceCatalogSummary(count, canConnect, busy, onRefresh)
                if (!compact) VoiceCatalogHints(canConnect)
            }

            LazyColumn(Modifier.weight(1f).focusRequester(resultsFocus).focusable(), state = results) {
                if (system.isEmpty() && account.isEmpty() && query.isNotBlank()) {
                    item("no-results") {
                        Text(stringResource(R.string.settings_tts_minimax_voice_no_results),
                            Modifier.padding(horizontal = 16.dp, vertical = if (compactSearch) 4.dp else 16.dp),
                            style = if (compactSearch) MaterialTheme.typography.bodySmall else LocalTextStyle.current)
                    }
                }
                if (compact && !compactSearch) item("hints") { VoiceCatalogHints(canConnect) }
                if ((directory.loaded && query.isBlank()) || account.isNotEmpty()) {
                    if (showSections) stickyHeader(key = "account-title") { VoiceSectionTitle(R.string.settings_tts_minimax_account_voices) }
                    if (account.isEmpty()) {
                        item("empty-account") {
                            Text(stringResource(R.string.settings_tts_minimax_account_empty), Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                                style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    items(account, key = { "account/" + it.type.apiId + "/" + it.voiceId }) { voice ->
                        val typeLabel = if (voice.type == MiniMaxManagedVoiceType.CLONING) R.string.settings_tts_minimax_voice_type_cloned
                            else R.string.settings_tts_minimax_voice_type_designed
                        val info = listOf(stringResource(typeLabel), voice.createdTime).filter(String::isNotBlank).joinToString(" ")
                        VoiceCatalogRow(
                            title = voice.voiceId, subtitle = info, detail = voice.description.firstOrNull(), detailLines = 2,
                            enabled = !busy, previewEnabled = canConnect && !busy,
                            select = { choose(VoiceChoice.Select(voice.voiceId, voice.voiceId, "")) },
                            listen = { preview(voice.voiceId, "") }, remove = { choose(VoiceChoice.Remove(voice)) },
                        )
                    }
                }
                if (system.isNotEmpty()) {
                    if (showSections) stickyHeader(key = "system-title") { VoiceSectionTitle(R.string.settings_tts_system_voice) }
                    items(system, key = { "system/" + it.voiceId }) { voice ->
                        VoiceCatalogRow(
                            title = voice.name, subtitle = voice.language, detail = voice.voiceId, detailLines = 1,
                            enabled = !busy, previewEnabled = canConnect && !busy,
                            select = { choose(VoiceChoice.Select(voice.voiceId, voice.name, voice.language)) },
                            listen = { preview(voice.voiceId, voice.language) },
                        )
                    }
                }
                if (system.isEmpty() && account.isEmpty() && query.isBlank()) {
                    item("no-results") { Text(stringResource(R.string.settings_tts_minimax_voice_no_results), Modifier.padding(16.dp)) }
                }
                if (compactSearch) item("summary") {
                    if (compact) VoiceCatalogSummary(count, canConnect, busy, onRefresh)
                    VoiceHint(R.string.settings_tts_minimax_voice_select_hint)
                }
            }
        }
    }
}

@Composable
private fun VoiceCatalogSummary(count: Int, canConnect: Boolean, busy: Boolean, onRefresh: () -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Text(pluralStringResource(R.plurals.settings_tts_minimax_voice_results, count, count), style = MaterialTheme.typography.bodySmall)
        IconButton(enabled = canConnect && !busy, onClick = onRefresh) {
            if (busy) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            else Icon(Icons.Default.Refresh, stringResource(R.string.settings_tts_minimax_account_refresh))
        }
    }
}

@Composable
private fun VoiceCatalogHints(canConnect: Boolean) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (!canConnect) VoiceHint(R.string.settings_tts_minimax_api_key_required)
        VoiceHint(R.string.settings_tts_minimax_voice_select_hint)
        VoiceHint(R.string.settings_tts_minimax_voice_preview_cost_hint, warning = true)
    }
}

@Composable
private fun VoiceSectionTitle(label: Int) {
    Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surface) {
        Text(stringResource(label), Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun VoiceCatalogRow(
    title: String, subtitle: String, detail: String?, detailLines: Int,
    enabled: Boolean, previewEnabled: Boolean, select: () -> Unit, listen: () -> Unit, remove: (() -> Unit)? = null,
) {
    ListItem(
        headlineContent = { Text(title) }, modifier = Modifier.clickable(enabled = enabled, onClick = select),
        supportingContent = {
            Column {
                Text(subtitle)
                if (detail != null) Text(detail, maxLines = detailLines, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
            }
        },
        trailingContent = {
            Row {
                VoiceIcon(Icons.Default.PlayArrow, R.string.settings_tts_minimax_voice_preview, previewEnabled, listen)
                if (remove != null) {
                    IconButton(onClick = remove, enabled = enabled) {
                        Icon(Icons.Default.Delete, stringResource(R.string.settings_tts_minimax_voice_delete), tint = MaterialTheme.colorScheme.error)
                    }
                }
            }
        },
    )
    HorizontalDivider()
}

@Composable
private fun VoiceHint(label: Int, warning: Boolean = false) {
    Text(stringResource(label), style = MaterialTheme.typography.bodySmall,
        color = if (warning) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
}

internal fun canSubmitVoiceClone(hasSource: Boolean, id: String, hasPromptAudio: Boolean, transcript: String, validation: String): Boolean =
    hasSource && id.isNotBlank() && miniMaxVoiceIdValidationError(id) == null &&
        (hasPromptAudio == transcript.isNotBlank()) && isValidMiniMaxClonePromptText(transcript) && validation.length <= 200

internal fun canSubmitVoiceDesign(description: String, sample: String): Boolean =
    description.isNotBlank() && sample.isNotBlank() && sample.length <= 500

@Composable
private fun VoiceForm(content: @Composable ColumnScope.() -> Unit) {
    val scroll = rememberScrollState()
    val thumbColor = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.55f)
    Column(
        Modifier.fillMaxSize().drawWithContent {
            drawContent()
            val range = scroll.maxValue
            if (range in 1 until Int.MAX_VALUE && size.height > 0f) {
                val width = 3.dp.toPx()
                val height = (size.height / (1f + range / size.height)).coerceIn(minOf(32.dp.toPx(), size.height), size.height)
                val y = (size.height - height) * (scroll.value.toFloat() / range)
                drawRoundRect(thumbColor, Offset(size.width - width, y), Size(width, height), CornerRadius(width / 2))
            }
        }.verticalScroll(scroll).padding(end = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp), content = content,
    )
}

@Composable
private fun VoiceInput(
    label: Int, value: String, change: (String) -> Unit, lines: IntRange = 1..1,
    enabled: Boolean = true, invalid: Boolean = false, hint: Int? = null, placeholder: Int? = null,
) {
    val requester = remember { BringIntoViewRequester() }
    var focused by remember { mutableStateOf(false) }
    val keyboardHeight = WindowInsets.ime.getBottom(LocalDensity.current)
    LaunchedEffect(focused, keyboardHeight) { if (focused) requester.bringIntoView() }
    OutlinedTextField(
        value = value, onValueChange = change,
        modifier = Modifier.fillMaxWidth().bringIntoViewRequester(requester).onFocusChanged { focused = it.isFocused },
        label = { Text(stringResource(label)) }, placeholder = placeholder?.let { { Text(stringResource(it)) } },
        supportingText = hint?.let { { Text(stringResource(it)) } }, isError = invalid, enabled = enabled,
        singleLine = lines.last == 1, minLines = lines.first, maxLines = lines.last,
    )
}

@Composable
private fun VoiceSubmit(enabled: Boolean, working: Boolean, onClick: () -> Unit) {
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    Button(
        onClick = {
            // Otherwise returning from confirmation reopens the editor and scrolls away from the new trial.
            focus.clearFocus()
            keyboard?.hide()
            onClick()
        },
        enabled = enabled && !working,
        modifier = Modifier.fillMaxWidth(),
    ) {
        if (working) {
            CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            Spacer(Modifier.width(8.dp))
        }
        Text(stringResource(if (working) R.string.settings_tts_minimax_creating else R.string.settings_tts_minimax_create))
    }
}

private val voiceAudioTypes = arrayOf("audio/mpeg", "audio/mp4", "audio/x-m4a", "audio/wav", "audio/x-wav")

@Composable
private fun VoiceFilePicker(uri: Uri?, label: Int, set: (Uri?) -> Unit) {
    val context = LocalContext.current
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { result ->
        if (result != null) {
            try {
                context.contentResolver.takePersistableUriPermission(result, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            } catch (_: SecurityException) {
                // Some document providers grant read access only for the current session.
            }
            set(result)
        }
    }
    val displayName = remember(context, uri) {
        uri?.let { selected ->
            try {
                context.contentResolver.query(selected, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                    if (cursor.moveToFirst()) cursor.getString(0) else null
                }
            } catch (_: RuntimeException) { null } ?: selected.lastPathSegment
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        OutlinedButton(onClick = { pick.launch(voiceAudioTypes) }, modifier = Modifier.weight(1f)) {
            Icon(Icons.Default.AudioFile, null)
            Text(displayName ?: stringResource(label), Modifier.padding(start = 8.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (uri != null) VoiceIcon(Icons.Default.Close, android.R.string.cancel) { set(null) }
    }
}

@Composable
private fun CloneVoiceForm(baseUrl: String, apiKey: String, working: Boolean, submit: (MiniMaxVoiceCloneRequest) -> Unit) {
    var source by remember { mutableStateOf<Uri?>(null) }
    var promptAudio by remember { mutableStateOf<Uri?>(null) }
    var id by remember { mutableStateOf("") }
    var transcript by remember { mutableStateOf("") }
    var validation by remember { mutableStateOf("") }
    var denoise by remember { mutableStateOf(false) }
    var normalize by remember { mutableStateOf(false) }
    val idProblem = id.takeIf(String::isNotBlank)?.let(::miniMaxVoiceIdValidationError)
    val hasPrompt = promptAudio != null
    val punctuationError = !isValidMiniMaxClonePromptText(transcript)
    VoiceForm {
        Text(stringResource(R.string.settings_tts_minimax_clone_source), fontWeight = FontWeight.SemiBold)
        VoiceFilePicker(source, R.string.settings_tts_minimax_clone_source_select) { source = it }
        VoiceHint(R.string.settings_tts_minimax_clone_source_hint)
        VoiceInput(R.string.settings_tts_minimax_clone_voice_id, id, { id = it }, invalid = idProblem != null,
            hint = idProblem?.explanation() ?: R.string.settings_tts_minimax_clone_voice_id_hint)
        Text(stringResource(R.string.settings_tts_minimax_clone_prompt_audio), fontWeight = FontWeight.SemiBold)
        VoiceFilePicker(promptAudio, R.string.settings_tts_minimax_clone_prompt_select) {
            promptAudio = it
            if (it == null) transcript = ""
        }
        VoiceInput(R.string.settings_tts_minimax_clone_prompt_text, transcript, { transcript = it }, enabled = hasPrompt,
            invalid = hasPrompt && (transcript.isBlank() || punctuationError),
            hint = R.string.settings_tts_minimax_clone_prompt_punctuation.takeIf { hasPrompt && transcript.isNotBlank() && punctuationError })
        VoiceHint(R.string.settings_tts_minimax_clone_prompt_hint)
        VoiceInput(R.string.settings_tts_minimax_clone_validation_text, validation, { validation = it }, lines = 2..3, invalid = validation.length > 200)
        SwitchRow(label = stringResource(R.string.settings_tts_minimax_clone_noise_reduction), checked = denoise, onChange = { denoise = it })
        SwitchRow(label = stringResource(R.string.settings_tts_minimax_clone_volume_normalization), checked = normalize, onChange = { normalize = it })
        VoiceSubmit(apiKey.isNotBlank() && canSubmitVoiceClone(source != null, id, hasPrompt, transcript, validation), working) {
            source?.let { recording ->
                submit(MiniMaxVoiceCloneRequest(baseUrl = baseUrl, apiKey = apiKey, sourceAudioUri = recording, voiceId = id,
                    promptAudioUri = promptAudio, promptText = transcript, textValidation = validation,
                    needNoiseReduction = denoise, needVolumeNormalization = normalize))
            }
        }
    }
}

@Composable
private fun DesignVoiceForm(
    baseUrl: String, apiKey: String, working: Boolean, hasTrial: Boolean, playing: Boolean,
    replay: () -> Unit, refine: suspend (String) -> String, submit: (MiniMaxVoiceDesignRequest) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var description by remember { mutableStateOf("") }
    var sample by remember { mutableStateOf("") }
    var customId by remember { mutableStateOf("") }
    var generating by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    VoiceForm {
        VoiceInput(R.string.settings_tts_minimax_design_prompt, description, { description = it; error = null }, lines = 3..5,
            placeholder = R.string.settings_tts_minimax_design_prompt_hint)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            OutlinedButton(enabled = !working && canGenerateVoiceDesignPrompt(description, generating), onClick = {
                if (!canGenerateVoiceDesignPrompt(description, generating)) return@OutlinedButton
                val draft = description
                generating = true
                error = null
                scope.launch {
                    try {
                        val improved = refine(draft)
                        if (description == draft) description = improved
                    } catch (cancel: CancellationException) {
                        throw cancel
                    } catch (failure: Exception) {
                        error = context.getString(R.string.settings_tts_minimax_design_ai_error, failure.localizedMessage ?: failure.javaClass.simpleName)
                    } finally { generating = false }
                }
            }) {
                if (generating) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                else Icon(Icons.Default.AutoAwesome, null)
                Text(stringResource(if (generating) R.string.settings_tts_minimax_design_ai_generating else R.string.settings_tts_minimax_design_ai_generate),
                    Modifier.padding(start = 8.dp))
            }
            SettingHelpTooltip(text = stringResource(R.string.settings_tts_minimax_design_ai_hint))
        }
        error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error) }
        VoiceInput(R.string.settings_tts_minimax_design_preview_text, sample, { sample = it }, lines = 2..4, invalid = sample.length > 500,
            hint = R.string.settings_tts_minimax_design_preview_hint)
        VoiceInput(R.string.settings_tts_minimax_design_custom_id, customId, { customId = it })
        VoiceSubmit(apiKey.isNotBlank() && !generating && canSubmitVoiceDesign(description, sample), working) {
            submit(MiniMaxVoiceDesignRequest(baseUrl = baseUrl, apiKey = apiKey, prompt = description, previewText = sample, customVoiceId = customId))
        }
        if (hasTrial) {
            OutlinedButton(onClick = replay, enabled = !working && !playing, modifier = Modifier.fillMaxWidth()) {
                if (playing) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                else Icon(Icons.Default.PlayArrow, null)
                Text(stringResource(R.string.settings_tts_minimax_design_trial_play), Modifier.padding(start = 8.dp))
            }
            VoiceHint(R.string.settings_tts_minimax_design_trial_hint)
        }
    }
}
