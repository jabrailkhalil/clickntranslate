package dev.clickn.translate.ui

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dev.clickn.translate.util.readChunk
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Error
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import dev.clickn.translate.R
import dev.clickn.translate.appcontext.ForegroundApp
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.glossary.*
import java.io.ByteArrayOutputStream
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal enum class GlossaryImportPreviewFilter { ALL, IMPORTABLE, OVERWRITE, SKIPPED, PROBLEM }

// Keep file and Room callbacks on the UI thread even when the host uses a test clock.
// The scope still belongs to the composition and is cancelled when the form closes.
@Composable
internal fun rememberGlossaryActionScope(): CoroutineScope =
    rememberCoroutineScope { Dispatchers.Main.immediate }

internal object GlossaryImportPreviewStatusPolicy {
    fun showsTrailingStatus(status: GlossaryImportRowStatus) = status != GlossaryImportRowStatus.READY
}

internal object GlossaryImportPreviewFilterPolicy {
    fun matches(filter: GlossaryImportPreviewFilter, row: GlossaryImportPreviewRow): Boolean = when (filter) {
        GlossaryImportPreviewFilter.ALL -> true
        GlossaryImportPreviewFilter.IMPORTABLE -> row.willImport
        GlossaryImportPreviewFilter.OVERWRITE -> row.status == GlossaryImportRowStatus.WILL_OVERWRITE
        GlossaryImportPreviewFilter.SKIPPED -> when (row.status) {
            GlossaryImportRowStatus.WILL_SKIP, GlossaryImportRowStatus.DUPLICATE, GlossaryImportRowStatus.DESELECTED -> true
            else -> false
        }
        GlossaryImportPreviewFilter.PROBLEM -> when (row.status) {
            GlossaryImportRowStatus.EMPTY_SOURCE, GlossaryImportRowStatus.EMPTY_TARGET,
            GlossaryImportRowStatus.SOURCE_TOO_LONG, GlossaryImportRowStatus.TARGET_TOO_LONG,
            GlossaryImportRowStatus.FILE_CONFLICT -> true
            else -> false
        }
    }

    fun rows(preview: GlossaryImportPreview, filter: GlossaryImportPreviewFilter): List<GlossaryImportPreviewRow> =
        if (filter == GlossaryImportPreviewFilter.ALL) preview.rows else preview.rows.filter { matches(filter, it) }

    fun count(preview: GlossaryImportPreview, filter: GlossaryImportPreviewFilter): Int =
        if (filter == GlossaryImportPreviewFilter.ALL) preview.rows.size else preview.rows.count { matches(filter, it) }
}

private class GlossaryFileError(val messageId: Int) : IOException()

private data class LoadedGlossaryImport(
    val name: String,
    val document: GlossaryImportDocument,
    val selected: Set<Int> = GlossaryImportPreviewPolicy.defaultSelection(document),
)

private suspend fun readGlossaryImportFile(context: Context, uri: Uri): LoadedGlossaryImport =
    withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val name = runCatching {
            resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { rows ->
                if (rows.moveToFirst()) rows.getString(0) else null
            }
        }.getOrNull()?.takeIf { it.isNotBlank() } ?: uri.lastPathSegment.orEmpty()
        val input = resolver.openInputStream(uri) ?: throw GlossaryFileError(R.string.glossary_import_open_failed)
        val bytes = input.use { source ->
            val output = ByteArrayOutputStream()
            val block = ByteArray(DEFAULT_BUFFER_SIZE)
            var total = 0
            while (true) {
                val length = source.readChunk(block)
                if (length < 0) break
                total += length
                if (total > GLOSSARY_IMPORT_MAX_FILE_BYTES) throw GlossaryFileError(R.string.glossary_import_file_too_large)
                output.write(block, 0, length)
            }
            output.toByteArray()
        }
        LoadedGlossaryImport(name, GlossaryImportJson.parse(decodeGlossaryImportUtf8(bytes)))
    }

internal class GlossaryFormState(
    sourceLanguage: String,
    targetLanguage: String,
    foreground: SelectableApp?,
) {
    var currentApp by mutableStateOf(foreground)
    var sourceLang by mutableStateOf(sourceLanguage)
    var targetLang by mutableStateOf(targetLanguage)
    var category by mutableStateOf(GlossaryTermCategory.TERM)
    var caseSensitive by mutableStateOf(false)
    var enabled by mutableStateOf(true)
    var scopeMode by mutableStateOf(GlossaryScopeMode.GLOBAL)
    var selectedApp by mutableStateOf<SelectableApp?>(null)
    var conflicts by mutableStateOf(GlossaryImportConflictPolicy.SKIP)

    val scopedApp: SelectableApp? get() = GlossaryScopePolicy.scopedApp(scopeMode, currentApp, selectedApp)
    val validScope: Boolean get() = GlossaryScopePolicy.isValid(scopeMode, currentApp, selectedApp)

    fun forImport(): GlossaryImportOptions {
        val app = scopedApp
        return GlossaryImportOptions(
            scopePackage = app?.packageName.orEmpty(), appLabel = app?.displayName.orEmpty(),
            sourceLang = sourceLang, targetLang = targetLang, category = category,
            caseSensitive = caseSensitive, enabled = enabled, conflictPolicy = conflicts,
        )
    }

    fun newTerm(source: String, translation: String): GlossaryTermEntity {
        val options = forImport()
        val sourceTerm = source.trim()
        return GlossaryTermEntity(
            scopePackage = options.scopePackage, appLabel = options.appLabel,
            sourceLang = options.sourceLang, targetLang = options.targetLang,
            sourceTerm = sourceTerm, normalizedSourceTerm = normalizeGlossaryTerm(sourceTerm, options.caseSensitive),
            targetTerm = translation.trim(), category = options.category, caseSensitive = options.caseSensitive,
            enabled = options.enabled,
        )
    }
}

@Composable
private fun rememberGlossaryForm(source: String, target: String, foreground: ForegroundApp?): GlossaryFormState {
    val current = remember(foreground?.packageName, foreground?.displayName) {
        foreground?.let { SelectableApp(it.packageName, it.displayName) }
    }
    val saver = remember(current) {
        listSaver<GlossaryFormState, Any>(
            save = { state -> listOf(
                state.sourceLang, state.targetLang, state.category.name, state.caseSensitive, state.enabled,
                state.scopeMode.name, state.selectedApp?.packageName.orEmpty(), state.selectedApp?.displayName.orEmpty(),
                state.conflicts.name,
            ) },
            restore = { saved ->
                GlossaryFormState(saved[0] as String, saved[1] as String, current).apply {
                    category = GlossaryTermCategory.valueOf(saved[2] as String)
                    caseSensitive = saved[3] as Boolean
                    enabled = saved[4] as Boolean
                    scopeMode = GlossaryScopeMode.valueOf(saved[5] as String)
                    val pkg = saved[6] as String
                    if (pkg.isNotEmpty()) selectedApp = SelectableApp(pkg, saved[7] as String)
                    conflicts = GlossaryImportConflictPolicy.valueOf(saved[8] as String)
                }
            },
        )
    }
    val state = rememberSaveable(saver = saver) { GlossaryFormState(source, target, current) }
    SideEffect { state.currentApp = current }
    return state
}

@StringRes
private fun glossaryCategoryName(category: GlossaryTermCategory): Int = when (category) {
    GlossaryTermCategory.PERSON -> R.string.glossary_category_person
    GlossaryTermCategory.PLACE -> R.string.glossary_category_place
    GlossaryTermCategory.ORGANIZATION -> R.string.glossary_category_organization
    GlossaryTermCategory.TERM -> R.string.glossary_category_term
    GlossaryTermCategory.PRESERVE_SOURCE -> R.string.source_preservation_category
}

@StringRes
private fun glossaryStatusLabel(status: GlossaryImportRowStatus): Int = when (status) {
    GlossaryImportRowStatus.READY -> R.string.glossary_import_status_ready
    GlossaryImportRowStatus.WILL_OVERWRITE -> R.string.glossary_import_status_overwrite
    GlossaryImportRowStatus.WILL_SKIP -> R.string.glossary_import_status_skip
    GlossaryImportRowStatus.DUPLICATE -> R.string.glossary_import_status_duplicate
    GlossaryImportRowStatus.FILE_CONFLICT -> R.string.glossary_import_status_file_conflict
    GlossaryImportRowStatus.DESELECTED -> R.string.glossary_import_status_deselected
    GlossaryImportRowStatus.EMPTY_SOURCE -> R.string.glossary_import_status_empty_source
    GlossaryImportRowStatus.EMPTY_TARGET -> R.string.glossary_import_status_empty_target
    GlossaryImportRowStatus.SOURCE_TOO_LONG, GlossaryImportRowStatus.TARGET_TOO_LONG -> R.string.glossary_import_status_too_long
}

@StringRes
private fun glossaryFilterLabel(filter: GlossaryImportPreviewFilter): Int = when (filter) {
    GlossaryImportPreviewFilter.ALL -> R.string.glossary_import_filter_all
    GlossaryImportPreviewFilter.IMPORTABLE -> R.string.glossary_import_filter_importable
    GlossaryImportPreviewFilter.OVERWRITE -> R.string.glossary_import_filter_overwrite
    GlossaryImportPreviewFilter.SKIPPED -> R.string.glossary_import_filter_skipped
    GlossaryImportPreviewFilter.PROBLEM -> R.string.glossary_import_filter_problem
}

@Composable
private fun GlossaryFormScaffold(
    title: String,
    onBack: () -> Unit,
    snackbarHostState: SnackbarHostState,
    content: @Composable (Modifier) -> Unit,
) {
    BackHandler(onBack = onBack)
    Scaffold(
        topBar = {
            TopAppBar(title = { Text(title) }, navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back))
                }
            }, colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background))
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        content(Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding).imePadding())
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GlossaryImportOptionsEditor(
    title: String,
    form: GlossaryFormState,
    apps: List<SelectableApp>,
    appsLoading: Boolean,
    showConflictOptions: Boolean,
) {
    var chooseApp by rememberSaveable { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    fun openAppPicker() {
        // Otherwise closing the picker scrolls back to the last focused term field.
        focus.clearFocus()
        chooseApp = true
    }
    val chipsSpacing = Arrangement.spacedBy(8.dp)
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            LanguagePicker(stringResource(R.string.glossary_source_language), form.sourceLang, { form.sourceLang = it })
            LanguagePicker(stringResource(R.string.glossary_target_language), form.targetLang, { form.targetLang = it }, allowAuto = false)
            Text(stringResource(R.string.glossary_scope), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = chipsSpacing, verticalArrangement = chipsSpacing) {
                for (mode in GlossaryScopeMode.entries) {
                    val label = when (mode) {
                        GlossaryScopeMode.GLOBAL -> stringResource(R.string.glossary_scope_global)
                        GlossaryScopeMode.CURRENT_APP -> form.currentApp?.displayName ?: stringResource(R.string.glossary_current_app_unknown)
                        GlossaryScopeMode.SELECTED_APP -> stringResource(R.string.glossary_scope_select_app)
                    }
                    FilterChip(
                        selected = form.scopeMode == mode,
                        enabled = mode != GlossaryScopeMode.CURRENT_APP || form.currentApp != null,
                        onClick = {
                            form.scopeMode = mode
                            if (mode == GlossaryScopeMode.SELECTED_APP) openAppPicker()
                        },
                        label = { Text(label) },
                    )
                }
            }
            if (form.scopeMode == GlossaryScopeMode.SELECTED_APP) {
                form.selectedApp?.let { app ->
                    val palette = MaterialTheme.colorScheme
                    Surface(onClick = ::openAppPicker, modifier = Modifier.fillMaxWidth(),
                        color = palette.surfaceVariant, shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, palette.outlineVariant)) {
                        Row(Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(app.displayName, style = MaterialTheme.typography.bodyLarge)
                                Text(app.packageName, style = MaterialTheme.typography.bodySmall, color = palette.onSurfaceVariant)
                            }
                            Icon(Icons.Default.Edit, stringResource(R.string.glossary_scope_select_app), tint = palette.onSurfaceVariant)
                        }
                    }
                }
            }
            Text(stringResource(R.string.glossary_category), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = chipsSpacing, verticalArrangement = chipsSpacing) {
                for (category in GlossaryTermCategory.entries) {
                    if (category == GlossaryTermCategory.PRESERVE_SOURCE) continue
                    FilterChip(selected = form.category == category, onClick = { form.category = category },
                        label = { Text(stringResource(glossaryCategoryName(category))) })
                }
            }
            SwitchRow(stringResource(R.string.glossary_case_sensitive), form.caseSensitive) { form.caseSensitive = it }
            SwitchRow(stringResource(R.string.glossary_enabled), form.enabled) { form.enabled = it }
            if (showConflictOptions) {
                Text(stringResource(R.string.glossary_import_existing_terms), style = MaterialTheme.typography.labelLarge)
                GlossaryImportConflictPolicyGroup(form.conflicts) { form.conflicts = it }
            }
        }
    }
    if (chooseApp) {
        GlossaryAppPickerDialog(apps = apps, isLoading = appsLoading, selectedPackage = form.scopedApp?.packageName,
            onDismiss = { chooseApp = false }, onSelect = {
                form.selectedApp = it
                form.scopeMode = GlossaryScopeMode.SELECTED_APP
                chooseApp = false
            })
    }
}

@Composable
private fun GlossaryImportConflictPolicyGroup(
    current: GlossaryImportConflictPolicy,
    onChange: (GlossaryImportConflictPolicy) -> Unit,
) {
    val choices = listOf(GlossaryImportConflictPolicy.SKIP to R.string.glossary_import_conflict_skip,
        GlossaryImportConflictPolicy.OVERWRITE to R.string.glossary_import_conflict_overwrite)
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        choices.forEachIndexed { index, (policy, label) ->
            SegmentedButton(selected = current == policy, onClick = { onChange(policy) },
                shape = SegmentedButtonDefaults.itemShape(index, choices.size), icon = {}) { Text(stringResource(label)) }
        }
    }
}

@Composable
internal fun GlossaryAddScreen(
    currentApp: ForegroundApp?,
    selectableApps: List<SelectableApp>,
    appsLoading: Boolean,
    defaultSourceLang: String,
    defaultTargetLang: String,
    viewModel: GlossaryViewModel,
    onBack: () -> Unit,
) {
    val options = rememberGlossaryForm(defaultSourceLang, defaultTargetLang, currentApp)
    var source by rememberSaveable { mutableStateOf("") }
    var translation by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var duplicate by remember { mutableStateOf<Pair<GlossaryTermEntity, GlossaryTermEntity>?>(null) }
    val snackbarHostState = remember { SnackbarHostState() }
    val context = LocalContext.current
    val focus = LocalFocusManager.current
    val scope = rememberGlossaryActionScope()

    fun submit(term: GlossaryTermEntity, replace: Boolean) {
        if (busy) return
        // Keep the save action reachable if the user dismisses the conflict dialog.
        focus.clearFocus()
        busy = true
        scope.launch {
            try {
                val conflict = if (replace) null else viewModel.findConflict(term)
                if (conflict != null) {
                    duplicate = conflict to term
                } else {
                    if (replace) viewModel.overwriteConflict(term) else viewModel.upsert(term)
                    onBack()
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                launch { snackbarHostState.showSnackbar(context.getString(R.string.glossary_save_failed)) }
            } finally {
                busy = false
            }
        }
    }

    GlossaryFormScaffold(
        title = stringResource(R.string.glossary_add_page_title),
        onBack = onBack,
        snackbarHostState = snackbarHostState,
    ) { modifier ->
        GlossarySingleAddPane(modifier, source, { source = it }, translation, { translation = it },
            options, selectableApps, appsLoading,
            canSave = source.isNotBlank() && translation.isNotBlank() && options.validScope && !busy,
            save = { submit(options.newTerm(source, translation), replace = false) })
    }

    duplicate?.let { (existing, pending) ->
        GlossaryConfirmationDialog(
            title = stringResource(R.string.glossary_duplicate_title),
            message = stringResource(R.string.glossary_duplicate_message, existing.sourceTerm, existing.targetTerm, pending.targetTerm),
            confirmLabel = stringResource(R.string.glossary_duplicate_overwrite),
            destructive = false,
            onDismiss = { duplicate = null },
            onConfirm = {
                duplicate = null
                submit(pending, replace = true)
            },
        )
    }
}

@Composable
private fun GlossarySingleAddPane(
    modifier: Modifier,
    source: String,
    onSource: (String) -> Unit,
    translation: String,
    onTranslation: (String) -> Unit,
    form: GlossaryFormState,
    apps: List<SelectableApp>,
    appsLoading: Boolean,
    canSave: Boolean,
    save: () -> Unit,
) {
    LazyColumn(modifier, contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(source, onSource, Modifier.fillMaxWidth(), singleLine = true,
                        label = { Text(stringResource(R.string.glossary_source_term)) })
                    OutlinedTextField(translation, onTranslation, Modifier.fillMaxWidth(), singleLine = true,
                        label = { Text(stringResource(R.string.glossary_target_term)) })
                }
            }
        }
        item {
            GlossaryImportOptionsEditor(title = stringResource(R.string.glossary_term_settings),
                form = form, apps = apps, appsLoading = appsLoading, showConflictOptions = false)
        }
        item {
            Button(onClick = save, enabled = canSave, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.settings_save))
            }
        }
    }
}

@Composable
internal fun GlossaryImportScreen(
    existingTerms: List<GlossaryTermEntity>,
    currentApp: ForegroundApp?,
    selectableApps: List<SelectableApp>,
    appsLoading: Boolean,
    defaultSourceLang: String,
    defaultTargetLang: String,
    viewModel: GlossaryViewModel,
    onBack: () -> Unit,
) {
    val form = rememberGlossaryForm(defaultSourceLang, defaultTargetLang, currentApp)
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberGlossaryActionScope()
    val context = LocalContext.current
    var loaded by remember { mutableStateOf<LoadedGlossaryImport?>(null) }
    var filter by rememberSaveable { mutableStateOf(GlossaryImportPreviewFilter.ALL) }
    var committing by remember { mutableStateOf(false) }
    var readJob by remember { mutableStateOf<Job?>(null) }
    val options = form.forImport()
    // Keep the file name, rows and action in one snapshot, even if a nested composition
    // runs before its parent after the document picker returns.
    val file = loaded
    val preview = remember(file, existingTerms, options) {
        file?.let { GlossaryImportPreviewPolicy.preview(it.document, existingTerms, options, it.selected) }
    }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null || committing) return@rememberLauncherForActivityResult
        readJob?.cancel()
        // A cancelled picker keeps the reviewed file. Once a replacement is selected,
        // even a read error must not leave the previous file available to commit.
        loaded = null
        filter = GlossaryImportPreviewFilter.ALL
        snackbar.currentSnackbarData?.dismiss()
        val job = scope.launch(start = CoroutineStart.LAZY) {
            try {
                loaded = readGlossaryImportFile(context, uri)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                val reason = when (failure) {
                    is GlossaryFileError -> failure.messageId
                    is GlossaryImportFormatException -> R.string.glossary_import_invalid_file
                    else -> R.string.glossary_import_open_failed
                }
                scope.launch { snackbar.showSnackbar(context.getString(reason)) }
            } finally {
                if (readJob === coroutineContext[Job]) readJob = null
            }
        }
        readJob = job
        job.start()
    }
    val commit = {
        val currentPreview = preview
        if (currentPreview != null && currentPreview.canImport && form.validScope && !committing &&
            readJob == null && loaded === file && form.forImport() == options) {
            committing = true
            scope.launch {
                try {
                    val terms = GlossaryImportPreviewPolicy.buildTerms(currentPreview, options)
                    val result = viewModel.importTerms(terms, options.conflictPolicy)
                    val message = context.getString(R.string.glossary_import_success,
                        result.inserted, result.overwritten, result.skipped + currentPreview.skipCount)
                    snackbar.showSnackbar(message)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    snackbar.showSnackbar(context.getString(R.string.glossary_import_failed))
                } finally {
                    committing = false
                }
            }
        }
        Unit
    }
    GlossaryFormScaffold(stringResource(R.string.glossary_import_page_title), onBack, snackbar) { modifier ->
        GlossaryBatchImportPane(
            modifier = modifier, fileName = file?.name.orEmpty(), form = form, apps = selectableApps,
            appsLoading = appsLoading, preview = preview, filter = filter, onFilter = { filter = it },
            onFile = { if (!committing) picker.launch(arrayOf("application/json", "text/json", "text/plain")) },
            onToggle = { index ->
                val active = loaded
                if (active != null && active.document === file?.document && readJob == null && !committing) {
                    val selected = active.selected
                    loaded = active.copy(selected = if (index in selected) selected - index else selected + index)
                }
            },
            canImport = preview?.canImport == true && readJob == null && !committing && form.validScope,
            commit = commit,
        )
    }
}

@Composable
private fun GlossaryBatchImportPane(
    modifier: Modifier,
    fileName: String,
    form: GlossaryFormState,
    apps: List<SelectableApp>,
    appsLoading: Boolean,
    preview: GlossaryImportPreview?,
    filter: GlossaryImportPreviewFilter,
    onFilter: (GlossaryImportPreviewFilter) -> Unit,
    onFile: () -> Unit,
    onToggle: (Int) -> Unit,
    canImport: Boolean,
    commit: () -> Unit,
) {
    val filteredRows = remember(preview, filter) { preview?.let { GlossaryImportPreviewFilterPolicy.rows(it, filter) }.orEmpty() }
    val list = rememberLazyListState()
    val filtersKey = "filters"
    Column(modifier) {
        LazyColumn(
            state = list, modifier = Modifier.weight(1f), contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item(key = "file") {
                Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(stringResource(R.string.glossary_import_file_title), style = MaterialTheme.typography.titleMedium)
                        Text(fileName.ifBlank { stringResource(R.string.glossary_import_file_empty) },
                            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        OutlinedButton(onClick = onFile, modifier = Modifier.fillMaxWidth()) {
                            Icon(Icons.Default.Description, contentDescription = null)
                            Spacer(Modifier.width(8.dp))
                            Text(stringResource(R.string.glossary_import_choose_file))
                        }
                        Text(stringResource(R.string.glossary_import_format_hint), style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
            item(key = "settings") {
                GlossaryImportOptionsEditor(title = stringResource(R.string.glossary_term_settings), form = form,
                    apps = apps, appsLoading = appsLoading, showConflictOptions = true)
            }
            if (preview != null) {
                val currentPreview = preview
                item(key = filtersKey) {
                    GlossaryImportPreviewTabs(currentPreview, filter) { selected ->
                        // The tabs can be the last visible row above the fixed import button.
                        // Keep them in view and reveal the results during the next layout.
                        val tabs = list.layoutInfo.visibleItemsInfo.firstOrNull { it.key == filtersKey }
                        onFilter(selected)
                        if (tabs != null) list.requestScrollToItem(tabs.index)
                    }
                }
                if (currentPreview.hasFileConflicts) {
                    item(key = "resolve") {
                        Text(stringResource(R.string.glossary_import_resolve_conflicts), style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.error)
                    }
                }
                if (filteredRows.isEmpty()) {
                    item(key = "no-rows") {
                        Text(stringResource(R.string.glossary_import_filter_empty), style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                items(filteredRows, key = { it.entry.index }) { row -> GlossaryPreviewEntry(row) { onToggle(row.entry.index) } }
            }
        }
        if (preview != null) GlossaryImportBottomAction(preview.importableCount, canImport, commit)
    }
}

@Composable
private fun GlossaryImportBottomAction(count: Int, enabled: Boolean, commit: () -> Unit) {
    Surface(tonalElevation = 3.dp, shadowElevation = 8.dp) {
        Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
            Button(onClick = commit, enabled = enabled, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.glossary_import_action_count, count))
            }
        }
    }
}

@Composable
private fun GlossaryImportPreviewTabs(
    preview: GlossaryImportPreview,
    selected: GlossaryImportPreviewFilter,
    onSelect: (GlossaryImportPreviewFilter) -> Unit,
) {
    SecondaryScrollableTabRow(selectedTabIndex = selected.ordinal, edgePadding = 0.dp,
        containerColor = MaterialTheme.colorScheme.background, contentColor = MaterialTheme.colorScheme.primary) {
        for (filter in GlossaryImportPreviewFilter.entries) {
            val count = remember(preview, filter) { GlossaryImportPreviewFilterPolicy.count(preview, filter) }
            Tab(selected = selected == filter, onClick = { onSelect(filter) },
                text = { Text(stringResource(glossaryFilterLabel(filter), count), maxLines = 1) })
        }
    }
}

@Composable
private fun GlossaryPreviewEntry(row: GlossaryImportPreviewRow, toggle: () -> Unit) {
    val palette = MaterialTheme.colorScheme
    val error = GlossaryImportPreviewFilterPolicy.matches(GlossaryImportPreviewFilter.PROBLEM, row)
    val accent = if (error) palette.error else palette.onSurfaceVariant
    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp), colors = CardDefaults.cardColors(containerColor = palette.surface),
        border = BorderStroke(1.dp, if (error) palette.error.copy(alpha = 0.5f) else palette.outlineVariant)) {
        val modifier = if (row.selectable) Modifier.toggleable(row.selected, role = Role.Checkbox) { toggle() } else Modifier
        Row(modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = row.selected, onCheckedChange = null)
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                val missing = stringResource(R.string.glossary_import_empty_value)
                Text(row.entry.source.ifBlank { missing }, style = MaterialTheme.typography.bodyMedium)
                Text("→ ${row.entry.target.ifBlank { missing }}", style = MaterialTheme.typography.bodyMedium, color = palette.primary)
                row.existingTarget?.let { previous ->
                    Text(stringResource(R.string.glossary_import_existing_value, previous),
                        style = MaterialTheme.typography.bodySmall, color = palette.onSurfaceVariant)
                }
            }
            if (GlossaryImportPreviewStatusPolicy.showsTrailingStatus(row.status)) {
                Spacer(Modifier.width(8.dp))
                if (error) {
                    Icon(Icons.Default.Error, null, Modifier.size(20.dp), tint = accent)
                    Spacer(Modifier.width(4.dp))
                }
                Text(stringResource(glossaryStatusLabel(row.status)), style = MaterialTheme.typography.labelSmall, color = accent)
            }
        }
    }
}
