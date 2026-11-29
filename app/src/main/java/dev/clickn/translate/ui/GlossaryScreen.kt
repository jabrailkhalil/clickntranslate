// Modified for Click'n'Translate on October 3, 2026.
package dev.clickn.translate.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.listSaver
import kotlinx.coroutines.CancellationException
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.hilt.navigation.compose.hiltViewModel
import dev.clickn.translate.R
import dev.clickn.translate.appcontext.ForegroundApp
import dev.clickn.translate.appcontext.SELECTABLE_APP_ICON_SIZE_DP
import dev.clickn.translate.appcontext.SelectableApp
import dev.clickn.translate.appcontext.SelectableAppPolicy
import dev.clickn.translate.data.Languages
import dev.clickn.translate.glossary.GlossaryTermCategory
import dev.clickn.translate.glossary.GlossaryTermEntity
import dev.clickn.translate.glossary.normalizeGlossaryTerm
import dev.clickn.translate.translate.TranslationMemoryEntity
import kotlinx.coroutines.launch

private data class PendingGlossaryConflict(
    val pending: GlossaryTermEntity,
    val existing: GlossaryTermEntity,
)

private enum class TranslationLibraryTab {
    MODES,
    TERMS,
    PRESERVE_SOURCE,
    MEMORY,
}

private val libraryFilterSaver = listSaver<GlossaryListFilter, String>(
    save = { filter -> listOf(filter.query, filter.status.name) + filter.categories.map { it.name } },
    restore = { parts ->
        GlossaryListFilter(parts[0], parts.drop(2).map(GlossaryTermCategory::valueOf).toSet(), GlossaryStatusFilter.valueOf(parts[1]))
    },
)

private enum class GlossaryAddRoute {
    SINGLE,
    BATCH,
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GlossaryScreen(
    onBack: () -> Unit,
    viewModel: GlossaryViewModel = hiltViewModel(),
) {
    val scope = rememberCoroutineScope()
    val terms by viewModel.terms.collectAsState()
    val memories by viewModel.memories.collectAsState()
    val sourcePreservationEnabled by viewModel.sourcePreservationEnabled.collectAsState()
    val glossaryEnabled by viewModel.glossaryEnabled.collectAsState()
    val memoryEnabled by viewModel.memoryEnabled.collectAsState()
    val mangaSoundsEnabled by viewModel.mangaSoundsEnabled.collectAsState()
    var selectedTab by rememberSaveable { mutableStateOf(TranslationLibraryTab.MODES) }
    var selectableApps by remember { mutableStateOf<List<SelectableApp>?>(null) }
    var appsLoading by remember { mutableStateOf(false) }
    var editingId by rememberSaveable { mutableStateOf<Long?>(null) }
    val editing = remember(terms, editingId) { editingId?.let { id -> terms.firstOrNull { it.id == id } } }
    var showEditor by rememberSaveable { mutableStateOf(false) }
    var showHelp by rememberSaveable { mutableStateOf(false) }
    var filterTab by rememberSaveable { mutableStateOf<TranslationLibraryTab?>(null) }
    var listFilter by rememberSaveable(stateSaver = libraryFilterSaver) { mutableStateOf(GlossaryListFilter()) }
    var preservationFilter by rememberSaveable(stateSaver = libraryFilterSaver) { mutableStateOf(GlossaryListFilter()) }
    var editingPreservation by rememberSaveable { mutableStateOf(false) }
    var memoryQuery by rememberSaveable { mutableStateOf("") }
    var pendingDeleteId by rememberSaveable { mutableStateOf<Long?>(null) }
    var pendingConflict by remember { mutableStateOf<PendingGlossaryConflict?>(null) }
    var saveInProgress by remember { mutableStateOf(false) }
    var addRoute by rememberSaveable { mutableStateOf<GlossaryAddRoute?>(null) }
    var addMenuExpanded by rememberSaveable { mutableStateOf(false) }

    val categoryLabels = mapOf(
        GlossaryTermCategory.PERSON to stringResource(R.string.glossary_category_person),
        GlossaryTermCategory.PLACE to stringResource(R.string.glossary_category_place),
        GlossaryTermCategory.ORGANIZATION to stringResource(R.string.glossary_category_organization),
        GlossaryTermCategory.TERM to stringResource(R.string.glossary_category_term),
        GlossaryTermCategory.PRESERVE_SOURCE to
            stringResource(R.string.source_preservation_category),
    )
    val globalScopeLabel = stringResource(R.string.glossary_scope_global)
    val (preservationTerms, glossaryTerms) = remember(terms) {
        terms.partition { it.category == GlossaryTermCategory.PRESERVE_SOURCE }
    }
    val needsAppList = showEditor || addRoute != null
    var editorContext by remember(needsAppList, viewModel) { mutableStateOf<GlossaryEditorContext?>(null) }
    var contextFailed by remember(needsAppList, viewModel) { mutableStateOf(false) }
    var contextAttempt by remember(needsAppList, viewModel) { mutableStateOf(0) }
    LaunchedEffect(needsAppList, viewModel, contextAttempt) {
        if (!needsAppList) return@LaunchedEffect
        contextFailed = false
        try {
            editorContext = viewModel.loadEditorContext()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            timber.log.Timber.w(error, "Could not read glossary editor settings")
            contextFailed = true
        }
    }
    val defaults = editorContext
    LaunchedEffect(needsAppList) {
        if (!needsAppList || selectableApps != null) return@LaunchedEffect
        appsLoading = true
        try {
            selectableApps = viewModel.selectableApps()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            timber.log.Timber.w(error, "Could not list apps for glossary scope")
        } finally {
            appsLoading = false
        }
    }
    LaunchedEffect(selectedTab) {
        addMenuExpanded = false
    }
    if (addRoute == GlossaryAddRoute.SINGLE && defaults != null) {
        GlossaryAddScreen(
            currentApp = defaults.app,
            selectableApps = selectableApps.orEmpty(),
            appsLoading = appsLoading,
            defaultSourceLang = defaults.source,
            defaultTargetLang = defaults.target,
            viewModel = viewModel,
            onBack = { addRoute = null },
        )
        return
    }
    if (addRoute == GlossaryAddRoute.BATCH && defaults != null) {
        GlossaryImportScreen(
            existingTerms = glossaryTerms,
            currentApp = defaults.app,
            selectableApps = selectableApps.orEmpty(),
            appsLoading = appsLoading,
            defaultSourceLang = defaults.source,
            defaultTargetLang = defaults.target,
            viewModel = viewModel,
            onBack = { addRoute = null },
        )
        return
    }

    fun cancelEditorRequest() {
        showEditor = false
        addRoute = null
    }
    fun navigateUp() {
        when {
            needsAppList && defaults == null -> cancelEditorRequest()
            addMenuExpanded -> addMenuExpanded = false
            selectedTab != TranslationLibraryTab.MODES -> selectedTab = TranslationLibraryTab.MODES
            else -> onBack()
        }
    }
    BackHandler(onBack = ::navigateUp)

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(stringResource(R.string.glossary_title))
                        IconButton(
                            onClick = { showHelp = true },
                            modifier = Modifier.size(40.dp),
                        ) {
                            Icon(
                                Icons.AutoMirrored.Outlined.HelpOutline,
                                stringResource(R.string.translation_library_help),
                                modifier = Modifier.size(20.dp),
                            )
                        }
                    }
                },
                navigationIcon = {
                    IconButton(onClick = ::navigateUp) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.common_back))
                    }
                },
                actions = {
                    if (selectedTab != TranslationLibraryTab.MODES) IconButton(
                        onClick = { filterTab = selectedTab },
                    ) {
                        val filterActive = when (selectedTab) {
                            TranslationLibraryTab.MODES -> false
                            TranslationLibraryTab.TERMS -> listFilter.isActive
                            TranslationLibraryTab.PRESERVE_SOURCE -> preservationFilter.isActive
                            TranslationLibraryTab.MEMORY -> memoryQuery.isNotBlank()
                        }
                        Icon(
                            Icons.Default.Search,
                            stringResource(
                                if (selectedTab == TranslationLibraryTab.MEMORY)
                                    R.string.translation_memory_filter
                                else R.string.glossary_filter
                            ),
                            tint = if (filterActive) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                MaterialTheme.colorScheme.onSurface
                            },
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )
        },
        floatingActionButton = {
            when (selectedTab) {
                TranslationLibraryTab.MODES -> Unit
                TranslationLibraryTab.TERMS -> GlossaryAddFabMenu(
                    expanded = addMenuExpanded,
                    onExpandedChange = { addMenuExpanded = it },
                    onSingleAdd = {
                        addMenuExpanded = false
                        addRoute = GlossaryAddRoute.SINGLE
                    },
                    onBatchImport = {
                        addMenuExpanded = false
                        addRoute = GlossaryAddRoute.BATCH
                    },
                )
                TranslationLibraryTab.PRESERVE_SOURCE -> {
                    FloatingActionButton(onClick = {
                        editingId = null
                        editingPreservation = true
                        showEditor = true
                    }) {
                        Icon(Icons.Default.Add, stringResource(R.string.glossary_add))
                    }
                }
                TranslationLibraryTab.MEMORY -> Unit
            }
        },
    ) { padding ->
        Box(modifier = Modifier.fillMaxSize().padding(padding)) {
            when (selectedTab) {
                TranslationLibraryTab.MODES -> GlossaryModesPane(
                    glossaryEnabled == true, memoryEnabled == true, sourcePreservationEnabled == true,
                    glossaryTerms.size, memories.size, preservationTerms.size,
                    viewModel::setGlossaryEnabled, viewModel::setMemoryEnabled,
                    viewModel::setSourcePreservationEnabled,
                    onTerms = { selectedTab = TranslationLibraryTab.TERMS },
                    onMemory = { selectedTab = TranslationLibraryTab.MEMORY },
                    onPreservation = { selectedTab = TranslationLibraryTab.PRESERVE_SOURCE },
                )
                TranslationLibraryTab.TERMS, TranslationLibraryTab.PRESERVE_SOURCE -> {
                    val preservation = selectedTab == TranslationLibraryTab.PRESERVE_SOURCE
                    val group = if (preservation) preservationTerms else glossaryTerms
                    val filter = if (preservation) preservationFilter else listFilter
                    val visible = remember(group, filter, categoryLabels, globalScopeLabel) {
                        GlossaryListFilterPolicy.filter(group, filter, categoryLabels, globalScopeLabel)
                    }
                    val empty = when {
                        group.isNotEmpty() -> R.string.glossary_filter_empty
                        preservation -> R.string.source_preservation_empty
                        else -> R.string.glossary_empty
                    }
                    GlossaryTermList(visible, empty, onEdit = { term ->
                        editingId = term.id
                        editingPreservation = preservation
                        showEditor = true
                    }, onDelete = { pendingDeleteId = it.id }) {
                        if (preservation) {
                            sourcePreservationEnabled?.let { enabled ->
                                item(key = "source-preservation-master") {
                                    SourcePreservationMasterCard(!enabled, { viewModel.setSourcePreservationEnabled(!it) })
                                }
                            }
                            item(key = "manga-sounds-pack") {
                                GlossaryModeCard(R.string.library_manga_pack, R.string.library_manga_pack_body,
                                    mangaSoundsEnabled, viewModel::setMangaSoundsEnabled, null)
                            }
                        } else {
                            glossaryEnabled?.let { enabled ->
                                item(key = "glossary-master") {
                                    SourcePreservationMasterCard(!enabled, { viewModel.setGlossaryEnabled(!it) },
                                        labelRes = R.string.translation_library_disable_all, descriptionRes = null)
                                }
                            }
                        }
                    }
                }
                TranslationLibraryTab.MEMORY -> TranslationMemoryPane(
                    masterSwitch = {
                        memoryEnabled?.let { enabled ->
                            SourcePreservationMasterCard(
                                disableAll = !enabled,
                                onDisableAllChange = { viewModel.setMemoryEnabled(!it) },
                                labelRes = R.string.translation_library_disable_all,
                                descriptionRes = null,
                            )
                        }
                    },
                    entries = memories,
                    query = memoryQuery,
                    onUpdate = { id, source, translation -> viewModel.updateMemory(id, source, translation) },
                    onDelete = { id -> viewModel.deleteMemory(id) },
                )
            }
            if (needsAppList && defaults == null && !contextFailed) {
                androidx.compose.material3.LinearProgressIndicator(Modifier.align(Alignment.TopCenter).fillMaxWidth())
            }
            if (addMenuExpanded) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .clickable(
                            interactionSource = remember { MutableInteractionSource() },
                            indication = null,
                        ) { addMenuExpanded = false },
                )
            }
        }
    }

    var saveError by remember(showEditor, editingId) { mutableStateOf(false) }
    fun commitEditor(term: GlossaryTermEntity, overwrite: Boolean) {
        if (saveInProgress) return
        saveError = false
        saveInProgress = true
        scope.launch {
            try {
                val clash = if (overwrite) null else viewModel.findConflict(term)
                if (clash != null) {
                    pendingConflict = PendingGlossaryConflict(term, clash)
                } else {
                    if (overwrite) viewModel.overwriteConflict(term) else viewModel.upsert(term)
                    showEditor = false
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                timber.log.Timber.w(failure, "Saving glossary entry failed")
                saveError = true
            } finally {
                saveInProgress = false
            }
        }
    }

    if (contextFailed && needsAppList) {
        LibraryDialog(stringResource(R.string.glossary_title), ::cancelEditorRequest, confirmation = true, footer = {
            TextButton(onClick = ::cancelEditorRequest) { Text(stringResource(android.R.string.cancel)) }
            Button(onClick = { contextAttempt++ }) { Text(stringResource(R.string.settings_import_recovery_retry)) }
        }) { Text(stringResource(R.string.setup_settings_read_failed)) }
    }
    if (showHelp) {
        TranslationLibraryHelpDialog(onDismiss = { showHelp = false })
    }

    if (showEditor && defaults != null && (editingId == null || editing != null)) {
        GlossaryTermEditor(
            existing = editing,
            currentApp = defaults.app,
            selectableApps = selectableApps.orEmpty(),
            appsLoading = appsLoading,
            defaultSourceLang = defaults.source,
            defaultTargetLang = defaults.target,
            saving = saveInProgress,
            saveError = saveError,
            sourcePreservationMode = editingPreservation,
            onDismiss = { if (!saveInProgress) showEditor = false },
            onSave = { commitEditor(it, overwrite = false) },
        )
    }

    when (filterTab) {
        TranslationLibraryTab.MEMORY -> TranslationMemoryFilterDialog(
            entries = memories, initialQuery = memoryQuery, onDismiss = { filterTab = null },
            onApply = { query ->
                memoryQuery = query
                filterTab = null
            },
        )
        TranslationLibraryTab.TERMS, TranslationLibraryTab.PRESERVE_SOURCE -> {
            val preserve = filterTab == TranslationLibraryTab.PRESERVE_SOURCE
            GlossaryFilterDialog(
                terms = if (preserve) preservationTerms else glossaryTerms,
                initial = if (preserve) preservationFilter else listFilter,
                categoryLabels = categoryLabels,
                availableCategories = GlossaryTermCategory.entries.filter { (it == GlossaryTermCategory.PRESERVE_SOURCE) == preserve },
                globalScopeLabel = globalScopeLabel,
                onDismiss = { filterTab = null },
                onApply = { filter ->
                    if (preserve) preservationFilter = filter else listFilter = filter
                    filterTab = null
                },
            )
        }
        else -> Unit
    }

    val deletion = remember(pendingDeleteId, terms) { terms.find { it.id == pendingDeleteId } }
    if (deletion != null) {
        val write = remember(deletion.id) { LibraryEntryWrite() }
        val preserve = deletion.category == GlossaryTermCategory.PRESERVE_SOURCE
        val message = if (preserve) {
            stringResource(R.string.source_preservation_delete_message, deletion.sourceTerm)
        } else stringResource(R.string.glossary_delete_confirm_message, deletion.sourceTerm, deletion.targetTerm)
        GlossaryConfirmationDialog(
            title = stringResource(if (preserve) R.string.source_preservation_delete_title else R.string.glossary_delete_confirm_title),
            message = message, confirmLabel = stringResource(R.string.glossary_delete), destructive = true,
            busy = write.running, error = write.failed,
            onDismiss = { if (!write.running) pendingDeleteId = null },
            onConfirm = {
                scope.launch {
                    if (pendingDeleteId != deletion.id) return@launch
                    val removed = write.submit {
                        viewModel.delete(deletion.id)
                        true
                    }
                    if (removed) pendingDeleteId = null
                }
            },
        )
    }

    pendingConflict?.let { conflict ->
        GlossaryConfirmationDialog(
            title = stringResource(R.string.glossary_duplicate_title),
            message = stringResource(
                R.string.glossary_duplicate_message,
                conflict.existing.sourceTerm,
                conflict.existing.targetTerm,
                conflict.pending.targetTerm,
            ),
            confirmLabel = stringResource(R.string.glossary_duplicate_overwrite),
            destructive = false,
            onDismiss = { pendingConflict = null },
            onConfirm = {
                pendingConflict = null
                commitEditor(conflict.pending, overwrite = true)
            },
        )
    }
}

@Composable
private fun GlossaryTermList(
    terms: List<GlossaryTermEntity>,
    emptyLabel: Int,
    onEdit: (GlossaryTermEntity) -> Unit,
    onDelete: (GlossaryTermEntity) -> Unit,
    controls: LazyListScope.() -> Unit,
) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        controls()
        if (terms.isEmpty()) item(key = "empty") {
            Text(stringResource(emptyLabel), Modifier.fillMaxWidth().padding(24.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        items(terms, key = GlossaryTermEntity::id) { term ->
            GlossaryTermCard(term, onEdit = { onEdit(term) }, onDelete = { onDelete(term) })
        }
    }
}

@Composable
private fun GlossaryAddFabMenu(
    expanded: Boolean,
    onExpandedChange: (Boolean) -> Unit,
    onSingleAdd: () -> Unit,
    onBatchImport: () -> Unit,
) {
    Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        AnimatedVisibility(visible = expanded, enter = fadeIn() + slideInVertically { it / 2 },
            exit = fadeOut() + slideOutVertically { it / 2 }) {
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                val batchLabel = stringResource(R.string.glossary_add_mode_batch)
                val singleLabel = stringResource(R.string.glossary_add_mode_single)
                ExtendedFloatingActionButton(onClick = onBatchImport, text = { Text(batchLabel) },
                    icon = { Icon(Icons.Default.Description, batchLabel) })
                ExtendedFloatingActionButton(onClick = onSingleAdd, text = { Text(singleLabel) },
                    icon = { Icon(Icons.Default.Edit, singleLabel) })
            }
        }
        FloatingActionButton(onClick = { onExpandedChange(!expanded) }) {
            val label = if (expanded) R.string.glossary_add_menu_close else R.string.glossary_add
            Icon(if (expanded) Icons.Default.Close else Icons.Default.Add, stringResource(label))
        }
    }
}

@Composable
private fun TranslationLibraryHelpDialog(onDismiss: () -> Unit) {
    LibraryDialog(stringResource(R.string.translation_library_help_title), onDismiss, footer = {
        Button(onClick = onDismiss) { Text(stringResource(R.string.translation_library_help_close)) }
    }) {
        TranslationLibraryHelpSection(R.string.translation_library_help_terms_title, R.string.translation_library_help_terms_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_memory_title, R.string.translation_library_help_memory_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_priority_title, R.string.translation_library_help_priority_body)
        TranslationLibraryHelpSection(R.string.translation_library_help_add_title, R.string.translation_library_help_add_body,
            illustration = { TranslationReviewHelpIllustration() })
        TranslationLibraryHelpSection(R.string.translation_library_help_manage_title, R.string.translation_library_help_manage_body)
    }
}

@Composable
private fun TranslationLibraryHelpSection(title: Int, body: Int, illustration: (@Composable () -> Unit)? = null) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(stringResource(title), style = MaterialTheme.typography.titleMedium)
        Text(stringResource(body), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        illustration?.invoke()
    }
}

@Composable
private fun LibraryDialog(
    title: String,
    close: () -> Unit,
    confirmation: Boolean = false,
    footer: @Composable () -> Unit,
    content: @Composable () -> Unit,
) {
    LibraryWindow(title, close, confirmation) {
        Column(
            Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) { content() }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) { footer() }
    }
}

@Composable
private fun LibraryWindow(
    title: String,
    close: () -> Unit,
    confirmation: Boolean = false,
    body: @Composable ColumnScope.() -> Unit,
) {
    val base = MaterialTheme.colorScheme
    val zinc = glossaryEditorZincPalette(base.background.luminance() < 0.5f)
    val colors = base.copy(
        surface = zinc.surface, background = zinc.surface, surfaceVariant = zinc.mutedSurface,
        surfaceContainer = zinc.surface, surfaceContainerHigh = zinc.mutedSurface, surfaceContainerHighest = zinc.border,
        outlineVariant = zinc.border, outline = zinc.outline,
    )
    Dialog(onDismissRequest = close, properties = DialogProperties(usePlatformDefaultWidth = confirmation)) {
        MaterialTheme(colorScheme = colors) {
            val bounds = if (confirmation) Modifier.fillMaxWidth() else Modifier.padding(16.dp).widthIn(max = 528.dp).fillMaxWidth()
            Surface(bounds, shape = RoundedCornerShape(8.dp), color = zinc.surface,
                border = BorderStroke(1.dp, zinc.border), shadowElevation = 8.dp) {
                Column(Modifier.heightIn(max = 640.dp)) {
                    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
                        if (!confirmation) IconButton(onClick = close) {
                            Icon(Icons.Default.Close, stringResource(R.string.settings_color_cancel))
                        }
                    }
                    HorizontalDivider(color = zinc.border)
                    body()
                }
            }
        }
    }
}

@Composable
private fun TranslationMemoryFilterDialog(
    entries: List<TranslationMemoryEntity>, initialQuery: String, onDismiss: () -> Unit, onApply: (String) -> Unit,
) {
    var query by rememberSaveable(initialQuery) { mutableStateOf(initialQuery) }
    val total = remember(entries, query) { TranslationMemoryListFilterPolicy.filter(entries, query).size }
    LibraryDialog(stringResource(R.string.translation_memory_filter_title), onDismiss, footer = {
        FilterActions(reset = { query = "" }, cancel = onDismiss, apply = { onApply(query) })
    }) {
        FilterSearch(query, { query = it }, R.string.translation_memory_search_hint, R.string.translation_memory_clear_search)
        ResultCount(R.string.translation_memory_filter_result_count, total)
    }
}

@Composable
private fun FilterActions(reset: () -> Unit, cancel: () -> Unit, apply: () -> Unit) {
    TextButton(onClick = reset) { Text(stringResource(R.string.glossary_filter_reset)) }
    TextButton(onClick = cancel) { Text(stringResource(R.string.settings_color_cancel)) }
    Button(onClick = apply) { Text(stringResource(R.string.glossary_filter_apply)) }
}

@Composable
private fun FilterSearch(query: String, edit: (String) -> Unit, hint: Int, clear: Int) {
    OutlinedTextField(
        value = query, onValueChange = edit, modifier = Modifier.fillMaxWidth(), singleLine = true,
        placeholder = { Text(stringResource(hint)) }, leadingIcon = { Icon(Icons.Default.Search, null) },
        trailingIcon = {
            if (query.isNotEmpty()) IconButton(onClick = { edit("") }) {
                Icon(Icons.Default.Close, stringResource(clear))
            }
        },
    )
}

@Composable
private fun ResultCount(label: Int, total: Int) {
    Text(stringResource(label, total), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GlossaryFilterDialog(
    terms: List<GlossaryTermEntity>, initial: GlossaryListFilter,
    categoryLabels: Map<GlossaryTermCategory, String>, availableCategories: List<GlossaryTermCategory>,
    globalScopeLabel: String, onDismiss: () -> Unit, onApply: (GlossaryListFilter) -> Unit,
) {
    var query by rememberSaveable(initial.query) { mutableStateOf(initial.query) }
    var selected by rememberSaveable(initial.categories) { mutableStateOf(initial.categories.map { it.name }.toTypedArray()) }
    val categories = availableCategories.filterTo(mutableSetOf()) { it.name in selected }
    var status by rememberSaveable(initial.status) { mutableStateOf(initial.status) }
    val draft = GlossaryListFilter(query = query, categories = categories, status = status)
    val count = remember(terms, draft, categoryLabels, globalScopeLabel) {
        GlossaryListFilterPolicy.filter(terms, draft, categoryLabels, globalScopeLabel).size
    }
    LibraryDialog(stringResource(R.string.glossary_filter_title), onDismiss, footer = {
        FilterActions(reset = {
            query = ""
            selected = emptyArray()
            status = GlossaryStatusFilter.ALL
        }, cancel = onDismiss, apply = { onApply(draft) })
    }) {
        FilterSearch(query, { query = it }, R.string.glossary_filter_search_hint, R.string.glossary_app_picker_clear_search)
        Text(stringResource(R.string.glossary_filter_status), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (choice in GlossaryStatusFilter.entries) {
                val label = when (choice) {
                    GlossaryStatusFilter.ALL -> R.string.glossary_filter_all_statuses
                    GlossaryStatusFilter.ENABLED -> R.string.glossary_status_enabled
                    GlossaryStatusFilter.DISABLED -> R.string.glossary_status_disabled
                }
                EngineChip(status, choice, stringResource(label)) { status = it }
            }
        }
        Text(stringResource(R.string.glossary_category), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = categories.isEmpty(), onClick = { selected = emptyArray() },
                label = { Text(stringResource(R.string.glossary_filter_all_categories)) })
            for (category in availableCategories) {
                FilterChip(selected = category in categories, onClick = {
                    val next = if (category in categories) categories - category else categories + category
                    selected = next.map { it.name }.toTypedArray()
                }, label = { Text(categoryLabels.getValue(category)) })
            }
        }
        ResultCount(R.string.glossary_filter_result_count, count)
    }
}

@Composable
internal fun GlossaryConfirmationDialog(
    title: String, message: String, confirmLabel: String, destructive: Boolean,
    onDismiss: () -> Unit, onConfirm: () -> Unit, busy: Boolean = false, error: Boolean = false,
) {
    LibraryDialog(title, onDismiss, confirmation = true, footer = {
        TextButton(onClick = onDismiss, enabled = !busy) { Text(stringResource(R.string.settings_color_cancel)) }
        if (destructive) DestructiveTextButton(label = confirmLabel, onClick = onConfirm, enabled = !busy)
        else Button(onClick = onConfirm, enabled = !busy) { Text(confirmLabel) }
    }) {
        Text(message, style = MaterialTheme.typography.bodyMedium)
        if (error) Text(stringResource(R.string.library_write_failed), color = MaterialTheme.colorScheme.error)
    }
}

@Composable
private fun SourcePreservationMasterCard(
    disableAll: Boolean,
    onDisableAllChange: (Boolean) -> Unit,
    labelRes: Int = R.string.source_preservation_disable_all,
    descriptionRes: Int? = R.string.source_preservation_disable_all_description,
) {
    LibraryCard(highlighted = true) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            SwitchRow(label = stringResource(labelRes), checked = disableAll, onChange = onDisableAllChange)
            if (descriptionRes != null) {
                Text(stringResource(descriptionRes), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun LibraryCard(highlighted: Boolean = false, content: @Composable ColumnScope.() -> Unit) {
    val colors = MaterialTheme.colorScheme
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(8.dp),
        colors = CardDefaults.cardColors(containerColor = if (highlighted) colors.surfaceVariant else colors.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        border = BorderStroke(1.dp, colors.outlineVariant),
        content = content,
    )
}

@Composable
private fun GlossaryTermCard(term: GlossaryTermEntity, onEdit: () -> Unit, onDelete: () -> Unit) {
    val context = LocalContext.current
    val preserve = term.category == GlossaryTermCategory.PRESERVE_SOURCE
    val scopeLabel = term.appLabel.ifBlank { stringResource(R.string.glossary_scope_global) }
    val categoryLabel = glossaryCategoryLabel(term.category)
    val sourceLanguage = Languages.nameOf(context, term.sourceLang)
    val languageLine = if (preserve) sourceLanguage else "$sourceLanguage -> ${Languages.nameOf(context, term.targetLang)}"
    LibraryCard {
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(text = term.sourceTerm, style = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
                    color = MaterialTheme.colorScheme.onSurface, maxLines = 2, overflow = TextOverflow.Ellipsis)
                if (!preserve) {
                    Text(text = term.targetTerm, style = MaterialTheme.typography.bodyMedium.copy(textDirection = TextDirection.Content),
                        color = MaterialTheme.colorScheme.primary, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
                TermMetadata("$scopeLabel | $categoryLabel")
                TermMetadata(languageLine)
            }
            GlossaryTermStatus(term.enabled)
            IconButton(onClick = onEdit) { Icon(Icons.Default.Edit, stringResource(R.string.glossary_edit)) }
            IconButton(onClick = onDelete) { Icon(Icons.Default.Delete, stringResource(R.string.glossary_delete)) }
        }
    }
}

@Composable
private fun TermMetadata(text: String) {
    Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
        maxLines = 1, overflow = TextOverflow.Ellipsis)
}

@Composable
private fun GlossaryTermStatus(enabled: Boolean) {
    val color = if (enabled) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error
    val status = if (enabled) R.string.glossary_status_enabled else R.string.glossary_status_disabled
    Row(modifier = Modifier.padding(start = 8.dp), horizontalArrangement = Arrangement.spacedBy(3.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(if (enabled) Icons.Default.Check else Icons.Default.Close, contentDescription = null,
            modifier = Modifier.size(16.dp), tint = color)
        Text(stringResource(status), style = MaterialTheme.typography.bodySmall, color = color, maxLines = 1)
    }
}

internal data class GlossaryEditorDraft(
    val source: String,
    val target: String,
    val from: String,
    val to: String,
    val category: GlossaryTermCategory,
    val caseSensitive: Boolean,
    val enabled: Boolean,
) {
    fun hasTerms(preserve: Boolean) = source.isNotBlank() && (preserve || target.isNotBlank())

    fun entry(original: GlossaryTermEntity?, preserve: Boolean, app: SelectableApp?): GlossaryTermEntity {
        val now = System.currentTimeMillis()
        return GlossaryTermEntity(
            id = original?.id ?: 0L,
            scopePackage = app?.packageName.orEmpty(),
            appLabel = app?.displayName.orEmpty(),
            sourceLang = from,
            targetLang = if (preserve) "*" else to,
            sourceTerm = source,
            normalizedSourceTerm = normalizeGlossaryTerm(source, caseSensitive),
            targetTerm = if (preserve) source else target,
            category = if (preserve) GlossaryTermCategory.PRESERVE_SOURCE else category,
            caseSensitive = caseSensitive,
            enabled = enabled,
            createdAtMs = original?.createdAtMs ?: now,
            updatedAtMs = original?.updatedAtMs ?: now,
        )
    }

    companion object {
        fun open(term: GlossaryTermEntity?, defaultSource: String, defaultTarget: String) = GlossaryEditorDraft(
            source = term?.sourceTerm.orEmpty(), target = term?.targetTerm.orEmpty(),
            from = term?.sourceLang ?: defaultSource, to = term?.targetLang ?: defaultTarget,
            category = term?.category ?: GlossaryTermCategory.TERM,
            caseSensitive = term?.caseSensitive == true, enabled = term?.enabled != false,
        )

        val saver = listSaver<GlossaryEditorDraft, Any>(
            save = { listOf(it.source, it.target, it.from, it.to, it.category.name, it.caseSensitive, it.enabled) },
            restore = {
                GlossaryEditorDraft(it[0] as String, it[1] as String, it[2] as String, it[3] as String,
                    GlossaryTermCategory.valueOf(it[4] as String), it[5] as Boolean, it[6] as Boolean)
            },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GlossaryTermEditor(
    existing: GlossaryTermEntity?,
    currentApp: ForegroundApp?,
    selectableApps: List<SelectableApp>,
    appsLoading: Boolean,
    defaultSourceLang: String,
    defaultTargetLang: String,
    saving: Boolean,
    saveError: Boolean,
    sourcePreservationMode: Boolean,
    onDismiss: () -> Unit,
    onSave: (GlossaryTermEntity) -> Unit,
) {
    var form by rememberSaveable(existing?.id, sourcePreservationMode, stateSaver = GlossaryEditorDraft.saver) {
        mutableStateOf(GlossaryEditorDraft.open(existing, defaultSourceLang, defaultTargetLang))
    }
    val current = remember(currentApp) { currentApp?.let { SelectableApp(it.packageName, it.displayName) } }
    val initial = remember(existing, current) {
        GlossaryScopePolicy.initialSelection(existing?.scopePackage.orEmpty(), existing?.appLabel.orEmpty(), current)
    }
    var chosenScope by rememberSaveable(existing?.id) { mutableStateOf<GlossaryScopeMode?>(null) }
    var packageName by rememberSaveable(existing?.id) { mutableStateOf<String?>(null) }
    var packageLabel by rememberSaveable(existing?.id) { mutableStateOf("") }
    var picking by rememberSaveable { mutableStateOf(false) }
    val scope = chosenScope ?: initial.mode
    val selected = packageName?.let { SelectableApp(it, packageLabel) } ?: initial.selectedApp
    val allowed = !saving && form.hasTerms(sourcePreservationMode) && GlossaryScopePolicy.isValid(scope, current, selected)
    val title = when {
        sourcePreservationMode && existing == null -> R.string.source_preservation_add
        sourcePreservationMode -> R.string.source_preservation_edit
        existing == null -> R.string.glossary_add
        else -> R.string.glossary_edit
    }
    LibraryDialog(stringResource(title), onDismiss, footer = {
        TextButton(onClick = onDismiss) { Text(stringResource(R.string.settings_color_cancel)) }
        Button(enabled = allowed, onClick = {
            onSave(form.entry(existing, sourcePreservationMode, GlossaryScopePolicy.scopedApp(scope, current, selected)))
        }) { Text(stringResource(R.string.settings_save)) }
    }) {
        if (saveError) Text(stringResource(R.string.glossary_save_failed), color = MaterialTheme.colorScheme.error)
        val sourceLabel = if (sourcePreservationMode) R.string.source_preservation_source else R.string.glossary_source_term
        GlossaryTermField(form.source, sourceLabel) { form = form.copy(source = it) }
        if (!sourcePreservationMode) {
            GlossaryTermField(form.target, R.string.glossary_target_term) { form = form.copy(target = it) }
        }
        LanguagePicker(label = stringResource(R.string.glossary_source_language), currentCode = form.from,
            onSelect = { form = form.copy(from = it) })
        if (!sourcePreservationMode) {
            LanguagePicker(label = stringResource(R.string.glossary_target_language), currentCode = form.to,
                onSelect = { form = form.copy(to = it) })
        }
        Text(stringResource(R.string.glossary_scope), style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            EngineChip(scope, GlossaryScopeMode.GLOBAL, stringResource(R.string.glossary_scope_global)) { chosenScope = it }
            EngineChip(scope, GlossaryScopeMode.CURRENT_APP, current?.displayName ?: stringResource(R.string.glossary_current_app_unknown),
                enabled = current != null) { chosenScope = it }
            EngineChip(scope, GlossaryScopeMode.SELECTED_APP, stringResource(R.string.glossary_scope_select_app)) { picking = true }
        }
        if (scope == GlossaryScopeMode.SELECTED_APP && selected != null) {
            Surface(onClick = { picking = true }, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surfaceVariant, border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                Row(Modifier.padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    AppIdentity(selected, Modifier.weight(1f))
                    Icon(Icons.Default.Edit, stringResource(R.string.glossary_scope_select_app))
                }
            }
        }
        if (!sourcePreservationMode) {
            Text(stringResource(R.string.glossary_category), style = MaterialTheme.typography.labelLarge)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                GlossaryTermCategory.entries.filterNot { it == GlossaryTermCategory.PRESERVE_SOURCE }.forEach { option ->
                    EngineChip(form.category, option, glossaryCategoryLabel(option)) { form = form.copy(category = it) }
                }
            }
        }
        SwitchRow(stringResource(R.string.glossary_case_sensitive), form.caseSensitive) { form = form.copy(caseSensitive = it) }
        SwitchRow(stringResource(R.string.glossary_enabled), form.enabled) { form = form.copy(enabled = it) }
    }
    if (picking) {
        GlossaryAppPickerDialog(selectableApps, appsLoading, selected?.packageName, onDismiss = { picking = false }) { app ->
            packageName = app.packageName
            packageLabel = app.displayName
            chosenScope = GlossaryScopeMode.SELECTED_APP
            picking = false
        }
    }
}

@Composable
private fun GlossaryTermField(value: String, label: Int, edit: (String) -> Unit) {
    OutlinedTextField(
        value = value, onValueChange = edit, modifier = Modifier.fillMaxWidth(), singleLine = true,
        textStyle = MaterialTheme.typography.bodyLarge.copy(textDirection = TextDirection.Content),
        label = { Text(stringResource(label)) },
    )
}

@Composable
internal fun GlossaryAppPickerDialog(
    apps: List<SelectableApp>, isLoading: Boolean, selectedPackage: String?,
    onDismiss: () -> Unit, onSelect: (SelectableApp) -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    val filteredApps = remember(apps, query) { SelectableAppPolicy.filter(apps, query) }
    LibraryWindow(stringResource(R.string.glossary_app_picker_title), onDismiss) {
        Box(Modifier.padding(12.dp)) {
            FilterSearch(query, { query = it }, R.string.glossary_app_picker_search_hint, R.string.glossary_app_picker_clear_search)
        }
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
        LazyColumn(Modifier.weight(1f, fill = false)) {
            when {
                isLoading -> item { PickerMessage(stringResource(R.string.glossary_app_picker_loading)) }
                filteredApps.isEmpty() -> item { PickerMessage(stringResource(R.string.glossary_app_picker_empty)) }
                else -> items(filteredApps, key = SelectableApp::packageName) { app ->
                    val selected = app.packageName == selectedPackage
                    Surface(onClick = { onSelect(app) },
                        color = if (selected) MaterialTheme.colorScheme.surfaceVariant else Color.Transparent) {
                        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(SELECTABLE_APP_ICON_SIZE_DP.dp), contentAlignment = Alignment.Center) {
                                val icon = app.icon
                                if (icon == null) {
                                    Icon(imageVector = Icons.Default.Apps, contentDescription = null, modifier = Modifier.size(24.dp),
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant)
                                } else {
                                    Image(remember(icon) { icon.asImageBitmap() }, null, Modifier.fillMaxSize())
                                }
                            }
                            AppIdentity(app, Modifier.weight(1f).padding(start = 12.dp))
                            if (selected) Icon(Icons.Default.Check, stringResource(R.string.lang_picker_selected))
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AppIdentity(app: SelectableApp, modifier: Modifier) {
    Column(modifier) {
        Text(app.displayName, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(app.packageName, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun PickerMessage(text: String) {
    Box(
        modifier = Modifier.fillMaxWidth().padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text = text, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private data class GlossaryEditorZincPalette(
    val surface: Color,
    val mutedSurface: Color,
    val border: Color,
    val outline: Color,
)

private fun glossaryEditorZincPalette(dark: Boolean): GlossaryEditorZincPalette = if (dark) {
    GlossaryEditorZincPalette(
        surface = Color(0xFF18181B),
        mutedSurface = Color(0xFF27272A),
        border = Color(0xFF3F3F46),
        outline = Color(0xFF71717A),
    )
} else {
    GlossaryEditorZincPalette(
        surface = Color(0xFFFAFAFA),
        mutedSurface = Color(0xFFF4F4F5),
        border = Color(0xFFE4E4E7),
        outline = Color(0xFFA1A1AA),
    )
}

@Composable
private fun glossaryCategoryLabel(category: GlossaryTermCategory): String = when (category) {
    GlossaryTermCategory.PERSON -> stringResource(R.string.glossary_category_person)
    GlossaryTermCategory.PLACE -> stringResource(R.string.glossary_category_place)
    GlossaryTermCategory.ORGANIZATION -> stringResource(R.string.glossary_category_organization)
    GlossaryTermCategory.TERM -> stringResource(R.string.glossary_category_term)
    GlossaryTermCategory.PRESERVE_SOURCE ->
        stringResource(R.string.source_preservation_category)
}


@Composable
internal fun TranslationReviewHelpIllustration() {
    val description = stringResource(R.string.translation_library_help_add_image_description)
    androidx.compose.material3.Surface(
        Modifier.fillMaxWidth().semantics(mergeDescendants = true) { contentDescription = description },
        shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceContainer,
        border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.Edit, null, tint = MaterialTheme.colorScheme.primary)
            Text(stringResource(R.string.translation_correction_action), style = MaterialTheme.typography.labelLarge)
        }
    }
}
